from collections import deque
from dataclasses import dataclass
from math import sqrt

WINDOW = 30
MIN_HISTORY = 10
CONSECUTIVE = 2
DEFAULT_SENSITIVITY = 3.0
ANOMALY_Z_FOR_HISTORY = 3.0
ADAPT_AFTER = WINDOW // 2

REL_FLOOR = 0.05
METRICS = {
    "latency": {"title": "latency", "unit": " мс", "floor": 5.0},
    "error_rate": {"title": "error rate", "unit": " %", "floor": 0.5},
    "cpu": {"title": "CPU", "unit": " %", "floor": 2.0},
    "ram": {"title": "RAM", "unit": " %", "floor": 2.0},
}


@dataclass
class Score:
    value: float
    mean: float
    z: float


def scores(values: list[float | None], metric: str, window: int = WINDOW) -> list[Score | None]:
    floor = METRICS[metric]["floor"]
    hist: deque[float] = deque(maxlen=window)
    run: list[float] = []
    out: list[Score | None] = []
    for v in values:
        s = None
        if v is not None:
            if len(hist) >= MIN_HISTORY:
                n = len(hist)
                mean = sum(hist) / n
                sd = sqrt(sum((h - mean) ** 2 for h in hist) / n)
                sd = max(sd, abs(mean) * REL_FLOOR, floor)
                s = Score(v, mean, (v - mean) / sd)
            if s is not None and s.z >= ANOMALY_Z_FOR_HISTORY:
                run.append(v)
                if len(run) >= ADAPT_AFTER:
                    hist.extend(run)
                    run = []
            else:
                hist.extend(run)
                run = []
                hist.append(v)
        out.append(s)
    return out


def flags(values: list[float | None], metric: str, sensitivity: float = DEFAULT_SENSITIVITY) -> list[bool]:
    return [s is not None and s.z >= sensitivity for s in scores(values, metric)]


def series_started(values: list[float | None], metric: str, sensitivity: float = DEFAULT_SENSITIVITY,
                   consecutive: int = CONSECUTIVE) -> Score | None:
    sc = [s for s in scores(values, metric) if s is not None]
    if len(sc) < consecutive:
        return None
    tail = sc[-consecutive:]
    if not all(s.z >= sensitivity for s in tail):
        return None
    before = sc[-consecutive - 1] if len(sc) > consecutive else None
    if before is not None and before.z >= sensitivity:
        return None
    return tail[-1]


def describe(metric: str, s: Score, server_id: str) -> str:
    m = METRICS[metric]
    fmt = (lambda x: f"{x:.0f}") if metric == "latency" else (lambda x: f"{x:.1f}".replace(".", ","))
    z = f"{s.z:.1f}".replace(".", ",")
    return (f"Аномалія: {server_id}: {m['title']} {fmt(s.value)}{m['unit']} — незвично для сервера "
            f"(зазвичай ≈ {fmt(s.mean)}{m['unit']}, z = {z})")


def latency_of(p) -> float | None:
    return float(p.response_time_ms) if p.is_available and p.response_time_ms else None


def error_rate_of(p) -> float | None:
    return (p.error_4xx + p.error_5xx) / p.requests_total * 100 if p.requests_total else None


def cpu_of(p) -> float | None:
    return float(p.cpu_percent) if p.cpu_percent is not None else None


def ram_of(p) -> float | None:
    return float(p.ram_percent) if p.ram_percent is not None else None


CHECK_METRICS = (("latency", latency_of), ("error_rate", error_rate_of))
SYSTEM_METRICS = (("cpu", cpu_of), ("ram", ram_of))
