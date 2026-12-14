"""Pydantic schemas aligned with packages/contracts/json-schema/verification.schema.json."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from guardian.modules.projects.application.schemas import (
    SandboxNetworkMode,
    StackPreset,
    VerificationDepth,
)

VerificationStatus = Literal["passed", "failed", "incomplete", "timed_out", "denied", "paused"]


class SkippedTestRecord(BaseModel):
    """Inventory record for a test skipped during verification."""

    name: str
    reason: str


class SandboxCacheInfo(BaseModel):
    """Lockfile-hashed cached per-project sandbox image metadata."""

    cache_id: str
    project_id: str
    stack_preset: StackPreset
    lockfile_hash: str
    image_tag: str
    cache_hit: bool
    base_image: str


class DockerEnvironmentStatus(BaseModel):
    """Live Docker Engine & internal network readiness probe for hardened sandboxes."""

    docker_cli_found: bool
    docker_binary_path: str | None
    docker_version: str | None
    daemon_running: bool
    server_version: str | None
    daemon_error: str | None
    internal_network_ready: bool
    ready_for_containers: bool
    remediation_hint: str | None


class SandboxPrepareResponse(BaseModel):
    """Result of preparing or verifying a project's cached Docker sandbox image."""

    cache: SandboxCacheInfo
    docker_status: DockerEnvironmentStatus
    image_built_on_daemon: bool
    network_prepared: bool
    build_log_excerpt: str


class VerificationRunRequest(BaseModel):
    """Request payload for POST /api/v1/projects/{id}/verify."""

    model_config = ConfigDict(extra="forbid")

    command: str | None = None
    incident_id: str | None = None
    verification_depth: VerificationDepth | None = None
    candidate_diff: str | None = None


class VerificationRunSummary(BaseModel):
    """Summary of an isolated sandbox verification run."""

    id: str
    project_id: str
    incident_id: str | None
    command: str
    verification_depth: VerificationDepth
    sandbox_cache_id: str
    network_mode: SandboxNetworkMode
    status: VerificationStatus
    exit_code: int | None
    passed_count: int
    failed_count: int
    skipped_tests: list[SkippedTestRecord]
    duration_ms: int
    patch_sha256: str | None
    stdout_excerpt: str
    stderr_excerpt: str
    environment: dict[str, object]
    created_at: datetime
