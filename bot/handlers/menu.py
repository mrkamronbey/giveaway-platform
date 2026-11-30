"""Rules, help and result buttons."""
from __future__ import annotations

from aiogram import F, Router
from aiogram.types import CallbackQuery, InaccessibleMessage, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Contest
from app.services import referral_service as rs
from app.services.templating import render_template
from bot.context import Ctx, make_ctx
from bot.handlers.flow import load_user, results_text
from bot.keyboards.builders import invite_keyboard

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
