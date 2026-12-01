"""Pydantic v2 request/response schemas."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Generic, Literal, TypeVar
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.services.telegram_html import html_error

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class Message(BaseModel):
    detail: str


# ------------------------------------------------------------------- auth/admin


class LoginIn(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class WebAppAuthIn(BaseModel):
    init_data: str = Field(min_length=10, max_length=8192)


class RoleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    title: str
    permissions: list[str]


class AdminOut(BaseModel):
    id: int
    username: str
    full_name: str | None
    telegram_id: int | None
    role: str
    role_title: str
    permissions: list[str]
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    admin: AdminOut


_USERNAME_RE = re.compile(r"^[a-zA-Z0-9_.-]{3,64}$")


class AdminCreate(BaseModel):
    username: str
    full_name: str | None = Field(default=None, max_length=128)
    password: str | None = Field(default=None, max_length=256)
    telegram_id: int | None = Field(default=None, gt=0)
    role: Literal["super_admin", "admin", "moderator"] = "admin"

    @field_validator("username")
    @classmethod
    def _username(cls, v: str) -> str:
        if not _USERNAME_RE.match(v):
            raise ValueError("Login faqat lotin harflari, raqamlar va _ . - belgilaridan iborat bo'lsin (3-64)")
        return v.lower()

    @model_validator(mode="after")
    def _login_method(self):
        if not self.password and not self.telegram_id:
            raise ValueError("Parol yoki Telegram ID dan kamida bittasi kerak")
        return self


class AdminUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=128)
    password: str | None = Field(default=None, max_length=256)
    telegram_id: int | None = Field(default=None, gt=0)
    role: Literal["super_admin", "admin", "moderator"] | None = None
    is_active: bool | None = None


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(max_length=256)


# --------------------------------------------------------------------- contests


def _check_tz(v: str | None) -> str | None:
    if v is None:
        return v
    try:
        ZoneInfo(v)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError("Noto'g'ri vaqt zonasi") from exc
    return v


class ContestBase(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    rules_text: str | None = Field(default=None, max_length=5000)
    start_at: datetime | None = None
    end_at: datetime | None = None
    timezone: str | None = None
    language: str | None = Field(default=None, pattern=r"^[a-z]{2}$")
    min_referrals: int | None = Field(default=None, ge=0, le=100000)
    winners_count: int | None = Field(default=None, ge=1, le=1000)
    allow_pre_registration: bool | None = None
    show_countdown: bool | None = None
    freeze_on_end: bool | None = None
    restore_referrals_on_rejoin: bool | None = None
    require_subscription_for_eligibility: bool | None = None
    allow_foreign_contact: bool | None = None
    unique_phone: bool | None = None

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v: str | None) -> str | None:
        return _check_tz(v)

    @field_validator("rules_text")
    @classmethod
    def _rules_html(cls, v: str | None) -> str | None:
        if v and (problem := html_error(v)):
            raise ValueError(problem)
        return v


class ContestCreate(ContestBase):
    title: str = Field(min_length=2, max_length=255)


class ContestUpdate(ContestBase):
    pass


class ContestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    description: str | None
    rules_text: str | None
    banner_url: str | None
    status: str
    start_at: datetime | None
    end_at: datetime | None
    timezone: str
    language: str
    min_referrals: int
    winners_count: int
    allow_pre_registration: bool
    show_countdown: bool
    freeze_on_end: bool
    restore_referrals_on_rejoin: bool
    require_subscription_for_eligibility: bool
    allow_foreign_contact: bool
    unique_phone: bool
    created_at: datetime
    updated_at: datetime
    participants_count: int | None = None
    eligible_count: int | None = None


# --------------------------------------------------------------------- channels


class ChannelBase(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    chat_id: int | None = None
    username: str | None = Field(default=None, max_length=64)
    invite_url: str | None = Field(default=None, max_length=512)
    is_active: bool | None = None
    sort_order: int | None = None

    @field_validator("username")
    @classmethod
    def _username(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        v = v.strip().lstrip("@")
        if v.startswith("https://t.me/"):
            v = v.removeprefix("https://t.me/")
        if not re.match(r"^[A-Za-z][A-Za-z0-9_]{3,63}$", v):
            raise ValueError("Kanal username noto'g'ri")
        return v

    @field_validator("invite_url")
    @classmethod
    def _url(cls, v: str | None) -> str | None:
        if v is None:
            return v
        if not re.match(r"^https://(t\.me|telegram\.me)/", v):
            raise ValueError("Havola https://t.me/ bilan boshlanishi kerak")
        return v


class ChannelCreate(ChannelBase):
    title: str = Field(min_length=1, max_length=255)

    @model_validator(mode="after")
    def _ref(self):
        if self.chat_id is None and not self.username:
            raise ValueError("Kanal chat ID yoki username kiritilishi shart")
        if not self.invite_url:
            if not self.username:
                raise ValueError("Yopiq kanal uchun taklif havolasini kiriting")
            self.invite_url = f"https://t.me/{self.username}"
        return self


class ChannelConnect(BaseModel):
    ref: str = Field(min_length=3, max_length=200)


class ChannelUpdate(ChannelBase):
    pass


class ChannelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    contest_id: int
    title: str
    chat_id: int | None
    username: str | None
    invite_url: str
    is_active: bool
    sort_order: int
    bot_is_admin: bool | None
    last_verified_at: datetime | None


class ReorderIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=100)


# ----------------------------------------------------------------- participants


class ParticipantOut(BaseModel):
    id: int
    contest_id: int
    user_id: int
    telegram_id: int
    username: str | None
    first_name: str | None
    last_name: str | None
    full_name: str | None
    phone: str | None
    avatar_url: str | None
    registered_at: datetime | None
    created_at: datetime
    step: str
    referral_code: str
    referral_link: str
    total_invited: int
    valid_referrals: int
    invalid_referrals: int
    is_eligible: bool
    is_subscribed: bool
    subscription_checked_at: datetime | None
    is_blocked: bool
    blocked_reason: str | None
    status: str


class BlockIn(BaseModel):
    blocked: bool
    reason: str | None = Field(default=None, max_length=255)


class ContactIn(BaseModel):
    text: str = Field(min_length=1, max_length=3500)


class ReferralOut(BaseModel):
    id: int
    contest_id: int
    status: str
    status_reason: str | None
    created_at: datetime
    validated_at: datetime | None
    invalidated_at: datetime | None
    inviter: dict[str, Any]
    invited: dict[str, Any]


class ReferralHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    old_status: str | None
    new_status: str
    reason: str | None
    created_at: datetime


# ---------------------------------------------------------------------- draws


class DrawIn(BaseModel):
    winners_count: int | None = Field(default=None, ge=1, le=1000)


class NextWinnerIn(BaseModel):
    position: int = Field(ge=1, le=1000)


class WinnerOut(BaseModel):
    position: int
    participant_id: int
    telegram_id: int
    username: str | None
    full_name: str | None
    first_name: str | None
    phone: str | None
    avatar_url: str | None
    valid_referrals: int
    congrats_text: str = ""
    notify_status: Literal["NONE", "PENDING", "SENT", "FAILED"] = "NONE"
    notify_error: str | None = None


class SkippedOut(BaseModel):
    order: int
    participant_id: int
    telegram_id: int | None
    username: str | None
    full_name: str | None
    reason: Literal["blocked", "left_channel"]


class DrawOut(BaseModel):
    id: int
    contest_id: int
    status: str
    winners_requested: int
    eligible_count: int
    total_participants: int
    min_referrals_at_draw: int
    algorithm: str
    snapshot_hash: str
    seed: str | None
    drawn_at: datetime
    confirmed_at: datetime | None
    initiated_by: str | None
    winners: list[WinnerOut]
    skipped: list[SkippedOut] = []


# ---------------------------------------------------------- messages/settings


class MessageItem(BaseModel):
    key: str
    title: str
    default_text: str
    global_text: str | None
    global_id: int | None
    contest_text: str | None
    contest_id_override: int | None
    effective_text: str


class MessageUpsert(BaseModel):
    contest_id: int | None = None
    key: str = Field(min_length=1, max_length=64)
    language: str = Field(default="uz", pattern=r"^[a-z]{2}$")
    text: str = Field(min_length=1, max_length=4000)


class PreviewIn(BaseModel):
    text: str = Field(max_length=4000)
    contest_id: int | None = None


class SettingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    key: str
    value: Any
    description: str | None
    updated_at: datetime | None


class SettingUpdate(BaseModel):
    value: Any


class LogOut(BaseModel):
    id: int
    admin_id: int | None
    admin_username: str | None
    action: str
    entity_type: str | None
    entity_id: str | None
    details: dict[str, Any] | None
    ip_address: str | None
    created_at: datetime
