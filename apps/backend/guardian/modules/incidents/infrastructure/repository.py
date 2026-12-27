"""SQLite repository for Incidents, Evidence Ledger, and Audit Events."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from guardian.core.redaction import redact_text, redact_value
from guardian.infrastructure.database.models import (
    AuditEvent,
    EvidenceItemRecord,
    IncidentEvidenceRecord,
    IncidentRecord,
    ObservationRecord,
)
from guardian.modules.incidents.domain.state_machine import (
    OPEN_INCIDENT_STATUSES,
    TERMINAL_INCIDENT_STATUSES,
)


class IncidentRepository:
    """Persist incidents, immutable evidence items, links, and audit events."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_incidents(
        self,
        *,
        project_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
    ) -> list[IncidentRecord]:
        stmt = select(IncidentRecord)
        if project_id is not None:
            stmt = stmt.where(IncidentRecord.project_id == project_id)
        if status is not None:
            stmt = stmt.where(IncidentRecord.status == status)
        stmt = stmt.order_by(desc(IncidentRecord.last_seen_at)).limit(limit)
        return list(self._session.scalars(stmt).all())

    def get_by_id(self, incident_id: str) -> IncidentRecord | None:
        return self._session.scalar(select(IncidentRecord).where(IncidentRecord.id == incident_id))

    def list_evidence_for_incident(self, incident_id: str) -> list[EvidenceItemRecord]:
        stmt = (
            select(EvidenceItemRecord)
            .join(
                IncidentEvidenceRecord,
                IncidentEvidenceRecord.evidence_id == EvidenceItemRecord.id,
            )
            .where(IncidentEvidenceRecord.incident_id == incident_id)
            .order_by(desc(EvidenceItemRecord.observed_at))
        )
        return list(self._session.scalars(stmt).all())

    def find_open_by_fingerprint(self, project_id: str, fingerprint: str) -> IncidentRecord | None:
        stmt = (
            select(IncidentRecord)
            .where(
                IncidentRecord.project_id == project_id,
                IncidentRecord.fingerprint == fingerprint,
                IncidentRecord.status.in_(tuple(OPEN_INCIDENT_STATUSES)),
            )
            .order_by(desc(IncidentRecord.last_seen_at))
            .limit(1)
        )
        return self._session.scalar(stmt)

    def count_recent_signal_observations(
        self,
        *,
        project_id: str,
        signal_key: str,
        since: datetime,
    ) -> int:
        stmt = select(func.count(ObservationRecord.id)).where(
            ObservationRecord.project_id == project_id,
            ObservationRecord.signal_key == signal_key,
            ObservationRecord.observed_at >= since,
        )
        return int(self._session.scalar(stmt) or 0)

    def record_correlated_evidence(
        self,
        *,
        project_id: str,
        fingerprint: str,
        title: str,
        severity: str,
        source_type: str,
        origin: str,
        content_text: str,
        metadata: dict[str, object],
        observed_at: datetime,
        correlation_id: str,
    ) -> IncidentRecord:
        now = datetime.now(UTC)
        redacted_content = redact_text(content_text)[:8192]
        integrity_hash = hashlib.sha256(redacted_content.encode("utf-8")).hexdigest()

        evidence = EvidenceItemRecord(
            id=str(uuid4()),
            project_id=project_id,
            source_type=source_type,
            origin=origin,
            observed_at=observed_at,
            redacted=True,
            integrity_sha256=integrity_hash,
            content_text=redacted_content,
            metadata_json=json.dumps(redact_value(metadata)),
        )
        self._session.add(evidence)

        existing = self.find_open_by_fingerprint(project_id, fingerprint)
        if existing is None:
            incident = IncidentRecord(
                id=str(uuid4()),
                project_id=project_id,
                fingerprint=fingerprint,
                title=redact_text(title)[:240],
                status="detected",
                severity=severity,
                occurrence_count=1,
                first_seen_at=observed_at,
                last_seen_at=observed_at,
                resolved_at=None,
            )
            self._session.add(incident)
            action = "incident.detected"
        else:
            incident = existing
            incident.occurrence_count += 1
            incident.last_seen_at = observed_at
            if severity in {"high", "critical"}:
                incident.severity = severity
            action = "incident.deduplicated"

        self._session.add(
            IncidentEvidenceRecord(
                incident_id=incident.id,
                evidence_id=evidence.id,
                linked_at=now,
            )
        )
        self._session.add(
            AuditEvent(
                timestamp=now,
                actor="correlator",
                action=action,
                resource=incident.id,
                result="success",
                correlation_id=correlation_id,
                details_json=json.dumps(
                    {
                        "project_id": project_id,
                        "fingerprint": fingerprint,
                        "occurrence_count": incident.occurrence_count,
                        "evidence_id": evidence.id,
                    }
                ),
            )
        )
        self._session.commit()
        return incident

    def attach_evidence_to_incident(
        self,
        *,
        incident_id: str,
        project_id: str,
        source_type: str,
        origin: str,
        content_text: str,
        metadata: dict[str, object],
        observed_at: datetime,
    ) -> EvidenceItemRecord:
        """Attach supplemental redacted evidence (e.g. change_delta) without altering count."""
        now = datetime.now(UTC)
        redacted_content = redact_text(content_text)[:8192]
        integrity_hash = hashlib.sha256(redacted_content.encode("utf-8")).hexdigest()

        evidence = EvidenceItemRecord(
            id=str(uuid4()),
            project_id=project_id,
            source_type=source_type,
            origin=origin,
            observed_at=observed_at,
            redacted=True,
            integrity_sha256=integrity_hash,
            content_text=redacted_content,
            metadata_json=json.dumps(redact_value(metadata)),
        )
        self._session.add(evidence)
        self._session.flush()
        self._session.add(
            IncidentEvidenceRecord(
                incident_id=incident_id,
                evidence_id=evidence.id,
                linked_at=now,
            )
        )
        self._session.commit()
        self._session.refresh(evidence)
        return evidence

    def save_transition(
        self,
        *,
        incident: IncidentRecord,
        previous_status: str,
        target_status: str,
        reason: str | None,
        correlation_id: str,
    ) -> IncidentRecord:
        now = datetime.now(UTC)
        incident.status = target_status
        if target_status in TERMINAL_INCIDENT_STATUSES and incident.resolved_at is None:
            incident.resolved_at = now
        elif target_status in OPEN_INCIDENT_STATUSES:
            incident.resolved_at = None

        self._session.add(
            AuditEvent(
                timestamp=now,
                actor="developer",
                action="incident.status.transitioned",
                resource=incident.id,
                result="success",
                correlation_id=correlation_id,
                details_json=json.dumps(
                    {
                        "from": previous_status,
                        "to": target_status,
                        "reason": redact_text(reason or ""),
                    }
                ),
            )
        )
        self._session.commit()
        return incident

    def list_audit_events(self, *, limit: int = 50) -> list[AuditEvent]:
        stmt = select(AuditEvent).order_by(desc(AuditEvent.id)).limit(limit)
        return list(self._session.scalars(stmt).all())
