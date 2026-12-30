"""Threads, tasks and automations can belong to a topic.

Revision ID: a7d2f4b8c1e6
Revises: f4c8a2e6b0d3
Create Date: 2026-12-30 09:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a7d2f4b8c1e6"
down_revision: str | Sequence[str] | None = "f4c8a2e6b0d3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES = ("conversations", "planner_tasks", "trigger_definitions")


def upgrade() -> None:
    """Upgrade schema."""
    for table in _TABLES:
        with op.batch_alter_table(table) as batch_op:
            batch_op.add_column(sa.Column("topic_id", sa.Integer(), nullable=True))
            batch_op.create_foreign_key(
                f"fk_{table}_topic_id", "tracked_topics", ["topic_id"], ["id"], ondelete="SET NULL"
            )
            batch_op.create_index(batch_op.f(f"ix_{table}_topic_id"), ["topic_id"])


def downgrade() -> None:
    """Downgrade schema."""
    for table in _TABLES:
        with op.batch_alter_table(table) as batch_op:
            batch_op.drop_index(batch_op.f(f"ix_{table}_topic_id"))
            batch_op.drop_constraint(f"fk_{table}_topic_id", type_="foreignkey")
            batch_op.drop_column("topic_id")
