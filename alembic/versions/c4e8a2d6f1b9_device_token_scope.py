"""Device tokens get a scope: the action inbox, or adding tasks.

Every existing token keeps what it could do, the inbox.

Revision ID: c4e8a2d6f1b9
Revises: f2c7a9e4b1d6
Create Date: 2026-12-27 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c4e8a2d6f1b9"
down_revision: str | Sequence[str] | None = "f2c7a9e4b1d6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add ``device_tokens.scope``."""
    with op.batch_alter_table("device_tokens") as batch:
        batch.add_column(sa.Column("scope", sa.String(length=16), nullable=False, server_default="inbox"))


def downgrade() -> None:
    """Drop the column. Tokens of another scope go first: without it they would open the inbox."""
    op.execute(sa.text("DELETE FROM device_tokens WHERE scope <> 'inbox'"))
    with op.batch_alter_table("device_tokens") as batch:
        batch.drop_column("scope")
