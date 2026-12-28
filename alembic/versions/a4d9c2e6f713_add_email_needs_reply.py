"""Keep whether a mail waits for the user's answer.

Revision ID: a4d9c2e6f713
Revises: c1a7e5d30b48
Create Date: 2026-12-27 23:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a4d9c2e6f713"
down_revision: str | Sequence[str] | None = "c1a7e5d30b48"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema: stored mail counts as not waiting."""
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("emails")}
    if "needs_reply" not in columns:
        with op.batch_alter_table("emails") as batch:
            batch.add_column(sa.Column("needs_reply", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("emails") as batch:
        batch.drop_column("needs_reply")
