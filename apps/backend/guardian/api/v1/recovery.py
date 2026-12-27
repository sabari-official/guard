"""Authenticated endpoints for 1-click Rollback and Local Git Version History."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from guardian.api.dependencies import get_db_session, get_settings, require_ipc_auth
from guardian.core.config import GuardianSettings
from guardian.core.logging import correlation_id_var
from guardian.modules.recovery.application.service import RecoveryService
from guardian.modules.repair_planning.application.schemas import (
    GitDiffResponse,
    ProjectGitOverviewResponse,
    RecoveryPointSummary,
    RepairDetailResponse,
    RollbackRepairRequest,
    VersionRecordSummary,
)

router = APIRouter(
    tags=["recovery"],
    dependencies=[Depends(require_ipc_auth)],
)


def _cid(request: Request) -> str:
    return str(getattr(request.state, "correlation_id", None) or correlation_id_var.get() or "-")


@router.post(
    "/repairs/{repair_id}/rollback",
    response_model=RepairDetailResponse,
    summary="1-click Undo restoring exact byte-for-byte pre-apply workspace snapshot",
)
async def rollback_repair(
    repair_id: str,
    request: Request,
    payload: RollbackRepairRequest | None = None,
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_settings),  # noqa: B008
) -> RepairDetailResponse:
    req = payload or RollbackRepairRequest()
    return RecoveryService(session, settings=settings).rollback_repair(
        repair_id,
        reason=req.reason,
        correlation_id=_cid(request),
    )


@router.get(
    "/projects/{project_id}/versions",
    response_model=list[VersionRecordSummary],
    summary="List local Git commits/branches/tags recorded by Guardian (never pushed)",
)
async def list_project_versions(
    project_id: str,
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_settings),  # noqa: B008
) -> list[VersionRecordSummary]:
    return RecoveryService(session, settings=settings).list_project_versions(project_id)


@router.get(
    "/repairs/{repair_id}/recovery-points",
    response_model=list[RecoveryPointSummary],
    summary="List pre-apply recovery snapshots attached to a repair package",
)
async def list_repair_recovery_points(
    repair_id: str,
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_settings),  # noqa: B008
) -> list[RecoveryPointSummary]:
    return RecoveryService(session, settings=settings).list_repair_recovery_points(repair_id)


@router.get(
    "/projects/{project_id}/git/overview",
    response_model=ProjectGitOverviewResponse,
    summary="Read-only Git file changes, commit history, branches, tags, and Guardian versions",
)
async def get_project_git_overview(
    project_id: str,
    limit: int = Query(default=25, ge=1, le=100),
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_settings),  # noqa: B008
) -> ProjectGitOverviewResponse:
    return RecoveryService(session, settings=settings).get_project_git_overview(
        project_id,
        limit=limit,
    )


@router.get(
    "/projects/{project_id}/git/diff",
    response_model=GitDiffResponse,
    summary="Inspect secret-redacted unified diff for a file, working tree, or commit",
)
async def get_project_git_diff(
    project_id: str,
    commit_sha: str | None = Query(default=None),
    file_path: str | None = Query(default=None),
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_settings),  # noqa: B008
) -> GitDiffResponse:
    return RecoveryService(session, settings=settings).get_project_git_diff(
        project_id,
        commit_sha=commit_sha,
        file_path=file_path,
    )
