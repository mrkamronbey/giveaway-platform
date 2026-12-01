"""The admins learn at once that the bot is no longer an administrator of a mandatory channel."""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest
from aiogram.exceptions import TelegramForbiddenError
from aiogram.methods import SendMessage
from aiogram.types import Chat, ChatMemberAdministrator, ChatMemberBanned, ChatMemberLeft, ChatMemberMember, ChatMemberUpdated
from aiogram.types import User as TgUser
from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import AdminUser, Channel, Contest, ContestParticipant, ContestStatus, WinnerDraw
from app.services.channel_alerts import alert_admins, run_channel_check, set_admin_status
from app.services.telegram_api import TelegramAPIError
from tests.integration.conftest import create_contest, register
from tests.integration.test_api import FakeTelegram, client, login, make_admin  # noqa: F401
from tests.integration.test_bot_handlers import _dispatcher, tg  # noqa: F401

BOSS, HELPER, MOD = 501, 502, 503
CHAT = -1000000000001
BOT = TgUser(id=42, is_bot=True, first_name="Bot")
WHO = TgUser(id=900, is_bot=False, first_name="Kim<dir>", username="kimdir")


def _member(status):
    if status == "administrator":
        rights = {k: False for k, f in ChatMemberAdministrator.model_fields.items() if f.is_required() and k not in ("user",)}
        return ChatMemberAdministrator(user=BOT, **rights)
    return {"left": ChatMemberLeft(user=BOT), "kicked": ChatMemberBanned(user=BOT, until_date=0), "member": ChatMemberMember(user=BOT)}[status]


async def _event(tg, status, old="administrator"):  # noqa: F811
    await tg.feed(my_chat_member=ChatMemberUpdated(
        chat=Chat(id=CHAT, type="channel", username="chan_one", title="K"), from_user=WHO, date=datetime.now(UTC),
        old_chat_member=_member(old), new_chat_member=_member(status),
    ))


async def _admins():
    await make_admin("boss", "super_admin", BOSS)
    await make_admin("helper", "admin", HELPER)
    await make_admin("mod", "moderator", MOD)
    off = await make_admin("off", "admin", 504)
    await make_admin("web_only", "admin")
    async with SessionLocal() as s:
        (await s.get(AdminUser, off.id)).is_active = False
        await s.commit()


async def _contest(admin=True, **kw):
    c = await create_contest(**kw)
    async with SessionLocal() as s:
        for ch in (await s.scalars(select(Channel).where(Channel.contest_id == c.id))).all():
            ch.bot_is_admin = admin
        await s.commit()
    return c


async def _flag(username="chan_one"):
    async with SessionLocal() as s:
        return list((await s.scalars(select(Channel.bot_is_admin).where(Channel.username == username))).all())


def _to(tg, uid):  # noqa: F811
    return [m.text for m in tg.session.sent(uid)]


@pytest.mark.parametrize("status", ["left", "kicked", "member"])
async def test_lost_rights_are_reported_at_once(tg, status):  # noqa: F811
    await _admins()
    await _contest()
    await _event(tg, status)
    (text,) = _to(tg, BOSS)
    assert "admin emas" in text and "«Kanal 1» (@chan_one)" in text and "«Test konkurs»" in text
    assert "Kim&lt;dir&gt; (@kimdir)" in text and "startchannel&amp;admin=" in text
    assert _to(tg, HELPER) == [text]
    assert not _to(tg, MOD) and not _to(tg, 504)  # may not manage channels / switched off
    assert await _flag() == [False]
    await _event(tg, "kicked", old=status)
    assert len(_to(tg, BOSS)) == 1  # the same trouble is reported once


async def test_return_is_reported_and_everybody_is_checked_again(tg, checker):  # noqa: F811
    await _admins()
    c = await _contest()
    await register(c.id, 1, checker)
    await _event(tg, "left")
    tg.session.clear()
    await _event(tg, "administrator", old="left")
    (text,) = _to(tg, BOSS)
    assert "yana kanal admini" in text and await _flag() == [True]
    async with SessionLocal() as s:
        assert (await s.scalar(select(ContestParticipant))).subscription_checked_at is None
        assert (await s.scalar(select(Channel).where(Channel.username == "chan_one"))).chat_id == CHAT


async def test_first_time_admin_is_not_news_but_first_time_missing_is(tg):  # noqa: F811
    await _admins()
    await _contest(admin=None)
    await _event(tg, "administrator", old="left")
    assert not _to(tg, BOSS) and await _flag() == [True]
    await _event(tg, "administrator")  # rights edited, still an admin
    assert not _to(tg, BOSS)


@pytest.mark.parametrize(("status", "confirmed", "expected"), [
    (ContestStatus.DRAFT, False, 0), (ContestStatus.SCHEDULED, False, 1), (ContestStatus.PAUSED, False, 1),
    (ContestStatus.FINISHED, False, 1), (ContestStatus.FINISHED, True, 0), (ContestStatus.CANCELLED, False, 0),
])
async def test_only_contests_that_still_need_the_channel(tg, status, confirmed, expected):  # noqa: F811
    await _admins()
    c = await _contest(status=status)
    if confirmed:
        async with SessionLocal() as s:
            s.add(WinnerDraw(contest_id=c.id, status="CONFIRMED", winners_requested=1, eligible_count=1, total_participants=1,
                             min_referrals_at_draw=0, algorithm="a", seed="0", snapshot_hash="0", eligible_snapshot=[1]))
            await s.commit()
    await _event(tg, "left")
    assert len(_to(tg, BOSS)) == expected and await _flag() == [False]


@pytest.mark.parametrize("field", ["is_active", "deleted_at", "contest_deleted"])
async def test_unused_channel_is_silent(tg, field):  # noqa: F811
    await _admins()
    c = await _contest()
    async with SessionLocal() as s:
        ch = await s.scalar(select(Channel).where(Channel.username == "chan_one"))
        if field == "is_active":
            ch.is_active = False
        elif field == "deleted_at":
            ch.deleted_at = datetime.now(UTC)
        else:
            (await s.get(Contest, c.id)).deleted_at = datetime.now(UTC)
        await s.commit()
    await _event(tg, "left")
    assert not _to(tg, BOSS)


async def test_one_alert_for_a_channel_of_two_contests(tg):  # noqa: F811
    await _admins()
    await _contest()
    b = await _contest()
    async with SessionLocal() as s:
        (await s.get(Contest, b.id)).title = "Ikkinchi"
        await s.commit()
    await _event(tg, "left")
    (text,) = _to(tg, BOSS)
    assert "«Test konkurs», «Ikkinchi»" in text and await _flag() == [False, False]


async def test_foreign_channel_is_ignored(tg):  # noqa: F811
    await _admins()
    await _event(tg, "left")
    assert not tg.session.calls


async def test_unreachable_admin_does_not_hide_it_from_others(tg, monkeypatch):  # noqa: F811
    await _admins()
    await _contest()
    real = tg.session.make_request

    async def refuse(bot, method, timeout=None):
        if isinstance(method, SendMessage) and method.chat_id == BOSS:
            raise TelegramForbiddenError(method=method, message="bot was blocked by the user")
        return await real(bot, method, timeout)

    monkeypatch.setattr(tg.session, "make_request", refuse)
    await _event(tg, "left")
    assert len(_to(tg, HELPER)) == 1


class Api:
    """The worker's Telegram client. Unlisted chats: the bot is an administrator."""

    def __init__(self):
        self.status, self.sent, self.calls = {}, [], []

    async def call(self, method, **params):
        self.calls.append(method)
        if method == "getMe":
            if error := self.status.get("getMe"):
                raise error
            return {"id": 42}
        answer = self.status.get(params["chat_id"], "administrator")
        await asyncio.sleep(0.01)
        if isinstance(answer, Exception):
            raise answer
        return {"status": answer}

    async def send_message(self, chat_id, text, **kw):
        self.sent.append((chat_id, text))
        return True


@pytest.mark.parametrize("answer", ["member", "left", TelegramAPIError(403, "bot was kicked"),
                                    TelegramAPIError(400, "member list is inaccessible")])
async def test_worker_finds_a_missed_change(answer):
    await _admins()
    await _contest()
    api = Api()
    api.status["@chan_two"] = answer
    assert await run_channel_check(SessionLocal, api) == 1
    assert [c for c, _ in api.sent] == [BOSS, HELPER] and "Kanal 2" in api.sent[0][1] and "Kim:" not in api.sent[0][1]
    assert await run_channel_check(SessionLocal, api) == 0 and len(api.sent) == 2  # reported once
    api.status.clear()
    assert await run_channel_check(SessionLocal, api) == 1 and "yana kanal admini" in api.sent[-1][1]


@pytest.mark.parametrize("code", [0, 401, 429, 500])
async def test_worker_does_not_cry_wolf_when_telegram_is_down(code):
    await _admins()
    await _contest()
    api = Api()
    api.status.update(dict.fromkeys(("@chan_one", "@chan_two"), TelegramAPIError(code, "x")))
    assert await run_channel_check(SessionLocal, api) == 0 and not api.sent and await _flag() == [True]
    api.status = {"getMe": TelegramAPIError(code, "x")}
    assert await run_channel_check(SessionLocal, api) == 0 and not api.sent


async def test_worker_asks_nothing_without_live_contests():
    await _contest(status=ContestStatus.DRAFT)
    api = Api()
    assert await run_channel_check(SessionLocal, api) == 0 and not api.calls


async def test_bot_and_worker_report_one_change_once(tg):  # noqa: F811
    await _admins()
    await _contest()
    api = Api()
    api.status["@chan_one"] = api.status[CHAT] = "left"
    await asyncio.gather(_event(tg, "left"), run_channel_check(SessionLocal, api), run_channel_check(SessionLocal, api))
    assert len(_to(tg, BOSS)) + len([c for c, _ in api.sent if c == BOSS]) == 1


async def test_panel_check_keeps_the_status_when_telegram_is_down(client, monkeypatch):  # noqa: F811
    await make_admin("boss", "super_admin")
    h = await login(client, "boss")
    await _contest()
    async with SessionLocal() as s:
        cid = await s.scalar(select(Channel.id).where(Channel.username == "chan_one"))
    for code, stored in ((0, True), (400, False)):
        async def fail(self, chat, code=code):
            raise TelegramAPIError(code, "x")

        monkeypatch.setattr(FakeTelegram, "bot_status_in", fail)
        r = await client.post(f"/api/channels/{cid}/verify", headers=h)
        assert r.json()["ok"] is False and await _flag() == [stored]


def test_bot_asks_telegram_for_its_own_status_updates():
    assert "my_chat_member" in _dispatcher().resolve_used_update_types()


async def test_recheck_never_waits_for_a_registration(checker):
    """Waiting on participant rows here could deadlock with registrations and lose the alert."""
    c = await _contest(admin=False)
    await register(c.id, 1, checker)
    await register(c.id, 2, checker)
    async with SessionLocal() as busy, SessionLocal() as s:
        if s.get_bind().dialect.name != "postgresql":
            pytest.skip("needs real row locks")
        locked = await busy.scalar(select(ContestParticipant.id).order_by(ContestParticipant.id).limit(1).with_for_update())
        ids = list((await s.scalars(select(Channel.id).where(Channel.username == "chan_one"))).all())
        text = await asyncio.wait_for(set_admin_status(s, ids, True), 3)
        assert "yana kanal admini" in text
        await busy.rollback()
        left = {p.id: p.subscription_checked_at for p in (await s.scalars(select(ContestParticipant).execution_options(populate_existing=True))).all()}
    assert left.pop(locked) is not None and list(left.values()) == [None]


async def test_simultaneous_reports_of_one_change():
    await _contest()
    async with SessionLocal() as s:
        ids = list((await s.scalars(select(Channel.id).where(Channel.username == "chan_one"))).all())

    async def report():
        async with SessionLocal() as s:
            return await set_admin_status(s, ids, False)

    for _ in range(5):
        assert len([t for t in await asyncio.gather(*(report() for _ in range(8))) if t]) == 1
        async with SessionLocal() as s:
            for ch in (await s.scalars(select(Channel).where(Channel.id.in_(ids)))).all():
                ch.bot_is_admin = True
            await s.commit()


async def test_crashing_send_does_not_stop_the_other_admins():
    await _admins()
    got = []

    async def send(chat_id, text):
        if chat_id == BOSS:
            raise RuntimeError("boom")
        got.append(chat_id)
        return True

    async with SessionLocal() as s:
        assert await alert_admins(s, "x", send) == 1
    assert got == [HELPER]
