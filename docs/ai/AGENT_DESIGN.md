# Agent Design

## Common agent contract

Each agent receives a bounded task, project/incident identifiers, permitted evidence references, allowed tools, time/token/request budgets and output schema.

Each output includes:
- `task_id`
- `incident_id`
- `role`
- `summary`
- `claims`
- `evidence_refs`
- `alternatives`
- `confidence` or uncertainty statement
- `recommended_next_step`
- `limitations`

## Triage agent

Input: incident and deterministic observations.
Output: category, severity suggestion, deduplication/correlation suggestions.
Permissions: read-only.
Must not: edit files, execute arbitrary commands or approve actions.

## Diagnosis agent

Input: incident and approved evidence.
Output: root-cause hypotheses, supporting and contradicting evidence, missing evidence and confidence.
Permissions: read-only investigation tools.
Must not: modify original workspace.

## Repair agent

Input: validated diagnosis, repair constraints and isolated workspace.
Output: minimal patch artifact and rationale.
Permissions: isolated patch workspace and approved test interface only.
Must not: apply changes to original workspace or alter policy.

## Verification agent

Input: patch hash, baseline tests, test results and relevant evidence.
Output: independent assessment, test gaps and residual risk.
Must not: approve its own output or bypass human approval.

## Orchestrator

Owns state, budgets, retries, cancellation, permissions, checkpoints and transitions. All tool calls are authorized centrally.
