"""Pydantic schemas for deterministic diagnosis and reproduction plans."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from guardian.modules.incidents.application.schemas import EvidenceItemSummary, IncidentSummary

DiagnosisSource = Literal["deterministic", "ai"]


class HypothesisItem(BaseModel):
    """Derived explanation candidate explicitly grounded in observed evidence IDs."""

    title: str
    rationale: str
    likelihood: Literal["low", "medium", "high"]
    evidence_refs: list[str]


class ReproductionPlan(BaseModel):
    """Controlled, read-only reproduction plan (never executes host commands directly)."""

    reproducible: bool
    mode: Literal["dry-run-plan", "sandbox-ready"]
    command: str | None
    rationale: str
    blocked_reason: str | None


class DiagnosisSummary(BaseModel):
    """Two-Layer Clarity diagnosis citing exact evidence items."""

    id: str
    incident_id: str
    project_id: str
    source: DiagnosisSource
    signature_id: str
    what_broke: str
    why: str
    next_step: str
    confidence: float = Field(ge=0.0, le=1.0)
    is_uncertain: bool
    missing_evidence: list[str]
    supporting_evidence_refs: list[str]
    contradicting_evidence_refs: list[str]
    hypotheses: list[HypothesisItem]
    reproduction_plan: ReproductionPlan
    created_at: datetime


class IncidentAnalyzeRequest(BaseModel):
    """Request parameters for POST /api/v1/incidents/{id}/analyze."""

    model_config = ConfigDict(extra="forbid")

    force_refresh: bool = False


class IncidentTimelineResponse(BaseModel):
    """Combined Two-Layer view keeping Observed Facts separate from Diagnoses."""

    incident: IncidentSummary
    observed_facts: list[EvidenceItemSummary]
    diagnoses: list[DiagnosisSummary]
