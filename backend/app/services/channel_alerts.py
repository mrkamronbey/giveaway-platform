"""Warn the admins when the bot stops being an administrator of a mandatory channel.

Without that right Telegram neither reports who leaves nor answers membership checks, so
referrals are no longer taken away and winners cannot be drawn.

The bot reports changes at once (``my_chat_member``); the worker's check finds missed ones.
"""
from __future__ import annotations

import html
import logging
from collections.abc import Sequence

from sqlalchemy import exists, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.permissions import CHANNELS_WRITE, has_permission
from app.models import AdminUser, Channel, Contest, ContestParticipant, ContestStatus, WinnerDraw
from app.services.notification_service import Sender
from app.services.referral_service import now_utc
from app.services.telegram_api import TelegramAPIError, TelegramClient

log = logging.getLogger(__name__)

LIVE = (ContestStatus.SCHEDULED, ContestStatus.ACTIVE, ContestStatus.PAUSED)


def _matters():
    """Running contests, and finished ones whose winners are not final yet (drawing checks membership)."""
    final = exists().where(WinnerDraw.contest_id == Contest.id, WinnerDraw.status == "CONFIRMED")
    return Contest.deleted_at.is_(None) & or_(
        Contest.status.in_(LIVE), (Contest.status == ContestStatus.FINISHED) & ~final
    )


async def set_admin_status(session: AsyncSession, channel_ids: Sequence[int], is_admin: bool, by: str | None = None) -> str | None:
    """Store the bot's status in one chat (a row per contest) and commit.

    Returns the alert for the admins when it has just changed and matters. The rows are
    locked, so the bot and the worker never report the same change twice.
    """
    rows = (
        await session.scalars(
            select(Channel).where(Channel.id.in_(channel_ids)).order_by(Channel.id)
            .with_for_update(key_share=True).execution_options(populate_existing=True)
        )
    ).all()
    # Unknown → admin is not news; unknown → not admin is.
    changed = [ch for ch in rows if ch.bot_is_admin is not is_admin and not (is_admin and ch.bot_is_admin is None)]
    for ch in rows:
        ch.bot_is_admin, ch.last_verified_at = is_admin, now_utc()
    contests = []
    if changed:
        contests = (
            await session.scalars(
                select(Contest).where(Contest.id.in_({c.contest_id for c in changed if c.is_active and c.deleted_at is None}), _matters())
                .order_by(Contest.id)
            )
        ).all()
    text = _alert(changed[0], contests, is_admin, by) if contests else None
    await session.commit()
    if contests and is_admin:
        await _recheck_everybody(session, [c.id for c in contests])
    return text


async def _recheck_everybody(session: AsyncSession, contest_ids: list[int]) -> None:
    """People may have left while the bot could not see it: the worker's sweep checks them again.

    Rows locked by a registration at this moment are skipped: waiting for them could deadlock.
    """
    cp = ContestParticipant
    free = (
        select(cp.id).where(cp.contest_id.in_(contest_ids), cp.registered_at.is_not(None))
        .with_for_update(of=cp, key_share=True, skip_locked=True)
    )
    try:
        ids = (await session.scalars(free)).all()
        for i in range(0, len(ids), 1000):
            await session.execute(
                update(cp).where(cp.id.in_(ids[i:i + 1000])).values(subscription_checked_at=None).execution_options(synchronize_session=False)
            )
        await session.commit()
    except Exception:  # noqa: BLE001 - the alert itself is more important
        log.exception("could not schedule the re-check")
        await session.rollback()


def _alert(channel: Channel, contests: Sequence[Contest], is_admin: bool, by: str | None) -> str:
    def esc(value: str) -> str:
        return html.escape(value, quote=False)

    name = f"«{esc(channel.title)}»" + (f" (@{esc(channel.username)})" if channel.username else "")
    lines = [f"📢 Kanal: {name}", "🏆 Konkurs: " + ", ".join(f"«{esc(c.title)}»" for c in contests)]
    if by:
        lines.append(f"👤 Kim: {esc(by)}")
    info = "\n".join(lines)
    if is_admin:
        return f"✅ <b>Bot yana kanal admini</b>\n\n{info}\n\nIshtirokchilarning obunasi qayta tekshirilmoqda."
    bot = get_settings().BOT_USERNAME
    return (
        f"🚨 <b>Bot majburiy kanalda admin emas!</b>\n\n{info}\n\n"
        "Endi bu kanaldan chiqqanlar aniqlanmaydi, takliflar ayrilmaydi va g'olibni aniqlab bo'lmaydi.\n\n"
        f"👉 <a href=\"https://t.me/{bot}?startchannel&amp;admin=invite_users\">Botni qayta admin qilish</a>"
    )


async def alert_admins(session: AsyncSession, text: str, send: Sender) -> int:
    """Everybody who may manage channels and has a Telegram ID. Returns how many got it."""
    admins = (await session.scalars(select(AdminUser).where(AdminUser.is_active.is_(True), AdminUser.telegram_id.is_not(None)))).unique().all()
    targets = [a.telegram_id for a in admins if has_permission(a.role.permissions, CHANNELS_WRITE)]
    await session.commit()  # no transaction while waiting on Telegram
    sent = 0
    for chat_id in targets:
        try:
            sent += bool(await send(chat_id, text))
        except Exception:  # noqa: BLE001 - one unreachable admin must not hide it from the others
            log.exception("channel alert to %s failed", chat_id)
    if not sent:
        log.error("nobody received the channel alert: %s", text)
    return sent


async def _is_admin(client: TelegramClient, chat: int | str, bot_id: int) -> bool | None:
    """None: Telegram could not answer, nothing is known."""
    try:
        member = await client.call("getChatMember", chat_id=chat, user_id=bot_id)
    except TelegramAPIError as exc:
        # kicked, chat gone, "member list is inaccessible": the bot has no rights there
        return False if exc.code in (400, 403) else None
    return member.get("status") in ("administrator", "creator")


async def run_channel_check(session_factory: async_sessionmaker[AsyncSession], client: TelegramClient) -> int:
    """Compare the stored rights with Telegram. Returns the number of alerts."""
    async with session_factory() as session:
        rows = (
            await session.scalars(
                select(Channel).join(Contest, Contest.id == Channel.contest_id)
                .where(Channel.deleted_at.is_(None), Channel.is_active.is_(True), _matters())
            )
        ).all()
        chats: dict[int | str, list[int]] = {}
        for ch in rows:
            chats.setdefault(ch.chat_ref, []).append(ch.id)
    if not chats:
        return 0
    try:
        bot_id = int((await client.call("getMe"))["id"])
    except TelegramAPIError as exc:
        log.warning("channel check skipped: %s", exc)
        return 0
    alerts = 0
    for chat, ids in chats.items():
        status = await _is_admin(client, chat, bot_id)
        if status is None:
            continue
        async with session_factory() as session:
            text = await set_admin_status(session, ids, status)
            if text:
                alerts += 1
                await alert_admins(session, text, client.send_message)
    return alerts
