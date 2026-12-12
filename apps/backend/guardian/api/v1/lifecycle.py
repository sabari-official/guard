"""Authenticated sidecar lifecycle control endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from guardian.api.dependencies import require_ipc_auth

router = APIRouter(
    prefix="/internal",
    tags=["lifecycle"],
    dependencies=[Depends(require_ipc_auth)],
)


class ShutdownResponse(BaseModel):
    status: str


@router.post("/shutdown", response_model=ShutdownResponse, summary="Request graceful shutdown")
async def request_shutdown(request: Request) -> ShutdownResponse:
    """Signal the managed sidecar server to shut down gracefully."""
    callback = getattr(request.app.state, "on_shutdown_requested", None)
    if callable(callback):
        callback()
    return ShutdownResponse(status="shutting_down")
