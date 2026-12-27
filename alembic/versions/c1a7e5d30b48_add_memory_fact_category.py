"""Sort memory facts by what they are about.

Revision ID: c1a7e5d30b48
Revises: e7c2a5d8f1b4
Create Date: 2026-12-27 22:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c1a7e5d30b48"
down_revision: str | Sequence[str] | None = "e7c2a5d8f1b4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema: existing facts have no category until the next memory review sorts them."""
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("agent_memory_facts")}
    if "category" not in columns:
        with op.batch_alter_table("agent_memory_facts") as batch:
            batch.add_column(sa.Column("category", sa.String(length=20), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("agent_memory_facts") as batch:
        batch.drop_column("category")
