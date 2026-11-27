from datetime import UTC, datetime, timedelta

import pytest

from app.services import rules
from app.services.rules import ContestStatus as S
from app.services.rules import ReferralStatus as R

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


# ------------------------------------------------------------ contest automation

def test_scheduled_becomes_active_at_start():
    assert rules.automatic_status(S.SCHEDULED, NOW - timedelta(seconds=1), NOW + timedelta(days=1), NOW) == S.ACTIVE
    assert rules.automatic_status(S.SCHEDULED, NOW + timedelta(seconds=1), NOW + timedelta(days=1), NOW) == S.SCHEDULED


def test_active_and_paused_finish_at_end():
    assert rules.automatic_status(S.ACTIVE, NOW - timedelta(days=1), NOW, NOW) == S.FINISHED
    assert rules.automatic_status(S.PAUSED, NOW - timedelta(days=1), NOW - timedelta(minutes=1), NOW) == S.FINISHED
    assert rules.automatic_status(S.SCHEDULED, NOW - timedelta(days=2), NOW - timedelta(days=1), NOW) == S.FINISHED


def test_terminal_and_draft_states_never_change():
    for status in (S.DRAFT, S.CANCELLED, S.FINISHED):
        assert rules.automatic_status(status, NOW - timedelta(days=2), NOW - timedelta(days=1), NOW) == status


def test_manual_transitions():
    assert rules.manual_transition(S.DRAFT, "publish") == S.SCHEDULED
    assert rules.manual_transition(S.ACTIVE, "pause") == S.PAUSED
    assert rules.manual_transition(S.PAUSED, "resume") == S.ACTIVE
    assert rules.manual_transition(S.ACTIVE, "end") == S.FINISHED
    with pytest.raises(rules.TransitionError):
        rules.manual_transition(S.FINISHED, "start")
    with pytest.raises(rules.TransitionError):
        rules.manual_transition(S.ACTIVE, "explode")


def test_timezone_conversion_tashkent():
    local = datetime(2026, 12, 1, 10, 0)  # naive → Asia/Tashkent (UTC+5)
    assert rules.to_utc(local, "Asia/Tashkent") == datetime(2026, 12, 1, 5, 0, tzinfo=UTC)
    assert rules.format_local(datetime(2026, 12, 1, 5, 0, tzinfo=UTC), "Asia/Tashkent") == "01.12.2026 10:00"


def test_accepts_registrations_and_freeze():
    assert rules.accepts_registrations(S.ACTIVE, False)
    assert not rules.accepts_registrations(S.SCHEDULED, False)
    assert rules.accepts_registrations(S.SCHEDULED, True)
    assert not rules.accepts_registrations(S.FINISHED, True)
    assert rules.referrals_frozen(S.FINISHED, True)
    assert not rules.referrals_frozen(S.FINISHED, False)
    assert not rules.referrals_frozen(S.ACTIVE, True)


# -------------------------------------------------------------------- eligibility

@pytest.mark.parametrize(
    "kw,expected",
    [
        ({"registered": True, "subscribed": True, "blocked": False, "valid_referrals": 10, "min_referrals": 10}, True),
        ({"registered": True, "subscribed": True, "blocked": False, "valid_referrals": 9, "min_referrals": 10}, False),
        ({"registered": False, "subscribed": True, "blocked": False, "valid_referrals": 50, "min_referrals": 10}, False),
        ({"registered": True, "subscribed": False, "blocked": False, "valid_referrals": 50, "min_referrals": 10}, False),
        ({"registered": True, "subscribed": False, "blocked": False, "valid_referrals": 50, "min_referrals": 10, "require_subscription": False}, True),
        ({"registered": True, "subscribed": True, "blocked": True, "valid_referrals": 50, "min_referrals": 10}, False),
        ({"registered": True, "subscribed": True, "blocked": False, "valid_referrals": 0, "min_referrals": 0}, True),
    ],
)
def test_is_eligible(kw, expected):
    assert rules.is_eligible(**kw) is expected


def test_remaining_referrals():
    assert rules.remaining_referrals(3, 10) == 7
    assert rules.remaining_referrals(12, 10) == 0


# ---------------------------------------------------------------- referral rules

BASE = dict(
    inviter_user_id=1, invited_user_id=2, inviter_contest_id=5, contest_id=5, inviter_registered=True,
    inviter_blocked=False, invited_registered=False, invited_has_referral=False, inviter_ancestor_user_ids=(),
)


def test_valid_referral_attempt():
    assert rules.check_referral_attempt(**BASE) is None


@pytest.mark.parametrize(
    "override,reason",
    [
        ({"invited_user_id": 1}, "self_referral"),
        ({"invited_has_referral": True}, "duplicate_referral"),
        ({"invited_registered": True}, "already_registered"),
        ({"inviter_registered": False}, "inviter_not_registered"),
        ({"inviter_blocked": True}, "inviter_blocked"),
        ({"inviter_contest_id": 6}, "contest_mismatch"),
        ({"inviter_ancestor_user_ids": (7, 2)}, "referral_cycle"),
    ],
)
def test_rejected_referral_attempts(override, reason):
    assert rules.check_referral_attempt(**{**BASE, **override}) == reason


def test_referral_code_format_and_generation():
    codes = {rules.generate_referral_code() for _ in range(2000)}
    assert len(codes) == 2000
    assert all(rules.is_valid_code_format(c) for c in codes)
    for bad in ("", "ab", "abc$%^def", "x" * 40, "'; DROP TABLE users;--", None):
        assert not rules.is_valid_code_format(bad)


def _next(cur, **kw):
    base = dict(invited_registered=True, invited_subscribed=True, invited_blocked=False, restore_on_rejoin=True)
    return rules.next_referral_status(cur, **{**base, **kw})


def test_referral_status_lifecycle():
    assert _next(R.PENDING, invited_registered=False) == R.PENDING  # not registered → never counted
    assert _next(R.PENDING) == R.VALID  # activation
    assert _next(R.VALID, invited_subscribed=False) == R.INACTIVE  # deactivation
    assert _next(R.INACTIVE) == R.VALID  # restoration
    assert _next(R.INACTIVE, restore_on_rejoin=False) == R.INACTIVE
    assert _next(R.VALID, invited_blocked=True) == R.REJECTED
    assert _next(R.REJECTED) == R.REJECTED  # terminal


# ------------------------------------------------------------------- full names

@pytest.mark.parametrize("raw,expected", [
    ("alisher navoiy", "Alisher Navoiy"),
    ("  Oʻtkir   Hoshimov ", "Oʻtkir Hoshimov"),
    ("Abdulla Qodiriy-Julqunboy", "Abdulla Qodiriy-Julqunboy"),
    ("Иван Петров", "Иван Петров"),
    ("G'afur G'ulom", "G'afur G'ulom"),
])
def test_valid_names(raw, expected):
    assert rules.normalize_full_name(raw) == expected


@pytest.mark.parametrize("raw", ["", "Ali", "Ali 123", "@ali valiyev", "http://spam.uz link", "a" * 120 + " b", "Ali $$$"])
def test_invalid_names(raw):
    with pytest.raises(rules.NameValidationError):
        rules.normalize_full_name(raw)
