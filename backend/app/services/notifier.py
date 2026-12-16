from __future__ import annotations

import logging
import smtplib
import ssl
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from email.message import EmailMessage
from html import escape

import httpx

from app.config import settings
from app.database import SessionLocal
from app.models import AlertNotification, Server, ServerConfig, User

log = logging.getLogger("uptimeguard.notifier")
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="notify")

SENT, FAILED, NOT_CONFIGURED, QUEUED = "sent", "failed", "not_configured", "queued"


@dataclass
class SendResult:
    status: str
    error: str | None = None
    recipient: str | None = None


def telegram_configured() -> bool:
    return bool(settings.telegram_bot_token.strip())


def email_configured() -> bool:
    return bool(settings.smtp_host.strip() and (settings.smtp_from.strip() or settings.smtp_user.strip()))


def send_telegram(chat_id: str | None, text: str, retries: int = 2) -> SendResult:
    if not telegram_configured():
        return SendResult(NOT_CONFIGURED, "Не задано TELEGRAM_BOT_TOKEN у backend/.env")
    if not chat_id:
        return SendResult(NOT_CONFIGURED, "Не задано chat_id (у налаштуваннях каналів або TELEGRAM_CHAT_ID)")
    url = f"https://api.telegram.org/bot{settings.telegram_bot_token.strip()}/sendMessage"
    error = "Невідома помилка"
    for attempt in range(retries + 1):
        try:
            r = httpx.post(url, json={"chat_id": chat_id, "text": text[:4000], "disable_web_page_preview": True},
                           timeout=10)
            body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
            if r.status_code == 200 and body.get("ok"):
                return SendResult(SENT, recipient=str(chat_id))
            error = f"Telegram {r.status_code}: {body.get('description') or r.text[:150]}"
            if r.status_code == 429:
                time.sleep(min(float(body.get("parameters", {}).get("retry_after", 1)), 5))
                continue
            if r.status_code < 500:
                if r.status_code == 401:
                    error = "Telegram 401: неправильний TELEGRAM_BOT_TOKEN"
                elif "chat not found" in error.lower():
                    error = "Telegram: чат не знайдено — напишіть боту /start і перевірте chat_id"
                break
        except httpx.HTTPError as e:
            error = f"Telegram недоступний: {e.__class__.__name__}"
        if attempt < retries:
            time.sleep(1 + attempt)
    log.warning("Telegram: %s", error)
    return SendResult(FAILED, error[:255], str(chat_id))


def _html(severity: str, text: str) -> str:
    color = "#d32f2f" if severity == "CRITICAL" else "#1e88e5"
    return (f'<div style="font-family:Segoe UI,Arial,sans-serif;max-width:560px">'
            f'<div style="background:#111;color:#fff;padding:12px 16px;font-weight:700">Uptime'
            f'<span style="color:#1e88e5">Guard</span></div>'
            f'<div style="border-left:4px solid {color};padding:12px 16px;margin:12px 0">'
            f'<b style="color:{color}">{escape(severity)}</b><br>{escape(text)}</div>'
            f'<p style="color:#666;font-size:12px">Автоматичне сповіщення UptimeGuard · '
            f'{datetime.now():%d.%m.%Y %H:%M}</p></div>')


def send_email(to: str | None, subject: str, text: str, severity: str = "WARNING", retries: int = 1) -> SendResult:
    if not email_configured():
        return SendResult(NOT_CONFIGURED, "Не задано SMTP_HOST / SMTP_FROM у backend/.env")
    if not to:
        return SendResult(NOT_CONFIGURED, "Не задано адресу отримувача")
    msg = EmailMessage()
    msg["Subject"] = subject[:200]
    msg["From"] = settings.smtp_from.strip() or settings.smtp_user.strip()
    msg["To"] = to
    msg.set_content(text)
    msg.add_alternative(_html(severity, text), subtype="html")
    security = settings.smtp_security.lower()
    error = "Невідома помилка"
    for attempt in range(retries + 1):
        try:
            if security == "ssl":
                smtp = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=15,
                                        context=ssl.create_default_context())
            else:
                smtp = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15)
            with smtp:
                if security == "starttls":
                    smtp.starttls(context=ssl.create_default_context())
                if settings.smtp_user:
                    smtp.login(settings.smtp_user, settings.smtp_password)
                smtp.send_message(msg)
            return SendResult(SENT, recipient=to)
        except smtplib.SMTPAuthenticationError:
            error = "SMTP: неправильний логін або пароль (для Gmail потрібен пароль застосунку)"
            break
        except smtplib.SMTPRecipientsRefused:
            error = f"SMTP: адресу {to} відхилено"
            break
        except (smtplib.SMTPException, OSError) as e:
            error = f"SMTP {settings.smtp_host}:{settings.smtp_port}: {e.__class__.__name__} {str(e)[:120]}"
        if attempt < retries:
            time.sleep(2)
    log.warning("Email: %s", error)
    return SendResult(FAILED, error[:255], to)


def recipients(db, server_id: str) -> dict[str, str | None]:
    cfg = db.get(ServerConfig, server_id)
    server = db.get(Server, server_id)
    owner = db.get(User, server.owner_id) if server and server.owner_id else None
    chats = list(dict.fromkeys(c for c in ((cfg.telegram_chat if cfg else None), (owner.telegram_chat if owner else None)) if c))
    return {
        "Telegram": ", ".join(chats) or settings.telegram_chat_id.strip() or None,
        "Email": (cfg.alert_email if cfg else None) or (owner.email if owner else None),
    }


ICONS = {"CRITICAL": "🔴", "WARNING": "🟡", "TEST": "🔵"}


def deliver(channel: str, to: str | None, severity: str, text: str) -> SendResult:
    if channel == "Telegram":
        icon = "🟠" if text.startswith("Аномалія") else ICONS.get(severity, "")
        msg = f"{icon} [{severity}] {text}".strip()
        chats = [c.strip() for c in (to or "").split(",") if c.strip()] or [None]
        results = [send_telegram(c, msg) for c in chats]
        ok = [r for r in results if r.status == SENT]
        if ok:
            bad = [r.error for r in results if r.status != SENT and r.error]
            return SendResult(SENT, "; ".join(bad)[:255] or None, to)
        return SendResult(results[0].status, "; ".join(r.error for r in results if r.error)[:255] or None, to)
    return send_email(to, f"[UptimeGuard] {severity}: {text[:120]}", text, severity)


def _deliver_ids(ids: list[int]) -> None:
    with SessionLocal() as db:
        cache: dict[str, dict] = {}
        for alert_id in ids:
            a = db.get(AlertNotification, alert_id)
            if a is None or a.status != QUEUED:
                continue
            to = (cache.get(a.server_id) or cache.setdefault(a.server_id, recipients(db, a.server_id)))[a.channel]
            res = deliver(a.channel, to, a.severity, a.message)
            a.status, a.error, a.is_sent = res.status, res.error, res.status == SENT
            if res.status == SENT:
                a.sent_at = datetime.now()
            db.commit()


def dispatch(ids: list[int]) -> None:
    if not ids:
        return
    if settings.notify_async:
        _pool.submit(_safe, ids)
    else:
        _deliver_ids(ids)


def _safe(ids: list[int]) -> None:
    try:
        _deliver_ids(ids)
    except Exception:
        log.exception("Помилка доставки сповіщень %s", ids)
