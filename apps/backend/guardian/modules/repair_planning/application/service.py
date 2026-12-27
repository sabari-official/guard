"""Controlled repair planner & sandbox package preparation service (GUA-028)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Literal, cast

from sqlalchemy.orm import Session

from guardian.core.config import GuardianSettings
from guardian.core.exceptions import ConflictError, NotFoundError
from guardian.core.permissions import resolve_confined_path
from guardian.infrastructure.database.models import (
    ApprovalRecord,
    PatchArtifactRecord,
    RecoveryPointRecord,
    RepairPlanRecord,
)
from guardian.modules.incidents.application.schemas import IncidentTransitionRequest
from guardian.modules.incidents.application.service import IncidentService
from guardian.modules.incidents.domain.state_machine import IncidentStatus
from guardian.modules.projects.application.discovery import discover_project_readonly
from guardian.modules.projects.application.schemas import VersioningMode
from guardian.modules.projects.application.service import ProjectService
from guardian.modules.repair_planning.application.schemas import (
    ApprovalRecordSummary,
    CreateRepairPackageRequest,
    PatchArtifactSummary,
    RecoveryPointSummary,
    RepairDetailResponse,
    RepairPlanSummary,
    RepairStatus,
    RiskClass,
)
from guardian.modules.repair_planning.domain.risk_engine import classify_repair_risk
from guardian.modules.repair_planning.infrastructure.repository import RepairRepository
from guardian.modules.sandbox.domain.policy import SandboxPolicyEngine
from guardian.modules.sandbox.infrastructure.backends import SandboxBackend
from guardian.modules.verification.application.schemas import VerificationRunRequest
from guardian.modules.verification.application.service import VerificationService


def count_changed_diff_lines(diff_text: str) -> int:
    count = 0
    for line in diff_text.splitlines():
        if (line.startswith("+") and not line.startswith("+++")) or (
            line.startswith("-") and not line.startswith("---")
        ):
            count += 1
    return count


def compute_repair_baseline_fingerprint(project_root: Path, affected_files: list[str]) -> str:
    """Hash discovery metadata AND exact byte digests of every repair-affected file."""
    hasher = hashlib.sha256()
    discovery_fp = discover_project_readonly(project_root).fingerprint_sha256
    hasher.update(f"discovery:{discovery_fp}\n".encode())
    for rel in sorted(affected_files):
        target = resolve_confined_path(project_root, rel)
        if target.is_file():
            digest = hashlib.sha256(target.read_bytes()).hexdigest()
            hasher.update(f"file:{rel}:{digest}\n".encode())
        else:
            hasher.update(f"missing:{rel}\n".encode())
    return hasher.hexdigest()


def to_patch_summary(rec: PatchArtifactRecord) -> PatchArtifactSummary:
    return PatchArtifactSummary(
        id=rec.id,
        repair_id=rec.repair_id,
        patch_sha256=rec.patch_sha256,
        diff_text=rec.diff_text,
        affected_files=cast(list[str], json.loads(rec.affected_files_json)),
        rebase_count=rec.rebase_count,
        parent_patch_sha256=rec.parent_patch_sha256,
        created_at=rec.created_at,
    )


def to_repair_summary(rec: RepairPlanRecord) -> RepairPlanSummary:
    return RepairPlanSummary(
        id=rec.id,
        project_id=rec.project_id,
        incident_id=rec.incident_id,
        diagnosis_id=rec.diagnosis_id,
        status=cast(RepairStatus, rec.status),
        risk_class=cast(RiskClass, rec.risk_class),
        rationale=rec.rationale,
        evidence_refs=cast(list[str], json.loads(rec.evidence_refs_json)),
        affected_files=cast(list[str], json.loads(rec.affected_files_json)),
        files_changed=rec.files_changed,
        lines_changed=rec.lines_changed,
        baseline_fingerprint_sha256=rec.baseline_fingerprint_sha256,
        latest_verification_run_id=rec.latest_verification_run_id,
        rollback_plan=rec.rollback_plan,
        created_at=rec.created_at,
        updated_at=rec.updated_at,
    )


def to_approval_summary(rec: ApprovalRecord) -> ApprovalRecordSummary:
    return ApprovalRecordSummary(
        id=rec.id,
        repair_id=rec.repair_id,
        project_id=rec.project_id,
        patch_sha256=rec.patch_sha256,
        baseline_fingerprint_sha256=rec.baseline_fingerprint_sha256,
        verification_run_id=rec.verification_run_id,
        versioning_mode=cast(VersioningMode, rec.versioning_mode),
        decision=cast(Literal["approved", "rejected"], rec.decision),
        actor=rec.actor,
        reason=rec.reason,
        created_at=rec.created_at,
    )


def to_recovery_summary(rec: RecoveryPointRecord) -> RecoveryPointSummary:
    return RecoveryPointSummary(
        id=rec.id,
        repair_id=rec.repair_id,
        project_id=rec.project_id,
        pre_apply_git_commit=rec.pre_apply_git_commit,
        pre_apply_git_branch=rec.pre_apply_git_branch,
        status=cast(Literal["ready", "restored", "superseded"], rec.status),
        created_at=rec.created_at,
    )


class RepairPlanningService:
    """Create risk-checked candidate repairs and verify them inside an isolated sandbox."""

    def __init__(
        self,
        session: Session,
        *,
        settings: GuardianSettings,
        sandbox_backend: SandboxBackend | None = None,
    ) -> None:
        self._session = session
        self._settings = settings
        self._projects = ProjectService(session)
        self._incidents = IncidentService(session)
        self._repo = RepairRepository(session)
        self._policy = SandboxPolicyEngine()
        self._verifier = VerificationService(session, settings=settings, backend=sandbox_backend)

    def create_repair_package(
        self,
        project_id: str,
        payload: CreateRepairPackageRequest,
        *,
        correlation_id: str = "-",
    ) -> RepairDetailResponse:
        project = self._projects.get_project(project_id)
        controls = self._projects.get_controls(project_id)
        incident_detail = self._incidents.get_incident_detail(payload.incident_id)
        if incident_detail.incident.project_id != project_id:
            raise ConflictError("Incident does not belong to the specified project.")

        # Validate protected paths, traversal, and blast-radius limits first.
        affected_files = self._policy.validate_candidate_diff(
            payload.diff_text,
            protected_core_files=project.protected_core_files,
            max_files_changed=controls.sandbox.max_files_changed,
            max_lines_changed=controls.sandbox.max_lines_changed,
        )
        lines_changed = count_changed_diff_lines(payload.diff_text)

        effective_risk, recommend_only, risk_reason = classify_repair_risk(
            requested_risk=payload.risk_class,
            affected_files=affected_files,
            diff_text=payload.diff_text,
            max_auto_risk=controls.sandbox.max_auto_risk,
        )

        project_root = Path(project.root_path)
        base_files: dict[str, str | None] = {}
        for rel in affected_files:
            resolved = resolve_confined_path(project_root, rel)
            base_files[rel] = (
                resolved.read_text(encoding="utf-8", errors="replace")
                if resolved.is_file()
                else None
            )

        baseline_fp = compute_repair_baseline_fingerprint(project_root, affected_files)
        patch_sha256 = hashlib.sha256(payload.diff_text.encode("utf-8")).hexdigest()
        existing = self._repo.find_active_repair_by_hash(
            project_id=project_id,
            incident_id=payload.incident_id,
            patch_sha256=patch_sha256,
        )
        if existing is not None:
            return self.get_repair_detail(existing.id)
        initial_status = "recommend_only" if recommend_only else "planned"
        rollback_plan = (
            f"Pre-apply byte-for-byte snapshot + {controls.versioning.versioning_mode}; "
            f"{risk_reason}"
        )

        repair, _patch = self._repo.create_repair_with_patch(
            project_id=project_id,
            incident_id=payload.incident_id,
            diagnosis_id=payload.diagnosis_id,
            status=initial_status,
            risk_class=effective_risk,
            rationale=payload.rationale,
            evidence_refs=payload.evidence_refs,
            affected_files=affected_files,
            files_changed=len(affected_files),
            lines_changed=lines_changed,
            baseline_fingerprint_sha256=baseline_fp,
            rollback_plan=rollback_plan,
            patch_sha256=patch_sha256,
            diff_text=payload.diff_text,
            base_files=base_files,
            correlation_id=correlation_id,
        )

        if (
            not recommend_only
            and payload.run_sandbox_verification
            and not controls.modes.monitoring_only
            and controls.modes.fix_in_sandbox
            and controls.sandbox.allowed_commands
        ):
            ver_run = self._verifier.run_verification(
                project_id,
                VerificationRunRequest(
                    incident_id=payload.incident_id,
                    candidate_diff=payload.diff_text,
                ),
                correlation_id=correlation_id,
            )
            if ver_run.status == "passed" or not controls.sandbox.strict_verification_gate:
                next_status = "awaiting_approval"
            else:
                next_status = "failed"
            self._repo.update_repair_status(
                repair,
                status=next_status,
                verification_run_id=ver_run.id,
            )
        elif not recommend_only and not controls.sandbox.strict_verification_gate:
            self._repo.update_repair_status(repair, status="awaiting_approval")

        if repair.status == "awaiting_approval":
            self._advance_incident_for_review(
                incident_id=payload.incident_id,
                current_status=incident_detail.incident.status,
                correlation_id=correlation_id,
            )

        return self.get_repair_detail(repair.id)

    def refine_and_verify_repair(
        self,
        repair_id: str,
        *,
        diff_text: str,
        rationale: str,
        risk_class: RiskClass = "low",
        correlation_id: str = "-",
    ) -> RepairDetailResponse:
        """Validate a refined candidate patch, verify it in sandbox, and attach revision."""
        repair = self._repo.get_repair(repair_id)
        if repair is None:
            raise NotFoundError(f"Repair package '{repair_id}' was not found.")
        prev_patch = self._repo.get_latest_patch(repair_id)

        project = self._projects.get_project(repair.project_id)
        controls = self._projects.get_controls(repair.project_id)
        incident_detail = self._incidents.get_incident_detail(repair.incident_id)

        affected_files = self._policy.validate_candidate_diff(
            diff_text,
            protected_core_files=project.protected_core_files,
            max_files_changed=controls.sandbox.max_files_changed,
            max_lines_changed=controls.sandbox.max_lines_changed,
        )
        lines_changed = count_changed_diff_lines(diff_text)
        effective_risk, recommend_only, _risk_reason = classify_repair_risk(
            requested_risk=risk_class,
            affected_files=affected_files,
            diff_text=diff_text,
            max_auto_risk=controls.sandbox.max_auto_risk,
        )

        project_root = Path(project.root_path)
        base_files: dict[str, str | None] = {}
        for rel in affected_files:
            resolved = resolve_confined_path(project_root, rel)
            base_files[rel] = (
                resolved.read_text(encoding="utf-8", errors="replace")
                if resolved.is_file()
                else None
            )
        baseline_fp = compute_repair_baseline_fingerprint(project_root, affected_files)
        patch_sha256 = hashlib.sha256(diff_text.encode("utf-8")).hexdigest()

        ver_run_id: str | None = None
        next_status: RepairStatus = "recommend_only" if recommend_only else "failed"
        if (
            not recommend_only
            and not controls.modes.monitoring_only
            and controls.modes.fix_in_sandbox
            and controls.sandbox.allowed_commands
        ):
            ver_run = self._verifier.run_verification(
                project.id,
                VerificationRunRequest(
                    incident_id=repair.incident_id,
                    candidate_diff=diff_text,
                ),
                correlation_id=correlation_id,
            )
            ver_run_id = ver_run.id
            if ver_run.status == "passed" or not controls.sandbox.strict_verification_gate:
                next_status = "awaiting_approval"
            else:
                next_status = "failed"
        elif not recommend_only and not controls.sandbox.strict_verification_gate:
            next_status = "awaiting_approval"

        self._repo.add_refined_patch(
            repair=repair,
            patch_sha256=patch_sha256,
            diff_text=diff_text,
            base_files=base_files,
            affected_files=affected_files,
            files_changed=len(affected_files),
            lines_changed=lines_changed,
            risk_class=effective_risk,
            rationale=rationale,
            parent_patch_sha256=prev_patch.patch_sha256 if prev_patch else None,
            baseline_fingerprint_sha256=baseline_fp,
            verification_run_id=ver_run_id,
            status=next_status,
            correlation_id=correlation_id,
        )
        if next_status == "awaiting_approval":
            self._advance_incident_for_review(
                incident_id=repair.incident_id,
                current_status=incident_detail.incident.status,
                correlation_id=correlation_id,
            )
        return self.get_repair_detail(repair.id)

    def _advance_incident_for_review(
        self,
        *,
        incident_id: str,
        current_status: IncidentStatus,
        correlation_id: str,
    ) -> None:
        steps: tuple[IncidentStatus, ...] = (
            "triaged",
            "diagnosed",
            "remediation_planned",
            "verifying_candidate",
            "awaiting_approval",
        )
        start_map: dict[str, int] = {
            "detected": 0,
            "triaged": 1,
            "investigating": 1,
            "diagnosed": 2,
            "remediation_planned": 3,
            "verifying_candidate": 4,
        }
        start_idx = start_map.get(current_status)
        if start_idx is None:
            return
        for next_step in steps[start_idx:]:
            self._incidents.transition_incident(
                incident_id,
                IncidentTransitionRequest(
                    target_status=next_step,
                    reason="Candidate patch staged & verified for human approval",
                ),
                correlation_id=correlation_id,
            )

    def list_project_repairs(self, project_id: str) -> list[RepairPlanSummary]:
        self._projects.get_project(project_id)
        return [to_repair_summary(row) for row in self._repo.list_repairs_for_project(project_id)]

    def get_repair_detail(self, repair_id: str) -> RepairDetailResponse:
        repair = self._repo.get_repair(repair_id)
        if repair is None:
            raise NotFoundError(f"Repair package '{repair_id}' was not found.")

        latest_patch = self._repo.get_latest_patch(repair_id)
        ver_run = (
            self._verifier.get_run(repair.latest_verification_run_id)
            if repair.latest_verification_run_id
            else None
        )
        return RepairDetailResponse(
            repair=to_repair_summary(repair),
            latest_patch=to_patch_summary(latest_patch) if latest_patch else None,
            verification_run=ver_run,
            approvals=[to_approval_summary(a) for a in self._repo.list_approvals(repair_id)],
            recovery_points=[
                to_recovery_summary(r) for r in self._repo.list_recovery_points(repair_id)
            ],
        )
