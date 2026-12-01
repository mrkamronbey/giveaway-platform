"""Render and deliver referral notifications (used by the bot and the worker)."""
from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Mapping, Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Channel, Contest, ContestParticipant, User
from app.services import message_service
from app.services.referral_service import Notification, build_variables, get_active_channels
from app.services.templating import render_template

log = logging.getLogger(__name__)

Sender = Callable[..., Awaitable[bool]]  # (chat_id, text, reply_markup=... when there are buttons)


def channels_markup(texts: Mapping[str, str], variables: Mapping[str, object], channels: Sequence[Channel], contest_id: int) -> dict:
    """A button per channel to join, then "check": the same keyboard in the bot and the worker."""

    def label(key: str) -> str:
        return render_template(texts.get(key, key), variables, escape=False)

    rows = [[{"text": label("button_subscribe_channel").replace("{channel_title}", ch.title), "url": ch.invite_url}] for ch in channels]
    rows.append([{"text": label("button_check_subscription"), "callback_data": f"chk:{contest_id}"}])
    return {"inline_keyboard": rows}


def channel_list(channels: Sequence[Channel]) -> str:
    return "\n".join(f"• {ch.title}" for ch in channels)


async def render(session: AsyncSession, note: Notification) -> tuple[str, dict | None] | None:
    """The text and the buttons below it."""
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
    markup = None
    if key == "self_unsubscribed":
        active = await get_active_channels(session, contest.id)
        # A channel removed meanwhile is not asked for.
        channels = [ch for ch in active if ch.id in note.channel_ids] or active
        variables["missing_channels"] = channel_list(channels)
        if channels:
            markup = channels_markup(texts, variables, channels, contest.id)
    return await message_service.get_text(session, contest.id, key, variables, contest.language), markup


async def deliver(session: AsyncSession, notes: list[Notification], send: Sender) -> int:
    sent = 0
    for note in notes:
        try:
            rendered = await render(session, note)
            if rendered is None:
                continue
            text, markup = rendered
            if text and await send(note.telegram_id, text, **({"reply_markup": markup} if markup else {})):
                sent += 1
        except Exception:  # noqa: BLE001 - notifications must never break the caller
            log.exception("failed to deliver notification %s", note)
    return sent
