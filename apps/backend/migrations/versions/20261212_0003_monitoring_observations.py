"""Add monitored_resources and observations tables.

Revision ID: 20261212_0003
Revises: 20261212_0002
Create Date: 2026-12-12 15:52:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261212_0003"
down_revision: str | Sequence[str] | None = "20261212_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "monitored_resources",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("resource_type", sa.String(length=48), nullable=False),
        sa.Column("target", sa.String(length=512), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("details_json", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_monitored_resources_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_monitored_resources")),
    )
    op.create_index(
        op.f("ix_monitored_resources_project_id"),
        "monitored_resources",
        ["project_id"],
        unique=False,
    )

    op.create_table(
        "observations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("collector", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=24), nullable=False),
        sa.Column("signal_key", sa.String(length=160), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("metrics_json", sa.Text(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_observations_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_observations")),
    )
    op.create_index(op.f("ix_observations_collector"), "observations", ["collector"], unique=False)
    op.create_index(
        op.f("ix_observations_observed_at"), "observations", ["observed_at"], unique=False
    )
    op.create_index(
        op.f("ix_observations_project_id"), "observations", ["project_id"], unique=False
    )
    op.create_index(op.f("ix_observations_severity"), "observations", ["severity"], unique=False)
    op.create_index(
        op.f("ix_observations_signal_key"), "observations", ["signal_key"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_observations_signal_key"), table_name="observations")
    op.drop_index(op.f("ix_observations_severity"), table_name="observations")
    op.drop_index(op.f("ix_observations_project_id"), table_name="observations")
    op.drop_index(op.f("ix_observations_observed_at"), table_name="observations")
    op.drop_index(op.f("ix_observations_collector"), table_name="observations")
    op.drop_table("observations")
    op.drop_index(op.f("ix_monitored_resources_project_id"), table_name="monitored_resources")
    op.drop_table("monitored_resources")
