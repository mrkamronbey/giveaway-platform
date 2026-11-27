#!/usr/bin/env bash
# Restore a PostgreSQL dump created by backup.sh  (DESTROYS current data!)
#   usage: ./scripts/restore.sh backups/db_20261124_030000.dump
set -euo pipefail
cd "$(dirname "$0")/.."
FILE="${1:?usage: $0 <dump file>}"
set -a; . ./.env; set +a
read -r -p "This will overwrite database '$POSTGRES_DB'. Type YES to continue: " ok
[ "$ok" = "YES" ] || exit 1
docker compose stop api bot worker scheduler
docker compose exec -T postgres pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner < "$FILE"
docker compose up -d api bot worker scheduler
echo "restored from $FILE"
