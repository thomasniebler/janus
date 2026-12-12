"""Keep what the model saw of each chat tool call, so later turns can replay it.

Additive only: nullable ``conversation_tool_calls.model_args`` (the redacted
arguments, strings not shortened) and ``model_output`` (the tool's answer as
the model saw it, spotlighted when untrusted), both capped in
``services/tool_call_events.py``. Existing rows keep ``NULL``; the chat
history then falls back to ``args`` and ``result_preview``.

Revision ID: e3b9c1d7a4f2
Revises: a7c3e9f1b5d2
Create Date: 2026-12-12 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e3b9c1d7a4f2"
down_revision: str | Sequence[str] | None = "a7c3e9f1b5d2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "conversation_tool_calls"


def upgrade() -> None:
    """Add the nullable model_args and model_output columns."""
    with op.batch_alter_table(_TABLE) as batch_op:
        batch_op.add_column(sa.Column("model_args", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("model_output", sa.Text(), nullable=True))


def downgrade() -> None:
    """Drop both columns; the tool-call rows themselves are kept."""
    with op.batch_alter_table(_TABLE) as batch_op:
        batch_op.drop_column("model_output")
        batch_op.drop_column("model_args")
