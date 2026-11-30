from __future__ import annotations

import html
from datetime import date, datetime, time, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.responses import Response
from sqlalchemy import func, or_, select

from app.api.deps import DbSession, can, client_ip, get_contest_or_404, paginate_params, require
from app.api.serializers import mini_participant, participant_out
from app.core import permissions as P
from app.models import AdminUser, Contest, ContestParticipant, Referral, ReferralStatus, User
from app.schemas import BlockIn, ContactIn, Message, Page, ParticipantOut
from app.services import export_service, rules
from app.services.audit import log_action
from app.services.referral_service import set_participant_blocked

router = APIRouter(prefix="/api", tags=["participants"])

SORTS = {
    "registered_at": ContestParticipant.registered_at,
    "created_at": ContestParticipant.created_at,
    "valid_referrals": ContestParticipant.valid_referrals_count,
    "total_invited": ContestParticipant.total_referrals_count,
    "full_name": ContestParticipant.full_name,
    "id": ContestParticipant.id,
}


def parse_id(term: str) -> int | None:
    """Search term as a BIGINT id, or None when it is not one."""
    if not (term.isascii() and term.isdigit()) or len(term) > 18:
        return None
    return int(term)


def build_query(
    contest: Contest,
    q: str | None,
    eligible: bool | None,
    registered: bool | None,
    subscribed: bool | None,
    blocked: bool | None,
    date_from: date | None,
    date_to: date | None,
    *,
    search_phone: bool,
):
    cp = ContestParticipant
    stmt = select(cp).join(User, User.id == cp.user_id).where(cp.contest_id == contest.id)
    if q:
        term = q.strip().lstrip("@")
        conds = [
            User.username.ilike(f"%{term}%"),
            User.first_name.ilike(f"%{term}%"),
            User.last_name.ilike(f"%{term}%"),
            cp.full_name.ilike(f"%{term}%"),
            cp.referral_code == term,
        ]
        if (number := parse_id(term)) is not None:
            conds += [User.telegram_id == number, cp.id == number]
        # Without the phone permission a search would reveal masked digits one by one.
        if search_phone and term.isascii() and term.isdigit():
            conds.append(cp.phone.contains(term))
        stmt = stmt.where(or_(*conds))
    if eligible is not None:
        stmt = stmt.where(cp.is_eligible.is_(eligible))
    if registered is not None:
        stmt = stmt.where(cp.registered_at.is_not(None) if registered else cp.registered_at.is_(None))
    if subscribed is not None:
        stmt = stmt.where(cp.is_subscribed.is_(subscribed))
    if blocked is not None:
        stmt = stmt.where(or_(cp.is_blocked.is_(True), User.is_blocked.is_(True)) if blocked else (cp.is_blocked.is_(False) & User.is_blocked.is_(False)))
    if date_from:
        stmt = stmt.where(cp.registered_at >= rules.to_utc(datetime.combine(date_from, time.min), contest.timezone))
    if date_to:
        stmt = stmt.where(cp.registered_at < rules.to_utc(datetime.combine(date_to + timedelta(days=1), time.min), contest.timezone))
    return stmt


async def invalid_counts(session, ids: list[int]) -> dict[int, int]:
    if not ids:
        return {}
    rows = await session.execute(
        select(Referral.inviter_id, func.count())
        .where(Referral.inviter_id.in_(ids), Referral.status.in_([ReferralStatus.INACTIVE, ReferralStatus.REJECTED]))
        .group_by(Referral.inviter_id)
    )
    return {int(a): int(b) for a, b in rows.all()}


@router.get("/contests/{contest_id}/participants", response_model=Page[ParticipantOut])
async def list_participants(
    contest_id: int,
    session: DbSession,
    admin: AdminUser = require(P.PARTICIPANTS_READ),
    q: str | None = Query(default=None, max_length=100),
    eligible: bool | None = None,
    registered: bool | None = None,
    subscribed: bool | None = None,
    blocked: bool | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    sort: Literal["registered_at", "created_at", "valid_referrals", "total_invited", "full_name", "id"] = "registered_at",
    order: Literal["asc", "desc"] = "desc",
    page: int = 1,
    page_size: int = 25,
) -> Page[ParticipantOut]:
    contest = await get_contest_or_404(session, contest_id)
    page, page_size = paginate_params(page, page_size)
    show_phone = can(admin, P.PARTICIPANTS_PHONE)
    stmt = build_query(contest, q, eligible, registered, subscribed, blocked, date_from, date_to, search_phone=show_phone)
    total = await session.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    col = SORTS[sort]
    ordering = col.desc().nulls_last() if order == "desc" else col.asc().nulls_last()
    rows = (await session.scalars(stmt.order_by(ordering, ContestParticipant.id.desc()).offset((page - 1) * page_size).limit(page_size))).unique().all()
    inv = await invalid_counts(session, [p.id for p in rows])
    return Page(
        items=[participant_out(p, show_phone=show_phone, invalid=inv.get(p.id, 0)) for p in rows],
        total=int(total or 0), page=page, page_size=page_size,
    )


@router.get("/contests/{contest_id}/participants/stats", response_model=dict)
async def participant_stats(contest_id: int, session: DbSession, _: AdminUser = require(P.STATS_READ)) -> dict:
    from app.services.stats_service import contest_summary

    return await contest_summary(session, await get_contest_or_404(session, contest_id))


@router.get("/contests/{contest_id}/participants/export")
async def export_participants(
    contest_id: int,
    request: Request,
    session: DbSession,
    admin: AdminUser = require(P.EXPORT),
    format: Literal["csv", "xlsx"] = "csv",
    q: str | None = None,
    eligible: bool | None = None,
    registered: bool | None = None,
    subscribed: bool | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> Response:
    contest = await get_contest_or_404(session, contest_id)
    show_phone = can(admin, P.PARTICIPANTS_PHONE)
    stmt = build_query(contest, q, eligible, registered, subscribed, None, date_from, date_to, search_phone=show_phone)
    rows = []
    offset = 0
    while True:  # stream from DB in chunks to keep memory bounded
        chunk = (await session.scalars(stmt.order_by(ContestParticipant.id).offset(offset).limit(2000))).unique().all()
        if not chunk:
            break
        inv = await invalid_counts(session, [p.id for p in chunk])
        for p in chunk:
            out = participant_out(p, show_phone=show_phone, invalid=inv.get(p.id, 0)).model_dump()
            out["participant_id"] = out["id"]
            out["registered_at"] = rules.format_local(p.registered_at, contest.timezone) if p.registered_at else ""
            rows.append(out)
        offset += len(chunk)
    await log_action(session, "participants.exported", admin_id=admin.id, entity_type="contest", entity_id=contest.id,
                     details={"format": format, "count": len(rows)}, ip_address=client_ip(request))
    await session.commit()
    filename = f"participants_contest_{contest.id}.{format}"
    if format == "xlsx":
        body = export_service.rows_to_xlsx(export_service.PARTICIPANT_COLUMNS, rows)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        body = export_service.rows_to_csv(export_service.PARTICIPANT_COLUMNS, rows)
        media = "text/csv; charset=utf-8"
    return Response(body, media_type=media, headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/participants/{participant_id}", response_model=dict)
async def participant_detail(participant_id: int, session: DbSession, admin: AdminUser = require(P.PARTICIPANTS_READ)) -> dict:
    p = await session.get(ContestParticipant, participant_id)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ishtirokchi topilmadi")
    inv = await invalid_counts(session, [p.id])
    show_phone = can(admin, P.PARTICIPANTS_PHONE)
    inviter_ref = await session.scalar(select(Referral).where(Referral.invited_id == p.id))
    inviter = None
    if inviter_ref:
        ip = await session.get(ContestParticipant, inviter_ref.inviter_id)
        inviter = {**mini_participant(ip), "referral_status": ReferralStatus(inviter_ref.status).value} if ip else None
    invited_rows = (
        await session.execute(
            select(Referral, ContestParticipant)
            .join(ContestParticipant, ContestParticipant.id == Referral.invited_id)
            .where(Referral.inviter_id == p.id)
            .order_by(Referral.created_at.desc())
            .limit(500)
        )
    ).unique().all()
    return {
        "participant": participant_out(p, show_phone=show_phone, invalid=inv.get(p.id, 0)).model_dump(mode="json"),
        "invited_by": inviter,
        "invited": [
            {**mini_participant(ip), "referral_id": r.id, "status": ReferralStatus(r.status).value,
             "created_at": r.created_at.isoformat(), "validated_at": r.validated_at.isoformat() if r.validated_at else None}
            for r, ip in invited_rows
        ],
    }


@router.post("/participants/{participant_id}/contact", response_model=Message)
async def contact_participant(
    participant_id: int, request: Request, session: DbSession, data: ContactIn | None = None,
    admin: AdminUser = require(P.PARTICIPANTS_READ),
) -> Message:
    """Send the admin a profile link: users without a username have no t.me link,
    and Mini Apps cannot open tg://user links themselves. ``text`` is a ready message to copy."""
    p = await session.get(ContestParticipant, participant_id)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ishtirokchi topilmadi")
    if not admin.telegram_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Profilingizga Telegram ID biriktirilmagan («Adminlar» bo'limi)")
    name = html.escape(p.full_name or p.user.first_name or str(p.user.telegram_id))
    url = f"tg://user?id={p.user.telegram_id}"
    text = f'👤 <a href="{url}">{name}</a>\n🆔 <code>{p.user.telegram_id}</code>\n\nXabar yozish uchun ism ustiga bosing.'
    if data:
        text += f"\n\nMatndan nusxa olish uchun ustiga bosing:\n<code>{html.escape(data.text, quote=False)}</code>"
    chat_id = admin.telegram_id
    await session.close()  # no pooled connection while waiting on Telegram
    send = request.app.state.telegram.send_message
    markup = {"inline_keyboard": [[{"text": "✍️ Xabar yozish", "url": url}]]}
    # Telegram refuses the button for users with restricted privacy; the mention still works.
    if not (await send(chat_id, text, reply_markup=markup) or await send(chat_id, text)):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Havolani yuborib bo'lmadi. Avval botga /start yuboring")
    return Message(detail="Profil havolasi bot chatiga yuborildi")


@router.post("/participants/{participant_id}/block", response_model=ParticipantOut)
async def block_participant(
    participant_id: int, data: BlockIn, request: Request, session: DbSession, admin: AdminUser = require(P.PARTICIPANTS_WRITE)
) -> ParticipantOut:
    p = await session.get(ContestParticipant, participant_id)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ishtirokchi topilmadi")
    contest = await get_contest_or_404(session, p.contest_id)
    notes = await set_participant_blocked(session, p, contest, data.blocked, data.reason)
    await log_action(session, "participant.blocked" if data.blocked else "participant.unblocked", admin_id=admin.id,
                     entity_type="participant", entity_id=p.id, details={"reason": data.reason}, ip_address=client_ip(request))
    await session.commit()
    if notes:
        from app.services.notification_service import deliver

        await deliver(session, notes, request.app.state.telegram.send_message)
    inv = await invalid_counts(session, [p.id])
    return participant_out(p, show_phone=can(admin, P.PARTICIPANTS_PHONE), invalid=inv.get(p.id, 0))
