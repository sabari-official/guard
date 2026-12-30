<div align="center">

<img src="apps/desktop/src-tauri/icons/128x128@2x.png" alt="Guard Logo" width="96" height="96" />

# Guard

**Observe first. Prove in isolation. Ask before touching.**

A 100% local Windows companion for solo developers that monitors your projects, captures redacted evidence when things break, tests fixes inside an isolated sandbox, and only edits your code when you approve the exact SHA-256 patch hash.

<p>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-1f2328?style=flat-square" alt="MIT License" /></a>
  <img src="https://img.shields.io/badge/platform-Windows-0078D4?style=flat-square&logo=windows&logoColor=white" alt="Windows" />
  <img src="https://img.shields.io/badge/desktop-Tauri%202%20%2B%20React-24C8D8?style=flat-square&logo=tauri&logoColor=white" alt="Tauri 2 + React" />
  <img src="https://img.shields.io/badge/engine-Python%20%2B%20FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white" alt="Python + FastAPI" />
  <img src="https://img.shields.io/badge/AI%20spend-%E2%82%B90%20free--only-2f6b3a?style=flat-square" alt="Free AI Only" />
  <img src="https://img.shields.io/badge/hash-SHA--256-444444?style=flat-square" alt="SHA-256" />
</p>

<p>
  <a href="#quick-start">Quick Start</a> ·
  <a href="#why-guard-is-different">Why Guard</a> ·
  <a href="#how-it-works">How It Works</a> ·
  <a href="#usage-examples">CLI &amp; MCP</a> ·
  <a href="#security-boundaries">Security</a>
</p>

</div>

---

<!-- Optional: replace this line with a screenshot or GIF of your desktop app / demo recording -->
<!-- <p align="center"><img src="path/to/demo.gif" alt="Guard demo" width="880" /></p> -->

## Quick Start

```powershell
# 1. Verify local prerequisites (Windows, Python 3.11+, Node 22+, Git, Rust)
powershell -ExecutionPolicy Bypass -File .\scripts\setup\check-prerequisites.ps1

# 2. Launch the Guard desktop app (auto-starts the local FastAPI sidecar + tray)
powershell -ExecutionPolicy Bypass -File .\scripts\development\start-desktop.ps1

# 3. Run the full lint, typecheck, build, and test verification suite
powershell -ExecutionPolicy Bypass -File .\scripts\testing\run-all-tests.ps1
```

> **Optional dev modes:** run `.\scripts\development\start-backend.ps1` for the API sidecar only (`127.0.0.1:8765`), or `.\scripts\development\start-desktop.ps1 -WebOnly` for the Vite UI (`127.0.0.1:5173`).

---

## Why Guard Is Different

When a local app crashes, the clues are split across terminals, logs, dead ports, and dirty Git trees. Most AI tools skip straight to editing your working folder. **Guard does the opposite.**

| | Typical AI Coding Tools | Guard |
| --- | --- | --- |
| **Where fixes run** | Directly inside your active project folder | Isolated Git worktree & hardened sandbox (`--network=none`) |
| **Works without AI?** | No | Yes — monitoring, evidence, diagnosis & rollback run offline |
| **AI billing risk** | Paid API keys / accidental usage | Fail-closed free-only router (`paid_providers_allowed=False`) |
| **Applying changes** | Overwrites files immediately | Requires human approval bound to the exact **SHA-256** patch hash |
| **Recovery** | Manual `git checkout` / hope you committed | Byte-for-byte pre-apply snapshot + local Git version + 1-click Undo |
| **Remote / cloud** | Cloud accounts, uploads, or background sync | 100% local SQLite + filesystem — never runs `git push` |

---

## Four Surfaces, One Local Workspace

<table>
  <tr>
    <td width="50%" valign="top">
      <h3>🖥️ Desktop App + System Tray</h3>
      Tauri 2 + React + TypeScript interface featuring a global <strong>Common Dashboard</strong>, dedicated <strong>Per-Project Workspaces</strong>, <strong>Approval Airlock</strong>, <strong>Git History</strong> panel, <strong>Trace Waterfall</strong>, <code>Ctrl+K</code> command palette, and Dark / Daylight / High-Contrast themes.
    </td>
    <td width="50%" valign="top">
      <h3>⚙️ Local Background Engine</h3>
      Python 3.11 + FastAPI sidecar bound strictly to <code>127.0.0.1</code> (prefers port <code>8765</code> with fallback), per-launch bearer-token IPC auth, SQLite + Alembic migrations, and process-aware sleep so idle projects consume near-zero CPU.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>⌨️ <code>guard</code> CLI</h3>
      Interactive slash-command shell (also aliased as <code>guardian</code> and <code>code-guardian</code>) plus scriptable commands for projects, monitoring, incidents, sandbox runs, hash-bound approvals, redacted Git diffs, backups, and MCP config generation.
    </td>
    <td width="50%" valign="top">
      <h3>🔌 Opt-In <code>guardian-mcp</code></h3>
      Read-only local MCP (<code>stdio</code>, JSON-RPC 2.0) server exposing 9 enumerated tools scoped per project for <strong>VS Code</strong>, <strong>Cursor</strong>, <strong>Antigravity IDE</strong>, <strong>Claude Code</strong>, and <strong>OpenCode</strong>. Disabled by default.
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

## Per-Project Operating Modes

Nothing runs on a project until you turn it on. Every registered folder has its own independent controls:

| Mode / Control | Behavior |
| --- | --- |
| **Monitoring Only** | Observe processes, ports, logs, HTTP health, DB probes, and config/Git drift. No AI, no repairs. |
| **AI Diagnosis** | Optional free-tier AI interpretation on top of collected evidence with outbound redaction and AST-scoped slicing. |
| **Fix in Sandbox** | Generate, 3-way auto-rebase, and run allowlisted verification commands strictly inside an isolated sandbox. |
| **Allow Safe Process Restart** | Explicit per-project permission required before restarting managed processes. |
| **Git Versioning Mode** | Choose `snapshot-only`, `surgical-commit` (with recovery tag), or `repair-branch` on approval. |

---

## Usage Examples

### Interactive `guard` Shell

Run `guard` with no arguments to open an interactive shell with live backend status and slash controls (`/status`, `/doctor`, `/projects`, `/incidents`, `/git <project_id>`, `/mcp`, `/providers`, `/audit`):

```powershell
guard
```

<details>
<summary><strong>Common CLI workflows</strong> (click to expand)</summary>

```powershell
# Offline toolchain and disk space check
guard doctor

# Live engine health, self-health, and host budget
guard status

# Register a project and trigger an immediate check
guard projects register --path .\my-app --name "My App"
guard projects check --project-id <project_id>

# Wrap a command, capture exit code, and redact secrets from output
guard run -- python -m pytest -q

# Inspect working-tree changes, recent commits, and a redacted file diff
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
<summary><strong>Opt-in IDE MCP configuration</strong> (click to expand)</summary>

Generate a secret-free config snippet for your IDE. Omit `--project-id` for multi-project access across opted-in projects, or pass it to lock access to a single project:

```powershell
guard mcp config --client vscode
guard mcp config --client cursor --project-id <project_id>
guard mcp config --client antigravity
guard mcp config --client claude-code
guard mcp config --client opencode
```

MCP is **off by default** on every project. When enabled, it enforces per-project scope checkboxes (`health`, `incidents`, `evidence`, `diagnosis`, `pending_diffs`), sliding-window rate limits, and full audit logging.

Overview: [apps/mcp-server/README.md](apps/mcp-server/README.md)

</details>

---

## Security Boundaries

Repository contents, logs, and tool outputs are treated as untrusted input.

| Boundary | Guarantee |
| --- | --- |
| **Loopback-only IPC** | Engine binds strictly to `127.0.0.1` with per-launch bearer-token auth and `Host`/origin validation. |
| **Fail-closed free AI** | `paid_providers_allowed=False`; outbound context is redacted, minimized, and excludes protected files (e.g., `.env*`). |
| **OS secret storage** | Provider API keys are stored in Windows Credential Manager — never in source, logs, SQLite, or frontend bundles. |
| **Sandbox hardening** | Isolated Git worktree + Docker flags (`--network=none` / `--internal`, `--cap-drop=ALL`, `--no-new-privileges`, `--read-only`, non-root) with no host SSH/GitHub token mounts. |
| **No unrestricted shell** | Git and CLI wrappers execute via argument arrays (`shell=False`); sandbox verification uses command allowlists. |
| **Hash-bound approvals** | Unknown risk defaults to high risk (recommendations only). Approvals bind to the exact SHA-256 diff hash and workspace fingerprint. |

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

## Scope & Project Status

Phases **0 through 11** (`GUA-001`–`GUA-031`) of the solo-local baseline are implemented, along with rule-bound AI autopilot, the interactive `guard` shell, Git history/diff views, trace waterfalls, and live-port MCP config emission. See [CHANGELOG.md](CHANGELOG.md) for details.

Intentionally **out of scope**: hosted SaaS, team/organization accounts, cloud control planes, proprietary app SDKs, and autonomous `git push`.

---

<div align="center">

[Security](SECURITY.md) · [CLI Reference](apps/guardian-cli/CLI_REFERENCE.md) · [MCP Server](apps/mcp-server/README.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [MIT License](LICENSE)

</div>
