# Guard (Guardian AI)

**A local-first Windows companion that watches your projects, captures proof when things break, tests fixes in an isolated sandbox, and only touches your code when you approve the exact patch.**

Built for solo developers who are tired of chasing crashes across terminal logs, dead ports, dirty Git trees, and half-broken dev servers—without sending their repo to a cloud service or paying for AI tokens.

---

## Why Guard Exists

When a local project breaks, the clues are usually scattered across five places: terminal output, log files, running processes, port bindings, and recent Git changes. Most AI coding tools try to jump straight to editing your working tree.

Guard takes the opposite approach: **observe first, prove in isolation, ask before touching.**

- **Runs locally on Windows.** No cloud account, no team server, no proprietary app SDK. Everything lives in SQLite and your local filesystem.
- **Works with zero AI.** Deterministic monitoring, incident correlation, redacted evidence capture, Git versioning, and rollback run with AI turned completely off.
- **Strict ₹0 AI guard.** When you opt in to AI diagnosis or repair synthesis, requests only go through configured free-tier providers (`Gemini`, `Groq`, `OpenRouter :free`, `Cloudflare`). Paid routes fail closed.
- **Never experiments in your working tree.** Candidate fixes are generated, rebased, and tested inside an isolated Git worktree and hardened sandbox—never inside your active project folder.
- **Human-approved, hash-bound repairs.** Nothing modifies your project until you approve the exact SHA-256 patch hash. A byte-for-byte recovery snapshot is created first, and 1-click rollback restores your exact prior state.
- **Standalone first, IDE optional.** Guard runs in the background from the system tray. If you want your IDE or coding agent to inspect live runtime state, you can opt in per project to a read-only local MCP server.

---

## How It Works

```mermaid
flowchart LR
    A["Your Local Projects"] -->|"Opt-in watchers"| B["Local Background Engine\n(FastAPI + psutil + watchdog)"]
    B -->|"Redacted signals"| C["Incident & Evidence Ledger\n(SQLite, SHA-256 hashed)"]
    C --> D["Deterministic Diagnosis\n(0 AI tokens)"]
    D -.->|"Optional, free-only"| E["Free AI Router\n(Gemini / Groq / OpenRouter / Cloudflare)"]
    D --> F["Isolated Sandbox & Worktree\n(Docker hardened / no network)"]
    E --> F
    F -->|"Verified diff + SHA-256"| G["Human Approval Airlock\n(Desktop UI or CLI)"]
    G -->|"Approved"| H["Recovery Point + Local Git Version\n(Snapshot / Surgical Commit / Branch)"]
    H -->|"1-click Undo"| A
    C -.->|"Opt-in, read-only"| I["guardian-mcp (stdio)\nVS Code · Cursor · Antigravity · Claude Code · OpenCode"]
```

### The Repair Safety Loop

```mermaid
sequenceDiagram
    participant P as Project Workspace
    participant E as Guard Engine
    participant S as Isolated Sandbox
    participant U as You (Desktop / CLI)

    P->>E: Crash, log error, port conflict, or drift
    E->>E: Redact secrets & store timestamped evidence
    E->>E: Run deterministic checks (optional free AI)
    E->>S: Create staging worktree & test candidate patch
    S-->>E: Verification result + unified diff + SHA-256 hash
    E-->>U: Surface diff in Approval Airlock
    Note over U,P: Nothing in your real folder changes yet
    U->>E: Approve exact SHA-256 hash (+ versioning mode)
    E->>E: Verify workspace fingerprint & save recovery point
    E->>P: Apply patch & versionize locally (never git push)
    U-->>P: Optional 1-click Rollback restores exact snapshot
```

---

## What You Get in One Local Workspace

| Surface | What it does |
| --- | --- |
| **Desktop App + System Tray (`Guard`)** | Tauri 2 + React + TypeScript interface with a global **Common Dashboard**, dedicated **Per-Project Workspaces**, **Approval Airlock**, **Git History** panel, **Trace Waterfall**, **Command Palette (`Ctrl+K`)**, and Dark / Daylight / High-Contrast themes. |
| **Local Background Engine** | Python 3.11 + FastAPI sidecar bound strictly to `127.0.0.1` (prefers port `8765` with automatic fallback) with per-launch bearer-token IPC authentication, SQLite + Alembic migrations, and process-aware sleep so idle projects stay quiet. |
| **`guard` CLI** | Interactive slash-command shell (also aliased as `guardian` and `code-guardian`) plus scriptable subcommands for projects, monitoring, incidents, sandbox runs, hash-bound approvals, Git diffs, MCP config generation, command wrapping, and backups. |
| **`guardian-mcp` Server** | Opt-in, read-only local MCP (`stdio`, JSON-RPC 2.0) server exposing 9 enumerated tools scoped per project to VS Code, Cursor, Antigravity IDE, Claude Code, and OpenCode. |

---

## Operating Modes (Per Project)

Each registered project has its own independent controls—nothing runs unless you check the box:

- **Monitoring Only** — Observe processes, ports, logs, HTTP health, DB probes, and config/Git drift. No AI, no repairs.
- **AI Diagnosis** — Add optional free-tier AI interpretation on top of collected evidence, with outbound redaction and AST-scoped context slicing.
- **Fix in Sandbox** — Generate, 3-way auto-rebase, and run allowlisted verification commands inside an isolated sandbox.
- **Allow Safe Process Restart** — Explicit per-project toggle for restarting managed processes.
- **Local Git Versioning Modes** — On approval, choose `snapshot-only`, `surgical-commit` (with recovery tag), or `repair-branch`. Guard never runs `git push`.

---

## Architecture & Tech Stack

| Layer | Technology |
| --- | --- |
| Desktop shell & tray | Tauri 2 (Rust) + React + TypeScript + Vite |
| Local backend engine | Python 3.11 + FastAPI + Pydantic |
| Database & migrations | SQLite + SQLAlchemy 2 + Alembic |
| Monitoring & telemetry | `psutil` + `watchdog` + opt-in loopback OTLP receiver |
| Contracts & shared types | JSON Schema (`packages/contracts`) + TypeScript (`packages/shared-types`) |
| Sandbox isolation | Git worktrees + hardened Docker (`--network=none` / `--internal`, `--cap-drop=ALL`, `--no-new-privileges`, `--read-only`, non-root) with isolated subprocess fallback |
| Free AI providers | Custom state-machine orchestrator + fail-closed free-only router (`Gemini`, `Groq`, `OpenRouter :free`, `Cloudflare`) with keys stored in Windows Credential Manager |
| Git integration | Local Git CLI via `shell=False` argument arrays |
| IDE integration | Opt-in read-only `guardian-mcp` (`stdio`) |
| Verification & tests | `pytest`, `mypy`, `ruff`, `Vitest`, `ESLint`, `cargo test`, contract & security suites |

---

## Quick Start (Windows)

### 1. Check prerequisites

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup\check-prerequisites.ps1
```

Requires Windows, Python 3.11+, Node 22+ / npm 10+, Git, and Rust/Cargo (for building the Tauri desktop app). Docker is optional for containerized sandbox runs.

### 2. Run the Desktop App (auto-starts the backend sidecar)

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\development\start-desktop.ps1
```

Want to run just the backend or frontend separately during development?

```powershell
# Backend API only (127.0.0.1:8765)
powershell -ExecutionPolicy Bypass -File .\scripts\development\start-backend.ps1

# Standalone Vite UI only (127.0.0.1:5173)
powershell -ExecutionPolicy Bypass -File .\scripts\development\start-desktop.ps1 -WebOnly
```

### 3. Run the verification suite

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\testing\run-all-tests.ps1
```

### 4. Packaging check (Windows installer dry-run)

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\packaging\build-windows.ps1 -CheckOnly
```

---

## Usage & Examples

### Interactive `guard` CLI Shell

Running `guard` with no arguments opens an interactive shell with live status and slash commands (`/status`, `/doctor`, `/projects`, `/incidents`, `/git <project_id>`, `/mcp`, `/providers`, `/audit`):

```powershell
guard
```

### Common CLI Workflows

```powershell
# Check local toolchain and disk space (works offline)
guard doctor

# Check live engine status, self-health, and host resource budget
guard status

# Register a project and run an immediate scan
guard projects register --path .\my-app --name "My App"
guard projects check --project-id <project_id>

# Wrap a test command, capture exit code, and redact secrets from output
guard run -- python -m pytest -q

# Inspect working tree changes, recent commits, and a redacted file diff
guard git status --project-id <project_id>
guard git commits --project-id <project_id> --limit 10
guard git diff --project-id <project_id> --file app.py

# Review and approve a verified repair by its exact SHA-256 hash
guard repairs show --repair-id <repair_id>
guard repairs approve --repair-id <repair_id> --sha256 <64-hex-hash> --mode surgical-commit

# Roll back in one command if you change your mind
guard repairs rollback --repair-id <repair_id> --reason "revert test fix"

# Back up local SQLite state, logs, and diagnostics with a SHA-256 manifest
guard backup --data-dir "$env:LOCALAPPDATA\GuardianAI" --output .\backups\guardian.zip
```

See the full command reference in [apps/guardian-cli/CLI_REFERENCE.md](apps/guardian-cli/CLI_REFERENCE.md).

### Opt-In IDE MCP Setup

Generate a secret-free MCP configuration snippet for any supported IDE (omit `--project-id` for multi-project access across opted-in projects, or pass it to scope to one project):

```powershell
guard mcp config --client vscode
guard mcp config --client cursor --project-id <project_id>
guard mcp config --client antigravity
guard mcp config --client claude-code
guard mcp config --client opencode
```

MCP is **disabled by default** on every project and only exposes read-only tools governed by per-project scope checkboxes (`health`, `incidents`, `evidence`, `diagnosis`, `pending_diffs`), rate limiting, and audit logging.

---

## Security Boundaries

Guard treats repository contents, logs, and tool outputs as untrusted data. Core guarantees enforced in code:

- **Loopback only:** Backend binds to `127.0.0.1` with per-launch bearer-token IPC auth and `Host`/origin validation against DNS rebinding.
- **Fail-closed free AI:** `paid_providers_allowed=False`; outbound context is redacted, minimized, and filtered to exclude protected files (such as `.env*`).
- **OS secret storage:** Provider API keys live in Windows Credential Manager—never in source code, logs, SQLite evidence, or frontend bundles.
- **No host credential mounts:** Sandboxes run without SSH keys, GitHub tokens, or broad host paths.
- **No unrestricted shell:** Git and CLI wrappers execute via argument arrays (`shell=False`); sandbox verification uses command allowlists.
- **Approval & risk policy:** Unknown risk is treated as high risk (recommendations only). Every repair requires human approval bound to the exact patch hash and current workspace state.

Read [SECURITY.md](SECURITY.md) for the full threat model and testing scope.

---

## Repository Layout

```text
apps/
  desktop/          # Tauri 2 shell (src-tauri) + React/TypeScript UI
  backend/          # FastAPI local engine, AI router, sandbox, approvals, recovery, migrations
  guardian-cli/     # guard / guardian / code-guardian CLI and interactive shell
  mcp-server/       # Opt-in read-only guardian-mcp stdio server
packages/
  contracts/        # JSON Schema contracts shared across backend, frontend, CLI & MCP
  shared-types/     # Generated/shared TypeScript types
  config/           # Default configuration templates
infrastructure/     # Windows packaging, installer specs, and sandbox configuration
scripts/            # Setup, dev launch, test runner, backup/restore & packaging scripts
tests/              # E2E, golden-corpus security, compatibility & performance tests
docs/               # Product baseline, architecture, security, ADRs & implementation plan
```

---

## Project Status

Phases **0 through 11** (`GUA-001`–`GUA-031`) of the solo-local baseline are implemented in this repository, along with rule-bound AI autopilot, the interactive `guard` shell, Git history/diff views, trace waterfalls, and live-port MCP config emission. See [CHANGELOG.md](CHANGELOG.md) and [docs/engineering/TASKS.md](docs/engineering/TASKS.md) for the verified task register.

*(This is a solo-developer, local Windows project. Hosted SaaS, team/org accounts, cloud control planes, and autonomous `git push` are intentionally out of scope.)*

---

## Documentation

- [Documentation Index](docs/INDEX.md)
- [Product Baseline](docs/product/PRODUCT_BASELINE.md) · [Product Truth](PRODUCT.md)
- [Architecture & Codebase Structure](docs/architecture/CODEBASE_STRUCTURE.md) · [Design System](DESIGN.md)
- [Security & Threat Model](SECURITY.md)
- [CLI Reference](apps/guardian-cli/CLI_REFERENCE.md)
- [MCP Server Overview](apps/mcp-server/README.md)
- [Decision Records](docs/decisions/DECISIONS.md) · [Changelog](CHANGELOG.md)

---

## License

Released under the [MIT License](LICENSE).

