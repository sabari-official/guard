"""Secret redaction utilities for logs, errors, and diagnostic payloads."""

from __future__ import annotations

import re
from typing import Any

REDACTED = "[REDACTED]"

_NON_SECRET_KEYS = frozenset({"log_redact_secrets"})

_SENSITIVE_KEY_PATTERN = re.compile(
    r"(?:api[_-]?key|secret|token|password|passwd|pwd|private[_-]?key|"
    r"access[_-]?key|authorization|auth[_-]?header|cookie|credential|"
    r"connection[_-]?string|dsn)",
    re.IGNORECASE,
)

_URL_CREDENTIAL_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://)([^/\s:@]+):([^/\s@]+)@")
_AUTH_HEADER_RE = re.compile(r"(?i)\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{8,}")
_INLINE_KV_RE = re.compile(
    r"(?i)\b(api[_-]?key|secret|token|password|passwd|private[_-]?key|"
    r"access[_-]?key|authorization)\b(\s*[=:]\s*)([\"']?)"
    r"(?!(?:Bearer|Basic)\s+\[REDACTED\])([^\s\"',;}{]{4,})\3"
)

_DIRECT_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
        re.MULTILINE,
    ),
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
    re.compile(r"\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bgsk_[A-Za-z0-9]{16,}\b"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
)


def is_sensitive_key(key: str) -> bool:
    """Return True if a field or environment variable name indicates a secret."""
    if key.lower() in _NON_SECRET_KEYS:
        return False
    return bool(_SENSITIVE_KEY_PATTERN.search(key))


def redact_text(text: str) -> str:
    """Redact known secret patterns and inline credential assignments from text."""
    result = _URL_CREDENTIAL_RE.sub(rf"\1\2:{REDACTED}@", text)
    result = _AUTH_HEADER_RE.sub(rf"\1 {REDACTED}", result)
    result = _INLINE_KV_RE.sub(rf"\1\2\3{REDACTED}\3", result)
    for pattern in _DIRECT_SECRET_PATTERNS:
        result = pattern.sub(REDACTED, result)
    return result


def redact_value(value: Any, *, key: str | None = None) -> Any:
    """Recursively redact secrets from strings, mappings, and sequences."""
    if key is not None and is_sensitive_key(key):
        return REDACTED
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, dict):
        return {str(k): redact_value(v, key=str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(redact_value(item) for item in value)
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return redact_text(str(value))
