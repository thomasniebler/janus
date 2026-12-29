"""Threads are linked to local tasks, close by themselves, and get parts of main chat messages.

* ``conversations``: the linked task, who marked the thread as done, and the open question whether to stop it.
* ``chat_handovers``: which words of the user went from the main chat into which thread.

Revision ID: c3e8a1f5d702
Revises: a4d9c2e6f713
Create Date: 2026-12-29 08:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c3e8a1f5d702"
down_revision: str | Sequence[str] | None = "a4d9c2e6f713"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("conversations", sa.Column("done_by_janus", sa.Boolean(), nullable=False, server_default="0"))
    op.add_column("conversations", sa.Column("close_asked", sa.Boolean(), nullable=False, server_default="0"))
    op.add_column("conversations", sa.Column("planner_task_id", sa.Integer(), nullable=True))
    op.create_index("uq_conversations_planner_task_id", "conversations", ["planner_task_id"], unique=True)
    op.create_table(
        "chat_handovers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("thread_id", sa.Integer(), sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("joined", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("reopened", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("moved_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    for column in ("id", "user_id", "thread_id"):
        op.create_index(op.f(f"ix_chat_handovers_{column}"), "chat_handovers", [column])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("chat_handovers")
    op.drop_index("uq_conversations_planner_task_id", table_name="conversations")
    for column in ("planner_task_id", "close_asked", "done_by_janus"):
        op.drop_column("conversations", column)
