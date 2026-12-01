"""Regressions: fairness, abuse, concurrency and resource handling."""
from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest
from aiogram.exceptions import TelegramRetryAfter, TelegramServerError
from aiogram.methods import GetChatMember, GetUpdates, SendMessage
from pydantic import ValidationError
from sqlalchemy import func, select

from app.core.config import Settings, get_settings
from app.core.database import SessionLocal, engine
from app.models import AdminUser, Contest, ContestParticipant, ContestStatus, Referral, ReferralStatus, StepName, User
from app.services import referral_service as rs
from app.services.settings_service import bootstrap
from app.tasks.membership import run_membership_cycle
from bot.middlewares.outgoing import OutgoingMiddleware, current_session, track_writes
from bot.services.telegram import make_checker
from tests.integration.conftest import CHATS, create_contest, finish, register
from tests.integration.test_api import PASSWORD, client, login, make_admin  # noqa: F401
from tests.integration.test_bot_handlers import _participant, tg  # noqa: F401

postgres_only = pytest.mark.skipif(engine.dialect.name != "postgresql", reason="needs real row/advisory locks")


async def _pair(checker, **kw):
    c = await create_contest(min_referrals=1, **kw)
    a, _ = await register(c.id, 1, checker)
    b, _ = await register(c.id, 2, checker, code=a.participant.referral_code)
    return c, a.participant.id, b.participant.id


async def _referral(invited_id: int) -> Referral:
    async with SessionLocal() as s:
        return await s.scalar(select(Referral).where(Referral.invited_id == invited_id))


# ------------------------------------------------------------ configuration


@pytest.mark.parametrize("field", ["SECRET_KEY", "BOT_TOKEN"])
def test_placeholder_secrets_are_refused(field):
    with pytest.raises(ValidationError, match="placeholder"):
        Settings(**{field: "CHANGE_ME_long_random_string_at_least_32_chars"})


async def test_initial_admin_can_log_in_whatever_the_case(client, monkeypatch):  # noqa: F811
    st = get_settings()
    monkeypatch.setattr(st, "INITIAL_ADMIN_USERNAME", "Boss")
    monkeypatch.setattr(st, "INITIAL_ADMIN_PASSWORD", "CHANGE_ME_Admin_Passw0rd")
    async with SessionLocal() as s:
        with pytest.raises(RuntimeError, match="INITIAL_ADMIN_PASSWORD"):
            await bootstrap(s)
    monkeypatch.setattr(st, "INITIAL_ADMIN_PASSWORD", PASSWORD)
    async with SessionLocal() as s:
        await bootstrap(s)
        assert (await s.scalar(select(AdminUser))).username == "boss"
    await login(client, "Boss")
    async with SessionLocal() as s:  # row written by an older version
        (await s.scalar(select(AdminUser))).username = "Boss"
        await s.commit()
    await login(client, "boss")


# ---------------------------------------------------------------- referrals


async def test_api_error_never_costs_a_referral(checker):
    c, _, b = await _pair(checker, restore_referrals_on_rejoin=False)
    checker.broken.update(CHATS)
    async with SessionLocal() as s:
        p, contest = await s.get(ContestParticipant, b), await s.get(Contest, c.id)
        result = await rs.verify_subscription(s, p, contest, 2, checker)
        await s.commit()
    assert result.subscribed and (await _referral(b)).status == ReferralStatus.VALID


async def test_api_error_does_not_let_unverified_users_in(checker):
    c = await create_contest()
    checker.broken.update(CHATS)
    _, reg = await register(c.id, 5, checker)
    assert reg is None and (await _participant(5)).step == StepName.SUBSCRIBE


async def test_checker_treats_server_errors_as_unknown():
    class Bot:
        async def get_chat_member(self, **kw):
            raise TelegramServerError(method=GetChatMember(**kw), message="Bad Gateway")

    assert await make_checker(Bot())("@x", 1) is None


async def test_monitor_survives_one_broken_channel(checker):
    _, _, b = await _pair(checker)
    checker.leave(CHATS[0], 2)
    checker.broken.add(CHATS[1])
    async with SessionLocal() as s:
        for p in (await s.scalars(select(ContestParticipant))).all():
            p.subscription_checked_at = None
        await s.commit()

    async def send(*_, **__):
        return True

    stats = await run_membership_cycle(SessionLocal, checker, send)
    assert stats["changed"] == 1 and stats["unverifiable"] == 1
    assert (await _referral(b)).status == ReferralStatus.INACTIVE


@pytest.mark.parametrize("status", [ContestStatus.ACTIVE, ContestStatus.PAUSED, ContestStatus.FINISHED])
async def test_unblock_restores_the_referral(checker, status):
    c, a, b = await _pair(checker)
    before = await _referral(b)
    for blocked in (True, False):
        async with SessionLocal() as s:
            contest = await s.get(Contest, c.id)
            contest.status = status
            await rs.set_participant_blocked(s, await s.get(ContestParticipant, b), contest, blocked, None)
            await s.commit()
        async with SessionLocal() as s:
            inviter = await s.get(ContestParticipant, a)
            assert (inviter.valid_referrals_count, inviter.is_eligible) == ((0, False) if blocked else (1, True))
    after = await _referral(b)
    assert after.status == ReferralStatus.VALID
    assert after.validated_at == before.validated_at and after.invalidated_at is None


async def test_unblock_does_not_hide_a_left_channel(checker):
    c, a, b = await _pair(checker)
    async with SessionLocal() as s:
        contest, p = await s.get(Contest, c.id), await s.get(ContestParticipant, b)
        await rs.set_participant_blocked(s, p, contest, True, None)
        await rs.apply_subscription_state(s, p, contest, False, "left")
        await rs.set_participant_blocked(s, p, contest, False, None)
        await s.commit()
        assert (await s.get(ContestParticipant, a)).valid_referrals_count == 0
    assert (await _referral(b)).status == ReferralStatus.INACTIVE


async def test_leaving_before_sharing_the_phone_blocks_registration(tg):  # noqa: F811
    c = await create_contest(min_referrals=1)
    await tg.text(1, "/start")
    tg.subscribe(1)
    await tg.callback(1, f"chk:{c.id}")
    await tg.text(1, "Alisher Navoiy")
    tg.session.members.discard((CHATS[0], 1))
    await tg.contact(1, "998901112233")
    p = await _participant(1)
    assert p.registered_at is None and p.phone is None
    assert "Kanal 1" in tg.session.last_text(1)
    tg.subscribe(1)
    await tg.callback(1, f"chk:{c.id}")
    await tg.contact(1, "998901112233")
    assert (await _participant(1)).registered_at is not None


async def test_blocked_user_cannot_register_with_contact(tg):  # noqa: F811
    c = await create_contest()
    await tg.text(1, "/start")
    tg.subscribe(1)
    await tg.callback(1, f"chk:{c.id}")
    await tg.text(1, "Alisher Navoiy")
    async with SessionLocal() as s:
        (await s.scalar(select(ContestParticipant))).is_blocked = True
        await s.commit()
    await tg.contact(1, "998901112233")
    assert (await _participant(1)).registered_at is None


# -------------------------------------------------------------- concurrency


@postgres_only
async def test_parallel_registrations_cannot_share_a_phone(checker):
    c = await create_contest()
    results = await asyncio.gather(
        *(register(c.id, 100 + i, checker, phone="+998901112233") for i in range(8)), return_exceptions=True
    )
    failed = [r for r in results if isinstance(r, BaseException)]
    assert len(failed) == 7 and all(isinstance(e, rs.RegistrationError) and e.code == "phone_taken" for e in failed)


@postgres_only
async def test_rule_change_does_not_deadlock_with_registrations(checker):
    """Registration locks invited → inviter; recounting must not hold one row while waiting for another."""
    c, a, b = await _pair(checker)
    async with SessionLocal() as s:  # make both rows need a recount
        for p in (await s.scalars(select(ContestParticipant))).all():
            p.is_eligible = False
        (await s.get(Contest, c.id)).min_referrals = 0
        await s.commit()
    async with SessionLocal() as reg, SessionLocal() as adm:
        await reg.scalar(rs._lock_participant(b))  # "registration" holds the invited row
        contest = await adm.get(Contest, c.id)
        task = asyncio.create_task(rs.recalculate_contest(adm, contest))
        await asyncio.sleep(0.5)  # it has recounted the inviter and now waits for the invited row
        await asyncio.wait_for(reg.scalar(rs._lock_participant(a)), 5)
        await reg.commit()
        assert await asyncio.wait_for(task, 5) == 2


async def test_rule_change_updates_eligibility(client, checker):  # noqa: F811
    await make_admin("boss", "super_admin")
    h = await login(client, "boss")
    c, a, _ = await _pair(checker)
    for value, eligible in ((5, False), (1, True)):
        assert (await client.patch(f"/api/contests/{c.id}", headers=h, json={"min_referrals": value})).status_code == 200
        async with SessionLocal() as s:
            assert (await s.get(ContestParticipant, a)).is_eligible is eligible


# ------------------------------------------------------------------ fairness


async def test_winning_rules_are_fixed_after_the_end(client, checker):  # noqa: F811
    await make_admin("boss", "super_admin")
    h = await login(client, "boss")
    c, _, _ = await _pair(checker)
    assert (await client.get(f"/api/contests/{c.id}/eligible", headers=h)).json()["can_draw"] is False
    await finish(c.id)
    for change in ({"min_referrals": 0}, {"require_subscription_for_eligibility": False}, {"freeze_on_end": False}):
        assert (await client.patch(f"/api/contests/{c.id}", headers=h, json=change)).status_code == 400
    # the edit form sends every field: unchanged rules must not block a title fix
    r = await client.patch(f"/api/contests/{c.id}", headers=h, json={"title": "Yangi nom", "min_referrals": 1, "freeze_on_end": True})
    assert r.status_code == 200
    assert (await client.get(f"/api/contests/{c.id}/eligible", headers=h)).json()["can_draw"] is True


# ------------------------------------------------------------------- search


async def test_phone_search_needs_the_phone_permission(client, checker):  # noqa: F811
    await make_admin("boss", "super_admin")
    await make_admin("mod", "moderator")
    boss, mod = await login(client, "boss"), await login(client, "mod")
    c = await create_contest()
    await register(c.id, 42, checker, phone="+998901112233")
    for path in ("participants", "leaderboard"):
        async def total(headers, q, path=path):
            return (await client.get(f"/api/contests/{c.id}/{path}", headers=headers, params={"q": q})).json()["total"]

        assert await total(boss, "901112") == 1
        assert await total(mod, "901112") == 0
        assert await total(mod, "42") == 1  # Telegram ID search still works


@pytest.mark.parametrize("q", ["9" * 25, "²", "٣"])
async def test_odd_numeric_search_is_not_an_error(client, q):  # noqa: F811
    await make_admin("boss", "super_admin")
    h = await login(client, "boss")
    c = await create_contest()
    for path in ("participants", "leaderboard", "referrals"):
        assert (await client.get(f"/api/contests/{c.id}/{path}", headers=h, params={"q": q})).status_code == 200


# --------------------------------------------------------------------- HTML


async def test_broken_html_is_not_saved(client):  # noqa: F811
    await make_admin("boss", "super_admin")
    h = await login(client, "boss")
    c = await create_contest()
    assert (await client.put("/api/messages", headers=h, json={"key": "welcome", "text": "<b>Salom"})).status_code == 422
    assert (await client.put("/api/messages", headers=h, json={"key": "button_rules", "text": "< Qoidalar"})).status_code == 200
    assert (await client.patch(f"/api/contests/{c.id}", headers=h, json={"rules_text": "18 < yosh"})).status_code == 422


# ---------------------------------------------------------------------- SSE


async def test_stream_token_only_in_header(client):  # noqa: F811
    await make_admin("boss", "super_admin")
    h = await login(client, "boss")
    c = await create_contest()
    token = h["Authorization"].removeprefix("Bearer ")
    assert (await client.get(f"/api/contests/{c.id}/analytics/stream", params={"token": token})).status_code == 401


async def test_stream_frees_its_connection_and_stops_on_revocation(monkeypatch):
    from app.api.routers import analytics

    admin = await make_admin("boss", "super_admin")
    c = await create_contest()
    real_sleep = asyncio.sleep
    monkeypatch.setattr(analytics.asyncio, "sleep", lambda _s: real_sleep(0))

    class Request:
        async def is_disconnected(self):
            return False

    async with SessionLocal() as s:
        loaded = await s.get(AdminUser, admin.id)
        response = await analytics.stream(c.id, Request(), s, loaded)
        assert not s.in_transaction()
        events = response.body_iterator
        first = await anext(events)
        assert json.loads(first.split("data: ")[1])["contest_id"] == c.id
        async with SessionLocal() as s2:
            (await s2.get(AdminUser, admin.id)).token_version += 1
            await s2.commit()
        with pytest.raises(StopAsyncIteration):
            await anext(events)


# ---------------------------------------------------------- outgoing requests


async def test_connection_is_released_while_waiting_on_telegram():
    c = await create_contest()
    mw = OutgoingMiddleware()
    seen = []

    async with SessionLocal() as s:
        async def request(_bot, _method):
            seen.append(s.in_transaction())

        track_writes(s)
        token = current_session.set(s)
        try:
            contest = await s.get(Contest, c.id)
            await mw(request, None, SendMessage(chat_id=1, text="x"))
            assert contest.title == "Test konkurs"  # still loaded
            # unfinished writes are never committed behind the handler's back
            s.add(User(telegram_id=77))
            await s.flush()
            await mw(request, None, SendMessage(chat_id=1, text="x"))
            await s.rollback()
        finally:
            current_session.reset(token)
    assert seen == [False, True]
    async with SessionLocal() as s:
        assert await s.scalar(select(func.count()).select_from(User)) == 0


async def test_flood_control_is_retried():
    mw, calls = OutgoingMiddleware(), []

    async def request(_bot, method):
        calls.append(method)
        if len(calls) == 1:
            raise TelegramRetryAfter(method=method, message="flood", retry_after=0)
        return "ok"

    assert await mw(request, None, SendMessage(chat_id=1, text="x")) == "ok" and len(calls) == 2


async def test_long_polling_does_not_use_the_budget():
    mw = OutgoingMiddleware()

    async def fail():
        raise AssertionError

    mw.budget = SimpleNamespace(wait=fail)

    async def request(*_):
        return []

    assert await mw(request, None, GetUpdates()) == []


async def test_budget_is_shared_and_survives_redis_outage(monkeypatch):
    from app.services import telegram_rate

    store: dict[str, int] = {}
    clock = SimpleNamespace(t=1000.0)

    class Pipe:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        def incr(self, key):
            store[key] = store.get(key, 0) + 1
            self.key = key

        def expire(self, *_):
            pass

        async def execute(self):
            return store[self.key], True

    class Redis:
        def pipeline(self, transaction):
            return Pipe()

        async def decr(self, key):
            store[key] -= 1

    async def sleep(seconds):
        clock.t += seconds

    monkeypatch.setattr(telegram_rate, "time", SimpleNamespace(time=lambda: clock.t, monotonic=lambda: clock.t))
    monkeypatch.setattr(telegram_rate, "asyncio", SimpleNamespace(sleep=sleep))
    bot, worker = telegram_rate.SharedBudget(5), telegram_rate.SharedBudget(3)
    bot._redis = worker._redis = Redis()
    for _ in range(3):
        await worker.wait()
    await bot.wait()
    assert clock.t == 1000.0  # the bot still has room when the worker has used its share
    await worker.wait()
    assert clock.t > 1001 and store == {"tg:budget:1000": 4, "tg:budget:1001": 1}

    class Broken:
        def pipeline(self, transaction):
            raise ConnectionError

    bot._redis = Broken()
    await bot.wait()

