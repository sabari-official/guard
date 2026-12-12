"""Path confinement, symlink escape prevention, and project scope guards."""

from __future__ import annotations

import os
from pathlib import Path

from guardian.core.exceptions import PermissionDeniedError, ValidationAppError


def _is_forbidden_system_root(resolved: Path) -> bool:
    """Return True if path is a filesystem/drive root, home directory, or OS directory."""
    if resolved == resolved.parent:
        return True
    if resolved == Path.home().resolve():
        return True

    system_roots: list[Path] = []
    for env_var in ("SystemRoot", "WINDIR", "ProgramFiles", "ProgramFiles(x86)", "ProgramData"):
        val = os.environ.get(env_var)
        if val:
            system_roots.append(Path(val).resolve())

    return any(resolved == sys_root or sys_root in resolved.parents for sys_root in system_roots)


def validate_project_root(raw_path: str | Path) -> Path:
    """Validate and canonicalize a developer-granted project root directory."""
    raw_str = str(raw_path).strip()
    if not raw_str or "\x00" in raw_str:
        raise ValidationAppError("Project root path must be a non-empty valid path.")

    candidate = Path(raw_str).expanduser()
    if not candidate.exists():
        raise ValidationAppError("Project root path does not exist.")
    if not candidate.is_dir():
        raise ValidationAppError("Project root path must be a directory.")

    resolved = candidate.resolve(strict=True)
    if _is_forbidden_system_root(resolved):
        raise PermissionDeniedError(
            "Refusing to register a filesystem root, home folder, or OS directory as a project.",
        )
    return resolved


def resolve_confined_path(project_root: Path, relative_or_target: str | Path) -> Path:
    """Resolve a path strictly inside project_root, blocking traversal and symlink escapes."""
    raw_target = str(relative_or_target)
    if "\x00" in raw_target:
        raise PermissionDeniedError("Invalid null byte in path.")

    canonical_root = project_root.resolve(strict=True)
    target = Path(raw_target)
    joined = target if target.is_absolute() else (canonical_root / target)

    # Check every existing ancestor and final resolved path to catch symlink escapes.
    resolved_target = joined.resolve(strict=False)
    try:
        resolved_target.relative_to(canonical_root)
    except ValueError as exc:
        raise PermissionDeniedError(
            "Path escapes the registered project root boundary.",
        ) from exc

    return resolved_target
