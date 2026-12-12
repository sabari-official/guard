"""Host CPU, RAM, battery, and Guardian process resource budget guards (VAL-002)."""

from __future__ import annotations

import os

import psutil
from pydantic import BaseModel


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


def read_host_resource_budget(
    *,
    pause_on_battery: bool = True,
    battery_threshold_pct: int = 25,
    pause_on_high_ram: bool = True,
    ram_threshold_pct: int = 80,
) -> HostResourceBudget:
    """Measure host CPU, RAM, battery, and Guardian RSS memory safely via psutil."""
    cpu_pct = float(psutil.cpu_percent(interval=None))
    vm = psutil.virtual_memory()
    ram_pct = float(vm.percent)
    ram_avail_mb = int(vm.available // (1024 * 1024))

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
    )
