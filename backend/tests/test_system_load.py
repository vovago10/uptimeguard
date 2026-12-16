import importlib.util
import io
from pathlib import Path

from sqlalchemy import func, select

from app.models import AlertNotification, MetricPoint, ServerConfig

AGENT = Path(__file__).resolve().parents[2] / "agent" / "uptimeguard_agent.py"


def add(client, h, retries=2):
    body = {"name": "Load test", "url": "example.com", "type": "Other",
            "advanced": {"maxLatency": 300, "maxErrorRate": 1, "slaTarget": 99.9, "checkInterval": 60, "telegram": False,
                         "email": True, "expectedCodes": "200-399", "keyword": None, "timeout": 10,
                         "retriesBeforeDown": retries, "maxCpu": 80, "maxRam": 85}}
    r = client.post("/api/servers", headers=h, json=body)
    assert r.status_code == 201, r.text
    return r.json()["serverId"], r.json()["apiKey"]


def beat(client, sid, key, cpu=None, ram=None):
    body = {k: v for k, v in (("cpuPercent", cpu), ("ramPercent", ram)) if v is not None}
    return client.post(f"/api/servers/{sid}/heartbeat", headers={"X-API-Key": key}, json=body or None)


def alerts(db, sid, severity=None):
    q = select(func.count()).select_from(AlertNotification).where(AlertNotification.server_id == sid)
    if severity:
        q = q.where(AlertNotification.severity == severity)
    return db.scalar(q)


def test_thresholds_saved(client, db, devops):
    sid, _ = add(client, devops[0])
    cfg = db.get(ServerConfig, sid)
    assert (cfg.max_cpu_percent, cfg.max_ram_percent) == (80, 85)
    got = client.get(f"/api/servers/{sid}/config", headers=devops[0]).json()
    assert (got["maxCpu"], got["maxRam"]) == (80, 85)
    bad = got | {"maxCpu": 5}
    assert client.put(f"/api/servers/{sid}/config", headers=devops[0], json=bad).status_code == 422


def test_heartbeat_stores_system_point(client, db, admin):
    sid, key = add(client, admin[0])
    assert beat(client, sid, key, 42.5, 61.2).status_code == 204
    p = db.scalars(select(MetricPoint).where(MetricPoint.server_id == sid)).one()
    assert (p.kind, p.cpu_percent, p.ram_percent) == ("system", 42.5, 61.2)
    s = next(x for x in client.get("/api/servers", headers=admin[0]).json() if x["id"] == sid)
    assert (s["cpu"], s["ram"], s["agentStatus"]) == (42, 61, "online")
    assert client.get(f"/api/servers/{sid}/system", headers=admin[0]).json()[0]["cpu"] == 42.5
    assert client.post(f"/api/servers/{sid}/heartbeat", headers={"X-API-Key": key}).status_code == 204
    assert db.scalar(select(func.count()).select_from(MetricPoint).where(MetricPoint.server_id == sid)) == 1
    assert beat(client, sid, key, 150, 10).status_code == 422
    assert beat(client, sid, "wrong", 10, 10).status_code == 401


def test_system_points_do_not_affect_latency_or_report(client, db, admin):
    sid, key = add(client, admin[0])
    for _ in range(3):
        beat(client, sid, key, 10, 20)
    assert client.get(f"/api/servers/{sid}/metrics", headers=admin[0]).json() == []
    rep = client.post(f"/api/reports/{sid}?hours=24", headers=admin[0]).json()
    assert rep["avgLatency"] == 0 and rep["errorRate"] == 0


def test_load_alert_after_n_in_a_row_once_per_streak(client, db, devops):
    sid, key = add(client, devops[0], retries=2)
    beat(client, sid, key, 85, 30)
    assert alerts(db, sid) == 0
    beat(client, sid, key, 86, 30)
    assert alerts(db, sid, "WARNING") == 1
    beat(client, sid, key, 87, 30)
    assert alerts(db, sid) == 1
    beat(client, sid, key, 97, 30)
    beat(client, sid, key, 98, 30)
    assert alerts(db, sid, "CRITICAL") == 1
    beat(client, sid, key, 20, 30)
    beat(client, sid, key, 85, 30)
    beat(client, sid, key, 85, 30)
    assert alerts(db, sid, "WARNING") == 2
    beat(client, sid, key, 20, 90)
    beat(client, sid, key, 20, 91)
    msg = db.scalars(select(AlertNotification.message).where(AlertNotification.server_id == sid)
                     .order_by(AlertNotification.id.desc())).first()
    assert "RAM" in msg


def test_system_endpoint_isolated(client, admin, devops):
    sid, _ = add(client, devops[0])
    assert client.get(f"/api/servers/{sid}/system", headers=admin[0]).status_code == 404


def _load_agent():
    spec = importlib.util.spec_from_file_location("ug_agent", AGENT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_agent_reads_linux_proc(monkeypatch):
    agent = _load_agent()
    files = {"/proc/stat": ["cpu  100 0 100 800 0 0 0 0 0 0\n", "cpu  200 0 200 1400 0 0 0 0 0 0\n"],
             "/proc/meminfo": ["MemTotal:       8000000 kB\nMemFree:  1000000 kB\nMemAvailable:   2000000 kB\n"]}

    def fake_open(path, *a, **kw):
        return io.StringIO(files[path].pop(0) if len(files[path]) > 1 else files[path][0])

    monkeypatch.setattr(agent.sys, "platform", "linux")
    monkeypatch.setattr(agent.time, "sleep", lambda s: None)
    monkeypatch.setattr("builtins.open", fake_open)
    assert agent.cpu_percent() == 25.0
    assert agent.ram_percent() == 75.0


def test_agent_reads_current_os():
    agent = _load_agent()
    cpu, ram = agent.cpu_percent(), agent.ram_percent()
    assert cpu is None or 0 <= cpu <= 100
    assert ram is None or 0 < ram <= 100
