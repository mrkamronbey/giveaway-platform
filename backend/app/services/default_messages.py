"""Default (fallback) bot messages. Every key can be overridden per contest or
globally from the admin dashboard (table ``bot_messages``)."""
from __future__ import annotations

DEFAULT_MESSAGES: dict[str, dict[str, str]] = {
    "welcome": {
        "title": "Xush kelibsiz xabari (kanallar ro'yxati bilan)",
        "text": (
            "Assalomu alaykum, {first_name}! 👋\n\n"
            "<b>{contest_title}</b> konkursimizda qatnashish uchun quyidagi kanallarga obuna bo'ling, "
            "so'ng <b>«Obunani tekshirish»</b> tugmasini bosing."
        ),
    },
    "button_subscribe_channel": {"title": "Kanal tugmasi", "text": "➕ {channel_title}"},
    "button_check_subscription": {"title": "Obunani tekshirish tugmasi", "text": "✅ Obunani tekshirish"},
    "not_subscribed": {
        "title": "Obuna to'liq emas",
        "text": "❗ Siz hali quyidagi kanallarga obuna bo'lmagansiz:\n\n{missing_channels}\n\nObuna bo'lib, qaytadan tekshiring.",
    },
    "subscription_ok": {"title": "Obuna tasdiqlandi", "text": "✅ Obuna tasdiqlandi! Endi ro'yxatdan o'tamiz."},
    "ask_full_name": {"title": "Ism-familiya so'rash", "text": "✍️ Ism va familiyangizni kiriting:"},
    "invalid_full_name": {
        "title": "Ism-familiya noto'g'ri",
        "text": "⚠️ Iltimos, ism va familiyangizni to'liq va faqat harflar bilan kiriting. Masalan: <i>Alisher Navoiy</i>",
    },
    "ask_phone": {
        "title": "Telefon so'rash",
        "text": "📱 Telefon raqamingizni <b>+998 90 123 45 67</b> formatida kiriting yoki pastdagi tugma orqali ulashing.",
    },
    "button_share_contact": {"title": "Kontakt ulashish tugmasi", "text": "📱 Kontaktni ulashish"},
    "invalid_phone": {
        "title": "Telefon noto'g'ri",
        "text": "⚠️ Telefon raqami noto'g'ri. Iltimos, <b>+998901234567</b> formatida kiriting.",
    },
    "foreign_contact": {
        "title": "Boshqa odamning kontakti",
        "text": "⚠️ Iltimos, faqat o'zingizning kontaktingizni ulashing (pastdagi tugma orqali).",
    },
    "phone_taken": {
        "title": "Telefon band",
        "text": "⚠️ Bu telefon raqami bilan konkursda boshqa ishtirokchi allaqachon ro'yxatdan o'tgan.",
    },
    "registration_complete": {
        "title": "Ro'yxatdan o'tish yakunlandi",
        "text": (
            "🎉 Tabriklaymiz, {full_name}! Siz konkurs ishtirokchisiga aylandingiz!\n\n"
            "Endi do'stlaringizni taklif qilib, sovrinlar sohibiga aylanish imkoniyatini qo'lga kiriting."
        ),
    },
    "referral_invite": {
        "title": "Taklif havolasi xabari (2-3 soniyadan keyin)",
        "text": (
            "🏆 G'olib bo'lish imkoniyatiga ega bo'lish uchun kamida <b>{minimum_referrals}</b> ta haqiqiy "
            "do'stingizni taklif qiling!\n\nSizning taklif havolangiz:\n\n{referral_link}"
        ),
    },
    "button_share": {"title": "Do'stga yuborish tugmasi", "text": "📨 Do'stingizga yuborish"},
    "button_my_results": {"title": "Mening natijam tugmasi", "text": "📊 Mening natijam"},
    "button_my_link": {"title": "Havolam tugmasi", "text": "🔗 Taklif havolam"},
    "button_rules": {"title": "Qoidalar tugmasi", "text": "📜 Qoidalar"},
    "share_text": {
        "title": "Do'stlarga yuboriladigan taklif matni",
        "text": "🎁 Men ushbu konkursda qatnashyapman! Siz ham qatnashing va ajoyib sovrinlarni yutib oling:",
    },
    "my_results": {
        "title": "Mening natijam",
        "text": (
            "📊 <b>Sizning natijangiz</b> — {contest_title}\n\n"
            "👥 Jami taklif qilinganlar: <b>{total_invited}</b>\n"
            "✅ Haqiqiy takliflar: <b>{valid_referrals}</b>\n"
            "🎯 Kerakli minimum: <b>{minimum_referrals}</b>\n"
            "⏳ Yana kerak: <b>{remaining_referrals}</b>\n"
            "🏅 Holat: {eligibility_status}\n\n"
            "🔗 Havolangiz:\n{referral_link}"
        ),
    },
    "eligible_yes": {"title": "Holat: da'vogar", "text": "✅ Siz g'oliblikka da'vogarsiz!"},
    "eligible_no": {"title": "Holat: hali emas", "text": "⏳ Hali g'oliblikka da'vogar emassiz"},
    "my_link": {
        "title": "Taklif havolasi (/link)",
        "text": "🔗 Sizning shaxsiy taklif havolangiz:\n\n{referral_link}",
    },
    "referral_added": {
        "title": "Taklif qo'shildi (taklif qiluvchiga)",
        "text": (
            "🎉 Ajoyib! Sizning taklif havolangiz orqali yana 1 ta do'stingiz ro'yxatdan o'tdi!\n\n"
            "✅ Haqiqiy takliflar: <b>{valid_referrals}</b>\n"
            "🏆 G'olib bo'lish uchun yana <b>{remaining_referrals}</b> ta do'st taklif qilishingiz kerak."
        ),
    },
    "referral_goal_reached": {
        "title": "Minimal taklifga yetildi",
        "text": (
            "🏆 Tabriklaymiz! Siz <b>{valid_referrals}</b> ta haqiqiy do'st taklif qildingiz va "
            "g'oliblikka da'vogarlar ro'yxatiga kirdingiz!"
        ),
    },
    "referral_cancelled": {
        "title": "Taklif bekor qilindi",
        "text": (
            "⚠️ Sizning taklif havolangiz orqali qo'shilgan do'stingiz majburiy kanallardan chiqib ketdi.\n\n"
            "Hisobingizdan 1 ta taklif bekor qilindi. Haqiqiy takliflar: <b>{valid_referrals}</b>"
        ),
    },
    "referral_restored": {
        "title": "Taklif tiklandi",
        "text": "♻️ Do'stingiz kanallarga qayta obuna bo'ldi — 1 ta taklif tiklandi. Haqiqiy takliflar: <b>{valid_referrals}</b>",
    },
    "self_unsubscribed": {
        "title": "Ishtirokchi o'zi kanaldan chiqdi",
        "text": "⚠️ Siz majburiy kanallardan biridan chiqib ketdingiz. Konkursda qatnashishni davom ettirish uchun qayta obuna bo'ling va /start bosing.",
    },
    "already_registered": {
        "title": "Allaqachon ro'yxatdan o'tgan",
        "text": "✅ Siz allaqachon <b>{contest_title}</b> ishtirokchisisiz. Quyidagi menyudan foydalaning.",
    },
    "help": {
        "title": "Yordam (/help)",
        "text": (
            "ℹ️ <b>Yordam</b>\n\n"
            "/start — Ro'yxatdan o'tish\n/status — Mening natijam\n/link — Taklif havolam\n"
            "/rules — Konkurs qoidalari\n/cancel — Joriy qadamni bekor qilish\n/help — Yordam"
        ),
    },
    "rules": {
        "title": "Qoidalar (/rules) — konkurs qoidalari matni bo'sh bo'lsa",
        "text": (
            "📜 <b>{contest_title} — qoidalar</b>\n\n"
            "1. Barcha majburiy kanallarga obuna bo'ling.\n"
            "2. Ism-familiya va telefon raqamingizni kiriting.\n"
            "3. Kamida {minimum_referrals} ta haqiqiy do'stingizni taklif qiling.\n"
            "4. Do'stingiz kanallardan chiqsa, taklif bekor qilinadi.\n"
            "5. G'oliblar konkurs yakunida tasodifiy tarzda aniqlanadi."
        ),
    },
    "cancelled": {
        "title": "Bekor qilindi (/cancel)",
        "text": "↩️ Joriy qadam bekor qilindi. Davom ettirish uchun /start bosing.",
    },
    "not_registered": {
        "title": "Hali ro'yxatdan o'tmagan",
        "text": "Siz hali ro'yxatdan o'tmagansiz. Boshlash uchun /start bosing.",
    },
    "no_active_contest": {"title": "Faol konkurs yo'q", "text": "😔 Hozircha faol konkurs mavjud emas. Keyinroq urinib ko'ring."},
    "contest_not_started": {
        "title": "Konkurs hali boshlanmagan",
        "text": "⏳ <b>{contest_title}</b> konkursi {start_at} da boshlanadi.\nBoshlanishiga: <b>{starts_in}</b> qoldi.",
    },
    "contest_paused": {"title": "Konkurs to'xtatilgan", "text": "⏸ Konkurs vaqtincha to'xtatilgan. Tez orada davom etadi."},
    "contest_finished": {
        "title": "Konkurs yakunlangan",
        "text": "🏁 <b>{contest_title}</b> konkursi yakunlandi. Yangi ro'yxatdan o'tish qabul qilinmaydi.",
    },
    "blocked": {"title": "Bloklangan foydalanuvchi", "text": "⛔ Sizning hisobingiz konkursda ishtirok etishdan chetlatilgan."},
    "use_buttons": {"title": "Noma'lum xabar", "text": "Iltimos, menyudagi tugmalardan foydalaning yoki /help bosing."},
    "too_many_requests": {"title": "Juda ko'p so'rov", "text": "⏳ Iltimos, biroz kuting."},
    "admin_panel": {"title": "Admin panel tugmasi xabari", "text": "🛠 Admin panelni ochish uchun quyidagi tugmani bosing."},
    "button_admin_panel": {"title": "Admin panel tugmasi", "text": "🛠 Admin panel"},
}


def default_text(key: str) -> str:
    entry = DEFAULT_MESSAGES.get(key)
    return entry["text"] if entry else key
