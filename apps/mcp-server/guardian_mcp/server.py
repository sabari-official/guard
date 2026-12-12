"""Stdio JSON-RPC 2.0 MCP server forwarding policy-enforced read-only calls to Guardian API."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from typing import TextIO, cast

import httpx

from guardian_mcp.permissions.guard import validate_tool_call_envelope
from guardian_mcp.resources.provider import list_resources, resolve_resource_to_tool
from guardian_mcp.schemas.protocol import (
    McpConnectionConfig,
    McpServerError,
    resolve_mcp_connection,
)
from guardian_mcp.tools.catalog import MCP_TOOLS

_PROTOCOL_VERSION = "2024-11-05"


def _jsonrpc_result(req_id: object, result: object) -> dict[str, object]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _jsonrpc_error(req_id: object, code: int, message: str) -> dict[str, object]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


class GuardianBackendInvoker:
    """Thin loopback HTTP adapter invoking /api/v1/integrations/mcp/invoke."""

    def __init__(
        self,
        config: McpConnectionConfig,
        *,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._config = config
        self._client = http_client

    def invoke(
        self,
        *,
        project_id: str,
        tool_name: str,
        arguments: dict[str, object],
    ) -> dict[str, object]:
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self._config.auth_token:
            headers["Authorization"] = f"Bearer {self._config.auth_token}"
        body: dict[str, object] = {
            "project_id": project_id,
            "tool_name": tool_name,
            "arguments": arguments,
            "client_id": self._config.client_id,
        }

        if self._client is not None:
            resp = self._client.post(
                f"{self._config.base_url}/api/v1/integrations/mcp/invoke",
                headers=headers,
                json=body,
            )
        else:
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(
                    f"{self._config.base_url}/api/v1/integrations/mcp/invoke",
                    headers=headers,
                    json=body,
                )

        if resp.status_code >= 400:
            try:
                err_data = cast(dict[str, object], resp.json())
                msg = str(err_data.get("message") or resp.text)
            except Exception:
                msg = resp.text
            raise McpServerError(f"Guardian policy denied or failed ({resp.status_code}): {msg}")

        return cast(dict[str, object], resp.json())


class StdioMcpServer:
    """Newline-delimited JSON-RPC 2.0 MCP server over stdin/stdout."""

    def __init__(
        self,
        config: McpConnectionConfig,
        *,
        invoker: Callable[[str, str, dict[str, object]], dict[str, object]] | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._config = config
        if invoker is not None:
            self._invoke_fn = invoker
        else:
            backend = GuardianBackendInvoker(config, http_client=http_client)
            self._invoke_fn = lambda pid, name, args: backend.invoke(
                project_id=pid,
                tool_name=name,
                arguments=args,
            )

    def handle_message(self, raw_line: str) -> dict[str, object] | None:
        line = raw_line.strip()
        if not line:
            return None
        try:
            msg = cast(dict[str, object], json.loads(line))
        except json.JSONDecodeError as exc:
            return _jsonrpc_error(None, -32700, f"Parse error: {exc}")

        req_id = msg.get("id")
        method = str(msg.get("method") or "")
        params = cast(dict[str, object], msg.get("params") or {})

        if method == "notifications/initialized":
            return None

        if method == "initialize":
            return _jsonrpc_result(
                req_id,
                {
                    "protocolVersion": _PROTOCOL_VERSION,
                    "capabilities": {"tools": {}, "resources": {}},
                    "serverInfo": {"name": "guardian-mcp", "version": "0.1.0"},
                },
            )

        if method == "ping":
            return _jsonrpc_result(req_id, {})

        if method == "tools/list":
            return _jsonrpc_result(req_id, {"tools": MCP_TOOLS})

        if method == "tools/call":
            tool_name = str(params.get("name") or "")
            raw_args = params.get("arguments")
            args_dict = cast(dict[str, object], raw_args) if isinstance(raw_args, dict) else {}
            try:
                pid, cleaned_args = validate_tool_call_envelope(
                    tool_name=tool_name,
                    arguments=args_dict,
                    default_project_id=self._config.default_project_id,
                )
                result = self._invoke_fn(pid, tool_name, cleaned_args)
                return _jsonrpc_result(
                    req_id,
                    {
                        "content": [{"type": "text", "text": json.dumps(result, indent=2)}],
                        "isError": False,
                    },
                )
            except McpServerError as exc:
                return _jsonrpc_result(
                    req_id,
                    {
                        "content": [{"type": "text", "text": str(exc)}],
                        "isError": True,
                    },
                )

        if method == "resources/list":
            return _jsonrpc_result(
                req_id,
                {"resources": list_resources(self._config.default_project_id)},
            )

        if method == "resources/read":
            uri = str(params.get("uri") or "")
            try:
                pid, tool_name = resolve_resource_to_tool(uri)
                result = self._invoke_fn(pid, tool_name, {})
                return _jsonrpc_result(
                    req_id,
                    {
                        "contents": [
                            {
                                "uri": uri,
                                "mimeType": "application/json",
                                "text": json.dumps(result, indent=2),
                            }
                        ]
                    },
                )
            except McpServerError as exc:
                return _jsonrpc_error(req_id, -32602, str(exc))

        return _jsonrpc_error(req_id, -32601, f"Method '{method}' not found.")

    def serve_streams(self, stdin: TextIO, stdout: TextIO) -> None:
        for line in stdin:
            response = self.handle_message(line)
            if response is not None:
                stdout.write(json.dumps(response) + "\n")
                stdout.flush()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="guardian-mcp")
    parser.add_argument("--project-id", default=None)
    parser.add_argument("--base-url", default=None)
    parser.add_argument("--client-id", default=None)
    args = parser.parse_args(argv)

    config = resolve_mcp_connection(
        base_url=args.base_url,
        project_id=args.project_id,
        client_id=args.client_id,
    )
    server = StdioMcpServer(config)
    server.serve_streams(sys.stdin, sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
