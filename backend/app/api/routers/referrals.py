from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import aliased

from app.api.deps import DbSession, get_contest_or_404, paginate_params, require
from app.api.routers.participants import parse_id
from app.api.serializers import mini_participant
from app.core import permissions as P
from app.models import AdminUser, ContestParticipant, Referral, ReferralStatus, ReferralStatusHistory, User
from app.schemas import Page, ReferralHistoryOut, ReferralOut

router = APIRouter(prefix="/api", tags=["referrals"])


@router.get("/contests/{contest_id}/referrals", response_model=Page[ReferralOut])
async def list_referrals(
    contest_id: int,
    session: DbSession,
    _: AdminUser = require(P.REFERRALS_READ),
    status_filter: Literal["PENDING", "VALID", "INACTIVE", "REJECTED"] | None = Query(default=None, alias="status"),
    inviter_id: int | None = None,
    q: str | None = Query(default=None, max_length=100),
    page: int = 1,
    page_size: int = 25,
) -> Page[ReferralOut]:
    await get_contest_or_404(session, contest_id)
    page, page_size = paginate_params(page, page_size)
    inviter = aliased(ContestParticipant)
    invited = aliased(ContestParticipant)
    inviter_user = aliased(User)
    invited_user = aliased(User)
    stmt = (
        select(Referral, inviter, invited)
        .join(inviter, inviter.id == Referral.inviter_id)
        .join(invited, invited.id == Referral.invited_id)
        .join(inviter_user, inviter_user.id == inviter.user_id)
        .join(invited_user, invited_user.id == invited.user_id)
        .where(Referral.contest_id == contest_id)
    )
    if status_filter:
        stmt = stmt.where(Referral.status == ReferralStatus(status_filter))
    if inviter_id:
        stmt = stmt.where(Referral.inviter_id == inviter_id)
    if q:
        term = q.strip().lstrip("@")
        conds = [
            inviter_user.username.ilike(f"%{term}%"), invited_user.username.ilike(f"%{term}%"),
            inviter.full_name.ilike(f"%{term}%"), invited.full_name.ilike(f"%{term}%"),
        ]
        if (number := parse_id(term)) is not None:
            conds += [inviter_user.telegram_id == number, invited_user.telegram_id == number]
        stmt = stmt.where(or_(*conds))
    total = await session.scalar(select(func.count()).select_from(stmt.with_only_columns(Referral.id).subquery()))
    rows = (await session.execute(stmt.order_by(Referral.created_at.desc()).offset((page - 1) * page_size).limit(page_size))).unique().all()
    items = [
        ReferralOut(
            id=r.id, contest_id=r.contest_id, status=ReferralStatus(r.status).value, status_reason=r.status_reason,
            created_at=r.created_at, validated_at=r.validated_at, invalidated_at=r.invalidated_at,
            inviter=mini_participant(a), invited=mini_participant(b),
        )
        for r, a, b in rows
    ]
    return Page(items=items, total=int(total or 0), page=page, page_size=page_size)


@router.get("/contests/{contest_id}/referrals/stats", response_model=dict)
async def referral_stats(contest_id: int, session: DbSession, _: AdminUser = require(P.REFERRALS_READ)) -> dict:
    await get_contest_or_404(session, contest_id)
    counts = dict(
        (await session.execute(select(Referral.status, func.count()).where(Referral.contest_id == contest_id).group_by(Referral.status))).all()
    )
    by_status = {s.value: int(counts.get(s, 0)) for s in ReferralStatus}
    top = (
        await session.scalars(
            select(ContestParticipant)
            .where(ContestParticipant.contest_id == contest_id, ContestParticipant.valid_referrals_count > 0)
            .order_by(ContestParticipant.valid_referrals_count.desc(), ContestParticipant.registered_at.asc())
            .limit(10)
        )
    ).unique().all()
    return {
        "by_status": by_status,
        "total": sum(by_status.values()),
        "top_inviters": [{**mini_participant(p), "valid_referrals": p.valid_referrals_count} for p in top],
    }


@router.get("/referrals/{referral_id}/history", response_model=list[ReferralHistoryOut])
async def referral_history(referral_id: int, session: DbSession, _: AdminUser = require(P.REFERRALS_READ)) -> list[ReferralStatusHistory]:
    if await session.get(Referral, referral_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Referal topilmadi")
    rows = await session.scalars(
        select(ReferralStatusHistory).where(ReferralStatusHistory.referral_id == referral_id).order_by(ReferralStatusHistory.created_at, ReferralStatusHistory.id)
    )
    return list(rows.all())
