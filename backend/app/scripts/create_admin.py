"""Create or update an admin account.

    docker compose exec api python -m app.scripts.create_admin \
        --username admin --password 'S3cure-Passw0rd' --telegram-id 123456789 --role super_admin
"""
from __future__ import annotations

import argparse
import asyncio
import getpass
import sys

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.passwords import hash_password, validate_password_strength
from app.models import AdminRole, AdminUser
from app.services.settings_service import bootstrap


async def run(username: str, password: str | None, telegram_id: int | None, role_name: str, full_name: str | None) -> None:
    async with SessionLocal() as session:
        await bootstrap(session)
        role = await session.scalar(select(AdminRole).where(AdminRole.name == role_name))
        if role is None:
            sys.exit(f"Unknown role {role_name}")
        admin = await session.scalar(select(AdminUser).where(AdminUser.username == username.lower()))
        if admin is None:
            admin = AdminUser(username=username.lower(), role_id=role.id, is_active=True)
            session.add(admin)
            action = "created"
        else:
            admin.role_id = role.id
            admin.is_active = True
            admin.token_version += 1
            action = "updated"
        if password:
            admin.password_hash = hash_password(password)
        if telegram_id:
            admin.telegram_id = telegram_id
        if full_name:
            admin.full_name = full_name
        await session.commit()
        print(f"Admin '{admin.username}' {action} with role {role_name}.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Create/update dashboard admin")
    parser.add_argument("--username", required=True)
    parser.add_argument("--password")
    parser.add_argument("--telegram-id", type=int)
    parser.add_argument("--full-name")
    parser.add_argument("--role", default="super_admin", choices=["super_admin", "admin", "moderator"])
    args = parser.parse_args()
    password = args.password
    if password is None and sys.stdin.isatty():
        password = getpass.getpass("Password (empty = Telegram-only login): ") or None
    if password:
        problems = validate_password_strength(password)
        if problems:
            sys.exit("; ".join(problems))
    if not password and not args.telegram_id:
        sys.exit("Provide --password and/or --telegram-id")
    asyncio.run(run(args.username, password, args.telegram_id, args.role, args.full_name))


if __name__ == "__main__":
    main()
