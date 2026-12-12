# Product Requirements Document

## 1. Overview

Guardian AI is a **solo-developer, 100% local downloadable desktop and background maintenance platform** that detects, diagnoses, reproduces in an isolated sandbox, and safely versionizes recovery for software failures in local projects—without depending on any IDE or cloud service.

## 2. User problem

When working across local apps, APIs, databases, background workers, and coding agents, a developer often notices failures late or loses time piecing together terminal output, logs, port conflicts, config changes, and Git diffs—while fearing that quick fixes or autonomous agents might damage uncommitted work. Guardian provides an always-on local black-box + isolated sandbox repair companion that prepares verified fixes safely while keeping the developer in total control.

## 3. Persona

### Solo Developer (Local Windows User)
- Owns multiple local repositories/folders on their laptop.
- Wants background reliability maintenance even when they don't revisit Guardian every day.
- Wants full control over **which** projects and monitors run (`Monitoring Only` vs `Fix in Sandbox`), zero paid API bills (`₹0`), and optional MCP integration into whichever IDE they happen to use.
- Requires zero risk to their main project core or uncommitted work until they click Approve.

*(Team/organization control planes and hosted cloud dashboards are explicitly out of scope.)*

## 4. Main user journey

Install local Guardian bundle → add project folders & choose per-project checkboxes/monitors → Guardian watches quietly in background (tray/startup) → incident detected & evidence captured → sandbox reproduces & tests candidate fix → quiet alert → inspect on **Common** or **Per-Project Dashboard** → review diff, risk & tests → click **Approve & Versionize** (or Reject) → post-repair health verified (with 1-click Undo).

## 5. Functional capability groups

### Dual Dashboards (Common & Per-Project)
- **Common Dashboard:** Global Guardian self-health strip, priority "Needs Your Attention" queue (ready approvals, active incidents, conflicts), all-projects status grid with quick toggles, and global rollback/version feed.
- **Per-Project Dashboard:** Dedicated view per added folder with instant mode checkboxes (`Monitoring Only`, `AI Diagnosis`, `Fix in Sandbox`, `Allow Safe Process Restart`), live enabled-monitor cards, evidence timeline, sandbox diff/test/approval panel, version history + 1-click Undo, redacted logs, and Project Settings.

### Project Registry & Per-Project Controls
- Read-only repo/stack/command discovery (`Python`, `Node/TS`, `Docker Compose`, etc.).
- Selectable watchers (processes/PIDs, ports, log files + filters, HTTP health endpoints, local DB probes, config/dependency/Git drift, local `OTLP` receiver, `guardian run` CLI wrapper, resource thresholds).
- Schedule & laptop guards (*Process-Aware* sleep when project isn't running, *Always-On*, *Manual*; pause sandbox on low battery or high RAM; quiet hours).
- Protected Core Files (never-patch list) and ignored paths.

### Monitoring & Zero-AI Incident Black-Box
- Continuous deterministic monitoring, anti-flap failure thresholds, fingerprint deduplication, and immutable evidence ledger—working 100% without AI.
- Local `guardian` CLI (`status`, `incidents`, `run -- <cmd>`, `doctor`, `backup`) to wrap commands and inspect state from any terminal.

### Evidence, Deterministic Signatures & Free-Only Diagnosis
- Fast local deterministic rules match common failures (`0` AI tokens) before calling free AI.
- Free-only AI (`Gemini`, `Groq`, `OpenRouter :free`) enforces per-project quota caps, secret redaction, one-time project consent, and separates **Observed Facts** from **AI Hypotheses** (citing `evidence_refs`, alternatives, and uncertainty).

### Isolated Sandbox Repair & Auto-Rebase
- Cached per-project sandbox images + isolated Git worktrees + optional `--internal` test DB/Redis sidecars (zero internet, zero host credentials).
- Blast-radius limits (max files/lines changed, allowed fix types, strict build+lint+test gate).
- Silent background 3-way sandbox auto-rebase if the developer edits the main project while a candidate fix is pending.

### Approval, Local Git Versioning & Recovery
- Explicit human approval bound to exact SHA-256 patch hash and workspace fingerprint.
- Selectable local versioning modes: `Surgical Commit + Recovery Tag`, `Dedicated Repair Branch`, or `Apply + Snapshot Only`.
- Byte-for-byte pre-apply recovery snapshot (including uncommitted WIP), post-apply stabilization watch, and 1-click Undo/rollback. *(No autonomous `git push`.)*

### Opt-In IDE MCP Bridge & Accessibility
- Standalone app first; per-project **opt-in MCP server** (`off` by default) scoped to matching project paths so any IDE/coding agent can inspect health/evidence/diagnosis without bypassing Guardian policy.
- System tray quick menu, `Ctrl+K` command palette, full keyboard navigation, high-contrast/reduced-motion themes, and two-layer plain-language + raw-evidence presentation.

## 6. User experience principles

- Show why an incident was created and only display monitors enabled for that project.
- Separate observed facts, AI hypotheses, and verified sandbox outcomes visually.
- Display exact patch diff, risk level, blast radius, and tests passed/failed/**not run + reason**.
- Keep `Monitoring Only` vs `Fix in Sandbox` unambiguous via clear checkboxes.
- Make reject, snooze, pause, and 1-click rollback effortless.
- Never claim an action succeeded until persisted and verified.

## 7. MVP release boundary

Prove the complete local solo-developer loop for local **Python (FastAPI/pytest)** and **Node/TypeScript (React/Vite/Vitest)** projects on Windows before expanding stack presets.

## 8. Acceptance criteria

- Single local install runs independently without an IDE or cloud account.
- Per-project checkboxes strictly control which monitors, AI diagnosis, and sandbox repairs execute.
- Monitoring, correlation, and evidence capture work cleanly with AI disabled.
- Candidate patches never touch the main project until explicit hash-bound approval.
- Stale patches trigger conflict blocks or clean sandbox auto-rebase.
- Approved patches create recovery points, pass post-repair health checks, and versionize cleanly in local Git according to the selected mode.
- Opt-in MCP tools respect per-project enablement and read-only policy locks.
