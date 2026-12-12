"""Read-only argument-array Git CLI adapter (never uses shell=True)."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class GitStatusSnapshot:
    """Read-only Git state for a project directory."""

    is_git_repo: bool
    branch: str | None
    commit: str | None
    is_dirty: bool
    changed_files: list[str]


class GitCliAdapter:
    """Execute narrowly scoped local Git CLI commands via shell=False argument arrays."""

    def __init__(self, *, timeout_seconds: float = 5.0) -> None:
        self._timeout = timeout_seconds

    def _run_git(
        self,
        git_bin: str,
        repo_root: Path,
        args: list[str],
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(  # noqa: S603
            [git_bin, "-C", str(repo_root), *args],
            capture_output=True,
            text=True,
            timeout=self._timeout,
            shell=False,
            check=False,
        )

    def inspect_status(self, repo_root: Path) -> GitStatusSnapshot:
        """Inspect Git branch, HEAD commit, and dirty status without modifying the repo."""
        git_bin = shutil.which("git")
        if git_bin is None:
            return GitStatusSnapshot(
                is_git_repo=False,
                branch=None,
                commit=None,
                is_dirty=False,
                changed_files=[],
            )

        try:
            probe = self._run_git(git_bin, repo_root, ["rev-parse", "--is-inside-work-tree"])
        except (OSError, subprocess.TimeoutExpired):
            return GitStatusSnapshot(
                is_git_repo=False,
                branch=None,
                commit=None,
                is_dirty=False,
                changed_files=[],
            )

        if probe.returncode != 0 or probe.stdout.strip().lower() != "true":
            return GitStatusSnapshot(
                is_git_repo=False,
                branch=None,
                commit=None,
                is_dirty=False,
                changed_files=[],
            )

        branch_proc = self._run_git(git_bin, repo_root, ["rev-parse", "--abbrev-ref", "HEAD"])
        commit_proc = self._run_git(git_bin, repo_root, ["rev-parse", "HEAD"])
        status_proc = self._run_git(git_bin, repo_root, ["status", "--porcelain=v1"])

        branch = branch_proc.stdout.strip() if branch_proc.returncode == 0 else None
        commit = commit_proc.stdout.strip() if commit_proc.returncode == 0 else None

        changed_files: list[str] = []
        if status_proc.returncode == 0:
            for line in status_proc.stdout.splitlines():
                if len(line) >= 4:
                    changed_files.append(line[3:].strip())

        return GitStatusSnapshot(
            is_git_repo=True,
            branch=branch,
            commit=commit,
            is_dirty=len(changed_files) > 0,
            changed_files=changed_files[:100],
        )

    def merge_file_three_way(
        self,
        *,
        current_path: Path,
        base_path: Path,
        patched_path: Path,
        cwd: Path,
    ) -> tuple[bool, str]:
        """Run local git merge-file -p without touching host workspace files."""
        git_bin = shutil.which("git")
        if git_bin is None:
            return False, "Git CLI unavailable for 3-way rebase."
        proc = subprocess.run(  # noqa: S603
            [
                git_bin,
                "merge-file",
                "-p",
                str(current_path),
                str(base_path),
                str(patched_path),
            ],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=self._timeout,
            shell=False,
            check=False,
        )
        return proc.returncode == 0, proc.stdout

    def commit_only_files_with_tag(
        self,
        *,
        repo_root: Path,
        files: list[str],
        commit_message: str,
        tag_name: str,
        branch_name: str | None = None,
    ) -> tuple[str | None, str | None, str | None]:
        """Create local-only Git commit & tag for approved files (NEVER pushes)."""
        git_bin = shutil.which("git")
        if git_bin is None:
            return None, None, None

        snap = self.inspect_status(repo_root)
        if not snap.is_git_repo:
            return None, None, None

        active_branch = snap.branch
        if branch_name:
            branch_proc = self._run_git(git_bin, repo_root, ["checkout", "-B", branch_name])
            if branch_proc.returncode == 0:
                active_branch = branch_name

        # Stage only the explicit approved files so developer's unrelated WIP stays untouched.
        if files:
            self._run_git(git_bin, repo_root, ["add", "--", *files])

        commit_args = [
            "-c",
            "user.name=Guardian AI",
            "-c",
            "user.email=guardian-local@localhost",
            "commit",
            "--only",
            *files,
            "-m",
            commit_message,
        ]
        commit_proc = self._run_git(git_bin, repo_root, commit_args)
        if commit_proc.returncode != 0:
            return None, active_branch, None

        head_proc = self._run_git(git_bin, repo_root, ["rev-parse", "HEAD"])
        commit_sha = head_proc.stdout.strip() if head_proc.returncode == 0 else None

        tag_proc = self._run_git(git_bin, repo_root, ["tag", "-f", tag_name])
        applied_tag = tag_name if tag_proc.returncode == 0 else None
        return commit_sha, active_branch, applied_tag

    def switch_branch(self, *, repo_root: Path, branch_name: str) -> bool:
        """Switch back to pre-apply local Git branch during rollback."""
        git_bin = shutil.which("git")
        if git_bin is None:
            return False
        proc = self._run_git(git_bin, repo_root, ["checkout", branch_name])
        return proc.returncode == 0
