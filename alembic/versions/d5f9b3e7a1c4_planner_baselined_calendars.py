"""Remember which calendars a planner account has synced over the whole window.

Existing accounts keep NULL, so the first sync over the longer window stores the events it finds
without starting one trigger run per event.

Revision ID: d5f9b3e7a1c4
Revises: c4e8a2d6f0b3
Create Date: 2026-12-26 19:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d5f9b3e7a1c4"
down_revision: str | Sequence[str] | None = "c4e8a2d6f0b3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the column."""
    with op.batch_alter_table("planner_accounts") as batch:
        batch.add_column(sa.Column("baselined_calendar_ids", sa.JSON(), nullable=True))


def downgrade() -> None:
    """Drop it again."""
    with op.batch_alter_table("planner_accounts") as batch:
        batch.drop_column("baselined_calendar_ids")
