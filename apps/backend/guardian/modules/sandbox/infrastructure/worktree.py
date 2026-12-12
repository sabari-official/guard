"""Isolated temporary workspace/worktree staging with guaranteed cleanup (SEC-001)."""

from __future__ import annotations

import hashlib
import os
import shutil
import stat
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from guardian.core.exceptions import SandboxDeniedError
from guardian.modules.sandbox.domain.policy import SandboxPolicyEngine

_SKIP_DIR_NAMES = frozenset({".git", "node_modules", ".venv", "__pycache__", ".pytest_cache"})


def _remove_readonly(func: Callable[[str], Any], path: str, _excinfo: Any) -> None:
    os.chmod(path, stat.S_IWRITE)
    func(path)


@dataclass(slots=True)
class StagedWorktree:
    """Isolated copy/worktree directory guaranteeing original workspace remains untouched."""

    run_id: str
    path: Path
    patch_sha256: str | None

    def cleanup(self) -> None:
        if self.path.exists():
            shutil.rmtree(self.path, onerror=_remove_readonly)


class IsolatedWorktreeManager:
    """Stage isolated temporary workspace without altering original source files."""

    def __init__(self, policy: SandboxPolicyEngine | None = None) -> None:
        self._policy = policy or SandboxPolicyEngine()

    def stage_isolated_copy(
        self,
        *,
        project_root: Path,
        staging_base: Path,
        run_id: str,
        candidate_diff: str | None = None,
        protected_core_files: list[str] | None = None,
        max_files_changed: int = 5,
        max_lines_changed: int = 150,
    ) -> StagedWorktree:
        """Create an isolated staging workspace excluding host secrets and symlinks."""
        if not project_root.is_dir():
            raise SandboxDeniedError(f"Project root '{project_root}' does not exist.")

        staging_base.mkdir(parents=True, exist_ok=True)
        worktree_dir = staging_base / f"wt-{run_id}"
        if worktree_dir.exists():
            shutil.rmtree(worktree_dir, onerror=_remove_readonly)
        worktree_dir.mkdir(parents=True, exist_ok=True)

        patch_sha256: str | None = None
        try:
            self._copy_confined_tree(project_root, worktree_dir, root_anchor=project_root)

            if candidate_diff:
                self._policy.validate_candidate_diff(
                    candidate_diff,
                    protected_core_files=protected_core_files or [],
                    max_files_changed=max_files_changed,
                    max_lines_changed=max_lines_changed,
                )
                patch_sha256 = hashlib.sha256(candidate_diff.encode("utf-8")).hexdigest()
                self._apply_diff_isolated(worktree_dir, candidate_diff)
        except Exception:
            if worktree_dir.exists():
                shutil.rmtree(worktree_dir, onerror=_remove_readonly)
            raise

        return StagedWorktree(run_id=run_id, path=worktree_dir, patch_sha256=patch_sha256)

    def _copy_confined_tree(self, src_root: Path, dst_root: Path, *, root_anchor: Path) -> None:
        anchor_resolved = root_anchor.resolve(strict=True)
        for current_root, dirnames, filenames in os.walk(src_root, followlinks=False):
            curr_path = Path(current_root)
            rel_dir = curr_path.relative_to(src_root)
            # Filter skipped directories and any symlinks escaping anchor.
            safe_dirs: list[str] = []
            for dname in dirnames:
                if dname in _SKIP_DIR_NAMES or dname in {".ssh", ".gnupg"}:
                    continue
                cand = curr_path / dname
                if cand.is_symlink():
                    continue
                safe_dirs.append(dname)
            dirnames[:] = safe_dirs

            target_dir = dst_root / rel_dir
            target_dir.mkdir(parents=True, exist_ok=True)

            for fname in filenames:
                if fname == ".env" or fname.startswith(".env."):
                    continue
                src_file = curr_path / fname
                if src_file.is_symlink():
                    try:
                        resolved_target = src_file.resolve(strict=True)
                        resolved_target.relative_to(anchor_resolved)
                    except (OSError, ValueError):
                        continue
                shutil.copy2(src_file, target_dir / fname)

    @staticmethod
    def _apply_diff_isolated(worktree_dir: Path, diff_text: str) -> None:
        git_bin = shutil.which("git")
        if git_bin is None:
            raise SandboxDeniedError("Git CLI is required to apply candidate diffs in sandbox.")

        init_proc = subprocess.run(  # noqa: S603
            [git_bin, "init", "-q"],
            cwd=str(worktree_dir),
            capture_output=True,
            text=True,
            timeout=10.0,
            shell=False,
            check=False,
        )
        if init_proc.returncode != 0:
            raise SandboxDeniedError("Failed to initialize isolated staging diff context.")

        apply_proc = subprocess.run(  # noqa: S603
            [git_bin, "apply", "--whitespace=nowarn", "-"],
            cwd=str(worktree_dir),
            input=diff_text,
            capture_output=True,
            text=True,
            timeout=10.0,
            shell=False,
            check=False,
        )
        if apply_proc.returncode != 0:
            raise SandboxDeniedError(
                f"Candidate patch failed clean isolated apply: {apply_proc.stderr.strip()[:240]}",
            )
