"""Keep where the notes before a reply's tool calls end, so the chat can set them apart from the answer.

Revision ID: d7b3f1a9c5e2
Revises: c6d1e8a4f2b7
Create Date: 2026-12-31 09:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d7b3f1a9c5e2"
down_revision: str | Sequence[str] | None = "c6d1e8a4f2b7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the offsets; earlier replies have none."""
    with op.batch_alter_table("conversation_messages") as batch_op:
        batch_op.add_column(sa.Column("step_ends", sa.JSON(), nullable=True))


def downgrade() -> None:
    """Drop the offsets."""
    with op.batch_alter_table("conversation_messages") as batch_op:
        batch_op.drop_column("step_ends")
