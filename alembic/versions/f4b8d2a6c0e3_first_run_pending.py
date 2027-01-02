"""Whether a user still has the first steps after setup in front of them.

Revision ID: f4b8d2a6c0e3
Revises: e3a7c1f5b9d2
Create Date: 2027-01-02 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f4b8d2a6c0e3"
down_revision: str | Sequence[str] | None = "e3a7c1f5b9d2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema; nobody who already has an account is sent through the first steps."""
    op.add_column("users", sa.Column("first_run_pending", sa.Boolean(), server_default=sa.false(), nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("users", "first_run_pending")
