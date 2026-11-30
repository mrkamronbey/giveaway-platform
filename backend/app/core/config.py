from __future__ import annotations

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True)

    ENVIRONMENT: str = "production"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    LOG_JSON: bool = True

    SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 720

    DATABASE_URL: str
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    REDIS_URL: str | None = None

    BOT_TOKEN: str
    BOT_USERNAME: str
    TELEGRAM_API_BASE: str = "https://api.telegram.org"

    PUBLIC_BASE_URL: str = ""  # e.g. https://giveaway.example.uz
    WEBAPP_URL: str = ""  # e.g. https://giveaway.example.uz/webapp
    CORS_ORIGINS: str = ""

    DEFAULT_TIMEZONE: str = "Asia/Tashkent"
    DEFAULT_LANGUAGE: str = "uz"
    DEFAULT_COUNTRY_CODE: str = "998"
    WEBAPP_AUTH_MAX_AGE: int = 3600

    MEMBERSHIP_CHECK_INTERVAL_MINUTES: int = 60
    MEMBERSHIP_CHECK_BATCH_SIZE: int = 500
    MEMBERSHIP_CHECK_RPS: float = 20.0
    CONTEST_TICK_SECONDS: int = 30
    REGISTRATION_FOLLOWUP_DELAY: float = 2.5

    RATE_LIMIT_PER_MINUTE: int = 240
    LOGIN_RATE_LIMIT_PER_MINUTE: int = 10

    MEDIA_DIR: str = "/app/media"
    MAX_UPLOAD_MB: int = 5

    INITIAL_ADMIN_USERNAME: str | None = None
    INITIAL_ADMIN_PASSWORD: str | None = None
    INITIAL_ADMIN_TELEGRAM_ID: int | None = None

    @field_validator("SECRET_KEY")
    @classmethod
    def _secret_len(cls, v: str) -> str:
        if len(v) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters")
        return v

    @field_validator("SECRET_KEY", "BOT_TOKEN")
    @classmethod
    def _not_placeholder(cls, v: str) -> str:
        if "CHANGE_ME" in v:
            raise ValueError("still has the .env.example placeholder, set a real value in .env")
        return v

    @field_validator("BOT_USERNAME")
    @classmethod
    def _strip_at(cls, v: str) -> str:
        return v.lstrip("@")

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")

    def referral_link(self, code: str) -> str:
        return f"https://t.me/{self.BOT_USERNAME}?start={code}"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
