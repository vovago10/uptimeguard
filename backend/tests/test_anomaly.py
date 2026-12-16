import random
from datetime import datetime, timedelta

from sqlalchemy import select

from app.models import AlertNotification
from app.services import anomaly

CFG = {"maxLatency": 2000, "maxErrorRate": 50, "slaTarget": 99.9, "checkInterval": 60, "telegram": True, "email": False}


def noisy(n, base=120, spread=10, seed=1):
    rnd = random.Random(seed)
    return [base + rnd.uniform(-spread, spread) for _ in range(n)]


def test_spike_detected_noise_not():
    values = noisy(60) + [480, 500]
    fl = anomaly.flags(values, "latency")
    assert fl[-2:] == [True, True]
    assert not any(fl[:60]), "звичайний шум не має бути аномалією"


def test_noise_long_series_has_no_false_positives():
    for seed in range(20):
        assert not any(anomaly.flags(noisy(300, seed=seed), "latency")), seed


def test_flat_data_small_change_is_not_anomaly():
    assert not any(anomaly.flags([100.0] * 40 + [103.0, 104.0], "latency"))
    assert anomaly.flags([100.0] * 40 + [180.0], "latency")[-1]


def test_drop_is_not_anomaly_and_needs_history():
    assert not any(anomaly.flags(noisy(40) + [5, 5], "latency"))
    assert not any(anomaly.flags([10, 10, 10, 500], "latency"))


def test_series_started_once():
    base = noisy(40)
    assert anomaly.series_started(base + [500], "latency") is None
    hit = anomaly.series_started(base + [500, 520], "latency")
    assert hit is not None and hit.value == 520 and 100 < hit.mean < 140
    assert anomaly.series_started(base + [500, 520, 530], "latency") is None
    assert anomaly.series_started(base + [500, 520], "latency", sensitivity=6) is not None
    assert anomaly.series_started(base + [142, 145], "latency", sensitivity=6) is None
    assert anomaly.series_started(base + [142, 145], "latency") is not None


def test_sustained_shift_becomes_new_normal():
    values = noisy(40) + [400 + i % 3 for i in range(40)]
    fl = anomaly.flags(values, "latency")
    assert fl[40] and not fl[-1]


def test_describe_message():
    msg = anomaly.describe("error_rate", anomaly.Score(12.5, 0.4, 7.25), "SRV-1")
    assert msg.startswith("Аномалія: SRV-1: error rate 12,5 %") and "z = 7,2" in msg


def make_server(client, h, **cfg):
    r = client.post("/api/servers", headers=h, json={"name": "Anomaly test", "url": "example.com", "type": "Other"})
    sid, key = r.json()["serverId"], r.json()["apiKey"]
    assert client.put(f"/api/servers/{sid}/config", headers=h, json=CFG | cfg).status_code == 200
    return sid, key


def push(client, sid, key, latencies, start):
    for i, lat in enumerate(latencies):
        ts = (start + timedelta(minutes=i)).isoformat()
        client.post(f"/api/servers/{sid}/metrics", headers={"X-API-Key": key},
                    json={"ts": ts, "responseTimeMs": lat, "requestsTotal": 100, "available": True})


def anomaly_alerts(db, sid):
    db.expire_all()
    return [a for a in db.scalars(select(AlertNotification).where(AlertNotification.server_id == sid)).all()
            if a.message.startswith("Аномалія")]


def test_api_anomaly_alert_once_and_chart_flags(client, db, devops):
    h = devops[0]
    sid, key = make_server(client, h)
    start = datetime.now() - timedelta(hours=2)
    push(client, sid, key, noisy(30) + [600, 620, 640, 650], start)
    alerts = anomaly_alerts(db, sid)
    assert len(alerts) == 1, [a.message for a in alerts]
    assert alerts[0].severity == "WARNING" and "latency 620 мс" in alerts[0].message
    pts = client.get(f"/api/servers/{sid}/metrics?hours=24", headers=h).json()
    assert [p["anomaly"] for p in pts[-4:]] == [True] * 4 and not any(p["anomaly"] for p in pts[:30])
    assert client.get(f"/api/servers/{sid}/config", headers=h).json()["anomalySensitivity"] == 3.0


def test_api_anomaly_disabled(client, db, devops):
    sid, key = make_server(client, devops[0], anomalyDetection=False)
    push(client, sid, key, noisy(30) + [600, 620], datetime.now() - timedelta(hours=1))
    assert anomaly_alerts(db, sid) == []
    pts = client.get(f"/api/servers/{sid}/metrics?hours=24", headers=devops[0]).json()
    assert not any(p["anomaly"] for p in pts)


def test_api_cpu_anomaly_from_heartbeat(client, db, devops):
    sid, key = make_server(client, devops[0], maxCpu=95)
    for v in noisy(20, base=20, spread=3) + [70, 72]:
        assert client.post(f"/api/servers/{sid}/heartbeat", headers={"X-API-Key": key},
                           json={"cpuPercent": v, "ramPercent": 40}).status_code == 204
    alerts = anomaly_alerts(db, sid)
    assert len(alerts) == 1 and "CPU 72" in alerts[0].message
    sysp = client.get(f"/api/servers/{sid}/system?hours=24", headers=devops[0]).json()
    assert sysp[-1]["cpuAnomaly"] and not sysp[-1]["ramAnomaly"]


def test_sensitivity_validation(client, devops):
    sid, _ = make_server(client, devops[0])
    for bad in (1.5, 7):
        assert client.put(f"/api/servers/{sid}/config", headers=devops[0],
                          json=CFG | {"anomalySensitivity": bad}).status_code == 422
