"""Speech providers, chat over Telegram, and the Secretary's collected notes.

Existing Telegram bots keep starting triggers until their owner switches the chat on.

Revision ID: c4e8a2d6f0b3
Revises: b8e2d4a6c1f7
Create Date: 2026-12-26 08:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c4e8a2d6f0b3"
down_revision: str | Sequence[str] | None = "b8e2d4a6c1f7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SETTINGS = (
    "speech_provider",
    "speech_model",
    "speech_language",
    "speech_base_url",
    "voice_provider",
    "voice_model",
    "voice_name",
)

#: The delivery step of the Secretary's instructions, before and after. Replaced as text, so an objective the user
#: edited keeps every other change (and one whose delivery step they rewrote stays as it is).
_OLD_STEP = (
    "At most one per run.\n"
    "3. Only if it is time-critical (I must act within about a day and would miss it otherwise): also send one short "
    "notify_me_on_whatsapp message, in addition to the conversation, so I find the details there."
)
_NEW_STEP = (
    "At most one per run. I read these once a day, collected.\n"
    "3. Only if it is time-critical (I must act within about a day and would miss it otherwise): start the "
    "conversation with urgent=true, so I get it at once. If the result says it did not go to Telegram, also send one "
    "short notify_me_on_whatsapp message."
)


def _replace_step(old: str, new: str) -> None:
    op.execute(
        sa.text(
            "UPDATE trigger_definitions SET objective = replace(objective, :old, :new) "
            "WHERE builtin_key = 'builtin.secretary'"
        ).bindparams(old=old, new=new)
    )


def upgrade() -> None:
    """Add the columns and the notes table."""
    with op.batch_alter_table("settings") as batch:
        for name in _SETTINGS:
            length = 16 if name == "speech_language" else None
            batch.add_column(sa.Column(name, sa.String(length), nullable=True))
    with op.batch_alter_table("telegram_bots") as batch:
        batch.add_column(sa.Column("chat_enabled", sa.Boolean(), server_default="0", nullable=False))
        batch.add_column(sa.Column("conversation_id", sa.Integer(), nullable=True))
    with op.batch_alter_table("notification_preferences") as batch:
        batch.add_column(sa.Column("secretary_notes_hour", sa.Integer(), server_default="17", nullable=False))
    op.create_table(
        "janus_notes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("trigger_id", sa.String(), nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=True),
        sa.Column("delivered_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    for column in ("id", "user_id", "trigger_id"):
        op.create_index(op.f(f"ix_janus_notes_{column}"), "janus_notes", [column])
    _replace_step(_OLD_STEP, _NEW_STEP)


def downgrade() -> None:
    """Drop them again."""
    _replace_step(_NEW_STEP, _OLD_STEP)
    op.drop_table("janus_notes")
    with op.batch_alter_table("notification_preferences") as batch:
        batch.drop_column("secretary_notes_hour")
    with op.batch_alter_table("telegram_bots") as batch:
        batch.drop_column("conversation_id")
        batch.drop_column("chat_enabled")
    with op.batch_alter_table("settings") as batch:
        for name in reversed(_SETTINGS):
            batch.drop_column(name)
