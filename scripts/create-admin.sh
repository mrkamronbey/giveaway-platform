#!/usr/bin/env bash
# usage: ./scripts/create-admin.sh <username> [telegram_id] [role]
set -euo pipefail
cd "$(dirname "$0")/.."
USERNAME="${1:?usage: $0 <username> [telegram_id] [super_admin|admin|moderator]}"
TG="${2:-}"
ROLE="${3:-super_admin}"
ARGS=(--username "$USERNAME" --role "$ROLE")
[ -n "$TG" ] && ARGS+=(--telegram-id "$TG")
docker compose exec api python -m app.scripts.create_admin "${ARGS[@]}"
