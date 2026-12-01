from __future__ import annotations

from app.core.config import get_settings
from app.core.permissions import effective_permissions
from app.core.tokens import sign_media
from app.models import AdminUser, ContestParticipant, User, WinnerDraw
from app.schemas import AdminOut, DrawOut, ParticipantOut, SkippedOut, WinnerOut
from app.services.rules import StepName
from app.utils.phone import mask_phone


def avatar_url(telegram_id: int) -> str:
    settings = get_settings()
    exp, sig = sign_media(f"avatar:{telegram_id}", settings.SECRET_KEY)
    return f"/api/media/avatar/{telegram_id}?exp={exp}&sig={sig}"


def admin_out(admin: AdminUser) -> AdminOut:
    return AdminOut(
        id=admin.id,
        username=admin.username,
        full_name=admin.full_name,
        telegram_id=admin.telegram_id,
        role=admin.role.name,
        role_title=admin.role.title,
        permissions=effective_permissions(admin.role.permissions),
        is_active=admin.is_active,
        last_login_at=admin.last_login_at,
        created_at=admin.created_at,
    )


def participant_status(p: ContestParticipant, user: User) -> str:
    if p.is_blocked or user.is_blocked:
        return "blocked"
    if p.registered_at is None:
        return {
            StepName.SUBSCRIBE: "awaiting_subscription",
            StepName.FULL_NAME: "awaiting_name",
            StepName.PHONE: "awaiting_phone",
        }.get(StepName(p.step), "incomplete")
    if not p.is_subscribed:
        return "unsubscribed"
    return "active"


def participant_out(p: ContestParticipant, *, show_phone: bool, invalid: int = 0) -> ParticipantOut:
    user = p.user
    return ParticipantOut(
        id=p.id,
        contest_id=p.contest_id,
        user_id=user.id,
        telegram_id=user.telegram_id,
        username=user.username,
        first_name=user.first_name,
        last_name=user.last_name,
        full_name=p.full_name,
        phone=p.phone if show_phone else mask_phone(p.phone),
        avatar_url=avatar_url(user.telegram_id),
        registered_at=p.registered_at,
        created_at=p.created_at,
        step=StepName(p.step).value,
        referral_code=p.referral_code,
        referral_link=get_settings().referral_link(p.referral_code),
        total_invited=p.total_referrals_count,
        valid_referrals=p.valid_referrals_count,
        invalid_referrals=invalid,
        is_eligible=p.is_eligible,
        is_subscribed=p.is_subscribed,
        subscription_checked_at=p.subscription_checked_at,
        is_blocked=p.is_blocked or user.is_blocked,
        blocked_reason=p.blocked_reason or user.blocked_reason,
        status=participant_status(p, user),
    )


def mini_participant(p: ContestParticipant) -> dict:
    return {
        "id": p.id,
        "telegram_id": p.user.telegram_id,
        "username": p.user.username,
        "full_name": p.full_name or p.user.first_name,
        "avatar_url": avatar_url(p.user.telegram_id),
    }


def draw_out(draw: WinnerDraw, *, show_phone: bool, show_seed: bool = True, congrats: dict[int, str] | None = None,
             skipped: list[SkippedOut] | None = None) -> DrawOut:
    winners = []
    for w in sorted(draw.winners, key=lambda x: x.position):
        p = w.participant
        winners.append(
            WinnerOut(
                position=w.position,
                participant_id=p.id,
                telegram_id=p.user.telegram_id,
                username=p.user.username,
                full_name=p.full_name,
                first_name=p.user.first_name,
                phone=p.phone if show_phone else mask_phone(p.phone),
                avatar_url=avatar_url(p.user.telegram_id),
                valid_referrals=w.valid_referrals_at_draw,
                congrats_text=(congrats or {}).get(p.id, ""),
                notify_status=w.notify_status,
                notify_error=w.notify_error,
            )
        )
    return DrawOut(
        id=draw.id,
        contest_id=draw.contest_id,
        status=draw.status,
        winners_requested=draw.winners_requested,
        eligible_count=draw.eligible_count,
        total_participants=draw.total_participants,
        min_referrals_at_draw=draw.min_referrals_at_draw,
        algorithm=draw.algorithm,
        snapshot_hash=draw.snapshot_hash,
        seed=draw.seed if show_seed else None,
        drawn_at=draw.drawn_at,
        confirmed_at=draw.confirmed_at,
        initiated_by=draw.initiated_by.username if draw.initiated_by else None,
        winners=winners,
        skipped=skipped or [],
    )
