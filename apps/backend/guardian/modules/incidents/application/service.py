"""Deterministic incident correlation, anti-flap filtering, and lifecycle service."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import cast

from sqlalchemy.orm import Session

from guardian.core.exceptions import NotFoundError
from guardian.infrastructure.database.models import (
    AuditEvent,
    EvidenceItemRecord,
    IncidentRecord,
    ObservationRecord,
)
from guardian.modules.incidents.application.schemas import (
    AuditEventSummary,
    EvidenceItemSummary,
    IncidentDetailResponse,
    IncidentSeverity,
    IncidentSummary,
    IncidentTransitionRequest,
)
from guardian.modules.incidents.domain.state_machine import (
    IncidentStatus,
    validate_incident_transition,
)
from guardian.modules.incidents.infrastructure.repository import IncidentRepository
from guardian.modules.projects.application.schemas import ScheduleControls

_SEVERITY_MAP: dict[str, IncidentSeverity] = {
    "warning": "low",
    "error": "medium",
    "critical": "critical",
}


def compute_incident_fingerprint(project_id: str, signal_key: str) -> str:
    """Compute a stable correlation key for deduplicating repeated incidents."""
    raw = f"{project_id}:{signal_key}".encode()
    return hashlib.sha256(raw).hexdigest()[:32]


def _to_incident_summary(rec: IncidentRecord) -> IncidentSummary:
    return IncidentSummary(
        id=rec.id,
        project_id=rec.project_id,
        fingerprint=rec.fingerprint,
        title=rec.title,
        status=cast(IncidentStatus, rec.status),
        severity=cast(IncidentSeverity, rec.severity),
        occurrence_count=rec.occurrence_count,
        first_seen_at=rec.first_seen_at,
        last_seen_at=rec.last_seen_at,
        resolved_at=rec.resolved_at,
    )


def _to_evidence_summary(rec: EvidenceItemRecord) -> EvidenceItemSummary:
    return EvidenceItemSummary(
        id=rec.id,
        project_id=rec.project_id,
        source_type=rec.source_type,
        origin=rec.origin,
        observed_at=rec.observed_at,
        redacted=rec.redacted,
        integrity_sha256=rec.integrity_sha256,
        content_text=rec.content_text,
        metadata=cast(dict[str, object], json.loads(rec.metadata_json)),
    )


def _to_audit_summary(rec: AuditEvent) -> AuditEventSummary:
    return AuditEventSummary(
        id=rec.id,
        timestamp=rec.timestamp,
        actor=rec.actor,
        action=rec.action,
        resource=rec.resource,
        result=rec.result,
        correlation_id=rec.correlation_id,
        details=cast(dict[str, object], json.loads(rec.details_json)),
    )


class IncidentService:
    """Manage incident detection, deduplication, evidence ledger, and transitions (AI-free)."""

    def __init__(self, session: Session) -> None:
        self._repo = IncidentRepository(session)

    def correlate_observations(
        self,
        *,
        project_id: str,
        observations: list[ObservationRecord],
        schedule: ScheduleControls,
        correlation_id: str,
    ) -> list[IncidentSummary]:
        """Evaluate warning/error/critical observations with anti-flap & deduplication."""
        touched: dict[str, IncidentRecord] = {}
        window_start = datetime.now(UTC) - timedelta(seconds=schedule.anti_flap_window_sec)

        for obs in observations:
            if obs.severity not in _SEVERITY_MAP:
                continue

            recent_count = self._repo.count_recent_signal_observations(
                project_id=project_id,
                signal_key=obs.signal_key,
                since=window_start,
            )
            if obs.severity != "critical" and recent_count < schedule.anti_flap_failures:
                continue

            fingerprint = compute_incident_fingerprint(project_id, obs.signal_key)
            incident = self._repo.record_correlated_evidence(
                project_id=project_id,
                fingerprint=fingerprint,
                title=obs.summary,
                severity=_SEVERITY_MAP[obs.severity],
                source_type="observation",
                origin=obs.collector,
                content_text=obs.summary,
                metadata={
                    "observation_id": obs.id,
                    "signal_key": obs.signal_key,
                    "metrics": json.loads(obs.metrics_json),
                },
                observed_at=obs.observed_at,
                correlation_id=correlation_id,
            )
            touched[incident.id] = incident

        return [_to_incident_summary(rec) for rec in touched.values()]

    def list_incidents(
        self,
        *,
        project_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
    ) -> list[IncidentSummary]:
        return [
            _to_incident_summary(rec)
            for rec in self._repo.list_incidents(project_id=project_id, status=status, limit=limit)
        ]

    def get_incident_detail(self, incident_id: str) -> IncidentDetailResponse:
        rec = self._repo.get_by_id(incident_id)
        if rec is None:
            raise NotFoundError(f"Incident '{incident_id}' was not found.")
        evidence = self._repo.list_evidence_for_incident(incident_id)
        return IncidentDetailResponse(
            incident=_to_incident_summary(rec),
            evidence=[_to_evidence_summary(item) for item in evidence],
        )

    def list_evidence(self, incident_id: str) -> list[EvidenceItemSummary]:
        if self._repo.get_by_id(incident_id) is None:
            raise NotFoundError(f"Incident '{incident_id}' was not found.")
        return [
            _to_evidence_summary(item)
            for item in self._repo.list_evidence_for_incident(incident_id)
        ]

    def transition_incident(
        self,
        incident_id: str,
        payload: IncidentTransitionRequest,
        *,
        correlation_id: str,
    ) -> IncidentSummary:
        rec = self._repo.get_by_id(incident_id)
        if rec is None:
            raise NotFoundError(f"Incident '{incident_id}' was not found.")
        previous = rec.status
        validate_incident_transition(previous, payload.target_status)
        updated = self._repo.save_transition(
            incident=rec,
            previous_status=previous,
            target_status=payload.target_status,
            reason=payload.reason,
            correlation_id=correlation_id,
        )
        return _to_incident_summary(updated)

    def list_audit_events(self, *, limit: int = 50) -> list[AuditEventSummary]:
        return [_to_audit_summary(item) for item in self._repo.list_audit_events(limit=limit)]
