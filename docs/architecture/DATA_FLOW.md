# Data Flow

## Monitoring flow (Selectable & Process-Aware)

ProjectControls (`Monitoring Only` / enabled watchers) → process-aware scheduler → collectors (`psutil`, `watchdog`, ports, logs, HTTP health, local DB probe, optional `OTLP` / `guardian run`) → secret redaction & normalization → anti-flap & deterministic signature rules → observations → fingerprint correlation/deduplication → incident → evidence ledger.

## Diagnosis flow (Deterministic First, Free-Only AI Optional)

Incident + selected evidence → deterministic signature match (`0` AI tokens) → *[if unresolved & `AI Diagnosis` checked & within per-project quota]* → redaction + consent check → fail-closed `₹0` free-provider check → AI diagnosis request → schema validation → `evidence_refs` grounding validation → diagnosis record (marked as hypothesis).

## Sandbox repair & auto-rebase flow

Validated diagnosis + `Fix in Sandbox` checked + within blast-radius/battery/RAM limits → repair plan + risk engine → isolated Git worktree + cached hardened sandbox container → patch artifact → allowlisted tests / build / optional headless E2E → *[if main project edited before user review]* silent 3-way auto-rebase & re-verify in fresh sandbox → ready on **Common** & **Per-Project Dashboards**.

## Approval, versioning & recovery flow

Human review (diff + risk + verification) → explicit hash-bound approval → workspace conflict recheck → byte-for-byte pre-apply recovery snapshot → apply patch → post-repair stabilization watch → selectable local Git versioning (`Surgical Commit + Recovery Tag` / `Dedicated Repair Branch` / `Apply + Snapshot Only`) → *[on degradation]* safe 1-click rollback or escalation.

## Data transfer rules

- 100% local storage is the permanent default (no cloud control plane).
- External free-AI transfer is strictly opt-in per project, quota-capped, and purpose-limited.
- Redact secrets, tokens, credentials, URL passwords, and excluded paths before logging or outbound calls.
- Send only minimum error context (`50–150` lines max, never full repositories).
- Never mount host credentials or SSH/GitHub tokens into sandboxes; never run autonomous `git push`.
