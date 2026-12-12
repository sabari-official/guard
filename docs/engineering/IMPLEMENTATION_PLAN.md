# Implementation Plan

**Status:** Phase 0 Foundation complete & verified; Phases 1–11 aligned with [CODEBASE_STRUCTURE.md](../architecture/CODEBASE_STRUCTURE.md) and finalized solo-local decisions (`ADR-010`, `ADR-011`).

The sequence is dependency-aware across **12 phases (Phases 0–11)**. Each phase has an explicit exit gate. Never enable autonomous or sandbox repair before the preceding safety, containment, and verification gates pass.

---

## Phase 0 — Foundation *(COMPLETE & VERIFIED)*

- **Scope:** Repository hygiene (`.gitignore`, `.editorconfig`, `.env.example`, `.vscode/`), `npm` workspaces, `packages/contracts` + `packages/shared-types` + `packages/config`, `apps/backend` FastAPI skeleton (`config`, `redaction`, `logging`, `exceptions`, `/api/v1/health`), `apps/desktop` React+TypeScript+Vite shell (`DashboardPage`, `ErrorBoundary`, loopback API client), PowerShell scripts (`scripts/setup`, `scripts/development`, `scripts/testing`), and GitHub Actions CI.
- **Exit Gate (Passed):** `ruff`, `mypy --strict`, `25` `pytest` tests, `tsc`, `eslint`, `prettier`, `vite build`, `5` `vitest` tests, and `npm audit` (`0` vulnerabilities) pass cleanly.

---

## Phase 1 — Desktop / Backend Foundation (`VAL-001`)

- **Scope:**
  - Initialize `apps/desktop/src-tauri/` (`Tauri 2`, `CARGO_TARGET_DIR` kept on `D:` off `C:`), Windows System Tray icon & menu, configurable Start-with-Windows toggle, and minimize-to-tray background behavior.
  - Implement sidecar lifecycle manager (`guardian/core/lifecycle.py` + `src-tauri/src/sidecar/`): ephemeral `127.0.0.1:0` port, readiness probe, clean shutdown, crash-restart backoff.
  - Implement per-launch cryptographically random bearer token authentication (`guardian/core/security.py` + `api/dependencies.py`) and strict `Host`/origin checks.
  - Set up SQLite + SQLAlchemy + Alembic (`guardian/infrastructure/database/` + `apps/backend/migrations/`) and persistent application settings (`guardian/api/v1/settings.py`) using OS-standard data paths (`platformdirs`).
- **Exit Gate:** Repeatable desktop/tray launch & clean shutdown; unauthenticated loopback HTTP calls fail closed (`401`/`403`); initial Alembic migration applies and rolls back cleanly (`VAL-001`).

---

## Phase 2 — Project Intelligence & Per-Project Controls

- **Scope:**
  - Implement `modules/projects/`, `modules/workspaces/`, `modules/git_intelligence/`, `modules/dependency_intelligence/`, `modules/environment_intelligence/`, and `modules/service_mapping/`.
  - Implement canonical path confinement & symlink-escape rejection (`guardian/core/permissions.py`) and argument-array Git CLI adapter (`shell=False`).
  - Persist **Per-Project Controls** (`project_controls`): mode checkboxes (`Monitoring Only`, `AI Diagnosis`, `Fix in Sandbox`, `Allow Safe Process Restart`), selectable watchers, schedule/battery/RAM guards, Protected Core Files, blast-radius limits, AI quota caps, versioning mode, and opt-in MCP toggle.
  - Add initial **Common Dashboard** + **Per-Project Dashboard** navigation (`apps/desktop/src/app/router.tsx`, `pages/projects/`, `pages/settings/`).
- **Exit Gate:** Project onboarding is read-only, reversible, confines all filesystem reads, and strictly persists/validates user-selected checkboxes.

---

## Phase 3 — Monitoring, CLI & Loopback OTLP (`VAL-002`)

- **Scope:**
  - Implement `modules/monitoring/`, `modules/process_monitoring/`, `modules/log_analysis/`, `modules/health_monitoring/`, `modules/resource_monitoring/`, and `modules/telemetry/`.
  - Support all selectable watchers: process/PID + rate-capped safe restart, port conflicts (`EADDRINUSE`), log tail + regex/ignore filters, HTTP health endpoints, local DB/container readiness probes, config/lockfile/Git drift, and optional loopback `OTLP` ingestion.
  - Implement **Process-Aware Sleep Mode**, adaptive sampling intervals, and laptop battery (`<25%`) / RAM (`>80%`) pause guards (`guardian/core/scheduler.py`, `resource_limits.py`).
  - Implement `apps/guardian-cli/` (`status`, `incidents`, `run -- <cmd>`, `doctor`, `backup`).
- **Exit Gate:** Only enabled watchers execute; idle projects sleep near `0%` CPU; `VAL-002` CPU/RAM benchmark recorded on target laptop.

---

## Phase 4 — Incident Lifecycle, Evidence Ledger & Self-Monitoring

- **Scope:**
  - Implement `modules/incidents/`, `modules/correlation/`, `modules/alerting/`, `modules/evidence/`, `modules/notifications/`, `modules/audit/`, and `modules/guardian_health/`.
  - Build deterministic rule engine, anti-flap failure thresholds, fingerprint deduplication/cooldown, immutable redacted evidence ledger (artifact storage + SQLite metadata), quiet native Windows notifications deep-linking to the exact project/incident, and Guardian self-monitoring.
- **Exit Gate:** Labelled golden-corpus incidents detected, correlated, persisted, and surfaced in UI/notifications **with AI completely disabled**.

---

## Phase 5 — Evidence-Grounded Diagnosis & Reproduction

- **Scope:**
  - Implement `modules/diagnosis/` and `modules/reproduction/` plus frontend incident/evidence/diagnosis pages (`pages/incidents/`, `pages/diagnosis/`).
  - Build fast local deterministic signature library (`0` AI tokens) matching common errors before any AI invocation.
  - Build the **Two-Layer Clarity UI**: plain-language *"What broke → Why → Next step"* above raw timestamped observations, Git diffs, and redacted logs, visually separating **Observed Facts** from **Hypotheses**.
- **Exit Gate:** Deterministic diagnoses cite exact `evidence_refs` and express uncertainty when evidence is incomplete.

---

## Phase 6 — AI Orchestration & Free-Only Provider Router (`VAL-004`, `VAL-005`)

- **Scope:**
  - Implement `guardian/ai/` (`providers/`, `provider_registry/`, `routing/`, `quotas/`, `zero_cost_guard/`, `privacy/`, `redaction/`, `context_builder/`, `structured_output/`, `evaluation/`), `guardian/agents/` (`triage/`, `diagnosis/`, `repair/`, `verification/`), `modules/ai_orchestration/`, and `integrations/ai-providers/` (`gemini/`, `groq/`, `openrouter/`, `cloudflare/`).
  - Integrate Windows Credential Manager storage for free-tier API keys (`GUA-004` completion).
  - Enforce fail-closed `₹0` billing guard, per-project hourly/daily quota caps, deduplication cooldown, one-time project consent, outbound context minimization (`50–150` lines), and schema/evidence-ref grounding validation.
- **Exit Gate:** Paid routes impossible (`VAL-004`); provider outage queues AI tasks without breaking monitoring; single-agent vs 4-role benchmark (`VAL-005`) recorded.

---

## Phase 7 — Cached Sandbox & Verification (`VAL-003`)

- **Scope:**
  - Implement `modules/sandbox/`, `modules/test_execution/`, `modules/verification/`, and `infrastructure/sandbox/` (`policies/`, `profiles/`, `docker/`, `wsl/`, `windows/`, `network/`, `credentials/`, `resource-limits/`, `cleanup/`, `security-tests/`).
  - Build isolated Git worktree manager + **cached per-project container images** (updated on lockfile changes), `--network=none` default and `--internal` test DB/Redis sidecars, non-root + `--cap-drop=ALL`, single low-priority sandbox queue (`max 1`), and strict build+lint+test+optional headless E2E verification.
- **Exit Gate (`VAL-003` Hard Gate):** Automated path-traversal, symlink-escape, internet-block, credential-absence, crash-cleanup, and CPU/RAM/timeout tests pass before enabling untrusted project execution.

---

## Phase 8 — Controlled Repair, Auto-Rebase & Local Git Versioning

- **Scope:**
  - Implement `modules/repair_planning/`, `modules/patch_management/`, `modules/approvals/`, and `modules/recovery/`, plus frontend review/approval/recovery UI (`pages/repairs/`, `pages/verification/`, `pages/recovery/`, `pages/approvals/`).
  - Enforce risk classification (`unknown` → `high` recommend-only), Protected Core Files rejections, and blast-radius limits (max files/lines).
  - Implement **silent background 3-way sandbox auto-rebase** + re-verification when the main project changes while a candidate fix awaits review.
  - Implement SHA-256 patch-hash + workspace-conflict recheck, byte-for-byte pre-apply recovery snapshot (including uncommitted WIP), post-repair stabilization watch, **selectable local Git versioning modes** (`Surgical Commit + Recovery Tag`, `Dedicated Repair Branch`, `Apply + Snapshot Only`), and **1-click Rollback/Undo** (no autonomous `git push`).
- **Exit Gate:** End-to-end golden recovery suite passes, including workspace-edit auto-rebase, hash-substitution rejection, and unsafe-rollback escalation.

---

## Phase 9 — Opt-In Local MCP & IDE Integration (`VAL-006`)

- **Scope:**
  - Implement `apps/mcp-server/` (`guardian_mcp/`), `guardian/integrations/mcp/`, `integrations/ide/`, and `integrations/coding-agents/` plus `pages/integrations/`.
  - Keep MCP **disabled by default** per project; enforce per-project opt-in, granular scope checkboxes (`Health`, `Incidents`, `Evidence`, `Diagnosis`, `Pending Diffs`), typed argument validation, rate limits, and audit logging.
  - Add **1-click "Generate/Copy IDE MCP Config"** helper inside Guardian Desktop for VS Code, Cursor, Antigravity, Claude Code, and OpenCode.
- **Exit Gate (`VAL-006`):** Verified client compatibility matrix; ungranted projects and non-read-only operations are denied and audited.

---

## Phase 10 — Knowledge & Operational Analytics

- **Scope:**
  - Implement `modules/knowledge/` and `modules/analytics/` plus `pages/activity/` and `pages/analytics/`.
  - Provide structured searchable history of verified incidents, recurring root causes, patch acceptance/success rates, free-AI quota usage, and one-click redacted diagnostic bundle export (`artifacts/diagnostics/`).
- **Exit Gate:** Incident history search, retention pruning, and secret-free diagnostic export pass tests.

---

## Phase 11 — Accessibility, Hardening & Single-Download Release

- **Scope:**
  - Complete `Ctrl+K` global project/incident/command palette, full keyboard navigation & shortcuts, high-contrast and reduced-motion themes (`NFR-011`).
  - Complete SQLite + artifact backup/restore verification (`scripts/database/backup.ps1`, `guardian backup`).
  - Run full cross-app golden-corpus E2E, security, performance, and resilience suites (`tests/`).
  - Package single local Windows installer (`infrastructure/packaging/`, `infrastructure/installers/windows/`, `scripts/packaging/build-windows.ps1`, `.github/workflows/release.yml`) bundling Desktop + Tray + Sidecar + CLI + MCP.
- **Exit Gate:** Clean install/upgrade/uninstall/backup/restore verified on Windows; all release checklist gates signed off.
