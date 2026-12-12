"""HTTP middleware for correlation ID propagation."""

from __future__ import annotations

import re
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from guardian.core.logging import correlation_id_var

_SAFE_CORRELATION_ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


def _resolve_correlation_id(raw_value: str | None) -> str:
    if raw_value and _SAFE_CORRELATION_ID_RE.match(raw_value):
        return raw_value
    return str(uuid4())


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    """Bind a validated correlation ID to every request and response."""

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        correlation_id = _resolve_correlation_id(request.headers.get("X-Correlation-ID"))
        token = correlation_id_var.set(correlation_id)
        request.state.correlation_id = correlation_id
        try:
            response = await call_next(request)
            response.headers["X-Correlation-ID"] = correlation_id
            return response
        finally:
            correlation_id_var.reset(token)
