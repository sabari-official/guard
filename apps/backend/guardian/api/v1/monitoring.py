"""Authenticated endpoints for selectable monitoring, host resource budget, and OTLP."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from guardian.api.dependencies import get_db_session, require_ipc_auth
from guardian.core.logging import correlation_id_var
from guardian.core.resource_limits import HostResourceBudget, read_host_resource_budget
from guardian.modules.monitoring.application.schemas import (
    CliObservationIngest,
    MonitoredResourceSummary,
    MonitoringCheckResponse,
    ObservationSummary,
    OtlpIngestRequest,
)
from guardian.modules.monitoring.application.service import MonitoringService
from guardian.modules.settings.application.service import SettingsService

router = APIRouter(
    tags=["monitoring"],
    dependencies=[Depends(require_ipc_auth)],
)


def _cid(request: Request) -> str:
    return str(getattr(request.state, "correlation_id", None) or correlation_id_var.get() or "-")


@router.get(
    "/monitoring/host-budget",
    response_model=HostResourceBudget,
    summary="Read live laptop CPU, RAM, battery, and Guardian memory footprint",
)
async def get_host_resource_budget(
    session: Session = Depends(get_db_session),  # noqa: B008
) -> HostResourceBudget:
    prefs = SettingsService(session).get_preferences()
    return read_host_resource_budget(
        pause_on_battery=prefs.pause_sandbox_on_battery,
        battery_threshold_pct=prefs.battery_pause_threshold_pct,
    )


@router.post(
    "/projects/{project_id}/monitoring/check",
    response_model=MonitoringCheckResponse,
    summary="Execute enabled monitors for a project",
)
async def run_project_monitoring_check(
    project_id: str,
    request: Request,
    force: bool = Query(default=False),
    session: Session = Depends(get_db_session),  # noqa: B008
) -> MonitoringCheckResponse:
    return MonitoringService(session).run_project_check(
        project_id,
        force=force,
        correlation_id=_cid(request),
    )


@router.get(
    "/projects/{project_id}/monitoring/resources",
    response_model=list[MonitoredResourceSummary],
    summary="List latest monitored resource states for a project",
)
async def list_project_monitored_resources(
    project_id: str,
    session: Session = Depends(get_db_session),  # noqa: B008
) -> list[MonitoredResourceSummary]:
    return MonitoringService(session).list_resources(project_id)


@router.get(
    "/projects/{project_id}/monitoring/observations",
    response_model=list[ObservationSummary],
    summary="List recent redacted observations for a project",
)
async def list_project_observations(
    project_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    session: Session = Depends(get_db_session),  # noqa: B008
) -> list[ObservationSummary]:
    return MonitoringService(session).list_observations(project_id, limit=limit)


@router.post(
    "/projects/{project_id}/monitoring/cli-run",
    response_model=ObservationSummary,
    status_code=status.HTTP_201_CREATED,
    summary="Record wrapped CLI command execution result",
)
async def ingest_cli_run(
    project_id: str,
    payload: CliObservationIngest,
    request: Request,
    session: Session = Depends(get_db_session),  # noqa: B008
) -> ObservationSummary:
    return MonitoringService(session).ingest_cli_run(
        project_id,
        payload,
        correlation_id=_cid(request),
    )


@router.post(
    "/telemetry/otlp",
    response_model=ObservationSummary,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest loopback OTLP telemetry for an opted-in project",
)
async def ingest_otlp_telemetry(
    payload: OtlpIngestRequest,
    request: Request,
    session: Session = Depends(get_db_session),  # noqa: B008
) -> ObservationSummary:
    return MonitoringService(session).ingest_otlp(payload, correlation_id=_cid(request))
