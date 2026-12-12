# Project Context

## Purpose

Guardian AI is a **solo-developer, 100% local software reliability, diagnosis, isolated sandbox repair, and versionized recovery platform**. It runs standalone in the background on your machine, observes explicitly added projects according to per-project controls, detects failures, assembles evidence, builds and tests candidate fixes strictly inside an isolated sandbox, and applies versionized changes to the real project only after explicit human approval.

## Problem hypothesis

Solo developers often diagnose failures across disconnected sources: terminal output, application logs, processes, ports, environment config, dependency state, local databases, and Git changes. Correlating these signals continuously in the background—and preparing verified fixes in an isolated sandbox without disturbing the active project—reduces diagnosis effort and protects developer work.

## Target user and scope (Finalized)

- **Target user:** Individual solo developer (no team/organization accounts, RBAC, or multi-tenancy).
- **Operating model:** Downloaded and installed locally on Windows; runs always-on in the background (System Tray + local daemon) from laptop boot.
- **No cloud control plane:** All state, monitoring, sandbox verification, and Git versioning stay local (`SQLite` + local filesystem).
- **Standalone first, IDE optional:** Guardian does not live inside or depend on an IDE. Any IDE or coding agent can optionally connect via **per-project opt-in MCP** to inspect runtime status and evidence for the active project.

## Product boundary

Guardian observes, diagnoses, verifies in sandbox, and manages approved recovery/versioning; it does not replace the IDE, Git, or test frameworks, and does not require a proprietary app SDK.

## Product principles

1. Evidence before conclusions.
2. Deterministic monitoring before AI interpretation.
3. User-controlled per-project scope (`Monitoring Only` vs `Fix in Sandbox`, selectable watchers).
4. Human approval before modifying the real project, with clean local Git versioning.
5. Isolated sandbox experiments; main project core undisturbed.
6. Least privilege, opt-in IDE MCP, and explicit consent.
7. Free-only cloud inference (`₹0` spend) with deterministic-first filtering.
8. Explain uncertainty and preserve contradictory evidence.
9. Resource-aware background operation (process-aware sleep, single low-priority sandbox queue).
10. Every action auditable, reversible, and attributable.

## Current developer environment

Observed development machine state:
- Dell Latitude 7480, Intel Core i7-7600U (2 cores / 4 logical processors), 16 GB RAM
- Windows 10 Pro (`10.0.19045` 64-bit)
- Python `3.11.8`, Node `v22.14.0` / npm `11.4.1`, Rust `1.100.0` / Cargo `1.100.0`, Git `2.53.0`, Docker `29.9.3` / WSL 2 installed
- Storage constraint: `C:` has ~9 GB free while `D:` (workspace drive) has ~35 GB free—keep `.venv`, `node_modules`, and Rust build caches on `D:`.

Reconfirm Windows security-support/ESU coverage and Docker/WSL containment (`VAL-003`) before running untrusted code in sandboxes.

## Approved decisions

- Strictly solo-developer, local downloadable Windows product (`ADR-001`, `ADR-002`, `ADR-011`).
- Standalone always-on background engine + Tauri 2 desktop/tray + `guardian` CLI + opt-in per-project `guardian-mcp` (`ADR-005`, `ADR-011`).
- Common global dashboard + dedicated Per-Project dashboards (`ADR-011`).
- Selectable per-project controls with explicit `Monitoring Only`, `AI Diagnosis`, `Fix in Sandbox`, and `Allow Safe Process Restart` checkboxes (`ADR-011`).
- Human approval bound to patch hash + selectable local Git versioning modes (`ADR-003`, `ADR-011`).
- Free-only AI provider routing (`ADR-006`) and structured incident history first (`ADR-007`).
- `npm` workspaces + Python `venv`/`pip` + PowerShell scripts + unified `apps/backend/guardian` layout (`ADR-010`).

## Validation gates

See [Product Baseline](docs/product/PRODUCT_BASELINE.md), [DECISIONS.md](docs/decisions/DECISIONS.md), [CODEBASE_STRUCTURE.md](docs/architecture/CODEBASE_STRUCTURE.md), and [TASKS.md](docs/engineering/TASKS.md): `VAL-001` (desktop/tray/sidecar IPC), `VAL-002` (process-aware monitoring overhead), `VAL-003` (cached sandbox containment), `VAL-004` (free-provider quotas/privacy), `VAL-005` (agent benchmark), `VAL-006` (opt-in MCP compatibility), and `VAL-007` (workflow validation).
