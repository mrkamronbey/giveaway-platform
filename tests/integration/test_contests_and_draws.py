"""Contest automation, membership monitor and server-side winner draws."""
from __future__ import annotations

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

    async def send(chat_id, text):
        sent.append((chat_id, text))
        return True

    stats = await run_membership_cycle(SessionLocal, checker, send)
    assert stats["changed"] == 1
    assert any(chat == 1 and "bekor" in text for chat, text in sent)  # inviter told about cancellation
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
        draw = await draw_service.run_draw(s, c.id, admin_id, None)
    eligible_ids = {p.id for p in inviters[1:]}
    winner_ids = [w.participant_id for w in draw.winners]
    assert len(winner_ids) == 2 and len(set(winner_ids)) == 2
    assert set(winner_ids) <= eligible_ids
    assert draw.eligible_count == 3 and set(draw.eligible_snapshot) == eligible_ids
    assert draw_service.verify_draw(draw)["valid"]

    async with SessionLocal() as s:
        with pytest.raises(draw_service.DrawConflict):
            await draw_service.run_draw(s, c.id, admin_id, None)
        assert len((await s.scalars(select(Winner))).all()) == 2


async def test_draw_rejected_without_eligible(checker):
    c = await create_contest(min_referrals=5)
    await register(c.id, 1, checker)
    admin_id = await _admin_id()
    await finish(c.id)
    async with SessionLocal() as s:
        with pytest.raises(draw_service.DrawRejected):
            await draw_service.run_draw(s, c.id, admin_id, 1)


async def test_draw_caps_winners_to_eligible_count(checker):
    c = await create_contest(min_referrals=0, winners_count=10)
    for i in range(3):
        await register(c.id, 10 + i, checker)
    admin_id = await _admin_id()
    await finish(c.id)
    async with SessionLocal() as s:
        draw = await draw_service.run_draw(s, c.id, admin_id, None)
    assert draw.winners_requested == 3 and len(draw.winners) == 3
