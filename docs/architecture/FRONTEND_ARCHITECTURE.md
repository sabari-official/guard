# Frontend Architecture

## Baseline

Tauri 2 (Desktop Window + Windows System Tray) + React + TypeScript + Vite (`apps/desktop`), consuming shared types from `packages/shared-types`.

## Visual System

The interface follows "The Watch Ledger" (see repository `DESIGN.md`): warm graphite surfaces, hairline rules, and a single vermilion signal reserved for human-authority actions. Type is Newsreader (display), IBM Plex Sans (UI), and IBM Plex Mono (data). Three themes ship from one token set in `apps/desktop/src/styles/global.css`: Ledger dark (default), Daylight, and a WCAG AAA high-contrast mode. `docs/architecture/DESIGN.md` ("Machined Airlock") is retained as historical context only.

`DashboardPage` owns the shell: titlebar, navigation rail, command palette, inspector drawer, status dock, and the five workbench modes (`dashboard`, `approvals`, `ai`, `activity`, `settings`). `ProjectDashboardPage` owns the per-project workspace header, summary strip, and tab panels.

## Core Views & Responsibilities

### 1. Common Dashboard (Global Overview)
- Guardian self-health strip: daemon status, tray/startup toggle, sandbox queue (`Idle` / `Running` / `Paused on battery`), free-AI quota status (`₹0` policy), and local disk usage.
- Priority **"Needs Your Attention"** queue: ready-to-approve sandbox fixes, active critical incidents, and workspace conflicts across all projects.
- All-projects grid/table showing health state, active mode badges (`Monitoring Only` / `AI Diagnose` / `Fix in Sandbox`), MCP `On/Off`, and 1-click `Pause/Resume` or `Open Project`.
- Global timeline of detections, sandbox runs, applied versions, and quick rollback links.

### 2. Per-Project Dashboard (Dedicated Workspace per Added Folder)
- Header with project path, Git branch/dirty status, quick actions (`Check Now`, `Pause/Snooze`), and instant mode checkboxes: `[ ] Monitoring Only` | `[ ] AI Diagnosis` | `[ ] Fix in Sandbox` | `[ ] IDE MCP`.
- Live monitor cards rendering **only** the monitors enabled for that project (processes, ports, logs, HTTP health, local DB probe, config/Git drift, resource meters).
- Incidents & Evidence Ledger timeline.
- Sandbox verification & approval panel (`tests passed / failed / skipped`, exact diff, risk level, blast radius, `Approve & Versionize` / `Reject`).
- Project Version History & **1-Click Rollback/Undo** panel.
- Redacted live log tail & **Project Settings** tab containing all Per-Project Controls.

### 3. System Tray & Notifications
- Tray icon reflecting global status (`Healthy`, `Warning`, `Needs Approval`, `Paused`), quick pause/resume, 1-click jump to pending approvals or Undo.
- Quiet native notifications deep-linking directly to the relevant **Per-Project Dashboard → Incident/Diff**.

## Boundaries

- Renderer communicates only with the authenticated loopback backend (`127.0.0.1`) or narrow Tauri commands.
- Renderer must never execute arbitrary OS commands or store API keys/tokens in browser/localStorage.
- UI cannot mutate workflow state outside validated backend operations.
- Never display a repair as applied or versioned until the backend confirms persisted success.

## UX & Accessibility (`NFR-011`)

- **Two-Layer Clarity:** Plain-language *"What broke → Why → What sandbox verified"* summary above expandable raw logs, evidence references, and diffs.
- Visually distinguish **Observed Facts**, **AI Hypotheses**, and **Verified Sandbox Outcomes**.
- Display exact affected files, diff, risk badge, tests skipped + reasons, and selected Git versioning mode.
- Full keyboard navigation (`Ctrl+K` global project/incident/command palette, `Tab` flow, diff/approval shortcuts), visible focus rings, `aria-live` status regions, plus **High-Contrast** and **Reduced-Motion** modes.

## State

Keep server-owned workflow and project-control state in the backend. Frontend state is limited to view state, filters, command palette state, and unsaved form inputs.
