from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AlertNotification, Incident, LogEntry, MetricPoint, ReliabilityReport, Server, ServerConfig
from app import schemas
from app.services.reliability_controller import ReliabilityController

DT = "%Y-%m-%d %H:%M"
AGENT_ONLINE_S = 180
SYSTEM_FRESH_S = 300


def agent_status(s: Server) -> str:
    if s.agent_last_seen is None:
        return "none"
    return "online" if (datetime.now() - s.agent_last_seen).total_seconds() <= AGENT_ONLINE_S else "offline"


def split_tags(tags: str | None) -> list[str]:
    return [t for t in (x.strip() for x in (tags or "").split(",")) if t]


def join_tags(tags: list[str]) -> str | None:
    clean = []
    for t in tags:
        t = t.strip().lower()[:30]
        if t and t not in clean:
            clean.append(t)
    return ",".join(clean)[:255] or None


def latest_report(db: Session, server_id: str) -> ReliabilityReport | None:
    return db.scalars(
        select(ReliabilityReport).where(ReliabilityReport.server_id == server_id)
        .order_by(ReliabilityReport.created_at.desc(), ReliabilityReport.id.desc()).limit(1)
    ).first()


def server_out(db: Session, s: Server) -> schemas.ServerOut:
    ctl = ReliabilityController(db)
    points = ctl.recent_points(s.id)
    last = points[-1] if points else None
    req = sum(p.requests_total for p in points) or 1
    rep = latest_report(db, s.id)
    live = last is not None and last.is_available
    sysp = db.scalars(select(MetricPoint).where(MetricPoint.server_id == s.id, MetricPoint.kind == "system")
                      .order_by(MetricPoint.ts.desc()).limit(1)).first()
    if sysp is not None and (datetime.now() - sysp.ts.replace(tzinfo=None)).total_seconds() > SYSTEM_FRESH_S:
        sysp = None
    if sysp is None and live:
        sysp = next((p for p in reversed(points) if p.cpu_percent is not None), None)
    return schemas.ServerOut(
        id=s.id, name=s.name, ip=s.ip, url=s.url, type=s.server_type, status=s.status,
        lastSeen=last.ts if last else None,
        uptime=rep.overall_uptime if rep else 100.0,
        latency=round(last.response_time_ms or 0) if live else 0,
        err4xx=round(sum(p.error_4xx for p in points) / req * 100, 2),
        err5xx=round(sum(p.error_5xx for p in points) / req * 100, 2),
        cpu=round(sysp.cpu_percent) if sysp else 0,
        ram=round(sysp.ram_percent or 0) if sysp else 0,
        environment=s.environment or "prod", tags=split_tags(s.tags),
        agentStatus=agent_status(s), agentLastSeen=s.agent_last_seen,
        sslExpiresAt=s.ssl_expires_at,
        sslDaysLeft=int((s.ssl_expires_at - datetime.now()).total_seconds() // 86400) if s.ssl_expires_at else None,
    )


def config_out(c: ServerConfig) -> schemas.ConfigOut:
    return schemas.ConfigOut(maxLatency=c.max_latency_ms, maxErrorRate=c.max_error_rate, slaTarget=c.sla_target,
                             checkInterval=c.check_interval_s, telegram=c.notify_telegram, email=c.notify_email,
                             expectedCodes=c.expected_codes or "200-399", keyword=c.keyword,
                             timeout=c.timeout_s or 10, retriesBeforeDown=c.retries_before_down or 1,
                             maxCpu=c.max_cpu_percent or 90, maxRam=c.max_ram_percent or 90,
                             anomalyDetection=c.anomaly_enabled is not False,
                             anomalySensitivity=c.anomaly_sensitivity or 3.0,
                             telegramChat=c.telegram_chat, alertEmail=c.alert_email)


def apply_config(c: ServerConfig, data: schemas.ConfigIn) -> None:
    c.max_latency_ms, c.max_error_rate, c.sla_target = data.maxLatency, data.maxErrorRate, data.slaTarget
    c.check_interval_s, c.notify_telegram, c.notify_email = data.checkInterval, data.telegram, data.email
    c.expected_codes = data.expectedCodes.replace(" ", "")
    c.keyword = (data.keyword or "").strip() or None
    c.timeout_s, c.retries_before_down = data.timeout, data.retriesBeforeDown
    c.max_cpu_percent, c.max_ram_percent = data.maxCpu, data.maxRam
    c.anomaly_enabled, c.anomaly_sensitivity = data.anomalyDetection, data.anomalySensitivity
    c.telegram_chat = (data.telegramChat or "").strip() or None
    c.alert_email = (data.alertEmail or "").strip().lower() or None


def metric_out(p: MetricPoint) -> schemas.MetricOut:
    return schemas.MetricOut(
        timestamp=p.ts, label=p.ts.strftime("%H:%M"),
        responseTimeMs=round(p.response_time_ms or 0) if p.is_available else 0,
        errorCount=p.error_4xx + p.error_5xx,
        activeConnections=p.active_connections or 0, available=p.is_available,
    )


def report_out(db: Session, r: ReliabilityReport) -> schemas.ReportOut:
    ctl = ReliabilityController(db)
    avg, p95 = ctl.latency_stats(r.server_id)
    n = len(ctl.incidents_in_period(r.server_id, r.created_at - timedelta(hours=r.period_hours), r.created_at + timedelta(days=1)))
    return schemas.ReportOut(
        id=r.id, serverId=r.server_id, createdAt=r.created_at, periodHours=r.period_hours,
        uptime=r.overall_uptime, mtbf=r.mtbf_hours, mttr=r.mttr_minutes, incidents=n,
        errorRate=r.error_rate, avgLatency=avg, p95Latency=p95, slaCompliant=r.sla_compliant,
    )


def _duration(i: Incident) -> str:
    if i.ended_at is None:
        return "триває"
    m = round((i.ended_at - i.started_at).total_seconds() / 60)
    return f"{m} хв" if m < 60 else f"{m // 60} год {m % 60} хв"


def incident_out(i: Incident) -> schemas.IncidentOut:
    return schemas.IncidentOut(id=i.id, serverId=i.server_id, start=i.started_at.strftime(DT),
                               end=i.ended_at.strftime(DT) if i.ended_at else None,
                               duration=_duration(i), cause=i.cause, severity=i.severity)


def alert_out(a: AlertNotification) -> schemas.AlertOut:
    return schemas.AlertOut(id=a.id, serverId=a.server_id, severity=a.severity, message=a.message,
                            channel=a.channel, time=a.created_at.strftime("%H:%M"), sent=a.is_sent,
                            status=a.status or ("sent" if a.is_sent else "queued"), error=a.error)


def log_out(e: LogEntry) -> schemas.LogEntryOut:
    return schemas.LogEntryOut(id=e.id, ts=e.ts, ip=e.client_ip, method=e.method, path=e.path, status=e.status,
                               bytes=e.bytes_sent, responseTimeMs=e.response_time_ms, userAgent=e.user_agent, raw=e.raw)
