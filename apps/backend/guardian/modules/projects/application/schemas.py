"""Projects, Per-Project Controls, Discovery, and Dashboard Pydantic schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ProjectStatus = Literal["active", "paused", "archived"]
StackPreset = Literal[
    "auto",
    "python-fastapi",
    "node-react-vite",
    "fullstack",
    "docker-compose",
    "custom",
]
ActivityMode = Literal["process-aware", "always-on", "manual"]
VerificationDepth = Literal["failing-test", "affected-module", "full-suite"]
MaxAutoRisk = Literal["low", "medium"]
SandboxNetworkMode = Literal["none", "internal"]
VersioningMode = Literal["surgical-commit", "repair-branch", "snapshot-only"]

DEFAULT_IGNORED_PATHS = ["node_modules/**", ".venv/**", "dist/**", "build/**", ".git/**"]
DEFAULT_PROTECTED_CORE_FILES = [".env*", "**/auth/**", "**/migrations/**"]


class ProjectModes(BaseModel):
    """Primary per-project action checkboxes."""

    model_config = ConfigDict(extra="forbid")

    monitoring_only: bool = True
    ai_diagnosis: bool = False
    fix_in_sandbox: bool = False
    allow_safe_restart: bool = False

    @model_validator(mode="after")
    def _validate_mode_compatibility(self) -> ProjectModes:
        if self.monitoring_only and (self.ai_diagnosis or self.fix_in_sandbox):
            raise ValueError(
                "Monitoring Only cannot be enabled together with AI Diagnosis or Fix in Sandbox."
            )
        return self


class MonitorControls(BaseModel):
    """Selectable per-project monitoring signals."""

    model_config = ConfigDict(extra="forbid")

    watch_processes: bool = True
    process_patterns: list[str] = Field(default_factory=list)
    watch_ports: bool = False
    ports: list[int] = Field(default_factory=list)
    watch_logs: bool = False
    log_paths: list[str] = Field(default_factory=list)
    log_filter_regex: str | None = None
    watch_http_health: bool = False
    health_urls: list[str] = Field(default_factory=list)
    health_interval_sec: int = Field(default=30, ge=5, le=3600)
    watch_db_probe: bool = False
    watch_config_git_drift: bool = True
    watch_otlp: bool = False
    watch_resources: bool = True
    cpu_threshold_pct: int = Field(default=85, ge=10, le=100)
    ram_threshold_mb: int = Field(default=2048, ge=128, le=65536)


class ScheduleControls(BaseModel):
    """Run schedule, anti-flap, and laptop power guards."""

    model_config = ConfigDict(extra="forbid")

    activity_mode: ActivityMode = "process-aware"
    pause_on_battery: bool = True
    battery_threshold_pct: int = Field(default=25, ge=5, le=90)
    pause_on_high_ram: bool = True
    ram_pause_threshold_pct: int = Field(default=80, ge=40, le=98)
    anti_flap_failures: int = Field(default=2, ge=1, le=20)
    anti_flap_window_sec: int = Field(default=30, ge=5, le=600)
    quiet_hours_enabled: bool = False


class SandboxControls(BaseModel):
    """Isolated sandbox execution, blast-radius, and auto-rebase controls."""

    model_config = ConfigDict(extra="forbid")

    allowed_commands: list[str] = Field(default_factory=list)
    verification_depth: VerificationDepth = "affected-module"
    strict_verification_gate: bool = True
    max_files_changed: int = Field(default=5, ge=1, le=25)
    max_lines_changed: int = Field(default=150, ge=10, le=1000)
    max_auto_risk: MaxAutoRisk = "medium"
    network_mode: SandboxNetworkMode = "none"
    auto_rebase_pending: bool = True


class AiPolicyControls(BaseModel):
    """Per-project free-only AI quota, deterministic-first, and privacy controls."""

    model_config = ConfigDict(extra="forbid")

    free_ai_enabled: bool = False
    deterministic_first: bool = True
    daily_quota_cap: int = Field(default=20, ge=0, le=500)
    cooldown_minutes: int = Field(default=10, ge=1, le=1440)
    max_log_lines: int = Field(default=100, ge=10, le=500)
    redaction_patterns: list[str] = Field(default_factory=list)
    outbound_consent_granted: bool = False


class VersioningControls(BaseModel):
    """Local Git versioning and post-apply stabilization rules."""

    model_config = ConfigDict(extra="forbid")

    versioning_mode: VersioningMode = "surgical-commit"
    commit_prefix: str = Field(default="fix(guardian):", min_length=1, max_length=64)
    stabilization_minutes: int = Field(default=5, ge=1, le=60)
    auto_rollback_if_safe: bool = True


class McpScopes(BaseModel):
    """Granular read-only scopes when IDE MCP is opted in."""

    model_config = ConfigDict(extra="forbid")

    health: bool = True
    incidents: bool = True
    evidence: bool = True
    diagnosis: bool = True
    pending_diffs: bool = False


class McpControls(BaseModel):
    """Opt-in per-project MCP exposure (disabled by default)."""

    model_config = ConfigDict(extra="forbid")

    mcp_enabled: bool = False
    scopes: McpScopes = Field(default_factory=McpScopes)


class RetentionControls(BaseModel):
    """Artifact and log retention limits per project."""

    model_config = ConfigDict(extra="forbid")

    retention_days: int = Field(default=14, ge=1, le=365)
    max_disk_mb: int = Field(default=500, ge=50, le=20480)


class ProjectControls(BaseModel):
    """Complete Per-Project Controls configuration."""

    model_config = ConfigDict(extra="forbid")

    project_id: str
    modes: ProjectModes = Field(default_factory=ProjectModes)
    monitors: MonitorControls = Field(default_factory=MonitorControls)
    schedule: ScheduleControls = Field(default_factory=ScheduleControls)
    sandbox: SandboxControls = Field(default_factory=SandboxControls)
    ai_policy: AiPolicyControls = Field(default_factory=AiPolicyControls)
    versioning: VersioningControls = Field(default_factory=VersioningControls)
    mcp: McpControls = Field(default_factory=McpControls)
    retention: RetentionControls = Field(default_factory=RetentionControls)
    updated_at: datetime


class ProjectControlsUpdate(BaseModel):
    """Partial update payload for PATCH /api/v1/projects/{id}/controls."""

    model_config = ConfigDict(extra="forbid")

    modes: ProjectModes | None = None
    monitors: MonitorControls | None = None
    schedule: ScheduleControls | None = None
    sandbox: SandboxControls | None = None
    ai_policy: AiPolicyControls | None = None
    versioning: VersioningControls | None = None
    mcp: McpControls | None = None
    retention: RetentionControls | None = None


class GitSummary(BaseModel):
    """Read-only Git summary for a project."""

    is_git_repo: bool = False
    branch: str | None = None
    commit: str | None = None
    is_dirty: bool = False
    changed_files: list[str] = Field(default_factory=list)


class ProjectDiscoverySummary(BaseModel):
    """Read-only stack, manifest, command, and Git discovery result."""

    languages: list[str] = Field(default_factory=list)
    manifests: list[str] = Field(default_factory=list)
    suggested_commands: list[str] = Field(default_factory=list)
    discovered_ports: list[int] = Field(default_factory=list)
    detected_log_paths: list[str] = Field(default_factory=list)
    has_virtualenv: bool = False
    has_node_modules: bool = False
    git: GitSummary = Field(default_factory=GitSummary)
    fingerprint_sha256: str = ""


class ProjectCreateRequest(BaseModel):
    """Request body for POST /api/v1/projects."""

    model_config = ConfigDict(extra="forbid")

    root_path: str = Field(min_length=1, max_length=1024)
    name: str | None = Field(default=None, min_length=1, max_length=120)
    stack_preset: StackPreset = "auto"


class ProjectUpdateRequest(BaseModel):
    """Request body for PATCH /api/v1/projects/{id}."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    status: ProjectStatus | None = None
    stack_preset: StackPreset | None = None
    ignored_paths: list[str] | None = None
    protected_core_files: list[str] | None = None


class ProjectSummary(BaseModel):
    """Canonical project representation returned by project endpoints."""

    id: str
    name: str
    root_path: str
    status: ProjectStatus
    stack_preset: StackPreset
    ignored_paths: list[str]
    protected_core_files: list[str]
    discovery: ProjectDiscoverySummary
    modes: ProjectModes
    mcp_enabled: bool
    enabled_monitor_count: int
    last_discovered_at: datetime | None
    created_at: datetime
    updated_at: datetime


class CommonDashboardSummary(BaseModel):
    """Global overview payload for GET /api/v1/dashboard/summary."""

    total_projects: int
    active_projects: int
    paused_projects: int
    sandbox_enabled_projects: int
    mcp_enabled_projects: int
    projects: list[ProjectSummary]


class ProjectDashboardSummary(BaseModel):
    """Dedicated per-project overview for GET /api/v1/projects/{id}/dashboard."""

    project: ProjectSummary
    controls: ProjectControls
    latest_snapshot_id: str | None
    latest_snapshot_at: datetime | None
