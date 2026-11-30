"""Connecting mandatory channels from the bot and the panel."""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest
from aiogram.types import Chat, ChatShared, MessageOriginChannel, MessageOriginUser, ReplyKeyboardMarkup, ReplyKeyboardRemove
from aiogram.types import User as TgUser
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.main import app
from app.models import AdminActivityLog, Channel, ContestStatus
from app.services import channel_service as cs
from app.services.telegram_api import TelegramAPIError
from bot.handlers import channel_setup
from tests.integration.conftest import create_contest
from tests.integration.test_api import client, login, make_admin  # noqa: F401
from tests.integration.test_bot_handlers import _dispatcher, _participant, tg  # noqa: F401

OPEN, CLOSED = -1001111111111, -1002222222222


class FakeApi:
    def __init__(self):
        self.admin, self.can_invite, self.down = {OPEN, CLOSED}, True, False
        self.chats = {
            OPEN: {"id": OPEN, "type": "channel", "title": "Ochiq <kanal>", "username": "open_chan"},
            CLOSED: {"id": CLOSED, "type": "channel", "title": "Yopiq kanal"},
        }

    async def call(self, method, **p):
        await asyncio.sleep(0)
        if self.down:
            raise TelegramAPIError(0, "timeout")
        if method == "getMe":
            return {"id": 42}
        ref = p["chat_id"]
        chat = next((c for c in self.chats.values() if ref in (c["id"], "@" + c.get("username", "-"))), None)
        if chat is None:
            raise TelegramAPIError(400, "chat not found")
        if method == "getChat":
            return chat
        if method == "getChatMember":
            return {"status": "administrator" if chat["id"] in self.admin else "left"}
        if not self.can_invite:
            raise TelegramAPIError(400, "not enough rights")
        return {"invite_link": "https://t.me/+SeCrEt"}


@pytest.fixture
def api(monkeypatch):
    fake = FakeApi()
    monkeypatch.setattr(channel_setup, "_client", fake)
    _dispatcher().storage.storage.clear()  # FSM state must not leak between tests
    monkeypatch.setattr(get_settings(), "WEBAPP_URL", "https://example.uz/webapp")
    return fake


async def _channels():
    async with SessionLocal() as s:
        return list((await s.scalars(select(Channel).where(Channel.deleted_at.is_(None)).order_by(Channel.id))).all())


async def _send(tg, uid, **kw):  # noqa: F811
    from aiogram.types import Message

    await tg.feed(message=Message(
        message_id=1, date=datetime.now(UTC), chat=Chat(id=uid, type="private"),
        from_user=TgUser(id=uid, is_bot=False, first_name="A"), **kw,
    ))


def _forward(chat_id):
    return {"text": "post", "forward_origin": MessageOriginChannel(date=datetime.now(UTC), chat=Chat(id=chat_id, type="channel"), message_id=5)}


def _buttons(message):
    return [b for row in message.reply_markup.inline_keyboard for b in row]


@pytest.mark.parametrize("raw, ref", [
    ("@open_chan", "@open_chan"), (" open_chan ", "@open_chan"), ("https://t.me/open_chan", "@open_chan"), ("t.me/open_chan/123?x=1", "@open_chan"),
    ("https://t.me/s/open_chan", "@open_chan"), ("https://t.me/c/1111111111/7", OPEN), (str(OPEN), OPEN), ("HTTPS://T.ME/open_chan", "@open_chan"),
])
def test_parse_ref(raw, ref):
    assert cs.parse_ref(raw) == ref


@pytest.mark.parametrize("raw", ["", "@ab", "https://t.me/+AbCdEf", "t.me/joinchat/AbC", "https://example.com/x", "salom dunyo", "12345"])
def test_parse_ref_rejects(raw):
    with pytest.raises(cs.ChannelError):
        cs.parse_ref(raw)


async def test_all_three_ways(tg, api):  # noqa: F811
    await make_admin("boss", "super_admin", telegram_id=7)
    c = await create_contest(channels=[])
    await tg.text(7, "/start")
    assert [b.callback_data for b in _buttons(tg.session.sent(7)[-1])] == [None, "chs"]
    await tg.callback(7, "chs")
    assert _buttons(tg.session.sent(7)[-1])[0].callback_data == f"cha:{c.id}"
    await tg.callback(7, f"cha:{c.id}")
    kb = tg.session.sent(7)[-1].reply_markup
    assert isinstance(kb, ReplyKeyboardMarkup)
    request = kb.keyboard[0][0].request_chat
    bot_rights, user_rights = request.bot_administrator_rights, request.user_administrator_rights
    assert request.chat_is_channel and bot_rights.can_invite_users
    # Telegram rejects the button unless the bot's rights are a subset of the user's
    assert all(getattr(user_rights, k) for k, v in bot_rights.model_dump().items() if v is True)

    # 1. picker, 2. username, 3. forwarded post: the same channel is never added twice
    await _send(tg, 7, chat_shared=ChatShared(request_id=request.request_id, chat_id=OPEN))
    await tg.text(7, "https://t.me/open_chan")
    await _send(tg, 7, **_forward(OPEN))
    (ch,) = await _channels()
    assert (ch.title, ch.chat_id, ch.invite_url, ch.bot_is_admin) == ("Ochiq <kanal>", OPEN, "https://t.me/open_chan", True)
    await _send(tg, 7, **_forward(CLOSED))  # private channel: the bot makes the link itself
    assert (await _channels())[1].invite_url == "https://t.me/+SeCrEt"

    await tg.text(7, "nimadir")
    assert "post forward" in tg.session.last_text(7)
    tg.session.clear()
    await tg.text(7, channel_setup.CANCEL)
    done, view = tg.session.sent(7)
    assert isinstance(done.reply_markup, ReplyKeyboardRemove) and "Ochiq &lt;kanal&gt;" in view.text
    async with SessionLocal() as s:
        assert len((await s.scalars(select(AdminActivityLog).where(AdminActivityLog.action == "channel.added"))).all()) == 2


async def test_picker_works_after_restart(tg, api):  # noqa: F811
    await make_admin("boss", "super_admin", telegram_id=7)
    c = await create_contest(channels=[])
    await _send(tg, 7, chat_shared=ChatShared(request_id=-c.id, chat_id=OPEN))  # no FSM state
    assert len(await _channels()) == 1


async def test_bot_must_be_admin_then_retry(tg, api):  # noqa: F811
    await make_admin("boss", "super_admin", telegram_id=7)
    await create_contest(channels=[])
    api.admin.clear()
    await tg.text(7, "@open_chan")
    link, retry = _buttons(tg.session.sent(7)[-1])
    assert "startchannel" in link.url and not await _channels()
    api.admin.add(OPEN)
    await tg.callback(7, retry.callback_data)
    assert len(await _channels()) == 1


async def test_error_texts(tg, api):  # noqa: F811
    await make_admin("boss", "super_admin", telegram_id=7)
    c = await create_contest(channels=[])
    await tg.callback(7, f"cha:{c.id}")
    for text, expected in (("@unknown_chan", "topilmadi"), ("https://t.me/+AbCdEf", "forward")):
        await tg.text(7, text)
        assert expected in tg.session.last_text(7)
    api.can_invite = False
    await _send(tg, 7, **_forward(CLOSED))
    assert "huquqini bering" in tg.session.last_text(7)
    user_post = MessageOriginUser(date=datetime.now(UTC), sender_user=TgUser(id=9, is_bot=False, first_name="x"))
    await _send(tg, 7, text="x", forward_origin=user_post)
    assert "kanaldan emas" in tg.session.last_text(7)
    api.down = True
    await tg.text(7, "@open_chan")
    assert "javob bermadi" in tg.session.last_text(7) and not await _channels()


async def test_several_contests_are_asked_for(tg, api):  # noqa: F811
    await make_admin("boss", "super_admin", telegram_id=7)
    a, b = await create_contest(channels=[]), await create_contest(channels=[], status=ContestStatus.DRAFT)
    await create_contest(channels=[], status=ContestStatus.FINISHED)
    await tg.text(7, "@open_chan")
    assert {x.callback_data for x in _buttons(tg.session.sent(7)[-1])} == {f"chl:{a.id}", f"chl:{b.id}"}
    await tg.text(7, f"/start channels_{b.id}")
    assert _buttons(tg.session.sent(7)[-1])[0].callback_data == f"cha:{b.id}"
    await tg.callback(7, f"cha:{b.id}")
    await tg.text(7, "@open_chan")
    assert [ch.contest_id for ch in await _channels()] == [b.id]


async def test_participant_flow_leaves_the_adding_mode(tg, api):  # noqa: F811
    await make_admin("boss", "super_admin", telegram_id=7)
    c = await create_contest(channels=[])
    await tg.callback(7, f"cha:{c.id}")
    await tg.text(7, "/start AbCdEf2345")
    await tg.text(7, "Alisher Navoiy")
    assert (await _participant(7)).full_name == "Alisher Navoiy"


async def test_remove_asks_first(tg, api):  # noqa: F811
    await make_admin("boss", "super_admin", telegram_id=7)
    await create_contest(channels=["@one_chan"])
    (ch,) = await _channels()
    await tg.callback(7, f"chd:{ch.id}")
    assert len(await _channels()) == 1
    await tg.callback(7, f"chy:{ch.id}")
    assert not await _channels()
    await tg.callback(7, f"chy:{ch.id}")  # second tap is harmless


@pytest.mark.parametrize("role", [None, "moderator"])
async def test_only_channel_managers(tg, api, role):  # noqa: F811
    if role:
        await make_admin("m", role, telegram_id=7)
    c = await create_contest(channels=["@one_chan"])
    (ch,) = await _channels()
    await tg.text(7, "/start")
    last = tg.session.sent(7)[-1]
    assert not last.reply_markup or not any(b.callback_data == "chs" for b in _buttons(last))
    for data in ("chs", f"cha:{c.id}", f"chy:{ch.id}", f"chr:{c.id}:@open_chan"):
        await tg.callback(7, data)
    await _send(tg, 7, chat_shared=ChatShared(request_id=c.id, chat_id=OPEN))
    await _send(tg, 7, **_forward(OPEN))
    await tg.text(7, "@open_chan")
    assert [x.id for x in await _channels()] == [ch.id]


async def test_double_tap_adds_once(api):
    admin = await make_admin("boss", "super_admin")
    c = await create_contest(channels=[])
    info = await cs.fetch_info(api, OPEN)

    async def add():
        async with SessionLocal() as s:
            return (await cs.connect(s, c.id, info, admin.id))[1]

    assert sorted(await asyncio.gather(*(add() for _ in range(5)))) == [False] * 4 + [True]


async def test_panel_endpoint(client, api, monkeypatch):  # noqa: F811
    await make_admin("boss", "super_admin")
    await make_admin("mod", "moderator")
    h, mod = await login(client, "boss"), await login(client, "mod")
    c = await create_contest(channels=[])
    monkeypatch.setattr(app.state, "telegram", api)
    url = f"/api/contests/{c.id}/channels/connect"
    r = await client.post(url, headers=h, json={"ref": "t.me/open_chan"})
    assert r.status_code == 200 and r.json()["title"] == "Ochiq <kanal>"
    assert (await client.post(url, headers=h, json={"ref": "@unknown_chan"})).status_code == 400
    assert (await client.post(url, headers=mod, json={"ref": "@open_chan"})).status_code == 403
    link = (await client.get(f"/api/contests/{c.id}/channels/bot-link", headers=h)).json()["url"]
    assert link.endswith(f"?start=channels_{c.id}")
