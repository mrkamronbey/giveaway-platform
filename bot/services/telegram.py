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
)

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


def make_sender(bot: Bot):
    async def send(chat_id: int, text: str) -> bool:
        try:
            await bot.send_message(chat_id, text, disable_web_page_preview=True)
            return True
        except TelegramRetryAfter as exc:
            await asyncio.sleep(exc.retry_after + 0.5)
            try:
                await bot.send_message(chat_id, text, disable_web_page_preview=True)
                return True
            except Exception:  # noqa: BLE001
                return False
        except (TelegramForbiddenError, TelegramBadRequest) as exc:
            log.info("cannot message %s: %s", chat_id, exc)
            return False

    return send
