#!/usr/bin/env bash
# Obtain the first Let's Encrypt certificate for $DOMAIN.
#   usage: ./scripts/init-letsencrypt.sh you@example.com
set -euo pipefail
cd "$(dirname "$0")/.."
EMAIL="${1:?usage: $0 <email>}"
DOMAIN="$(grep -E '^DOMAIN=' .env | cut -d= -f2 | awk '{print $1}')"
[ -n "$DOMAIN" ] || { echo "DOMAIN is not set in .env"; exit 1; }
CERT_PATH="/etc/letsencrypt/live/$DOMAIN"

echo "==> Creating temporary self-signed certificate for $DOMAIN"
docker compose run --rm --entrypoint sh certbot -c "\
  mkdir -p $CERT_PATH && \
  openssl req -x509 -nodes -newkey rsa:2048 -days 1 \
    -keyout $CERT_PATH/privkey.pem -out $CERT_PATH/fullchain.pem -subj /CN=localhost"

echo "==> Starting nginx"
docker compose up -d nginx

echo "==> Removing temporary certificate"
docker compose run --rm --entrypoint sh certbot -c "\
  rm -rf /etc/letsencrypt/live/$DOMAIN /etc/letsencrypt/archive/$DOMAIN /etc/letsencrypt/renewal/$DOMAIN.conf"

echo "==> Requesting real certificate"
docker compose run --rm --entrypoint certbot certbot certonly --webroot -w /var/www/certbot \
  -d "$DOMAIN" --email "$EMAIL" --agree-tos --no-eff-email --rsa-key-size 4096 --non-interactive

echo "==> Reloading nginx"
docker compose exec nginx nginx -s reload
echo "Done: https://$DOMAIN"
