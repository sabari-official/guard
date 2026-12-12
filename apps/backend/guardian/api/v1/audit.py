"""Authenticated audit trail query endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from guardian.api.dependencies import get_db_session, require_ipc_auth
from guardian.modules.incidents.application.schemas import AuditEventSummary
from guardian.modules.incidents.application.service import IncidentService

router = APIRouter(
    prefix="/audit",
    tags=["audit"],
    dependencies=[Depends(require_ipc_auth)],
)


@router.get("", response_model=list[AuditEventSummary], summary="List recent audit events")
async def list_audit_events(
    limit: int = Query(default=50, ge=1, le=200),
    session: Session = Depends(get_db_session),  # noqa: B008
) -> list[AuditEventSummary]:
    return IncidentService(session).list_audit_events(limit=limit)
