"""Render and deliver referral notifications (used by the bot and the worker)."""
from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Contest, ContestParticipant, User
from app.services import message_service
from app.services.referral_service import Notification, build_variables

log = logging.getLogger(__name__)

Sender = Callable[[int, str], Awaitable[bool]]


async def render(session: AsyncSession, note: Notification) -> str | None:
    contest = await session.get(Contest, note.contest_id)
    participant = await session.get(ContestParticipant, note.participant_id)
    if contest is None or participant is None:
        return None
    user = await session.get(User, participant.user_id)
    texts = await message_service.load_messages(session, contest.id, contest.language)
    variables = await build_variables(
        session, contest, participant, user, (texts.get("eligible_yes", "✅"), texts.get("eligible_no", "⏳"))
    )
    variables.update(note.extra)
    key = note.key
    if key == "referral_added" and not variables["remaining_referrals"]:
        key = "referral_added_done"  # nothing left to ask for
    return await message_service.get_text(session, contest.id, key, variables, contest.language)


async def deliver(session: AsyncSession, notes: list[Notification], send: Sender) -> int:
    sent = 0
    for note in notes:
        try:
            text = await render(session, note)
            if text and await send(note.telegram_id, text):
                sent += 1
        except Exception:  # noqa: BLE001 - notifications must never break the caller
            log.exception("failed to deliver notification %s", note)
    return sent
