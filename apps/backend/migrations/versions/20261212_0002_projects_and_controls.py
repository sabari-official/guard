"""Add projects, project_controls, and workspace_snapshots tables.

Revision ID: 20261212_0002
Revises: 20261212_0001
Create Date: 2026-12-12 15:40:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261212_0002"
down_revision: str | Sequence[str] | None = "20261212_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("root_path", sa.String(length=1024), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("stack_preset", sa.String(length=48), nullable=False),
        sa.Column("ignored_paths_json", sa.Text(), nullable=False),
        sa.Column("protected_core_files_json", sa.Text(), nullable=False),
        sa.Column("discovery_summary_json", sa.Text(), nullable=False),
        sa.Column("last_discovered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_projects")),
        sa.UniqueConstraint("root_path", name=op.f("uq_projects_root_path")),
    )
    op.create_index(op.f("ix_projects_status"), "projects", ["status"], unique=False)

    op.create_table(
        "project_controls",
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("monitoring_only", sa.Boolean(), nullable=False),
        sa.Column("ai_diagnosis", sa.Boolean(), nullable=False),
        sa.Column("fix_in_sandbox", sa.Boolean(), nullable=False),
        sa.Column("allow_safe_restart", sa.Boolean(), nullable=False),
        sa.Column("monitors_json", sa.Text(), nullable=False),
        sa.Column("schedule_json", sa.Text(), nullable=False),
        sa.Column("sandbox_json", sa.Text(), nullable=False),
        sa.Column("ai_policy_json", sa.Text(), nullable=False),
        sa.Column("versioning_json", sa.Text(), nullable=False),
        sa.Column("mcp_json", sa.Text(), nullable=False),
        sa.Column("retention_json", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_project_controls_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("project_id", name=op.f("pk_project_controls")),
    )

    op.create_table(
        "workspace_snapshots",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("git_branch", sa.String(length=255), nullable=True),
        sa.Column("git_commit", sa.String(length=64), nullable=True),
        sa.Column("is_dirty", sa.Boolean(), nullable=False),
        sa.Column("fingerprint_sha256", sa.String(length=64), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_workspace_snapshots_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workspace_snapshots")),
    )
    op.create_index(
        op.f("ix_workspace_snapshots_project_id"),
        "workspace_snapshots",
        ["project_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_workspace_snapshots_project_id"), table_name="workspace_snapshots")
    op.drop_table("workspace_snapshots")
    op.drop_table("project_controls")
    op.drop_index(op.f("ix_projects_status"), table_name="projects")
    op.drop_table("projects")
