"""Pre-apply byte-for-byte recovery snapshots, local Git versioning, and 1-click rollback."""

from __future__ import annotations

import hashlib
import json
import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from guardian.core.config import GuardianSettings
from guardian.core.exceptions import ConflictError, NotFoundError
from guardian.core.permissions import resolve_confined_path
from guardian.infrastructure.database.models import RecoveryPointRecord, VersionRecord
from guardian.integrations.git.client import GitCliAdapter
from guardian.modules.incidents.application.schemas import IncidentTransitionRequest
from guardian.modules.incidents.application.service import IncidentService
from guardian.modules.projects.application.schemas import VersioningMode
from guardian.modules.projects.application.service import ProjectService
from guardian.modules.repair_planning.application.schemas import (
    GitBranchItem,
    GitChangedFileItem,
    GitCommitItem,
    GitDiffResponse,
    ProjectGitOverviewResponse,
    RecoveryPointSummary,
    RepairDetailResponse,
    VersionRecordSummary,
)
from guardian.modules.repair_planning.application.service import (
    RepairPlanningService,
    to_recovery_summary,
)
from guardian.modules.repair_planning.infrastructure.repository import RepairRepository


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class RecoveryService:
    """Create byte-for-byte pre-apply snapshots, manage local Git versions, and roll back."""

    def __init__(self, session: Session, *, settings: GuardianSettings) -> None:
        self._session = session
        self._settings = settings
        self._projects = ProjectService(session)
        self._incidents = IncidentService(session)
        self._repo = RepairRepository(session)
        self._git = GitCliAdapter(timeout_seconds=10.0)

    def create_pre_apply_snapshot(
        self,
        *,
        project_root: Path,
        project_id: str,
        repair_id: str,
        affected_files: list[str],
    ) -> RecoveryPointRecord:
        """Persist byte-for-byte backup copies of affected files before touching workspace."""
        snap_id = str(uuid.uuid4())
        snap_dir = self._settings.resolved_data_dir() / "recovery_points" / snap_id
        files_dir = snap_dir / "files"
        files_dir.mkdir(parents=True, exist_ok=True)

        manifest: dict[str, dict[str, object]] = {}
        for rel in affected_files:
            src = resolve_confined_path(project_root, rel)
            if src.is_file():
                raw = src.read_bytes()
                dst = resolve_confined_path(files_dir, rel)
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(raw)
                manifest[rel] = {
                    "existed_before": True,
                    "pre_apply_sha256": _sha256_bytes(raw),
                }
            else:
                manifest[rel] = {
                    "existed_before": False,
                    "pre_apply_sha256": None,
                }

        git_snap = self._git.inspect_status(project_root)
        rec = RecoveryPointRecord(
            id=snap_id,
            repair_id=repair_id,
            project_id=project_id,
            snapshot_dir=str(snap_dir),
            pre_apply_git_commit=git_snap.commit,
            pre_apply_git_branch=git_snap.branch,
            affected_files_json=json.dumps(manifest),
            status="ready",
            created_at=datetime.now(UTC),
        )
        self._session.add(rec)
        self._session.commit()
        self._session.refresh(rec)
        return rec

    def record_local_version(
        self,
        *,
        project_root: Path,
        project_id: str,
        repair_id: str,
        approval_id: str,
        recovery_point_id: str,
        versioning_mode: VersioningMode,
        commit_prefix: str,
        affected_files: list[str],
    ) -> VersionRecordSummary:
        """Apply selected local-only Git versioning mode (never pushes remotely)."""
        commit_sha: str | None = None
        git_branch: str | None = None
        git_tag: str | None = None

        if versioning_mode in {"surgical-commit", "repair-branch"}:
            branch_override = (
                f"guardian/fix-{repair_id[:8]}" if versioning_mode == "repair-branch" else None
            )
            tag_name = f"guardian-recovery-{repair_id[:8]}"
            commit_sha, git_branch, git_tag = self._git.commit_only_files_with_tag(
                repo_root=project_root,
                files=affected_files,
                commit_message=f"{commit_prefix} repair {repair_id[:8]}",
                tag_name=tag_name,
                branch_name=branch_override,
            )

        rec = VersionRecord(
            id=str(uuid.uuid4()),
            project_id=project_id,
            repair_id=repair_id,
            approval_id=approval_id,
            recovery_point_id=recovery_point_id,
            versioning_mode=versioning_mode,
            git_commit_sha=commit_sha,
            git_branch=git_branch,
            git_tag=git_tag,
            pushed_to_remote=False,
            created_at=datetime.now(UTC),
        )
        self._session.add(rec)
        self._session.commit()
        self._session.refresh(rec)
        return self._to_version_summary(rec)

    def rollback_repair(
        self,
        repair_id: str,
        *,
        reason: str | None = None,
        correlation_id: str = "-",
    ) -> RepairDetailResponse:
        """Restore byte-for-byte pre-apply workspace state (1-click Undo)."""
        repair = self._repo.get_repair(repair_id)
        if repair is None:
            raise NotFoundError(f"Repair package '{repair_id}' was not found.")
        if repair.status not in {"applied", "approved"}:
            raise ConflictError(
                f"Repair '{repair_id}' is in state '{repair.status}' and cannot be rolled back.",
            )

        recovery_points = self._repo.list_recovery_points(repair_id)
        ready_rp = next((rp for rp in recovery_points if rp.status == "ready"), None)
        if ready_rp is None:
            raise ConflictError(f"No active recovery point found for repair '{repair_id}'.")

        project = self._projects.get_project(repair.project_id)
        project_root = Path(project.root_path)

        # If applied on a dedicated repair branch, switch back to original branch first.
        latest_version = self._session.scalar(
            select(VersionRecord)
            .where(VersionRecord.repair_id == repair_id)
            .order_by(VersionRecord.created_at.desc())
            .limit(1)
        )
        if (
            latest_version is not None
            and latest_version.versioning_mode == "repair-branch"
            and ready_rp.pre_apply_git_branch
            and latest_version.git_branch != ready_rp.pre_apply_git_branch
        ):
            self._git.switch_branch(
                repo_root=project_root,
                branch_name=ready_rp.pre_apply_git_branch,
            )

        manifest = cast(dict[str, dict[str, object]], json.loads(ready_rp.affected_files_json))
        snap_files_dir = Path(ready_rp.snapshot_dir) / "files"

        for rel, meta in manifest.items():
            target = resolve_confined_path(project_root, rel)
            existed_before = bool(meta.get("existed_before"))
            if not existed_before:
                if target.exists():
                    target.unlink()
                continue

            backup_file = resolve_confined_path(snap_files_dir, rel)
            if not backup_file.is_file():
                raise ConflictError(f"Recovery snapshot missing backup bytes for '{rel}'.")
            expected_sha = str(meta.get("pre_apply_sha256") or "")
            raw = backup_file.read_bytes()
            if expected_sha and _sha256_bytes(raw) != expected_sha:
                raise ConflictError(f"Recovery snapshot checksum mismatch for '{rel}'.")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(backup_file, target)

        ready_rp.status = "restored"
        self._repo.update_repair_status(repair, status="rolled_back")

        inc = self._incidents.get_incident_detail(repair.incident_id).incident
        if inc.status in {"applying", "monitoring_recovery"}:
            self._incidents.transition_incident(
                repair.incident_id,
                IncidentTransitionRequest(
                    target_status="rolled_back",
                    reason=reason or "Operator clicked 1-click Undo / Rollback",
                ),
                correlation_id=correlation_id,
            )

        self._repo.record_audit(
            actor="user",
            action="repair.rolled_back",
            resource=repair.id,
            result="rolled_back",
            correlation_id=correlation_id,
            details={"recovery_point_id": ready_rp.id, "reason": reason or ""},
        )
        return RepairPlanningService(self._session, settings=self._settings).get_repair_detail(
            repair_id,
        )

    def list_project_versions(self, project_id: str) -> list[VersionRecordSummary]:
        self._projects.get_project(project_id)
        rows = self._repo.list_versions_for_project(project_id)
        return [self._to_version_summary(row) for row in rows]

    def list_repair_recovery_points(self, repair_id: str) -> list[RecoveryPointSummary]:
        if self._repo.get_repair(repair_id) is None:
            raise NotFoundError(f"Repair package '{repair_id}' was not found.")
        return [to_recovery_summary(rp) for rp in self._repo.list_recovery_points(repair_id)]

    def get_project_git_overview(
        self,
        project_id: str,
        *,
        limit: int = 25,
    ) -> ProjectGitOverviewResponse:
        """Return read-only Git file changes, commit history, branches/tags, and Guard versions."""
        project = self._projects.get_project(project_id)
        project_root = Path(project.root_path)
        status = self._git.inspect_status(project_root)
        versions = self.list_project_versions(project_id)
        if not status.is_git_repo:
            return ProjectGitOverviewResponse(
                project_id=project_id,
                is_git_repo=False,
                branch=None,
                head_commit=None,
                is_dirty=False,
                changed_files=[],
                commits=[],
                branches=[],
                tags=[],
                guardian_versions=versions,
            )

        changed_files = [
            GitChangedFileItem(
                path=entry.path,
                status=entry.status,
                previous_path=entry.previous_path,
                staged=entry.staged,
                unstaged=entry.unstaged,
                additions=entry.additions,
                deletions=entry.deletions,
            )
            for entry in self._git.inspect_workspace_changes(project_root)
        ]
        branches_raw, tags = self._git.list_branches_and_tags(project_root)
        branches = [
            GitBranchItem(name=b.name, commit_sha=b.commit_sha, is_current=b.is_current)
            for b in branches_raw
        ]
        commits = [
            GitCommitItem(
                sha=c.sha,
                short_sha=c.short_sha,
                author_name=c.author_name,
                authored_at=c.authored_at,
                subject=c.subject,
                refs=c.refs,
                is_guardian_commit=c.is_guardian_commit,
                files_changed=c.files_changed,
                insertions=c.insertions,
                deletions=c.deletions,
                files=[
                    GitChangedFileItem(
                        path=f.path,
                        status=f.status,
                        previous_path=f.previous_path,
                        staged=f.staged,
                        unstaged=f.unstaged,
                        additions=f.additions,
                        deletions=f.deletions,
                    )
                    for f in c.files
                ],
            )
            for c in self._git.list_commits(project_root, limit=limit)
        ]
        return ProjectGitOverviewResponse(
            project_id=project_id,
            is_git_repo=True,
            branch=status.branch,
            head_commit=status.commit,
            is_dirty=len(changed_files) > 0 or status.is_dirty,
            changed_files=changed_files,
            commits=commits,
            branches=branches,
            tags=tags,
            guardian_versions=versions,
        )

    def get_project_git_diff(
        self,
        project_id: str,
        *,
        commit_sha: str | None = None,
        file_path: str | None = None,
    ) -> GitDiffResponse:
        """Return secret-redacted confined diff for working tree, file, or commit."""
        project = self._projects.get_project(project_id)
        project_root = Path(project.root_path)
        result = self._git.inspect_file_or_commit_diff(
            project_root,
            commit_sha=commit_sha,
            file_path=file_path,
        )
        return GitDiffResponse(
            target=result.target,
            file_path=result.file_path,
            diff_text=result.diff_text,
            truncated=result.truncated,
        )

    @staticmethod
    def _to_version_summary(rec: VersionRecord) -> VersionRecordSummary:
        return VersionRecordSummary(
            id=rec.id,
            project_id=rec.project_id,
            repair_id=rec.repair_id,
            approval_id=rec.approval_id,
            recovery_point_id=rec.recovery_point_id,
            versioning_mode=cast(VersioningMode, rec.versioning_mode),
            git_commit_sha=rec.git_commit_sha,
            git_branch=rec.git_branch,
            git_tag=rec.git_tag,
            pushed_to_remote=rec.pushed_to_remote,
            created_at=rec.created_at,
        )
