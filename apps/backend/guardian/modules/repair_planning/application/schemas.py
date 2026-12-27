"""Pydantic schemas for Controlled Repair, Approvals, Recovery, and Local Git Versioning."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from guardian.modules.projects.application.schemas import VersioningMode
from guardian.modules.verification.application.schemas import VerificationRunSummary

RiskClass = Literal["low", "medium", "high", "unknown"]
RepairStatus = Literal[
    "planned",
    "verifying_candidate",
    "awaiting_approval",
    "recommend_only",
    "rebased",
    "rebase_conflict",
    "approved",
    "applied",
    "rejected",
    "rolled_back",
    "failed",
]


class PatchArtifactSummary(BaseModel):
    """Unified diff artifact with immutable SHA-256 hash & rebase lineage."""

    id: str
    repair_id: str
    patch_sha256: str
    diff_text: str
    affected_files: list[str]
    rebase_count: int
    parent_patch_sha256: str | None
    created_at: datetime


class RepairPlanSummary(BaseModel):
    """Complete candidate repair package metadata."""

    id: str
    project_id: str
    incident_id: str
    diagnosis_id: str | None
    status: RepairStatus
    risk_class: RiskClass
    rationale: str
    evidence_refs: list[str]
    affected_files: list[str]
    files_changed: int
    lines_changed: int
    baseline_fingerprint_sha256: str
    latest_verification_run_id: str | None
    rollback_plan: str
    created_at: datetime
    updated_at: datetime


class ApprovalRecordSummary(BaseModel):
    """Hash-bound human approval or rejection record."""

    id: str
    repair_id: str
    project_id: str
    patch_sha256: str
    baseline_fingerprint_sha256: str
    verification_run_id: str | None
    versioning_mode: VersioningMode
    decision: Literal["approved", "rejected"]
    actor: str
    reason: str | None
    created_at: datetime


class RecoveryPointSummary(BaseModel):
    """Pre-apply byte-for-byte snapshot record."""

    id: str
    repair_id: str
    project_id: str
    pre_apply_git_commit: str | None
    pre_apply_git_branch: str | None
    status: Literal["ready", "restored", "superseded"]
    created_at: datetime


class VersionRecordSummary(BaseModel):
    """Local-only Git version history applied by Guardian."""

    id: str
    project_id: str
    repair_id: str
    approval_id: str
    recovery_point_id: str
    versioning_mode: VersioningMode
    git_commit_sha: str | None
    git_branch: str | None
    git_tag: str | None
    pushed_to_remote: bool
    created_at: datetime


class CreateRepairPackageRequest(BaseModel):
    """Request payload for creating & sandbox-verifying a candidate repair package."""

    model_config = ConfigDict(extra="forbid")

    incident_id: str
    diagnosis_id: str | None = None
    rationale: str = Field(min_length=4, max_length=2000)
    risk_class: RiskClass = "unknown"
    diff_text: str = Field(min_length=4, max_length=200000)
    evidence_refs: list[str] = Field(default_factory=list)
    run_sandbox_verification: bool = True


class ApproveRepairRequest(BaseModel):
    """Explicit SHA-256 hash-bound approval request."""

    model_config = ConfigDict(extra="forbid")

    patch_sha256: str = Field(min_length=64, max_length=64)
    versioning_mode: VersioningMode | None = None
    reason: str | None = Field(default=None, max_length=500)


class RejectRepairRequest(BaseModel):
    """Candidate rejection request."""

    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=500)


class RollbackRepairRequest(BaseModel):
    """1-click safe rollback request."""

    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=500)


class RepairDetailResponse(BaseModel):
    """Full repair inspection payload including diff hash, verification, and recovery."""

    repair: RepairPlanSummary
    latest_patch: PatchArtifactSummary | None
    verification_run: VerificationRunSummary | None
    approvals: list[ApprovalRecordSummary]
    recovery_points: list[RecoveryPointSummary]


class RebaseResultSummary(BaseModel):
    """Result returned by silent 3-way sandbox auto-rebase."""

    rebased: bool
    conflict: bool
    new_patch_sha256: str | None
    verification_status: str | None
    message: str


GitFileChangeStatus = Literal[
    "modified",
    "added",
    "deleted",
    "renamed",
    "copied",
    "untracked",
    "conflicted",
    "typechange",
]


class GitChangedFileItem(BaseModel):
    """Changed file status and line counts in working tree or a commit."""

    path: str
    status: GitFileChangeStatus
    previous_path: str | None = None
    staged: bool = False
    unstaged: bool = False
    additions: int = 0
    deletions: int = 0


class GitBranchItem(BaseModel):
    """Local Git branch metadata."""

    name: str
    commit_sha: str
    is_current: bool


class GitCommitItem(BaseModel):
    """Commit history entry with per-file change breakdown."""

    sha: str
    short_sha: str
    author_name: str
    authored_at: str
    subject: str
    refs: list[str]
    is_guardian_commit: bool
    files_changed: int
    insertions: int
    deletions: int
    files: list[GitChangedFileItem]


class ProjectGitOverviewResponse(BaseModel):
    """Read-only workspace file changes, commit log, branches, and Guardian local versions."""

    project_id: str
    is_git_repo: bool
    branch: str | None
    head_commit: str | None
    is_dirty: bool
    changed_files: list[GitChangedFileItem]
    commits: list[GitCommitItem]
    branches: list[GitBranchItem]
    tags: list[str]
    guardian_versions: list[VersionRecordSummary]


class GitDiffResponse(BaseModel):
    """Secret-redacted unified diff for a file, working tree, or commit."""

    target: str
    file_path: str | None
    diff_text: str
    truncated: bool
