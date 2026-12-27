"""Tests for guardian CLI (`doctor`, `run`, `backup`, and loopback validation)."""

from __future__ import annotations

import json
import sqlite3
import sys
import zipfile
from pathlib import Path

import pytest
from guardian_cli.commands.backup import create_local_backup, restore_local_backup
from guardian_cli.commands.run_cmd import execute_wrapped_command
from guardian_cli.config.settings import resolve_cli_connection
from guardian_cli.errors import GuardianCliError
from guardian_cli.main import main
from guardian_cli.output.formatters import REDACTED


def test_cli_doctor_json(capsys: pytest.CaptureFixture[str]) -> None:
    rc = main(["--json", "doctor"])
    assert rc == 0
    captured = json.loads(capsys.readouterr().out)
    assert "python" in captured
    assert "free_disk_gb" in captured


def test_cli_run_captures_exit_code_and_redacts_secrets() -> None:
    res = execute_wrapped_command(
        [
            sys.executable,
            "-c",
            "import sys; print('Bearer secret_token_value_12345'); sys.exit(3)",
        ]
    )
    assert res.exit_code == 3
    assert "secret_token_value_12345" not in res.output_tail
    assert REDACTED in res.output_tail


def test_cli_rejects_non_loopback_base_url() -> None:
    with pytest.raises(GuardianCliError):
        resolve_cli_connection(base_url="https://example.com")


def test_cli_backup_and_restore_sqlite_and_artifacts(tmp_path: Path) -> None:
    data_dir = tmp_path / "guardian-data"
    (data_dir / "database").mkdir(parents=True)
    (data_dir / "logs").mkdir(parents=True)
    (data_dir / "diagnostics").mkdir(parents=True)
    db_path = data_dir / "database" / "guardian.sqlite3"
    conn = sqlite3.connect(str(db_path))
    conn.execute("CREATE TABLE demo (id INTEGER PRIMARY KEY)")
    conn.execute("INSERT INTO demo (id) VALUES (42)")
    conn.commit()
    conn.close()
    (data_dir / "logs" / "guardian.log").write_text("ok\n", encoding="utf-8")
    (data_dir / "diagnostics" / "bundle.zip").write_bytes(b"zipbytes")
    # Secret-like files must never be archived into backups.
    (data_dir / "logs" / "api_secret.txt").write_text("must-not-backup", encoding="utf-8")

    out_zip = tmp_path / "backups" / "guardian-backup.zip"
    create_local_backup(data_dir=data_dir, output_zip=out_zip)
    assert out_zip.exists()

    with zipfile.ZipFile(out_zip, "r") as zf:
        names = set(zf.namelist())
        assert "database/guardian.sqlite3" in names
        assert "logs/guardian.log" in names
        assert "diagnostics/bundle.zip" in names
        assert "manifest.json" in names
        assert "logs/api_secret.txt" not in names

    restored_dir = tmp_path / "restored-data"
    restore_local_backup(archive_zip=out_zip, target_data_dir=restored_dir)
    r_conn = sqlite3.connect(str(restored_dir / "database" / "guardian.sqlite3"))
    rows = r_conn.execute("SELECT id FROM demo").fetchall()
    r_conn.close()
    assert rows == [(42,)]
    assert (restored_dir / "diagnostics" / "bundle.zip").read_bytes() == b"zipbytes"

    # Refuses overwrite without --overwrite flag.
    with pytest.raises(GuardianCliError):
        restore_local_backup(archive_zip=out_zip, target_data_dir=restored_dir, overwrite=False)

    # With overwrite=True, creates .pre-restore.bak safety copy.
    restore_local_backup(archive_zip=out_zip, target_data_dir=restored_dir, overwrite=True)
    assert (restored_dir / "database" / "guardian.sqlite3.pre-restore.bak").is_file()


def test_cli_restore_blocks_zip_path_traversal(tmp_path: Path) -> None:
    malicious_zip = tmp_path / "evil.zip"
    with zipfile.ZipFile(malicious_zip, "w") as zf:
        zf.writestr("../../outside.txt", "pwned")

    with pytest.raises(GuardianCliError):
        restore_local_backup(archive_zip=malicious_zip, target_data_dir=tmp_path / "clean")


def test_cli_branding_version_and_extended_commands(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import httpx

    rc = main(["version"])
    assert rc == 0
    out_ver = capsys.readouterr().out
    assert "Guard · Code-Guardian CLI" in out_ver
    assert "guard" in out_ver

    seen_calls: list[tuple[str, str]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        seen_calls.append((request.method, str(request.url.path)))
        if request.url.path == "/api/v1/projects":
            return httpx.Response(
                200,
                json=[
                    {
                        "id": "proj-1",
                        "name": "Demo",
                        "status": "active",
                        "stack_preset": "python-fastapi",
                        "root_path": "D:/Demo",
                    }
                ],
            )
        if request.url.path == "/api/v1/projects/proj-1/git/overview":
            return httpx.Response(
                200,
                json={
                    "branch": "main",
                    "head_commit": "abc1234",
                    "is_dirty": True,
                    "tags": ["v0.1.0"],
                    "changed_files": [
                        {"status": "modified", "path": "app.py", "additions": 2, "deletions": 1}
                    ],
                    "commits": [
                        {
                            "short_sha": "abc1234",
                            "author_name": "Dev",
                            "files_changed": 1,
                            "insertions": 2,
                            "deletions": 1,
                            "subject": "fix bug",
                        }
                    ],
                },
            )
        if request.url.path == "/api/v1/integrations/ide-config":
            return httpx.Response(
                200,
                json={
                    "scope_mode": "common",
                    "display_name": "Antigravity IDE",
                    "config_path_hint": "~/.gemini/antigravity/mcp_config.json",
                    "config_json": '{"mcpServers":{"guardian":{"command":"python"}}}',
                },
            )
        return httpx.Response(200, json=[])

    transport = httpx.MockTransport(_handler)
    real_client = httpx.Client

    def _patched_client(*args: object, **kwargs: object) -> httpx.Client:
        kwargs["transport"] = transport
        return real_client(**kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(httpx, "Client", _patched_client)

    assert main(["--token", "tok", "projects", "list"]) == 0
    proj_out = capsys.readouterr().out
    assert "Guard · Code-Guardian CLI" in proj_out
    assert "Demo" in proj_out

    assert main(["--no-banner", "--token", "tok", "git", "status", "--project-id", "proj-1"]) == 0
    git_out = capsys.readouterr().out
    assert "Guard · Code-Guardian CLI" not in git_out
    assert "app.py" in git_out

    assert main(["--json", "--token", "tok", "mcp", "config", "--client", "antigravity"]) == 0
    mcp_json = json.loads(capsys.readouterr().out)
    assert mcp_json["scope_mode"] == "common"
    assert ("GET", "/api/v1/projects") in seen_calls
    assert ("GET", "/api/v1/projects/proj-1/git/overview") in seen_calls
    assert ("GET", "/api/v1/integrations/ide-config") in seen_calls


def test_cli_interactive_shell_hero_banner_and_slash_controls(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inputs = iter(["/help", "/doctor", "/exit"])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(inputs))

    rc = main(["--base-url", "http://127.0.0.1:59999"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Guard · Code-Guardian CLI" in out
    assert "Interactive Slash Controls:" in out
    assert "free_disk_gb" in out
    assert "Goodbye from Guard CLI." in out
