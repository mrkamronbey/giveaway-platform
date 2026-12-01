"""Bot handlers driven through a real aiogram Dispatcher.

Telegram is replaced by an in-memory ``BaseSession`` that records every API
method the handlers call. aiogram still builds and validates each method
object, applies routers, filters and middlewares exactly like in production.
"""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from itertools import count

import pytest

pytest.importorskip("aiogram")

from aiogram import Bot  # noqa: E402
from aiogram.client.default import DefaultBotProperties  # noqa: E402
from aiogram.client.session.base import BaseSession  # noqa: E402
from aiogram.enums import ParseMode  # noqa: E402
from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError, TelegramServerError  # noqa: E402
from aiogram.methods import (  # noqa: E402
    AnswerCallbackQuery,
    EditMessageReplyMarkup,
    EditMessageText,
    GetChatMember,
    SendMessage,
    SendPhoto,
    SetChatMenuButton,
)
from aiogram.types import (  # noqa: E402
    CallbackQuery,
    Chat,
    ChatMemberLeft,
    ChatMemberMember,
    ChatMemberUpdated,
    Contact,
    InaccessibleMessage,
    InlineKeyboardMarkup,
    Message,
    ReplyKeyboardMarkup,
    Update,
)
from aiogram.types import User as TgUser  # noqa: E402

import bot.main as bot_main  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.models import ContestParticipant, Referral, ReferralStatus, StepName  # noqa: E402
from app.services.settings_service import set_setting  # noqa: E402
from bot.handlers import flow  # noqa: E402
from bot.middlewares import ThrottlingMiddleware  # noqa: E402
from tests.integration.conftest import CHATS, create_contest  # noqa: E402
from tests.integration.test_api import make_admin  # noqa: E402


class FakeTelegramSession(BaseSession):
    """Answers Bot API calls locally and records them."""

    def __init__(self) -> None:
        super().__init__()
        self.calls: list = []
        self.members: set[tuple[str, int]] = set()
        self.aliases: dict[str, str] = {}  # numeric chat id -> "@username"
        self._ids = count(1000)

    async def close(self) -> None:  # pragma: no cover - nothing to close
        pass

    async def stream_content(self, *args, **kwargs):  # pragma: no cover - unused
        yield b""

    def _message(self, chat_id, text=None) -> Message:
        return Message(
            message_id=next(self._ids), date=datetime.now(UTC),
            chat=Chat(id=int(chat_id) if str(chat_id).lstrip("-").isdigit() else 0, type="private"), text=text,
        )

    async def make_request(self, bot, method, timeout=None):
        self.calls.append(method)
        if isinstance(method, GetChatMember):
            user = TgUser(id=method.user_id, is_bot=False, first_name="x")
            chat = self.aliases.get(str(method.chat_id), str(method.chat_id))
            if (chat, method.user_id) in self.members:
                return ChatMemberMember(user=user)
            return ChatMemberLeft(user=user)
        if isinstance(method, SendMessage | EditMessageText):
            return self._message(method.chat_id, method.text)
        if isinstance(method, SendPhoto | EditMessageReplyMarkup):
            return self._message(getattr(method, "chat_id", 0))
        return True

    # helpers for assertions
    def sent(self, chat_id: int) -> list[SendMessage]:
        return [m for m in self.calls if isinstance(m, SendMessage) and m.chat_id == chat_id]

    def last_text(self, chat_id: int) -> str:
        return self.sent(chat_id)[-1].text

    def clear(self) -> None:
        self.calls.clear()


WELCOME = (
    "Assalomu alaykum, hurmatli kitobxon!\n\n100+ ta kitob loyihasiga xush kelibsiz! ✨\n\n"
    "Loyihada qatnashish va g‘oliblik imkoniyatini qo‘lga kiritish uchun quyidagi kanallarga obuna bo‘ling 👇"
)
ASK_NAME = "G'olib bo'lish imkoniyatiga ega bo'lish uchun ism va familiyangizni kiriting:\n\nMasalan: Aliyev Vali👇"
CONFIRMED = f"Baraka toping, obuna tasdiqlandi! ✅\n\n{ASK_NAME}"
WELCOME_SUBSCRIBED = f"Assalomu alaykum, hurmatli kitobxon!\n\n100+ ta kitob loyihasiga xush kelibsiz! ✨\n\n{ASK_NAME}"

MENU = ["👥 Do'st taklif qilish", "🏆 Umumiy reyting"]

_DISPATCHER = None


def _dispatcher():
    """aiogram routers are module-level singletons and can be attached only once."""
    global _DISPATCHER
    if _DISPATCHER is None:
        original = bot_main.ThrottlingMiddleware
        bot_main.ThrottlingMiddleware = lambda rate: ThrottlingMiddleware(0)  # no throttling between scripted updates
        try:
            _DISPATCHER = bot_main.build_dispatcher()
        finally:
            bot_main.ThrottlingMiddleware = original
    return _DISPATCHER


@pytest.fixture
def tg():
    session = FakeTelegramSession()
    bot = Bot("42:TEST-TOKEN", session=session, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = _dispatcher()
    _ids = count(1)

    def user(uid: int) -> TgUser:
        return TgUser(id=uid, is_bot=False, first_name=f"U{uid}", username=f"user{uid}", language_code="uz")

    def message(uid: int, text: str | None = None, contact: Contact | None = None) -> Message:
        return Message(
            message_id=next(_ids), date=datetime.now(UTC), chat=Chat(id=uid, type="private"),
            from_user=user(uid), text=text, contact=contact,
        )

    class Driver:
        def __init__(self) -> None:
            self.session = session
            self.bot = bot

        async def feed(self, **kw) -> None:
            await dp.feed_update(bot, Update(update_id=next(_ids), **kw))
            # wait for the delayed referral_invite follow-up messages
            if flow._background:
                await asyncio.gather(*list(flow._background))

        async def text(self, uid: int, text: str) -> None:
            await self.feed(message=message(uid, text))

        async def contact(self, uid: int, phone: str, owner: int | None = None) -> None:
            c = Contact(phone_number=phone, first_name="x", user_id=owner if owner is not None else uid)
            await self.feed(message=message(uid, contact=c))

        async def callback(self, uid: int, data: str, inaccessible: bool = False) -> None:
            msg = InaccessibleMessage(chat=Chat(id=uid, type="private"), message_id=next(_ids)) if inaccessible else message(uid, "old")
            cq = CallbackQuery(id=str(next(_ids)), from_user=user(uid), chat_instance="ci", data=data, message=msg)
            await self.feed(callback_query=cq)

        async def channel_event(self, uid: int, chat: str, joined: bool) -> None:
            u = user(uid)
            chat_id = -1000000000001 - CHATS.index(chat)  # every channel has its own numeric id
            session.aliases[str(chat_id)] = chat
            old, new = (ChatMemberLeft(user=u), ChatMemberMember(user=u)) if joined else (ChatMemberMember(user=u), ChatMemberLeft(user=u))
            ev = ChatMemberUpdated(
                chat=Chat(id=chat_id, type="channel", username=chat.lstrip("@")), from_user=u,
                date=datetime.now(UTC), old_chat_member=old, new_chat_member=new,
            )
            await self.feed(chat_member=ev)

        def subscribe(self, uid: int) -> None:
            for chat in CHATS:
                session.members.add((chat, uid))

    return Driver()


async def _participant(tg_id: int) -> ContestParticipant:
    from sqlalchemy import select

    from app.models import User

    async with SessionLocal() as s:
        return await s.scalar(select(ContestParticipant).join(User).where(User.telegram_id == tg_id))


async def test_full_registration_flow_and_referrals(tg):
    async with SessionLocal() as s:
        await set_setting(s, "registration_followup_delay", 0)
        await s.commit()
    c = await create_contest(min_referrals=1)

    # /start → welcome with one button per channel + "check subscription"
    await tg.text(1, "/start")
    welcome = tg.session.sent(1)[-1]
    assert welcome.text == WELCOME
    kb = welcome.reply_markup
    assert isinstance(kb, InlineKeyboardMarkup)
    assert [b[0].url for b in kb.inline_keyboard[:2]] == ["https://t.me/chan_one", "https://t.me/chan_two"]
    assert kb.inline_keyboard[0][0].text == "➕ Kanal 1"
    assert len(kb.inline_keyboard) == 3  # two channels + check, nothing else
    assert [b.callback_data for b in kb.inline_keyboard[-1]] == [f"chk:{c.id}"]

    # not subscribed yet → the message is edited with the missing channels
    tg.session.clear()
    await tg.callback(1, f"chk:{c.id}")
    edits = [m for m in tg.session.calls if isinstance(m, EditMessageText)]
    assert edits and "Kanal 1" in edits[0].text and "Kanal 2" in edits[0].text
    assert any(isinstance(m, AnswerCallbackQuery) for m in tg.session.calls)
    assert (await _participant(1)).step == StepName.SUBSCRIBE

    # subscribed → asked for full name
    tg.subscribe(1)
    tg.session.clear()
    await tg.callback(1, f"chk:{c.id}")
    assert any(isinstance(m, EditMessageReplyMarkup) for m in tg.session.calls)
    (confirmed,) = tg.session.sent(1)  # one message: confirmation and the question together
    assert confirmed.text == CONFIRMED

    # invalid then valid name
    await tg.text(1, "a")
    assert "ism va familiyangizni to'liq" in tg.session.last_text(1)
    await tg.text(1, "Alisher Navoiy")
    ask_phone = tg.session.sent(1)[-1]
    assert "Telefon raqamingizni" in ask_phone.text
    assert isinstance(ask_phone.reply_markup, ReplyKeyboardMarkup) and ask_phone.reply_markup.keyboard[0][0].request_contact

    # someone else's contact is rejected; own contact completes registration
    await tg.contact(1, "+998901112233", owner=999)
    assert "faqat o'zingizning kontaktingizni" in tg.session.last_text(1)
    tg.session.clear()
    await tg.contact(1, "+998901112233")
    texts = [m.text for m in tg.session.sent(1)]
    assert len(texts) == 2  # registration_complete + delayed referral_invite
    done, invite = tg.session.sent(1)
    assert "muvaffaqiyatli ro'yxatdan o'tdingiz" in done.text
    assert [b.text for row in done.reply_markup.keyboard for b in row] == MENU
    assert "<b>1 ta</b>" in invite.text and "<code>https://t.me/" in invite.text
    assert [b.text for row in invite.reply_markup.inline_keyboard for b in row] == ["📨 Do'stingizga yuborish"]
    inviter = await _participant(1)
    assert inviter.registered_at is not None and inviter.phone == "+998901112233"
    assert f"https://t.me/{get_settings().BOT_USERNAME}?start={inviter.referral_code}" in texts[1]

    # friend joins through the referral link: no referral counted until fully registered
    tg.session.clear()
    await tg.text(2, f"/start {inviter.referral_code}")
    assert (await _participant(1)).valid_referrals_count == 0
    tg.subscribe(2)
    await tg.callback(2, f"chk:{c.id}")
    await tg.text(2, "Bobur Mirzo")
    # a typed number is refused and the share-contact button is shown again
    await tg.text(2, "+998902223344")
    friend = await _participant(2)
    assert friend.step == StepName.PHONE and friend.phone is None and friend.registered_at is None
    again = tg.session.sent(2)[-1]
    assert "qabul qilinmaydi" in again.text and again.reply_markup.keyboard[0][0].request_contact
    assert (await _participant(1)).valid_referrals_count == 0
    await tg.contact(2, "998902223344")  # Telegram sends contacts without "+"
    assert (await _participant(2)).phone == "+998902223344"
    inv = await _participant(1)
    assert inv.valid_referrals_count == 1 and inv.is_eligible
    to_inviter = [m.text for m in tg.session.sent(1)]
    assert any("Ajoyib" in t and "<b>1</b>" in t for t in to_inviter)  # referral_added
    assert any("Tabriklaymiz" in t for t in to_inviter)  # referral_goal_reached (min_referrals=1)
    assert any("Umumiy takliflar soni: <b>1</b>" in t for t in to_inviter)
    assert not any("aqiqiy" in t for t in to_inviter)

    # menu commands / buttons for a registered user
    for cmd in ("👥 Do'st taklif qilish", "🏆 Umumiy reyting", "📊 Mening natijam", "🔗 Taklif havolam", "📜 Qoidalar", "ℹ️ Yordam", "salom"):
        tg.session.clear()
        await tg.text(1, cmd)
        assert tg.session.sent(1), f"no reply to {cmd!r}"
    tg.session.clear()
    await tg.callback(1, f"res:{c.id}")
    assert tg.session.sent(1) and isinstance(tg.session.sent(1)[-1].reply_markup, InlineKeyboardMarkup)

    # friend leaves a channel (real-time chat_member update) → referral INACTIVE, both notified
    tg.session.clear()
    tg.session.members.discard((CHATS[0], 2))
    await tg.channel_event(2, CHATS[0], joined=False)
    async with SessionLocal() as s:
        from sqlalchemy import select

        ref = await s.scalar(select(Referral))
        assert ref.status == ReferralStatus.INACTIVE
    assert (await _participant(1)).valid_referrals_count == 0
    assert tg.session.sent(1) and tg.session.sent(2)
    assert "Umumiy takliflar soni: <b>0</b>" in tg.session.last_text(1)

    # ...and comes back → referral restored
    tg.session.members.add((CHATS[0], 2))
    await tg.channel_event(2, CHATS[0], joined=True)
    assert (await _participant(1)).valid_referrals_count == 1
    assert "Umumiy takliflar soni: <b>1</b>" in tg.session.last_text(1)


async def test_subscription_check_on_message_older_than_48h(tg):
    """Telegram sends InaccessibleMessage for old messages: it cannot be edited."""
    c = await create_contest()
    await tg.text(3, "/start")
    tg.session.clear()
    await tg.callback(3, f"chk:{c.id}", inaccessible=True)  # not subscribed yet
    assert "Kanal 1" in tg.session.last_text(3)
    assert not any(isinstance(m, EditMessageText) for m in tg.session.calls)
    tg.subscribe(3)
    await tg.callback(3, f"chk:{c.id}", inaccessible=True)
    assert tg.session.last_text(3) == CONFIRMED
    assert (await _participant(3)).step == StepName.FULL_NAME


async def test_start_when_already_subscribed(tg):
    await create_contest()
    tg.subscribe(1)
    await tg.text(1, "/start")
    assert [m.text for m in tg.session.sent(1)] == [WELCOME_SUBSCRIBED]
    await tg.text(1, "/start")  # pressed again before answering
    assert tg.session.last_text(1) == WELCOME_SUBSCRIBED
    await tg.text(1, "Aliyev Vali")
    assert (await _participant(1)).full_name == "Aliyev Vali"
    # the name is already known: /start continues with the contact, it is not asked again
    await tg.text(1, "/start")
    assert tg.session.sent(1)[-1].reply_markup.keyboard[0][0].request_contact


async def test_start_after_leaving_a_channel_shows_the_channels_again(tg):
    c = await create_contest()
    tg.subscribe(1)
    await tg.text(1, "/start")
    await tg.text(1, "Aliyev Vali")
    tg.session.members.discard((CHATS[0], 1))
    await tg.text(1, "/start")
    assert tg.session.last_text(1) == WELCOME
    tg.subscribe(1)
    tg.session.clear()
    await tg.callback(1, f"chk:{c.id}")
    (ask,) = tg.session.sent(1)  # the name is known, so only the contact is requested
    assert ask.reply_markup.keyboard[0][0].request_contact


async def test_subscribed_to_only_some_channels(tg):
    await create_contest()
    tg.session.members.add((CHATS[0], 1))
    await tg.text(1, "/start")
    assert tg.session.last_text(1) == WELCOME and (await _participant(1)).step == StepName.SUBSCRIBE


async def test_start_when_channels_cannot_be_checked(tg, monkeypatch):
    async def unknown(*_):
        return None

    monkeypatch.setattr(flow, "make_checker", lambda _bot: unknown)
    await create_contest()
    await tg.text(1, "/start")
    assert tg.session.last_text(1) == WELCOME and (await _participant(1)).step == StepName.SUBSCRIBE


async def test_start_without_channels_goes_straight_to_the_name(tg):
    await create_contest(channels=[])
    await tg.text(1, "/start")
    assert [m.text for m in tg.session.sent(1)] == [WELCOME_SUBSCRIBED]


async def test_greetings_carry_the_banner(tg, monkeypatch):
    from app.models import Contest

    monkeypatch.setattr(get_settings(), "PUBLIC_BASE_URL", "https://example.uz")
    c = await create_contest()
    async with SessionLocal() as s:
        (await s.get(Contest, c.id)).banner_url = "/media/banners/x.png"
        await s.commit()
    await tg.text(1, "/start")
    tg.subscribe(2)
    await tg.text(2, "/start")
    assert [m.caption for m in tg.session.calls if isinstance(m, SendPhoto)] == [WELCOME, WELCOME_SUBSCRIBED]


async def _registered_with_banner(tg, monkeypatch, *, banner="/media/banners/x.png", base="https://example.uz/", text=None):
    """Everything the user gets after sharing the contact, in order."""
    from app.models import BotMessage, Contest
    from app.services.message_service import invalidate_cache

    monkeypatch.setattr(get_settings(), "PUBLIC_BASE_URL", base)
    c = await create_contest(min_referrals=1)
    async with SessionLocal() as s:
        await set_setting(s, "registration_followup_delay", 0)
        (await s.get(Contest, c.id)).banner_url = banner
        if text is not None:
            s.add(BotMessage(contest_id=c.id, key="referral_invite", language="uz", text=text))
        await s.commit()
    invalidate_cache()
    tg.subscribe(1)
    await tg.text(1, "/start")
    await tg.text(1, "Alisher Navoiy")
    tg.session.clear()
    await tg.contact(1, "+998901112233")
    done, *rest = [m for m in tg.session.calls if isinstance(m, SendMessage | SendPhoto)]
    assert isinstance(done, SendMessage) and isinstance(done.reply_markup, ReplyKeyboardMarkup)
    assert all(m.chat_id == 1 for m in (done, *rest))
    return rest


def _has_share_button(method) -> bool:
    return [b.text for row in method.reply_markup.inline_keyboard for b in row] == ["📨 Do'stingizga yuborish"]


async def test_conditions_come_under_the_banner(tg, monkeypatch):
    (photo,) = await _registered_with_banner(tg, monkeypatch)
    assert isinstance(photo, SendPhoto) and photo.photo == "https://example.uz/media/banners/x.png"
    assert "<b>1 ta</b>" in photo.caption and "<code>https://t.me/" in photo.caption and _has_share_button(photo)


@pytest.mark.parametrize("kw", [{"banner": None}, {"base": ""}])
async def test_conditions_without_a_banner_are_text(tg, monkeypatch, kw):
    (text,) = await _registered_with_banner(tg, monkeypatch, **kw)
    assert isinstance(text, SendMessage) and "<b>1 ta</b>" in text.text and _has_share_button(text)


@pytest.mark.parametrize(
    ("text", "fits"),
    [
        ("a" * 1024, True),
        ("a" * 1025, False),
        ("<b>" + "a" * 1024 + "</b>", True),  # tags do not count
        ("&lt;" * 1024, True),  # nor does escaping
        ("🎁" * 512, True),  # an emoji counts twice
        ("🎁" * 513, False),
    ],
)
async def test_long_conditions_follow_the_banner(tg, monkeypatch, text, fits):
    sent = await _registered_with_banner(tg, monkeypatch, text=text)
    if fits:
        (photo,) = sent
        assert photo.caption == text and _has_share_button(photo)
    else:
        photo, message = sent
        assert isinstance(photo, SendPhoto) and photo.caption is None and photo.reply_markup is None
        assert isinstance(message, SendMessage) and message.text == text and _has_share_button(message)


@pytest.mark.parametrize("error", [TelegramBadRequest, TelegramServerError, TelegramNetworkError])
@pytest.mark.parametrize("long", [False, True])
async def test_conditions_arrive_even_when_the_banner_fails(tg, monkeypatch, error, long):
    make_request = tg.session.make_request

    async def no_photos(bot, method, timeout=None):
        if isinstance(method, SendPhoto) and (method.caption or "") not in (WELCOME, WELCOME_SUBSCRIBED):
            raise error(method=method, message="failed to get HTTP URL content")
        return await make_request(bot, method, timeout)

    monkeypatch.setattr(tg.session, "make_request", no_photos)
    text = "a" * 1025 if long else None
    (message,) = await _registered_with_banner(tg, monkeypatch, text=text)
    assert isinstance(message, SendMessage) and _has_share_button(message)
    assert message.text == text if long else "<b>1 ta</b>" in message.text


@pytest.mark.parametrize("long", [False, True])
async def test_invite_button_sends_the_banner_too(tg, monkeypatch, long):
    text = "a" * 1025 if long else None
    await _registered_with_banner(tg, monkeypatch, text=text)
    tg.session.clear()
    await tg.text(1, MENU[0])
    photo, *rest = [m for m in tg.session.calls if isinstance(m, SendMessage | SendPhoto)]
    assert isinstance(photo, SendPhoto) and photo.chat_id == 1 and photo.photo == "https://example.uz/media/banners/x.png"
    if long:
        (message,) = rest
        assert photo.caption is None and message.text == text and _has_share_button(message)
    else:
        assert not rest and "<b>1 ta</b>" in photo.caption and _has_share_button(photo)


async def test_invite_button_without_a_banner_is_text(tg, monkeypatch):
    await _registered_with_banner(tg, monkeypatch, banner=None)
    tg.session.clear()
    await tg.text(1, MENU[0])
    (message,) = [m for m in tg.session.calls if isinstance(m, SendMessage | SendPhoto)]
    assert isinstance(message, SendMessage) and "<b>1 ta</b>" in message.text and _has_share_button(message)


async def test_start_without_contest_and_unknown_user(tg):
    await tg.text(5, "/start")
    assert "faol konkurs mavjud emas" in tg.session.last_text(5)
    await tg.text(6, "/status")
    assert tg.session.sent(6)
    await tg.text(7, "nimadir")
    assert tg.session.sent(7)


async def test_admin_start_opens_the_panel(tg, monkeypatch):
    monkeypatch.setattr(get_settings(), "WEBAPP_URL", "https://example.uz/webapp")
    await make_admin("tgadmin", "admin", telegram_id=77)
    await create_contest()
    await tg.text(77, "/start")
    (reply,) = tg.session.sent(77)
    assert "Admin panelga kirish" in reply.text and "U77" in reply.text
    assert reply.reply_markup.inline_keyboard[0][0].web_app.url == "https://example.uz/webapp"
    assert any(isinstance(m, SetChatMenuButton) and m.chat_id == 77 for m in tg.session.calls)

    # an admin can still go through the participant flow with a referral link
    tg.session.clear()
    await tg.text(77, "/start AbCdEf2345")
    assert "xush kelibsiz" in tg.session.last_text(77)

    # everybody else gets the normal flow; /admin no longer exists
    tg.session.clear()
    await tg.text(78, "/start")
    assert "xush kelibsiz" in tg.session.last_text(78)
    await tg.text(78, "/admin")
    assert not any("Admin" in m.text for m in tg.session.sent(78))
    assert not any(isinstance(m, SetChatMenuButton) for m in tg.session.calls)


@pytest.mark.parametrize("url", ["", "http://localhost:8080/webapp"])
async def test_admin_start_explains_a_bad_webapp_url(tg, monkeypatch, url):
    monkeypatch.setattr(get_settings(), "WEBAPP_URL", url)
    await make_admin("tgadmin", "admin", telegram_id=77)
    await tg.text(77, "/start")
    assert "WEBAPP_URL" in tg.session.last_text(77) and [b.callback_data for row in tg.session.sent(77)[-1].reply_markup.inline_keyboard for b in row] == ["chs"]


async def test_disabled_admin_is_a_normal_user(tg, monkeypatch):
    from app.models import AdminUser

    monkeypatch.setattr(get_settings(), "WEBAPP_URL", "https://example.uz/webapp")
    admin = await make_admin("tgadmin", "admin", telegram_id=77)
    async with SessionLocal() as s:
        (await s.get(AdminUser, admin.id)).is_active = False
        await s.commit()
    await create_contest()
    await tg.text(77, "/start")
    assert "xush kelibsiz" in tg.session.last_text(77)


async def test_buttons_replace_commands(tg):
    assert [c.command for c in bot_main.COMMANDS] == ["start"]
    c = await create_contest()
    await tg.text(1, "/start")
    last_row = tg.session.sent(1)[-1].reply_markup.inline_keyboard[-1]
    assert [b.callback_data for b in last_row] == [f"chk:{c.id}"]
    # rules/help buttons are gone but stay usable on messages sent earlier
    for data, expected in ((f"rules:{c.id}", "qoidalar"), (f"help:{c.id}", "Yordam")):
        await tg.callback(1, data)
        assert expected in tg.session.last_text(1)
    await tg.callback(1, f"res:{c.id}")  # not registered: nothing to show
    assert "Yordam" in tg.session.last_text(1)

    tg.subscribe(1)
    await tg.callback(1, f"chk:{c.id}")
    await tg.text(1, "Xato Ism")
    await tg.text(1, "⬅️ Ismni o'zgartirish")
    p = await _participant(1)
    assert p.step == StepName.FULL_NAME and p.full_name is None
    await tg.text(1, "Alisher Navoiy")
    await tg.text(1, "/help")  # retired command: the current step is shown again
    assert tg.session.sent(1)[-1].reply_markup.keyboard[0][0].request_contact
    await tg.contact(1, "998901112233")
    assert (await _participant(1)).full_name == "Alisher Navoiy"
    await tg.text(1, "/status")
    keyboard = tg.session.sent(1)[-1].reply_markup.keyboard
    assert [b.text for row in keyboard for b in row] == MENU


@pytest.mark.parametrize("data", ["rules:x", "help:", "res:99999999999999999999", "rules:999"])
async def test_bad_callback_data_is_harmless(tg, data):
    await tg.callback(1, data)
    assert not tg.session.sent(1)
