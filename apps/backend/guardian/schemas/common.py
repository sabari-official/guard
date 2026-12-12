"""Common API response schemas aligned with packages/contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from guardian.core.exceptions import ErrorCode


class ErrorDetail(BaseModel):
    """Structured detail entry for validation or field-level errors."""

    field: str | None = None
    reason: str
    code: str | None = None


class ErrorResponse(BaseModel):
    """Standard error envelope returned by all Guardian API error responses."""

    code: ErrorCode
    message: str
    correlation_id: str
    details: list[ErrorDetail] = Field(default_factory=list)


class HealthResponse(BaseModel):
    """Runtime health status payload for GET /api/v1/health."""

    status: Literal["ok", "degraded"]
    service: str
    version: str
    environment: str
    timestamp: datetime
    ai_enabled: bool
    paid_providers_allowed: bool
