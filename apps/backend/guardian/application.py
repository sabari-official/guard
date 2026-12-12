"""FastAPI application factory for Guardian AI."""

from __future__ import annotations

import logging
from collections.abc import Callable

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.engine import Engine

from guardian.api.exception_handlers import register_exception_handlers
from guardian.api.middleware import AllowedHostMiddleware, CorrelationIdMiddleware
from guardian.api.router import api_v1_router
from guardian.core.config import GuardianSettings
from guardian.core.lifecycle import build_lifespan, resolve_runtime_auth_token
from guardian.core.logging import configure_logging

logger = logging.getLogger("guardian.application")


def create_app(
    settings: GuardianSettings | None = None,
    *,
    enable_file_logging: bool = False,
    engine: Engine | None = None,
    auto_create_tables: bool = False,
    on_shutdown_requested: Callable[[], None] | None = None,
) -> FastAPI:
    """Construct and configure the FastAPI application instance."""
    resolved_settings = settings or GuardianSettings()
    configure_logging(resolved_settings, enable_file_handler=enable_file_logging)

    lifespan = build_lifespan(
        engine=engine,
        auto_create_tables=auto_create_tables,
        on_shutdown_requested=on_shutdown_requested,
    )

    app = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        docs_url="/api/docs" if resolved_settings.app_env != "production" else None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.runtime_auth_token = resolve_runtime_auth_token(resolved_settings)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-Correlation-ID"],
    )
    app.add_middleware(
        AllowedHostMiddleware,
        allow_testserver=resolved_settings.app_env == "test",
    )
    app.add_middleware(CorrelationIdMiddleware)

    register_exception_handlers(app)
    app.include_router(api_v1_router)

    logger.info("Guardian backend initialized", extra={"config": resolved_settings.safe_summary()})
    return app
