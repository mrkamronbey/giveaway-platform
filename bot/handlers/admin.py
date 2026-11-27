"""/admin — opens the winner-selection Web App for authorized admins only."""
from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import MenuButtonWebApp, Message, WebAppInfo
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import AdminUser
from bot.context import make_ctx
from bot.keyboards.builders import admin_keyboard

router = Router(name="admin")
router.message.filter(F.chat.type == "private")


@router.message(Command("admin"))
async def cmd_admin(message: Message, session: AsyncSession, bot: Bot) -> None:
    settings = get_settings()
    admin = await session.scalar(
        select(AdminUser).where(AdminUser.telegram_id == message.from_user.id, AdminUser.is_active.is_(True))
    )
    if admin is None or not settings.WEBAPP_URL:
        # Do not reveal that the command exists.
        ctx = await make_ctx(session, None)
        await message.answer(ctx.t("use_buttons"))
        return
    ctx = await make_ctx(session, None)
    await message.answer(ctx.t("admin_panel"), reply_markup=admin_keyboard(ctx, settings.WEBAPP_URL))
    # Per-chat menu button — only this admin's chat gets it.
    await bot.set_chat_menu_button(
        chat_id=message.chat.id,
        menu_button=MenuButtonWebApp(text="Admin", web_app=WebAppInfo(url=settings.WEBAPP_URL)),
    )
