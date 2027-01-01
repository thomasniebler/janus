"""Input tokens a provider read from its prompt cache, per usage day.

Revision ID: c5e9a3b7d1f4
Revises: b3d7f1a5c9e2
Create Date: 2027-01-01 13:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c5e9a3b7d1f4"
down_revision: str | Sequence[str] | None = "b3d7f1a5c9e2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema; existing days count no cached tokens."""
    with op.batch_alter_table("llm_usage_days") as batch:
        batch.add_column(sa.Column("cached_input_tokens", sa.Integer(), server_default="0", nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("llm_usage_days") as batch:
        batch.drop_column("cached_input_tokens")
