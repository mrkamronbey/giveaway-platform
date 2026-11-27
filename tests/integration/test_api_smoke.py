"""Smoke test for every HTTP endpoint the admin panel / Web App uses.

The focused tests in ``test_api.py`` cover business rules; this module makes
sure each route actually executes end-to-end (no lazy-load / MissingGreenlet,
serialization or SQL dialect errors) and returns the documented shape.
"""
from __future__ import annotations

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from app.core.config import get_settings  # noqa: E402
from app.core.tokens import sign_media  # noqa: E402
from tests.integration.conftest import CHATS, create_contest, register  # noqa: E402
from tests.integration.test_api import client, login, make_admin  # noqa: E402, F401

PNG_1PX = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)


async def _seed(checker):
    """Contest with 2 channels, an inviter with 2 valid + 1 inactive referral."""
    c = await create_contest(min_referrals=2, winners_count=1)
    inviter, _ = await register(c.id, 1000, checker)
    code = inviter.participant.referral_code
    for tg in (1001, 1002, 1003):
        await register(c.id, tg, checker, code=code)
    await register(c.id, 1004, checker)  # registered, no referrals
    return c, inviter.participant.id


async def test_every_endpoint_super_admin(client, checker):  # noqa: F811
    boss = await make_admin("boss", "super_admin")
    h = await login(client, "boss")
    c, inviter_pid = await _seed(checker)
    cid = c.id

    async def ok(method: str, url: str, expected: int = 200, **kw):
        r = await client.request(method, url, headers=h, **kw)
        assert r.status_code == expected, f"{method} {url} -> {r.status_code}: {r.text[:500]}"
        return r

    # ---- auth
    me = (await ok("GET", "/api/auth/me")).json()
    assert me["username"] == "boss" and "winners.draw" in me["permissions"]

    # ---- contests
    page = (await ok("GET", "/api/contests")).json()
    assert page["total"] == 1 and page["items"][0]["participants_count"] == 5
    assert (await ok("GET", "/api/contests", params={"status_filter": "ACTIVE", "include_archived": "true"})).json()["total"] == 1
    got = (await ok("GET", f"/api/contests/{cid}")).json()
    assert got["eligible_count"] == 1 and got["status"] == "ACTIVE"
    banner = await ok("POST", f"/api/contests/{cid}/banner", files={"file": ("b.png", PNG_1PX, "image/png")})
    assert banner.json()["banner_url"].startswith("/media/banners/")
    await ok("POST", f"/api/contests/{cid}/banner", 400, files={"file": ("x.txt", b"not an image", "text/plain")})

    # ---- channels
    chans = (await ok("GET", f"/api/contests/{cid}/channels")).json()
    assert [ch["username"] for ch in chans] == [x.lstrip("@") for x in CHATS]
    assert len((await ok("GET", f"/api/contests/{cid}/channels/active")).json()) == 2
    new_ch = (await ok("POST", f"/api/contests/{cid}/channels", 201, json={"title": "Uchinchi", "chat_id": -100555, "invite_url": "https://t.me/+abc"})).json()
    upd = (await ok("PATCH", f"/api/channels/{new_ch['id']}", json={"title": "Uchinchi kanal", "is_active": False})).json()
    assert upd["title"] == "Uchinchi kanal" and upd["is_active"] is False
    ids = [ch["id"] for ch in chans] + [new_ch["id"]]
    reordered = (await ok("POST", f"/api/contests/{cid}/channels/reorder", json={"ids": list(reversed(ids))})).json()
    assert [ch["id"] for ch in reordered] == list(reversed(ids))
    await ok("POST", f"/api/contests/{cid}/channels/reorder", 400, json={"ids": [ids[0]]})
    assert (await ok("POST", f"/api/channels/{new_ch['id']}/verify")).json()["ok"] is True
    await ok("DELETE", f"/api/channels/{new_ch['id']}", 204)
    await ok("PATCH", f"/api/channels/{new_ch['id']}", 404, json={"title": "x"})

    # ---- participants
    plist = (await ok("GET", f"/api/contests/{cid}/participants", params={"sort": "valid_referrals", "order": "desc"})).json()
    assert plist["total"] == 5 and plist["items"][0]["id"] == inviter_pid
    assert plist["items"][0]["valid_referrals"] == 3
    for params in (
        {"registered": "true", "subscribed": "true", "blocked": "false"},
        {"q": "1000"}, {"q": "@user1001"}, {"date_from": "2000-01-01", "date_to": "2100-01-01"},
        {"sort": "full_name", "order": "asc", "page": 2, "page_size": 2},
    ):
        await ok("GET", f"/api/contests/{cid}/participants", params=params)
    stats = (await ok("GET", f"/api/contests/{cid}/participants/stats")).json()
    assert stats["total_participants"] == 5 and stats["active_referrals"] == 3
    detail = (await ok("GET", f"/api/participants/{inviter_pid}")).json()
    assert detail["participant"]["id"] == inviter_pid and len(detail["invited"]) == 3 and detail["invited_by"] is None
    invited_pid = detail["invited"][0]["id"]
    assert (await ok("GET", f"/api/participants/{invited_pid}")).json()["invited_by"]["id"] == inviter_pid
    await ok("GET", "/api/participants/999999", 404)

    blocked = (await ok("POST", f"/api/participants/{invited_pid}/block", json={"blocked": True, "reason": "spam"})).json()
    assert blocked["is_blocked"] is True and blocked["status"] == "blocked"
    assert (await ok("GET", f"/api/participants/{inviter_pid}")).json()["participant"]["valid_referrals"] == 2
    unblocked = (await ok("POST", f"/api/participants/{invited_pid}/block", json={"blocked": False})).json()
    assert unblocked["is_blocked"] is False
    assert (await ok("GET", f"/api/participants/{inviter_pid}")).json()["participant"]["valid_referrals"] == 3

    # ---- referrals
    refs = (await ok("GET", f"/api/contests/{cid}/referrals")).json()
    assert refs["total"] == 3 and refs["items"][0]["inviter"]["id"] == inviter_pid
    for params in ({"status": "VALID"}, {"inviter_id": inviter_pid}, {"q": "user100"}, {"q": "1001"}):
        assert (await ok("GET", f"/api/contests/{cid}/referrals", params=params)).json()["total"] >= 1
    rstats = (await ok("GET", f"/api/contests/{cid}/referrals/stats")).json()
    assert rstats["by_status"]["VALID"] == 3 and rstats["top_inviters"][0]["id"] == inviter_pid
    history = (await ok("GET", f"/api/referrals/{refs['items'][0]['id']}/history")).json()
    assert [h_["new_status"] for h_ in history][:2] == ["PENDING", "VALID"]
    await ok("GET", "/api/referrals/999999/history", 404)

    # ---- analytics
    dash = (await ok("GET", "/api/dashboard")).json()
    assert dash["contests_total"] == 1 and dash["unique_users"] == 5
    assert (await ok("GET", f"/api/contests/{cid}/analytics/summary")).json()["eligible_participants"] == 1
    regs = (await ok("GET", f"/api/contests/{cid}/analytics/registrations", params={"days": 7})).json()
    assert len(regs) == 7 and sum(d["value"] for d in regs) == 5
    vrefs = (await ok("GET", f"/api/contests/{cid}/analytics/referrals", params={"days": 7})).json()
    assert sum(d["value"] for d in vrefs) == 3
    dist = (await ok("GET", f"/api/contests/{cid}/analytics/eligibility")).json()
    assert sum(b["value"] for b in dist) == 5

    # ---- winners / draws
    elig = (await ok("GET", f"/api/contests/{cid}/eligible")).json()
    assert elig["eligible_count"] == 1 and elig["can_draw"] is True and elig["existing_draw_id"] is None
    lb = (await ok("GET", f"/api/contests/{cid}/leaderboard", params={"q": "user", "eligible": "true"})).json()
    assert lb["total"] == 1 and lb["items"][0]["id"] == inviter_pid
    pool = (await ok("GET", f"/api/contests/{cid}/draw-pool", params={"limit": 10})).json()
    assert [p["id"] for p in pool] == [inviter_pid]
    draw = (await ok("POST", f"/api/contests/{cid}/draws", 201, json={})).json()
    assert [w["participant_id"] for w in draw["winners"]] == [inviter_pid] and draw["initiated_by"] == "boss"
    draws = (await ok("GET", f"/api/contests/{cid}/draws")).json()
    assert [d["id"] for d in draws] == [draw["id"]]
    assert (await ok("GET", f"/api/draws/{draw['id']}")).json()["winners"][0]["telegram_id"] == 1000
    assert (await ok("GET", f"/api/draws/{draw['id']}/verify")).json()["valid"] is True
    assert (await ok("POST", f"/api/draws/{draw['id']}/confirm")).json()["status"] == "CONFIRMED"
    csv = await ok("GET", f"/api/draws/{draw['id']}/export", params={"format": "csv"})
    assert "1000" in csv.content.decode("utf-8-sig")
    await ok("GET", "/api/draws/999999", 404)
    assert (await ok("GET", f"/api/contests/{cid}/eligible")).json()["existing_draw_id"] == draw["id"]

    # ---- bot messages
    msgs = (await ok("GET", "/api/messages")).json()
    assert any(m["key"] == "welcome" for m in msgs)
    g = (await ok("PUT", "/api/messages", json={"key": "welcome", "text": "Salom {first_name} {nomalum}"})).json()
    assert g["unknown_variables"] == ["nomalum"]
    cm = (await ok("PUT", "/api/messages", json={"contest_id": cid, "key": "welcome", "text": "Konkurs: {contest_title}"})).json()
    welcome = next(m for m in (await ok("GET", "/api/messages", params={"contest_id": cid})).json() if m["key"] == "welcome")
    assert welcome["effective_text"] == "Konkurs: {contest_title}" and welcome["global_id"] == g["id"]
    await ok("PUT", "/api/messages", 400, json={"key": "no_such_key", "text": "x"})
    await ok("DELETE", f"/api/messages/{cm['id']}", 204)
    await ok("DELETE", f"/api/messages/{cm['id']}", 404)
    variables = (await ok("GET", "/api/messages/variables")).json()
    assert "referral_link" in variables
    prev = (await ok("POST", "/api/messages/preview", json={"text": "<b>{first_name}</b> {x}"})).json()
    assert prev["rendered"] == "<b>Alisher</b> {x}" and prev["unknown_variables"] == ["x"]

    # ---- admins
    roles = (await ok("GET", "/api/admins/roles")).json()
    assert {r["name"] for r in roles} == {"super_admin", "admin", "moderator"}
    new = (await ok("POST", "/api/admins", 201, json={"username": "Helper", "telegram_id": 777, "role": "moderator"})).json()
    assert new["username"] == "helper" and new["role"] == "moderator"
    promoted = (await ok("PATCH", f"/api/admins/{new['id']}", json={"role": "admin", "full_name": "Yordamchi"})).json()
    assert promoted["role"] == "admin" and promoted["full_name"] == "Yordamchi"
    await ok("POST", "/api/admins", 201, json={"username": "other", "telegram_id": 888, "role": "moderator"})
    await ok("PATCH", f"/api/admins/{new['id']}", 409, json={"telegram_id": 888})
    assert len((await ok("GET", "/api/admins")).json()) == 3
    await ok("PATCH", f"/api/admins/{boss.id}", 400, json={"is_active": False})

    # ---- settings
    settings_rows = (await ok("GET", "/api/settings")).json()
    assert any(s["key"] == "membership_check_interval_minutes" for s in settings_rows)
    s = (await ok("PUT", "/api/settings/membership_check_batch_size", json={"value": 100})).json()
    assert s["value"] == 100
    await ok("PUT", "/api/settings/membership_check_batch_size", 422, json={"value": -1})
    await ok("PUT", "/api/settings/unknown", 400, json={"value": 1})

    # ---- logs
    logs = (await ok("GET", "/api/logs", params={"action": "draw", "page_size": 100})).json()
    assert {"draw.started", "draw.completed", "draw.confirmed", "draw.exported"} <= {i["action"] for i in logs["items"]}
    assert all(i["admin_username"] == "boss" for i in logs["items"])
    await ok("GET", "/api/logs", params={"admin_id": boss.id, "entity_type": "contest"})

    # ---- media proxy (signed URL)
    exp, sig = sign_media("avatar:1000", get_settings().SECRET_KEY)
    await ok("GET", f"/api/media/avatar/1000?exp={exp}&sig={sig}", 404)  # FakeTelegram has no photo
    await ok("GET", f"/api/media/avatar/1000?exp={exp}&sig=bad", 403)

    # ---- lifecycle end: finish + archive
    await ok("DELETE", f"/api/contests/{cid}", 400)  # active contests cannot be archived
    assert (await ok("POST", f"/api/contests/{cid}/actions/end")).json()["status"] == "FINISHED"
    await ok("POST", f"/api/contests/{cid}/actions/nonsense", 400)
    await ok("DELETE", f"/api/contests/{cid}", 204)
    await ok("GET", f"/api/contests/{cid}", 404)

    # ---- change password invalidates the old token
    r = await ok("POST", "/api/auth/change-password", json={"current_password": "Str0ng-Password!", "new_password": "An0ther-Str0ng-Pass"})
    assert "Parol" in r.json()["detail"]
    assert (await client.get("/api/auth/me", headers=h)).status_code == 401


async def test_moderator_read_only_endpoints(client, checker):  # noqa: F811
    await make_admin("mod", "moderator")
    h = await login(client, "mod")
    c, inviter_pid = await _seed(checker)
    for url in (
        f"/api/contests/{c.id}", f"/api/contests/{c.id}/channels", f"/api/contests/{c.id}/participants",
        f"/api/participants/{inviter_pid}", f"/api/contests/{c.id}/referrals", f"/api/contests/{c.id}/leaderboard",
        f"/api/contests/{c.id}/eligible", f"/api/contests/{c.id}/analytics/summary", "/api/dashboard", "/api/messages",
        "/api/settings",
    ):
        r = await client.get(url, headers=h)
        assert r.status_code == 200, f"{url}: {r.status_code} {r.text[:300]}"
    lb = (await client.get(f"/api/contests/{c.id}/leaderboard", headers=h)).json()
    assert all(item["phone"] is None or "*" in item["phone"] for item in lb["items"])
    for method, url in (
        ("POST", f"/api/participants/{inviter_pid}/block"), ("PUT", "/api/messages"), ("PUT", "/api/settings/maintenance_mode"),
        ("GET", "/api/logs"), ("GET", "/api/admins"), ("POST", f"/api/contests/{c.id}/actions/pause"),
    ):
        r = await client.request(method, url, headers=h, json={"blocked": True, "key": "welcome", "text": "x", "value": True})
        assert r.status_code == 403, f"{method} {url}: {r.status_code}"


async def test_sse_stream_requires_token(client):  # noqa: F811
    c = await create_contest()
    r = await client.get(f"/api/contests/{c.id}/analytics/stream")
    assert r.status_code == 401
    r = await client.get(f"/api/contests/{c.id}/analytics/stream", params={"token": "garbage"})
    assert r.status_code == 401
