"""Secret-redacting output formatters for guardian CLI."""

from __future__ import annotations

import json
import re

REDACTED = "[REDACTED]"

_CLI_REDACT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{8,}"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
    re.compile(r"\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bgsk_[A-Za-z0-9]{16,}\b"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"),
    re.compile(
        r"(?i)\b(api[_-]?key|secret|token|password|passwd)\b(\s*[=:]\s*)([\"']?)([^\s\"',;}{]{4,})\3"
    ),
)


def redact_cli_text(text: str) -> str:
    """Mask known secrets in CLI output or wrapped command stderr."""
    result = _CLI_REDACT_PATTERNS[0].sub(rf"\1 {REDACTED}", text)
    result = _CLI_REDACT_PATTERNS[5].sub(rf"\1\2\3{REDACTED}\3", result)
    for pattern in _CLI_REDACT_PATTERNS[1:5]:
        result = pattern.sub(REDACTED, result)
    return result


def format_output(data: object, *, as_json: bool) -> str:
    if as_json:
        return json.dumps(data, indent=2, default=str)
    if isinstance(data, dict):
        return "\n".join(f"{k}: {v}" for k, v in data.items())
    return str(data)
