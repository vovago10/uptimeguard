from datetime import datetime, timedelta

from sqlalchemy import select

from app.models import Incident, MetricPoint, User
from app.services import report_pdf, telegram_bot


def make(client, h, name):
    return client.post("/api/servers", headers=h, json={"name": name, "url": "http://127.0.0.1:1", "type": "Nginx"}).json()["serverId"]


def bind(db, email, chat):
    db.expire_all()
    u = db.scalar(select(User).where(User.email == email))
    u.telegram_chat = chat
    db.commit()


def test_report_menu_shows_only_own_servers(client, db, admin, devops):
    mine = make(client, admin[0], "Мій сайт")
    other = make(client, devops[0], "Чужий сайт")
    assert telegram_bot.handle_text(db, "500", "/report") == telegram_bot.NOT_LINKED
    bind(db, "admin@test.local", "500")
    menu = telegram_bot.handle_text(db, "500", "/report")
    buttons = [b["callback_data"] for row in menu["reply_markup"]["inline_keyboard"] for b in row]
    assert buttons == [f"rep:{mine}"]
    step2 = telegram_bot.handle_callback(db, "500", f"rep:{mine}")
    periods = [b["callback_data"] for row in step2["reply_markup"]["inline_keyboard"] for b in row]
    assert f"rep:{mine}:24" in periods and f"rep:{mine}:720" in periods and "rep:list" in periods
    for data in (f"rep:{other}", f"rep:{other}:24", f"rep:{mine}:5", "rep:x:y:z", "evil"):
        assert "document" not in telegram_bot.handle_callback(db, "500", data)
    assert "document" not in telegram_bot.handle_callback(db, "999", f"rep:{mine}:24")


def test_report_pdf_has_cyrillic_and_data(client, db, admin):
    sid = make(client, admin[0], "Інтернет-магазин")
    now = datetime.now()
    for i in range(60):
        db.add(MetricPoint(server_id=sid, ts=now - timedelta(minutes=60 - i), response_time_ms=100 + i,
                           requests_total=100, error_4xx=1, error_5xx=0, is_available=True))
    db.add(Incident(server_id=sid, started_at=now - timedelta(minutes=30), ended_at=now - timedelta(minutes=20),
                    cause="Сервер не відповідає", severity="CRITICAL"))
    db.commit()
    bind(db, "admin@test.local", "501")
    res = telegram_bot.handle_callback(db, "501", f"rep:{sid}:24")
    pdf = res["document"]
    assert pdf.data.startswith(b"%PDF") and len(pdf.data) > 5000
    assert pdf.filename.startswith(f"UptimeGuard_{sid}_") and pdf.filename.endswith(".pdf")
    assert "24 години" in pdf.caption and "інцидентів 1" in pdf.caption
    import io
    from pypdf import PdfReader
    text = " ".join(" ".join(p.extract_text().split()) for p in PdfReader(io.BytesIO(pdf.data)).pages)
    for s in ("звіт надійності", "Інтернет-магазин", "Сервер не відповідає", "Інциденти", "Відповідність SLA"):
        assert s in text, s
    assert report_pdf.period_name(168) == "7 днів"
