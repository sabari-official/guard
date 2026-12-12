"""Pydantic schemas for Incidents, Evidence Ledger, and Audit queries."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from guardian.modules.incidents.domain.state_machine import IncidentStatus

IncidentSeverity = Literal["low", "medium", "high", "critical"]


class EvidenceItemSummary(BaseModel):
    """Immutable redacted evidence record with provenance and integrity hash."""

    id: str
    project_id: str
    source_type: str
    origin: str
    observed_at: datetime
    redacted: bool
    integrity_sha256: str
    content_text: str
    metadata: dict[str, object] = Field(default_factory=dict)


class IncidentSummary(BaseModel):
    """Correlated incident overview."""

    id: str
    project_id: str
    fingerprint: str
    title: str
    status: IncidentStatus
    severity: IncidentSeverity
    occurrence_count: int
    first_seen_at: datetime
    last_seen_at: datetime
    resolved_at: datetime | None


class IncidentDetailResponse(BaseModel):
    """Incident details together with linked immutable evidence records."""

    incident: IncidentSummary
    evidence: list[EvidenceItemSummary]


class IncidentTransitionRequest(BaseModel):
    """Validated lifecycle status transition request."""

    model_config = ConfigDict(extra="forbid")

    target_status: IncidentStatus
    reason: str | None = Field(default=None, max_length=500)


class AuditEventSummary(BaseModel):
    """Audit trail record for security-sensitive and lifecycle events."""

    id: int
    timestamp: datetime
    actor: str
    action: str
    resource: str
    result: str
    correlation_id: str
    details: dict[str, object] = Field(default_factory=dict)
