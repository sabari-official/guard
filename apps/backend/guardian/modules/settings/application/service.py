"""Application service for non-secret Guardian preferences."""

from __future__ import annotations

from sqlalchemy.orm import Session

from guardian.modules.settings.application.schemas import AppPreferences, AppPreferencesUpdate
from guardian.modules.settings.infrastructure.repository import SettingsRepository


class SettingsService:
    """Validate and persist non-secret application preferences."""

    def __init__(self, session: Session) -> None:
        self._repo = SettingsRepository(session)

    def get_preferences(self) -> AppPreferences:
        stored = self._repo.load_preferences()
        return AppPreferences.model_validate(stored)

    def update_preferences(
        self,
        patch: AppPreferencesUpdate,
        *,
        correlation_id: str,
    ) -> AppPreferences:
        current = self.get_preferences()
        updates = patch.model_dump(exclude_none=True)
        merged = current.model_copy(update=updates)
        if updates:
            self._repo.save_preferences(
                merged.model_dump(mode="json"),
                changed_fields=sorted(updates.keys()),
                correlation_id=correlation_id,
            )
        return merged
