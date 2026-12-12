"""Authenticated Guardian self-monitoring endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from guardian.api.dependencies import get_db_session, get_settings, require_ipc_auth
from guardian.core.config import GuardianSettings
from guardian.modules.guardian_health.application.service import (
    GuardianHealthService,
    GuardianSelfHealth,
)

router = APIRouter(
    prefix="/guardian",
    tags=["guardian-health"],
    dependencies=[Depends(require_ipc_auth)],
)


@router.get(
    "/self-health",
    response_model=GuardianSelfHealth,
    summary="Get Guardian AI self-monitoring health status",
)
async def get_guardian_self_health(
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_settings),  # noqa: B008
) -> GuardianSelfHealth:
    return GuardianHealthService().collect_self_health(session, settings)
