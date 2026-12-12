# Guardian AI Windows Solo-Developer Installer

Builds a self-contained single-download Windows desktop package (`Guardian AI_0.1.0_x64-setup.exe` and `.msi`) containing:
- `guardian-desktop.exe` (Tauri 2 desktop UI + Windows tray + keyboard shortcuts)
- `guardian-backend.exe` (Always-on local FastAPI + SQLite/Alembic + monitoring/sandbox sidecar)
- `guardian.exe` (`guardian` CLI with `doctor`, `status`, `incidents`, `run`, `backup`, `restore`)
- `guardian-mcp.exe` (Opt-in local `stdio` MCP server)

## Clean Windows Install, Backup & Restore Checklist

1. **Clean install:** Run the signed/checksum-verified `Guardian AI` NSIS installer (`currentUser` mode requires no admin rights and keeps app binaries separate from `%LOCALAPPDATA%\GuardianAI`).
2. **First launch:** Confirm Common Dashboard opens cleanly in AI-free mode (`₹0` policy enforced) and sidecar binds strictly to `127.0.0.1:<ephemeral-port>`.
3. **Backup DB + artifacts:** Run `.\scripts\database\backup.ps1` (or `guardian backup --data-dir ... --output ...`) and confirm `manifest.json`, `database/guardian.sqlite3`, `logs/`, and `diagnostics/` exist inside the ZIP with valid SHA-256 entries.
4. **Restore verification:** Move or restore archive into a fresh data directory via `.\scripts\database\restore.ps1 -ArchiveZip <zip> -DataDir <new-dir>` (or `-Overwrite` to verify `.pre-restore.bak` snapshot safety).
5. **Pre-upgrade safety:** Always run `.\scripts\database\backup.ps1` prior to upgrading installers so SQLite schema migrations (`alembic upgrade head`) can revert cleanly if needed.
