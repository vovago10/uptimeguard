from sqlalchemy import func, select

from app.models import AlertNotification, Incident, LogEntry, MetricPoint, ServerConfig
from tests.conftest import register
from tests.test_notifications import make_server

LINE = '10.0.0.1 - - [14/Dec/2026:10:00:00 +0200] "GET /x HTTP/1.1" 500 10 "-" "curl" 1.200'


def count(db, model, sid):
    db.expire_all()
    return db.scalar(select(func.count()).select_from(model).where(model.server_id == sid))


def test_owner_deletes_with_cascade_and_key_dies(client, db, devops):
    h = devops[0]
    sid, key = make_server(client, h)
    r = client.post(f"/api/servers/{sid}/logs", headers={"X-API-Key": key, "Content-Type": "text/plain"}, content="\n".join([LINE] * 40))
    assert r.status_code == 201, r.text
    assert count(db, LogEntry, sid) == 40 and count(db, MetricPoint, sid) > 0 and count(db, ServerConfig, sid) == 1
    assert count(db, AlertNotification, sid) > 0

    assert client.delete(f"/api/servers/{sid}", headers=h).status_code == 204
    for model in (LogEntry, MetricPoint, ServerConfig, Incident, AlertNotification):
        assert count(db, model, sid) == 0, model.__name__
    assert all(s["id"] != sid for s in client.get("/api/servers", headers=h).json())
    r = client.post(f"/api/servers/{sid}/logs", headers={"X-API-Key": key, "Content-Type": "text/plain"}, content=LINE)
    assert r.status_code in (401, 404)
    r = client.post(f"/api/servers/{sid}/heartbeat", headers={"X-API-Key": key}, json={"cpu": 1, "ram": 1})
    assert r.status_code in (401, 404)


def test_stranger_cannot_delete(client, db, devops):
    sid, _ = make_server(client, devops[0])
    other, _ = register(client, "other@test.local", "admin")
    assert client.delete(f"/api/servers/{sid}", headers=other).status_code == 404
    assert client.delete(f"/api/servers/{sid}").status_code == 401
    assert count(db, ServerConfig, sid) == 1
    assert any(s["id"] == sid for s in client.get("/api/servers", headers=devops[0]).json())
