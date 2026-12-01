from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response, status
from sqlalchemy import func, select

from app.api.deps import DbSession, client_ip, get_contest_or_404, require
from app.core import permissions as P
from app.core.config import get_settings
from app.models import AdminUser, Channel
from app.schemas import ChannelConnect, ChannelCreate, ChannelOut, ChannelUpdate, ReorderIn
from app.services import channel_service
from app.services.audit import log_action
from app.services.referral_service import get_active_channels, now_utc
from app.services.telegram_api import TelegramAPIError

router = APIRouter(prefix="/api", tags=["channels"])


async def _get_channel(session, channel_id: int) -> Channel:
    channel = await session.get(Channel, channel_id)
    if channel is None or channel.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kanal topilmadi")
    return channel


@router.get("/contests/{contest_id}/channels", response_model=list[ChannelOut])
async def list_channels(contest_id: int, session: DbSession, _: AdminUser = require(P.CONTESTS_READ)) -> list[Channel]:
    await get_contest_or_404(session, contest_id)
    rows = await session.scalars(
        select(Channel).where(Channel.contest_id == contest_id, Channel.deleted_at.is_(None)).order_by(Channel.sort_order, Channel.id)
    )
    return list(rows.all())


@router.get("/contests/{contest_id}/channels/active", response_model=list[ChannelOut])
async def active_channels(contest_id: int, session: DbSession, _: AdminUser = require(P.CONTESTS_READ)) -> list[Channel]:
    await get_contest_or_404(session, contest_id)
    return await get_active_channels(session, contest_id)


@router.post("/contests/{contest_id}/channels", response_model=ChannelOut, status_code=status.HTTP_201_CREATED)
async def create_channel(
    contest_id: int, data: ChannelCreate, request: Request, session: DbSession, admin: AdminUser = require(P.CHANNELS_WRITE)
) -> Channel:
    await get_contest_or_404(session, contest_id)
    max_order = await session.scalar(select(func.max(Channel.sort_order)).where(Channel.contest_id == contest_id, Channel.deleted_at.is_(None)))
    channel = Channel(
        contest_id=contest_id, title=data.title, chat_id=data.chat_id, username=data.username,
        invite_url=data.invite_url, is_active=True if data.is_active is None else data.is_active,
        sort_order=data.sort_order if data.sort_order is not None else int(max_order or 0) + 1,
    )
    session.add(channel)
    await session.flush()
    await log_action(session, "channel.added", admin_id=admin.id, entity_type="channel", entity_id=channel.id,
                     details={"contest_id": contest_id, "title": channel.title, "chat": str(channel.chat_ref)}, ip_address=client_ip(request))
    await session.commit()
    return channel


@router.post("/contests/{contest_id}/channels/connect", response_model=ChannelOut)
async def connect_channel(
    contest_id: int, data: ChannelConnect, request: Request, session: DbSession, admin: AdminUser = require(P.CHANNELS_WRITE)
) -> Channel:
    """Add a channel from its @username or link; everything else is read from Telegram."""
    await get_contest_or_404(session, contest_id)
    admin_id = admin.id
    await session.close()  # no pooled connection while waiting on Telegram
    try:
        info = await channel_service.fetch_info(request.app.state.telegram, channel_service.parse_ref(data.ref))
        channel, _ = await channel_service.connect(session, contest_id, info, admin_id, client_ip(request))
    except channel_service.ChannelError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    return channel


@router.get("/contests/{contest_id}/channels/bot-link", response_model=dict)
async def channel_bot_link(contest_id: int, session: DbSession, _: AdminUser = require(P.CHANNELS_WRITE)) -> dict:
    await get_contest_or_404(session, contest_id)
    return {"url": f"https://t.me/{get_settings().BOT_USERNAME}?start=channels_{contest_id}"}


@router.patch("/channels/{channel_id}", response_model=ChannelOut)
async def update_channel(
    channel_id: int, data: ChannelUpdate, request: Request, session: DbSession, admin: AdminUser = require(P.CHANNELS_WRITE)
) -> Channel:
    channel = await _get_channel(session, channel_id)
    changes = data.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(channel, key, value)
    if channel.chat_id is None and not channel.username:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Kanal chat ID yoki username kiritilishi shart")
    await log_action(session, "channel.updated", admin_id=admin.id, entity_type="channel", entity_id=channel.id, details=changes, ip_address=client_ip(request))
    await session.commit()
    return channel


@router.delete("/channels/{channel_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None, response_class=Response)
async def delete_channel(channel_id: int, request: Request, session: DbSession, admin: AdminUser = require(P.CHANNELS_WRITE)) -> None:
    channel = await _get_channel(session, channel_id)
    channel.deleted_at = now_utc()
    channel.is_active = False
    await log_action(session, "channel.removed", admin_id=admin.id, entity_type="channel", entity_id=channel.id,
                     details={"title": channel.title}, ip_address=client_ip(request))
    await session.commit()


@router.post("/contests/{contest_id}/channels/reorder", response_model=list[ChannelOut])
async def reorder_channels(
    contest_id: int, data: ReorderIn, request: Request, session: DbSession, admin: AdminUser = require(P.CHANNELS_WRITE)
) -> list[Channel]:
    rows = (await session.scalars(select(Channel).where(Channel.contest_id == contest_id, Channel.deleted_at.is_(None)))).all()
    by_id = {c.id: c for c in rows}
    if set(data.ids) != set(by_id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Kanallar ro'yxati mos kelmadi")
    for order, cid in enumerate(data.ids, start=1):
        by_id[cid].sort_order = order
    await log_action(session, "channel.reordered", admin_id=admin.id, entity_type="contest", entity_id=contest_id, details={"ids": data.ids}, ip_address=client_ip(request))
    await session.commit()
    return sorted(rows, key=lambda c: c.sort_order)


@router.post("/channels/{channel_id}/verify", response_model=dict)
async def verify_channel(channel_id: int, request: Request, session: DbSession, _: AdminUser = require(P.CHANNELS_WRITE)) -> dict:
    """Check the bot is an administrator in the channel (required for getChatMember)."""
    channel = await _get_channel(session, channel_id)
    client = request.app.state.telegram
    try:
        info = await client.bot_status_in(channel.chat_ref)
    except TelegramAPIError as exc:
        if exc.code in (400, 403):  # otherwise Telegram did not answer and nothing is known
            channel.bot_is_admin = False
            channel.last_verified_at = now_utc()
            await session.commit()
        return {"ok": False, "error": exc.description}
    channel.bot_is_admin = info["is_admin"]
    channel.last_verified_at = now_utc()
    if info.get("chat_id") and channel.chat_id is None:
        channel.chat_id = int(info["chat_id"])
    await session.commit()
    return {"ok": info["is_admin"], **info}
