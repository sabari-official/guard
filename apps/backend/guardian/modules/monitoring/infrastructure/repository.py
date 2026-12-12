"""SQLite repository for monitored resources and redacted observations."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import delete, desc, select
from sqlalchemy.orm import Session

from guardian.core.redaction import redact_text, redact_value
from guardian.infrastructure.database.models import (
    AuditEvent,
    MonitoredResourceRecord,
    ObservationRecord,
)
from guardian.modules.monitoring.infrastructure.collectors import (
    CollectedObservation,
    CollectedResource,
)


class MonitoringRepository:
    """Persist monitored resource states and raw redacted observations."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_resources(self, project_id: str) -> list[MonitoredResourceRecord]:
        stmt = (
            select(MonitoredResourceRecord)
            .where(MonitoredResourceRecord.project_id == project_id)
            .order_by(MonitoredResourceRecord.resource_type.asc())
        )
        return list(self._session.scalars(stmt).all())

    def list_observations(self, project_id: str, *, limit: int = 50) -> list[ObservationRecord]:
        stmt = (
            select(ObservationRecord)
            .where(ObservationRecord.project_id == project_id)
            .order_by(desc(ObservationRecord.observed_at))
            .limit(limit)
        )
        return list(self._session.scalars(stmt).all())

    def save_check_results(
        self,
        *,
        project_id: str,
        resources: list[CollectedResource],
        observations: list[CollectedObservation],
        correlation_id: str,
        slept: bool,
    ) -> tuple[list[MonitoredResourceRecord], list[ObservationRecord]]:
        now = datetime.now(UTC)

        # Replace current monitored resource state snapshot for this project cleanly.
        self._session.execute(
            delete(MonitoredResourceRecord).where(MonitoredResourceRecord.project_id == project_id)
        )

        saved_resources: list[MonitoredResourceRecord] = []
        for res in resources:
            rec = MonitoredResourceRecord(
                id=str(uuid4()),
                project_id=project_id,
                resource_type=res.resource_type,
                target=redact_text(res.target)[:512],
                status=res.status,
                last_checked_at=now,
                details_json=json.dumps(redact_value(res.details)),
            )
            self._session.add(rec)
            saved_resources.append(rec)

        saved_observations: list[ObservationRecord] = []
        for obs in observations:
            obs_rec = ObservationRecord(
                id=str(uuid4()),
                project_id=project_id,
                collector=obs.collector,
                severity=obs.severity,
                signal_key=obs.signal_key[:160],
                summary=redact_text(obs.summary),
                metrics_json=json.dumps(redact_value(obs.metrics)),
                observed_at=now,
            )
            self._session.add(obs_rec)
            saved_observations.append(obs_rec)

        self._session.add(
            AuditEvent(
                timestamp=now,
                actor="monitor",
                action="monitoring.check.executed",
                resource=project_id,
                result="slept" if slept else "success",
                correlation_id=correlation_id,
                details_json=json.dumps(
                    {
                        "resource_count": len(saved_resources),
                        "observation_count": len(saved_observations),
                    }
                ),
            )
        )
        self._session.commit()
        return saved_resources, saved_observations

    def add_single_observation(
        self,
        *,
        project_id: str,
        obs: CollectedObservation,
        actor: str,
        action: str,
        correlation_id: str,
    ) -> ObservationRecord:
        now = datetime.now(UTC)
        obs_rec = ObservationRecord(
            id=str(uuid4()),
            project_id=project_id,
            collector=obs.collector,
            severity=obs.severity,
            signal_key=obs.signal_key[:160],
            summary=redact_text(obs.summary),
            metrics_json=json.dumps(redact_value(obs.metrics)),
            observed_at=now,
        )
        self._session.add(obs_rec)
        self._session.add(
            AuditEvent(
                timestamp=now,
                actor=actor,
                action=action,
                resource=project_id,
                result="success",
                correlation_id=correlation_id,
                details_json=json.dumps({"signal_key": obs_rec.signal_key}),
            )
        )
        self._session.commit()
        return obs_rec
