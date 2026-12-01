from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import DbSession, can, client_ip, get_contest_or_404, paginate_params, require
from app.api.routers.participants import build_query
from app.api.serializers import draw_out, mini_participant, participant_out
from app.core import permissions as P
from app.models import AdminUser, ContestParticipant, Winner, WinnerDraw
from app.schemas import DrawIn, DrawOut, NextWinnerIn, Page, ParticipantOut, SkippedOut
from app.services import draw_service, export_service, rules, winner_notify
from app.services.audit import log_action

router = APIRouter(prefix="/api", tags=["winners"])


@router.get("/contests/{contest_id}/leaderboard", response_model=Page[ParticipantOut])
async def leaderboard(
    contest_id: int,
    session: DbSession,
    admin: AdminUser = require(P.WINNERS_READ),
    q: str | None = Query(default=None, max_length=100),
    eligible: bool | None = None,
    page: int = 1,
    page_size: int = 50,
) -> Page[ParticipantOut]:
    contest = await get_contest_or_404(session, contest_id)
    page, page_size = paginate_params(page, page_size)
    show_phone = can(admin, P.PARTICIPANTS_PHONE)
    stmt = build_query(contest, q, eligible, True, None, None, None, None, search_phone=show_phone)
    total = await session.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    rows = (
        await session.scalars(
            stmt.order_by(
                ContestParticipant.is_eligible.desc(), ContestParticipant.valid_referrals_count.desc(),
                ContestParticipant.registered_at.asc(), ContestParticipant.id,
            )
            .offset((page - 1) * page_size).limit(page_size)
        )
    ).unique().all()
    return Page(items=[participant_out(p, show_phone=show_phone) for p in rows], total=int(total or 0), page=page, page_size=page_size)


@router.get("/contests/{contest_id}/eligible", response_model=dict)
async def eligible_summary(contest_id: int, session: DbSession, admin: AdminUser = require(P.WINNERS_READ)) -> dict:
    """Authoritative eligible count computed from referral rows (same query the draw uses)."""
    contest = await get_contest_or_404(session, contest_id)
    rows = await draw_service.eligible_participant_rows(session, contest)
    registered = await session.scalar(
        select(func.count()).select_from(ContestParticipant).where(ContestParticipant.contest_id == contest.id, ContestParticipant.registered_at.is_not(None))
    )
    draw = await session.scalar(select(WinnerDraw).where(WinnerDraw.contest_id == contest.id))
    limit = draw_service.winners_limit(contest, draw) if draw else min(contest.winners_count, len(rows))
    return {
        "contest_id": contest.id,
        "contest_title": contest.title,
        "status": rules.ContestStatus(contest.status).value,
        "total_participants": int(registered or 0),
        "eligible_count": len(rows),
        "min_referrals": contest.min_referrals,
        "winners_count": contest.winners_count,
        "can_draw": rules.can_draw(contest.status) and draw is None and len(rows) > 0,
        "existing_draw_id": draw.id if draw else None,
        "drawn_count": len(draw.winners) if draw else 0,
        "winners_limit": limit,
        "prize_contact": await winner_notify.prize_contact(session, draw.initiated_by if draw else admin),
    }


@router.get("/contests/{contest_id}/draw-pool", response_model=list[dict])
async def draw_pool(contest_id: int, session: DbSession, _: AdminUser = require(P.WINNERS_READ), limit: int = Query(default=60, le=200)) -> list[dict]:
    """Random sample of eligible participants used ONLY for the roulette visuals."""
    await get_contest_or_404(session, contest_id)
    rows = (
        await session.scalars(
            select(ContestParticipant)
            .where(ContestParticipant.contest_id == contest_id, ContestParticipant.is_eligible.is_(True))
            .order_by(func.random()).limit(limit)
        )
    ).unique().all()
    return [{**mini_participant(p), "valid_referrals": p.valid_referrals_count} for p in rows]


async def _out(session: AsyncSession, draw: WinnerDraw, admin: AdminUser) -> DrawOut:
    congrats = await draw_service.congratulations(session, draw)
    people: dict[int, ContestParticipant] = {}
    if draw.skipped:
        ids = [s["participant_id"] for s in draw.skipped]
        people = {p.id: p for p in (await session.scalars(select(ContestParticipant).where(ContestParticipant.id.in_(ids)))).unique()}
    skipped = []
    for s in draw.skipped:
        p = people.get(s["participant_id"])
        skipped.append(SkippedOut(
            **s, telegram_id=p.user.telegram_id if p else None, username=p.user.username if p else None,
            full_name=(p.full_name or p.user.first_name) if p else None,
        ))
    # The seed decides the next winners too, so nobody sees it until the result is final.
    return draw_out(draw, show_phone=can(admin, P.PARTICIPANTS_PHONE), show_seed=draw.status == "CONFIRMED", congrats=congrats, skipped=skipped)


@router.post("/contests/{contest_id}/draws", response_model=DrawOut, status_code=status.HTTP_201_CREATED)
async def start_draw(contest_id: int, data: DrawIn, request: Request, session: DbSession, admin: AdminUser = require(P.WINNERS_DRAW)) -> DrawOut:
    await log_action(session, "draw.started", admin_id=admin.id, entity_type="contest", entity_id=contest_id,
                     details={"winners_count": data.winners_count}, ip_address=client_ip(request))
    await session.commit()
    try:
        draw = await draw_service.run_draw(session, contest_id, admin.id, data.winners_count, request.app.state.telegram.is_member, client_ip(request))
    except draw_service.DrawConflict as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Bu konkurs uchun g'oliblar allaqachon aniqlangan (draw #{exc.args[0]})") from exc
    except draw_service.DrawRejected as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    return await _out(session, draw, admin)


@router.post("/contests/{contest_id}/draws/next", response_model=DrawOut)
async def next_winner(contest_id: int, data: NextWinnerIn, request: Request, session: DbSession, admin: AdminUser = require(P.WINNERS_DRAW)) -> DrawOut:
    """One click, one winner."""
    try:
        draw = await draw_service.draw_next(session, contest_id, admin.id, data.position, request.app.state.telegram.is_member, client_ip(request))
    except draw_service.DrawRejected as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    return await _out(session, draw, admin)


@router.get("/contests/{contest_id}/draws", response_model=list[DrawOut])
async def list_draws(contest_id: int, session: DbSession, admin: AdminUser = require(P.WINNERS_READ)) -> list[DrawOut]:
    rows = (await session.scalars(select(WinnerDraw).where(WinnerDraw.contest_id == contest_id).order_by(WinnerDraw.id.desc()))).unique().all()
    return [await _out(session, d, admin) for d in rows]


async def _get_draw(session, draw_id: int) -> WinnerDraw:
    draw = await session.get(WinnerDraw, draw_id)
    if draw is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Natija topilmadi")
    return draw


@router.get("/draws/{draw_id}", response_model=DrawOut)
async def get_draw(draw_id: int, session: DbSession, admin: AdminUser = require(P.WINNERS_READ)) -> DrawOut:
    return await _out(session, await _get_draw(session, draw_id), admin)


@router.post("/draws/{draw_id}/confirm", response_model=DrawOut)
async def confirm(draw_id: int, request: Request, session: DbSession, admin: AdminUser = require(P.WINNERS_DRAW)) -> DrawOut:
    draw = await draw_service.confirm_draw(session, await _get_draw(session, draw_id), admin.id, client_ip(request))
    return await _out(session, draw, admin)


@router.post("/draws/{draw_id}/winners/{participant_id}/notify", response_model=DrawOut)
async def notify_again(draw_id: int, participant_id: int, request: Request, session: DbSession, admin: AdminUser = require(P.WINNERS_DRAW)) -> DrawOut:
    """Queue the prize message again when it could not be delivered. Never repeats a delivered one."""
    winner = await session.scalar(
        select(Winner).where(Winner.draw_id == draw_id, Winner.participant_id == participant_id).with_for_update(of=Winner)
    )
    if winner is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "G'olib topilmadi")
    if winner.notify_status in (winner_notify.SENT, winner_notify.PENDING):
        raise HTTPException(status.HTTP_409_CONFLICT, "Xabar allaqachon yuborilgan yoki navbatda")
    winner.notify_status, winner.notify_attempts, winner.notify_error = winner_notify.PENDING, 0, None
    await log_action(session, "draw.notify_again", admin_id=admin.id, entity_type="draw", entity_id=draw_id,
                     details={"participant_id": participant_id}, ip_address=client_ip(request))
    await session.commit()
    return await _out(session, await _get_draw(session, draw_id), admin)


@router.get("/draws/{draw_id}/verify", response_model=dict)
async def verify(draw_id: int, session: DbSession, _: AdminUser = require(P.WINNERS_READ)) -> dict:
    return draw_service.verify_draw(await _get_draw(session, draw_id))


@router.get("/draws/{draw_id}/export")
async def export_winners(
    draw_id: int, request: Request, session: DbSession, admin: AdminUser = require(P.EXPORT), format: Literal["csv", "pdf"] = "csv"
) -> Response:
    draw = await _get_draw(session, draw_id)
    contest = await get_contest_or_404(session, draw.contest_id)
    out = draw_out(draw, show_phone=can(admin, P.PARTICIPANTS_PHONE))
    winners = [
        {**w.model_dump(), "full_name": w.full_name or w.first_name, "username": f"@{w.username}" if w.username else ""}
        for w in out.winners
    ]
    await log_action(session, "draw.exported", admin_id=admin.id, entity_type="draw", entity_id=draw.id, details={"format": format}, ip_address=client_ip(request))
    await session.commit()
    if format == "pdf":
        body = export_service.winners_pdf(contest.title, out.model_dump(), winners, contest.timezone)
        return Response(body, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="winners_draw_{draw.id}.pdf"'})
    body = export_service.rows_to_csv(export_service.WINNER_COLUMNS, winners)
    return Response(body, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="winners_draw_{draw.id}.csv"'})
