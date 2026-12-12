"""`guardian status` and `guardian incidents` / `observations` queries."""

from __future__ import annotations

import httpx

from guardian_cli.config.settings import CliConnectionConfig
from guardian_cli.errors import GuardianCliError


def fetch_status(conn: CliConnectionConfig) -> dict[str, object]:
    """Query backend /api/v1/health and optional authenticated dashboard summary."""
    try:
        with httpx.Client(base_url=conn.base_url, timeout=5.0) as client:
            health_res = client.get("/api/v1/health")
            health_res.raise_for_status()
            result: dict[str, object] = {"health": health_res.json()}

            if conn.auth_token:
                headers = {"Authorization": f"Bearer {conn.auth_token}"}
                dash_res = client.get("/api/v1/dashboard/summary", headers=headers)
                if dash_res.status_code == 200:
                    result["dashboard"] = dash_res.json()
            return result
    except httpx.HTTPError as exc:
        raise GuardianCliError(
            f"Failed reaching Guardian backend at {conn.base_url}: {exc}"
        ) from exc


def fetch_observations(
    conn: CliConnectionConfig,
    *,
    project_id: str,
    limit: int = 20,
) -> list[dict[str, object]]:
    """Fetch recent redacted observations for a project."""
    if not conn.auth_token:
        raise GuardianCliError(
            "GUARDIAN_API_AUTH_TOKEN or --token is required for project queries."
        )
    try:
        with httpx.Client(base_url=conn.base_url, timeout=5.0) as client:
            res = client.get(
                f"/api/v1/projects/{project_id}/monitoring/observations",
                params={"limit": limit},
                headers={"Authorization": f"Bearer {conn.auth_token}"},
            )
            res.raise_for_status()
            data = res.json()
            return list(data) if isinstance(data, list) else []
    except httpx.HTTPError as exc:
        raise GuardianCliError(f"Failed fetching observations: {exc}") from exc
