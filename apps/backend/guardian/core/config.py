"""Validated, portable configuration handling for Guardian AI."""

from __future__ import annotations

from ipaddress import ip_address
from pathlib import Path
from typing import Literal

from platformdirs import user_data_dir
from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

AppEnvironment = Literal["development", "test", "production"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
LogFormat = Literal["json", "console"]

_DEFAULT_CORS_ORIGINS = [
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    "tauri://localhost",
    "http://tauri.localhost",
]


class GuardianSettings(BaseSettings):
    """Non-secret runtime settings validated via Pydantic.

    Provider API keys must never be added here as plain defaults or written
    to logs; use OS-appropriate secure storage in Phase 6.
    """

    model_config = SettingsConfigDict(
        env_prefix="GUARDIAN_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Guardian AI"
    app_version: str = "0.1.0"
    app_env: AppEnvironment = "development"

    host: str = "127.0.0.1"
    port: int = Field(default=8765, ge=0, le=65535)

    # Per-launch IPC auth: required in production/sidecar mode, configurable in dev/test.
    require_auth: bool = True
    api_auth_token: SecretStr | None = None

    log_level: LogLevel = "INFO"
    log_format: LogFormat = "json"
    log_redact_secrets: bool = True
    log_max_bytes: int = Field(default=5 * 1024 * 1024, ge=1024, le=100 * 1024 * 1024)
    log_backup_count: int = Field(default=3, ge=1, le=20)

    data_dir: Path | None = None
    log_dir: Path | None = None
    database_url: str | None = None

    # Free-only AI policy defaults: disabled until Phase 6, paid routes strictly forbidden.
    ai_enabled: bool = False
    paid_providers_allowed: bool = False

    cors_allowed_origins: list[str] = Field(default_factory=lambda: list(_DEFAULT_CORS_ORIGINS))

    @field_validator("host")
    @classmethod
    def _validate_loopback_host(cls, value: str) -> str:
        normalized = value.strip()
        if normalized.lower() == "localhost":
            return normalized
        try:
            addr = ip_address(normalized)
        except ValueError as exc:
            raise ValueError(
                "GUARDIAN_HOST must be 'localhost' or a valid loopback IP address."
            ) from exc
        if not addr.is_loopback:
            raise ValueError(
                "GUARDIAN_HOST must bind to a loopback interface only (e.g. 127.0.0.1)."
            )
        return normalized

    @field_validator("paid_providers_allowed")
    @classmethod
    def _enforce_zero_billing_policy(cls, value: bool) -> bool:
        if value:
            raise ValueError(
                "GUARDIAN_PAID_PROVIDERS_ALLOWED cannot be enabled: "
                "Guardian AI enforces a strict free-only provider policy."
            )
        return value

    @field_validator("cors_allowed_origins")
    @classmethod
    def _validate_origins(cls, origins: list[str]) -> list[str]:
        for origin in origins:
            if origin == "*":
                raise ValueError("Wildcard CORS origins ('*') are not permitted.")
        return origins

    @model_validator(mode="after")
    def _validate_auth_policy(self) -> GuardianSettings:
        if self.app_env == "production":
            if not self.require_auth:
                raise ValueError("GUARDIAN_REQUIRE_AUTH cannot be disabled in production.")
            token = self.api_auth_token.get_secret_value() if self.api_auth_token else ""
            if len(token) < 32:
                raise ValueError(
                    "GUARDIAN_API_AUTH_TOKEN (>= 32 chars) is required in production mode."
                )
        return self

    def resolved_data_dir(self) -> Path:
        """Return the configured or OS-standard user data directory."""
        if self.data_dir is not None:
            return self.data_dir.expanduser()
        return Path(user_data_dir(appname="GuardianAI", appauthor=False))

    def resolved_log_dir(self) -> Path:
        """Return the configured or OS-standard log directory."""
        if self.log_dir is not None:
            return self.log_dir.expanduser()
        return self.resolved_data_dir() / "logs"

    def resolved_database_url(self) -> str:
        """Return the configured SQLite URL or OS-standard user data DB path."""
        if self.database_url:
            return self.database_url
        db_path = self.resolved_data_dir() / "database" / "guardian.sqlite3"
        return f"sqlite:///{db_path.as_posix()}"

    def safe_summary(self) -> dict[str, object]:
        """Return non-secret configuration summary suitable for diagnostics."""
        return {
            "app_name": self.app_name,
            "app_version": self.app_version,
            "app_env": self.app_env,
            "host": self.host,
            "port": self.port,
            "require_auth": self.require_auth,
            "has_api_auth_token": self.api_auth_token is not None,
            "log_level": self.log_level,
            "log_format": self.log_format,
            "log_redact_secrets": self.log_redact_secrets,
            "ai_enabled": self.ai_enabled,
            "paid_providers_allowed": self.paid_providers_allowed,
        }
