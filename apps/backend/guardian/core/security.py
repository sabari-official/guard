"""Local IPC authentication and host validation primitives (VAL-001)."""

from __future__ import annotations

import hmac
import secrets


def generate_launch_token() -> str:
    """Generate a high-entropy per-launch bearer token."""
    return secrets.token_urlsafe(32)


def verify_bearer_token(authorization_header: str | None, expected_token: str | None) -> bool:
    """Validate an HTTP Authorization Bearer header using constant-time comparison."""
    if not authorization_header or not expected_token:
        return False
    scheme, _, provided = authorization_header.partition(" ")
    if scheme.lower() != "bearer" or not provided:
        return False
    return hmac.compare_digest(provided.strip(), expected_token)


def extract_host_name(host_header: str | None) -> str:
    """Extract normalized hostname (without port) from an HTTP Host header."""
    if not host_header:
        return ""
    raw = host_header.strip().lower()
    if raw.startswith("["):
        end_bracket = raw.find("]")
        if end_bracket == -1:
            return ""
        return raw[1:end_bracket]
    host_part, _, _port = raw.partition(":")
    return host_part


def is_allowed_loopback_host(host_header: str | None, *, allow_testserver: bool = False) -> bool:
    """Return True only when the Host header targets loopback (prevents DNS rebinding)."""
    hostname = extract_host_name(host_header)
    allowed = {"127.0.0.1", "localhost", "::1"}
    if allow_testserver:
        allowed.add("testserver")
    return hostname in allowed
