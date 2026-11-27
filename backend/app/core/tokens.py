"""JWT access tokens and HMAC-signed media URLs."""
from __future__ import annotations

import hashlib
import hmac
import time
from datetime import UTC, datetime, timedelta

import jwt

TOKEN_TYPE_ACCESS = "access"


class TokenError(ValueError):
    pass


def create_access_token(
    admin_id: int,
    secret: str,
    *,
    expires_minutes: int = 720,
    algorithm: str = "HS256",
    auth_method: str = "password",
    token_version: int = 0,
) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(admin_id),
        "typ": TOKEN_TYPE_ACCESS,
        "amr": auth_method,
        "ver": token_version,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    return jwt.encode(payload, secret, algorithm=algorithm)


def decode_access_token(token: str, secret: str, *, algorithm: str = "HS256") -> dict:
    try:
        payload = jwt.decode(token, secret, algorithms=[algorithm], options={"require": ["exp", "sub"]})
    except jwt.ExpiredSignatureError as exc:
        raise TokenError("expired") from exc
    except jwt.PyJWTError as exc:
        raise TokenError("invalid") from exc
    if payload.get("typ") != TOKEN_TYPE_ACCESS:
        raise TokenError("wrong_type")
    try:
        payload["admin_id"] = int(payload["sub"])
    except (TypeError, ValueError) as exc:
        raise TokenError("invalid_subject") from exc
    return payload


def sign_media(resource: str, secret: str, ttl_seconds: int = 3600, now: float | None = None) -> tuple[int, str]:
    # Round expiry to the hour so URLs stay cacheable by the browser.
    current = int(now if now is not None else time.time())
    exp = (current // 3600 + 1) * 3600 + ttl_seconds
    sig = hmac.new(secret.encode(), f"{resource}:{exp}".encode(), hashlib.sha256).hexdigest()[:32]
    return exp, sig


def verify_media(resource: str, exp: int, sig: str, secret: str, now: float | None = None) -> bool:
    current = now if now is not None else time.time()
    if exp < current:
        return False
    expected = hmac.new(secret.encode(), f"{resource}:{exp}".encode(), hashlib.sha256).hexdigest()[:32]
    return hmac.compare_digest(expected, sig or "")
