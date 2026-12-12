"""Evidence-grounded diagnosis & controlled reproduction service (AI-free in Phase 5)."""

from __future__ import annotations

import json
from typing import cast

from sqlalchemy.orm import Session

from guardian.core.exceptions import ConflictError
from guardian.infrastructure.database.models import DiagnosisRecord
from guardian.modules.diagnosis.application.schemas import (
    DiagnosisSource,
    DiagnosisSummary,
    HypothesisItem,
    IncidentTimelineResponse,
    ReproductionPlan,
)
from guardian.modules.diagnosis.domain.signatures import match_deterministic_signatures
from guardian.modules.diagnosis.infrastructure.repository import DiagnosisRepository
from guardian.modules.incidents.application.schemas import IncidentTransitionRequest
from guardian.modules.incidents.application.service import IncidentService
from guardian.modules.projects.application.service import ProjectService
from guardian.modules.reproduction.application.planner import ReproductionPlanner


def _to_diagnosis_summary(record: DiagnosisRecord) -> DiagnosisSummary:
    hypotheses_raw = cast(list[dict[str, object]], json.loads(record.hypotheses_json))
    repro_raw = cast(dict[str, object], json.loads(record.reproduction_plan_json))
    return DiagnosisSummary(
        id=record.id,
        incident_id=record.incident_id,
        project_id=record.project_id,
        source=cast(DiagnosisSource, record.source),
        signature_id=record.signature_id,
        what_broke=record.what_broke,
        why=record.why,
        next_step=record.next_step,
        confidence=record.confidence,
        is_uncertain=record.is_uncertain,
        missing_evidence=cast(list[str], json.loads(record.missing_evidence_json)),
        supporting_evidence_refs=cast(list[str], json.loads(record.supporting_evidence_refs_json)),
        contradicting_evidence_refs=cast(
            list[str], json.loads(record.contradicting_evidence_refs_json)
        ),
        hypotheses=[HypothesisItem.model_validate(item) for item in hypotheses_raw],
        reproduction_plan=ReproductionPlan.model_validate(repro_raw),
        created_at=record.created_at,
    )


def _validate_evidence_grounding(
    *,
    allowed_ids: set[str],
    supporting_refs: list[str],
    contradicting_refs: list[str],
    hypotheses: list[HypothesisItem],
) -> None:
    """Fail closed if any cited evidence reference does not belong to the incident."""
    all_refs = set(supporting_refs) | set(contradicting_refs)
    for hyp in hypotheses:
        all_refs.update(hyp.evidence_refs)

    unknown = sorted(all_refs - allowed_ids)
    if unknown:
        raise ConflictError(
            f"Diagnosis cited non-existent evidence_refs: {', '.join(unknown)}.",
        )


class DiagnosisService:
    """Run deterministic 0-token signature matching and build controlled reproduction plans."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._repo = DiagnosisRepository(session)
        self._incidents = IncidentService(session)
        self._projects = ProjectService(session)
        self._planner = ReproductionPlanner()

    def analyze_incident(
        self,
        incident_id: str,
        *,
        force_refresh: bool = False,
        correlation_id: str = "-",
    ) -> DiagnosisSummary:
        """Analyze an incident deterministically, verify evidence grounding, and persist result."""
        if not force_refresh:
            existing = self._repo.get_latest_for_incident(incident_id)
            if existing is not None:
                return _to_diagnosis_summary(existing)

        detail = self._incidents.get_incident_detail(incident_id)
        project_summary = self._projects.get_project(detail.incident.project_id)
        controls = self._projects.get_controls(detail.incident.project_id)

        evidence = detail.evidence
        match = match_deterministic_signatures(evidence)
        repro_plan = self._planner.build_plan(
            evidence=evidence,
            controls=controls,
            suggested_commands=project_summary.discovery.suggested_commands,
        )

        allowed_ids = {ev.id for ev in evidence}
        _validate_evidence_grounding(
            allowed_ids=allowed_ids,
            supporting_refs=match.supporting_evidence_refs,
            contradicting_refs=match.contradicting_evidence_refs,
            hypotheses=match.hypotheses,
        )

        created = self._repo.create_diagnosis(
            incident_id=incident_id,
            project_id=detail.incident.project_id,
            source="deterministic",
            signature_id=match.signature_id,
            what_broke=match.what_broke,
            why=match.why,
            next_step=match.next_step,
            confidence=match.confidence,
            is_uncertain=match.is_uncertain,
            missing_evidence=match.missing_evidence,
            supporting_evidence_refs=match.supporting_evidence_refs,
            contradicting_evidence_refs=match.contradicting_evidence_refs,
            hypotheses=[h.model_dump() for h in match.hypotheses],
            reproduction_plan=repro_plan.model_dump(),
            correlation_id=correlation_id,
        )

        # Advance active incident lifecycle according to deterministic certainty.
        status = detail.incident.status
        if status == "detected":
            self._incidents.transition_incident(
                incident_id,
                IncidentTransitionRequest(
                    target_status="triaged",
                    reason=f"Deterministic signature check ({match.signature_id})",
                ),
                correlation_id=correlation_id,
            )
            status = "triaged"
        if status == "triaged" and not match.is_uncertain:
            self._incidents.transition_incident(
                incident_id,
                IncidentTransitionRequest(
                    target_status="diagnosed",
                    reason=f"Matched deterministic rule {match.signature_id}",
                ),
                correlation_id=correlation_id,
            )

        return _to_diagnosis_summary(created)

    def list_diagnoses(self, incident_id: str) -> list[DiagnosisSummary]:
        """List stored diagnoses for an incident after confirming incident exists."""
        self._incidents.get_incident_detail(incident_id)
        return [_to_diagnosis_summary(row) for row in self._repo.list_for_incident(incident_id)]

    def get_timeline(self, incident_id: str) -> IncidentTimelineResponse:
        """Return Two-Layer view keeping Observed Facts separate from Diagnoses."""
        detail = self._incidents.get_incident_detail(incident_id)
        diagnoses = [
            _to_diagnosis_summary(row) for row in self._repo.list_for_incident(incident_id)
        ]
        return IncidentTimelineResponse(
            incident=detail.incident,
            observed_facts=detail.evidence,
            diagnoses=diagnoses,
        )
