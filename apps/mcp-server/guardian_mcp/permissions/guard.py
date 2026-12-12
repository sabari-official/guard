"""Client-side allowlist and project_id pre-checks for guardian-mcp."""

from __future__ import annotations

from guardian_mcp.schemas.protocol import McpServerError
from guardian_mcp.tools.catalog import ALLOWED_TOOL_NAMES


def validate_tool_call_envelope(
    *,
    tool_name: str,
    arguments: dict[str, object],
    default_project_id: str | None,
) -> tuple[str, dict[str, object]]:
    """Verify tool name is read-only allowlisted and split project_id cleanly."""
    if tool_name not in ALLOWED_TOOL_NAMES:
        raise McpServerError(
            f"Tool '{tool_name}' is not permitted on the read-only Guardian MCP server.",
        )

    cleaned_args = dict(arguments)
    raw_pid = cleaned_args.pop("project_id", default_project_id)
    if not isinstance(raw_pid, str) or not raw_pid.strip():
        raise McpServerError(
            "project_id is required (pass arguments.project_id or GUARDIAN_PROJECT_ID).",
        )
    return raw_pid.strip(), cleaned_args
