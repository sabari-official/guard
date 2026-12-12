# Architecture

## 1. Architecture decision

Use a **solo-developer, local-first modular monolith** shipped as a single local Windows download (`Desktop + Tray`, `Always-On Sidecar Engine`, `guardian CLI`, and opt-in `guardian-mcp`). Cloud control planes, hosted web apps, and multi-tenant servers are excluded.

## 2. Logical components

1. Desktop UI & System Tray (`Tauri 2 + React + TypeScript + Vite` — Common & Per-Project Dashboards)
2. Local Application / Runtime Manager (Windows startup/tray + managed Python sidecar)
3. Authenticated Loopback API Boundary (`127.0.0.1` + per-launch bearer token)
4. Project Registry, Read-Only Discovery & Per-Project Controls Policy Store
5. Workspace / Git Intelligence & Versioning Manager (`shell=False`)
6. Dependency / Environment Intelligence
7. Selectable Monitoring Collectors (`psutil`, `watchdog`, HTTP health, ports, logs, local DB probe, optional `OTLP`, `guardian run`)
8. Process-Aware Scheduler, Anti-Flap & Incident Correlation Engine
9. Immutable Evidence Ledger & Redaction Pipeline
10. Custom Workflow Orchestrator (state machine)
11. Triage, Diagnosis, Repair & Verification Roles
12. Repair Planner, Risk Engine & Blast-Radius Guard
13. Cached Sandbox Manager & 3-Way Auto-Rebase Runner
14. Patch Manager & Test / Regression / Headless E2E Runner
15. Hash-Bound Approval & Byte-for-Byte Recovery Manager
16. Local Structured Incident History
17. Fail-Closed Free-Only Provider Router (`₹0`)
18. Opt-In Per-Project Integration Gateway (`guardian-mcp` `stdio` + `guardian` CLI)
19. Security, Permission, Windows Credential Storage & Audit Services

## 3. Runtime topology

- Tauri 2 desktop application hosts the UI and Windows system tray (runs silently in background on startup when enabled).
- Python FastAPI backend runs as a managed local sidecar process bound strictly to `127.0.0.1`.
- Monitoring collectors follow per-project controls and use process-aware sleep when projects are idle.
- Sandbox containers run **only on demand, one low-priority job at a time**, from cached per-project images, with immediate cleanup.
- Cloud AI inference is optional, strictly free-only (`₹0`), redacted, and gated by per-project consent and quota caps.
- Opt-in `guardian-mcp` runs over `stdio` only for projects where the developer explicitly enabled IDE access.

## 4. Ownership

- Project registry & controls own per-project configuration, monitor checkboxes, and protected-file lists.
- Monitoring owns raw observations.
- Incident service owns incident lifecycle and anti-flap deduplication.
- Evidence ledger owns immutable redacted evidence references.
- Orchestrator owns validated workflow transitions.
- Sandbox & repair manager own isolated candidate patches and 3-way auto-rebases.
- Approval manager owns hash-bound human approval records.
- Recovery & versioning manager own pre-apply snapshots, patch application, Git versioning, and 1-click rollback.
- Provider router owns free-tier eligibility, per-project quota caps, and usage accounting.
- Audit service records all privileged and state-changing operations.

## 5. Dependency direction

UI / CLI / Opt-In MCP → Authenticated API boundary → application services → domain services → repositories / OS / Git / sandbox / provider adapters.

Domain services must not depend directly on UI components, Tauri, or AI provider SDKs.

## 6. Workflow orchestration

Use an explicit state machine with typed inputs/outputs, bounded retries, timeouts, budgets, checkpoints, and cancellation. Agents propose structured outputs; the orchestrator enforces `Monitoring Only` vs `Fix in Sandbox`, blast-radius caps, and risk policies before permitting transitions.

## 7. Resilience

Monitoring, incident persistence, evidence inspection, and rollback work 100% offline with zero AI. Provider outages queue AI tasks without interrupting monitoring. Sandbox or test failures block repair approval/application. Database failures halt state-changing operations safely.
