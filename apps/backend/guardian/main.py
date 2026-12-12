"""ASGI entrypoint for Guardian AI backend."""

from __future__ import annotations

from guardian.application import create_app

app = create_app()
