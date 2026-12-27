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


class McpProjectStatusItem(BaseModel):
    """Per-project MCP opt-in status and enabled read-only scopes."""

    project_id: str
    project_name: str
    root_path: str
    mcp_enabled: bool
    enabled_scopes: list[McpToolScope]


class McpToolInfo(BaseModel):
    """Enumerated read-only MCP tool descriptor."""

    name: str
    scope: McpToolScope
    description: str


class CommonIdeConfigResponse(BaseModel):
    """Common (multi-project) or project-scoped secret-free IDE MCP config snippet."""

    scope_mode: Literal["common", "project"]
    project_id: str | None
    client_id: IdeClientId
    display_name: str
    transport: str
    config_path_hint: str
    config_json: str
    opted_in_project_count: int
    total_project_count: int
    projects: list[McpProjectStatusItem]


class McpGatewayStatusResponse(BaseModel):
    """Common IDE & MCP gateway status showing supported clients, tools, and project opt-ins."""

    gateway_ready: bool
    transport: str
    readonly_tools: list[McpToolInfo]
    projects: list[McpProjectStatusItem]
    clients: list[IdeClientInfo]
    opted_in_project_count: int
    total_project_count: int
