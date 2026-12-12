# IDE & Coding Agent Compatibility (`VAL-006`)

Supported local MCP clients (`stdio` transport via `guardian-mcp`):

| Client | Target Config File | Notes |
|---|---|---|
| VS Code | `.vscode/mcp.json` | Uses `"servers"` key (`type: stdio` / command + args) |
| Cursor | `.cursor/mcp.json` | Uses `"mcpServers"` key |
| Antigravity IDE | `~/.gemini/antigravity/mcp_config.json` | Uses `"mcpServers"` key |
| Claude Code | `.mcp.json` | Uses `"mcpServers"` key |
| OpenCode | `opencode.json` | Uses `"mcpServers"` key |

All IDE clients are read-only and disabled per project until explicitly opted in under **Project Controls -> IDE MCP**.
