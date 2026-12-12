"""Add provider_usage and agent_runs tables for free-only AI orchestration.

Revision ID: 20261212_0006
Revises: 20261212_0005
Create Date: 2026-12-12 16:58:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261212_0006"
down_revision: str | Sequence[str] | None = "20261212_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "provider_usage",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("incident_id", sa.String(length=36), nullable=True),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("provider_name", sa.String(length=32), nullable=False),
        sa.Column("model_id", sa.String(length=120), nullable=False),
        sa.Column("outcome", sa.String(length=32), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False),
        sa.Column("completion_tokens", sa.Integer(), nullable=False),
        sa.Column("billing_verified_zero", sa.Boolean(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("error_code", sa.String(length=48), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["incident_id"],
            ["incidents.id"],
            name=op.f("fk_provider_usage_incident_id_incidents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_provider_usage_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_provider_usage")),
    )
    op.create_index(
        op.f("ix_provider_usage_created_at"), "provider_usage", ["created_at"], unique=False
    )
    op.create_index(
        op.f("ix_provider_usage_fingerprint"), "provider_usage", ["fingerprint"], unique=False
    )
    op.create_index(
        op.f("ix_provider_usage_incident_id"), "provider_usage", ["incident_id"], unique=False
    )
    op.create_index(
        op.f("ix_provider_usage_project_id"), "provider_usage", ["project_id"], unique=False
    )
    op.create_index(
        op.f("ix_provider_usage_provider_name"),
        "provider_usage",
        ["provider_name"],
        unique=False,
    )

    op.create_table(
        "agent_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("incident_id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("topology", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("provider_name", sa.String(length=32), nullable=True),
        sa.Column("model_id", sa.String(length=120), nullable=True),
        sa.Column("diagnosis_id", sa.String(length=36), nullable=True),
        sa.Column("queued_reason", sa.Text(), nullable=True),
        sa.Column("steps_json", sa.Text(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["incident_id"],
            ["incidents.id"],
            name=op.f("fk_agent_runs_incident_id_incidents"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_agent_runs_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_runs")),
    )
    op.create_index(op.f("ix_agent_runs_created_at"), "agent_runs", ["created_at"], unique=False)
    op.create_index(op.f("ix_agent_runs_incident_id"), "agent_runs", ["incident_id"], unique=False)
    op.create_index(op.f("ix_agent_runs_project_id"), "agent_runs", ["project_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_agent_runs_project_id"), table_name="agent_runs")
    op.drop_index(op.f("ix_agent_runs_incident_id"), table_name="agent_runs")
    op.drop_index(op.f("ix_agent_runs_created_at"), table_name="agent_runs")
    op.drop_table("agent_runs")

    op.drop_index(op.f("ix_provider_usage_provider_name"), table_name="provider_usage")
    op.drop_index(op.f("ix_provider_usage_project_id"), table_name="provider_usage")
    op.drop_index(op.f("ix_provider_usage_incident_id"), table_name="provider_usage")
    op.drop_index(op.f("ix_provider_usage_fingerprint"), table_name="provider_usage")
    op.drop_index(op.f("ix_provider_usage_created_at"), table_name="provider_usage")
    op.drop_table("provider_usage")
