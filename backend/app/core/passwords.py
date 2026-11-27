"""Password hashing with PBKDF2-HMAC-SHA256 (stdlib, OWASP-recommended iterations)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

ALGORITHM = "pbkdf2_sha256"
ITERATIONS = 600_000


def hash_password(password: str, *, iterations: int = ITERATIONS) -> str:
    if not password:
        raise ValueError("Password must not be empty")
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return "$".join(
        [ALGORITHM, str(iterations), base64.b64encode(salt).decode(), base64.b64encode(dk).decode()]
    )


def verify_password(password: str, encoded: str | None) -> bool:
    if not password or not encoded:
        return False
    try:
        algorithm, iterations_s, salt_b64, hash_b64 = encoded.split("$", 3)
        if algorithm != ALGORITHM:
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(hash_b64)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, int(iterations_s))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(dk, expected)


def validate_password_strength(password: str) -> list[str]:
    problems = []
    if len(password) < 10:
        problems.append("Parol kamida 10 ta belgidan iborat bo'lishi kerak")
    if not any(c.isdigit() for c in password):
        problems.append("Parolda kamida bitta raqam bo'lishi kerak")
    if not any(c.isalpha() for c in password):
        problems.append("Parolda kamida bitta harf bo'lishi kerak")
    return problems
