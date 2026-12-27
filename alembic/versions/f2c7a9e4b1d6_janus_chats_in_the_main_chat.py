"""What Janus starts by itself becomes a thread of the main chat, which shows what its threads reported.

* A thread keeps the message it shows in the main chat.
* Existing conversations Janus started become threads. The main chat shows the unread ones; the others are done.
* The linked Telegram chat goes back to the main chat.

Revision ID: f2c7a9e4b1d6
Revises: d4f8b1e6a2c9
Create Date: 2026-12-27 21:00:00.000000
"""

from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f2c7a9e4b1d6"
down_revision: str | Sequence[str] | None = "d4f8b1e6a2c9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_conversations = sa.table(
    "conversations",
    sa.column("id", sa.Integer),
    sa.column("user_id", sa.Integer),
    sa.column("title", sa.String),
    sa.column("origin", sa.String),
    sa.column("unread", sa.Boolean),
    sa.column("is_main", sa.Boolean),
    sa.column("parent_id", sa.Integer),
    sa.column("done_at", sa.DateTime),
    sa.column("reported_message_id", sa.Integer),
    sa.column("created_at", sa.DateTime),
    sa.column("updated_at", sa.DateTime),
)
_messages = sa.table("conversation_messages", sa.column("id", sa.Integer), sa.column("conversation_id", sa.Integer))
_telegram_bots = sa.table("telegram_bots", sa.column("conversation_id", sa.Integer))


def _main_chat(bind, user_id: int) -> int:
    chats = _conversations.c
    find = sa.select(chats.id).where(chats.user_id == user_id, chats.is_main.is_(True))
    main_id = bind.execute(find).scalar()
    if main_id is None:
        now = datetime.now(UTC).replace(tzinfo=None)
        bind.execute(
            _conversations.insert().values(
                user_id=user_id,
                title="Main chat",
                origin="user",
                unread=False,
                is_main=True,
                created_at=now,
                updated_at=now,
            )
        )
        main_id = bind.execute(find).scalar_one()
    return main_id


def upgrade() -> None:
    """Add the column, then move what Janus started under the main chat."""
    with op.batch_alter_table("conversations") as batch:
        batch.add_column(sa.Column("reported_message_id", sa.Integer(), nullable=True))
    bind = op.get_bind()
    chats = _conversations.c
    from_janus = sa.and_(chats.origin == "janus", chats.parent_id.is_(None))
    for user_id in bind.execute(sa.select(chats.user_id).where(from_janus).distinct()).scalars().all():
        opening = (
            sa.select(sa.func.min(_messages.c.id)).where(_messages.c.conversation_id == chats.id).scalar_subquery()
        )
        bind.execute(
            _conversations.update()
            .where(from_janus, chats.user_id == user_id)
            .values(
                parent_id=_main_chat(bind, user_id),
                reported_message_id=sa.case((chats.unread.is_(True), opening), else_=None),
                done_at=sa.case((chats.unread.is_(True), None), else_=chats.updated_at),
            )
        )
    bind.execute(_telegram_bots.update().values(conversation_id=None))


def downgrade() -> None:
    """What Janus started stands outside the main chat again."""
    chats = _conversations.c
    op.get_bind().execute(_conversations.update().where(chats.origin == "janus").values(parent_id=None, done_at=None))
    with op.batch_alter_table("conversations") as batch:
        batch.drop_column("reported_message_id")
