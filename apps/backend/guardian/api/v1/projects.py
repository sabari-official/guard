"""Authenticated endpoints for Project Registry, Discovery, Controls, and Project Dashboard."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from guardian.api.dependencies import get_db_session, require_ipc_auth
from guardian.core.logging import correlation_id_var
from guardian.modules.projects.application.schemas import (
    ProjectControls,
    ProjectControlsUpdate,
    ProjectCreateRequest,
    ProjectDashboardSummary,
    ProjectSummary,
    ProjectUpdateRequest,
)
from guardian.modules.projects.application.service import ProjectService

router = APIRouter(
    prefix="/projects",
    tags=["projects"],
    dependencies=[Depends(require_ipc_auth)],
)


def _cid(request: Request) -> str:
    return str(getattr(request.state, "correlation_id", None) or correlation_id_var.get() or "-")


@router.get("", response_model=list[ProjectSummary], summary="List registered projects")
async def list_projects(
    session: Session = Depends(get_db_session),  # noqa: B008
) -> list[ProjectSummary]:
    return ProjectService(session).list_projects()


@router.post(
    "",
    response_model=ProjectSummary,
    status_code=status.HTTP_201_CREATED,
    summary="Register a local project folder and run read-only discovery",
)
async def register_project(
    payload: ProjectCreateRequest,
    request: Request,
    session: Session = Depends(get_db_session),  # noqa: B008
) -> ProjectSummary:
    return ProjectService(session).register_project(payload, correlation_id=_cid(request))


@router.get("/{project_id}", response_model=ProjectSummary, summary="Get project details")
async def get_project(
    project_id: str,
    session: Session = Depends(get_db_session),  # noqa: B008
) -> ProjectSummary:
    return ProjectService(session).get_project(project_id)


@router.patch("/{project_id}", response_model=ProjectSummary, summary="Update project metadata")
async def update_project(
    project_id: str,
    payload: ProjectUpdateRequest,
    request: Request,
    session: Session = Depends(get_db_session),  # noqa: B008
) -> ProjectSummary:
    return ProjectService(session).update_project(project_id, payload, correlation_id=_cid(request))


@router.delete(
    "/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Unregister project without deleting project files on disk",
)
async def delete_project(
    project_id: str,
    request: Request,
    session: Session = Depends(get_db_session),  # noqa: B008
) -> Response:
    ProjectService(session).unregister_project(project_id, correlation_id=_cid(request))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{project_id}/discover",
    response_model=ProjectSummary,
    summary="Refresh read-only discovery and workspace snapshot",
)
async def discover_project(
    project_id: str,
    request: Request,
    session: Session = Depends(get_db_session),  # noqa: B008
) -> ProjectSummary:
    return ProjectService(session).discover_project(project_id, correlation_id=_cid(request))


@router.get(
    "/{project_id}/controls",
    response_model=ProjectControls,
    summary="Get per-project controls and checkboxes",
)
async def get_project_controls(
    project_id: str,
    session: Session = Depends(get_db_session),  # noqa: B008
) -> ProjectControls:
    return ProjectService(session).get_controls(project_id)


@router.patch(
    "/{project_id}/controls",
    response_model=ProjectControls,
    summary="Update per-project controls and checkboxes",
)
async def update_project_controls(
    project_id: str,
    payload: ProjectControlsUpdate,
    request: Request,
    session: Session = Depends(get_db_session),  # noqa: B008
) -> ProjectControls:
    return ProjectService(session).update_controls(
        project_id,
        payload,
        correlation_id=_cid(request),
    )


@router.get(
    "/{project_id}/dashboard",
    response_model=ProjectDashboardSummary,
    summary="Get dedicated Per-Project Dashboard overview",
)
async def get_project_dashboard(
    project_id: str,
    session: Session = Depends(get_db_session),  # noqa: B008
) -> ProjectDashboardSummary:
    return ProjectService(session).get_project_dashboard(project_id)
