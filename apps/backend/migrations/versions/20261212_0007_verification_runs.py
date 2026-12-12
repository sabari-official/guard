"""Add verification_runs table for isolated sandbox testing and strict regression gating.

Revision ID: 20261212_0007
Revises: 20261212_0006
Create Date: 2026-12-12 17:10:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261212_0007"
down_revision: str | Sequence[str] | None = "20261212_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "verification_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("incident_id", sa.String(length=36), nullable=True),
        sa.Column("command", sa.String(length=255), nullable=False),
        sa.Column("verification_depth", sa.String(length=32), nullable=False),
        sa.Column("sandbox_cache_id", sa.String(length=80), nullable=False),
        sa.Column("network_mode", sa.String(length=24), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("exit_code", sa.Integer(), nullable=True),
        sa.Column("passed_count", sa.Integer(), nullable=False),
        sa.Column("failed_count", sa.Integer(), nullable=False),
        sa.Column("skipped_tests_json", sa.Text(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("patch_sha256", sa.String(length=64), nullable=True),
        sa.Column("stdout_excerpt", sa.Text(), nullable=False),
        sa.Column("stderr_excerpt", sa.Text(), nullable=False),
        sa.Column("environment_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["incident_id"],
            ["incidents.id"],
            name=op.f("fk_verification_runs_incident_id_incidents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_verification_runs_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_verification_runs")),
    )
    op.create_index(
        op.f("ix_verification_runs_created_at"), "verification_runs", ["created_at"], unique=False
    )
    op.create_index(
        op.f("ix_verification_runs_incident_id"),
        "verification_runs",
        ["incident_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_verification_runs_project_id"), "verification_runs", ["project_id"], unique=False
    )
    op.create_index(
        op.f("ix_verification_runs_status"), "verification_runs", ["status"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_verification_runs_status"), table_name="verification_runs")
    op.drop_index(op.f("ix_verification_runs_project_id"), table_name="verification_runs")
    op.drop_index(op.f("ix_verification_runs_incident_id"), table_name="verification_runs")
    op.drop_index(op.f("ix_verification_runs_created_at"), table_name="verification_runs")
    op.drop_table("verification_runs")
