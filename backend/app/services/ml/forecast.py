from dataclasses import dataclass

import numpy as np
from sklearn.linear_model import HuberRegressor
from sklearn.metrics import r2_score

from app.services.ml.features import FEATURES

WINDOW_MIN = 30
MIN_POINTS = 12
MIN_R2 = 0.6
HORIZON_MIN = 60
METRICS = ("latency", "error_rate", "cpu", "ram")


@dataclass
class Forecast:
    metric: str
    current: float
    p15: float
    p30: float
    p60: float
    slope_per_min: float
    r2: float
    threshold: float
    eta_min: int | None


def fit(values: np.ndarray, threshold: float, metric: str) -> Forecast | None:
    t = np.arange(len(values), dtype=float)
    ok = ~np.isnan(values)
    if ok.sum() < MIN_POINTS:
        return None
    t, y = t[ok], values[ok]
    if np.ptp(y) < 1e-9:
        b, a, r2 = 0.0, float(y[-1]), 1.0
    else:
        m = HuberRegressor(epsilon=1.5, max_iter=500).fit(t.reshape(-1, 1), y)
        b, a = float(m.coef_[0]), float(m.intercept_)
        r2 = float(r2_score(y, m.predict(t.reshape(-1, 1))))
    last_t = len(values) - 1
    now_fit = a + b * last_t
    current = float(y[-1])
    lo = 0.0
    hi = 100.0 if metric in ("cpu", "ram", "error_rate") else None
    clamp = (lambda v: max(lo, min(hi, v))) if hi else (lambda v: max(lo, v))
    p = {h: clamp(now_fit + b * h) for h in (15, 30, 60)}
    eta = None
    if b > 0 and r2 >= MIN_R2 and current < threshold:
        minutes = (threshold - now_fit) / b
        if 0 < minutes <= HORIZON_MIN:
            eta = max(int(round(minutes)), 1)
    return Forecast(metric, round(current, 2), round(p[15], 2), round(p[30], 2), round(p[60], 2),
                    round(b, 3), round(max(r2, 0.0), 3), float(threshold), eta)


def thresholds(cfg) -> dict[str, float]:
    return {"latency": float(cfg.max_latency_ms), "error_rate": float(cfg.max_error_rate),
            "cpu": float(cfg.max_cpu_percent or 90), "ram": float(cfg.max_ram_percent or 90)}


def run(X: np.ndarray, present: list[str], cfg) -> list[Forecast]:
    th = thresholds(cfg)
    out = []
    for metric in METRICS:
        if metric not in present:
            continue
        f = fit(X[-WINDOW_MIN:, FEATURES.index(metric)], th[metric], metric)
        if f is not None:
            out.append(f)
    return out


TITLE = {"latency": ("latency", " мс", "{:.0f}"), "error_rate": ("error rate", " %", "{:.1f}"),
         "cpu": ("CPU", " %", "{:.0f}"), "ram": ("RAM", " %", "{:.0f}")}


def describe(server_id: str, f: Forecast) -> str:
    name, unit, fmt = TITLE[f.metric]
    th = fmt.format(f.threshold).replace(".", ",")
    cur = fmt.format(f.current).replace(".", ",")
    return (f"Прогноз: {server_id}: через ~{f.eta_min} хв {name} перевищить поріг {th}{unit} "
            f"(зараз {cur}{unit}, стійкий тренд, R² = {f.r2:.2f})".replace("R² = 0.", "R² = 0,").replace("R² = 1.", "R² = 1,"))
