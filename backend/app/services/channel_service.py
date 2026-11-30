"""Connect a mandatory channel from a single reference.

Title, numeric id and join link all come from Telegram; the admin only points
at the channel (picker, @username / link, or a forwarded post).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Channel, Contest, ContestStatus
from app.services.audit import log_action
from app.services.referral_service import now_utc
from app.services.telegram_api import TelegramAPIError, TelegramClient

_LINK_RE = re.compile(r"^(?:https?://)?(?:www\.)?(?:t|telegram)\.me/(.+)$", re.IGNORECASE)
_USERNAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{3,31}$")
_CLOSED = (ContestStatus.FINISHED, ContestStatus.CANCELLED)


class ChannelError(ValueError):
    """User-facing problem. ``needs_admin``: fixed by making the bot an administrator."""

    def __init__(self, message: str, *, needs_admin: bool = False):
        super().__init__(message)
        self.needs_admin = needs_admin


@dataclass(frozen=True)
class ChannelInfo:
    chat_id: int
    title: str
    username: str | None
    invite_url: str


def parse_ref(raw: str) -> int | str:
    """``@name``, ``t.me/name[/123]``, ``t.me/c/123/45`` or ``-100…`` → getChat argument."""
    value = raw.strip()
    if re.fullmatch(r"-100\d{5,15}", value):
        return int(value)
    if match := _LINK_RE.match(value):
        path = match.group(1).split("?")[0].split("#")[0].strip("/")
        if path.startswith("+") or path.lower().startswith("joinchat/"):
            raise ChannelError("Yopiq kanal havolasidan kanalni aniqlab bo'lmaydi. Botda kanalni tanlang yoki undan bitta post forward qiling.")
        parts = path.split("/")
        if parts[0] == "c" and len(parts) > 1 and re.fullmatch(r"\d{5,13}", parts[1]):
            return int(f"-100{parts[1]}")
        value = parts[1] if parts[0] == "s" and len(parts) > 1 else parts[0]
    value = value.removeprefix("@")
    if not _USERNAME_RE.match(value):
        raise ChannelError("Kanal username yoki havolasi noto'g'ri. Masalan: @kanal_nomi yoki https://t.me/kanal_nomi")
    return "@" + value


async def fetch_info(client: TelegramClient, ref: int | str) -> ChannelInfo:
    try:
        chat = await client.call("getChat", chat_id=ref)
    except TelegramAPIError as exc:
        if exc.code not in (400, 403):
            raise ChannelError("Telegram javob bermadi. Birozdan so'ng qayta urinib ko'ring.") from exc
        raise ChannelError("Kanal topilmadi yoki bot unga qo'shilmagan. Botni kanalga administrator qiling.", needs_admin=True) from exc
    if chat.get("type") not in ("channel", "supergroup"):
        raise ChannelError("Bu kanal yoki superguruh emas.")
    title = (chat.get("title") or "Kanal")[:255]
    try:
        me = await client.call("getMe")
        member = await client.call("getChatMember", chat_id=chat["id"], user_id=me["id"])
        is_admin = member.get("status") in ("administrator", "creator")
    except TelegramAPIError as exc:
        if exc.code not in (400, 403):
            raise ChannelError("Telegram javob bermadi. Birozdan so'ng qayta urinib ko'ring.") from exc
        is_admin = False
    if not is_admin:
        raise ChannelError(f"Bot «{title}» da administrator emas. Uni administrator qilib qo'shing.", needs_admin=True)
    username = chat.get("username")
    link = f"https://t.me/{username}" if username else chat.get("invite_link")
    if not link:
        try:
            link = (await client.call("createChatInviteLink", chat_id=chat["id"], name="Konkurs"))["invite_link"]
        except TelegramAPIError as exc:
            if exc.code not in (400, 403):
                raise ChannelError("Telegram javob bermadi. Birozdan so'ng qayta urinib ko'ring.") from exc
            raise ChannelError(
                f"«{title}» yopiq kanal. Botga «Havola orqali taklif qilish» huquqini bering.", needs_admin=True
            ) from exc
    return ChannelInfo(int(chat["id"]), title, username, link)


async def open_contests(session: AsyncSession) -> list[Contest]:
    stmt = select(Contest).where(Contest.deleted_at.is_(None), Contest.status.not_in(_CLOSED)).order_by(Contest.id.desc())
    return list((await session.scalars(stmt)).all())


async def list_channels(session: AsyncSession, contest_id: int) -> list[Channel]:
    stmt = select(Channel).where(Channel.contest_id == contest_id, Channel.deleted_at.is_(None)).order_by(Channel.sort_order, Channel.id)
    return list((await session.scalars(stmt)).all())


async def connect(
    session: AsyncSession, contest_id: int, info: ChannelInfo, admin_id: int, ip: str | None = None
) -> tuple[Channel, bool]:
    """Add the channel, or refresh it when it is already connected. Returns (channel, created)."""
    # Row lock: a double tap must not add the channel twice.
    contest = await session.scalar(
        select(Contest).where(Contest.id == contest_id, Contest.deleted_at.is_(None)).with_for_update(key_share=True)
    )
    if contest is None:
        raise ChannelError("Konkurs topilmadi.")
    if contest.status in _CLOSED:
        raise ChannelError("Yakunlangan konkursga kanal qo'shib bo'lmaydi.")
    same = Channel.chat_id == info.chat_id
    if info.username:
        same = or_(same, Channel.chat_id.is_(None) & (func.lower(Channel.username) == info.username.lower()))
    channel = await session.scalar(
        select(Channel).where(Channel.contest_id == contest_id, Channel.deleted_at.is_(None), same).limit(1)
    )
    created = channel is None
    if channel is None:
        last = await session.scalar(
            select(func.max(Channel.sort_order)).where(Channel.contest_id == contest_id, Channel.deleted_at.is_(None))
        )
        channel = Channel(contest_id=contest_id, sort_order=int(last or 0) + 1)
        session.add(channel)
    channel.title, channel.username, channel.invite_url = info.title, info.username, info.invite_url
    channel.chat_id, channel.is_active = info.chat_id, True
    channel.bot_is_admin, channel.last_verified_at = True, now_utc()
    await session.flush()
    await log_action(
        session, "channel.added" if created else "channel.updated", admin_id=admin_id, entity_type="channel", entity_id=channel.id,
        details={"contest_id": contest_id, "title": channel.title, "chat": str(channel.chat_ref)}, ip_address=ip,
    )
    await session.commit()
    return channel, created
