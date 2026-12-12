# Guardian AI — Final Codebase Structure

**Architecture:** Local-first modular monolith  
**Desktop:** Tauri 2 + React + TypeScript + Vite  
**Backend:** Python + FastAPI + Pydantic  
**Data:** SQLite + SQLAlchemy + Alembic  
**Monitoring:** psutil + watchdog; OpenTelemetry selectively  
**AI:** Custom state-machine orchestrator; verified free-only providers  
**Integrations:** MCP first; ACP/native IDE adapters when supported

This is the complete target architecture, not a mandate to create empty folders or implement everything in one phase. Create modules/files when their contracts and responsibilities are implemented.

```text
GuardianAI/
│
├── .github/
│   ├── workflows/
│   │   ├── ci.yml
│   │   ├── backend.yml
│   │   ├── frontend.yml
│   │   ├── security.yml
│   │   └── release.yml
│   ├── ISSUE_TEMPLATE/
│   ├── PULL_REQUEST_TEMPLATE.md
│   ├── CODEOWNERS
│   └── dependabot.yml
│
├── .vscode/
│   ├── extensions.json
│   ├── settings.json
│   ├── launch.json
│   └── tasks.json
│
├── apps/
│   ├── desktop/
│   │   ├── src/
│   │   │   ├── app/
│   │   │   │   ├── App.tsx
│   │   │   │   ├── main.tsx
│   │   │   │   ├── router.tsx
│   │   │   │   ├── providers/
│   │   │   │   ├── layouts/
│   │   │   │   └── error-boundaries/
│   │   │   ├── pages/
│   │   │   │   ├── dashboard/
│   │   │   │   ├── projects/
│   │   │   │   ├── workspaces/
│   │   │   │   ├── monitoring/
│   │   │   │   ├── incidents/
│   │   │   │   ├── diagnosis/
│   │   │   │   ├── repairs/
│   │   │   │   ├── verification/
│   │   │   │   ├── recovery/
│   │   │   │   ├── integrations/
│   │   │   │   ├── approvals/
│   │   │   │   ├── activity/
│   │   │   │   ├── analytics/
│   │   │   │   └── settings/
│   │   │   ├── features/
│   │   │   │   ├── project-management/
│   │   │   │   ├── workspace-management/
│   │   │   │   ├── git-intelligence/
│   │   │   │   ├── dependency-intelligence/
│   │   │   │   ├── environment-intelligence/
│   │   │   │   ├── service-mapping/
│   │   │   │   ├── monitoring/
│   │   │   │   ├── process-monitoring/
│   │   │   │   ├── log-analysis/
│   │   │   │   ├── health-monitoring/
│   │   │   │   ├── resource-monitoring/
│   │   │   │   ├── incidents/
│   │   │   │   ├── evidence-ledger/
│   │   │   │   ├── diagnosis/
│   │   │   │   ├── reproduction/
│   │   │   │   ├── repair-planning/
│   │   │   │   ├── patch-review/
│   │   │   │   ├── sandbox/
│   │   │   │   ├── test-results/
│   │   │   │   ├── approvals/
│   │   │   │   ├── recovery/
│   │   │   │   ├── knowledge/
│   │   │   │   ├── integrations/
│   │   │   │   ├── notifications/
│   │   │   │   ├── audit/
│   │   │   │   └── analytics/
│   │   │   ├── components/
│   │   │   │   ├── ui/
│   │   │   │   ├── navigation/
│   │   │   │   ├── charts/
│   │   │   │   ├── tables/
│   │   │   │   ├── forms/
│   │   │   │   ├── dialogs/
│   │   │   │   ├── status/
│   │   │   │   ├── code-viewer/
│   │   │   │   ├── diff-viewer/
│   │   │   │   ├── log-viewer/
│   │   │   │   └── error-states/
│   │   │   ├── services/
│   │   │   │   ├── api/
│   │   │   │   ├── events/
│   │   │   │   ├── desktop/
│   │   │   │   └── notifications/
│   │   │   ├── hooks/
│   │   │   ├── stores/
│   │   │   ├── context/
│   │   │   ├── types/
│   │   │   ├── utils/
│   │   │   ├── constants/
│   │   │   ├── styles/
│   │   │   ├── assets/
│   │   │   └── test/
│   │   ├── src-tauri/
│   │   │   ├── src/
│   │   │   │   ├── main.rs
│   │   │   │   ├── lib.rs
│   │   │   │   ├── commands/
│   │   │   │   ├── events/
│   │   │   │   ├── sidecar/
│   │   │   │   ├── lifecycle/
│   │   │   │   ├── permissions/
│   │   │   │   ├── security/
│   │   │   │   ├── logging/
│   │   │   │   └── platform/
│   │   │   │       ├── common/
│   │   │   │       └── windows/
│   │   │   ├── capabilities/
│   │   │   ├── icons/
│   │   │   ├── binaries/             # Generated sidecars; do not commit
│   │   │   ├── tests/
│   │   │   ├── Cargo.toml
│   │   │   ├── build.rs
│   │   │   └── tauri.conf.json
│   │   ├── public/
│   │   ├── index.html
│   │   ├── vite.config.ts
│   │   ├── tsconfig.json
│   │   ├── package.json
│   │   └── README.md
│   │
│   ├── backend/
│   │   ├── guardian/
│   │   │   ├── main.py
│   │   │   ├── application.py
│   │   │   ├── api/
│   │   │   │   ├── router.py
│   │   │   │   ├── dependencies.py
│   │   │   │   ├── middleware/
│   │   │   │   ├── exception_handlers/
│   │   │   │   └── v1/
│   │   │   │       ├── health.py
│   │   │   │       ├── projects.py
│   │   │   │       ├── workspaces.py
│   │   │   │       ├── monitoring.py
│   │   │   │       ├── incidents.py
│   │   │   │       ├── evidence.py
│   │   │   │       ├── diagnosis.py
│   │   │   │       ├── reproduction.py
│   │   │   │       ├── repairs.py
│   │   │   │       ├── verification.py
│   │   │   │       ├── approvals.py
│   │   │   │       ├── recovery.py
│   │   │   │       ├── integrations.py
│   │   │   │       ├── providers.py
│   │   │   │       ├── notifications.py
│   │   │   │       ├── audit.py
│   │   │   │       ├── analytics.py
│   │   │   │       └── settings.py
│   │   │   ├── core/
│   │   │   │   ├── config.py
│   │   │   │   ├── lifecycle.py
│   │   │   │   ├── logging.py
│   │   │   │   ├── exceptions.py
│   │   │   │   ├── security.py
│   │   │   │   ├── permissions.py
│   │   │   │   ├── event_bus.py
│   │   │   │   ├── scheduler.py
│   │   │   │   ├── resource_limits.py
│   │   │   │   └── constants.py
│   │   │   ├── modules/
│   │   │   │   ├── projects/
│   │   │   │   ├── workspaces/
│   │   │   │   ├── git_intelligence/
│   │   │   │   ├── dependency_intelligence/
│   │   │   │   ├── environment_intelligence/
│   │   │   │   ├── service_mapping/
│   │   │   │   ├── monitoring/
│   │   │   │   ├── process_monitoring/
│   │   │   │   ├── log_analysis/
│   │   │   │   ├── health_monitoring/
│   │   │   │   ├── resource_monitoring/
│   │   │   │   ├── telemetry/
│   │   │   │   ├── incidents/
│   │   │   │   ├── correlation/
│   │   │   │   ├── alerting/
│   │   │   │   ├── evidence/
│   │   │   │   ├── diagnosis/
│   │   │   │   ├── reproduction/
│   │   │   │   ├── repair_planning/
│   │   │   │   ├── patch_management/
│   │   │   │   ├── sandbox/
│   │   │   │   ├── test_execution/
│   │   │   │   ├── verification/
│   │   │   │   ├── approvals/
│   │   │   │   ├── recovery/
│   │   │   │   ├── knowledge/
│   │   │   │   ├── ai_orchestration/
│   │   │   │   ├── integrations/
│   │   │   │   ├── notifications/
│   │   │   │   ├── audit/
│   │   │   │   ├── analytics/
│   │   │   │   └── guardian_health/
│   │   │   ├── agents/
│   │   │   │   ├── base/
│   │   │   │   ├── triage/
│   │   │   │   ├── diagnosis/
│   │   │   │   ├── repair/
│   │   │   │   ├── verification/
│   │   │   │   ├── prompts/
│   │   │   │   ├── schemas/
│   │   │   │   └── policies/
│   │   │   ├── ai/
│   │   │   │   ├── providers/
│   │   │   │   ├── provider_registry/
│   │   │   │   ├── routing/
│   │   │   │   ├── quotas/
│   │   │   │   ├── zero_cost_guard/
│   │   │   │   ├── privacy/
│   │   │   │   ├── redaction/
│   │   │   │   ├── context_builder/
│   │   │   │   ├── structured_output/
│   │   │   │   ├── model_capabilities/
│   │   │   │   └── evaluation/
│   │   │   ├── integrations/
│   │   │   │   ├── mcp/
│   │   │   │   ├── acp/
│   │   │   │   ├── ide/
│   │   │   │   ├── coding_agents/
│   │   │   │   ├── git/
│   │   │   │   └── webhooks/
│   │   │   ├── infrastructure/
│   │   │   │   ├── database/
│   │   │   │   │   ├── base.py
│   │   │   │   │   ├── engine.py
│   │   │   │   │   ├── session.py
│   │   │   │   │   └── repositories/
│   │   │   │   ├── filesystem/
│   │   │   │   ├── process/
│   │   │   │   ├── subprocess/
│   │   │   │   ├── operating_system/
│   │   │   │   ├── telemetry/
│   │   │   │   ├── encryption/
│   │   │   │   └── platform/
│   │   │   │       ├── common/
│   │   │   │       └── windows/
│   │   │   ├── workers/
│   │   │   └── utils/
│   │   ├── migrations/
│   │   │   ├── versions/
│   │   │   ├── env.py
│   │   │   └── script.py.mako
│   │   ├── tests/
│   │   │   ├── unit/
│   │   │   ├── api/
│   │   │   ├── integration/
│   │   │   ├── modules/
│   │   │   ├── agents/
│   │   │   ├── security/
│   │   │   ├── performance/
│   │   │   └── fixtures/
│   │   ├── pyproject.toml
│   │   ├── alembic.ini
│   │   └── README.md
│   │
│   ├── guardian-cli/
│   │   ├── guardian_cli/
│   │   │   ├── main.py
│   │   │   ├── commands/
│   │   │   ├── output/
│   │   │   ├── config/
│   │   │   └── errors.py
│   │   ├── tests/
│   │   ├── pyproject.toml
│   │   └── README.md
│   │
│   └── mcp-server/
│       ├── guardian_mcp/
│       │   ├── server.py
│       │   ├── tools/
│       │   ├── resources/
│       │   ├── prompts/
│       │   ├── permissions/
│       │   ├── authentication/
│       │   └── schemas/
│       ├── tests/
│       ├── pyproject.toml
│       └── README.md
│
├── packages/
│   ├── contracts/
│   │   ├── openapi/
│   │   ├── json-schema/
│   │   ├── events/
│   │   ├── project/
│   │   ├── incident/
│   │   ├── evidence/
│   │   ├── diagnosis/
│   │   ├── repair/
│   │   ├── approval/
│   │   ├── verification/
│   │   └── README.md
│   ├── shared-types/
│   │   ├── src/
│   │   ├── package.json
│   │   └── tsconfig.json
│   ├── frontend-ui/
│   │   ├── src/
│   │   ├── package.json
│   │   └── README.md
│   ├── config/
│   │   ├── schemas/
│   │   ├── defaults/
│   │   └── README.md
│   └── test-utilities/
│       ├── frontend/
│       ├── backend/
│       └── fixtures/
│
├── integrations/
│   ├── ide/
│   │   ├── vscode/
│   │   │   ├── extension/
│   │   │   ├── package.json
│   │   │   └── README.md
│   │   ├── cursor/
│   │   └── compatible-clients/
│   ├── coding-agents/
│   │   ├── antigravity/
│   │   ├── opencode/
│   │   ├── agent-capabilities/
│   │   └── compatibility/
│   ├── ai-providers/
│   │   ├── gemini/
│   │   ├── groq/
│   │   ├── openrouter/
│   │   ├── cloudflare/
│   │   └── provider-template/
│   ├── version-control/
│   │   └── git/
│   └── external-services/
│       ├── notifications/
│       └── telemetry/
│
├── infrastructure/
│   ├── sandbox/
│   │   ├── policies/
│   │   ├── profiles/
│   │   ├── windows/
│   │   ├── wsl/
│   │   ├── docker/
│   │   ├── filesystem/
│   │   ├── network/
│   │   ├── credentials/
│   │   ├── resource-limits/
│   │   ├── lifecycle/
│   │   ├── cleanup/
│   │   └── security-tests/
│   ├── packaging/
│   │   ├── desktop/
│   │   ├── backend-sidecar/
│   │   └── resources/
│   ├── installers/
│   │   └── windows/
│   ├── development/
│   │   ├── dev-config/
│   │   └── local-services/
│   └── scripts/
│       ├── build/
│       ├── bundle/
│       └── verify/
│
├── tests/
│   ├── contract/
│   ├── integration/
│   ├── end-to-end/
│   ├── performance/
│   ├── security/
│   ├── compatibility/
│   └── fixtures/
│       ├── sample-projects/
│       ├── sample-logs/
│       ├── incident-scenarios/
│       ├── mock-providers/
│       └── test-workspaces/
│
├── docs/
│   ├── product/
│   │   ├── PRODUCT_BASELINE.md
│   │   ├── PRD.md
│   │   ├── REQUIREMENTS.md
│   │   ├── SRS.md
│   │   ├── USER_FLOWS.md
│   │   └── FEATURE_SPECIFICATIONS.md
│   ├── architecture/
│   │   ├── ARCHITECTURE.md
│   │   ├── FRONTEND_ARCHITECTURE.md
│   │   ├── BACKEND_ARCHITECTURE.md
│   │   ├── DATABASE_DESIGN.md
│   │   ├── API.md
│   │   ├── DATA_FLOW.md
│   │   ├── EVENT_ARCHITECTURE.md
│   │   ├── NETWORKING.md
│   │   └── CODEBASE_STRUCTURE.md
│   ├── engineering/
│   │   ├── TECH_STACK.md
│   │   ├── CODING_STANDARDS.md
│   │   ├── IMPLEMENTATION_PLAN.md
│   │   ├── TASKS.md
│   │   ├── TESTING.md
│   │   └── CONTRIBUTING.md
│   ├── security/
│   │   ├── SECURITY.md
│   │   ├── THREAT_MODEL.md
│   │   ├── SANDBOX_DESIGN.md
│   │   ├── REPAIR_POLICY.md
│   │   ├── PRIVACY.md
│   │   └── DATA_RETENTION.md
│   ├── ai/
│   │   ├── AI_ARCHITECTURE.md
│   │   ├── AGENT_DESIGN.md
│   │   ├── PROVIDER_POLICY.md
│   │   ├── PROMPT_DESIGN.md
│   │   └── AI_EVALUATION.md
│   ├── integrations/
│   │   ├── INTEGRATION_ARCHITECTURE.md
│   │   ├── MCP.md
│   │   ├── ACP.md
│   │   └── IDE_COMPATIBILITY.md
│   ├── operations/
│   │   ├── DEPLOYMENT.md
│   │   ├── MONITORING.md
│   │   ├── LOGGING.md
│   │   ├── BACKUP_AND_RESTORE.md
│   │   └── TROUBLESHOOTING.md
│   ├── research/
│   │   ├── COMPETITIVE_ANALYSIS.md
│   │   ├── TECHNICAL_FEASIBILITY.md
│   │   └── VALIDATION_RESULTS.md
│   ├── decisions/
│   │   └── ADR/
│   └── diagrams/
│       ├── system/
│       ├── workflows/
│       ├── database/
│       └── security/
│
├── scripts/
│   ├── setup/
│   │   ├── check-prerequisites.ps1
│   │   ├── setup-windows.ps1
│   │   └── setup-dev.ps1
│   ├── development/
│   │   ├── start-desktop.ps1
│   │   ├── start-backend.ps1
│   │   └── stop-dev.ps1
│   ├── testing/
│   │   ├── run-backend-tests.ps1
│   │   ├── run-frontend-tests.ps1
│   │   └── run-all-tests.ps1
│   ├── database/
│   │   ├── migrate.ps1
│   │   └── backup.ps1
│   ├── packaging/
│   │   └── build-windows.ps1
│   └── maintenance/
│       ├── clean-artifacts.ps1
│       └── verify-repository.ps1
│
├── artifacts/                    # Generated; normally git-ignored
│   ├── test-reports/
│   ├── benchmarks/
│   └── diagnostics/
│
├── .editorconfig
├── .gitattributes
├── .gitignore
├── .pre-commit-config.yaml
├── .python-version
├── .npmrc
├── package.json
├── pnpm-workspace.yaml
├── pyproject.toml
├── Makefile
├── .env.example
├── LICENSE
├── README.md
├── AGENTS.md
├── PROJECT_CONTEXT.md
├── CONTRIBUTING.md
├── SECURITY.md
└── CHANGELOG.md
```

---

## Backend module internal convention

For substantial modules, use a consistent vertical-slice layout. Do not create every file when unnecessary.

```text
module_name/
├── __init__.py
├── domain/
│   ├── entities.py
│   ├── value_objects.py
│   ├── events.py
│   └── exceptions.py
├── application/
│   ├── interfaces.py
│   ├── schemas.py
│   ├── service.py
│   └── use_cases/
├── infrastructure/
│   ├── repository.py
│   └── adapters/
└── tests/
```

Frontend feature convention:

```text
feature-name/
├── components/
├── hooks/
├── services/
├── types/
├── utils/
├── tests/
└── index.ts
```

## Module responsibilities

| Module | Responsibility |
|---|---|
| projects | Project registration, metadata and lifecycle |
| workspaces | Workspace discovery, paths and safe state |
| git_intelligence | Git status, refs, diffs, worktrees and change detection |
| dependency_intelligence | Manifests, lockfiles and dependency changes |
| environment_intelligence | Runtime, interpreter and environment discovery |
| service_mapping | Project process/service relationships |
| monitoring | Monitoring orchestration and schedules |
| process_monitoring | Process lifecycle and resource observations |
| log_analysis | Log ingestion, parsing and known signatures |
| health_monitoring | Application, API, database and service probes |
| resource_monitoring | CPU, memory, disk and process metrics |
| telemetry | Optional OpenTelemetry collection/export |
| incidents | Incident lifecycle and state transitions |
| correlation | Related-event grouping and deduplication |
| alerting | Severity, alert rules and notification triggers |
| evidence | Append-only incident evidence |
| diagnosis | Evidence-grounded root-cause investigation |
| reproduction | Controlled reproduction plans/execution |
| repair_planning | Remediation options, scope and impact |
| patch_management | Candidate patch artifacts, diffs and hashes |
| sandbox | Isolated execution and enforcement |
| test_execution | Existing and targeted tests/build commands |
| verification | Independent patch and post-repair verification |
| approvals | Human approval, expiry and patch-hash binding |
| recovery | Recovery points, rollback and escalation |
| knowledge | Verified incident patterns and outcomes |
| ai_orchestration | State machine, budgets, timeouts and agent coordination |
| integrations | Integration registry and capability negotiation |
| notifications | Desktop and configured notifications |
| audit | Security-sensitive action and decision history |
| analytics | Operational reports and trends |
| guardian_health | Guardian's own process, storage and service health |

## Security and architecture invariants

1. Never overwrite uncommitted developer changes.
2. Never experiment directly in the original source workspace.
3. A Git worktree is source separation, not a security sandbox.
4. Enforce filesystem, network, credentials, process and resource limits independently.
5. Treat unknown-risk repairs as high risk.
6. Separate patch generation, validation, approval and application.
7. Bind approval to the exact patch hash and reviewed workspace state.
8. Recheck workspace conflicts immediately before applying.
9. Create a recovery point before applying an approved patch.
10. Run existing project tests as well as targeted tests.
11. If verification cannot run, report the change as unverified.
12. Roll back only when safe; otherwise stop and escalate.
13. Keep an audit trail for security-sensitive actions.
14. Monitoring and incident persistence must work without AI.
15. AI agents cannot bypass orchestrator permissions and policies.
16. Local storage is default; cloud transfer is explicit, minimized and redacted.
17. Free-only provider enforcement fails closed if eligibility, quota or billing state is uncertain.
18. External coding-agent permissions start read-only.

## Data directory (outside the repository)

The actual location must use the operating system's supported application-data directory; never hard-code a developer-specific path.

```text
Guardian user data/
├── config/
├── database/
│   └── guardian.sqlite3
├── logs/
├── evidence/
├── patches/
├── sandboxes/
├── backups/
├── cache/
└── exports/
```

No API keys, tokens, credentials, user project data, runtime database or generated sandbox content should be committed to Git.

## Root file responsibilities

| File | Purpose |
|---|---|
| README.md | Overview, prerequisites and quick start |
| AGENTS.md | Coding-agent rules and repository workflow |
| PROJECT_CONTEXT.md | Durable context and reading order |
| package.json | Root JavaScript workspace scripts |
| pnpm-workspace.yaml | JavaScript workspace membership |
| pyproject.toml | Root Python tooling configuration |
| .python-version | Supported Python version |
| .env.example | Safe configuration examples only |
| .gitignore | Generated files, secrets and local state |
| .editorconfig | Consistent formatting |
| .pre-commit-config.yaml | Pre-commit quality checks |
| Makefile | Common development commands where supported |
| CONTRIBUTING.md | Contribution workflow |
| SECURITY.md | Vulnerability reporting policy |
| CHANGELOG.md | Version history |
| LICENSE | Project licence |

Keep one canonical product baseline. If it lives at `docs/product/PRODUCT_BASELINE.md`, link to it from the root README and PROJECT_CONTEXT rather than keeping duplicate copies.

## Implementation phases

| Phase | Scope |
|---|---|
| 0 — Foundation | Repository, tooling, Tauri shell, FastAPI skeleton, config, logging, errors, tests and CI |
| 1 — Desktop/backend foundation | Sidecar lifecycle, authenticated local communication, settings, SQLite and migrations |
| 2 — Project intelligence | Project/workspace onboarding, Git, dependency and environment discovery |
| 3 — Monitoring | Process, log, health and resource collectors; deterministic rules |
| 4 — Incident lifecycle | Detection, correlation, severity, evidence, notifications and audit |
| 5 — Diagnosis | Evidence-grounded diagnosis and controlled reproduction |
| 6 — AI orchestration | Provider registry, zero-cost guard, redaction, triage and bounded agent workflow |
| 7 — Sandbox and verification | Isolation, test runner, patch validation and regression verification |
| 8 — Controlled repair | Risk classification, approval binding, recovery point, patch application and rollback/escalation |
| 9 — Integrations | MCP read-only tools, then validated IDE/agent adapters and ACP where supported |
| 10 — Knowledge and analytics | Verified incident memory, reports and operational insights |
| 11 — Hardening and release | Security, compatibility, performance, packaging, backup/restore and release validation |

## Repository adoption criteria

- Every directory has a documented purpose and clear owner.
- No duplicate architecture layers or competing sources of truth.
- API/event contracts are canonical and validated across applications.
- Dependency direction and module ownership are documented.
- Local data paths and secret handling are specified.
- Test commands work from a clean checkout.
- CI checks supported code paths.
- AGENTS.md gives coding agents a reliable reading order and forbids unauthorized scope changes.
- Implementation tasks map modules to acceptance tests.

**Status:** Final proposed codebase architecture for adoption review. The approved product and technology baseline remains authoritative. This structure does not authorize unapproved product or stack changes.
