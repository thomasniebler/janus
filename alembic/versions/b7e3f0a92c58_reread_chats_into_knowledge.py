"""Read every ingested chat into the knowledge search again.

A chat's text names its speakers "User" and "Janus". Texts stored with the raw
role ("assistant:") match the prompt-injection detector's role_spoofing rule.
Without a source date, the knowledge worker treats a chat as changed and
rebuilds its passages.

Revision ID: b7e3f0a92c58
Revises: a4d9c2e6f713
Create Date: 2026-12-29 08:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7e3f0a92c58"
down_revision: str | Sequence[str] | None = "a4d9c2e6f713"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Mark ingested chats as changed."""
    op.execute("UPDATE knowledge_sources SET source_updated_at = NULL WHERE source_type = 'conversation'")


def downgrade() -> None:
    """Nothing to undo: the next ingestion sets the date again."""
