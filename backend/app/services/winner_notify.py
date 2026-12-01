"""Tell every winner about the prize from the bot.

The worker sends it some seconds after the winner was stored, so that the message does not
spoil the animation on the stage. The button opens the organiser's chat with a ready text.
"""
from __future__ import annotations

import logging
import re
from datetime import timedelta
from typing import Any
from urllib.parse import quote

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import AdminUser, Contest, ContestParticipant, User, Winner, WinnerDraw
from app.services.message_service import load_messages
from app.services.referral_service import now_utc
from app.services.settings_service import get_setting
from app.services.telegram_api import TelegramAPIError, TelegramClient
from app.services.templating import render_template

log = logging.getLogger(__name__)

PENDING, SENT, FAILED = "PENDING", "SENT", "FAILED"
MAX_ATTEMPTS = 6
BATCH = 50
MAX_URL = 2000  # longer button links are cut or refused
DEFAULT_DELAY = 15.0  # the stage shows the winner after about 12 seconds
_USERNAME_RE = re.compile(r"[A-Za-z][A-Za-z0-9_]{3,31}")


def normalize_username(value: Any) -> str | None:
    """'@name', 'name' or 't.me/name' → 'name'; None for an empty value, ValueError otherwise."""
    text = str(value or "").strip()
    if not text:
        return None
    text = re.sub(r"^(https?://)?(www\.)?(t|telegram)\.me/", "", text).lstrip("@").rstrip("/")
    if not _USERNAME_RE.fullmatch(text):
        raise ValueError("Telegram username noto'g'ri")
    return text


async def prize_contact(session: AsyncSession, admin: AdminUser | None) -> str | None:
    """Whose chat the button opens: the setting, or else the admin who runs the draw."""
    configured = await get_setting(session, "prize_contact_username")
    if configured:
        return str(configured)
    if admin is None or not admin.telegram_id:
        return None
    return await session.scalar(select(User.username).where(User.telegram_id == admin.telegram_id))


def claim_url(username: str, text: str) -> str:
    base = f"https://t.me/{username}?text="
    while len(base) + len(encoded := quote(text, safe="")) > MAX_URL:
        text = text[:-1]
    return base + encoded


async def build_message(session: AsyncSession, winner: Winner, contest: Contest, contact: str) -> tuple[str, dict[str, Any]]:
    p = winner.participant
    texts = await load_messages(session, contest.id, contest.language)
    variables = {
        "first_name": p.user.first_name,
        "full_name": p.full_name or p.user.first_name,
        "username": f"@{p.user.username}" if p.user.username else "",
        "contest_title": contest.title,
        "winner_position": winner.position,
        "valid_referrals": winner.valid_referrals_at_draw,
    }
    claim = render_template(texts["winner_claim"], variables, escape=False)
    button = {"text": render_template(texts["button_claim_prize"], variables, escape=False), "url": claim_url(contact, claim)}
    return render_template(texts["winner_notify"], variables), {"inline_keyboard": [[button]]}


async def _send_one(session: AsyncSession, winner_id: int, client: TelegramClient) -> str | None:
    """One winner, one transaction. The row stays locked while sending: no second copy."""
    winner = await session.scalar(
        select(Winner)
        .where(Winner.id == winner_id, Winner.notify_status == PENDING)
        .with_for_update(of=Winner, skip_locked=True)
        .execution_options(populate_existing=True)
    )
    if winner is None:
        return None
    draw = await session.get(WinnerDraw, winner.draw_id)
    contest = await session.get(Contest, winner.contest_id)
    participant = await session.scalar(
        select(ContestParticipant).where(ContestParticipant.id == winner.participant_id).execution_options(populate_existing=True)
    )
    if participant.is_blocked or participant.user.is_blocked:
        winner.notify_status, winner.notify_error = FAILED, "Ishtirokchi bloklangan"
    else:
        contact = await prize_contact(session, draw.initiated_by)
        if contact is None:
            return None  # waits until somebody fills the setting; the panel shows a warning
        text, markup = await build_message(session, winner, contest, contact)
        winner.notify_attempts += 1
        try:
            await client.call(
                "sendMessage", chat_id=participant.user.telegram_id, text=text, parse_mode="HTML",
                disable_web_page_preview=True, reply_markup=markup,
            )
        except TelegramAPIError as exc:
            log.warning("winner %s not notified: %s", winner.id, exc)
            winner.notify_error = "Foydalanuvchi botni bloklagan" if exc.code == 403 else exc.description[:255]
            if exc.code in (400, 403) or winner.notify_attempts >= MAX_ATTEMPTS:
                winner.notify_status = FAILED
        else:
            winner.notify_status, winner.notify_error, winner.notified_at = SENT, None, now_utc()
    result = winner.notify_status
    await session.commit()
    return result


async def run_notify_cycle(session_factory: async_sessionmaker[AsyncSession], client: TelegramClient) -> dict[str, int]:
    stats = {SENT: 0, FAILED: 0, PENDING: 0}
    async with session_factory() as session:
        delay = float(await get_setting(session, "winner_notify_delay", DEFAULT_DELAY))
        ids = (
            await session.scalars(
                select(Winner.id)
                .where(Winner.notify_status == PENDING, Winner.created_at <= now_utc() - timedelta(seconds=delay))
                # the least tried first, so one unreachable winner does not hold up the others
                .order_by(Winner.notify_attempts, Winner.id).limit(BATCH)
            )
        ).all()
    for winner_id in ids:
        try:
            async with session_factory() as session:
                if status := await _send_one(session, winner_id, client):
                    stats[status] += 1
        except Exception:  # noqa: BLE001 - one broken row must not stop the rest
            log.exception("winner notification %s failed", winner_id)
    if any(stats.values()):
        log.info("winner notifications: %s", stats)
    return stats
