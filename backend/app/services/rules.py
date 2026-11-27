"""Pure business rules: contest status machine, eligibility, referral checks,
full-name validation. No database or framework imports — fully unit-testable."""
from __future__ import annotations

import enum
import re
import secrets
from collections.abc import Iterable
from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class ContestStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    SCHEDULED = "SCHEDULED"
    ACTIVE = "ACTIVE"
    PAUSED = "PAUSED"
    FINISHED = "FINISHED"
    CANCELLED = "CANCELLED"


class ReferralStatus(str, enum.Enum):
    PENDING = "PENDING"  # invited user opened the link, not yet registered
    VALID = "VALID"  # counted towards the inviter
    INACTIVE = "INACTIVE"  # invited user left a mandatory channel
    REJECTED = "REJECTED"  # permanently not counted (blocked, fraud, contest closed)


class StepName(str, enum.Enum):
    SUBSCRIBE = "subscribe"
    FULL_NAME = "full_name"
    PHONE = "phone"
    DONE = "done"


# --------------------------------------------------------------------------- time


def get_zone(name: str | None, default: str = "Asia/Tashkent") -> ZoneInfo:
    try:
        return ZoneInfo(name or default)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo(default)


def to_utc(value: datetime | None, tz_name: str | None = "Asia/Tashkent") -> datetime | None:
    """Naive datetimes are interpreted in the contest timezone."""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=get_zone(tz_name))
    return value.astimezone(UTC)


def to_local(value: datetime | None, tz_name: str | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(get_zone(tz_name))


def format_local(value: datetime | None, tz_name: str | None) -> str:
    local = to_local(value, tz_name)
    return local.strftime("%d.%m.%Y %H:%M") if local else "—"


# ------------------------------------------------------------------ contest status

_MANUAL_TRANSITIONS: dict[str, dict[ContestStatus, ContestStatus]] = {
    "publish": {ContestStatus.DRAFT: ContestStatus.SCHEDULED},
    "start": {
        ContestStatus.DRAFT: ContestStatus.ACTIVE,
        ContestStatus.SCHEDULED: ContestStatus.ACTIVE,
    },
    "pause": {ContestStatus.ACTIVE: ContestStatus.PAUSED},
    "resume": {ContestStatus.PAUSED: ContestStatus.ACTIVE},
    "end": {
        ContestStatus.ACTIVE: ContestStatus.FINISHED,
        ContestStatus.PAUSED: ContestStatus.FINISHED,
        ContestStatus.SCHEDULED: ContestStatus.FINISHED,
    },
    "cancel": {
        ContestStatus.DRAFT: ContestStatus.CANCELLED,
        ContestStatus.SCHEDULED: ContestStatus.CANCELLED,
        ContestStatus.ACTIVE: ContestStatus.CANCELLED,
        ContestStatus.PAUSED: ContestStatus.CANCELLED,
    },
}

MANUAL_ACTIONS = tuple(_MANUAL_TRANSITIONS)


class TransitionError(ValueError):
    pass


def manual_transition(status: ContestStatus | str, action: str) -> ContestStatus:
    status = ContestStatus(status)
    mapping = _MANUAL_TRANSITIONS.get(action)
    if mapping is None:
        raise TransitionError(f"Noma'lum amal: {action}")
    if status not in mapping:
        raise TransitionError(f"'{status.value}' holatidagi konkursga '{action}' amalini qo'llab bo'lmaydi")
    return mapping[status]


def automatic_status(
    status: ContestStatus | str,
    start_at: datetime | None,
    end_at: datetime | None,
    now: datetime,
) -> ContestStatus:
    """Return the status a contest should have at ``now`` (scheduler tick)."""
    status = ContestStatus(status)
    if status in (ContestStatus.DRAFT, ContestStatus.CANCELLED, ContestStatus.FINISHED):
        return status
    if end_at is not None and now >= end_at:
        return ContestStatus.FINISHED
    if status == ContestStatus.SCHEDULED and start_at is not None and now >= start_at:
        return ContestStatus.ACTIVE
    return status


def accepts_registrations(status: ContestStatus | str, allow_pre_registration: bool) -> bool:
    status = ContestStatus(status)
    if status == ContestStatus.ACTIVE:
        return True
    return status == ContestStatus.SCHEDULED and allow_pre_registration


def referrals_frozen(status: ContestStatus | str, freeze_on_end: bool) -> bool:
    """True when referral statuses must no longer change."""
    status = ContestStatus(status)
    if status == ContestStatus.CANCELLED:
        return True
    return status == ContestStatus.FINISHED and freeze_on_end


def can_draw(status: ContestStatus | str) -> bool:
    return ContestStatus(status) in (ContestStatus.FINISHED, ContestStatus.ACTIVE, ContestStatus.PAUSED)


# --------------------------------------------------------------------- eligibility


def is_eligible(
    *,
    registered: bool,
    subscribed: bool,
    blocked: bool,
    valid_referrals: int,
    min_referrals: int,
    require_subscription: bool = True,
) -> bool:
    if not registered or blocked:
        return False
    if require_subscription and not subscribed:
        return False
    return valid_referrals >= max(min_referrals, 0)


def remaining_referrals(valid_referrals: int, min_referrals: int) -> int:
    return max(min_referrals - valid_referrals, 0)


# ------------------------------------------------------------------------ referral

REFERRAL_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"
REFERRAL_CODE_LENGTH = 10
_CODE_RE = re.compile(r"^[A-Za-z0-9]{6,32}$")


def generate_referral_code(length: int = REFERRAL_CODE_LENGTH) -> str:
    return "".join(secrets.choice(REFERRAL_CODE_ALPHABET) for _ in range(length))


def is_valid_code_format(code: str | None) -> bool:
    return bool(code) and bool(_CODE_RE.match(code or ""))


def check_referral_attempt(
    *,
    inviter_user_id: int,
    invited_user_id: int,
    inviter_contest_id: int,
    contest_id: int,
    inviter_registered: bool,
    inviter_blocked: bool,
    invited_registered: bool,
    invited_has_referral: bool,
    inviter_ancestor_user_ids: Iterable[int] = (),
) -> str | None:
    """Return ``None`` if a referral may be created, otherwise a rejection reason."""
    if inviter_contest_id != contest_id:
        return "contest_mismatch"
    if inviter_user_id == invited_user_id:
        return "self_referral"
    if invited_registered:
        return "already_registered"
    if invited_has_referral:
        return "duplicate_referral"
    if not inviter_registered:
        return "inviter_not_registered"
    if inviter_blocked:
        return "inviter_blocked"
    if invited_user_id in set(inviter_ancestor_user_ids):
        return "referral_cycle"
    return None


def next_referral_status(
    current: ReferralStatus | str,
    *,
    invited_registered: bool,
    invited_subscribed: bool,
    invited_blocked: bool,
    restore_on_rejoin: bool,
) -> ReferralStatus:
    """Compute the status a referral should have given the invited user's state."""
    current = ReferralStatus(current)
    if current == ReferralStatus.REJECTED:
        return current
    if invited_blocked:
        return ReferralStatus.REJECTED
    if not invited_registered:
        return ReferralStatus.PENDING
    if invited_subscribed:
        if current == ReferralStatus.INACTIVE and not restore_on_rejoin:
            return ReferralStatus.INACTIVE
        return ReferralStatus.VALID
    # registered but not subscribed
    if current == ReferralStatus.VALID or current == ReferralStatus.INACTIVE:
        return ReferralStatus.INACTIVE
    return ReferralStatus.PENDING


# ----------------------------------------------------------------------- full name

_NAME_ALLOWED_RE = re.compile(r"^[^\W\d_]+(?:[\s'`ʻʼ’‘\-.][^\W\d_]+)*\.?$", re.UNICODE)


class NameValidationError(ValueError):
    pass


def normalize_full_name(raw: str | None, *, min_words: int = 2) -> str:
    if raw is None:
        raise NameValidationError("empty")
    value = re.sub(r"\s+", " ", raw).strip()
    if not value:
        raise NameValidationError("empty")
    if len(value) < 3 or len(value) > 100:
        raise NameValidationError("length")
    if "@" in value or "http" in value.lower() or "t.me" in value.lower():
        raise NameValidationError("link")
    if any(ch.isdigit() for ch in value):
        raise NameValidationError("digits")
    if not _NAME_ALLOWED_RE.match(value):
        raise NameValidationError("characters")
    if len(value.split(" ")) < min_words:
        raise NameValidationError("words")
    return " ".join(part[:1].upper() + part[1:] for part in value.split(" "))
