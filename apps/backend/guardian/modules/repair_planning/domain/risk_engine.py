"""Risk classification engine enforcing REPAIR_POLICY.md (unknown -> high)."""

from __future__ import annotations

import re

from guardian.modules.projects.application.schemas import MaxAutoRisk
from guardian.modules.repair_planning.application.schemas import RiskClass

_HIGH_RISK_PATH_RE = re.compile(
    r"(?:migrations/|alembic|/auth/|/security/|\.env|requirements|package-lock)",
    re.IGNORECASE,
)
_HIGH_RISK_DIFF_RE = re.compile(
    r"(?:DROP\s+TABLE|TRUNCATE\s+TABLE|DELETE\s+FROM|git\s+push|chmod\s+777)",
    re.IGNORECASE,
)

_RISK_RANK: dict[str, int] = {"low": 1, "medium": 2, "high": 3, "unknown": 3}


def classify_repair_risk(
    *,
    requested_risk: RiskClass,
    affected_files: list[str],
    diff_text: str,
    max_auto_risk: MaxAutoRisk,
) -> tuple[RiskClass, bool, str]:
    """Classify risk conservatively and enforce recommend-only for high/unknown risk.

    Returns (effective_risk, is_recommend_only, explanation).
    """
    effective: RiskClass = "high" if requested_risk == "unknown" else requested_risk

    for path in affected_files:
        if _HIGH_RISK_PATH_RE.search(path.replace("\\", "/")):
            effective = "high"
            break

    if _HIGH_RISK_DIFF_RE.search(diff_text):
        effective = "high"

    if effective == "high":
        return (
            "high",
            True,
            "Unknown or high-risk changes are recommend-only and cannot enter auto-apply review.",
        )

    if _RISK_RANK[effective] > _RISK_RANK[max_auto_risk]:
        return (
            effective,
            True,
            f"Risk '{effective}' exceeds project's max_auto_risk='{max_auto_risk}' limit.",
        )

    return (
        effective,
        False,
        f"Risk '{effective}' within project policy; eligible for sandbox verification & approval.",
    )
