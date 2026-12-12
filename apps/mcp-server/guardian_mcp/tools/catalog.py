"""Read-only Guardian MCP tool catalog aligned with INTEGRATION_ARCHITECTURE.md."""

from __future__ import annotations

MCP_TOOLS: list[dict[str, object]] = [
    {
        "name": "guardian.get_project_health",
        "description": "Read Guardian self-health and project monitored resources (scope: health).",
        "inputSchema": {
            "type": "object",
            "properties": {"project_id": {"type": "string"}},
            "additionalProperties": False,
        },
    },
    {
        "name": "guardian.inspect_git_changes",
        "description": "Read local Git branch, commit, and dirty files (scope: health).",
        "inputSchema": {
            "type": "object",
            "properties": {"project_id": {"type": "string"}},
            "additionalProperties": False,
        },
    },
    {
        "name": "guardian.get_active_incidents",
        "description": "List correlated incidents for this project (scope: incidents).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "guardian.get_incident_details",
        "description": "Get incident metadata without write capabilities (scope: incidents).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "incident_id": {"type": "string"},
            },
            "required": ["incident_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "guardian.get_incident_evidence",
        "description": "Get redacted immutable Observed Facts for an incident (scope: evidence).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "incident_id": {"type": "string"},
            },
            "required": ["incident_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "guardian.get_diagnosis",
        "description": "Get deterministic/AI diagnoses and reproduction plan (scope: diagnosis).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "incident_id": {"type": "string"},
            },
            "required": ["incident_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "guardian.get_test_results",
        "description": "List sandbox verification runs & skipped tests (scope: diagnosis).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "guardian.get_proposed_fixes",
        "description": "List pending candidate repairs & diff hashes (scope: pending_diffs).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "guardian.get_recovery_status",
        "description": "Read local Git versions & rollback history (scope: pending_diffs).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50},
            },
            "additionalProperties": False,
        },
    },
]

ALLOWED_TOOL_NAMES: frozenset[str] = frozenset(str(t["name"]) for t in MCP_TOOLS)
