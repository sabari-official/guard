# Sandbox Design

**Status: Critical validation gate (`VAL-003`). Docker/WSL is a candidate, not yet proven as a security boundary for Guardian.**

## Objectives

Give Guardian broad freedom **inside** an isolated environment to edit code, build, seed test DBs, and run full test/E2E suites—while guaranteeing **zero disturbance** to the main project core and **zero exposure** of host files, credentials, or internet.

## Isolation layers

1. **Separate Git Worktree:** Candidate changes live in an isolated worktree; the original project directory is never edited during experiments (`SEC-001`).
2. **Cached Per-Project Sandbox Image:** Build one reusable project container image once (refreshed only when dependency lockfiles change) so ephemeral `--rm` sandbox runs start in seconds rather than reinstalling packages every crash.
3. **Explicit Allowlist Mounts:** Mount only the isolated worktree (and optional read-only dependency cache); never mount host user profiles, SSH keys, `.env` secrets, or Docker socket.
4. **Network Isolation:**
   - Default: `--network=none` (zero network access).
   - Optional (when DB/Redis needed): `--internal` container-only test network connecting the sandbox to ephemeral test Postgres/Redis containers with seeded test data—still **zero internet and zero host LAN access**.
5. **Non-Privileged Execution & Hardened Capabilities:** Non-root user, `--cap-drop=ALL`, read-only rootfs where supported, and no privileged containers.
6. **Resource, Blast-Radius & Time Ceilings:** Single low-priority sandbox queue (`max 1` concurrent job), CPU/RAM/PID/disk/timeout limits, plus max changed files/lines blast-radius guard and battery/RAM pause triggers.
7. **Output Capture & Secret Redaction:** Bounded stdout/stderr artifact capture passed through `redaction.py`.
8. **Silent Background 3-Way Auto-Rebase:** If the developer edits the real project while a candidate patch is waiting for approval, Guardian refreshes a clean isolated worktree, attempts a 3-way rebase, and re-runs verification automatically (marking conflicts cleanly if manual resolution is needed).

## Job contract

- **Input:** Project snapshot, allowlisted verification command(s), verification depth (`failing test` / `module` / `full suite` / optional headless E2E), cached image ID, resource budget, network profile (`none` / `internal`), timeout, and blast-radius limits.
- **Output:** Exit code, stdout/stderr artifact references, passed/failed/skipped tests (+ reasons), duration, resource use, patch SHA-256 hash, and sandbox status.

## Prohibited by default

- Privileged containers or Docker socket mounts.
- Host root/home mounts, SSH keys, GitHub tokens, or real `.env` secrets.
- Internet access during untrusted test/code execution.
- Unbounded concurrent sandboxes or unbounded process spawning.

## Validation gates (`VAL-003`)

- Measure cached-image launch speed and resource limits on Windows/WSL2.
- Test path-traversal and symlink escapes.
- Test network denial (`--network=none` and `--internal` internet block).
- Verify cleanup after crash/timeout and zero credential visibility.

Do not enable untrusted sandbox execution until `VAL-003` passes.
