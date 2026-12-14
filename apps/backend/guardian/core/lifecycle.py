"""Backend sidecar lifecycle, background monitoring/AI loop, and graceful shutdown."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.engine import Engine

from guardian.core.config import GuardianSettings
from guardian.core.security import generate_launch_token
from guardian.infrastructure.database.session import create_db_engine, create_session_factory

logger = logging.getLogger("guardian.lifecycle")


def resolve_runtime_auth_token(settings: GuardianSettings) -> str | None:
    """Return configured token or generate an ephemeral one when auth is required."""
    if settings.api_auth_token is not None:
        return settings.api_auth_token.get_secret_value()
    if settings.require_auth:
        return generate_launch_token()
    return None


def _run_background_tick(app: FastAPI, next_due: dict[str, float]) -> None:
    """Execute due project monitor checks and optional autonomous rule-governed AI pipelines."""
    from guardian.api.dependencies import resolve_effective_settings
    from guardian.infrastructure.encryption.credential_store import (
        InMemorySecretStore,
        SecretStore,
        WindowsCredentialManagerStore,
    )
    from guardian.modules.ai_orchestration.application.autonomous import AutonomousAiPipeline
    from guardian.modules.monitoring.application.service import MonitoringService
    from guardian.modules.projects.application.service import ProjectService
    from guardian.modules.sandbox.infrastructure.backends import (
        DockerCliSandboxBackend,
        SandboxBackend,
    )

    session_factory = app.state.session_factory
    base_settings: GuardianSettings = app.state.settings
    secret_store: SecretStore | None = getattr(app.state, "secret_store", None)
    if secret_store is None:
        secret_store = (
            InMemorySecretStore()
            if base_settings.app_env == "test"
            else WindowsCredentialManagerStore()
        )
        app.state.secret_store = secret_store
    provider_client = getattr(app.state, "provider_client", None)
    sandbox_backend: SandboxBackend = (
        getattr(app.state, "sandbox_backend", None) or DockerCliSandboxBackend()
    )

    now = time.monotonic()
    session = session_factory()
    try:
        effective_settings = resolve_effective_settings(base_settings, session)
        projects = ProjectService(session).list_projects()
        monitor_svc = MonitoringService(session)
        autopilot = AutonomousAiPipeline(
            session,
            settings=effective_settings,
            secret_store=secret_store,
            provider_client=provider_client,
            sandbox_backend=sandbox_backend,
        )
        for proj in projects:
            if proj.status != "active":
                continue
            due_at = next_due.get(proj.id, 0.0)
            if now < due_at:
                continue
            res = monitor_svc.run_project_check(
                proj.id,
                force=False,
                correlation_id="bg-worker",
            )
            next_due[proj.id] = now + float(res.recommended_interval_sec)
            if not res.slept:
                autopilot.run_for_project(proj.id, correlation_id="bg-autopilot")
    except Exception as exc:  # pragma: no cover - defensive daemon guard
        logger.warning("Background monitor/AI tick encountered error: %s", exc)
    finally:
        session.close()


async def _background_worker_loop(app: FastAPI) -> None:
    """Periodic non-blocking scheduler sleeping 5s between adaptive project checks."""
    next_due: dict[str, float] = {}
    while True:
        await asyncio.sleep(5.0)
        await asyncio.to_thread(_run_background_tick, app, next_due)


def build_lifespan(
    *,
    engine: Engine | None = None,
    auto_create_tables: bool = False,
    on_shutdown_requested: Callable[[], None] | None = None,
) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    """Create a FastAPI lifespan handler managing DB engine & background loop cleanly."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        settings: GuardianSettings = app.state.settings
        db_engine = engine or create_db_engine(settings.resolved_database_url())
        if auto_create_tables:
            from guardian.infrastructure.database.base import Base

            Base.metadata.create_all(bind=db_engine)
        app.state.db_engine = db_engine
        app.state.session_factory = create_session_factory(db_engine)
        app.state.on_shutdown_requested = on_shutdown_requested

        bg_task: asyncio.Task[None] | None = None
        if settings.app_env != "test":
            bg_task = asyncio.create_task(_background_worker_loop(app))
        try:
            yield
        finally:
            if bg_task is not None:
                bg_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await bg_task
            db_engine.dispose()

    return lifespan
