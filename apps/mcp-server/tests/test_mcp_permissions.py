"""Unit and protocol tests for guardian-mcp stdio server permissions & loopback rules."""

from __future__ import annotations

import json
from io import StringIO

import pytest
from guardian_mcp.schemas.protocol import McpServerError, resolve_mcp_connection
from guardian_mcp.server import StdioMcpServer


def test_loopback_enforced_for_mcp_connection() -> None:
    cfg = resolve_mcp_connection(
        base_url="http://127.0.0.1:8765",
        token="tok-123",
        project_id="proj-1",
    )
    assert cfg.base_url == "http://127.0.0.1:8765"
    assert cfg.default_project_id == "proj-1"

    with pytest.raises(McpServerError):
        resolve_mcp_connection(base_url="https://remote.example.com")


def test_stdio_protocol_allows_enumerated_tools_and_blocks_mutations() -> None:
    cfg = resolve_mcp_connection(base_url="http://localhost:8765", project_id="proj-1")
    called: list[tuple[str, str, dict[str, object]]] = []

    def _fake_invoker(pid: str, name: str, args: dict[str, object]) -> dict[str, object]:
        called.append((pid, name, args))
        return {"tool_name": name, "project_id": pid, "data": {"ok": True}}

    server = StdioMcpServer(cfg, invoker=_fake_invoker)

    init_resp = server.handle_message(
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    )
    assert init_resp is not None
    assert init_resp["result"]["serverInfo"]["name"] == "guardian-mcp"  # type: ignore[index]

    # Notification produces no response.
    assert (
        server.handle_message(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        is None
    )

    tools_resp = server.handle_message(
        json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    )
    assert tools_resp is not None
    tool_names = {t["name"] for t in tools_resp["result"]["tools"]}  # type: ignore[index]
    assert "guardian.get_project_health" in tool_names
    assert len(tool_names) == 9

    # Unlisted / shell / mutation tool blocked cleanly with isError=True before backend call.
    denied = server.handle_message(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "guardian.run_arbitrary_shell", "arguments": {}},
            }
        )
    )
    assert denied is not None
    assert denied["result"]["isError"] is True  # type: ignore[index]
    assert len(called) == 0

    # Valid read-only tool invokes gateway with explicit project_id.
    ok_call = server.handle_message(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "guardian.get_active_incidents", "arguments": {"limit": 5}},
            }
        )
    )
    assert ok_call is not None
    assert ok_call["result"]["isError"] is False  # type: ignore[index]
    assert called == [("proj-1", "guardian.get_active_incidents", {"limit": 5})]

    # Stream mode writes newline-delimited JSON-RPC responses.
    stdin = StringIO(json.dumps({"jsonrpc": "2.0", "id": 5, "method": "ping"}) + "\n")
    stdout = StringIO()
    server.serve_streams(stdin, stdout)
    assert json.loads(stdout.getvalue().strip())["id"] == 5
