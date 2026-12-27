"""Read-only argument-array Git CLI adapter (never uses shell=True)."""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from guardian.core.exceptions import PermissionDeniedError, ValidationAppError
from guardian.core.permissions import resolve_confined_path
from guardian.core.redaction import redact_text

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

_COMMIT_SHA_RE = re.compile(r"^[0-9a-fA-F]{4,40}$")
_RENAME_BRACE_RE = re.compile(r"^(.*?)\{(.*?) => (.*?)\}(.*)$")


@dataclass(frozen=True, slots=True)
class GitChangedFileEntry:
    """Single file changed in working tree or inside a specific commit."""

    path: str
    status: GitFileChangeStatus
    previous_path: str | None = None
    staged: bool = False
    unstaged: bool = False
    additions: int = 0
    deletions: int = 0


@dataclass(frozen=True, slots=True)
class GitBranchEntry:
    """Local Git branch summary."""

    name: str
    commit_sha: str
    is_current: bool


@dataclass(frozen=True, slots=True)
class GitCommitEntry:
    """Single commit in local Git log with changed-file breakdown."""

    sha: str
    short_sha: str
    author_name: str
    authored_at: str
    subject: str
    refs: list[str] = field(default_factory=list)
    is_guardian_commit: bool = False
    files_changed: int = 0
    insertions: int = 0
    deletions: int = 0
    files: list[GitChangedFileEntry] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class GitDiffResult:
    """Secret-redacted bounded unified diff for a file, working tree, or commit."""

    target: str
    file_path: str | None
    diff_text: str
    truncated: bool


def _is_sensitive_env_rel(rel_path: str) -> bool:
    name = Path(rel_path).name.lower()
    return name == ".env" or name.startswith(".env.")


def _parse_numstat_path(raw_path: str) -> tuple[str, str | None]:
    """Normalize git numstat path specs including `{old => new}` renames."""
    cleaned = raw_path.strip().strip('"')
    brace = _RENAME_BRACE_RE.match(cleaned)
    if brace:
        prefix, old_mid, new_mid, suffix = brace.groups()
        old_p = f"{prefix}{old_mid}{suffix}".replace("//", "/")
        new_p = f"{prefix}{new_mid}{suffix}".replace("//", "/")
        return new_p, old_p
    if " => " in cleaned:
        old_p, new_p = cleaned.split(" => ", 1)
        return new_p.strip(), old_p.strip()
    return cleaned, None


def _porcelain_code_to_status(xy: str) -> tuple[GitFileChangeStatus, bool, bool]:
    if xy == "??":
        return "untracked", False, True
    if "U" in xy or xy in {"AA", "DD"}:
        return "conflicted", xy[0] not in {" ", "?"}, xy[1] not in {" ", "?"}
    x, y = xy[0], xy[1]
    staged = x not in {" ", "?"}
    unstaged = y not in {" ", "?"}
    code = y if y not in {" ", "?"} else x
    mapping: dict[str, GitFileChangeStatus] = {
        "A": "added",
        "D": "deleted",
        "R": "renamed",
        "C": "copied",
        "T": "typechange",
        "M": "modified",
    }
    return mapping.get(code, "modified"), staged, unstaged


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
            encoding="utf-8",
            errors="replace",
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

    def inspect_diff_stat(self, repo_root: Path, *, max_lines: int = 20) -> list[str]:
        """Return bounded read-only `git diff --stat` summary lines without mutating repo."""
        git_bin = shutil.which("git")
        if git_bin is None:
            return []
        try:
            proc = self._run_git(git_bin, repo_root, ["diff", "--stat", "--no-color"])
        except (OSError, subprocess.TimeoutExpired):
            return []
        if proc.returncode != 0 or not proc.stdout.strip():
            return []
        return [line.strip() for line in proc.stdout.splitlines() if line.strip()][:max_lines]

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

    def _collect_numstat_map(
        self,
        git_bin: str,
        repo_root: Path,
        *,
        cached: bool,
    ) -> dict[str, tuple[int, int]]:
        args = ["diff", "--numstat", "--no-color"]
        if cached:
            args.insert(1, "--cached")
        try:
            proc = self._run_git(git_bin, repo_root, args)
        except (OSError, subprocess.TimeoutExpired):
            return {}
        if proc.returncode != 0:
            return {}
        stats: dict[str, tuple[int, int]] = {}
        for line in proc.stdout.splitlines():
            parts = line.split("\t", 2)
            if len(parts) != 3:
                continue
            add_raw, del_raw, path_raw = parts
            path, _ = _parse_numstat_path(path_raw)
            adds = int(add_raw) if add_raw.isdigit() else 0
            dels = int(del_raw) if del_raw.isdigit() else 0
            prev_a, prev_d = stats.get(path, (0, 0))
            stats[path] = (prev_a + adds, prev_d + dels)
        return stats

    def inspect_workspace_changes(
        self,
        repo_root: Path,
        *,
        max_files: int = 100,
    ) -> list[GitChangedFileEntry]:
        """Return changed working-tree files with status, staged flags, and +/- line counts."""
        git_bin = shutil.which("git")
        if git_bin is None or not self.inspect_status(repo_root).is_git_repo:
            return []

        try:
            status_proc = self._run_git(
                git_bin,
                repo_root,
                ["status", "--porcelain=v1", "--untracked-files=all"],
            )
        except (OSError, subprocess.TimeoutExpired):
            return []
        if status_proc.returncode != 0:
            return []

        unstaged_stats = self._collect_numstat_map(git_bin, repo_root, cached=False)
        staged_stats = self._collect_numstat_map(git_bin, repo_root, cached=True)

        entries: list[GitChangedFileEntry] = []
        for raw_line in status_proc.stdout.splitlines():
            if len(raw_line) < 4:
                continue
            xy = raw_line[:2]
            raw_path = raw_line[3:].strip()
            if raw_path.startswith('"') and raw_path.endswith('"'):
                raw_path = raw_path[1:-1]
            previous_path: str | None = None
            path = raw_path
            if " -> " in raw_path:
                old_p, new_p = raw_path.split(" -> ", 1)
                previous_path = old_p.strip()
                path = new_p.strip()

            status, staged, unstaged = _porcelain_code_to_status(xy)
            adds = staged_stats.get(path, (0, 0))[0] + unstaged_stats.get(path, (0, 0))[0]
            dels = staged_stats.get(path, (0, 0))[1] + unstaged_stats.get(path, (0, 0))[1]

            if status == "untracked" and not _is_sensitive_env_rel(path):
                try:
                    full_path = resolve_confined_path(repo_root, path)
                    if full_path.is_file() and full_path.stat().st_size <= 262_144:
                        adds = len(
                            full_path.read_text(encoding="utf-8", errors="replace").splitlines()
                        )
                except (OSError, PermissionDeniedError, ValueError):
                    pass

            entries.append(
                GitChangedFileEntry(
                    path=path,
                    status=status,
                    previous_path=previous_path,
                    staged=staged,
                    unstaged=unstaged,
                    additions=adds,
                    deletions=dels,
                )
            )
            if len(entries) >= max_files:
                break
        return entries

    def list_branches_and_tags(
        self,
        repo_root: Path,
        *,
        max_tags: int = 30,
    ) -> tuple[list[GitBranchEntry], list[str]]:
        """List local branches and tags in chronological order without modifying repo."""
        git_bin = shutil.which("git")
        if git_bin is None or not self.inspect_status(repo_root).is_git_repo:
            return [], []

        branches: list[GitBranchEntry] = []
        try:
            b_proc = self._run_git(
                git_bin,
                repo_root,
                ["branch", "--list", "--format=%(HEAD)|%(refname:short)|%(objectname:short)"],
            )
            if b_proc.returncode == 0:
                for line in b_proc.stdout.splitlines():
                    parts = line.split("|", 2)
                    if len(parts) == 3:
                        head_mark, name, sha = parts
                        branches.append(
                            GitBranchEntry(
                                name=name.strip(),
                                commit_sha=sha.strip(),
                                is_current=head_mark.strip() == "*",
                            )
                        )
        except (OSError, subprocess.TimeoutExpired):
            pass

        tags: list[str] = []
        try:
            t_proc = self._run_git(git_bin, repo_root, ["tag", "--sort=-creatordate"])
            if t_proc.returncode == 0:
                tags = [line.strip() for line in t_proc.stdout.splitlines() if line.strip()][
                    :max_tags
                ]
        except (OSError, subprocess.TimeoutExpired):
            pass

        return branches, tags

    def list_commits(
        self,
        repo_root: Path,
        *,
        limit: int = 25,
    ) -> list[GitCommitEntry]:
        """List recent commits with per-file change breakdown using git log --numstat --summary."""
        git_bin = shutil.which("git")
        if git_bin is None or not self.inspect_status(repo_root).is_git_repo:
            return []

        bounded_limit = max(1, min(limit, 100))
        fmt = "%x1e%H%x1f%h%x1f%an%x1f%aI%x1f%D%x1f%s%x1f"
        try:
            proc = self._run_git(
                git_bin,
                repo_root,
                [
                    "log",
                    f"--max-count={bounded_limit}",
                    "--date=iso-strict",
                    "--numstat",
                    "--summary",
                    f"--pretty=format:{fmt}",
                ],
            )
        except (OSError, subprocess.TimeoutExpired):
            return []

        if proc.returncode != 0 or not proc.stdout.strip():
            return []

        commits: list[GitCommitEntry] = []
        for record in proc.stdout.split("\x1e"):
            record_stripped = record.strip()
            if not record_stripped:
                continue
            fields = record_stripped.split("\x1f", 6)
            if len(fields) < 6:
                continue
            sha, short_sha, author_name, authored_at, refs_raw, subject = fields[:6]
            tail = fields[6] if len(fields) > 6 else ""

            refs = [r.strip() for r in refs_raw.split(",") if r.strip()] if refs_raw else []
            summary_status: dict[str, GitFileChangeStatus] = {}
            files_list: list[GitChangedFileEntry] = []
            total_ins = 0
            total_del = 0

            for line in tail.splitlines():
                line_s = line.strip()
                if not line_s:
                    continue
                if line_s.startswith("create mode "):
                    fname = line_s.split(None, 3)[-1].strip()
                    summary_status[fname] = "added"
                elif line_s.startswith("delete mode "):
                    fname = line_s.split(None, 3)[-1].strip()
                    summary_status[fname] = "deleted"
                elif line_s.startswith("rename "):
                    # Example: rename a.py => b.py (100%)
                    body = line_s[len("rename ") :].rsplit(" (", 1)[0]
                    new_p, _ = _parse_numstat_path(body)
                    summary_status[new_p] = "renamed"
                elif "\t" in line:
                    parts = line.split("\t", 2)
                    if len(parts) == 3:
                        add_raw, del_raw, path_raw = parts
                        path, prev_path = _parse_numstat_path(path_raw)
                        adds = int(add_raw) if add_raw.isdigit() else 0
                        dels = int(del_raw) if del_raw.isdigit() else 0
                        total_ins += adds
                        total_del += dels
                        status = summary_status.get(
                            path,
                            "renamed" if prev_path is not None else "modified",
                        )
                        files_list.append(
                            GitChangedFileEntry(
                                path=path,
                                status=status,
                                previous_path=prev_path,
                                staged=False,
                                unstaged=False,
                                additions=adds,
                                deletions=dels,
                            )
                        )

            # Reconcile summary_status discovered after numstat lines if needed.
            if summary_status:
                reconciled: list[GitChangedFileEntry] = []
                for f in files_list:
                    st = summary_status.get(f.path, f.status)
                    if st != f.status:
                        reconciled.append(
                            GitChangedFileEntry(
                                path=f.path,
                                status=st,
                                previous_path=f.previous_path,
                                staged=f.staged,
                                unstaged=f.unstaged,
                                additions=f.additions,
                                deletions=f.deletions,
                            )
                        )
                    else:
                        reconciled.append(f)
                files_list = reconciled

            is_guardian = (
                author_name.strip().lower() == "guardian ai"
                or subject.strip().lower().startswith("fix(guardian):")
            )
            commits.append(
                GitCommitEntry(
                    sha=sha.strip(),
                    short_sha=short_sha.strip(),
                    author_name=redact_text(author_name.strip()),
                    authored_at=authored_at.strip(),
                    subject=redact_text(subject.strip()),
                    refs=refs,
                    is_guardian_commit=is_guardian,
                    files_changed=len(files_list),
                    insertions=total_ins,
                    deletions=total_del,
                    files=files_list[:80],
                )
            )
        return commits

    def inspect_file_or_commit_diff(
        self,
        repo_root: Path,
        *,
        commit_sha: str | None = None,
        file_path: str | None = None,
        max_chars: int = 48_000,
    ) -> GitDiffResult:
        """Return redacted, bounded unified diff for a workspace file or commit."""
        git_bin = shutil.which("git")
        if git_bin is None or not self.inspect_status(repo_root).is_git_repo:
            return GitDiffResult(
                target=commit_sha or "working-tree",
                file_path=file_path,
                diff_text="",
                truncated=False,
            )

        clean_rel: str | None = None
        if file_path is not None and file_path.strip():
            resolved = resolve_confined_path(repo_root, file_path.strip())
            clean_rel = resolved.relative_to(repo_root.resolve()).as_posix()
            if _is_sensitive_env_rel(clean_rel):
                return GitDiffResult(
                    target=commit_sha or "working-tree",
                    file_path=clean_rel,
                    diff_text="[REDACTED: sensitive .env file diff hidden for secret protection]",
                    truncated=False,
                )

        if commit_sha is not None and commit_sha.strip():
            clean_sha = commit_sha.strip()
            if not _COMMIT_SHA_RE.match(clean_sha):
                raise ValidationAppError(f"Invalid Git commit SHA '{clean_sha}'.")
            args = ["show", "--no-color", "--patch", "--unified=3", clean_sha]
            if clean_rel is not None:
                args.extend(["--", clean_rel])
            proc = self._run_git(git_bin, repo_root, args)
            raw_diff = proc.stdout if proc.returncode == 0 else proc.stderr
            redacted = redact_text(raw_diff or "")
            truncated = len(redacted) > max_chars
            return GitDiffResult(
                target=clean_sha,
                file_path=clean_rel,
                diff_text=redacted[:max_chars],
                truncated=truncated,
            )

        # Working tree diff (against HEAD when HEAD exists, fallback to unstaged + cached).
        head_ok = (
            self._run_git(git_bin, repo_root, ["rev-parse", "--verify", "HEAD"]).returncode == 0
        )
        args = (
            ["diff", "HEAD", "--no-color", "--unified=3"]
            if head_ok
            else ["diff", "--no-color", "--unified=3"]
        )
        if clean_rel is not None:
            args.extend(["--", clean_rel])
        proc = self._run_git(git_bin, repo_root, args)
        raw_diff = proc.stdout if proc.returncode == 0 else ""

        if not raw_diff.strip() and clean_rel is not None:
            # Handle untracked or newly staged-without-HEAD files cleanly.
            target_file = resolve_confined_path(repo_root, clean_rel)
            if target_file.is_file() and target_file.stat().st_size <= 262_144:
                lines = target_file.read_text(encoding="utf-8", errors="replace").splitlines()
                preview_lines = lines[:300]
                plus_body = "\n".join(f"+{line}" for line in preview_lines)
                raw_diff = (
                    f"--- /dev/null\n+++ b/{clean_rel}\n"
                    f"@@ -0,0 +1,{len(preview_lines)} @@\n{plus_body}\n"
                )
            elif not head_ok:
                cached = self._run_git(
                    git_bin,
                    repo_root,
                    ["diff", "--cached", "--no-color", "--unified=3", "--", clean_rel],
                )
                raw_diff = cached.stdout

        redacted = redact_text(raw_diff or "")
        truncated = len(redacted) > max_chars
        return GitDiffResult(
            target="working-tree",
            file_path=clean_rel,
            diff_text=redacted[:max_chars],
            truncated=truncated,
        )
