"""Unit tests for secret redaction helpers."""

from __future__ import annotations

import pytest
from guardian.core.redaction import REDACTED, redact_text, redact_value


@pytest.mark.unit
@pytest.mark.parametrize(
    ("raw", "secret_fragment"),
    [
        ("Authorization: Bearer super_secret_token_12345", "super_secret_token_12345"),
        ("key=AIzaSyDummyKey1234567890abcdefg", "AIzaSyDummyKey1234567890abcdefg"),
        ("token sk-proj-abcdefghijklmnop1234", "sk-proj-abcdefghijklmnop1234"),
        ("groq gsk_abcdefghijklmnop1234", "gsk_abcdefghijklmnop1234"),
        ("gh ghp_abcdefghijklmnopqrstuvwxyz12", "ghp_abcdefghijklmnopqrstuvwxyz12"),
        ("https://alice:s3cr3tPass@example.com/repo", "s3cr3tPass"),
        ("api_key=my_plain_secret_value", "my_plain_secret_value"),
        (
            "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA\n-----END RSA PRIVATE KEY-----",
            "MIIEowIBAAKCAQEA",
        ),
    ],
)
def test_redact_text_masks_secrets(raw: str, secret_fragment: str) -> None:
    sanitized = redact_text(raw)
    assert secret_fragment not in sanitized
    assert REDACTED in sanitized


@pytest.mark.unit
def test_redact_value_masks_sensitive_keys_recursively() -> None:
    payload = {
        "project": "guardian",
        "api_key": "value-123",
        "nested": {
            "Authorization": "Bearer abcdefgh12345",
            "safe_note": "ok",
        },
        "items": [{"password": "hidden"}, "plain"],
    }
    sanitized = redact_value(payload)
    assert sanitized["project"] == "guardian"
    assert sanitized["api_key"] == REDACTED
    assert sanitized["nested"]["Authorization"] == REDACTED
    assert sanitized["nested"]["safe_note"] == "ok"
    assert sanitized["items"][0]["password"] == REDACTED
    assert sanitized["items"][1] == "plain"
