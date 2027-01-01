"""A Polar watch for coaches: its sign-in, sessions and nights, and what a coach takes from them.

Revision ID: d8f2b6c4e1a7
Revises: c5e9a3b7d1f4
Create Date: 2027-01-01 17:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d8f2b6c4e1a7"
down_revision: str | Sequence[str] | None = "c5e9a3b7d1f4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema; existing coaches have not been asked about a watch."""
    op.create_table(
        "watch_connections",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False, unique=True),
        sa.Column("polar_user_id", sa.String(40), nullable=False),
        sa.Column("credentials", sa.Text(), nullable=False),
        sa.Column("synced_at", sa.DateTime(), nullable=True),
        sa.Column("nights_synced_at", sa.DateTime(), nullable=True),
        sa.Column("sync_due_at", sa.DateTime(), nullable=True),
        sa.Column("sync_error", sa.String(300), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "watch_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("polar_id", sa.String(64), nullable=False),
        sa.Column("sport", sa.String(20), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("seconds", sa.Integer(), nullable=False),
        sa.Column("metres", sa.Float(), nullable=True),
        sa.Column("pulse", sa.Integer(), nullable=True),
        sa.Column("is_refused", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.UniqueConstraint("user_id", "polar_id", name="uq_watch_runs_polar_id"),
    )
    op.create_index("ix_watch_runs_user_id", "watch_runs", ["user_id"])
    op.create_table(
        "watch_nights",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("minutes", sa.Integer(), nullable=False),
        sa.Column("score", sa.Integer(), nullable=True),
        sa.Column("pulse", sa.Integer(), nullable=True),
        sa.UniqueConstraint("user_id", "day", name="uq_watch_nights_day"),
    )
    op.create_index("ix_watch_nights_user_id", "watch_nights", ["user_id"])
    with op.batch_alter_table("coaches") as batch:
        batch.add_column(sa.Column("watch_sports", sa.JSON(), nullable=True))
    with op.batch_alter_table("coach_checkins") as batch:
        batch.add_column(sa.Column("watch_amount", sa.Float(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("coach_checkins") as batch:
        batch.drop_column("watch_amount")
    with op.batch_alter_table("coaches") as batch:
        batch.drop_column("watch_sports")
    op.drop_table("watch_nights")
    op.drop_table("watch_runs")
    op.drop_table("watch_connections")
