"""Bot messages, admin users, system settings, activity logs, media, health."""
from __future__ import annotations

import time
from pathlib import Path

import httpx
from fastapi import APIRouter, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select, text

from app.api.deps import CurrentAdmin, DbSession, client_ip, get_contest_or_404, paginate_params, require
from app.api.serializers import admin_out
from app.core import permissions as P
from app.core.config import get_settings
from app.core.passwords import hash_password, validate_password_strength
from app.core.tokens import verify_media
from app.models import AdminActivityLog, AdminRole, AdminUser, BotMessage, SystemSetting
from app.schemas import (
    AdminCreate,
    AdminOut,
    AdminUpdate,
    LogOut,
    MessageItem,
    MessageUpsert,
    Page,
    PreviewIn,
    RoleOut,
    SettingOut,
    SettingUpdate,
)
from app.services import message_service
from app.services.audit import log_action
from app.services.default_messages import DEFAULT_MESSAGES
from app.services.settings_service import DEFAULT_SYSTEM_SETTINGS, set_setting
from app.services.telegram_api import TelegramAPIError
from app.services.telegram_html import html_error, is_html_message
from app.services.templating import SUPPORTED_VARIABLES, render_template, unknown_placeholders
from app.services.winner_notify import normalize_username

router = APIRouter(prefix="/api", tags=["admin"])

# ----------------------------------------------------------------- bot messages


@router.get("/messages", response_model=list[MessageItem])
async def list_messages(session: DbSession, _: AdminUser = require(P.CONTESTS_READ), contest_id: int | None = None, language: str = "uz") -> list[MessageItem]:
    rows = (
        await session.scalars(
            select(BotMessage).where(
                BotMessage.language == language,
                (BotMessage.contest_id.is_(None)) | (BotMessage.contest_id == contest_id) if contest_id else BotMessage.contest_id.is_(None),
            )
        )
    ).all()
    globals_ = {r.key: r for r in rows if r.contest_id is None}
    contest_rows = {r.key: r for r in rows if r.contest_id is not None}
    items = []
    for key, spec in DEFAULT_MESSAGES.items():
        g, c = globals_.get(key), contest_rows.get(key)
        items.append(
            MessageItem(
                key=key, title=spec["title"], default_text=spec["text"],
                global_text=g.text if g else None, global_id=g.id if g else None,
                contest_text=c.text if c else None, contest_id_override=c.id if c else None,
                effective_text=(c or g).text if (c or g) else spec["text"],
            )
        )
    return items


@router.put("/messages", response_model=dict)
async def upsert_message(data: MessageUpsert, request: Request, session: DbSession, admin: AdminUser = require(P.MESSAGES_WRITE)) -> dict:
    if data.key not in DEFAULT_MESSAGES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Noma'lum xabar kaliti")
    if is_html_message(data.key) and (problem := html_error(data.text)):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, problem)
    if data.contest_id is not None:
        await get_contest_or_404(session, data.contest_id)
    scope = BotMessage.contest_id.is_(None) if data.contest_id is None else BotMessage.contest_id == data.contest_id
    row = await session.scalar(select(BotMessage).where(scope, BotMessage.key == data.key, BotMessage.language == data.language))
    if row is None:
        row = BotMessage(contest_id=data.contest_id, key=data.key, language=data.language, text=data.text, updated_by_id=admin.id)
        session.add(row)
    else:
        row.text = data.text
        row.updated_by_id = admin.id
    await log_action(session, "message.updated", admin_id=admin.id, entity_type="bot_message", entity_id=data.key,
                     details={"contest_id": data.contest_id, "language": data.language}, ip_address=client_ip(request))
    await session.commit()
    message_service.invalidate_cache()
    return {"id": row.id, "unknown_variables": sorted(unknown_placeholders(data.text))}


@router.delete("/messages/{message_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None, response_class=Response)
async def reset_message(message_id: int, request: Request, session: DbSession, admin: AdminUser = require(P.MESSAGES_WRITE)) -> None:
    row = await session.get(BotMessage, message_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Topilmadi")
    await session.delete(row)
    await log_action(session, "message.reset", admin_id=admin.id, entity_type="bot_message", entity_id=row.key, ip_address=client_ip(request))
    await session.commit()
    message_service.invalidate_cache()


@router.get("/messages/variables", response_model=dict)
async def message_variables(_: CurrentAdmin) -> dict:
    return SUPPORTED_VARIABLES


@router.post("/messages/preview", response_model=dict)
async def preview_message(data: PreviewIn, _: CurrentAdmin) -> dict:
    sample = {
        "first_name": "Alisher", "full_name": "Alisher Navoiy", "username": "@alisher",
        "referral_link": f"https://t.me/{get_settings().BOT_USERNAME}?start=AbCdEf2345", "valid_referrals": 7,
        "total_invited": 9, "remaining_referrals": 3, "minimum_referrals": 10, "total_participants": 1520,
        "eligibility_status": "⏳ Hali g'oliblikka da'vogar emassiz", "contest_title": "Katta konkurs",
        "start_at": "01.12.2026 10:00", "end_at": "31.12.2026 23:59", "starts_in": "2 kun 3 soat",
        "missing_channels": "• Kanal 1\n• Kanal 2", "invited_name": "Bobur Mirzo", "channel_title": "Kanal 1",
        "rating_rows": "1. Alisher Navoiy - 25 🪙\n2. Bobur Mirzo - 18 🪙", "my_rank": 14, "rating_total": 1520,
        "winner_position": 1,
    }
    return {"rendered": render_template(data.text, sample), "unknown_variables": sorted(unknown_placeholders(data.text))}


# ----------------------------------------------------------------------- admins


async def _role(session, name: str) -> AdminRole:
    role = await session.scalar(select(AdminRole).where(AdminRole.name == name))
    if role is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Rol topilmadi")
    return role


async def _ensure_other_super_admin(session, admin: AdminUser) -> None:
    count = await session.scalar(
        select(func.count()).select_from(AdminUser).join(AdminRole).where(
            AdminRole.name == P.ROLE_SUPER_ADMIN, AdminUser.is_active.is_(True), AdminUser.id != admin.id
        )
    )
    if not count:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Kamida bitta faol Super Admin qolishi kerak")


@router.get("/admins/roles", response_model=list[RoleOut])
async def roles(session: DbSession, _: CurrentAdmin) -> list[AdminRole]:
    return list((await session.scalars(select(AdminRole).order_by(AdminRole.id))).all())


@router.get("/admins", response_model=list[AdminOut])
async def list_admins(session: DbSession, _: AdminUser = require(P.ADMINS_MANAGE)) -> list[AdminOut]:
    rows = (await session.scalars(select(AdminUser).order_by(AdminUser.id))).unique().all()
    return [admin_out(a) for a in rows]


@router.post("/admins", response_model=AdminOut, status_code=status.HTTP_201_CREATED)
async def create_admin(data: AdminCreate, request: Request, session: DbSession, admin: AdminUser = require(P.ADMINS_MANAGE)) -> AdminOut:
    if await session.scalar(select(AdminUser.id).where(AdminUser.username == data.username)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Bunday login mavjud")
    if data.telegram_id and await session.scalar(select(AdminUser.id).where(AdminUser.telegram_id == data.telegram_id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Bu Telegram ID boshqa adminga biriktirilgan")
    if data.password:
        problems = validate_password_strength(data.password)
        if problems:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "; ".join(problems))
    role = await _role(session, data.role)
    new = AdminUser(
        username=data.username, full_name=data.full_name, telegram_id=data.telegram_id, role_id=role.id, is_active=True,
        password_hash=hash_password(data.password) if data.password else None,
    )
    session.add(new)
    await session.flush()
    await log_action(session, "admin.created", admin_id=admin.id, entity_type="admin", entity_id=new.id,
                     details={"username": new.username, "role": role.name}, ip_address=client_ip(request))
    await session.commit()
    await session.refresh(new)
    return admin_out(new)


@router.patch("/admins/{admin_id}", response_model=AdminOut)
async def update_admin(admin_id: int, data: AdminUpdate, request: Request, session: DbSession, admin: AdminUser = require(P.ADMINS_MANAGE)) -> AdminOut:
    target = await session.get(AdminUser, admin_id)
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Admin topilmadi")
    changes = data.model_dump(exclude_unset=True)
    demoting = target.role.name == P.ROLE_SUPER_ADMIN and (
        (data.role is not None and data.role != P.ROLE_SUPER_ADMIN) or data.is_active is False
    )
    if demoting:
        await _ensure_other_super_admin(session, target)
    if target.id == admin.id and data.is_active is False:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "O'zingizni o'chira olmaysiz")
    if data.full_name is not None:
        target.full_name = data.full_name
    if "telegram_id" in changes:
        if data.telegram_id and await session.scalar(select(AdminUser.id).where(AdminUser.telegram_id == data.telegram_id, AdminUser.id != target.id)):
            raise HTTPException(status.HTTP_409_CONFLICT, "Bu Telegram ID boshqa adminga biriktirilgan")
        target.telegram_id = data.telegram_id
    if data.role is not None:
        target.role_id = (await _role(session, data.role)).id
        target.token_version += 1
    if data.is_active is not None:
        target.is_active = data.is_active
        target.token_version += 1
    if data.password:
        problems = validate_password_strength(data.password)
        if problems:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "; ".join(problems))
        target.password_hash = hash_password(data.password)
        target.token_version += 1
    changes.pop("password", None)
    await log_action(session, "admin.updated", admin_id=admin.id, entity_type="admin", entity_id=target.id, details=changes, ip_address=client_ip(request))
    await session.commit()
    session.expire(target, ["role"])
    await session.refresh(target)
    return admin_out(target)


# --------------------------------------------------------------------- settings


@router.get("/settings", response_model=list[SettingOut])
async def list_settings(session: DbSession, _: CurrentAdmin) -> list[SystemSetting]:
    return list((await session.scalars(select(SystemSetting).order_by(SystemSetting.key))).all())


@router.put("/settings/{key}", response_model=SettingOut)
async def update_setting(key: str, data: SettingUpdate, request: Request, session: DbSession, admin: AdminUser = require(P.SETTINGS_WRITE)) -> SystemSetting:
    if key not in DEFAULT_SYSTEM_SETTINGS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Noma'lum sozlama")
    if key.startswith("membership_check") and data.value is not None:
        try:
            if int(data.value) < 1:
                raise ValueError
        except (TypeError, ValueError) as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Musbat butun son kiriting") from exc
    if key == "prize_contact_username":
        try:
            data.value = normalize_username(data.value)
        except ValueError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Username noto'g'ri. Masalan: @username") from exc
    if key == "winner_notify_delay" and data.value is not None:
        if isinstance(data.value, bool) or not isinstance(data.value, int | float) or not 0 <= data.value <= 3600:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "0 dan 3600 gacha son kiriting")
    row = await set_setting(session, key, data.value)
    await log_action(session, "settings.updated", admin_id=admin.id, entity_type="setting", entity_id=key, details={"value": data.value}, ip_address=client_ip(request))
    await session.commit()
    return row


# ------------------------------------------------------------------------- logs


@router.get("/logs", response_model=Page[LogOut])
async def list_logs(
    session: DbSession,
    _: AdminUser = require(P.LOGS_READ),
    action: str | None = Query(default=None, max_length=64),
    admin_id: int | None = None,
    entity_type: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> Page[LogOut]:
    page, page_size = paginate_params(page, page_size)
    stmt = select(AdminActivityLog)
    if action:
        stmt = stmt.where(AdminActivityLog.action.ilike(f"{action}%"))
    if admin_id:
        stmt = stmt.where(AdminActivityLog.admin_id == admin_id)
    if entity_type:
        stmt = stmt.where(AdminActivityLog.entity_type == entity_type)
    total = await session.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    rows = (await session.scalars(stmt.order_by(AdminActivityLog.id.desc()).offset((page - 1) * page_size).limit(page_size))).unique().all()
    items = [
        LogOut(
            id=r.id, admin_id=r.admin_id, admin_username=r.admin.username if r.admin else None, action=r.action,
            entity_type=r.entity_type, entity_id=r.entity_id, details=r.details, ip_address=r.ip_address, created_at=r.created_at,
        )
        for r in rows
    ]
    return Page(items=items, total=int(total or 0), page=page, page_size=page_size)


# ------------------------------------------------------------------- media/health


@router.get("/media/avatar/{telegram_id}", include_in_schema=False)
async def avatar(telegram_id: int, request: Request, exp: int = 0, sig: str = "") -> FileResponse:
    settings = get_settings()
    if not verify_media(f"avatar:{telegram_id}", exp, sig, settings.SECRET_KEY):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Signature invalid")
    folder = Path(settings.MEDIA_DIR) / "avatars"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{telegram_id}.jpg"
    missing_marker = folder / f"{telegram_id}.none"
    day = 86400
    if path.exists() and time.time() - path.stat().st_mtime < day:
        return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})
    if missing_marker.exists() and time.time() - missing_marker.stat().st_mtime < day:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No photo")
    try:
        data = await request.app.state.telegram.download_profile_photo(telegram_id)
    except (TelegramAPIError, httpx.HTTPError) as exc:  # temporary: do not remember it as "no photo"
        if path.exists():
            return FileResponse(path, media_type="image/jpeg")
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Telegram unavailable") from exc
    if not data:
        missing_marker.touch()
        if path.exists():
            return FileResponse(path, media_type="image/jpeg")
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No photo")
    path.write_bytes(data)
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@router.get("/health", tags=["health"])
async def health(session: DbSession) -> dict:
    result = {"status": "ok", "database": "ok", "redis": "disabled"}
    try:
        await session.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        result["database"] = "error"
        result["status"] = "degraded"
    settings = get_settings()
    if settings.REDIS_URL:
        try:
            import redis.asyncio as redis

            client = redis.from_url(settings.REDIS_URL)
            await client.ping()
            await client.aclose()
            result["redis"] = "ok"
        except Exception:  # noqa: BLE001
            result["redis"] = "error"
            result["status"] = "degraded"
    if result["status"] != "ok":
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, result)
    return result
