"""Real-time membership tracking via chat_member / my_chat_member updates.

Requires the bot to be an administrator of each mandatory channel; the
periodic worker sweep covers anything these updates miss.
"""
from __future__ import annotations

import logging

from aiogram import Bot, Router
from aiogram.types import ChatMemberUpdated
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Channel, Contest
from app.services import referral_service as rs
from app.services.referral_service import now_utc
from bot.handlers.flow import deliver, load_user
from bot.services.telegram import is_member_status, make_checker

router = Router(name="channel_events")
log = logging.getLogger(__name__)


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
    checker = make_checker(bot)
    for contest_id in {c.contest_id for c in channels}:
        contest = await session.get(Contest, contest_id)
        participant = await rs.get_participant(session, contest_id, user.id) if contest else None
        if participant is None or participant.registered_at is None:
            continue
        if joined:
            # must still be a member of ALL mandatory channels
            result = await rs.verify_subscription(session, participant, contest, user.telegram_id, checker, reason="chat_member_joined")
            notes = result.notifications
        else:
            notes = await rs.apply_subscription_state(session, participant, contest, False, "chat_member_left")
        await session.commit()
        await deliver(bot, session, notes)
        log.info("membership update user=%s contest=%s joined=%s", user.telegram_id, contest_id, joined)


@router.my_chat_member()
async def on_my_chat_member(event: ChatMemberUpdated, session: AsyncSession) -> None:
    if event.chat.type not in ("channel", "supergroup", "group"):
        return
    is_admin = event.new_chat_member.status in ("administrator", "creator")
    for ch in await _channels_for_chat(session, event.chat.id, event.chat.username):
        ch.bot_is_admin = is_admin
        ch.last_verified_at = now_utc()
    await session.commit()
    log.info("bot admin status in %s (%s): %s", event.chat.id, event.chat.title, is_admin)
