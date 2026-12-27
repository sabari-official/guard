"""SQLAlchemy repository for repair plans, patch artifacts, approvals, recovery, and versions."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from guardian.core.redaction import redact_text
from guardian.infrastructure.database.models import (
    ApprovalRecord,
    AuditEvent,
    PatchArtifactRecord,
    RecoveryPointRecord,
    RepairPlanRecord,
    VersionRecord,
)


class RepairRepository:
    """Transactional repository for Phase 8 repair, approval, recovery, and versioning."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_repair(self, repair_id: str) -> RepairPlanRecord | None:
        return self._session.get(RepairPlanRecord, repair_id)

    def list_repairs_for_project(
        self, project_id: str, *, limit: int = 50
    ) -> list[RepairPlanRecord]:
        stmt = (
            select(RepairPlanRecord)
            .where(RepairPlanRecord.project_id == project_id)
            .order_by(RepairPlanRecord.created_at.desc())
            .limit(limit)
        )
        return list(self._session.scalars(stmt).all())

    def find_active_repair_by_hash(
        self,
        *,
        project_id: str,
        incident_id: str,
        patch_sha256: str,
    ) -> RepairPlanRecord | None:
        """Return an existing open repair for the same incident and exact patch SHA-256."""
        terminal = {"rejected", "rolled_back", "failed", "applied"}
        stmt = (
            select(RepairPlanRecord)
            .where(
                RepairPlanRecord.project_id == project_id,
                RepairPlanRecord.incident_id == incident_id,
            )
            .order_by(RepairPlanRecord.created_at.desc())
            .limit(20)
        )
        for repair in self._session.scalars(stmt).all():
            if repair.status in terminal:
                continue
            latest_patch = self.get_latest_patch(repair.id)
            if latest_patch is not None and latest_patch.patch_sha256 == patch_sha256:
                return repair
        return None

    def get_latest_patch(self, repair_id: str) -> PatchArtifactRecord | None:
        stmt = (
            select(PatchArtifactRecord)
            .where(PatchArtifactRecord.repair_id == repair_id)
            .order_by(PatchArtifactRecord.created_at.desc())
            .limit(1)
        )
        return self._session.scalar(stmt)

    def list_approvals(self, repair_id: str) -> list[ApprovalRecord]:
        stmt = (
            select(ApprovalRecord)
            .where(ApprovalRecord.repair_id == repair_id)
            .order_by(ApprovalRecord.created_at.desc())
        )
        return list(self._session.scalars(stmt).all())

    def list_recovery_points(self, repair_id: str) -> list[RecoveryPointRecord]:
        stmt = (
            select(RecoveryPointRecord)
            .where(RecoveryPointRecord.repair_id == repair_id)
            .order_by(RecoveryPointRecord.created_at.desc())
        )
        return list(self._session.scalars(stmt).all())

    def list_versions_for_project(self, project_id: str, *, limit: int = 50) -> list[VersionRecord]:
        stmt = (
            select(VersionRecord)
            .where(VersionRecord.project_id == project_id)
            .order_by(VersionRecord.created_at.desc())
            .limit(limit)
        )
        return list(self._session.scalars(stmt).all())

    def create_repair_with_patch(
        self,
        *,
        project_id: str,
        incident_id: str,
        diagnosis_id: str | None,
        status: str,
        risk_class: str,
        rationale: str,
        evidence_refs: list[str],
        affected_files: list[str],
        files_changed: int,
        lines_changed: int,
        baseline_fingerprint_sha256: str,
        rollback_plan: str,
        patch_sha256: str,
        diff_text: str,
        base_files: dict[str, str | None],
        correlation_id: str,
    ) -> tuple[RepairPlanRecord, PatchArtifactRecord]:
        now = datetime.now(UTC)
        repair = RepairPlanRecord(
            id=str(uuid.uuid4()),
            project_id=project_id,
            incident_id=incident_id,
            diagnosis_id=diagnosis_id,
            status=status,
            risk_class=risk_class,
            rationale=redact_text(rationale),
            evidence_refs_json=json.dumps(evidence_refs),
            affected_files_json=json.dumps(affected_files),
            files_changed=files_changed,
            lines_changed=lines_changed,
            baseline_fingerprint_sha256=baseline_fingerprint_sha256,
            latest_verification_run_id=None,
            rollback_plan=redact_text(rollback_plan),
            created_at=now,
            updated_at=now,
        )
        patch = PatchArtifactRecord(
            id=str(uuid.uuid4()),
            repair_id=repair.id,
            patch_sha256=patch_sha256,
            diff_text=redact_text(diff_text),
            base_files_json=json.dumps(base_files),
            affected_files_json=json.dumps(affected_files),
            rebase_count=0,
            parent_patch_sha256=None,
            created_at=now,
        )
        self._session.add(repair)
        self._session.flush()
        self._session.add(patch)
        self._session.add(
            AuditEvent(
                timestamp=now,
                actor="repair_planner",
                action="repair.package.created",
                resource=repair.id,
                result=status,
                correlation_id=correlation_id,
                details_json=json.dumps(
                    {
                        "project_id": project_id,
                        "incident_id": incident_id,
                        "risk_class": risk_class,
                        "patch_sha256": patch_sha256,
                    }
                ),
            )
        )
        self._session.commit()
        self._session.refresh(repair)
        self._session.refresh(patch)
        return repair, patch

    def add_rebased_patch(
        self,
        *,
        repair: RepairPlanRecord,
        new_patch_sha256: str,
        new_diff_text: str,
        base_files: dict[str, str | None],
        affected_files: list[str],
        rebase_count: int,
        parent_patch_sha256: str,
        new_baseline_fingerprint: str,
        verification_run_id: str | None,
        status: str,
        correlation_id: str,
    ) -> PatchArtifactRecord:
        now = datetime.now(UTC)
        patch = PatchArtifactRecord(
            id=str(uuid.uuid4()),
            repair_id=repair.id,
            patch_sha256=new_patch_sha256,
            diff_text=redact_text(new_diff_text),
            base_files_json=json.dumps(base_files),
            affected_files_json=json.dumps(affected_files),
            rebase_count=rebase_count,
            parent_patch_sha256=parent_patch_sha256,
            created_at=now,
        )
        repair.baseline_fingerprint_sha256 = new_baseline_fingerprint
        repair.latest_verification_run_id = verification_run_id
        repair.status = status
        repair.updated_at = now
        self._session.add(patch)
        self._session.add(
            AuditEvent(
                timestamp=now,
                actor="patch_management",
                action="repair.rebased",
                resource=repair.id,
                result=status,
                correlation_id=correlation_id,
                details_json=json.dumps(
                    {
                        "rebase_count": rebase_count,
                        "parent_patch_sha256": parent_patch_sha256,
                        "new_patch_sha256": new_patch_sha256,
                    }
                ),
            )
        )
        self._session.commit()
        self._session.refresh(patch)
        self._session.refresh(repair)
        return patch

    def update_repair_status(
        self,
        repair: RepairPlanRecord,
        *,
        status: str,
        verification_run_id: str | None = None,
    ) -> RepairPlanRecord:
        repair.status = status
        if verification_run_id is not None:
            repair.latest_verification_run_id = verification_run_id
        repair.updated_at = datetime.now(UTC)
        self._session.commit()
        self._session.refresh(repair)
        return repair

    def add_refined_patch(
        self,
        *,
        repair: RepairPlanRecord,
        patch_sha256: str,
        diff_text: str,
        base_files: dict[str, str | None],
        affected_files: list[str],
        files_changed: int,
        lines_changed: int,
        risk_class: str,
        rationale: str,
        parent_patch_sha256: str | None,
        baseline_fingerprint_sha256: str,
        verification_run_id: str | None,
        status: str,
        correlation_id: str,
    ) -> PatchArtifactRecord:
        """Persist a sandbox-refined candidate patch revision linked to an existing repair plan."""
        now = datetime.now(UTC)
        patch = PatchArtifactRecord(
            id=str(uuid.uuid4()),
            repair_id=repair.id,
            patch_sha256=patch_sha256,
            diff_text=redact_text(diff_text),
            base_files_json=json.dumps(base_files),
            affected_files_json=json.dumps(affected_files),
            rebase_count=0,
            parent_patch_sha256=parent_patch_sha256,
            created_at=now,
        )
        repair.risk_class = risk_class
        repair.rationale = redact_text(rationale)
        repair.affected_files_json = json.dumps(affected_files)
        repair.files_changed = files_changed
        repair.lines_changed = lines_changed
        repair.baseline_fingerprint_sha256 = baseline_fingerprint_sha256
        repair.latest_verification_run_id = verification_run_id
        repair.status = status
        repair.updated_at = now
        self._session.add(patch)
        self._session.add(
            AuditEvent(
                timestamp=now,
                actor="repair_planner",
                action="repair.patch.refined",
                resource=repair.id,
                result=status,
                correlation_id=correlation_id,
                details_json=json.dumps(
                    {
                        "parent_patch_sha256": parent_patch_sha256,
                        "new_patch_sha256": patch_sha256,
                        "verification_run_id": verification_run_id,
                    }
                ),
            )
        )
        self._session.commit()
        self._session.refresh(patch)
        self._session.refresh(repair)
        return patch

    def record_audit(
        self,
        *,
        actor: str,
        action: str,
        resource: str,
        result: str,
        correlation_id: str,
        details: dict[str, object],
    ) -> None:
        self._session.add(
            AuditEvent(
                timestamp=datetime.now(UTC),
                actor=actor,
                action=action,
                resource=resource,
                result=result,
                correlation_id=correlation_id,
                details_json=json.dumps(details),
            )
        )
        self._session.commit()
