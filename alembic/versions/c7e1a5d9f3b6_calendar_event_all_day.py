"""Whether an imported calendar event covers whole days.

Revision ID: c7e1a5d9f3b6
Revises: b6d0f4c8e2a5
Create Date: 2027-01-02 15:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c7e1a5d9f3b6"
down_revision: str | Sequence[str] | None = "b6d0f4c8e2a5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema; stored events from UTC midnight to a later one are all-day, the next sync settles the rest."""
    op.add_column("calendar_events", sa.Column("all_day", sa.Boolean(), server_default=sa.false(), nullable=False))
    events = sa.table(
        "calendar_events",
        sa.column("start_time", sa.DateTime()),
        sa.column("end_time", sa.DateTime()),
        sa.column("all_day", sa.Boolean()),
    )
    midnights = [
        sa.extract(part, column) == 0
        for column in (events.c.start_time, events.c.end_time)
        for part in ("hour", "minute", "second")
    ]
    op.execute(events.update().where(events.c.end_time > events.c.start_time, *midnights).values(all_day=sa.true()))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("calendar_events", "all_day")
