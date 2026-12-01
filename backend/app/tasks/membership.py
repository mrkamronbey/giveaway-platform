"""Scheduled re-verification of mandatory channel membership.

Telegram has no universal "user left channel" event for bots, so we combine:
  1. real-time ``chat_member`` updates handled by the bot (bot must be admin), and
  2. this periodic getChatMember sweep, oldest-checked participants first,
     rate-limited (MEMBERSHIP_CHECK_RPS) and batched (MEMBERSHIP_CHECK_BATCH_SIZE).
"""
from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.models import Contest, ContestParticipant, ContestStatus, User
from app.services import notification_service, rules
from app.services.referral_service import (
    MembershipChecker,
    apply_subscription_state,
    check_membership,
    get_active_channels,
    now_utc,
)
from app.services.settings_service import get_setting

log = logging.getLogger(__name__)


async def monitored_contests(session: AsyncSession) -> list[Contest]:
    rows = (
        await session.scalars(
            select(Contest).where(
                Contest.deleted_at.is_(None),
                or_(
                    Contest.status.in_([ContestStatus.ACTIVE, ContestStatus.PAUSED]),
                    and_(Contest.status == ContestStatus.SCHEDULED, Contest.allow_pre_registration.is_(True)),
                    and_(Contest.status == ContestStatus.FINISHED, Contest.freeze_on_end.is_(False)),
                ),
            )
        )
    ).all()
    return list(rows)


async def run_membership_cycle(
    session_factory: async_sessionmaker[AsyncSession],
    checker: MembershipChecker,
    send: notification_service.Sender,
) -> dict:
    settings = get_settings()
    stats = {"checked": 0, "changed": 0, "unverifiable": 0, "notifications": 0}
    async with session_factory() as session:
        interval = await get_setting(session, "membership_check_interval_minutes") or settings.MEMBERSHIP_CHECK_INTERVAL_MINUTES
        batch = await get_setting(session, "membership_check_batch_size") or settings.MEMBERSHIP_CHECK_BATCH_SIZE
        contests = await monitored_contests(session)
        plan = []
        for contest in contests:
            channels = await get_active_channels(session, contest.id)
            if not channels:
                continue
            threshold = now_utc() - timedelta(minutes=int(interval))
            rows = (
                await session.execute(
                    select(ContestParticipant.id, User.telegram_id)
                    .join(User, User.id == ContestParticipant.user_id)
                    .where(
                        ContestParticipant.contest_id == contest.id,
                        ContestParticipant.registered_at.is_not(None),
                        ContestParticipant.is_blocked.is_(False),
                        or_(
                            ContestParticipant.subscription_checked_at.is_(None),
                            ContestParticipant.subscription_checked_at < threshold,
                        ),
                    )
                    .order_by(ContestParticipant.subscription_checked_at.asc().nulls_first())
                    .limit(int(batch))
                )
            ).all()
            plan.append((contest.id, channels, rows))

    for contest_id, channels, rows in plan:
        for participant_id, telegram_id in rows:
            missing, unverifiable = await check_membership(channels, telegram_id, checker)
            stats["checked"] += 1
            async with session_factory() as session:
                contest = await session.get(Contest, contest_id)
                participant = await session.get(ContestParticipant, participant_id)
                if contest is None or participant is None:
                    continue
                # A confirmed "left" counts even if another channel cannot be checked.
                if unverifiable and not missing:
                    # Never penalise users for API errors; retry next cycle.
                    stats["unverifiable"] += 1
                    participant.subscription_checked_at = now_utc()
                    await session.commit()
                    continue
                before = participant.is_subscribed
                left = tuple(c.id for c in missing)
                notes = await apply_subscription_state(session, participant, contest, not missing, "membership_monitor", left)
                await session.commit()
                if before != participant.is_subscribed:
                    stats["changed"] += 1
                stats["notifications"] += await notification_service.deliver(session, notes, send)
    if stats["checked"]:
        log.info("membership cycle: %s", stats)
    return stats


def is_frozen(contest: Contest) -> bool:
    return rules.referrals_frozen(contest.status, contest.freeze_on_end)
