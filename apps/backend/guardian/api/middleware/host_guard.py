"""HTTP middleware rejecting non-loopback Host headers to prevent DNS rebinding."""

from __future__ import annotations

import logging

from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from guardian.core.exceptions import ErrorCode
from guardian.core.logging import correlation_id_var
from guardian.core.security import is_allowed_loopback_host
from guardian.schemas.common import ErrorResponse

logger = logging.getLogger("guardian.api.host_guard")


class AllowedHostMiddleware(BaseHTTPMiddleware):
    """Fail closed when a request carries a non-loopback Host header."""

    def __init__(self, app: object, *, allow_testserver: bool = False) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        self._allow_testserver = allow_testserver

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        host_header = request.headers.get("Host")
        if not is_allowed_loopback_host(host_header, allow_testserver=self._allow_testserver):
            correlation_id = getattr(request.state, "correlation_id", None) or (
                correlation_id_var.get() or "unknown"
            )
            logger.warning("Rejected request with disallowed Host header")
            payload = ErrorResponse(
                code=ErrorCode.PERMISSION_DENIED,
                message="Host header is not permitted.",
                correlation_id=correlation_id,
                details=[],
            )
            return JSONResponse(
                status_code=403,
                content=payload.model_dump(mode="json"),
                headers={"X-Correlation-ID": correlation_id},
            )
        return await call_next(request)
