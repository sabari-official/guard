"""SQLite ORM models for settings, audit events, projects, controls, and monitoring."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from guardian.infrastructure.database.base import Base


class AppSetting(Base):
    """Persisted non-secret desktop and engine settings."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value_json: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )


class AuditEvent(Base):
    """Append-only audit trail for state-changing and security-sensitive operations."""

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
        default=lambda: datetime.now(UTC),
    )
    actor: Mapped[str] = mapped_column(String(100), nullable=False)
    action: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    resource: Mapped[str] = mapped_column(String(200), nullable=False)
    result: Mapped[str] = mapped_column(String(32), nullable=False)
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    details_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")


class ProjectRecord(Base):
    """Registered developer project folder and read-only discovery summary."""

    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    root_path: Mapped[str] = mapped_column(String(1024), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True, default="active")
    stack_preset: Mapped[str] = mapped_column(String(48), nullable=False, default="auto")
    ignored_paths_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    protected_core_files_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    discovery_summary_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    last_discovered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    controls: Mapped[ProjectControlsRecord | None] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
        uselist=False,
    )
    snapshots: Mapped[list[WorkspaceSnapshotRecord]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
    )
    monitored_resources: Mapped[list[MonitoredResourceRecord]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
    )
    observations: Mapped[list[ObservationRecord]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
    )
    incidents: Mapped[list[IncidentRecord]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
    )
    evidence_items: Mapped[list[EvidenceItemRecord]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
    )


class ProjectControlsRecord(Base):
    """Per-project mode checkboxes and selectable monitoring/sandbox/versioning controls."""

    __tablename__ = "project_controls"

    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        primary_key=True,
    )
    monitoring_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    ai_diagnosis: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    fix_in_sandbox: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    allow_safe_restart: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    monitors_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    schedule_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    sandbox_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    ai_policy_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    versioning_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    mcp_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    retention_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    project: Mapped[ProjectRecord] = relationship(back_populates="controls")


class WorkspaceSnapshotRecord(Base):
    """Read-only workspace snapshot capturing Git ref and manifest fingerprint."""

    __tablename__ = "workspace_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    git_branch: Mapped[str | None] = mapped_column(String(255), nullable=True)
    git_commit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_dirty: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    fingerprint_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    project: Mapped[ProjectRecord] = relationship(back_populates="snapshots")


class MonitoredResourceRecord(Base):
    """Latest status of each enabled monitor/resource for a registered project."""

    __tablename__ = "monitored_resources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    resource_type: Mapped[str] = mapped_column(String(48), nullable=False)
    target: Mapped[str] = mapped_column(String(512), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="healthy")
    last_checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    details_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")

    project: Mapped[ProjectRecord] = relationship(back_populates="monitored_resources")


class ObservationRecord(Base):
    """Raw redacted monitoring observation captured deterministically without AI."""

    __tablename__ = "observations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    collector: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    signal_key: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    metrics_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
        default=lambda: datetime.now(UTC),
    )

    project: Mapped[ProjectRecord] = relationship(back_populates="observations")


class IncidentRecord(Base):
    """Correlated reliability incident with orchestrator-enforced lifecycle state."""

    __tablename__ = "incidents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True, default="detected")
    severity: Mapped[str] = mapped_column(String(24), nullable=False, index=True, default="medium")
    occurrence_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
        default=lambda: datetime.now(UTC),
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    project: Mapped[ProjectRecord] = relationship(back_populates="incidents")
    evidence_links: Mapped[list[IncidentEvidenceRecord]] = relationship(
        back_populates="incident",
        cascade="all, delete-orphan",
    )
    diagnoses: Mapped[list[DiagnosisRecord]] = relationship(
        back_populates="incident",
        cascade="all, delete-orphan",
    )


class EvidenceItemRecord(Base):
    """Immutable redacted raw observation evidence with provenance and integrity hash."""

    __tablename__ = "evidence_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_type: Mapped[str] = mapped_column(String(48), nullable=False)
    origin: Mapped[str] = mapped_column(String(120), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
        default=lambda: datetime.now(UTC),
    )
    redacted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    integrity_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    content_text: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")

    project: Mapped[ProjectRecord] = relationship(back_populates="evidence_items")
    incident_links: Mapped[list[IncidentEvidenceRecord]] = relationship(
        back_populates="evidence_item",
        cascade="all, delete-orphan",
    )


class IncidentEvidenceRecord(Base):
    """Association linking incidents to immutable evidence records."""

    __tablename__ = "incident_evidence"

    incident_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("incidents.id", ondelete="CASCADE"),
        primary_key=True,
    )
    evidence_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("evidence_items.id", ondelete="CASCADE"),
        primary_key=True,
    )
    linked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    incident: Mapped[IncidentRecord] = relationship(back_populates="evidence_links")
    evidence_item: Mapped[EvidenceItemRecord] = relationship(back_populates="incident_links")


class DiagnosisRecord(Base):
    """Derived deterministic or AI-assisted diagnosis linked to observed evidence."""

    __tablename__ = "diagnoses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    incident_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("incidents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source: Mapped[str] = mapped_column(String(24), nullable=False, default="deterministic")
    signature_id: Mapped[str] = mapped_column(String(80), nullable=False)
    what_broke: Mapped[str] = mapped_column(Text, nullable=False)
    why: Mapped[str] = mapped_column(Text, nullable=False)
    next_step: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    is_uncertain: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    missing_evidence_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    supporting_evidence_refs_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    contradicting_evidence_refs_json: Mapped[str] = mapped_column(
        Text, nullable=False, default="[]"
    )
    hypotheses_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    reproduction_plan_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
        default=lambda: datetime.now(UTC),
    )

    incident: Mapped[IncidentRecord] = relationship(back_populates="diagnoses")


class ProviderUsageRecord(Base):
    """Per-project free AI quota accounting, cooldown tracking, and zero-billing proof."""

    __tablename__ = "provider_usage"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    incident_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("incidents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True, default="")
    provider_name: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    model_id: Mapped[str] = mapped_column(String(120), nullable=False)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    billing_verified_zero: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_code: Mapped[str | None] = mapped_column(String(48), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
        default=lambda: datetime.now(UTC),
    )


class AgentRunRecord(Base):
    """Typed orchestrator execution record across single-agent or 4-role pipelines."""

    __tablename__ = "agent_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    incident_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("incidents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    topology: Mapped[str] = mapped_column(
        String(32), nullable=False, default="four_role_sequential"
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="completed")
    provider_name: Mapped[str | None] = mapped_column(String(32), nullable=True)
    model_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    diagnosis_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    queued_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    steps_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
        default=lambda: datetime.now(UTC),
    )


class VerificationRunRecord(Base):
    """Isolated sandbox verification run outcome, skipped-test inventory, and env."""

    __tablename__ = "verification_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    incident_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("incidents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    command: Mapped[str] = mapped_column(String(255), nullable=False)
    verification_depth: Mapped[str] = mapped_column(
        String(32), nullable=False, default="affected-module"
    )
    sandbox_cache_id: Mapped[str] = mapped_column(String(80), nullable=False)
    network_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="none")
    status: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    passed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skipped_tests_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    patch_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    stdout_excerpt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    stderr_excerpt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    environment_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
        default=lambda: datetime.now(UTC),
    )


class RepairPlanRecord(Base):
    """Candidate repair plan, risk classification, blast radius, and baseline fingerprint."""

    __tablename__ = "repair_plans"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    incident_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("incidents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    diagnosis_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("diagnoses.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True, default="planned")
    risk_class: Mapped[str] = mapped_column(String(16), nullable=False, default="unknown")
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_refs_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    affected_files_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    files_changed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    lines_changed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    baseline_fingerprint_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    latest_verification_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    rollback_plan: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
        default=lambda: datetime.now(UTC),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )


class PatchArtifactRecord(Base):
    """Exact redacted diff artifact, SHA-256 hash, rebase count, and pre-patch file base."""

    __tablename__ = "patch_artifacts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    repair_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("repair_plans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    patch_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    diff_text: Mapped[str] = mapped_column(Text, nullable=False)
    base_files_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    affected_files_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    rebase_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    parent_patch_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
        default=lambda: datetime.now(UTC),
    )


class ApprovalRecord(Base):
    """Hash-bound human approval or rejection decision."""

    __tablename__ = "approvals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    repair_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("repair_plans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    patch_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    baseline_fingerprint_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    verification_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    versioning_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    decision: Mapped[str] = mapped_column(String(24), nullable=False)
    actor: Mapped[str] = mapped_column(String(64), nullable=False, default="user")
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
        default=lambda: datetime.now(UTC),
    )


class RecoveryPointRecord(Base):
    """Byte-for-byte pre-apply backup snapshot enabling 1-click safe rollback."""

    __tablename__ = "recovery_points"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    repair_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("repair_plans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    snapshot_dir: Mapped[str] = mapped_column(String(512), nullable=False)
    pre_apply_git_commit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pre_apply_git_branch: Mapped[str | None] = mapped_column(String(120), nullable=True)
    affected_files_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="ready")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
        default=lambda: datetime.now(UTC),
    )


class VersionRecord(Base):
    """Local Git versioning record created on human approval (never pushed autonomously)."""

    __tablename__ = "version_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    repair_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("repair_plans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    approval_id: Mapped[str] = mapped_column(String(36), nullable=False)
    recovery_point_id: Mapped[str] = mapped_column(String(36), nullable=False)
    versioning_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    git_commit_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    git_branch: Mapped[str | None] = mapped_column(String(120), nullable=True)
    git_tag: Mapped[str | None] = mapped_column(String(120), nullable=True)
    pushed_to_remote: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
        default=lambda: datetime.now(UTC),
    )
