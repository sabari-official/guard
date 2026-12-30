<div align="center">

<img src="apps/desktop/src-tauri/icons/128x128@2x.png" alt="Guard Logo" width="96" height="96" />

# Guard

### A flight recorder & approval airlock for your local code.

**Observe first. Prove in isolation. Ask before touching.**

A 100% local Windows companion that watches your projects in the background, captures secret-redacted proof when something breaks, tests candidate fixes inside an isolated sandbox, and **only touches your real folder when you approve the exact SHA-256 patch hash.**

<p>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-1f2328?style=flat-square" alt="MIT License" /></a>
  <img src="https://img.shields.io/badge/platform-Windows-0078D4?style=flat-square&logo=windows&logoColor=white" alt="Windows" />
  <img src="https://img.shields.io/badge/desktop-Tauri%202%20%2B%20React-24C8D8?style=flat-square&logo=tauri&logoColor=white" alt="Tauri 2 + React" />
  <img src="https://img.shields.io/badge/engine-Python%20%2B%20FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white" alt="Python + FastAPI" />
  <img src="https://img.shields.io/badge/AI%20spend-%E2%82%B90%20free--only-2f6b3a?style=flat-square" alt="Free AI Only" />
  <img src="https://img.shields.io/badge/hash-SHA--256-444444?style=flat-square" alt="SHA-256" />
</p>

<p>
  <a href="#see-it-in-30-seconds">30-Second Example</a> ·
  <a href="#what-guard-is--and-isnt">What It Is</a> ·
  <a href="#how-it-works">How It Works</a> ·
  <a href="#quick-start">Quick Start</a> ·
  <a href="#cli--mcp">CLI &amp; MCP</a> ·
  <a href="#security-boundaries">Security</a>
</p>

</div>

---

<!-- Optional: drop a recorded demo GIF or screenshot right here -->
<!-- <p align="center"><img src="path/to/demo.gif" alt="Guard in action" width="880" /></p> -->

## The Problem

You're building locally. A server dies, a test fails, or a port hangs.  
The clues are scattered across **five places**: terminal output, log files, running processes, port bindings, and dirty Git changes.

Most AI tools jump straight from an error message to **editing your active workspace**.  
When they guess wrong, they leave your working tree messy and you end up debugging the debugger.

**Guard splits the job into three strict steps:**

1. **Observe** what actually happened (with zero AI and redacted secrets).
2. **Verify** a candidate fix inside an isolated sandbox — never inside your project folder.
3. **Approve** the exact patch hash before a single byte of your code changes.

---

## See It in 30 Seconds

Imagine your local API exits unexpectedly while you're working on something else:

```text
1. OBSERVED FACT (0 AI tokens)
   Process crashed · exit_code=1 · port 8000 closed
   Redacted traceback saved to SQLite with SHA-256 integrity hash
   (.env values, API keys, and tokens stripped automatically)

2. DIAGNOSIS (deterministic first; optional free-tier AI)
   What broke : Startup config check failed on missing field
   Why        : Derived from evidence_refs [ev_01, ev_02]
   Risk       : Low (if unknown or risky -> recommendation only)

3. ISOLATED SANDBOX PROOF (your real folder is untouched)
   Staging    : Temporary Git worktree + hardened Docker (--network=none)
   Rebase     : 3-way auto-rebase against latest changes
   Test run   : Allowlisted pytest suite passed
   Patch hash : e3b0c442...98fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

4. APPROVAL AIRLOCK (you decide)
   [ Approve exact SHA-256 ]  ->  Recovery snapshot saved
                              ->  Patch applied + local Git version
                                  (snapshot-only | surgical-commit | repair-branch)
   [ 1-Click Rollback ]       ->  Restores your exact prior workspace state
```

> If the patch changes by even **one character** after verification or rebase, the SHA-256 hash changes and approval is rejected automatically.

---

## What Guard Is — and Isn't

| Guard **IS** | Guard **IS NOT** |
| --- | --- |
| A **standalone, local Windows companion** that runs from your system tray | A hosted cloud SaaS, team dashboard, or org control plane |
| A **deterministic safety net** that works with AI completely turned off | A chatbot that guesses inside your active working tree |
| A **fail-closed free-AI router** (`₹0` spend; paid routes blocked) | A billing surprise waiting to happen |
| An **isolated sandbox verifier** with hash-bound human approval | An autonomous agent that commits and runs `git push` behind your back |
| **IDE-agnostic** with optional, read-only local MCP access | Locked to one IDE or dependent on a proprietary app SDK |

---

## Compare at a Glance

| | Typical AI Coding Tools | Guard |
| --- | --- | --- |
| **Where fixes are tested** | Directly in your live project folder | Isolated Git worktree & hardened sandbox (`--network=none`) |
| **Works with zero AI?** | No | Yes — monitoring, evidence, diagnosis & rollback work offline |
| **AI cost guard** | Paid keys / usage risk | Fail-closed free-only (`Gemini`, `Groq`, `OpenRouter :free`, `Cloudflare`) |
| **Applying edits** | Writes immediately | Blocked until you approve the exact **SHA-256** patch hash |
| **Undo / recovery** | Manual `git checkout` | Byte-for-byte pre-apply snapshot + local Git version + 1-click Undo |
| **Data leaves your PC?** | Usually yes (code, logs, telemetry) | Local SQLite + filesystem only (optional AI is redacted & minimal) |

---

## Four Surfaces, One Local Workspace

<table>
  <tr>
    <td width="50%" valign="top">
      <h3>🖥️ Desktop App + System Tray</h3>
      Tauri 2 + React + TypeScript interface built as a calm control instrument: global <strong>Common Dashboard</strong>, dedicated <strong>Per-Project Workspaces</strong>, <strong>Approval Airlock</strong>, <strong>Git History</strong> panel, <strong>Trace Waterfall</strong>, <code>Ctrl+K</code> command palette, and Dark / Daylight / High-Contrast themes.
    </td>
    <td width="50%" valign="top">
      <h3>⚙️ Local Background Engine</h3>
      Python 3.11 + FastAPI sidecar bound strictly to <code>127.0.0.1</code> (prefers port <code>8765</code> with fallback), per-launch bearer-token IPC auth, SQLite + Alembic migrations, and process-aware sleep so idle projects consume near-zero CPU.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>⌨️ <code>guard</code> CLI</h3>
      Interactive slash-command shell (aliased as <code>guardian</code> and <code>code-guardian</code>) plus scriptable subcommands for projects, monitoring, incidents, sandbox runs, hash-bound approvals, redacted Git diffs, backups, and MCP config generation.
    </td>
    <td width="50%" valign="top">
      <h3>🔌 Opt-In <code>guardian-mcp</code></h3>
      Read-only local MCP (<code>stdio</code>, JSON-RPC 2.0) server exposing 9 enumerated tools scoped per project for <strong>VS Code</strong>, <strong>Cursor</strong>, <strong>Antigravity IDE</strong>, <strong>Claude Code</strong>, and <strong>OpenCode</strong>. Off by default.
    </td>
  </tr>
</table>

---

## How It Works

### Architecture Overview

```mermaid
flowchart LR
    A["Your Local Projects"] -->|"Opt-in watchers"| B["Local Engine\n(FastAPI + psutil + watchdog)"]
    B -->|"Redacted signals"| C["Incident & Evidence Ledger\n(SQLite · SHA-256)"]
    C --> D["Deterministic Diagnosis\n(0 AI tokens)"]
    D -.->|"Optional · free-only"| E["Free AI Router\n(Gemini / Groq / OpenRouter / Cloudflare)"]
    D --> F["Isolated Sandbox\n(Git worktree + Docker)"]
    E --> F
    F -->|"Verified diff + SHA-256"| G["Approval Airlock\n(Desktop UI or CLI)"]
    G -->|"Approved"| H["Recovery Point + Local Git\n(Snapshot / Commit / Branch)"]
    H -->|"1-click Undo"| A
    C -.->|"Opt-in · read-only"| I["guardian-mcp (stdio)\nAny Supported IDE"]
```

### The Repair Safety Loop

```mermaid
sequenceDiagram
    participant P as Project Folder
    participant E as Guard Engine
    participant S as Isolated Sandbox
    participant U as You (UI / CLI)

    P->>E: Crash, log error, port conflict, or drift
    E->>E: Redact secrets & save SHA-256 evidence
    E->>E: Diagnose deterministically (optional free AI)
    E->>S: Build staging worktree & run allowlisted tests
    S-->>E: Verification result + unified diff + SHA-256 hash
    E-->>U: Present patch in Approval Airlock
    Note over U,P: Your real project folder is untouched
    U->>E: Approve exact SHA-256 hash + versioning mode
    E->>E: Recheck workspace state & save recovery snapshot
    E->>P: Apply patch & versionize locally (never git push)
    U-->>P: Optional 1-click Rollback restores exact snapshot
```

---

## Quick Start

```powershell
# 1. Check local prerequisites (Windows, Python 3.11+, Node 22+, Git, Rust)
powershell -ExecutionPolicy Bypass -File .\scripts\setup\check-prerequisites.ps1

# 2. Launch the Guard desktop app (auto-starts the FastAPI sidecar + system tray)
powershell -ExecutionPolicy Bypass -File .\scripts\development\start-desktop.ps1

# 3. Run the full lint, typecheck, build, and test suite
powershell -ExecutionPolicy Bypass -File .\scripts\testing\run-all-tests.ps1
```

> **Dev shortcuts:** `.\scripts\development\start-backend.ps1` runs just the API sidecar (`127.0.0.1:8765`). `.\scripts\development\start-desktop.ps1 -WebOnly` runs just the Vite UI (`127.0.0.1:5173`).

---

## Per-Project Controls

Every registered folder is configured independently — nothing runs until you check the box:

| Control | What It Allows |
| --- | --- |
| **Monitoring Only** | Observe processes, ports, logs, HTTP health, DB probes, and config/Git drift. No AI, no repairs. |
| **AI Diagnosis** | Optional free-tier AI interpretation on top of collected evidence, with outbound redaction and AST-scoped slicing. |
| **Fix in Sandbox** | Generate, 3-way auto-rebase, and run allowlisted verification commands strictly inside an isolated sandbox. |
| **Allow Safe Process Restart** | Explicit per-project permission required before restarting managed processes. |
| **Git Versioning Mode** | On approval: `snapshot-only`, `surgical-commit` (with recovery tag), or `repair-branch`. Never runs `git push`. |

---

## CLI & MCP

### Interactive `guard` Shell

Run `guard` with no arguments to launch the interactive shell with live backend status and slash controls (`/status`, `/doctor`, `/projects`, `/incidents`, `/git <project_id>`, `/mcp`, `/providers`, `/audit`):

```powershell
guard
```

<details>
<summary><strong>Common CLI workflows</strong> (click to expand)</summary>

```powershell
# Offline toolchain and disk space check
guard doctor

# Live engine health, self-health, and host resource budget
guard status

# Register a project and trigger an immediate scan
guard projects register --path .\my-app --name "My App"
guard projects check --project-id <project_id>

# Wrap any command, capture its exit code, and redact secrets from output
guard run -- python -m pytest -q

# Inspect working-tree changes, commit history, and a redacted file diff
guard git status --project-id <project_id>
guard git commits --project-id <project_id> --limit 10
guard git diff --project-id <project_id> --file app.py

# Inspect and approve a verified repair by its exact SHA-256 hash
guard repairs show --repair-id <repair_id>
guard repairs approve --repair-id <repair_id> --sha256 <64-hex-hash> --mode surgical-commit

# 1-click rollback to the pre-apply recovery point
guard repairs rollback --repair-id <repair_id> --reason "revert test fix"

# Back up local SQLite state, logs, and diagnostics with a SHA-256 manifest
guard backup --data-dir "$env:LOCALAPPDATA\GuardianAI" --output .\backups\guardian.zip
```

Full reference: [apps/guardian-cli/CLI_REFERENCE.md](apps/guardian-cli/CLI_REFERENCE.md)

</details>

<details>
<summary><strong>Opt-in IDE MCP setup</strong> (click to expand)</summary>

Generate a secret-free config snippet for your IDE. Omit `--project-id` for multi-project access across opted-in projects, or pass it to scope to one project:

```powershell
guard mcp config --client vscode
guard mcp config --client cursor --project-id <project_id>
guard mcp config --client antigravity
guard mcp config --client claude-code
guard mcp config --client opencode
```

MCP is **disabled by default** on every project. When enabled, it enforces per-project scope checkboxes (`health`, `incidents`, `evidence`, `diagnosis`, `pending_diffs`), sliding-window rate limits, and full audit logging.

Overview: [apps/mcp-server/README.md](apps/mcp-server/README.md)

</details>

---

## Security Boundaries

Repository contents, logs, and tool outputs are treated as untrusted input.

| Boundary | Enforced Guarantee |
| --- | --- |
| **Loopback-only IPC** | Backend binds to `127.0.0.1` with per-launch bearer-token auth and `Host`/origin validation. |
| **Fail-closed free AI** | `paid_providers_allowed=False`; outbound context is redacted, minimized, and excludes protected files (`.env*`). |
| **OS secret storage** | Provider API keys live in Windows Credential Manager — never in source, logs, SQLite, or frontend bundles. |
| **Sandbox hardening** | Isolated Git worktree + Docker flags (`--network=none` / `--internal`, `--cap-drop=ALL`, `--no-new-privileges`, `--read-only`, non-root) with no host SSH/GitHub token mounts. |
| **No unrestricted shell** | Git and CLI wrappers execute via argument arrays (`shell=False`); sandbox verification uses command allowlists. |
| **Hash-bound approvals** | Unknown risk is treated as high risk (recommendations only). Approvals bind to the exact SHA-256 diff hash and workspace fingerprint. |

See [SECURITY.md](SECURITY.md) for the full threat model.

---

## Tech Stack & Repository Map

| Layer | Technology |
| --- | --- |
| **Desktop shell & UI** | Tauri 2 (Rust) · React · TypeScript · Vite |
| **Backend engine** | Python 3.11 · FastAPI · Pydantic · SQLAlchemy 2 · Alembic · SQLite |
| **Monitoring** | `psutil` · `watchdog` · opt-in loopback OTLP |
| **Contracts** | JSON Schema (`packages/contracts`) · TypeScript (`packages/shared-types`) |
| **AI & Sandbox** | Custom state-machine router (`Gemini`, `Groq`, `OpenRouter :free`, `Cloudflare`) · Docker CLI + isolated subprocess fallback |
| **Testing** | `pytest` · `mypy` · `ruff` · `Vitest` · `ESLint` · `cargo test` |

```text
apps/
  desktop/          # Tauri 2 shell (src-tauri) + React/TypeScript UI
  backend/          # FastAPI engine, AI router, sandbox, approvals, recovery, migrations
  guardian-cli/     # guard / guardian / code-guardian CLI and interactive shell
  mcp-server/       # Opt-in read-only guardian-mcp stdio server
packages/
  contracts/        # Shared JSON Schemas across backend, desktop, CLI & MCP
  shared-types/     # Shared TypeScript types
  config/           # Default configuration templates
infrastructure/     # Windows packaging, installer specs, and sandbox configuration
scripts/            # Setup, dev launch, test runner, backup/restore & packaging scripts
tests/              # E2E, golden-corpus security, compatibility & performance tests
```

---

## Project Status

Phases **0 through 11** (`GUA-001`–`GUA-031`) of the solo-local baseline are implemented, along with rule-bound AI autopilot, the interactive `guard` shell, Git history/diff views, trace waterfalls, and live-port MCP config emission. See [CHANGELOG.md](CHANGELOG.md) for the full history.

---

<div align="center">

Built for solo developers who want local control, clean Git history, and proof before patches.

[Security](SECURITY.md) · [CLI Reference](apps/guardian-cli/CLI_REFERENCE.md) · [MCP Server](apps/mcp-server/README.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [MIT License](LICENSE)

</div>
