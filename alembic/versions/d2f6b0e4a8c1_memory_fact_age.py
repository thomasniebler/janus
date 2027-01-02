"""When the user last confirmed a memory fact, and since when Janus asks about it.

Revision ID: d2f6b0e4a8c1
Revises: c1e5a9d3f7b0
Create Date: 2027-01-02 06:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d2f6b0e4a8c1"
down_revision: str | Sequence[str] | None = "c1e5a9d3f7b0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema; a fact the user wrote or confirmed keeps the time that was recorded for it."""
    op.add_column("agent_memory_facts", sa.Column("user_confirmed_at", sa.DateTime(), nullable=True))
    op.add_column("agent_memory_facts", sa.Column("confirm_asked_at", sa.DateTime(), nullable=True))
    # Confirmed without a quote from a chat: the user is the source (``MemoryService._mark_confirmed_by_user``).
    op.execute(
        "UPDATE agent_memory_facts SET user_confirmed_at = verified_at "
        "WHERE verification = 'confirmed' AND evidence_quote IS NULL AND verified_at IS NOT NULL"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("agent_memory_facts", "confirm_asked_at")
    op.drop_column("agent_memory_facts", "user_confirmed_at")
