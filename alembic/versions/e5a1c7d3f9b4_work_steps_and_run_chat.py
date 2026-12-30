"""A thread shows the steps of its work, and a run knows the chat it belongs to.

* ``conversations.work_steps``: Janus's approach and the steps it ticks off.
* ``runtime_triggers.conversation_id``: the chat a follow-up was scheduled in.

Revision ID: e5a1c7d3f9b4
Revises: e5a1c7d3b9f2
Create Date: 2026-12-30 08:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e5a1c7d3f9b4"
down_revision: str | Sequence[str] | None = "e5a1c7d3b9f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("conversations", sa.Column("work_steps", sa.JSON(), nullable=True))
    op.add_column("runtime_triggers", sa.Column("conversation_id", sa.Integer(), nullable=True))
    op.create_index(op.f("ix_runtime_triggers_conversation_id"), "runtime_triggers", ["conversation_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_runtime_triggers_conversation_id"), table_name="runtime_triggers")
    op.drop_column("runtime_triggers", "conversation_id")
    op.drop_column("conversations", "work_steps")
