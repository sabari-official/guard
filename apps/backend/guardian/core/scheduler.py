"""Process-aware sleep and adaptive polling scheduler helpers."""

from __future__ import annotations

import socket

import psutil

from guardian.modules.projects.application.schemas import MonitorControls, ScheduleControls


def _is_any_port_listening(ports: list[int]) -> bool:
    for port in ports:
        if port <= 0 or port > 65535:
            continue
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.2)
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                return True
    return False


def _is_any_process_matching(patterns: list[str]) -> bool:
    if not patterns:
        return False
    lowered = [p.lower() for p in patterns if p.strip()]
    if not lowered:
        return False
    for proc in psutil.process_iter(["name", "cmdline"]):
        try:
            name = (proc.info.get("name") or "").lower()
            cmdline = " ".join(proc.info.get("cmdline") or []).lower()
            haystack = f"{name} {cmdline}"
            if any(pat in haystack for pat in lowered):
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    return False


def evaluate_project_sleep_state(
    *,
    project_status: str,
    schedule: ScheduleControls,
    monitors: MonitorControls,
    force: bool = False,
) -> tuple[bool, str | None]:
    """Return (should_sleep, reason) respecting process-aware sleep and manual mode."""
    if project_status != "active":
        return True, f"project_status:{project_status}"
    if force:
        return False, None
    if schedule.activity_mode == "manual":
        return True, "activity_mode:manual"
    if schedule.activity_mode == "process-aware":
        has_targets = bool(monitors.process_patterns or monitors.ports)
        if has_targets:
            active = _is_any_process_matching(monitors.process_patterns) or _is_any_port_listening(
                monitors.ports
            )
            if not active:
                return True, "process_aware_idle"
    return False, None


def recommended_poll_interval_seconds(*, unstable: bool) -> int:
    """Adaptive sampling rate: 5s when unstable, 30s when calm."""
    return 5 if unstable else 30
