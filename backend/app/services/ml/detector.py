from dataclasses import dataclass, field
from datetime import datetime

import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.decomposition import PCA
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import RobustScaler

from app.services.ml.features import TITLES, UNITS

MIN_ROWS = 120
TRAIN_ROWS = 24 * 60
RETRAIN_EVERY_S = 600
QUANTILE = 0.995
MIN_THRESHOLD = 0.62
CONSECUTIVE = 2


@dataclass
class Model:
    features: list[str]
    forest: IsolationForest
    scaler: object
    threshold: float
    trained_at: datetime
    n_rows: int
    median: np.ndarray = field(repr=False)
    spread: np.ndarray = field(repr=False)
    edge: np.ndarray = field(repr=False, default=None)


def train(X: np.ndarray, features: list[str], now: datetime | None = None, seed: int = 0) -> Model | None:
    if X.shape[0] < MIN_ROWS or X.shape[1] == 0:
        return None
    X = X[-TRAIN_ROWS:]
    scaler = make_pipeline(RobustScaler(), PCA(whiten=True, random_state=seed)).fit(X)
    forest = IsolationForest(n_estimators=200, max_samples=min(256, len(X)), contamination="auto",
                             random_state=seed).fit(scaler.transform(X))
    Z = scaler.transform(X)
    edge = np.maximum(np.quantile(np.abs(Z), 0.995, axis=0), 1e-6)
    s = -forest.score_samples(Z)
    threshold = max(float(np.quantile(s, QUANTILE)) + 0.01, MIN_THRESHOLD)
    med = np.median(X, axis=0)
    q75, q25 = np.percentile(X, [75, 25], axis=0)
    spread = np.maximum(q75 - q25, np.maximum(np.abs(med) * 0.05, 1e-3))
    return Model(list(features), forest, scaler, threshold, now or datetime.now(), len(X), med, spread, edge)


def outside(model: Model, X: np.ndarray) -> np.ndarray:
    return (np.abs(model.scaler.transform(X)) / model.edge).max(axis=1)


def score(model: Model, X: np.ndarray) -> np.ndarray:
    s_if = -model.forest.score_samples(model.scaler.transform(X))
    e = outside(model, X)
    s_out = np.where(e > 1, 1 - 0.5 * np.exp(-(e - 1)), 0.0)
    return np.maximum(s_if, s_out)


def explain(model: Model, row: np.ndarray, top: int = 2) -> str:
    z = model.scaler.transform(row.reshape(1, -1))[0] / model.edge
    k = int(np.argmax(np.abs(z)))
    if abs(z[k]) > 1:
        rs = model.scaler[0].transform(row.reshape(1, -1))[0] - model.scaler[0].transform(model.median.reshape(1, -1))[0]
        contrib = np.abs(model.scaler[-1].components_[k] * rs)
        order = np.argsort(-contrib)
        idx = [j for j in order[:top] if contrib[j] >= 0.3 * contrib[order[0]]]
        fmt = lambda f, x: (f"{x:.0f}" if f == "latency" else f"{x:.1f}".replace(".", ",")) + UNITS[f]
        if len(idx) >= 2:
            names = " і ".join(f"{TITLES[model.features[j]]} {fmt(model.features[j], row[j])}" for j in idx)
            return f"незвичне співвідношення: {names}"
    dev = (row - model.median) / model.spread
    order = np.argsort(-np.abs(dev))[:top]
    parts = []
    for j in order:
        if abs(dev[j]) < 1:
            continue
        f = model.features[j]
        fmt = (lambda x: f"{x:.0f}") if f in ("latency",) else (lambda x: f"{x:.1f}".replace(".", ","))
        arrow = "↑" if dev[j] > 0 else "↓"
        parts.append(f"{TITLES[f]} {fmt(row[j])}{UNITS[f]} {arrow} (зазвичай ≈ {fmt(model.median[j])}{UNITS[f]})")
    return "; ".join(parts) or "незвичне поєднання значень"
