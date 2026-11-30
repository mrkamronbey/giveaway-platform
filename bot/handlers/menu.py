"""Rating pages, rules, help and result buttons."""
from __future__ import annotations

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InaccessibleMessage, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Contest, ContestParticipant
from app.services import referral_service as rs
from app.services.rating_service import get_rating
from app.services.templating import render_template
from bot.context import Ctx, make_ctx
from bot.handlers.flow import load_user, results_text
from bot.keyboards.builders import invite_keyboard, rating_keyboard

router = Router(name="menu")


async def send_rules(message: Message | InaccessibleMessage, ctx: Ctx, contest: Contest) -> None:
    await message.answer(render_template(contest.rules_text, ctx.variables) if contest.rules_text else ctx.t("rules"))


@router.callback_query(F.data.regexp(r"^(rules|help|res):\d{1,18}$"))
async def cb_info(callback: CallbackQuery, session: AsyncSession) -> None:
    action, raw_id = callback.data.split(":", 1)
    user = await load_user(session, callback.from_user.id)
    contest = await session.get(Contest, int(raw_id))
    participant = await rs.get_participant(session, contest.id, user.id) if user and contest else None
    await callback.answer()
    if contest is None or participant is None or callback.message is None:
        return
    ctx = await make_ctx(session, contest, participant, user)
    if action == "rules":
        await send_rules(callback.message, ctx, contest)
    elif action == "help":
        await callback.message.answer(ctx.t("help"))
    elif participant.registered_at is not None:  # "res:" buttons remain on older messages
        text, ctx = await results_text(session, contest, participant, user)
        await callback.message.answer(text, reply_markup=invite_keyboard(ctx))


async def rating_page(
    session: AsyncSession, ctx: Ctx, contest: Contest, participant: ContestParticipant, page: int
) -> tuple[str, InlineKeyboardMarkup | None]:
    rating = await get_rating(session, contest, participant, page)
    text = ctx.t("rating", rating_rows=rating.rows_text(), my_rank=rating.my_rank, rating_total=rating.total)
    return text, rating_keyboard(contest.id, rating.page, rating.pages)


@router.callback_query(F.data == "rt")
async def cb_rating_indicator(callback: CallbackQuery) -> None:
    await callback.answer()


@router.callback_query(F.data.regexp(r"^rt:\d{1,18}:\d{1,6}$"))
async def cb_rating(callback: CallbackQuery, session: AsyncSession) -> None:
    _, raw_contest, raw_page = callback.data.split(":")
    user = await load_user(session, callback.from_user.id)
    contest = await session.get(Contest, int(raw_contest))
    participant = await rs.get_participant(session, contest.id, user.id) if user and contest else None
    await callback.answer()
    if participant is None or contest is None or callback.message is None:
        return
    if participant.registered_at is None or participant.is_blocked or user.is_blocked:
        return
    ctx = await make_ctx(session, contest, participant, user)
    text, keyboard = await rating_page(session, ctx, contest, participant, int(raw_page))
    if isinstance(callback.message, Message):
        try:
            await callback.message.edit_text(text, reply_markup=keyboard)
            return
        except TelegramBadRequest as exc:
            if "not modified" in str(exc):
                return
    await callback.message.answer(text, reply_markup=keyboard)  # older than 48 h: cannot be edited
