# REST API

Interaktiv hujjat (OpenAPI/Swagger): **`/api/docs`**, ReDoc: `/api/redoc`, sxema: `/api/openapi.json`.

Autentifikatsiya: `Authorization: Bearer <JWT>`. Xatolar `{"detail": "..."}` ko'rinishida qaytadi. Kodlar: 400 (biznes qoida), 401 (token), 403 (ruxsat), 404, 409 (konflikt), 413, 422 (validatsiya), 429 (rate-limit). Ro'yxat endpointlari `{items, total, page, page_size}` qaytaradi (`page`, `page_size` ≤ 200).

| Metod | Yo'l | Ruxsat | Tavsif |
|---|---|---|---|
| POST | `/api/auth/login` | — | Login va parol → JWT |
| POST | `/api/auth/telegram-webapp` | — | `{init_data}` → JWT (faqat adminlar) |
| GET | `/api/auth/me` | auth | Joriy admin profili |
| POST | `/api/auth/change-password` | auth | Parolni almashtirish (boshqa sessiyalar bekor bo'ladi) |
| GET | `/api/contests` | contests.read | Konkurslar (`status_filter`, `include_archived`) |
| POST | `/api/contests` | contests.write | Yaratish (vaqt zonasiz sana konkurs vaqt zonasida talqin qilinadi) |
| GET/PATCH/DELETE | `/api/contests/{id}` | read / write | Ko'rish, tahrirlash, arxivlash (soft delete) |
| POST | `/api/contests/{id}/actions/{publish\|start\|pause\|resume\|end\|cancel}` | contests.write | Holatni qo'lda o'zgartirish |
| POST | `/api/contests/{id}/banner` | contests.write | Banner yuklash (multipart `file`) |
| GET | `/api/contests/{id}/channels` | contests.read | Kanallar |
| GET | `/api/contests/{id}/channels/active` | contests.read | Faol kanallar |
| POST | `/api/contests/{id}/channels` | channels.write | Kanal qo'shish |
| POST | `/api/contests/{id}/channels/connect` | channels.write | `{ref}`: @username yoki havola, qolganini Telegramdan oladi |
| GET | `/api/contests/{id}/channels/bot-link` | channels.write | Botda kanal qo'shish havolasi |
| POST | `/api/contests/{id}/channels/reorder` | channels.write | `{ids:[...]}` tartib |
| PATCH/DELETE | `/api/channels/{id}` | channels.write | Tahrirlash / o'chirish |
| POST | `/api/channels/{id}/verify` | channels.write | Bot kanalda adminmi? |
| GET | `/api/contests/{id}/participants` | participants.read | `q, eligible, registered, subscribed, blocked, date_from, date_to, sort, order` |
| GET | `/api/contests/{id}/participants/stats` | stats.read | Qisqa statistika |
| GET | `/api/contests/{id}/participants/export?format=csv\|xlsx` | export | Eksport (filtrlar bilan) |
| GET | `/api/participants/{id}` | participants.read | Batafsil ma'lumot, kim taklif qilgan, kimlarni taklif qilgan |
| POST | `/api/participants/{id}/block` | participants.write | `{blocked, reason}` |
| GET | `/api/contests/{id}/referrals` | referrals.read | `status, inviter_id, q` |
| GET | `/api/contests/{id}/referrals/stats` | referrals.read | Holatlar bo'yicha soni, top taklif qiluvchilar |
| GET | `/api/referrals/{id}/history` | referrals.read | Holat tarixi |
| POST | `/api/participants/{id}/contact` | participants.read | Adminning bot chatiga ishtirokchi profili havolasini yuborish |
| GET | `/api/contests/{id}/eligible` | winners.read | Da'vogarlar soni (draw bilan bir xil so'rov) |
| GET | `/api/contests/{id}/leaderboard` | winners.read | Reyting |
| GET | `/api/contests/{id}/draw-pool` | winners.read | Animatsiya uchun tasodifiy namunalar (natijaga ta'sir qilmaydi) |
| POST | `/api/contests/{id}/draws` | winners.draw | `{winners_count}` → g'oliblarni aniqlash va saqlash (faqat FINISHED konkursda; 409 — allaqachon o'tkazilgan) |
| POST | `/api/contests/{id}/draws/next` | winners.draw | `{position}` → bitta g'olib. Bloklangan yoki majburiy kanalda bo'lmagan nomzod (Telegram'dan jonli tekshiriladi) o'tkazib yuboriladi va `skipped` ga yoziladi; tekshirib bo'lmasa 400, hech narsa saqlanmaydi |
| GET | `/api/contests/{id}/draws` | winners.read | Tanlovlar |
| GET | `/api/draws/{id}` | winners.read | Natija |
| POST | `/api/draws/{id}/confirm` | winners.draw | Tasdiqlash |
| POST | `/api/draws/{id}/winners/{participant_id}/notify` | winners.draw | Yetib bormagan g'olib xabarini qayta navbatga qo'yish (409 — yuborilgan yoki navbatda) |
| GET | `/api/draws/{id}/verify` | winners.read | Natijani urug' va snapshot orqali qayta hisoblash |
| GET | `/api/draws/{id}/export?format=csv\|pdf` | export | G'oliblar ro'yxati |
| GET | `/api/dashboard` | stats.read | Umumiy ko'rsatkichlar |
| GET | `/api/contests/{id}/analytics/summary` | stats.read | Asosiy ko'rsatkichlar |
| GET | `/api/contests/{id}/analytics/registrations?days=` | stats.read | Kunlik ro'yxatdan o'tishlar |
| GET | `/api/contests/{id}/analytics/referrals?days=` | stats.read | Kunlik haqiqiy referallar |
| GET | `/api/contests/{id}/analytics/eligibility` | stats.read | Taqsimot |
| GET | `/api/contests/{id}/analytics/stream` | stats.read | SSE: har 5 soniyada summary (token faqat `Authorization` sarlavhasida) |
| GET | `/api/messages?contest_id=` | contests.read | Bot xabarlari (standart, global, konkursga xos) |
| PUT | `/api/messages` | messages.write | `{contest_id\|null, key, language, text}` |
| DELETE | `/api/messages/{id}` | messages.write | Standart matnga qaytarish |
| GET | `/api/messages/variables` | auth | O'zgaruvchilar ro'yxati |
| POST | `/api/messages/preview` | auth | Namuna ma'lumotlar bilan ko'rinish |
| GET/POST | `/api/admins` | admins.manage | Adminlar |
| PATCH | `/api/admins/{id}` | admins.manage | Tahrirlash (oxirgi super admin himoyalangan) |
| GET | `/api/admins/roles` | auth | Rollar |
| GET | `/api/settings` | auth | Tizim sozlamalari |
| PUT | `/api/settings/{key}` | settings.write | `{value}` |
| GET | `/api/logs` | logs.read | Faoliyat jurnali (`action` prefiksi, `admin_id`, `entity_type`) |
| GET | `/api/media/avatar/{telegram_id}?exp=&sig=` | imzo | Profil rasmi proksisi |
| GET | `/api/health` | — | DB va Redis holati |

## Bot xabarlaridagi o'zgaruvchilar

`{first_name} {full_name} {username} {referral_link} {valid_referrals} {total_invited} {remaining_referrals} {minimum_referrals} {total_participants} {eligibility_status} {contest_title} {start_at} {end_at} {starts_in} {missing_channels} {invited_name} {channel_title}`

## Misol

```bash
TOKEN=$(curl -s https://DOMAIN/api/auth/login -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"..."}' | jq -r .access_token)
curl -s -H "Authorization: Bearer $TOKEN" "https://DOMAIN/api/contests/1/participants?eligible=true&page_size=50"
```
