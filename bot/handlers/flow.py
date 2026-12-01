"""Shared registration-flow helpers used by several routers."""
from __future__ import annotations

import asyncio
import html
import logging
import re

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError, TelegramServerError
from aiogram.types import InaccessibleMessage, Message, ReplyKeyboardRemove
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import Contest, ContestParticipant, ContestStatus, StepName, User
from app.services import notification_service, rules
from app.services import referral_service as rs
from app.services.settings_service import get_setting
from bot.context import Ctx, make_ctx
from bot.keyboards.builders import channels_keyboard, contact_keyboard, invite_keyboard, main_menu_keyboard
from bot.middlewares.outgoing import current_session
from bot.services.telegram import make_checker, make_sender

log = logging.getLogger(__name__)


async def load_user(session: AsyncSession, telegram_id: int) -> User | None:
    return await session.scalar(select(User).where(User.telegram_id == telegram_id))


async def current_state(session: AsyncSession, telegram_id: int) -> tuple[User | None, Contest | None, ContestParticipant | None]:
    user = await load_user(session, telegram_id)
    if user is None:
        return None, None, None
    contest = await session.get(Contest, user.current_contest_id) if user.current_contest_id else None
    if contest is None or contest.deleted_at is not None:
        contest = await rs.get_current_contest(session)
    participant = await rs.get_participant(session, contest.id, user.id) if contest else None
    return user, contest, participant


def not_accepting_key(contest: Contest) -> str:
    status = ContestStatus(contest.status)
    if status == ContestStatus.SCHEDULED:
        return "contest_not_started" if contest.show_countdown else "no_active_contest"
    if status == ContestStatus.PAUSED:
        return "contest_paused"
    if status in (ContestStatus.FINISHED, ContestStatus.CANCELLED):
        return "contest_finished"
    return "no_active_contest"


CAPTION_LIMIT = 1024  # Telegram: UTF-16 units of the visible text, tags do not count


def fits_caption(text: str) -> bool:
    visible = html.unescape(re.sub(r"<[^<>]*>", "", text))
    return len(visible.encode("utf-16-le")) // 2 <= CAPTION_LIMIT


def banner_photo(contest: Contest) -> str | None:
    """Public address of the contest banner, for Telegram to download."""
    base = get_settings().PUBLIC_BASE_URL.rstrip("/")
    return base + contest.banner_url if contest.banner_url and base else None


async def send_intro(message: Message | InaccessibleMessage, contest: Contest, text: str, kb) -> None:
    """A greeting, with the contest banner when there is one."""
    photo = banner_photo(contest)
    if photo and fits_caption(text):
        try:
            await message.answer_photo(photo, caption=text, reply_markup=kb)
            return
        except TelegramBadRequest as exc:
            log.info("banner send failed, falling back to text: %s", exc)
    await message.answer(text, reply_markup=kb)


async def send_welcome(message: Message | InaccessibleMessage, ctx: Ctx, contest: Contest, channels) -> None:
    await send_intro(message, contest, ctx.t("welcome"), channels_keyboard(ctx, channels, contest.id))


async def greet(message: Message, bot: Bot, session: AsyncSession, contest: Contest, participant: ContestParticipant, user: User) -> None:
    """/start of somebody not registered yet: channels to join, or straight to the name."""
    result = await verify(bot, session, participant, contest, user.telegram_id)
    ctx = await make_ctx(session, contest, participant, user)
    if not result.subscribed:
        await send_welcome(message, ctx, contest, await rs.get_active_channels(session, contest.id))
    elif StepName(participant.step) == StepName.FULL_NAME:
        await send_intro(message, contest, ctx.t("welcome_subscribed"), ReplyKeyboardRemove())
    else:
        await route_step(message, session, contest, participant, user)


async def route_step(message: Message | InaccessibleMessage, session: AsyncSession, contest: Contest, participant: ContestParticipant, user: User) -> None:
    """Send whatever the participant has to do next."""
    ctx = await make_ctx(session, contest, participant, user)
    step = StepName(participant.step)
    if step == StepName.DONE and not participant.is_subscribed:
        channels = await rs.get_active_channels(session, contest.id)
        if channels:  # registered user left a channel → ask to re-subscribe
            await send_welcome(message, ctx, contest, channels)
            return
    if step == StepName.SUBSCRIBE:
        channels = await rs.get_active_channels(session, contest.id)
        if not channels:
            await rs.apply_subscription_state(session, participant, contest, True, "no_channels_configured")
            await session.commit()
            await message.answer(ctx.t("ask_full_name"), reply_markup=ReplyKeyboardRemove())
            return
        await send_welcome(message, ctx, contest, channels)
    elif step == StepName.FULL_NAME:
        await message.answer(ctx.t("ask_full_name"), reply_markup=ReplyKeyboardRemove())
    elif step == StepName.PHONE:
        await message.answer(ctx.t("ask_phone"), reply_markup=contact_keyboard(ctx))
    else:
        await message.answer(ctx.t("already_registered"), reply_markup=main_menu_keyboard(ctx))


async def deliver(bot: Bot, session: AsyncSession, notes) -> None:
    if notes:
        await notification_service.deliver(session, notes, make_sender(bot))


async def verify(bot: Bot, session: AsyncSession, participant: ContestParticipant, contest: Contest, telegram_id: int):
    result = await rs.verify_subscription(session, participant, contest, telegram_id, make_checker(bot))
    await session.commit()
    # The person is here and every caller shows the missing channels: no second message about them.
    await deliver(bot, session, [n for n in result.notifications if n.key != "self_unsubscribed"])
    return result


async def send_conditions(bot: Bot, chat_id: int, text: str, markup, photo: str | None) -> None:
    """The contest conditions, under the banner. Without a banner they still must arrive."""
    if photo:
        try:
            if fits_caption(text):
                await bot.send_photo(chat_id, photo, caption=text, reply_markup=markup)
                return
            await bot.send_photo(chat_id, photo)  # too long for a caption: the text follows
        except (TelegramBadRequest, TelegramNetworkError, TelegramServerError) as exc:
            log.warning("banner not sent to %s, text only: %s", chat_id, exc)
    await bot.send_message(chat_id, text, reply_markup=markup, disable_web_page_preview=True)


async def _followup(bot: Bot, chat_id: int, text: str, markup, delay: float, photo: str | None) -> None:
    current_session.set(None)  # this task outlives the handler's session
    await asyncio.sleep(delay)
    try:
        await send_conditions(bot, chat_id, text, markup, photo)
    except Exception:  # noqa: BLE001
        log.exception("follow-up message failed")


_background: set[asyncio.Task] = set()


async def finish_registration(message: Message, bot: Bot, session: AsyncSession, contest: Contest, participant: ContestParticipant, user: User, notes) -> None:
    ctx = await make_ctx(session, contest, participant, user)
    await message.answer(ctx.t("registration_complete"), reply_markup=main_menu_keyboard(ctx))
    await deliver(bot, session, notes)
    delay = float(await get_setting(session, "registration_followup_delay", get_settings().REGISTRATION_FOLLOWUP_DELAY))
    text, markup = ctx.t("referral_invite"), invite_keyboard(ctx)
    task = asyncio.create_task(_followup(bot, message.chat.id, text, markup, delay, banner_photo(contest)))
    _background.add(task)
    task.add_done_callback(_background.discard)


async def results_text(session: AsyncSession, contest: Contest, participant: ContestParticipant, user: User) -> tuple[str, Ctx]:
    ctx = await make_ctx(session, contest, participant, user)
    return ctx.t("my_results"), ctx


def accepts(contest: Contest) -> bool:
    return rules.accepts_registrations(contest.status, contest.allow_pre_registration)
