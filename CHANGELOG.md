# Changelog

## 0.2.0 — Phase 0 & Phase 1 Foundation + Finalized Solo-Local Specification

### Phase 11 — Accessibility, Hardening & Single-Download Release (Implemented & Verified)
- Implemented Desktop Command Palette (`Ctrl+K` / `Cmd+K` via `CommandPalette.tsx`), global & per-project keyboard shortcuts (`Alt+0`/`H`, `Alt+R`, `Alt+T`, `Alt+M`, `Alt+1..7`, `ArrowLeft`/`ArrowRight`, `Escape`), skip-to-content link, WCAG AAA High-Contrast theme tokens (`[data-theme="high-contrast"]`), and Reduced Motion overrides persisted via `PATCH /api/v1/settings`.
- Upgraded `guardian backup` and added `guardian restore` (`guardian_cli/commands/backup.py`) with SQLite `Connection.backup()`, safe artifact inclusion (`logs/`, `diagnostics/`, `artifacts/`), SHA-256 `manifest.json` integrity verification, Zip Slip / symlink rejection, `.pre-restore.bak` overwrite safety guard, plus PowerShell wrappers `scripts/database/backup.ps1` and `scripts/database/restore.ps1`.
- Added single-download Windows packaging specification (`infrastructure/packaging/backend-sidecar/build-sidecar.py`, `infrastructure/packaging/desktop/tauri.bundle.windows.json`, `infrastructure/installers/windows/`), `scripts/packaging/build-windows.ps1` (supporting `-CheckOnly` dry-run and full PyInstaller + Tauri NSIS/MSI bundling with SHA-256 `checksums.txt`), and `.github/workflows/release.yml`.
- Added comprehensive golden-corpus E2E security suite (`tests/end-to-end/test_golden_corpus_suite.py`) verifying untrusted prompt-injection log redaction, fail-closed `₹0` / outbound consent blocking, protected `.env*` rejection, sandbox test gating, SHA-256 hash-bound approval, WIP preservation, opt-in MCP scope filtering, sanitized ZIP bundle export, and byte-for-byte rollback.

### Phase 10 — Knowledge & Operational Analytics (Implemented & Verified)
- Synchronized `packages/contracts/json-schema/analytics.schema.json` with `packages/shared-types`.
- Implemented structured SQLite-backed `KnowledgeService` (zero vector DB per `ADR-007`) and `RetentionService` (`prune_project_history` pruning stale observations and closed incidents while preserving active incidents, `audit_events`, and `version_records`).
- Implemented `AnalyticsService` computing global/per-project operational reliability & free-AI quota metrics and generating ZIP diagnostic bundles sanitized via `redact_value` + `redact_text`.
- Mounted `/api/v1/analytics/{metrics,diagnostics/export}`, `/api/v1/knowledge/search`, and `/api/v1/projects/{id}/retention/prune` in `api/v1/analytics.py`.
- Added Desktop UI panels (`AnalyticsAndKnowledgePanel.tsx`, `AuditActivityPanel.tsx`) in Common Dashboard and Per-Project **Knowledge & Analytics** tab.

### Phase 9 — Opt-In Local MCP & IDE Integration (Implemented & Verified)
- Synchronized `packages/contracts/json-schema/integrations.schema.json` with `packages/shared-types`.
- Built backend `McpGatewayService` (`guardian.modules.integrations`) enforcing opt-in `mcp_enabled`, 9 strictly enumerated read-only tools, granular scope checkboxes (`health`, `incidents`, `evidence`, `diagnosis`, `pending_diffs`), typed Pydantic argument validation, `SlidingWindowRateLimiter`, and full `audit_events` logging, plus `/api/v1/integrations/ide-clients`, `/api/v1/projects/{id}/integrations/ide-config`, and `/api/v1/integrations/mcp/invoke`.
- Built standalone `guardian-mcp` stdio JSON-RPC 2.0 server (`apps/mcp-server`) exposing `initialize`, `ping`, `tools/list`, `tools/call`, `resources/list`, and `resources/read` over loopback IPC only.
- Wired **IDE & MCP** tab (`IdeIntegrationsPanel.tsx`) with 1-click secret-free config snippet generation across VS Code, Cursor, Antigravity IDE, Claude Code, and OpenCode, plus `VAL-006` permission & client compatibility test suites.

### Phase 8 — Controlled Repair, Auto-Rebase & Local Git Versioning (Implemented & Verified)
- Added Alembic migration `20261212_0008` (`repair_plans`, `patch_artifacts`, `approvals`, `recovery_points`, `version_records`) and synchronized `packages/contracts/json-schema/repairs.schema.json` with `packages/shared-types`.
- Implemented `classify_repair_risk` (`unknown` -> `high` -> `recommend_only`) and `RepairPlanningService` enforcing Protected Core Files, blast-radius caps, baseline workspace fingerprints, and strict sandbox verification gates before entering `awaiting_approval`.
- Implemented silent isolated 3-way auto-rebase (`PatchRebaseService` using `git merge-file` + re-verification) detecting clean merges vs `rebase_conflict` without altering host files.
- Implemented `ApprovalService` (exact SHA-256 `patch_sha256` binding, pre-apply staleness recheck, byte-for-byte `RecoveryPointRecord` backup before editing workspace) and `RecoveryService` supporting local-only Git versioning (`surgical-commit`, `repair-branch`, `snapshot-only` — never runs `git push`) and 1-click byte-for-byte Rollback preserving unrelated developer WIP.
- Mounted `/api/v1/projects/{id}/{repairs,versions}` and `/api/v1/repairs/{id}/{,rebase,approve,reject,rollback,recovery-points}` plus Desktop **Repairs & Recovery** tab (`RepairApprovalPanel.tsx`).

### Phase 7 — Cached Sandbox & Verification (Implemented & Verified)
- Added Alembic migration `20261212_0007` (`verification_runs`) and synchronized `packages/contracts/json-schema/verification.schema.json` with `packages/shared-types`.
- Implemented `SandboxPolicyEngine` (`guardian.modules.sandbox.domain.policy`) enforcing `Monitoring Only` vs `Fix in Sandbox`, strict command allowlists (no shell injection), blast-radius & protected-file diff validation, path/symlink confinement, `.ssh`/`.env`/`docker.sock` mount bans, and secret env scrubbing.
- Implemented `IsolatedWorktreeManager` (`SEC-001` original workspace never modified, `.env*` omitted, `finally` cleanup), `SandboxImageCacheManager` (lockfile SHA-256 caching), and `DockerCliSandboxBackend` / `IsolatedWorktreeSubprocessBackend` with hardened flags (`--rm`, `--network=none` / `--internal`, `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`, `--user=65534:65534`, `--read-only`) and single-slot queue (`max 1`).
- Implemented strict `VerificationService` (`evaluate_verification_outcome` never passes timed-out or incomplete runs, respects laptop battery/RAM pause budgets, redacts stdout/stderr) and mounted `/api/v1/projects/{id}/{sandbox-cache,verify,verification}` and `/api/v1/verification/{run_id}`.
- Built Desktop **Sandbox & Verification** tab (`VerificationPanel.tsx`) and `VAL-003` containment security & strict verification test suites.

### Phase 6 — AI Orchestration & Free-Only Provider Router (Implemented & Verified)
- Added Alembic migration `20261212_0006` (`provider_usage`, `agent_runs`) and synchronized `packages/contracts/json-schema/ai.schema.json` with `packages/shared-types`.
- Implemented Windows Credential Manager secret adapter (`guardian.infrastructure.encryption.credential_store` via `advapi32.dll`, plus test-isolated `InMemorySecretStore`).
- Implemented fail-closed `₹0` `ZeroCostGuard` & `FreeProviderRouter` (`Gemini`, `Groq`, `OpenRouter :free`, `Cloudflare`) with automatic free failover, per-project daily quota caps, fingerprint deduplication cooldown, protected-file filtering, custom project regex redaction, and `50–150`-line outbound minimization (`ContextBuilder`).
- Implemented central state-machine `AiOrchestrationService` and bounded `Triage`/`Diagnosis`/`Repair`/`Verification` role contracts (`guardian.agents`) with strict JSON & `evidence_refs` grounding checks (`StructuredOutputValidator`) and `VAL-005` comparative benchmark (`single_agent_baseline` vs `four_role_sequential`).
- Added authenticated `/api/v1/providers/{status,credentials,usage}` & `/api/v1/incidents/{id}/orchestrate` endpoints and Desktop UI (`FreeProvidersPanel.tsx` + `Investigate with Free AI`).

### Phase 5 — Evidence-Grounded Diagnosis & Reproduction (Implemented & Verified)
- Added Alembic migration `20261212_0005` (`diagnoses`) and synchronized `packages/contracts/json-schema/diagnosis.schema.json` with `packages/shared-types`.
- Implemented 0-AI-token deterministic local signature engine (`guardian.modules.diagnosis.domain.signatures`) covering port conflicts, missing dependencies, syntax/type errors, HTTP health failures, DB probe errors, resource saturation, config/Git drift, non-zero exit codes, contradicting recovery signals, and incomplete-evidence uncertainty handling.
- Implemented read-only `ReproductionPlanner` (`guardian.modules.reproduction`) gated by `Monitoring Only` vs `Fix in Sandbox` and `SandboxControls.allowed_commands` (never executing host commands).
- Enforced strict `evidence_refs` grounding validation in `DiagnosisService` (`POST /api/v1/incidents/{id}/analyze`, `GET /api/v1/incidents/{id}/diagnoses`, `GET /api/v1/incidents/{id}/timeline`).
- Built Two-Layer Clarity UI (`DiagnosisClarityCard.tsx` + updated `IncidentEvidencePanel.tsx`) keeping plain-language *What broke → Why → Next step* & derived hypotheses clearly separated from raw `OBSERVED FACT (AI-FREE)` evidence records.

### Phase 4 — Incident Lifecycle, Evidence Ledger & Self-Monitoring (Implemented & Verified)
- Added Alembic migration `20261212_0004` (`incidents`, `evidence_items`, `incident_evidence`) and synchronized `packages/contracts/json-schema/incidents.schema.json` with `packages/shared-types`.
- Implemented AI-free `IncidentService` (`guardian.modules.incidents`) with anti-flap failure thresholds (`ScheduleControls`), SHA-256 fingerprint correlation/deduplication, redacted immutable evidence items with integrity hashes, and finite-state transition validation (`validate_incident_transition`).
- Hooked automatic incident correlation into `MonitoringService` (`run_project_check`, `ingest_otlp`, `ingest_cli_run`).
- Added `GuardianHealthService` (`GET /api/v1/guardian/self-health`), Incident & Evidence endpoints (`GET /api/v1/incidents`, `GET /api/v1/incidents/{id}`, `GET /api/v1/incidents/{id}/evidence`, `POST /api/v1/incidents/{id}/transition`), and Audit query endpoint (`GET /api/v1/audit`).
- Wired `Guardian Self-Health`, `Active Incidents Queue`, and per-project `Incidents & Evidence` ledger + lifecycle actions into the Desktop Common and Per-Project Dashboards.

### Phase 3 — Monitoring, CLI & Loopback OTLP (Implemented & Verified)
- Added `psutil 6.1.1`, `watchdog 6.0.0`, `httpx 0.29.0`, and Alembic migration `20261212_0003` (`monitored_resources`, `observations`).
- Implemented process-aware sleep scheduler (`guardian.core.scheduler`), laptop CPU/RAM/battery pause guard (`guardian.core.resource_limits`), bounded `watchdog` observer (`fs_watcher.py`), and strictly selectable collectors (`process`, `port`, confined & redacted `log_tail`, loopback `http_health`, `db_probe`, `config_git_drift`, `resource_thresholds`).
- Implemented authenticated `/api/v1/monitoring/host-budget`, `/api/v1/projects/{id}/monitoring/{check,resources,observations,cli-run}`, and opt-in `/api/v1/telemetry/otlp` synced with `packages/contracts/json-schema/monitoring.schema.json`.
- Built `guardian` CLI (`apps/guardian-cli`: `doctor`, `status`, `incidents`, `run -- <cmd>`, `backup`), wired live Host Budget & Check Now/Observations into the Desktop Dashboards, and verified `VAL-002` overhead benchmark.

### Phase 2 — Project Intelligence & Per-Project Controls (Implemented & Verified)
- Added SQLite + Alembic migration `20261212_0002` for `projects`, `project_controls`, and `workspace_snapshots`.
- Added path/symlink confinement (`guardian.core.permissions`), read-only `shell=False` local Git CLI adapter (`guardian.integrations.git`), and read-only stack/manifest/command discovery (`guardian.modules.projects.application.discovery`).
- Implemented authenticated `/api/v1/projects`, `/api/v1/projects/{id}/controls`, `/api/v1/projects/{id}/discover`, `/api/v1/projects/{id}/dashboard`, and `/api/v1/dashboard/summary` endpoints synced with `packages/contracts/json-schema/projects.schema.json`.
- Built **Common Dashboard**, **Per-Project Dashboard**, and **Per-Project Controls** UI (`Monitoring Only`, `AI Diagnosis`, `Fix in Sandbox`, `Allow Safe Process Restart`, selectable monitors, power guards, sandbox/versioning, opt-in IDE MCP).

### Phase 1 — Desktop, Sidecar & Persistence (Implemented & Verified)
- Built Tauri 2 desktop shell (`apps/desktop/src-tauri/` with `tauri v2.13.0`), Windows System Tray (`Open`, `Restart Engine`, `Quit`), minimize-to-tray close behavior, and Windows HKCU Run autostart command.
- Built managed Python FastAPI sidecar (`guardian.sidecar`, `guardian.core.lifecycle`, `SidecarManager`) with ephemeral `127.0.0.1:0` port binding, readiness handshake, and authenticated `POST /api/v1/internal/shutdown`.
- Implemented per-launch bearer token IPC auth (`guardian.core.security`, `require_ipc_auth`) and `AllowedHostMiddleware` anti-DNS-rebinding guard (`VAL-001`).
- Added SQLite + SQLAlchemy 2 + Alembic migrations (`app_settings`, `audit_events`) and authenticated `GET`/`PATCH /api/v1/settings` connected to the desktop UI via `tauriBridge.ts`.

### Engineering Foundation (Implemented & Verified)
- Initialized Git repository, `.gitignore`, `.gitattributes`, `.editorconfig`, `.python-version`, and secret-free `.env.example`.
- Established shared JSON Schema contracts (`packages/contracts`) and TypeScript types (`packages/shared-types`).
- Built Python FastAPI backend foundation (`apps/backend`) with `GuardianSettings`, secret-redacting structured logging (`guardian.core.logging` + `guardian.core.redaction`), `API.md` error envelope (`guardian.core.errors` + `guardian.api.exception_handlers`), and `GET /api/v1/health`.
- Built React + TypeScript + Vite desktop UI foundation (`apps/desktop`) with strict TypeScript, ESLint, Prettier, Vitest, ErrorBoundary, and loopback-only API client.
- Added `scripts/setup/`, `scripts/development/`, `scripts/testing/`, `.vscode/` workspace configs, `packages/config/`, `.github/workflows/ci.yml`, `.github/PULL_REQUEST_TEMPLATE.md`, and recorded `ADR-010`.
- Organized documentation under `docs/` (`product`, `architecture`, `engineering`, `security`, `ai`, `integrations`, `operations`, `research`, `decisions`) aligned with `docs/architecture/CODEBASE_STRUCTURE.md` and a complete 12-phase `IMPLEMENTATION_PLAN.md` + `TASKS.md` (`GUA-001`–`GUA-031`).

### Documentation Baseline Upgrade (`ADR-011`)
- Locked strictly solo-developer, 100% local Windows downloadable scope (excluding cloud SaaS, team/org control planes, proprietary app SDKs, and autonomous `git push`).
- Finalized single-download deliverable bundle (`Desktop + Tray`, `Always-On Background Engine`, `guardian CLI`, opt-in `guardian-mcp`).
- Added dual dashboard architecture (**Common Dashboard** + **Per-Project Dashboards**), explicit mode checkboxes (`Monitoring Only`, `AI Diagnosis`, `Fix in Sandbox`, `Allow Safe Process Restart`), full Per-Project Controls, process-aware sleep & laptop power guards, cached per-project sandboxes, silent 3-way sandbox auto-rebase, and selectable local Git versioning modes across all specification docs.

## 0.1.0 — Initial documentation baseline

- Recorded initial Guardian AI product direction, technical stack, requirements, AI free-only constraints, repair lifecycle, and sandbox validation gates.
