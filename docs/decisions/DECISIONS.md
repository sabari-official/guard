# Architecture and Product Decision Records

## Decision status

Approved product and technical working baseline (`0.2.0` finalized solo-local specification). Phase 0 foundation checks are verified; Phase 1+ prototype/security validation gates remain open.

### ADR-001 — Strictly solo-developer, local-first scope (Updated by ADR-011)
- Status: Approved (Revised by `ADR-011`)
- Decision: Guardian AI is strictly a **solo-developer, 100% local downloadable application** on Windows. Cloud control planes, SaaS web dashboards, remote staging/production orchestration, and multi-tenant organization features are excluded from scope.
- Rationale: Keeps onboarding lightweight, eliminates hosting/cloud security surfaces, and focuses deeply on solo-developer local reliability.
- Consequence: All monitoring, storage, sandbox verification, and Git versioning run locally on the developer's machine.

### ADR-002 — Initial and target users (Updated by ADR-011)
- Status: Approved (Revised by `ADR-011`)
- Decision: Individual solo developers working locally on one or more software projects. Team/organization RBAC and shared control planes are out of scope.
- Consequence: Local single-user storage (`SQLite`) and local Windows credential storage are the permanent baseline.

### ADR-003 — Human approval
- Status: Approved
- Decision: Every repair requires explicit human approval before modifying the real project.
- Consequence: No autonomous patch application to the main project workspace.

### ADR-004 — Agent roles and orchestration
- Status: Approved direction; implementation comparison open
- Decision: Central orchestrator with logical triage, diagnosis, repair and verification roles.
- Consequence: Benchmark single-agent and multi-role implementations (`VAL-005`) before finalizing runtime details.

### ADR-005 — Integrations (Updated by ADR-011)
- Status: Approved (Revised by `ADR-011`)
- Decision: Standalone app with **zero IDE dependency**; **opt-in per-project MCP server** (`guardian-mcp` over `stdio`) disabled by default; local `guardian` CLI; optional local loopback `OTLP` ingestion. No hosted web app and no proprietary app SDK.
- Consequence: Any IDE/coding agent can query Guardian when the user enables MCP for that project, without bypassing Guardian's sandbox or approval gates.

### ADR-006 — Free-only AI
- Status: Approved
- Decision: No paid inference access, credits, trials or automatic billing (`₹0` spend).
- Consequence: Provider router must fail closed (`paid_providers_allowed=False`) and queue/pause when free capacity is unavailable. Deterministic checks run first.

### ADR-007 — Knowledge
- Status: Approved
- Decision: Structured incident history first; advanced RAG only when justified.
- Consequence: No vector database in baseline.

### ADR-008 — Application architecture
- Status: Approved
- Decision: Tauri 2 + React/TypeScript/Vite + Python/FastAPI + SQLite, modular monolith.
- Consequence: Validate packaging, IPC, monitoring overhead, and sandbox security (`VAL-001`–`VAL-003`).

### ADR-009 — Hardware strategy
- Status: Approved
- Decision: Develop on current laptop (`i7-7600U`, `16 GB` RAM); optimize execution (process-aware sleep, single low-priority sandbox queue, battery/RAM guards) and preserve portability.
- Consequence: Avoid heavy concurrent local workloads and verify current host security.

### ADR-010 — Phase 0 workspace tooling, contracts and layout reconciliation
- Status: Approved (Verified in Phase 0)
- Decision: Use `npm` workspaces (`packages/shared-types`, `apps/desktop`), Python 3.11 `venv` + `pip`, and organized PowerShell scripts (`scripts/{setup,development,testing}/`) matching the verified Windows environment; organize documentation into `docs/{product,architecture,engineering,security,ai,integrations,operations,research,decisions}` with root `README.md`, `AGENTS.md`, `PROJECT_CONTEXT.md`, `CONTRIBUTING.md`, `SECURITY.md`, and `CHANGELOG.md` aligned to [CODEBASE_STRUCTURE.md](../architecture/CODEBASE_STRUCTURE.md); structure backend modules under `apps/backend/guardian/` (`application.py`, `core/exceptions.py`, `api/middleware/`, `api/exception_handlers/`, and vertical-slice `modules/` without duplicate domain trees) and desktop entry under `apps/desktop/src/app/main.tsx` + `pages/dashboard/`; codify `ErrorResponse` and `HealthResponse` in `packages/contracts/json-schema/common.schema.json` enforced by backend contract tests.
- Consequence: Avoids unverified `pnpm`/`uv`/`make` dependencies, eliminates competing folder trees, keeps `.venv` and `node_modules` off the constrained `C:` drive, and maintains one authoritative codebase structure.

### ADR-011 — Finalized solo-local product model: always-on background, selectable controls, dual dashboards & versionized recovery
- Status: Approved (`0.2.0` finalized product design)
- Decision:
  1. **Single local Windows download** bundling: Guardian Desktop + System Tray (`Tauri 2`), Always-On Background Engine (`FastAPI` + `SQLite`), `guardian` CLI, and opt-in `guardian-mcp`.
  2. **Standalone & Always-On:** Independent of IDEs; starts with Windows (configurable) to watch registered project folders continuously.
  3. **Dual Dashboards:** Provide a **Common Dashboard** (global runtime health, priority approvals/incidents queue, all-projects grid, global rollback feed) and a **Per-Project Dashboard** (dedicated view per added folder).
  4. **Explicit Per-Project Controls & Mode Checkboxes:** Support selectable checkboxes (`Monitoring Only`, `AI Diagnosis`, `Fix in Sandbox`, `Allow Safe Process Restart`), granular monitor checkboxes (processes, ports, logs, HTTP health, local DB/container probe, config/Git drift, `OTLP`, `guardian run`), process-aware sleep mode, battery/RAM caps, anti-flap thresholds, blast-radius limits, and per-project AI quota caps.
  5. **Smooth Sandbox & Rebase:** Use cached per-project sandbox base images, optional `--internal` test DB containers (zero internet), and silent background 3-way auto-rebase in sandbox if main workspace files change before approval.
  6. **Project Versioning on Approval & Local Git Only:** Support selectable versioning modes (`Surgical Commit + Recovery Tag`, `Dedicated Repair Branch`, `Apply + Snapshot Only`) backed by byte-for-byte pre-apply recovery snapshots. Never mount host SSH/GitHub tokens in sandboxes and never run autonomous `git push`.
- Consequence: Delivers unattended background reliability maintenance in isolated sandboxes while keeping main project cores undisturbed until explicit user approval.

## Open validation records

### VAL-001 — Desktop sidecar and IPC
- Required evidence: repeatable lifecycle, startup/tray behavior, authenticated loopback communication, crash handling, and packaging.

### VAL-002 — Monitoring overhead
- Required evidence: measured idle (process-aware sleep) and active CPU/RAM/disk usage across representative projects.

### VAL-003 — Sandbox containment
- Required evidence: cached-image performance, filesystem/symlink escape, `--network=none` / `--internal` network isolation, credential absence, resource ceiling, and cleanup tests.

### VAL-004 — Free provider eligibility
- Required evidence: current official terms, account quota, deterministic-first filtering, and billing fail-closed tests.

### VAL-005 — Agent orchestration
- Required evidence: comparative benchmark on labelled incidents.

### VAL-006 — MCP compatibility
- Required evidence: tested client/version capability matrix, opt-in per-project scoping, and permission tests.

### VAL-007 — Developer workflow validation
- Required evidence: solo-developer workflow validation on multi-service local stacks and zero-AI incident black-box value.
