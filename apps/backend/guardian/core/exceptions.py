"""Consistent domain and application exceptions aligned with API.md."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from guardian.core.redaction import redact_text, redact_value


class ErrorCode(StrEnum):
    """Canonical error categories defined in API.md."""

    VALIDATION_ERROR = "VALIDATION_ERROR"
    NOT_FOUND = "NOT_FOUND"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    CONFLICT = "CONFLICT"
    QUOTA_EXHAUSTED = "QUOTA_EXHAUSTED"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    SANDBOX_DENIED = "SANDBOX_DENIED"
    EXECUTION_TIMEOUT = "EXECUTION_TIMEOUT"
    VERIFICATION_INCOMPLETE = "VERIFICATION_INCOMPLETE"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class GuardianError(Exception):
    """Base application error carrying a stable code, HTTP status, and redacted details."""

    code: ErrorCode = ErrorCode.INTERNAL_ERROR
    status_code: int = 500

    def __init__(
        self,
        message: str,
        *,
        code: ErrorCode | None = None,
        status_code: int | None = None,
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        self.message = redact_text(message)
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        self.details: list[dict[str, Any]] = redact_value(details or [])
        super().__init__(self.message)


class ValidationAppError(GuardianError):
    code = ErrorCode.VALIDATION_ERROR
    status_code = 422


class NotFoundError(GuardianError):
    code = ErrorCode.NOT_FOUND
    status_code = 404


class PermissionDeniedError(GuardianError):
    code = ErrorCode.PERMISSION_DENIED
    status_code = 403


class ConflictError(GuardianError):
    code = ErrorCode.CONFLICT
    status_code = 409


class QuotaExhaustedError(GuardianError):
    code = ErrorCode.QUOTA_EXHAUSTED
    status_code = 429


class ProviderUnavailableError(GuardianError):
    code = ErrorCode.PROVIDER_UNAVAILABLE
    status_code = 503


class SandboxDeniedError(GuardianError):
    code = ErrorCode.SANDBOX_DENIED
    status_code = 403


class ExecutionTimeoutError(GuardianError):
    code = ErrorCode.EXECUTION_TIMEOUT
    status_code = 504


class VerificationIncompleteError(GuardianError):
    code = ErrorCode.VERIFICATION_INCOMPLETE
    status_code = 422


class InternalAppError(GuardianError):
    code = ErrorCode.INTERNAL_ERROR
    status_code = 500
