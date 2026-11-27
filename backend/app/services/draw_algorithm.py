"""Verifiable, cryptographically secure winner selection.

A 256-bit seed is generated with :func:`secrets.token_hex`.  Winners are then
derived deterministically from (seed, sorted eligible snapshot) with
HMAC-SHA256 as a CSPRNG and rejection sampling (no modulo bias).  Storing the
seed and the snapshot lets anyone re-run :func:`verify_selection` later and
confirm the stored winners were not altered after the draw.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from collections.abc import Sequence

ALGORITHM_NAME = "hmac-sha256-rejection-v1"
_SPACE = 1 << 256


class DrawError(ValueError):
    pass


def generate_seed() -> str:
    return secrets.token_hex(32)


def snapshot_hash(candidate_ids: Sequence[int]) -> str:
    ordered = sorted(set(int(i) for i in candidate_ids))
    return hashlib.sha256(",".join(map(str, ordered)).encode()).hexdigest()


class _Stream:
    def __init__(self, seed_hex: str) -> None:
        try:
            self._key = bytes.fromhex(seed_hex)
        except ValueError as exc:
            raise DrawError("seed must be hex") from exc
        if len(self._key) < 16:
            raise DrawError("seed too short")
        self._counter = 0

    def _next(self) -> int:
        digest = hmac.new(self._key, self._counter.to_bytes(8, "big"), hashlib.sha256).digest()
        self._counter += 1
        return int.from_bytes(digest, "big")

    def below(self, n: int) -> int:
        if n <= 0:
            raise DrawError("n must be positive")
        limit = _SPACE - (_SPACE % n)
        while True:
            value = self._next()
            if value < limit:
                return value % n


def select_winners(candidate_ids: Sequence[int], k: int, seed_hex: str) -> list[int]:
    pool = sorted(set(int(i) for i in candidate_ids))
    if k <= 0:
        raise DrawError("winners count must be positive")
    if k > len(pool):
        raise DrawError("not enough eligible participants")
    stream = _Stream(seed_hex)
    winners: list[int] = []
    for _ in range(k):
        idx = stream.below(len(pool))
        winners.append(pool[idx])
        pool[idx] = pool[-1]
        pool.pop()
    return winners


def verify_selection(candidate_ids: Sequence[int], k: int, seed_hex: str, expected: Sequence[int]) -> bool:
    try:
        return select_winners(candidate_ids, k, seed_hex) == [int(x) for x in expected]
    except DrawError:
        return False
