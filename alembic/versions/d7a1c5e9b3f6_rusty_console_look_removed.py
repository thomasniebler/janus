"""Users of the removed Rusty Console look move to the Owl look.

Revision ID: d7a1c5e9b3f6
Revises: c5e9a3b7d1f4
Create Date: 2027-01-01 14:40:00.000000
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d7a1c5e9b3f6"
down_revision: str | Sequence[str] | None = "c5e9a3b7d1f4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade data: nobody keeps a look the app no longer has."""
    op.execute("UPDATE users SET ui_version = 'v4' WHERE ui_version = 'v3'")


def downgrade() -> None:
    """Nothing to restore: who used the removed look is not kept."""
