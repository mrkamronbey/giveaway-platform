"""Free-text and contact input: full name, shared contact and reply-keyboard menu buttons."""
from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.types import Message, ReplyKeyboardRemove
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import StepName
from app.services import referral_service as rs
from app.services.rating_service import get_rating
from bot.context import make_ctx
from bot.handlers.flow import accepts, current_state, finish_registration, not_accepting_key, results_text, route_step, verify
from bot.handlers.menu import send_rules
from bot.keyboards.builders import channels_keyboard, contact_keyboard, invite_keyboard, main_menu_keyboard

router = Router(name="registration")
router.message.filter(F.chat.type == "private")

_ERROR_KEYS = {
    "invalid_phone": "invalid_phone",
    "foreign_contact": "foreign_contact",
    "phone_taken": "phone_taken",
    "blocked": "blocked",
    "not_subscribed": "ask_phone",  # left a channel this very moment; the retry re-checks
    "invalid_full_name": "invalid_full_name",
}


async def _handle_phone(message: Message, bot: Bot, session: AsyncSession, raw: str, contact_user_id: int | None) -> None:
    user, contest, participant = await current_state(session, message.from_user.id)
    if not participant:
        await message.answer((await make_ctx(session, contest, None, user)).t("not_registered"))
        return
    ctx = await make_ctx(session, contest, participant, user)
    if StepName(participant.step) != StepName.PHONE:
        await route_step(message, session, contest, participant, user)
        return
    if participant.is_blocked:
        await message.answer(ctx.t("blocked"))
        return
    if not accepts(contest):
        await message.answer(ctx.t(not_accepting_key(contest)), reply_markup=ReplyKeyboardRemove())
        return
    # The user may have left a channel since pressing "check subscription".
    subscription = await verify(bot, session, participant, contest, user.telegram_id)
    if not subscription.subscribed:
        missing = subscription.missing + subscription.unverifiable
        await message.answer(
            ctx.t("not_subscribed", missing_channels="\n".join(f"• {c.title}" for c in missing)),
            reply_markup=channels_keyboard(ctx, missing, contest.id),
        )
        return
    try:
        result = await rs.set_phone(
            session, participant, contest, raw, from_contact=True,
            contact_user_id=contact_user_id, sender_telegram_id=message.from_user.id,
        )
    except rs.RegistrationError as exc:
        # nothing is committed: the middleware closes the session → implicit rollback
        if exc.code == "contest_not_accepting":
            await message.answer(ctx.t(not_accepting_key(contest)), reply_markup=ReplyKeyboardRemove())
        else:
            await message.answer(ctx.t(_ERROR_KEYS.get(exc.code, "invalid_phone")), reply_markup=contact_keyboard(ctx))
        return
    await session.commit()
    if result.newly_registered:
        await finish_registration(message, bot, session, contest, participant, user, result.notifications)
    else:
        await route_step(message, session, contest, participant, user)


@router.message(F.contact)
async def on_contact(message: Message, bot: Bot, session: AsyncSession) -> None:
    contact = message.contact
    await _handle_phone(message, bot, session, contact.phone_number, contact.user_id)


@router.message(F.text & ~F.text.startswith("/"))
async def on_text(message: Message, session: AsyncSession) -> None:
    user, contest, participant = await current_state(session, message.from_user.id)
    if not participant or not contest:
        await message.answer((await make_ctx(session, contest, None, user)).t("not_registered"))
        return
    ctx = await make_ctx(session, contest, participant, user)
    text = (message.text or "").strip()

    if participant.registered_at is not None:
        if participant.is_blocked:
            await message.answer(ctx.t("blocked"))
        elif text == ctx.raw("button_invite"):
            await message.answer(ctx.t("referral_invite"), reply_markup=invite_keyboard(ctx))
        elif text == ctx.raw("button_rating"):
            rating = await get_rating(session, contest, participant)
            await message.answer(
                ctx.t("rating", rating_rows=rating.rows_text(participant.id), my_rank=rating.my_rank, rating_total=rating.total),
                reply_markup=main_menu_keyboard(ctx),
            )
        elif text == ctx.raw("button_my_results"):
            body, ctx = await results_text(session, contest, participant, user)
            await message.answer(body, reply_markup=invite_keyboard(ctx))
        elif text == ctx.raw("button_my_link"):  # previous menu, still shown in older chats
            await message.answer(ctx.t("my_link"), reply_markup=invite_keyboard(ctx))
        elif text == ctx.raw("button_rules"):
            await send_rules(message, ctx, contest)
        elif text == ctx.raw("button_help"):
            await message.answer(ctx.t("help"), reply_markup=main_menu_keyboard(ctx))
        elif StepName(participant.step) == StepName.SUBSCRIBE or not participant.is_subscribed:
            await route_step(message, session, contest, participant, user)
        else:
            await message.answer(ctx.t("use_buttons"), reply_markup=main_menu_keyboard(ctx))
        return

    if participant.is_blocked:
        await message.answer(ctx.t("blocked"))
        return
    if not accepts(contest):
        await message.answer(ctx.t(not_accepting_key(contest)))
        return

    step = StepName(participant.step)
    if step == StepName.FULL_NAME:
        try:
            await rs.set_full_name(session, participant, text)
        except rs.RegistrationError:
            await message.answer(ctx.t("invalid_full_name"))
            return
        await session.commit()
        ctx = await make_ctx(session, contest, participant, user)
        await message.answer(ctx.t("ask_phone"), reply_markup=contact_keyboard(ctx))
    elif step == StepName.PHONE:
        if text == ctx.raw("button_edit_name"):
            await rs.reset_current_step(session, participant)
            await session.commit()
            await route_step(message, session, contest, participant, user)
            return
        # the number is accepted only through the share-contact button
        await message.answer(ctx.t("ask_phone"), reply_markup=contact_keyboard(ctx))
    else:
        await route_step(message, session, contest, participant, user)


@router.message()
async def fallback(message: Message, session: AsyncSession) -> None:
    """Photos, stickers, unknown or retired commands: bring the right buttons back."""
    user, contest, participant = await current_state(session, message.from_user.id)
    ctx = await make_ctx(session, contest, participant, user)
    if not participant or not contest:
        await message.answer(ctx.t("not_registered"))
    elif participant.is_blocked:
        await message.answer(ctx.t("blocked"))
    elif participant.registered_at is not None:
        if participant.is_subscribed:
            await message.answer(ctx.t("use_buttons"), reply_markup=main_menu_keyboard(ctx))
        else:
            await route_step(message, session, contest, participant, user)
    elif not accepts(contest):
        await message.answer(ctx.t(not_accepting_key(contest)))
    else:
        await route_step(message, session, contest, participant, user)
