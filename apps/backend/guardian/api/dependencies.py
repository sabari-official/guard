"""FastAPI dependencies for IPC bearer auth and database sessions."""

from __future__ import annotations

from collections.abc import Generator

from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from guardian.ai.adapters.clients import FreeProviderClient
from guardian.core.config import GuardianSettings
from guardian.core.exceptions import PermissionDeniedError
from guardian.core.security import verify_bearer_token
from guardian.infrastructure.encryption.credential_store import (
    InMemorySecretStore,
    SecretStore,
    WindowsCredentialManagerStore,
)
from guardian.modules.monitoring.infrastructure.fs_watcher import FileWatcherRegistry
from guardian.modules.sandbox.infrastructure.backends import (
    SandboxBackend,
    build_sandbox_backend,
)


def get_settings(request: Request) -> GuardianSettings:
    """Return active application settings from app state."""
    settings: GuardianSettings = request.app.state.settings
    return settings


def resolve_effective_settings(
    settings: GuardianSettings,
    session: Session | None,
) -> GuardianSettings:
    """Overlay non-secret SQLite preferences onto settings while keeping ₹0 policy immutable."""
    if session is None:
        return settings
    from guardian.modules.settings.application.service import SettingsService

    prefs = SettingsService(session).get_preferences()
    return settings.model_copy(
        update={
            "ai_enabled": bool(settings.ai_enabled or prefs.ai_enabled),
            "paid_providers_allowed": False,
            "sandbox_backend": prefs.sandbox_backend,
            "auto_start_docker": prefs.auto_start_docker,
        }
    )


def require_ipc_auth(
    request: Request,
    authorization: str | None = Header(default=None),
    settings: GuardianSettings = Depends(get_settings),  # noqa: B008
) -> None:
    """Enforce per-launch bearer token authentication on protected local API routes."""
    if not settings.require_auth:
        return
    runtime_token: str | None = getattr(request.app.state, "runtime_auth_token", None)
    expected = (
        settings.api_auth_token.get_secret_value()
        if settings.api_auth_token is not None
        else runtime_token
    )
    if not verify_bearer_token(authorization, expected):
        raise PermissionDeniedError(
            "Valid local IPC bearer token is required.",
            status_code=401,
        )


def get_db_session(request: Request) -> Generator[Session, None, None]:
    """Yield a managed SQLAlchemy session bound to the app's session factory."""
    session_factory = request.app.state.session_factory
    session: Session = session_factory()
    try:
        yield session
    finally:
        session.close()


def get_effective_settings(
    request: Request,
    session: Session = Depends(get_db_session),  # noqa: B008
) -> GuardianSettings:
    """Return effective settings incorporating persisted runtime AI preference toggles."""
    return resolve_effective_settings(get_settings(request), session)


def get_secret_store(request: Request) -> SecretStore:
    """Return OS Credential Manager store in runtime, or isolated memory store in tests."""
    existing: SecretStore | None = getattr(request.app.state, "secret_store", None)
    if existing is not None:
        return existing
    settings: GuardianSettings = request.app.state.settings
    store: SecretStore = (
        InMemorySecretStore() if settings.app_env == "test" else WindowsCredentialManagerStore()
    )
    request.app.state.secret_store = store
    return store


def get_provider_client(request: Request) -> FreeProviderClient | None:
    """Return optional injected FreeProviderClient (used in offline tests)."""
    client: FreeProviderClient | None = getattr(request.app.state, "provider_client", None)
    return client


def get_sandbox_backend(
    request: Request,
    session: Session = Depends(get_db_session),  # noqa: B008
) -> SandboxBackend:
    """Return injected backend, test worktree runner, or active user-selected sandbox backend."""
    existing: SandboxBackend | None = getattr(request.app.state, "sandbox_backend", None)
    if existing is not None:
        return existing
    settings: GuardianSettings = resolve_effective_settings(request.app.state.settings, session)
    return build_sandbox_backend(settings)


def get_watcher_registry(request: Request) -> FileWatcherRegistry | None:
    """Return active background FileWatcherRegistry when enabled."""
    registry: FileWatcherRegistry | None = getattr(request.app.state, "watcher_registry", None)
    return registry
