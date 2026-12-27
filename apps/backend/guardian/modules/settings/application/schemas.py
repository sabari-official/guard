"""Typed schemas for persisted non-secret Guardian preferences."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ThemeMode = Literal["dark", "daylight", "high-contrast"]
SandboxBackendMode = Literal["docker", "local_worktree", "static_only"]


class AppPreferences(BaseModel):
    """Non-secret application preferences persisted in SQLite."""

    model_config = ConfigDict(extra="forbid")

    start_with_windows: bool = False
    minimize_to_tray: bool = True
    theme: ThemeMode = "dark"
    reduced_motion: bool = False
    default_log_retention_days: int = Field(default=14, ge=1, le=365)
    pause_sandbox_on_battery: bool = True
    battery_pause_threshold_pct: int = Field(default=25, ge=5, le=90)
    ai_enabled: bool = False
    sandbox_backend: SandboxBackendMode = "docker"
    auto_start_docker: bool = False


class AppPreferencesUpdate(BaseModel):
    """Partial update payload for PATCH /api/v1/settings."""

    model_config = ConfigDict(extra="forbid")

    start_with_windows: bool | None = None
    minimize_to_tray: bool | None = None
    theme: ThemeMode | None = None
    reduced_motion: bool | None = None
    default_log_retention_days: int | None = Field(default=None, ge=1, le=365)
    pause_sandbox_on_battery: bool | None = None
    battery_pause_threshold_pct: int | None = Field(default=None, ge=5, le=90)
    ai_enabled: bool | None = None
    sandbox_backend: SandboxBackendMode | None = None
    auto_start_docker: bool | None = None
