"""Real-time membership tracking via chat_member / my_chat_member updates.

Requires the bot to be an administrator of each mandatory channel; the
periodic worker sweep covers anything these updates miss.
"""
from __future__ import annotations

import asyncio
import logging
from weakref import WeakValueDictionary

from aiogram import Bot, Router
from aiogram.types import ChatMemberUpdated
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Channel, Contest, ContestParticipant
from app.services import channel_alerts
from app.services import referral_service as rs
from bot.handlers.flow import deliver, load_user
from bot.services.telegram import is_member_status, make_checker, make_sender

router = Router(name="channel_events")
log = logging.getLogger(__name__)


# Updates are handled concurrently: one user's leave and return must be applied in turn.
_locks: WeakValueDictionary[int, asyncio.Lock] = WeakValueDictionary()


def _user_lock(telegram_id: int) -> asyncio.Lock:
    lock = _locks.get(telegram_id)
    if lock is None:
        lock = _locks[telegram_id] = asyncio.Lock()
    return lock


async def _channels_for_chat(session: AsyncSession, chat_id: int, username: str | None) -> list[Channel]:
    conds = [Channel.chat_id == chat_id]
    if username:
        conds.append(func.lower(Channel.username) == username.lower())
    rows = (await session.scalars(select(Channel).where(Channel.deleted_at.is_(None), or_(*conds)))).all()
    for ch in rows:
        if ch.chat_id is None:
            ch.chat_id = chat_id  # learn numeric id for faster, rename-proof checks
    return list(rows)


@router.chat_member()
async def on_chat_member(event: ChatMemberUpdated, session: AsyncSession, bot: Bot) -> None:
    member_user = event.new_chat_member.user
    if member_user.is_bot:
        return
    channels = [c for c in await _channels_for_chat(session, event.chat.id, event.chat.username) if c.is_active]
    if not channels:
        await session.commit()
        return
    user = await load_user(session, member_user.id)
    if user is None:
        await session.commit()
        return
    joined = is_member_status(event.new_chat_member)
    by_contest: dict[int, tuple[int, ...]] = {}  # contest → its channels in this chat
    for channel in sorted(channels, key=lambda c: c.contest_id):
        by_contest[channel.contest_id] = (*by_contest.get(channel.contest_id, ()), channel.id)
    user_id, telegram_id = user.id, user.telegram_id
    await session.commit()  # no transaction is kept open while waiting for the lock
    async with _user_lock(telegram_id):
        for contest_id, touched in by_contest.items():
            try:
                await _apply(session, bot, event.chat.id, contest_id, touched, user_id, telegram_id, joined)
            except Exception:  # noqa: BLE001 - the other contests must not lose the update
                log.exception("membership update failed user=%s contest=%s", telegram_id, contest_id)
                await session.rollback()
                await _recheck_soon(session, contest_id, user_id)


async def _apply(
    session: AsyncSession, bot: Bot, chat_id: int, contest_id: int, touched: tuple[int, ...], user_id: int, telegram_id: int, joined: bool
) -> None:
    contest = await session.get(Contest, contest_id)
    participant = await rs.get_participant(session, contest_id, user_id) if contest else None
    if participant is None or participant.registered_at is None:
        return
    checker = make_checker(bot)
    if joined:
        # must still be a member of ALL mandatory channels
        result = await rs.verify_subscription(session, participant, contest, telegram_id, checker, reason="chat_member_joined")
        notes = result.notifications
    elif await checker(chat_id, telegram_id):
        # An outdated update: the user is already back. Should this answer itself be outdated,
        # the sweep settles it within a minute.
        await _recheck_soon(session, contest_id, user_id)
        return
    else:
        # Confirmed, or Telegram did not answer: then the update itself is the proof.
        notes = await rs.apply_subscription_state(session, participant, contest, False, "chat_member_left", touched)
    await session.commit()
    if not joined:
        for note in notes:
            if note.key == "self_unsubscribed":  # name every channel left, not only this one
                others = [c for c in await rs.get_active_channels(session, contest_id) if c.id not in note.channel_ids]
                missing, _ = await rs.check_membership(others, telegram_id, checker)
                note.channel_ids += tuple(c.id for c in missing)
    await deliver(bot, session, notes)
    log.info("membership update user=%s contest=%s joined=%s", telegram_id, contest_id, joined)


async def _recheck_soon(session: AsyncSession, contest_id: int, user_id: int) -> None:
    """Put the participant first in the worker's sweep, which runs every minute."""
    try:
        await session.execute(
            update(ContestParticipant)
            .where(ContestParticipant.contest_id == contest_id, ContestParticipant.user_id == user_id)
            .values(subscription_checked_at=None)
        )
        await session.commit()
    except Exception:  # noqa: BLE001
        log.exception("could not schedule a re-check")
        await session.rollback()


@router.my_chat_member()
async def on_my_chat_member(event: ChatMemberUpdated, session: AsyncSession, bot: Bot) -> None:
    if event.chat.type not in ("channel", "supergroup", "group"):
        return
    is_admin = event.new_chat_member.status in ("administrator", "creator")
    ids = [ch.id for ch in await _channels_for_chat(session, event.chat.id, event.chat.username)]
    await session.flush()  # a numeric id learned above must not be lost to the re-read
    by = event.from_user.full_name + (f" (@{event.from_user.username})" if event.from_user.username else "")
    if text := await channel_alerts.set_admin_status(session, ids, is_admin, by):
        await channel_alerts.alert_admins(session, text, make_sender(bot))
    log.info("bot admin status in %s (%s): %s", event.chat.id, event.chat.title, is_admin)
