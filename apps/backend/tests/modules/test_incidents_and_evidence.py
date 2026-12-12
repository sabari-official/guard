"""Tests for deterministic Incident lifecycle, Evidence Ledger, Self-Health, and Audit API."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from guardian.application import create_app
from guardian.core.config import GuardianSettings
from guardian.core.redaction import REDACTED
from guardian.core.security import generate_launch_token
from guardian.infrastructure.database.migrations import run_migrations_upgrade
from pydantic import SecretStr


def _setup_client(tmp_path: Path) -> tuple[TestClient, dict[str, str], GuardianSettings]:
    db_file = tmp_path / "guardian.sqlite3"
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
        ai_enabled=False,
        paid_providers_allowed=False,
    )
    app = create_app(settings=settings, enable_file_logging=False, auto_create_tables=False)
    headers = {"Authorization": f"Bearer {token}", "X-Correlation-ID": "inc-test-1"}
    return TestClient(app), headers, settings


@pytest.mark.api
def test_anti_flap_deduplication_redacted_evidence_and_transitions(tmp_path: Path) -> None:
    project_dir = tmp_path / "inc-proj"
    project_dir.mkdir()
    (project_dir / "pyproject.toml").write_text("[project]\nname='inc'\n", encoding="utf-8")
    logs_dir = project_dir / "logs"
    logs_dir.mkdir()
    log_file = logs_dir / "app.log"
    log_file.write_text("INFO startup ok\n", encoding="utf-8")

    client, headers, settings = _setup_client(tmp_path)
    assert settings.ai_enabled is False
    assert settings.paid_providers_allowed is False

    with client:
        create_res = client.post(
            "/api/v1/projects",
            json={"root_path": str(project_dir)},
            headers=headers,
        )
        assert create_res.status_code == 201
        project_id = create_res.json()["id"]

        # Configure log-only monitoring and anti_flap_failures=2.
        ctrl_res = client.patch(
            f"/api/v1/projects/{project_id}/controls",
            json={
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
                    "ram_pause_threshold_pct": 80,
                    "anti_flap_failures": 2,
                    "anti_flap_window_sec": 300,
                    "quiet_hours_enabled": False,
                },
            },
            headers=headers,
        )
        assert ctrl_res.status_code == 200

        # 1st error observation: below anti-flap threshold -> 0 incidents.
        log_file.write_text(
            "ERROR payment failed with Bearer secret_token_abc123\n",
            encoding="utf-8",
        )
        chk1 = client.post(
            f"/api/v1/projects/{project_id}/monitoring/check?force=true",
            headers=headers,
        )
        assert chk1.status_code == 200
        inc1 = client.get(f"/api/v1/incidents?project_id={project_id}", headers=headers)
        assert inc1.json() == []

        # 2nd error observation within window -> creates 1 detected incident + immutable evidence.
        log_file.write_text(
            "ERROR payment failed again with api_key=sk_live_verysecretvalue999\n",
            encoding="utf-8",
        )
        chk2 = client.post(
            f"/api/v1/projects/{project_id}/monitoring/check?force=true",
            headers=headers,
        )
        assert chk2.status_code == 200

        incidents = client.get(
            f"/api/v1/incidents?project_id={project_id}",
            headers=headers,
        ).json()
        assert len(incidents) == 1
        incident = incidents[0]
        assert incident["status"] == "detected"
        assert incident["severity"] == "medium"
        assert incident["occurrence_count"] == 1
        assert "sk_live_verysecretvalue999" not in incident["title"]

        # 3rd identical signal -> deduplicates into same incident & appends evidence.
        log_file.write_text(
            "ERROR third failure token Bearer another_secret_9876\n",
            encoding="utf-8",
        )
        chk3 = client.post(
            f"/api/v1/projects/{project_id}/monitoring/check?force=true",
            headers=headers,
        )
        assert chk3.status_code == 200

        detail_res = client.get(f"/api/v1/incidents/{incident['id']}", headers=headers)
        assert detail_res.status_code == 200
        detail = detail_res.json()
        assert detail["incident"]["occurrence_count"] == 2
        assert len(detail["evidence"]) == 2
        for ev in detail["evidence"]:
            assert ev["redacted"] is True
            assert len(ev["integrity_sha256"]) == 64
            assert "another_secret_9876" not in ev["content_text"]
            assert REDACTED in ev["content_text"]

        # Self-health reflects 1 active project and 1 open incident without AI.
        health_res = client.get("/api/v1/guardian/self-health", headers=headers)
        assert health_res.status_code == 200
        health = health_res.json()
        assert health["status"] == "healthy"
        assert health["database_ok"] is True
        assert health["active_projects"] == 1
        assert health["open_incidents"] == 1

        # Valid lifecycle transitions: detected -> triaged -> resolved.
        triaged = client.post(
            f"/api/v1/incidents/{incident['id']}/transition",
            json={"target_status": "triaged", "reason": "Confirmed by operator"},
            headers=headers,
        )
        assert triaged.status_code == 200
        assert triaged.json()["status"] == "triaged"

        resolved = client.post(
            f"/api/v1/incidents/{incident['id']}/transition",
            json={"target_status": "resolved", "reason": "Restarted local dependency"},
            headers=headers,
        )
        assert resolved.status_code == 200
        assert resolved.json()["status"] == "resolved"
        assert resolved.json()["resolved_at"] is not None

        # Invalid backward transition from terminal resolved state -> 409 CONFLICT.
        invalid = client.post(
            f"/api/v1/incidents/{incident['id']}/transition",
            json={"target_status": "detected"},
            headers=headers,
        )
        assert invalid.status_code == 409
        assert invalid.json()["code"] == "CONFLICT"

        # Audit log records incident detection and transitions.
        audit_res = client.get("/api/v1/audit?limit=25", headers=headers)
        assert audit_res.status_code == 200
        actions = {row["action"] for row in audit_res.json()}
        assert "incident.detected" in actions
        assert "incident.deduplicated" in actions
        assert "incident.status.transitioned" in actions
