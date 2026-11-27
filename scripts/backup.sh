#!/usr/bin/env bash
# PostgreSQL backup (compressed, keeps last $KEEP_DAYS days) + media archive.
#   crontab:  0 3 * * * /opt/giveaway-platform/scripts/backup.sh >> /var/log/giveaway-backup.log 2>&1
set -euo pipefail
cd "$(dirname "$0")/.."
KEEP_DAYS="${KEEP_DAYS:-14}"
DIR="${BACKUP_DIR:-./backups}"
mkdir -p "$DIR"
TS="$(date +%Y%m%d_%H%M%S)"
set -a; . ./.env; set +a
docker compose exec -T postgres pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom --no-owner \
  > "$DIR/db_$TS.dump"
docker compose run --rm --no-deps --user root -v "$(pwd)/$DIR:/backup" --entrypoint tar api czf "/backup/media_$TS.tar.gz" -C /app media
find "$DIR" -name 'db_*.dump' -mtime +"$KEEP_DAYS" -delete
find "$DIR" -name 'media_*.tar.gz' -mtime +"$KEEP_DAYS" -delete
echo "$(date -Is) backup ok: $DIR/db_$TS.dump"
