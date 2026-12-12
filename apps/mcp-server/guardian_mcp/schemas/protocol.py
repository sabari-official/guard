"""Validated loopback connection & MCP JSON-RPC protocol types."""

from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import urlparse

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


class McpServerError(Exception):
    """Error raised when MCP connection or tool policy checks fail."""


@dataclass(frozen=True, slots=True)
class McpConnectionConfig:
    """Loopback backend connection settings for guardian-mcp."""

    base_url: str
    auth_token: str | None
    default_project_id: str | None
    client_id: str


def resolve_mcp_connection(
    *,
    base_url: str | None = None,
    token: str | None = None,
    project_id: str | None = None,
    client_id: str | None = None,
) -> McpConnectionConfig:
    raw_url = base_url or os.environ.get("GUARDIAN_API_BASE_URL") or "http://127.0.0.1:8765"
    parsed = urlparse(raw_url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "http" or host not in _LOOPBACK_HOSTS:
        raise McpServerError("guardian-mcp only allows http:// loopback backend URLs.")

    return McpConnectionConfig(
        base_url=f"{parsed.scheme}://{parsed.netloc}",
        auth_token=token or os.environ.get("GUARDIAN_API_AUTH_TOKEN"),
        default_project_id=project_id or os.environ.get("GUARDIAN_PROJECT_ID"),
        client_id=client_id or os.environ.get("GUARDIAN_MCP_CLIENT_ID") or "ide-stdio",
    )
