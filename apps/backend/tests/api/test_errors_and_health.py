"""API tests for health endpoint, correlation IDs, and consistent error envelopes."""

from __future__ import annotations

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient
from guardian.application import create_app
from guardian.core.config import GuardianSettings
from guardian.core.exceptions import ConflictError, ErrorCode
from guardian.core.redaction import REDACTED
from pydantic import BaseModel


class _ValidationPayload(BaseModel):
    count: int


def _make_client() -> TestClient:
    settings = GuardianSettings(_env_file=None, app_env="test")
    app = create_app(settings=settings, enable_file_logging=False)

    test_router = APIRouter(prefix="/api/v1/_test")

    @test_router.post("/validate")
    async def validate_payload(body: _ValidationPayload) -> dict[str, int]:
        return {"count": body.count}

    @test_router.get("/guardian-error")
    async def raise_guardian_error() -> None:
        raise ConflictError(
            "Workspace changed while token=secret_abc123 was active",
            details=[{"field": "workspace", "reason": "Bearer super_secret_token_999"}],
        )

    @test_router.get("/crash")
    async def raise_unhandled_error() -> None:
        raise RuntimeError("boom with sk-proj-abcdefghijklmnop1234")

    app.include_router(test_router)
    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.api
def test_health_endpoint_returns_expected_payload() -> None:
    client = _make_client()
    response = client.get("/api/v1/health", headers={"X-Correlation-ID": "req-health-1"})
    assert response.status_code == 200
    assert response.headers["X-Correlation-ID"] == "req-health-1"
    body = response.json()
    assert body["status"] == "ok"
    assert body["ai_enabled"] is False
    assert body["paid_providers_allowed"] is False


@pytest.mark.api
def test_invalid_correlation_id_is_replaced() -> None:
    client = _make_client()
    response = client.get("/api/v1/health", headers={"X-Correlation-ID": "bad\nid with spaces"})
    assert response.status_code == 200
    returned_id = response.headers["X-Correlation-ID"]
    assert "\n" not in returned_id
    assert " " not in returned_id


@pytest.mark.api
def test_not_found_returns_standard_error_envelope() -> None:
    client = _make_client()
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert body["code"] == ErrorCode.NOT_FOUND
    assert body["correlation_id"]
    assert isinstance(body["details"], list)


@pytest.mark.api
def test_validation_error_returns_standard_error_envelope() -> None:
    client = _make_client()
    response = client.post("/api/v1/_test/validate", json={"count": "not-an-int"})
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == ErrorCode.VALIDATION_ERROR
    assert len(body["details"]) == 1
    assert "count" in (body["details"][0]["field"] or "")


@pytest.mark.api
def test_guardian_error_redacts_secrets() -> None:
    client = _make_client()
    response = client.get("/api/v1/_test/guardian-error")
    assert response.status_code == 409
    body = response.json()
    assert body["code"] == ErrorCode.CONFLICT
    assert "secret_abc123" not in body["message"]
    assert REDACTED in body["message"]
    assert "super_secret_token_999" not in body["details"][0]["reason"]


@pytest.mark.api
def test_unhandled_error_never_leaks_internal_details() -> None:
    client = _make_client()
    response = client.get("/api/v1/_test/crash")
    assert response.status_code == 500
    body = response.json()
    assert body["code"] == ErrorCode.INTERNAL_ERROR
    assert body["message"] == "An internal error occurred."
    assert "sk-proj-" not in str(body)
