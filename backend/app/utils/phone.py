"""Phone number validation and normalization (E.164).

Pure-stdlib implementation so it can be unit-tested and reused by both the bot
and the API without extra dependencies.  Uzbekistan (+998) numbers get strict
validation; other countries get generic E.164 validation (8-15 digits).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_STRIP_RE = re.compile(r"[\s\-().]")
_DIGITS_RE = re.compile(r"^\+?\d+$")

# Valid Uzbek mobile / fixed operator codes (2-digit prefixes after +998).
UZ_OPERATOR_CODES = {
    "20", "33", "50", "55", "61", "62", "65", "66", "67", "69", "70", "71", "72",
    "73", "74", "75", "76", "77", "78", "79", "87", "88", "90", "91", "93", "94",
    "95", "97", "98", "99",
}


class PhoneValidationError(ValueError):
    """Raised when a phone number cannot be normalized."""


@dataclass(frozen=True)
class NormalizedPhone:
    e164: str  # e.g. +998901234567
    country_code: str  # e.g. 998

    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.e164


def normalize_phone(raw: str | None, default_country_code: str = "998") -> NormalizedPhone:
    """Normalize user input or a Telegram contact phone to E.164.

    Accepted examples: ``+998 90 123-45-67``, ``998901234567``, ``901234567``
    (local Uzbek format), ``00998901234567``, ``+1 (415) 555-2671``.
    """
    if raw is None:
        raise PhoneValidationError("empty")
    value = _STRIP_RE.sub("", str(raw).strip())
    if not value:
        raise PhoneValidationError("empty")
    if not _DIGITS_RE.match(value):
        raise PhoneValidationError("invalid_characters")

    has_plus = value.startswith("+")
    digits = value.lstrip("+")
    if not has_plus and digits.startswith("00"):
        digits = digits[2:]
        has_plus = True

    cc = default_country_code
    if not has_plus:
        # Telegram contacts usually arrive without '+', e.g. "998901234567".
        if digits.startswith(cc) and len(digits) == len(cc) + 9:
            pass
        elif cc == "998" and len(digits) == 9:
            digits = cc + digits
        elif cc == "998" and len(digits) == 10 and digits.startswith("8"):
            # legacy "8 90 1234567" style
            digits = cc + digits[1:]
        elif len(digits) >= 11:
            pass  # assume it already contains a country code
        else:
            raise PhoneValidationError("invalid_length")

    if digits.startswith("998"):
        if len(digits) != 12:
            raise PhoneValidationError("invalid_length")
        if digits[3:5] not in UZ_OPERATOR_CODES:
            raise PhoneValidationError("invalid_operator")
        return NormalizedPhone(e164="+" + digits, country_code="998")

    if not 8 <= len(digits) <= 15 or digits.startswith("0"):
        raise PhoneValidationError("invalid_length")
    return NormalizedPhone(e164="+" + digits, country_code=_guess_cc(digits))


def _guess_cc(digits: str) -> str:
    # Rough guess only used for display/statistics.
    if digits.startswith("1") or digits.startswith("7"):
        return digits[0]
    return digits[:3] if len(digits) > 11 else digits[:2]


def mask_phone(e164: str | None) -> str | None:
    """Mask a phone number for admins without the phone permission."""
    if not e164:
        return e164
    if len(e164) <= 6:
        return "*" * len(e164)
    return e164[:5] + "*" * (len(e164) - 7) + e164[-2:]
