"""Shared test configuration.

Environment variables are set *before* any ``app`` import so Settings and the
engine pick up the test database. Integration tests use SQLite (aiosqlite) by
default; set TEST_DATABASE_URL=postgresql+asyncpg://... to run them on PostgreSQL.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "backend", Path("/app")):
    if (candidate / "app").is_dir() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_TMP = Path(tempfile.mkdtemp(prefix="giveaway-tests-"))
os.environ.setdefault("SECRET_KEY", "test-secret-key-that-is-long-enough-1234567890")
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", f"sqlite+aiosqlite:///{_TMP / 'test.db'}")
os.environ.setdefault("BOT_TOKEN", "123456:TEST-TOKEN-abcdefghijklmnopqrstuvwxyz")
os.environ.setdefault("BOT_USERNAME", "TestGiveawayBot")
os.environ["MEDIA_DIR"] = str(_TMP / "media")
os.environ["REDIS_URL"] = ""
os.environ["LOG_JSON"] = "false"
os.environ["INITIAL_ADMIN_USERNAME"] = ""
os.environ["INITIAL_ADMIN_PASSWORD"] = ""
os.environ["LOGIN_RATE_LIMIT_PER_MINUTE"] = "1000"
os.environ["RATE_LIMIT_PER_MINUTE"] = "10000"

# Never read a developer's .env from the working directory: Settings uses
# env_ignore_empty=True, so the blank values above would be ignored and the
# .env values (real Redis host, INITIAL_ADMIN_*) would win.
from app.core.config import Settings  # noqa: E402

Settings.model_config["env_file"] = None
