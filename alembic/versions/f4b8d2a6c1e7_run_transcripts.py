"""The transcript of unattended runs.

Revision ID: f4b8d2a6c1e7
Revises: c5e9a3b7d1f4
Create Date: 2027-01-01 17:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f4b8d2a6c1e7"
down_revision: str | Sequence[str] | None = "c5e9a3b7d1f4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema; runs from before have no transcript."""
    op.create_table(
        "run_transcript_entries",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("task_id", sa.String(), nullable=False),
        sa.Column("step_id", sa.String(), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column("tool_name", sa.String(), nullable=True),
        sa.Column("phase", sa.String(length=16), nullable=True),
        sa.Column("args", sa.JSON(), nullable=True),
        sa.Column("args_truncated", sa.Boolean(), nullable=False),
        sa.Column("result_preview", sa.Text(), nullable=True),
        sa.Column("result_truncated", sa.Boolean(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_run_transcript_entries_user_task", "run_transcript_entries", ["user_id", "task_id"])
    op.create_index("ix_run_transcript_entries_created_at", "run_transcript_entries", ["created_at"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_run_transcript_entries_created_at", table_name="run_transcript_entries")
    op.drop_index("ix_run_transcript_entries_user_task", table_name="run_transcript_entries")
    op.drop_table("run_transcript_entries")
