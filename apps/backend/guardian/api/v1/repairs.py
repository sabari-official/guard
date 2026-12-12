"""Authenticated endpoints for Controlled Repair Planning & Silent 3-Way Auto-Rebase."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from guardian.api.dependencies import (
    get_db_session,
    get_sandbox_backend,
    get_settings,
    require_ipc_auth,
)
from guardian.core.config import GuardianSettings
from guardian.core.logging import correlation_id_var
from guardian.modules.patch_management.application.rebase_service import PatchRebaseService
from guardian.modules.repair_planning.application.schemas import (
    CreateRepairPackageRequest,
    RebaseResultSummary,
    RepairDetailResponse,
    RepairPlanSummary,
)
from guardian.modules.repair_planning.application.service import RepairPlanningService
from guardian.modules.sandbox.infrastructure.backends import SandboxBackend

router = APIRouter(
    tags=["repairs"],
    dependencies=[Depends(require_ipc_auth)],
)


def _cid(request: Request) -> str:
    return str(getattr(request.state, "correlation_id", None) or correlation_id_var.get() or "-")


@router.post(
    "/projects/{project_id}/repairs",
    response_model=RepairDetailResponse,
    status_code=201,
    summary="Create risk-checked candidate repair package and sandbox-verify it",
)
async def create_repair_package(
    project_id: str,
    payload: CreateRepairPackageRequest,
    request: Request,
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_settings),  # noqa: B008
    backend: SandboxBackend = Depends(get_sandbox_backend),  # noqa: B008
) -> RepairDetailResponse:
    return RepairPlanningService(
        session,
        settings=settings,
        sandbox_backend=backend,
    ).create_repair_package(project_id, payload, correlation_id=_cid(request))


@router.get(
    "/projects/{project_id}/repairs",
    response_model=list[RepairPlanSummary],
    summary="List candidate and applied repair plans for a project",
)
async def list_project_repairs(
    project_id: str,
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_settings),  # noqa: B008
    backend: SandboxBackend = Depends(get_sandbox_backend),  # noqa: B008
) -> list[RepairPlanSummary]:
    return RepairPlanningService(
        session,
        settings=settings,
        sandbox_backend=backend,
    ).list_project_repairs(project_id)


@router.get(
    "/repairs/{repair_id}",
    response_model=RepairDetailResponse,
    summary="Inspect repair package, exact diff SHA-256 hash, verification, and recovery points",
)
async def get_repair_detail(
    repair_id: str,
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_settings),  # noqa: B008
    backend: SandboxBackend = Depends(get_sandbox_backend),  # noqa: B008
) -> RepairDetailResponse:
    return RepairPlanningService(
        session,
        settings=settings,
        sandbox_backend=backend,
    ).get_repair_detail(repair_id)


@router.post(
    "/repairs/{repair_id}/rebase",
    response_model=RebaseResultSummary,
    summary="Run silent 3-way sandbox auto-rebase if workspace changed before approval",
)
async def rebase_repair(
    repair_id: str,
    request: Request,
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_settings),  # noqa: B008
    backend: SandboxBackend = Depends(get_sandbox_backend),  # noqa: B008
) -> RebaseResultSummary:
    out = PatchRebaseService(
        session,
        settings=settings,
        sandbox_backend=backend,
    ).rebase_if_stale(repair_id, correlation_id=_cid(request))
    return RebaseResultSummary(
        rebased=out.rebased,
        conflict=out.conflict,
        new_patch_sha256=out.new_patch_sha256,
        verification_status=out.verification_status,
        message=out.message,
    )
