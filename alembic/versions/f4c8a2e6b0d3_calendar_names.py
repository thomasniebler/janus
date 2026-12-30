"""The calendars of each planner account, and the one new events go to.

* ``planner_accounts.calendars``: name, colour and access of each calendar, as of the last sync; empty before it.
* ``planner_accounts.write_calendar_id``: the calendar the owner chose for new events; empty means Janus itself.

Revision ID: f4c8a2e6b0d3
Revises: e7b3c9d1f5a2
Create Date: 2026-12-30 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f4c8a2e6b0d3"
down_revision: str | Sequence[str] | None = "e7b3c9d1f5a2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("planner_accounts", sa.Column("calendars", sa.JSON(), nullable=True))
    op.add_column("planner_accounts", sa.Column("write_calendar_id", sa.String(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("planner_accounts", "write_calendar_id")
    op.drop_column("planner_accounts", "calendars")
