"""Pydantic schemas aligned with packages/contracts/json-schema/integrations.schema.json."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

IdeClientId = Literal["vscode", "cursor", "antigravity", "claude-code", "opencode"]
McpToolScope = Literal["health", "incidents", "evidence", "diagnosis", "pending_diffs"]


class IdeClientInfo(BaseModel):
    """Supported IDE / coding-agent MCP client compatibility entry."""

    client_id: IdeClientId
    display_name: str
    transport: str
    config_path_hint: str
    supported: bool


class McpToolInvokeRequest(BaseModel):
    """Policy-checked read-only MCP tool invocation request."""

    model_config = ConfigDict(extra="forbid")

    project_id: str = Field(min_length=1, max_length=64)
    tool_name: str = Field(min_length=1, max_length=80)
    arguments: dict[str, object] = Field(default_factory=dict)
    client_id: str = Field(default="mcp-client", min_length=1, max_length=64)


class McpToolInvokeResponse(BaseModel):
    """Policy-scoped, secret-redacted read-only MCP tool output."""

    tool_name: str
    project_id: str
    scope_used: McpToolScope
    data: dict[str, object]


class IdeConfigSnippetResponse(BaseModel):
    """1-click secret-free IDE MCP configuration snippet."""

    project_id: str
    client_id: IdeClientId
    display_name: str
    config_path_hint: str
    mcp_enabled_for_project: bool
    enabled_scopes: list[McpToolScope]
    config_json: str
