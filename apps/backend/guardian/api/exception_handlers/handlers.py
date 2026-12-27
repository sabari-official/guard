"""Centralized FastAPI exception handlers returning ErrorResponse envelopes."""

from __future__ import annotations

import logging
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from guardian.core.exceptions import ErrorCode, GuardianError
from guardian.core.logging import correlation_id_var
from guardian.core.redaction import redact_text
from guardian.schemas.common import ErrorDetail, ErrorResponse

logger = logging.getLogger("guardian.api.errors")


def _current_correlation_id(request: Request) -> str:
    state_id = getattr(request.state, "correlation_id", None)
    if isinstance(state_id, str) and state_id:
        return state_id
    ctx_id = correlation_id_var.get()
    if ctx_id:
        return ctx_id
    return str(uuid4())


def _error_json_response(
    *,
    status_code: int,
    payload: ErrorResponse,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=payload.model_dump(mode="json"),
        headers={"X-Correlation-ID": payload.correlation_id},
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach consistent, secret-safe exception handlers to the FastAPI app."""

    @app.exception_handler(GuardianError)
    async def handle_guardian_error(request: Request, exc: GuardianError) -> JSONResponse:
        correlation_id = _current_correlation_id(request)
        details = [
            ErrorDetail(
                field=str(item["field"]) if item.get("field") is not None else None,
                reason=redact_text(str(item.get("reason", ""))),
                code=str(item["code"]) if item.get("code") is not None else None,
            )
            for item in exc.details
        ]
        payload = ErrorResponse(
            code=exc.code,
            message=exc.message,
            correlation_id=correlation_id,
            details=details,
        )
        logger.warning("Handled application error: code=%s status=%s", exc.code, exc.status_code)
        return _error_json_response(status_code=exc.status_code, payload=payload)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        correlation_id = _current_correlation_id(request)
        details = [
            ErrorDetail(
                field=".".join(str(part) for part in err.get("loc", ())),
                reason=redact_text(str(err.get("msg", "Invalid value"))),
                code=str(err.get("type")) if err.get("type") is not None else None,
            )
            for err in exc.errors()
        ]
        payload = ErrorResponse(
            code=ErrorCode.VALIDATION_ERROR,
            message="Request validation failed.",
            correlation_id=correlation_id,
            details=details,
        )
        summary = "; ".join(
            f"{item.field}: {item.reason}" if item.field else item.reason for item in details[:5]
        )
        logger.info(
            "Request validation failed with %d error(s) on %s %s: %s",
            len(details),
            request.method,
            request.url.path,
            redact_text(summary),
        )
        return _error_json_response(status_code=422, payload=payload)

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        correlation_id = _current_correlation_id(request)
        status_to_code = {
            403: ErrorCode.PERMISSION_DENIED,
            404: ErrorCode.NOT_FOUND,
            409: ErrorCode.CONFLICT,
            422: ErrorCode.VALIDATION_ERROR,
            429: ErrorCode.QUOTA_EXHAUSTED,
            503: ErrorCode.PROVIDER_UNAVAILABLE,
            504: ErrorCode.EXECUTION_TIMEOUT,
        }
        code = status_to_code.get(exc.status_code, ErrorCode.INTERNAL_ERROR)
        detail_msg = redact_text(str(exc.detail)) if exc.detail else "HTTP request failed."
        payload = ErrorResponse(
            code=code,
            message=detail_msg,
            correlation_id=correlation_id,
            details=[],
        )
        return _error_json_response(status_code=exc.status_code, payload=payload)

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        correlation_id = _current_correlation_id(request)
        logger.exception("Unhandled exception while processing request", exc_info=exc)
        payload = ErrorResponse(
            code=ErrorCode.INTERNAL_ERROR,
            message="An internal error occurred.",
            correlation_id=correlation_id,
            details=[],
        )
        return _error_json_response(status_code=500, payload=payload)
