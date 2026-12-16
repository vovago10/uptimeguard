from sqlalchemy import func, select

from app.models import (AlertNotification, Incident, LogEntry, MetricPoint, ReliabilityReport, Server,
                        ServerConfig)

LOG = "\n".join(f'10.0.0.{i} - - [12/Dec/2026:10:0{i}:00 +0200] "GET /p{i} HTTP/1.1" {code} 512 "-" "test-agent"'
                for i, code in enumerate([200, 200, 404, 500, 200]))
CFG = {"maxLatency": 250, "maxErrorRate": 0.5, "slaTarget": 99.5, "checkInterval": 30, "telegram": False,
       "email": True, "expectedCodes": "200-299,301", "keyword": "ok", "timeout": 5, "retriesBeforeDown": 3}


def count(db, model, sid):
    return db.scalar(select(func.count()).select_from(model).where(model.server_id == sid))


def add(client, h, **kw):
    body = {"name": "Site", "url": "example.com", "type": "Other", "environment": "stage", "tags": ["Web", "web", "API"]} | kw
    r = client.post("/api/servers", headers=h, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_add_server_writes_server_and_config(client, db, admin):
    conn = add(client, admin[0])
    s = db.get(Server, conn["serverId"])
    assert s.owner_id == admin[1]["id"] and s.url == "https://example.com"
    assert s.environment == "stage" and s.tags == "web,api" and s.api_key == conn["apiKey"]
    cfg = db.get(ServerConfig, s.id)
    assert cfg.max_latency_ms == 300 and cfg.expected_codes == "200-399"
    assert conn["apiKey"] not in client.get("/api/servers", headers=admin[0]).text


def test_advanced_settings_for_every_user(client, db, admin, devops):
    for h in (admin[0], devops[0]):
        cfg = db.get(ServerConfig, add(client, h, advanced=CFG)["serverId"])
        assert (cfg.max_latency_ms, cfg.expected_codes, cfg.keyword, cfg.retries_before_down) == (250, "200-299,301", "ok", 3)


def test_patch_and_config_saved(client, db, devops):
    sid = add(client, devops[0])["serverId"]
    assert client.patch(f"/api/servers/{sid}", headers=devops[0], json={"name": "New", "environment": "dev", "tags": ["x"]}).status_code == 200
    assert client.put(f"/api/servers/{sid}/config", headers=devops[0], json=CFG).status_code == 200
    db.expire_all()
    s, cfg = db.get(Server, sid), db.get(ServerConfig, sid)
    assert (s.name, s.environment, s.tags) == ("New", "dev", "x")
    assert cfg.updated_by == devops[1]["id"] and cfg.check_interval_s == 30
    bad = CFG | {"telegram": False, "email": False}
    assert client.put(f"/api/servers/{sid}/config", headers=devops[0], json=bad).status_code == 422


def test_agent_logs_metrics_heartbeat(client, db, admin):
    conn = add(client, admin[0])
    sid, key = conn["serverId"], conn["apiKey"]
    r = client.post(f"/api/servers/{sid}/logs", headers={"X-API-Key": key, "Content-Type": "text/plain"}, content=LOG)
    assert r.status_code == 201 and r.json()["parsedLines"] == 5
    assert count(db, LogEntry, sid) == 5 and count(db, MetricPoint, sid) == 1
    row = db.scalars(select(LogEntry).where(LogEntry.server_id == sid, LogEntry.path == "/p3")).one()
    assert (row.status, row.method, row.client_ip, row.user_agent) == (500, "GET", "10.0.0.3", "test-agent")
    db.expire_all()
    assert db.get(Server, sid).agent_last_seen is not None
    assert client.get(f"/api/servers/{sid}/logs?status=5xx", headers=admin[0]).json()["total"] == 1
    assert client.post(f"/api/servers/{sid}/logs", headers={"X-API-Key": key, "Content-Type": "text/plain"}, content="text").status_code == 422
    assert client.post(f"/api/servers/{sid}/heartbeat", headers={"X-API-Key": "wrong"}).status_code == 401
    assert count(db, LogEntry, sid) == 5
    m = {"responseTimeMs": 999, "requestsTotal": 10, "error4xx": 0, "error5xx": 0, "cpuPercent": 50, "ramPercent": 60, "available": True}
    assert client.post(f"/api/servers/{sid}/metrics", headers={"X-API-Key": key}, json=m).status_code == 201
    assert db.scalar(select(func.count()).select_from(AlertNotification)
                     .where(AlertNotification.server_id == sid, AlertNotification.severity == "WARNING")) >= 1


def test_down_opens_and_recovery_closes_incident(client, db, admin):
    sid = add(client, admin[0])["serverId"]
    key = client.get(f"/api/servers/{sid}/connection", headers=admin[0]).json()["apiKey"]
    base = {"responseTimeMs": 100, "requestsTotal": 1, "error4xx": 0, "error5xx": 0}
    client.post(f"/api/servers/{sid}/metrics", headers={"X-API-Key": key}, json=base | {"available": False})
    inc = db.scalars(select(Incident).where(Incident.server_id == sid)).one()
    assert inc.severity == "CRITICAL" and inc.ended_at is None
    client.post(f"/api/servers/{sid}/metrics", headers={"X-API-Key": key}, json=base | {"available": True})
    db.expire_all()
    assert db.get(Incident, inc.id).ended_at is not None


def test_report_saved(client, db, admin):
    sid = add(client, admin[0])["serverId"]
    r = client.post(f"/api/reports/{sid}?hours=24", headers=admin[0])
    assert r.status_code == 201
    rep = db.scalars(select(ReliabilityReport).where(ReliabilityReport.server_id == sid)).one()
    assert rep.created_by == admin[1]["id"] and rep.period_hours == 24


def test_rotate_key_invalidates_old(client, db, admin):
    conn = add(client, admin[0])
    sid, old = conn["serverId"], conn["apiKey"]
    new = client.post(f"/api/servers/{sid}/rotate-key", headers=admin[0]).json()["apiKey"]
    assert new != old
    assert client.post(f"/api/servers/{sid}/heartbeat", headers={"X-API-Key": old}).status_code == 401
    assert client.post(f"/api/servers/{sid}/heartbeat", headers={"X-API-Key": new}).status_code == 204


def test_delete_server_removes_everything(client, db, admin):
    conn = add(client, admin[0])
    sid, key = conn["serverId"], conn["apiKey"]
    client.post(f"/api/servers/{sid}/logs", headers={"X-API-Key": key, "Content-Type": "text/plain"}, content=LOG)
    client.post(f"/api/reports/{sid}", headers=admin[0])
    assert client.delete(f"/api/servers/{sid}", headers=admin[0]).status_code == 204
    db.expire_all()
    assert db.get(Server, sid) is None
    for model in (ServerConfig, MetricPoint, LogEntry, AlertNotification, Incident, ReliabilityReport):
        assert count(db, model, sid) == 0, model.__name__
