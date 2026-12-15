"""monitoring sessions: a single scheduler per database

Revision: 0002
Previous: 0001
Created: 2026-12-15
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "monitor_sessions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("owner", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("heartbeat_at", sa.DateTime(), nullable=False),
        sa.Column("stopped_at", sa.DateTime(), nullable=True),
        sa.Column("stop_reason", sa.String(length=16), nullable=True),
        sa.CheckConstraint(
            "kind IN ('cli','app','library')", name=op.f("ck_monitor_sessions_kind")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_monitor_sessions")),
    )
    op.create_index(
        op.f("ix_monitor_sessions_started_at"), "monitor_sessions", ["started_at"], unique=False
    )
    op.create_index(
        "uq_monitor_sessions_active",
        "monitor_sessions",
        ["active"],
        unique=True,
        sqlite_where=sa.text("active = 1"),
    )


def downgrade() -> None:
    op.drop_table("monitor_sessions")
