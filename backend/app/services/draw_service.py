"""Server-side winner draw. The frontend only animates the stored result."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Contest,
    ContestParticipant,
    Referral,
    ReferralStatus,
    User,
    Winner,
    WinnerDraw,
)
from app.services import draw_algorithm, rules
from app.services.audit import log_action
from app.services.message_service import load_messages
from app.services.referral_service import now_utc
from app.services.templating import render_template


class DrawConflict(Exception):
    pass


class DrawRejected(ValueError):
    pass


async def eligible_participant_rows(session: AsyncSession, contest: Contest) -> list[tuple[int, int]]:
    """(participant_id, valid_referrals) computed directly from referral rows,
    NOT from the cached counter — the draw never trusts derived data."""
    valid_counts = (
        select(Referral.inviter_id.label("pid"), func.count().label("cnt"))
        .where(Referral.contest_id == contest.id, Referral.status == ReferralStatus.VALID)
        .group_by(Referral.inviter_id)
        .subquery()
    )
    conditions = [
        ContestParticipant.contest_id == contest.id,
        ContestParticipant.registered_at.is_not(None),
        ContestParticipant.is_blocked.is_(False),
        User.is_blocked.is_(False),
        func.coalesce(valid_counts.c.cnt, 0) >= contest.min_referrals,
    ]
    if contest.require_subscription_for_eligibility:
        conditions.append(ContestParticipant.is_subscribed.is_(True))
    stmt = (
        select(ContestParticipant.id, func.coalesce(valid_counts.c.cnt, 0))
        .join(User, User.id == ContestParticipant.user_id)
        .outerjoin(valid_counts, valid_counts.c.pid == ContestParticipant.id)
        .where(*conditions)
        .order_by(ContestParticipant.id)
    )
    return [(int(a), int(b)) for a, b in (await session.execute(stmt)).all()]


async def run_draw(
    session: AsyncSession, contest_id: int, admin_id: int, winners_count: int | None, ip: str | None = None
) -> WinnerDraw:
    # Row lock serialises concurrent "draw" clicks.
    contest = await session.scalar(select(Contest).where(Contest.id == contest_id).with_for_update())
    if contest is None or contest.deleted_at is not None:
        raise DrawRejected("Konkurs topilmadi")
    if not rules.can_draw(contest.status):
        raise DrawRejected("Bu holatdagi konkursda g'olib aniqlab bo'lmaydi")
    existing = await session.scalar(select(WinnerDraw.id).where(WinnerDraw.contest_id == contest.id))
    if existing:
        raise DrawConflict(existing)

    k = winners_count or contest.winners_count
    rows = await eligible_participant_rows(session, contest)
    if not rows:
        raise DrawRejected("G'oliblikka da'vogar ishtirokchilar yo'q")
    if k < 1:
        raise DrawRejected("G'oliblar soni kamida 1 bo'lishi kerak")
    k = min(k, len(rows))
    refs = dict(rows)
    ids = [pid for pid, _ in rows]
    seed = draw_algorithm.generate_seed()
    picked = draw_algorithm.select_winners(ids, k, seed)
    total = int(
        await session.scalar(
            select(func.count()).select_from(ContestParticipant).where(
                ContestParticipant.contest_id == contest.id, ContestParticipant.registered_at.is_not(None)
            )
        )
        or 0
    )
    draw = WinnerDraw(
        contest_id=contest.id,
        initiated_by_id=admin_id,
        status="COMPLETED",
        winners_requested=k,
        eligible_count=len(ids),
        total_participants=total,
        min_referrals_at_draw=contest.min_referrals,
        algorithm=draw_algorithm.ALGORITHM_NAME,
        seed=seed,
        snapshot_hash=draw_algorithm.snapshot_hash(ids),
        eligible_snapshot=ids,
        drawn_at=now_utc(),
    )
    session.add(draw)
    await session.flush()
    for position, pid in enumerate(picked, start=1):
        session.add(Winner(draw_id=draw.id, contest_id=contest.id, participant_id=pid, position=position, valid_referrals_at_draw=refs[pid]))
    await log_action(
        session, "draw.completed", admin_id=admin_id, entity_type="contest", entity_id=contest.id,
        details={"draw_id": draw.id, "winners": picked, "eligible_count": len(ids), "snapshot_hash": draw.snapshot_hash},
        ip_address=ip,
    )
    await session.commit()
    await session.refresh(draw, attribute_names=["winners", "initiated_by"])
    return draw


async def confirm_draw(session: AsyncSession, draw: WinnerDraw, admin_id: int, ip: str | None = None) -> WinnerDraw:
    if draw.status == "CONFIRMED":
        return draw
    draw.status = "CONFIRMED"
    draw.confirmed_by_id = admin_id
    draw.confirmed_at = now_utc()
    await log_action(session, "draw.confirmed", admin_id=admin_id, entity_type="draw", entity_id=draw.id, ip_address=ip)
    await session.commit()
    return draw


async def congratulations(session: AsyncSession, draw: WinnerDraw) -> dict[int, str]:
    """Ready-made plain text for every winner; the admin sends it from their own account."""
    contest = await session.get(Contest, draw.contest_id)
    if contest is None:
        return {}
    template = (await load_messages(session, contest.id, contest.language)).get("winner_congrats", "")
    return {
        w.participant_id: render_template(
            template,
            {
                "first_name": w.participant.user.first_name,
                "full_name": w.participant.full_name or w.participant.user.first_name,
                "username": f"@{w.participant.user.username}" if w.participant.user.username else "",
                "contest_title": contest.title,
                "winner_position": w.position,
                "valid_referrals": w.valid_referrals_at_draw,
                "minimum_referrals": draw.min_referrals_at_draw,
                "total_participants": draw.total_participants,
            },
            escape=False,
        )
        for w in draw.winners
    }


def verify_draw(draw: WinnerDraw) -> dict:
    winners = [w.participant_id for w in sorted(draw.winners, key=lambda w: w.position)]
    snapshot_ok = draw_algorithm.snapshot_hash(draw.eligible_snapshot) == draw.snapshot_hash
    selection_ok = draw_algorithm.verify_selection(draw.eligible_snapshot, draw.winners_requested, draw.seed, winners)
    return {
        "draw_id": draw.id,
        "algorithm": draw.algorithm,
        "snapshot_hash_valid": snapshot_ok,
        "selection_reproducible": selection_ok,
        "valid": snapshot_ok and selection_ok,
    }
