"""What a chat tool call changed is kept for ten minutes, so the user can undo it.

Revision ID: b0d4f8c2e6a9
Revises: a9c3e7b1d5f8
Create Date: 2027-01-02 03:10:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b0d4f8c2e6a9"
down_revision: str | Sequence[str] | None = "a9c3e7b1d5f8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema; earlier calls get no undo."""
    op.create_table(
        "tool_undos",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "conversation_id", sa.Integer(), sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=True
        ),
        sa.Column("call_id", sa.String(length=64), nullable=False),
        sa.Column("tool_name", sa.String(length=200), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("undone_at", sa.DateTime(), nullable=True),
        sa.Column("told", sa.Boolean(), nullable=False, server_default="0"),
    )
    op.create_index("ix_tool_undos_user_id", "tool_undos", ["user_id"])
    op.create_index("ix_tool_undos_conversation_id", "tool_undos", ["conversation_id"])
    op.create_index("ix_tool_undos_call_id", "tool_undos", ["call_id"], unique=True)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_tool_undos_call_id", table_name="tool_undos")
    op.drop_index("ix_tool_undos_conversation_id", table_name="tool_undos")
    op.drop_index("ix_tool_undos_user_id", table_name="tool_undos")
    op.drop_table("tool_undos")
