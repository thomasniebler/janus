"""Users of the removed Classic look move to the Owl look, which is the default now.

Revision ID: e9c3a7d1f5b8
Revises: d7a1c5e9b3f6
Create Date: 2027-01-01 15:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e9c3a7d1f5b8"
down_revision: str | Sequence[str] | None = "d7a1c5e9b3f6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade data and the column default: nobody keeps a look the app no longer has."""
    op.execute("UPDATE users SET ui_version = 'v4' WHERE ui_version NOT IN ('v2', 'v4', 'v5')")
    with op.batch_alter_table("users") as batch:
        batch.alter_column("ui_version", existing_type=sa.String(), existing_nullable=False, server_default="v4")


def downgrade() -> None:
    """Restore the old column default; who used the removed look is not kept."""
    with op.batch_alter_table("users") as batch:
        batch.alter_column("ui_version", existing_type=sa.String(), existing_nullable=False, server_default="v1")
