"""Buttons under Janus's questions, and built-ins that look for evidence before they ask.

* A question block keeps what the user pressed; a collected note keeps its answers.
* The built-in mail processing and Secretary get the tools to close what is settled, and their instructions the
  matching steps. Text the user rewrote stays as it is.

Revision ID: b7d3f9a1c5e8
Revises: e6a1c9d3f7b2
Create Date: 2026-12-27 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7d3f9a1c5e8"
down_revision: str | Sequence[str] | None = "e6a1c9d3f7b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TOOL_IDS = ("reminders", "planner.suggestions.review")

#: (old, new) passages by built-in, replaced as text, so every other edit of the user stays.
_PASSAGES: dict[str, tuple[tuple[str, str], ...]] = {
    "builtin.mail": (
        (
            "IMPORTANT = needs my attention or action soon; DIGEST = worth reading later in the afternoon digest;",
            "IMPORTANT = I must act or decide soon and would lose something by seeing it tonight (a sender calling it "
            "urgent is not enough); DIGEST = worth reading later in the afternoon digest, such as receipts, "
            "confirmations and shipping notices;",
        ),
        (
            "propose it with suggest_planner_item.\n\n",
            "propose it with suggest_planner_item.\n"
            "5. If it shows that something is already done (a payment received, a booking confirmed, a document "
            "delivered), close the matching reminder below with complete_reminder and dismiss the matching planner "
            "suggestion with dismiss_planner_suggestions. Do not record it as something I still have to do.\n\n",
        ),
    ),
    "builtin.secretary": (
        (
            "Then decide how to reach me, and prefer",
            "Before you raise anything, check that it is still open: search my mail, messages and tasks for the "
            "payment confirmation, the reply, the booking. If it is settled, close its reminder with "
            "complete_reminder and do not ask me about it. Be strict about what is important: most things are not, "
            "and a sender calling something urgent, an ordinary bill, or a date that is days away does not make it "
            "time-critical.\n\n"
            "Then decide how to reach me, and prefer",
        ),
        (
            "Open with the finding, say what you did already, and ask the concrete question or offer the options.",
            "Open with the finding and say what you did already. Put the answers I am likely to give into options, "
            "as next actions, so I only have to press a button; I can always skip.",
        ),
        (
            "If I ignored a topic twice, drop it.",
            "If I skipped something, never bring it up again. If I ignored a topic twice, drop it.",
        ),
    ),
}

_definitions = sa.table(
    "trigger_definitions",
    sa.column("id", sa.Integer),
    sa.column("builtin_key", sa.String),
    sa.column("objective", sa.Text),
    sa.column("tool_ids", sa.JSON),
)


def _built_ins(bind) -> list:
    return list(bind.execute(sa.select(_definitions).where(_definitions.c.builtin_key.in_(_PASSAGES))))


def _update(bind, definition_id: int, **values) -> None:
    bind.execute(_definitions.update().where(_definitions.c.id == definition_id).values(**values))


def upgrade() -> None:
    """Add the columns, then the tools and the instructions."""
    with op.batch_alter_table("conversation_ui_blocks") as batch:
        batch.add_column(sa.Column("answered_at", sa.DateTime(), nullable=True))
        batch.add_column(sa.Column("answer", sa.String(), nullable=True))
    with op.batch_alter_table("janus_notes") as batch:
        batch.add_column(sa.Column("options", sa.JSON(), nullable=True))
    bind = op.get_bind()
    for row in _built_ins(bind):
        objective = row.objective
        for old, new in _PASSAGES[row.builtin_key]:
            objective = objective.replace(old, new)
        _update(bind, row.id, objective=objective)
        if isinstance(row.tool_ids, list):
            added = [tool_id for tool_id in _TOOL_IDS if tool_id not in row.tool_ids]
            _update(bind, row.id, tool_ids=[*row.tool_ids, *added])


def downgrade() -> None:
    """Take them out again."""
    bind = op.get_bind()
    for row in _built_ins(bind):
        objective = row.objective
        for old, new in _PASSAGES[row.builtin_key]:
            objective = objective.replace(new, old)
        _update(bind, row.id, objective=objective)
        if isinstance(row.tool_ids, list):
            _update(bind, row.id, tool_ids=[tool_id for tool_id in row.tool_ids if tool_id not in _TOOL_IDS])
    with op.batch_alter_table("janus_notes") as batch:
        batch.drop_column("options")
    with op.batch_alter_table("conversation_ui_blocks") as batch:
        batch.drop_column("answer")
        batch.drop_column("answered_at")
