"""winner_draws.skipped: contenders passed over during the draw

Revision ID: 0002_draw_skipped
Revises: 0001_initial
Create Date: 2026-12-01
"""
import sqlalchemy as sa
from alembic import op

revision = "0002_draw_skipped"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("winner_draws", sa.Column("skipped", sa.JSON(), nullable=False, server_default=sa.text("'[]'")))


def downgrade() -> None:
    op.drop_column("winner_draws", "skipped")
