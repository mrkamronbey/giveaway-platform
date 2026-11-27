import time
from datetime import timedelta

import pytest

from app.core import permissions as P
from app.core.passwords import hash_password, validate_password_strength, verify_password
from app.core.tokens import TokenError, create_access_token, decode_access_token, sign_media, verify_media
from app.services.templating import humanize_duration_uz, render_template, unknown_placeholders

SECRET = "x" * 40


def test_password_hash_roundtrip():
    h = hash_password("Correct-Horse-9", iterations=1000)
    assert verify_password("Correct-Horse-9", h)
    assert not verify_password("wrong", h)
    assert not verify_password("Correct-Horse-9", "garbage")
    assert hash_password("same", iterations=1000) != hash_password("same", iterations=1000)  # salted


def test_password_strength():
    assert validate_password_strength("short1")
    assert validate_password_strength("onlyletterslong")
    assert not validate_password_strength("GoodPassword123")


def test_jwt_roundtrip_and_tamper():
    token = create_access_token(7, SECRET, expires_minutes=5)
    assert decode_access_token(token, SECRET)["admin_id"] == 7
    with pytest.raises(TokenError):
        decode_access_token(token, "y" * 40)
    with pytest.raises(TokenError):
        decode_access_token(token[:-2] + "aa", SECRET)


def test_jwt_expired():
    token = create_access_token(7, SECRET, expires_minutes=-1)
    with pytest.raises(TokenError, match="expired"):
        decode_access_token(token, SECRET)


def test_signed_media_urls():
    exp, sig = sign_media("avatar:1", SECRET)
    assert verify_media("avatar:1", exp, sig, SECRET)
    assert not verify_media("avatar:2", exp, sig, SECRET)
    assert not verify_media("avatar:1", exp, sig, SECRET, now=exp + 1)
    assert not verify_media("avatar:1", int(time.time()) + 999999, sig, SECRET)


def test_permissions():
    assert P.has_permission(["*"], P.ADMINS_MANAGE)
    admin = P.DEFAULT_ROLES[P.ROLE_ADMIN]["permissions"]
    assert P.has_permission(admin, P.WINNERS_DRAW)
    assert not P.has_permission(admin, P.ADMINS_MANAGE)
    mod = P.DEFAULT_ROLES[P.ROLE_MODERATOR]["permissions"]
    assert not P.has_permission(mod, P.WINNERS_DRAW)
    assert not P.has_permission(mod, P.PARTICIPANTS_PHONE)


def test_render_template_escapes_and_keeps_unknown():
    out = render_template("Salom {first_name}! {unknown} {valid_referrals}", {"first_name": "<b>Ali</b>", "valid_referrals": 3})
    assert out == "Salom &lt;b&gt;Ali&lt;/b&gt;! {unknown} 3"
    assert unknown_placeholders("{first_name} {nope}") == {"nope"}


def test_humanize_duration():
    assert humanize_duration_uz(timedelta(days=2, hours=3, minutes=15)) == "2 kun 3 soat 15 daqiqa"
    assert humanize_duration_uz(timedelta(seconds=30)) == "1 daqiqa"
    assert humanize_duration_uz(timedelta(hours=5)) == "5 soat"
    assert humanize_duration_uz(timedelta(seconds=-5)) == "0 daqiqa"
