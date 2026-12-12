"""Hash-bound approval & pre-apply conflict recheck service (GUA-029)."""

from __future__ import annotations

import shutil
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from guardian.core.config import GuardianSettings
from guardian.core.exceptions import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    VerificationIncompleteError,
)
from guardian.core.permissions import resolve_confined_path
from guardian.infrastructure.database.models import ApprovalRecord
from guardian.modules.incidents.application.schemas import IncidentTransitionRequest
from guardian.modules.incidents.application.service import IncidentService
from guardian.modules.patch_management.application.rebase_service import PatchRebaseService
from guardian.modules.projects.application.service import ProjectService
from guardian.modules.recovery.application.service import RecoveryService
from guardian.modules.repair_planning.application.schemas import (
    ApproveRepairRequest,
    RepairDetailResponse,
)
from guardian.modules.repair_planning.application.service import (
    RepairPlanningService,
    compute_repair_baseline_fingerprint,
)
from guardian.modules.repair_planning.infrastructure.repository import RepairRepository
from guardian.modules.sandbox.domain.policy import SandboxPolicyEngine
from guardian.modules.sandbox.infrastructure.backends import SandboxBackend
from guardian.modules.sandbox.infrastructure.worktree import IsolatedWorktreeManager
from guardian.modules.verification.application.service import VerificationService


class ApprovalService:
    """Enforce exact SHA-256 hash binding, conflict checks, snapshots, and application."""

    def __init__(
        self,
        session: Session,
        *,
        settings: GuardianSettings,
        sandbox_backend: SandboxBackend | None = None,
    ) -> None:
        self._session = session
        self._settings = settings
        self._backend = sandbox_backend
        self._projects = ProjectService(session)
        self._incidents = IncidentService(session)
        self._repo = RepairRepository(session)
        self._policy = SandboxPolicyEngine()
        self._verifier = VerificationService(session, settings=settings, backend=sandbox_backend)
        self._rebase = PatchRebaseService(
            session, settings=settings, sandbox_backend=sandbox_backend
        )
        self._recovery = RecoveryService(session, settings=settings)
        self._worktrees = IsolatedWorktreeManager(policy=self._policy)

    def approve_and_apply(
        self,
        repair_id: str,
        payload: ApproveRepairRequest,
        *,
        correlation_id: str = "-",
    ) -> RepairDetailResponse:
        """Bind human approval to exact patch hash, recheck staleness, snapshot, and apply."""
        repair = self._repo.get_repair(repair_id)
        if repair is None:
            raise NotFoundError(f"Repair package '{repair_id}' was not found.")
        latest_patch = self._repo.get_latest_patch(repair_id)
        if latest_patch is None:
            raise ConflictError("No patch artifact associated with repair.")

        if repair.status == "recommend_only" or repair.risk_class == "high":
            raise PermissionDeniedError(
                "High/unknown-risk repairs are recommend-only and cannot be auto-applied.",
            )
        if repair.status != "awaiting_approval":
            raise ConflictError(
                f"Repair '{repair_id}' is '{repair.status}', not 'awaiting_approval'.",
            )

        project = self._projects.get_project(repair.project_id)
        controls = self._projects.get_controls(repair.project_id)
        if controls.modes.monitoring_only:
            raise PermissionDeniedError(
                "Cannot apply repairs while project is in Monitoring Only mode.",
            )

        # 1. Exact SHA-256 hash binding check.
        if payload.patch_sha256 != latest_patch.patch_sha256:
            raise ConflictError(
                "Approval rejected: submitted patch_sha256 does not match the current candidate "
                f"patch hash ({latest_patch.patch_sha256}).",
            )

        # 2. Strict verification gate check before apply.
        if controls.sandbox.strict_verification_gate:
            if not repair.latest_verification_run_id:
                raise VerificationIncompleteError(
                    "Strict verification gate requires a passing sandbox run before approval.",
                )
            ver = self._verifier.get_run(repair.latest_verification_run_id)
            if ver.status != "passed":
                raise VerificationIncompleteError(
                    f"Latest sandbox verification status is '{ver.status}', not 'passed'.",
                )

        # 3. Validate protected files and check workspace staleness before apply.
        affected_files = self._policy.validate_candidate_diff(
            latest_patch.diff_text,
            protected_core_files=project.protected_core_files,
            max_files_changed=controls.sandbox.max_files_changed,
            max_lines_changed=controls.sandbox.max_lines_changed,
        )
        project_root = Path(project.root_path)
        current_fp = compute_repair_baseline_fingerprint(project_root, affected_files)
        if current_fp != repair.baseline_fingerprint_sha256:
            if controls.sandbox.auto_rebase_pending:
                outcome = self._rebase.rebase_if_stale(repair_id, correlation_id=correlation_id)
                if outcome.conflict:
                    raise ConflictError(
                        "Workspace changed after review and 3-way auto-rebase hit a conflict; "
                        "manual resolution required.",
                    )
                raise ConflictError(
                    f"Workspace changed after review; patch was rebased to new SHA-256 "
                    f"'{outcome.new_patch_sha256}'. Review and approve the new hash.",
                )
            raise ConflictError(
                "Workspace changed since candidate verification; re-verification required.",
            )

        chosen_mode = payload.versioning_mode or controls.versioning.versioning_mode
        approval_rec = ApprovalRecord(
            id=str(uuid.uuid4()),
            repair_id=repair.id,
            project_id=project.id,
            patch_sha256=latest_patch.patch_sha256,
            baseline_fingerprint_sha256=repair.baseline_fingerprint_sha256,
            verification_run_id=repair.latest_verification_run_id,
            versioning_mode=chosen_mode,
            decision="approved",
            actor="user",
            reason=payload.reason,
            created_at=datetime.now(UTC),
        )
        self._session.add(approval_rec)
        self._session.commit()
        self._session.refresh(approval_rec)

        # 5. Byte-for-byte pre-apply recovery point BEFORE editing original workspace files.
        recovery_rec = self._recovery.create_pre_apply_snapshot(
            project_root=project_root,
            project_id=project.id,
            repair_id=repair.id,
            affected_files=affected_files,
        )

        # 6. Apply patch via isolated staging verification then copy ONLY affected files atomically.
        self._apply_patch_to_affected_files(
            project_root=project_root,
            diff_text=latest_patch.diff_text,
            affected_files=affected_files,
            protected_core_files=project.protected_core_files,
            max_files_changed=controls.sandbox.max_files_changed,
            max_lines_changed=controls.sandbox.max_lines_changed,
        )

        # 7. Apply local-only Git versioning (never pushes remotely).
        version_rec = self._recovery.record_local_version(
            project_root=project_root,
            project_id=project.id,
            repair_id=repair.id,
            approval_id=approval_rec.id,
            recovery_point_id=recovery_rec.id,
            versioning_mode=chosen_mode,
            commit_prefix=controls.versioning.commit_prefix,
            affected_files=affected_files,
        )

        self._repo.update_repair_status(repair, status="applied")

        inc = self._incidents.get_incident_detail(repair.incident_id).incident
        if inc.status == "awaiting_approval":
            self._incidents.transition_incident(
                repair.incident_id,
                IncidentTransitionRequest(
                    target_status="applying",
                    reason=f"Hash-bound human approval ({chosen_mode})",
                ),
                correlation_id=correlation_id,
            )
            self._incidents.transition_incident(
                repair.incident_id,
                IncidentTransitionRequest(
                    target_status="monitoring_recovery",
                    reason=f"Applied locally under version {version_rec.id[:8]}",
                ),
                correlation_id=correlation_id,
            )

        self._repo.record_audit(
            actor="user",
            action="repair.approved_and_applied",
            resource=repair.id,
            result="applied",
            correlation_id=correlation_id,
            details={
                "patch_sha256": latest_patch.patch_sha256,
                "versioning_mode": chosen_mode,
                "recovery_point_id": recovery_rec.id,
                "git_commit_sha": version_rec.git_commit_sha or "",
                "pushed_to_remote": False,
            },
        )
        return RepairPlanningService(
            self._session, settings=self._settings, sandbox_backend=self._backend
        ).get_repair_detail(repair_id)

    def reject_repair(
        self,
        repair_id: str,
        *,
        reason: str | None = None,
        correlation_id: str = "-",
    ) -> RepairDetailResponse:
        repair = self._repo.get_repair(repair_id)
        if repair is None:
            raise NotFoundError(f"Repair package '{repair_id}' was not found.")
        latest_patch = self._repo.get_latest_patch(repair_id)
        if latest_patch is None:
            raise ConflictError("No patch artifact associated with repair.")

        if repair.status == "applied":
            raise ConflictError("Already applied repairs must be rolled back, not rejected.")

        controls = self._projects.get_controls(repair.project_id)
        rec = ApprovalRecord(
            id=str(uuid.uuid4()),
            repair_id=repair.id,
            project_id=repair.project_id,
            patch_sha256=latest_patch.patch_sha256,
            baseline_fingerprint_sha256=repair.baseline_fingerprint_sha256,
            verification_run_id=repair.latest_verification_run_id,
            versioning_mode=controls.versioning.versioning_mode,
            decision="rejected",
            actor="user",
            reason=reason,
            created_at=datetime.now(UTC),
        )
        self._session.add(rec)
        self._repo.update_repair_status(repair, status="rejected")
        self._repo.record_audit(
            actor="user",
            action="repair.rejected",
            resource=repair.id,
            result="rejected",
            correlation_id=correlation_id,
            details={"reason": reason or ""},
        )
        return RepairPlanningService(
            self._session, settings=self._settings, sandbox_backend=self._backend
        ).get_repair_detail(repair_id)

    def _apply_patch_to_affected_files(
        self,
        *,
        project_root: Path,
        diff_text: str,
        affected_files: list[str],
        protected_core_files: list[str],
        max_files_changed: int,
        max_lines_changed: int,
    ) -> None:
        """Apply patch cleanly in staging, then copy ONLY affected files to host."""
        with tempfile.TemporaryDirectory(prefix="guardian_apply_") as tmp_dir:
            staged = self._worktrees.stage_isolated_copy(
                project_root=project_root,
                staging_base=Path(tmp_dir),
                run_id="apply",
                candidate_diff=diff_text,
                protected_core_files=protected_core_files,
                max_files_changed=max_files_changed,
                max_lines_changed=max_lines_changed,
            )
            try:
                for rel in affected_files:
                    src = resolve_confined_path(staged.path, rel)
                    dst = resolve_confined_path(project_root, rel)
                    if src.is_file():
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(src, dst)
                    elif dst.exists():
                        dst.unlink()
            finally:
                staged.cleanup()
