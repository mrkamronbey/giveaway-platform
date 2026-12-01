"""Safe message templating for admin-editable bot messages.

Templates use ``{variable}`` placeholders.  Unknown placeholders are left
untouched (so admins see their mistake instead of the bot crashing) and
values are HTML-escaped because the bot sends messages with parse_mode=HTML.
Admin-written template text itself may contain Telegram-supported HTML tags.
"""
from __future__ import annotations

import html
import re
from collections.abc import Mapping
from datetime import timedelta

_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")

SUPPORTED_VARIABLES: dict[str, str] = {
    "first_name": "Foydalanuvchining Telegram ismi",
    "full_name": "Ro'yxatdan o'tishda kiritilgan ism-familiya",
    "username": "Telegram username",
    "referral_link": "Shaxsiy taklif havolasi",
    "valid_referrals": "Haqiqiy takliflar soni",
    "total_invited": "Jami taklif qilinganlar",
    "remaining_referrals": "G'olib bo'lish uchun qolgan takliflar",
    "minimum_referrals": "Minimal talab qilinadigan takliflar",
    "total_participants": "Jami ishtirokchilar (ro'yxatdan o'tganlar)",
    "eligibility_status": "G'oliblikka da'vogarlik holati",
    "contest_title": "Konkurs nomi",
    "start_at": "Konkurs boshlanish vaqti",
    "end_at": "Konkurs tugash vaqti",
    "starts_in": "Boshlanishigacha qolgan vaqt",
    "missing_channels": "Obuna bo'linmagan kanallar ro'yxati",
    "invited_name": "Taklif qilingan do'stning ismi",
    "rating_rows": "Reyting qatorlari (faqat reyting xabarida)",
    "my_rank": "Foydalanuvchining reytingdagi o'rni (faqat reyting xabarida)",
    "rating_total": "Reytingdagi jami ishtirokchilar (faqat reyting xabarida)",
    "channel_title": "Kanal nomi (kanal tugmasi uchun)",
    "winner_position": "Nechanchi g'olib (faqat g'olib xabarlarida)",
}


def render_template(template: str, variables: Mapping[str, object], *, escape: bool = True) -> str:
    def _sub(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in variables:
            return match.group(0)
        value = variables[key]
        text = "" if value is None else str(value)
        return html.escape(text, quote=False) if escape else text

    return _PLACEHOLDER_RE.sub(_sub, template or "")


def find_placeholders(template: str) -> set[str]:
    return set(_PLACEHOLDER_RE.findall(template or ""))


def unknown_placeholders(template: str) -> set[str]:
    return find_placeholders(template) - set(SUPPORTED_VARIABLES)


def humanize_duration_uz(delta: timedelta) -> str:
    total = int(delta.total_seconds())
    if total <= 0:
        return "0 daqiqa"
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes = rem // 60
    parts = []
    if days:
        parts.append(f"{days} kun")
    if hours:
        parts.append(f"{hours} soat")
    if minutes or not parts:
        parts.append(f"{max(minutes, 1)} daqiqa")
    return " ".join(parts)
