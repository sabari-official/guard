"""Read-only causal workspace change-delta collector for incident correlation & diagnosis."""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass, field
from pathlib import Path

from guardian.core.redaction import redact_text
from guardian.integrations.git.client import GitCliAdapter

_MANIFEST_FILES = frozenset(
    {
        "pyproject.toml",
        "requirements.txt",
        "requirements-dev.txt",
        "package.json",
        "package-lock.json",
        "pnpm-lock.yaml",
        "Cargo.toml",
        "Cargo.lock",
        "go.mod",
        "go.sum",
        "docker-compose.yml",
        "compose.yaml",
    }
)


@dataclass(frozen=True, slots=True)
class ChangeDeltaSummary:
    """Redacted summary of recent local workspace edits and dependency drift."""

    branch: str | None
    commit: str | None
    changed_files: list[str] = field(default_factory=list)
    manifest_changes: list[str] = field(default_factory=list)
    diff_stat_lines: list[str] = field(default_factory=list)
    recent_fs_events: list[str] = field(default_factory=list)

    def to_evidence_text(self) -> str:
        """Render a concise, redacted summary suitable for evidence storage or AI prompts."""
        parts: list[str] = []
        if self.branch:
            parts.append(f"Git branch={self.branch} commit={(self.commit or 'none')[:12]}")
        if self.changed_files:
            parts.append(f"Dirty files: {', '.join(self.changed_files[:12])}")
        if self.manifest_changes:
            parts.append(f"Manifest/lockfile edits: {', '.join(self.manifest_changes)}")
        if self.diff_stat_lines:
            parts.append("Diff stat: " + " | ".join(self.diff_stat_lines[:6]))
        if self.recent_fs_events:
            parts.append("Recent FS events: " + ", ".join(self.recent_fs_events[-6:]))
        return redact_text("\n".join(parts))[:1800]


def _is_protected(rel_path: str, protected_globs: list[str]) -> bool:
    normalized = rel_path.replace("\\", "/")
    return any(fnmatch.fnmatch(normalized, pat) for pat in protected_globs)


def collect_change_delta_summary(
    project_root: Path,
    *,
    protected_core_files: list[str] | None = None,
    recent_fs_events: list[str] | None = None,
    git_adapter: GitCliAdapter | None = None,
) -> ChangeDeltaSummary | None:
    """Inspect local Git dirty state, diff --stat, and recent FS events read-only."""
    if not project_root.is_dir():
        return None
    protected = protected_core_files or []
    adapter = git_adapter or GitCliAdapter(timeout_seconds=4.0)
    git_snap = adapter.inspect_status(project_root)

    safe_changed: list[str] = []
    manifest_changes: list[str] = []
    for rel in git_snap.changed_files:
        norm = rel.replace("\\", "/")
        if _is_protected(norm, protected):
            safe_changed.append("<protected-core-file>")
            continue
        safe_changed.append(redact_text(norm))
        if Path(norm).name in _MANIFEST_FILES:
            manifest_changes.append(norm)

    raw_stat = adapter.inspect_diff_stat(project_root, max_lines=10) if git_snap.is_dirty else []
    safe_stat = [
        redact_text(line)
        for line in raw_stat
        if not any(_is_protected(tok, protected) for tok in line.split()[:1])
    ]

    safe_fs: list[str] = []
    for ev in recent_fs_events or []:
        rel_part = ev.split(":", 1)[1] if ":" in ev else ev
        if _is_protected(rel_part, protected):
            continue
        safe_fs.append(redact_text(ev))

    if not safe_changed and not safe_stat and not safe_fs:
        return None

    return ChangeDeltaSummary(
        branch=git_snap.branch,
        commit=git_snap.commit,
        changed_files=safe_changed[:20],
        manifest_changes=manifest_changes[:10],
        diff_stat_lines=safe_stat[:10],
        recent_fs_events=safe_fs[-10:],
    )
