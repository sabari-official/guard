"""Authenticated endpoints for Free-Only AI Provider status, Windows credentials, and usage."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import cast

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from guardian.ai.quotas.service import QuotaService
from guardian.ai.router.router import FreeProviderRouter
from guardian.ai.schemas import (
    ProviderKeyUpdateRequest,
    ProviderName,
    ProvidersStatusResponse,
    ProviderUsageSummary,
)
from guardian.api.dependencies import (
    get_db_session,
    get_secret_store,
    get_settings,
    require_ipc_auth,
)
from guardian.core.config import GuardianSettings
from guardian.core.logging import correlation_id_var
from guardian.infrastructure.database.models import AuditEvent, ProviderUsageRecord
from guardian.infrastructure.encryption.credential_store import SecretStore

router = APIRouter(
    prefix="/providers",
    tags=["providers"],
    dependencies=[Depends(require_ipc_auth)],
)


def _cid(request: Request) -> str:
    return str(getattr(request.state, "correlation_id", None) or correlation_id_var.get() or "-")


@router.get(
    "/status",
    response_model=ProvidersStatusResponse,
    summary="Inspect ₹0 free-only provider eligibility without returning credentials",
)
async def get_providers_status(
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_settings),  # noqa: B008
    secret_store: SecretStore = Depends(get_secret_store),  # noqa: B008
) -> ProvidersStatusResponse:
    quotas = QuotaService(session)
    free_router = FreeProviderRouter(
        settings=settings,
        secret_store=secret_store,
        quota_service=quotas,
    )
    return ProvidersStatusResponse(
        ai_enabled=settings.ai_enabled,
        paid_providers_allowed=settings.paid_providers_allowed,
        providers=free_router.get_provider_statuses(),
    )


@router.post(
    "/credentials",
    response_model=ProvidersStatusResponse,
    summary="Save or rotate a free-tier provider API key in Windows Credential Manager",
)
async def save_provider_credential(
    payload: ProviderKeyUpdateRequest,
    request: Request,
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_settings),  # noqa: B008
    secret_store: SecretStore = Depends(get_secret_store),  # noqa: B008
) -> ProvidersStatusResponse:
    secret_store.set_secret(payload.provider, payload.api_key)
    session.add(
        AuditEvent(
            timestamp=datetime.now(UTC),
            actor="user",
            action="provider.credential.updated",
            resource=payload.provider,
            result="success",
            correlation_id=_cid(request),
            details_json=json.dumps({"provider": payload.provider, "storage": "credential_store"}),
        )
    )
    session.commit()
    return await get_providers_status(
        session=session,
        settings=settings,
        secret_store=secret_store,
    )


@router.delete(
    "/credentials/{provider_name}",
    response_model=ProvidersStatusResponse,
    summary="Remove a free-tier provider API key from Windows Credential Manager",
)
async def delete_provider_credential(
    provider_name: ProviderName,
    request: Request,
    session: Session = Depends(get_db_session),  # noqa: B008
    settings: GuardianSettings = Depends(get_settings),  # noqa: B008
    secret_store: SecretStore = Depends(get_secret_store),  # noqa: B008
) -> ProvidersStatusResponse:
    deleted = secret_store.delete_secret(provider_name)
    session.add(
        AuditEvent(
            timestamp=datetime.now(UTC),
            actor="user",
            action="provider.credential.deleted",
            resource=provider_name,
            result="deleted" if deleted else "not_present",
            correlation_id=_cid(request),
            details_json=json.dumps({"provider": provider_name}),
        )
    )
    session.commit()
    return await get_providers_status(
        session=session,
        settings=settings,
        secret_store=secret_store,
    )


@router.get(
    "/usage",
    response_model=list[ProviderUsageSummary],
    summary="List zero-cost provider usage & quota ledger records",
)
async def list_provider_usage(
    project_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    session: Session = Depends(get_db_session),  # noqa: B008
) -> list[ProviderUsageSummary]:
    stmt = select(ProviderUsageRecord)
    if project_id:
        stmt = stmt.where(ProviderUsageRecord.project_id == project_id)
    stmt = stmt.order_by(ProviderUsageRecord.created_at.desc()).limit(limit)
    rows = list(session.scalars(stmt).all())
    return [
        ProviderUsageSummary(
            id=row.id,
            project_id=row.project_id,
            incident_id=row.incident_id,
            provider_name=cast(ProviderName, row.provider_name),
            model_id=row.model_id,
            outcome=row.outcome,
            billing_verified_zero=row.billing_verified_zero,
            latency_ms=row.latency_ms,
            created_at=row.created_at,
        )
        for row in rows
    ]
