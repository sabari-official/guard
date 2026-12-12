"""Authenticated endpoints for persisted non-secret Guardian settings."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from guardian.api.dependencies import get_db_session, require_ipc_auth
from guardian.core.logging import correlation_id_var
from guardian.modules.settings.application.schemas import AppPreferences, AppPreferencesUpdate
from guardian.modules.settings.application.service import SettingsService

router = APIRouter(
    prefix="/settings",
    tags=["settings"],
    dependencies=[Depends(require_ipc_auth)],
)


@router.get("", response_model=AppPreferences, summary="Get persisted application preferences")
async def get_settings_preferences(
    session: Session = Depends(get_db_session),  # noqa: B008
) -> AppPreferences:
    """Return current validated application preferences."""
    return SettingsService(session).get_preferences()


@router.patch(
    "",
    response_model=AppPreferences,
    summary="Update persisted application preferences",
)
async def update_settings_preferences(
    patch: AppPreferencesUpdate,
    request: Request,
    session: Session = Depends(get_db_session),  # noqa: B008
) -> AppPreferences:
    """Persist updated non-secret preferences and record an audit event."""
    correlation_id = getattr(request.state, "correlation_id", None) or (
        correlation_id_var.get() or "unknown"
    )
    return SettingsService(session).update_preferences(patch, correlation_id=correlation_id)
