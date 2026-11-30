"""Bot rating and the admin's "write a message" link."""
from __future__ import annotations

import pytest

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


async def test_every_rank_is_unique_and_matches_the_list(checker):
    # user 3: many referrals but not eligible (left a channel) → below everyone eligible
    c = await _contest_with(checker, [(10, True), (15, True), (40, False), (10, True), (0, False), (0, False)])
    ranks = {}
    for uid in range(1, 7):
        me = await _participant(uid)
        async with SessionLocal() as s:
            r = await get_rating(s, await s.get(Contest, c.id), me)
            ranks[uid] = r.my_rank
            assert r.total == 6 and [n for _, _, n in r.top] == [15, 10, 10]
    assert ranks == {2: 1, 1: 2, 4: 3, 3: 4, 5: 5, 6: 6}


async def test_top_is_limited_and_blocked_are_hidden(checker):
    c = await _contest_with(checker, [(10 + i, True) for i in range(23)])
    last, me = await _participant(23), await _participant(1)
    async with SessionLocal() as s:
        (await s.get(ContestParticipant, last.id)).is_blocked = True
        await s.commit()
        r = await get_rating(s, await s.get(Contest, c.id), me)
    assert len(r.top) == 20 and r.top[0][2] == 31 and r.total == 22 and r.my_rank == 22


async def test_rating_button(tg, checker):  # noqa: F811
    c = await _contest_with(checker, [(12, True), (3, False)])
    await tg.text(2, "🏆 Umumiy reyting")
    text = tg.session.last_text(2)
    assert "🥇 Ism &lt;1&gt; — 12 ta" in text and "Siz" not in text.split("📍")[0]
    assert "<b>2</b> / 2" in text and "<b>3 / 10</b>" in text
    await tg.text(1, "🏆 Umumiy reyting")
    assert "12 ta 👈 Siz" in tg.session.last_text(1)
    p = await _participant(1)
    async with SessionLocal() as s:
        (await s.get(ContestParticipant, p.id)).is_eligible = False
        await s.commit()
    await tg.text(1, "🏆 Umumiy reyting")
    assert "hech kim bajarmadi" in tg.session.last_text(1)
    assert c.id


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
