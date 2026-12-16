import asyncio
import logging
import secrets
from datetime import datetime, timedelta

import httpx
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.models import Server, TelegramLinkCode, User
from app.services import report_pdf
from app.security import verify_password
from app.services import mappers, notifier

log = logging.getLogger("uptimeguard.telegram")

CODE_TTL = timedelta(minutes=10)
POLL_TIMEOUT_S = 25
NOT_LINKED = ("Цей чат не підключено до UptimeGuard.\n"
              "Надішліть /login і увійдіть тим самим email і паролем, що на сайті, "
              "або на сайті натисніть «Підключити Telegram».")
LOGIN_TTL = timedelta(minutes=5)
MAX_FAILS, FAIL_WINDOW = 5, timedelta(minutes=15)
_login: dict[str, dict] = {}
_fails: dict[str, list[datetime]] = {}
HELP = ("UptimeGuard — сповіщення про ваші веб-сервери.\n"
        "/login — увійти й підключити акаунт\n"
        "/status — стан серверів\n/report — PDF-звіт надійності сервера\n"
        "/stop або /logout — відключити сповіщення\n/help — ця довідка")
COMMANDS = [{"command": "status", "description": "Стан серверів"},
            {"command": "report", "description": "PDF-звіт надійності сервера"},
            {"command": "login", "description": "Увійти й підключити акаунт"},
            {"command": "stop", "description": "Відключити сповіщення"},
            {"command": "help", "description": "Довідка"}]
ICON = {"up": "🟢", "warning": "🟡", "down": "🔴"}
STATUS_TEXT = {"up": "працює", "warning": "попередження", "down": "недоступний"}

_username: str | None = None


def _url(method: str) -> str:
    return f"https://api.telegram.org/bot{settings.telegram_bot_token.strip()}/{method}"


def bot_username() -> str | None:
    global _username
    if settings.telegram_bot_username.strip():
        return settings.telegram_bot_username.strip().lstrip("@")
    if _username or not notifier.telegram_configured():
        return _username
    try:
        data = httpx.get(_url("getMe"), timeout=10).json()
        _username = data["result"]["username"] if data.get("ok") else None
    except (httpx.HTTPError, ValueError, KeyError) as e:
        log.warning("getMe не вдався: %s", e)
    return _username


def create_link_code(db: Session, user: User) -> tuple[str, datetime]:
    db.execute(delete(TelegramLinkCode).where(or_(TelegramLinkCode.user_id == user.id,
                                                  TelegramLinkCode.expires_at < datetime.now())))
    code = secrets.token_urlsafe(16)[:32]
    expires = datetime.now() + CODE_TTL
    db.add(TelegramLinkCode(code=code, user_id=user.id, expires_at=expires))
    db.commit()
    return code, expires


def status_text(db: Session, user: User) -> str:
    servers = db.scalars(select(Server).where(Server.owner_id == user.id).order_by(Server.id)).all()
    if not servers:
        return "У вашому акаунті ще немає серверів. Додайте сервер на дашборді."
    lines = [f"Сервери {user.email}:"]
    for s in servers:
        agent = {"online": "агент онлайн", "offline": "агент офлайн"}.get(mappers.agent_status(s), "без агента")
        lines.append(f"{ICON.get(s.status, '⚪')} {s.id} {s.name} — {STATUS_TEXT.get(s.status, s.status)}, {agent}")
    return "\n".join(lines)


def _link(db: Session, owner: User, chat_id: str) -> str:
    for other in db.scalars(select(User).where(User.telegram_chat == chat_id, User.id != owner.id)).all():
        other.telegram_chat = None
    owner.telegram_chat = chat_id
    db.commit()
    return (f"✅ Акаунт {owner.email} підключено.\n"
            "Сюди надходитимуть сповіщення про ваші сервери: Down/Up, WARNING/CRITICAL, CPU/RAM, SSL, аномалії.\n" + HELP)


def _login_step(db: Session, chat_id: str, text: str) -> str:
    state = _login[chat_id]
    if state["step"] == "email":
        state.update(step="password", email=text.strip().lower(), at=datetime.now())
        return "Тепер надішліть пароль від UptimeGuard. Повідомлення з паролем я одразу видалю з чату."
    _login.pop(chat_id, None)
    now = datetime.now()
    recent = [t for t in _fails.get(chat_id, []) if now - t < FAIL_WINDOW]
    if len(recent) >= MAX_FAILS:
        _fails[chat_id] = recent
        return "Забагато невдалих спроб. Спробуйте через 15 хвилин або підключіться кнопкою на сайті."
    user = db.scalar(select(User).where(User.email == state["email"]))
    if user is None or not verify_password(text.strip(), user.password_hash):
        _fails[chat_id] = recent + [now]
        return "Неправильний email або пароль. Спробуйте ще раз: /login"
    _fails.pop(chat_id, None)
    return _link(db, user, chat_id)


def is_secret_step(chat_id: str) -> bool:
    st = _login.get(chat_id)
    return bool(st and st["step"] == "password" and datetime.now() - st["at"] < LOGIN_TTL)


def report_menu(db: Session, user: User) -> dict:
    servers = db.scalars(select(Server).where(Server.owner_id == user.id).order_by(Server.id)).all()
    if not servers:
        return {"text": "У вашому акаунті ще немає серверів. Додайте сервер на дашборді."}
    rows = [[{"text": f"{ICON.get(s.status, '⚪')} {s.id} · {s.name}"[:60], "callback_data": f"rep:{s.id}"}] for s in servers]
    return {"text": "📄 Звіт надійності. Оберіть сервер:", "reply_markup": {"inline_keyboard": rows}}


def handle_callback(db: Session, chat_id: str, data: str) -> dict:
    user = db.scalar(select(User).where(User.telegram_chat == chat_id))
    if user is None:
        return {"text": NOT_LINKED}
    parts = (data or "").split(":")
    if len(parts) not in (2, 3) or parts[0] != "rep":
        return {"text": "Невідома дія. /report — почати знову."}
    if parts == ["rep", "list"]:
        return report_menu(db, user)
    server = db.get(Server, parts[1])
    if server is None or server.owner_id != user.id:
        return {"text": "Сервер не знайдено. /report — почати знову."}
    if len(parts) == 2:
        row = [{"text": name, "callback_data": f"rep:{server.id}:{h}"} for h, name in report_pdf.PERIODS.items()]
        return {"text": f"📄 {server.id} · {server.name}\nЗа який період сформувати звіт?",
                "reply_markup": {"inline_keyboard": [row[:2], row[2:], [{"text": "← інший сервер", "callback_data": "rep:list"}]]}}
    if not parts[2].isdigit() or int(parts[2]) not in report_pdf.PERIODS:
        return {"text": "Невідомий період. /report — почати знову."}
    pdf = report_pdf.build(db, server, int(parts[2]), user.id)
    return {"text": f"⏳ Формую звіт {server.id} за {report_pdf.period_name(int(parts[2]))}…", "document": pdf}


def handle_text(db: Session, chat_id: str, text: str) -> str | dict:
    cmd, _, arg = (text or "").strip().partition(" ")
    cmd = cmd.split("@")[0].lower()
    st = _login.get(chat_id)
    if st and datetime.now() - st["at"] > LOGIN_TTL:
        _login.pop(chat_id, None)
        st = None
    if st and not cmd.startswith("/"):
        return _login_step(db, chat_id, text)
    if st:
        _login.pop(chat_id, None)
    user = db.scalar(select(User).where(User.telegram_chat == chat_id))
    if cmd == "/cancel":
        return "Скасовано." if st else HELP
    if (cmd == "/login" or (cmd == "/start" and user is None)) and not arg.strip():
        _login[chat_id] = {"step": "email", "at": datetime.now()}
        warn = f"Цей чат уже підключено до {user.email}; після входу його буде перев'язано.\n" if user else ""
        return (warn + "Вітаю! Це бот сповіщень UptimeGuard.\n"
                "Щоб отримувати сповіщення, увійдіть: надішліть email, з яким ви входите на сайт. /cancel — скасувати.")
    if cmd == "/start" and arg.strip():
        link = db.get(TelegramLinkCode, arg.strip()[:32])
        if link is None or link.expires_at < datetime.now():
            return "Код недійсний або застарів (діє 10 хв).\n" + NOT_LINKED
        owner = db.get(User, link.user_id)
        db.delete(link)
        return _link(db, owner, chat_id)
    if user is None:
        return NOT_LINKED
    if cmd == "/status":
        return status_text(db, user)
    if cmd == "/report":
        return report_menu(db, user)
    if cmd in ("/stop", "/logout"):
        user.telegram_chat = None
        db.commit()
        return "Сповіщення вимкнено, акаунт відв'язано. Підключити знову — /login або кнопка «Підключити Telegram» на сайті."
    return HELP


def _handle(chat_id: str, text: str) -> str | dict:
    with SessionLocal() as db:
        return handle_text(db, chat_id, text)


def _handle_cb(chat_id: str, data: str) -> dict:
    with SessionLocal() as db:
        try:
            return handle_callback(db, chat_id, data)
        except Exception:  # noqa: BLE001
            log.exception("Telegram /report: не вдалося сформувати звіт")
            return {"text": "⚠️ Не вдалося сформувати звіт. Спробуйте пізніше або відкрийте звіт на сайті."}


async def _on_callback(client: httpx.AsyncClient, cq: dict) -> None:
    msg = cq.get("message") or {}
    chat = msg.get("chat") or {}
    await client.post(_url("answerCallbackQuery"), json={"callback_query_id": cq["id"]})
    if chat.get("type") != "private":
        return
    log.info("Telegram: кнопка від чату %s (%s)", chat["id"], str(cq.get("data"))[:40])
    if str(cq.get("data", "")).count(":") == 2:
        await client.post(_url("sendChatAction"), json={"chat_id": chat["id"], "action": "upload_document"})
    res = await asyncio.to_thread(_handle_cb, str(chat["id"]), str(cq.get("data", "")))
    edit = {"chat_id": chat["id"], "message_id": msg["message_id"], "text": res["text"]}
    if "reply_markup" in res:
        edit["reply_markup"] = res["reply_markup"]
    await client.post(_url("editMessageText"), json=edit)
    pdf = res.get("document")
    if pdf:
        r = await client.post(_url("sendDocument"), data={"chat_id": str(chat["id"]), "caption": pdf.caption},
                              files={"document": (pdf.filename, pdf.data, "application/pdf")})
        ok = r.status_code == 200 and r.json().get("ok")
        await client.post(_url("editMessageText"), json={**edit, "text": f"✅ Звіт надіслано: {pdf.filename}" if ok
                                                          else "⚠️ Telegram не прийняв файл. Спробуйте /report ще раз."})


async def run_forever() -> None:
    offset: int | None = None
    async with httpx.AsyncClient(timeout=POLL_TIMEOUT_S + 15) as client:
        try:
            await client.post(_url("deleteWebhook"))
        except httpx.HTTPError as e:
            log.warning("deleteWebhook: %s", e)
        try:
            await client.post(_url("setMyCommands"), json={"commands": COMMANDS})
        except httpx.HTTPError as e:
            log.warning("setMyCommands: %s", e)
        log.info("Telegram-бот: polling запущено")
        while True:
            try:
                params = {"timeout": POLL_TIMEOUT_S, "allowed_updates": '["message","callback_query"]'}
                if offset is not None:
                    params["offset"] = offset
                r = await client.get(_url("getUpdates"), params=params)
                if r.status_code == 409:
                    log.warning("Telegram 409: getUpdates уже читає інший екземпляр бекенду (TELEGRAM_POLLING=true лише в одному)")
                    await asyncio.sleep(30)
                    continue
                if r.status_code == 401:
                    log.error("Telegram 401: неправильний TELEGRAM_BOT_TOKEN — polling зупинено")
                    return
                for upd in r.json().get("result", []):
                    offset = upd["update_id"] + 1
                    if "callback_query" in upd:
                        await _on_callback(client, upd["callback_query"])
                        continue
                    msg = upd.get("message") or {}
                    chat = msg.get("chat") or {}
                    if chat.get("type") != "private" or "text" not in msg:
                        continue
                    secret = is_secret_step(str(chat["id"]))
                    cmd = msg["text"].split(" ")[0][:20] if msg["text"].startswith("/") else "текст"
                    log.info("Telegram: повідомлення від чату %s (%s)", chat["id"], "пароль — приховано" if secret else cmd)
                    reply = await asyncio.to_thread(_handle, str(chat["id"]), msg["text"])
                    if secret:
                        await client.post(_url("deleteMessage"), json={"chat_id": chat["id"], "message_id": msg["message_id"]})
                    body = reply if isinstance(reply, dict) else {"text": reply}
                    await client.post(_url("sendMessage"), json={"chat_id": chat["id"], **body})
            except asyncio.CancelledError:
                raise
            except Exception as e:
                log.warning("Telegram polling: %s", e)
                await asyncio.sleep(5)
