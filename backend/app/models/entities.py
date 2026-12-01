"""All ORM entities (SQLAlchemy 2.x typed declarative mapping)."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, BigIntPK, SoftDeleteMixin, TimestampMixin, UTCDateTime, utcnow
from app.services.rules import ContestStatus, ReferralStatus, StepName


def _enum(enum_cls, name: str):
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        length=20,
        validate_strings=True,
        values_callable=lambda e: [m.value for m in e],
    )


# ------------------------------------------------------------------------- admins


class AdminRole(Base):
    __tablename__ = "admin_roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(32), unique=True)
    title: Mapped[str] = mapped_column(String(64))
    permissions: Mapped[list[str]] = mapped_column(JSON, default=list)


class AdminUser(TimestampMixin, Base):
    __tablename__ = "admin_users"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    full_name: Mapped[str | None] = mapped_column(String(128))
    password_hash: Mapped[str | None] = mapped_column(String(255))
    telegram_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("admin_roles.id", ondelete="RESTRICT"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    last_login_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    role: Mapped[AdminRole] = relationship(lazy="joined")


class AdminActivityLog(Base):
    __tablename__ = "admin_activity_logs"
    __table_args__ = (Index("ix_admin_activity_logs_created", "created_at"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    admin_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(String(64), index=True)
    entity_type: Mapped[str | None] = mapped_column(String(64))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    ip_address: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    admin: Mapped[AdminUser | None] = relationship(lazy="joined")


# ---------------------------------------------------------------------- contests


class Contest(TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "contests"
    __table_args__ = (
        CheckConstraint("min_referrals >= 0", name="min_referrals_non_negative"),
        CheckConstraint("winners_count >= 1", name="winners_count_positive"),
        Index("ix_contests_status", "status"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    rules_text: Mapped[str | None] = mapped_column(Text)
    banner_url: Mapped[str | None] = mapped_column(String(512))
    status: Mapped[ContestStatus] = mapped_column(_enum(ContestStatus, "contest_status"), default=ContestStatus.DRAFT)
    start_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    end_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Tashkent")
    language: Mapped[str] = mapped_column(String(8), default="uz")
    min_referrals: Mapped[int] = mapped_column(Integer, default=10)
    winners_count: Mapped[int] = mapped_column(Integer, default=1)
    allow_pre_registration: Mapped[bool] = mapped_column(Boolean, default=False)
    show_countdown: Mapped[bool] = mapped_column(Boolean, default=True)
    freeze_on_end: Mapped[bool] = mapped_column(Boolean, default=True)
    restore_referrals_on_rejoin: Mapped[bool] = mapped_column(Boolean, default=True)
    require_subscription_for_eligibility: Mapped[bool] = mapped_column(Boolean, default=True)
    allow_foreign_contact: Mapped[bool] = mapped_column(Boolean, default=False)
    unique_phone: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))

    channels: Mapped[list[Channel]] = relationship(
        order_by="Channel.sort_order",
        primaryjoin="and_(Contest.id == Channel.contest_id, Channel.deleted_at.is_(None))",
        viewonly=True,
    )


class Channel(TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "channels"
    __table_args__ = (Index("ix_channels_contest_order", "contest_id", "sort_order"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    contest_id: Mapped[int] = mapped_column(ForeignKey("contests.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(255))
    chat_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    username: Mapped[str | None] = mapped_column(String(64), index=True)
    invite_url: Mapped[str] = mapped_column(String(512))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    bot_is_admin: Mapped[bool | None] = mapped_column(Boolean)
    last_verified_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    contest: Mapped[Contest] = relationship(lazy="noload", foreign_keys=[contest_id])

    @property
    def chat_ref(self) -> int | str:
        if self.chat_id is not None:
            return self.chat_id
        return "@" + (self.username or "").lstrip("@")


# ------------------------------------------------------------------------- users


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    username: Mapped[str | None] = mapped_column(String(64), index=True)
    first_name: Mapped[str | None] = mapped_column(String(128))
    last_name: Mapped[str | None] = mapped_column(String(128))
    language_code: Mapped[str | None] = mapped_column(String(10))
    photo_file_id: Mapped[str | None] = mapped_column(String(255))
    photo_checked_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False)
    blocked_reason: Mapped[str | None] = mapped_column(String(255))
    bot_blocked: Mapped[bool] = mapped_column(Boolean, default=False)  # user blocked the bot
    current_contest_id: Mapped[int | None] = mapped_column(ForeignKey("contests.id", ondelete="SET NULL"))
    last_seen_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class ContestParticipant(TimestampMixin, Base):
    __tablename__ = "contest_participants"
    __table_args__ = (
        UniqueConstraint("contest_id", "user_id", name="uq_participant_contest_user"),
        Index("ix_participants_contest_eligible", "contest_id", "is_eligible"),
        Index("ix_participants_contest_registered", "contest_id", "registered_at"),
        Index("ix_participants_contest_phone", "contest_id", "phone"),
        Index("ix_participants_membership_check", "contest_id", "subscription_checked_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    contest_id: Mapped[int] = mapped_column(ForeignKey("contests.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    referral_code: Mapped[str] = mapped_column(String(32), unique=True)
    step: Mapped[StepName] = mapped_column(_enum(StepName, "registration_step"), default=StepName.SUBSCRIBE)
    full_name: Mapped[str | None] = mapped_column(String(128))
    phone: Mapped[str | None] = mapped_column(String(20))
    phone_from_contact: Mapped[bool] = mapped_column(Boolean, default=False)
    registered_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    is_subscribed: Mapped[bool] = mapped_column(Boolean, default=False)
    subscription_checked_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False)
    blocked_reason: Mapped[str | None] = mapped_column(String(255))
    # Derived caches — ONLY written by referral_service.recalculate_participant()
    valid_referrals_count: Mapped[int] = mapped_column(Integer, default=0)
    total_referrals_count: Mapped[int] = mapped_column(Integer, default=0)
    is_eligible: Mapped[bool] = mapped_column(Boolean, default=False)

    user: Mapped[User] = relationship(lazy="joined", innerjoin=True)
    contest: Mapped[Contest] = relationship(lazy="noload")


class Referral(TimestampMixin, Base):
    __tablename__ = "referrals"
    __table_args__ = (
        UniqueConstraint("invited_id", name="uq_referrals_invited"),
        CheckConstraint("inviter_id <> invited_id", name="no_self_referral"),
        Index("ix_referrals_inviter_status", "inviter_id", "status"),
        Index("ix_referrals_contest_status", "contest_id", "status"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    contest_id: Mapped[int] = mapped_column(ForeignKey("contests.id", ondelete="CASCADE"))
    inviter_id: Mapped[int] = mapped_column(ForeignKey("contest_participants.id", ondelete="CASCADE"))
    invited_id: Mapped[int] = mapped_column(ForeignKey("contest_participants.id", ondelete="CASCADE"))
    status: Mapped[ReferralStatus] = mapped_column(_enum(ReferralStatus, "referral_status"), default=ReferralStatus.PENDING)
    validated_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    invalidated_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    status_reason: Mapped[str | None] = mapped_column(String(255))

    inviter: Mapped[ContestParticipant] = relationship(foreign_keys=[inviter_id], lazy="noload")
    invited: Mapped[ContestParticipant] = relationship(foreign_keys=[invited_id], lazy="noload")


class ReferralStatusHistory(Base):
    __tablename__ = "referral_status_history"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    referral_id: Mapped[int] = mapped_column(ForeignKey("referrals.id", ondelete="CASCADE"), index=True)
    old_status: Mapped[str | None] = mapped_column(String(20))
    new_status: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


# ------------------------------------------------------------------------ draws


class WinnerDraw(TimestampMixin, Base):
    __tablename__ = "winner_draws"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    contest_id: Mapped[int] = mapped_column(ForeignKey("contests.id", ondelete="RESTRICT"), index=True)
    initiated_by_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
    confirmed_by_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(20), default="COMPLETED")  # COMPLETED | CONFIRMED
    winners_requested: Mapped[int] = mapped_column(Integer)
    eligible_count: Mapped[int] = mapped_column(Integer)
    total_participants: Mapped[int] = mapped_column(Integer)
    min_referrals_at_draw: Mapped[int] = mapped_column(Integer)
    algorithm: Mapped[str] = mapped_column(String(64))
    seed: Mapped[str] = mapped_column(String(128))
    snapshot_hash: Mapped[str] = mapped_column(String(64))
    eligible_snapshot: Mapped[list[int]] = mapped_column(JSON)
    # Contenders passed over because they were blocked or had left a channel when their turn
    # came: [{"order": 1-based turn in the seed's sequence, "participant_id", "reason"}]
    skipped: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, server_default=text("'[]'"))
    drawn_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    confirmed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    winners: Mapped[list[Winner]] = relationship(back_populates="draw", order_by="Winner.position", lazy="selectin")
    initiated_by: Mapped[AdminUser | None] = relationship(foreign_keys=[initiated_by_id], lazy="joined")


class Winner(Base):
    __tablename__ = "winners"
    __table_args__ = (
        UniqueConstraint("draw_id", "participant_id", name="uq_winners_draw_participant"),
        UniqueConstraint("draw_id", "position", name="uq_winners_draw_position"),
        UniqueConstraint("contest_id", "participant_id", name="uq_winners_contest_participant"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    draw_id: Mapped[int] = mapped_column(ForeignKey("winner_draws.id", ondelete="RESTRICT"))
    contest_id: Mapped[int] = mapped_column(ForeignKey("contests.id", ondelete="RESTRICT"))
    participant_id: Mapped[int] = mapped_column(ForeignKey("contest_participants.id", ondelete="RESTRICT"))
    position: Mapped[int] = mapped_column(Integer)
    valid_referrals_at_draw: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    # The automatic prize message: PENDING → SENT | FAILED; NONE = drawn before the feature existed
    notify_status: Mapped[str] = mapped_column(String(16), default="PENDING", server_default="NONE", index=True)
    notify_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    notify_error: Mapped[str | None] = mapped_column(String(255))
    notified_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    draw: Mapped[WinnerDraw] = relationship(back_populates="winners")
    participant: Mapped[ContestParticipant] = relationship(lazy="joined")


# --------------------------------------------------------------- messages/settings


class BotMessage(TimestampMixin, Base):
    __tablename__ = "bot_messages"
    __table_args__ = (
        UniqueConstraint("contest_id", "key", "language", name="uq_bot_messages_scope"),
        # NULL contest_id values are distinct in unique constraints → partial index for globals
        Index(
            "uq_bot_messages_global", "key", "language", unique=True,
            postgresql_where=text("contest_id IS NULL"), sqlite_where=text("contest_id IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    contest_id: Mapped[int | None] = mapped_column(ForeignKey("contests.id", ondelete="CASCADE"), index=True)
    key: Mapped[str] = mapped_column(String(64), index=True)
    language: Mapped[str] = mapped_column(String(8), default="uz")
    text: Mapped[str] = mapped_column(Text)
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))


class SystemSetting(Base):
    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)
    description: Mapped[str | None] = mapped_column(String(255))
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)
