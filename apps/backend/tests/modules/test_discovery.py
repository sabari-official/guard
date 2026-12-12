"""Read-only project stack, dependency, command, and workspace fingerprint discovery."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from guardian.modules.projects.application.discovery import discover_project_readonly


@pytest.mark.unit
def test_discover_project_readonly_detects_stacks_commands_and_git(tmp_path: Path) -> None:
    git_bin = shutil.which("git")
    assert git_bin is not None

    project = tmp_path / "sample-app"
    project.mkdir()
    (project / "pyproject.toml").write_text(
        "[project]\nname='sample'\n[tool.pytest.ini_options]\ntestpaths=['tests']\n[tool.ruff]\nline-length=100\n",
        encoding="utf-8",
    )
    (project / "package.json").write_text(
        json.dumps({"name": "web", "scripts": {"test": "vitest run", "build": "vite build"}}),
        encoding="utf-8",
    )
    logs_dir = project / "logs"
    logs_dir.mkdir()
    (logs_dir / "server.log").write_text("INFO started\n", encoding="utf-8")

    for git_args in (
        ["init"],
        ["config", "user.name", "Test User"],
        ["config", "user.email", "test@example.com"],
        ["add", "pyproject.toml"],
        ["commit", "-m", "init"],
    ):
        subprocess.run(  # noqa: S603
            [git_bin, *git_args],
            cwd=str(project),
            check=True,
            capture_output=True,
        )

    before_entries = sorted(p.name for p in project.iterdir())
    result = discover_project_readonly(project)
    after_entries = sorted(p.name for p in project.iterdir())

    # Discovery must never mutate or create files in the target project.
    assert before_entries == after_entries
    assert "python" in result.languages
    assert "node" in result.languages
    assert "pytest" in result.suggested_commands
    assert "ruff check ." in result.suggested_commands
    assert "npm run test" in result.suggested_commands
    assert "npm run build" in result.suggested_commands
    assert result.detected_log_paths == ["logs/server.log"]
    assert result.git is not None
    assert result.git.is_git_repo is True
    assert result.git.commit is not None
    assert result.git.is_dirty is True  # package.json & logs/server.log untracked
    assert len(result.fingerprint_sha256) == 64
