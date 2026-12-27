# Guard · Code-Guardian CLI Reference (`v0.1.0`)

Complete reference for the **Guard** command-line companion. You can invoke it under any of these three entrypoints:

- `guard` *(recommended short name)*
- `guardian`
- `code-guardian`

Running `guard` with **no arguments** (or `guard shell` / `guard ui`) launches the **interactive Guard control shell** (similar to Codex CLI and OpenCode CLI) with a live backend status card and slash controls.

---

## 1. Setup & Global PATH (Windows PowerShell)

All CLI binaries live inside `D:\Code-Guardian\apps\backend\.venv\Scripts`:

```powershell
# Run directly from anywhere
D:\Code-Guardian\apps\backend\.venv\Scripts\guard.exe doctor

# Or add once to your User PATH, then open a new PowerShell window
$scripts = "D:\Code-Guardian\apps\backend\.venv\Scripts"
$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
if ($userPath -notlike "*$scripts*") {
    [Environment]::SetEnvironmentVariable("Path", "$userPath;$scripts", "User")
}
```

### Environment Variables

| Variable | Description | Default |
| --- | --- | --- |
| `GUARDIAN_API_BASE_URL` | Loopback backend URL (`http://127.0.0.1:<port>` or `http://localhost:<port>`). Non-loopback URLs are rejected. | `http://127.0.0.1:8765` |
| `GUARDIAN_API_AUTH_TOKEN` | Bearer token for authenticated endpoints (projects, incidents, git, sandbox, repairs, mcp, audit). | *(none)* |
| `NO_COLOR` | Disable ANSI terminal colors when set to any value. | *(unset — auto-enabled on VT-capable terminals)* |

---

## 2. Global Flags

These flags are placed **before** the subcommand (e.g. `guard --json --no-banner status`):

| Flag | Description |
| --- | --- |
| `--version` | Print `Guard · Code-Guardian CLI v0.1.0` and exit. |
| `--json` | Emit clean, secret-redacted JSON output (suppresses banner). |
| `--no-banner` | Suppress the branded Guard header box in human-readable output. |
| `--base-url <url>` | Override the loopback backend URL (e.g. `http://127.0.0.1:52641`). |
| `--token <token>` | Override the IPC bearer token. |
| `-h`, `--help` | Show help for the CLI or any subcommand. |

---

## 3. Interactive Shell & Slash Controls

Launch with:

```powershell
guard
# or point directly at the running desktop sidecar:
guard --base-url http://127.0.0.1:<port> --token <token>
```

| Control | Description |
| --- | --- |
| `/help` *(or `help`, `?`)* | Show interactive slash controls and tips. |
| `/status` | Query live backend health, self-health, host budget, Docker, and dashboard. |
| `/doctor` | Inspect Python, Git, Docker, Node, Ollama, and free disk space. |
| `/projects` | List all registered workspaces. |
| `/incidents [project_id]` | List correlated incidents (optionally filtered to one project). |
| `/git <project_id>` | Show working-tree file changes, branch/HEAD, tags, and recent commits. |
| `/mcp` | Show Common & project-wise IDE/MCP gateway status. |
| `/providers` | Show free-tier AI provider status and quota locks. |
| `/audit` | List recent Guardian audit events. |
| `/version` | Print Guard CLI version and entrypoints. |
| `/connect <url> [token]` | Switch the active loopback backend URL (and optional token) live in-session. |
| `/clear` | Clear the terminal screen and redraw the Guard hero banner. |
| `/exit`, `/quit` *(or `Ctrl+C`/`Ctrl+D`)* | Exit the interactive shell cleanly. |

Inside the shell you can also run **any full subcommand** directly without typing `guard` (for example: `git commits --project-id <id> --limit 10`).

---

## 4. Command & Subcommand Reference

### Core & System

| Command | Flags | Purpose |
| --- | --- | --- |
| `guard` / `guard shell` / `guard ui` | *(global flags)* | Launch the interactive Guard CLI shell with hero banner and slash controls. |
| `guard version` | *(global flags)* | Show Guard CLI name, version, Python version, and entrypoints. |
| `guard doctor` | *(global flags)* | Offline check for OS, Python, Git, Docker, Node, Ollama, and free disk space. |
| `guard status` | *(global flags)* | Query `/api/v1/health`; with `--token`, also shows dashboard, self-health, host budget, and Docker status. |
| `guard providers` | *(global flags)* | Show free-tier AI providers (`gemini`, `groq`, `openrouter`, `cloudflare`) and eligibility. |
| `guard audit` | `--limit <n>` *(default: 20)* | List recent redacted audit trail events. |

### Projects (`guard projects`)

| Subcommand | Flags | Purpose |
| --- | --- | --- |
| `guard projects list` | *(global flags)* | List registered workspaces (`ID`, `NAME`, `STATUS`, `STACK`, `PATH`). |
| `guard projects show` | `--project-id <id>` *(req)* | Show full project dashboard and controls summary. |
| `guard projects register` | `--path <dir>` *(req)*, `--name <str>` | Register a local project folder with Guardian. |
| `guard projects discover` | `--project-id <id>` *(req)* | Run read-only stack, manifest, venv, and Git discovery. |
| `guard projects check` | `--project-id <id>` *(req)*, `--no-force` | Trigger monitoring & whole-codebase static analysis check (`--no-force` respects sleep schedule). |

### Monitoring (`guard monitor` / `guard observations`)

| Subcommand | Flags | Purpose |
| --- | --- | --- |
| `guard monitor resources` | `--project-id <id>` *(req)* | List monitored resource probe statuses (`code_health`, `dependency_health`, `security_health`, etc.). |
| `guard monitor observations` | `--project-id <id>` *(req)*, `--limit <n>` *(default: 20)* | List recent redacted observations for a project. |
| `guard monitor traces` | `--project-id <id>` *(req)*, `--limit <n>` *(default: 15)* | List recent local OTLP trace waterfalls. |
| `guard observations` | `--project-id <id>` *(req)*, `--limit <n>` *(default: 20)* | Shortcut alias for `guard monitor observations`. |

### Incidents & Diagnosis (`guard incidents`)

| Subcommand | Flags | Purpose |
| --- | --- | --- |
| `guard incidents list` *(or `guard incidents`)* | `--project-id <id>`, `--status <str>`, `--limit <n>` *(default: 25)* | List correlated incidents across all projects or for one project. |
| `guard incidents show` | `--incident-id <id>` *(req)* | Show incident metadata and linked redacted evidence. |
| `guard incidents timeline` | `--incident-id <id>` *(req)* | Show incident diagnosis and chronological timeline. |
| `guard incidents analyze` | `--incident-id <id>` *(req)*, `--refresh` | Run deterministic + AI incident diagnosis (`--refresh` forces recompute). |
| `guard incidents orchestrate` | `--incident-id <id>` *(req)* | Run 4-role multi-agent repair synthesis. |

### Sandbox & Verification (`guard sandbox`)

| Subcommand | Flags | Purpose |
| --- | --- | --- |
| `guard sandbox docker` | *(global flags)* | Inspect Docker CLI, daemon engine readiness, and internal network. |
| `guard sandbox prepare` | `--project-id <id>` *(req)* | Prepare cached per-project Docker sandbox image. |
| `guard sandbox smoke` | `--project-id <id>` *(req)* | Execute an isolated container smoke probe. |
| `guard sandbox verify` | `--project-id <id>` *(req)*, `--command <cmd>` | Run an allowlisted verification command inside the sandbox. |
| `guard sandbox runs` | `--project-id <id>` *(req)*, `--limit <n>` *(default: 20)* | List verification run history with pass/fail counts. |

### Repairs & Recovery (`guard repairs`)

| Subcommand | Flags | Purpose |
| --- | --- | --- |
| `guard repairs list` | `--project-id <id>` *(req)* | List candidate and applied repair plans for a project. |
| `guard repairs show` | `--repair-id <id>` *(req)* | Inspect patch diff, exact SHA-256 hash, verification status, and recovery points. |
| `guard repairs approve` | `--repair-id <id>` *(req)*, `--sha256 <64-hex>` *(req)*, `--mode {snapshot-only,surgical-commit,repair-branch}`, `--reason <str>` | Approve and apply a hash-bound patch locally (creates a pre-apply recovery point). |
| `guard repairs reject` | `--repair-id <id>` *(req)*, `--reason <str>` | Reject a candidate repair package. |
| `guard repairs rollback` | `--repair-id <id>` *(req)*, `--reason <str>` | 1-click Undo restoring the exact pre-apply workspace snapshot. |

### Git Version Control & History (`guard git`)

| Subcommand | Flags | Purpose |
| --- | --- | --- |
| `guard git status` | `--project-id <id>` *(req)* | Show branch, HEAD commit, tags, dirty state, and per-file `+ins / -del` table. |
| `guard git commits` | `--project-id <id>` *(req)*, `--limit <n>` *(default: 25)* | List commit history with author, changed file count, `+ins / -del`, and message. |
| `guard git diff` | `--project-id <id>` *(req)*, `--file <rel-path>`, `--commit <sha>` | Inspect secret-redacted unified diff for a file, working tree, or commit (`.env*` diffs are hidden). |

### IDE & MCP Integration (`guard mcp`)

| Subcommand | Flags | Purpose |
| --- | --- | --- |
| `guard mcp status` | *(global flags)* | Show the 9 read-only MCP tools, supported IDE clients, and per-project opt-in status. |
| `guard mcp clients` | *(global flags)* | List supported IDEs (`vscode`, `cursor`, `antigravity`, `claude-code`, `opencode`) and config file paths. |
| `guard mcp config` | `--client {vscode,cursor,antigravity,claude-code,opencode}` *(default: `vscode`)*, `--project-id <id>` | Generate secret-free JSON config. Omit `--project-id` for **Common (multi-project)** mode; pass `--project-id` to lock to one project. |

### Command Wrapping & Local Backup

| Command | Flags | Purpose |
| --- | --- | --- |
| `guard run` | `--project-id <id>`, `-- <cmd...>` | Execute a local command (`shell=False`), capture exit code and secret-redacted output tail, and optionally report to Guardian. |
| `guard backup` | `--data-dir <dir>` *(req)*, `--output <file.zip>` *(req)* | Back up local SQLite DB, logs, and diagnostics with SHA-256 manifest (secret-named files excluded). |
| `guard restore` | `--archive <file.zip>` *(req)*, `--data-dir <dir>` *(req)*, `--overwrite` | Safely restore backup archive (blocks Zip path traversal; creates `.pre-restore.bak` on overwrite). |

---

## 5. Common Usage Examples

```powershell
# Launch interactive Guard shell
guard

# Offline environment check (JSON)
guard --json doctor

# Check live desktop sidecar health
guard --base-url http://127.0.0.1:52641 status

# List projects and run an immediate scan
$env:GUARDIAN_API_BASE_URL = "http://127.0.0.1:52641"
$env:GUARDIAN_API_AUTH_TOKEN = "<token>"
guard projects list
guard projects check --project-id <project_id>

# Inspect Git changes, commit history, and a single file diff
guard git status --project-id <project_id>
guard git commits --project-id <project_id> --limit 10
guard git diff --project-id <project_id> --file app.py

# Generate Common MCP config for Antigravity IDE (works across all opted-in projects)
guard mcp config --client antigravity

# Wrap a test run and redact secrets from its output
guard run -- python -m pytest -q

# Back up local Guardian data
guard backup --data-dir "$env:LOCALAPPDATA\GuardianAI" --output D:\Backups\guardian.zip
```
