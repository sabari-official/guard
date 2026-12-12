"""Structured incident history search without vector databases (ADR-007)."""

from __future__ import annotations

from typing import cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from guardian.infrastructure.database.models import (
    DiagnosisRecord,
    IncidentRecord,
    RepairPlanRecord,
)
from guardian.modules.incidents.domain.state_machine import IncidentStatus
from guardian.modules.knowledge.application.schemas import KnowledgeEntrySummary


class KnowledgeService:
    """Query structured verified incidents, diagnoses, and applied repairs."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def search_history(
        self,
        *,
        query: str | None = None,
        project_id: str | None = None,
        signature_id: str | None = None,
        status: str | None = None,
        limit: int = 30,
    ) -> list[KnowledgeEntrySummary]:
        stmt = select(IncidentRecord).order_by(IncidentRecord.last_seen_at.desc())
        if project_id:
            stmt = stmt.where(IncidentRecord.project_id == project_id)
        if status:
            stmt = stmt.where(IncidentRecord.status == status)

        incidents = list(self._session.scalars(stmt.limit(200)).all())
        if not incidents:
            return []

        inc_ids = [inc.id for inc in incidents]
        diag_rows = list(
            self._session.scalars(
                select(DiagnosisRecord)
                .where(DiagnosisRecord.incident_id.in_(inc_ids))
                .order_by(DiagnosisRecord.created_at.desc())
            ).all()
        )
        latest_diag: dict[str, DiagnosisRecord] = {}
        for diag in diag_rows:
            if diag.incident_id not in latest_diag:
                latest_diag[diag.incident_id] = diag

        repair_rows = list(
            self._session.scalars(
                select(RepairPlanRecord)
                .where(RepairPlanRecord.incident_id.in_(inc_ids))
                .order_by(RepairPlanRecord.updated_at.desc())
            ).all()
        )
        best_repair: dict[str, RepairPlanRecord] = {}
        for rep in repair_rows:
            prev = best_repair.get(rep.incident_id)
            if prev is None or (rep.status == "applied" and prev.status != "applied"):
                best_repair[rep.incident_id] = rep

        needle = (query or "").strip().lower()
        results: list[KnowledgeEntrySummary] = []

        for inc in incidents:
            matched_diag = latest_diag.get(inc.id)
            matched_repair = best_repair.get(inc.id)

            sig = matched_diag.signature_id if matched_diag else None
            if signature_id and sig != signature_id:
                continue

            resolution = (
                matched_repair.rationale
                if matched_repair is not None
                else (matched_diag.next_step if matched_diag is not None else None)
            )
            searchable = " ".join(
                part
                for part in (
                    inc.title,
                    inc.fingerprint,
                    sig or "",
                    matched_diag.what_broke if matched_diag else "",
                    matched_diag.why if matched_diag else "",
                    resolution or "",
                )
                if part
            ).lower()
            if needle and needle not in searchable:
                continue

            results.append(
                KnowledgeEntrySummary(
                    incident_id=inc.id,
                    project_id=inc.project_id,
                    fingerprint=inc.fingerprint,
                    title=inc.title,
                    signature_id=sig,
                    resolution_summary=resolution,
                    status=cast(IncidentStatus, inc.status),
                    occurrence_count=inc.occurrence_count,
                    verified_repair_id=(
                        matched_repair.id
                        if matched_repair and matched_repair.status == "applied"
                        else None
                    ),
                    last_seen_at=inc.last_seen_at,
                    resolved_at=inc.resolved_at,
                )
            )
            if len(results) >= limit:
                break

        return results
