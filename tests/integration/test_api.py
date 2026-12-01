"""HTTP API: authentication, authorization, validation, contests, participants, draws."""
from __future__ import annotations

import json
import time
from urllib.parse import urlencode

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

import httpx  # noqa: E402
import pytest_asyncio  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.core.passwords import hash_password  # noqa: E402
from app.core.telegram_auth import sign_init_data  # noqa: E402
from app.main import app  # noqa: E402
from app.models import AdminRole, AdminUser  # noqa: E402
from tests.integration.conftest import create_contest, finish, register  # noqa: E402

PASSWORD = "Str0ng-Password!"


class FakeTelegram:
    async def send_message(self, chat_id, text, **kw):
        return True

    async def is_member(self, chat, user_id):
        return True

    async def download_profile_photo(self, user_id):
        return None

    async def bot_status_in(self, chat):
        return {"chat_id": -100123, "title": "Kanal", "username": "kanal", "bot_status": "administrator", "is_admin": True}

    async def close(self):
        pass


async def make_admin(username: str, role: str, telegram_id: int | None = None) -> AdminUser:
    async with SessionLocal() as s:
        r = await s.scalar(select(AdminRole).where(AdminRole.name == role))
        admin = AdminUser(username=username, role_id=r.id, telegram_id=telegram_id, password_hash=hash_password(PASSWORD, iterations=1000), is_active=True)
        s.add(admin)
        await s.commit()
        return admin


@pytest_asyncio.fixture
async def client():
    app.state.telegram = FakeTelegram()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def login(client, username: str) -> dict:
    r = await client.post("/api/auth/login", json={"username": username, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def test_login_and_me(client):
    await make_admin("boss", "super_admin")
    bad = await client.post("/api/auth/login", json={"username": "boss", "password": "wrong"})
    assert bad.status_code == 401
    headers = await login(client, "boss")
    me = await client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200 and me.json()["role"] == "super_admin"
    assert (await client.get("/api/auth/me")).status_code == 401
    assert (await client.get("/api/auth/me", headers={"Authorization": "Bearer nonsense"})).status_code == 401


def init_data(user_id: int, token: str | None = None, age: int = 0) -> str:
    fields = {"user": json.dumps({"id": user_id, "first_name": "Admin"}), "auth_date": str(int(time.time()) - age)}
    fields["hash"] = sign_init_data(fields, token or get_settings().BOT_TOKEN)
    return urlencode(fields)


async def test_webapp_auth(client):
    await make_admin("tgadmin", "admin", telegram_id=5555)
    ok = await client.post("/api/auth/telegram-webapp", json={"init_data": init_data(5555)})
    assert ok.status_code == 200
    assert (await client.post("/api/auth/telegram-webapp", json={"init_data": init_data(6666)})).status_code == 403
    assert (await client.post("/api/auth/telegram-webapp", json={"init_data": init_data(5555, token="1:fake")})).status_code == 401
    assert (await client.post("/api/auth/telegram-webapp", json={"init_data": init_data(5555, age=999999)})).status_code == 401


async def test_role_based_authorization(client, checker):
    await make_admin("mod", "moderator")
    await make_admin("adm", "admin")
    c = await create_contest(min_referrals=0)
    await register(c.id, 42, checker, phone="+998901234567")
    mod = await login(client, "mod")
    adm = await login(client, "adm")

    r = await client.get(f"/api/contests/{c.id}/participants", headers=mod)
    assert r.status_code == 200
    assert r.json()["items"][0]["phone"] != "+998901234567"  # masked for moderators
    r = await client.get(f"/api/contests/{c.id}/participants", headers=adm)
    assert r.json()["items"][0]["phone"] == "+998901234567"

    assert (await client.post(f"/api/contests/{c.id}/draws", json={}, headers=mod)).status_code == 403
    assert (await client.post("/api/contests", json={"title": "X konkurs"}, headers=mod)).status_code == 403
    assert (await client.get("/api/admins", headers=adm)).status_code == 403
    assert (await client.get(f"/api/contests/{c.id}/participants/export", headers=mod)).status_code == 403


async def test_contest_crud_and_validation(client):
    await make_admin("boss", "super_admin")
    h = await login(client, "boss")
    r = await client.post("/api/contests", headers=h, json={"title": "Yangi", "start_at": "2027-01-10T10:00:00", "end_at": "2027-01-01T10:00:00"})
    assert r.status_code == 400
    r = await client.post("/api/contests", headers=h, json={"title": "Yangi", "winners_count": 0})
    assert r.status_code == 422
    r = await client.post("/api/contests", headers=h, json={"title": "Yangi", "timezone": "Mars/Base"})
    assert r.status_code == 422
    r = await client.post("/api/contests", headers=h, json={"title": "Yangi konkurs", "start_at": "2030-01-10T10:00:00", "end_at": "2030-02-10T10:00:00", "min_referrals": 5})
    assert r.status_code == 201, r.text
    contest = r.json()
    assert contest["status"] == "DRAFT"
    assert contest["start_at"].startswith("2030-01-10T05:00:00")  # Tashkent 10:00 → UTC 05:00
    r = await client.post(f"/api/contests/{contest['id']}/actions/publish", headers=h)
    assert r.status_code == 200 and r.json()["status"] == "SCHEDULED"
    r = await client.post(f"/api/contests/{contest['id']}/actions/resume", headers=h)
    assert r.status_code == 400
    r = await client.patch(f"/api/contests/{contest['id']}", headers=h, json={"min_referrals": 3})
    assert r.json()["min_referrals"] == 3

    ch = await client.post(f"/api/contests/{contest['id']}/channels", headers=h, json={"title": "Kanal", "username": "@my_channel"})
    assert ch.status_code == 201 and ch.json()["invite_url"] == "https://t.me/my_channel"
    bad = await client.post(f"/api/contests/{contest['id']}/channels", headers=h, json={"title": "Kanal"})
    assert bad.status_code == 422
    v = await client.post(f"/api/channels/{ch.json()['id']}/verify", headers=h)
    assert v.json()["ok"] is True

    logs = await client.get("/api/logs", headers=h)
    actions = {i["action"] for i in logs.json()["items"]}
    assert {"contest.created", "contest.publish", "contest.updated", "channel.added"} <= actions


async def test_participants_filters_and_export(client, checker):
    await make_admin("boss", "super_admin")
    h = await login(client, "boss")
    c = await create_contest(min_referrals=1)
    inv, _ = await register(c.id, 1, checker)
    await register(c.id, 2, checker, code=inv.participant.referral_code)
    r = await client.get(f"/api/contests/{c.id}/participants", headers=h, params={"eligible": "true"})
    assert r.json()["total"] == 1 and r.json()["items"][0]["telegram_id"] == 1
    r = await client.get(f"/api/contests/{c.id}/participants", headers=h, params={"q": "user2"})
    assert r.json()["total"] == 1
    csv = await client.get(f"/api/contests/{c.id}/participants/export", headers=h, params={"format": "csv"})
    assert csv.status_code == 200 and "Telegram ID" in csv.content.decode("utf-8-sig")
    xlsx = await client.get(f"/api/contests/{c.id}/participants/export", headers=h, params={"format": "xlsx"})
    assert xlsx.content[:2] == b"PK"
    summary = await client.get(f"/api/contests/{c.id}/analytics/summary", headers=h)
    assert summary.json()["eligible_participants"] == 1 and summary.json()["active_referrals"] == 1


async def test_draw_endpoint(client, checker):
    await make_admin("boss", "super_admin")
    h = await login(client, "boss")
    c = await create_contest(min_referrals=0, winners_count=2)
    for i in range(5):
        await register(c.id, 300 + i, checker)
    assert (await client.post(f"/api/contests/{c.id}/draws", headers=h, json={})).status_code == 400  # still running
    await finish(c.id)
    r = await client.post(f"/api/contests/{c.id}/draws", headers=h, json={"winners_count": 2})
    assert r.status_code == 201, r.text
    draw = r.json()
    assert len(draw["winners"]) == 2
    assert (await client.post(f"/api/contests/{c.id}/draws", headers=h, json={})).status_code == 409
    assert (await client.get(f"/api/draws/{draw['id']}/verify", headers=h)).json()["valid"] is True
    # Every winner carries a ready plain-text congratulation, on each endpoint that returns the draw.
    for w in draw["winners"]:
        assert w["full_name"] in w["congrats_text"] and c.title in w["congrats_text"] and "{" not in w["congrats_text"]
    put = {"contest_id": c.id, "key": "winner_congrats", "text": "{winner_position}) {full_name} & <3 {first_name}"}
    assert (await client.put("/api/messages", headers=h, json=put)).status_code == 200  # plain text: "<" is fine
    again = (await client.get(f"/api/draws/{draw['id']}", headers=h)).json()
    listed = (await client.get(f"/api/contests/{c.id}/draws", headers=h)).json()[0]
    for w in (*again["winners"], *listed["winners"]):
        assert w["congrats_text"].startswith(f"{w['position']}) {w['full_name']} & <3 ")
    confirmed = await client.post(f"/api/draws/{draw['id']}/confirm", headers=h)
    assert confirmed.json()["status"] == "CONFIRMED"
    pdf = await client.get(f"/api/draws/{draw['id']}/export", headers=h, params={"format": "pdf"})
    assert pdf.content[:4] == b"%PDF"


async def test_admin_management_guards(client):
    boss = await make_admin("boss", "super_admin")
    h = await login(client, "boss")
    r = await client.patch(f"/api/admins/{boss.id}", headers=h, json={"role": "admin"})
    assert r.status_code == 400  # last super admin cannot be demoted
    r = await client.post("/api/admins", headers=h, json={"username": "new_admin", "password": "weak"})
    assert r.status_code == 422
    r = await client.post("/api/admins", headers=h, json={"username": "new_admin", "password": "GoodPassword123", "role": "moderator"})
    assert r.status_code == 201
    r = await client.post("/api/admins", headers=h, json={"username": "new_admin", "password": "GoodPassword123"})
    assert r.status_code == 409


async def test_health(client):
    r = await client.get("/api/health")
    assert r.status_code == 200 and r.json()["database"] == "ok"


async def test_next_winner_endpoint(client, checker):
    await make_admin("boss", "super_admin")
    await make_admin("mod", "moderator")
    h = await login(client, "boss")
    c = await create_contest(min_referrals=0, winners_count=2)
    for i in range(4):
        await register(c.id, 400 + i, checker)
    await finish(c.id)
    url = f"/api/contests/{c.id}/draws/next"
    assert (await client.post(url, headers=await login(client, "mod"), json={"position": 1})).status_code == 403
    assert (await client.post(url, headers=h, json={"position": 0})).status_code == 422
    s = (await client.get(f"/api/contests/{c.id}/eligible", headers=h)).json()
    assert (s["drawn_count"], s["winners_limit"], s["can_draw"]) == (0, 2, True)
    one = (await client.post(url, headers=h, json={"position": 1})).json()
    assert len(one["winners"]) == 1 and one["winners"][0]["congrats_text"]
    assert one["seed"] is None and one["status"] == "COMPLETED"  # the seed would reveal the next winner
    s = (await client.get(f"/api/contests/{c.id}/eligible", headers=h)).json()
    assert (s["drawn_count"], s["winners_limit"], s["can_draw"], s["existing_draw_id"]) == (1, 2, False, one["id"])
    two = (await client.post(url, headers=h, json={"position": 2})).json()
    assert two["winners"][0] == one["winners"][0] and len(two["winners"]) == 2
    assert (await client.post(url, headers=h, json={"position": 3})).status_code == 400
    assert (await client.get(f"/api/draws/{one['id']}/verify", headers=h)).json()["valid"] is True
    assert (await client.post(f"/api/draws/{one['id']}/confirm", headers=h)).json()["seed"]
