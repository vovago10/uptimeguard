import asyncio
import logging
import threading
from datetime import datetime, timedelta

import numpy as np
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.models import AlertNotification, MlForecast, MlScore, Server, ServerConfig
from app.services.alert_service import AlertService
from app.services.ml import detector, features, forecast

log = logging.getLogger("uptimeguard.ml")
_models: dict[str, detector.Model] = {}
_lock = threading.Lock()
KEEP = timedelta(hours=48)
FORECAST_REPEAT = timedelta(minutes=30)
TRAIN_LAG = timedelta(minutes=60)


def model_for(server_id: str) -> detector.Model | None:
    with _lock:
        return _models.get(server_id)


def ensure_model(server_id: str, frame: features.Frame, now: datetime, force: bool = False) -> detector.Model | None:
    m = model_for(server_id)
    if m is not None and m.features != frame.present:
        m = None
    if not force and m is not None and (now - m.trained_at).total_seconds() < detector.RETRAIN_EVERY_S:
        return m
    X, idx, feats = features.complete_rows(frame)
    cut = now - TRAIN_LAG
    keep = [k for k, i in enumerate(idx) if frame.ts[i] < cut]
    X = X[keep] if len(X) else X
    new = detector.train(X, feats, now)
    with _lock:
        if new is None:
            _models.pop(server_id, None)
        else:
            _models[server_id] = new
    return new


def score_latest(db: Session, server: Server, cfg: ServerConfig, frame: features.Frame, now: datetime,
                 svc: AlertService) -> MlScore | None:
    model = ensure_model(server.id, frame, now)
    if model is None or len(frame.ts) < 2:
        return None
    i = len(frame.ts) - 2
    cols = [features.FEATURES.index(f) for f in model.features]
    row = frame.X[i, cols]
    if np.isnan(row).any():
        return None
    ts = frame.ts[i]
    if db.scalar(select(MlScore.id).where(MlScore.server_id == server.id, MlScore.ts == ts)):
        return None
    s = float(detector.score(model, row.reshape(1, -1))[0])
    rec = MlScore(server_id=server.id, ts=ts, score=round(s, 3), threshold=round(model.threshold, 3),
                  is_anomaly=s >= model.threshold, details=detector.explain(model, row)[:255])
    db.add(rec)
    db.flush()
    if rec.is_anomaly and cfg.anomaly_enabled is not False:
        last = db.scalars(select(MlScore).where(MlScore.server_id == server.id)
                          .order_by(MlScore.ts.desc()).limit(detector.CONSECUTIVE + 1)).all()
        run = last[:detector.CONSECUTIVE]
        before = last[detector.CONSECUTIVE] if len(last) > detector.CONSECUTIVE else None
        if len(run) == detector.CONSECUTIVE and all(r.is_anomaly for r in run) and not (before and before.is_anomaly):
            msg = (f"ML: {server.id}: незвична комбінація метрик (оцінка {s:.2f} з 1, поріг {model.threshold:.2f}) — "
                   f"{rec.details}").replace("0.", "0,")
            svc._create(server.id, "WARNING", round(s, 3), round(model.threshold, 3), msg[:500], cfg)
    return rec


def make_forecasts(db: Session, server: Server, cfg: ServerConfig, frame: features.Frame, now: datetime,
                   svc: AlertService) -> list[MlForecast]:
    if not len(frame.ts):
        return []
    out = []
    for f in forecast.run(frame.X[:-1] if len(frame.ts) > 1 else frame.X, frame.present, cfg):
        prev = db.scalars(select(MlForecast).where(MlForecast.server_id == server.id, MlForecast.metric == f.metric)
                          .order_by(MlForecast.created_at.desc()).limit(1)).first()
        rec = MlForecast(server_id=server.id, created_at=now, **f.__dict__)
        db.add(rec)
        out.append(rec)
        if f.eta_min and server.status != "down" and cfg.anomaly_enabled is not False:
            started = prev is None or prev.eta_min is None
            recent = db.scalar(select(AlertNotification.id).where(
                AlertNotification.server_id == server.id, AlertNotification.created_at > now - FORECAST_REPEAT,
                AlertNotification.message.like(f"Прогноз: {server.id}: %{forecast.TITLE[f.metric][0]} %")).limit(1))
            if started and not recent:
                svc._create(server.id, "WARNING", f.p60, f.threshold, forecast.describe(server.id, f)[:500], cfg)
    return out


def analyze_server(db: Session, server_id: str, now: datetime | None = None) -> dict:
    now = now or datetime.now()
    server = db.get(Server, server_id)
    cfg = db.get(ServerConfig, server_id)
    if server is None or cfg is None:
        return {}
    frame = features.load(db, server_id, hours=24, now=now)
    svc = AlertService(db)
    sc = score_latest(db, server, cfg, frame, now, svc)
    fc = make_forecasts(db, server, cfg, frame, now, svc)
    db.execute(delete(MlScore).where(MlScore.server_id == server_id, MlScore.ts < now - KEEP))
    db.execute(delete(MlForecast).where(MlForecast.server_id == server_id, MlForecast.created_at < now - KEEP))
    svc._commit()
    return {"score": sc.score if sc else None, "forecasts": len(fc)}


def run_once() -> int:
    with SessionLocal() as db:
        ids = list(db.scalars(select(Server.id)).all())
    done = 0
    for sid in ids:
        try:
            with SessionLocal() as db:
                analyze_server(db, sid)
            done += 1
        except Exception:
            log.exception("ML-аналіз %s не вдався", sid)
    with _lock:
        for sid in list(_models):
            if sid not in ids:
                _models.pop(sid)
    return done


async def run_forever() -> None:
    log.info("ML-аналіз запущено: Isolation Forest, прогноз, кожні %s с", settings.ml_interval_s)
    while True:
        try:
            await asyncio.to_thread(run_once)
        except Exception:
            log.exception("ML-цикл")
        await asyncio.sleep(settings.ml_interval_s)
