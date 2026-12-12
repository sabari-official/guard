"""Add diagnoses table for evidence-grounded deterministic and AI diagnoses.

Revision ID: 20261212_0005
Revises: 20261212_0004
Create Date: 2026-12-12 16:45:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261212_0005"
down_revision: str | Sequence[str] | None = "20261212_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "diagnoses",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("incident_id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("source", sa.String(length=24), nullable=False),
        sa.Column("signature_id", sa.String(length=80), nullable=False),
        sa.Column("what_broke", sa.Text(), nullable=False),
        sa.Column("why", sa.Text(), nullable=False),
        sa.Column("next_step", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("is_uncertain", sa.Boolean(), nullable=False),
        sa.Column("missing_evidence_json", sa.Text(), nullable=False),
        sa.Column("supporting_evidence_refs_json", sa.Text(), nullable=False),
        sa.Column("contradicting_evidence_refs_json", sa.Text(), nullable=False),
        sa.Column("hypotheses_json", sa.Text(), nullable=False),
        sa.Column("reproduction_plan_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["incident_id"],
            ["incidents.id"],
            name=op.f("fk_diagnoses_incident_id_incidents"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_diagnoses_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_diagnoses")),
    )
    op.create_index(op.f("ix_diagnoses_created_at"), "diagnoses", ["created_at"], unique=False)
    op.create_index(op.f("ix_diagnoses_incident_id"), "diagnoses", ["incident_id"], unique=False)
    op.create_index(op.f("ix_diagnoses_project_id"), "diagnoses", ["project_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_diagnoses_project_id"), table_name="diagnoses")
    op.drop_index(op.f("ix_diagnoses_incident_id"), table_name="diagnoses")
    op.drop_index(op.f("ix_diagnoses_created_at"), table_name="diagnoses")
    op.drop_table("diagnoses")
