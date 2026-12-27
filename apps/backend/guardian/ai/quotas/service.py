"""Enforce per-project daily quota caps and incident fingerprint cooldowns."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from guardian.infrastructure.database.models import ProviderUsageRecord
from guardian.modules.projects.application.schemas import AiPolicyControls


class QuotaService:
    """Track provider usage and guard against runaway quota burn."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def check_project_quota(
        self,
        *,
        project_id: str,
        fingerprint: str,
        policy: AiPolicyControls,
    ) -> str | None:
        """Return blocking reason string if quota/cooldown prevents inference, else None."""
        since_day = datetime.now(UTC) - timedelta(hours=24)
        used_today = int(
            self._session.scalar(
                select(func.count(ProviderUsageRecord.id)).where(
                    ProviderUsageRecord.project_id == project_id,
                    ProviderUsageRecord.outcome == "succeeded",
                    ProviderUsageRecord.created_at >= since_day,
                )
            )
            or 0
        )
        if used_today >= policy.daily_quota_cap:
            return (
                f"Daily free AI quota cap reached ({used_today}/{policy.daily_quota_cap}). "
                "Task queued while deterministic monitoring continues."
            )

        cooldown_since = datetime.now(UTC) - timedelta(minutes=policy.cooldown_minutes)
        recent_fp = self._session.scalar(
            select(ProviderUsageRecord.id)
            .where(
                ProviderUsageRecord.project_id == project_id,
                ProviderUsageRecord.fingerprint == fingerprint,
                ProviderUsageRecord.outcome == "succeeded",
                ProviderUsageRecord.created_at >= cooldown_since,
            )
            .limit(1)
        )
        if recent_fp is not None:
            return (
                f"Fingerprint cooldown active ({policy.cooldown_minutes}m). "
                "Skipping duplicate AI call to conserve free quota."
            )
        return None

    def has_daily_quota_remaining(
        self,
        *,
        project_id: str,
        policy: AiPolicyControls,
    ) -> bool:
        """Check whether daily free AI quota cap still permits a bounded retry step."""
        since_day = datetime.now(UTC) - timedelta(hours=24)
        used_today = int(
            self._session.scalar(
                select(func.count(ProviderUsageRecord.id)).where(
                    ProviderUsageRecord.project_id == project_id,
                    ProviderUsageRecord.outcome == "succeeded",
                    ProviderUsageRecord.created_at >= since_day,
                )
            )
            or 0
        )
        return used_today < policy.daily_quota_cap

    def record_usage(
        self,
        *,
        project_id: str,
        incident_id: str | None,
        fingerprint: str,
        provider_name: str,
        model_id: str,
        outcome: str,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        latency_ms: int = 0,
        error_code: str | None = None,
    ) -> ProviderUsageRecord:
        record = ProviderUsageRecord(
            id=str(uuid.uuid4()),
            project_id=project_id,
            incident_id=incident_id,
            fingerprint=fingerprint,
            provider_name=provider_name,
            model_id=model_id,
            outcome=outcome,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            billing_verified_zero=True,
            latency_ms=latency_ms,
            error_code=error_code,
            created_at=datetime.now(UTC),
        )
        self._session.add(record)
        self._session.commit()
        self._session.refresh(record)
        return record
