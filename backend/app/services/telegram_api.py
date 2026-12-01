"""Minimal async Telegram Bot API client for the API / worker processes.

The bot process uses aiogram; the API only needs a handful of calls
(getChatMember, getChat, getFile, sendMessage) and must never expose the token
to the browser — avatars are proxied through ``/api/media/avatar``.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import httpx

from app.core.config import get_settings
from app.services.telegram_rate import MAX_PER_SECOND, SharedBudget

log = logging.getLogger(__name__)

MEMBER_STATUSES = {"creator", "administrator", "member"}


class TelegramAPIError(Exception):
    def __init__(self, code: int, description: str):
        super().__init__(f"{code}: {description}")
        self.code = code
        self.description = description


class RateLimiter:
    """Simple async spacing limiter: at most ``rate`` calls per second."""

    def __init__(self, rate: float) -> None:
        self.interval = 1.0 / rate if rate > 0 else 0.0
        self._lock = asyncio.Lock()
        self._next = 0.0

    async def wait(self) -> None:
        if not self.interval:
            return
        async with self._lock:
            now = time.monotonic()
            delay = self._next - now
            if delay > 0:
                await asyncio.sleep(delay)
            self._next = max(now, self._next) + self.interval


class TelegramClient:
    def __init__(self, token: str | None = None, rate: float | None = None, cap: int = MAX_PER_SECOND) -> None:
        settings = get_settings()
        self._token = token or settings.BOT_TOKEN
        self._base = f"{settings.TELEGRAM_API_BASE}/bot{self._token}"
        self._file_base = f"{settings.TELEGRAM_API_BASE}/file/bot{self._token}"
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(20.0, connect=10.0))
        self.limiter = RateLimiter(rate if rate is not None else settings.MEMBERSHIP_CHECK_RPS)
        self.budget = SharedBudget(cap)

    async def close(self) -> None:
        await self._client.aclose()
        await self.budget.close()

    async def call(self, method: str, **params: Any) -> Any:
        for attempt in range(4):
            await self.limiter.wait()
            await self.budget.wait()
            try:
                resp = await self._client.post(f"{self._base}/{method}", json={k: v for k, v in params.items() if v is not None})
            except httpx.HTTPError as exc:
                if attempt == 3:
                    raise TelegramAPIError(0, str(exc)) from exc
                await asyncio.sleep(1 + attempt)
                continue
            data = resp.json()
            if data.get("ok"):
                return data["result"]
            code = int(data.get("error_code", resp.status_code))
            if code == 429:
                retry = int((data.get("parameters") or {}).get("retry_after", 5))
                log.warning("Telegram flood control on %s, sleeping %ss", method, retry)
                await asyncio.sleep(retry + 0.5)
                continue
            raise TelegramAPIError(code, data.get("description", "unknown"))
        raise TelegramAPIError(429, "flood control retries exhausted")

    async def is_member(self, chat: int | str, user_id: int) -> bool | None:
        try:
            member = await self.call("getChatMember", chat_id=chat, user_id=user_id)
        except TelegramAPIError as exc:
            gone = ("user not found", "participant_id_invalid", "member not found")  # same as the bot's checker
            if exc.code == 400 and any(text in exc.description.lower() for text in gone):
                return False
            log.warning("getChatMember(%s, %s) failed: %s", chat, user_id, exc)
            return None
        status = member.get("status")
        if status in MEMBER_STATUSES:
            return True
        if status == "restricted":
            return bool(member.get("is_member"))
        return False

    async def bot_status_in(self, chat: int | str) -> dict:
        me = await self.call("getMe")
        info = await self.call("getChat", chat_id=chat)
        member = await self.call("getChatMember", chat_id=chat, user_id=me["id"])
        return {
            "chat_id": info.get("id"),
            "title": info.get("title"),
            "username": info.get("username"),
            "bot_status": member.get("status"),
            "is_admin": member.get("status") in ("administrator", "creator"),
        }

    async def send_message(self, chat_id: int, text: str, **kwargs: Any) -> bool:
        try:
            await self.call("sendMessage", chat_id=chat_id, text=text, parse_mode="HTML", disable_web_page_preview=True, **kwargs)
            return True
        except TelegramAPIError as exc:
            log.info("sendMessage to %s failed: %s", chat_id, exc)
            return False

    async def download_profile_photo(self, user_id: int) -> bytes | None:
        """None when the user has no visible photo; raises when Telegram cannot be reached."""
        try:
            photos = await self.call("getUserProfilePhotos", user_id=user_id, limit=1)
            if not photos.get("total_count") or not photos.get("photos"):
                return None
            sizes = photos["photos"][0]
            file_id = sorted(sizes, key=lambda s: s.get("width", 0))[min(1, len(sizes) - 1)]["file_id"]
            file_info = await self.call("getFile", file_id=file_id)
        except TelegramAPIError as exc:
            if exc.code in (400, 403):
                log.info("profile photo for %s unavailable: %s", user_id, exc)
                return None
            raise
        resp = await self._client.get(f"{self._file_base}/{file_info['file_path']}")
        resp.raise_for_status()
        return resp.content
