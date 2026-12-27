"""Main CLI entrypoint for Guard (`guard` / `guardian` / `code-guardian`)."""

from __future__ import annotations

import argparse
import platform
import sys
from pathlib import Path
from typing import cast

from guardian_cli.commands.backup import create_local_backup, restore_local_backup
from guardian_cli.commands.doctor import run_doctor
from guardian_cli.commands.run_cmd import execute_wrapped_command
from guardian_cli.commands.status import fetch_observations, fetch_status
from guardian_cli.commands.workspace import (
    analyze_incident,
    approve_repair,
    check_project_now,
    discover_project,
    get_docker_status,
    get_git_diff,
    get_git_overview,
    get_ide_config,
    get_incident_detail,
    get_incident_timeline,
    get_mcp_status,
    get_project_dashboard,
    get_providers_status,
    get_repair_detail,
    list_audit_events,
    list_ide_clients,
    list_incidents,
    list_projects,
    list_repairs,
    list_resources,
    list_traces,
    list_verification_runs,
    orchestrate_incident,
    prepare_sandbox,
    register_project,
    reject_repair,
    rollback_repair,
    run_sandbox_smoke,
    run_sandbox_verify,
)
from guardian_cli.config.settings import CliConnectionConfig, resolve_cli_connection
from guardian_cli.errors import GuardianCliError
from guardian_cli.output.formatters import (
    CLI_APP_NAME,
    CLI_VERSION,
    format_banner,
    format_output,
)
from guardian_cli.shell import run_interactive_shell


def _add_project_subparser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    proj_p = sub.add_parser("projects", help="Manage and inspect monitored workspaces")
    proj_sub = proj_p.add_subparsers(dest="projects_action", required=True)
    proj_sub.add_parser("list", help="List registered projects")

    show_p = proj_sub.add_parser("show", help="Show project dashboard & controls")
    show_p.add_argument("--project-id", required=True)

    reg_p = proj_sub.add_parser("register", help="Register a local workspace folder")
    reg_p.add_argument("--path", required=True, type=Path)
    reg_p.add_argument("--name", default=None)

    disc_p = proj_sub.add_parser("discover", help="Run read-only stack/Git/manifest scan")
    disc_p.add_argument("--project-id", required=True)

    chk_p = proj_sub.add_parser("check", help="Run immediate monitoring & static analysis check")
    chk_p.add_argument("--project-id", required=True)
    chk_p.add_argument("--no-force", action="store_true", help="Respect activity sleep schedule")


def _add_monitor_subparser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    mon_p = sub.add_parser(
        "monitor", help="Inspect monitored resources, observations, and OTLP traces"
    )
    mon_sub = mon_p.add_subparsers(dest="monitor_action", required=True)

    res_p = mon_sub.add_parser("resources", help="List resource probe statuses")
    res_p.add_argument("--project-id", required=True)

    obs_p = mon_sub.add_parser("observations", help="List recent redacted observations")
    obs_p.add_argument("--project-id", required=True)
    obs_p.add_argument("--limit", type=int, default=20)

    tr_p = mon_sub.add_parser("traces", help="List recent local OTLP trace waterfalls")
    tr_p.add_argument("--project-id", required=True)
    tr_p.add_argument("--limit", type=int, default=15)


def _add_incidents_subparser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    inc_p = sub.add_parser("incidents", help="Inspect, diagnose, and orchestrate incidents")
    inc_p.add_argument("--project-id", default=None, help="Shortcut when listing without action")
    inc_p.add_argument("--limit", type=int, default=25)
    inc_sub = inc_p.add_subparsers(dest="incidents_action", required=False)

    lst = inc_sub.add_parser("list", help="List correlated incidents")
    lst.add_argument("--project-id", default=None)
    lst.add_argument("--status", default=None)
    lst.add_argument("--limit", type=int, default=25)

    show = inc_sub.add_parser("show", help="Show incident metadata and evidence")
    show.add_argument("--incident-id", required=True)

    tl = inc_sub.add_parser("timeline", help="Show incident diagnosis & timeline")
    tl.add_argument("--incident-id", required=True)

    ana = inc_sub.add_parser("analyze", help="Run deterministic + AI incident diagnosis")
    ana.add_argument("--incident-id", required=True)
    ana.add_argument("--refresh", action="store_true")

    orch = inc_sub.add_parser("orchestrate", help="Run multi-agent repair synthesis")
    orch.add_argument("--incident-id", required=True)


def _add_sandbox_subparser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    sbx_p = sub.add_parser("sandbox", help="Manage Docker sandbox status, builds, and verification")
    sbx_sub = sbx_p.add_subparsers(dest="sandbox_action", required=True)
    sbx_sub.add_parser("docker", help="Inspect Docker Engine and internal network readiness")

    prep = sbx_sub.add_parser("prepare", help="Prepare cached Docker sandbox image")
    prep.add_argument("--project-id", required=True)

    smoke = sbx_sub.add_parser("smoke", help="Run isolated container smoke probe")
    smoke.add_argument("--project-id", required=True)

    ver = sbx_sub.add_parser("verify", help="Run allowlisted verification command in sandbox")
    ver.add_argument("--project-id", required=True)
    ver.add_argument("--command", default=None)

    runs = sbx_sub.add_parser("runs", help="List sandbox verification run history")
    runs.add_argument("--project-id", required=True)
    runs.add_argument("--limit", type=int, default=20)


def _add_repairs_subparser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    rep_p = sub.add_parser("repairs", help="Review, approve, reject, or roll back patches")
    rep_sub = rep_p.add_subparsers(dest="repairs_action", required=True)

    lst = rep_sub.add_parser("list", help="List repair plans for a project")
    lst.add_argument("--project-id", required=True)

    show = rep_sub.add_parser("show", help="Inspect repair diff, SHA-256 hash, and recovery point")
    show.add_argument("--repair-id", required=True)

    app = rep_sub.add_parser("approve", help="Approve hash-bound repair package locally")
    app.add_argument("--repair-id", required=True)
    app.add_argument("--sha256", required=True, help="Exact 64-char patch SHA-256")
    app.add_argument(
        "--mode",
        choices=["snapshot-only", "surgical-commit", "repair-branch"],
        default=None,
    )
    app.add_argument("--reason", default=None)

    rej = rep_sub.add_parser("reject", help="Reject candidate repair package")
    rej.add_argument("--repair-id", required=True)
    rej.add_argument("--reason", default=None)

    rb = rep_sub.add_parser("rollback", help="1-click undo restoring pre-apply snapshot")
    rb.add_argument("--repair-id", required=True)
    rb.add_argument("--reason", default=None)


def _add_git_subparser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    git_p = sub.add_parser("git", help="Inspect Git file changes, commit history, and diffs")
    git_sub = git_p.add_subparsers(dest="git_action", required=True)

    st = git_sub.add_parser("status", help="List working-tree file changes and branches")
    st.add_argument("--project-id", required=True)

    cm = git_sub.add_parser("commits", help="List project commit history and changed files")
    cm.add_argument("--project-id", required=True)
    cm.add_argument("--limit", type=int, default=25)

    df = git_sub.add_parser("diff", help="Inspect secret-redacted file or commit diff")
    df.add_argument("--project-id", required=True)
    df.add_argument("--file", default=None)
    df.add_argument("--commit", default=None)


def _add_mcp_subparser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    mcp_p = sub.add_parser("mcp", help="Inspect common/project IDE MCP status and generate config")
    mcp_sub = mcp_p.add_subparsers(dest="mcp_action", required=True)
    mcp_sub.add_parser("status", help="Show MCP gateway tools and project opt-in status")
    mcp_sub.add_parser("clients", help="List supported IDE/agent MCP clients")

    cfg = mcp_sub.add_parser(
        "config",
        help="Generate secret-free IDE MCP config (Common if --project-id omitted)",
    )
    cfg.add_argument(
        "--client",
        choices=["vscode", "cursor", "antigravity", "claude-code", "opencode"],
        default="vscode",
    )
    cfg.add_argument("--project-id", default=None, help="Omit for Common multi-project config")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="guard",
        description=f"{CLI_APP_NAME} (v{CLI_VERSION}) — Local-First Software Reliability Companion",
        epilog="Commands can be run as `guard`, `guardian`, or `code-guardian`.",
    )
    parser.add_argument("--version", action="version", version=f"{CLI_APP_NAME} v{CLI_VERSION}")
    parser.add_argument("--json", action="store_true", help="Emit structured JSON output")
    parser.add_argument("--no-banner", action="store_true", help="Suppress Guard ASCII header")
    parser.add_argument("--base-url", default=None, help="Loopback Guardian API URL")
    parser.add_argument("--token", default=None, help="IPC bearer token")

    sub = parser.add_subparsers(dest="subcommand", required=False)
    sub.add_parser("shell", aliases=["ui"], help="Launch interactive Guard CLI control shell")
    sub.add_parser("version", help="Print Guard CLI branding and runtime version")
    sub.add_parser("doctor", help="Check local toolchain and disk space")
    sub.add_parser("status", help="Query Guardian runtime health, budget, Docker, and dashboard")

    _add_project_subparser(sub)
    _add_monitor_subparser(sub)

    obs_p = sub.add_parser("observations", help="List project observations")
    obs_p.add_argument("--project-id", required=True, help="Registered project ID")
    obs_p.add_argument("--limit", type=int, default=20)

    _add_incidents_subparser(sub)
    _add_sandbox_subparser(sub)
    _add_repairs_subparser(sub)
    _add_git_subparser(sub)
    _add_mcp_subparser(sub)

    sub.add_parser("providers", help="Show free AI provider eligibility and tier lock status")
    aud_p = sub.add_parser("audit", help="List recent Guardian audit events")
    aud_p.add_argument("--limit", type=int, default=20)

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


def _print_banner_if_human(args: argparse.Namespace) -> None:
    if not args.json and not args.no_banner:
        sys.stdout.write(format_banner() + "\n")


def _handle_projects(args: argparse.Namespace, conn: CliConnectionConfig) -> str:
    act = args.projects_action
    if act == "list":
        rows = list_projects(conn)
        return format_output(
            rows,
            as_json=args.json,
            title=f"Registered Projects ({len(rows)})",
            columns=[
                ("id", "ID"),
                ("name", "NAME"),
                ("status", "STATUS"),
                ("stack_preset", "STACK"),
                ("root_path", "PATH"),
            ],
        )
    if act == "show":
        return format_output(
            get_project_dashboard(conn, args.project_id),
            as_json=args.json,
            title=f"Project Dashboard · {args.project_id}",
        )
    if act == "register":
        return format_output(
            register_project(conn, root_path=str(args.path), name=args.name),
            as_json=args.json,
            title="Registered Workspace",
        )
    if act == "discover":
        return format_output(
            discover_project(conn, args.project_id),
            as_json=args.json,
            title="Read-Only Discovery",
        )
    return format_output(
        check_project_now(conn, args.project_id, force=not bool(args.no_force)),
        as_json=args.json,
        title="Monitoring Check Result",
    )


def _handle_monitor(args: argparse.Namespace, conn: CliConnectionConfig) -> str:
    act = args.monitor_action
    if act == "resources":
        rows = list_resources(conn, args.project_id)
        return format_output(
            rows,
            as_json=args.json,
            title=f"Monitored Resources ({len(rows)})",
            columns=[("resource_type", "TYPE"), ("target", "TARGET"), ("status", "STATUS")],
        )
    if act == "observations":
        rows = fetch_observations(conn, project_id=args.project_id, limit=args.limit)
        return format_output(
            rows,
            as_json=args.json,
            title=f"Observations ({len(rows)})",
            columns=[
                ("severity", "SEV"),
                ("collector", "COLLECTOR"),
                ("signal_key", "SIGNAL"),
                ("summary", "SUMMARY"),
            ],
        )
    rows = list_traces(conn, args.project_id, limit=args.limit)
    return format_output(
        rows,
        as_json=args.json,
        title=f"Local OTLP Traces ({len(rows)})",
        columns=[
            ("trace_id", "TRACE_ID"),
            ("service_name", "SERVICE"),
            ("root_span", "ROOT_SPAN"),
            ("total_duration_ms", "MS"),
            ("has_error", "ERROR"),
        ],
    )


def _handle_incidents(args: argparse.Namespace, conn: CliConnectionConfig) -> str:
    act = args.incidents_action
    if act is None or act == "list":
        rows = list_incidents(
            conn,
            project_id=args.project_id,
            status=getattr(args, "status", None),
            limit=args.limit,
        )
        return format_output(
            rows,
            as_json=args.json,
            title=f"Correlated Incidents ({len(rows)})",
            columns=[
                ("id", "ID"),
                ("severity", "SEV"),
                ("status", "STATUS"),
                ("occurrence_count", "CNT"),
                ("title", "TITLE"),
            ],
        )
    if act == "show":
        return format_output(
            get_incident_detail(conn, args.incident_id), as_json=args.json, title="Incident Detail"
        )
    if act == "timeline":
        return format_output(
            get_incident_timeline(conn, args.incident_id),
            as_json=args.json,
            title="Incident Timeline",
        )
    if act == "analyze":
        return format_output(
            analyze_incident(conn, args.incident_id, force_refresh=bool(args.refresh)),
            as_json=args.json,
            title="Incident Diagnosis",
        )
    return format_output(
        orchestrate_incident(conn, args.incident_id), as_json=args.json, title="AI Orchestration"
    )


def _handle_sandbox(args: argparse.Namespace, conn: CliConnectionConfig) -> str:
    act = args.sandbox_action
    if act == "docker":
        return format_output(
            get_docker_status(conn), as_json=args.json, title="Docker Engine Status"
        )
    if act == "prepare":
        return format_output(
            prepare_sandbox(conn, args.project_id), as_json=args.json, title="Sandbox Image Prepare"
        )
    if act == "smoke":
        return format_output(
            run_sandbox_smoke(conn, args.project_id), as_json=args.json, title="Sandbox Smoke Test"
        )
    if act == "verify":
        return format_output(
            run_sandbox_verify(conn, args.project_id, command=args.command),
            as_json=args.json,
            title="Sandbox Verification Run",
        )
    rows = list_verification_runs(conn, args.project_id, limit=args.limit)
    return format_output(
        rows,
        as_json=args.json,
        title=f"Verification Runs ({len(rows)})",
        columns=[
            ("id", "ID"),
            ("status", "STATUS"),
            ("command", "COMMAND"),
            ("passed_count", "PASS"),
            ("failed_count", "FAIL"),
        ],
    )


def _handle_repairs(args: argparse.Namespace, conn: CliConnectionConfig) -> str:
    act = args.repairs_action
    if act == "list":
        rows = list_repairs(conn, args.project_id)
        return format_output(
            rows,
            as_json=args.json,
            title=f"Repair Plans ({len(rows)})",
            columns=[
                ("id", "ID"),
                ("risk_class", "RISK"),
                ("status", "STATUS"),
                ("files_changed", "FILES"),
                ("rationale", "RATIONALE"),
            ],
        )
    if act == "show":
        return format_output(
            get_repair_detail(conn, args.repair_id), as_json=args.json, title="Repair Package"
        )
    if act == "approve":
        return format_output(
            approve_repair(
                conn,
                args.repair_id,
                patch_sha256=args.sha256,
                versioning_mode=args.mode,
                reason=args.reason,
            ),
            as_json=args.json,
            title="Approved Repair",
        )
    if act == "reject":
        return format_output(
            reject_repair(conn, args.repair_id, reason=args.reason),
            as_json=args.json,
            title="Rejected Repair",
        )
    return format_output(
        rollback_repair(conn, args.repair_id, reason=args.reason),
        as_json=args.json,
        title="Rolled Back Repair",
    )


def _handle_git(args: argparse.Namespace, conn: CliConnectionConfig) -> str:
    act = args.git_action
    if act == "status":
        ov = get_git_overview(conn, args.project_id, limit=10)
        if args.json:
            return format_output(ov, as_json=True)
        files = cast(list[dict[str, object]], ov.get("changed_files") or [])
        head_info = {
            "branch": ov.get("branch"),
            "head_commit": ov.get("head_commit"),
            "is_dirty": ov.get("is_dirty"),
            "tags": ov.get("tags"),
        }
        top = format_output(head_info, as_json=False, title="Git Repository Status")
        tbl = format_output(
            files,
            as_json=False,
            title=f"Changed Files ({len(files)})",
            columns=[
                ("status", "STATUS"),
                ("path", "FILE"),
                ("additions", "+"),
                ("deletions", "-"),
            ],
        )
        return f"{top}\n\n{tbl}"
    if act == "commits":
        ov = get_git_overview(conn, args.project_id, limit=args.limit)
        commits = cast(list[dict[str, object]], ov.get("commits") or [])
        return format_output(
            commits,
            as_json=args.json,
            title=f"Commit History ({len(commits)})",
            columns=[
                ("short_sha", "SHA"),
                ("author_name", "AUTHOR"),
                ("files_changed", "FILES"),
                ("insertions", "+"),
                ("deletions", "-"),
                ("subject", "MESSAGE"),
            ],
        )
    return format_output(
        get_git_diff(conn, args.project_id, commit_sha=args.commit, file_path=args.file),
        as_json=args.json,
        title="Redacted Git Diff",
    )


def _handle_mcp(args: argparse.Namespace, conn: CliConnectionConfig) -> str:
    act = args.mcp_action
    if act == "status":
        return format_output(
            get_mcp_status(conn), as_json=args.json, title="IDE & MCP Gateway Status"
        )
    if act == "clients":
        rows = list_ide_clients(conn)
        return format_output(
            rows,
            as_json=args.json,
            title=f"Supported IDE Clients ({len(rows)})",
            columns=[
                ("client_id", "CLIENT"),
                ("display_name", "IDE"),
                ("transport", "TRANSPORT"),
                ("config_path_hint", "CONFIG_FILE"),
            ],
        )
    cfg = get_ide_config(conn, client_id=args.client, project_id=args.project_id)
    if args.json:
        return format_output(cfg, as_json=True)
    scope_mode = str(cfg.get("scope_mode", "common")).upper()
    return (
        f"== {cfg.get('display_name', args.client)} MCP Config ({scope_mode}) ==\n"
        f"Config file: {cfg.get('config_path_hint', '')}\n"
        f"{cfg.get('config_json', '')}"
    )


def _dispatch_api_command(args: argparse.Namespace, conn: CliConnectionConfig) -> str:
    cmd = args.subcommand
    if cmd == "status":
        return format_output(fetch_status(conn), as_json=args.json, title="Guardian Runtime Status")
    if cmd == "projects":
        return _handle_projects(args, conn)
    if cmd == "monitor":
        return _handle_monitor(args, conn)
    if cmd == "observations":
        rows = fetch_observations(conn, project_id=args.project_id, limit=args.limit)
        return format_output(
            rows,
            as_json=args.json,
            title=f"Observations ({len(rows)})",
            columns=[
                ("severity", "SEV"),
                ("collector", "COLLECTOR"),
                ("signal_key", "SIGNAL"),
                ("summary", "SUMMARY"),
            ],
        )
    if cmd == "incidents":
        return _handle_incidents(args, conn)
    if cmd == "sandbox":
        return _handle_sandbox(args, conn)
    if cmd == "repairs":
        return _handle_repairs(args, conn)
    if cmd == "git":
        return _handle_git(args, conn)
    if cmd == "mcp":
        return _handle_mcp(args, conn)
    if cmd == "providers":
        return format_output(
            get_providers_status(conn), as_json=args.json, title="Free AI Providers"
        )
    rows = list_audit_events(conn, limit=args.limit)
    return format_output(
        rows,
        as_json=args.json,
        title=f"Audit Events ({len(rows)})",
        columns=[
            ("timestamp", "TIME"),
            ("actor", "ACTOR"),
            ("action", "ACTION"),
            ("result", "RESULT"),
            ("resource", "RESOURCE"),
        ],
    )


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.subcommand is None or args.subcommand in {"shell", "ui"}:
            return run_interactive_shell(
                dispatch_fn=main,
                base_url=args.base_url,
                token=args.token,
            )

        _print_banner_if_human(args)

        if args.subcommand == "version":
            payload = {
                "app": CLI_APP_NAME,
                "version": CLI_VERSION,
                "python": platform.python_version(),
                "entrypoints": ["guard", "guardian", "code-guardian"],
            }
            sys.stdout.write(format_output(payload, as_json=args.json, title="Version") + "\n")
            return 0

        if args.subcommand == "doctor":
            sys.stdout.write(
                format_output(run_doctor(), as_json=args.json, title="Local Toolchain Doctor")
                + "\n"
            )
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
            sys.stdout.write(
                format_output(
                    {"backup_zip": str(created)}, as_json=args.json, title="Backup Created"
                )
                + "\n"
            )
            return 0

        if args.subcommand == "restore":
            restored = restore_local_backup(
                archive_zip=args.archive,
                target_data_dir=args.data_dir,
                overwrite=bool(args.overwrite),
            )
            sys.stdout.write(
                format_output(
                    {"restored_data_dir": str(restored)},
                    as_json=args.json,
                    title="Restore Completed",
                )
                + "\n"
            )
            return 0

        conn = resolve_cli_connection(base_url=args.base_url, token=args.token)
        rendered = _dispatch_api_command(args, conn)
        sys.stdout.write(rendered + "\n")
        return 0

    except GuardianCliError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
