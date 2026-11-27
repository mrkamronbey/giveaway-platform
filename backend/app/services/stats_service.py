from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from sqlalchemy import Date, cast, func, literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Contest, ContestParticipant, Referral, ReferralStatus
from app.services import rules
from app.services.referral_service import now_utc


def _local_day(session: AsyncSession, column, tz: str):
    if session.bind is not None and session.bind.dialect.name == "postgresql":
        # Inline the (validated) zone name so SELECT and GROUP BY render identical SQL.
        safe = tz if re.fullmatch(r"[A-Za-z0-9_+\-/]{1,64}", tz or "") else "UTC"
        return cast(func.timezone(literal_column(f"'{safe}'"), column), Date)
    return func.date(column)


async def contest_summary(session: AsyncSession, contest: Contest) -> dict:
    cp = ContestParticipant
    row = (
        await session.execute(
            select(func.count(), func.count(cp.registered_at)).where(cp.contest_id == contest.id)
        )
    ).first()
    started = int(row[0] or 0)
    registered = int(row[1] or 0)
    valid_participants = int(
        await session.scalar(
            select(func.count()).select_from(cp).where(
                cp.contest_id == contest.id, cp.registered_at.is_not(None), cp.is_subscribed.is_(True), cp.is_blocked.is_(False)
            )
        )
        or 0
    )
    eligible = int(
        await session.scalar(select(func.count()).select_from(cp).where(cp.contest_id == contest.id, cp.is_eligible.is_(True)))
        or 0
    )
    ref_counts = dict(
        (
            await session.execute(
                select(Referral.status, func.count()).where(Referral.contest_id == contest.id).group_by(Referral.status)
            )
        ).all()
    )
    valid = int(ref_counts.get(ReferralStatus.VALID, 0))
    inactive = int(ref_counts.get(ReferralStatus.INACTIVE, 0))
    rejected = int(ref_counts.get(ReferralStatus.REJECTED, 0))
    pending = int(ref_counts.get(ReferralStatus.PENDING, 0))
    total_refs = valid + inactive + rejected + pending

    progress = None
    if contest.start_at and contest.end_at:
        total_span = (contest.end_at - contest.start_at).total_seconds()
        elapsed = (now_utc() - contest.start_at).total_seconds()
        progress = round(min(max(elapsed / total_span, 0), 1) * 100, 1) if total_span > 0 else 100.0

    return {
        "contest_id": contest.id,
        "status": rules.ContestStatus(contest.status).value,
        "started_bot": started,
        "total_participants": registered,
        "valid_participants": valid_participants,
        "eligible_participants": eligible,
        "total_referrals": total_refs,
        "active_referrals": valid,
        "invalid_referrals": inactive + rejected,
        "pending_referrals": pending,
        "conversion_rate": round(registered / started * 100, 1) if started else 0.0,
        "referral_conversion_rate": round(valid / total_refs * 100, 1) if total_refs else 0.0,
        "progress_percent": progress,
        "min_referrals": contest.min_referrals,
        "winners_count": contest.winners_count,
    }


def _fill_days(rows: dict[date, int], days: int, today: date) -> list[dict]:
    out = []
    for i in range(days - 1, -1, -1):
        d = today - timedelta(days=i)
        out.append({"date": d.isoformat(), "value": int(rows.get(d, 0))})
    return out


def _as_date(value) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


async def daily_registrations(session: AsyncSession, contest: Contest, days: int = 30) -> list[dict]:
    day = _local_day(session, ContestParticipant.registered_at, contest.timezone)
    since = now_utc() - timedelta(days=days + 1)
    rows = (
        await session.execute(
            select(day, func.count())
            .where(ContestParticipant.contest_id == contest.id, ContestParticipant.registered_at >= since)
            .group_by(day)
        )
    ).all()
    today = rules.to_local(now_utc(), contest.timezone).date()
    return _fill_days({_as_date(d): c for d, c in rows if d is not None}, days, today)


async def daily_referrals(session: AsyncSession, contest: Contest, days: int = 30) -> list[dict]:
    day = _local_day(session, Referral.validated_at, contest.timezone)
    since = now_utc() - timedelta(days=days + 1)
    rows = (
        await session.execute(
            select(day, func.count())
            .where(Referral.contest_id == contest.id, Referral.validated_at >= since)
            .group_by(day)
        )
    ).all()
    today = rules.to_local(now_utc(), contest.timezone).date()
    return _fill_days({_as_date(d): c for d, c in rows if d is not None}, days, today)


async def eligibility_distribution(session: AsyncSession, contest: Contest) -> list[dict]:
    """Histogram of registered participants by valid referral count bucket."""
    m = max(contest.min_referrals, 1)
    buckets = [(0, 0), (1, max(m // 2, 1)), (max(m // 2, 1) + 1, m - 1), (m, m * 2 - 1), (m * 2, 10**9)]
    out = []
    for lo, hi in buckets:
        if lo > hi:
            continue
        cnt = await session.scalar(
            select(func.count()).select_from(ContestParticipant).where(
                ContestParticipant.contest_id == contest.id,
                ContestParticipant.registered_at.is_not(None),
                ContestParticipant.valid_referrals_count >= lo,
                ContestParticipant.valid_referrals_count <= hi,
            )
        )
        label = f"{lo}" if lo == hi else (f"{lo}+" if hi >= 10**9 else f"{lo}–{hi}")
        out.append({"bucket": label, "value": int(cnt or 0), "eligible_range": lo >= contest.min_referrals})
    return out
