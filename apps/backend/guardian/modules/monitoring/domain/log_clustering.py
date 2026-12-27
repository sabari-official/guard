"""Drain-style streaming structural log template clustering (0 AI tokens)."""

from __future__ import annotations

import re
from dataclasses import dataclass

_UUID_RE = re.compile(
    r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b",
    re.IGNORECASE,
)
_IP_PORT_RE = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d{1,5})?\b")
_HEX_RE = re.compile(r"\b0x[0-9a-f]+\b|\b[0-9a-f]{16,}\b", re.IGNORECASE)
_POSIX_PATH_RE = re.compile(r"(?:/[A-Za-z0-9._-]+){2,}")
_WIN_PATH_RE = re.compile(r"[A-Za-z]:\\(?:[A-Za-z0-9._-]+\\)*[A-Za-z0-9._-]+")
_NUM_RE = re.compile(r"\b\d+(?:\.\d+)?\b")
_WS_RE = re.compile(r"\s+")


@dataclass(frozen=True, slots=True)
class LogClusterSummary:
    """One grouped log error template with frequency count and sample message."""

    template: str
    count: int
    sample: str


def normalize_log_template(line: str) -> str:
    """Convert variable tokens in a log line into a canonical structural template."""
    text = line.strip()
    text = _UUID_RE.sub("<UUID>", text)
    text = _IP_PORT_RE.sub("<ADDR>", text)
    text = _WIN_PATH_RE.sub("<PATH>", text)
    text = _POSIX_PATH_RE.sub("<PATH>", text)
    text = _HEX_RE.sub("<HEX>", text)
    text = _NUM_RE.sub("<NUM>", text)
    text = _WS_RE.sub(" ", text)
    return text[:220]


def cluster_log_lines(lines: list[str], *, max_clusters: int = 8) -> list[LogClusterSummary]:
    """Group matching log lines by structural template ordered by descending frequency."""
    buckets: dict[str, tuple[int, str]] = {}
    for raw in lines:
        cleaned = raw.strip()
        if not cleaned:
            continue
        tpl = normalize_log_template(cleaned)
        prev = buckets.get(tpl)
        if prev is None:
            buckets[tpl] = (1, cleaned[:240])
        else:
            buckets[tpl] = (prev[0] + 1, prev[1])

    ordered = sorted(buckets.items(), key=lambda item: (-item[1][0], item[0]))
    return [
        LogClusterSummary(template=tpl, count=cnt, sample=sample)
        for tpl, (cnt, sample) in ordered[:max_clusters]
    ]
