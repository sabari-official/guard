"""Policy-enforced read-only MCP gateway, rate limiter, audit trail, and IDE snippets."""

from __future__ import annotations

import json
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal, cast

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from guardian.core.config import GuardianSettings
from guardian.core.exceptions import (
    ConflictError,
    PermissionDeniedError,
    QuotaExhaustedError,
    ValidationAppError,
)
from guardian.infrastructure.database.models import AuditEvent
from guardian.modules.diagnosis.application.service import DiagnosisService
from guardian.modules.guardian_health.application.service import GuardianHealthService
from guardian.modules.incidents.application.service import IncidentService
from guardian.modules.integrations.application.schemas import (
    CommonIdeConfigResponse,
    IdeClientId,
    IdeClientInfo,
    IdeConfigSnippetResponse,
    McpGatewayStatusResponse,
    McpProjectStatusItem,
    McpToolInfo,
    McpToolInvokeRequest,
    McpToolInvokeResponse,
    McpToolScope,
)
from guardian.modules.monitoring.application.service import MonitoringService
from guardian.modules.projects.application.service import ProjectService
from guardian.modules.recovery.application.service import RecoveryService
from guardian.modules.repair_planning.application.service import RepairPlanningService
from guardian.modules.verification.application.service import VerificationService

_IDE_CLIENTS: dict[IdeClientId, IdeClientInfo] = {
    "vscode": IdeClientInfo(
        client_id="vscode",
        display_name="VS Code",
        transport="stdio",
        config_path_hint=".vscode/mcp.json",
        supported=True,
    ),
    "cursor": IdeClientInfo(
        client_id="cursor",
        display_name="Cursor",
        transport="stdio",
        config_path_hint=".cursor/mcp.json",
        supported=True,
    ),
    "antigravity": IdeClientInfo(
        client_id="antigravity",
        display_name="Antigravity IDE",
        transport="stdio",
        config_path_hint="~/.gemini/antigravity/mcp_config.json",
        supported=True,
    ),
    "claude-code": IdeClientInfo(
        client_id="claude-code",
        display_name="Claude Code",
        transport="stdio",
        config_path_hint=".mcp.json",
        supported=True,
    ),
    "opencode": IdeClientInfo(
        client_id="opencode",
        display_name="OpenCode",
        transport="stdio",
        config_path_hint="opencode.json",
        supported=True,
    ),
}


class _LimitArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    limit: int = Field(default=20, ge=1, le=50)


class _IncidentArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    incident_id: str = Field(min_length=1, max_length=64)


class _EmptyArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


@dataclass(frozen=True, slots=True)
class ToolDefinition:
    """Explicitly enumerated read-only MCP tool descriptor."""

    name: str
    scope: McpToolScope
    args_model: type[BaseModel]
    description: str


READONLY_MCP_TOOLS: dict[str, ToolDefinition] = {
    "guardian.get_project_health": ToolDefinition(
        name="guardian.get_project_health",
        scope="health",
        args_model=_EmptyArgs,
        description="Read Guardian self-health and project monitored resources.",
    ),
    "guardian.inspect_git_changes": ToolDefinition(
        name="guardian.inspect_git_changes",
        scope="health",
        args_model=_EmptyArgs,
        description="Read read-only Git branch, HEAD commit, and dirty files.",
    ),
    "guardian.get_active_incidents": ToolDefinition(
        name="guardian.get_active_incidents",
        scope="incidents",
        args_model=_LimitArgs,
        description="List correlated incidents for this opted-in project.",
    ),
    "guardian.get_incident_details": ToolDefinition(
        name="guardian.get_incident_details",
        scope="incidents",
        args_model=_IncidentArgs,
        description="Read incident metadata without unauthorized write capabilities.",
    ),
    "guardian.get_incident_evidence": ToolDefinition(
        name="guardian.get_incident_evidence",
        scope="evidence",
        args_model=_IncidentArgs,
        description="Read redacted immutable Observed Facts linked to an incident.",
    ),
    "guardian.get_diagnosis": ToolDefinition(
        name="guardian.get_diagnosis",
        scope="diagnosis",
        args_model=_IncidentArgs,
        description="Read deterministic/AI diagnoses & reproduction plan for an incident.",
    ),
    "guardian.get_test_results": ToolDefinition(
        name="guardian.get_test_results",
        scope="diagnosis",
        args_model=_LimitArgs,
        description="Read isolated sandbox verification runs and skipped-test reasons.",
    ),
    "guardian.get_proposed_fixes": ToolDefinition(
        name="guardian.get_proposed_fixes",
        scope="pending_diffs",
        args_model=_LimitArgs,
        description="Read pending candidate repair diffs & risk classes (read-only).",
    ),
    "guardian.get_recovery_status": ToolDefinition(
        name="guardian.get_recovery_status",
        scope="pending_diffs",
        args_model=_LimitArgs,
        description="Read local Git version history & recovery snapshot records.",
    ),
}


class SlidingWindowRateLimiter:
    """Thread-safe per-(project_id, client_id) rate limiter."""

    def __init__(self, *, max_calls: int = 30, window_seconds: float = 60.0) -> None:
        self._max_calls = max_calls
        self._window = window_seconds
        self._buckets: dict[tuple[str, str], deque[float]] = {}
        self._lock = threading.Lock()

    def check_and_record(self, *, project_id: str, client_id: str) -> bool:
        now = time.monotonic()
        cutoff = now - self._window
        key = (project_id, client_id)
        with self._lock:
            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= self._max_calls:
                return False
            bucket.append(now)
            return True


_DEFAULT_RATE_LIMITER = SlidingWindowRateLimiter(max_calls=30, window_seconds=60.0)


class McpGatewayService:
    """Enforce per-project opt-in, scope checkboxes, rate limits, and audit logs."""

    def __init__(
        self,
        session: Session,
        *,
        settings: GuardianSettings,
        rate_limiter: SlidingWindowRateLimiter | None = None,
    ) -> None:
        self._session = session
        self._settings = settings
        self._limiter = rate_limiter or _DEFAULT_RATE_LIMITER
        self._projects = ProjectService(session)
        self._monitoring = MonitoringService(session)
        self._incidents = IncidentService(session)
        self._diagnosis = DiagnosisService(session)
        self._verification = VerificationService(session, settings=settings)
        self._repairs = RepairPlanningService(session, settings=settings)
        self._recovery = RecoveryService(session, settings=settings)
        self._health = GuardianHealthService()

    def list_ide_clients(self) -> list[IdeClientInfo]:
        return list(_IDE_CLIENTS.values())

    def _list_project_mcp_statuses(self) -> list[McpProjectStatusItem]:
        items: list[McpProjectStatusItem] = []
        for proj in self._projects.list_projects():
            controls = self._projects.get_controls(proj.id)
            scopes_dict = controls.mcp.scopes.model_dump()
            enabled_scopes = cast(
                list[McpToolScope],
                [scope for scope, active in scopes_dict.items() if active],
            )
            items.append(
                McpProjectStatusItem(
                    project_id=proj.id,
                    project_name=proj.name,
                    root_path=proj.root_path,
                    mcp_enabled=controls.mcp.mcp_enabled,
                    enabled_scopes=enabled_scopes,
                )
            )
        return items

    def get_gateway_status(self) -> McpGatewayStatusResponse:
        project_statuses = self._list_project_mcp_statuses()
        opted_in = sum(1 for item in project_statuses if item.mcp_enabled)
        return McpGatewayStatusResponse(
            gateway_ready=True,
            transport="stdio",
            readonly_tools=[
                McpToolInfo(name=td.name, scope=td.scope, description=td.description)
                for td in READONLY_MCP_TOOLS.values()
            ],
            projects=project_statuses,
            clients=self.list_ide_clients(),
            opted_in_project_count=opted_in,
            total_project_count=len(project_statuses),
        )

    def _resolve_api_base_url(self, live_port: int | None = None) -> str:
        """Return a concrete loopback URL, never emitting ephemeral port 0."""
        port = (
            live_port
            if (live_port is not None and 1 <= live_port <= 65535)
            else (self._settings.port if self._settings.port > 0 else 8765)
        )
        return f"http://{self._settings.host}:{port}"

    def generate_common_ide_config(
        self,
        client_id: IdeClientId,
        *,
        project_id: str | None = None,
        live_port: int | None = None,
    ) -> CommonIdeConfigResponse:
        """Generate secret-free Common (multi-project) or project-scoped IDE MCP config."""
        info = _IDE_CLIENTS[client_id]
        project_statuses = self._list_project_mcp_statuses()
        opted_in = sum(1 for item in project_statuses if item.mcp_enabled)

        base_url = self._resolve_api_base_url(live_port)
        if project_id:
            project = self._projects.get_project(project_id)
            server_entry: dict[str, object] = {
                "command": sys.executable,
                "args": ["-m", "guardian_mcp.server", "--project-id", project.id],
                "env": {
                    "GUARDIAN_API_BASE_URL": base_url,
                    "GUARDIAN_PROJECT_ID": project.id,
                },
            }
            scope_mode: Literal["common", "project"] = "project"
            resolved_pid: str | None = project.id
        else:
            server_entry = {
                "command": sys.executable,
                "args": ["-m", "guardian_mcp.server"],
                "env": {
                    "GUARDIAN_API_BASE_URL": base_url,
                },
            }
            scope_mode = "common"
            resolved_pid = None

        wrapper_key = "servers" if client_id == "vscode" else "mcpServers"
        config_obj = {wrapper_key: {"guardian": server_entry}}

        return CommonIdeConfigResponse(
            scope_mode=scope_mode,
            project_id=resolved_pid,
            client_id=client_id,
            display_name=info.display_name,
            transport=info.transport,
            config_path_hint=info.config_path_hint,
            config_json=json.dumps(config_obj, indent=2),
            opted_in_project_count=opted_in,
            total_project_count=len(project_statuses),
            projects=project_statuses,
        )

    def generate_ide_config(
        self,
        project_id: str,
        client_id: IdeClientId,
        *,
        live_port: int | None = None,
    ) -> IdeConfigSnippetResponse:
        project = self._projects.get_project(project_id)
        controls = self._projects.get_controls(project_id)
        info = _IDE_CLIENTS[client_id]

        scopes_dict = controls.mcp.scopes.model_dump()
        enabled_scopes = cast(
            list[McpToolScope],
            [scope for scope, active in scopes_dict.items() if active],
        )

        server_entry: dict[str, object] = {
            "command": sys.executable,
            "args": ["-m", "guardian_mcp.server", "--project-id", project.id],
            "env": {
                "GUARDIAN_API_BASE_URL": self._resolve_api_base_url(live_port),
                "GUARDIAN_PROJECT_ID": project.id,
            },
        }
        wrapper_key = "servers" if client_id == "vscode" else "mcpServers"
        config_obj = {wrapper_key: {"guardian": server_entry}}

        return IdeConfigSnippetResponse(
            project_id=project.id,
            client_id=client_id,
            display_name=info.display_name,
            config_path_hint=info.config_path_hint,
            mcp_enabled_for_project=controls.mcp.mcp_enabled,
            enabled_scopes=enabled_scopes,
            config_json=json.dumps(config_obj, indent=2),
        )

    def invoke_tool(
        self,
        payload: McpToolInvokeRequest,
        *,
        correlation_id: str = "-",
    ) -> McpToolInvokeResponse:
        # 1. Check project exists and verify opt-in MCP enablement.
        project = self._projects.get_project(payload.project_id)
        controls = self._projects.get_controls(payload.project_id)

        if not controls.mcp.mcp_enabled:
            self._audit_mcp(
                client_id=payload.client_id,
                action="mcp.tool.denied",
                resource=payload.project_id,
                result="mcp_disabled",
                correlation_id=correlation_id,
                details={"tool_name": payload.tool_name},
            )
            raise PermissionDeniedError(
                f"IDE MCP access is disabled for project '{project.name}'. "
                "Enable it under Project Controls -> IDE MCP.",
            )

        # 2. Verify enumerated read-only tool allowlist.
        tool_def = READONLY_MCP_TOOLS.get(payload.tool_name)
        if tool_def is None:
            self._audit_mcp(
                client_id=payload.client_id,
                action="mcp.tool.denied",
                resource=payload.project_id,
                result="unauthorized_tool",
                correlation_id=correlation_id,
                details={"tool_name": payload.tool_name},
            )
            raise PermissionDeniedError(
                f"Tool '{payload.tool_name}' is not an authorized read-only Guardian MCP tool.",
            )

        # 3. Verify granular scope checkbox.
        if not getattr(controls.mcp.scopes, tool_def.scope, False):
            self._audit_mcp(
                client_id=payload.client_id,
                action="mcp.tool.denied",
                resource=payload.project_id,
                result="scope_disabled",
                correlation_id=correlation_id,
                details={"tool_name": payload.tool_name, "required_scope": tool_def.scope},
            )
            raise PermissionDeniedError(
                f"MCP scope '{tool_def.scope}' is disabled for project '{project.name}'.",
            )

        # 4. Enforce per-client sliding rate limit.
        if not self._limiter.check_and_record(
            project_id=payload.project_id,
            client_id=payload.client_id,
        ):
            self._audit_mcp(
                client_id=payload.client_id,
                action="mcp.tool.rate_limited",
                resource=payload.project_id,
                result="rate_limited",
                correlation_id=correlation_id,
                details={"tool_name": payload.tool_name},
            )
            raise QuotaExhaustedError(
                f"MCP client '{payload.client_id}' exceeded rate limit for project.",
            )

        # 5. Validate arguments strictly via typed Pydantic model.
        try:
            parsed_args = tool_def.args_model.model_validate(payload.arguments)
        except ValidationError as exc:
            raise ValidationAppError(f"Invalid MCP tool arguments: {exc}") from exc

        data = self._execute_readonly_tool(
            tool_name=tool_def.name,
            project_id=project.id,
            args=parsed_args,
        )
        self._audit_mcp(
            client_id=payload.client_id,
            action="mcp.tool.invoked",
            resource=project.id,
            result="success",
            correlation_id=correlation_id,
            details={"tool_name": tool_def.name, "scope": tool_def.scope},
        )
        return McpToolInvokeResponse(
            tool_name=tool_def.name,
            project_id=project.id,
            scope_used=tool_def.scope,
            data=data,
        )

    def _execute_readonly_tool(
        self,
        *,
        tool_name: str,
        project_id: str,
        args: BaseModel,
    ) -> dict[str, object]:
        if tool_name == "guardian.get_project_health":
            self_health = self._health.collect_self_health(self._session, self._settings)
            resources = self._monitoring.list_resources(project_id)
            return {
                "guardian_self_health": self_health.model_dump(mode="json"),
                "monitored_resources": [r.model_dump(mode="json") for r in resources],
            }

        if tool_name == "guardian.inspect_git_changes":
            project = self._projects.get_project(project_id)
            return {"git": project.discovery.git.model_dump(mode="json")}

        if tool_name == "guardian.get_active_incidents":
            limit = cast(_LimitArgs, args).limit
            incidents = self._incidents.list_incidents(project_id=project_id, limit=limit)
            return {"incidents": [inc.model_dump(mode="json") for inc in incidents]}

        if tool_name == "guardian.get_incident_details":
            inc_id = cast(_IncidentArgs, args).incident_id
            detail = self._incidents.get_incident_detail(inc_id)
            if detail.incident.project_id != project_id:
                raise ConflictError("Incident does not belong to the requested MCP project scope.")
            return {"incident": detail.incident.model_dump(mode="json")}

        if tool_name == "guardian.get_incident_evidence":
            inc_id = cast(_IncidentArgs, args).incident_id
            detail = self._incidents.get_incident_detail(inc_id)
            if detail.incident.project_id != project_id:
                raise ConflictError("Incident does not belong to the requested MCP project scope.")
            return {
                "incident_id": inc_id,
                "observed_facts": [ev.model_dump(mode="json") for ev in detail.evidence],
            }

        if tool_name == "guardian.get_diagnosis":
            inc_id = cast(_IncidentArgs, args).incident_id
            detail = self._incidents.get_incident_detail(inc_id)
            if detail.incident.project_id != project_id:
                raise ConflictError("Incident does not belong to the requested MCP project scope.")
            diagnoses = self._diagnosis.list_diagnoses(inc_id)
            return {
                "incident_id": inc_id,
                "diagnoses": [d.model_dump(mode="json") for d in diagnoses],
            }

        if tool_name == "guardian.get_test_results":
            limit = cast(_LimitArgs, args).limit
            runs = self._verification.list_project_runs(project_id, limit=limit)
            return {"verification_runs": [r.model_dump(mode="json") for r in runs]}

        if tool_name == "guardian.get_proposed_fixes":
            limit = cast(_LimitArgs, args).limit
            repairs = self._repairs.list_project_repairs(project_id)[:limit]
            packages = [
                self._repairs.get_repair_detail(rep.id).model_dump(mode="json") for rep in repairs
            ]
            return {"proposed_repairs": packages}

        if tool_name == "guardian.get_recovery_status":
            versions = self._recovery.list_project_versions(project_id)
            return {"local_versions": [v.model_dump(mode="json") for v in versions]}

        raise PermissionDeniedError(f"Unsupported MCP tool '{tool_name}'.")

    def _audit_mcp(
        self,
        *,
        client_id: str,
        action: str,
        resource: str,
        result: str,
        correlation_id: str,
        details: dict[str, object],
    ) -> None:
        self._session.add(
            AuditEvent(
                timestamp=datetime.now(UTC),
                actor=f"mcp:{client_id}",
                action=action,
                resource=resource,
                result=result,
                correlation_id=correlation_id,
                details_json=json.dumps(details),
            )
        )
        self._session.commit()
