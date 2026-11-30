from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select

from app.api.deps import DbSession, can, get_contest_or_404, require
from app.core import permissions as P
from app.core.database import SessionLocal
from app.models import AdminUser, Contest, ContestParticipant, ContestStatus
from app.services import stats_service

router = APIRouter(prefix="/api", tags=["analytics"])


@router.get("/dashboard", response_model=dict)
async def dashboard(session: DbSession, _: AdminUser = require(P.STATS_READ)) -> dict:
    """Global overview across all non-archived contests."""
    contests = (await session.scalars(select(Contest).where(Contest.deleted_at.is_(None)))).all()
    by_status: dict[str, int] = {s.value: 0 for s in ContestStatus}
    for c in contests:
        by_status[ContestStatus(c.status).value] += 1
    total_users = await session.scalar(select(func.count(func.distinct(ContestParticipant.user_id))))
    return {"contests_by_status": by_status, "contests_total": len(contests), "unique_users": int(total_users or 0)}


@router.get("/contests/{contest_id}/analytics/summary", response_model=dict)
async def summary(contest_id: int, session: DbSession, _: AdminUser = require(P.STATS_READ)) -> dict:
    return await stats_service.contest_summary(session, await get_contest_or_404(session, contest_id))


@router.get("/contests/{contest_id}/analytics/registrations", response_model=list[dict])
async def registrations(contest_id: int, session: DbSession, _: AdminUser = require(P.STATS_READ), days: int = Query(default=30, ge=1, le=365)) -> list[dict]:
    return await stats_service.daily_registrations(session, await get_contest_or_404(session, contest_id), days)


@router.get("/contests/{contest_id}/analytics/referrals", response_model=list[dict])
async def referrals(contest_id: int, session: DbSession, _: AdminUser = require(P.STATS_READ), days: int = Query(default=30, ge=1, le=365)) -> list[dict]:
    return await stats_service.daily_referrals(session, await get_contest_or_404(session, contest_id), days)


@router.get("/contests/{contest_id}/analytics/eligibility", response_model=list[dict])
async def eligibility(contest_id: int, session: DbSession, _: AdminUser = require(P.STATS_READ)) -> list[dict]:
    return await stats_service.eligibility_distribution(session, await get_contest_or_404(session, contest_id))


@router.get("/contests/{contest_id}/analytics/stream")
async def stream(contest_id: int, request: Request, session: DbSession, admin: AdminUser = require(P.STATS_READ)) -> StreamingResponse:
    """Server-Sent Events: pushes the summary every 5 seconds for live dashboards."""
    await get_contest_or_404(session, contest_id)
    admin_id, token_version = admin.id, admin.token_version
    await session.close()  # do not hold a pooled connection while streaming

    async def events():
        while not await request.is_disconnected():
            async with SessionLocal() as s:
                # The stream outlives the request check: stop when access is revoked.
                current = await s.get(AdminUser, admin_id)
                if (
                    current is None or not current.is_active or current.token_version != token_version
                    or not can(current, P.STATS_READ)
                ):
                    break
                contest = await s.get(Contest, contest_id)
                if contest is None:
                    break
                data = await stats_service.contest_summary(s, contest)
            yield f"event: summary\ndata: {json.dumps(data)}\n\n"
            await asyncio.sleep(5)

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
