"""Fixtures for database-backed tests (need SQLAlchemy + aiosqlite or PostgreSQL)."""
from __future__ import annotations

import os
from datetime import timedelta

import pytest

pytest.importorskip("sqlalchemy")
pytest.importorskip("pytest_asyncio")
if os.environ["DATABASE_URL"].startswith("sqlite"):
    pytest.importorskip("aiosqlite")

import pytest_asyncio  # noqa: E402

from app.core.database import SessionLocal, engine  # noqa: E402
from app.models import Base, Channel, Contest, ContestStatus  # noqa: E402
from app.services import referral_service as rs  # noqa: E402
from app.services.referral_service import now_utc  # noqa: E402
from app.services.settings_service import bootstrap  # noqa: E402


class FakeChecker:
    """Simulates getChatMember. ``members`` holds (chat_ref, telegram_id)."""

    def __init__(self) -> None:
        self.members: set[tuple[str, int]] = set()
        self.broken: set[str] = set()
        self.calls = 0

    def join(self, chat: str, tg: int) -> None:
        self.members.add((chat, tg))

    def leave(self, chat: str, tg: int) -> None:
        self.members.discard((chat, tg))

    def join_all(self, chats, tg: int) -> None:
        for c in chats:
            self.join(c, tg)

    async def __call__(self, chat, tg):
        self.calls += 1
        if str(chat) in self.broken:
            return None
        return (str(chat), tg) in self.members


CHATS = ["@chan_one", "@chan_two"]


@pytest_asyncio.fixture(autouse=True)
async def database():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as session:
        await bootstrap(session)
    rs_cache_clear()
    yield
    await engine.dispose()  # connections must not leak across event loops


def rs_cache_clear():
    from app.services import message_service

    message_service.invalidate_cache()


@pytest_asyncio.fixture
async def session():
    async with SessionLocal() as s:
        yield s


@pytest.fixture
def checker():
    return FakeChecker()


async def create_contest(status=ContestStatus.ACTIVE, min_referrals=2, winners_count=1, channels=CHATS, **kw) -> Contest:
    async with SessionLocal() as s:
        contest = Contest(
            title="Test konkurs", status=status, min_referrals=min_referrals, winners_count=winners_count,
            start_at=kw.pop("start_at", now_utc() - timedelta(hours=1)), end_at=kw.pop("end_at", now_utc() + timedelta(days=7)), **kw,
        )
        s.add(contest)
        await s.flush()
        for i, ch in enumerate(channels):
            s.add(Channel(contest_id=contest.id, title=f"Kanal {i + 1}", username=ch.lstrip("@"), invite_url=f"https://t.me/{ch.lstrip('@')}", sort_order=i))
        await s.commit()
        return contest


async def finish(contest_id: int) -> None:
    async with SessionLocal() as s:
        (await s.get(Contest, contest_id)).status = ContestStatus.FINISHED
        await s.commit()


async def start(contest_id: int | None, tg_id: int, code: str | None = None):
    async with SessionLocal() as s:
        user = await rs.upsert_user(s, telegram_id=tg_id, username=f"user{tg_id}", first_name=f"U{tg_id}", last_name=None, language_code="uz")
        contest, inviter = await rs.resolve_start(s, code)
        if inviter is None and contest_id is not None:
            contest = await s.get(Contest, contest_id)  # bot users pick the contest via /start link
        result = await rs.join_contest(s, user, contest, inviter)
        await s.commit()
        return result


async def register(contest_id: int, tg_id: int, checker: FakeChecker, code: str | None = None, subscribe=True, phone: str | None = None):
    """Full bot flow: /start → subscribe check → name → phone."""
    if subscribe:
        checker.join_all(CHATS, tg_id)
    join = await start(contest_id, tg_id, code)
    async with SessionLocal() as s:
        contest = await s.get(Contest, contest_id)
        p = await s.get(type(join.participant), join.participant.id)
        sub = await rs.verify_subscription(s, p, contest, tg_id, checker)
        await s.commit()
        if not sub.subscribed:
            return join, None
        await rs.set_full_name(s, p, "Test Foydalanuvchi")
        reg = await rs.set_phone(
            s, p, contest, phone or f"+99890{tg_id % 10_000_000:07d}", from_contact=True, contact_user_id=tg_id, sender_telegram_id=tg_id
        )
        await s.commit()
        return join, reg
