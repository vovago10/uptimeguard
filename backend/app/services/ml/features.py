from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MetricPoint

FEATURES = ("latency", "rps", "error_rate", "share_4xx", "cpu", "ram")
TITLES = {"latency": "latency", "rps": "запитів/с", "error_rate": "error rate", "share_4xx": "частка 4xx",
          "cpu": "CPU", "ram": "RAM"}
UNITS = {"latency": " мс", "rps": "", "error_rate": " %", "share_4xx": " %", "cpu": " %", "ram": " %"}


@dataclass
class Frame:
    ts: list[datetime]
    X: np.ndarray
    present: list[str]


def minute(ts: datetime) -> datetime:
    return ts.replace(second=0, microsecond=0)


def build(points: list, start: datetime | None = None, end: datetime | None = None) -> Frame:
    if not points:
        return Frame([], np.empty((0, len(FEATURES))), [])
    start = minute(start or min(p.ts for p in points))
    end = minute(end or max(p.ts for p in points))
    n = int((end - start).total_seconds() // 60) + 1
    acc = {f: [[] for _ in range(n)] for f in ("latency", "cpu", "ram")}
    req = np.zeros(n); e4 = np.zeros(n); e5 = np.zeros(n); has_req = np.zeros(n, bool)
    for p in points:
        i = int((minute(p.ts) - start).total_seconds() // 60)
        if not 0 <= i < n:
            continue
        if p.kind == "system":
            if p.cpu_percent is not None: acc["cpu"][i].append(float(p.cpu_percent))
            if p.ram_percent is not None: acc["ram"][i].append(float(p.ram_percent))
        elif p.requests_total:
            req[i] += p.requests_total; e4[i] += p.error_4xx; e5[i] += p.error_5xx; has_req[i] = True
        elif p.is_available and p.response_time_ms:
            acc["latency"][i].append(float(p.response_time_ms))
    X = np.full((n, len(FEATURES)), np.nan)
    for j, f in enumerate(FEATURES):
        if f in acc:
            X[:, j] = [np.mean(v) if v else np.nan for v in acc[f]]
    with np.errstate(divide="ignore", invalid="ignore"):
        X[:, FEATURES.index("rps")] = np.where(has_req, req / 60.0, np.nan)
        X[:, FEATURES.index("error_rate")] = np.where(has_req & (req > 0), (e4 + e5) / req * 100, np.nan)
        X[:, FEATURES.index("share_4xx")] = np.where(has_req & (req > 0), e4 / req * 100, np.nan)
    present = [f for j, f in enumerate(FEATURES) if not np.all(np.isnan(X[:, j]))]
    for j in range(X.shape[1]):
        last, age = np.nan, 0
        for i in range(n):
            if np.isnan(X[i, j]):
                age += 1
                if age <= 10: X[i, j] = last
            else:
                last, age = X[i, j], 0
    return Frame([start + timedelta(minutes=i) for i in range(n)], X, present)


def load(db: Session, server_id: str, hours: int = 24, now: datetime | None = None) -> Frame:
    now = now or datetime.now()
    pts = db.scalars(select(MetricPoint).where(MetricPoint.server_id == server_id,
                                               MetricPoint.ts > now - timedelta(hours=hours),
                                               MetricPoint.ts <= now)).all()
    return build(list(pts), now - timedelta(hours=hours) if pts else None, now if pts else None)


def complete_rows(frame: Frame) -> tuple[np.ndarray, list[int], list[str]]:
    cols = [FEATURES.index(f) for f in frame.present]
    if not cols:
        return np.empty((0, 0)), [], []
    sub = frame.X[:, cols]
    ok = ~np.isnan(sub).any(axis=1)
    return sub[ok], list(np.nonzero(ok)[0]), frame.present
