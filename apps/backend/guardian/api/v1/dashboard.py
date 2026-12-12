"""Authenticated Common Dashboard summary endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from guardian.api.dependencies import get_db_session, require_ipc_auth
from guardian.modules.projects.application.schemas import CommonDashboardSummary
from guardian.modules.projects.application.service import ProjectService

router = APIRouter(
    prefix="/dashboard",
    tags=["dashboard"],
    dependencies=[Depends(require_ipc_auth)],
)


@router.get(
    "/summary",
    response_model=CommonDashboardSummary,
    summary="Get Common Dashboard summary across all registered projects",
)
async def get_common_dashboard_summary(
    session: Session = Depends(get_db_session),  # noqa: B008
) -> CommonDashboardSummary:
    return ProjectService(session).get_common_dashboard()
