from datetime import datetime, timedelta
from types import SimpleNamespace

import numpy as np
from sqlalchemy import select

from app.models import AlertNotification, LogEntry, MetricPoint, MlForecast, MlScore
from app.services import anomaly
from app.services.ml import detector, features, forecast, log_clusters, worker

CFG = {"maxLatency": 500, "maxErrorRate": 50, "slaTarget": 99.9, "checkInterval": 60, "telegram": True, "email": False}


def normal_rows(n, seed=0):
    rnd = np.random.default_rng(seed)
    rps = rnd.uniform(10, 90, n)
    lat = 100 + 0.8 * rps + rnd.normal(0, 4, n)
    err = rnd.uniform(0, 1, n)
    s4 = rnd.uniform(0, 1, n)
    cpu = 10 + 0.5 * rps + rnd.normal(0, 1.5, n)
    ram = 50 + rnd.normal(0, 1, n)
    return np.column_stack([lat, rps, err, s4, cpu, ram])


def test_isolation_forest_catches_combination_that_zscore_misses():
    X = normal_rows(400)
    m = detector.train(X, list(features.FEATURES))
    assert m is not None and 0.5 < m.threshold < 0.8
    normal = detector.score(m, normal_rows(200, seed=7))
    assert (normal >= m.threshold).mean() < 0.03, "на звичних даних майже немає хибних тривог"
    odd = np.array([[112, 15, 0.5, 0.5, 50, 50]])
    s = detector.score(m, odd)[0]
    assert s >= m.threshold, s
    assert "CPU" in detector.explain(m, odd[0])
    for j, metric in ((4, "cpu"), (0, "latency")):
        series = list(X[-60:, j]) + [odd[0, j], odd[0, j]]
        assert not anomaly.flags(series, metric)[-1], metric


def test_isolation_forest_needs_history():
    assert detector.train(normal_rows(detector.MIN_ROWS - 1), list(features.FEATURES)) is None


def test_forecast_warns_on_rising_trend_and_not_on_noise():
    rnd = np.random.default_rng(1)
    rising = 150 + 8 * np.arange(30) + rnd.normal(0, 6, 30)
    f = forecast.fit(rising, 500, "latency")
    assert f.eta_min is not None and 10 <= f.eta_min <= 25 and f.r2 > 0.9 and f.p60 > 500
    assert forecast.describe("SRV-1", f).startswith(f"Прогноз: SRV-1: через ~{f.eta_min} хв latency перевищить поріг 500 мс")
    flat = 150 + rnd.normal(0, 20, 30)
    assert forecast.fit(flat, 500, "latency").eta_min is None
    falling = 450 - 5 * np.arange(30)
    assert forecast.fit(falling, 500, "latency").eta_min is None
    assert forecast.fit(np.array([np.nan] * 25 + [100.0] * 5), 500, "latency") is None


def entry(method, path, status, ua, i):
    return SimpleNamespace(method=method, path=path, status=status, user_agent=ua,
                           raw=f'1.2.3.{i % 250} - - "{method} {path} HTTP/1.1" {status} 0 "-" "{ua}"')


def test_log_clusters_separate_error_types():
    rows = ([entry("GET", f"/api/report/{i}", 500, "Mozilla/5.0 Chrome", i) for i in range(60)]
            + [entry("GET", p, 404, "Nikto scanner", i) for i, p in enumerate(["/wp-admin", "/.env", "/phpmyadmin", "/wp-login.php"] * 8)]
            + [entry("POST", "/api/auth/login", 401, "python-requests/2.31", i) for i in range(20)])
    cl = log_clusters.cluster(rows)
    assert 3 <= len(cl) <= 5
    top = cl[0]
    assert top.count == 60 and top.label.startswith("GET /api/report/{id} → 500") and top.share > 50
    assert any(c.statuses.get(401) == 20 and "POST /api/auth/login" in c.label for c in cl)
    scan = [c for c in cl if 404 in c.statuses]
    assert sum(c.count for c in scan) == 32 and all(c.ua.get("bot") for c in scan)
    assert log_clusters.template("/u/42/orders/9f1c2e3d4b5a69788?id=17&x=a") == "/u/{id}/orders/{id}?id=*&x=*"


def make_server(client, h):
    r = client.post("/api/servers", headers=h, json={"name": "ML test", "url": "example.com", "type": "Other"})
    sid, key = r.json()["serverId"], r.json()["apiKey"]
    assert client.put(f"/api/servers/{sid}/config", headers=h, json=CFG).status_code == 200
    return sid, key


def add_minutes(db, sid, rows, start):
    for i, (lat, rps, err, s4, cpu, ram) in enumerate(rows):
        ts = start + timedelta(minutes=i, seconds=5)
        req = int(rps * 60)
        e4 = int(req * s4 / 100); e5 = max(int(req * err / 100) - e4, 0)
        db.add(MetricPoint(server_id=sid, ts=ts, response_time_ms=float(lat), is_available=True, kind="check"))
        db.add(MetricPoint(server_id=sid, ts=ts + timedelta(seconds=10), requests_total=req, error_4xx=e4,
                           error_5xx=e5, is_available=True, kind="check"))
        db.add(MetricPoint(server_id=sid, ts=ts + timedelta(seconds=20), cpu_percent=float(cpu),
                           ram_percent=float(ram), is_available=True, kind="system"))
    db.commit()


def alerts(db, sid, prefix):
    db.expire_all()
    return [a for a in db.scalars(select(AlertNotification).where(AlertNotification.server_id == sid)).all()
            if a.message.startswith(prefix)]


def test_worker_ml_alert_once_and_api(client, db, devops):
    h = devops[0]
    sid, _ = make_server(client, h)
    worker._models.clear()
    now = datetime.now().replace(second=0, microsecond=0)
    start = now - timedelta(minutes=300)
    odd = [[112, 15, 0.5, 0.5, 50, 50]]
    add_minutes(db, sid, list(normal_rows(296)) + odd * 3, start)
    st = client.get(f"/api/servers/{sid}/ml/anomaly", headers=h).json()
    assert st["model"]["state"] == "learning" and st["latest"] is None
    for k in (2, 1, 0):
        worker.analyze_server(db, sid, now=now - timedelta(minutes=k) + timedelta(seconds=30))
    scores = db.scalars(select(MlScore).where(MlScore.server_id == sid).order_by(MlScore.ts)).all()
    assert len(scores) == 3 and all(s.is_anomaly for s in scores[-2:])
    ml = alerts(db, sid, "ML:")
    assert len(ml) == 1 and "незвична комбінація" in ml[0].message and "CPU" in ml[0].message
    r = client.get(f"/api/servers/{sid}/ml/anomaly", headers=h).json()
    assert r["model"]["state"] == "ready" and r["latest"]["isAnomaly"] and len(r["history"]) == 3


def test_worker_forecast_alert_and_api(client, db, devops):
    h = devops[0]
    sid, _ = make_server(client, h)
    worker._models.clear()
    now = datetime.now().replace(second=0, microsecond=0)
    rows = normal_rows(40, seed=3)
    rows[:, 0] = 120 + 8 * np.arange(40)
    add_minutes(db, sid, rows[:36], now - timedelta(minutes=36))
    worker.analyze_server(db, sid, now=now + timedelta(seconds=30))
    fc = db.scalars(select(MlForecast).where(MlForecast.server_id == sid, MlForecast.metric == "latency")).all()
    assert fc and fc[-1].eta_min is not None
    pa = alerts(db, sid, "Прогноз:")
    assert len(pa) == 1 and "latency перевищить поріг 500 мс" in pa[0].message
    worker.analyze_server(db, sid, now=now + timedelta(minutes=1, seconds=30))
    assert len(alerts(db, sid, "Прогноз:")) == 1
    r = client.get(f"/api/servers/{sid}/ml/forecast", headers=h).json()
    lat = [i for i in r["items"] if i["metric"] == "latency"][0]
    assert lat["etaMin"] and lat["threshold"] == 500 and len(lat["line"]) == 5 and lat["history"]


def test_log_clusters_api_new_type_and_access(client, db, devops, admin):
    h = devops[0]
    sid, _ = make_server(client, h)
    now = datetime.now()
    for i in range(30):
        db.add(LogEntry(server_id=sid, ts=now - timedelta(minutes=i), method="GET", path=f"/api/report/{i}",
                        status=500, user_agent="Mozilla/5.0", raw=f"line {i}"))
        db.add(LogEntry(server_id=sid, ts=now - timedelta(minutes=i), method="GET", path="/ok", status=200,
                        user_agent="Mozilla/5.0", raw="ok"))
    db.commit()
    r = client.get(f"/api/servers/{sid}/ml/log-clusters?hours=24", headers=h).json()
    assert r["total"] == 30 and r["clusters"][0]["count"] == 30 and not r["clusters"][0]["isNew"]
    for i in range(10):
        db.add(LogEntry(server_id=sid, ts=now, method="GET", path="/.env", status=404, user_agent="zgrab", raw=f"scan {i}"))
    db.commit()
    r = client.get(f"/api/servers/{sid}/ml/log-clusters?hours=24", headers=h).json()
    new = [c for c in r["clusters"] if c["isNew"]]
    assert len(new) == 1 and "/.env" in new[0]["label"] and new[0]["clients"] == {"bot": 10}
    for path in ("ml/anomaly", "ml/forecast", "ml/log-clusters"):
        assert client.get(f"/api/servers/{sid}/{path}", headers=admin[0]).status_code == 404
        assert client.get(f"/api/servers/{sid}/{path}").status_code == 401
