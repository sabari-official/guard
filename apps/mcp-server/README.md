# Guardian MCP Server (`apps/mcp-server`)

Implemented & verified in **Phase 9 (`GUA-016`, `VAL-006`)**. Opt-in, read-only local MCP `stdio` server (`guardian-mcp`) forwarding JSON-RPC 2.0 `tools/list`, `tools/call`, `resources/list`, and `resources/read` requests through Guardian's policy-enforced, audited `/api/v1/integrations/mcp/invoke` gateway.

- Default per-project access: **disabled** until explicitly opted in under Project Controls.
- Scopes: `health`, `incidents`, `evidence`, `diagnosis`, `pending_diffs`.
- Rate limiting & audit trail: sliding-window per-(project, client) rate limiter + full `audit_events` logging.
