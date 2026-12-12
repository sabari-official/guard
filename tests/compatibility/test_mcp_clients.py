"""Compatibility & permission integration tests for IDE MCP clients and scopes (VAL-006)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from guardian.application import create_app
from guardian.core.config import GuardianSettings
from guardian.core.security import generate_launch_token
from guardian.infrastructure.database.migrations import run_migrations_upgrade
from pydantic import SecretStr


def _setup_app(tmp_path: Path) -> tuple[TestClient, dict[str, str], str]:
    db_file = tmp_path / "mcp_compat.sqlite3"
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
    headers = {"Authorization": f"Bearer {token}", "X-Correlation-ID": "mcp-val-006"}
    client = TestClient(app)

    proj_dir = tmp_path / "proj"
    proj_dir.mkdir()
    (proj_dir / "pyproject.toml").write_text("[project]\nname='mcpdemo'\n", encoding="utf-8")

    with client:
        res = client.post("/api/v1/projects", json={"root_path": str(proj_dir)}, headers=headers)
        assert res.status_code == 201
        return client, headers, res.json()["id"]


@pytest.mark.api
def test_mcp_disabled_by_default_scopes_rate_limit_and_audit(tmp_path: Path) -> None:
    client, headers, project_id = _setup_app(tmp_path)
    with client:
        # 1. MCP is disabled by default -> denied (403) and audited.
        denied = client.post(
            "/api/v1/integrations/mcp/invoke",
            json={
                "project_id": project_id,
                "tool_name": "guardian.get_project_health",
                "client_id": "cursor",
            },
            headers=headers,
        )
        assert denied.status_code == 403
        assert denied.json()["code"] == "PERMISSION_DENIED"

        # 2. Opt-in MCP with health=True, pending_diffs=False (default).
        ctrl = client.patch(
            f"/api/v1/projects/{project_id}/controls",
            json={
                "mcp": {
                    "mcp_enabled": True,
                    "scopes": {
                        "health": True,
                        "incidents": True,
                        "evidence": True,
                        "diagnosis": False,
                        "pending_diffs": False,
                    },
                }
            },
            headers=headers,
        )
        assert ctrl.status_code == 200

        # Authorized scope succeeds.
        ok = client.post(
            "/api/v1/integrations/mcp/invoke",
            json={
                "project_id": project_id,
                "tool_name": "guardian.get_project_health",
                "client_id": "vscode",
            },
            headers=headers,
        )
        assert ok.status_code == 200
        assert ok.json()["scope_used"] == "health"

        # Disabled scope ('pending_diffs') rejected cleanly.
        scope_denied = client.post(
            "/api/v1/integrations/mcp/invoke",
            json={
                "project_id": project_id,
                "tool_name": "guardian.get_proposed_fixes",
                "client_id": "vscode",
            },
            headers=headers,
        )
        assert scope_denied.status_code == 403

        # Audit log records both denial and invocation cleanly.
        audit = client.get("/api/v1/audit?limit=20", headers=headers).json()
        actions = {row["action"] for row in audit}
        assert "mcp.tool.denied" in actions
        assert "mcp.tool.invoked" in actions


@pytest.mark.api
def test_ide_compatibility_matrix_and_secret_free_config_snippets(tmp_path: Path) -> None:
    client, headers, project_id = _setup_app(tmp_path)
    with client:
        clients = client.get("/api/v1/integrations/ide-clients", headers=headers)
        assert clients.status_code == 200
        ids = {c["client_id"] for c in clients.json()}
        assert ids == {"vscode", "cursor", "antigravity", "claude-code", "opencode"}

        for cid in ("vscode", "cursor", "antigravity", "claude-code", "opencode"):
            snippet = client.get(
                f"/api/v1/projects/{project_id}/integrations/ide-config?client_id={cid}",
                headers=headers,
            )
            assert snippet.status_code == 200
            body = snippet.json()
            assert body["mcp_enabled_for_project"] is False
            parsed = json.loads(body["config_json"])
            root_key = "servers" if cid == "vscode" else "mcpServers"
            assert "guardian" in parsed[root_key]
            assert "guardian_mcp.server" in parsed[root_key]["guardian"]["args"]
            # Auth tokens or API keys must NEVER appear in generated IDE snippets.
            assert "GUARDIAN_API_AUTH_TOKEN" not in body["config_json"]
