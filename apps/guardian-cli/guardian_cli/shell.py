"""Interactive Codex/OpenCode-style REPL shell for Guard CLI."""

from __future__ import annotations

import os
import shlex
import sys
from collections.abc import Callable
from pathlib import Path

import httpx

from guardian_cli.config.settings import CliConnectionConfig, resolve_cli_connection
from guardian_cli.errors import GuardianCliError
from guardian_cli.output.formatters import format_hero_banner, paint_prompt

_SLASH_HELP = """\
Interactive Slash Controls:
  /help                         Show this quick reference
  /status                       Check backend health, host budget, Docker & summary
  /doctor                       Inspect Python, Git, Docker, Node, Ollama & disk
  /projects                     List registered workspaces
  /incidents [project_id]       List correlated incidents
  /git <project_id>             Inspect working-tree file changes & commit history
  /mcp                          Inspect Common & project-wise IDE MCP status
  /connect <url> [token]        Switch loopback backend URL (and optional token)
  /clear                        Clear terminal & redraw Guard banner
  /exit | /quit                 Leave Guard interactive shell

Tip: You can also type any Guard command directly (e.g. `git commits --project-id <id>`
or `mcp config --client antigravity`)."""


def _probe_backend_online(base_url: str) -> bool:
    try:
        with httpx.Client(base_url=base_url, timeout=1.5) as client:
            res = client.get("/api/v1/health")
            return res.status_code == 200
    except httpx.HTTPError:
        return False


def _split_input_tokens(raw_line: str) -> list[str]:
    try:
        tokens = shlex.split(raw_line, posix=False)
    except ValueError as exc:
        raise GuardianCliError(f"Could not parse command: {exc}") from exc
    cleaned: list[str] = []
    for tok in tokens:
        if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in {'"', "'"}:
            cleaned.append(tok[1:-1])
        else:
            cleaned.append(tok)
    return cleaned


def _translate_slash_command(tokens: list[str]) -> list[str] | None:
    cmd = tokens[0].lower()
    rest = tokens[1:]
    if cmd == "/status":
        return ["status", *rest]
    if cmd == "/doctor":
        return ["doctor", *rest]
    if cmd == "/projects":
        return ["projects", "list", *rest]
    if cmd == "/incidents":
        if rest and not rest[0].startswith("-"):
            return ["incidents", "list", "--project-id", rest[0], *rest[1:]]
        return ["incidents", "list", *rest]
    if cmd == "/git":
        if not rest:
            raise GuardianCliError("Usage: /git <project_id>")
        return ["git", "status", "--project-id", rest[0], *rest[1:]]
    if cmd == "/mcp":
        return ["mcp", "status", *rest]
    if cmd == "/providers":
        return ["providers", *rest]
    if cmd == "/audit":
        return ["audit", *rest]
    if cmd == "/version":
        return ["version", *rest]
    return None


def _draw_header(conn: CliConnectionConfig) -> None:
    online = _probe_backend_online(conn.base_url)
    sys.stdout.write(
        format_hero_banner(
            base_url=conn.base_url,
            connected=online,
            has_token=bool(conn.auth_token),
            cwd=str(Path.cwd()),
        )
        + "\n\n"
    )


def run_interactive_shell(
    *,
    dispatch_fn: Callable[[list[str]], int],
    base_url: str | None = None,
    token: str | None = None,
) -> int:
    """Launch the interactive Guard CLI shell with slash controls."""
    conn = resolve_cli_connection(base_url=base_url, token=token)
    _draw_header(conn)
    prompt = paint_prompt("guard > ")

    while True:
        try:
            raw_line = input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            sys.stdout.write("\nGoodbye from Guard CLI.\n")
            return 0

        if not raw_line:
            continue

        try:
            tokens = _split_input_tokens(raw_line)
        except GuardianCliError as exc:
            sys.stderr.write(f"Error: {exc}\n")
            continue

        first = tokens[0].lower()
        if first in {"/exit", "/quit", "exit", "quit"}:
            sys.stdout.write("Goodbye from Guard CLI.\n")
            return 0
        if first in {"/help", "help", "?"}:
            sys.stdout.write(_SLASH_HELP + "\n\n")
            continue
        if first == "/clear":
            if os.name == "nt":
                sys.stdout.write("\033[2J\033[H")
            else:
                sys.stdout.write("\033[2J\033[H")
            sys.stdout.flush()
            _draw_header(conn)
            continue
        if first == "/connect":
            if len(tokens) < 2:
                sys.stderr.write("Usage: /connect <http://127.0.0.1:PORT> [token]\n")
                continue
            new_url = tokens[1]
            new_token = tokens[2] if len(tokens) >= 3 else conn.auth_token
            try:
                conn = resolve_cli_connection(base_url=new_url, token=new_token)
                online = _probe_backend_online(conn.base_url)
                state_txt = "ONLINE" if online else "UNREACHABLE"
                sys.stdout.write(f"Connected target set to {conn.base_url} [{state_txt}]\n")
            except GuardianCliError as exc:
                sys.stderr.write(f"Error: {exc}\n")
            continue

        try:
            if first.startswith("/"):
                translated = _translate_slash_command(tokens)
                if translated is None:
                    sys.stderr.write(
                        f"Unknown control '{tokens[0]}'. Type /help for available controls.\n"
                    )
                    continue
                exec_args = translated
            else:
                exec_args = tokens
        except GuardianCliError as exc:
            sys.stderr.write(f"Error: {exc}\n")
            continue

        forwarded = ["--no-banner", "--base-url", conn.base_url]
        if conn.auth_token:
            forwarded.extend(["--token", conn.auth_token])
        forwarded.extend(exec_args)
        try:
            dispatch_fn(forwarded)
        except SystemExit:
            # Keep the interactive session alive when argparse reports usage/help inside REPL.
            continue
        sys.stdout.write("\n")
