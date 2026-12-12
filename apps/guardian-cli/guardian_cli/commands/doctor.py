"""`guardian doctor` environment and disk health check."""

from __future__ import annotations

import platform
import shutil
from pathlib import Path


def run_doctor(*, target_path: Path | None = None) -> dict[str, object]:
    """Inspect local toolchain availability and free disk space."""
    check_path = target_path or Path.cwd()
    usage = shutil.disk_usage(check_path)
    return {
        "os": platform.platform(),
        "python": platform.python_version(),
        "git_available": shutil.which("git") is not None,
        "docker_available": shutil.which("docker") is not None,
        "free_disk_gb": round(usage.free / (1024**3), 2),
        "checked_path": str(check_path),
    }
