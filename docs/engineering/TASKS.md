# Task Register

Status values: `OPEN`, `IN_PROGRESS`, `BLOCKED`, `DONE`, `VERIFIED`.  
Per [CODEBASE_STRUCTURE.md](../architecture/CODEBASE_STRUCTURE.md), every task maps explicitly to target modules/paths and acceptance tests. Do not mark a task `DONE` or `VERIFIED` without recorded test evidence.

---

## Phase 0 — Foundation

- [x] `GUA-001` **VERIFIED** — Initialize Git repository, root hygiene (`.gitignore`, `.editorconfig`, `.env.example`), `npm` workspaces, `packages/contracts`, `packages/shared-types`, `packages/config`, `.vscode/`, and organized `scripts/` & `docs/`.
  - *Modules / Paths:* `.gitignore`, `.env.example`, `package.json`, `packages/contracts/`, `packages/shared-types/`, `packages/config/`, `scripts/`, `docs/`
  - *Acceptance:* `tests/unit/test_contracts.py`, `git status`, `npm run build`
- [x] `GUA-002` **VERIFIED** — Configure formatting, linting, strict typing, and test runners across backend (`ruff`, `mypy`, `pytest`) and frontend (`tsc`, `eslint`, `prettier`, `vitest`).
  - *Modules / Paths:* `apps/backend/pyproject.toml`, `apps/desktop/eslint.config.js`, `apps/desktop/tsconfig.json`, `apps/desktop/vite.config.ts`
  - *Acceptance:* `scripts/testing/run-all-tests.ps1` (`25` pytest + `5` vitest passing, `0` npm audit vulnerabilities)
- [x] `GUA-003` **VERIFIED** — Implement centralized secret redaction and structured JSON/console logging with correlation IDs and bounded rotation.
  - *Modules / Paths:* `apps/backend/guardian/core/redaction.py`, `apps/backend/guardian/core/logging.py`, `apps/backend/guardian/api/middleware/correlation.py`
  - *Acceptance:* `apps/backend/tests/unit/test_redaction.py`, `apps/backend/tests/unit/test_logging.py`
- [x] `GUA-004` **VERIFIED** — Implement validated configuration (`GuardianSettings`, loopback host check, `paid_providers_allowed=False` guard) and OS secret storage.
  - *Modules / Paths:* `apps/backend/guardian/core/config.py`, `.env.example`, `apps/backend/guardian/infrastructure/encryption/`
  - *Acceptance:* `apps/backend/tests/unit/test_config.py`, `apps/backend/tests/security/test_zero_billing_guard.py` (completed alongside `GUA-014` Windows Credential Manager adapter)
- [x] `GUA-005` **VERIFIED** — Implement canonical `API.md` `ErrorResponse` exception envelope, `GET /api/v1/health`, and React `DashboardPage` + `ErrorBoundary` + loopback API client.
  - *Modules / Paths:* `apps/backend/guardian/core/exceptions.py`, `apps/backend/guardian/api/exception_handlers/`, `apps/backend/guardian/api/v1/health.py`, `apps/desktop/src/pages/dashboard/`, `apps/desktop/src/services/api/`
  - *Acceptance:* `apps/backend/tests/api/test_errors_and_health.py`, `apps/desktop/src/app/App.test.tsx`, `apps/desktop/src/services/api/client.test.ts`
- [x] `GUA-006` **VERIFIED** — Establish CI pipeline and contribution workflow.
  - *Modules / Paths:* `.github/workflows/ci.yml`, `.github/PULL_REQUEST_TEMPLATE.md`, `CONTRIBUTING.md`
  - *Acceptance:* CI steps match `scripts/testing/run-all-tests.ps1`

---

## Phase 1 — Desktop / Backend Foundation (`VAL-001`)

- [x] `GUA-010` **VERIFIED** — Prototype Tauri 2 shell (`src-tauri`), Windows System Tray menu, Start-with-Windows toggle, and managed FastAPI sidecar lifecycle (`VAL-001`).
  - *Modules / Paths:* `apps/desktop/src-tauri/src/{sidecar,lifecycle,commands,events,platform/windows}/`, `apps/backend/guardian/core/lifecycle.py`, `apps/backend/guardian/sidecar.py`
  - *Acceptance:* `cargo test` (`2` Rust security tests), `apps/backend/tests/integration/test_sidecar_lifecycle.py` (real subprocess ephemeral port + readiness + graceful shutdown)
- [x] `GUA-011` **VERIFIED** — Implement and threat-test per-launch bearer token authentication and strict `Host`/origin guards on `127.0.0.1` IPC (`VAL-001`).
  - *Modules / Paths:* `apps/backend/guardian/core/security.py`, `apps/backend/guardian/api/dependencies.py`, `apps/backend/guardian/api/middleware/host_guard.py`, `apps/desktop/src-tauri/src/security/`
  - *Acceptance:* `apps/backend/tests/security/test_local_api_auth.py` (unauthenticated/spoofed requests rejected, `401`/`403` enforced)
- [x] `GUA-012` **VERIFIED** — Initialize SQLite + SQLAlchemy + Alembic migrations and persistent non-secret settings API.
  - *Modules / Paths:* `apps/backend/guardian/infrastructure/database/`, `apps/backend/migrations/`, `apps/backend/guardian/modules/settings/`, `apps/backend/guardian/api/v1/settings.py`
  - *Acceptance:* `apps/backend/tests/integration/test_migrations.py` (`upgrade`/`downgrade` + settings persistence + audit row), `apps/desktop/src/services/api/client.test.ts`, `apps/desktop/src/app/App.test.tsx`

---

## Phase 2 — Project Intelligence & Per-Project Controls

- [x] `GUA-020` **VERIFIED** — Build Project Registry, Per-Project Controls (`Monitoring Only`, `AI Diagnosis`, `Fix in Sandbox`, `Allow Safe Process Restart`, watchers, schedules, protected files, blast-radius & versioning policy) and Common/Per-Project Dashboard navigation.
  - *Modules / Paths:* `apps/backend/guardian/modules/projects/`, `apps/backend/guardian/api/v1/{projects,dashboard}.py`, `apps/backend/migrations/versions/20261212_0002_projects_and_controls.py`, `apps/desktop/src/pages/{dashboard,projects}/`, `apps/desktop/src/features/project-management/`
  - *Acceptance:* `apps/backend/tests/modules/test_project_controls.py`, `apps/backend/tests/unit/test_contracts.py`, `apps/desktop/src/app/App.test.tsx`
- [x] `GUA-021` **VERIFIED** — Build path/symlink confinement and read-only repository, Git (`shell=False`), dependency, environment, and service discovery.
  - *Modules / Paths:* `apps/backend/guardian/core/permissions.py`, `apps/backend/guardian/integrations/git/client.py`, `apps/backend/guardian/modules/projects/application/discovery.py`
  - *Acceptance:* `apps/backend/tests/security/test_path_confinement.py`, `apps/backend/tests/modules/test_discovery.py` (symlink test skipped on Windows without developer mode/elevation; zero mutations to discovered repos)

---

## Phase 3 — Monitoring, CLI & Loopback OTLP (`VAL-002`)

- [x] `GUA-022` **VERIFIED** — Implement selectable collectors (`psutil` processes + ports, `watchdog` logs + filters, HTTP loopback health, local DB probe, config/Git drift) and optional loopback `OTLP` receiver.
  - *Modules / Paths:* `apps/backend/guardian/modules/monitoring/`, `apps/backend/guardian/api/v1/monitoring.py`, `apps/backend/migrations/versions/20261212_0003_monitoring_observations.py`, `packages/contracts/json-schema/monitoring.schema.json`
  - *Acceptance:* `apps/backend/tests/modules/test_collectors.py`, `apps/backend/tests/unit/test_contracts.py` (only checked monitors run; secrets redacted; SSRF & traversal blocked)
- [x] `GUA-023` **VERIFIED** — Implement process-aware sleep scheduler, adaptive sampling, battery/RAM pause guards, and `VAL-002` overhead benchmark.
  - *Modules / Paths:* `apps/backend/guardian/core/scheduler.py`, `apps/backend/guardian/core/resource_limits.py`, `tests/performance/test_monitoring_overhead.py`
  - *Acceptance:* `tests/performance/test_monitoring_overhead.py` (`VAL-002` idle sleep & active latency/RSS verified)
- [x] `GUA-024` **VERIFIED** — Implement `guardian` CLI (`status`, `incidents`, `run -- <cmd>`, `doctor`, `backup`).
  - *Modules / Paths:* `apps/guardian-cli/guardian_cli/`, `apps/guardian-cli/tests/`
  - *Acceptance:* `apps/guardian-cli/tests/test_cli_run_and_status.py` (`guardian run` captures exit code & redacts secrets; `backup` creates consistent SQLite archive)

---

## Phase 4 — Incident Lifecycle, Evidence Ledger & Self-Monitoring

- [x] `GUA-025` **VERIFIED** — Implement deterministic rules, anti-flap thresholds, fingerprint correlation/deduplication, immutable evidence ledger, validated lifecycle state machine, audit log, and Guardian self-monitoring (notifications/alerting UI deferred/surfaced inline via Common Dashboard self-health alerts).
  - *Modules / Paths:* `apps/backend/guardian/modules/{incidents,guardian_health}/`, `apps/backend/guardian/api/v1/{incidents,audit,guardian_health}.py`, `packages/contracts/json-schema/incidents.schema.json`, `apps/desktop/src/features/incidents/IncidentEvidencePanel.tsx`
  - *Acceptance:* `apps/backend/tests/modules/test_incidents_and_evidence.py`, `apps/backend/tests/unit/test_contracts.py`, `apps/backend/tests/integration/test_migrations.py`, `apps/desktop/src/app/App.test.tsx` (golden incidents, redacted SHA-256 evidence, state machine, self-health, and audit verified with `ai_enabled=False`)

---

## Phase 5 — Evidence-Grounded Diagnosis & Reproduction

- [x] `GUA-026` **VERIFIED** — Implement deterministic local signature rules (`0` AI tokens), controlled reproduction planner, and Common/Per-Project incident + two-layer evidence clarity UI.
  - *Modules / Paths:* `apps/backend/guardian/modules/{diagnosis,reproduction}/`, `apps/backend/guardian/api/v1/incidents.py`, `packages/contracts/json-schema/diagnosis.schema.json`, `apps/desktop/src/features/{diagnosis,incidents}/`
  - *Acceptance:* `apps/backend/tests/modules/test_deterministic_diagnosis.py`, `apps/backend/tests/unit/test_contracts.py`, `apps/backend/tests/integration/test_migrations.py`, `apps/desktop/src/app/App.test.tsx` (facts vs hypotheses visually separated; uncertainty & evidence_refs verified)

---

## Phase 6 — AI Orchestration & Free-Only Provider Router (`VAL-004`, `VAL-005`)

- [x] `GUA-014` **VERIFIED** — Implement Windows Credential Manager secret adapter, fail-closed `₹0` free-only provider registry/router, per-project quota caps, cooldown, consent gate, and free provider adapters (`Gemini`, `Groq`, `OpenRouter :free`, `Cloudflare`) (`VAL-004`).
  - *Modules / Paths:* `apps/backend/guardian/infrastructure/encryption/`, `apps/backend/guardian/ai/`, `integrations/providers/README.md`, `apps/backend/guardian/api/v1/providers.py`, `apps/desktop/src/features/diagnosis/FreeProvidersPanel.tsx`
  - *Acceptance:* `apps/backend/tests/security/test_zero_billing_guard.py`, `apps/backend/tests/unit/test_contracts.py`, `apps/backend/tests/integration/test_migrations.py`
- [x] `GUA-015` **VERIFIED** — Implement central state-machine orchestrator and logical agent roles (`Triage`, `Diagnosis`, `Repair`, `Verification`) with structured output & `evidence_refs` grounding checks (`VAL-005`).
  - *Modules / Paths:* `apps/backend/guardian/modules/ai_orchestration/`, `apps/backend/guardian/agents/`, `apps/backend/guardian/api/v1/incidents.py`
  - *Acceptance:* `apps/backend/tests/agents/test_orchestrator_state_machine.py`, `tests/performance/benchmark_agent_roles.py`, `apps/desktop/src/app/App.test.tsx`

---

## Phase 7 — Cached Sandbox & Verification (`VAL-003`)

- [x] `GUA-013` **VERIFIED** — Build isolated staging worktree manager, cached per-project sandbox image runner (`--network=none` & `--internal` network isolation), single low-priority queue (`max 1`), and full `VAL-003` containment security suite.
  - *Modules / Paths:* `apps/backend/guardian/modules/sandbox/`, `infrastructure/sandbox/README.md`
  - *Acceptance:* `apps/backend/tests/security/test_sandbox_containment.py` (path/symlink escape, container hardening flags, credential absence, original-workspace immutability, cleanup verified)
- [x] `GUA-027` **VERIFIED** — Build allowlisted test/build verification runner and independent regression verifier (`strict gate`).
  - *Modules / Paths:* `apps/backend/guardian/modules/verification/`, `apps/backend/guardian/api/v1/verification.py`, `packages/contracts/json-schema/verification.schema.json`, `apps/desktop/src/features/test-results/VerificationPanel.tsx`
  - *Acceptance:* `apps/backend/tests/modules/test_verification_runner.py`, `apps/backend/tests/unit/test_contracts.py`, `apps/backend/tests/integration/test_migrations.py`, `apps/desktop/src/app/App.test.tsx` (incomplete/timed-out runs never marked passed)

---

## Phase 8 — Controlled Repair, Auto-Rebase & Local Git Versioning

- [x] `GUA-028` **VERIFIED** — Implement repair planner, risk engine (`unknown` → `high`), Protected Core Files guard, blast-radius caps, candidate patch generator, and silent background 3-way sandbox auto-rebase.
  - *Modules / Paths:* `apps/backend/guardian/modules/{repair_planning,patch_management}/`, `apps/backend/guardian/api/v1/repairs.py`, `packages/contracts/json-schema/repairs.schema.json`
  - *Acceptance:* `apps/backend/tests/modules/test_repair_policy_and_rebase.py`, `apps/backend/tests/unit/test_contracts.py` (protected paths & oversized patches blocked; auto-rebase re-verifies)
- [x] `GUA-029` **VERIFIED** — Implement SHA-256 hash-bound approval, byte-for-byte pre-apply recovery snapshots, selectable local Git versioning modes (`Surgical Commit + Tag`, `Repair Branch`, `Snapshot Only`), and 1-click Rollback/Undo.
  - *Modules / Paths:* `apps/backend/guardian/modules/{approvals,recovery}/`, `apps/backend/guardian/api/v1/{approvals,recovery}.py`, `apps/desktop/src/features/patch-review/RepairApprovalPanel.tsx`
  - *Acceptance:* `tests/end-to-end/test_approval_versioning_rollback.py`, `apps/backend/tests/security/test_hash_binding_and_no_push.py`, `apps/backend/tests/integration/test_migrations.py`, `apps/desktop/src/app/App.test.tsx`

---

## Phase 9 — Opt-In Local MCP & IDE Integration (`VAL-006`)

- [x] `GUA-016` **VERIFIED** — Build opt-in per-project `guardian-mcp` server (`stdio`), granular scope checkboxes, rate limits, audit logging, and 1-click IDE MCP config generator (`VAL-006`).
  - *Modules / Paths:* `apps/mcp-server/guardian_mcp/`, `apps/backend/guardian/modules/integrations/`, `integrations/ide/README.md`, `apps/desktop/src/features/integrations/IdeIntegrationsPanel.tsx`, `packages/contracts/json-schema/integrations.schema.json`
  - *Acceptance:* `apps/mcp-server/tests/test_mcp_permissions.py`, `tests/compatibility/test_mcp_clients.py`, `apps/backend/tests/unit/test_contracts.py`, `apps/desktop/src/app/App.test.tsx` (disabled projects and unauthorized tools rejected)

---

## Phase 10 — Knowledge & Operational Analytics

- [x] `GUA-030` **VERIFIED** — Build structured verified incident memory, Common/Per-Project operational metrics, retention pruning, audit activity feed, and secret-redacted diagnostic bundle export.
  - *Modules / Paths:* `apps/backend/guardian/modules/{knowledge,analytics}/`, `apps/backend/guardian/api/v1/analytics.py`, `packages/contracts/json-schema/analytics.schema.json`, `apps/desktop/src/features/{analytics,audit}/`
  - *Acceptance:* `apps/backend/tests/modules/test_knowledge_and_export.py`, `apps/backend/tests/unit/test_contracts.py`, `apps/desktop/src/app/App.test.tsx` (exported diagnostic bundles contain zero secrets; retention preserves open incidents and audit history)

---

## Phase 11 — Accessibility, Hardening & Single-Download Release

- [x] `GUA-031` **VERIFIED** — Implement `Ctrl+K` command palette, full keyboard shortcuts, high-contrast/reduced-motion themes, SQLite+artifact backup/restore, golden-corpus E2E security suite, and Windows solo-developer installer (`Setup.exe` / `.msi`).
  - *Modules / Paths:* `apps/desktop/src/components/CommandPalette.tsx`, `apps/desktop/src/styles/global.css`, `apps/guardian-cli/guardian_cli/commands/backup.py`, `scripts/database/{backup,restore}.ps1`, `scripts/packaging/build-windows.ps1`, `infrastructure/{packaging,installers/windows}/`, `.github/workflows/release.yml`, `tests/end-to-end/test_golden_corpus_suite.py`
  - *Acceptance:* `tests/end-to-end/test_golden_corpus_suite.py`, `scripts/testing/run-all-tests.ps1`, `scripts/packaging/build-windows.ps1 -CheckOnly`, `apps/guardian-cli/tests/test_cli_run_and_status.py`, `apps/desktop/src/app/App.test.tsx`, `infrastructure/installers/windows/README.md` checklist
