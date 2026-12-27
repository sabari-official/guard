"""Authenticated endpoints for Cached Sandbox Cache, Docker Harness, & Verification runs."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from guardian.api.dependencies import (
    get_db_session,
    get_effective_settings,
    get_sandbox_backend,
    require_ipc_auth,
)
from guardian.core.config import GuardianSettings
from guardian.core.logging import correlation_id_var
from guardian.modules.sandbox.infrastructure.backends import SandboxBackend
from guardian.modules.verification.application.schemas import (
    DockerEnvironmentStatus,
    SandboxCacheInfo,
    SandboxPrepareResponse,
    VerificationRunRequest,
    VerificationRunSummary,
)
from guardian.modules.verification.application.service import VerificationService

router = APIRouter(
    tags=["verification"],
    dependencies=[Depends(require_ipc_auth)],
)


def _cid(request: Request) -> str:
    return str(getattr(request.state, "correlation_id", None) or correlation_id_var.get() or "-")


@router.get(
    "/sandbox/docker/status",
    response_model=DockerEnvironmentStatus,
    summary="Inspect host Docker CLI, engine daemon, and internal network readiness",
)
async def get_docker_sandbox_status(
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_effective_settings),  # noqa: B008
    backend: SandboxBackend = Depends(get_sandbox_backend),  # noqa: B008
) -> DockerEnvironmentStatus:
    return VerificationService(session, settings=settings, backend=backend).get_docker_status()


@router.get(
    "/projects/{project_id}/sandbox-cache",
    response_model=SandboxCacheInfo,
    summary="Inspect lockfile-hashed cached per-project sandbox image info",
)
async def get_sandbox_cache(
    project_id: str,
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_effective_settings),  # noqa: B008
    backend: SandboxBackend = Depends(get_sandbox_backend),  # noqa: B008
) -> SandboxCacheInfo:
    return VerificationService(session, settings=settings, backend=backend).get_sandbox_cache(
        project_id,
    )


@router.post(
    "/projects/{project_id}/sandbox/prepare",
    response_model=SandboxPrepareResponse,
    summary="Build per-project hardened Docker sandbox image and internal network",
)
async def prepare_project_sandbox(
    project_id: str,
    request: Request,
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_effective_settings),  # noqa: B008
    backend: SandboxBackend = Depends(get_sandbox_backend),  # noqa: B008
) -> SandboxPrepareResponse:
    return VerificationService(session, settings=settings, backend=backend).prepare_sandbox(
        project_id,
        correlation_id=_cid(request),
    )


@router.post(
    "/projects/{project_id}/sandbox/harness-test",
    response_model=VerificationRunSummary,
    summary="Execute an isolated ephemeral container smoke probe (VAL-003 harness)",
)
async def run_sandbox_harness_smoke_test(
    project_id: str,
    request: Request,
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_effective_settings),  # noqa: B008
    backend: SandboxBackend = Depends(get_sandbox_backend),  # noqa: B008
) -> VerificationRunSummary:
    return VerificationService(session, settings=settings, backend=backend).run_harness_smoke_test(
        project_id,
        correlation_id=_cid(request),
    )


@router.post(
    "/projects/{project_id}/verify",
    response_model=VerificationRunSummary,
    summary="Execute allowlisted verification command inside isolated sandbox worktree",
)
async def run_project_verification(
    project_id: str,
    request: Request,
    payload: VerificationRunRequest | None = None,
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_effective_settings),  # noqa: B008
    backend: SandboxBackend = Depends(get_sandbox_backend),  # noqa: B008
) -> VerificationRunSummary:
    req = payload or VerificationRunRequest()
    return VerificationService(session, settings=settings, backend=backend).run_verification(
        project_id,
        req,
        correlation_id=_cid(request),
    )


@router.get(
    "/projects/{project_id}/verification",
    response_model=list[VerificationRunSummary],
    summary="List historical sandbox verification runs for a project",
)
async def list_project_verifications(
    project_id: str,
    limit: int = Query(default=30, ge=1, le=100),
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_effective_settings),  # noqa: B008
    backend: SandboxBackend = Depends(get_sandbox_backend),  # noqa: B008
) -> list[VerificationRunSummary]:
    return VerificationService(session, settings=settings, backend=backend).list_project_runs(
        project_id,
        limit=limit,
    )


@router.get(
    "/verification/{run_id}",
    response_model=VerificationRunSummary,
    summary="Inspect a single sandbox verification run report",
)
async def get_verification_run(
    run_id: str,
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_effective_settings),  # noqa: B008
    backend: SandboxBackend = Depends(get_sandbox_backend),  # noqa: B008
) -> VerificationRunSummary:
    return VerificationService(session, settings=settings, backend=backend).get_run(run_id)
