"""Which kind of coach a coach is.

Revision ID: b6d0f4c8e2a5
Revises: a5c9e3b7d1f4
Create Date: 2027-01-02 13:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b6d0f4c8e2a5"
down_revision: str | Sequence[str] | None = "a5c9e3b7d1f4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema; every coach so far is a training coach."""
    op.add_column("coaches", sa.Column("kind", sa.String(length=20), server_default="training", nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("coaches", "kind")
