"""Controlled, read-only reproduction planner (never runs project code on host)."""

from __future__ import annotations

from guardian.modules.diagnosis.application.schemas import ReproductionPlan
from guardian.modules.incidents.application.schemas import EvidenceItemSummary
from guardian.modules.projects.application.schemas import ProjectControls


def _select_candidate_command(
    evidence: list[EvidenceItemSummary],
    allowed_commands: list[str],
    suggested_commands: list[str],
) -> tuple[str | None, bool]:
    """Choose the narrowest verification command from allowlisted or suggested commands."""
    joined = " ".join(ev.content_text.lower() for ev in evidence)
    pool = allowed_commands if allowed_commands else suggested_commands
    is_allowlisted = bool(allowed_commands)

    if not pool:
        return None, False

    preferred_tokens: tuple[str, ...]
    if "pytest" in joined or "modulenotfounderror" in joined or "traceback" in joined:
        preferred_tokens = ("pytest", "python -m pytest", "ruff")
    elif "vitest" in joined or "tsc" in joined or "npm" in joined or "cannot find module" in joined:
        preferred_tokens = ("npm test", "vitest", "tsc")
    else:
        preferred_tokens = ()

    for token in preferred_tokens:
        for cmd in pool:
            if token in cmd.lower():
                return cmd, is_allowlisted

    return pool[0], is_allowlisted


class ReproductionPlanner:
    """Plan deterministic verification commands strictly gated by project policy."""

    def build_plan(
        self,
        *,
        evidence: list[EvidenceItemSummary],
        controls: ProjectControls,
        suggested_commands: list[str],
    ) -> ReproductionPlan:
        """Produce a dry-run or sandbox-ready plan without running host commands."""
        candidate, from_allowlist = _select_candidate_command(
            evidence,
            controls.sandbox.allowed_commands,
            suggested_commands,
        )

        if controls.modes.monitoring_only:
            return ReproductionPlan(
                reproducible=False,
                mode="dry-run-plan",
                command=candidate,
                rationale=(
                    "Read-only reproduction plan generated from project discovery "
                    "without executing project code."
                ),
                blocked_reason=(
                    "Project is in Monitoring Only mode. Disable Monitoring Only and enable "
                    "Fix in Sandbox to execute reproduction in an isolated worktree."
                ),
            )

        if not controls.modes.fix_in_sandbox:
            return ReproductionPlan(
                reproducible=False,
                mode="dry-run-plan",
                command=candidate,
                rationale="Dry-run plan prepared; sandbox execution is disabled for this project.",
                blocked_reason=(
                    "Fix in Sandbox checkbox is disabled in Project Controls; "
                    "reproduction remains read-only."
                ),
            )

        if candidate is None or not from_allowlist:
            return ReproductionPlan(
                reproducible=False,
                mode="dry-run-plan",
                command=candidate,
                rationale="Dry-run plan prepared from suggested discovery commands.",
                blocked_reason=(
                    "No allowlisted command configured under Project Controls -> Sandbox. "
                    "Approve an explicit safe command before sandbox execution."
                ),
            )

        return ReproductionPlan(
            reproducible=True,
            mode="sandbox-ready",
            command=candidate,
            rationale=(
                f"Allowlisted command '{candidate}' selected for isolated sandbox execution "
                f"at '{controls.sandbox.verification_depth}' depth."
            ),
            blocked_reason=None,
        )
