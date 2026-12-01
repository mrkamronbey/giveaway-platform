"""winners: state of the automatic prize message

Revision ID: 0003_winner_notify
Revises: 0002_draw_skipped
Create Date: 2026-12-01
"""
import sqlalchemy as sa
from alembic import op

revision = "0003_winner_notify"
down_revision = "0002_draw_skipped"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # NONE: winners drawn before this feature must not get a surprise message.
    op.add_column("winners", sa.Column("notify_status", sa.String(16), nullable=False, server_default="NONE"))
    op.add_column("winners", sa.Column("notify_attempts", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("winners", sa.Column("notify_error", sa.String(255)))
    op.add_column("winners", sa.Column("notified_at", sa.DateTime(timezone=True)))
    op.create_index("ix_winners_notify_status", "winners", ["notify_status"])


def downgrade() -> None:
    op.drop_index("ix_winners_notify_status", table_name="winners")
    for column in ("notified_at", "notify_error", "notify_attempts", "notify_status"):
        op.drop_column("winners", column)
