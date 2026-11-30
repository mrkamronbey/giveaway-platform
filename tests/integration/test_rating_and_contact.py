"""Bot rating and the admin's "write a message" link."""
from __future__ import annotations

import html
import re

import pytest
from aiogram.methods import EditMessageText
from sqlalchemy import select

from app.core.database import SessionLocal
from app.main import app
from app.models import Contest, ContestParticipant, User
from app.services.rating_service import get_rating
from app.services.telegram_api import TelegramAPIError, TelegramClient
from tests.integration.conftest import create_contest, register
from tests.integration.test_api import client, login, make_admin  # noqa: F401
from tests.integration.test_bot_handlers import _participant, tg  # noqa: F401


async def _contest_with(checker, counts):
    """Registered users 1..n; counts[i] = (valid referrals, eligible)."""
    c = await create_contest(min_referrals=10)
    for i, (valid, eligible) in enumerate(counts, start=1):
        join, _ = await register(c.id, i, checker)
        async with SessionLocal() as s:
            p = await s.get(ContestParticipant, join.participant.id)
            p.valid_referrals_count, p.is_eligible, p.full_name = valid, eligible, f"Ism <{i}>"
            await s.commit()
    return c


async def _rating(contest_id, uid, page=1):
    me = await _participant(uid)
    async with SessionLocal() as s:
        return await get_rating(s, await s.get(Contest, contest_id), me, page)


def _pager(markup):
    return [(b.text, b.callback_data) for row in markup.inline_keyboard for b in row]


async def test_every_rank_is_unique_and_matches_the_list(checker):
    c = await _contest_with(checker, [(10, True), (15, True), (40, False), (10, True), (0, False), (0, False)])
    ratings = {uid: await _rating(c.id, uid) for uid in range(1, 7)}
    assert {uid: r.my_rank for uid, r in ratings.items()} == {3: 1, 2: 2, 1: 3, 4: 4, 5: 5, 6: 6}
    for uid, r in ratings.items():
        assert r.total == 6 and [n for _, n in r.rows] == [40, 15, 10, 10, 0, 0]
        assert r.rows[r.my_rank - 1][0] == f"Ism <{uid}>"


async def test_pages_cover_everyone_exactly_once(checker):
    c = await _contest_with(checker, [(i % 4, False) for i in range(45)])
    blocked = await _participant(45)
    async with SessionLocal() as s:
        (await s.get(ContestParticipant, blocked.id)).is_blocked = True
        await s.commit()
    pages = [await _rating(c.id, 1, n) for n in (1, 2, 3)]
    assert [(r.page, r.pages, r.total, len(r.rows)) for r in pages] == [(1, 3, 44, 20), (2, 3, 44, 20), (3, 3, 44, 4)]
    names = [name for r in pages for name, _ in r.rows]
    assert len(set(names)) == 44 and "Ism <45>" not in names
    assert pages[1].rows_text().startswith("21. ") and "\n44. " in pages[2].rows_text()
    assert (await _rating(c.id, 1, 999)).page == 3 and (await _rating(c.id, 1, 0)).page == 1


async def test_rating_button(tg, checker):  # noqa: F811
    await _contest_with(checker, [(12, True), (3, False), (15, True)])
    await tg.text(2, "🏆 Umumiy reyting")
    reply = tg.session.sent(2)[-1]
    assert reply.text == (
        "🏆 <b>Test konkurs</b>\n\n<b>Ishtirokchilar reytingi</b> (jami: 3)\n\n"
        "1. Ism &lt;3&gt; - 15 🪙\n2. Ism &lt;1&gt; - 12 🪙\n3. Ism &lt;2&gt; - 3 🪙\n\n"
        "Sizning natijangiz: <b>3 🪙</b>\nSizning o'rningiz: <b>3</b>"
    )
    assert reply.reply_markup is None  # a single page needs no pager


async def test_rating_pager(tg, checker):  # noqa: F811
    c = await _contest_with(checker, [(50 - i, True) for i in range(45)])
    await tg.text(45, "🏆 Umumiy reyting")
    first = tg.session.sent(45)[-1]
    assert _pager(first.reply_markup) == [("1 / 3", "rt"), ("Keyingi ➡️", f"rt:{c.id}:2")]
    for page, buttons in (
        (2, [("⬅️ Oldingi", f"rt:{c.id}:1"), ("2 / 3", "rt"), ("Keyingi ➡️", f"rt:{c.id}:3")]),
        (3, [("⬅️ Oldingi", f"rt:{c.id}:2"), ("3 / 3", "rt")]),
    ):
        tg.session.clear()
        await tg.callback(45, f"rt:{c.id}:{page}")
        (edit,) = [m for m in tg.session.calls if isinstance(m, EditMessageText)]
        assert _pager(edit.reply_markup) == buttons and not tg.session.sent(45)
        assert f"\n{(page - 1) * 20 + 1}. " in edit.text and "o'rningiz: <b>45</b>" in edit.text
    assert "45. Ism &lt;45&gt; - 6 🪙" in edit.text
    # a message older than 48 h cannot be edited: the page arrives as a new one
    tg.session.clear()
    await tg.callback(45, f"rt:{c.id}:2", inaccessible=True)
    assert "\n21. " in tg.session.last_text(45)
    tg.session.clear()
    await tg.callback(45, "rt")
    assert not tg.session.sent(45) and not any(isinstance(m, EditMessageText) for m in tg.session.calls)


@pytest.mark.parametrize("data", ["rt:999:1", "rt:x:1", "rt:1:-1", "rt:1", "rt:99999999999999999999:1"])
async def test_bad_rating_callbacks_are_harmless(tg, checker, data):  # noqa: F811
    await _contest_with(checker, [(1, False)])
    await tg.callback(1, data)
    assert not any(isinstance(m, EditMessageText) for m in tg.session.calls) and not tg.session.sent(1)


@pytest.mark.parametrize("who", ["stranger", "blocked", "unregistered"])
async def test_rating_pages_are_for_participants_only(tg, checker, who):  # noqa: F811
    c = await _contest_with(checker, [(1, False), (2, False)])
    uid = 99 if who == "stranger" else 1
    if who != "stranger":
        p = await _participant(1)
        async with SessionLocal() as s:
            row = await s.get(ContestParticipant, p.id)
            if who == "blocked":
                row.is_blocked = True
            else:
                row.registered_at = None
            await s.commit()
    await tg.callback(uid, f"rt:{c.id}:1")
    assert not any(isinstance(m, EditMessageText) for m in tg.session.calls) and not tg.session.sent(uid)


async def test_longest_rating_fits_one_message(tg, checker):  # noqa: F811
    c = await _contest_with(checker, [(100000, True)] * 21)
    async with SessionLocal() as s:
        for p in (await s.scalars(select(ContestParticipant))).all():
            p.full_name = "&" * 100
        (await s.get(Contest, c.id)).title = "N" * 255
        await s.commit()
    await tg.text(1, "🏆 Umumiy reyting")
    text = html.unescape(re.sub(r"<[^>]+>", "", tg.session.last_text(1)))
    assert "\n20. " in text and len(text) <= 4096  # Telegram counts the text without entities


async def test_blocked_user_gets_no_menu(tg, checker):  # noqa: F811
    await _contest_with(checker, [(0, False)])
    p = await _participant(1)
    async with SessionLocal() as s:
        (await s.get(ContestParticipant, p.id)).is_blocked = True
        await s.commit()
    await tg.text(1, "🏆 Umumiy reyting")
    assert "chetlatilgan" in tg.session.last_text(1)


async def test_contact_link(client, checker, monkeypatch):  # noqa: F811
    await _contest_with(checker, [(0, False)])
    await make_admin("boss", "super_admin", telegram_id=777)
    await make_admin("noid", "super_admin")
    h = await login(client, "boss")
    pid, sent, refuse = (await _participant(1)).id, [], []

    async def send(chat_id, text, **kw):
        sent.append((chat_id, text, kw))
        return not (refuse and refuse.pop(0))

    monkeypatch.setattr(app.state.telegram, "send_message", send)
    url = f"/api/participants/{pid}/contact"
    assert (await client.post(url, headers=h)).status_code == 200
    chat, text, kw = sent[-1]
    assert chat == 777 and "tg://user?id=1" in text and "Ism &lt;1&gt;" in text and kw["reply_markup"]
    assert "<code>" not in text.split("\n\n")[-1]
    assert (await client.post(url, headers=h, json={"text": "A & <b>\nqator"})).status_code == 200
    assert sent[-1][1].endswith("<code>A &amp; &lt;b&gt;\nqator</code>")
    assert (await client.post(url, headers=h, json={"text": ""})).status_code == 422
    assert (await client.post(url, headers=h, json={"text": "x" * 3501})).status_code == 422
    refuse[:] = [True]  # privacy settings: button refused, plain mention delivered
    assert (await client.post(url, headers=h)).status_code == 200 and not sent[-1][2]
    refuse[:] = [True, True]
    assert (await client.post(url, headers=h)).status_code == 400
    assert (await client.post(url, headers=await login(client, "noid"))).status_code == 400
    assert (await client.post("/api/participants/999/contact", headers=h)).status_code == 404
    assert (await client.post(url)).status_code == 401


async def test_list_has_avatar_username_and_id_for_everyone(client, checker):  # noqa: F811
    c = await _contest_with(checker, [(0, False), (12, True)])
    p = await _participant(1)
    async with SessionLocal() as s:
        (await s.get(User, p.user_id)).username = None
        await s.commit()
    await make_admin("boss", "super_admin")
    items = (await client.get(f"/api/contests/{c.id}/leaderboard", headers=await login(client, "boss"))).json()["items"]
    assert [(i["telegram_id"], i["username"]) for i in items] == [(2, "user2"), (1, None)]
    assert all(i["avatar_url"] for i in items)


@pytest.mark.parametrize("code, raises", [(400, False), (429, True), (0, True)])
async def test_photo_errors_are_not_mistaken_for_no_photo(monkeypatch, code, raises):
    tc = TelegramClient()

    async def call(*_a, **_k):
        raise TelegramAPIError(code, "x")

    monkeypatch.setattr(tc, "call", call)
    if raises:
        with pytest.raises(TelegramAPIError):
            await tc.download_profile_photo(1)
    else:
        assert await tc.download_profile_photo(1) is None
    await tc.close()
