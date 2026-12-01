from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.passwords import hash_password, validate_password_strength
from app.core.permissions import DEFAULT_ROLES, ROLE_SUPER_ADMIN
from app.models import AdminRole, AdminUser, SystemSetting

DEFAULT_SYSTEM_SETTINGS: dict[str, tuple[Any, str]] = {
    "membership_check_interval_minutes": (None, "Obunani qayta tekshirish oralig'i (daqiqa). Bo'sh = .env qiymati"),
    "membership_check_batch_size": (None, "Bir martalik tekshiruvdagi ishtirokchilar soni. Bo'sh = .env qiymati"),
    "default_timezone": ("Asia/Tashkent", "Standart vaqt zonasi"),
    "default_language": ("uz", "Standart til"),
    "registration_followup_delay": (2.5, "Ro'yxatdan o'tgandan keyingi taklif xabari kechikishi (soniya)"),
    "prize_contact_username": (None, "«Sovg'amni olish» tugmasi kimning chatini ochadi. Bo'sh = g'olibni aniqlagan admin"),
    "winner_notify_delay": (15, "G'olibga xabar necha soniyadan keyin ketadi. Sahnadagi animatsiya taxminan 12 soniya"),
    "maintenance_mode": (False, "Texnik ishlar rejimi: bot yangi foydalanuvchilarni qabul qilmaydi"),
}


async def get_setting(session: AsyncSession, key: str, default: Any = None) -> Any:
    row = await session.get(SystemSetting, key)
    if row is None or row.value is None:
        return default
    return row.value


async def set_setting(session: AsyncSession, key: str, value: Any) -> SystemSetting:
    row = await session.get(SystemSetting, key)
    if row is None:
        row = SystemSetting(key=key, value=value, description=DEFAULT_SYSTEM_SETTINGS.get(key, (None, None))[1])
        session.add(row)
    else:
        row.value = value
    await session.flush()
    return row


async def bootstrap(session: AsyncSession) -> None:
    """Idempotent seed: roles, default settings, optional initial super admin.

    Several services (api workers, bot, worker, scheduler) call this on start-up
    at the same time; a unique-constraint race is harmless, so retry once.
    """
    for attempt in range(3):
        try:
            await _bootstrap(session)
            return
        except IntegrityError:
            await session.rollback()
            if attempt == 2:
                raise


async def _bootstrap(session: AsyncSession) -> None:
    for name, spec in DEFAULT_ROLES.items():
        role = await session.scalar(select(AdminRole).where(AdminRole.name == name))
        if role is None:
            session.add(AdminRole(name=name, title=spec["title"], permissions=spec["permissions"]))
    for key, (value, description) in DEFAULT_SYSTEM_SETTINGS.items():
        if await session.get(SystemSetting, key) is None:
            session.add(SystemSetting(key=key, value=value, description=description))
    await session.flush()

    settings = get_settings()
    if settings.INITIAL_ADMIN_USERNAME and settings.INITIAL_ADMIN_PASSWORD:
        exists = await session.scalar(select(AdminUser.id).limit(1))
        if not exists:
            password = settings.INITIAL_ADMIN_PASSWORD
            problems = validate_password_strength(password)
            if "CHANGE_ME" in password:
                problems.append("namunaviy parolni almashtiring")
            if problems:
                raise RuntimeError("INITIAL_ADMIN_PASSWORD: " + "; ".join(problems))
            role = await session.scalar(select(AdminRole).where(AdminRole.name == ROLE_SUPER_ADMIN))
            session.add(
                AdminUser(
                    username=settings.INITIAL_ADMIN_USERNAME.lower(),
                    full_name="Super Admin",
                    password_hash=hash_password(settings.INITIAL_ADMIN_PASSWORD),
                    telegram_id=settings.INITIAL_ADMIN_TELEGRAM_ID,
                    role_id=role.id,
                    is_active=True,
                )
            )
    await session.commit()
