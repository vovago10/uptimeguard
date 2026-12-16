import smtplib

import httpx
import pytest
from sqlalchemy import select

from app.config import settings
from app.models import AlertNotification
from app.services import notifier

CFG = {"maxLatency": 300, "maxErrorRate": 1, "slaTarget": 99.9, "checkInterval": 60, "telegram": True, "email": True}
SLOW = {"responseTimeMs": 900, "requestsTotal": 10, "error4xx": 0, "error5xx": 0, "available": True}


class FakeResponse:
    def __init__(self, status, body):
        self.status_code, self._body = status, body
        self.headers = {"content-type": "application/json"}
        self.text = str(body)

    def json(self):
        return self._body


@pytest.fixture()
def tg(monkeypatch):
    calls, replies = [], []

    def fake_post(url, json=None, timeout=None):
        calls.append({"url": url, **json})
        return replies.pop(0) if replies else FakeResponse(200, {"ok": True})

    monkeypatch.setattr(settings, "telegram_bot_token", "123:TEST")
    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setattr(notifier.time, "sleep", lambda s: None)
    return calls, replies


@pytest.fixture()
def smtp(monkeypatch):
    sent = {"messages": [], "login": None, "starttls": False, "ssl": False, "fail": None}

    class FakeSMTP:
        def __init__(self, host, port, timeout=None, context=None):
            self.host, self.port = host, port

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def starttls(self, context=None):
            sent["starttls"] = True

        def login(self, user, password):
            if sent["fail"] == "auth":
                raise smtplib.SMTPAuthenticationError(535, b"bad credentials")
            sent["login"] = (user, password)

        def send_message(self, msg):
            sent["messages"].append(msg)

    class FakeSSL(FakeSMTP):
        def __init__(self, *a, **kw):
            sent["ssl"] = True
            super().__init__(*a, **kw)

    for k, v in {"smtp_host": "smtp.test.local", "smtp_port": 587, "smtp_user": "bot@test.local",
                 "smtp_password": "app-password", "smtp_from": "UptimeGuard <bot@test.local>", "smtp_security": "starttls"}.items():
        monkeypatch.setattr(settings, k, v)
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSSL)
    monkeypatch.setattr(notifier.time, "sleep", lambda s: None)
    return sent


def make_server(client, h, **cfg):
    r = client.post("/api/servers", headers=h, json={"name": "Notify test", "url": "example.com", "type": "Other"})
    sid, key = r.json()["serverId"], r.json()["apiKey"]
    if cfg:
        assert client.put(f"/api/servers/{sid}/config", headers=h, json=CFG | cfg).status_code == 200, cfg
    return sid, key


def alerts(db, sid):
    db.expire_all()
    return db.scalars(select(AlertNotification).where(AlertNotification.server_id == sid)
                      .order_by(AlertNotification.id)).all()


def test_not_configured_is_saved_without_errors(client, db, admin):
    sid, key = make_server(client, admin[0])
    assert client.post(f"/api/servers/{sid}/metrics", headers={"X-API-Key": key}, json=SLOW).status_code == 201
    rows = alerts(db, sid)
    assert {a.channel for a in rows} == {"Telegram", "Email"}
    assert all(a.status == "not_configured" and a.error and not a.is_sent for a in rows)
    out = client.get("/api/alerts", headers=admin[0]).json()
    assert {a["status"] for a in out} == {"not_configured"}


def test_telegram_and_email_sent_once_per_change(client, db, devops, tg, smtp):
    calls, _ = tg
    sid, key = make_server(client, devops[0], telegramChat="987654321", alertEmail="ops@test.local")
    for _ in range(3):
        client.post(f"/api/servers/{sid}/metrics", headers={"X-API-Key": key}, json=SLOW)
    rows = alerts(db, sid)
    assert len(rows) == 2 and all(a.status == "sent" and a.is_sent and a.sent_at for a in rows)
    assert len(calls) == 1 and calls[0]["chat_id"] == "987654321" and "[WARNING]" in calls[0]["text"]
    assert "bot123:TEST/sendMessage" in calls[0]["url"]
    msg = smtp["messages"][0]
    assert msg["To"] == "ops@test.local" and msg["Subject"].startswith("[UptimeGuard] WARNING")
    assert smtp["starttls"] and smtp["login"] == ("bot@test.local", "app-password")
    assert {p.get_content_type() for p in msg.iter_parts()} == {"text/plain", "text/html"}


def test_recipient_fallbacks(client, db, admin, tg, smtp, monkeypatch):
    calls, _ = tg
    monkeypatch.setattr(settings, "telegram_chat_id", "555000")
    sid, key = make_server(client, admin[0])
    client.post(f"/api/servers/{sid}/metrics", headers={"X-API-Key": key}, json=SLOW)
    assert calls[0]["chat_id"] == "555000"
    assert smtp["messages"][0]["To"] == "admin@test.local"


def test_telegram_errors_and_retries(client, db, devops, tg):
    calls, replies = tg
    sid, key = make_server(client, devops[0], telegramChat="111222333", email=False)
    replies += [FakeResponse(500, {"ok": False, "description": "Internal"}), FakeResponse(200, {"ok": True})]
    client.post(f"/api/servers/{sid}/metrics", headers={"X-API-Key": key}, json=SLOW)
    assert alerts(db, sid)[-1].status == "sent" and len(calls) == 2

    replies += [FakeResponse(400, {"ok": False, "description": "Bad Request: chat not found"})]
    r = notifier.send_telegram("111", "x")
    assert r.status == "failed" and "чат не знайдено" in r.error

    replies += [FakeResponse(401, {"ok": False, "description": "Unauthorized"})]
    assert "неправильний TELEGRAM_BOT_TOKEN" in notifier.send_telegram("111", "x").error

    replies += [FakeResponse(429, {"ok": False, "parameters": {"retry_after": 1}}), FakeResponse(200, {"ok": True})]
    assert notifier.send_telegram("111", "x").status == "sent"


def test_telegram_network_error(monkeypatch, tg):
    def boom(*a, **kw):
        raise httpx.ConnectError("no route")
    monkeypatch.setattr(httpx, "post", boom)
    r = notifier.send_telegram("111", "x")
    assert r.status == "failed" and "недоступний" in r.error


def test_email_auth_error_and_ssl(smtp, monkeypatch):
    smtp["fail"] = "auth"
    r = notifier.send_email("a@test.local", "s", "t")
    assert r.status == "failed" and "пароль застосунку" in r.error
    smtp["fail"] = None
    monkeypatch.setattr(settings, "smtp_security", "ssl")
    assert notifier.send_email("a@test.local", "s", "t").status == "sent" and smtp["ssl"]


def test_channels_and_notify_test_endpoints(client, devops, admin, tg, smtp):
    sid, _ = make_server(client, devops[0], telegramChat="@uptime_alerts")
    st = client.get(f"/api/servers/{sid}/channels", headers=devops[0]).json()
    assert st == {"telegram": True, "email": True, "telegramChat": "@uptime_alerts", "alertEmail": "devops@test.local"}
    res = client.post(f"/api/servers/{sid}/notify-test", headers=devops[0]).json()
    assert [(r["channel"], r["status"]) for r in res] == [("Telegram", "sent"), ("Email", "sent")]
    assert client.post(f"/api/servers/{sid}/notify-test", headers=admin[0]).status_code == 404


def test_invalid_recipients_rejected(client, devops):
    sid, _ = make_server(client, devops[0])
    for bad in ({"telegramChat": "abc"}, {"alertEmail": "not-an-email"}):
        assert client.put(f"/api/servers/{sid}/config", headers=devops[0], json=CFG | bad).status_code == 422
