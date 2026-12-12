"""Tests for repair risk engine, protected paths, blast-radius caps, and 3-way auto-rebase."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from guardian.application import create_app
from guardian.core.config import GuardianSettings
from guardian.core.security import generate_launch_token
from guardian.infrastructure.database.migrations import run_migrations_upgrade
from pydantic import SecretStr


def _setup_project_incident(
    tmp_path: Path,
    *,
    max_lines: int = 150,
) -> tuple[TestClient, dict[str, str], str, str, Path]:
    db_file = tmp_path / "repair_policy.sqlite3"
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
    headers = {"Authorization": f"Bearer {token}", "X-Correlation-ID": "rep-pol-1"}
    client = TestClient(app)

    proj_dir = tmp_path / "proj"
    proj_dir.mkdir()
    (proj_dir / "pyproject.toml").write_text("[project]\nname='rep'\n", encoding="utf-8")
    (proj_dir / "calc.py").write_text(
        "def header():\n    return 'h1'\n\n\ndef compute():\n    return 41\n",
        encoding="utf-8",
    )
    (proj_dir / "test_calc.py").write_text(
        "from calc import compute\nassert compute() == 42\n",
        encoding="utf-8",
    )
    (proj_dir / "logs").mkdir()
    (proj_dir / "logs" / "app.log").write_text("ERROR AssertionError\n", encoding="utf-8")

    py_exe = Path(sys.executable).as_posix()
    allow_cmd = f'"{py_exe}" test_calc.py'

    with client:
        p = client.post("/api/v1/projects", json={"root_path": str(proj_dir)}, headers=headers)
        assert p.status_code == 201
        project_id = p.json()["id"]

        c = client.patch(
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
                    "max_files_changed": 3,
                    "max_lines_changed": max_lines,
                    "max_auto_risk": "medium",
                    "network_mode": "none",
                    "auto_rebase_pending": True,
                },
            },
            headers=headers,
        )
        assert c.status_code == 200

        chk = client.post(
            f"/api/v1/projects/{project_id}/monitoring/check?force=true",
            headers=headers,
        )
        assert chk.status_code == 200
        inc = client.get(f"/api/v1/incidents?project_id={project_id}", headers=headers).json()
        assert len(inc) == 1
        return client, headers, project_id, inc[0]["id"], proj_dir


@pytest.mark.api
def test_repair_policy_unknown_risk_protected_paths_and_blast_radius(tmp_path: Path) -> None:
    client, headers, project_id, inc_id, _proj_dir = _setup_project_incident(tmp_path, max_lines=10)
    with client:
        # Protected Core File diff (.env*) blocked with 403 SANDBOX_DENIED.
        prot = client.post(
            f"/api/v1/projects/{project_id}/repairs",
            json={
                "incident_id": inc_id,
                "rationale": "Try modifying .env",
                "risk_class": "low",
                "diff_text": "--- a/.env.local\n+++ b/.env.local\n+SECRET=abc\n",
            },
            headers=headers,
        )
        assert prot.status_code == 403
        assert prot.json()["code"] == "SANDBOX_DENIED"

        # Oversized diff exceeding max_lines_changed blocked with 403 SANDBOX_DENIED.
        big_diff = "--- a/calc.py\n+++ b/calc.py\n" + "".join(f"+# line {i}\n" for i in range(14))
        oversized = client.post(
            f"/api/v1/projects/{project_id}/repairs",
            json={
                "incident_id": inc_id,
                "rationale": "Large refactor",
                "risk_class": "low",
                "diff_text": big_diff,
            },
            headers=headers,
        )
        assert oversized.status_code == 403

        # Unknown risk is treated as High risk -> recommend_only and cannot be applied.
        unknown = client.post(
            f"/api/v1/projects/{project_id}/repairs",
            json={
                "incident_id": inc_id,
                "rationale": "Ambiguous fix",
                "risk_class": "unknown",
                "diff_text": (
                    "--- a/calc.py\n+++ b/calc.py\n@@ -5,2 +5,2 @@\n def compute():\n"
                    "-    return 41\n+    return 42\n"
                ),
            },
            headers=headers,
        )
        assert unknown.status_code == 201
        u_body = unknown.json()
        assert u_body["repair"]["risk_class"] == "high"
        assert u_body["repair"]["status"] == "recommend_only"
        sha = u_body["latest_patch"]["patch_sha256"]

        blocked_apply = client.post(
            f"/api/v1/repairs/{u_body['repair']['id']}/approve",
            json={"patch_sha256": sha},
            headers=headers,
        )
        assert blocked_apply.status_code == 403


@pytest.mark.api
def test_silent_three_way_auto_rebase_and_conflict_detection(tmp_path: Path) -> None:
    client, headers, project_id, inc_id, proj_dir = _setup_project_incident(tmp_path)
    fix_diff = (
        "--- a/calc.py\n"
        "+++ b/calc.py\n"
        "@@ -4,3 +4,3 @@\n"
        " \n"
        " def compute():\n"
        "-    return 41\n"
        "+    return 42\n"
    )
    with client:
        created = client.post(
            f"/api/v1/projects/{project_id}/repairs",
            json={
                "incident_id": inc_id,
                "rationale": "Fix compute return value in sandbox",
                "risk_class": "low",
                "diff_text": fix_diff,
            },
            headers=headers,
        )
        assert created.status_code == 201
        detail = created.json()
        assert detail["repair"]["status"] == "awaiting_approval"
        repair_id = detail["repair"]["id"]
        orig_sha = detail["latest_patch"]["patch_sha256"]

        # Developer edits header() at top of calc.py while candidate fix awaits review.
        (proj_dir / "calc.py").write_text(
            "def header():\n    return 'h2'\n\n\ndef compute():\n    return 41\n",
            encoding="utf-8",
        )

        # Silent 3-way auto-rebase merges cleanly, re-verifies in sandbox, updates SHA-256!
        rebased = client.post(f"/api/v1/repairs/{repair_id}/rebase", headers=headers)
        assert rebased.status_code == 200
        rb = rebased.json()
        assert rb["rebased"] is True
        assert rb["conflict"] is False
        assert rb["verification_status"] == "passed"
        assert rb["new_patch_sha256"] != orig_sha
        # Original calc.py remains untouched ('return 41') during rebase & verification.
        assert "return 41" in (proj_dir / "calc.py").read_text(encoding="utf-8")

        # Now developer introduces a conflicting change on the exact same line -> rebase_conflict.
        (proj_dir / "calc.py").write_text(
            "def header():\n    return 'h2'\n\n\ndef compute():\n    return 99\n",
            encoding="utf-8",
        )
        conflict_res = client.post(f"/api/v1/repairs/{repair_id}/rebase", headers=headers)
        assert conflict_res.status_code == 200
        assert conflict_res.json()["conflict"] is True
        after_detail = client.get(f"/api/v1/repairs/{repair_id}", headers=headers).json()
        assert after_detail["repair"]["status"] == "rebase_conflict"
