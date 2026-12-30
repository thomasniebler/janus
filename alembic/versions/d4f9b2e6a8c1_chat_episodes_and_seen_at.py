"""Finished work becomes one line of memory, and the main chat knows when it was last looked at.

* ``chat_episodes``: one line per done thread and per finished subject of the main chat.
* ``conversations.seen_at``: when the owner last looked at the main chat.

Revision ID: d4f9b2e6a8c1
Revises: c3e8a1f5d702
Create Date: 2026-12-30 07:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d4f9b2e6a8c1"
down_revision: str | Sequence[str] | None = "c3e8a1f5d702"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("conversations", sa.Column("seen_at", sa.DateTime(), nullable=True))
    op.create_table(
        "chat_episodes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column(
            "conversation_id", sa.Integer(), sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("first_message_id", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_message_id", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("result", sa.Text(), nullable=False, server_default=""),
        sa.Column("result_by", sa.String(length=8), nullable=False, server_default="preview"),
        sa.Column("happened_at", sa.DateTime(), nullable=False),
        sa.Column("recalled_at", sa.DateTime(), nullable=True),
        sa.Column("recall_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    for column in ("id", "user_id", "conversation_id"):
        op.create_index(op.f(f"ix_chat_episodes_{column}"), "chat_episodes", [column])
    op.create_index("uq_chat_episodes_place", "chat_episodes", ["conversation_id", "first_message_id"], unique=True)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("chat_episodes")
    op.drop_column("conversations", "seen_at")
