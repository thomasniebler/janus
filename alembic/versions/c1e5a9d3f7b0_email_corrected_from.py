"""Where Janus had put a mail before the user corrected it.

Revision ID: c1e5a9d3f7b0
Revises: b0d4f8c2e6a9
Create Date: 2027-01-02 05:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c1e5a9d3f7b0"
down_revision: str | Sequence[str] | None = "b0d4f8c2e6a9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PRIORITY = postgresql.ENUM("IMPORTANT", "DIGEST", "IGNORE", "SPAM", name="priority", create_type=False)


def upgrade() -> None:
    """Upgrade schema; for earlier corrections the first label is not known, so they stay out of the figures."""
    op.add_column("emails", sa.Column("corrected_from", _PRIORITY, nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("emails", "corrected_from")
