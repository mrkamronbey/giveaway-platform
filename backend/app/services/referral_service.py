"""Registration, referral attribution, referral validity and eligibility.

All counters are *derived*: ``recalculate_participant`` recounts VALID referral
rows inside the same transaction while holding a row lock on the inviter, so
concurrent registrations can never produce a wrong count.  Every referral
status change is written to ``referral_status_history``.
"""
from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import and_, func, not_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import (
    Channel,
    Contest,
    ContestParticipant,
    ContestStatus,
    Referral,
    ReferralStatus,
    ReferralStatusHistory,
    StepName,
    User,
)
from app.services import rules
from app.services.templating import humanize_duration_uz
from app.utils.phone import PhoneValidationError, normalize_phone

log = logging.getLogger(__name__)

# (chat_ref, telegram_user_id) -> True (member) | False (not member) | None (could not check)
MembershipChecker = Callable[[int | str, int], Awaitable[bool | None]]


@dataclass
class Notification:
    telegram_id: int
    contest_id: int
    key: str
    participant_id: int
    extra: dict = field(default_factory=dict)
    channel_ids: tuple[int, ...] = ()  # the channels to join again


@dataclass
class JoinResult:
    participant: ContestParticipant
    created: bool
    referral_created: bool = False
    rejection_reason: str | None = None


@dataclass
class SubscriptionResult:
    subscribed: bool
    missing: list[Channel]
    unverifiable: list[Channel]
    notifications: list[Notification] = field(default_factory=list)


@dataclass
class RegistrationResult:
    newly_registered: bool
    notifications: list[Notification] = field(default_factory=list)


class RegistrationError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def now_utc() -> datetime:
    return datetime.now(UTC)


# --------------------------------------------------------------------- users


async def upsert_user(
    session: AsyncSession,
    *,
    telegram_id: int,
    username: str | None,
    first_name: str | None,
    last_name: str | None,
    language_code: str | None,
) -> User:
    user = await session.scalar(select(User).where(User.telegram_id == telegram_id))
    if user is None:
        user = User(
            telegram_id=telegram_id,
            username=username,
            first_name=first_name,
            last_name=last_name,
            language_code=language_code,
            last_seen_at=now_utc(),
        )
        try:
            async with session.begin_nested():
                session.add(user)
                await session.flush()
            return user
        except IntegrityError:
            user = await session.scalar(select(User).where(User.telegram_id == telegram_id))
            if user is None:  # pragma: no cover - should be impossible
                raise
    user.username = username
    user.first_name = first_name
    user.last_name = last_name
    user.language_code = language_code
    user.last_seen_at = now_utc()
    user.bot_blocked = False
    return user


# ------------------------------------------------------------------ contests


async def get_current_contest(session: AsyncSession) -> Contest | None:
    """The contest the bot serves when /start has no (valid) referral code."""
    base = select(Contest).where(Contest.deleted_at.is_(None))
    for status, order in (
        (ContestStatus.ACTIVE, Contest.start_at.desc()),
        (ContestStatus.PAUSED, Contest.start_at.desc()),
        (ContestStatus.SCHEDULED, Contest.start_at.asc()),
        (ContestStatus.FINISHED, Contest.end_at.desc()),
    ):
        contest = await session.scalar(base.where(Contest.status == status).order_by(order, Contest.id.desc()).limit(1))
        if contest:
            return contest
    return None


async def resolve_start(session: AsyncSession, start_param: str | None) -> tuple[Contest | None, ContestParticipant | None]:
    inviter = None
    if start_param and rules.is_valid_code_format(start_param):
        inviter = await session.scalar(
            select(ContestParticipant).where(ContestParticipant.referral_code == start_param)
        )
    if inviter is not None:
        contest = await session.get(Contest, inviter.contest_id)
        if contest is not None and contest.deleted_at is None and contest.status not in (
            ContestStatus.CANCELLED, ContestStatus.DRAFT
        ):
            return contest, inviter
    return await get_current_contest(session), None


async def get_active_channels(session: AsyncSession, contest_id: int) -> list[Channel]:
    stmt = (
        select(Channel)
        .where(Channel.contest_id == contest_id, Channel.is_active.is_(True), Channel.deleted_at.is_(None))
        .order_by(Channel.sort_order, Channel.id)
    )
    return list((await session.scalars(stmt)).all())


async def get_participant(session: AsyncSession, contest_id: int, user_id: int) -> ContestParticipant | None:
    return await session.scalar(
        select(ContestParticipant).where(
            ContestParticipant.contest_id == contest_id, ContestParticipant.user_id == user_id
        )
    )


# -------------------------------------------------------------------- joining


async def _inviter_ancestor_user_ids(session: AsyncSession, inviter: ContestParticipant, max_depth: int = 100) -> list[int]:
    """Walk up the referral chain of ``inviter`` (same contest) and collect user ids."""
    ancestors: list[int] = []
    current_id = inviter.id
    seen: set[int] = set()
    for _ in range(max_depth):
        row = await session.execute(
            select(Referral.inviter_id, ContestParticipant.user_id)
            .join(ContestParticipant, ContestParticipant.id == Referral.inviter_id)
            .where(Referral.invited_id == current_id)
        )
        found = row.first()
        if not found or found[0] in seen:
            break
        seen.add(found[0])
        ancestors.append(found[1])
        current_id = found[0]
    return ancestors


async def join_contest(
    session: AsyncSession,
    user: User,
    contest: Contest,
    inviter: ContestParticipant | None = None,
) -> JoinResult:
    """Idempotently create the participant row and (maybe) a PENDING referral."""
    participant = await get_participant(session, contest.id, user.id)
    created = False
    if participant is None:
        for _attempt in range(5):
            candidate = ContestParticipant(
                contest_id=contest.id,
                user_id=user.id,
                referral_code=rules.generate_referral_code(),
                step=StepName.SUBSCRIBE,
            )
            try:
                async with session.begin_nested():
                    session.add(candidate)
                    await session.flush()
                participant, created = candidate, True
                break
            except IntegrityError:
                participant = await get_participant(session, contest.id, user.id)
                if participant is not None:
                    break  # concurrent /start created it
                # else: referral_code collision → retry with a new code
        if participant is None:  # pragma: no cover
            raise RuntimeError("Could not create participant")

    user.current_contest_id = contest.id
    result = JoinResult(participant=participant, created=created)
    if inviter is None:
        return result

    existing_ref = await session.scalar(select(Referral.id).where(Referral.invited_id == participant.id))
    inviter_user = await session.get(User, inviter.user_id)
    reason = rules.check_referral_attempt(
        inviter_user_id=inviter.user_id,
        invited_user_id=user.id,
        inviter_contest_id=inviter.contest_id,
        contest_id=contest.id,
        inviter_registered=inviter.registered_at is not None,
        inviter_blocked=inviter.is_blocked or bool(inviter_user and inviter_user.is_blocked),
        invited_registered=participant.registered_at is not None,
        invited_has_referral=existing_ref is not None,
        inviter_ancestor_user_ids=await _inviter_ancestor_user_ids(session, inviter),
    )
    if reason is None and not rules.accepts_registrations(contest.status, contest.allow_pre_registration):
        reason = "contest_not_accepting"
    if reason:
        result.rejection_reason = reason
        log.info("referral rejected: %s (inviter=%s invited=%s)", reason, inviter.id, participant.id)
        return result

    referral = Referral(contest_id=contest.id, inviter_id=inviter.id, invited_id=participant.id, status=ReferralStatus.PENDING)
    try:
        async with session.begin_nested():
            session.add(referral)
            await session.flush()
            session.add(ReferralStatusHistory(referral_id=referral.id, old_status=None, new_status=ReferralStatus.PENDING.value, reason="link_opened"))
            await session.flush()
        result.referral_created = True
        await recalculate_participant(session, inviter.id, contest)
    except IntegrityError:
        result.rejection_reason = "duplicate_referral"
    return result


# ----------------------------------------------------------- counting / status


def _lock_participant(participant_id: int):
    """SELECT ... FOR NO KEY UPDATE on one participant row.

    NO KEY UPDATE (not FOR UPDATE): we only change non-key columns, and a plain
    FOR UPDATE conflicts with the FOR KEY SHARE lock PostgreSQL takes on the
    inviter row whenever another transaction inserts a referral pointing at
    it, which deadlocks concurrent registrations. Locks of this kind still
    serialise each other, so recounts stay exact. ``populate_existing``
    refreshes an already-loaded instance with the locked row's current values.
    """
    return (
        select(ContestParticipant)
        .where(ContestParticipant.id == participant_id)
        .with_for_update(of=ContestParticipant, key_share=True)
        .execution_options(populate_existing=True)
    )


async def recalculate_participant(session: AsyncSession, participant_id: int, contest: Contest) -> ContestParticipant:
    """Recompute derived counters + eligibility from referral rows (row-locked)."""
    participant = await session.scalar(_lock_participant(participant_id))
    if participant is None:  # pragma: no cover
        raise LookupError(participant_id)
    counts = dict(
        (
            await session.execute(
                select(Referral.status, func.count()).where(Referral.inviter_id == participant_id).group_by(Referral.status)
            )
        ).all()
    )
    valid = int(counts.get(ReferralStatus.VALID, 0))
    total = int(sum(v for k, v in counts.items() if k != ReferralStatus.REJECTED))
    user = await session.get(User, participant.user_id)
    participant.valid_referrals_count = valid
    participant.total_referrals_count = total
    participant.is_eligible = rules.is_eligible(
        registered=participant.registered_at is not None,
        subscribed=participant.is_subscribed,
        blocked=participant.is_blocked or bool(user and user.is_blocked),
        valid_referrals=valid,
        min_referrals=contest.min_referrals,
        require_subscription=contest.require_subscription_for_eligibility,
    )
    await session.flush()
    return participant


async def transition_referral(session: AsyncSession, referral: Referral, new_status: ReferralStatus, reason: str) -> bool:
    if referral.status == new_status:
        return False
    old = referral.status
    referral.status = new_status
    referral.status_reason = reason
    if new_status == ReferralStatus.VALID:
        referral.validated_at = now_utc()
        referral.invalidated_at = None
    elif new_status in (ReferralStatus.INACTIVE, ReferralStatus.REJECTED):
        referral.invalidated_at = now_utc()
    session.add(ReferralStatusHistory(referral_id=referral.id, old_status=ReferralStatus(old).value, new_status=new_status.value, reason=reason))
    await session.flush()
    return True


async def sync_referral_of(
    session: AsyncSession, invited: ContestParticipant, contest: Contest, reason: str
) -> list[Notification]:
    """Bring the referral where ``invited`` is the invitee in line with its state."""
    if rules.referrals_frozen(contest.status, contest.freeze_on_end):
        return []
    referral = await session.scalar(
        select(Referral)
        .where(Referral.invited_id == invited.id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    )
    if referral is None:
        return []
    invited_user = await session.get(User, invited.user_id)
    target = rules.next_referral_status(
        referral.status,
        invited_registered=invited.registered_at is not None,
        invited_subscribed=invited.is_subscribed,
        invited_blocked=invited.is_blocked or bool(invited_user and invited_user.is_blocked),
        restore_on_rejoin=contest.restore_referrals_on_rejoin,
    )
    # Referrals only become VALID while the contest accepts registrations.
    if target == ReferralStatus.VALID and referral.status == ReferralStatus.PENDING and not rules.accepts_registrations(
        contest.status, contest.allow_pre_registration
    ):
        return []
    old = ReferralStatus(referral.status)
    if not await transition_referral(session, referral, target, reason):
        return []

    inviter = await recalculate_participant(session, referral.inviter_id, contest)
    inviter_user = await session.get(User, inviter.user_id)
    if inviter_user is None or inviter.is_blocked:
        return []
    note_key = None
    if target == ReferralStatus.VALID:
        note_key = "referral_restored" if old == ReferralStatus.INACTIVE else "referral_added"
    elif target == ReferralStatus.INACTIVE and old == ReferralStatus.VALID:
        note_key = "referral_cancelled"
    if not note_key:
        return []
    notes = [Notification(inviter_user.telegram_id, contest.id, note_key, inviter.id, {"invited_name": invited.full_name or ""})]
    if note_key == "referral_added" and inviter.valid_referrals_count == contest.min_referrals and inviter.is_eligible:
        notes.append(Notification(inviter_user.telegram_id, contest.id, "referral_goal_reached", inviter.id))
    return notes


# ------------------------------------------------------------- subscription


async def check_membership(
    channels: list[Channel], telegram_id: int, checker: MembershipChecker
) -> tuple[list[Channel], list[Channel]]:
    missing, unverifiable = [], []
    for channel in channels:
        status = await checker(channel.chat_ref, telegram_id)
        if status is None:
            unverifiable.append(channel)
        elif not status:
            missing.append(channel)
    return missing, unverifiable


async def apply_subscription_state(
    session: AsyncSession, participant: ContestParticipant, contest: Contest, subscribed: bool, reason: str,
    missing_ids: tuple[int, ...] = (),
) -> list[Notification]:
    # Lock + refresh: the caller may have waited on Telegram since loading the row.
    await session.scalar(_lock_participant(participant.id))
    participant.subscription_checked_at = now_utc()
    if rules.referrals_frozen(contest.status, contest.freeze_on_end):
        return []
    changed = participant.is_subscribed != subscribed
    participant.is_subscribed = subscribed
    if subscribed and participant.step == StepName.SUBSCRIBE:
        participant.step = StepName.FULL_NAME
    await session.flush()
    if not changed:
        return []
    notes = await sync_referral_of(session, participant, contest, reason)
    await recalculate_participant(session, participant.id, contest)
    if not subscribed and participant.registered_at is not None:
        user = await session.get(User, participant.user_id)
        if user is not None:
            notes.append(Notification(user.telegram_id, contest.id, "self_unsubscribed", participant.id, channel_ids=missing_ids))
    return notes


async def verify_subscription(
    session: AsyncSession,
    participant: ContestParticipant,
    contest: Contest,
    telegram_id: int,
    checker: MembershipChecker,
    *,
    reason: str = "user_check",
) -> SubscriptionResult:
    channels = await get_active_channels(session, contest.id)
    missing, unverifiable = await check_membership(channels, telegram_id, checker)
    if unverifiable:
        log.warning("cannot verify membership for channels %s", [c.id for c in unverifiable])
        if not missing:
            # An API error proves nothing: keep the last known state. Someone never
            # verified stays unsubscribed, a subscribed user is not penalised.
            return SubscriptionResult(participant.is_subscribed, missing, unverifiable)
    subscribed = not missing
    notes = await apply_subscription_state(session, participant, contest, subscribed, reason, tuple(c.id for c in missing))
    return SubscriptionResult(subscribed, missing, unverifiable, notes)


# -------------------------------------------------------------- registration


async def set_full_name(session: AsyncSession, participant: ContestParticipant, raw: str) -> str:
    if participant.step != StepName.FULL_NAME:
        raise RegistrationError("wrong_step")
    try:
        name = rules.normalize_full_name(raw)
    except rules.NameValidationError as exc:
        raise RegistrationError("invalid_full_name") from exc
    participant.full_name = name
    participant.step = StepName.PHONE
    await session.flush()
    return name


async def _lock_phone(session: AsyncSession, contest_id: int, phone: str) -> None:
    """Serialise registrations with the same phone until the transaction ends.

    Uniqueness is a per-contest option, so a plain unique constraint cannot express it.
    """
    if session.get_bind().dialect.name == "postgresql":
        await session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"phone:{contest_id}:{phone}", 0))))


async def set_phone(
    session: AsyncSession,
    participant: ContestParticipant,
    contest: Contest,
    raw: str,
    *,
    from_contact: bool,
    contact_user_id: int | None,
    sender_telegram_id: int,
) -> RegistrationResult:
    if participant.step != StepName.PHONE:
        raise RegistrationError("wrong_step")
    # Typed numbers are unverified: only a shared Telegram contact is accepted.
    if not from_contact:
        raise RegistrationError("contact_required")
    if contact_user_id != sender_telegram_id and not contest.allow_foreign_contact:
        raise RegistrationError("foreign_contact")
    # Telegram contacts are always international, usually without the leading "+".
    international = "+" + raw.strip().lstrip("+")
    try:
        phone = normalize_phone(international, get_settings().DEFAULT_COUNTRY_CODE).e164
    except PhoneValidationError as exc:
        raise RegistrationError("invalid_phone") from exc
    if contest.unique_phone:
        await _lock_phone(session, contest.id, phone)
        taken = await session.scalar(
            select(ContestParticipant.id).where(
                ContestParticipant.contest_id == contest.id,
                ContestParticipant.phone == phone,
                ContestParticipant.id != participant.id,
            )
        )
        if taken:
            raise RegistrationError("phone_taken")
    participant.phone = phone
    participant.phone_from_contact = contact_user_id == sender_telegram_id
    return await complete_registration(session, participant, contest)


async def complete_registration(
    session: AsyncSession, participant: ContestParticipant, contest: Contest
) -> RegistrationResult:
    """Idempotent: a second call never double-counts a referral."""
    locked = await session.scalar(_lock_participant(participant.id))
    assert locked is not None
    if locked.registered_at is not None:
        return RegistrationResult(newly_registered=False)
    if not locked.full_name or not locked.phone:
        raise RegistrationError("incomplete")
    if not rules.accepts_registrations(contest.status, contest.allow_pre_registration):
        raise RegistrationError("contest_not_accepting")
    if locked.is_blocked:
        raise RegistrationError("blocked")
    if not locked.is_subscribed:
        raise RegistrationError("not_subscribed")
    locked.registered_at = now_utc()
    locked.step = StepName.DONE
    await session.flush()
    notes = await sync_referral_of(session, locked, contest, "registration_completed")
    await recalculate_participant(session, locked.id, contest)
    return RegistrationResult(newly_registered=True, notifications=notes)


async def reset_current_step(session: AsyncSession, participant: ContestParticipant) -> None:
    if participant.step == StepName.PHONE:
        participant.step = StepName.FULL_NAME
        participant.full_name = None
    await session.flush()


# ---------------------------------------------------------------- moderation


async def set_participant_blocked(
    session: AsyncSession, participant: ContestParticipant, contest: Contest, blocked: bool, reason: str | None
) -> list[Notification]:
    participant.is_blocked = blocked
    participant.blocked_reason = reason if blocked else None
    await session.flush()
    notes: list[Notification] = []
    referral = await session.scalar(
        select(Referral)
        .where(Referral.invited_id == participant.id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    )
    if referral is not None:
        if blocked:
            if await transition_referral(session, referral, ReferralStatus.REJECTED, "participant_blocked"):
                await recalculate_participant(session, referral.inviter_id, contest)
        elif referral.status == ReferralStatus.REJECTED and referral.status_reason == "participant_blocked":
            # Undo the block exactly: restore the status it replaced (works for paused
            # and frozen contests too), then sync with the current subscription state.
            previous = await session.scalar(
                select(ReferralStatusHistory.old_status)
                .where(ReferralStatusHistory.referral_id == referral.id, ReferralStatusHistory.reason == "participant_blocked")
                .order_by(ReferralStatusHistory.id.desc())
                .limit(1)
            )
            validated_at, invalidated_at = referral.validated_at, referral.invalidated_at
            restored = ReferralStatus(previous or ReferralStatus.PENDING)
            await transition_referral(session, referral, restored, "participant_unblocked")
            if restored == ReferralStatus.VALID and validated_at is not None:
                referral.validated_at = validated_at  # keep the original date in statistics
            elif restored == ReferralStatus.INACTIVE:
                referral.invalidated_at = invalidated_at
            elif restored == ReferralStatus.PENDING:
                referral.invalidated_at = None
            await recalculate_participant(session, referral.inviter_id, contest)
            notes = await sync_referral_of(session, participant, contest, "participant_unblocked")
    await recalculate_participant(session, participant.id, contest)
    return notes


async def recalculate_contest(session: AsyncSession, contest: Contest) -> int:
    """Refresh eligibility of every participant it changed for (e.g. new min_referrals).

    Commits after each row: holding many participant locks at once would
    deadlock with registrations, which lock the invited row, then the inviter.
    """
    cp = ContestParticipant
    expected = and_(
        cp.registered_at.is_not(None),
        cp.is_blocked.is_(False),
        User.is_blocked.is_(False),
        cp.valid_referrals_count >= contest.min_referrals,
        *([cp.is_subscribed.is_(True)] if contest.require_subscription_for_eligibility else []),
    )
    await session.commit()  # publish the new rule before anyone is recounted
    ids = (
        await session.scalars(
            select(cp.id).join(User, User.id == cp.user_id)
            .where(cp.contest_id == contest.id, or_(and_(expected, cp.is_eligible.is_(False)), and_(not_(expected), cp.is_eligible.is_(True))))
            .order_by(cp.id)
        )
    ).all()
    await session.commit()
    for pid in ids:
        await recalculate_participant(session, pid, contest)
        await session.commit()
    return len(ids)


# ---------------------------------------------------------------- variables


async def count_registered(session: AsyncSession, contest_id: int) -> int:
    return int(
        await session.scalar(
            select(func.count()).select_from(ContestParticipant).where(
                ContestParticipant.contest_id == contest_id, ContestParticipant.registered_at.is_not(None)
            )
        )
        or 0
    )


async def build_variables(
    session: AsyncSession,
    contest: Contest,
    participant: ContestParticipant | None = None,
    user: User | None = None,
    eligible_texts: tuple[str, str] = ("✅", "⏳"),
) -> dict[str, object]:
    settings = get_settings()
    variables: dict[str, object] = {
        "contest_title": contest.title,
        "minimum_referrals": contest.min_referrals,
        "total_participants": await count_registered(session, contest.id),
        "start_at": rules.format_local(contest.start_at, contest.timezone),
        "end_at": rules.format_local(contest.end_at, contest.timezone),
        "starts_in": humanize_duration_uz(contest.start_at - now_utc()) if contest.start_at else "—",
    }
    if user is not None:
        variables.update(first_name=user.first_name or "", username=("@" + user.username) if user.username else "")
    if participant is not None:
        variables.update(
            full_name=participant.full_name or (user.first_name if user else "") or "",
            referral_link=settings.referral_link(participant.referral_code),
            valid_referrals=participant.valid_referrals_count,
            total_invited=participant.total_referrals_count,
            remaining_referrals=rules.remaining_referrals(participant.valid_referrals_count, contest.min_referrals),
            eligibility_status=eligible_texts[0] if participant.is_eligible else eligible_texts[1],
        )
    return variables
