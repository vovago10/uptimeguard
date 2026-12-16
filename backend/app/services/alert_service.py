import logging
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.services import anomaly, notifier
from app.models import AlertNotification, Incident, MetricPoint, Server, ServerConfig, User

log = logging.getLogger("uptimeguard.alerts")


class AlertService:
    def __init__(self, db: Session):
        self.db = db
        self._pending: list[AlertNotification] = []

    def _commit(self) -> None:
        self.db.commit()
        ids = [a.id for a in self._pending]
        self._pending = []
        notifier.dispatch(ids)

    def _create(self, server_id: str, severity: str, value: float, threshold: float, message: str, cfg: ServerConfig) -> int:
        server = self.db.get(Server, server_id)
        owner = self.db.get(User, server.owner_id) if server and server.owner_id else None
        telegram = cfg.notify_telegram or bool(owner and owner.telegram_chat)
        channels = [c for c, on in (("Telegram", telegram), ("Email", cfg.notify_email)) if on]
        for channel in channels:
            a = AlertNotification(server_id=server_id, severity=severity, trigger_value=value, threshold_value=threshold,
                                  message=message, channel=channel, is_sent=False, status=notifier.QUEUED)
            self.db.add(a)
            self._pending.append(a)
        return len(channels)

    ERR_WINDOW = timedelta(minutes=5)
    ERR_MIN_REQUESTS = 30

    def _window_error_rate(self, point: MetricPoint) -> float:
        since = point.ts - self.ERR_WINDOW
        rows = self.db.execute(select(func.coalesce(func.sum(MetricPoint.requests_total), 0),
                                      func.coalesce(func.sum(MetricPoint.error_4xx + MetricPoint.error_5xx), 0))
                               .where(MetricPoint.server_id == point.server_id, MetricPoint.kind == "check",
                                      MetricPoint.requests_total > 0, MetricPoint.ts > since,
                                      MetricPoint.ts <= point.ts)).one()
        total, errors = int(rows[0]), int(rows[1])
        if point.id is None and point.requests_total:
            total += point.requests_total
            errors += point.error_4xx + point.error_5xx
        return errors / total * 100 if total >= self.ERR_MIN_REQUESTS else 0.0

    def check(self, point: MetricPoint, cause: str | None = None) -> int:
        cfg = self.db.get(ServerConfig, point.server_id)
        server = self.db.get(Server, point.server_id)
        if cfg is None or server is None:
            return 0
        old = server.status
        reasons: list[tuple[float, float, str]] = []
        if not point.is_available:
            new = "down"
        else:
            err = self._window_error_rate(point)
            if point.response_time_ms and point.response_time_ms > cfg.max_latency_ms:
                reasons.append((point.response_time_ms, cfg.max_latency_ms,
                                f"{server.id}: latency {point.response_time_ms:.0f} мс перевищує поріг {cfg.max_latency_ms} мс"))
            if err > cfg.max_error_rate:
                reasons.append((round(err, 2), cfg.max_error_rate,
                                f"{server.id}: error rate {err:.2f} % перевищує поріг {cfg.max_error_rate} %".replace(".", ",")))
            new = "warning" if reasons else "up"

        created = 0
        if new != old:
            if new == "down":
                why = f": {cause}" if cause else ""
                created += self._create(server.id, "CRITICAL", 0, 0, f"{server.id} ({server.name}) недоступний (Down){why}"[:500], cfg)
                self.db.add(Incident(server_id=server.id, started_at=point.ts, severity="CRITICAL",
                                     cause=(cause or "Сервер не відповідає на health-check")[:255]))
            elif new == "warning":
                for value, threshold, msg in reasons:
                    created += self._create(server.id, "WARNING", value, threshold, msg, cfg)
            if old == "down":
                for inc in self.db.scalars(select(Incident).where(Incident.server_id == server.id,
                                                                   Incident.ended_at.is_(None))).all():
                    inc.ended_at = point.ts
                if new == "up":
                    created += self._create(server.id, "WARNING", 0, 0, f"{server.id} ({server.name}) знову доступний", cfg)
            server.status = new
        if point.is_available:
            created += self.check_anomaly(point, cfg)
        self._commit()
        return created

    LOAD_CRITICAL = 95

    def _load_level(self, value: float | None, threshold: int) -> int:
        if value is None:
            return 0
        return 2 if value >= max(self.LOAD_CRITICAL, threshold) else 1 if value > threshold else 0

    def check_load(self, point: MetricPoint) -> int:
        cfg = self.db.get(ServerConfig, point.server_id)
        server = self.db.get(Server, point.server_id)
        if cfg is None or server is None:
            return 0
        n = max(cfg.retries_before_down or 1, 1)
        last = self.db.scalars(select(MetricPoint).where(MetricPoint.server_id == point.server_id,
                                                         MetricPoint.kind == "system")
                               .order_by(MetricPoint.ts.desc(), MetricPoint.id.desc()).limit(n + 1)).all()
        if len(last) < n:
            return 0
        created = 0
        for name, attr, threshold in (("CPU", "cpu_percent", cfg.max_cpu_percent or 90),
                                      ("RAM", "ram_percent", cfg.max_ram_percent or 90)):
            levels = [self._load_level(getattr(p, attr), threshold) for p in last]
            now_level = min(levels[:n])
            before = min(levels[1:n + 1]) if len(levels) > n else 0
            if now_level > before:
                value = getattr(last[0], attr)
                severity = "CRITICAL" if now_level == 2 else "WARNING"
                msg = f"{server.id}: {name} {value:.0f} % вище порогу {threshold} % ({n} вимір. поспіль)"
                created += self._create(server.id, severity, value, threshold, msg, cfg)
        created += self.check_anomaly(point, cfg)
        self._commit()
        return created

    def check_anomaly(self, point: MetricPoint, cfg: ServerConfig) -> int:
        if cfg.anomaly_enabled is False:
            return 0
        system = point.kind == "system"
        need = anomaly.WINDOW + anomaly.CONSECUTIVE + 1
        q = select(MetricPoint).where(MetricPoint.server_id == point.server_id,
                                      (MetricPoint.kind == "system") if system else (MetricPoint.kind != "system"))
        hist = list(reversed(self.db.scalars(q.order_by(MetricPoint.ts.desc(), MetricPoint.id.desc()).limit(need)).all()))
        created = 0
        for metric, get in (anomaly.SYSTEM_METRICS if system else anomaly.CHECK_METRICS):
            if get(point) is None:
                continue
            hit = anomaly.series_started([get(p) for p in hist], metric, cfg.anomaly_sensitivity or anomaly.DEFAULT_SENSITIVITY)
            if hit is not None:
                created += self._create(point.server_id, "WARNING", round(hit.value, 2), round(hit.mean, 2),
                                        anomaly.describe(metric, hit, point.server_id), cfg)
        return created

    def check_ssl(self, server: Server, days_left: int, previous_level: str | None) -> str:
        level = "critical" if days_left < 0 else "warning" if days_left < 14 else "ok"
        cfg = self.db.get(ServerConfig, server.id)
        if cfg is not None and level != previous_level and level != "ok":
            if level == "critical":
                msg = f"{server.id}: SSL-сертифікат прострочено ({-days_left} дн. тому)"
            else:
                msg = f"{server.id}: SSL-сертифікат закінчується через {days_left} дн."
            self._create(server.id, level.upper(), days_left, 14, msg, cfg)
            self._commit()
        return level
