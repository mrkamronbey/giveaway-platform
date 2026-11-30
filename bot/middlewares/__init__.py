from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from app.core.database import SessionLocal
from bot.middlewares.outgoing import current_session, track_writes


class DbSessionMiddleware(BaseMiddleware):
    """Opens one AsyncSession per update; handlers commit explicitly."""

    async def __call__(
        self, handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]], event: TelegramObject, data: dict[str, Any]
    ) -> Any:
        async with SessionLocal() as session:
            data["session"] = session
            track_writes(session)
            token = current_session.set(session)
            try:
                return await handler(event, data)
            except Exception:
                await session.rollback()
                raise
            finally:
                current_session.reset(token)


class ThrottlingMiddleware(BaseMiddleware):
    """Drops updates from a user arriving faster than ``rate`` seconds apart."""

    def __init__(self, rate: float = 0.4) -> None:
        self.rate = rate
        self._last: dict[int, float] = {}

    async def __call__(self, handler, event: TelegramObject, data: dict[str, Any]) -> Any:
        user = getattr(event, "from_user", None)
        if user is not None:
            now = time.monotonic()
            last = self._last.get(user.id, 0.0)
            if now - last < self.rate:
                if isinstance(event, CallbackQuery):
                    await event.answer("⏳")
                return None
            self._last[user.id] = now
            if len(self._last) > 100_000:
                self._last.clear()
        return await handler(event, data)


__all__ = ["DbSessionMiddleware", "ThrottlingMiddleware", "Message"]
