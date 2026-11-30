from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import func, select

from app.api.deps import CurrentAdmin, DbSession, client_ip
from app.api.serializers import admin_out
from app.core.config import get_settings
from app.core.passwords import hash_password, validate_password_strength, verify_password
from app.core.telegram_auth import InitDataError, verify_init_data
from app.core.tokens import create_access_token
from app.models import AdminUser, utcnow
from app.schemas import AdminOut, ChangePasswordIn, LoginIn, Message, TokenOut, WebAppAuthIn
from app.services.audit import log_action

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Constant-time-ish dummy hash so unknown usernames take as long as wrong passwords.
_DUMMY_HASH = hash_password("dummy-password-for-timing", iterations=600_000)


def _token_response(admin: AdminUser, method: str) -> TokenOut:
    settings = get_settings()
    token = create_access_token(
        admin.id, settings.SECRET_KEY, expires_minutes=settings.JWT_EXPIRE_MINUTES,
        algorithm=settings.JWT_ALGORITHM, auth_method=method, token_version=admin.token_version,
    )
    return TokenOut(access_token=token, expires_in=settings.JWT_EXPIRE_MINUTES * 60, admin=admin_out(admin))


@router.post("/login", response_model=TokenOut)
async def login(data: LoginIn, request: Request, session: DbSession) -> TokenOut:
    # Case-insensitive: older versions stored INITIAL_ADMIN_USERNAME as typed.
    name = data.username.lower()
    admin = await session.scalar(
        select(AdminUser).where(func.lower(AdminUser.username) == name).order_by((AdminUser.username == name).desc()).limit(1)
    )
    ok = verify_password(data.password, admin.password_hash if admin else _DUMMY_HASH)
    if not admin or not ok or not admin.password_hash:
        await log_action(session, "auth.login_failed", details={"username": data.username[:64]}, ip_address=client_ip(request))
        await session.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Login yoki parol noto'g'ri")
    if not admin.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Hisob faol emas")
    admin.last_login_at = utcnow()
    await log_action(session, "auth.login", admin_id=admin.id, ip_address=client_ip(request))
    await session.commit()
    return _token_response(admin, "password")


@router.post("/telegram-webapp", response_model=TokenOut)
async def telegram_webapp_login(data: WebAppAuthIn, request: Request, session: DbSession) -> TokenOut:
    settings = get_settings()
    try:
        tg_user = verify_init_data(data.init_data, settings.BOT_TOKEN, settings.WEBAPP_AUTH_MAX_AGE)
    except InitDataError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"Telegram ma'lumotlari yaroqsiz: {exc}") from exc
    admin = await session.scalar(select(AdminUser).where(AdminUser.telegram_id == tg_user.id))
    if admin is None or not admin.is_active:
        await log_action(session, "auth.webapp_denied", details={"telegram_id": tg_user.id}, ip_address=client_ip(request))
        await session.commit()
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Siz administrator emassiz")
    admin.last_login_at = utcnow()
    await log_action(session, "auth.webapp_login", admin_id=admin.id, ip_address=client_ip(request))
    await session.commit()
    return _token_response(admin, "telegram_webapp")


@router.get("/me", response_model=AdminOut)
async def me(admin: CurrentAdmin) -> AdminOut:
    return admin_out(admin)


@router.post("/change-password", response_model=Message)
async def change_password(data: ChangePasswordIn, admin: CurrentAdmin, request: Request, session: DbSession) -> Message:
    if admin.password_hash and not verify_password(data.current_password, admin.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Joriy parol noto'g'ri")
    problems = validate_password_strength(data.new_password)
    if problems:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "; ".join(problems))
    admin.password_hash = hash_password(data.new_password)
    admin.token_version += 1  # log out other sessions
    await log_action(session, "auth.password_changed", admin_id=admin.id, ip_address=client_ip(request))
    await session.commit()
    return Message(detail="Parol o'zgartirildi. Qayta kiring.")
