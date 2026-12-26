"""The main chat, its threads, and the condensed older part of a main chat.

Existing conversations stay ordinary chats outside the main chat.

Revision ID: e6a1c9d3f7b2
Revises: c4e8a2d6f0b3
Create Date: 2026-12-26 20:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e6a1c9d3f7b2"
down_revision: str | Sequence[str] | None = "c4e8a2d6f0b3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the columns, the thread link and the one-main-chat-per-user index."""
    with op.batch_alter_table("conversations") as batch:
        batch.add_column(sa.Column("is_main", sa.Boolean(), server_default="0", nullable=False))
        batch.add_column(sa.Column("parent_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("parent_message_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("brief", sa.Text(), nullable=True))
        batch.add_column(sa.Column("done_at", sa.DateTime(), nullable=True))
        batch.add_column(sa.Column("summary", sa.Text(), nullable=True))
        batch.add_column(sa.Column("summary_until_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_conversations_parent_id", "conversations", ["parent_id"], ["id"], ondelete="SET NULL"
        )
    op.create_index(op.f("ix_conversations_parent_id"), "conversations", ["parent_id"])
    op.create_index(
        "uq_conversations_main_per_user",
        "conversations",
        ["user_id"],
        unique=True,
        sqlite_where=sa.text("is_main = 1"),
        postgresql_where=sa.text("is_main"),
    )


def downgrade() -> None:
    """Drop them again; threads become ordinary chats."""
    op.drop_index("uq_conversations_main_per_user", table_name="conversations")
    op.drop_index(op.f("ix_conversations_parent_id"), table_name="conversations")
    with op.batch_alter_table("conversations") as batch:
        batch.drop_constraint("fk_conversations_parent_id", type_="foreignkey")
        for name in ("summary_until_id", "summary", "done_at", "brief", "parent_message_id", "parent_id", "is_main"):
            batch.drop_column(name)
