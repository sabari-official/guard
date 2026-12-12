"""Per-project history retention pruning (preserves audit, approval, & version logs)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.orm import Session

from guardian.infrastructure.database.models import (
    AuditEvent,
    IncidentRecord,
    ObservationRecord,
    VerificationRunRecord,
)
from guardian.modules.incidents.domain.state_machine import TERMINAL_INCIDENT_STATUSES
from guardian.modules.knowledge.application.schemas import RetentionPruneResponse
from guardian.modules.projects.application.service import ProjectService


class RetentionService:
    """Prune stale project observations and closed incidents cleanly per retention controls."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._projects = ProjectService(session)

    def prune_project_history(
        self,
        project_id: str,
        *,
        retention_days_override: int | None = None,
        correlation_id: str = "-",
    ) -> RetentionPruneResponse:
        self._projects.get_project(project_id)
        controls = self._projects.get_controls(project_id)
        days = retention_days_override or controls.retention.retention_days
        cutoff = datetime.now(UTC) - timedelta(days=days)

        obs_res = self._session.execute(
            delete(ObservationRecord).where(
                ObservationRecord.project_id == project_id,
                ObservationRecord.observed_at < cutoff,
            )
        )
        inc_res = self._session.execute(
            delete(IncidentRecord).where(
                IncidentRecord.project_id == project_id,
                IncidentRecord.status.in_(tuple(TERMINAL_INCIDENT_STATUSES)),
                IncidentRecord.last_seen_at < cutoff,
            )
        )
        ver_res = self._session.execute(
            delete(VerificationRunRecord).where(
                VerificationRunRecord.project_id == project_id,
                VerificationRunRecord.created_at < cutoff,
            )
        )

        deleted_obs = int(getattr(obs_res, "rowcount", 0) or 0)
        deleted_inc = int(getattr(inc_res, "rowcount", 0) or 0)
        deleted_ver = int(getattr(ver_res, "rowcount", 0) or 0)

        self._session.add(
            AuditEvent(
                timestamp=datetime.now(UTC),
                actor="retention_manager",
                action="retention.pruned",
                resource=project_id,
                result="success",
                correlation_id=correlation_id,
                details_json=json.dumps(
                    {
                        "retention_days": days,
                        "deleted_observations": deleted_obs,
                        "deleted_resolved_incidents": deleted_inc,
                        "deleted_verification_runs": deleted_ver,
                    }
                ),
            )
        )
        self._session.commit()

        return RetentionPruneResponse(
            project_id=project_id,
            deleted_observations=deleted_obs,
            deleted_resolved_incidents=deleted_inc,
            deleted_verification_runs=deleted_ver,
            cutoff_iso=cutoff.isoformat(),
        )
