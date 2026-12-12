# Requirements

Requirement IDs are stable references for implementation and tests.

## Functional requirements

- `FR-001` Add, configure, pause and remove a monitored project.
- `FR-002` Discover repository and project metadata read-only.
- `FR-003` Let users select monitored paths, processes, services and endpoints.
- `FR-004` Collect configured logs, process state, resource metrics and health checks.
- `FR-005` Operate core monitoring and incident persistence without AI.
- `FR-006` Detect incidents through deterministic rules and configured thresholds.
- `FR-007` Correlate and deduplicate related observations.
- `FR-008` Maintain incident lifecycle and severity.
- `FR-009` Store evidence with provenance, timestamps and integrity metadata.
- `FR-010` Separate raw observations, AI hypotheses, proposed actions and verified outcomes.
- `FR-011` Generate diagnosis with evidence references, alternatives and uncertainty.
- `FR-012` Generate a repair plan and risk classification.
- `FR-013` Create candidate changes outside the original workspace.
- `FR-014` Execute tests within a bounded execution environment.
- `FR-015` Present diff, risk, test and verification evidence.
- `FR-016` Require human approval before every repair in initial release.
- `FR-017` Block patch application when workspace conflict checks fail.
- `FR-018` Create a recovery point before applying approved changes.
- `FR-019` Monitor post-repair health and escalate/rollback when safe.
- `FR-020` Persist incident and verified repair history.
- `FR-021` Enforce free-only provider selection and quota policies.
- `FR-022` Queue/pause AI tasks when no eligible free provider is available.
- `FR-023` Provide restricted MCP diagnostic tools.
- `FR-024` Maintain audit records for permissions, agent actions and approvals.
- `FR-025` Operate standalone as an always-on Windows background service and system tray app independent of any IDE.
- `FR-026` Provide explicit per-project control checkboxes (`Monitoring Only`, `AI Diagnosis`, `Fix in Sandbox`, `Allow Safe Process Restart`) plus granular monitor, schedule, battery/RAM, blast-radius, protected-file, and quota controls.
- `FR-027` Provide both a global Common Dashboard and dedicated Per-Project Dashboards.
- `FR-028` Provide a local `guardian` CLI (`status`, `incidents`, `run -- <cmd>`, `doctor`, `backup`).
- `FR-029` Keep IDE MCP access off by default and allow per-project opt-in enablement scoped to the matching workspace path.
- `FR-030` Support selectable local Git versioning modes upon approval (`Surgical Commit + Recovery Tag`, `Dedicated Repair Branch`, `Apply + Snapshot Only`) backed by byte-for-byte pre-apply recovery snapshots.
- `FR-031` Automatically attempt silent 3-way sandbox rebase and re-verification when the main project changes while a candidate fix is pending.
- `FR-032` Support optional loopback OpenTelemetry (`OTLP`) ingestion and headless sandbox E2E verification without requiring a proprietary app SDK.

## Non-functional requirements

- `NFR-001` Least-privilege access to project files and processes.
- `NFR-002` No secrets in logs, prompts or telemetry by default.
- `NFR-003` Local data storage by default (`SQLite` + local artifacts; no cloud control plane).
- `NFR-004` Explicit consent and redaction before cloud AI transfer.
- `NFR-005` Bounded CPU, memory, disk, process and execution time (process-aware sleep + single low-priority sandbox queue).
- `NFR-006` Monitoring must degrade gracefully under resource pressure or battery constraints.
- `NFR-007` Database migrations and backup/restore must be supported.
- `NFR-008` All state-changing operations must be auditable.
- `NFR-009` The application must handle provider outages and quota exhaustion.
- `NFR-010` Product paths and configuration must not be hardcoded to one developer machine.
- `NFR-011` UI must support full keyboard navigation (`Ctrl+K` palette, shortcuts), high-contrast/reduced-motion modes, and accessible status announcements.
- `NFR-012` Tests must cover failure, permission, sandbox containment, versioning, and recovery paths.

## Security requirements

- `SEC-001` Original workspace is never used as an experimental execution directory.
- `SEC-002` External agents cannot bypass Guardian permission and approval checks.
- `SEC-003` Sandbox must deny access to unrelated host paths and credentials.
- `SEC-004` Network access is denied by default for untrusted execution (`--network=none` or isolated `--internal` test DB network with zero internet).
- `SEC-005` Paid AI endpoints and billing paths are blocked by policy.
- `SEC-006` Tool outputs and repository content are treated as untrusted data.
- `SEC-007` Secrets are redacted before logging, error serialization, or external transfer.
- `SEC-008` Unknown repair risk is treated as high risk.
- `SEC-009` No autonomous `git push` or remote GitHub writes, and no host SSH or GitHub credentials mounted inside sandboxes.
