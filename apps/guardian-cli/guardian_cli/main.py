"""Main CLI entrypoint for Guardian AI (`guardian`)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from guardian_cli.commands.backup import create_local_backup, restore_local_backup
from guardian_cli.commands.doctor import run_doctor
from guardian_cli.commands.run_cmd import execute_wrapped_command
from guardian_cli.commands.status import fetch_observations, fetch_status
from guardian_cli.config.settings import resolve_cli_connection
from guardian_cli.errors import GuardianCliError
from guardian_cli.output.formatters import format_output


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="guardian", description="Guardian AI local CLI")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    parser.add_argument("--base-url", default=None, help="Loopback Guardian API URL")
    parser.add_argument("--token", default=None, help="IPC bearer token")

    sub = parser.add_subparsers(dest="subcommand", required=True)
    sub.add_parser("doctor", help="Check local toolchain and disk space")
    sub.add_parser("status", help="Query Guardian runtime health and dashboard summary")

    obs_p = sub.add_parser("incidents", aliases=["observations"], help="List project observations")
    obs_p.add_argument("--project-id", required=True, help="Registered project ID")
    obs_p.add_argument("--limit", type=int, default=20)

    run_p = sub.add_parser("run", help="Wrap a local command and capture exit code/redacted output")
    run_p.add_argument("--project-id", default=None, help="Optional registered project ID")
    run_p.add_argument("command", nargs=argparse.REMAINDER, help="Command to execute")

    bak_p = sub.add_parser("backup", help="Back up local Guardian SQLite DB and artifacts")
    bak_p.add_argument("--data-dir", required=True, type=Path)
    bak_p.add_argument("--output", required=True, type=Path)

    rst_p = sub.add_parser("restore", help="Restore local Guardian SQLite DB and artifacts")
    rst_p.add_argument("--archive", required=True, type=Path)
    rst_p.add_argument("--data-dir", required=True, type=Path)
    rst_p.add_argument("--overwrite", action="store_true", help="Safely overwrite existing DB")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.subcommand == "doctor":
            sys.stdout.write(format_output(run_doctor(), as_json=args.json) + "\n")
            return 0

        if args.subcommand == "status":
            conn = resolve_cli_connection(base_url=args.base_url, token=args.token)
            sys.stdout.write(format_output(fetch_status(conn), as_json=args.json) + "\n")
            return 0

        if args.subcommand in {"incidents", "observations"}:
            conn = resolve_cli_connection(base_url=args.base_url, token=args.token)
            items = fetch_observations(conn, project_id=args.project_id, limit=args.limit)
            sys.stdout.write(format_output(items, as_json=True) + "\n")
            return 0

        if args.subcommand == "run":
            cmd_args = list(args.command)
            if cmd_args and cmd_args[0] == "--":
                cmd_args = cmd_args[1:]
            run_conn = (
                resolve_cli_connection(base_url=args.base_url, token=args.token)
                if args.project_id
                else None
            )
            res = execute_wrapped_command(cmd_args, conn=run_conn, project_id=args.project_id)
            if args.json:
                sys.stdout.write(
                    format_output(
                        {
                            "command": res.command,
                            "exit_code": res.exit_code,
                            "duration_ms": res.duration_ms,
                            "uploaded_to_backend": res.uploaded_to_backend,
                            "output_tail": res.output_tail,
                        },
                        as_json=True,
                    )
                    + "\n"
                )
            elif res.output_tail:
                sys.stdout.write(res.output_tail + "\n")
            return res.exit_code

        if args.subcommand == "backup":
            created = create_local_backup(data_dir=args.data_dir, output_zip=args.output)
            sys.stdout.write(format_output({"backup_zip": str(created)}, as_json=args.json) + "\n")
            return 0

        if args.subcommand == "restore":
            restored = restore_local_backup(
                archive_zip=args.archive,
                target_data_dir=args.data_dir,
                overwrite=bool(args.overwrite),
            )
            sys.stdout.write(
                format_output({"restored_data_dir": str(restored)}, as_json=args.json) + "\n"
            )
            return 0

    except GuardianCliError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
