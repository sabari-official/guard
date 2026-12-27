"""Authenticated endpoints for selectable monitoring, host resource budget, and OTLP."""

from __future__ import annotations

from typing import cast

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from guardian.ai.adapters.clients import FreeProviderClient
from guardian.api.dependencies import (
    get_db_session,
    get_effective_settings,
    get_provider_client,
    get_sandbox_backend,
    get_secret_store,
    get_watcher_registry,
    require_ipc_auth,
)
from guardian.core.config import GuardianSettings
from guardian.core.exceptions import ValidationAppError
from guardian.core.logging import correlation_id_var
from guardian.core.resource_limits import HostResourceBudget, read_host_resource_budget
from guardian.infrastructure.encryption.credential_store import SecretStore
from guardian.modules.ai_orchestration.application.autonomous import AutonomousAiPipeline
from guardian.modules.monitoring.application.schemas import (
    CliObservationIngest,
    MonitoredResourceSummary,
    MonitoringCheckResponse,
    ObservationSummary,
    OtlpIngestRequest,
    OtlpTraceSummary,
)
from guardian.modules.monitoring.application.service import MonitoringService
from guardian.modules.monitoring.infrastructure.fs_watcher import FileWatcherRegistry
from guardian.modules.monitoring.infrastructure.otlp_receiver import (
    parse_otlp_logs_json,
    parse_otlp_protobuf_traces,
    parse_otlp_traces_json,
)
from guardian.modules.sandbox.infrastructure.backends import SandboxBackend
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
    summary="Execute enabled monitors and optional rule-governed AI autopilot for a project",
)
async def run_project_monitoring_check(
    project_id: str,
    request: Request,
    force: bool = Query(default=False),
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_effective_settings),  # noqa: B008
    secret_store: SecretStore = Depends(get_secret_store),  # noqa: B008
    provider_client: FreeProviderClient | None = Depends(get_provider_client),  # noqa: B008
    sandbox_backend: SandboxBackend = Depends(get_sandbox_backend),  # noqa: B008
    watcher_registry: FileWatcherRegistry | None = Depends(get_watcher_registry),  # noqa: B008
) -> MonitoringCheckResponse:
    cid = _cid(request)
    res = MonitoringService(session, watcher_registry=watcher_registry).run_project_check(
        project_id,
        force=force,
        correlation_id=cid,
    )
    if not res.slept:
        AutonomousAiPipeline(
            session,
            settings=settings,
            secret_store=secret_store,
            provider_client=provider_client,
            sandbox_backend=sandbox_backend,
        ).run_for_project(project_id, correlation_id=cid)
    return res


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
    settings: GuardianSettings = Depends(get_effective_settings),  # noqa: B008
    secret_store: SecretStore = Depends(get_secret_store),  # noqa: B008
    provider_client: FreeProviderClient | None = Depends(get_provider_client),  # noqa: B008
    sandbox_backend: SandboxBackend = Depends(get_sandbox_backend),  # noqa: B008
) -> ObservationSummary:
    cid = _cid(request)
    obs = MonitoringService(session).ingest_cli_run(
        project_id,
        payload,
        correlation_id=cid,
    )
    AutonomousAiPipeline(
        session,
        settings=settings,
        secret_store=secret_store,
        provider_client=provider_client,
        sandbox_backend=sandbox_backend,
    ).run_for_project(project_id, correlation_id=cid)
    return obs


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
    settings: GuardianSettings = Depends(get_effective_settings),  # noqa: B008
    secret_store: SecretStore = Depends(get_secret_store),  # noqa: B008
    provider_client: FreeProviderClient | None = Depends(get_provider_client),  # noqa: B008
    sandbox_backend: SandboxBackend = Depends(get_sandbox_backend),  # noqa: B008
) -> ObservationSummary:
    cid = _cid(request)
    obs = MonitoringService(session).ingest_otlp(payload, correlation_id=cid)
    AutonomousAiPipeline(
        session,
        settings=settings,
        secret_store=secret_store,
        provider_client=provider_client,
        sandbox_backend=sandbox_backend,
    ).run_for_project(payload.project_id, correlation_id=cid)
    return obs


@router.get(
    "/projects/{project_id}/monitoring/traces",
    response_model=list[OtlpTraceSummary],
    summary="List grouped OTLP trace waterfalls for an opted-in project",
)
async def list_project_traces(
    project_id: str,
    limit: int = Query(default=20, ge=1, le=50),
    session: Session = Depends(get_db_session),  # noqa: B008
) -> list[OtlpTraceSummary]:
    return MonitoringService(session).list_traces(project_id, limit=limit)


@router.post(
    "/telemetry/otlp/v1/traces",
    response_model=list[ObservationSummary],
    status_code=status.HTTP_201_CREATED,
    summary="Ingest standard OTLP/HTTP JSON or Protobuf traces for an opted-in project",
)
async def ingest_otlp_standard_traces(
    request: Request,
    project_id: str | None = Query(default=None),
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_effective_settings),  # noqa: B008
    secret_store: SecretStore = Depends(get_secret_store),  # noqa: B008
    provider_client: FreeProviderClient | None = Depends(get_provider_client),  # noqa: B008
    sandbox_backend: SandboxBackend = Depends(get_sandbox_backend),  # noqa: B008
) -> list[ObservationSummary]:
    cid = _cid(request)
    raw_body = await request.body()
    ctype = (request.headers.get("content-type") or "").lower()
    try:
        if "protobuf" in ctype:
            items = parse_otlp_protobuf_traces(raw_body, default_project_id=project_id)
        else:
            import json

            parsed = cast(dict[str, object], json.loads(raw_body.decode("utf-8")))
            items = parse_otlp_traces_json(parsed, default_project_id=project_id)
    except Exception as exc:
        raise ValidationAppError(f"Invalid OTLP traces payload: {exc}") from exc

    saved = MonitoringService(session).ingest_otlp_batch(items, correlation_id=cid)
    touched_pids = sorted({item.project_id for item in items})
    autopilot = AutonomousAiPipeline(
        session,
        settings=settings,
        secret_store=secret_store,
        provider_client=provider_client,
        sandbox_backend=sandbox_backend,
    )
    for pid in touched_pids:
        autopilot.run_for_project(pid, correlation_id=cid)
    return saved


@router.post(
    "/telemetry/otlp/v1/logs",
    response_model=list[ObservationSummary],
    status_code=status.HTTP_201_CREATED,
    summary="Ingest standard OTLP/HTTP JSON logs for an opted-in project",
)
async def ingest_otlp_standard_logs(
    request: Request,
    project_id: str | None = Query(default=None),
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_effective_settings),  # noqa: B008
    secret_store: SecretStore = Depends(get_secret_store),  # noqa: B008
    provider_client: FreeProviderClient | None = Depends(get_provider_client),  # noqa: B008
    sandbox_backend: SandboxBackend = Depends(get_sandbox_backend),  # noqa: B008
) -> list[ObservationSummary]:
    cid = _cid(request)
    raw_body = await request.body()
    try:
        import json

        parsed = cast(dict[str, object], json.loads(raw_body.decode("utf-8")))
        items = parse_otlp_logs_json(parsed, default_project_id=project_id)
    except Exception as exc:
        raise ValidationAppError(f"Invalid OTLP logs payload: {exc}") from exc

    saved = MonitoringService(session).ingest_otlp_batch(items, correlation_id=cid)
    touched_pids = sorted({item.project_id for item in items})
    autopilot = AutonomousAiPipeline(
        session,
        settings=settings,
        secret_store=secret_store,
        provider_client=provider_client,
        sandbox_backend=sandbox_backend,
    )
    for pid in touched_pids:
        autopilot.run_for_project(pid, correlation_id=cid)
    return saved
