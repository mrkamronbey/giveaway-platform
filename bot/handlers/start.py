from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Contest, StepName
from app.services import referral_service as rs
from app.services.settings_service import get_setting
from bot.context import make_ctx
from bot.handlers.flow import accepts, load_user, not_accepting_key, route_step, verify
from bot.keyboards.builders import channels_keyboard

router = Router(name="start")
router.message.filter(F.chat.type == "private")


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, session: AsyncSession) -> None:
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
    await route_step(message, session, contest, participant, user)


@router.callback_query(F.data.startswith("chk:"))
async def check_subscription(callback: CallbackQuery, session: AsyncSession, bot: Bot) -> None:
    try:
        contest_id = int(callback.data.split(":", 1)[1])
    except ValueError:
        await callback.answer()
        return
    user = await load_user(session, callback.from_user.id)
    contest = await session.get(Contest, contest_id)
    participant = await rs.get_participant(session, contest_id, user.id) if user and contest else None
    if participant is None or contest is None or user is None:
        await callback.answer("/start", show_alert=True)
        return
    ctx = await make_ctx(session, contest, participant, user)
    if participant.registered_at is None and not accepts(contest):
        await callback.answer()
        await callback.message.answer(ctx.t(not_accepting_key(contest)))
        return

    result = await verify(bot, session, participant, contest, user.telegram_id)
    if not result.subscribed:
        missing = result.missing + result.unverifiable
        text = ctx.t("not_subscribed", missing_channels="\n".join(f"• {c.title}" for c in missing))
        await callback.answer("❗", show_alert=False)
        try:
            await callback.message.edit_text(text, reply_markup=channels_keyboard(ctx, missing, contest.id))
        except TelegramBadRequest:
            # photo messages / "message is not modified"
            await callback.message.answer(text, reply_markup=channels_keyboard(ctx, missing, contest.id))
        return

    await callback.answer(ctx.raw("subscription_ok")[:190])
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except TelegramBadRequest:
        pass
    if StepName(participant.step) != StepName.DONE:
        await callback.message.answer(ctx.t("subscription_ok"))
    await route_step(callback.message, session, contest, participant, user)
