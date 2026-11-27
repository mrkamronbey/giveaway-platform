"""Telegram Web App initData verification.

Implements the algorithm from https://core.telegram.org/bots/webapps
#validating-data-received-via-the-mini-app :

    secret_key = HMAC_SHA256(key="WebAppData", msg=bot_token)
    hash       = hex(HMAC_SHA256(key=secret_key, msg=data_check_string))

The data_check_string is every received field except ``hash`` sorted
alphabetically and joined as ``key=value`` with ``\n``.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from urllib.parse import parse_qsl


class InitDataError(ValueError):
    """Raised when initData is missing, tampered with, or expired."""


@dataclass(frozen=True)
class WebAppUser:
    id: int
    first_name: str
    last_name: str | None
    username: str | None
    language_code: str | None
    photo_url: str | None
    auth_date: int


def _secret_key(bot_token: str) -> bytes:
    return hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()


def build_data_check_string(fields: dict[str, str]) -> str:
    return "\n".join(f"{k}={fields[k]}" for k in sorted(fields) if k != "hash")


def sign_init_data(fields: dict[str, str], bot_token: str) -> str:
    """Compute the hash Telegram would attach (used by tests and tooling)."""
    dcs = build_data_check_string(fields)
    return hmac.new(_secret_key(bot_token), dcs.encode(), hashlib.sha256).hexdigest()


def verify_init_data(
    init_data: str,
    bot_token: str,
    max_age_seconds: int = 3600,
    now: float | None = None,
) -> WebAppUser:
    if not init_data or not bot_token:
        raise InitDataError("missing_init_data")
    try:
        pairs = parse_qsl(init_data, keep_blank_values=True, strict_parsing=True)
    except ValueError as exc:
        raise InitDataError("malformed_init_data") from exc

    fields: dict[str, str] = {}
    for key, value in pairs:
        if key in fields:
            raise InitDataError("duplicate_field")
        fields[key] = value

    received_hash = fields.get("hash")
    if not received_hash:
        raise InitDataError("missing_hash")

    expected = sign_init_data(fields, bot_token)
    if not hmac.compare_digest(expected, received_hash):
        raise InitDataError("invalid_hash")

    try:
        auth_date = int(fields.get("auth_date", "0"))
    except ValueError as exc:
        raise InitDataError("invalid_auth_date") from exc
    current = time.time() if now is None else now
    if auth_date <= 0:
        raise InitDataError("invalid_auth_date")
    if current - auth_date > max_age_seconds:
        raise InitDataError("expired")
    if auth_date - current > 60:  # clock skew protection
        raise InitDataError("auth_date_in_future")

    try:
        user_data = json.loads(fields.get("user", ""))
        user_id = int(user_data["id"])
    except (ValueError, KeyError, TypeError) as exc:
        raise InitDataError("invalid_user") from exc

    return WebAppUser(
        id=user_id,
        first_name=str(user_data.get("first_name", "")),
        last_name=user_data.get("last_name"),
        username=user_data.get("username"),
        language_code=user_data.get("language_code"),
        photo_url=user_data.get("photo_url"),
        auth_date=auth_date,
    )
