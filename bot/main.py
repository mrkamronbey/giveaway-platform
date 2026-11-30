"""Telegram bot entry point:  python -m bot.main"""
from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.logging import setup_logging
from app.services.settings_service import bootstrap
from bot.handlers import admin, channel_events, channel_setup, menu, registration, start
from bot.middlewares import DbSessionMiddleware, ThrottlingMiddleware
from bot.middlewares.outgoing import OutgoingMiddleware

log = logging.getLogger("bot")

# Everything else is done with buttons.
COMMANDS = [BotCommand(command="start", description="Boshlash")]


def build_dispatcher() -> Dispatcher:
    dp = Dispatcher()
    dp.update.outer_middleware(DbSessionMiddleware())
    throttle = ThrottlingMiddleware(0.4)
    dp.message.middleware(throttle)
    dp.callback_query.middleware(throttle)
    # order matters: specific commands first, catch-all text handlers last
    dp.include_routers(admin.router, channel_setup.router, start.router, menu.router, channel_events.router, registration.router)
    return dp


async def main() -> None:
    setup_logging()
    settings = get_settings()
    async with SessionLocal() as session:
        await bootstrap(session)
    bot = Bot(settings.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    bot.session.middleware(OutgoingMiddleware())
    dp = build_dispatcher()
    try:
        me = await bot.get_me()  # fails fast on an invalid BOT_TOKEN
        if me.username and me.username.lower() != settings.BOT_USERNAME.lower():
            log.warning("BOT_USERNAME=%s but token belongs to @%s — referral links will be wrong!", settings.BOT_USERNAME, me.username)
        await bot.set_my_commands(COMMANDS)
        await bot.delete_webhook(drop_pending_updates=False)
        log.info("bot @%s started", me.username)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await bot.session.close()
        if channel_setup._client is not None:
            await channel_setup._client.close()


if __name__ == "__main__":
    asyncio.run(main())
