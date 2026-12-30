"""The history timeline's own tables: its switch, the decisions it noted, and how far it read.

Revision ID: e5a1c7d3b9f2
Revises: d4f9b2e6a8c1
Create Date: 2026-12-30 08:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e5a1c7d3b9f2"
down_revision: str | Sequence[str] | None = "d4f9b2e6a8c1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "history_timeline_settings",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "history_decisions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "conversation_id", sa.Integer(), sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("message_id", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("decided_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_history_decisions_conversation_id", "history_decisions", ["conversation_id"])
    op.create_index("ix_history_decisions_user_time", "history_decisions", ["user_id", "decided_at"])
    op.create_table(
        "history_scans",
        sa.Column(
            "conversation_id", sa.Integer(), sa.ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("until_message_id", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("history_scans")
    op.drop_index("ix_history_decisions_user_time", table_name="history_decisions")
    op.drop_index("ix_history_decisions_conversation_id", table_name="history_decisions")
    op.drop_table("history_decisions")
    op.drop_table("history_timeline_settings")
