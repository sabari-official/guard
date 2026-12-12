"""Security tests for local loopback IPC authentication and Host guards (VAL-001)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from guardian.application import create_app
from guardian.core.config import GuardianSettings
from guardian.core.exceptions import ErrorCode
from guardian.core.security import generate_launch_token
from pydantic import SecretStr, ValidationError


def _make_secure_client(tmp_path: Path) -> tuple[TestClient, str]:
    token = generate_launch_token()
    settings = GuardianSettings(
        _env_file=None,
        app_env="test",
        require_auth=True,
        api_auth_token=SecretStr(token),
        database_url=f"sqlite:///{(tmp_path / 'auth.sqlite3').as_posix()}",
    )
    app = create_app(settings=settings, enable_file_logging=False, auto_create_tables=True)
    return TestClient(app), token


@pytest.mark.unit
def test_production_requires_strong_auth_token() -> None:
    with pytest.raises(ValidationError, match="GUARDIAN_API_AUTH_TOKEN"):
        GuardianSettings(_env_file=None, app_env="production", require_auth=True)

    with pytest.raises(ValidationError, match="GUARDIAN_REQUIRE_AUTH"):
        GuardianSettings(
            _env_file=None,
            app_env="production",
            require_auth=False,
            api_auth_token=SecretStr("x" * 32),
        )


@pytest.mark.api
def test_protected_endpoints_reject_missing_or_wrong_token(tmp_path: Path) -> None:
    client, valid_token = _make_secure_client(tmp_path)
    with client:
        # Health stays available as minimal readiness probe.
        assert client.get("/api/v1/health").status_code == 200

        # Protected endpoints fail closed without Bearer token.
        res_missing = client.get("/api/v1/settings")
        assert res_missing.status_code == 401
        assert res_missing.json()["code"] == ErrorCode.PERMISSION_DENIED

        res_wrong = client.patch(
            "/api/v1/settings",
            json={"theme": "high-contrast"},
            headers={"Authorization": "Bearer wrong_token_value"},
        )
        assert res_wrong.status_code == 401

        res_shutdown_unauth = client.post("/api/v1/internal/shutdown")
        assert res_shutdown_unauth.status_code == 401

        # Valid bearer token succeeds.
        res_ok = client.get(
            "/api/v1/settings",
            headers={"Authorization": f"Bearer {valid_token}"},
        )
        assert res_ok.status_code == 200


@pytest.mark.api
def test_disallowed_host_header_is_rejected(tmp_path: Path) -> None:
    client, valid_token = _make_secure_client(tmp_path)
    with client:
        res = client.get(
            "/api/v1/settings",
            headers={
                "Host": "attacker.example.com:8765",
                "Authorization": f"Bearer {valid_token}",
            },
        )
        assert res.status_code == 403
        assert res.json()["code"] == ErrorCode.PERMISSION_DENIED


@pytest.mark.unit
def test_safe_summary_never_exposes_auth_token() -> None:
    secret = "super-secret-ipc-token-1234567890abcdef"
    settings = GuardianSettings(
        _env_file=None,
        app_env="test",
        api_auth_token=SecretStr(secret),
    )
    summary = settings.safe_summary()
    assert secret not in str(summary)
    assert summary["has_api_auth_token"] is True
