"""Unit tests for structured logging, correlation IDs, and secret filtering."""

from __future__ import annotations

import json
import logging
from io import StringIO
from pathlib import Path

import pytest
from guardian.core.config import GuardianSettings
from guardian.core.logging import (
    CorrelationIdFilter,
    JsonLogFormatter,
    SecretRedactingFilter,
    configure_logging,
    correlation_id_var,
)
from guardian.core.redaction import REDACTED


@pytest.mark.unit
def test_json_logger_redacts_secrets_and_includes_correlation_id() -> None:
    stream = StringIO()
    logger = logging.getLogger("guardian.test.json")
    logger.handlers.clear()
    logger.setLevel(logging.INFO)
    logger.propagate = False

    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonLogFormatter())
    handler.addFilter(CorrelationIdFilter())
    handler.addFilter(SecretRedactingFilter(enabled=True))
    logger.addHandler(handler)

    token = correlation_id_var.set("corr-123")
    try:
        logger.info(
            "Using Bearer secret_value_99999",
            extra={"api_key": "should-not-leak", "safe": "visible"},
        )
    finally:
        correlation_id_var.reset(token)

    entry = json.loads(stream.getvalue().strip())
    assert entry["correlation_id"] == "corr-123"
    assert "secret_value_99999" not in entry["message"]
    assert REDACTED in entry["message"]
    assert entry["extra"]["api_key"] == REDACTED
    assert entry["extra"]["safe"] == "visible"


@pytest.mark.unit
def test_configure_logging_writes_bounded_log_file(tmp_path: Path) -> None:
    settings = GuardianSettings(
        _env_file=None,
        log_dir=tmp_path / "logs",
        log_format="console",
    )
    logger = configure_logging(settings, enable_file_handler=True)
    logger.info("Booting test logger with token=abc123456")

    for handler in list(logger.handlers):
        handler.flush()
        handler.close()
        logger.removeHandler(handler)

    log_file = tmp_path / "logs" / "guardian.log"
    assert log_file.exists()
    content = log_file.read_text(encoding="utf-8")
    assert "abc123456" not in content
    assert REDACTED in content
