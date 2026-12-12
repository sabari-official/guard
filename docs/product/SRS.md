# Software Requirements Specification

## 1. System context

Guardian is a **solo-developer, 100% local Windows application** consisting of a Tauri 2 desktop UI + system tray, an always-on local FastAPI background runtime, a local SQLite database + artifact store, selectable monitoring collectors (including optional `guardian run` and loopback `OTLP`), a cached isolated sandbox runner, local Git versioning/recovery, optional free-only AI providers, the `guardian` CLI, and an opt-in local MCP server (`guardian-mcp`).

## 2. Actors

- **Solo developer:** Registers projects, toggles per-project controls, reviews Common/Per-Project dashboards, approves/rejects sandbox repairs, and triggers 1-click undo.
- **Guardian background daemon:** Watches enabled monitors (with process-aware sleep), maintains incidents/evidence without AI, and queues sandbox jobs.
- **AI provider (optional):** External free-only inference service (`₹0` spend), untrusted and quota-limited.
- **External IDE / coding agent (opt-in):** Untrusted client connecting via `guardian-mcp` only for projects where the developer enabled MCP access.
- **Operating system & local project processes:** Observed resources within explicitly granted project roots.

## 3. Core state entities

- Project
- ProjectControls (mode checkboxes, enabled monitors, schedule/power guards, blast-radius limits, versioning mode, MCP scope, retention)
- WorkspaceSnapshot
- MonitoredResource
- Observation
- Incident
- EvidenceItem
- Diagnosis
- RepairPlan
- PatchArtifact
- VerificationRun
- Approval
- RecoveryPoint
- RecoveryAction
- VersionRecord (local commit/branch/tag metadata)
- ProviderUsage
- AuditEvent

## 4. State transitions

### Incident
`detected → triaged → investigating → diagnosed → remediation_planned → verifying_candidate → awaiting_approval → applying → monitoring_recovery → resolved`

Alternative terminal or holding states: `rejected`, `suppressed`, `paused`, `escalated`, `failed`, `rolled_back`.

Transitions must be validated by the orchestrator. No arbitrary status mutation by agents.

### Repair
`planned → generated_in_isolation → tested → awaiting_approval → approved → conflict_checked → recovery_point_created → applied → versioned → post_verified`

Alternative holding/rebase/terminal states: `rebased_in_isolation`, `rejected`, `blocked`, `expired`, `failed`, `rolled_back`.

## 5. Interfaces

- Desktop UI / Tray to local backend: authenticated `127.0.0.1` loopback HTTP with per-launch token (`VAL-001`).
- `guardian` CLI to local backend / local runtime: authenticated loopback HTTP + local diagnostic helpers (`run -- <cmd>`).
- Local `OTLP` receiver (optional): loopback-only `127.0.0.1` trace/metric/log ingestion.
- Backend to database: SQLAlchemy repository layer (`SQLite` + Alembic).
- Backend to OS: narrow adapters with explicit permissions (`psutil`, `watchdog`).
- Backend to Git: local Git CLI subprocess invocation with `shell=False` argument arrays.
- Backend to sandbox: cached container/worktree job interface (`VAL-003`).
- Backend to AI provider: fail-closed free-only provider adapter with quotas, consent, and redaction.
- External IDE / coding agent to Guardian: opt-in per-project MCP (`stdio`) read-only tools (`VAL-006`).

## 6. Error handling

- Consistent JSON `ErrorResponse` (`code`, `message`, `correlation_id`, `details`) with secret redaction across all API errors.
- Provider unavailable or quota exhausted: queue/pause AI task; deterministic monitoring continues.
- Monitoring collector unavailable: mark signal stale and raise collector health event.
- Database unavailable: stop state-changing workflow; preserve recoverable diagnostics where possible.
- Sandbox failure or incomplete tests: block patch approval/application; do not claim verification passed.
- Workspace changed after patch creation: attempt silent 3-way rebase + re-test in fresh sandbox; if conflicts persist, block application and require fresh review.
- Post-repair health degradation or unsafe rollback: stop and alert/escalate cleanly.

## 7. Data integrity

All workflow transitions, controls updates, approvals, version records, and recovery actions must be persisted transactionally. Evidence records preserve provenance and separate raw observations from derived analysis.
