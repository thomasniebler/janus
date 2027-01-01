"""Notes on topics, and which memory facts the review has checked for belonging in memory at all.

Revision ID: a9c4e6b2d8f1
Revises: e8b2d5f7a4c6
Create Date: 2027-01-01 08:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a9c4e6b2d8f1"
down_revision: str | Sequence[str] | None = "e8b2d5f7a4c6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema; existing facts stay unchecked, so the next review reads them."""
    with op.batch_alter_table("agent_memory_facts") as batch:
        batch.add_column(sa.Column("screened_at", sa.DateTime(), nullable=True))
    op.create_table(
        "topic_notes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("topic_id", sa.Integer(), sa.ForeignKey("tracked_topics.id", ondelete="CASCADE"), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("by_user", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    for column in ("id", "user_id", "topic_id"):
        op.create_index(op.f(f"ix_topic_notes_{column}"), "topic_notes", [column])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("topic_notes")
    with op.batch_alter_table("agent_memory_facts") as batch:
        batch.drop_column("screened_at")
