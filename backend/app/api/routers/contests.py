from __future__ import annotations

import secrets
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Request, Response, UploadFile, status
from sqlalchemy import func, select

from app.api.deps import DbSession, client_ip, get_contest_or_404, paginate_params, require
from app.core import permissions as P
from app.core.config import get_settings
from app.models import AdminUser, Contest, ContestParticipant, ContestStatus
from app.schemas import ContestCreate, ContestOut, ContestUpdate, Page
from app.services import rules
from app.services.audit import log_action
from app.services.contest_service import ContestError, apply_manual_action, validate_schedule
from app.services.referral_service import now_utc, recalculate_contest

router = APIRouter(prefix="/api/contests", tags=["contests"])

# Rules that decide who can win; fixed once the contest is over.
_DRAW_RULES = {"min_referrals", "require_subscription_for_eligibility", "freeze_on_end", "restore_referrals_on_rejoin"}

_IMAGE_SIGNATURES = {b"\x89PNG": ".png", b"\xff\xd8\xff": ".jpg", b"RIFF": ".webp"}


async def _with_counts(session, contest: Contest) -> ContestOut:
    out = ContestOut.model_validate(contest)
    out.status = rules.ContestStatus(contest.status).value
    row = (
        await session.execute(
            select(func.count(ContestParticipant.registered_at), func.count().filter(ContestParticipant.is_eligible.is_(True)))
            .where(ContestParticipant.contest_id == contest.id)
        )
    ).first()
    out.participants_count, out.eligible_count = int(row[0] or 0), int(row[1] or 0)
    return out


def _apply(contest: Contest, data: ContestCreate | ContestUpdate) -> dict:
    nullable = {"description", "rules_text", "start_at", "end_at"}
    values = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None or k in nullable}
    tz = values.get("timezone") or contest.timezone or get_settings().DEFAULT_TIMEZONE
    for key in ("start_at", "end_at"):
        if key in values:
            values[key] = rules.to_utc(values[key], tz)
    changed = {}
    for key, value in values.items():
        if getattr(contest, key, None) != value:
            changed[key] = value
            setattr(contest, key, value)
    validate_schedule(contest.start_at, contest.end_at)
    return changed


@router.get("", response_model=Page[ContestOut])
async def list_contests(
    session: DbSession,
    _: AdminUser = require(P.CONTESTS_READ),
    status_filter: str | None = None,
    include_archived: bool = False,
    page: int = 1,
    page_size: int = 50,
) -> Page[ContestOut]:
    page, page_size = paginate_params(page, page_size)
    stmt = select(Contest)
    if not include_archived:
        stmt = stmt.where(Contest.deleted_at.is_(None))
    if status_filter:
        stmt = stmt.where(Contest.status == ContestStatus(status_filter))
    total = await session.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = (await session.scalars(stmt.order_by(Contest.created_at.desc()).offset((page - 1) * page_size).limit(page_size))).all()
    return Page(items=[await _with_counts(session, c) for c in rows], total=int(total or 0), page=page, page_size=page_size)


@router.post("", response_model=ContestOut, status_code=status.HTTP_201_CREATED)
async def create_contest(data: ContestCreate, request: Request, session: DbSession, admin: AdminUser = require(P.CONTESTS_WRITE)) -> ContestOut:
    settings = get_settings()
    contest = Contest(
        title=data.title, timezone=data.timezone or settings.DEFAULT_TIMEZONE, language=data.language or settings.DEFAULT_LANGUAGE,
        status=ContestStatus.DRAFT, created_by_id=admin.id,
    )
    try:
        _apply(contest, data)
    except ContestError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    session.add(contest)
    await session.flush()
    await log_action(session, "contest.created", admin_id=admin.id, entity_type="contest", entity_id=contest.id,
                     details={"title": contest.title}, ip_address=client_ip(request))
    await session.commit()
    return await _with_counts(session, contest)


@router.get("/{contest_id}", response_model=ContestOut)
async def get_contest(contest_id: int, session: DbSession, _: AdminUser = require(P.CONTESTS_READ)) -> ContestOut:
    return await _with_counts(session, await get_contest_or_404(session, contest_id))


@router.patch("/{contest_id}", response_model=ContestOut)
async def update_contest(
    contest_id: int, data: ContestUpdate, request: Request, session: DbSession, admin: AdminUser = require(P.CONTESTS_WRITE)
) -> ContestOut:
    # NO KEY UPDATE: serialises with finish/draw without blocking registrations.
    contest = await session.scalar(
        select(Contest).where(Contest.id == contest_id, Contest.deleted_at.is_(None)).with_for_update(key_share=True)
    )
    if contest is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Konkurs topilmadi")
    old_min = contest.min_referrals
    old_sub_rule = contest.require_subscription_for_eligibility
    try:
        changed = _apply(contest, data)
    except ContestError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    if contest.status in (ContestStatus.ACTIVE, ContestStatus.PAUSED, ContestStatus.SCHEDULED) and contest.end_at and contest.end_at <= now_utc():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Faol konkurs uchun tugash vaqti kelajakda bo'lishi kerak")
    if contest.status in (ContestStatus.FINISHED, ContestStatus.CANCELLED) and _DRAW_RULES & set(changed):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Yakunlangan konkursda g'oliblik shartlarini o'zgartirib bo'lmaydi")
    await session.flush()
    if changed:
        await log_action(session, "contest.updated", admin_id=admin.id, entity_type="contest", entity_id=contest.id,
                         details=changed, ip_address=client_ip(request))
    await session.commit()
    if contest.min_referrals != old_min or contest.require_subscription_for_eligibility != old_sub_rule:
        await recalculate_contest(session, contest)  # eligibility is always derived
    return await _with_counts(session, contest)


@router.delete("/{contest_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None, response_class=Response)
async def archive_contest(contest_id: int, request: Request, session: DbSession, admin: AdminUser = require(P.CONTESTS_WRITE)) -> None:
    contest = await get_contest_or_404(session, contest_id)
    if contest.status in (ContestStatus.ACTIVE, ContestStatus.PAUSED):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Faol konkursni arxivlashdan oldin uni yakunlang")
    contest.deleted_at = now_utc()
    await log_action(session, "contest.archived", admin_id=admin.id, entity_type="contest", entity_id=contest.id, ip_address=client_ip(request))
    await session.commit()


@router.post("/{contest_id}/actions/{action}", response_model=ContestOut)
async def contest_action(
    contest_id: int, action: str, request: Request, session: DbSession, admin: AdminUser = require(P.CONTESTS_WRITE)
) -> ContestOut:
    if action not in rules.MANUAL_ACTIONS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Noma'lum amal")
    contest = await session.scalar(select(Contest).where(Contest.id == contest_id, Contest.deleted_at.is_(None)).with_for_update())
    if contest is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Konkurs topilmadi")
    try:
        await apply_manual_action(session, contest, action, admin.id, client_ip(request))
    except ContestError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    await session.commit()
    return await _with_counts(session, contest)


@router.post("/{contest_id}/banner", response_model=ContestOut)
async def upload_banner(
    contest_id: int, request: Request, session: DbSession, file: UploadFile = File(...), admin: AdminUser = require(P.CONTESTS_WRITE)
) -> ContestOut:
    settings = get_settings()
    contest = await get_contest_or_404(session, contest_id)
    data = await file.read(settings.MAX_UPLOAD_MB * 1024 * 1024 + 1)
    if len(data) > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"Fayl {settings.MAX_UPLOAD_MB} MB dan oshmasin")
    ext = next((e for sig, e in _IMAGE_SIGNATURES.items() if data.startswith(sig)), None)
    if ext is None or (ext == ".webp" and data[8:12] != b"WEBP"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Faqat PNG, JPG yoki WEBP rasm yuklang")
    folder = Path(settings.MEDIA_DIR) / "banners"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{contest.id}_{secrets.token_hex(8)}{ext}"
    (folder / name).write_bytes(data)
    contest.banner_url = f"/media/banners/{name}"
    await log_action(session, "contest.banner_uploaded", admin_id=admin.id, entity_type="contest", entity_id=contest.id, ip_address=client_ip(request))
    await session.commit()
    return await _with_counts(session, contest)
