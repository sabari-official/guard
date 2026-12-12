"""Authenticated endpoints for SHA-256 hash-bound repair approvals & rejections."""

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
from guardian.modules.approvals.application.service import ApprovalService
from guardian.modules.repair_planning.application.schemas import (
    ApproveRepairRequest,
    RejectRepairRequest,
    RepairDetailResponse,
)
from guardian.modules.sandbox.infrastructure.backends import SandboxBackend

router = APIRouter(
    tags=["approvals"],
    dependencies=[Depends(require_ipc_auth)],
)


def _cid(request: Request) -> str:
    return str(getattr(request.state, "correlation_id", None) or correlation_id_var.get() or "-")


@router.post(
    "/repairs/{repair_id}/approve",
    response_model=RepairDetailResponse,
    summary="Approve exact SHA-256 patch hash, snapshot WIP, apply, and version locally",
)
async def approve_repair(
    repair_id: str,
    payload: ApproveRepairRequest,
    request: Request,
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_settings),  # noqa: B008
    backend: SandboxBackend = Depends(get_sandbox_backend),  # noqa: B008
) -> RepairDetailResponse:
    return ApprovalService(
        session,
        settings=settings,
        sandbox_backend=backend,
    ).approve_and_apply(repair_id, payload, correlation_id=_cid(request))


@router.post(
    "/repairs/{repair_id}/reject",
    response_model=RepairDetailResponse,
    summary="Reject a candidate repair package without editing workspace files",
)
async def reject_repair(
    repair_id: str,
    request: Request,
    payload: RejectRepairRequest | None = None,
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_settings),  # noqa: B008
    backend: SandboxBackend = Depends(get_sandbox_backend),  # noqa: B008
) -> RepairDetailResponse:
    req = payload or RejectRepairRequest()
    return ApprovalService(
        session,
        settings=settings,
        sandbox_backend=backend,
    ).reject_repair(repair_id, reason=req.reason, correlation_id=_cid(request))
