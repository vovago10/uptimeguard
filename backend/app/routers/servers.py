import asyncio
import math
import secrets
from datetime import datetime, timedelta
from urllib.parse import urlparse

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app import schemas
from app.database import get_db
from app.models import (AlertNotification, Incident, LogEntry, MetricPoint, ReliabilityReport, Server,
                        ServerConfig, User)
from app.security import current_user, optional_user
from app.services import anomaly, mappers
from app.services import health_checker as hc
from app.services import notifier
from app.services.alert_service import AlertService
from app.services.log_analyzer import analyze_any

router = APIRouter(prefix="/api/servers", tags=["servers"])
MAX_LOG_LINES = 5000


def get_owned_server(db: Session, server_id: str, user: User) -> Server:
    server = db.get(Server, server_id)
    if server is None or server.owner_id != user.id:
        raise HTTPException(404, f"Сервер {server_id} не знайдено")
    return server


def connection_out(s: Server) -> schemas.ConnectionOut:
    return schemas.ConnectionOut(serverId=s.id, name=s.name, type=s.server_type, url=s.url, apiKey=s.api_key or "",
                                 logsEndpoint=f"/api/servers/{s.id}/logs", healthCheck=bool(s.url),
                                 agentStatus=mappers.agent_status(s), agentLastSeen=s.agent_last_seen)


@router.get("", response_model=list[schemas.ServerOut])
def list_servers(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(Server).where(Server.owner_id == user.id).order_by(Server.id)).all()
    return [mappers.server_out(db, s) for s in rows]


@router.post("/test", response_model=schemas.TestOut)
async def test_connection(data: schemas.TestIn, user: User = Depends(current_user)):
    url = hc.normalize_url(data.url)
    if not urlparse(url).hostname:
        raise HTTPException(422, "Некоректна адреса сервера")
    async with hc.make_client() as client:
        res = await hc.run_check(client, url, data.expectedCodes, data.keyword, data.timeout)
    expires = await asyncio.to_thread(hc.ssl_info, url) if url.startswith("https://") else None
    return schemas.TestOut(ok=res.ok, url=url, statusCode=res.status_code, latencyMs=res.latency_ms,
                           serverHeader=res.server_header, detectedType=hc.detect_type(res.server_header),
                           suggestedName=hc.suggested_name(url), sslExpiresAt=expires,
                           sslDaysLeft=hc.days_left(expires), error=res.error)


@router.post("", response_model=schemas.ConnectionOut, status_code=201)
def add_server(data: schemas.ServerCreate, db: Session = Depends(get_db), user: User = Depends(current_user)):
    url = (data.url or "").strip() or None
    host = None
    if url:
        url = hc.normalize_url(url)
        host = urlparse(url).hostname
        if not host:
            raise HTTPException(422, "Некоректна адреса сервера")
    sid = "SRV-" + secrets.token_hex(3).upper()
    while db.get(Server, sid):
        sid = "SRV-" + secrets.token_hex(3).upper()
    server = Server(id=sid, name=data.name.strip(), ip=host, url=url, server_type=data.type, status="up",
                    owner_id=user.id, api_key=secrets.token_urlsafe(24), environment=data.environment,
                    tags=mappers.join_tags(data.tags), failed_checks=0)
    db.add(server)
    db.flush()
    cfg = ServerConfig(server_id=sid, check_interval_s=data.checkInterval, updated_by=user.id,
                       expected_codes="200-399", timeout_s=10, retries_before_down=2)
    if data.advanced is not None:
        if not (data.advanced.telegram or data.advanced.email):
            raise HTTPException(422, "Оберіть хоча б один канал сповіщень")
        mappers.apply_config(cfg, data.advanced)
    db.add(cfg)
    db.commit()
    return connection_out(server)


@router.patch("/{server_id}", response_model=schemas.ServerOut)
def update_server(server_id: str, data: schemas.ServerPatch, db: Session = Depends(get_db),
                  user: User = Depends(current_user)):
    server = get_owned_server(db, server_id, user)
    if data.name is not None:
        server.name = data.name.strip()
    if data.environment is not None:
        server.environment = data.environment
    if data.tags is not None:
        server.tags = mappers.join_tags(data.tags)
    db.commit()
    return mappers.server_out(db, server)


@router.get("/{server_id}", response_model=schemas.ServerOut)
def get_server(server_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return mappers.server_out(db, get_owned_server(db, server_id, user))


@router.delete("/{server_id}", status_code=204)
def remove_server(server_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    get_owned_server(db, server_id, user)
    for model in (LogEntry, AlertNotification, MetricPoint, Incident, ReliabilityReport, ServerConfig):
        db.execute(delete(model).where(model.server_id == server_id))
    db.execute(delete(Server).where(Server.id == server_id))
    db.commit()


@router.get("/{server_id}/connection", response_model=schemas.ConnectionOut)
def get_connection(server_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    server = get_owned_server(db, server_id, user)
    if not server.api_key:
        server.api_key = secrets.token_urlsafe(24)
        db.commit()
    return connection_out(server)


@router.post("/{server_id}/rotate-key", response_model=schemas.ConnectionOut)
def rotate_key(server_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    server = get_owned_server(db, server_id, user)
    server.api_key = secrets.token_urlsafe(24)
    db.commit()
    return connection_out(server)


def _sensitivity(db: Session, server_id: str) -> float | None:
    cfg = db.get(ServerConfig, server_id)
    if cfg is not None and cfg.anomaly_enabled is False:
        return None
    return (cfg.anomaly_sensitivity if cfg else None) or anomaly.DEFAULT_SENSITIVITY


def _flags(points: list[MetricPoint], metrics, sens: float | None) -> dict[str, list[bool]]:
    if sens is None:
        return {m: [False] * len(points) for m, _ in metrics}
    return {m: anomaly.flags([get(p) for p in points], m, sens) for m, get in metrics}


def _bucket(points: list[MetricPoint], n: int = 48, sens: float | None = None) -> list[schemas.MetricOut]:
    fl = _flags(points, anomaly.CHECK_METRICS, sens)
    if len(points) <= n:
        return [mappers.metric_out(p).model_copy(update={"anomaly": fl["latency"][i], "errorAnomaly": fl["error_rate"][i]})
                for i, p in enumerate(points)]
    size = math.ceil(len(points) / n)
    out = []
    for i in range(0, len(points), size):
        chunk = points[i:i + size]
        lat = [p.response_time_ms for p in chunk if p.is_available and p.response_time_ms]
        ts = chunk[-1].ts
        out.append(schemas.MetricOut(timestamp=ts, label=ts.strftime("%H:%M"),
                                     responseTimeMs=round(sum(lat) / len(lat)) if lat else 0,
                                     errorCount=sum(p.error_4xx + p.error_5xx for p in chunk),
                                     activeConnections=max((p.active_connections or 0) for p in chunk),
                                     available=all(p.is_available for p in chunk),
                                     anomaly=any(fl["latency"][i:i + size]),
                                     errorAnomaly=any(fl["error_rate"][i:i + size])))
    return out


@router.get("/{server_id}/metrics", response_model=list[schemas.MetricOut])
def get_metrics(server_id: str, hours: int = Query(24, ge=1, le=720), db: Session = Depends(get_db),
                user: User = Depends(current_user)):
    get_owned_server(db, server_id, user)
    since = datetime.now() - timedelta(hours=hours)
    points = db.scalars(select(MetricPoint).where(MetricPoint.server_id == server_id, MetricPoint.ts >= since,
                                                  MetricPoint.kind != "system").order_by(MetricPoint.ts)).all()
    if not points:
        points = list(reversed(db.scalars(select(MetricPoint).where(MetricPoint.server_id == server_id,
                                                                    MetricPoint.kind != "system")
                                          .order_by(MetricPoint.ts.desc()).limit(24)).all()))
    return _bucket(list(points), sens=_sensitivity(db, server_id))


@router.post("/{server_id}/metrics", response_model=schemas.MetricOut, status_code=201)
def push_metric(server_id: str, data: schemas.MetricIn, db: Session = Depends(get_db),
                x_api_key: str | None = Header(None), user: User | None = Depends(optional_user)):
    _agent_or_owner(db, server_id, x_api_key, user)
    p = MetricPoint(server_id=server_id, ts=data.ts or datetime.now(), response_time_ms=data.responseTimeMs,
                    requests_total=data.requestsTotal, error_4xx=data.error4xx, error_5xx=data.error5xx,
                    active_connections=data.activeConnections, cpu_percent=data.cpuPercent,
                    ram_percent=data.ramPercent, is_available=data.available)
    db.add(p)
    db.commit()
    AlertService(db).check(p)
    return mappers.metric_out(p)


def _agent_or_owner(db: Session, server_id: str, api_key: str | None, user: User | None) -> Server:
    server = db.get(Server, server_id)
    if server is None:
        raise HTTPException(404, f"Сервер {server_id} не знайдено")
    if api_key and server.api_key and secrets.compare_digest(api_key, server.api_key):
        server.agent_last_seen = datetime.now()
        db.commit()
        return server
    if user is not None and server.owner_id == user.id:
        return server
    raise HTTPException(401, "Потрібен API-ключ сервера (заголовок X-API-Key) або вхід власника")


@router.post("/{server_id}/logs", response_model=schemas.LogIngestOut, status_code=201)
def push_access_log(server_id: str, text: str = Body(..., media_type="text/plain"), db: Session = Depends(get_db),
                    x_api_key: str | None = Header(None), user: User | None = Depends(optional_user)):
    _agent_or_owner(db, server_id, x_api_key, user)
    if text.count("\n") > MAX_LOG_LINES:
        raise HTTPException(413, f"Забагато рядків за раз (максимум {MAX_LOG_LINES})")
    stats = analyze_any(text)
    if stats.requests == 0:
        raise HTTPException(422, "У тексті не знайдено жодного рядка access-логу")
    now = datetime.now()
    db.add_all(LogEntry(server_id=server_id, ts=ln.ts or now, client_ip=ln.client_ip, method=ln.method,
                        path=(ln.path or "")[:500] or None, status=ln.status, bytes_sent=ln.bytes_sent,
                        response_time_ms=ln.response_time_ms, user_agent=(ln.user_agent or "")[:300] or None,
                        raw=ln.raw) for ln in stats.lines)
    p = MetricPoint(server_id=server_id, ts=now, response_time_ms=stats.avg_latency_ms,
                    requests_total=stats.requests, error_4xx=stats.error_4xx, error_5xx=stats.error_5xx,
                    is_available=True)
    db.add(p)
    db.commit()
    alerts = AlertService(db).check(p)
    return schemas.LogIngestOut(parsedLines=stats.requests, skippedLines=stats.skipped,
                                metric=mappers.metric_out(p), alertsCreated=alerts)


@router.post("/{server_id}/heartbeat", status_code=204)
def agent_heartbeat(server_id: str, data: schemas.SystemIn | None = Body(None), db: Session = Depends(get_db),
                    x_api_key: str | None = Header(None)):
    server = db.get(Server, server_id)
    if server is None or not (x_api_key and server.api_key and secrets.compare_digest(x_api_key, server.api_key)):
        raise HTTPException(401, "Неправильний API-ключ сервера")
    now = datetime.now()
    server.agent_last_seen = now
    point = None
    if data is not None and (data.cpuPercent is not None or data.ramPercent is not None):
        point = MetricPoint(server_id=server_id, ts=now, kind="system", cpu_percent=data.cpuPercent,
                            ram_percent=data.ramPercent, requests_total=0, error_4xx=0, error_5xx=0, is_available=True)
        db.add(point)
    db.commit()
    if point is not None:
        AlertService(db).check_load(point)


@router.get("/{server_id}/system", response_model=list[schemas.SystemOut])
def get_system(server_id: str, hours: int = Query(24, ge=1, le=720), db: Session = Depends(get_db),
               user: User = Depends(current_user)):
    get_owned_server(db, server_id, user)
    since = datetime.now() - timedelta(hours=hours)
    pts = db.scalars(select(MetricPoint).where(MetricPoint.server_id == server_id, MetricPoint.kind == "system",
                                               MetricPoint.ts >= since).order_by(MetricPoint.ts)).all()
    pts = list(pts)
    if not pts:
        pts = list(reversed(db.scalars(select(MetricPoint).where(MetricPoint.server_id == server_id,
                                                                 MetricPoint.kind == "system")
                                       .order_by(MetricPoint.ts.desc()).limit(48)).all()))
    fl = _flags(pts, anomaly.SYSTEM_METRICS, _sensitivity(db, server_id))
    size = max(math.ceil(len(pts) / 48), 1)
    out = []
    for i in range(0, len(pts), size):
        chunk = pts[i:i + size]
        cpu = [p.cpu_percent for p in chunk if p.cpu_percent is not None]
        ram = [p.ram_percent for p in chunk if p.ram_percent is not None]
        ts = chunk[-1].ts
        out.append(schemas.SystemOut(timestamp=ts, label=ts.strftime("%H:%M"),
                                     cpu=round(sum(cpu) / len(cpu), 1) if cpu else 0,
                                     ram=round(sum(ram) / len(ram), 1) if ram else 0,
                                     cpuAnomaly=any(fl["cpu"][i:i + size]), ramAnomaly=any(fl["ram"][i:i + size])))
    return out


@router.get("/{server_id}/logs", response_model=schemas.LogPage)
def view_logs(server_id: str,
              date_from: datetime | None = Query(None, alias="from"),
              date_to: datetime | None = Query(None, alias="to"),
              status: str | None = Query(None, pattern="^[2-5]xx$", description="2xx | 3xx | 4xx | 5xx"),
              q: str | None = Query(None, max_length=200, description="пошук в IP, URL, User-Agent, рядку"),
              page: int = Query(1, ge=1), page_size: int = Query(50, ge=10, le=200),
              db: Session = Depends(get_db), user: User = Depends(current_user)):
    get_owned_server(db, server_id, user)
    cond = [LogEntry.server_id == server_id]
    if date_from:
        cond.append(LogEntry.ts >= date_from.replace(tzinfo=None))
    if date_to:
        cond.append(LogEntry.ts <= date_to.replace(tzinfo=None))
    if status:
        lo = int(status[0]) * 100
        cond += [LogEntry.status >= lo, LogEntry.status < lo + 100]
    if q and q.strip():
        like = f"%{q.strip()}%"
        cond.append(or_(LogEntry.client_ip.ilike(like), LogEntry.path.ilike(like),
                        LogEntry.user_agent.ilike(like), LogEntry.raw.ilike(like)))
    total = db.scalar(select(func.count()).select_from(LogEntry).where(*cond)) or 0
    pages = max(math.ceil(total / page_size), 1)
    rows = db.scalars(select(LogEntry).where(*cond).order_by(LogEntry.ts.desc(), LogEntry.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return schemas.LogPage(items=[mappers.log_out(e) for e in rows], total=total, page=page, pages=pages,
                           pageSize=page_size)


@router.get("/{server_id}/channels", response_model=schemas.ChannelStatus)
def channel_status(server_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    get_owned_server(db, server_id, user)
    to = notifier.recipients(db, server_id)
    return schemas.ChannelStatus(telegram=notifier.telegram_configured(), email=notifier.email_configured(),
                                 telegramChat=to["Telegram"], alertEmail=to["Email"])


@router.post("/{server_id}/notify-test", response_model=list[schemas.NotifyResult])
def notify_test(server_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    server = get_owned_server(db, server_id, user)
    cfg = db.get(ServerConfig, server_id) or ServerConfig(server_id=server_id, notify_telegram=True, notify_email=True)
    to = notifier.recipients(db, server_id)
    text = f"Тестове сповіщення для {server.id} ({server.name}). Якщо ви це бачите — канал працює."
    out = []
    for channel, on in (("Telegram", cfg.notify_telegram), ("Email", cfg.notify_email)):
        if on:
            r = notifier.deliver(channel, to[channel], "TEST", text)
            out.append(schemas.NotifyResult(channel=channel, status=r.status, error=r.error, recipient=to[channel]))
    return out


@router.get("/{server_id}/config", response_model=schemas.ConfigOut)
def get_config(server_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    get_owned_server(db, server_id, user)
    cfg = db.get(ServerConfig, server_id)
    if cfg is None:
        cfg = ServerConfig(server_id=server_id)
        db.add(cfg)
        db.commit()
    return mappers.config_out(cfg)


@router.put("/{server_id}/config", response_model=schemas.ConfigOut)
def save_config(server_id: str, data: schemas.ConfigIn, db: Session = Depends(get_db),
                user: User = Depends(current_user)):
    get_owned_server(db, server_id, user)
    if not (data.telegram or data.email):
        raise HTTPException(422, "Оберіть хоча б один канал сповіщень")
    cfg = db.get(ServerConfig, server_id) or ServerConfig(server_id=server_id)
    mappers.apply_config(cfg, data)
    cfg.updated_by = user.id
    db.add(cfg)
    db.commit()
    return mappers.config_out(cfg)
