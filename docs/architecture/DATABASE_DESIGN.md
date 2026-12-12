# Database Design

## Initial & target storage

SQLite for solo local single-user operation (no multi-tenant server database required). SQLAlchemy models and Alembic migrations own schema evolution.

## Core tables (conceptual)

- `projects`: project identity, root path, stack preset, status (`active`/`paused`/`archived`), and ignored/protected paths.
- `project_controls`: per-project mode checkboxes (`monitoring_only`, `ai_diagnosis`, `fix_in_sandbox`, `allow_safe_restart`), enabled monitors config, schedule/power guards (`process_aware`, battery/RAM caps), anti-flap thresholds, blast-radius caps, AI quota/redaction policy, versioning mode, MCP opt-in toggle/scopes, and retention limits.
- `workspace_snapshots`: commit/ref and relevant workspace fingerprint.
- `monitored_resources`: selected processes, ports, endpoints, log paths, DB probes, and service configuration.
- `observations`: timestamped raw monitoring observations.
- `incidents`: incident lifecycle, severity, fingerprint, and correlation key.
- `incident_evidence`: links incidents to evidence records.
- `evidence_items`: source, type, timestamp, content reference, redaction status, and integrity metadata.
- `diagnoses`: deterministic rule match or AI hypotheses, confidence, supporting/contradicting evidence references.
- `repair_plans`: intended changes, rationale, blast radius, and risk class.
- `patch_artifacts`: isolated patch location/reference, SHA-256 hash, rebase lineage, and affected files.
- `verification_runs`: command/test identifiers, sandbox cache ID, results, skipped tests + reasons, duration, and environment.
- `approvals`: actor, decision, scope, timestamp, versioning mode selected, and reviewed artifact hash.
- `recovery_points`: pre-change byte-for-byte state references (including uncommitted WIP).
- `recovery_actions`: apply, local Git versioning, or rollback result.
- `version_records`: local Git commit SHA, branch/tag name, and link to incident/approval.
- `provider_usage`: provider/model, per-project quota accounting, request outcome, and billing eligibility (`₹0` verified).
- `audit_events`: actor, action, resource, result, and correlation ID.

## Data rules

- Store large logs, patch diffs, recovery archives, and test output as artifacts; database stores metadata and references.
- Never store secrets or API keys in SQLite or evidence artifacts (use Windows Credential Manager for credentials).
- Enforce per-project retention limits and user-triggered history purge.
- Preserve audit, version, and approval history.
- Keep raw observations distinct from AI-derived conclusions.
- Use transactions for all workflow, approval, and versioning state transitions.
- Index project ID, incident status, fingerprint, timestamps, and correlation keys.
- Backups must capture both SQLite and referenced local artifacts consistently.
