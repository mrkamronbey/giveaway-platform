"""Resolve admin-configurable bot messages: contest override → global override → default."""
from __future__ import annotations

import time
from collections.abc import Mapping

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import BotMessage
from app.services.default_messages import DEFAULT_MESSAGES, default_text
from app.services.templating import render_template

_CACHE_TTL = 30.0
_cache: dict[tuple[int | None, str], tuple[float, dict[str, str]]] = {}


def invalidate_cache() -> None:
    _cache.clear()


async def load_messages(session: AsyncSession, contest_id: int | None, language: str = "uz") -> dict[str, str]:
    key = (contest_id, language)
    cached = _cache.get(key)
    now = time.monotonic()
    if cached and now - cached[0] < _CACHE_TTL:
        return cached[1]

    texts = {k: v["text"] for k, v in DEFAULT_MESSAGES.items()}
    stmt = select(BotMessage).where(
        BotMessage.language == language,
        or_(BotMessage.contest_id.is_(None), BotMessage.contest_id == contest_id)
        if contest_id is not None
        else BotMessage.contest_id.is_(None),
    )
    rows = (await session.scalars(stmt)).all()
    # global overrides first, then contest-specific ones win
    for row in sorted(rows, key=lambda r: r.contest_id is not None):
        texts[row.key] = row.text
    _cache[key] = (now, texts)
    return texts


async def get_text(
    session: AsyncSession,
    contest_id: int | None,
    key: str,
    variables: Mapping[str, object] | None = None,
    language: str = "uz",
) -> str:
    texts = await load_messages(session, contest_id, language)
    template = texts.get(key) or default_text(key)
    return render_template(template, variables or {})
