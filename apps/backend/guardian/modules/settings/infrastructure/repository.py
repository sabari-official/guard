"""SQLite repository for persisted non-secret settings and audit events."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from guardian.infrastructure.database.models import AppSetting, AuditEvent

_PREFERENCES_KEY = "app.preferences"


class SettingsRepository:
    """Persist and retrieve application preferences transactionally."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def load_preferences(self) -> dict[str, object]:
        row = self._session.scalar(
            select(AppSetting).where(AppSetting.key == _PREFERENCES_KEY),
        )
        if row is None:
            return {}
        loaded = json.loads(row.value_json)
        if isinstance(loaded, dict):
            return {str(k): v for k, v in loaded.items()}
        return {}

    def save_preferences(
        self,
        preferences: dict[str, object],
        *,
        changed_fields: list[str],
        correlation_id: str,
        actor: str = "developer",
    ) -> None:
        now = datetime.now(UTC)
        serialized = json.dumps(preferences, sort_keys=True)
        existing = self._session.scalar(
            select(AppSetting).where(AppSetting.key == _PREFERENCES_KEY),
        )
        if existing is None:
            self._session.add(
                AppSetting(key=_PREFERENCES_KEY, value_json=serialized, updated_at=now),
            )
        else:
            existing.value_json = serialized
            existing.updated_at = now

        self._session.add(
            AuditEvent(
                timestamp=now,
                actor=actor,
                action="settings.preferences.updated",
                resource=_PREFERENCES_KEY,
                result="success",
                correlation_id=correlation_id,
                details_json=json.dumps({"changed_fields": changed_fields}),
            ),
        )
        self._session.commit()
