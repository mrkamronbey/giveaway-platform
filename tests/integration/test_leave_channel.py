"""An invited friend leaves any mandatory channel: −1 for the inviter, told at once."""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest
from aiogram.exceptions import TelegramForbiddenError, TelegramNetworkError, TelegramServerError
from aiogram.methods import EditMessageText, GetChatMember, SendMessage
from aiogram.types import Chat, ChatMemberBanned, ChatMemberMember, ChatMemberRestricted, ChatMemberUpdated
from aiogram.types import User as TgUser
from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import BotMessage, Channel, Contest, ContestParticipant, ContestStatus, Referral, ReferralStatus, User
from app.services import message_service
from app.services import referral_service as rs
from app.services.notification_service import render
from app.services.telegram_api import TelegramClient
from app.tasks.membership import run_membership_cycle
from bot.handlers import channel_events
from bot.services import telegram as bot_telegram
from tests.integration.conftest import CHATS, create_contest, register
from tests.integration.test_bot_handlers import _dispatcher, tg  # noqa: F401

INVITER, FRIEND = 1, 2


async def _pair(tg, checker, friends=1, **kw):  # noqa: F811
    c = await create_contest(min_referrals=1, **kw)
    for uid in range(1, 2 + friends):
        tg.subscribe(uid)
    inviter, _ = await register(c.id, INVITER, checker)
    for uid in range(2, 2 + friends):
        await register(c.id, uid, checker, code=inviter.participant.referral_code)
    tg.session.clear()
    return c


async def _state(contest_id, uid=INVITER):
    async with SessionLocal() as s:
        p = await s.scalar(select(ContestParticipant).join(User).where(User.telegram_id == uid, ContestParticipant.contest_id == contest_id))
        return p.valid_referrals_count, p.is_eligible


async def _leave(tg, chat=CHATS[0], uid=FRIEND):  # noqa: F811
    tg.session.members.discard((chat, uid))
    await tg.channel_event(uid, chat, joined=False)


async def _join(tg, chat=CHATS[0], uid=FRIEND):  # noqa: F811
    tg.session.members.add((chat, uid))
    await tg.channel_event(uid, chat, joined=True)


def _texts(tg, uid=INVITER):  # noqa: F811
    return [m.text for m in tg.session.sent(uid)]


@pytest.mark.parametrize("chat", CHATS)
async def test_leaving_any_single_channel_costs_one(tg, checker, chat):  # noqa: F811
    c = await _pair(tg, checker, friends=2)
    assert await _state(c.id) == (2, True)
    await _leave(tg, chat)
    assert await _state(c.id) == (1, True)
    (text,) = _texts(tg)
    assert "Test Foydalanuvchi" in text and "1 ta taklif ayrildi" in text and "<b>1</b>" in text and "{" not in text
    assert _texts(tg, FRIEND)  # the friend is told as well
    await _leave(tg, chat, uid=3)
    assert await _state(c.id) == (0, False)
    assert "da'vogar emassiz" in _texts(tg)[-1]


async def test_leaving_the_second_channel_does_not_cost_twice(tg, checker):  # noqa: F811
    c = await _pair(tg, checker, friends=2)
    await _leave(tg, CHATS[0])
    await _leave(tg, CHATS[0])  # repeated update
    await _leave(tg, CHATS[1])
    assert await _state(c.id) == (1, True) and len(_texts(tg)) == 1
    tg.session.members.add((CHATS[1], FRIEND))
    await tg.channel_event(FRIEND, CHATS[1], joined=True)  # back in one of two: still incomplete
    assert await _state(c.id) == (1, True) and len(_texts(tg)) == 1
    await _join(tg, CHATS[0])
    assert await _state(c.id) == (2, True) and len(_texts(tg)) == 2


@pytest.mark.parametrize("kind", ["kicked", "restricted_out"])
async def test_removed_by_a_channel_admin_counts_as_leaving(tg, checker, kind):  # noqa: F811
    c = await _pair(tg, checker)
    tg.session.members.discard((CHATS[0], FRIEND))
    u = TgUser(id=FRIEND, is_bot=False, first_name="x")
    if kind == "kicked":
        new = ChatMemberBanned(user=u, until_date=0)
    else:
        off = dict.fromkeys((
            "can_send_messages", "can_send_audios", "can_send_documents", "can_send_photos", "can_send_videos", "can_send_video_notes",
            "can_send_voice_notes", "can_send_polls", "can_send_other_messages", "can_add_web_page_previews", "can_change_info",
            "can_invite_users", "can_pin_messages", "can_manage_topics", "can_react_to_messages", "can_edit_tag",
        ), False)
        new = ChatMemberRestricted(user=u, is_member=False, until_date=0, **off)
    tg.session.aliases["-1000000000001"] = CHATS[0]
    await tg.feed(chat_member=ChatMemberUpdated(
        chat=Chat(id=-1000000000001, type="channel", username="chan_one"), from_user=TgUser(id=99, is_bot=False, first_name="admin"),
        date=datetime.now(UTC), old_chat_member=ChatMemberMember(user=u), new_chat_member=new,
    ))
    assert await _state(c.id) == (0, False) and len(_texts(tg)) == 1


async def test_paused_contest_counts_too(tg, checker):  # noqa: F811
    c = await _pair(tg, checker)
    async with SessionLocal() as s:
        (await s.get(Contest, c.id)).status = ContestStatus.PAUSED
        await s.commit()
    await _leave(tg)
    assert await _state(c.id) == (0, False) and len(_texts(tg)) == 1


async def test_finished_contest_stays_frozen(tg, checker):  # noqa: F811
    c = await _pair(tg, checker)
    async with SessionLocal() as s:
        (await s.get(Contest, c.id)).status = ContestStatus.FINISHED
        await s.commit()
    await _leave(tg)
    assert await _state(c.id) == (1, True) and not _texts(tg)


async def test_channel_shared_by_two_contests(tg, checker):  # noqa: F811
    a, b = await _pair(tg, checker), await _pair(tg, checker)
    await _leave(tg)
    assert await _state(a.id) == (0, False) and await _state(b.id) == (0, False)
    assert len(_texts(tg)) == 2


async def test_leave_update_handled_after_a_quick_return_is_ignored(tg, checker):  # noqa: F811
    """Updates are handled concurrently: the old "left" may be processed after "joined"."""
    c = await _pair(tg, checker)
    await tg.channel_event(FRIEND, CHATS[0], joined=False)  # Telegram says: already back
    assert await _state(c.id) == (1, True) and not _texts(tg)
    # ...and if that answer was outdated, the worker's next tick takes the referral away
    checker.leave(CHATS[0], FRIEND)
    sent = []

    async def send(chat_id, text, reply_markup=None):
        sent.append(chat_id)
        return True

    await run_membership_cycle(SessionLocal, checker, send)
    assert await _state(c.id) == (0, False) and INVITER in sent


async def test_leave_and_return_at_the_same_moment_end_up_right(tg, checker, monkeypatch):  # noqa: F811
    c = await _pair(tg, checker)
    real, first = tg.session.make_request, True

    async def slow(bot, method, timeout=None):
        nonlocal first
        if isinstance(method, GetChatMember) and first:
            first = False
            result = await real(bot, method, timeout)
            await asyncio.sleep(0.3)  # the answer for "left" arrives late
            return result
        return await real(bot, method, timeout)

    monkeypatch.setattr(tg.session, "make_request", slow)
    tg.session.members.discard((CHATS[0], FRIEND))
    leave = asyncio.create_task(tg.channel_event(FRIEND, CHATS[0], joined=False))
    await asyncio.sleep(0.1)
    await asyncio.gather(leave, _join(tg))
    assert await _state(c.id) == (1, True)


async def test_unanswered_check_trusts_the_update(tg, checker, monkeypatch):  # noqa: F811
    c = await _pair(tg, checker)
    real = tg.session.make_request

    async def down(bot, method, timeout=None):
        if isinstance(method, GetChatMember):
            raise TelegramNetworkError(method=method, message="down")
        return await real(bot, method, timeout)

    monkeypatch.setattr(tg.session, "make_request", down)
    await _leave(tg)
    assert await _state(c.id) == (0, False) and len(_texts(tg)) == 1


@pytest.mark.parametrize("error", [TelegramNetworkError, TelegramServerError])
async def test_message_survives_a_short_outage(tg, checker, monkeypatch, error):  # noqa: F811
    await _pair(tg, checker)
    monkeypatch.setattr(bot_telegram, "RETRY_DELAYS", (0.01, 0.01), raising=False)
    real, left = tg.session.make_request, 2

    async def flaky(bot, method, timeout=None):
        nonlocal left
        if isinstance(method, SendMessage) and method.chat_id == INVITER and left:
            left -= 1
            raise error(method=method, message="try later")
        return await real(bot, method, timeout)

    monkeypatch.setattr(tg.session, "make_request", flaky)
    await _leave(tg)
    assert len(_texts(tg)) == 1 and _texts(tg, FRIEND)


async def test_inviter_blocked_the_bot(tg, checker, monkeypatch):  # noqa: F811
    c = await _pair(tg, checker)
    real = tg.session.make_request

    async def refuse(bot, method, timeout=None):
        if isinstance(method, SendMessage) and method.chat_id == INVITER:
            raise TelegramForbiddenError(method=method, message="bot was blocked by the user")
        return await real(bot, method, timeout)

    monkeypatch.setattr(tg.session, "make_request", refuse)
    await _leave(tg)
    assert await _state(c.id) == (0, False) and _texts(tg, FRIEND)


async def test_database_error_in_one_contest_does_not_lose_the_update(tg, checker, monkeypatch):  # noqa: F811
    a, b = await _pair(tg, checker), await _pair(tg, checker)
    real = rs.apply_subscription_state

    async def broken(session, participant, contest, *args):
        if contest.id == a.id:
            raise RuntimeError("deadlock detected")
        return await real(session, participant, contest, *args)

    monkeypatch.setattr(channel_events.rs, "apply_subscription_state", broken)
    await _leave(tg)
    assert await _state(b.id) == (0, False)
    async with SessionLocal() as s:  # the worker re-checks it on its next tick, not in an hour
        p = await s.scalar(select(ContestParticipant).join(User).where(User.telegram_id == FRIEND, ContestParticipant.contest_id == a.id))
        assert p.subscription_checked_at is None


async def test_turned_off_channel_does_not_matter(tg, checker):  # noqa: F811
    c = await _pair(tg, checker)
    async with SessionLocal() as s:
        (await s.scalar(select(Channel).where(Channel.username == "chan_one"))).is_active = False
        await s.commit()
    await _leave(tg)
    assert await _state(c.id) == (1, True) and not _texts(tg)


async def test_many_friends_leave_at_once(tg, checker):  # noqa: F811
    c = await _pair(tg, checker, friends=10)
    await asyncio.gather(*(_leave(tg, uid=uid) for uid in range(2, 10)))
    assert await _state(c.id) == (2, True) and len(_texts(tg)) == 8
    async with SessionLocal() as s:
        statuses = [r.status for r in (await s.scalars(select(Referral))).all()]
    assert statuses.count(ReferralStatus.INACTIVE) == 8


async def test_friend_without_inviter(tg, checker):  # noqa: F811
    c = await create_contest()
    tg.subscribe(5)
    await register(c.id, 5, checker)
    await _leave(tg, uid=5)
    assert len(_texts(tg, 5)) == 1


# ------------------------------------------------ what the person who left is shown


def _buttons(markup) -> list[str]:
    return [b.url or b.callback_data for row in markup.inline_keyboard for b in row]


ONE, TWO = "https://t.me/chan_one", "https://t.me/chan_two"


@pytest.mark.parametrize(("chat", "name", "other", "url"), [(CHATS[0], "Kanal 1", "Kanal 2", ONE), (CHATS[1], "Kanal 2", "Kanal 1", TWO)])
async def test_who_left_sees_which_channel_and_the_check_button(tg, checker, chat, name, other, url):  # noqa: F811
    c = await _pair(tg, checker)
    await _leave(tg, chat)
    (m,) = tg.session.sent(FRIEND)
    assert f"• {name}" in m.text and other not in m.text and "{" not in m.text
    assert _buttons(m.reply_markup) == [url, f"chk:{c.id}"]
    assert [row[0].text for row in m.reply_markup.inline_keyboard] == [f"➕ {name}", "✅ Obunani tekshirish"]
    (to_inviter,) = tg.session.sent(INVITER)
    assert to_inviter.reply_markup is None  # nothing for the inviter to join
    asked = [m.chat_id for m in tg.session.calls if isinstance(m, GetChatMember)]
    assert len(asked) == len(set(asked)) == 2  # each channel once


async def test_who_left_both_channels_sees_both(tg, checker):  # noqa: F811
    c = await _pair(tg, checker)
    tg.session.members.discard((CHATS[1], FRIEND))  # its update comes later
    await _leave(tg, CHATS[0])
    (m,) = tg.session.sent(FRIEND)
    assert "• Kanal 1\n• Kanal 2" in m.text and _buttons(m.reply_markup) == [ONE, TWO, f"chk:{c.id}"]
    await tg.channel_event(FRIEND, CHATS[1], joined=False)
    assert len(tg.session.sent(FRIEND)) == 1


async def test_other_channel_that_cannot_be_checked_is_not_blamed(tg, checker, monkeypatch):  # noqa: F811
    c = await _pair(tg, checker)
    real = tg.session.make_request

    async def half_down(bot, method, timeout=None):
        if isinstance(method, GetChatMember) and method.chat_id == CHATS[1]:
            raise TelegramNetworkError(method=method, message="down")
        return await real(bot, method, timeout)

    monkeypatch.setattr(tg.session, "make_request", half_down)
    await _leave(tg, CHATS[0])
    (m,) = tg.session.sent(FRIEND)
    assert "Kanal 2" not in m.text and _buttons(m.reply_markup) == [ONE, f"chk:{c.id}"]


async def test_check_button_leads_back_into_the_contest(tg, checker):  # noqa: F811
    c = await _pair(tg, checker)
    await _leave(tg, CHATS[0])
    tg.session.clear()
    await tg.callback(FRIEND, f"chk:{c.id}")  # pressed without joining
    (edit,) = [m for m in tg.session.calls if isinstance(m, EditMessageText)]
    assert "• Kanal 1" in edit.text and _buttons(edit.reply_markup) == [ONE, f"chk:{c.id}"]
    assert await _state(c.id) == (0, False)

    tg.session.members.add((CHATS[0], FRIEND))  # joined; the button is faster than the update
    tg.session.clear()
    await tg.callback(FRIEND, f"chk:{c.id}")
    assert await _state(c.id) == (1, True)
    assert "qayta obuna bo'ldi" in _texts(tg)[-1]  # the inviter gets +1 back
    (back,) = tg.session.sent(FRIEND)
    assert back.text == "🎉 Baraka toping, obunangiz tiklandi! Siz yana ishtirokchisiz." and back.reply_markup.keyboard  # the menu
    await tg.channel_event(FRIEND, CHATS[0], joined=True)  # the late update changes nothing
    assert await _state(c.id) == (1, True) and len(_texts(tg)) == 1


@pytest.mark.parametrize("case", ["blocked", "finished", "cancelled"])
async def test_check_button_promises_nothing_to_who_cannot_take_part(tg, checker, case):  # noqa: F811
    c = await _pair(tg, checker)
    async with SessionLocal() as s:
        if case == "blocked":
            p = await s.scalar(select(ContestParticipant).join(User).where(User.telegram_id == FRIEND))
            p.is_blocked = True
        else:
            (await s.get(Contest, c.id)).status = ContestStatus(case.upper())
        await s.commit()
    await tg.callback(FRIEND, f"chk:{c.id}")
    assert not any("yana ishtirokchisiz" in t for t in _texts(tg, FRIEND))


async def test_check_button_does_not_bring_two_messages(tg, checker):  # noqa: F811
    """The update has not come yet, the button itself discovers that the person left."""
    c = await _pair(tg, checker)
    tg.session.members.discard((CHATS[0], FRIEND))
    await tg.callback(FRIEND, f"chk:{c.id}")
    assert await _state(c.id) == (0, False) and len(_texts(tg)) == 1
    assert not tg.session.sent(FRIEND)  # only the edited message
    assert len([m for m in tg.session.calls if isinstance(m, EditMessageText)]) == 1


async def test_the_sweep_sends_the_same_buttons(tg, checker):  # noqa: F811
    c = await _pair(tg, checker)
    async with SessionLocal() as s:
        for p in (await s.scalars(select(ContestParticipant))).all():
            p.subscription_checked_at = None
        await s.commit()
    checker.leave(CHATS[1], FRIEND)
    sent = {}

    async def send(chat_id, text, reply_markup=None):
        sent[chat_id] = text, reply_markup
        return True

    stats = await run_membership_cycle(SessionLocal, checker, send)
    assert stats["notifications"] == 2 and sent[INVITER][1] is None
    text, markup = sent[FRIEND]
    assert "• Kanal 2" in text and "Kanal 1" not in text
    assert markup == {"inline_keyboard": [
        [{"text": "➕ Kanal 2", "url": TWO}], [{"text": "✅ Obunani tekshirish", "callback_data": f"chk:{c.id}"}],
    ]}


async def test_worker_client_passes_the_buttons_to_telegram(monkeypatch):
    client, calls = TelegramClient(token="1:x"), []

    async def call(method, **params):
        calls.append((method, params))

    monkeypatch.setattr(client, "call", call)
    assert await client.send_message(5, "x", reply_markup={"inline_keyboard": []})
    await client.close()
    assert calls[0][1]["reply_markup"] == {"inline_keyboard": []} and calls[0][1]["chat_id"] == 5


async def test_custom_button_texts_and_unsafe_channel_names(tg, checker):  # noqa: F811
    c = await _pair(tg, checker)
    async with SessionLocal() as s:
        (await s.scalar(select(Channel).where(Channel.username == "chan_one"))).title = "A & <B> {full_name}"
        s.add(BotMessage(contest_id=c.id, key="button_subscribe_channel", language="uz", text="📢 {channel_title}"))
        s.add(BotMessage(contest_id=c.id, key="button_check_subscription", language="uz", text="✅ Tasdiqlash"))
        await s.commit()
    message_service.invalidate_cache()
    await _leave(tg, CHATS[0])
    (m,) = tg.session.sent(FRIEND)
    assert "• A &amp; &lt;B&gt; {full_name}" in m.text  # Telegram would refuse a raw "<"
    assert [row[0].text for row in m.reply_markup.inline_keyboard] == ["📢 A & <B> {full_name}", "✅ Tasdiqlash"]


@pytest.mark.parametrize(("off", "expected"), [((), [ONE]), (("chan_one",), [TWO]), (("chan_one", "chan_two"), None)])
async def test_channel_removed_before_the_message_went_out(checker, off, expected):
    c = await create_contest()
    join, _ = await register(c.id, FRIEND, checker)
    async with SessionLocal() as s:
        one = await s.scalar(select(Channel).where(Channel.username == "chan_one"))
        note = rs.Notification(FRIEND, c.id, "self_unsubscribed", join.participant.id, channel_ids=(one.id,))
        for ch in (await s.scalars(select(Channel).where(Channel.username.in_(off)))).all():
            ch.is_active = False
        await s.commit()
        text, markup = await render(s, note)
    assert "{" not in text
    assert (markup and [r[0].get("url") for r in markup["inline_keyboard"]][:-1]) == expected


async def test_label_with_a_variable_is_not_html_escaped(tg, checker):  # noqa: F811
    c = await _pair(tg, checker)
    async with SessionLocal() as s:
        (await s.get(Contest, c.id)).title = "Kitob & qalam"
        s.add(BotMessage(contest_id=c.id, key="button_check_subscription", language="uz", text="✅ {contest_title}"))
        await s.commit()
    message_service.invalidate_cache()
    await _leave(tg)
    (m,) = tg.session.sent(FRIEND)
    assert m.reply_markup.inline_keyboard[-1][0].text == "✅ Kitob & qalam"


async def test_shared_channel_gives_each_contest_its_own_buttons(tg, checker, monkeypatch):  # noqa: F811
    """Telegram cannot confirm, so the channel is known from the update alone."""
    a, b = await _pair(tg, checker), await _pair(tg, checker)
    real = tg.session.make_request

    async def half_down(bot, method, timeout=None):
        if isinstance(method, GetChatMember) and method.chat_id != CHATS[1]:
            raise TelegramNetworkError(method=method, message="down")
        return await real(bot, method, timeout)

    monkeypatch.setattr(tg.session, "make_request", half_down)
    await _leave(tg)
    assert [_buttons(m.reply_markup) for m in tg.session.sent(FRIEND)] == [[ONE, f"chk:{a.id}"], [ONE, f"chk:{b.id}"]]


async def test_join_update_discovers_another_channel_was_left(tg, checker):  # noqa: F811
    c = await _pair(tg, checker)
    tg.session.members.discard((CHATS[1], FRIEND))  # that update was missed
    await _join(tg, CHATS[0])
    assert await _state(c.id) == (0, False)
    (m,) = tg.session.sent(FRIEND)
    assert "• Kanal 2" in m.text and "Kanal 1" not in m.text and _buttons(m.reply_markup) == [TWO, f"chk:{c.id}"]


def test_bot_asks_telegram_for_membership_updates():
    assert "chat_member" in _dispatcher().resolve_used_update_types()
