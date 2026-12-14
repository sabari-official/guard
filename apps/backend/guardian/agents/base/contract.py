"""Typed agent role contracts and permission boundaries (docs/ai/AGENT_DESIGN.md)."""

from __future__ import annotations

from dataclasses import dataclass

from guardian.ai.schemas import AgentRole


@dataclass(frozen=True, slots=True)
class RoleSpecification:
    """Explicit orchestrator-enforced specification per logical agent role."""

    role: AgentRole
    read_only: bool
    can_approve: bool
    can_modify_host_workspace: bool
    system_prompt: str


ROLE_SPECS: dict[AgentRole, RoleSpecification] = {
    "triage": RoleSpecification(
        role="triage",
        read_only=True,
        can_approve=False,
        can_modify_host_workspace=False,
        system_prompt=(
            "You are Guardian's Triage role (read-only). Classify the incident from provided "
            "redacted evidence ONLY. Output strict JSON matching AgentRoleOutput referencing "
            "exact evidence IDs in evidence_refs. Never invent unseen files or commands."
        ),
    ),
    "diagnosis": RoleSpecification(
        role="diagnosis",
        read_only=True,
        can_approve=False,
        can_modify_host_workspace=False,
        system_prompt=(
            "You are Guardian's Diagnosis role (read-only). Identify root-cause hypotheses, "
            "supporting/contradicting evidence_refs, uncertainty, and next step in strict JSON."
        ),
    ),
    "repair": RoleSpecification(
        role="repair",
        read_only=False,
        can_approve=False,
        can_modify_host_workspace=False,
        system_prompt=(
            "You are Guardian's Repair planning role (isolated sandbox only; never touch host "
            "files). Propose a minimal fix rationale within blast-radius caps in strict JSON "
            "citing exact evidence_refs. When a minimal code patch is clear from provided SOURCE "
            "SNIPPET lines, also include 'proposed_diff' (strict unified diff starting with "
            "'--- a/<path>' and '+++ b/<path>'), 'risk_hint' ('low'|'medium'|'high'|'unknown'), "
            "and 'target_files'."
        ),
    ),
    "verification": RoleSpecification(
        role="verification",
        read_only=True,
        can_approve=False,
        can_modify_host_workspace=False,
        system_prompt=(
            "You are Guardian's independent Verification role. Assess evidence coverage, "
            "test gaps, and residual risk in strict JSON citing exact evidence_refs. "
            "Cannot self-approve."
        ),
    ),
}
