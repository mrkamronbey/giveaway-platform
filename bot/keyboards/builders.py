from __future__ import annotations

from urllib.parse import quote

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

from app.models import Channel
from bot.context import Ctx


def channels_keyboard(ctx: Ctx, channels: list[Channel], contest_id: int) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=ctx.raw("button_subscribe_channel").replace("{channel_title}", ch.title), url=ch.invite_url)]
        for ch in channels
    ]
    rows.append([InlineKeyboardButton(text=ctx.raw("button_check_subscription"), callback_data=f"chk:{contest_id}")])
    rows.append([
        InlineKeyboardButton(text=ctx.raw("button_rules"), callback_data=f"rules:{contest_id}"),
        InlineKeyboardButton(text=ctx.raw("button_help"), callback_data=f"help:{contest_id}"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def contact_keyboard(ctx: Ctx) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=ctx.raw("button_share_contact"), request_contact=True)],
            [KeyboardButton(text=ctx.raw("button_edit_name"))],
        ],
        resize_keyboard=True,
        is_persistent=True,  # the only way to send the number, keep it visible
        input_field_placeholder="Pastdagi tugmani bosing",
    )


def main_menu_keyboard(ctx: Ctx) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=ctx.raw("button_invite")), KeyboardButton(text=ctx.raw("button_rating"))],
            [KeyboardButton(text=ctx.raw("button_my_results")), KeyboardButton(text=ctx.raw("button_rules"))],
            [KeyboardButton(text=ctx.raw("button_help"))],
        ],
        resize_keyboard=True,
        is_persistent=True,
    )


def share_url(link: str, text: str) -> str:
    return f"https://t.me/share/url?url={quote(link, safe='')}&text={quote(text, safe='')}"


def invite_keyboard(ctx: Ctx) -> InlineKeyboardMarkup:
    link = str(ctx.variables.get("referral_link", ""))
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=ctx.raw("button_share"), url=share_url(link, ctx.raw("share_text")))],
        ]
    )


def admin_keyboard(ctx: Ctx, url: str, *, channels: bool) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=ctx.raw("button_admin_panel"), web_app=WebAppInfo(url=url))]] if url else []
    if channels:
        rows.append([InlineKeyboardButton(text=ctx.raw("button_admin_channels"), callback_data="chs")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
