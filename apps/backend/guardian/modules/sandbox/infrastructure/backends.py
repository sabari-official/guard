"""Hardened Docker & isolated worktree execution backends with single-slot queue."""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from guardian.core.config import GuardianSettings
from guardian.core.exceptions import SandboxDeniedError
from guardian.core.redaction import redact_text
from guardian.modules.projects.application.schemas import SandboxNetworkMode
from guardian.modules.sandbox.infrastructure.win_job import WindowsJobObject
from guardian.modules.verification.application.schemas import DockerEnvironmentStatus

_SANDBOX_QUEUE_LOCK = threading.BoundedSemaphore(1)
_DOCKER_AUTOSTART_LOCK = threading.Lock()
_LAST_AUTOSTART_MONOTONIC: float = 0.0
_AUTOSTART_IN_FLIGHT = False
_AUTOSTART_COOLDOWN_SEC = 180.0
_CACHED_DOCKER_VERSIONS: dict[str, str | None] = {}
_MAX_OUTPUT_CHARS = 32000


def _windows_low_priority_flags(*, detached: bool = False) -> int:
    """Return Windows creationflags for headless, below-normal-priority background subprocesses."""
    if os.name != "nt":
        return 0
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
        subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0
    )
    if detached:
        flags |= getattr(subprocess, "DETACHED_PROCESS", 0)
    return flags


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

    cli_version: str | None = _CACHED_DOCKER_VERSIONS.get(docker_bin)
    if docker_bin not in _CACHED_DOCKER_VERSIONS:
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
                creationflags=_windows_low_priority_flags(),
            )
            if ver_proc.returncode == 0:
                cli_version = ver_proc.stdout.strip() or None
        except (OSError, subprocess.TimeoutExpired):
            cli_version = None
        _CACHED_DOCKER_VERSIONS[docker_bin] = cli_version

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
            timeout=5.0,
            shell=False,
            check=False,
            creationflags=_windows_low_priority_flags(),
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
                creationflags=_windows_low_priority_flags(),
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


def _discover_docker_desktop_executables(docker_bin: str) -> list[Path]:
    """Locate Docker Desktop background executables, preferring headless backend first."""
    candidates: list[Path] = []
    try:
        # Standard layout: <DockerRoot>/resources/bin/docker.exe
        docker_root = Path(docker_bin).resolve().parent.parent.parent
        candidates.append(docker_root / "resources" / "com.docker.backend.exe")
        candidates.append(docker_root / "Docker Desktop.exe")
    except OSError:
        pass

    program_files = os.environ.get("PROGRAMFILES", "").strip()
    if program_files:
        pf_root = Path(program_files) / "Docker" / "Docker"
        candidates.append(pf_root / "resources" / "com.docker.backend.exe")
        candidates.append(pf_root / "Docker Desktop.exe")

    unique: list[Path] = []
    for cand in candidates:
        if cand.is_file() and cand not in unique:
            unique.append(cand)
    return unique


def _default_start_docker_background(docker_bin: str) -> bool:
    """Attempt low-priority headless start of Docker Desktop without stalling the system."""
    low_flags = _windows_low_priority_flags()

    # 1. Preferred: official `docker desktop start --detach` CLI command.
    try:
        proc = subprocess.run(  # noqa: S603
            [docker_bin, "desktop", "start", "--detach"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=12.0,
            shell=False,
            check=False,
            creationflags=low_flags,
        )
        if proc.returncode == 0:
            return True
    except (OSError, subprocess.TimeoutExpired):
        pass

    # 2. Fallback: spawn headless backend / desktop detached with below-normal priority.
    detached_flags = _windows_low_priority_flags(detached=True)

    for exe_path in _discover_docker_desktop_executables(docker_bin):
        try:
            subprocess.Popen(  # noqa: S603
                [str(exe_path)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                shell=False,
                creationflags=detached_flags,
            )
            return True
        except OSError:
            continue
    return False


def ensure_docker_daemon_running(
    *,
    internal_network_name: str = "guardian-internal",
    timeout_sec: float = 30.0,
    wait_ready: bool = True,
    poll_interval_sec: float = 3.0,
    cooldown_sec: float = _AUTOSTART_COOLDOWN_SEC,
    inspector: Callable[[], DockerEnvironmentStatus] | None = None,
    launcher: Callable[[str], bool] | None = None,
) -> DockerEnvironmentStatus:
    """Start local Docker engine gently in background if stopped and optionally wait."""
    global _LAST_AUTOSTART_MONOTONIC
    probe = inspector or (
        lambda: inspect_docker_environment(internal_network_name=internal_network_name)
    )
    status = probe()
    if status.daemon_running or not status.docker_cli_found or not status.docker_binary_path:
        return status

    launched = False
    with _DOCKER_AUTOSTART_LOCK:
        status = probe()
        if status.daemon_running or not status.docker_binary_path:
            return status
        now = time.monotonic()
        if now - _LAST_AUTOSTART_MONOTONIC >= cooldown_sec:
            _LAST_AUTOSTART_MONOTONIC = now
            start_fn = launcher or _default_start_docker_background
            launched = start_fn(status.docker_binary_path)

    if not wait_ready or not launched:
        return probe()

    deadline = time.monotonic() + max(1.0, timeout_sec)
    while time.monotonic() < deadline:
        status = probe()
        if status.daemon_running:
            return status
        time.sleep(min(poll_interval_sec, max(0.1, deadline - time.monotonic())))
    return probe()


def trigger_docker_daemon_autostart_async(
    *,
    internal_network_name: str = "guardian-internal",
    cooldown_sec: float = _AUTOSTART_COOLDOWN_SEC,
) -> bool:
    """Trigger non-blocking single-flight Docker startup respecting cooldown without thread spam."""
    global _AUTOSTART_IN_FLIGHT
    with _DOCKER_AUTOSTART_LOCK:
        if _AUTOSTART_IN_FLIGHT:
            return False
        now = time.monotonic()
        if _LAST_AUTOSTART_MONOTONIC > 0.0 and (now - _LAST_AUTOSTART_MONOTONIC) < cooldown_sec:
            return False
        _AUTOSTART_IN_FLIGHT = True

    def _runner() -> None:
        global _AUTOSTART_IN_FLIGHT
        try:
            ensure_docker_daemon_running(
                internal_network_name=internal_network_name,
                wait_ready=False,
                cooldown_sec=cooldown_sec,
            )
        finally:
            with _DOCKER_AUTOSTART_LOCK:
                _AUTOSTART_IN_FLIGHT = False

    thread = threading.Thread(
        target=_runner,
        name="guardian-docker-autostart",
        daemon=True,
    )
    thread.start()
    return True


def ensure_docker_internal_network(
    docker_bin: str,
    network_name: str = "guardian-internal",
) -> tuple[bool, str]:
    """Ensure an isolated Docker `--internal` network exists when dependency fetches need cache."""
    low_flags = _windows_low_priority_flags()
    inspect_proc = subprocess.run(  # noqa: S603
        [docker_bin, "network", "inspect", network_name],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=5.0,
        shell=False,
        check=False,
        creationflags=low_flags,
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
        creationflags=low_flags,
    )
    if create_proc.returncode == 0:
        return True, f"Created internal Docker network '{network_name}'."
    msg = redact_text(create_proc.stderr.strip() or create_proc.stdout.strip())
    return False, f"Failed creating internal Docker network '{network_name}': {msg}"


_HOST_ONLY_CONTAINER_ENV_KEYS = frozenset(
    {
        "PATH",
        "PATHEXT",
        "HOME",
        "USERPROFILE",
        "HOMEDRIVE",
        "HOMEPATH",
        "SYSTEMROOT",
        "WINDIR",
        "COMSPEC",
        "TEMP",
        "TMP",
        "TMPDIR",
        "APPDATA",
        "LOCALAPPDATA",
        "PROGRAMFILES",
        "PROGRAMFILES(X86)",
    }
)


def build_docker_run_args(
    *,
    docker_bin: str,
    worktree_path: Path,
    argv: list[str],
    env: Mapping[str, str],
    image_tag: str,
    network_mode: SandboxNetworkMode,
    internal_network_name: str | None = None,
    memory_mb: int = 384,
    cpus: float = 0.5,
    pids_limit: int = 48,
    tmpfs_size_mb: int = 96,
) -> list[str]:
    """Construct lightweight hardened ephemeral container argv satisfying VAL-003 constraints."""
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
        f"--tmpfs=/tmp:rw,noexec,nosuid,size={tmpfs_size_mb}m",
        f"--memory={memory_mb}m",
        f"--memory-swap={memory_mb}m",
        f"--cpus={cpus}",
        f"--pids-limit={pids_limit}",
        "-w",
        "/workspace",
        "-v",
        f"{worktree_path.resolve()}:/workspace:rw",
    ]
    for key, val in sorted(env.items()):
        if key.upper() in _HOST_ONLY_CONTAINER_ENV_KEYS:
            continue
        args.extend(["-e", f"{key}={val}"])
    args.append(image_tag)
    args.extend(argv)
    return args


class DockerCliSandboxBackend:
    """Execute allowlisted commands inside lightweight hardened ephemeral Docker containers."""

    def __init__(
        self,
        *,
        internal_network_name: str = "guardian-internal",
        auto_start_docker: bool = False,
        container_memory_mb: int = 384,
        container_cpus: float = 0.5,
        container_pids_limit: int = 48,
        tmpfs_size_mb: int = 96,
        cooldown_sec: float = _AUTOSTART_COOLDOWN_SEC,
    ) -> None:
        self._internal_net = internal_network_name
        self._auto_start_docker = auto_start_docker
        self._memory_mb = container_memory_mb
        self._cpus = container_cpus
        self._pids_limit = container_pids_limit
        self._tmpfs_size_mb = tmpfs_size_mb
        self._cooldown_sec = cooldown_sec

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
        if not status.daemon_running and self._auto_start_docker:
            status = ensure_docker_daemon_running(
                internal_network_name=self._internal_net,
                timeout_sec=30.0,
                wait_ready=True,
                poll_interval_sec=3.0,
                cooldown_sec=self._cooldown_sec,
            )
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
            memory_mb=self._memory_mb,
            cpus=self._cpus,
            pids_limit=self._pids_limit,
            tmpfs_size_mb=self._tmpfs_size_mb,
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
                "lightweight_mode": True,
                "memory_limit_mb": self._memory_mb,
                "cpu_limit": self._cpus,
                "docker_server_version": status.server_version,
            },
        )


class StaticOnlySandboxBackend:
    """Zero-execution backend when user disables runtime execution on low-end laptops."""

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
        _ = (worktree_path, argv, env, image_tag, network_mode, timeout_sec)
        raise SandboxDeniedError(
            "Static-only sandbox mode is active: untrusted project code execution is disabled. "
            "Switch GUARDIAN_SANDBOX_BACKEND to 'local_worktree' (trusted repos) or 'docker'."
        )


class IsolatedWorktreeSubprocessBackend:
    """Run allowlisted commands inside a confined staged worktree with Windows Job Object caps."""

    def __init__(self, *, memory_mb: int = 512, max_processes: int = 32) -> None:
        self._memory_mb = memory_mb
        self._max_processes = max_processes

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
            use_job_object=True,
            job_memory_mb=self._memory_mb,
            job_max_processes=self._max_processes,
            summary={
                "backend": "local_worktree",
                "image_tag": image_tag,
                "network_mode": network_mode,
                "cap_drop": "N/A-local-worktree",
                "isolation_warning": "Trusted local worktree (no container/network isolation)",
                "non_root": True,
                "scrubbed_env": True,
                "memory_limit_mb": self._memory_mb,
                "max_processes": self._max_processes,
            },
        )


def build_sandbox_backend(settings: GuardianSettings) -> SandboxBackend:
    """Construct the active SandboxBackend from validated GuardianSettings."""
    if settings.app_env == "test":
        return IsolatedWorktreeSubprocessBackend(
            memory_mb=settings.local_worktree_memory_mb,
            max_processes=settings.local_worktree_max_processes,
        )
    if settings.sandbox_backend == "static_only":
        return StaticOnlySandboxBackend()
    if settings.sandbox_backend == "local_worktree":
        return IsolatedWorktreeSubprocessBackend(
            memory_mb=settings.local_worktree_memory_mb,
            max_processes=settings.local_worktree_max_processes,
        )
    return DockerCliSandboxBackend(
        auto_start_docker=settings.auto_start_docker,
        container_memory_mb=settings.docker_container_memory_mb,
        container_cpus=settings.docker_container_cpus,
        container_pids_limit=settings.docker_container_pids_limit,
        tmpfs_size_mb=settings.docker_container_tmpfs_mb,
        cooldown_sec=settings.docker_autostart_cooldown_sec,
    )


def _run_single_slot_subprocess(
    *,
    cmd: list[str],
    cwd: Path,
    env: Mapping[str, str],
    timeout_sec: float,
    summary: dict[str, object],
    use_job_object: bool = False,
    job_memory_mb: int = 512,
    job_max_processes: int = 32,
) -> SandboxExecutionResult:
    acquired = _SANDBOX_QUEUE_LOCK.acquire(timeout=30.0)
    if not acquired:
        raise SandboxDeniedError("Sandbox queue busy (max 1 concurrent job); retry shortly.")

    creationflags = _windows_low_priority_flags()
    job = (
        WindowsJobObject(memory_mb=job_memory_mb, max_processes=job_max_processes)
        if use_job_object
        else None
    )

    started = time.perf_counter()
    try:
        proc = subprocess.Popen(  # noqa: S603
            cmd,
            cwd=str(cwd),
            env=dict(env),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            shell=False,
            creationflags=creationflags,
        )
        if job is not None and job.active:
            raw_handle = getattr(proc, "_handle", None)
            assigned = job.assign(int(raw_handle) if raw_handle is not None else None)
            summary["windows_job_object"] = assigned
        try:
            stdout_raw, stderr_raw = proc.communicate(timeout=timeout_sec)
            duration_ms = max(1, int((time.perf_counter() - started) * 1000))
            return SandboxExecutionResult(
                exit_code=proc.returncode,
                timed_out=False,
                stdout=(stdout_raw or "")[-_MAX_OUTPUT_CHARS:],
                stderr=(stderr_raw or "")[-_MAX_OUTPUT_CHARS:],
                duration_ms=duration_ms,
                environment_summary=summary,
            )
        except subprocess.TimeoutExpired:
            if job is not None and job.active:
                job.terminate()
            else:
                proc.kill()
            stdout_out, stderr_out = proc.communicate()
            duration_ms = max(1, int((time.perf_counter() - started) * 1000))
            return SandboxExecutionResult(
                exit_code=None,
                timed_out=True,
                stdout=(stdout_out or "")[-_MAX_OUTPUT_CHARS:],
                stderr=(stderr_out or "")[-_MAX_OUTPUT_CHARS:],
                duration_ms=duration_ms,
                environment_summary=summary,
            )
    finally:
        if job is not None:
            job.close()
        _SANDBOX_QUEUE_LOCK.release()
