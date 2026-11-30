# VPS'ga o'rnatish (Ubuntu 22.04 / 24.04)

Minimal server: 2 vCPU, 4 GB RAM, 30 GB SSD. Yuz minglab ishtirokchi kutilsa, 4 vCPU va 8 GB RAM tavsiya etiladi.

## 1. Docker o'rnatish

```bash
sudo apt update && sudo apt -y upgrade
sudo apt -y install ca-certificates curl git ufw
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER && newgrp docker
docker compose version      # v2.24+ bo'lishi kerak

# Firewall
sudo ufw allow OpenSSH && sudo ufw allow 80/tcp && sudo ufw allow 443/tcp && sudo ufw --force enable
```

## 2. Loyiha fayllarini yuklash

```bash
# Kompyuteringizdan:
scp giveaway-platform.zip user@SERVER_IP:/opt/
# Serverda:
cd /opt && sudo apt -y install unzip && unzip giveaway-platform.zip && cd giveaway-platform
sudo chown -R $USER:$USER /opt/giveaway-platform
```

## 3. Muhit o'zgaruvchilarini sozlash

```bash
cp .env.example .env
python3 -c "import secrets;print(secrets.token_urlsafe(48))"   # → SECRET_KEY
python3 -c "import secrets;print(secrets.token_urlsafe(24))"   # → POSTGRES_PASSWORD, REDIS_PASSWORD
nano .env
chmod 600 .env
```

`DATABASE_URL` ichidagi parol `POSTGRES_PASSWORD` bilan, `REDIS_URL` ichidagi parol esa `REDIS_PASSWORD` bilan **bir xil** bo'lishi shart.

## 4. BotFather orqali bot yaratish

1. Telegramda [@BotFather](https://t.me/BotFather) → `/newbot` → nom va username kiriting (masalan, `MyKonkursBot`).
2. Berilgan tokenni `.env` dagi `BOT_TOKEN` ga, username'ni (`@` siz) `BOT_USERNAME` ga yozing.
3. Ixtiyoriy: `/setdescription`, `/setabouttext`, `/setuserpic`.
4. `/setdomain` buyrug'i Web App uchun shart emas, chunki Web App bot tugmasi orqali ochiladi.
5. Bot guruhlarga qo'shilmasligi kerak bo'lsa, `/setjoingroups` → Disable.

## 5. Bot tokenini sozlash

Bot `.env` dan o'qiladi. Token o'zgarsa: `docker compose up -d bot worker api`.

## 6. Botni majburiy kanallarga administrator qilish

Har bir majburiy kanal uchun:

1. Kanal → *Administrators* → *Add Admin* → botingizni tanlang.
2. Minimal huquq yetarli (hech qanday ruxsat belgilanmasa ham bot admin bo'lib qoladi). Bot admin bo'lmasa, `getChatMember` ishonchsiz ishlaydi va `chat_member` yangilanishlari kelmaydi.

## 7. Kanal ID larini sozlash

Panel → **Majburiy kanallar** → «Kanal qo'shish»:

* **Ochiq kanal:** `username` maydoniga `@kanal_nomi` yozing. Havola avtomatik `https://t.me/kanal_nomi` bo'ladi.
* **Yopiq kanal:** `Chat ID` (−100… bilan boshlanadi) va taklif havolasini (`https://t.me/+...`) kiriting. Chat ID ni bilish uchun kanaldagi postni [@JsonDumpBot](https://t.me/JsonDumpBot) ga forward qiling, yoki botni admin qilib, paneldagi «Tekshirish» tugmasini bosing.
* «Tekshirish» tugmasi botning kanalda admin ekanini tasdiqlaydi (yashil belgi chiqadi).

## 8. Domenni sozlash

DNS panelida `A` yozuvi yarating: `giveaway.example.uz → SERVER_IP`. `.env` da:

```
DOMAIN=giveaway.example.uz
PUBLIC_BASE_URL=https://giveaway.example.uz
WEBAPP_URL=https://giveaway.example.uz/webapp
```

Tekshirish: `dig +short giveaway.example.uz` buyrug'i server IP sini qaytarishi kerak.

## 9. HTTPS (Let's Encrypt)

```bash
docker compose build
./scripts/init-letsencrypt.sh admin@example.uz
```

Skript avval vaqtinchalik sertifikat bilan nginx'ni ishga tushiradi, keyin haqiqiy sertifikat oladi. Yangilash avtomatik: `certbot` servisi har 12 soatda `renew` qiladi, nginx ham har 12 soatda qayta yuklanadi.

## 10. Ma'lumotlar bazasi migratsiyalari

Migratsiyalar avtomatik ishlaydi: `migrate` servisi `alembic upgrade head` ni bajaradi va boshqa servislar shundan keyin ishga tushadi. Qo'lda ishga tushirish:

```bash
docker compose run --rm migrate
docker compose run --rm migrate alembic current
```

## 11. Ilovani ishga tushirish

```bash
docker compose up -d --build
docker compose ps          # hammasi "running", api/postgres/redis "healthy" bo'lishi kerak
```

So'ng:

1. `https://DOMAIN` ga kiring va `INITIAL_ADMIN_*` bilan login qiling. Keyin `.env` dan `INITIAL_ADMIN_PASSWORD` ni o'chiring.
2. **Konkurslar** → yangi konkurs (min. taklif, g'oliblar soni, sanalar) → **Majburiy kanallar** → **Bot xabarlari** (ixtiyoriy) → «Rejalashtirish» yoki «Boshlash».
3. Botga `/start` yuborib to'liq oqimni sinab ko'ring.
4. Botga `/start` yuboring: Telegram ID'si biriktirilgan adminlar uchun Web App tugmasi chiqadi.

## 12. Loglarni ko'rish

```bash
docker compose logs -f api
docker compose logs -f bot worker scheduler
docker compose logs --since 1h nginx
```

Loglar JSON formatda yoziladi (`LOG_JSON=true`), har bir fayl 20 MB × 5 ta bilan cheklangan. Admin amallari panelning **Faoliyat jurnali** bo'limida ko'rinadi.

## 13. Servislarni qayta ishga tushirish va yangilash

```bash
docker compose restart bot
docker compose up -d --build                 # yangi kod: rebuild, migrate, restart
docker compose down                          # to'xtatish (ma'lumotlar volume'larda saqlanadi)
```

Barcha servislarda `restart: unless-stopped` yoqilgan, shuning uchun server qayta yuklansa ular o'zi ko'tariladi.

## 14. Zaxira nusxa (backup)

```bash
./scripts/backup.sh                          # backups/db_*.dump + backups/media_*.tar.gz
crontab -e
# har kuni 03:00 da:
0 3 * * * cd /opt/giveaway-platform && ./scripts/backup.sh >> /var/log/giveaway-backup.log 2>&1
```

Tiklash: `./scripts/restore.sh backups/db_YYYYMMDD_HHMMSS.dump`. Zaxira nusxalarni boshqa serverga yoki obyekt xotirasiga ham ko'chirib turing (masalan, `rclone`).

## Muammolarni hal qilish

| Belgi | Sabab va yechim |
|---|---|
| «Obunani tekshirish» har doim «obuna emas» deydi | Bot kanalda admin emas yoki `username`/`chat_id` noto'g'ri. Paneldagi «Tekshirish» tugmasidan foydalaning. |
| Web App: «Siz administrator emassiz» | Admin profilida Telegram ID to'ldirilmagan. |
| Web App: «Telegram ma'lumotlari yaroqsiz» | `BOT_TOKEN` boshqa botniki yoki server vaqti noto'g'ri. `timedatectl` bilan tekshiring. |
| Referal havolasi boshqa botga olib boradi | `BOT_USERNAME` noto'g'ri. Bot logida ogohlantirish chiqadi. |
| `api` unhealthy | `docker compose logs api` ni ko'ring; ko'pincha `DATABASE_URL` dagi parol mos kelmagan bo'ladi. |
| 429 xatolari | `RATE_LIMIT_PER_MINUTE` ni oshiring yoki nginx `limit_req` qiymatlarini moslang. |

## Boshqa saytlar ishlayotgan serverga o'rnatish (host nginx + certbot)

Serverda 80/443 portlarni allaqachon host nginx egallagan bo'lsa, stack'ning o'z nginx/certbot konteynerlari ishlatilmaydi:

```bash
docker compose -f docker-compose.yml -f docker-compose.server.yml up -d --build   # nginx → 127.0.0.1:8095
sudo cp nginx/host-proxy.conf.example /etc/nginx/sites-available/giveaway        # domenni almashtiring
sudo ln -s /etc/nginx/sites-available/giveaway /etc/nginx/sites-enabled/giveaway
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d giveaway.example.uz --redirect
```

Keyingi barcha `docker compose` buyruqlarida ham `-f docker-compose.yml -f docker-compose.server.yml` ni qo'shing.
