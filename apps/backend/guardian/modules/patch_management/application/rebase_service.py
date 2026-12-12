"""Silent background 3-way sandbox auto-rebase & re-verification (GUA-028)."""

from __future__ import annotations

import difflib
import hashlib
import json
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from sqlalchemy.orm import Session

from guardian.core.config import GuardianSettings
from guardian.core.exceptions import ConflictError, NotFoundError
from guardian.core.permissions import resolve_confined_path
from guardian.integrations.git.client import GitCliAdapter
from guardian.modules.projects.application.service import ProjectService
from guardian.modules.repair_planning.application.service import compute_repair_baseline_fingerprint
from guardian.modules.repair_planning.infrastructure.repository import RepairRepository
from guardian.modules.sandbox.infrastructure.backends import SandboxBackend
from guardian.modules.sandbox.infrastructure.worktree import IsolatedWorktreeManager
from guardian.modules.verification.application.schemas import VerificationRunRequest
from guardian.modules.verification.application.service import VerificationService


@dataclass(frozen=True, slots=True)
class RebaseOutcome:
    """Result returned by PatchRebaseService.rebase_if_stale."""

    rebased: bool
    conflict: bool
    new_patch_sha256: str | None
    verification_status: str | None
    message: str


class PatchRebaseService:
    """Attempt silent 3-way rebase in isolated staging if real workspace evolved."""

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
        self._repo = RepairRepository(session)
        self._git = GitCliAdapter(timeout_seconds=10.0)
        self._worktrees = IsolatedWorktreeManager()
        self._verifier = VerificationService(session, settings=settings, backend=sandbox_backend)

    def rebase_if_stale(
        self,
        repair_id: str,
        *,
        correlation_id: str = "-",
    ) -> RebaseOutcome:
        """Detect workspace drift, 3-way merge cleanly without touching host, and re-verify."""
        repair = self._repo.get_repair(repair_id)
        if repair is None:
            raise NotFoundError(f"Repair package '{repair_id}' was not found.")
        latest_patch = self._repo.get_latest_patch(repair_id)
        if latest_patch is None:
            raise ConflictError("No patch artifact found for rebase.")

        project = self._projects.get_project(repair.project_id)
        controls = self._projects.get_controls(repair.project_id)
        project_root = Path(project.root_path)
        affected = cast(list[str], json.loads(latest_patch.affected_files_json))
        current_fp = compute_repair_baseline_fingerprint(project_root, affected)

        if current_fp == repair.baseline_fingerprint_sha256:
            return RebaseOutcome(
                rebased=False,
                conflict=False,
                new_patch_sha256=latest_patch.patch_sha256,
                verification_status=None,
                message="Workspace matches reviewed baseline; rebase unnecessary.",
            )

        base_files = cast(dict[str, str | None], json.loads(latest_patch.base_files_json))

        # Build patched baseline files in temp staging, then 3-way merge with current workspace.
        rebased_diff_parts: list[str] = []
        updated_base_files: dict[str, str | None] = {}

        with tempfile.TemporaryDirectory(prefix="guardian_rebase_") as tmp_dir:
            tmp_root = Path(tmp_dir)
            base_tree = tmp_root / "base"
            base_tree.mkdir()
            for rel, content in base_files.items():
                target = resolve_confined_path(base_tree, rel)
                if content is not None:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(content, encoding="utf-8")

            # Apply original patch inside isolated temp copy to materialize exact patched target.
            staged_patched = self._worktrees.stage_isolated_copy(
                project_root=base_tree,
                staging_base=tmp_root / "patched_stage",
                run_id="rebase",
                candidate_diff=latest_patch.diff_text,
                protected_core_files=project.protected_core_files,
                max_files_changed=controls.sandbox.max_files_changed,
                max_lines_changed=controls.sandbox.max_lines_changed,
            )
            try:
                for rel in affected:
                    current_file = resolve_confined_path(project_root, rel)
                    current_text = (
                        current_file.read_text(encoding="utf-8", errors="replace")
                        if current_file.is_file()
                        else ""
                    )
                    base_text = base_files.get(rel) or ""
                    patched_file = resolve_confined_path(staged_patched.path, rel)
                    patched_text = (
                        patched_file.read_text(encoding="utf-8", errors="replace")
                        if patched_file.is_file()
                        else ""
                    )

                    merge_tmp = tmp_root / f"merge_{len(updated_base_files)}"
                    merge_tmp.mkdir()
                    c_path = merge_tmp / "current"
                    b_path = merge_tmp / "base"
                    p_path = merge_tmp / "patched"
                    c_path.write_text(current_text, encoding="utf-8")
                    b_path.write_text(base_text, encoding="utf-8")
                    p_path.write_text(patched_text, encoding="utf-8")

                    ok, merged_text = self._git.merge_file_three_way(
                        current_path=c_path,
                        base_path=b_path,
                        patched_path=p_path,
                        cwd=merge_tmp,
                    )
                    if not ok:
                        self._repo.update_repair_status(repair, status="rebase_conflict")
                        self._repo.record_audit(
                            actor="patch_management",
                            action="repair.rebase.conflict",
                            resource=repair.id,
                            result="conflict",
                            correlation_id=correlation_id,
                            details={"conflicting_file": rel},
                        )
                        return RebaseOutcome(
                            rebased=False,
                            conflict=True,
                            new_patch_sha256=None,
                            verification_status=None,
                            message=(f"3-way rebase conflict in '{rel}'; manual review required."),
                        )

                    updated_base_files[rel] = current_text if current_file.is_file() else None
                    diff_lines = list(
                        difflib.unified_diff(
                            current_text.splitlines(keepends=True),
                            merged_text.splitlines(keepends=True),
                            fromfile=f"a/{rel}",
                            tofile=f"b/{rel}",
                        )
                    )
                    if diff_lines:
                        rebased_diff_parts.append("".join(diff_lines))
            finally:
                staged_patched.cleanup()
                shutil.rmtree(tmp_root / "patched_stage", ignore_errors=True)

        new_diff = "\n".join(part.rstrip("\n") for part in rebased_diff_parts) + "\n"
        new_sha = hashlib.sha256(new_diff.encode("utf-8")).hexdigest()

        ver_status: str | None = None
        ver_id: str | None = None
        next_status = "awaiting_approval"
        if (
            not controls.modes.monitoring_only
            and controls.modes.fix_in_sandbox
            and controls.sandbox.allowed_commands
        ):
            ver = self._verifier.run_verification(
                project.id,
                VerificationRunRequest(incident_id=repair.incident_id, candidate_diff=new_diff),
                correlation_id=correlation_id,
            )
            ver_status = ver.status
            ver_id = ver.id
            if controls.sandbox.strict_verification_gate and ver.status != "passed":
                next_status = "failed"

        self._repo.add_rebased_patch(
            repair=repair,
            new_patch_sha256=new_sha,
            new_diff_text=new_diff,
            base_files=updated_base_files,
            affected_files=affected,
            rebase_count=latest_patch.rebase_count + 1,
            parent_patch_sha256=latest_patch.patch_sha256,
            new_baseline_fingerprint=current_fp,
            verification_run_id=ver_id,
            status=next_status,
            correlation_id=correlation_id,
        )
        return RebaseOutcome(
            rebased=True,
            conflict=False,
            new_patch_sha256=new_sha,
            verification_status=ver_status,
            message="Silent 3-way sandbox rebase and re-verification completed.",
        )
