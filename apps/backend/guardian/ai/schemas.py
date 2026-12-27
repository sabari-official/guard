"""Pydantic schemas aligned with packages/contracts/json-schema/ai.schema.json."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ProviderName = Literal["gemini", "groq", "openrouter", "cloudflare"]
AgentRole = Literal["triage", "diagnosis", "repair", "verification"]
AgentTopology = Literal["four_role_sequential", "single_agent_baseline"]
RepairRiskHint = Literal["low", "medium", "high", "unknown"]


class ProviderStatusItem(BaseModel):
    """Non-secret runtime eligibility view for a candidate free provider."""

    provider: ProviderName
    model_id: str
    tier: str
    has_credential: bool
    billing_verified_zero: bool
    eligible: bool
    reason: str


class ProvidersStatusResponse(BaseModel):
    """Global AI policy and free provider availability summary."""

    ai_enabled: bool
    paid_providers_allowed: bool
    providers: list[ProviderStatusItem]


class ProviderHarnessTestResponse(BaseModel):
    """Non-secret connectivity test result for a configured ₹0 provider key."""

    provider: ProviderName
    model_id: str
    ok: bool
    latency_ms: int
    message: str
    billing_verified_zero: bool


class ProviderKeyUpdateRequest(BaseModel):
    """Write-only API key payload persisted directly into Windows Credential Manager."""

    model_config = ConfigDict(extra="forbid")

    provider: ProviderName
    api_key: str = Field(min_length=8, max_length=512)

    @field_validator("api_key")
    @classmethod
    def _reject_blank(cls, value: str) -> str:
        stripped = value.strip()
        if len(stripped) < 8:
            raise ValueError("API key must contain at least 8 non-whitespace characters.")
        return stripped


class ProviderUsageSummary(BaseModel):
    """Accounting summary for provider attempts."""

    id: str
    project_id: str
    incident_id: str | None
    provider_name: ProviderName
    model_id: str
    outcome: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    billing_verified_zero: bool
    latency_ms: int
    created_at: datetime


class AgentRoleOutput(BaseModel):
    """Common agent contract required by docs/ai/AGENT_DESIGN.md."""

    task_id: str
    incident_id: str
    role: AgentRole
    summary: str
    claims: list[str]
    evidence_refs: list[str]
    alternatives: list[str]
    confidence: float = Field(ge=0.0, le=1.0)
    recommended_next_step: str
    limitations: list[str]
    proposed_diff: str | None = None
    risk_hint: RepairRiskHint | None = None
    target_files: list[str] = Field(default_factory=list)


class OrchestrationRunSummary(BaseModel):
    """Orchestrator execution outcome across single-agent or 4-role pipelines."""

    id: str
    incident_id: str
    project_id: str
    topology: AgentTopology
    status: Literal["completed", "queued", "failed"]
    provider_name: ProviderName | None
    model_id: str | None
    roles_executed: int
    steps: list[AgentRoleOutput]
    diagnosis_id: str | None
    queued_reason: str | None
    latency_ms: int
    created_at: datetime
    generated_repair_id: str | None = None
    generated_repair_status: str | None = None
    generated_repair_error: str | None = None


class OrchestrateIncidentRequest(BaseModel):
    """Request parameters for POST /api/v1/incidents/{id}/orchestrate."""

    model_config = ConfigDict(extra="forbid")

    topology: AgentTopology = "four_role_sequential"
    bypass_deterministic: bool = False
    auto_create_repair: bool = True
