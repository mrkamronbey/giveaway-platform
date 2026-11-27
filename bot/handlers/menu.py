"""Commands available to everyone: /help /rules /status /link /cancel and result buttons."""
from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message, ReplyKeyboardRemove
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Contest, StepName
from app.services import referral_service as rs
from app.services.templating import render_template
from bot.context import make_ctx
from bot.handlers.flow import current_state, load_user, results_text
from bot.keyboards.builders import invite_keyboard, main_menu_keyboard

router = Router(name="menu")
router.message.filter(F.chat.type == "private")


@router.message(Command("help"))
async def cmd_help(message: Message, session: AsyncSession) -> None:
    user, contest, participant = await current_state(session, message.from_user.id)
    ctx = await make_ctx(session, contest, participant, user)
    await message.answer(ctx.t("help"))


@router.message(Command("rules"))
async def cmd_rules(message: Message, session: AsyncSession) -> None:
    user, contest, participant = await current_state(session, message.from_user.id)
    ctx = await make_ctx(session, contest, participant, user)
    if contest and contest.rules_text:
        await message.answer(render_template(contest.rules_text, ctx.variables))
    elif contest:
        await message.answer(ctx.t("rules"))
    else:
        await message.answer(ctx.t("no_active_contest"))


async def _registered_or_hint(message: Message, session: AsyncSession):
    user, contest, participant = await current_state(session, message.from_user.id)
    if not participant or participant.registered_at is None:
        ctx = await make_ctx(session, contest, participant, user)
        await message.answer(ctx.t("not_registered"))
        return None
    return user, contest, participant


@router.message(Command("status"))
async def cmd_status(message: Message, session: AsyncSession) -> None:
    state = await _registered_or_hint(message, session)
    if state:
        user, contest, participant = state
        text, ctx = await results_text(session, contest, participant, user)
        await message.answer(text, reply_markup=invite_keyboard(ctx, contest.id))


@router.message(Command("link"))
async def cmd_link(message: Message, session: AsyncSession) -> None:
    state = await _registered_or_hint(message, session)
    if state:
        user, contest, participant = state
        ctx = await make_ctx(session, contest, participant, user)
        await message.answer(ctx.t("my_link"), reply_markup=invite_keyboard(ctx, contest.id))


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, session: AsyncSession) -> None:
    user, contest, participant = await current_state(session, message.from_user.id)
    ctx = await make_ctx(session, contest, participant, user)
    if participant and StepName(participant.step) != StepName.DONE:
        await rs.reset_current_step(session, participant)
        await session.commit()
        await message.answer(ctx.t("cancelled"), reply_markup=ReplyKeyboardRemove())
    elif participant:
        await message.answer(ctx.t("cancelled"), reply_markup=main_menu_keyboard(ctx))
    else:
        await message.answer(ctx.t("cancelled"), reply_markup=ReplyKeyboardRemove())


@router.callback_query(F.data.startswith("res:"))
async def cb_results(callback: CallbackQuery, session: AsyncSession) -> None:
    try:
        contest_id = int(callback.data.split(":", 1)[1])
    except ValueError:
        await callback.answer()
        return
    user = await load_user(session, callback.from_user.id)
    contest = await session.get(Contest, contest_id)
    participant = await rs.get_participant(session, contest_id, user.id) if user and contest else None
    await callback.answer()
    if not participant or participant.registered_at is None:
        return
    text, ctx = await results_text(session, contest, participant, user)
    await callback.message.answer(text, reply_markup=invite_keyboard(ctx, contest.id))
