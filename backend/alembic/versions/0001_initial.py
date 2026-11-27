"""initial schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-24
"""
import sqlalchemy as sa
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

BIGINT = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
TS = sa.DateTime(timezone=True)


def _timestamps():
    return [
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", TS, server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "admin_roles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(32), nullable=False),
        sa.Column("title", sa.String(64), nullable=False),
        sa.Column("permissions", sa.JSON(), nullable=False),
        sa.UniqueConstraint("name", name="uq_admin_roles_name"),
    )
    op.create_table(
        "admin_users",
        sa.Column("id", BIGINT, primary_key=True),
        sa.Column("username", sa.String(64), nullable=False),
        sa.Column("full_name", sa.String(128)),
        sa.Column("password_hash", sa.String(255)),
        sa.Column("telegram_id", sa.BigInteger()),
        sa.Column("role_id", sa.Integer(), sa.ForeignKey("admin_roles.id", ondelete="RESTRICT", name="fk_admin_users_role_id_admin_roles"), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_login_at", TS),
        *_timestamps(),
        sa.UniqueConstraint("username", name="uq_admin_users_username"),
        sa.UniqueConstraint("telegram_id", name="uq_admin_users_telegram_id"),
    )
    op.create_table(
        "contests",
        sa.Column("id", BIGINT, primary_key=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("rules_text", sa.Text()),
        sa.Column("banner_url", sa.String(512)),
        sa.Column("status", sa.String(20), nullable=False, server_default="DRAFT"),
        sa.Column("start_at", TS),
        sa.Column("end_at", TS),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="Asia/Tashkent"),
        sa.Column("language", sa.String(8), nullable=False, server_default="uz"),
        sa.Column("min_referrals", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("winners_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("allow_pre_registration", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("show_countdown", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("freeze_on_end", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("restore_referrals_on_rejoin", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("require_subscription_for_eligibility", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("allow_foreign_contact", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("unique_phone", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_by_id", BIGINT, sa.ForeignKey("admin_users.id", ondelete="SET NULL", name="fk_contests_created_by_id_admin_users")),
        sa.Column("deleted_at", TS),
        *_timestamps(),
        sa.CheckConstraint("min_referrals >= 0", name="ck_contests_min_referrals_non_negative"),
        sa.CheckConstraint("winners_count >= 1", name="ck_contests_winners_count_positive"),
    )
    op.create_index("ix_contests_status", "contests", ["status"])
    op.create_index("ix_contests_deleted_at", "contests", ["deleted_at"])

    op.create_table(
        "channels",
        sa.Column("id", BIGINT, primary_key=True),
        sa.Column("contest_id", BIGINT, sa.ForeignKey("contests.id", ondelete="CASCADE", name="fk_channels_contest_id_contests"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("chat_id", sa.BigInteger()),
        sa.Column("username", sa.String(64)),
        sa.Column("invite_url", sa.String(512), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("bot_is_admin", sa.Boolean()),
        sa.Column("last_verified_at", TS),
        sa.Column("deleted_at", TS),
        *_timestamps(),
    )
    op.create_index("ix_channels_contest_order", "channels", ["contest_id", "sort_order"])
    op.create_index("ix_channels_chat_id", "channels", ["chat_id"])
    op.create_index("ix_channels_username", "channels", ["username"])
    op.create_index("ix_channels_deleted_at", "channels", ["deleted_at"])

    op.create_table(
        "users",
        sa.Column("id", BIGINT, primary_key=True),
        sa.Column("telegram_id", sa.BigInteger(), nullable=False),
        sa.Column("username", sa.String(64)),
        sa.Column("first_name", sa.String(128)),
        sa.Column("last_name", sa.String(128)),
        sa.Column("language_code", sa.String(10)),
        sa.Column("photo_file_id", sa.String(255)),
        sa.Column("photo_checked_at", TS),
        sa.Column("is_blocked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("blocked_reason", sa.String(255)),
        sa.Column("bot_blocked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("current_contest_id", BIGINT, sa.ForeignKey("contests.id", ondelete="SET NULL", name="fk_users_current_contest_id_contests")),
        sa.Column("last_seen_at", TS),
        *_timestamps(),
        sa.UniqueConstraint("telegram_id", name="uq_users_telegram_id"),
    )
    op.create_index("ix_users_username", "users", ["username"])

    op.create_table(
        "contest_participants",
        sa.Column("id", BIGINT, primary_key=True),
        sa.Column("contest_id", BIGINT, sa.ForeignKey("contests.id", ondelete="CASCADE", name="fk_contest_participants_contest_id_contests"), nullable=False),
        sa.Column("user_id", BIGINT, sa.ForeignKey("users.id", ondelete="CASCADE", name="fk_contest_participants_user_id_users"), nullable=False),
        sa.Column("referral_code", sa.String(32), nullable=False),
        sa.Column("step", sa.String(20), nullable=False, server_default="subscribe"),
        sa.Column("full_name", sa.String(128)),
        sa.Column("phone", sa.String(20)),
        sa.Column("phone_from_contact", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("registered_at", TS),
        sa.Column("is_subscribed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("subscription_checked_at", TS),
        sa.Column("is_blocked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("blocked_reason", sa.String(255)),
        sa.Column("valid_referrals_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_referrals_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_eligible", sa.Boolean(), nullable=False, server_default=sa.false()),
        *_timestamps(),
        sa.UniqueConstraint("contest_id", "user_id", name="uq_participant_contest_user"),
        sa.UniqueConstraint("referral_code", name="uq_contest_participants_referral_code"),
    )
    op.create_index("ix_contest_participants_user_id", "contest_participants", ["user_id"])
    op.create_index("ix_participants_contest_eligible", "contest_participants", ["contest_id", "is_eligible"])
    op.create_index("ix_participants_contest_registered", "contest_participants", ["contest_id", "registered_at"])
    op.create_index("ix_participants_contest_phone", "contest_participants", ["contest_id", "phone"])
    op.create_index("ix_participants_membership_check", "contest_participants", ["contest_id", "subscription_checked_at"])

    op.create_table(
        "referrals",
        sa.Column("id", BIGINT, primary_key=True),
        sa.Column("contest_id", BIGINT, sa.ForeignKey("contests.id", ondelete="CASCADE", name="fk_referrals_contest_id_contests"), nullable=False),
        sa.Column("inviter_id", BIGINT, sa.ForeignKey("contest_participants.id", ondelete="CASCADE", name="fk_referrals_inviter_id_contest_participants"), nullable=False),
        sa.Column("invited_id", BIGINT, sa.ForeignKey("contest_participants.id", ondelete="CASCADE", name="fk_referrals_invited_id_contest_participants"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="PENDING"),
        sa.Column("validated_at", TS),
        sa.Column("invalidated_at", TS),
        sa.Column("status_reason", sa.String(255)),
        *_timestamps(),
        sa.UniqueConstraint("invited_id", name="uq_referrals_invited"),
        sa.CheckConstraint("inviter_id <> invited_id", name="ck_referrals_no_self_referral"),
    )
    op.create_index("ix_referrals_inviter_status", "referrals", ["inviter_id", "status"])
    op.create_index("ix_referrals_contest_status", "referrals", ["contest_id", "status"])

    op.create_table(
        "referral_status_history",
        sa.Column("id", BIGINT, primary_key=True),
        sa.Column("referral_id", BIGINT, sa.ForeignKey("referrals.id", ondelete="CASCADE", name="fk_referral_status_history_referral_id_referrals"), nullable=False),
        sa.Column("old_status", sa.String(20)),
        sa.Column("new_status", sa.String(20), nullable=False),
        sa.Column("reason", sa.String(255)),
        sa.Column("created_at", TS, nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_referral_status_history_referral_id", "referral_status_history", ["referral_id"])

    op.create_table(
        "winner_draws",
        sa.Column("id", BIGINT, primary_key=True),
        sa.Column("contest_id", BIGINT, sa.ForeignKey("contests.id", ondelete="RESTRICT", name="fk_winner_draws_contest_id_contests"), nullable=False),
        sa.Column("initiated_by_id", BIGINT, sa.ForeignKey("admin_users.id", ondelete="SET NULL", name="fk_winner_draws_initiated_by_id_admin_users")),
        sa.Column("confirmed_by_id", BIGINT, sa.ForeignKey("admin_users.id", ondelete="SET NULL", name="fk_winner_draws_confirmed_by_id_admin_users")),
        sa.Column("status", sa.String(20), nullable=False, server_default="COMPLETED"),
        sa.Column("winners_requested", sa.Integer(), nullable=False),
        sa.Column("eligible_count", sa.Integer(), nullable=False),
        sa.Column("total_participants", sa.Integer(), nullable=False),
        sa.Column("min_referrals_at_draw", sa.Integer(), nullable=False),
        sa.Column("algorithm", sa.String(64), nullable=False),
        sa.Column("seed", sa.String(128), nullable=False),
        sa.Column("snapshot_hash", sa.String(64), nullable=False),
        sa.Column("eligible_snapshot", sa.JSON(), nullable=False),
        sa.Column("drawn_at", TS, nullable=False),
        sa.Column("confirmed_at", TS),
        *_timestamps(),
    )
    op.create_index("ix_winner_draws_contest_id", "winner_draws", ["contest_id"])

    op.create_table(
        "winners",
        sa.Column("id", BIGINT, primary_key=True),
        sa.Column("draw_id", BIGINT, sa.ForeignKey("winner_draws.id", ondelete="RESTRICT", name="fk_winners_draw_id_winner_draws"), nullable=False),
        sa.Column("contest_id", BIGINT, sa.ForeignKey("contests.id", ondelete="RESTRICT", name="fk_winners_contest_id_contests"), nullable=False),
        sa.Column("participant_id", BIGINT, sa.ForeignKey("contest_participants.id", ondelete="RESTRICT", name="fk_winners_participant_id_contest_participants"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("valid_referrals_at_draw", sa.Integer(), nullable=False),
        sa.Column("created_at", TS, nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("draw_id", "participant_id", name="uq_winners_draw_participant"),
        sa.UniqueConstraint("draw_id", "position", name="uq_winners_draw_position"),
        sa.UniqueConstraint("contest_id", "participant_id", name="uq_winners_contest_participant"),
    )

    op.create_table(
        "bot_messages",
        sa.Column("id", BIGINT, primary_key=True),
        sa.Column("contest_id", BIGINT, sa.ForeignKey("contests.id", ondelete="CASCADE", name="fk_bot_messages_contest_id_contests")),
        sa.Column("key", sa.String(64), nullable=False),
        sa.Column("language", sa.String(8), nullable=False, server_default="uz"),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("updated_by_id", BIGINT, sa.ForeignKey("admin_users.id", ondelete="SET NULL", name="fk_bot_messages_updated_by_id_admin_users")),
        *_timestamps(),
        sa.UniqueConstraint("contest_id", "key", "language", name="uq_bot_messages_scope"),
    )
    op.create_index("ix_bot_messages_contest_id", "bot_messages", ["contest_id"])
    op.create_index("ix_bot_messages_key", "bot_messages", ["key"])
    # Global (contest_id IS NULL) messages must also be unique — NULLs are distinct in a normal unique index.
    op.create_index(
        "uq_bot_messages_global", "bot_messages", ["key", "language"], unique=True,
        postgresql_where=sa.text("contest_id IS NULL"), sqlite_where=sa.text("contest_id IS NULL"),
    )

    op.create_table(
        "system_settings",
        sa.Column("key", sa.String(100), primary_key=True),
        sa.Column("value", sa.JSON(), nullable=False),  # Python None is stored as JSON null
        sa.Column("description", sa.String(255)),
        sa.Column("updated_at", TS, server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "admin_activity_logs",
        sa.Column("id", BIGINT, primary_key=True),
        sa.Column("admin_id", BIGINT, sa.ForeignKey("admin_users.id", ondelete="SET NULL", name="fk_admin_activity_logs_admin_id_admin_users")),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("entity_type", sa.String(64)),
        sa.Column("entity_id", sa.String(64)),
        sa.Column("details", sa.JSON()),
        sa.Column("ip_address", sa.String(64)),
        sa.Column("created_at", TS, nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_admin_activity_logs_admin_id", "admin_activity_logs", ["admin_id"])
    op.create_index("ix_admin_activity_logs_action", "admin_activity_logs", ["action"])
    op.create_index("ix_admin_activity_logs_created", "admin_activity_logs", ["created_at"])


def downgrade() -> None:
    for table in (
        "admin_activity_logs", "system_settings", "bot_messages", "winners", "winner_draws",
        "referral_status_history", "referrals", "contest_participants", "users", "channels", "contests",
        "admin_users", "admin_roles",
    ):
        op.drop_table(table)
