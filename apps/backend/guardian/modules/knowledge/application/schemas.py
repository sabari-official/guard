"""Pydantic schemas aligned with packages/contracts/json-schema/analytics.schema.json."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from guardian.modules.incidents.domain.state_machine import IncidentStatus


class SignatureCountItem(BaseModel):
    """Recurring diagnosis signature frequency entry."""

    signature_id: str
    count: int


class KnowledgeEntrySummary(BaseModel):
    """Searchable structured incident memory item (zero vector DB)."""

    incident_id: str
    project_id: str
    fingerprint: str
    title: str
    signature_id: str | None
    resolution_summary: str | None
    status: IncidentStatus
    occurrence_count: int
    verified_repair_id: str | None
    last_seen_at: datetime
    resolved_at: datetime | None


class OperationalMetricsSummary(BaseModel):
    """Common or Per-Project operational reliability & AI quota metrics."""

    scope: Literal["global", "project"]
    project_id: str | None
    total_incidents: int
    resolved_incidents: int
    open_incidents: int
    total_repairs: int
    applied_repairs: int
    rolled_back_repairs: int
    rejected_repairs: int
    patch_acceptance_rate: float
    verification_runs_total: int
    verification_runs_passed: int
    verification_pass_rate: float
    ai_calls_succeeded: int
    ai_calls_blocked_or_queued: int
    billing_verified_zero: bool
    top_recurring_signatures: list[SignatureCountItem]


class DiagnosticBundleExportResponse(BaseModel):
    """Secret-redacted diagnostic bundle export metadata."""

    bundle_id: str
    project_id: str | None
    bundle_path: str
    files_included: list[str]
    total_bytes: int
    secrets_redacted: bool
    created_at: datetime


class RetentionPruneRequest(BaseModel):
    """Optional override for per-project retention pruning."""

    model_config = ConfigDict(extra="forbid")

    retention_days: int | None = Field(default=None, ge=1, le=365)


class RetentionPruneResponse(BaseModel):
    """Summary of pruned historical records with audit/version history preserved."""

    project_id: str
    deleted_observations: int
    deleted_resolved_incidents: int
    deleted_verification_runs: int
    cutoff_iso: str
