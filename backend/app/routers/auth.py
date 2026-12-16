import base64
import io
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import schemas
from app.config import settings
from app.database import get_db
from app.models import User
from app.security import create_token, current_user, hash_password, verify_password
from app.services import notifier, telegram_bot

router = APIRouter(prefix="/api/auth", tags=["auth"])


AVATAR_MAX_BYTES = 2 * 1024 * 1024
AVATAR_SIZE = 256
AVATAR_TYPES = {"image/jpeg", "image/png", "image/webp"}
AVATAR_FORMATS = {"JPEG", "PNG", "WEBP"}


def user_out(u: User) -> schemas.UserOut:
    avatar = f"data:image/jpeg;base64,{base64.b64encode(u.avatar).decode()}" if u.avatar else None
    return schemas.UserOut(id=u.id, email=u.email, fullName=u.full_name, role=u.role, avatar=avatar)


def make_avatar(raw: bytes) -> bytes:
    from PIL import Image, ImageOps, UnidentifiedImageError
    Image.MAX_IMAGE_PIXELS = 40_000_000
    try:
        img = Image.open(io.BytesIO(raw))
        if img.format not in AVATAR_FORMATS:
            raise HTTPException(415, "Підтримуються лише JPG, PNG або WebP")
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise HTTPException(400, "Файл не є коректним зображенням")
    img = ImageOps.exif_transpose(img).convert("RGB")
    img = ImageOps.fit(img, (AVATAR_SIZE, AVATAR_SIZE), Image.LANCZOS)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=85, optimize=True)
    return out.getvalue()


@router.get("/options", response_model=schemas.AuthOptions)
def auth_options():
    return schemas.AuthOptions(registration=settings.allow_registration, demoLogins=settings.show_demo_logins)


@router.post("/register", response_model=schemas.TokenOut, status_code=201)
def register(data: schemas.RegisterIn, db: Session = Depends(get_db)):
    if not settings.allow_registration:
        raise HTTPException(403, "Реєстрацію вимкнено адміністратором системи")
    email = data.email.strip().lower()
    if db.scalars(select(User).where(func.lower(User.email) == email)).first():
        raise HTTPException(409, "Користувач з таким email уже існує")
    user = User(email=email, full_name=data.fullName.strip(), password_hash=hash_password(data.password), role="devops")
    db.add(user)
    db.commit()
    return schemas.TokenOut(token=create_token(user), user=user_out(user))


@router.post("/login", response_model=schemas.TokenOut)
def login(data: schemas.LoginIn, db: Session = Depends(get_db)):
    user = db.scalars(select(User).where(func.lower(User.email) == data.email.strip().lower())).first()
    if user is None or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Неправильний email або пароль")
    return schemas.TokenOut(token=create_token(user), user=user_out(user))


@router.get("/me", response_model=schemas.UserOut)
def me(user: User = Depends(current_user)):
    return user_out(user)


@router.patch("/me", response_model=schemas.UserOut)
def update_profile(data: schemas.ProfileIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    u = db.get(User, user.id)
    u.full_name = data.fullName
    db.commit()
    return user_out(u)


@router.post("/password", response_model=schemas.TokenOut)
def change_password(data: schemas.PasswordIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    u = db.get(User, user.id)
    if not verify_password(data.current, u.password_hash):
        raise HTTPException(400, "Поточний пароль неправильний")
    if data.current == data.new:
        raise HTTPException(400, "Новий пароль має відрізнятися від поточного")
    u.password_hash = hash_password(data.new)
    u.token_version = (u.token_version or 0) + 1
    db.commit()
    return schemas.TokenOut(token=create_token(u), user=user_out(u))


@router.put("/avatar", response_model=schemas.UserOut)
async def upload_avatar(request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    ctype = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
    if ctype not in AVATAR_TYPES:
        raise HTTPException(415, "Підтримуються лише JPG, PNG або WebP")
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > AVATAR_MAX_BYTES:
        raise HTTPException(413, "Файл завеликий (максимум 2 МБ)")
    raw = bytearray()
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > AVATAR_MAX_BYTES:
            raise HTTPException(413, "Файл завеликий (максимум 2 МБ)")
    if not raw:
        raise HTTPException(400, "Порожній файл")
    u = db.get(User, user.id)
    u.avatar = make_avatar(bytes(raw))
    u.avatar_at = datetime.now()
    db.commit()
    return user_out(u)


@router.delete("/avatar", response_model=schemas.UserOut)
def delete_avatar(db: Session = Depends(get_db), user: User = Depends(current_user)):
    u = db.get(User, user.id)
    u.avatar, u.avatar_at = None, None
    db.commit()
    return user_out(u)


@router.get("/telegram", response_model=schemas.TelegramStatus)
def telegram_status(user: User = Depends(current_user)):
    configured = notifier.telegram_configured()
    return schemas.TelegramStatus(configured=configured, linked=bool(user.telegram_chat),
                                  bot=telegram_bot.bot_username() if configured else None)


@router.post("/telegram/link", response_model=schemas.TelegramLink)
def telegram_link(db: Session = Depends(get_db), user: User = Depends(current_user)):
    bot = telegram_bot.bot_username() if notifier.telegram_configured() else None
    if not bot:
        raise HTTPException(503, "Telegram-бот не налаштовано на сервері (TELEGRAM_BOT_TOKEN)")
    code, expires = telegram_bot.create_link_code(db, db.merge(user))
    return schemas.TelegramLink(bot=bot, url=f"https://t.me/{bot}?start={code}", expiresAt=expires)


@router.delete("/telegram", status_code=204)
def telegram_unlink(db: Session = Depends(get_db), user: User = Depends(current_user)):
    u = db.get(User, user.id)
    u.telegram_chat = None
    db.commit()
