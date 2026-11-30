"""Middleware around every Telegram request the bot sends."""
from __future__ import annotations

import asyncio
import logging
from contextvars import ContextVar

from aiogram.client.session.middlewares.base import BaseRequestMiddleware
from aiogram.exceptions import TelegramRetryAfter
from aiogram.methods import GetUpdates
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.telegram_rate import MAX_PER_SECOND, SharedBudget

log = logging.getLogger(__name__)

_MAX_RETRY_AFTER = 30

# The DB session of the update being handled in this task.
current_session: ContextVar[AsyncSession | None] = ContextVar("current_session", default=None)


def track_writes(session: AsyncSession) -> None:
    sync = session.sync_session

    @event.listens_for(sync, "after_flush")
    def _wrote(s, _ctx) -> None:
        s.info["wrote"] = True

    def _clean(s) -> None:
        s.info.pop("wrote", None)

    event.listen(sync, "after_commit", _clean)
    event.listen(sync, "after_rollback", _clean)


async def release_connection() -> None:
    """Return the pooled connection before waiting on Telegram.

    Only for read-only transactions: pending writes are never committed here.
    """
    session = current_session.get()
    if session is None or not session.in_transaction() or session.in_nested_transaction():
        return
    if session.info.get("wrote") or session.new or session.dirty or session.deleted:
        return
    await session.commit()  # nothing to write; expire_on_commit=False keeps objects usable


class OutgoingMiddleware(BaseRequestMiddleware):
    def __init__(self) -> None:
        self.budget = SharedBudget(MAX_PER_SECOND)

    async def __call__(self, make_request, bot, method):
        if isinstance(method, GetUpdates):  # long polling
            return await make_request(bot, method)
        await release_connection()
        for attempt in range(3):
            await self.budget.wait()
            try:
                return await make_request(bot, method)
            except TelegramRetryAfter as exc:
                if attempt == 2 or exc.retry_after > _MAX_RETRY_AFTER:
                    raise
                log.warning("flood control on %s, sleeping %ss", type(method).__name__, exc.retry_after)
                await asyncio.sleep(exc.retry_after + 0.5)
