from datetime import datetime, timedelta

import numpy as np
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ErrorType, LogEntry, MlForecast, MlScore, User
from app.routers.servers import get_owned_server
from app.security import current_user
from app.services.ml import detector, features, forecast, log_clusters, worker

router = APIRouter(prefix="/api/servers", tags=["ml"])
MAX_ERROR_ROWS = 20000


@router.get("/{server_id}/ml/anomaly")
def ml_anomaly(server_id: str, hours: int = Query(6, ge=1, le=48), db: Session = Depends(get_db),
               user: User = Depends(current_user)):
    get_owned_server(db, server_id, user)
    now = datetime.now()
    rows = db.scalars(select(MlScore).where(MlScore.server_id == server_id, MlScore.ts > now - timedelta(hours=hours))
                      .order_by(MlScore.ts)).all()
    model = worker.model_for(server_id)
    if model is None:
        frame = features.load(db, server_id, hours=24, now=now)
        X, _, feats = features.complete_rows(frame)
        status = {"state": "learning", "rows": int(len(X)), "need": detector.MIN_ROWS, "features": feats}
    else:
        status = {"state": "ready", "rows": model.n_rows, "need": detector.MIN_ROWS, "features": model.features,
                  "threshold": round(model.threshold, 3), "trainedAt": model.trained_at.isoformat(timespec="seconds")}
    last = rows[-1] if rows else None
    return {"model": status,
            "latest": None if last is None else {"ts": last.ts.isoformat(timespec="minutes"), "score": last.score,
                                                 "threshold": last.threshold, "isAnomaly": last.is_anomaly,
                                                 "details": last.details},
            "history": [{"ts": r.ts.isoformat(timespec="minutes"), "label": r.ts.strftime("%H:%M"), "score": r.score,
                         "isAnomaly": r.is_anomaly} for r in rows]}


@router.get("/{server_id}/ml/forecast")
def ml_forecast(server_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    get_owned_server(db, server_id, user)
    now = datetime.now()
    frame = features.load(db, server_id, hours=2, now=now)
    out = []
    for metric in forecast.METRICS:
        f = db.scalars(select(MlForecast).where(MlForecast.server_id == server_id, MlForecast.metric == metric)
                       .order_by(MlForecast.created_at.desc()).limit(1)).first()
        if f is None:
            continue
        hist = []
        if metric in frame.present and len(frame.ts):
            j = features.FEATURES.index(metric)
            for ts, v in list(zip(frame.ts, frame.X[:, j]))[-61:-1]:
                if not np.isnan(v):
                    hist.append({"label": ts.strftime("%H:%M"), "value": round(float(v), 2)})
        base = f.created_at.replace(second=0, microsecond=0)
        line = [{"label": (base + timedelta(minutes=h)).strftime("%H:%M"),
                 "value": round(max(f.current + f.slope_per_min * h, 0), 2)} for h in (0, 15, 30, 45, 60)]
        out.append({"metric": metric, "current": f.current, "p15": f.p15, "p30": f.p30, "p60": f.p60,
                    "slopePerMin": f.slope_per_min, "r2": f.r2, "threshold": f.threshold, "etaMin": f.eta_min,
                    "createdAt": f.created_at.isoformat(timespec="seconds"), "history": hist, "line": line})
    return {"items": out, "windowMin": forecast.WINDOW_MIN, "minR2": forecast.MIN_R2}


@router.get("/{server_id}/ml/log-clusters")
def ml_log_clusters(server_id: str, hours: int = Query(24, ge=1, le=168), db: Session = Depends(get_db),
                    user: User = Depends(current_user)):
    get_owned_server(db, server_id, user)
    now = datetime.now()
    since = now - timedelta(hours=hours)
    rows = db.scalars(select(LogEntry).where(LogEntry.server_id == server_id, LogEntry.ts > since,
                                             LogEntry.status >= 400)
                      .order_by(LogEntry.ts.desc()).limit(MAX_ERROR_ROWS)).all()
    clusters = log_clusters.cluster(list(rows))
    known = {e.signature: e for e in db.scalars(select(ErrorType).where(ErrorType.server_id == server_id)).all()}
    baseline = min((e.first_seen for e in known.values()), default=now)
    for c in clusters:
        e = known.get(c.signature)
        if e is None:
            db.add(ErrorType(server_id=server_id, signature=c.signature, first_seen=now, last_seen=now))
            c.is_new = bool(known)
        else:
            e.last_seen = now
            c.is_new = e.first_seen > baseline and e.first_seen > now - timedelta(hours=1)
    db.commit()
    return {"total": len(rows), "hours": hours,
            "clusters": [{"signature": c.signature, "label": c.label, "count": c.count, "share": c.share,
                          "statuses": {str(k): v for k, v in c.statuses.items()}, "methods": c.methods,
                          "clients": c.ua, "examples": c.examples, "isNew": c.is_new} for c in clusters[:10]]}
