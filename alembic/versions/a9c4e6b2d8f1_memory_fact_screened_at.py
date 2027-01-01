"""Remember which memory facts the review has checked for being a one-off.

Revision ID: a9c4e6b2d8f1
Revises: e8b2d5f7a4c6
Create Date: 2027-01-01 08:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a9c4e6b2d8f1"
down_revision: str | Sequence[str] | None = "e8b2d5f7a4c6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema; existing facts stay unchecked, so the next review reads them."""
    with op.batch_alter_table("agent_memory_facts") as batch:
        batch.add_column(sa.Column("screened_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("agent_memory_facts") as batch:
        batch.drop_column("screened_at")
