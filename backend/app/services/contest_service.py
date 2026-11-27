from __future__ import annotations

import logging
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Contest, ContestStatus
from app.services import rules
from app.services.audit import log_action
from app.services.referral_service import now_utc

log = logging.getLogger(__name__)


class ContestError(ValueError):
    pass


def validate_schedule(start_at: datetime | None, end_at: datetime | None) -> None:
    if start_at and end_at and end_at <= start_at:
        raise ContestError("Tugash vaqti boshlanish vaqtidan keyin bo'lishi kerak")


async def apply_manual_action(
    session: AsyncSession, contest: Contest, action: str, admin_id: int | None, ip: str | None = None
) -> Contest:
    try:
        new_status = rules.manual_transition(contest.status, action)
    except rules.TransitionError as exc:
        raise ContestError(str(exc)) from exc
    now = now_utc()
    if new_status == ContestStatus.SCHEDULED and contest.start_at is None:
        raise ContestError("Rejalashtirish uchun boshlanish vaqtini belgilang")
    if new_status == ContestStatus.ACTIVE:
        if contest.end_at is not None and contest.end_at <= now:
            raise ContestError("Tugash vaqti o'tib ketgan. Avval tugash vaqtini o'zgartiring")
        if action == "start" and (contest.start_at is None or contest.start_at > now):
            contest.start_at = now
    if new_status == ContestStatus.FINISHED and (contest.end_at is None or contest.end_at > now):
        contest.end_at = now
    old = contest.status
    contest.status = new_status
    await log_action(
        session, f"contest.{action}", admin_id=admin_id, entity_type="contest", entity_id=contest.id,
        details={"from": old, "to": new_status}, ip_address=ip,
    )
    await session.flush()
    return contest


async def run_status_tick(session: AsyncSession, now: datetime | None = None) -> list[tuple[int, str, str]]:
    """Apply automatic SCHEDULED→ACTIVE and *→FINISHED transitions."""
    now = now or now_utc()
    contests = (
        await session.scalars(
            select(Contest).where(
                Contest.deleted_at.is_(None),
                Contest.status.in_([ContestStatus.SCHEDULED, ContestStatus.ACTIVE, ContestStatus.PAUSED]),
            ).with_for_update(skip_locked=True)
        )
    ).all()
    changes = []
    for contest in contests:
        target = rules.automatic_status(contest.status, contest.start_at, contest.end_at, now)
        if target != contest.status:
            changes.append((contest.id, ContestStatus(contest.status).value, target.value))
            await log_action(
                session, "contest.auto_status", entity_type="contest", entity_id=contest.id,
                details={"from": contest.status, "to": target},
            )
            contest.status = target
            log.info("contest %s: %s -> %s", contest.id, changes[-1][1], target.value)
    await session.commit()
    return changes
