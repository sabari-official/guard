# AI Architecture

## Role of AI

AI assists with triage, diagnosis, repair proposal, and verification analysis **only when enabled for a project** (`AI Diagnosis` / `Fix in Sandbox` checkboxes). It never owns permissions, monitoring truth, workflow state transitions, or repair approval.

## Request lifecycle

1. Orchestrator confirms project controls permit AI (`AI Diagnosis` enabled, not `Monitoring Only`) and checks deterministic signature rules first (`0` AI tokens).
2. Check per-project quota caps and deduplication cooldown window.
3. Gather minimum relevant evidence (`50–150` lines max, excluding protected/excluded paths).
4. Redact secrets (`guardian/core/redaction.py` + custom project rules) and enforce one-time project consent.
5. Check free-provider eligibility, quota, and `₹0` billing policy (`paid_providers_allowed=False`).
6. Select an eligible free provider/model (`Gemini`, `Groq`, `OpenRouter :free`).
7. Invoke with bounded context, time, and output.
8. Parse structured output, validate schema, verify `evidence_refs` grounding, and enforce blast-radius limits.
9. Reject unsupported claims or mark uncertainty.
10. Persist output as AI-derived data (distinct from raw observations).
11. Orchestrator decides next permitted transition.

## Logical roles

- **Triage:** Classify and prioritize; read-only, no repair.
- **Diagnosis:** Investigate root cause, alternatives, and uncertainty; read-only.
- **Repair:** Propose minimal patch inside isolated worktree/sandbox within blast-radius and protected-file limits; never touches original workspace.
- **Verification:** Independently assess patch, test results, and skipped tests; cannot approve.

## Orchestration

Use a central explicit state machine. Agents do not freely communicate or grant each other permissions. Shared state is typed and persisted in SQLite.

## Evaluation (`VAL-005`)

Benchmark single agent with tools vs. four sequential logical roles vs. selective parallel investigation on the golden incident corpus, measuring diagnosis accuracy, evidence grounding, patch success, regressions, latency, and free quota consumption.

## Failure behaviour

- No eligible free provider / quota exhausted → queue/pause AI task; deterministic monitoring continues.
- Malformed output → reject and retry within strict limits.
- Contradictory evidence → lower confidence/escalate.
- Unsupported diagnosis → report unknown (`High` risk manual recommendation only).
- Verification failure → block approval/application.
