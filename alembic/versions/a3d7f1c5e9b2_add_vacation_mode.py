"""Vacation mode: periods, held items, and the VIP senders.

Adds ``vacation_periods``, ``vacation_items`` and ``notification_preferences.vacation_vip_senders``.

Revision ID: a3d7f1c5e9b2
Revises: f6a2c8e4b0d3
Create Date: 2026-12-22 09:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a3d7f1c5e9b2"
down_revision: str | Sequence[str] | None = "f6a2c8e4b0d3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the vacation tables and the VIP column."""
    op.create_table(
        "vacation_periods",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False, server_default="manual"),
        sa.Column("title", sa.String(length=200), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False, server_default="UTC"),
        sa.Column("starts_at", sa.DateTime(), nullable=False),
        sa.Column("ends_at", sa.DateTime(), nullable=False),
        sa.Column("teams_checked_at", sa.DateTime(), nullable=True),
        sa.Column("teams_read_until", sa.DateTime(), nullable=True),
        sa.Column("teams_error", sa.String(length=300), nullable=True),
        sa.Column("calendar_checked_at", sa.DateTime(), nullable=True),
        sa.Column("calendar_snapshot", sa.JSON(), nullable=True),
        sa.Column("calendar_error", sa.String(length=300), nullable=True),
        sa.Column("watched_email_id", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("watched_item_id", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("watch_queued_at", sa.DateTime(), nullable=True),
        sa.Column("digest_requested_at", sa.DateTime(), nullable=True),
        sa.Column("digest_queued_at", sa.DateTime(), nullable=True),
        sa.Column("delivered_at", sa.DateTime(), nullable=True),
        sa.Column("digest_conversation_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_vacation_periods_user_id", "vacation_periods", ["user_id"])
    op.create_index("ix_vacation_periods_status", "vacation_periods", ["status"])
    op.create_table(
        "vacation_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("period_id", sa.Integer(), sa.ForeignKey("vacation_periods.id"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("external_id", sa.String(length=500), nullable=True),
        sa.Column("origin", sa.String(length=200), nullable=True),
        sa.Column("sender", sa.String(length=200), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(), nullable=False),
        sa.Column("sent_at", sa.DateTime(), nullable=True),
        sa.Column("trigger_id", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("period_id", "source", "external_id", name="uq_vacation_items_external"),
    )
    op.create_index("ix_vacation_items_period_id", "vacation_items", ["period_id"])
    op.create_index("ix_vacation_items_user_id", "vacation_items", ["user_id"])
    with op.batch_alter_table("notification_preferences") as batch:
        batch.add_column(sa.Column("vacation_vip_senders", sa.Text(), nullable=True))


def downgrade() -> None:
    """Drop the vacation tables and the VIP column."""
    with op.batch_alter_table("notification_preferences") as batch:
        batch.drop_column("vacation_vip_senders")
    op.drop_table("vacation_items")
    op.drop_table("vacation_periods")
