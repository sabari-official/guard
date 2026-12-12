"""Structured logging with correlation IDs and secret redaction."""

from __future__ import annotations

import json
import logging
from contextvars import ContextVar
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from typing import Any

from guardian.core.config import GuardianSettings
from guardian.core.redaction import redact_text, redact_value

correlation_id_var: ContextVar[str | None] = ContextVar("guardian_correlation_id", default=None)

_STANDARD_RECORD_ATTRS = frozenset(logging.LogRecord("", 0, "", 0, "", (), None).__dict__.keys())


class CorrelationIdFilter(logging.Filter):
    """Attach the active request/operation correlation ID to each log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = correlation_id_var.get() or "-"
        return True


class SecretRedactingFilter(logging.Filter):
    """Redact secrets from log messages, args, and custom extra attributes."""

    def __init__(self, enabled: bool = True) -> None:
        super().__init__()
        self._enabled = enabled

    def filter(self, record: logging.LogRecord) -> bool:
        if not self._enabled:
            return True

        # Format first so positional/mapping args are interpolated before pattern redaction.
        formatted_msg = record.getMessage()
        record.msg = redact_text(formatted_msg)
        record.args = ()

        for attr, val in list(record.__dict__.items()):
            if attr in _STANDARD_RECORD_ATTRS or attr == "correlation_id":
                continue
            record.__dict__[attr] = redact_value(val, key=attr)
        return True


class JsonLogFormatter(logging.Formatter):
    """Serialize log records as single-line JSON objects."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "correlation_id": getattr(record, "correlation_id", "-"),
            "message": record.getMessage(),
        }
        extras = {
            k: v
            for k, v in record.__dict__.items()
            if k not in _STANDARD_RECORD_ATTRS and k != "correlation_id"
        }
        if extras:
            payload["extra"] = extras
        if record.exc_info:
            payload["exception"] = redact_text(self.formatException(record.exc_info))
        return json.dumps(payload, default=str, ensure_ascii=False)


class ConsoleLogFormatter(logging.Formatter):
    """Human-readable log formatter for local development."""

    def format(self, record: logging.LogRecord) -> str:
        timestamp = datetime.fromtimestamp(record.created, tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        correlation_id = getattr(record, "correlation_id", "-")
        line = (
            f"{timestamp} | {record.levelname:<8} | {correlation_id} | "
            f"{record.name} | {record.getMessage()}"
        )
        if record.exc_info:
            line = f"{line}\n{redact_text(self.formatException(record.exc_info))}"
        return line


def configure_logging(
    settings: GuardianSettings,
    *,
    enable_file_handler: bool = False,
) -> logging.Logger:
    """Configure Guardian's root logger with bounded rotation and secret redaction."""
    root_logger = logging.getLogger("guardian")
    root_logger.disabled = False
    root_logger.setLevel(settings.log_level)
    root_logger.propagate = False

    # Close and clear previous handlers cleanly so repeated calls (e.g. in tests) do not leak.
    for existing in list(root_logger.handlers):
        existing.close()
        root_logger.removeHandler(existing)

    formatter: logging.Formatter = (
        JsonLogFormatter() if settings.log_format == "json" else ConsoleLogFormatter()
    )
    corr_filter = CorrelationIdFilter()
    redact_filter = SecretRedactingFilter(enabled=settings.log_redact_secrets)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    stream_handler.addFilter(corr_filter)
    stream_handler.addFilter(redact_filter)
    root_logger.addHandler(stream_handler)

    if enable_file_handler:
        log_dir = settings.resolved_log_dir()
        log_dir.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            filename=log_dir / "guardian.log",
            maxBytes=settings.log_max_bytes,
            backupCount=settings.log_backup_count,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        file_handler.addFilter(corr_filter)
        file_handler.addFilter(redact_filter)
        root_logger.addHandler(file_handler)

    return root_logger
