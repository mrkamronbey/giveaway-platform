"""/start for admins: a button that opens the Web App."""
from __future__ import annotations

import logging

from aiogram import Bot, F, Router
from aiogram.filters import BaseFilter, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import MenuButtonWebApp, Message, WebAppInfo
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.permissions import CHANNELS_WRITE, has_permission
from app.models import AdminUser
from app.services import referral_service as rs
from bot.context import make_ctx
from bot.keyboards.builders import admin_keyboard

router = Router(name="admin")
router.message.filter(F.chat.type == "private")
log = logging.getLogger(__name__)


class IsAdmin(BaseFilter):
    async def __call__(self, message: Message, session: AsyncSession) -> bool | dict:
        if message.from_user is None:
            return False
        admin = await session.scalar(
            select(AdminUser).where(AdminUser.telegram_id == message.from_user.id, AdminUser.is_active.is_(True))
        )
        return {"admin": admin} if admin else False


# A referral link (/start CODE) still opens the participant flow, so admins can try it out.
@router.message(CommandStart(deep_link=False, magic=~F.args), IsAdmin())
async def admin_start(message: Message, session: AsyncSession, bot: Bot, state: FSMContext, admin: AdminUser) -> None:
    await state.clear()
    # Keeps the admin's current username: the winners' prize button opens this chat by default.
    tg = message.from_user
    await rs.upsert_user(session, telegram_id=tg.id, username=tg.username, first_name=tg.first_name,
                         last_name=tg.last_name, language_code=tg.language_code)
    await session.commit()
    channels = has_permission(admin.role.permissions, CHANNELS_WRITE)
    ctx = await make_ctx(session, None)
    ctx.variables["first_name"] = message.from_user.first_name
    url = get_settings().WEBAPP_URL
    if not url.startswith("https://"):  # Telegram refuses any other scheme
        log.error("WEBAPP_URL is not an https:// address: %r", url)
        await message.answer("⚠️ Admin panel manzili sozlanmagan: .env dagi WEBAPP_URL ga https:// manzil yozing.",
                             reply_markup=admin_keyboard(ctx, "", channels=True) if channels else None)
        return
    await message.answer(ctx.t("admin_panel"), reply_markup=admin_keyboard(ctx, url, channels=channels))
    # Per-chat menu button — only this admin's chat gets it.
    await bot.set_chat_menu_button(
        chat_id=message.chat.id, menu_button=MenuButtonWebApp(text="Admin", web_app=WebAppInfo(url=url))
    )
