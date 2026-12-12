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
