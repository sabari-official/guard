"""Security tests for path confinement, symlink escape blocking, and root validation."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from guardian.core.exceptions import PermissionDeniedError, ValidationAppError
from guardian.core.permissions import resolve_confined_path, validate_project_root


@pytest.mark.security
def test_validate_project_root_rejects_home_and_drive_root(tmp_path: Path) -> None:
    with pytest.raises(PermissionDeniedError):
        validate_project_root(Path.home())

    with pytest.raises(PermissionDeniedError):
        validate_project_root(tmp_path.anchor)


@pytest.mark.security
def test_validate_project_root_rejects_missing_or_file(tmp_path: Path) -> None:
    with pytest.raises(ValidationAppError):
        validate_project_root(tmp_path / "does-not-exist")

    file_path = tmp_path / "file.txt"
    file_path.write_text("hi", encoding="utf-8")
    with pytest.raises(ValidationAppError):
        validate_project_root(file_path)


@pytest.mark.security
def test_resolve_confined_path_blocks_traversal_and_null_byte(tmp_path: Path) -> None:
    project_dir = tmp_path / "my-project"
    project_dir.mkdir()

    inside = resolve_confined_path(project_dir, "src/app.py")
    assert inside == (project_dir / "src" / "app.py").resolve()

    with pytest.raises(PermissionDeniedError):
        resolve_confined_path(project_dir, "../outside-secret.txt")

    with pytest.raises(PermissionDeniedError):
        resolve_confined_path(project_dir, "src\x00.py")


@pytest.mark.security
def test_resolve_confined_path_blocks_symlink_escape(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    secret = outside / "secret.txt"
    secret.write_text("TOP_SECRET", encoding="utf-8")

    project_dir = tmp_path / "project"
    project_dir.mkdir()
    escape_link = project_dir / "escape_link.txt"

    try:
        os.symlink(secret, escape_link)
    except OSError:
        pytest.skip("Symlink creation requires developer mode or elevated privilege on Windows.")

    with pytest.raises(PermissionDeniedError):
        resolve_confined_path(project_dir, "escape_link.txt")
