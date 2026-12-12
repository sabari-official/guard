"""Authenticated endpoints for Operational Analytics, Knowledge Search, Retention & Export."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from guardian.api.dependencies import get_db_session, get_settings, require_ipc_auth
from guardian.core.config import GuardianSettings
from guardian.core.logging import correlation_id_var
from guardian.modules.analytics.application.service import AnalyticsService
from guardian.modules.knowledge.application.retention import RetentionService
from guardian.modules.knowledge.application.schemas import (
    DiagnosticBundleExportResponse,
    KnowledgeEntrySummary,
    OperationalMetricsSummary,
    RetentionPruneRequest,
    RetentionPruneResponse,
)
from guardian.modules.knowledge.application.service import KnowledgeService

router = APIRouter(
    tags=["analytics"],
    dependencies=[Depends(require_ipc_auth)],
)


def _cid(request: Request) -> str:
    return str(getattr(request.state, "correlation_id", None) or correlation_id_var.get() or "-")


@router.get(
    "/analytics/metrics",
    response_model=OperationalMetricsSummary,
    summary="Compute global or per-project operational reliability & AI quota metrics",
)
async def get_operational_metrics(
    project_id: str | None = Query(default=None),
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_settings),  # noqa: B008
) -> OperationalMetricsSummary:
    return AnalyticsService(session, settings=settings).compute_metrics(project_id=project_id)


@router.get(
    "/knowledge/search",
    response_model=list[KnowledgeEntrySummary],
    summary="Search structured local incident memory without vector databases",
)
async def search_knowledge_history(
    q: str | None = Query(default=None),
    project_id: str | None = Query(default=None),
    signature_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    session: Session = Depends(get_db_session),  # noqa: B008
) -> list[KnowledgeEntrySummary]:
    return KnowledgeService(session).search_history(
        query=q,
        project_id=project_id,
        signature_id=signature_id,
        status=status,
        limit=limit,
    )


@router.post(
    "/analytics/diagnostics/export",
    response_model=DiagnosticBundleExportResponse,
    summary="Export a secret-redacted ZIP diagnostic bundle locally",
)
async def export_diagnostics_bundle(
    request: Request,
    project_id: str | None = Query(default=None),
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_settings),  # noqa: B008
) -> DiagnosticBundleExportResponse:
    return AnalyticsService(session, settings=settings).export_diagnostic_bundle(
        project_id=project_id,
        correlation_id=_cid(request),
    )


@router.post(
    "/projects/{project_id}/retention/prune",
    response_model=RetentionPruneResponse,
    summary="Prune stale project observations & closed incidents per retention limits",
)
async def prune_project_retention(
    project_id: str,
    request: Request,
    payload: RetentionPruneRequest | None = None,
    session: Session = Depends(get_db_session),  # noqa: B008
) -> RetentionPruneResponse:
    req = payload or RetentionPruneRequest()
    return RetentionService(session).prune_project_history(
        project_id,
        retention_days_override=req.retention_days,
        correlation_id=_cid(request),
    )
