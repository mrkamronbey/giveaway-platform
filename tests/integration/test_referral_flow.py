"""Registration, referral attribution, activation/deactivation/restoration, eligibility."""
from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.models import Contest, ContestParticipant, ContestStatus, Referral, ReferralStatusHistory
from app.services import referral_service as rs
from tests.integration.conftest import CHATS, create_contest, register, start


async def get_p(contest_id: int, tg_id: int) -> ContestParticipant:
    async with SessionLocal() as s:
        from app.models import User

        user = await s.scalar(select(User).where(User.telegram_id == tg_id))
        return await rs.get_participant(s, contest_id, user.id)


async def test_registration_is_idempotent(checker):
    c = await create_contest()
    join1, reg1 = await register(c.id, 1001, checker)
    assert join1.created and reg1.newly_registered
    join2 = await start(c.id, 1001)
    assert not join2.created
    async with SessionLocal() as s:
        p = await s.get(ContestParticipant, join1.participant.id)
        contest = await s.get(Contest, c.id)
        again = await rs.complete_registration(s, p, contest)
        assert not again.newly_registered
        assert await s.scalar(select(func.count()).select_from(ContestParticipant)) == 1


async def test_channel_verification_reports_missing(checker):
    c = await create_contest()
    checker.join(CHATS[0], 2001)  # only first channel
    join, reg = await register(c.id, 2001, checker, subscribe=False)
    assert reg is None
    async with SessionLocal() as s:
        p = await s.get(ContestParticipant, join.participant.id)
        contest = await s.get(Contest, c.id)
        result = await rs.verify_subscription(s, p, contest, 2001, checker)
        assert not result.subscribed
        assert [ch.username for ch in result.missing] == [CHATS[1].lstrip("@")]
        with pytest.raises(rs.RegistrationError):
            await rs.set_full_name(s, p, "Ali Valiyev")  # cannot skip subscription step


async def test_unverifiable_channel_blocks_registration(checker):
    c = await create_contest()
    checker.broken.add(CHATS[1])
    _, reg = await register(c.id, 2101, checker)
    assert reg is None


async def test_referral_counted_only_after_full_registration(checker):
    c = await create_contest(min_referrals=1)
    inviter_join, _ = await register(c.id, 1, checker)
    code = inviter_join.participant.referral_code

    join = await start(c.id, 2, code)
    assert join.referral_created
    assert (await get_p(c.id, 1)).valid_referrals_count == 0  # PENDING does not count

    _, reg = await register(c.id, 2, checker, code=code)
    assert reg.newly_registered
    inviter = await get_p(c.id, 1)
    assert inviter.valid_referrals_count == 1
    assert inviter.is_eligible
    keys = [n.key for n in reg.notifications]
    assert "referral_added" in keys and "referral_goal_reached" in keys


async def test_self_referral_prevented(checker):
    c = await create_contest()
    join, _ = await register(c.id, 10, checker)
    again = await start(c.id, 10, join.participant.referral_code)
    assert not again.referral_created
    async with SessionLocal() as s:
        assert await s.scalar(select(func.count()).select_from(Referral)) == 0


async def test_duplicate_referral_prevented(checker):
    c = await create_contest()
    a, _ = await register(c.id, 20, checker)
    b, _ = await register(c.id, 21, checker)
    first = await start(c.id, 22, a.participant.referral_code)
    second = await start(c.id, 22, b.participant.referral_code)
    assert first.referral_created
    assert not second.referral_created and second.rejection_reason == "duplicate_referral"
    # already registered users can never be attributed later
    late = await start(c.id, 21, a.participant.referral_code)
    assert not late.referral_created and late.rejection_reason == "already_registered"


async def test_unregistered_inviter_and_bad_codes(checker):
    c = await create_contest()
    half = await start(c.id, 30)  # never finishes registration
    res = await start(c.id, 31, half.participant.referral_code)
    assert res.rejection_reason == "inviter_not_registered"
    for bad in ("../../etc", "' OR 1=1 --", "x" * 100, "NOPE123456"):
        r = await start(c.id, 32, bad)
        assert not r.referral_created


async def test_deactivation_and_restoration(checker):
    c = await create_contest(min_referrals=1)
    inviter, _ = await register(c.id, 40, checker)
    await register(c.id, 41, checker, code=inviter.participant.referral_code)
    assert (await get_p(c.id, 40)).is_eligible

    checker.leave(CHATS[1], 41)
    pid = (await get_p(c.id, 41)).id  # resolve before opening a session (SQLite write lock)
    async with SessionLocal() as s:
        contest = await s.get(Contest, c.id)
        p = await s.get(ContestParticipant, pid)
        res = await rs.verify_subscription(s, p, contest, 41, checker, reason="test_leave")
        await s.commit()
    assert {n.key for n in res.notifications} >= {"referral_cancelled", "self_unsubscribed"}
    inv = await get_p(c.id, 40)
    assert inv.valid_referrals_count == 0 and not inv.is_eligible

    checker.join(CHATS[1], 41)
    async with SessionLocal() as s:
        contest = await s.get(Contest, c.id)
        p = await s.get(ContestParticipant, pid)
        res = await rs.verify_subscription(s, p, contest, 41, checker, reason="test_rejoin")
        await s.commit()
    assert "referral_restored" in {n.key for n in res.notifications}
    inv = await get_p(c.id, 40)
    assert inv.valid_referrals_count == 1 and inv.is_eligible

    async with SessionLocal() as s:
        history = (await s.scalars(select(ReferralStatusHistory.new_status).order_by(ReferralStatusHistory.id))).all()
    assert history == ["PENDING", "VALID", "INACTIVE", "VALID"]


async def test_restore_disabled(checker):
    c = await create_contest(min_referrals=1, restore_referrals_on_rejoin=False)
    inviter, _ = await register(c.id, 50, checker)
    invitee, _ = await register(c.id, 51, checker, code=inviter.participant.referral_code)
    async with SessionLocal() as s:
        contest = await s.get(Contest, c.id)
        p = await s.get(ContestParticipant, invitee.participant.id)
        await rs.apply_subscription_state(s, p, contest, False, "left")
        await rs.apply_subscription_state(s, p, contest, True, "rejoined")
        await s.commit()
    assert (await get_p(c.id, 50)).valid_referrals_count == 0


async def test_eligibility_follows_min_referrals(checker):
    c = await create_contest(min_referrals=2)
    inviter, _ = await register(c.id, 60, checker)
    code = inviter.participant.referral_code
    await register(c.id, 61, checker, code=code)
    assert not (await get_p(c.id, 60)).is_eligible
    await register(c.id, 62, checker, code=code)
    assert (await get_p(c.id, 60)).is_eligible
    # admin lowers/raises the threshold → recomputed from referral rows
    async with SessionLocal() as s:
        contest = await s.get(Contest, c.id)
        contest.min_referrals = 3
        await rs.recalculate_contest(s, contest)
        await s.commit()
    assert not (await get_p(c.id, 60)).is_eligible


async def test_blocking_invitee_rejects_referral(checker):
    c = await create_contest(min_referrals=1)
    inviter, _ = await register(c.id, 70, checker)
    invitee, _ = await register(c.id, 71, checker, code=inviter.participant.referral_code)
    async with SessionLocal() as s:
        contest = await s.get(Contest, c.id)
        p = await s.get(ContestParticipant, invitee.participant.id)
        await rs.set_participant_blocked(s, p, contest, True, "fraud")
        await s.commit()
    assert (await get_p(c.id, 70)).valid_referrals_count == 0
    async with SessionLocal() as s:
        contest = await s.get(Contest, c.id)
        p = await s.get(ContestParticipant, invitee.participant.id)
        await rs.set_participant_blocked(s, p, contest, False, None)
        await s.commit()
    assert (await get_p(c.id, 70)).valid_referrals_count == 1


async def test_phone_rules(checker):
    c = await create_contest()
    await register(c.id, 80, checker, phone="+998901112233")
    checker.join_all(CHATS, 81)
    join = await start(c.id, 81)
    async with SessionLocal() as s:
        contest = await s.get(Contest, c.id)
        p = await s.get(ContestParticipant, join.participant.id)
        await rs.verify_subscription(s, p, contest, 81, checker)
        await rs.set_full_name(s, p, "Bobur Mirzo")
        for raw, kw, code in [
            ("+998935556677", {"from_contact": False, "contact_user_id": None}, "contact_required"),
            ("998901112233", {"from_contact": True, "contact_user_id": 81}, "phone_taken"),
            ("123", {"from_contact": True, "contact_user_id": 81}, "invalid_phone"),
            ("+998935556677", {"from_contact": True, "contact_user_id": 999}, "foreign_contact"),
        ]:
            with pytest.raises(rs.RegistrationError) as exc:
                await rs.set_phone(s, p, contest, raw, sender_telegram_id=81, **kw)
            assert exc.value.code == code
        ok = await rs.set_phone(s, p, contest, "998905556677", from_contact=True, contact_user_id=81, sender_telegram_id=81)
        await s.commit()
        assert ok.newly_registered and p.phone == "+998905556677"


async def test_finished_contest_rejects_registration_and_freezes(checker):
    c = await create_contest(min_referrals=1)
    inviter, _ = await register(c.id, 90, checker)
    invitee, _ = await register(c.id, 91, checker, code=inviter.participant.referral_code)
    async with SessionLocal() as s:
        contest = await s.get(Contest, c.id)
        contest.status = ContestStatus.FINISHED
        await s.commit()
    with pytest.raises(rs.RegistrationError):
        await register(c.id, 93, checker)
    # frozen: leaving after the end does not change eligibility
    async with SessionLocal() as s:
        contest = await s.get(Contest, c.id)
        p = await s.get(ContestParticipant, invitee.participant.id)
        await rs.apply_subscription_state(s, p, contest, False, "left_after_end")
        await s.commit()
    assert (await get_p(c.id, 90)).valid_referrals_count == 1


async def test_multiple_contests_are_independent(checker):
    c1 = await create_contest()
    c2 = await create_contest()
    a1, _ = await register(c1.id, 100, checker)  # current contest (no code)
    # user 100 also joins contest 2 through a contest-2 inviter's link
    inviter2_join = await start(c2.id, 200)
    async with SessionLocal() as s:
        contest2 = await s.get(Contest, c2.id)
        p = await s.get(ContestParticipant, inviter2_join.participant.id)
        await rs.verify_subscription(s, p, contest2, 200, checker)
    checker.join_all(CHATS, 200)
    async with SessionLocal() as s:
        contest2 = await s.get(Contest, c2.id)
        p = await s.get(ContestParticipant, inviter2_join.participant.id)
        await rs.verify_subscription(s, p, contest2, 200, checker)
        await rs.set_full_name(s, p, "Ikkinchi Taklifchi")
        await rs.set_phone(s, p, contest2, "+998911234567", from_contact=True, contact_user_id=200, sender_telegram_id=200)
        await s.commit()
    j = await start(None, 100, inviter2_join.participant.referral_code)
    assert j.created and j.participant.contest_id == c2.id and j.referral_created
    assert a1.participant.referral_code != j.participant.referral_code
    async with SessionLocal() as s:
        ref = await s.scalar(select(Referral))
        assert ref.contest_id == c2.id
        assert await s.scalar(select(func.count()).select_from(ContestParticipant).where(ContestParticipant.user_id == a1.participant.user_id)) == 2


async def test_concurrent_registrations_count_exactly(checker):
    c = await create_contest(min_referrals=5)
    inviter, _ = await register(c.id, 500, checker)
    code = inviter.participant.referral_code
    await asyncio.gather(*(register(c.id, 600 + i, checker, code=code) for i in range(12)))
    p = await get_p(c.id, 500)
    assert p.valid_referrals_count == 12
    assert p.total_referrals_count == 12
    assert p.is_eligible


async def test_concurrent_duplicate_start_creates_one_participant(checker):
    c = await create_contest()
    await asyncio.gather(*(start(c.id, 777) for _ in range(8)))
    async with SessionLocal() as s:
        assert await s.scalar(select(func.count()).select_from(ContestParticipant)) == 1


async def test_added_message_asks_for_more_only_below_the_minimum(checker):
    from app.services.notification_service import render

    c = await create_contest(min_referrals=2)
    join, _ = await register(c.id, 1, checker)
    texts = []
    for friend in (2, 3, 4):
        _, reg = await register(c.id, friend, checker, code=join.participant.referral_code)
        (note,) = [n for n in reg.notifications if n.key == "referral_added"]
        async with SessionLocal() as s:
            texts.append((await render(s, note))[0])
    below, reached, above = texts
    assert "soni: <b>1</b>" in below and "yana <b>1</b> ta do'st taklif" in below and "da'vogar" not in below
    for text, n in ((reached, 2), (above, 3)):
        assert f"soni: <b>{n}</b>" in text and "Siz g'oliblikka da'vogarsiz!" in text
        assert "kerak" not in text and "{" not in text

    # enough friends, but the inviter left a channel: no promise
    async with SessionLocal() as s:
        p = await s.get(ContestParticipant, join.participant.id)
        p.is_eligible = False
        await s.commit()
        text, buttons = await render(s, note)
    assert buttons is None
    assert "Hali g'oliblikka da'vogar emassiz" in text and "da'vogarsiz" not in text and "kerak" not in text
