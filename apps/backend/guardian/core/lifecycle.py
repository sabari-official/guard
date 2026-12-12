"""Backend sidecar lifecycle and graceful shutdown coordination."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.engine import Engine

from guardian.core.config import GuardianSettings
from guardian.core.security import generate_launch_token
from guardian.infrastructure.database.session import create_db_engine, create_session_factory


def resolve_runtime_auth_token(settings: GuardianSettings) -> str | None:
    """Return configured token or generate an ephemeral one when auth is required."""
    if settings.api_auth_token is not None:
        return settings.api_auth_token.get_secret_value()
    if settings.require_auth:
        return generate_launch_token()
    return None


def build_lifespan(
    *,
    engine: Engine | None = None,
    auto_create_tables: bool = False,
    on_shutdown_requested: Callable[[], None] | None = None,
) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    """Create a FastAPI lifespan handler managing DB engine lifecycle cleanly."""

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
        try:
            yield
        finally:
            db_engine.dispose()

    return lifespan
