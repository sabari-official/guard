"""MCP resources mapping guardian:// URIs onto policy-enforced gateway calls."""

from __future__ import annotations

import re

from guardian_mcp.schemas.protocol import McpServerError

_HEALTH_URI_RE = re.compile(r"^guardian://project/([^/]+)/health$")
_INCIDENTS_URI_RE = re.compile(r"^guardian://project/([^/]+)/incidents$")


def list_resources(default_project_id: str | None) -> list[dict[str, str]]:
    if not default_project_id:
        return []
    return [
        {
            "uri": f"guardian://project/{default_project_id}/health",
            "name": "Guardian Project Health",
            "mimeType": "application/json",
        },
        {
            "uri": f"guardian://project/{default_project_id}/incidents",
            "name": "Guardian Project Incidents",
            "mimeType": "application/json",
        },
    ]


def resolve_resource_to_tool(uri: str) -> tuple[str, str]:
    """Translate resource URI into (project_id, tool_name) routed through backend policy."""
    m_health = _HEALTH_URI_RE.match(uri.strip())
    if m_health:
        return m_health.group(1), "guardian.get_project_health"
    m_inc = _INCIDENTS_URI_RE.match(uri.strip())
    if m_inc:
        return m_inc.group(1), "guardian.get_active_incidents"
    raise McpServerError(f"Unknown Guardian MCP resource URI: {uri}")
