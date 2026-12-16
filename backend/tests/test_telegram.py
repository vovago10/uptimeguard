from datetime import datetime, timedelta

from sqlalchemy import select

from app.config import settings
from app.models import TelegramLinkCode, User
from app.services import telegram_bot
from tests.test_notifications import SLOW, alerts, make_server, tg  # noqa: F401


def user_by_email(db, email):
    db.expire_all()
    return db.scalar(select(User).where(User.email == email))


def link(client, h, monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_username", "UptimeTestBot")
    r = client.post("/api/auth/telegram/link", headers=h)
    assert r.status_code == 200, r.text
    url = r.json()["url"]
    assert url.startswith("https://t.me/UptimeTestBot?start=")
    return url.split("start=")[1]


def test_link_requires_login_and_configured_bot(client, admin):
    assert client.post("/api/auth/telegram/link").status_code == 401
    assert client.post("/api/auth/telegram/link", headers=admin[0]).status_code == 503
    st = client.get("/api/auth/telegram", headers=admin[0]).json()
    assert st == {"configured": False, "linked": False, "bot": None}


def test_start_with_code_links_chat_and_commands(client, db, admin, tg, monkeypatch):
    code = link(client, admin[0], monkeypatch)
    reply = telegram_bot.handle_text(db, "111222", f"/start {code}")
    assert "admin@test.local підключено" in reply
    assert user_by_email(db, "admin@test.local").telegram_chat == "111222"
    assert db.get(TelegramLinkCode, code) is None
    assert client.get("/api/auth/telegram", headers=admin[0]).json()["linked"] is True
    client.post("/api/servers", headers=admin[0], json={"name": "Мій сайт", "url": "example.com", "type": "Nginx"})
    assert "Мій сайт" in telegram_bot.handle_text(db, "111222", "/status")
    assert "відв'язано" in telegram_bot.handle_text(db, "111222", "/stop")
    assert user_by_email(db, "admin@test.local").telegram_chat is None


def test_strangers_and_bad_codes_get_no_data(client, db, admin, tg, monkeypatch):
    client.post("/api/servers", headers=admin[0], json={"name": "Секретний", "url": "example.com", "type": "Nginx"})
    telegram_bot._login.clear()
    for text in ("/status", "привіт", "/start wrong-code"):
        reply = telegram_bot.handle_text(db, "999", text)
        assert "Підключити Telegram" in reply and "Секретний" not in reply
    reply = telegram_bot.handle_text(db, "999", "/start")
    assert "надішліть email" in reply and "Секретний" not in reply
    telegram_bot.handle_text(db, "999", "/cancel")
    code = link(client, admin[0], monkeypatch)
    row = db.get(TelegramLinkCode, code)
    row.expires_at = datetime.now() - timedelta(minutes=1)
    db.commit()
    assert "застарів" in telegram_bot.handle_text(db, "999", f"/start {code}")
    assert user_by_email(db, "admin@test.local").telegram_chat is None


def test_alerts_go_to_linked_chat_even_without_channel(client, db, devops, tg, monkeypatch):
    calls, _ = tg
    sid, key = make_server(client, devops[0], telegram=False, email=True)
    code = link(client, devops[0], monkeypatch)
    telegram_bot.handle_text(db, "424242", f"/start {code}")
    client.post(f"/api/servers/{sid}/metrics", headers={"X-API-Key": key}, json=SLOW)
    tg_rows = [a for a in alerts(db, sid) if a.channel == "Telegram"]
    assert len(tg_rows) == 1 and tg_rows[0].status == "sent"
    assert calls[-1]["chat_id"] == "424242" and "[WARNING]" in calls[-1]["text"]
    assert client.delete("/api/auth/telegram", headers=devops[0]).status_code == 204
    assert user_by_email(db, "devops@test.local").telegram_chat is None


def test_server_recipient_and_linked_owner_both_receive(client, db, devops, tg, monkeypatch):
    calls, _ = tg
    sid, key = make_server(client, devops[0], telegramChat="987654321")
    code = link(client, devops[0], monkeypatch)
    telegram_bot.handle_text(db, "424242", f"/start {code}")
    client.post(f"/api/servers/{sid}/metrics", headers={"X-API-Key": key}, json=SLOW)
    assert {c["chat_id"] for c in calls} == {"987654321", "424242"}


def test_login_in_bot_success(client, db, admin):
    telegram_bot._login.clear(); telegram_bot._fails.clear()
    assert "надішліть email" in telegram_bot.handle_text(db, "700", "/start")
    assert "пароль" in telegram_bot.handle_text(db, "700", "Admin@Test.local")
    assert telegram_bot.is_secret_step("700")
    reply = telegram_bot.handle_text(db, "700", "secret123")
    assert "admin@test.local підключено" in reply and "/report" in reply
    assert user_by_email(db, "admin@test.local").telegram_chat == "700"
    assert not telegram_bot.is_secret_step("700")
    assert "відв'язано" in telegram_bot.handle_text(db, "700", "/logout")


def test_login_in_bot_wrong_password_and_limit(client, db, admin):
    telegram_bot._login.clear(); telegram_bot._fails.clear()
    for _ in range(5):
        telegram_bot.handle_text(db, "701", "/login")
        telegram_bot.handle_text(db, "701", "admin@test.local")
        assert "Неправильний email або пароль" in telegram_bot.handle_text(db, "701", "wrong-pass")
    telegram_bot.handle_text(db, "701", "/login")
    telegram_bot.handle_text(db, "701", "admin@test.local")
    assert "Забагато невдалих спроб" in telegram_bot.handle_text(db, "701", "secret123")
    assert user_by_email(db, "admin@test.local").telegram_chat is None


def test_login_cancel_and_relink_warning(client, db, admin, devops):
    telegram_bot._login.clear(); telegram_bot._fails.clear()
    telegram_bot.handle_text(db, "702", "/start")
    assert telegram_bot.handle_text(db, "702", "/cancel") == "Скасовано."
    telegram_bot.handle_text(db, "702", "/login"); telegram_bot.handle_text(db, "702", "admin@test.local")
    telegram_bot.handle_text(db, "702", "secret123")
    assert "уже підключено до admin@test.local" in telegram_bot.handle_text(db, "702", "/login")
    telegram_bot.handle_text(db, "702", "devops@test.local"); telegram_bot.handle_text(db, "702", "secret123")
    assert user_by_email(db, "devops@test.local").telegram_chat == "702"
    assert user_by_email(db, "admin@test.local").telegram_chat is None


def test_polling_deletes_password_message(monkeypatch, client, db, admin):
    import asyncio
    telegram_bot._login.clear(); telegram_bot._fails.clear()
    updates = [[{"update_id": 1, "message": {"message_id": 11, "chat": {"id": 703, "type": "private"}, "text": "/start"}}],
               [{"update_id": 2, "message": {"message_id": 12, "chat": {"id": 703, "type": "private"}, "text": "admin@test.local"}}],
               [{"update_id": 3, "message": {"message_id": 13, "chat": {"id": 703, "type": "private"}, "text": "secret123"}}]]
    posts = []

    class R:
        def __init__(self, body, code=200): self.body, self.status_code = body, code
        def json(self): return self.body

    class FakeClient:
        def __init__(self, *a, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, url, json=None):
            posts.append((url.rsplit("/", 1)[1], json)); return R({"ok": True})
        async def get(self, url, params=None):
            if not updates:
                raise asyncio.CancelledError
            return R({"ok": True, "result": updates.pop(0)})

    monkeypatch.setattr(settings, "telegram_bot_token", "123:TEST")
    monkeypatch.setattr(telegram_bot.httpx, "AsyncClient", FakeClient)
    try:
        asyncio.run(telegram_bot.run_forever())
    except asyncio.CancelledError:
        pass
    deleted = [j for m, j in posts if m == "deleteMessage"]
    assert deleted == [{"chat_id": 703, "message_id": 13}]
    assert "підключено" in [j for m, j in posts if m == "sendMessage"][-1]["text"]
    assert user_by_email(db, "admin@test.local").telegram_chat == "703"
