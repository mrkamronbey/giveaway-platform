# Telegram Giveaway & Referral Platform

Telegram konkurslari uchun to'liq platforma. Tarkibi: majburiy kanal obunasi, ro'yxatdan o'tish, referal tizimi, a'zolik monitoringi, admin panel va kriptografik xavfsiz g'olib aniqlash (animatsiyali Telegram Web App).

| Komponent | Texnologiya |
|---|---|
| Telegram bot | Python 3.12, aiogram 3 |
| Backend API | FastAPI, Pydantic v2, SQLAlchemy 2 (async), Alembic |
| Ma'lumotlar bazasi | PostgreSQL 16 |
| Kesh / qulf / rate-limit | Redis 7 |
| Fon vazifalari | APScheduler (`worker` — obuna monitoringi, `scheduler` — konkurs holatlari) |
| Admin panel + Web App | React 19, TypeScript 7, Vite 8, Ant Design 6, Tailwind CSS 4, TanStack Query, Zustand, React Router 8, Recharts 3 |
| Infratuzilma | Docker Compose, Nginx, Let's Encrypt |

---

## 1. Arxitektura

```
                 ┌────────────┐   HTTPS   ┌──────────┐  /api   ┌──────────┐
 Admin brauzer ─▶│   nginx    │──────────▶│   api    │────────▶│ postgres │
 Telegram WebApp │ (TLS, CSP, │  /        │ FastAPI  │         └──────────┘
                 │ rate-limit)│─▶frontend │          │──┐      ┌──────────┐
                 └────────────┘           └──────────┘  ├─────▶│  redis   │
 Telegram ◀──polling──┐                                 │      └──────────┘
                ┌─────┴────┐  ┌──────────┐  ┌───────────┴┐
                │   bot    │  │  worker  │  │ scheduler  │
                │ aiogram  │  │ a'zolik  │  │ DRAFT→…→   │
                │          │  │monitoring│  │ FINISHED   │
                └──────────┘  └──────────┘  └────────────┘
```

Barcha Python servislar bitta `app` paketini (modellar, servislar, biznes qoidalari) ishlatadi. Shu sababli bot, API va fon vazifalari bir xil qoidalar bilan ishlaydi.

### Asosiy qarorlar

* **Referal hisoblagichlari hosila qiymat.** `valid_referrals_count` va `is_eligible` faqat `recalculate_participant()` orqali yoziladi: u `referrals` jadvalidagi VALID qatorlarni taklif qiluvchi qatoriga `SELECT … FOR UPDATE` qulfi bilan qayta sanaydi. Parallel ro'yxatdan o'tishlarda ham hisob aniq qoladi (testi bor). G'olib aniqlashda esa kesh umuman ishlatilmaydi: da'vogarlar to'g'ridan-to'g'ri referal qatorlaridan hisoblanadi.
* **Ro'yxatdan o'tish holati bazada saqlanadi** (`contest_participants.step`). Bot qayta ishga tushsa ham foydalanuvchining joriy qadami yo'qolmaydi.
* **Referal holatlari:** `PENDING` (havola ochildi) → `VALID` (to'liq ro'yxatdan o'tdi va obuna) → `INACTIVE` (kanaldan chiqdi) → `VALID` (qaytdi, agar sozlamada ruxsat berilgan bo'lsa), `REJECTED` (bloklangan). Har bir o'tish `referral_status_history` jadvaliga yoziladi.
* **A'zolik monitoringi ikki qatlamli:**
  1. Bot kanal admini bo'lsa, `chat_member` yangilanishlari orqali chiqish va qaytish darhol aniqlanadi.
  2. `worker` har daqiqada eng uzoq tekshirilmagan ishtirokchilarni `getChatMember` orqali qayta tekshiradi. Tekshiruv oralig'i, partiya hajmi va sekundiga so'rovlar soni sozlanadi, 429 (flood) javoblari hisobga olinadi. API xatosi bo'lsa foydalanuvchi jazolanmaydi.
* **G'olib aniqlash server tomonida bajariladi.** `secrets.token_hex(32)` urug'i va HMAC-SHA256 asosidagi rejection sampling (modulo bias yo'q) ishlatiladi. Urug', da'vogarlar snapshoti va SHA-256 xeshi saqlanadi: `/api/draws/{id}/verify` natijani qayta hisoblab tekshiradi. Bitta konkursga faqat bitta tanlov qilinadi (konkurs qatori qulflanadi). Frontend animatsiyasi faqat saqlangan natijani ko'rsatadi.

---

## 2. Imkoniyatlar

**Bot (o'zbek tilida, barcha matnlar paneldan tahrirlanadi):** `/start` (referal deep-link `?start=CODE`), majburiy kanallar va «Obunani tekshirish», ism-familiya tekshiruvi, telefon (faqat kontakt tugmasi orqali, qo'lda kiritish qabul qilinmaydi, E.164 formatga keltirish, boshqa odamning kontakti rad etiladi), tabrik xabari va 2–3 soniyadan keyin taklif havolasi, «📨 Do'stingizga yuborish» (Telegram share URL), ro'yxatdan o'tgach ikkita tugma: «👥 Do'st taklif qilish» va «🏆 Umumiy reyting» (barcha ishtirokchilar, 20 tadan) (`/start` dan boshqa buyruq yo'q), admin uchun `/start` da Web App tugmasi.

**Referal xavfsizligi:** o'zini taklif qilish, takroriy referal, sikl, allaqachon ro'yxatdan o'tgan foydalanuvchini keyinroq biriktirish va ro'yxatdan o'tmagan taklif qiluvchi taqiqlanadi. Referal kod formati tekshiriladi. Ro'yxatdan o'tish idempotent. Telefon raqami konkurs ichida yagona (sozlanadi). Barcha holat o'zgarishlari auditga yoziladi.

**Admin panel:** boshqaruv paneli (jonli SSE yangilanishlar), konkurslar (yaratish, tahrirlash, rejalashtirish, boshlash, to'xtatish, davom ettirish, yakunlash, bekor qilish, banner yuklash, arxivlash), ishtirokchilar (qidiruv, filtrlar, sahifalash, CSV/Excel eksport, bloklash, batafsil ma'lumot), referallar (holat tarixi bilan), majburiy kanallar (tartiblash, botning admin huquqini tekshirish), bot xabarlari (konkurs yoki global darajada, o'zgaruvchilar, oldindan ko'rish), statistika grafiklari, adminlar va rollar, tizim sozlamalari, faoliyat jurnali, qorong'i/yorug' mavzu, mobil moslashuv.

**G'olib aniqlash Web App:** statistika, reyting (qidiruv va filtr), «G'OLIBNI ANIQLASH» tugmasi, ruletka animatsiyasi, g'olibni ochib ko'rsatish va konfetti, yakuniy ekran, tasdiqlash, CSV/PDF eksport va audit.

---

## 3. Lokal ishga tushirish (domen va TLS kerak emas)

```bash
cp .env.example .env
# CHANGE_ME qolgan SECRET_KEY, BOT_TOKEN va admin paroli qabul qilinmaydi.
# .env da kamida BOT_TOKEN, BOT_USERNAME, SECRET_KEY, parollarni to'ldiring.
# DATABASE_URL va REDIS_URL dagi parollar POSTGRES_PASSWORD / REDIS_PASSWORD bilan bir xil bo'lsin.
docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --build
```

* Panel: http://localhost:8080, login `.env` dagi `INITIAL_ADMIN_USERNAME` / `INITIAL_ADMIN_PASSWORD`
* API hujjati (Swagger): http://localhost:8080/api/docs
* Bot polling rejimida ishlaydi, shuning uchun lokal muhitda ham Telegramdan xabar oladi.
* Web App faqat HTTPS orqali ochiladi. Lokal sinov uchun `ngrok http 8080` kabi tunnel ishlatib, `WEBAPP_URL` ga yozing.

Frontendni alohida ishlab chiqish rejimida ochish:

```bash
cd frontend && npm install && VITE_API_PROXY=http://localhost:8080 npm run dev   # http://localhost:5173
```

## 4. Testlar

```bash
# Docker ichida (PostgreSQL shart emas: SQLite/aiosqlite ishlatiladi)
docker compose --profile test run --rm tests

# PostgreSQL bilan
docker compose --profile test run --rm -e TEST_DATABASE_URL=postgresql+asyncpg://USER:PASS@postgres:5432/giveaway_test tests

# Lokal Python muhitida
pip install -r backend/requirements-dev.txt && pytest
```

| To'plam | Nimani tekshiradi |
|---|---|
| `tests/unit/` (77 ta) | telefon validatsiyasi, Telegram initData (HMAC, muddat, soxtalashtirish), konkurs holat mashinasi va vaqt zonalari, da'vogarlik, referal qoidalari (o'zini taklif qilish, takror, sikl, kod manipulyatsiyasi), referal hayot sikli, ism validatsiyasi, g'olib algoritmi (unikal, faqat da'vogarlar, deterministik audit, tekis taqsimot), parollar, JWT, imzolangan media URL, rollar, shablonlar |
| `tests/integration/test_referral_flow.py` | to'liq bot oqimi (bazada): idempotent ro'yxatdan o'tish, kanal tekshiruvi, referalni faqat to'liq ro'yxatdan keyin hisoblash, faollashtirish, o'chirish va tiklash (tarix bilan), da'vogarlikni qayta hisoblash, bloklash, telefon qoidalari, yakunlangan konkursda muzlatish, ko'p konkurslar, **12 ta parallel ro'yxatdan o'tish**, parallel `/start` |
| `tests/integration/test_contests_and_draws.py` | avtomatik holat o'zgarishi, qo'lda amallar, a'zolik monitoringi sikli, g'olib aniqlash (faqat da'vogarlar, bloklangan chiqarib tashlanadi, takroriy tanlov taqiqlangan, audit) |
| `tests/integration/test_api.py` | login, Web App auth, rollar (moderator telefonni ko'rmaydi va g'olib aniqlay olmaydi), validatsiya (400/422), CRUD, eksport (CSV/XLSX/PDF), draw endpointlari, oxirgi super adminni himoyalash, health |

## 5. Loyiha tuzilmasi

```
giveaway-platform/
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI routerlar, deps (auth/RBAC), serializerlar
│   │   ├── core/           # config, database, JWT, parollar, initData, rate-limit, logging
│   │   ├── models/         # SQLAlchemy modellari
│   │   ├── schemas/        # Pydantic sxemalar
│   │   ├── services/       # biznes mantiq: referral, draw, contest, stats, export, xabarlar
│   │   ├── tasks/          # worker / scheduler (APScheduler)
│   │   ├── scripts/        # create_admin
│   │   └── main.py
│   ├── alembic/            # migratsiyalar
│   └── requirements*.txt
├── bot/                    # aiogram 3: handlers, keyboards, middlewares, services, states
├── frontend/               # React + TS + Vite + Tailwind (admin panel va /webapp)
├── nginx/                  # reverse proxy (TLS shabloni + lokal konfiguratsiya)
├── scripts/                # TLS sertifikat, backup, restore, admin yaratish
├── tests/                  # pytest: unit + integration
├── docs/API.md
├── Dockerfile              # Python servislar (runtime + test target)
├── docker-compose.yml      # postgres, redis, migrate, api, bot, worker, scheduler, frontend, nginx, certbot
├── docker-compose.local.yml
├── .env.example
├── DEPLOYMENT.md
└── README.md
```

## 6. Muhit o'zgaruvchilari

Barchasi `.env.example` faylida izohlari bilan berilgan. Eng muhimlari:

| O'zgaruvchi | Ma'nosi |
|---|---|
| `BOT_TOKEN`, `BOT_USERNAME` | @BotFather dan olingan token va bot nomi (`@` siz) |
| `SECRET_KEY` | JWT va media imzolari uchun kalit (≥32 belgi) |
| `DATABASE_URL`, `POSTGRES_*` | PostgreSQL ulanishi |
| `REDIS_URL`, `REDIS_PASSWORD` | Redis (rate-limit, taqsimlangan qulflar) |
| `DOMAIN`, `PUBLIC_BASE_URL`, `WEBAPP_URL` | domen, banner rasmlari uchun manzil, admin Web App manzili |
| `MEMBERSHIP_CHECK_*` | obuna monitoringi oralig'i, partiya hajmi, sekundiga so'rovlar |
| `INITIAL_ADMIN_*` | birinchi super admin (faqat birorta admin bo'lmaganda yaratiladi) |

## 7. Admin yaratish

1. **Avtomatik:** birinchi ishga tushishda `.env` dagi `INITIAL_ADMIN_USERNAME`, `INITIAL_ADMIN_PASSWORD` va `INITIAL_ADMIN_TELEGRAM_ID` ishlatiladi. Shundan keyin parolni `.env` dan o'chirib qo'ying.
2. **CLI orqali:** `./scripts/create-admin.sh boss 123456789 super_admin` (parol interaktiv so'raladi).
3. **Paneldan:** «Adminlar» bo'limi (faqat Super Admin uchun).

Web App orqali kirish uchun adminning **Telegram ID** si to'ldirilgan bo'lishi kerak. Keyin admin botga `/start` yuborsa, panelga kirish tugmasi chiqadi (referal havola orqali kirsa, oddiy ishtirokchi oqimi ochiladi).

| Rol | Huquqlar |
|---|---|
| Super Admin | hammasi |
| Admin | adminlarni va tizim sozlamalarini boshqarishdan tashqari hammasi |
| Moderator | faqat ko'rish (telefonlar yashirilgan, g'olib aniqlay olmaydi, eksport qila olmaydi) |

## 8. Xavfsizlik

* initData HMAC (`WebAppData`) bilan tekshiriladi: `auth_date` muddati, kelajakdagi sana va takroriy maydonlar rad etiladi. Admin huquqi faqat bazadagi `telegram_id` bo'yicha beriladi.
* JWT tokenda `token_version` bor: parol, rol yoki faollik o'zgarsa eski tokenlar bekor bo'ladi. Rol har so'rovda bazadan o'qiladi.
* PBKDF2-SHA256 (600k iteratsiya). Login vaqti foydalanuvchi mavjud yoki yo'qligini oshkor qilmaydi.
* Rate limiting ikki joyda: Nginx (`limit_req`) va ilova (Redis). Login uchun alohida, qattiqroq limit qo'yilgan.
* SQLAlchemy faqat parametrlangan so'rovlar yuboradi. Bot xabarlaridagi qiymatlar HTML-escape qilinadi, React esa XSS dan avtomatik himoyalaydi. CSV/Excel formula injection'dan himoya qo'shilgan.
* Bot tokeni frontendga hech qachon chiqmaydi: avatarlar `/api/media/avatar` orqali HMAC-imzolangan va muddatli URL bilan proksi qilinadi.
* Nginx: HSTS, CSP (`frame-ancestors` faqat Telegram uchun), `nosniff`. Yuklangan rasmlar magic-bytes bo'yicha tekshiriladi.

## 9. Cheklovlar va tavsiyalar

* **Telegram API cheklovi:** `getChatMember` uchun amalda sekundiga taxminan 30 so'rov. 100 000 ishtirokchi va 3 kanalda to'liq aylanish `MEMBERSHIP_CHECK_RPS=20` bilan taxminan 4 soat oladi. Shuning uchun botni har bir kanalga **admin** qiling: `chat_member` yangilanishlari chiqishlarni darhol yetkazadi, periodik tekshiruv esa zaxira vazifasini bajaradi.
* Yopiq kanal uchun `chat_id` (−100…) va taklif havolasini kiriting. Bot admin bo'lgach, paneldagi «Tekshirish» tugmasi `chat_id` ni avtomatik aniqlaydi.
* Bot standart holatda **polling** rejimida ishlaydi (VPS uchun eng ishonchli variant). Webhook kerak bo'lmaydi.
* Bitta konkursda faqat bitta g'olib tanlovi o'tkaziladi. Tanlov faqat yakunlangan konkursda ishlaydi va yakunlangach g'oliblik shartlarini o'zgartirib bo'lmaydi. Natija o'zgarmaydi: bu manipulyatsiyaga qarshi atayin qo'yilgan cheklov.
