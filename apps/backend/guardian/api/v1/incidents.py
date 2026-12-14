"""Authenticated endpoints for Incidents lifecycle and Evidence Ledger."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from guardian.ai.adapters.clients import FreeProviderClient
from guardian.ai.schemas import OrchestrateIncidentRequest, OrchestrationRunSummary
from guardian.api.dependencies import (
    get_db_session,
    get_effective_settings,
    get_provider_client,
    get_sandbox_backend,
    get_secret_store,
    require_ipc_auth,
)
from guardian.core.config import GuardianSettings
from guardian.core.logging import correlation_id_var
from guardian.infrastructure.encryption.credential_store import SecretStore
from guardian.modules.ai_orchestration.application.service import AiOrchestrationService
from guardian.modules.diagnosis.application.schemas import (
    DiagnosisSummary,
    IncidentAnalyzeRequest,
    IncidentTimelineResponse,
)
from guardian.modules.diagnosis.application.service import DiagnosisService
from guardian.modules.incidents.application.schemas import (
    EvidenceItemSummary,
    IncidentDetailResponse,
    IncidentSummary,
    IncidentTransitionRequest,
)
from guardian.modules.incidents.application.service import IncidentService
from guardian.modules.sandbox.infrastructure.backends import SandboxBackend

router = APIRouter(
    prefix="/incidents",
    tags=["incidents"],
    dependencies=[Depends(require_ipc_auth)],
)


def _cid(request: Request) -> str:
    return str(getattr(request.state, "correlation_id", None) or correlation_id_var.get() or "-")


@router.get("", response_model=list[IncidentSummary], summary="List correlated incidents")
async def list_incidents(
    project_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    session: Session = Depends(get_db_session),  # noqa: B008
) -> list[IncidentSummary]:
    return IncidentService(session).list_incidents(
        project_id=project_id,
        status=status,
        limit=limit,
    )


@router.get(
    "/{incident_id}",
    response_model=IncidentDetailResponse,
    summary="Get incident details and linked immutable evidence",
)
async def get_incident_detail(
    incident_id: str,
    session: Session = Depends(get_db_session),  # noqa: B008
) -> IncidentDetailResponse:
    return IncidentService(session).get_incident_detail(incident_id)


@router.get(
    "/{incident_id}/evidence",
    response_model=list[EvidenceItemSummary],
    summary="List immutable evidence items linked to an incident",
)
async def list_incident_evidence(
    incident_id: str,
    session: Session = Depends(get_db_session),  # noqa: B008
) -> list[EvidenceItemSummary]:
    return IncidentService(session).list_evidence(incident_id)


@router.post(
    "/{incident_id}/transition",
    response_model=IncidentSummary,
    summary="Transition incident lifecycle state via orchestrator state machine",
)
async def transition_incident(
    incident_id: str,
    payload: IncidentTransitionRequest,
    request: Request,
    session: Session = Depends(get_db_session),  # noqa: B008
) -> IncidentSummary:
    return IncidentService(session).transition_incident(
        incident_id,
        payload,
        correlation_id=_cid(request),
    )


@router.post(
    "/{incident_id}/analyze",
    response_model=DiagnosisSummary,
    summary="Run bounded deterministic local diagnosis and controlled reproduction planner",
)
async def analyze_incident(
    incident_id: str,
    request: Request,
    payload: IncidentAnalyzeRequest | None = None,
    session: Session = Depends(get_db_session),  # noqa: B008
) -> DiagnosisSummary:
    req = payload or IncidentAnalyzeRequest()
    return DiagnosisService(session).analyze_incident(
        incident_id,
        force_refresh=req.force_refresh,
        correlation_id=_cid(request),
    )


@router.get(
    "/{incident_id}/diagnoses",
    response_model=list[DiagnosisSummary],
    summary="List derived deterministic or AI diagnoses for an incident",
)
async def list_incident_diagnoses(
    incident_id: str,
    session: Session = Depends(get_db_session),  # noqa: B008
) -> list[DiagnosisSummary]:
    return DiagnosisService(session).list_diagnoses(incident_id)


@router.get(
    "/{incident_id}/timeline",
    response_model=IncidentTimelineResponse,
    summary="Get Two-Layer clarity timeline keeping Observed Facts separate from Diagnoses",
)
async def get_incident_timeline(
    incident_id: str,
    session: Session = Depends(get_db_session),  # noqa: B008
) -> IncidentTimelineResponse:
    return DiagnosisService(session).get_timeline(incident_id)


@router.post(
    "/{incident_id}/orchestrate",
    response_model=OrchestrationRunSummary,
    summary="Run bounded free-only AI orchestration pipeline and optional sandbox repair staging",
)
async def orchestrate_incident(
    incident_id: str,
    request: Request,
    payload: OrchestrateIncidentRequest | None = None,
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_effective_settings),  # noqa: B008
    secret_store: SecretStore = Depends(get_secret_store),  # noqa: B008
    provider_client: FreeProviderClient | None = Depends(get_provider_client),  # noqa: B008
    sandbox_backend: SandboxBackend = Depends(get_sandbox_backend),  # noqa: B008
) -> OrchestrationRunSummary:
    req = payload or OrchestrateIncidentRequest()
    return AiOrchestrationService(
        session,
        settings=settings,
        secret_store=secret_store,
        provider_client=provider_client,
        sandbox_backend=sandbox_backend,
    ).orchestrate_incident(
        incident_id,
        topology=req.topology,
        bypass_deterministic=req.bypass_deterministic,
        auto_create_repair=req.auto_create_repair,
        correlation_id=_cid(request),
    )
