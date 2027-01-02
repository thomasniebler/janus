"""An exhausted run says why it is not tried again, and counts retries by hand.

Revision ID: a9c3e7b1d5f8
Revises: f8b2d6a0c4e7
Create Date: 2027-01-02 01:40:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a9c3e7b1d5f8"
down_revision: str | Sequence[str] | None = "f8b2d6a0c4e7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema; runs given up on earlier keep no reason, their error text still says what failed."""
    with op.batch_alter_table("runtime_triggers") as batch:
        batch.add_column(sa.Column("ended_reason", sa.String(length=200), nullable=True))
        batch.add_column(sa.Column("manual_retries", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("runtime_triggers") as batch:
        batch.drop_column("manual_retries")
        batch.drop_column("ended_reason")
