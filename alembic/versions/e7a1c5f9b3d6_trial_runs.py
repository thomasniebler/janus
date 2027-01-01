"""Runs can be trials: reading tools run, every other tool only records its call.

Revision ID: e7a1c5f9b3d6
Revises: d6f0b4a8c2e5
Create Date: 2027-01-02 00:10:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e7a1c5f9b3d6"
down_revision: str | Sequence[str] | None = "d6f0b4a8c2e5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema; every stored run was a real one."""
    with op.batch_alter_table("runtime_triggers") as batch:
        batch.add_column(sa.Column("dry_run", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("runtime_triggers") as batch:
        batch.drop_column("dry_run")
