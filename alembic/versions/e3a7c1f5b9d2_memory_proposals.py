"""The facts a proposed merge would replace.

Revision ID: e3a7c1f5b9d2
Revises: d2f6b0e4a8c1
Create Date: 2027-01-02 08:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e3a7c1f5b9d2"
down_revision: str | Sequence[str] | None = "d2f6b0e4a8c1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema; PostgreSQL keeps the status in an enum type, which learns the two new states."""
    if op.get_bind().dialect.name == "postgresql":
        with op.get_context().autocommit_block():
            op.execute("ALTER TYPE agentmemorystatus ADD VALUE IF NOT EXISTS 'PROPOSED'")
            op.execute("ALTER TYPE agentmemorystatus ADD VALUE IF NOT EXISTS 'DECLINED'")
    op.add_column("agent_memory_facts", sa.Column("proposed_from", sa.Text(), nullable=True))


def downgrade() -> None:
    """Downgrade schema; proposals and declined merges are no facts and go with the column."""
    op.execute("DELETE FROM agent_memory_facts WHERE status IN ('PROPOSED', 'DECLINED')")
    op.drop_column("agent_memory_facts", "proposed_from")
