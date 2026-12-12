"""API & integration tests for Project Registry, Per-Project Controls, and Dashboards (GUA-020)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from guardian.application import create_app
from guardian.core.config import GuardianSettings
from guardian.core.exceptions import ErrorCode
from guardian.core.security import generate_launch_token
from guardian.infrastructure.database.migrations import run_migrations_upgrade
from pydantic import SecretStr


def _setup_client(tmp_path: Path) -> tuple[TestClient, dict[str, str]]:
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
    )
    app = create_app(settings=settings, enable_file_logging=False, auto_create_tables=False)
    headers = {"Authorization": f"Bearer {token}", "X-Correlation-ID": "proj-test-1"}
    return TestClient(app), headers


@pytest.mark.api
def test_project_registration_controls_dashboards_and_unregister(tmp_path: Path) -> None:
    project_dir = tmp_path / "demo-service"
    project_dir.mkdir()
    (project_dir / "pyproject.toml").write_text("[project]\nname='demo'\n", encoding="utf-8")

    client, headers = _setup_client(tmp_path)
    with client:
        # Unauthenticated requests fail closed.
        assert client.get("/api/v1/projects").status_code == 401
        assert client.get("/api/v1/dashboard/summary").status_code == 401

        # Register project.
        created = client.post(
            "/api/v1/projects",
            json={"root_path": str(project_dir), "stack_preset": "python-fastapi"},
            headers=headers,
        )
        assert created.status_code == 201
        proj = created.json()
        project_id = proj["id"]
        assert proj["name"] == "demo-service"
        assert proj["modes"]["monitoring_only"] is True
        assert proj["modes"]["fix_in_sandbox"] is False
        assert proj["mcp_enabled"] is False

        # Duplicate folder rejected with 409 Conflict.
        dup = client.post(
            "/api/v1/projects",
            json={"root_path": str(project_dir)},
            headers=headers,
        )
        assert dup.status_code == 409
        assert dup.json()["code"] == ErrorCode.CONFLICT

        # Incompatible mode combination (monitoring_only + fix_in_sandbox) rejected with 422.
        bad_modes = client.patch(
            f"/api/v1/projects/{project_id}/controls",
            json={
                "modes": {
                    "monitoring_only": True,
                    "ai_diagnosis": False,
                    "fix_in_sandbox": True,
                    "allow_safe_restart": False,
                }
            },
            headers=headers,
        )
        assert bad_modes.status_code == 422
        assert bad_modes.json()["code"] == ErrorCode.VALIDATION_ERROR

        # Valid controls update enabling Fix in Sandbox, AI Diagnosis, MCP, and Surgical Commit.
        updated_ctrl = client.patch(
            f"/api/v1/projects/{project_id}/controls",
            json={
                "modes": {
                    "monitoring_only": False,
                    "ai_diagnosis": True,
                    "fix_in_sandbox": True,
                    "allow_safe_restart": True,
                },
                "mcp": {
                    "mcp_enabled": True,
                    "scopes": {
                        "health": True,
                        "incidents": True,
                        "evidence": True,
                        "diagnosis": True,
                        "pending_diffs": False,
                    },
                },
                "versioning": {
                    "versioning_mode": "repair-branch",
                    "commit_prefix": "fix(guardian):",
                    "stabilization_minutes": 10,
                    "auto_rollback_if_safe": True,
                },
            },
            headers=headers,
        )
        assert updated_ctrl.status_code == 200
        ctrl_body = updated_ctrl.json()
        assert ctrl_body["modes"]["monitoring_only"] is False
        assert ctrl_body["modes"]["fix_in_sandbox"] is True
        assert ctrl_body["mcp"]["mcp_enabled"] is True
        assert ctrl_body["versioning"]["versioning_mode"] == "repair-branch"

        # Common Dashboard summary reflects counts accurately.
        common_dash = client.get("/api/v1/dashboard/summary", headers=headers)
        assert common_dash.status_code == 200
        dash = common_dash.json()
        assert dash["total_projects"] == 1
        assert dash["active_projects"] == 1
        assert dash["sandbox_enabled_projects"] == 1
        assert dash["mcp_enabled_projects"] == 1

        # Per-Project Dashboard returns project + controls + latest snapshot.
        proj_dash = client.get(f"/api/v1/projects/{project_id}/dashboard", headers=headers)
        assert proj_dash.status_code == 200
        proj_dash_body = proj_dash.json()
        assert proj_dash_body["project"]["id"] == project_id
        assert proj_dash_body["latest_snapshot_id"] is not None

        # Refresh discovery works non-destructively.
        rediscover = client.post(f"/api/v1/projects/{project_id}/discover", headers=headers)
        assert rediscover.status_code == 200

        # Unregister removes from Guardian without deleting files on disk.
        deleted = client.delete(f"/api/v1/projects/{project_id}", headers=headers)
        assert deleted.status_code == 204
        assert (project_dir / "pyproject.toml").exists()
        assert client.get(f"/api/v1/projects/{project_id}", headers=headers).status_code == 404
