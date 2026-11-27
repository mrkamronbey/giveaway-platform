"""Role-based permissions. Roles are stored in DB (admin_roles); these are the defaults."""
from __future__ import annotations

from collections.abc import Iterable

CONTESTS_READ = "contests.read"
CONTESTS_WRITE = "contests.write"
CHANNELS_WRITE = "channels.write"
PARTICIPANTS_READ = "participants.read"
PARTICIPANTS_WRITE = "participants.write"
PARTICIPANTS_PHONE = "participants.phone"
REFERRALS_READ = "referrals.read"
WINNERS_READ = "winners.read"
WINNERS_DRAW = "winners.draw"
MESSAGES_WRITE = "messages.write"
STATS_READ = "stats.read"
ADMINS_MANAGE = "admins.manage"
SETTINGS_WRITE = "settings.write"
LOGS_READ = "logs.read"
EXPORT = "export"

ALL_PERMISSIONS = [
    CONTESTS_READ, CONTESTS_WRITE, CHANNELS_WRITE, PARTICIPANTS_READ, PARTICIPANTS_WRITE,
    PARTICIPANTS_PHONE, REFERRALS_READ, WINNERS_READ, WINNERS_DRAW, MESSAGES_WRITE,
    STATS_READ, ADMINS_MANAGE, SETTINGS_WRITE, LOGS_READ, EXPORT,
]

ROLE_SUPER_ADMIN = "super_admin"
ROLE_ADMIN = "admin"
ROLE_MODERATOR = "moderator"

DEFAULT_ROLES: dict[str, dict] = {
    ROLE_SUPER_ADMIN: {"title": "Super Admin", "permissions": ["*"]},
    ROLE_ADMIN: {
        "title": "Admin",
        "permissions": [p for p in ALL_PERMISSIONS if p not in (ADMINS_MANAGE, SETTINGS_WRITE)],
    },
    ROLE_MODERATOR: {
        "title": "Moderator",
        "permissions": [CONTESTS_READ, PARTICIPANTS_READ, REFERRALS_READ, WINNERS_READ, STATS_READ],
    },
}


def has_permission(granted: Iterable[str] | None, permission: str) -> bool:
    granted = set(granted or [])
    return "*" in granted or permission in granted


def effective_permissions(granted: Iterable[str] | None) -> list[str]:
    granted = list(granted or [])
    if "*" in granted:
        return list(ALL_PERMISSIONS)
    return [p for p in ALL_PERMISSIONS if p in granted]
