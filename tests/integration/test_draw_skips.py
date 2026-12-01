"""Whoever is blocked or has left a channel when their turn comes must never win."""
from __future__ import annotations

import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.models import AdminActivityLog, Channel, Contest, ContestParticipant, Winner, WinnerDraw
from app.services import draw_algorithm, draw_service
from app.services import referral_service as rs
from app.services.referral_service import now_utc
from app.services.telegram_api import TelegramAPIError, TelegramClient
from tests.integration.conftest import CHATS, create_contest, finish, register
from tests.integration.test_api import client, login, make_admin  # noqa: F401
from tests.integration.test_contests_and_draws import _admin_id, _next


async def _setup(checker, people=6, winners=3, **kw):
    """Finished contest; returns (contest_id, admin_id, {participant_id: telegram_id})."""
    c = await create_contest(min_referrals=0, winners_count=winners, **kw)
    ids = {}
    for tg in range(10, 10 + people):
        join, _ = await register(c.id, tg, checker)
        ids[join.participant.id] = tg
    admin_id = await _admin_id()
    await finish(c.id)
    return c.id, admin_id, ids


def _sequence(draw):
    return draw_algorithm.select_winners(draw.eligible_snapshot, len(draw.eligible_snapshot), draw.seed)


async def _block(contest_id, pid, blocked=True):
    async with SessionLocal() as s:
        contest = await s.get(Contest, contest_id)
        await rs.set_participant_blocked(s, await s.get(ContestParticipant, pid), contest, blocked, "test")
        await s.commit()


def _winners(draw):
    return [w.participant_id for w in draw.winners]


async def test_left_after_the_end_is_skipped_although_the_contest_is_frozen(checker):
    cid, admin, ids = await _setup(checker)
    seq = _sequence(await _next(cid, 1, admin, checker))
    checker.leave(CHATS[1], ids[seq[1]])
    async with SessionLocal() as s:
        assert (await s.get(ContestParticipant, seq[1])).is_subscribed  # frozen: the database does not know
    draw = await _next(cid, 2, admin, checker)
    assert _winners(draw) == [seq[0], seq[2]]
    assert draw.skipped == [{"order": 2, "participant_id": seq[1], "reason": "left_channel"}]
    assert draw_service.verify_draw(draw)["valid"]
    checker.join(CHATS[1], ids[seq[1]])  # coming back later does not restore the turn
    draw = await _next(cid, 3, admin, checker)
    assert _winners(draw) == [seq[0], seq[2], seq[3]] and draw_service.verify_draw(draw)["valid"]


async def test_blocked_between_winners_is_skipped_for_good(checker):
    cid, admin, _ = await _setup(checker)
    seq = _sequence(await _next(cid, 1, admin, checker))
    await _block(cid, seq[1])
    await _block(cid, seq[2])
    draw = await _next(cid, 2, admin, checker)
    assert _winners(draw) == [seq[0], seq[3]]
    assert [(x["order"], x["reason"]) for x in draw.skipped] == [(2, "blocked"), (3, "blocked")]
    await _block(cid, seq[1], blocked=False)
    draw = await _next(cid, 3, admin, checker)
    assert _winners(draw)[-1] == seq[4] and draw_service.verify_draw(draw)["valid"]


async def test_first_winner_is_checked_too(checker):
    cid, admin, ids = await _setup(checker, people=5)
    stays = next(iter(ids))
    for pid, tg in ids.items():
        if pid != stays:
            checker.leave(CHATS[0], tg)
    draw = await _next(cid, 1, admin, checker)
    assert _winners(draw) == [stays] and draw_service.verify_draw(draw)["valid"]
    assert {x["participant_id"] for x in draw.skipped} <= set(ids) - {stays}


async def test_blocked_while_telegram_answers(checker):
    cid, admin, ids = await _setup(checker)
    seq = _sequence(await _next(cid, 1, admin, checker))

    async def slow(chat, tg):
        if tg == ids[seq[1]]:
            async with SessionLocal() as other:
                (await other.get(ContestParticipant, seq[1])).is_blocked = True
                await other.commit()
        return await checker(chat, tg)

    async with SessionLocal() as s:
        if s.get_bind().dialect.name != "postgresql":
            pytest.skip("SQLite has a single writer")
        draw = await draw_service.draw_next(s, cid, admin, 2, slow)
    assert _winners(draw) == [seq[0], seq[2]] and draw.skipped[0]["reason"] == "blocked"


@pytest.mark.parametrize("failure", ["api_error", "timeout"])
async def test_unverifiable_contender_stops_the_click_and_stores_nothing(checker, monkeypatch, failure):
    cid, admin, ids = await _setup(checker)
    broken = checker
    if failure == "timeout":
        monkeypatch.setattr(draw_service, "CHECK_TIMEOUT", 0.01)

        async def broken(chat, tg):
            await asyncio.sleep(5)
    else:
        checker.broken.add(CHATS[0])
    with pytest.raises(draw_service.DrawRejected, match="Kanal 1"):
        await _next(cid, 1, admin, broken)
    async with SessionLocal() as s:
        assert await s.scalar(select(func.count()).select_from(WinnerDraw)) == 0
    checker.broken.clear()
    seq = _sequence(await _next(cid, 1, admin, checker))
    checker.leave(CHATS[0], ids[seq[1]])  # a skip found before the failure is not stored either
    failing = ids[seq[2]]

    async def partly(chat, tg):
        return None if tg == failing else await checker(chat, tg)

    with pytest.raises(draw_service.DrawRejected):
        await _next(cid, 2, admin, partly)
    async with SessionLocal() as s:
        draw = await s.scalar(select(WinnerDraw))
        assert draw.skipped == [] and _winners(draw) == [seq[0]]
    assert _winners(await _next(cid, 2, admin, checker)) == [seq[0], seq[2]]  # same sequence goes on


async def test_everybody_left_ends_the_draw(checker):
    cid, admin, ids = await _setup(checker, people=4, winners=4)
    first = await _next(cid, 1, admin, checker)
    for tg in ids.values():
        checker.leave(CHATS[0], tg)
    for _ in range(2):
        with pytest.raises(draw_service.DrawRejected):
            await _next(cid, 2, admin, checker)
    async with SessionLocal() as s:
        draw, contest = await s.get(WinnerDraw, first.id), await s.get(Contest, cid)
        assert _winners(draw) == _winners(first) and len(draw.skipped) == 3
        assert draw_service.winners_limit(contest, draw) == 1
        assert draw_service.verify_draw(draw)["valid"]
        assert await s.scalar(select(func.count()).select_from(AdminActivityLog).where(AdminActivityLog.action == "draw.exhausted")) == 1


async def test_nobody_left_for_the_first_winner_stores_nothing(checker):
    cid, admin, ids = await _setup(checker, people=2)
    for tg in ids.values():
        checker.leave(CHATS[0], tg)
    with pytest.raises(draw_service.DrawRejected):
        await _next(cid, 1, admin, checker)
    async with SessionLocal() as s:
        assert await s.scalar(select(func.count()).select_from(WinnerDraw)) == 0


async def test_bulk_draw_skips_too(checker):
    cid, admin, ids = await _setup(checker, people=6, winners=5)
    gone = list(ids)[:3]
    for pid in gone:
        checker.leave(CHATS[0], ids[pid])
    async with SessionLocal() as s:
        draw = await draw_service.run_draw(s, cid, admin, None, checker)
    assert set(_winners(draw)) == set(ids) - set(gone) and draw.winners_requested == 3
    assert draw_service.verify_draw(draw)["valid"]


async def test_membership_is_not_asked_when_it_does_not_matter(checker):
    cid, admin, ids = await _setup(checker, require_subscription_for_eligibility=False)
    for tg in ids.values():
        checker.leave(CHATS[0], tg)
    calls = checker.calls
    draw = await _next(cid, 1, admin, checker)
    assert not draw.skipped and checker.calls == calls


async def test_channel_added_after_the_end_is_not_required(checker):
    cid, admin, _ = await _setup(checker)
    async with SessionLocal() as s:
        contest = await s.get(Contest, cid)
        contest.end_at = now_utc()
        await s.flush()
        s.add(Channel(contest_id=cid, title="Keyin", username="later", invite_url="https://t.me/later", sort_order=9,
                      created_at=now_utc() + timedelta(seconds=1)))
        await s.commit()
    draw = await _next(cid, 1, admin, checker)
    assert not draw.skipped
    seq = _sequence(draw)
    async with SessionLocal() as s:
        tg = (await s.get(ContestParticipant, seq[1])).user.telegram_id
    checker.leave(CHATS[0], tg)  # the original channels are still required
    assert (await _next(cid, 2, admin, checker)).skipped[0]["participant_id"] == seq[1]


@pytest.mark.parametrize("tamper", ["drop", "move", "duplicate", "beyond", "other_person"])
async def test_tampered_skips_are_detected(checker, tamper):
    cid, admin, ids = await _setup(checker)
    seq = _sequence(await _next(cid, 1, admin, checker))
    checker.leave(CHATS[0], ids[seq[1]])
    draw = await _next(cid, 2, admin, checker)
    skip = draw.skipped[0]
    forged = {
        "drop": [], "move": [{**skip, "order": 1}], "duplicate": [skip, skip], "beyond": [{**skip, "order": 9}],
        "other_person": [{**skip, "participant_id": seq[4]}],
    }[tamper]
    async with SessionLocal() as s:
        stored = await s.get(WinnerDraw, draw.id)
        stored.skipped = forged
        await s.commit()
        assert draw_service.verify_draw(stored)["valid"] is False
    with pytest.raises(draw_service.DrawRejected):
        await _next(cid, 3, admin, checker)
    async with SessionLocal() as s:
        assert await s.scalar(select(func.count()).select_from(Winner)) == 2


async def test_simultaneous_clicks_with_a_skip(checker):
    cid, admin, ids = await _setup(checker)
    seq = _sequence(await _next(cid, 1, admin, checker))
    checker.leave(CHATS[0], ids[seq[1]])
    draws = await asyncio.gather(*(_next(cid, 2, admin, checker) for _ in range(4)))
    assert {tuple(_winners(d)) for d in draws} == {(seq[0], seq[2])}
    assert all(len(d.skipped) == 1 for d in draws)


async def test_api_shows_who_was_skipped_but_not_the_seed(client, checker, monkeypatch):  # noqa: F811
    await make_admin("boss", "super_admin")
    h = await login(client, "boss")
    cid, _, ids = await _setup(checker)
    from app.main import app

    monkeypatch.setattr(app.state.telegram, "is_member", checker, raising=False)
    url = f"/api/contests/{cid}/draws/next"
    one = (await client.post(url, headers=h, json={"position": 1})).json()
    assert one["skipped"] == []
    async with SessionLocal() as s:
        seq = _sequence(await s.get(WinnerDraw, one["id"]))
    checker.leave(CHATS[0], ids[seq[1]])
    two = (await client.post(url, headers=h, json={"position": 2})).json()
    assert two["seed"] is None and [w["participant_id"] for w in two["winners"]] == [seq[0], seq[2]]
    (skip,) = two["skipped"]
    assert skip["telegram_id"] == ids[seq[1]] and skip["reason"] == "left_channel" and skip["full_name"]
    assert (await client.get(f"/api/draws/{one['id']}", headers=h)).json()["skipped"] == two["skipped"]
    checker.broken.add(CHATS[0])
    r = await client.post(url, headers=h, json={"position": 3})
    assert r.status_code == 400 and "Kanal 1" in r.json()["detail"]


@pytest.mark.parametrize(("code", "text", "expected"), [
    (400, "Bad Request: PARTICIPANT_ID_INVALID", False), (400, "Bad Request: user not found", False),
    (400, "Bad Request: member not found", False), (400, "Bad Request: chat not found", None),
    (400, "Bad Request: member list is inaccessible", None), (403, "Forbidden", None), (0, "timeout", None),
])
async def test_api_client_tells_gone_accounts_from_errors(monkeypatch, code, text, expected):
    tg = TelegramClient("1:test")

    async def call(*_a, **_kw):
        raise TelegramAPIError(code, text)

    monkeypatch.setattr(tg, "call", call)
    assert await tg.is_member("@x", 1) is expected
    await tg.close()


@pytest.mark.parametrize("kw", [{"require_subscription_for_eligibility": False}, {"channels": []}])
async def test_blocked_is_skipped_without_any_channel_to_check(checker, kw):
    cid, admin, _ = await _setup(checker, **kw)
    seq = _sequence(await _next(cid, 1, admin, checker))
    await _block(cid, seq[1])
    draw = await _next(cid, 2, admin, checker)
    assert _winners(draw) == [seq[0], seq[2]] and draw.skipped[0]["reason"] == "blocked"
