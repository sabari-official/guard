# Technical Stack

**Status: Approved working baseline; Phase 0 foundation verified; Phase 1+ validation gates open.**

| Area | Baseline | Notes / Verified Phase 0 State |
|---|---|---|
| Desktop & Tray | Tauri 2 | Windows first; System Tray + Startup lifecycle (`Phase 1` / `VAL-001`) |
| Frontend | React 18 + TypeScript 5.7 + Vite 8.4 | `npm` workspaces (`ADR-010`); ESLint 10, Prettier, Vitest 5 (`0` audit vulnerabilities) |
| Backend | Python 3.11 + FastAPI 0.168 | Local sidecar under `apps/backend/guardian/`; `venv` + `pip`, Ruff, mypy strict, pytest |
| Schemas & Contracts | Pydantic 2 + JSON Schema | `packages/contracts` + `packages/shared-types` synced by contract tests |
| Database | SQLite | Single-user local-first permanent baseline |
| ORM / Migrations | SQLAlchemy + Alembic | Repository boundary & versioned migrations (`Phase 2`) |
| Monitoring | psutil + watchdog + local OTLP | Selectable per-project monitors, process-aware sleep, `guardian run` CLI (`Phase 3`) |
| Git | Local Git CLI | `shell=False` argument arrays for discovery, worktrees, 3-way rebase & versioning |
| Orchestration | Custom state machine | Explicit typed transitions; benchmarked in `VAL-005` |
| AI | Free-only provider adapters | Fail-closed `₹0` policy (`paid_providers_allowed=False` verified); OS keyring in `Phase 4` |
| Integration | Opt-in MCP (`stdio`) + CLI | `guardian-mcp` disabled by default per project; no proprietary app SDK |
| Sandbox | Cached per-project container / worktree | Docker/WSL2 candidate with `--network=none` / `--internal` test DB (`VAL-003`) |
| Tests | pytest + Vitest + security/E2E | Unit, contract, API, UI, sandbox escape, versioning & recovery tests |

## Dependency policy

- Add a dependency only when it solves a documented requirement.
- Verify maintenance, licence, security advisories (`npm audit` / Python checks), and Windows compatibility.
- Avoid LangGraph, vector databases, Redis servers, Kubernetes, multi-tenant auth, or proprietary app SDKs.
