# Guardian AI

**Solo-developer, 100% local software reliability, diagnosis, isolated sandbox repair, and versionized recovery platform.**

- Documentation version: `0.2.0`
- Baseline status: **Approved finalized solo-local baseline**
- Product stage: Phase 0 complete & verified; Phase 1+ implementation pending
- Target user: **Solo developers** downloading and running Guardian locally on Windows (no cloud service, no team/organization features)

## What Guardian does

Guardian AI is a **standalone, always-on background companion** (independent of any IDE). You add project folders inside Guardian, choose exact per-project monitoring and automation checkboxes (`Monitoring Only`, `AI Diagnosis`, `Fix in Sandbox`), and Guardian continuously maintains project reliability:

1. **Always-On Background Monitoring:** Runs from laptop startup (System Tray + local daemon) using process-aware sleep so idle projects consume near-zero CPU.
2. **Zero-AI Incident Black-Box:** Deterministically detects crashes, log errors, port conflicts, health failures, and config/Git drift, assembling timestamped evidence without requiring AI.
3. **Isolated Sandbox Repair:** Reproduces failures, generates candidate patches, and runs allowlisted tests inside an isolated Git worktree + hardened cached sandbox—never disturbing the main project core.
4. **Human Approval & Project Versioning:** Nothing touches your real project until you approve the exact patch hash. On approval, Guardian creates a byte-for-byte recovery snapshot, applies the patch, verifies post-repair health, and **versionizes the project** locally (Surgical Commit + Recovery Tag, Repair Branch, or Snapshot Only).
5. **Opt-In IDE MCP Server:** If enabled per project, *any* IDE/coding agent can query Guardian via MCP for live runtime health, incidents, evidence, and diagnoses for that project.

## Deliverables (Single Local Windows Download)

- **Guardian Desktop + Tray (`Tauri 2 + React + TypeScript + Vite`):** Common Dashboard + dedicated Per-Project Dashboards, diff review, approval, and 1-click Undo/Rollback.
- **Local Background Engine (`Python 3.11 + FastAPI + SQLite + SQLAlchemy + Alembic`):** Monitoring (`psutil` + `watchdog`), evidence ledger, free-only AI orchestrator, sandbox runner, and Git versioning.
- **`guardian` CLI:** Local commands (`status`, `incidents`, `run -- <cmd>`, `doctor`, `backup`).
- **`guardian-mcp` (`stdio`):** Opt-in, read-only local MCP server scoped per project.

*(Not included: hosted web SaaS, team/org server, proprietary app SDK, or autonomous `git push`.)*

## Approved working technical baseline

| Layer | Technology |
|---|---|
| Desktop shell & tray | Tauri 2 |
| Frontend | React + TypeScript + Vite |
| Backend | Python + FastAPI |
| Validation | Pydantic + JSON Schema (`packages/contracts`) |
| Database | SQLite (single-user local) |
| ORM / migrations | SQLAlchemy / Alembic |
| Monitoring | psutil + watchdog + local OTLP receiver (opt-in) |
| Git | Local Git CLI (`shell=False` argument arrays) |
| AI orchestration | Custom state machine initially |
| AI providers | Free-only provider adapter (`₹0` spend) |
| Integrations | Opt-in local MCP (`stdio`) + `guardian` CLI |
| Testing | pytest + Vitest + contract/security/E2E tests |
| Architecture | Local-first modular monolith |

## Development & Verification Commands (Phase 0)

```powershell
# Check local toolchain prerequisites and free disk space
powershell -ExecutionPolicy Bypass -File .\scripts\setup\check-prerequisites.ps1

# Run all backend & frontend lint, format, typecheck, build, and test gates
powershell -ExecutionPolicy Bypass -File .\scripts\testing\run-all-tests.ps1

# Run backend API server locally (127.0.0.1:8765)
powershell -ExecutionPolicy Bypass -File .\scripts\development\start-backend.ps1

# Run Guardian AI Tauri desktop app (auto-starts managed FastAPI sidecar + tray)
powershell -ExecutionPolicy Bypass -File .\scripts\development\start-desktop.ps1

# Optional: run standalone Vite frontend UI only (127.0.0.1:5173)
powershell -ExecutionPolicy Bypass -File .\scripts\development\start-desktop.ps1 -WebOnly
```

## Non-negotiable constraints

- **Free AI only (`₹0` spend):** Fail closed when free eligibility/quota is uncertain; monitoring and evidence capture work 100% without AI.
- **No cloud or organization scope:** Local solo-developer storage and execution only.
- **Main project protection:** Never experiment in the original workspace; never overwrite uncommitted developer changes.
- **Human approval & hash binding:** Every repair requires explicit user approval bound to the exact patch hash and workspace state.
- **High/Unknown risk:** Recommendations and manual execution only.
- **Commands & GitHub:** No unrestricted shell execution; no host SSH/GitHub tokens mounted in sandboxes; no autonomous `git push`.

## Documentation & repository status

- **Canonical docs:** See [docs/INDEX.md](docs/INDEX.md), [Product Baseline](docs/product/PRODUCT_BASELINE.md), [Codebase Structure](docs/architecture/CODEBASE_STRUCTURE.md), and [Architecture Decisions](docs/decisions/DECISIONS.md).
- **Phase 0 (Engineering Foundation):** Implemented and verified (`apps/backend`, `apps/desktop`, `packages/contracts`, `packages/shared-types`, `packages/config`, `scripts/`, CI). See [CHANGELOG.md](CHANGELOG.md) and [TASKS.md](docs/engineering/TASKS.md).
- **Phases 1–11:** Planned in [IMPLEMENTATION_PLAN.md](docs/engineering/IMPLEMENTATION_PLAN.md); awaiting Phase 1 start.
