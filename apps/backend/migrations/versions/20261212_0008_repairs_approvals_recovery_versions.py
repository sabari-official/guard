"""Add repair_plans, patch_artifacts, approvals, recovery_points, and version_records.

Revision ID: 20261212_0008
Revises: 20261212_0007
Create Date: 2026-12-12 17:20:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261212_0008"
down_revision: str | Sequence[str] | None = "20261212_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "repair_plans",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("incident_id", sa.String(length=36), nullable=False),
        sa.Column("diagnosis_id", sa.String(length=36), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("risk_class", sa.String(length=16), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("evidence_refs_json", sa.Text(), nullable=False),
        sa.Column("affected_files_json", sa.Text(), nullable=False),
        sa.Column("files_changed", sa.Integer(), nullable=False),
        sa.Column("lines_changed", sa.Integer(), nullable=False),
        sa.Column("baseline_fingerprint_sha256", sa.String(length=64), nullable=False),
        sa.Column("latest_verification_run_id", sa.String(length=36), nullable=True),
        sa.Column("rollback_plan", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["diagnosis_id"],
            ["diagnoses.id"],
            name=op.f("fk_repair_plans_diagnosis_id_diagnoses"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["incident_id"],
            ["incidents.id"],
            name=op.f("fk_repair_plans_incident_id_incidents"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_repair_plans_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_repair_plans")),
    )
    op.create_index(
        op.f("ix_repair_plans_created_at"), "repair_plans", ["created_at"], unique=False
    )
    op.create_index(
        op.f("ix_repair_plans_incident_id"), "repair_plans", ["incident_id"], unique=False
    )
    op.create_index(
        op.f("ix_repair_plans_project_id"), "repair_plans", ["project_id"], unique=False
    )
    op.create_index(op.f("ix_repair_plans_status"), "repair_plans", ["status"], unique=False)

    op.create_table(
        "patch_artifacts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("repair_id", sa.String(length=36), nullable=False),
        sa.Column("patch_sha256", sa.String(length=64), nullable=False),
        sa.Column("diff_text", sa.Text(), nullable=False),
        sa.Column("base_files_json", sa.Text(), nullable=False),
        sa.Column("affected_files_json", sa.Text(), nullable=False),
        sa.Column("rebase_count", sa.Integer(), nullable=False),
        sa.Column("parent_patch_sha256", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["repair_id"],
            ["repair_plans.id"],
            name=op.f("fk_patch_artifacts_repair_id_repair_plans"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_patch_artifacts")),
    )
    op.create_index(
        op.f("ix_patch_artifacts_created_at"), "patch_artifacts", ["created_at"], unique=False
    )
    op.create_index(
        op.f("ix_patch_artifacts_patch_sha256"), "patch_artifacts", ["patch_sha256"], unique=False
    )
    op.create_index(
        op.f("ix_patch_artifacts_repair_id"), "patch_artifacts", ["repair_id"], unique=False
    )

    op.create_table(
        "approvals",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("repair_id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("patch_sha256", sa.String(length=64), nullable=False),
        sa.Column("baseline_fingerprint_sha256", sa.String(length=64), nullable=False),
        sa.Column("verification_run_id", sa.String(length=36), nullable=True),
        sa.Column("versioning_mode", sa.String(length=32), nullable=False),
        sa.Column("decision", sa.String(length=24), nullable=False),
        sa.Column("actor", sa.String(length=64), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_approvals_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["repair_id"],
            ["repair_plans.id"],
            name=op.f("fk_approvals_repair_id_repair_plans"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_approvals")),
    )
    op.create_index(op.f("ix_approvals_created_at"), "approvals", ["created_at"], unique=False)
    op.create_index(op.f("ix_approvals_project_id"), "approvals", ["project_id"], unique=False)
    op.create_index(op.f("ix_approvals_repair_id"), "approvals", ["repair_id"], unique=False)

    op.create_table(
        "recovery_points",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("repair_id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("snapshot_dir", sa.String(length=512), nullable=False),
        sa.Column("pre_apply_git_commit", sa.String(length=64), nullable=True),
        sa.Column("pre_apply_git_branch", sa.String(length=120), nullable=True),
        sa.Column("affected_files_json", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_recovery_points_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["repair_id"],
            ["repair_plans.id"],
            name=op.f("fk_recovery_points_repair_id_repair_plans"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recovery_points")),
    )
    op.create_index(
        op.f("ix_recovery_points_created_at"), "recovery_points", ["created_at"], unique=False
    )
    op.create_index(
        op.f("ix_recovery_points_project_id"), "recovery_points", ["project_id"], unique=False
    )
    op.create_index(
        op.f("ix_recovery_points_repair_id"), "recovery_points", ["repair_id"], unique=False
    )

    op.create_table(
        "version_records",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("repair_id", sa.String(length=36), nullable=False),
        sa.Column("approval_id", sa.String(length=36), nullable=False),
        sa.Column("recovery_point_id", sa.String(length=36), nullable=False),
        sa.Column("versioning_mode", sa.String(length=32), nullable=False),
        sa.Column("git_commit_sha", sa.String(length=64), nullable=True),
        sa.Column("git_branch", sa.String(length=120), nullable=True),
        sa.Column("git_tag", sa.String(length=120), nullable=True),
        sa.Column("pushed_to_remote", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_version_records_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["repair_id"],
            ["repair_plans.id"],
            name=op.f("fk_version_records_repair_id_repair_plans"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_version_records")),
    )
    op.create_index(
        op.f("ix_version_records_created_at"), "version_records", ["created_at"], unique=False
    )
    op.create_index(
        op.f("ix_version_records_project_id"), "version_records", ["project_id"], unique=False
    )
    op.create_index(
        op.f("ix_version_records_repair_id"), "version_records", ["repair_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_version_records_repair_id"), table_name="version_records")
    op.drop_index(op.f("ix_version_records_project_id"), table_name="version_records")
    op.drop_index(op.f("ix_version_records_created_at"), table_name="version_records")
    op.drop_table("version_records")

    op.drop_index(op.f("ix_recovery_points_repair_id"), table_name="recovery_points")
    op.drop_index(op.f("ix_recovery_points_project_id"), table_name="recovery_points")
    op.drop_index(op.f("ix_recovery_points_created_at"), table_name="recovery_points")
    op.drop_table("recovery_points")

    op.drop_index(op.f("ix_approvals_repair_id"), table_name="approvals")
    op.drop_index(op.f("ix_approvals_project_id"), table_name="approvals")
    op.drop_index(op.f("ix_approvals_created_at"), table_name="approvals")
    op.drop_table("approvals")

    op.drop_index(op.f("ix_patch_artifacts_repair_id"), table_name="patch_artifacts")
    op.drop_index(op.f("ix_patch_artifacts_patch_sha256"), table_name="patch_artifacts")
    op.drop_index(op.f("ix_patch_artifacts_created_at"), table_name="patch_artifacts")
    op.drop_table("patch_artifacts")

    op.drop_index(op.f("ix_repair_plans_status"), table_name="repair_plans")
    op.drop_index(op.f("ix_repair_plans_project_id"), table_name="repair_plans")
    op.drop_index(op.f("ix_repair_plans_incident_id"), table_name="repair_plans")
    op.drop_index(op.f("ix_repair_plans_created_at"), table_name="repair_plans")
    op.drop_table("repair_plans")
