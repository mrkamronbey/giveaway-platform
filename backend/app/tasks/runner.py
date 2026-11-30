"""Background job runner.

    python -m app.tasks.runner scheduler   # contest status automation
    python -m app.tasks.runner worker      # membership monitoring + notifications

Uses APScheduler (AsyncIOScheduler). A Redis lock (if REDIS_URL is set)
guarantees only one instance of each job runs even if the service is scaled.
"""
from __future__ import annotations

import asyncio
import logging
import signal
import sys
from contextlib import asynccontextmanager

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.logging import setup_logging
from app.services.contest_service import run_status_tick
from app.services.settings_service import bootstrap
from app.services.telegram_api import TelegramClient
from app.services.telegram_rate import BULK_PER_SECOND
from app.tasks.membership import run_membership_cycle

log = logging.getLogger("app.tasks")


@asynccontextmanager
async def distributed_lock(name: str, ttl: int):
    settings = get_settings()
    if not settings.REDIS_URL:
        yield True
        return
    import redis.asyncio as redis

    client = redis.from_url(settings.REDIS_URL)
    key = f"lock:{name}"
    acquired = await client.set(key, "1", nx=True, ex=ttl)
    try:
        yield bool(acquired)
    finally:
        if acquired:
            await client.delete(key)
        await client.aclose()


async def contest_job() -> None:
    async with distributed_lock("contest_tick", 120) as ok:
        if not ok:
            return
        async with SessionLocal() as session:
            await run_status_tick(session)


async def membership_job(client: TelegramClient) -> None:
    async with distributed_lock("membership_cycle", 3600) as ok:
        if not ok:
            return
        await run_membership_cycle(SessionLocal, client.is_member, client.send_message)


async def main(mode: str) -> None:
    setup_logging()
    settings = get_settings()
    async with SessionLocal() as session:
        await bootstrap(session)

    scheduler = AsyncIOScheduler(timezone="UTC")
    client: TelegramClient | None = None
    if mode == "scheduler":
        scheduler.add_job(contest_job, "interval", seconds=settings.CONTEST_TICK_SECONDS, max_instances=1, coalesce=True, id="contest_tick")
        await contest_job()
    elif mode == "worker":
        client = TelegramClient(cap=BULK_PER_SECOND)
        scheduler.add_job(membership_job, "interval", minutes=1, args=[client], max_instances=1, coalesce=True, id="membership")
    else:
        raise SystemExit(f"unknown mode {mode!r} (use 'scheduler' or 'worker')")

    scheduler.start()
    log.info("%s started", mode)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:  # pragma: no cover - windows
            pass
    await stop.wait()
    scheduler.shutdown(wait=False)
    if client:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "scheduler"))
