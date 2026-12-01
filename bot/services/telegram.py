"""aiogram-based membership checker and message sender."""
from __future__ import annotations

import asyncio
import logging

from aiogram import Bot
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramNetworkError,
    TelegramRetryAfter,
    TelegramServerError,
)
from aiogram.types import InlineKeyboardMarkup

from app.services.referral_service import MembershipChecker

log = logging.getLogger(__name__)

MEMBER = {ChatMemberStatus.CREATOR, ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.MEMBER}


def is_member_status(member) -> bool:
    if member.status in MEMBER:
        return True
    return member.status == ChatMemberStatus.RESTRICTED and bool(getattr(member, "is_member", False))


def make_checker(bot: Bot) -> MembershipChecker:
    async def check(chat: int | str, user_id: int) -> bool | None:
        for _ in range(3):
            try:
                member = await bot.get_chat_member(chat_id=chat, user_id=user_id)
                return is_member_status(member)
            except TelegramRetryAfter as exc:
                await asyncio.sleep(exc.retry_after + 0.5)
            except TelegramBadRequest as exc:
                msg = str(exc).lower()
                if "user not found" in msg or "participant_id_invalid" in msg or "member not found" in msg:
                    return False
                log.warning("getChatMember(%s,%s) bad request: %s", chat, user_id, exc)
                return None
            except (TelegramAPIError, TelegramNetworkError) as exc:  # 403, 5xx, timeouts
                log.warning("getChatMember(%s,%s) failed: %s", chat, user_id, exc)
                return None
        return None

    return check


RETRY_DELAYS = (1.0, 3.0)  # seconds between attempts of one message


def make_sender(bot: Bot):
    async def send(chat_id: int, text: str, reply_markup: dict | None = None) -> bool:
        keyboard = InlineKeyboardMarkup.model_validate(reply_markup) if reply_markup else None
        for delay in (*RETRY_DELAYS, None):
            try:
                await bot.send_message(chat_id, text, reply_markup=keyboard, disable_web_page_preview=True)
                return True
            except (TelegramForbiddenError, TelegramBadRequest) as exc:
                log.info("cannot message %s: %s", chat_id, exc)
                return False
            except TelegramRetryAfter as exc:
                if delay is None:
                    break
                await asyncio.sleep(exc.retry_after + 0.5)
            except (TelegramNetworkError, TelegramServerError) as exc:  # lost connection, 5xx
                log.warning("message to %s failed: %s", chat_id, exc)
                if delay is None:
                    break
                await asyncio.sleep(delay)
        log.error("message to %s given up", chat_id)
        return False

    return send
