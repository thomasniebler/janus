"""Add coaches: their files, daily questions, weekly reviews and changes.

Revision ID: e7c2a5d8f1b4
Revises: c4e8a2d6f1b9
Create Date: 2026-12-27 21:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e7c2a5d8f1b4"
down_revision: str | Sequence[str] | None = "c4e8a2d6f1b9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _owned(*, coach: bool) -> list[sa.Column]:
    """The id and owner columns every coach table starts with."""
    columns: list[sa.Column] = [
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
    ]
    if coach:
        columns.append(sa.Column("coach_id", sa.Integer(), sa.ForeignKey("coaches.id"), nullable=False))
    return columns


def _create_coaches() -> None:
    op.create_table(
        "coaches",
        *_owned(coach=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("goal", sa.String(300), nullable=True),
        sa.Column("goal_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(20), server_default="active", nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("unit", sa.String(20), server_default="min", nullable=False),
        sa.Column("weekly_units", sa.Integer(), nullable=True),
        sa.Column("unit_amount", sa.Float(), nullable=True),
        sa.Column("sheet_id", sa.String(200), nullable=True),
        sa.Column("sheet_title", sa.String(300), nullable=True),
        sa.Column("sheet_tab", sa.String(200), nullable=True),
        sa.Column("sheet_columns", sa.JSON(), nullable=True),
        sa.Column("plan_cache", sa.JSON(), nullable=True),
        sa.Column("synced_at", sa.DateTime(), nullable=True),
        sa.Column("sync_error", sa.String(300), nullable=True),
        sa.Column("sync_due_at", sa.DateTime(), nullable=True),
        sa.Column("timezone", sa.String(64), server_default="UTC", nullable=False),
        sa.Column("ask_at", sa.String(5), server_default="19:30", nullable=False),
        sa.Column("may_shorten", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("rules", sa.JSON(), nullable=True),
        sa.Column("on_hold_since", sa.Date(), nullable=True),
        sa.Column("started_on", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )


def _create_checkins() -> None:
    op.create_table(
        "coach_checkins",
        *_owned(coach=True),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("kind", sa.String(20), server_default="unit", nullable=False),
        sa.Column("status", sa.String(20), server_default="open", nullable=False),
        sa.Column("planned", sa.Float(), nullable=True),
        sa.Column("result", sa.String(20), nullable=True),
        sa.Column("actual", sa.Float(), nullable=True),
        sa.Column("effort", sa.String(20), nullable=True),
        sa.Column("complaints", sa.Boolean(), nullable=True),
        sa.Column("sleep", sa.String(20), nullable=True),
        sa.Column("stress", sa.String(20), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("answered_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("coach_id", "day", name="uq_coach_checkins_day"),
    )


def _create_reviews() -> None:
    op.create_table(
        "coach_reviews",
        *_owned(coach=True),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("light", sa.String(20), nullable=False),
        sa.Column("reasons", sa.JSON(), nullable=False),
        sa.Column("planned", sa.Float(), nullable=False),
        sa.Column("actual", sa.Float(), nullable=False),
        sa.Column("units_planned", sa.Integer(), nullable=False),
        sa.Column("units_done", sa.Integer(), nullable=False),
        sa.Column("cut_percent", sa.Integer(), server_default="0", nullable=False),
        sa.Column("cut_status", sa.String(20), server_default="none", nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("coach_id", "week_start", name="uq_coach_reviews_week"),
    )


def _create_changes() -> None:
    op.create_table(
        "coach_changes",
        *_owned(coach=True),
        sa.Column("review_id", sa.Integer(), sa.ForeignKey("coach_reviews.id"), nullable=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), server_default="applied", nullable=False),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("day", sa.Date(), nullable=True),
        sa.Column("cell", sa.String(20), nullable=True),
        sa.Column("old_value", sa.Text(), nullable=True),
        sa.Column("new_value", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )


#: Creation order: every table after the ones it references.
_TABLES = (
    ("coaches", _create_coaches, ("user_id",)),
    ("coach_checkins", _create_checkins, ("coach_id", "user_id", "status")),
    ("coach_reviews", _create_reviews, ("coach_id", "user_id")),
    ("coach_changes", _create_changes, ("coach_id", "user_id", "week_start")),
)


def upgrade() -> None:
    """Upgrade schema."""
    present = set(sa.inspect(op.get_bind()).get_table_names())
    for table, create, indexed in _TABLES:
        if table in present:
            continue
        create()
        for column in indexed:
            op.create_index(op.f(f"ix_{table}_{column}"), table, [column])


def downgrade() -> None:
    """Downgrade schema."""
    for table, _create, _indexed in reversed(_TABLES):
        op.drop_table(table)
