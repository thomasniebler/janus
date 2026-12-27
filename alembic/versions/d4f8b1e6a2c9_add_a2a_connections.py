"""Let a paired Janus that is not reachable from outside answer questions over its own connection.

Revision ID: d4f8b1e6a2c9
Revises: b7d3f9a1c5e8
Create Date: 2026-12-27 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d4f8b1e6a2c9"
down_revision: str | Sequence[str] | None = "b7d3f9a1c5e8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COLUMNS = {
    "a2a_agents": (
        ("peer_id", sa.Integer()),
        ("connection_seen_at", sa.DateTime()),
        ("connection_error", sa.Text()),
    ),
    "a2a_peers": (("agent_id", sa.Integer()),),
    "a2a_peer_questions": (("remote_id", sa.String(length=64)), ("remote_state", sa.String(length=24))),
}
#: Index on a new column, and whether it is unique.
_INDEXES = {
    "a2a_agents": ("peer_id", True),
    "a2a_peers": ("agent_id", True),
    "a2a_peer_questions": ("remote_id", False),
}


def upgrade() -> None:
    """Upgrade schema."""
    inspector = sa.inspect(op.get_bind())
    for table, columns in _COLUMNS.items():
        present = {column["name"] for column in inspector.get_columns(table)}
        with op.batch_alter_table(table) as batch:
            for name, type_ in columns:
                if name not in present:
                    batch.add_column(sa.Column(name, type_, nullable=True))
        column, unique = _INDEXES[table]
        if f"ix_{table}_{column}" not in {index["name"] for index in inspector.get_indexes(table)}:
            op.create_index(op.f(f"ix_{table}_{column}"), table, [column], unique=unique)
    if "a2a_connection_questions" not in inspector.get_table_names():
        op.create_table(
            "a2a_connection_questions",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("peer_id", sa.Integer(), nullable=False),
            sa.Column("question_id", sa.String(length=64), nullable=False),
            sa.Column("question", sa.Text(), nullable=False),
            sa.Column("state", sa.String(length=24), nullable=False),
            sa.Column("text", sa.Text(), nullable=True),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["peer_id"], ["a2a_peers.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        for column in ("id", "user_id", "peer_id", "question_id", "state", "expires_at"):
            op.create_index(
                op.f(f"ix_a2a_connection_questions_{column}"),
                "a2a_connection_questions",
                [column],
                unique=column == "question_id",
            )


def downgrade() -> None:
    """Downgrade schema: waiting questions, connected agents and the peers behind connections are dropped."""
    op.drop_table("a2a_connection_questions")
    # Older code would treat these rows as ordinary agents without an address and peers with a usable secret.
    op.execute(
        "DELETE FROM a2a_pending_answers WHERE agent_id IN (SELECT id FROM a2a_agents WHERE peer_id IS NOT NULL)"
    )
    op.execute("DELETE FROM a2a_agents WHERE peer_id IS NOT NULL")
    op.execute("DELETE FROM a2a_peer_questions WHERE peer_id IN (SELECT id FROM a2a_peers WHERE agent_id IS NOT NULL)")
    op.execute("DELETE FROM a2a_peers WHERE agent_id IS NOT NULL")
    for table, columns in _COLUMNS.items():
        op.drop_index(op.f(f"ix_{table}_{_INDEXES[table][0]}"), table_name=table)
        with op.batch_alter_table(table) as batch:
            for name, _type in columns:
                batch.drop_column(name)
