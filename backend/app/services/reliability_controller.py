from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Incident, MetricPoint, ReliabilityReport, ServerConfig


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = (len(s) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


class ReliabilityController:
    def __init__(self, db: Session):
        self.db = db

    def incidents_in_period(self, server_id: str, start: datetime, end: datetime) -> list[Incident]:
        rows = self.db.scalars(select(Incident).where(Incident.server_id == server_id)).all()
        return [i for i in rows if i.started_at < end and (i.ended_at or end) > start]

    def recent_points(self, server_id: str, limit: int = 24) -> list[MetricPoint]:
        rows = self.db.scalars(
            select(MetricPoint).where(MetricPoint.server_id == server_id, MetricPoint.kind != "system")
            .order_by(MetricPoint.ts.desc()).limit(limit)
        ).all()
        return list(reversed(rows))

    @staticmethod
    def downtime_minutes(incidents: list[Incident], start: datetime, end: datetime) -> float:
        total = 0.0
        for i in incidents:
            if i.severity != "CRITICAL":
                continue
            a, b = max(i.started_at, start), min(i.ended_at or end, end)
            total += max((b - a).total_seconds() / 60, 0)
        return total

    @staticmethod
    def mttr_minutes(incidents: list[Incident]) -> float | None:
        done = [(i.ended_at - i.started_at).total_seconds() / 60 for i in incidents if i.ended_at]
        return round(sum(done) / len(done), 1) if done else None

    @staticmethod
    def error_rate(points: list[MetricPoint]) -> float:
        req = sum(p.requests_total for p in points)
        err = sum(p.error_4xx + p.error_5xx for p in points)
        return round(err / req * 100, 2) if req else 0.0

    def latency_stats(self, server_id: str) -> tuple[int, int]:
        vals = [p.response_time_ms for p in self.recent_points(server_id) if p.is_available and p.response_time_ms]
        if not vals:
            return 0, 0
        return round(sum(vals) / len(vals)), round(percentile(vals, 95))

    def generate_report(self, server_id: str, period_hours: int = 720, user_id: int | None = None) -> ReliabilityReport:
        end = datetime.now()
        start = end - timedelta(hours=period_hours)
        incidents = self.incidents_in_period(server_id, start, end)
        failures = [i for i in incidents if i.severity == "CRITICAL"] or incidents

        period_min = period_hours * 60
        down = self.downtime_minutes(incidents, start, end)
        uptime = round((period_min - down) / period_min * 100, 3)
        mtbf = round((period_min - down) / 60 / len(failures), 1) if failures else float(period_hours)

        points = self.db.scalars(
            select(MetricPoint).where(MetricPoint.server_id == server_id, MetricPoint.ts >= start,
                                      MetricPoint.kind != "system")
        ).all()
        config = self.db.get(ServerConfig, server_id)
        sla = config.sla_target if config else 99.9

        report = ReliabilityReport(
            server_id=server_id,
            period_hours=period_hours,
            overall_uptime=uptime,
            mtbf_hours=mtbf,
            mttr_minutes=self.mttr_minutes(incidents),
            error_rate=self.error_rate(points),
            sla_compliant=uptime >= sla,
            created_by=user_id,
        )
        self.db.add(report)
        self.db.commit()
        return report
