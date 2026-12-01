from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, ReplyKeyboardRemove
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Contest, ContestStatus, StepName
from app.services import referral_service as rs
from app.services.notification_service import channel_list
from app.services.settings_service import get_setting
from bot.context import make_ctx
from bot.handlers.flow import accepts, greet, load_user, not_accepting_key, route_step, verify
from bot.keyboards.builders import channels_keyboard, main_menu_keyboard

router = Router(name="start")
router.message.filter(F.chat.type == "private")


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, session: AsyncSession, state: FSMContext, bot: Bot) -> None:
    await state.clear()  # an admin may come here while adding channels
    tg = message.from_user
    if tg is None or tg.is_bot:
        return
    user = await rs.upsert_user(
        session, telegram_id=tg.id, username=tg.username, first_name=tg.first_name,
        last_name=tg.last_name, language_code=tg.language_code,
    )
    if user.is_blocked:
        await session.commit()
        ctx = await make_ctx(session, None, user=user)
        await message.answer(ctx.t("blocked"))
        return

    contest, inviter = await rs.resolve_start(session, (command.args or "").strip() or None)
    if contest is None:
        await session.commit()
        await message.answer((await make_ctx(session, None, user=user)).t("no_active_contest"))
        return

    participant = await rs.get_participant(session, contest.id, user.id)
    registered = participant is not None and participant.registered_at is not None
    if not registered and not accepts(contest):
        user.current_contest_id = contest.id
        await session.commit()
        ctx = await make_ctx(session, contest, participant, user)
        await message.answer(ctx.t(not_accepting_key(contest)))
        return
    if not registered and await get_setting(session, "maintenance_mode", False):
        await session.commit()
        await message.answer("🛠 Texnik ishlar olib borilmoqda. Birozdan so'ng urinib ko'ring.")
        return

    if registered:
        user.current_contest_id = contest.id
    else:
        participant = (await rs.join_contest(session, user, contest, inviter)).participant
    await session.commit()

    if participant.is_blocked:
        await message.answer((await make_ctx(session, contest, participant, user)).t("blocked"))
        return
    if registered:
        await route_step(message, session, contest, participant, user)
    else:
        await greet(message, bot, session, contest, participant, user)


@router.callback_query(F.data.startswith("chk:"))
async def check_subscription(callback: CallbackQuery, session: AsyncSession, bot: Bot) -> None:
    try:
        contest_id = int(callback.data.split(":", 1)[1])
    except ValueError:
        await callback.answer()
        return
    message = callback.message
    user = await load_user(session, callback.from_user.id)
    contest = await session.get(Contest, contest_id)
    participant = await rs.get_participant(session, contest_id, user.id) if user and contest else None
    if participant is None or contest is None or user is None or message is None:
        await callback.answer("/start", show_alert=True)
        return
    ctx = await make_ctx(session, contest, participant, user)
    if participant.registered_at is None and not accepts(contest):
        await callback.answer()
        await message.answer(ctx.t(not_accepting_key(contest)))
        return

    result = await verify(bot, session, participant, contest, user.telegram_id)
    if not result.subscribed:
        missing = result.missing + result.unverifiable
        text = ctx.t("not_subscribed", missing_channels=channel_list(missing))
        await callback.answer("❗", show_alert=False)
        kb = channels_keyboard(ctx, missing, contest.id)
        # Messages older than 48h arrive as InaccessibleMessage (no edit_* methods).
        if isinstance(message, Message):
            try:
                await message.edit_text(text, reply_markup=kb)
                return
            except TelegramBadRequest:
                pass  # photo messages / "message is not modified"
        await message.answer(text, reply_markup=kb)
        return

    await callback.answer("✅")
    if isinstance(message, Message):
        try:
            await message.edit_reply_markup(reply_markup=None)
        except TelegramBadRequest:
            pass
    if StepName(participant.step) == StepName.FULL_NAME:  # this text already asks for the name
        await message.answer(ctx.t("subscription_ok"), reply_markup=ReplyKeyboardRemove())
        return
    over = ContestStatus(contest.status) in (ContestStatus.FINISHED, ContestStatus.CANCELLED)
    if participant.registered_at is not None and participant.is_subscribed and not (participant.is_blocked or user.is_blocked or over):
        await message.answer(ctx.t("subscription_restored"), reply_markup=main_menu_keyboard(ctx))
        return
    await route_step(message, session, contest, participant, user)
