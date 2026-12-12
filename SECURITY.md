# Security

## Threat model

Assets:
- Developer source code, uncommitted WIP, and local Git history.
- API credentials, `.env` files, SSH keys, and GitHub tokens.
- Local databases, services, and host Windows OS.
- Guardian SQLite database, evidence artifacts, and audit history.

Threat actors/risks:
- Malicious repository content, lockfile install scripts, or prompt injection in logs/READMEs.
- Compromised or overly curious external IDE/coding agents via MCP.
- Incorrect or destructive AI-generated patches.
- Sandbox escape, symlink traversal, or over-broad host mounts.
- Unauthenticated local loopback API abuse by another local process.
- Paid AI billing accidents or secret leakage into logs/errors/prompts.

## Security principles

- Least privilege and deny by default (`MCP` off by default, `AI` opt-in, `network=none` in sandbox).
- Explicit project root path confinement and symlink-escape rejection.
- Separate Desktop UI, Background Orchestrator, Sandbox Execution, and Host Git/Recovery privileges.
- Centralized secret redaction (`guardian/core/redaction.py`) in logs, API error envelopes, and AI contexts (`Phase 0` active).
- Loopback-only binding (`127.0.0.1` / `localhost`) enforced at config validation (`Phase 0` active), plus per-launch token authentication (`Phase 1` / `VAL-001`).
- Fail-closed `₹0` free-only AI guard (`paid_providers_allowed=False`, `Phase 0` active).
- Never mount host credentials, SSH keys, or GitHub tokens into sandboxes; never run autonomous `git push`.
- Mandatory explicit human approval bound to exact SHA-256 patch hash before modifying the real project.

## Local API / IPC & CSP

- Frontend enforces a loopback-only base URL (`resolveLoopbackBaseUrl`) and strict Content Security Policy (`index.html`, `Phase 0` active).
- Per-launch random bearer token + `Host`/origin validation between Tauri and the Python sidecar (`Phase 1` / `VAL-001`).

## Secrets

- Store provider API keys exclusively in Windows Credential Manager / OS secure storage (Phase 4).
- Never store secrets in source code, `.env.example`, frontend bundles, SQLite evidence, logs, or patch artifacts.

## Security testing

Test path traversal, symlink handling, command injection, prompt injection in logs, local API spoofing, secret redaction across logs/errors, credential absence inside sandboxes, sandbox escape attempts (`VAL-003`), opt-in MCP scope bypass, and approval artifact hash substitution.
