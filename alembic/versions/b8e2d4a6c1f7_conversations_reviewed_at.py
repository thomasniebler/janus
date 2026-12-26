"""Conversations: how far the nightly memory review has read them.

Existing chats count as read: their facts were stored after each turn and their text is already indexed.

Revision ID: b8e2d4a6c1f7
Revises: a3d7f1c5e9b2
Create Date: 2026-12-24 08:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b8e2d4a6c1f7"
down_revision: str | Sequence[str] | None = "a3d7f1c5e9b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the column and mark every existing conversation as read."""
    with op.batch_alter_table("conversations") as batch:
        batch.add_column(sa.Column("reviewed_at", sa.DateTime(), nullable=True))
    op.execute(sa.text("UPDATE conversations SET reviewed_at = updated_at"))


def downgrade() -> None:
    """Drop the column."""
    with op.batch_alter_table("conversations") as batch:
        batch.drop_column("reviewed_at")
