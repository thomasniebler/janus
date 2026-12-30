"""Tasks can live in Google Tasks or Microsoft To Do: the owner's choice and each task's link to its service.

* ``users.task_backend``: where the owner's tasks live; empty until they chose.
* ``planner_tasks``: ``backend``, the ``remote_*`` link and ``moved_from``. Existing tasks are local.
* ``planner_accounts.provider`` also takes ``MICROSOFT_TODO``.

Revision ID: e7b3c9d1f5a2
Revises: e5a1c7d3b9f2
Create Date: 2026-12-30 09:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e7b3c9d1f5a2"
down_revision: str | Sequence[str] | None = "e5a1c7d3b9f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OLD_PROVIDERS = ("GOOGLE_CALENDAR", "GOOGLE_TASKS", "MICROSOFT_CALENDAR", "O365", "JIRA", "ADO")
_NEW_PROVIDERS = (*_OLD_PROVIDERS, "MICROSOFT_TODO")
_REMOTE_COLUMNS = ("remote_id", "remote_list_id", "remote_list_name", "remote_url")


def _provider_enum(values: tuple[str, ...]) -> sa.Enum:
    return sa.Enum(*values, name="provider", native_enum=False, create_constraint=True)


def _set_provider_values(values: tuple[str, ...], previous: tuple[str, ...]) -> None:
    with op.batch_alter_table("planner_accounts") as batch_op:
        batch_op.alter_column(
            "provider",
            existing_type=_provider_enum(previous),
            type_=_provider_enum(values),
            existing_nullable=True,
        )


def upgrade() -> None:
    """Upgrade schema."""
    if op.get_bind().dialect.name == "postgresql":
        with op.get_context().autocommit_block():
            op.execute("ALTER TYPE provider ADD VALUE IF NOT EXISTS 'MICROSOFT_TODO'")
    else:
        _set_provider_values(_NEW_PROVIDERS, _OLD_PROVIDERS)
    op.add_column("users", sa.Column("task_backend", sa.String(length=16), nullable=True))
    op.add_column("planner_tasks", sa.Column("backend", sa.String(length=16), nullable=False, server_default="local"))
    for name in _REMOTE_COLUMNS:
        op.add_column("planner_tasks", sa.Column(name, sa.String(), nullable=True))
    op.add_column("planner_tasks", sa.Column("remote_snapshot", sa.JSON(), nullable=True))
    op.add_column("planner_tasks", sa.Column("moved_from", sa.JSON(), nullable=True))
    op.create_index(op.f("ix_planner_tasks_backend"), "planner_tasks", ["backend"])
    op.create_index(op.f("ix_planner_tasks_remote_id"), "planner_tasks", ["remote_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_planner_tasks_remote_id"), table_name="planner_tasks")
    op.drop_index(op.f("ix_planner_tasks_backend"), table_name="planner_tasks")
    for name in ("moved_from", "remote_snapshot", *reversed(_REMOTE_COLUMNS), "backend"):
        op.drop_column("planner_tasks", name)
    op.drop_column("users", "task_backend")
    op.execute("DELETE FROM planner_accounts WHERE provider = 'MICROSOFT_TODO'")
    if op.get_bind().dialect.name != "postgresql":
        _set_provider_values(_OLD_PROVIDERS, _NEW_PROVIDERS)
