"""Validated loopback endpoint configuration for guardian CLI."""

from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import urlparse

from guardian_cli.errors import GuardianCliError

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


@dataclass(frozen=True, slots=True)
class CliConnectionConfig:
    base_url: str
    auth_token: str | None


def resolve_cli_connection(
    *,
    base_url: str | None = None,
    token: str | None = None,
) -> CliConnectionConfig:
    raw_url = base_url or os.environ.get("GUARDIAN_API_BASE_URL") or "http://127.0.0.1:8765"
    parsed = urlparse(raw_url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "http" or host not in _LOOPBACK_HOSTS:
        raise GuardianCliError("Guardian CLI only permits http:// loopback base URLs.")
    resolved_token = token or os.environ.get("GUARDIAN_API_AUTH_TOKEN")
    return CliConnectionConfig(
        base_url=f"{parsed.scheme}://{parsed.netloc}",
        auth_token=resolved_token,
    )
