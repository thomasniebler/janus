"""When the user corrected a mail's label, so that the classifier can learn from it.

Revision ID: a6c2e8f4b1d9
Revises: d8f2b6c4e1a7
Create Date: 2027-01-01 20:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a6c2e8f4b1d9"
down_revision: str | Sequence[str] | None = "d8f2b6c4e1a7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema; earlier corrections were not recorded, so existing mail has none."""
    op.add_column("emails", sa.Column("corrected_at", sa.DateTime(), nullable=True))
    op.create_index("ix_emails_corrected_at", "emails", ["corrected_at"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_emails_corrected_at", table_name="emails")
    op.drop_column("emails", "corrected_at")
