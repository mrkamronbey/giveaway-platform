"""Default (fallback) bot messages. Every key can be overridden per contest or
globally from the admin dashboard (table ``bot_messages``)."""
from __future__ import annotations

DEFAULT_MESSAGES: dict[str, dict[str, str]] = {
    "welcome": {
        "title": "Start: hali obuna bo'lmagan (kanallar ro'yxati bilan)",
        "text": (
            "Assalomu alaykum, hurmatli kitobxon!\n\n"
            "100+ ta kitob loyihasiga xush kelibsiz! ✨\n\n"
            "Loyihada qatnashish va g‘oliblik imkoniyatini qo‘lga kiritish uchun "
            "quyidagi kanallarga obuna bo‘ling 👇"
        ),
    },
    "welcome_subscribed": {
        "title": "Start: allaqachon obuna bo'lgan (ism so'raydi)",
        "text": (
            "Assalomu alaykum, hurmatli kitobxon!\n\n"
            "100+ ta kitob loyihasiga xush kelibsiz! ✨\n\n"
            "G'olib bo'lish imkoniyatiga ega bo'lish uchun ism va familiyangizni kiriting:\n\n"
            "Masalan: Aliyev Vali👇"
        ),
    },
    "button_subscribe_channel": {"title": "Kanal tugmasi", "text": "➕ {channel_title}"},
    "button_check_subscription": {"title": "Obunani tekshirish tugmasi", "text": "✅ Obunani tekshirish"},
    "not_subscribed": {
        "title": "Obuna to'liq emas",
        "text": "❗ Siz hali quyidagi kanallarga obuna bo'lmagansiz:\n\n{missing_channels}\n\nObuna bo'lib, qaytadan tekshiring.",
    },
    "subscription_ok": {
        "title": "Obuna tasdiqlandi (ism so'raydi)",
        "text": (
            "Baraka toping, obuna tasdiqlandi! ✅\n\n"
            "G'olib bo'lish imkoniyatiga ega bo'lish uchun ism va familiyangizni kiriting:\n\n"
            "Masalan: Aliyev Vali👇"
        ),
    },
    "ask_full_name": {"title": "Ism-familiya so'rash (qayta kiritishda)", "text": "✍️ Iltimos, ism va familiyangizni kiriting:"},
    "invalid_full_name": {
        "title": "Ism-familiya noto'g'ri",
        "text": "⚠️ Iltimos, ism va familiyangizni to'liq va faqat harflar bilan kiriting. Masalan: <i>Alisher Navoiy</i>",
    },
    "ask_phone": {
        "title": "Telefon so'rash",
        "text": "📱 Telefon raqamingizni pastdagi <b>tugma</b> orqali ulashing. Raqamni qo'lda yozish qabul qilinmaydi.",
    },
    "button_share_contact": {"title": "Kontakt ulashish tugmasi", "text": "📱 Kontaktni ulashish"},
    "invalid_phone": {
        "title": "Telefon noto'g'ri",
        "text": "⚠️ Telefon raqami noto'g'ri. Iltimos, o'z kontaktingizni pastdagi tugma orqali qayta ulashing.",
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
            "🎉 Tabriklaymiz, {full_name}! Siz muvaffaqiyatli ro'yxatdan o'tdingiz.\n\n"
            "🏆 G'olib bo'lish imkoniyatiga ega bo'lish uchun quyidagi shartlarni bajaring 👇"
        ),
    },
    "referral_invite": {
        "title": "Shartlar va taklif havolasi (2-3 soniyadan keyin va «Do'st taklif qilish» tugmasida)",
        "text": (
            "🎁 <b>{contest_title}</b>\n\n"
            "🎯 <b>Asosiy shart:</b> kamida <b>{minimum_referrals} ta</b> do'stingizni taklif qiling.\n\n"
            "<b>Qanday taklif qilinadi?</b>\n"
            "1️⃣ Pastdagi «Do'stingizga yuborish» tugmasini bosing yoki havolangizdan nusxa oling.\n"
            "2️⃣ Do'stingiz havola orqali botga kirib, <b>Start</b> bosadi.\n"
            "3️⃣ Barcha kanallarga obuna bo'ladi va ro'yxatdan to'liq o'tadi.\n"
            "4️⃣ Shundan so'ng u sizning hisobingizga <b>+1</b> bo'lib qo'shiladi.\n\n"
            "<b>Muhim:</b>\n"
            "• Do'stingiz kanallardan chiqib ketsa, taklif bekor qilinadi.\n"
            "• O'zingiz ham oxirigacha kanallarga obuna bo'lib turing.\n"
            "• Shartni bajarganlar orasidan g'oliblar tasodifiy aniqlanadi.\n\n"
            "📊 Natijangiz: <b>{valid_referrals} / {minimum_referrals}</b>\n\n"
            "🔗 <b>Sizning taklif havolangiz</b> (nusxa olish uchun ustiga bosing):\n"
            "<code>{referral_link}</code>"
        ),
    },
    "button_help": {"title": "Yordam tugmasi", "text": "ℹ️ Yordam"},
    "button_edit_name": {"title": "Ismni qayta kiritish tugmasi", "text": "⬅️ Ismni o'zgartirish"},
    "button_share": {"title": "Do'stga yuborish tugmasi", "text": "📨 Do'stingizga yuborish"},
    "button_invite": {"title": "Menyu: do'st taklif qilish", "text": "👥 Do'st taklif qilish"},
    "button_rating": {"title": "Menyu: umumiy reyting", "text": "🏆 Umumiy reyting"},
    "rating": {
        "title": "Umumiy reyting (20 tadan, sahifalab)",
        "text": (
            "🏆 <b>{contest_title}</b>\n\n"
            "<b>Ishtirokchilar reytingi</b> (jami: {rating_total})\n\n"
            "{rating_rows}\n\n"
            "Sizning natijangiz: <b>{valid_referrals} 🪙</b>\n"
            "Sizning o'rningiz: <b>{my_rank}</b>"
        ),
    },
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
        "title": "Taklif havolasi (eski menyu tugmasi)",
        "text": "🔗 Sizning shaxsiy taklif havolangiz:\n\n<code>{referral_link}</code>",
    },
    "referral_added": {
        "title": "Taklif qo'shildi (minimal songa yetguncha)",
        "text": (
            "🎉 Ajoyib! Sizning taklif havolangiz orqali yana 1 ta do'stingiz ro'yxatdan o'tdi!\n\n"
            "✅ Umumiy takliflar soni: <b>{valid_referrals}</b>\n"
            "🏆 G'olib bo'lish uchun yana <b>{remaining_referrals}</b> ta do'st taklif qilishingiz kerak."
        ),
    },
    "referral_added_done": {
        "title": "Taklif qo'shildi (minimal songa yetgan bo'lsa)",
        "text": (
            "🎉 Ajoyib! Sizning taklif havolangiz orqali yana 1 ta do'stingiz ro'yxatdan o'tdi!\n\n"
            "✅ Umumiy takliflar soni: <b>{valid_referrals}</b>\n"
            "{eligibility_status}"
        ),
    },
    "referral_goal_reached": {
        "title": "Minimal taklifga yetildi",
        "text": (
            "🏆 Tabriklaymiz! Siz <b>{valid_referrals}</b> ta do'st taklif qildingiz va "
            "g'oliblikka da'vogarlar ro'yxatiga kirdingiz!"
        ),
    },
    "referral_cancelled": {
        "title": "Taklif bekor qilindi",
        "text": (
            "⚠️ Siz taklif qilgan <b>{invited_name}</b> majburiy kanaldan chiqib ketdi.\n\n"
            "➖ Hisobingizdan <b>1 ta taklif ayrildi</b>.\n"
            "✅ Umumiy takliflar soni: <b>{valid_referrals}</b> / {minimum_referrals}\n\n"
            "{eligibility_status}"
        ),
    },
    "referral_restored": {
        "title": "Taklif tiklandi",
        "text": "♻️ Do'stingiz kanallarga qayta obuna bo'ldi — 1 ta taklif tiklandi. Umumiy takliflar soni: <b>{valid_referrals}</b>",
    },
    "self_unsubscribed": {
        "title": "Ishtirokchi o'zi kanaldan chiqdi",
        "text": (
            "⚠️ Siz majburiy kanaldan chiqib ketdingiz:\n\n"
            "{missing_channels}\n\n"
            "Konkursda qatnashishni davom ettirish uchun qayta obuna bo'ling va pastdagi tekshirish tugmasini bosing 👇"
        ),
    },
    "subscription_restored": {
        "title": "Kanalga qaytib, obunani tekshirganda",
        "text": "🎉 Baraka toping, obunangiz tiklandi! Siz yana ishtirokchisiz.",
    },
    "already_registered": {
        "title": "Allaqachon ro'yxatdan o'tgan",
        "text": "✅ Siz allaqachon <b>{contest_title}</b> ishtirokchisisiz. Quyidagi menyudan foydalaning.",
    },
    "help": {
        "title": "Yordam",
        "text": (
            "ℹ️ <b>Yordam</b>\n\n"
            "1. Kanallarga obuna bo'lib, «Obunani tekshirish» tugmasini bosing.\n"
            "2. Ism-familiyangizni yozing va kontaktingizni tugma orqali ulashing.\n"
            "3. «Do'st taklif qilish» tugmasi orqali havolangizni do'stlaringizga yuboring.\n"
            "4. «Umumiy reyting» tugmasida natijangizni kuzating.\n\n"
            "Tugmalar ko'rinmasa, /start bosing."
        ),
    },
    "rules": {
        "title": "Qoidalar — konkurs qoidalari matni bo'sh bo'lsa",
        "text": (
            "📜 <b>{contest_title} — qoidalar</b>\n\n"
            "1. Barcha majburiy kanallarga obuna bo'ling.\n"
            "2. Ism-familiya va telefon raqamingizni kiriting.\n"
            "3. Kamida {minimum_referrals} ta haqiqiy do'stingizni taklif qiling.\n"
            "4. Do'stingiz kanallardan chiqsa, taklif bekor qilinadi.\n"
            "5. G'oliblar konkurs yakunida tasodifiy tarzda aniqlanadi."
        ),
    },
    "winner_congrats": {
        "title": "G'olibga tabrik («Tabriklash» tugmasi, admin o'zi yuboradi)",
        "text": (
            "Assalomu alaykum, {full_name}! 🎉\n\n"
            "Sizni chin dildan tabriklaymiz! Siz «{contest_title}» g'olibi bo'ldingiz. 🏆\n\n"
            "Sovg'angizni topshirishimiz uchun shu xabarga javob yozing."
        ),
    },
    "winner_notify": {
        "title": "G'olibga xabar (bot avtomatik yuboradi)",
        "text": (
            "🎉 <b>Tabriklaymiz, {full_name}!</b>\n\n"
            "Sizda ajoyib xushxabar bor: siz «{contest_title}» loyihasida <b>{winner_position}-g'olib</b> bo'ldingiz! 🏆\n\n"
            "Ishtirokingiz va ishonchingiz uchun chin dildan rahmat. 🤍\n\n"
            "🎁 Sovg'angizni olish uchun pastdagi tugmani bosing 👇"
        ),
    },
    "button_claim_prize": {"title": "G'olib: sovg'ani olish tugmasi", "text": "🎁 Sovg'amni olish"},
    "winner_claim": {
        "title": "G'olib yozadigan tayyor xabar («Sovg'amni olish» tugmasi)",
        "text": (
            "Assalomu alaykum! 😊\n\n"
            "Men «{contest_title}» loyihasida {winner_position}-g'olib bo'lgan edim. Bu xushxabardan juda xursand bo'ldim, "
            "sizlarga chin dildan rahmat! 🤍\n\n"
            "Sovg'amni olmoqchiman. Qanday olsam bo'ladi?\n\n"
            "Ismim: {full_name}"
        ),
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
    "use_buttons": {"title": "Noma'lum xabar", "text": "Iltimos, menyudagi tugmalardan foydalaning. Tugmalar ko'rinmasa, /start bosing."},
    "too_many_requests": {"title": "Juda ko'p so'rov", "text": "⏳ Iltimos, biroz kuting."},
    "admin_panel": {"title": "Admin panel tugmasi xabari", "text": "👋 Assalomu alaykum, {first_name}!\n\n🛠 <b>Admin panelga kirish</b> uchun quyidagi tugmani bosing."},
    "button_admin_channels": {"title": "Admin: majburiy kanallar tugmasi", "text": "📢 Majburiy kanallar"},
    "button_admin_panel": {"title": "Admin panel tugmasi", "text": "🛠 Admin panelga kirish"},
}


def default_text(key: str) -> str:
    entry = DEFAULT_MESSAGES.get(key)
    return entry["text"] if entry else key
