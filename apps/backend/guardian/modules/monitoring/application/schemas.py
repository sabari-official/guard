"""Monitoring schemas for resources, observations, OTLP, and CLI ingestion."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ResourceStatus = Literal["healthy", "degraded", "sleeping", "stale", "error"]
ObservationSeverity = Literal["info", "warning", "error", "critical"]


class MonitoredResourceSummary(BaseModel):
    """Current status of an enabled monitored resource for a project."""

    id: str
    project_id: str
    resource_type: str
    target: str
    status: ResourceStatus
    last_checked_at: datetime
    details: dict[str, object] = Field(default_factory=dict)


class ObservationSummary(BaseModel):
    """Redacted raw observation persisted without AI."""

    id: str
    project_id: str
    collector: str
    severity: ObservationSeverity
    signal_key: str
    summary: str
    metrics: dict[str, object] = Field(default_factory=dict)
    observed_at: datetime


class MonitoringCheckResponse(BaseModel):
    """Result of executing enabled collectors for a project."""

    project_id: str
    slept: bool
    sleep_reason: str | None = None
    recommended_interval_sec: int
    resources: list[MonitoredResourceSummary]
    observations: list[ObservationSummary]


class OtlpIngestRequest(BaseModel):
    """Loopback OTLP telemetry ingestion payload (opt-in per project)."""

    model_config = ConfigDict(extra="forbid")

    project_id: str
    service_name: str = Field(min_length=1, max_length=120)
    severity: ObservationSeverity = "info"
    message: str = Field(min_length=1, max_length=4000)
    attributes: dict[str, object] = Field(default_factory=dict)


class CliObservationIngest(BaseModel):
    """Wrapped command execution report sent by `guardian run -- <cmd>`."""

    model_config = ConfigDict(extra="forbid")

    command: str = Field(min_length=1, max_length=500)
    exit_code: int
    duration_ms: int = Field(ge=0)
    output_tail: str = Field(default="", max_length=16384)
