"""`guardian run -- <cmd...>` safe command wrapper capturing exit code & redacted output."""

from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass

import httpx

from guardian_cli.config.settings import CliConnectionConfig
from guardian_cli.errors import GuardianCliError
from guardian_cli.output.formatters import redact_cli_text


@dataclass(frozen=True, slots=True)
class WrappedCommandResult:
    command: str
    exit_code: int
    duration_ms: int
    output_tail: str
    uploaded_to_backend: bool


def execute_wrapped_command(
    cmd_args: list[str],
    *,
    conn: CliConnectionConfig | None = None,
    project_id: str | None = None,
) -> WrappedCommandResult:
    """Execute a developer-provided command with shell=False and capture redacted output."""
    if not cmd_args:
        raise GuardianCliError("No command provided after `guardian run --`.")

    started = time.perf_counter()
    proc = subprocess.run(  # noqa: S603
        cmd_args,
        capture_output=True,
        text=True,
        shell=False,
        check=False,
    )
    duration_ms = int((time.perf_counter() - started) * 1000)

    combined = "\n".join(part for part in (proc.stdout, proc.stderr) if part).strip()
    redacted_tail = redact_cli_text(combined[-8192:])
    cmd_display = redact_cli_text(" ".join(cmd_args)[:500])

    uploaded = False
    if conn is not None and project_id and conn.auth_token:
        try:
            with httpx.Client(base_url=conn.base_url, timeout=5.0) as client:
                res = client.post(
                    f"/api/v1/projects/{project_id}/monitoring/cli-run",
                    json={
                        "command": cmd_display,
                        "exit_code": proc.returncode,
                        "duration_ms": duration_ms,
                        "output_tail": redacted_tail,
                    },
                    headers={"Authorization": f"Bearer {conn.auth_token}"},
                )
                uploaded = res.status_code in {200, 201}
        except httpx.HTTPError:
            uploaded = False

    return WrappedCommandResult(
        command=cmd_display,
        exit_code=proc.returncode,
        duration_ms=duration_ms,
        output_tail=redacted_tail,
        uploaded_to_backend=uploaded,
    )
