"""Contest automation, membership monitor and server-side winner draws."""
from __future__ import annotations

import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import AdminUser, Contest, ContestParticipant, ContestStatus, Winner
from app.services import draw_service
from app.services import referral_service as rs
from app.services.contest_service import ContestError, apply_manual_action, run_status_tick
from app.services.referral_service import now_utc
from app.tasks.membership import run_membership_cycle
from tests.integration.conftest import CHATS, create_contest, finish, register


async def test_status_tick_activates_and_finishes():
    scheduled = await create_contest(status=ContestStatus.SCHEDULED, start_at=now_utc() - timedelta(seconds=5))
    ending = await create_contest(status=ContestStatus.ACTIVE, start_at=now_utc() - timedelta(days=2), end_at=now_utc() - timedelta(seconds=1))
    future = await create_contest(status=ContestStatus.SCHEDULED, start_at=now_utc() + timedelta(days=1))
    async with SessionLocal() as s:
        changes = await run_status_tick(s)
    assert {(c[0], c[2]) for c in changes} == {(scheduled.id, "ACTIVE"), (ending.id, "FINISHED")}
    async with SessionLocal() as s:
        assert (await s.get(Contest, future.id)).status == ContestStatus.SCHEDULED


async def test_manual_actions():
    c = await create_contest(status=ContestStatus.DRAFT, start_at=None)
    async with SessionLocal() as s:
        contest = await s.get(Contest, c.id)
        with pytest.raises(ContestError):
            await apply_manual_action(s, contest, "publish", None)  # no start date
        await apply_manual_action(s, contest, "start", None)
        assert contest.status == ContestStatus.ACTIVE and contest.start_at is not None
        await apply_manual_action(s, contest, "pause", None)
        await apply_manual_action(s, contest, "resume", None)
        await apply_manual_action(s, contest, "end", None)
        assert contest.status == ContestStatus.FINISHED
        with pytest.raises(ContestError):
            await apply_manual_action(s, contest, "resume", None)


async def test_membership_monitor_cycle(checker):
    c = await create_contest(min_referrals=1)
    inviter, _ = await register(c.id, 1, checker)
    await register(c.id, 2, checker, code=inviter.participant.referral_code)
    checker.leave(CHATS[0], 2)
    # Registration has just verified both users; the monitor only re-checks
    # participants whose last check is older than the configured interval.
    async with SessionLocal() as s:
        for p in (await s.scalars(select(ContestParticipant))).all():
            p.subscription_checked_at = now_utc() - timedelta(hours=2)
        await s.commit()
    sent: list[tuple[int, str]] = []

    async def send(chat_id, text, reply_markup=None):
        sent.append((chat_id, text))
        return True

    stats = await run_membership_cycle(SessionLocal, checker, send)
    assert stats["changed"] == 1
    assert any(chat == 1 and "ayrildi" in text for chat, text in sent)  # inviter told about cancellation
    async with SessionLocal() as s:
        inv = await s.get(ContestParticipant, inviter.participant.id)
        assert inv.valid_referrals_count == 0
    # API errors never penalise users (user 2 has provably left the other channel)
    checker.broken.add(CHATS[1])
    async with SessionLocal() as s:
        for p in (await s.scalars(select(ContestParticipant))).all():
            p.subscription_checked_at = None
        await s.commit()
    stats = await run_membership_cycle(SessionLocal, checker, send)
    assert stats["unverifiable"] == 1 and stats["changed"] == 0


async def _admin_id() -> int:
    async with SessionLocal() as s:
        from app.models import AdminRole

        role = await s.scalar(select(AdminRole).where(AdminRole.name == "super_admin"))
        admin = AdminUser(username="drawer", role_id=role.id, is_active=True)
        s.add(admin)
        await s.commit()
        return admin.id


async def test_draw_selects_only_eligible_and_is_final(checker):
    c = await create_contest(min_referrals=1, winners_count=2)
    inviters = []
    for i in range(4):
        j, _ = await register(c.id, 1000 + i, checker)
        inviters.append(j.participant)
        await register(c.id, 2000 + i, checker, code=j.participant.referral_code)
    # one inviter gets blocked → must never win
    async with SessionLocal() as s:
        contest = await s.get(Contest, c.id)
        blocked = await s.get(ContestParticipant, inviters[0].id)
        await rs.set_participant_blocked(s, blocked, contest, True, "test")
        await s.commit()
    admin_id = await _admin_id()
    await finish(c.id)
    async with SessionLocal() as s:
        draw = await draw_service.run_draw(s, c.id, admin_id, None, checker)
    eligible_ids = {p.id for p in inviters[1:]}
    winner_ids = [w.participant_id for w in draw.winners]
    assert len(winner_ids) == 2 and len(set(winner_ids)) == 2
    assert set(winner_ids) <= eligible_ids
    assert draw.eligible_count == 3 and set(draw.eligible_snapshot) == eligible_ids
    assert draw_service.verify_draw(draw)["valid"]

    async with SessionLocal() as s:
        with pytest.raises(draw_service.DrawConflict):
            await draw_service.run_draw(s, c.id, admin_id, None, checker)
        assert len((await s.scalars(select(Winner))).all()) == 2


async def test_draw_rejected_without_eligible(checker):
    c = await create_contest(min_referrals=5)
    await register(c.id, 1, checker)
    admin_id = await _admin_id()
    await finish(c.id)
    async with SessionLocal() as s:
        with pytest.raises(draw_service.DrawRejected):
            await draw_service.run_draw(s, c.id, admin_id, 1, checker)


async def test_draw_caps_winners_to_eligible_count(checker):
    c = await create_contest(min_referrals=0, winners_count=10)
    for i in range(3):
        await register(c.id, 10 + i, checker)
    admin_id = await _admin_id()
    await finish(c.id)
    async with SessionLocal() as s:
        draw = await draw_service.run_draw(s, c.id, admin_id, None, checker)
    assert draw.winners_requested == 3 and len(draw.winners) == 3


async def _next(contest_id, position, admin_id, checker):
    async with SessionLocal() as s:
        return await draw_service.draw_next(s, contest_id, admin_id, position, checker)


async def test_winners_one_by_one(checker):
    c = await create_contest(min_referrals=0, winners_count=3)
    for i in range(6):
        await register(c.id, 10 + i, checker)
    admin_id = await _admin_id()
    with pytest.raises(draw_service.DrawRejected):
        await _next(c.id, 1, admin_id, checker)  # still running
    await finish(c.id)
    with pytest.raises(draw_service.DrawRejected):
        await _next(c.id, 2, admin_id, checker)  # nothing before it
    seen = []
    for n in (1, 2, 3):
        draw = await _next(c.id, n, admin_id, checker)
        ids = [w.participant_id for w in draw.winners]
        assert len(ids) == n == draw.winners_requested and ids[:-1] == seen  # earlier winners never change
        assert draw_service.verify_draw(draw)["valid"]
        again = await _next(c.id, n, admin_id, checker)  # double click
        assert [w.participant_id for w in again.winners] == ids and again.id == draw.id
        seen = ids
    assert len(set(seen)) == 3
    with pytest.raises(draw_service.DrawRejected):
        await _next(c.id, 4, admin_id, checker)  # the contest has three prizes


async def test_one_by_one_is_frozen_at_the_first_winner_and_closed_by_confirmation(checker):
    c = await create_contest(min_referrals=0, winners_count=5)
    for i in range(4):
        await register(c.id, 10 + i, checker)
    admin_id = await _admin_id()
    await finish(c.id)
    first = await _next(c.id, 1, admin_id, checker)
    async with SessionLocal() as s:  # a later edit must not shuffle the stored sequence
        (await s.get(Contest, c.id)).min_referrals = 100
        await s.commit()
    with pytest.raises(draw_service.DrawRejected):
        await _next(c.id, 3, admin_id, checker)  # no skipping
    second = await _next(c.id, 2, admin_id, checker)
    assert second.eligible_snapshot == first.eligible_snapshot and second.seed == first.seed
    async with SessionLocal() as s:
        draw = await s.get(type(second), second.id)
        contest = await s.get(Contest, c.id)
        assert draw_service.winners_limit(contest, draw) == 4  # five prizes, four contenders
        await draw_service.confirm_draw(s, draw, admin_id)
        assert draw_service.winners_limit(contest, draw) == 2
    with pytest.raises(draw_service.DrawRejected):
        await _next(c.id, 3, admin_id, checker)
    assert len((await _next(c.id, 2, admin_id, checker)).winners) == 2


async def test_one_by_one_refuses_tampered_winners(checker):
    c = await create_contest(min_referrals=0, winners_count=3)
    for i in range(5):
        await register(c.id, 10 + i, checker)
    admin_id = await _admin_id()
    await finish(c.id)
    draw = await _next(c.id, 1, admin_id, checker)
    async with SessionLocal() as s:
        w = await s.scalar(select(Winner).where(Winner.draw_id == draw.id))
        w.participant_id = next(i for i in draw.eligible_snapshot if i != w.participant_id)
        await s.commit()
    with pytest.raises(draw_service.DrawRejected):
        await _next(c.id, 2, admin_id, checker)


async def test_simultaneous_clicks_draw_one_winner(checker):
    c = await create_contest(min_referrals=0, winners_count=3)
    for i in range(8):
        await register(c.id, 10 + i, checker)
    admin_id = await _admin_id()
    await finish(c.id)
    for n in (1, 2):
        draws = await asyncio.gather(*(_next(c.id, n, admin_id, checker) for _ in range(4)))
        assert len({tuple(w.participant_id for w in d.winners) for d in draws}) == 1
        async with SessionLocal() as s:
            assert len((await s.scalars(select(Winner).where(Winner.contest_id == c.id))).all()) == n
