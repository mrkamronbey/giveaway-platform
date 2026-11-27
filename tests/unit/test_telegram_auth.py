import json
import time
from urllib.parse import urlencode

import pytest

from app.core.telegram_auth import InitDataError, sign_init_data, verify_init_data

TOKEN = "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11"


def make_init_data(token=TOKEN, auth_date=None, user_id=42, **overrides):
    fields = {
        "query_id": "AAHdF6IQAAAAAN0XohDhrOrc",
        "user": json.dumps({"id": user_id, "first_name": "Ali", "username": "ali"}, separators=(",", ":")),
        "auth_date": str(int(auth_date if auth_date is not None else time.time())),
    }
    fields.update(overrides)
    fields["hash"] = sign_init_data(fields, token)
    return urlencode(fields)


def test_valid_init_data():
    user = verify_init_data(make_init_data(), TOKEN)
    assert user.id == 42
    assert user.username == "ali"


def test_tampered_user_rejected():
    data = make_init_data().replace("%22id%22%3A42", "%22id%22%3A43")
    with pytest.raises(InitDataError, match="invalid_hash"):
        verify_init_data(data, TOKEN)


def test_wrong_bot_token_rejected():
    with pytest.raises(InitDataError, match="invalid_hash"):
        verify_init_data(make_init_data(token="999:other"), TOKEN)


def test_expired_rejected():
    old = time.time() - 7200
    with pytest.raises(InitDataError, match="expired"):
        verify_init_data(make_init_data(auth_date=old), TOKEN, max_age_seconds=3600)


def test_future_auth_date_rejected():
    with pytest.raises(InitDataError, match="future"):
        verify_init_data(make_init_data(auth_date=time.time() + 3600), TOKEN)


def test_missing_hash_and_empty():
    with pytest.raises(InitDataError):
        verify_init_data("auth_date=1&user=%7B%7D", TOKEN)
    with pytest.raises(InitDataError):
        verify_init_data("", TOKEN)


def test_duplicate_field_rejected():
    data = make_init_data() + "&auth_date=1"
    with pytest.raises(InitDataError):
        verify_init_data(data, TOKEN)
