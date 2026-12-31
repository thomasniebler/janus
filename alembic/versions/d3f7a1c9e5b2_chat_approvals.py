"""Chat approvals: tool calls that wait until the user answers.

Revision ID: d3f7a1c9e5b2
Revises: c6d1e8a4f2b7
Create Date: 2026-12-31 08:45:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d3f7a1c9e5b2"
down_revision: str | Sequence[str] | None = "c6d1e8a4f2b7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "chat_approvals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "conversation_id", sa.Integer(), sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("call_id", sa.String(64), nullable=False),
        sa.Column("tool_id", sa.String(200), nullable=False),
        sa.Column("tool_name", sa.String(200), nullable=False),
        sa.Column("display_name", sa.String(200), nullable=False),
        sa.Column("risk_level", sa.String(16), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("args_encrypted", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("result", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sqlite_autoincrement=True,
    )
    op.create_index(op.f("ix_chat_approvals_user_id"), "chat_approvals", ["user_id"])
    op.create_index(op.f("ix_chat_approvals_conversation_id"), "chat_approvals", ["conversation_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("chat_approvals")
