"""Health check endpoint for Guardian AI backend."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Request

from guardian.api.dependencies import resolve_effective_settings
from guardian.core.config import GuardianSettings
from guardian.schemas.common import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Guardian runtime health")
async def get_health(request: Request) -> HealthResponse:
    """Return runtime health status and policy guard flags without exposing secrets."""
    settings: GuardianSettings = request.app.state.settings
    session_factory = getattr(request.app.state, "session_factory", None)
    if session_factory is not None:
        session = session_factory()
        try:
            settings = resolve_effective_settings(settings, session)
        finally:
            session.close()
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=datetime.now(UTC),
        ai_enabled=settings.ai_enabled,
        paid_providers_allowed=settings.paid_providers_allowed,
    )
