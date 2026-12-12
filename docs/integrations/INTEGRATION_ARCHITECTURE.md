# Integration Architecture

## Strategy

Guardian AI is a **standalone, IDE-independent** local application. Integrations exist purely as **opt-in bridges** for a solo developer's existing tools:

1. **`guardian` CLI** (`status`, `incidents`, `run -- <cmd>`, `doctor`, `backup`) — fast terminal control and command exit-code/output capture without requiring log files.
2. **Opt-In Local MCP Server (`guardian-mcp` over `stdio`)** — **disabled by default** per project (`off` until enabled by the user). When enabled, any IDE or coding agent (VS Code, Cursor, Antigravity, Claude Code, Windsurf, OpenCode) can connect to read runtime health, incidents, evidence, and diagnosis for the matching active project.
3. **Optional Loopback `OTLP` Receiver (`127.0.0.1`)** — ingests standard OpenTelemetry traces/logs from apps that already emit OTel, **avoiding any proprietary Guardian app SDK**.

## Trust model & GitHub boundary

- External IDEs and coding agents are **untrusted clients**. They cannot enable monitoring on ungranted folders, modify `Monitoring Only` vs `Fix in Sandbox` policies, run arbitrary shell commands, or bypass human approval.
- **Local Git Only by Default:** Guardian uses local Git CLI (`shell=False`) for discovery and local versioning. Host SSH keys and GitHub tokens are **never** mounted inside sandboxes, and autonomous `git push` or remote PR merges are **blocked**. *(Any future read-only GitHub Actions/Issue reader would be strictly opt-in outside the sandbox.)*

## Opt-In MCP tool candidates (Read-Only & Policy-Scoped)

All tools verify that the requested project has **IDE MCP Access** enabled and scope results to the configured MCP checkboxes (`Health`, `Incidents`, `Evidence`, `Diagnosis`, `Pending Diffs`):

- `guardian.get_project_health`
- `guardian.get_active_incidents`
- `guardian.get_incident_details`
- `guardian.get_incident_evidence`
- `guardian.inspect_git_changes`
- `guardian.get_diagnosis`
- `guardian.get_proposed_fixes`
- `guardian.get_test_results`
- `guardian.get_recovery_status`

## Security requirements

- Explicitly enumerate tools, per-project enablement, and scope checkboxes.
- Validate all arguments with typed schemas and enforce per-client rate limits.
- Log every MCP invocation in `audit_events`.
- Never expose unrestricted shell execution or silent file edits.
- Provide a **1-click "Copy/Generate IDE MCP Config"** helper inside Guardian Desktop (no custom IDE extensions needed for v1).
