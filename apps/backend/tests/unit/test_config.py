"""Unit tests for GuardianSettings validation and safe defaults."""

from __future__ import annotations

from pathlib import Path

import pytest
from guardian.core.config import GuardianSettings
from pydantic import ValidationError


@pytest.mark.unit
def test_default_settings_are_safe() -> None:
    settings = GuardianSettings(_env_file=None)
    assert settings.host == "127.0.0.1"
    assert settings.ai_enabled is False
    assert settings.paid_providers_allowed is False
    assert settings.log_redact_secrets is True


@pytest.mark.unit
@pytest.mark.parametrize("bad_host", ["0.0.0.0", "192.168.1.10", "not-an-ip"])
def test_non_loopback_host_is_rejected(bad_host: str) -> None:
    with pytest.raises(ValidationError):
        GuardianSettings(_env_file=None, host=bad_host)


@pytest.mark.unit
def test_paid_providers_cannot_be_enabled() -> None:
    with pytest.raises(ValidationError, match="free-only provider policy"):
        GuardianSettings(_env_file=None, paid_providers_allowed=True)


@pytest.mark.unit
def test_wildcard_cors_is_rejected() -> None:
    with pytest.raises(ValidationError, match="Wildcard CORS"):
        GuardianSettings(_env_file=None, cors_allowed_origins=["*"])


@pytest.mark.unit
def test_portable_data_and_log_dirs(tmp_path: Path) -> None:
    default_settings = GuardianSettings(_env_file=None)
    assert default_settings.resolved_log_dir() == default_settings.resolved_data_dir() / "logs"

    custom = GuardianSettings(_env_file=None, data_dir=tmp_path / "guardian-data")
    assert custom.resolved_data_dir() == tmp_path / "guardian-data"
    assert custom.resolved_log_dir() == tmp_path / "guardian-data" / "logs"
