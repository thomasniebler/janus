"""Stop naming the chat partner as the sender of the user's own WhatsApp messages.

Backfilled direct chats stored the chat's id, which is the other person's, as the sender of messages the
user wrote. Chats with own messages are also marked as changed, so the knowledge index rebuilds their text
with the right author.

Revision ID: c6d1e8a4f2b7
Revises: b9e4c1d7a3f2
Create Date: 2026-12-31 07:30:00.000000

"""

from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c6d1e8a4f2b7"
down_revision: str | Sequence[str] | None = "b9e4c1d7a3f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CHATS = sa.table(
    "whatsapp_conversations",
    sa.column("id", sa.Integer()),
    sa.column("provider_chat_id", sa.String()),
    sa.column("updated_at", sa.DateTime()),
)
_MESSAGES = sa.table(
    "whatsapp_messages",
    sa.column("whatsapp_conversation_id", sa.Integer()),
    sa.column("direction", sa.String()),
    sa.column("sender_identifier", sa.String()),
)


def upgrade() -> None:
    """Clear the wrong sender ids and mark the affected chats as changed."""
    bind = op.get_bind()
    own = _MESSAGES.c.direction == "OUTGOING"
    chat_id = (
        sa.select(_CHATS.c.provider_chat_id)
        .where(_CHATS.c.id == _MESSAGES.c.whatsapp_conversation_id)
        .scalar_subquery()
    )
    bind.execute(_MESSAGES.update().where(own, _MESSAGES.c.sender_identifier == chat_id).values(sender_identifier=None))
    bind.execute(
        _CHATS.update()
        .where(_CHATS.c.id.in_(sa.select(_MESSAGES.c.whatsapp_conversation_id).where(own)))
        .values(updated_at=datetime.now(UTC).replace(tzinfo=None))
    )


def downgrade() -> None:
    """Nothing to restore: the cleared ids were wrong."""
