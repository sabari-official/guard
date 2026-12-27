# Guardian AI — Product Truth

## What it is

Guardian AI is a solo-developer, 100% local Windows companion for software reliability. It runs standalone in the background, observes explicitly registered projects, detects failures deterministically, assembles redacted evidence, verifies candidate fixes inside an isolated sandbox, and applies a change to the real project only after explicit human approval bound to the exact patch hash.

## Who it is for

Individual solo developers running local projects on Windows. No teams, organizations, accounts, or cloud control plane.

## Jobs the product does

1. Watch registered projects for crashes, log errors, port conflicts, health failures, and config/Git drift.
2. Turn raw signals into correlated incidents with an immutable, timestamped evidence ledger.
3. Diagnose deterministically first; optionally use free-only AI when the project permits it.
4. Prepare and verify a candidate patch in an isolated sandbox, never in the project workspace.
5. Require human approval bound to patch hash and workspace fingerprint before applying.
6. Create a byte-for-byte recovery point, apply the patch, verify health, and versionize locally.
7. Let the developer undo or roll back with one action.
8. Offer opt-in, read-only MCP access to live status and evidence for any IDE.

## Operating modes

- Monitoring Only: observe and record, no AI, no repair.
- AI Diagnosis: observe and interpret with free-only providers.
- Fix in Sandbox: prepare and verify candidate patches in an isolated sandbox.
- Allow Safe Process Restart: explicit per-project permission.
- Human approval is always required before a real project is modified.

## Non-negotiable constraints

- Local-only storage and execution. No cloud account and no organization scope.
- Free AI only. Paid routes are rejected at configuration level.
- No unrestricted shell execution.
- No host credentials or broad host paths inside sandboxes.
- No autonomous `git push`.
- Monitoring, evidence, and rollback must work with zero AI.
- High and unknown risk changes are recommendations only.

## Surfaces

- Desktop application (Tauri 2) with a common dashboard and per-project workspaces.
- Local background engine (FastAPI sidecar, SQLite).
- `guardian` CLI.
- Opt-in `guardian-mcp` stdio server.

## Visual task

Operate surface. The interface is a control instrument for a developer who leaves it running all day. Success means: the user can tell at a glance what needs attention, why it is safe, and what the next action is, without the interface competing with the work.
