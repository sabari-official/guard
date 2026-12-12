"""Explicit finite-state machine for Incident lifecycle transitions (SRS Section 4)."""

from __future__ import annotations

from typing import Literal

from guardian.core.exceptions import ConflictError

IncidentStatus = Literal[
    "detected",
    "triaged",
    "investigating",
    "diagnosed",
    "remediation_planned",
    "verifying_candidate",
    "awaiting_approval",
    "applying",
    "monitoring_recovery",
    "resolved",
    "rejected",
    "suppressed",
    "paused",
    "escalated",
    "failed",
    "rolled_back",
]

OPEN_INCIDENT_STATUSES: frozenset[str] = frozenset(
    {
        "detected",
        "triaged",
        "investigating",
        "diagnosed",
        "remediation_planned",
        "verifying_candidate",
        "awaiting_approval",
        "applying",
        "monitoring_recovery",
        "paused",
    }
)

TERMINAL_INCIDENT_STATUSES: frozenset[str] = frozenset(
    {
        "resolved",
        "rejected",
        "suppressed",
        "escalated",
        "failed",
        "rolled_back",
    }
)

ALLOWED_INCIDENT_TRANSITIONS: dict[str, frozenset[str]] = {
    "detected": frozenset(
        {"triaged", "investigating", "suppressed", "paused", "escalated", "resolved"}
    ),
    "triaged": frozenset(
        {"investigating", "diagnosed", "suppressed", "paused", "escalated", "resolved"}
    ),
    "investigating": frozenset({"diagnosed", "paused", "escalated", "failed", "resolved"}),
    "diagnosed": frozenset({"remediation_planned", "paused", "escalated", "resolved"}),
    "remediation_planned": frozenset({"verifying_candidate", "rejected", "paused", "escalated"}),
    "verifying_candidate": frozenset({"awaiting_approval", "failed", "paused", "escalated"}),
    "awaiting_approval": frozenset({"applying", "rejected", "paused", "escalated"}),
    "applying": frozenset({"monitoring_recovery", "failed", "rolled_back", "escalated"}),
    "monitoring_recovery": frozenset({"resolved", "rolled_back", "escalated", "failed"}),
    "paused": frozenset(
        {"detected", "triaged", "investigating", "diagnosed", "suppressed", "resolved"}
    ),
    "resolved": frozenset(),
    "rejected": frozenset(),
    "suppressed": frozenset({"detected"}),
    "escalated": frozenset({"resolved", "triaged"}),
    "failed": frozenset({"triaged", "escalated", "resolved"}),
    "rolled_back": frozenset({"triaged", "escalated", "resolved"}),
}


def validate_incident_transition(current: str, target: str) -> None:
    """Ensure transition follows the orchestrator state machine."""
    allowed = ALLOWED_INCIDENT_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise ConflictError(
            f"Incident transition '{current}' -> '{target}' is not permitted.",
        )
