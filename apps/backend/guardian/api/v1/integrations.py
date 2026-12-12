"""Authenticated endpoints for opt-in local MCP Gateway & IDE config generator."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from guardian.api.dependencies import get_db_session, get_settings, require_ipc_auth
from guardian.core.config import GuardianSettings
from guardian.core.logging import correlation_id_var
from guardian.modules.integrations.application.schemas import (
    IdeClientId,
    IdeClientInfo,
    IdeConfigSnippetResponse,
    McpToolInvokeRequest,
    McpToolInvokeResponse,
)
from guardian.modules.integrations.application.service import McpGatewayService

router = APIRouter(
    tags=["integrations"],
    dependencies=[Depends(require_ipc_auth)],
)


def _cid(request: Request) -> str:
    return str(getattr(request.state, "correlation_id", None) or correlation_id_var.get() or "-")


@router.get(
    "/integrations/ide-clients",
    response_model=list[IdeClientInfo],
    summary="List supported IDE/agent MCP clients and config path hints",
)
async def list_ide_clients(
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_settings),  # noqa: B008
) -> list[IdeClientInfo]:
    return McpGatewayService(session, settings=settings).list_ide_clients()


@router.get(
    "/projects/{project_id}/integrations/ide-config",
    response_model=IdeConfigSnippetResponse,
    summary="Generate 1-click secret-free IDE MCP config snippet for a project",
)
async def get_ide_config(
    project_id: str,
    client_id: IdeClientId = Query(default="vscode"),  # noqa: B008
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_settings),  # noqa: B008
) -> IdeConfigSnippetResponse:
    return McpGatewayService(session, settings=settings).generate_ide_config(
        project_id,
        client_id,
    )


@router.post(
    "/integrations/mcp/invoke",
    response_model=McpToolInvokeResponse,
    summary="Invoke a policy-scoped, audited, read-only Guardian MCP tool",
)
async def invoke_mcp_tool(
    payload: McpToolInvokeRequest,
    request: Request,
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_settings),  # noqa: B008
) -> McpToolInvokeResponse:
    return McpGatewayService(session, settings=settings).invoke_tool(
        payload,
        correlation_id=_cid(request),
    )
