"""Admins connect mandatory channels right in the chat: picker, link or forwarded post."""
from __future__ import annotations

import html

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import BaseFilter, CommandObject, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    ChatAdministratorRights,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    KeyboardButtonRequestChat,
    Message,
    MessageOriginChannel,
    MessageOriginChat,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    TelegramObject,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.permissions import CHANNELS_WRITE, has_permission
from app.models import AdminUser, Channel, Contest
from app.services import channel_service as cs
from app.services.audit import log_action
from app.services.referral_service import now_utc
from app.services.telegram_api import TelegramClient
from bot.middlewares.outgoing import release_connection

router = Router(name="channel_setup")
router.message.filter(F.chat.type == "private")

CANCEL = "✅ Tugatish"
_LINKISH = r"(?i)^\s*(@[a-z]\w{3,31}|(https?://)?(www\.)?(t|telegram)\.me/\S+|-100\d{5,15})\s*$"

_client: TelegramClient | None = None


def get_client() -> TelegramClient:
    global _client
    if _client is None:
        _client = TelegramClient(rate=25)
    return _client


class AddChannel(StatesGroup):
    waiting = State()


class ChannelAdmin(BaseFilter):
    """Passes ``admin`` to the handler when the sender may manage channels."""

    async def __call__(self, event: TelegramObject, session: AsyncSession) -> bool | dict:
        user = getattr(event, "from_user", None)
        if user is None:
            return False
        admin = await session.scalar(select(AdminUser).where(AdminUser.telegram_id == user.id, AdminUser.is_active.is_(True)))
        if admin is None or not has_permission(admin.role.permissions, CHANNELS_WRITE):
            return False
        return {"admin": admin}


def _button(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text[:60], callback_data=data)


async def _channels_view(session: AsyncSession, contest: Contest) -> tuple[str, InlineKeyboardMarkup]:
    channels = await cs.list_channels(session, contest.id)
    lines = [f"📢 <b>Majburiy kanallar</b>\n{html.escape(contest.title)}\n"]
    for i, ch in enumerate(channels, start=1):
        mark = "⏸" if not ch.is_active else ("⚠️" if ch.bot_is_admin is False else "✅")
        lines.append(f'{i}. {mark} <a href="{html.escape(ch.invite_url)}">{html.escape(ch.title)}</a>')
    if not channels:
        lines.append("Hali kanal qo'shilmagan. Kanal bo'lmasa, obuna so'ralmaydi.")
    rows = [[_button("➕ Kanal qo'shish", f"cha:{contest.id}")]]
    rows += [[_button(f"🗑 {ch.title}", f"chd:{ch.id}")] for ch in channels]
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


async def show_channels(message: Message, session: AsyncSession, contest_id: int | None = None) -> None:
    contests = await cs.open_contests(session)
    chosen = next((c for c in contests if c.id == contest_id), None) or (contests[0] if len(contests) == 1 else None)
    if chosen is not None:
        text, markup = await _channels_view(session, chosen)
        await message.answer(text, reply_markup=markup, disable_web_page_preview=True)
    elif contests:
        rows = [[_button(c.title, f"chl:{c.id}")] for c in contests[:30]]
        await message.answer("Qaysi konkurs uchun?", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    else:
        await message.answer("Hozircha ochiq konkurs yo'q. Avval admin panelda konkurs yarating.")


def _picker(contest_id: int) -> ReplyKeyboardMarkup:
    # Every right the API requires to be stated (the list grows with Bot API versions).
    no = {name: False for name, field in ChatAdministratorRights.model_fields.items() if field.is_required()}

    def request(text: str, request_id: int, channel: bool) -> KeyboardButton:
        # Telegram itself offers to add the bot with these rights when it is not an admin yet.
        bot_rights = ChatAdministratorRights(**{**no, "can_invite_users": True})
        user_rights = ChatAdministratorRights(**{**no, "can_invite_users": True, "can_promote_members": True})
        return KeyboardButton(text=text, request_chat=KeyboardButtonRequestChat(
            request_id=request_id, chat_is_channel=channel, user_administrator_rights=user_rights, bot_administrator_rights=bot_rights,
        ))

    # The contest travels in request_id, so the buttons keep working after a bot restart.
    return ReplyKeyboardMarkup(
        keyboard=[
            [request("📢 Kanalni tanlash", contest_id, True)],
            [request("👥 Guruhni tanlash", -contest_id, False)],
            [KeyboardButton(text=CANCEL)],
        ],
        resize_keyboard=True, is_persistent=True,
    )


async def _connect(message: Message, session: AsyncSession, admin: AdminUser, contest_id: int, ref: int | str) -> None:
    await release_connection()
    try:
        info = await cs.fetch_info(get_client(), ref)
        channel, created = await cs.connect(session, contest_id, info, admin.id)
    except cs.ChannelError as exc:
        rows = []
        if exc.needs_admin:
            bot_name = get_settings().BOT_USERNAME
            rows.append([InlineKeyboardButton(text="➕ Botni admin qilish", url=f"https://t.me/{bot_name}?startchannel&admin=invite_users")])
            rows.append([_button("🔄 Qayta tekshirish", f"chr:{contest_id}:{ref}")])
        await message.answer(f"⚠️ {html.escape(str(exc))}", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows) if rows else None)
        return
    title = html.escape(channel.title)
    await message.answer(f"✅ <b>{title}</b> qo'shildi." if created else f"✅ <b>{title}</b> allaqachon qo'shilgan, ma'lumotlari yangilandi.")
    await show_channels(message, session, contest_id)


async def _target_contest(message: Message, session: AsyncSession, state: FSMContext) -> int | None:
    """The contest being edited, else the only open one, else ask."""
    if contest_id := (await state.get_data()).get("contest_id"):
        return contest_id
    contests = await cs.open_contests(session)
    if len(contests) == 1:
        return contests[0].id
    await show_channels(message, session)
    return None


# ------------------------------------------------------------------- entry


@router.message(CommandStart(deep_link=True, magic=F.args.regexp(r"^channels(_\d{1,9})?$")), ChannelAdmin())
async def from_web_app(message: Message, command: CommandObject, session: AsyncSession, state: FSMContext) -> None:
    await state.clear()
    _, _, raw = (command.args or "").partition("_")
    await show_channels(message, session, int(raw) if raw else None)


@router.callback_query(F.data == "chs", F.message, ChannelAdmin())
async def cb_show(callback: CallbackQuery, session: AsyncSession, state: FSMContext) -> None:
    await callback.answer()
    await state.clear()
    await show_channels(callback.message, session)


@router.callback_query(F.data.regexp(r"^ch[la]:\d{1,9}$"), F.message, ChannelAdmin())
async def cb_open(callback: CallbackQuery, session: AsyncSession, state: FSMContext) -> None:
    await callback.answer()
    action, raw = callback.data.split(":")
    contest_id = int(raw)
    if action == "chl" or contest_id not in {c.id for c in await cs.open_contests(session)}:
        await show_channels(callback.message, session, contest_id)
        return
    await state.set_state(AddChannel.waiting)
    await state.set_data({"contest_id": contest_id})
    await callback.message.answer(
        "➕ <b>Kanal qo'shish</b> — eng qulay usulni tanlang:\n\n"
        "1️⃣ Pastdagi <b>«Kanalni tanlash»</b> tugmasi. Bot admin bo'lmasa, Telegram o'zi qo'shishni taklif qiladi.\n"
        "2️⃣ Kanal <b>username</b> yoki havolasini yuboring: <code>@kanal_nomi</code>\n"
        "3️⃣ Kanaldan bitta <b>postni forward</b> qiling.\n\n"
        "Nomi, ID va havolasini bot o'zi aniqlaydi.",
        reply_markup=_picker(contest_id),
    )


# -------------------------------------------------------------------- add


@router.message(F.chat_shared, ChannelAdmin())
async def on_shared(message: Message, session: AsyncSession, admin: AdminUser) -> None:
    await _connect(message, session, admin, abs(message.chat_shared.request_id), message.chat_shared.chat_id)


@router.message(F.forward_origin.as_("origin"), ChannelAdmin())
async def on_forward(message: Message, session: AsyncSession, state: FSMContext, admin: AdminUser, origin) -> None:
    if isinstance(origin, MessageOriginChannel):
        chat = origin.chat
    elif isinstance(origin, MessageOriginChat):
        chat = origin.sender_chat
    else:
        await message.answer("Bu post kanaldan emas. Kanalning o'zidan bitta postni forward qiling.")
        return
    contest_id = await _target_contest(message, session, state)
    if contest_id:
        await _connect(message, session, admin, contest_id, chat.id)


@router.message(F.text == CANCEL, ChannelAdmin())
async def on_done(message: Message, session: AsyncSession, state: FSMContext) -> None:
    contest_id = (await state.get_data()).get("contest_id")
    await state.clear()
    await message.answer("Tayyor.", reply_markup=ReplyKeyboardRemove())
    await show_channels(message, session, contest_id)


@router.message(F.text.regexp(_LINKISH), ChannelAdmin())
async def on_link(message: Message, session: AsyncSession, state: FSMContext, admin: AdminUser) -> None:
    contest_id = await _target_contest(message, session, state)
    if not contest_id:
        return
    try:
        ref = cs.parse_ref(message.text)
    except cs.ChannelError as exc:
        await message.answer(f"⚠️ {html.escape(str(exc))}")
        return
    await _connect(message, session, admin, contest_id, ref)


@router.message(StateFilter(AddChannel.waiting), ~F.text.startswith("/"), ChannelAdmin())
async def on_other(message: Message) -> None:
    await message.answer("Kanalni pastdagi tugma bilan tanlang, @username yuboring yoki kanaldan post forward qiling.")


@router.callback_query(F.data.regexp(r"^chr:\d{1,9}:(@\w{4,32}|-\d{5,20})$"), F.message, ChannelAdmin())
async def cb_retry(callback: CallbackQuery, session: AsyncSession, admin: AdminUser) -> None:
    await callback.answer()
    _, contest_id, ref = callback.data.split(":")
    await _connect(callback.message, session, admin, int(contest_id), ref if ref.startswith("@") else int(ref))


# ------------------------------------------------------------------ remove


@router.callback_query(F.data.regexp(r"^ch[dy]:\d{1,18}$"), F.message, ChannelAdmin())
async def cb_remove(callback: CallbackQuery, session: AsyncSession, admin: AdminUser) -> None:
    action, raw = callback.data.split(":")
    channel = await session.get(Channel, int(raw))
    if channel is None or channel.deleted_at is not None:
        await callback.answer("Kanal allaqachon olib tashlangan")
        return
    await callback.answer()
    if action == "chd":
        rows = [[_button("🗑 Ha, olib tashlash", f"chy:{channel.id}"), _button("Yo'q", f"chl:{channel.contest_id}")]]
        await callback.message.answer(
            f"<b>{html.escape(channel.title)}</b> majburiy kanallardan olib tashlansinmi?",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        )
        return
    channel.deleted_at = now_utc()
    channel.is_active = False
    await log_action(session, "channel.removed", admin_id=admin.id, entity_type="channel", entity_id=channel.id, details={"title": channel.title})
    await session.commit()
    if isinstance(callback.message, Message):
        try:
            await callback.message.edit_text(f"🗑 {html.escape(channel.title)} olib tashlandi.")
        except TelegramBadRequest:
            pass
    await show_channels(callback.message, session, channel.contest_id)
