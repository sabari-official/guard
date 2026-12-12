"""End-to-end test for hash-bound approval, local Git versioning modes, WIP preservation, and 1-click rollback."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from guardian.application import create_app
from guardian.core.config import GuardianSettings
from guardian.core.security import generate_launch_token
from guardian.infrastructure.database.migrations import run_migrations_upgrade
from pydantic import SecretStr


def _git(cwd: Path, *args: str) -> str:
    git_bin = shutil.which("git")
    assert git_bin is not None
    proc = subprocess.run(
        [git_bin, "-C", str(cwd), *args],
        capture_output=True,
        text=True,
        shell=False,
        check=True,
    )
    return proc.stdout.strip()


@pytest.mark.api
def test_e2e_surgical_commit_wip_preservation_and_one_click_rollback(tmp_path: Path) -> None:
    proj_dir = tmp_path / "git-proj"
    proj_dir.mkdir()
    _git(proj_dir, "init", "-b", "main")
    _git(proj_dir, "config", "user.name", "Solo Dev")
    _git(proj_dir, "config", "user.email", "dev@localhost")

    (proj_dir / "pyproject.toml").write_text("[project]\nname='e2e'\n", encoding="utf-8")
    (proj_dir / "calc.py").write_text("VALUE = 10\n", encoding="utf-8")
    (proj_dir / "notes.txt").write_text("initial\n", encoding="utf-8")
    (proj_dir / "test_calc.py").write_text(
        "from calc import VALUE\nassert VALUE == 20\n",
        encoding="utf-8",
    )
    _git(proj_dir, "add", ".")
    _git(proj_dir, "commit", "-m", "initial baseline")

    # Developer has unrelated uncommitted WIP in notes.txt!
    (proj_dir / "notes.txt").write_text("initial\nuncommitted developer wip\n", encoding="utf-8")
    (proj_dir / "logs").mkdir()
    (proj_dir / "logs" / "app.log").write_text("ERROR AssertionError VALUE != 20\n", encoding="utf-8")

    db_file = tmp_path / "e2e.sqlite3"
    db_url = f"sqlite:///{db_file.as_posix()}"
    run_migrations_upgrade(db_url, "head")
    token = generate_launch_token()
    settings = GuardianSettings(
        _env_file=None,
        app_env="test",
        require_auth=True,
        api_auth_token=SecretStr(token),
        database_url=db_url,
        data_dir=tmp_path / "guardian-data",
    )
    app = create_app(settings=settings, enable_file_logging=False, auto_create_tables=False)
    headers = {"Authorization": f"Bearer {token}", "X-Correlation-ID": "e2e-rep-1"}

    py_exe = Path(sys.executable).as_posix()
    allow_cmd = f'"{py_exe}" test_calc.py'

    with TestClient(app) as client:
        p = client.post("/api/v1/projects", json={"root_path": str(proj_dir)}, headers=headers)
        assert p.status_code == 201
        project_id = p.json()["id"]

        client.patch(
            f"/api/v1/projects/{project_id}/controls",
            json={
                "modes": {
                    "monitoring_only": False,
                    "ai_diagnosis": False,
                    "fix_in_sandbox": True,
                    "allow_safe_restart": False,
                },
                "monitors": {
                    "watch_processes": False,
                    "process_patterns": [],
                    "watch_ports": False,
                    "ports": [],
                    "watch_logs": True,
                    "log_paths": ["logs/app.log"],
                    "log_filter_regex": None,
                    "watch_http_health": False,
                    "health_urls": [],
                    "health_interval_sec": 30,
                    "watch_db_probe": False,
                    "watch_config_git_drift": False,
                    "watch_otlp": False,
                    "watch_resources": False,
                    "cpu_threshold_pct": 85,
                    "ram_threshold_mb": 2048,
                },
                "schedule": {
                    "activity_mode": "always-on",
                    "pause_on_battery": False,
                    "battery_threshold_pct": 25,
                    "pause_on_high_ram": False,
                    "ram_pause_threshold_pct": 98,
                    "anti_flap_failures": 1,
                    "anti_flap_window_sec": 300,
                    "quiet_hours_enabled": False,
                },
                "sandbox": {
                    "allowed_commands": [allow_cmd],
                    "verification_depth": "affected-module",
                    "strict_verification_gate": True,
                    "max_files_changed": 5,
                    "max_lines_changed": 150,
                    "max_auto_risk": "medium",
                    "network_mode": "none",
                    "auto_rebase_pending": True,
                },
            },
            headers=headers,
        )

        client.post(f"/api/v1/projects/{project_id}/monitoring/check?force=true", headers=headers)
        inc_id = client.get(f"/api/v1/incidents?project_id={project_id}", headers=headers).json()[0][
            "id"
        ]

        fix_diff = (
            "--- a/calc.py\n+++ b/calc.py\n@@ -1 +1 @@\n-VALUE = 10\n+VALUE = 20\n"
        )
        rep = client.post(
            f"/api/v1/projects/{project_id}/repairs",
            json={
                "incident_id": inc_id,
                "rationale": "Update VALUE to 20",
                "risk_class": "low",
                "diff_text": fix_diff,
            },
            headers=headers,
        ).json()
        repair_id = rep["repair"]["id"]
        sha = rep["latest_patch"]["patch_sha256"]
        assert rep["repair"]["status"] == "awaiting_approval"

        # Approve under default surgical-commit mode!
        applied = client.post(
            f"/api/v1/repairs/{repair_id}/approve",
            json={"patch_sha256": sha, "versioning_mode": "surgical-commit"},
            headers=headers,
        )
        assert applied.status_code == 200
        assert applied.json()["repair"]["status"] == "applied"
        assert (proj_dir / "calc.py").read_text(encoding="utf-8") == "VALUE = 20\n"
        # Unrelated developer WIP in notes.txt was NEVER overwritten or committed!
        assert (proj_dir / "notes.txt").read_text(
            encoding="utf-8"
        ) == "initial\nuncommitted developer wip\n"
        assert "notes.txt" in _git(proj_dir, "status", "--porcelain")

        versions = client.get(f"/api/v1/projects/{project_id}/versions", headers=headers).json()
        assert len(versions) == 1
        assert versions[0]["versioning_mode"] == "surgical-commit"
        assert versions[0]["git_commit_sha"] is not None
        assert versions[0]["git_tag"].startswith("guardian-recovery-")
        assert versions[0]["pushed_to_remote"] is False

        # 1-Click Undo / Rollback restores exact pre-apply bytes & preserves WIP!
        rolled_back = client.post(
            f"/api/v1/repairs/{repair_id}/rollback",
            json={"reason": "Verify byte-for-byte restore"},
            headers=headers,
        )
        assert rolled_back.status_code == 200
        assert rolled_back.json()["repair"]["status"] == "rolled_back"
        assert (proj_dir / "calc.py").read_text(encoding="utf-8") == "VALUE = 10\n"
        assert (proj_dir / "notes.txt").read_text(
            encoding="utf-8"
        ) == "initial\nuncommitted developer wip\n"
