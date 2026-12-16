from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import Base, SessionLocal, engine
from app.models import AlertNotification, Incident, LogEntry, MetricPoint, ReliabilityReport, Server, ServerConfig, User
from app.security import hash_password

META = {"SRV-WEB-01": ("prod", "сайт,frontend"), "SRV-WEB-02": ("prod", "api,gateway"),
        "SRV-WEB-03": ("stage", "кабінет"), "SRV-WEB-04": ("prod", "портал,windows")}

SERVERS = [
    ("SRV-WEB-01", "Основний сайт", "10.0.0.15", "Nginx", "up", 182, 1.2, 0.08, 41, 63),
    ("SRV-WEB-02", "API-шлюз", "10.0.0.16", "Nginx", "warning", 486, 2.7, 0.9, 78, 81),
    ("SRV-WEB-03", "Особистий кабінет", "10.0.0.21", "Apache", "up", 240, 0.9, 0.12, 35, 52),
    ("SRV-WEB-04", "Корпоративний портал", "10.0.0.30", "IIS", "down", 220, 0.4, 12.4, 55, 70),
]
CONFIGS = {
    "SRV-WEB-01": (300, 1.0, 99.9, 60, True, True),
    "SRV-WEB-02": (400, 1.0, 99.5, 30, True, False),
    "SRV-WEB-03": (350, 1.5, 99.5, 60, False, True),
    "SRV-WEB-04": (500, 2.0, 99.0, 120, True, True),
}
REPORTS = {
    "SRV-WEB-01": (99.95, 240, 6, 0.31, True),
    "SRV-WEB-02": (99.41, 144, 21, 1.12, False),
    "SRV-WEB-03": (99.87, 360, 18, 0.42, True),
    "SRV-WEB-04": (97.12, 96, 74, 3.80, False),
}
INCIDENTS = [
    ("SRV-WEB-04", "2026-12-12 03:12", None, "Сервер не відповідає (timeout), 503", "CRITICAL"),
    ("SRV-WEB-02", "2026-12-11 15:40", "2026-12-11 16:05", "Latency 1020 мс > порогу 400 мс", "WARNING"),
    ("SRV-WEB-01", "2026-12-08 22:10", "2026-12-08 22:16", "Перезапуск Nginx після оновлення", "WARNING"),
    ("SRV-WEB-03", "2026-12-05 09:31", "2026-12-05 09:49", "HTTP 5xx 4,1 % > порогу 1,5 %", "CRITICAL"),
    ("SRV-WEB-02", "2026-12-02 11:02", "2026-12-02 11:14", "CPU 98 %, черга запитів", "WARNING"),
]
OWNERS = {"SRV-WEB-01": 1, "SRV-WEB-02": 1, "SRV-WEB-03": 2, "SRV-WEB-04": 2}
DEMO_KEYS = {"SRV-WEB-01": "demo-key-srv-web-01", "SRV-WEB-02": "demo-key-srv-web-02",
             "SRV-WEB-03": "demo-key-srv-web-03", "SRV-WEB-04": "demo-key-srv-web-04",
             "SRV-LOCAL": "demo-key-srv-local"}
PATHS = ["/", "/index.html", "/api/users", "/api/orders", "/login", "/static/app.js", "/static/style.css",
         "/api/products?page=2", "/favicon.ico", "/admin", "/api/health", "/robots.txt"]
IPS = ["185.12.40.7", "91.204.16.33", "46.211.5.120", "10.0.0.5", "176.36.102.9", "93.170.44.18"]
AGENTS = ["Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0", "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1) Safari/604.1",
          "curl/8.9.1", "Googlebot/2.1 (+http://www.google.com/bot.html)", "python-requests/2.32"]
ALERTS = [
    ("SRV-WEB-04", "CRITICAL", 12.4, 2.0, "SRV-WEB-04 недоступний (Down/Unreachable) понад 3 год", "Telegram", True, (3, 15)),
    ("SRV-WEB-02", "WARNING", 486, 400, "Latency 486 мс перевищує поріг 400 мс", "Telegram", True, (6, 40)),
    ("SRV-WEB-02", "WARNING", 0.9, 1.0, "HTTP 5xx 0,9 % — наближення до порогу 1 %", "Email", False, (6, 42)),
]


def seeded(seed: int):
    s = seed

    def rnd() -> float:
        nonlocal s
        s = (s * 9301 + 49297) % 233280
        return s / 233280

    return rnd


def metric_points(server, hours: int = 24) -> list[MetricPoint]:
    sid, _, _, _, status, latency, e4, e5, cpu, ram = server
    rnd = seeded(ord(sid[-1]) * 97)
    now = datetime.now().replace(minute=0, second=0, microsecond=0)
    points = []
    for i in range(hours):
        down = status == "down" and i >= hours - 3
        spike = status == "warning" and i in (15, 16)
        lat = round(latency * (0.75 + rnd() * 0.5) * (2.1 if spike else 1))
        req = 0 if down else round(18000 + rnd() * 6000)
        points.append(MetricPoint(
            server_id=sid, ts=now - timedelta(hours=hours - 1 - i),
            response_time_ms=None if down else lat, requests_total=req,
            error_4xx=round(req * e4 / 100 * (0.8 + rnd() * 0.4)),
            error_5xx=120 if down else round(req * e5 / 100 * (0.8 + rnd() * 0.4) * (3 if spike else 1)),
            active_connections=0 if down else round(150 + rnd() * 300),
            cpu_percent=None if down else round(cpu + (rnd() - 0.5) * 10, 1),
            ram_percent=None if down else round(ram + (rnd() - 0.5) * 6, 1),
            is_available=not down,
        ))
    return points


def log_entries(server, n: int = 120) -> list[LogEntry]:
    sid, _, _, _, status, latency, e4, e5, *_ = server
    rnd = seeded(ord(sid[-1]) * 31 + 7)
    now = datetime.now()
    out = []
    for i in range(n):
        ts = now - timedelta(minutes=round((n - i) * 24 * 60 / n + rnd() * 5))
        down = status == "down" and ts > now - timedelta(hours=3)
        x = rnd() * 100
        code = 503 if down else (500 if x < e5 * 2 else 404 if x < e5 * 2 + e4 * 2 else 304 if x > 92 else 200)
        path, ip, ua = PATHS[int(rnd() * len(PATHS))], IPS[int(rnd() * len(IPS))], AGENTS[int(rnd() * len(AGENTS))]
        method = "POST" if path.startswith("/api/orders") and rnd() > 0.5 else "GET"
        size = 0 if code in (304, 503) else round(200 + rnd() * 9000)
        rt = round((latency * (0.5 + rnd())) / 1000, 3) if not down else 30.0
        raw = (f'{ip} - - [{ts.astimezone().strftime("%d/%b/%Y:%H:%M:%S %z")}] "{method} {path} HTTP/1.1" '
               f'{code} {size} "-" "{ua}" {rt:.3f}')
        out.append(LogEntry(server_id=sid, ts=ts.replace(microsecond=0), client_ip=ip, method=method, path=path,
                            status=code, bytes_sent=size, response_time_ms=rt * 1000, user_agent=ua, raw=raw))
    return out


def seed(db: Session) -> None:
    dt = lambda s: datetime.strptime(s, "%Y-%m-%d %H:%M") if s else None  # noqa: E731
    db.add_all([
        User(email="admin@uptimeguard.local", full_name="Інженер з моніторингу",
             password_hash=hash_password("admin123"), role="devops"),
        User(email="devops@uptimeguard.local", full_name="DevOps-інженер",
             password_hash=hash_password("devops123"), role="devops"),
    ])
    db.flush()
    for s in SERVERS:
        env, tags = META[s[0]]
        db.add(Server(id=s[0], name=s[1], ip=s[2], server_type=s[3], status=s[4], owner_id=OWNERS[s[0]],
                      api_key=DEMO_KEYS[s[0]], environment=env, tags=tags, failed_checks=0))
    db.add(Server(id="SRV-LOCAL", name="UptimeGuard API (локально)", ip="localhost", url="http://localhost:8000/api/health",
                  server_type="Other", status="up", owner_id=1, api_key=DEMO_KEYS["SRV-LOCAL"],
                  environment="dev", tags="api,local", failed_checks=0))
    db.flush()
    db.add(ServerConfig(server_id="SRV-LOCAL", max_latency_ms=300, max_error_rate=1.0, sla_target=99.9,
                        check_interval_s=60, notify_telegram=False, notify_email=True, updated_by=1,
                        expected_codes="200", keyword="ok", timeout_s=5, retries_before_down=2))
    for sid, (lat, err, sla, interval, tg, mail) in CONFIGS.items():
        db.add(ServerConfig(server_id=sid, max_latency_ms=lat, max_error_rate=err, sla_target=sla,
                            check_interval_s=interval, notify_telegram=tg, notify_email=mail, updated_by=2,
                            expected_codes="200-399", timeout_s=10, retries_before_down=2))
    for sid, (up, mtbf, mttr, err, ok) in REPORTS.items():
        db.add(ReliabilityReport(server_id=sid, period_hours=720, overall_uptime=up, mtbf_hours=mtbf,
                                 mttr_minutes=mttr, error_rate=err, sla_compliant=ok, created_by=1))
    for s in SERVERS:
        db.add_all(metric_points(s))
        db.add_all(log_entries(s))
    for sid, start, end, cause, sev in INCIDENTS:
        db.add(Incident(server_id=sid, started_at=dt(start), ended_at=dt(end), cause=cause, severity=sev))
    today = datetime.now()
    for sid, sev, val, thr, msg, ch, sent, (h, m) in ALERTS:
        db.add(AlertNotification(server_id=sid, severity=sev, trigger_value=val, threshold_value=thr, message=msg,
                                 channel=ch, is_sent=sent, status="sent" if sent else "not_configured", created_at=today.replace(hour=h, minute=m, second=0)))
    db.commit()


def seed_if_empty() -> bool:
    with SessionLocal() as db:
        if db.scalars(select(Server).limit(1)).first() is not None:
            return False
        seed(db)
        return True


if __name__ == "__main__":
    Base.metadata.create_all(engine)
    print("Демо-дані додано" if seed_if_empty() else "У БД вже є дані — нічого не змінено")
