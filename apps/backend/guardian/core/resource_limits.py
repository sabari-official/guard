"""Host CPU, RAM, battery, and Guardian process resource budget guards (VAL-002)."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Literal

import psutil
from pydantic import BaseModel

HardwareProfile = Literal["standard", "low_power"]


class HostResourceBudget(BaseModel):
    """Live snapshot of laptop resource pressure and Guardian process footprint."""

    cpu_percent: float
    ram_percent: float
    ram_available_mb: int
    battery_percent: int | None
    power_plugged: bool | None
    guardian_rss_mb: float
    sandbox_paused: bool
    pause_reason: str | None
    hardware_profile: HardwareProfile = "standard"
    physical_cores: int = 4
    free_disk_gb: float = 0.0
    low_disk_warning: str | None = None


def detect_hardware_profile(
    *,
    physical_cores: int,
    ram_available_mb: int,
    free_disk_gb: float,
) -> HardwareProfile:
    """Classify low-power laptops (<=2 physical cores, <4GB free RAM, or <8GB free disk)."""
    if physical_cores <= 2 or ram_available_mb < 4096 or free_disk_gb < 8.0:
        return "low_power"
    return "standard"


def check_disk_space_for_docker(
    target_path: Path,
    *,
    min_free_gb: float = 4.0,
    warn_free_gb: float = 8.0,
) -> tuple[bool, float, str | None]:
    """Check target drive free space before Docker image builds or heavy caches."""
    probe = target_path if target_path.exists() else Path.cwd()
    try:
        free_gb = round(shutil.disk_usage(probe).free / (1024**3), 2)
    except OSError:
        return True, 0.0, None
    if free_gb < min_free_gb:
        return (
            False,
            free_gb,
            f"Blocked Docker build: only {free_gb:.1f} GB free on '{probe.anchor or probe}' "
            f"(minimum {min_free_gb:.1f} GB required).",
        )
    if free_gb < warn_free_gb:
        return (
            True,
            free_gb,
            f"Low disk warning: {free_gb:.1f} GB free on '{probe.anchor or probe}' "
            f"(consider keeping Docker data/caches on a drive with more space).",
        )
    return True, free_gb, None


def read_host_resource_budget(
    *,
    pause_on_battery: bool = True,
    battery_threshold_pct: int = 25,
    pause_on_high_ram: bool = True,
    ram_threshold_pct: int = 80,
    disk_path: Path | None = None,
    warn_free_disk_gb: float = 8.0,
) -> HostResourceBudget:
    """Measure host CPU, RAM, battery, disk, and Guardian RSS memory safely via psutil."""
    cpu_pct = float(psutil.cpu_percent(interval=None))
    vm = psutil.virtual_memory()
    ram_pct = float(vm.percent)
    ram_avail_mb = int(vm.available // (1024 * 1024))
    physical_cores = int(psutil.cpu_count(logical=False) or psutil.cpu_count() or 2)

    target_disk = disk_path or Path.home()
    _, free_disk_gb, low_disk_warning = check_disk_space_for_docker(
        target_disk,
        min_free_gb=0.0,
        warn_free_gb=warn_free_disk_gb,
    )
    hw_profile = detect_hardware_profile(
        physical_cores=physical_cores,
        ram_available_mb=ram_avail_mb,
        free_disk_gb=free_disk_gb,
    )

    battery_pct: int | None = None
    plugged: bool | None = None
    try:
        battery = psutil.sensors_battery()
        if battery is not None:
            battery_pct = round(battery.percent)
            plugged = bool(battery.power_plugged)
    except (NotImplementedError, AttributeError, OSError):
        battery_pct = None
        plugged = None

    proc = psutil.Process(os.getpid())
    rss_mb = round(proc.memory_info().rss / (1024 * 1024), 2)

    sandbox_paused = False
    pause_reason: str | None = None
    if pause_on_high_ram and ram_pct >= float(ram_threshold_pct):
        sandbox_paused = True
        pause_reason = f"Host RAM usage ({ram_pct:.1f}%) >= {ram_threshold_pct}% threshold"
    elif (
        pause_on_battery
        and plugged is False
        and battery_pct is not None
        and battery_pct <= battery_threshold_pct
    ):
        sandbox_paused = True
        pause_reason = f"Laptop on battery ({battery_pct}%) <= {battery_threshold_pct}% threshold"

    return HostResourceBudget(
        cpu_percent=cpu_pct,
        ram_percent=ram_pct,
        ram_available_mb=ram_avail_mb,
        battery_percent=battery_pct,
        power_plugged=plugged,
        guardian_rss_mb=rss_mb,
        sandbox_paused=sandbox_paused,
        pause_reason=pause_reason,
        hardware_profile=hw_profile,
        physical_cores=physical_cores,
        free_disk_gb=free_disk_gb,
        low_disk_warning=low_disk_warning,
    )


def can_autostart_docker_lightweight(
    budget: HostResourceBudget,
    *,
    cpu_threshold_pct: float = 75.0,
    ram_threshold_pct: float = 75.0,
) -> tuple[bool, str | None]:
    """Allow background Docker auto-start only when host CPU, RAM, and battery are comfortable."""
    if budget.sandbox_paused:
        return False, budget.pause_reason
    if budget.ram_percent >= ram_threshold_pct:
        return (
            False,
            f"Deferred Docker auto-start: host RAM ({budget.ram_percent:.1f}%) >= "
            f"{ram_threshold_pct:.0f}%",
        )
    if budget.cpu_percent >= cpu_threshold_pct:
        return (
            False,
            f"Deferred Docker auto-start: host CPU ({budget.cpu_percent:.1f}%) >= "
            f"{cpu_threshold_pct:.0f}%",
        )
    return True, None
