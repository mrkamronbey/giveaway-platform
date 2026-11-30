"""Telegram request budget shared by the bot, API and worker processes.

The limit belongs to the bot token, not to a process, so requests are counted
per second in Redis. Without Redis only the per-process limits apply.
"""
from __future__ import annotations

import asyncio
import logging
import time

from app.core.config import get_settings

log = logging.getLogger(__name__)

MAX_PER_SECOND = 28  # Telegram allows about 30
BULK_PER_SECOND = 20  # the worker's sweep leaves room for live users


class SharedBudget:
    def __init__(self, cap: int) -> None:
        self.cap = cap
        self._redis = None
        self._retry_at = 0.0  # Redis is skipped until then after a failure
        if url := get_settings().REDIS_URL:
            import redis.asyncio as redis

            self._redis = redis.from_url(url, socket_timeout=1, socket_connect_timeout=1)

    async def wait(self) -> None:
        if self._redis is None or time.monotonic() < self._retry_at:
            return
        try:
            while True:
                now = time.time()
                key = f"tg:budget:{int(now)}"
                async with self._redis.pipeline(transaction=True) as pipe:
                    pipe.incr(key)
                    pipe.expire(key, 5)
                    used, _ = await pipe.execute()
                if used <= self.cap:
                    return
                await self._redis.decr(key)  # give the slot back
                await asyncio.sleep(int(now) + 1 - now + 0.01)
        except Exception:  # noqa: BLE001 - a Redis outage must not stop the bot
            log.warning("shared Telegram budget unavailable")
            self._retry_at = time.monotonic() + 10

    async def close(self) -> None:
        if self._redis is not None:
            await self._redis.aclose()
