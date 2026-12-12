"""Top-level API router mounting versioned endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from guardian.api.v1.analytics import router as analytics_router
from guardian.api.v1.approvals import router as approvals_router
from guardian.api.v1.audit import router as audit_router
from guardian.api.v1.dashboard import router as dashboard_router
from guardian.api.v1.guardian_health import router as guardian_health_router
from guardian.api.v1.health import router as health_router
from guardian.api.v1.incidents import router as incidents_router
from guardian.api.v1.integrations import router as integrations_router
from guardian.api.v1.lifecycle import router as lifecycle_router
from guardian.api.v1.monitoring import router as monitoring_router
from guardian.api.v1.projects import router as projects_router
from guardian.api.v1.providers import router as providers_router
from guardian.api.v1.recovery import router as recovery_router
from guardian.api.v1.repairs import router as repairs_router
from guardian.api.v1.settings import router as settings_router
from guardian.api.v1.verification import router as verification_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health_router)
api_v1_router.include_router(guardian_health_router)
api_v1_router.include_router(dashboard_router)
api_v1_router.include_router(projects_router)
api_v1_router.include_router(monitoring_router)
api_v1_router.include_router(incidents_router)
api_v1_router.include_router(providers_router)
api_v1_router.include_router(verification_router)
api_v1_router.include_router(repairs_router)
api_v1_router.include_router(approvals_router)
api_v1_router.include_router(recovery_router)
api_v1_router.include_router(integrations_router)
api_v1_router.include_router(analytics_router)
api_v1_router.include_router(audit_router)
api_v1_router.include_router(settings_router)
api_v1_router.include_router(lifecycle_router)
