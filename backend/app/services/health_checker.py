import asyncio
import logging
import socket
import ssl
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx
from sqlalchemy import select

from app.database import SessionLocal
from app.models import MetricPoint, Server, ServerConfig
from app.services.alert_service import AlertService

log = logging.getLogger("uptimeguard.health")
USER_AGENT = "UptimeGuard-HealthCheck/0.3"
SSL_RECHECK_S = 6 * 3600

_last_check: dict[str, float] = {}
_last_ssl: dict[str, float] = {}
_ssl_level: dict[str, str] = {}


@dataclass
class CheckResult:
    ok: bool
    status_code: int | None = None
    latency_ms: float | None = None
    server_header: str | None = None
    error: str | None = None


def normalize_url(url: str) -> str:
    url = url.strip()
    return url if url.lower().startswith(("http://", "https://")) else f"https://{url}"


def suggested_name(url: str) -> str:
    host = urlparse(url).hostname or url
    return host[4:] if host.startswith("www.") else host


def detect_type(server_header: str | None) -> str:
    h = (server_header or "").lower()
    if "nginx" in h or "openresty" in h:
        return "Nginx"
    if "apache" in h:
        return "Apache"
    if "iis" in h:
        return "IIS"
    return "Other"


def code_matches(code: int, spec: str) -> bool:
    for part in (spec or "200-399").split(","):
        part = part.strip()
        if "-" in part:
            lo, hi = (int(x) for x in part.split("-", 1))
            if lo <= code <= hi:
                return True
        elif part and code == int(part):
            return True
    return False


def _explain(e: Exception, timeout: float) -> str:
    text = str(e).lower()
    if isinstance(e, httpx.TimeoutException):
        return f"Тайм-аут: сервер не відповів за {timeout:g} с"
    if isinstance(e, httpx.ConnectError):
        if "getaddrinfo" in text or "name or service" in text or "11001" in text or "nodename" in text:
            return "Домен не знайдено (перевірте адресу)"
        if "ssl" in text or "certificate" in text:
            return "Помилка SSL-сертифіката"
        return "З'єднання відхилено: на цьому порту ніхто не слухає"
    if isinstance(e, httpx.UnsupportedProtocol):
        return "Адреса має починатися з http:// або https://"
    if isinstance(e, httpx.TooManyRedirects):
        return "Забагато перенаправлень"
    return f"Помилка з'єднання ({e.__class__.__name__})"


async def run_check(client: httpx.AsyncClient, url: str, expected_codes: str = "200-399",
                    keyword: str | None = None, timeout: float = 10) -> CheckResult:
    start = time.perf_counter()
    try:
        r = await client.get(url, timeout=timeout)
    except httpx.HTTPError as e:
        return CheckResult(False, error=_explain(e, timeout))
    ms = round((time.perf_counter() - start) * 1000, 1)
    res = CheckResult(True, r.status_code, ms, r.headers.get("server"))
    if not code_matches(r.status_code, expected_codes):
        res.ok = False
        hint = " — потрібна автентифікація" if r.status_code in (401, 403) else ""
        res.error = f"Отримано код {r.status_code}, очікувався {expected_codes}{hint}"
    elif keyword and keyword not in r.text:
        res.ok = False
        res.error = f"У відповіді немає ключового слова «{keyword}»"
    return res


def ssl_info(url: str, timeout: float = 5) -> datetime | None:
    u = urlparse(url)
    if u.scheme != "https" or not u.hostname:
        return None
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    try:
        with socket.create_connection((u.hostname, u.port or 443), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=u.hostname) as tls:
                der = tls.getpeercert(binary_form=True)
    except OSError:
        return None
    exp = _der_not_after(der) if der else None
    return exp.astimezone().replace(tzinfo=None) if exp else None


def _der_not_after(der: bytes) -> datetime | None:
    dates = []
    i = 0
    while i < len(der) - 2 and len(dates) < 2:
        tag, ln = der[i], der[i + 1]
        if tag in (0x17, 0x18) and ln in (13, 15):
            raw = der[i + 2:i + 2 + ln].decode("ascii", "ignore")
            try:
                fmt = "%y%m%d%H%M%SZ" if tag == 0x17 else "%Y%m%d%H%M%SZ"
                dates.append(datetime.strptime(raw, fmt).replace(tzinfo=timezone.utc))
                i += 2 + ln
                continue
            except ValueError:
                pass
        i += 1
    return dates[1] if len(dates) == 2 else None


def days_left(expires: datetime | None) -> int | None:
    if expires is None:
        return None
    return int((expires - datetime.now()).total_seconds() // 86400)


def _due_servers() -> list[tuple[str, str, str, str | None, int]]:
    now = time.monotonic()
    with SessionLocal() as db:
        rows = db.execute(select(Server.id, Server.url, ServerConfig.check_interval_s, ServerConfig.expected_codes,
                                 ServerConfig.keyword, ServerConfig.timeout_s)
                          .join(ServerConfig, ServerConfig.server_id == Server.id, isouter=True)
                          .where(Server.url.is_not(None), Server.url != "")).all()
    due = []
    for sid, url, interval, codes, keyword, timeout in rows:
        if now - _last_check.get(sid, 0) >= (interval or 60):
            _last_check[sid] = now
            due.append((sid, url, codes or "200-399", keyword, timeout or 10))
    return due


def _save(sid: str, res: CheckResult) -> None:
    with SessionLocal() as db:
        server = db.get(Server, sid)
        if server is None:
            return
        cfg = db.get(ServerConfig, sid)
        retries = cfg.retries_before_down if cfg else 1
        if res.ok:
            server.failed_checks = 0
        else:
            server.failed_checks = (server.failed_checks or 0) + 1
            if server.failed_checks < retries:
                db.commit()
                return
        p = MetricPoint(server_id=sid, ts=datetime.now(), response_time_ms=res.latency_ms if res.ok else None,
                        requests_total=0, error_5xx=1 if res.status_code and res.status_code >= 500 else 0,
                        is_available=res.ok)
        db.add(p)
        db.commit()
        AlertService(db).check(p, cause=res.error)


def _save_ssl(sid: str, expires: datetime | None) -> None:
    with SessionLocal() as db:
        server = db.get(Server, sid)
        if server is None:
            return
        server.ssl_expires_at = expires
        db.commit()
        if expires is not None:
            _ssl_level[sid] = AlertService(db).check_ssl(server, days_left(expires), _ssl_level.get(sid))


async def check_once(client: httpx.AsyncClient) -> int:
    due = await asyncio.to_thread(_due_servers)
    results = await asyncio.gather(*(run_check(client, url, codes, kw, t) for _, url, codes, kw, t in due))
    for (sid, url, *_), res in zip(due, results):
        await asyncio.to_thread(_save, sid, res)
        if url.startswith("https://") and time.monotonic() - _last_ssl.get(sid, 0) >= SSL_RECHECK_S:
            _last_ssl[sid] = time.monotonic()
            await asyncio.to_thread(_save_ssl, sid, await asyncio.to_thread(ssl_info, url))
    return len(due)


def make_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(follow_redirects=True, headers={"User-Agent": USER_AGENT})


async def run_forever() -> None:
    async with make_client() as client:
        while True:
            try:
                await check_once(client)
            except Exception:
                log.exception("health-check loop")
            await asyncio.sleep(10)
