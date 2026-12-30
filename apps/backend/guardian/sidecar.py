"""Managed sidecar entrypoint launched by Tauri Desktop (VAL-001)."""

from __future__ import annotations

import json
import os
import socket
import sys

import uvicorn

from guardian.application import create_app
from guardian.core.config import GuardianSettings
from guardian.infrastructure.database.migrations import run_migrations_upgrade


def _bind_loopback_socket(host: str, port: int) -> tuple[socket.socket, int]:
    """Bind requested loopback port, falling back to an ephemeral port if occupied."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind((host, port))
    except OSError:
        if port == 0:
            sock.close()
            raise
        sock.bind((host, 0))
    sock.listen(128)
    bound_port = int(sock.getsockname()[1])
    return sock, bound_port


def main() -> int:
    """Run SQLite migrations, bind loopback socket, emit readiness JSON, and serve."""
    settings = GuardianSettings()
    run_migrations_upgrade(settings.resolved_database_url())

    sock, bound_port = _bind_loopback_socket(settings.host, settings.port)
    if settings.port != bound_port:
        settings = settings.model_copy(update={"port": bound_port})

    server_holder: dict[str, uvicorn.Server] = {}

    def _request_shutdown() -> None:
        server = server_holder.get("server")
        if server is not None:
            server.should_exit = True

    app = create_app(
        settings=settings,
        enable_file_logging=True,
        on_shutdown_requested=_request_shutdown,
    )

    config = uvicorn.Config(
        app=app,
        host=settings.host,
        port=bound_port,
        log_config=None,
        access_log=False,
    )
    server = uvicorn.Server(config=config)
    server_holder["server"] = server

    # Emit single-line readiness metadata on stdout (never log or print the auth token).
    readiness_payload = {
        "event": "ready",
        "host": settings.host,
        "port": bound_port,
        "pid": os.getpid(),
    }
    sys.stdout.write(json.dumps(readiness_payload) + "\n")
    sys.stdout.flush()

    try:
        server.run(sockets=[sock])
    finally:
        sock.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
