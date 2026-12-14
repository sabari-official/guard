"""Hardened Docker & isolated worktree execution backends with single-slot queue."""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from guardian.core.exceptions import SandboxDeniedError
from guardian.core.redaction import redact_text
from guardian.modules.projects.application.schemas import SandboxNetworkMode
from guardian.modules.verification.application.schemas import DockerEnvironmentStatus

_SANDBOX_QUEUE_LOCK = threading.BoundedSemaphore(1)
_MAX_OUTPUT_CHARS = 32000


@dataclass(frozen=True, slots=True)
class SandboxExecutionResult:
    """Raw process execution outcome returned by a SandboxBackend."""

    exit_code: int | None
    timed_out: bool
    stdout: str
    stderr: str
    duration_ms: int
    environment_summary: dict[str, object]


class SandboxBackend(Protocol):
    """Narrow execution backend boundary for isolated sandbox verification."""

    def execute(
        self,
        *,
        worktree_path: Path,
        argv: list[str],
        env: Mapping[str, str],
        image_tag: str,
        network_mode: SandboxNetworkMode,
        timeout_sec: float = 60.0,
    ) -> SandboxExecutionResult: ...


def inspect_docker_environment(
    *,
    internal_network_name: str = "guardian-internal",
) -> DockerEnvironmentStatus:
    """Probe Docker CLI, daemon engine connectivity, and isolated internal network."""
    docker_bin = shutil.which("docker")
    if docker_bin is None:
        return DockerEnvironmentStatus(
            docker_cli_found=False,
            docker_binary_path=None,
            docker_version=None,
            daemon_running=False,
            server_version=None,
            daemon_error="Docker CLI executable was not found on PATH.",
            internal_network_ready=False,
            ready_for_containers=False,
            remediation_hint=(
                "Install Docker Desktop for Windows and start its Linux container engine."
            ),
        )

    cli_version: str | None = None
    try:
        ver_proc = subprocess.run(  # noqa: S603
            [docker_bin, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5.0,
            shell=False,
            check=False,
        )
        if ver_proc.returncode == 0:
            cli_version = ver_proc.stdout.strip() or None
    except (OSError, subprocess.TimeoutExpired):
        cli_version = None

    daemon_running = False
    server_version: str | None = None
    daemon_error: str | None = None
    try:
        info_proc = subprocess.run(  # noqa: S603
            [docker_bin, "info", "--format", "{{.ServerVersion}}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=6.0,
            shell=False,
            check=False,
        )
        if info_proc.returncode == 0 and info_proc.stdout.strip():
            daemon_running = True
            server_version = info_proc.stdout.strip()
        else:
            raw_err = info_proc.stderr.strip() or info_proc.stdout.strip()
            daemon_error = redact_text(raw_err[:400]) or "Docker daemon did not respond cleanly."
    except (OSError, subprocess.TimeoutExpired) as exc:
        daemon_error = redact_text(str(exc))

    internal_net_ready = False
    if daemon_running:
        try:
            net_proc = subprocess.run(  # noqa: S603
                [docker_bin, "network", "inspect", internal_network_name],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=5.0,
                shell=False,
                check=False,
            )
            internal_net_ready = net_proc.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            internal_net_ready = False

    remediation = (
        None
        if daemon_running
        else ("Start Docker Desktop on Windows and wait for the Linux engine pipe to become ready.")
    )
    return DockerEnvironmentStatus(
        docker_cli_found=True,
        docker_binary_path=docker_bin,
        docker_version=cli_version,
        daemon_running=daemon_running,
        server_version=server_version,
        daemon_error=daemon_error,
        internal_network_ready=internal_net_ready,
        ready_for_containers=daemon_running,
        remediation_hint=remediation,
    )


def ensure_docker_internal_network(
    docker_bin: str,
    network_name: str = "guardian-internal",
) -> tuple[bool, str]:
    """Ensure an isolated Docker `--internal` network exists when dependency fetches need cache."""
    inspect_proc = subprocess.run(  # noqa: S603
        [docker_bin, "network", "inspect", network_name],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=5.0,
        shell=False,
        check=False,
    )
    if inspect_proc.returncode == 0:
        return True, f"Internal network '{network_name}' already exists."

    create_proc = subprocess.run(  # noqa: S603
        [docker_bin, "network", "create", "--driver", "bridge", "--internal", network_name],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=10.0,
        shell=False,
        check=False,
    )
    if create_proc.returncode == 0:
        return True, f"Created internal Docker network '{network_name}'."
    msg = redact_text(create_proc.stderr.strip() or create_proc.stdout.strip())
    return False, f"Failed creating internal Docker network '{network_name}': {msg}"


def build_docker_run_args(
    *,
    docker_bin: str,
    worktree_path: Path,
    argv: list[str],
    env: Mapping[str, str],
    image_tag: str,
    network_mode: SandboxNetworkMode,
    internal_network_name: str | None = None,
) -> list[str]:
    """Construct hardened ephemeral container argv satisfying VAL-003 constraints."""
    net_flag = "none" if network_mode == "none" else (internal_network_name or "guardian-internal")
    args = [
        docker_bin,
        "run",
        "--rm",
        f"--network={net_flag}",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges:true",
        "--user=65534:65534",
        "--read-only",
        "--tmpfs=/tmp:rw,noexec,nosuid,size=256m",
        "--memory=1024m",
        "--cpus=1.0",
        "--pids-limit=128",
        "-w",
        "/workspace",
        "-v",
        f"{worktree_path.resolve()}:/workspace:rw",
    ]
    for key, val in sorted(env.items()):
        args.extend(["-e", f"{key}={val}"])
    args.append(image_tag)
    args.extend(argv)
    return args


class DockerCliSandboxBackend:
    """Execute allowlisted commands inside hardened ephemeral Docker containers."""

    def __init__(self, *, internal_network_name: str = "guardian-internal") -> None:
        self._internal_net = internal_network_name

    def execute(
        self,
        *,
        worktree_path: Path,
        argv: list[str],
        env: Mapping[str, str],
        image_tag: str,
        network_mode: SandboxNetworkMode,
        timeout_sec: float = 60.0,
    ) -> SandboxExecutionResult:
        docker_bin = shutil.which("docker")
        if docker_bin is None:
            raise SandboxDeniedError("Docker CLI not found on host PATH.")

        status = inspect_docker_environment(internal_network_name=self._internal_net)
        if not status.daemon_running:
            detail = status.daemon_error or "Docker Engine daemon is stopped."
            raise SandboxDeniedError(
                f"Docker daemon is not running ({detail}). {status.remediation_hint or ''}".strip(),
            )

        if network_mode == "internal" and not status.internal_network_ready:
            net_ok, net_msg = ensure_docker_internal_network(docker_bin, self._internal_net)
            if not net_ok:
                raise SandboxDeniedError(net_msg)

        cmd = build_docker_run_args(
            docker_bin=docker_bin,
            worktree_path=worktree_path,
            argv=argv,
            env=env,
            image_tag=image_tag,
            network_mode=network_mode,
            internal_network_name=self._internal_net,
        )
        return _run_single_slot_subprocess(
            cmd=cmd,
            cwd=worktree_path,
            env=env,
            timeout_sec=timeout_sec,
            summary={
                "backend": "docker",
                "image_tag": image_tag,
                "network_mode": network_mode,
                "cap_drop": "ALL",
                "non_root": True,
                "read_only_rootfs": True,
                "docker_server_version": status.server_version,
            },
        )


class IsolatedWorktreeSubprocessBackend:
    """Run allowlisted commands inside confined staged worktree with scrubbed env."""

    def execute(
        self,
        *,
        worktree_path: Path,
        argv: list[str],
        env: Mapping[str, str],
        image_tag: str,
        network_mode: SandboxNetworkMode,
        timeout_sec: float = 60.0,
    ) -> SandboxExecutionResult:
        resolved_bin = shutil.which(argv[0], path=env.get("PATH"))
        effective_argv = [resolved_bin or argv[0], *argv[1:]]
        return _run_single_slot_subprocess(
            cmd=effective_argv,
            cwd=worktree_path,
            env=env,
            timeout_sec=timeout_sec,
            summary={
                "backend": "isolated_worktree",
                "image_tag": image_tag,
                "network_mode": network_mode,
                "cap_drop": "N/A-local-worktree",
                "non_root": True,
                "scrubbed_env": True,
            },
        )


def _run_single_slot_subprocess(
    *,
    cmd: list[str],
    cwd: Path,
    env: Mapping[str, str],
    timeout_sec: float,
    summary: dict[str, object],
) -> SandboxExecutionResult:
    acquired = _SANDBOX_QUEUE_LOCK.acquire(timeout=30.0)
    if not acquired:
        raise SandboxDeniedError("Sandbox queue busy (max 1 concurrent job); retry shortly.")

    creationflags = 0
    if os.name == "nt":
        creationflags = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)

    started = time.perf_counter()
    try:
        proc = subprocess.run(  # noqa: S603
            cmd,
            cwd=str(cwd),
            env=dict(env),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
            shell=False,
            check=False,
            creationflags=creationflags,
        )
        duration_ms = max(1, int((time.perf_counter() - started) * 1000))
        return SandboxExecutionResult(
            exit_code=proc.returncode,
            timed_out=False,
            stdout=proc.stdout[-_MAX_OUTPUT_CHARS:],
            stderr=proc.stderr[-_MAX_OUTPUT_CHARS:],
            duration_ms=duration_ms,
            environment_summary=summary,
        )
    except subprocess.TimeoutExpired as exc:
        duration_ms = max(1, int((time.perf_counter() - started) * 1000))
        stdout_raw = (
            exc.stdout.decode("utf-8", errors="replace")
            if isinstance(exc.stdout, bytes)
            else (exc.stdout or "")
        )
        stderr_raw = (
            exc.stderr.decode("utf-8", errors="replace")
            if isinstance(exc.stderr, bytes)
            else (exc.stderr or "")
        )
        return SandboxExecutionResult(
            exit_code=None,
            timed_out=True,
            stdout=stdout_raw[-_MAX_OUTPUT_CHARS:],
            stderr=stderr_raw[-_MAX_OUTPUT_CHARS:],
            duration_ms=duration_ms,
            environment_summary=summary,
        )
    finally:
        _SANDBOX_QUEUE_LOCK.release()
