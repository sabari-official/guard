# Deployment

## Target platform & deliverable

**Single local Windows download** (`Guardian-Setup.exe` / `.msi` or portable `.zip`) for solo developers—containing no cloud backend or team control plane:
- **Guardian Desktop + System Tray** (`Tauri 2` + React/TypeScript/Vite)
- **Bundled Always-On Python Backend Sidecar** (`FastAPI` + `SQLite` + `psutil`/`watchdog`)
- **`guardian` CLI** (optional PATH integration)
- **`guardian-mcp`** local `stdio` MCP server binary/entrypoint

## Always-on & background lifecycle

- Configurable **Start with Windows** toggle and minimize-to-tray behavior so background monitoring continues cleanly when the desktop window is closed.
- Define startup readiness probe, graceful shutdown, crash-restart backoff, and low-priority/battery-aware sandbox scheduling (`VAL-001`, `VAL-002`).
- Keep application binaries separate from user data, SQLite DB, logs, and artifacts (`platformdirs` OS-standard locations or user-selected path—never hardcoded machine paths).
- Keep build/sandbox caches mindful of drive capacity (e.g., configurable artifact/cache directory on `D:` when `C:` is constrained).

## Configuration & secrets

- Validated non-secret settings via `GuardianSettings` (`GUARDIAN_*` prefix, `.env.example` template).
- Secrets stored strictly in Windows Credential Manager / OS secure storage (never in repo or logs).

## Upgrade, backup & restore

- Version application and SQLite schema via Alembic migrations.
- Automatically back up SQLite database and referenced artifacts before schema upgrades.
- Provide `guardian backup` / UI export/restore so a solo developer can move Guardian history cleanly between machines.

## Operational caution

Reconfirm Windows 10/11 security support/ESU coverage and pass `VAL-003` sandbox containment tests before enabling untrusted code execution inside sandboxes.
