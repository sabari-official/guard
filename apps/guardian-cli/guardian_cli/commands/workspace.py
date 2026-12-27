"""Complete loopback HTTP API command helpers for Guard CLI."""

from __future__ import annotations

from typing import cast

import httpx

from guardian_cli.config.settings import CliConnectionConfig
from guardian_cli.errors import GuardianCliError


def _require_auth(conn: CliConnectionConfig) -> dict[str, str]:
    if not conn.auth_token:
        raise GuardianCliError(
            "GUARDIAN_API_AUTH_TOKEN or --token is required for authenticated endpoints."
        )
    return {"Authorization": f"Bearer {conn.auth_token}"}


def api_request(
    conn: CliConnectionConfig,
    method: str,
    path: str,
    *,
    params: dict[str, object] | None = None,
    json_body: dict[str, object] | None = None,
    require_auth: bool = True,
    timeout: float = 15.0,
) -> object:
    """Execute a bounded loopback HTTP call against the running Guardian backend."""
    headers = _require_auth(conn) if require_auth else {}
    clean_params: dict[str, str | int] | None = None
    if params:
        clean_params = {
            k: v for k, v in params.items() if isinstance(v, (str, int)) and str(v) != ""
        }
    try:
        with httpx.Client(base_url=conn.base_url, timeout=timeout) as client:
            resp = client.request(
                method,
                path,
                params=clean_params,
                json=json_body,
                headers=headers,
            )
            if resp.status_code >= 400:
                detail = resp.text
                try:
                    payload = resp.json()
                    if isinstance(payload, dict) and payload.get("message"):
                        detail = str(payload["message"])
                except ValueError:
                    pass
                raise GuardianCliError(f"API {method} {path} failed ({resp.status_code}): {detail}")
            return resp.json()
    except httpx.HTTPError as exc:
        raise GuardianCliError(
            f"Failed reaching Guardian backend at {conn.base_url}: {exc}"
        ) from exc


def _as_dict(val: object) -> dict[str, object]:
    return cast(dict[str, object], val) if isinstance(val, dict) else {}


def _as_list(val: object) -> list[dict[str, object]]:
    if not isinstance(val, list):
        return []
    return [cast(dict[str, object], item) for item in val if isinstance(item, dict)]


# --- Projects ---
def list_projects(conn: CliConnectionConfig) -> list[dict[str, object]]:
    return _as_list(api_request(conn, "GET", "/api/v1/projects"))


def get_project_dashboard(conn: CliConnectionConfig, project_id: str) -> dict[str, object]:
    return _as_dict(api_request(conn, "GET", f"/api/v1/projects/{project_id}/dashboard"))


def register_project(
    conn: CliConnectionConfig,
    *,
    root_path: str,
    name: str | None = None,
) -> dict[str, object]:
    body: dict[str, object] = {"root_path": root_path}
    if name:
        body["name"] = name
    return _as_dict(api_request(conn, "POST", "/api/v1/projects", json_body=body))


def discover_project(conn: CliConnectionConfig, project_id: str) -> dict[str, object]:
    return _as_dict(api_request(conn, "POST", f"/api/v1/projects/{project_id}/discover"))


def check_project_now(
    conn: CliConnectionConfig,
    project_id: str,
    *,
    force: bool = True,
) -> dict[str, object]:
    return _as_dict(
        api_request(
            conn,
            "POST",
            f"/api/v1/projects/{project_id}/monitoring/check",
            params={"force": "true" if force else "false"},
        )
    )


# --- Monitoring ---
def list_resources(conn: CliConnectionConfig, project_id: str) -> list[dict[str, object]]:
    return _as_list(api_request(conn, "GET", f"/api/v1/projects/{project_id}/monitoring/resources"))


def list_traces(
    conn: CliConnectionConfig,
    project_id: str,
    *,
    limit: int = 15,
) -> list[dict[str, object]]:
    return _as_list(
        api_request(
            conn,
            "GET",
            f"/api/v1/projects/{project_id}/monitoring/traces",
            params={"limit": limit},
        )
    )


# --- Incidents & Diagnosis ---
def list_incidents(
    conn: CliConnectionConfig,
    *,
    project_id: str | None = None,
    status: str | None = None,
    limit: int = 25,
) -> list[dict[str, object]]:
    params: dict[str, object] = {"limit": limit}
    if project_id:
        params["project_id"] = project_id
    if status:
        params["status"] = status
    return _as_list(api_request(conn, "GET", "/api/v1/incidents", params=params))


def get_incident_detail(conn: CliConnectionConfig, incident_id: str) -> dict[str, object]:
    return _as_dict(api_request(conn, "GET", f"/api/v1/incidents/{incident_id}"))


def get_incident_timeline(conn: CliConnectionConfig, incident_id: str) -> dict[str, object]:
    return _as_dict(api_request(conn, "GET", f"/api/v1/incidents/{incident_id}/timeline"))


def analyze_incident(
    conn: CliConnectionConfig,
    incident_id: str,
    *,
    force_refresh: bool = False,
) -> dict[str, object]:
    return _as_dict(
        api_request(
            conn,
            "POST",
            f"/api/v1/incidents/{incident_id}/analyze",
            json_body={"force_refresh": force_refresh},
        )
    )


def orchestrate_incident(conn: CliConnectionConfig, incident_id: str) -> dict[str, object]:
    return _as_dict(
        api_request(
            conn,
            "POST",
            f"/api/v1/incidents/{incident_id}/orchestrate",
            json_body={"topology": "four_role_sequential", "auto_create_repair": True},
            timeout=60.0,
        )
    )


# --- Sandbox & Verification ---
def get_docker_status(conn: CliConnectionConfig) -> dict[str, object]:
    return _as_dict(api_request(conn, "GET", "/api/v1/sandbox/docker/status"))


def prepare_sandbox(conn: CliConnectionConfig, project_id: str) -> dict[str, object]:
    return _as_dict(
        api_request(conn, "POST", f"/api/v1/projects/{project_id}/sandbox/prepare", timeout=60.0)
    )


def run_sandbox_smoke(conn: CliConnectionConfig, project_id: str) -> dict[str, object]:
    return _as_dict(
        api_request(
            conn, "POST", f"/api/v1/projects/{project_id}/sandbox/harness-test", timeout=45.0
        )
    )


def run_sandbox_verify(
    conn: CliConnectionConfig,
    project_id: str,
    *,
    command: str | None = None,
) -> dict[str, object]:
    body: dict[str, object] = {}
    if command:
        body["command"] = command
    return _as_dict(
        api_request(
            conn,
            "POST",
            f"/api/v1/projects/{project_id}/verify",
            json_body=body,
            timeout=90.0,
        )
    )


def list_verification_runs(
    conn: CliConnectionConfig,
    project_id: str,
    *,
    limit: int = 20,
) -> list[dict[str, object]]:
    return _as_list(
        api_request(
            conn,
            "GET",
            f"/api/v1/projects/{project_id}/verification",
            params={"limit": limit},
        )
    )


# --- Repairs & Recovery ---
def list_repairs(conn: CliConnectionConfig, project_id: str) -> list[dict[str, object]]:
    return _as_list(api_request(conn, "GET", f"/api/v1/projects/{project_id}/repairs"))


def get_repair_detail(conn: CliConnectionConfig, repair_id: str) -> dict[str, object]:
    return _as_dict(api_request(conn, "GET", f"/api/v1/repairs/{repair_id}"))


def approve_repair(
    conn: CliConnectionConfig,
    repair_id: str,
    *,
    patch_sha256: str,
    versioning_mode: str | None = None,
    reason: str | None = None,
) -> dict[str, object]:
    body: dict[str, object] = {"patch_sha256": patch_sha256}
    if versioning_mode:
        body["versioning_mode"] = versioning_mode
    if reason:
        body["reason"] = reason
    return _as_dict(
        api_request(conn, "POST", f"/api/v1/repairs/{repair_id}/approve", json_body=body)
    )


def reject_repair(
    conn: CliConnectionConfig,
    repair_id: str,
    *,
    reason: str | None = None,
) -> dict[str, object]:
    body: dict[str, object] = {"reason": reason} if reason else {}
    return _as_dict(
        api_request(conn, "POST", f"/api/v1/repairs/{repair_id}/reject", json_body=body)
    )


def rollback_repair(
    conn: CliConnectionConfig,
    repair_id: str,
    *,
    reason: str | None = None,
) -> dict[str, object]:
    body: dict[str, object] = {"reason": reason} if reason else {}
    return _as_dict(
        api_request(conn, "POST", f"/api/v1/repairs/{repair_id}/rollback", json_body=body)
    )


# --- Git Version Control ---
def get_git_overview(
    conn: CliConnectionConfig,
    project_id: str,
    *,
    limit: int = 25,
) -> dict[str, object]:
    return _as_dict(
        api_request(
            conn,
            "GET",
            f"/api/v1/projects/{project_id}/git/overview",
            params={"limit": limit},
        )
    )


def get_git_diff(
    conn: CliConnectionConfig,
    project_id: str,
    *,
    commit_sha: str | None = None,
    file_path: str | None = None,
) -> dict[str, object]:
    params: dict[str, object] = {}
    if commit_sha:
        params["commit_sha"] = commit_sha
    if file_path:
        params["file_path"] = file_path
    return _as_dict(
        api_request(
            conn,
            "GET",
            f"/api/v1/projects/{project_id}/git/diff",
            params=params,
        )
    )


# --- IDE / MCP, Providers, Audit ---
def list_ide_clients(conn: CliConnectionConfig) -> list[dict[str, object]]:
    return _as_list(api_request(conn, "GET", "/api/v1/integrations/ide-clients"))


def get_mcp_status(conn: CliConnectionConfig) -> dict[str, object]:
    return _as_dict(api_request(conn, "GET", "/api/v1/integrations/mcp/status"))


def get_ide_config(
    conn: CliConnectionConfig,
    *,
    client_id: str,
    project_id: str | None = None,
) -> dict[str, object]:
    params: dict[str, object] = {"client_id": client_id}
    if project_id:
        params["project_id"] = project_id
    return _as_dict(api_request(conn, "GET", "/api/v1/integrations/ide-config", params=params))


def get_providers_status(conn: CliConnectionConfig) -> dict[str, object]:
    return _as_dict(api_request(conn, "GET", "/api/v1/providers"))


def list_audit_events(conn: CliConnectionConfig, *, limit: int = 20) -> list[dict[str, object]]:
    return _as_list(api_request(conn, "GET", "/api/v1/audit", params={"limit": limit}))
