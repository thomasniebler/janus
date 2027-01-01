"""Runs record the scheduled occurrences they stand for after downtime.

Revision ID: d6f0b4a8c2e5
Revises: c5e9a3f7d1b4
Create Date: 2027-01-01 23:40:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d6f0b4a8c2e5"
down_revision: str | Sequence[str] | None = "c5e9a3f7d1b4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema; runs stored earlier skipped nothing that is known."""
    with op.batch_alter_table("runtime_triggers") as batch:
        batch.add_column(sa.Column("skipped_occurrences", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("runtime_triggers") as batch:
        batch.drop_column("skipped_occurrences")
