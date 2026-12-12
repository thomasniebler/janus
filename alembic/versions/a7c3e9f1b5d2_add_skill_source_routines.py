"""Record the tool routines a skill was drafted from.

Revision ID: a7c3e9f1b5d2
Revises: d2f6a8c4e1b7
Create Date: 2026-12-10 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a7c3e9f1b5d2"
down_revision: str | Sequence[str] | None = "d2f6a8c4e1b7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the nullable ``agent_skills.source_routines``; existing skills keep none."""
    with op.batch_alter_table("agent_skills") as batch_op:
        batch_op.add_column(sa.Column("source_routines", sa.JSON(), nullable=True))


def downgrade() -> None:
    """Drop ``agent_skills.source_routines``."""
    with op.batch_alter_table("agent_skills") as batch_op:
        batch_op.drop_column("source_routines")
