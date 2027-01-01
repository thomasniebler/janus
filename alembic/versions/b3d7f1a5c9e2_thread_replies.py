"""Replies Janus still owes in threads, so a restart picks them up again.

Revision ID: b3d7f1a5c9e2
Revises: a9c4e6b2d8f1
Create Date: 2027-01-01 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b3d7f1a5c9e2"
down_revision: str | Sequence[str] | None = "a9c4e6b2d8f1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema; nothing is owed yet."""
    op.create_table(
        "thread_replies",
        sa.Column(
            "conversation_id", sa.Integer(), sa.ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("queued_at", sa.DateTime(), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_index(op.f("ix_thread_replies_user_id"), "thread_replies", ["user_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("thread_replies")
