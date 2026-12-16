from datetime import datetime, timedelta, timezone

import jwt
from sqlalchemy import select

from app.config import settings
from app.models import User
from tests.conftest import register


def test_register_stores_bcrypt_hash(client, db):
    _, user = register(client, "New.User@Test.local")
    row = db.scalars(select(User).where(User.id == user["id"])).one()
    assert row.email == "new.user@test.local"
    assert row.password_hash.startswith("$2") and "secret123" not in row.password_hash


def test_register_response_has_no_secrets(client):
    r = client.post("/api/auth/register", json={"email": "a@test.local", "fullName": "Aa", "password": "secret123"})
    assert "password" not in r.text.lower() and "$2b$" not in r.text


def test_duplicate_email_case_insensitive(client):
    register(client, "dup@test.local")
    r = client.post("/api/auth/register", json={"email": "DUP@test.local", "fullName": "Aa", "password": "secret123"})
    assert r.status_code == 409


def test_register_validation(client, db):
    bad = [{"email": "nope", "fullName": "Aa", "password": "secret123"},
           {"email": "x@test.local", "fullName": "Aa", "password": "123"},
           {"email": "x@test.local", "fullName": "Aa", "password": "пароль" * 7}]
    for body in bad:
        assert client.post("/api/auth/register", json=body).status_code == 422, body
    assert db.scalars(select(User)).first() is None


def test_login(client):
    register(client, "u@test.local")
    assert client.post("/api/auth/login", json={"email": " U@test.local ", "password": "secret123"}).status_code == 200
    wrong = client.post("/api/auth/login", json={"email": "u@test.local", "password": "bad-pass"})
    missing = client.post("/api/auth/login", json={"email": "nobody@test.local", "password": "secret123"})
    assert wrong.status_code == missing.status_code == 401
    assert wrong.json() == missing.json()


def _token(sub, secret=None, minutes=60, role="admin"):
    exp = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    return jwt.encode({"sub": str(sub), "role": role, "exp": exp}, secret or settings.jwt_secret, algorithm="HS256")


def test_bad_tokens_rejected(client):
    _, user = register(client, "t@test.local")
    for tok in ["", "abc.def.ghi", _token(user["id"], secret="another-secret-" + "y" * 32),
                _token(user["id"], minutes=-1), _token(999)]:
        assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + tok}).status_code == 401
    for path in ["/api/servers", "/api/alerts", "/api/incidents", "/api/auth/me"]:
        assert client.get(path).status_code == 401


def test_single_role_devops_and_ownership(client, admin, devops):
    h, user = admin
    assert user["role"] == "devops"
    r = client.post("/api/auth/register", json={"email": "r@test.local", "fullName": "Rr", "password": "secret123", "role": "admin"})
    assert r.status_code == 201 and r.json()["user"]["role"] == "devops"
    sid = client.post("/api/servers", headers=h, json={"name": "S1", "url": "http://127.0.0.1:1", "type": "Other"}).json()["serverId"]
    cfg = {"maxLatency": 300, "maxErrorRate": 1, "slaTarget": 99.9, "checkInterval": 60, "telegram": True, "email": True}
    assert client.put(f"/api/servers/{sid}/config", headers=h, json=cfg).status_code == 200
    assert client.put(f"/api/servers/{sid}/config", headers=devops[0], json=cfg).status_code == 404


def test_users_cannot_see_each_others_servers(client, admin, devops):
    sid = client.post("/api/servers", headers=devops[0], json={"name": "Devops site", "url": "http://127.0.0.1:1", "type": "Other"}).json()["serverId"]
    h = admin[0]
    for method, path in [("get", ""), ("get", "/metrics"), ("get", "/logs"), ("get", "/connection"),
                         ("delete", ""), ("post", "/rotate-key")]:
        assert getattr(client, method)(f"/api/servers/{sid}{path}", headers=h).status_code == 404
    assert client.get(f"/api/reports/{sid}", headers=h).status_code == 404
    assert client.get("/api/servers", headers=h).json() == []


def test_registration_can_be_disabled(client, monkeypatch):
    from app.config import settings
    assert client.get("/api/auth/options").json() == {"registration": True, "demoLogins": True}
    monkeypatch.setattr(settings, "allow_registration", False)
    monkeypatch.setattr(settings, "show_demo_logins", False)
    assert client.get("/api/auth/options").json() == {"registration": False, "demoLogins": False}
    r = client.post("/api/auth/register", json={"email": "new@test.local", "password": "secret123",
                                                "fullName": "Новий", "role": "admin"})
    assert r.status_code == 403
