"""The bot tells every winner about the prize; the button opens the organiser's chat."""
from __future__ import annotations

import asyncio
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from sqlalchemy import select, update

from app.core.database import SessionLocal
from app.models import AdminUser, Contest, ContestParticipant, User, Winner
from app.services import message_service, winner_notify
from app.services.referral_service import now_utc
from app.services.settings_service import set_setting
from app.services.telegram_api import TelegramAPIError
from tests.integration.conftest import create_contest, finish, register
from tests.integration.test_api import client, login, make_admin  # noqa: F401
from tests.integration.test_bot_handlers import tg  # noqa: F401
from tests.integration.test_contests_and_draws import _admin_id, _next


class Api:
    def __init__(self):
        self.sent, self.fail = [], {}

    async def call(self, method, **params):
        assert method == "sendMessage" and params["parse_mode"] == "HTML"
        if error := self.fail.get(params["chat_id"]):
            raise error
        await asyncio.sleep(0.01)
        self.sent.append(params)


@pytest.fixture
def api():
    return Api()


async def _setting(key, value):
    async with SessionLocal() as s:
        await set_setting(s, key, value)
        await s.commit()


async def _drawn(checker, winners=1, contact="organiser", title="Kitob <100+> & do'stlar", aged=True):
    c = await create_contest(min_referrals=0, winners_count=winners)
    async with SessionLocal() as s:
        (await s.get(Contest, c.id)).title = title
        await s.commit()
    for i in range(winners + 1):
        await register(c.id, 10 + i, checker)
    if contact:
        await _setting("prize_contact_username", contact)
    admin = await _admin_id()
    await finish(c.id)
    for n in range(1, winners + 1):
        draw = await _next(c.id, n, admin, checker)
    if aged:
        await _age()
    return draw


async def _age(seconds=60):
    async with SessionLocal() as s:
        await s.execute(update(Winner).values(created_at=now_utc() - timedelta(seconds=seconds)))
        await s.commit()


async def _run(api):
    return await winner_notify.run_notify_cycle(SessionLocal, api)


async def _stored():
    async with SessionLocal() as s:
        return list((await s.scalars(select(Winner).order_by(Winner.position))).unique())


async def test_message_and_button(checker, api):
    draw = await _drawn(checker)
    assert (await _run(api))["SENT"] == 1
    (msg,) = api.sent
    assert msg["chat_id"] == draw.winners[0].participant.user.telegram_id
    assert "Test Foydalanuvchi" in msg["text"] and "Kitob &lt;100+&gt; &amp; do'stlar" in msg["text"]  # HTML-safe
    assert msg["text"].endswith("Sovg'angizni olish uchun pastdagi tugmani bosing 👇") and "{" not in msg["text"]
    ((button,),) = msg["reply_markup"]["inline_keyboard"]
    url = urlsplit(button["url"])
    assert (url.netloc, url.path) == ("t.me", "/organiser") and button["text"] == "🎁 Sovg'amni olish"
    text = parse_qs(url.query)["text"][0]
    assert text.startswith("Assalomu alaykum!") and "«Kitob <100+> & do'stlar»" in text and "Sovg'amni olmoqchiman" in text
    assert "Test Foydalanuvchi" in text and "{" not in text
    (w,) = await _stored()
    assert (w.notify_status, w.notify_attempts, w.notify_error) == ("SENT", 1, None) and w.notified_at
    await _run(api)
    assert len(api.sent) == 1  # once and only once


async def test_waits_for_the_animation(checker, api):
    await _drawn(checker, aged=False)
    await _run(api)
    assert not api.sent
    await _age(10)
    await _run(api)
    assert not api.sent
    await _setting("winner_notify_delay", 5)
    await _run(api)
    assert len(api.sent) == 1


async def test_every_winner_gets_own_message(checker, api):
    draw = await _drawn(checker, winners=3)
    await _run(api)
    by_chat = {m["chat_id"]: m["text"] for m in api.sent}
    assert len(api.sent) == 3
    for w in draw.winners:
        assert f"{w.position}-g'olib" in by_chat[w.participant.user.telegram_id]


async def test_parallel_workers_send_one_copy(checker, api):
    await _drawn(checker, winners=3)
    await asyncio.gather(*(_run(api) for _ in range(4)))
    assert len(api.sent) == 3


async def test_bot_blocked_by_one_winner_does_not_stop_others(checker, api):
    draw = await _drawn(checker, winners=3)
    bad = draw.winners[0].participant.user.telegram_id
    api.fail[bad] = TelegramAPIError(403, "Forbidden: bot was blocked by the user")
    stats = await _run(api)
    assert (stats["SENT"], stats["FAILED"]) == (2, 1)
    first = (await _stored())[0]
    assert first.notify_status == "FAILED" and first.notify_error == "Foydalanuvchi botni bloklagan"
    api.fail.clear()
    await _run(api)
    assert len(api.sent) == 2  # a final failure is not repeated by itself


async def test_temporary_error_is_retried_then_given_up(checker, api):
    draw = await _drawn(checker)
    chat = draw.winners[0].participant.user.telegram_id
    api.fail[chat] = TelegramAPIError(0, "timeout")
    await _run(api)
    assert (await _stored())[0].notify_status == "PENDING"
    api.fail.clear()
    await _run(api)
    assert (await _stored())[0].notify_status == "SENT" and len(api.sent) == 1
    async with SessionLocal() as s:
        await s.execute(update(Winner).values(notify_status="PENDING", notify_attempts=0))
        await s.commit()
    api.fail[chat] = TelegramAPIError(500, "Internal")
    for _ in range(winner_notify.MAX_ATTEMPTS + 2):
        await _run(api)
    (w,) = await _stored()
    assert (w.notify_status, w.notify_attempts) == ("FAILED", winner_notify.MAX_ATTEMPTS)


async def test_broken_row_does_not_stop_the_rest(checker, api, monkeypatch):
    draw = await _drawn(checker, winners=2)
    real, broken = winner_notify.build_message, draw.winners[0].id

    async def build(session, winner, *a):
        if winner.id == broken:
            raise RuntimeError("boom")
        return await real(session, winner, *a)

    monkeypatch.setattr(winner_notify, "build_message", build)
    await _run(api)
    assert [w.notify_status for w in await _stored()] == ["PENDING", "SENT"]


async def test_winner_blocked_meanwhile_gets_nothing(checker, api):
    draw = await _drawn(checker)
    async with SessionLocal() as s:
        (await s.get(ContestParticipant, draw.winners[0].participant_id)).is_blocked = True
        await s.commit()
    await _run(api)
    assert not api.sent and (await _stored())[0].notify_status == "FAILED"


async def test_winners_from_before_the_feature_are_left_alone(checker, api):
    await _drawn(checker)
    async with SessionLocal() as s:
        await s.execute(update(Winner).values(notify_status="NONE"))
        await s.commit()
    await _run(api)
    assert not api.sent


async def test_without_contact_it_waits_and_then_uses_the_admin(checker, api):
    await _drawn(checker, contact=None)
    await _run(api)
    (w,) = await _stored()
    assert not api.sent and (w.notify_status, w.notify_attempts) == ("PENDING", 0)
    async with SessionLocal() as s:
        (await s.scalar(select(AdminUser))).telegram_id = 555
        s.add(User(telegram_id=555, username="the_admin", first_name="A"))
        await s.commit()
    await _run(api)
    assert api.sent[0]["reply_markup"]["inline_keyboard"][0][0]["url"].startswith("https://t.me/the_admin?text=")


async def test_texts_are_editable(client, checker, api):  # noqa: F811
    await make_admin("boss", "super_admin")
    h = await login(client, "boss")
    for key, text in (("winner_notify", "<b>{full_name}</b> yutdi"), ("button_claim_prize", "Olish"), ("winner_claim", "a < b & {first_name}")):
        assert (await client.put("/api/messages", headers=h, json={"key": key, "text": text})).status_code == 200, key
    assert (await client.put("/api/messages", headers=h, json={"key": "winner_notify", "text": "<b>x"})).status_code == 422
    await _drawn(checker)
    message_service.invalidate_cache()
    await _run(api)
    (msg,) = api.sent
    button = msg["reply_markup"]["inline_keyboard"][0][0]
    assert msg["text"] == "<b>Test Foydalanuvchi</b> yutdi" and button["text"] == "Olish"
    assert parse_qs(urlsplit(button["url"]).query)["text"][0].startswith("a < b & U1")


async def test_long_text_keeps_the_link_usable():
    url = winner_notify.claim_url("organiser", "Ўзбекча матн 🎁 " * 300)
    assert len(url) <= winner_notify.MAX_URL and parse_qs(urlsplit(url).query)["text"][0].startswith("Ўзбекча")


@pytest.mark.parametrize(("value", "expected"), [
    ("@Frnt_Dev", "Frnt_Dev"), ("https://t.me/name1", "name1"), ("t.me/name1/", "name1"), (" name1 ", "name1"), ("", None), (None, None),
])
def test_username_forms(value, expected):
    assert winner_notify.normalize_username(value) == expected


@pytest.mark.parametrize("value", ["a b", "ab", "1name", "name?text=x", "evil.com/name", "+998901112233", "name/../x", 5])
def test_bad_usernames(value):
    with pytest.raises(ValueError):
        winner_notify.normalize_username(value)


async def test_settings_are_validated(client):  # noqa: F811
    await make_admin("boss", "super_admin")
    h = await login(client, "boss")

    async def put(key, value):
        r = await client.put(f"/api/settings/{key}", headers=h, json={"value": value})
        return r.status_code, r.json().get("value")

    assert await put("prize_contact_username", "https://t.me/My_Name") == (200, "My_Name")
    assert (await put("prize_contact_username", "bad name"))[0] == 422
    assert await put("prize_contact_username", None) == (200, None)
    assert await put("winner_notify_delay", 0) == (200, 0)
    for bad in (-1, 99999, "x", True):
        assert (await put("winner_notify_delay", bad))[0] == 422


async def test_panel_shows_state_and_can_retry_only_failures(client, checker, api):  # noqa: F811
    await make_admin("boss", "super_admin")
    await make_admin("mod", "moderator")
    h = await login(client, "boss")
    draw = await _drawn(checker)
    pid = draw.winners[0].participant_id
    url = f"/api/draws/{draw.id}/winners/{pid}/notify"
    assert (await client.get(f"/api/contests/{draw.contest_id}/eligible", headers=h)).json()["prize_contact"] == "organiser"
    assert (await client.post(url, headers=h)).status_code == 409  # still queued
    chat = draw.winners[0].participant.user.telegram_id
    api.fail[chat] = TelegramAPIError(403, "blocked")
    await _run(api)
    w = (await client.get(f"/api/draws/{draw.id}", headers=h)).json()["winners"][0]
    assert w["notify_status"] == "FAILED" and w["notify_error"]
    assert (await client.post(url, headers=await login(client, "mod"))).status_code == 403
    assert (await client.post(f"/api/draws/{draw.id}/winners/999999/notify", headers=h)).status_code == 404
    again = await client.post(url, headers=h)
    assert again.status_code == 200 and again.json()["winners"][0]["notify_status"] == "PENDING"
    api.fail.clear()
    await _run(api)
    assert len(api.sent) == 1
    assert (await client.post(url, headers=h)).status_code == 409  # delivered: never twice


async def test_admin_start_keeps_the_username_fresh(tg, monkeypatch):  # noqa: F811
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "WEBAPP_URL", "https://example.uz/webapp")
    admin = await make_admin("tgadmin", "super_admin", telegram_id=77)
    async with SessionLocal() as s:
        assert await winner_notify.prize_contact(s, admin) is None
    await tg.text(77, "/start")
    async with SessionLocal() as s:
        assert await winner_notify.prize_contact(s, admin) == "user77"
