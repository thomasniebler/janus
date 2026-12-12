"""Add per-category tool policies.

Revision ID: b4d8f2a6c1e9
Revises: e3b9c1d7a4f2
Create Date: 2026-12-12 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b4d8f2a6c1e9"
down_revision: str | Sequence[str] | None = "e3b9c1d7a4f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create ``tool_category_policies``; no rows, so every toolbox keeps its current effective policy."""
    op.create_table(
        "tool_category_policies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category", sa.String(), nullable=False),
        sa.Column("scope", sa.String(), nullable=False),
        sa.Column("unattended_allowed", sa.Boolean(), nullable=True),
        sa.Column("chat_mode", sa.String(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("user_id", "category", "scope", name="uq_tool_category_policies_user_category_scope"),
    )
    op.create_index("ix_tool_category_policies_id", "tool_category_policies", ["id"], unique=False)
    op.create_index("ix_tool_category_policies_user_id", "tool_category_policies", ["user_id"], unique=False)


def downgrade() -> None:
    """Drop ``tool_category_policies``."""
    op.drop_index("ix_tool_category_policies_user_id", table_name="tool_category_policies")
    op.drop_index("ix_tool_category_policies_id", table_name="tool_category_policies")
    op.drop_table("tool_category_policies")
