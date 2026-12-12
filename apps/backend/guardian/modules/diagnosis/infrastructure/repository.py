"""SQLAlchemy repository for evidence-grounded diagnoses."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from guardian.core.redaction import redact_text
from guardian.infrastructure.database.models import AuditEvent, DiagnosisRecord


class DiagnosisRepository:
    """Persist and query derived diagnosis records transactionally."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_for_incident(self, incident_id: str) -> list[DiagnosisRecord]:
        stmt = (
            select(DiagnosisRecord)
            .where(DiagnosisRecord.incident_id == incident_id)
            .order_by(DiagnosisRecord.created_at.desc())
        )
        return list(self._session.scalars(stmt).all())

    def get_latest_for_incident(self, incident_id: str) -> DiagnosisRecord | None:
        stmt = (
            select(DiagnosisRecord)
            .where(DiagnosisRecord.incident_id == incident_id)
            .order_by(DiagnosisRecord.created_at.desc())
            .limit(1)
        )
        return self._session.scalar(stmt)

    def create_diagnosis(
        self,
        *,
        incident_id: str,
        project_id: str,
        source: str,
        signature_id: str,
        what_broke: str,
        why: str,
        next_step: str,
        confidence: float,
        is_uncertain: bool,
        missing_evidence: list[str],
        supporting_evidence_refs: list[str],
        contradicting_evidence_refs: list[str],
        hypotheses: list[dict[str, object]],
        reproduction_plan: dict[str, object],
        correlation_id: str,
    ) -> DiagnosisRecord:
        record = DiagnosisRecord(
            id=str(uuid.uuid4()),
            incident_id=incident_id,
            project_id=project_id,
            source=source,
            signature_id=signature_id,
            what_broke=redact_text(what_broke),
            why=redact_text(why),
            next_step=redact_text(next_step),
            confidence=confidence,
            is_uncertain=is_uncertain,
            missing_evidence_json=json.dumps([redact_text(m) for m in missing_evidence]),
            supporting_evidence_refs_json=json.dumps(supporting_evidence_refs),
            contradicting_evidence_refs_json=json.dumps(contradicting_evidence_refs),
            hypotheses_json=json.dumps(hypotheses),
            reproduction_plan_json=json.dumps(reproduction_plan),
            created_at=datetime.now(UTC),
        )
        self._session.add(record)
        self._session.add(
            AuditEvent(
                timestamp=datetime.now(UTC),
                actor="diagnosis_engine",
                action="diagnosis.deterministic.completed",
                resource=incident_id,
                result="uncertain" if is_uncertain else "matched",
                correlation_id=correlation_id,
                details_json=json.dumps(
                    {
                        "diagnosis_id": record.id,
                        "signature_id": signature_id,
                        "confidence": confidence,
                        "supporting_evidence_count": len(supporting_evidence_refs),
                    }
                ),
            )
        )
        self._session.commit()
        self._session.refresh(record)
        return record
