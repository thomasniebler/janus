"""Runs record their LLM usage and writes; users get daily limits for unattended work.

Revision ID: f8b2d6a0c4e7
Revises: e7a1c5f9b3d6
Create Date: 2027-01-02 00:50:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f8b2d6a0c4e7"
down_revision: str | Sequence[str] | None = "e7a1c5f9b3d6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COUNTERS = ("llm_calls", "input_tokens", "output_tokens", "write_calls")


def upgrade() -> None:
    """Upgrade schema; the usage of runs stored earlier is unknown and stays at zero."""
    with op.batch_alter_table("runtime_triggers") as batch:
        for name in _COUNTERS:
            batch.add_column(sa.Column(name, sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("llm_model", sa.String(length=200), nullable=True))
    op.create_table(
        "automation_budgets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("daily_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("per_automation_daily_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("notified_day", sa.Date(), nullable=True),
    )
    op.create_index("ix_automation_budgets_id", "automation_budgets", ["id"])
    op.create_index("ix_automation_budgets_user_id", "automation_budgets", ["user_id"], unique=True)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("automation_budgets")
    with op.batch_alter_table("runtime_triggers") as batch:
        batch.drop_column("llm_model")
        for name in reversed(_COUNTERS):
            batch.drop_column(name)
