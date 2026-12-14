"""Uniform prompt builder & role runner invoked only by the central orchestrator."""

from __future__ import annotations

import json

from guardian.agents.base.contract import ROLE_SPECS
from guardian.ai.context_builder.builder import MinimizedContext
from guardian.ai.router.router import FreeProviderRouter, RoutedCompletion
from guardian.ai.schemas import AgentRole, AgentRoleOutput
from guardian.ai.structured_output.validator import StructuredOutputValidator


def build_role_user_prompt(
    *,
    role: AgentRole,
    context: MinimizedContext,
    prior_steps: list[AgentRoleOutput],
) -> str:
    """Build bounded user prompt including allowed evidence IDs and prior role summaries."""
    prior_payload = [
        {
            "role": step.role,
            "summary": step.summary,
            "confidence": step.confidence,
            **({"target_files": step.target_files} if step.target_files else {}),
        }
        for step in prior_steps
    ]
    repair_keys = (
        " Also optionally include keys: proposed_diff (unified diff string or null), "
        "risk_hint ('low'|'medium'|'high'|'unknown'), target_files (list of relative paths)."
        if role == "repair"
        else ""
    )
    return (
        f"Role: {role}\n"
        f"Incident ID: {context.incident_id}\n"
        f"Allowed evidence_refs: {sorted(context.allowed_evidence_ids)}\n"
        f"Prior steps JSON: {json.dumps(prior_payload)}\n"
        "Redacted Observations:\n"
        f"{context.prompt_text}\n\n"
        "Respond with one JSON object containing keys: task_id, incident_id, role, summary, "
        f"claims, evidence_refs, alternatives, confidence, recommended_next_step, limitations."
        f"{repair_keys}"
    )


def execute_role_step(
    *,
    role: AgentRole,
    context: MinimizedContext,
    fingerprint: str,
    prior_steps: list[AgentRoleOutput],
    router: FreeProviderRouter,
    validator: StructuredOutputValidator,
) -> tuple[AgentRoleOutput | None, RoutedCompletion]:
    """Execute one bounded agent role via FreeProviderRouter and verify grounding."""
    spec = ROLE_SPECS[role]
    user_prompt = build_role_user_prompt(role=role, context=context, prior_steps=prior_steps)
    routed = router.complete_with_failover(
        project_id=context.project_id,
        incident_id=context.incident_id,
        fingerprint=fingerprint,
        system_prompt=spec.system_prompt,
        user_prompt=user_prompt,
    )
    if routed.completion is None:
        return None, routed

    output = validator.parse_and_validate(
        raw_text=routed.completion.text,
        role=role,
        incident_id=context.incident_id,
        allowed_evidence_ids=context.allowed_evidence_ids,
    )
    return output, routed
