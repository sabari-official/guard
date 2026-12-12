"""Performance benchmark for process-aware and active monitoring overhead (VAL-002)."""

from __future__ import annotations

import os
import socket
import time
from pathlib import Path

import psutil
import pytest
from guardian.core.config import GuardianSettings
from guardian.infrastructure.database.migrations import run_migrations_upgrade
from guardian.infrastructure.database.session import create_db_engine, create_session_factory
from guardian.modules.monitoring.application.service import MonitoringService
from guardian.modules.projects.application.schemas import (
    MonitorControls,
    ProjectControlsUpdate,
    ProjectCreateRequest,
)
from guardian.modules.projects.application.service import ProjectService


@pytest.mark.performance
def test_monitoring_overhead_benchmark(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'perf.sqlite3').as_posix()}"
    run_migrations_upgrade(db_url, "head")
    _ = GuardianSettings(_env_file=None, app_env="test", database_url=db_url)

    proj_dir = tmp_path / "perf-proj"
    proj_dir.mkdir()
    (proj_dir / "pyproject.toml").write_text("[project]\nname='perf'\n", encoding="utf-8")

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        idle_port = int(s.getsockname()[1])

    engine = create_db_engine(db_url)
    session = create_session_factory(engine)()
    try:
        proj_svc = ProjectService(session)
        proj = proj_svc.register_project(
            ProjectCreateRequest(root_path=str(proj_dir)),
            correlation_id="perf-1",
        )
        proj_svc.update_controls(
            proj.id,
            ProjectControlsUpdate(
                monitors=MonitorControls(watch_ports=True, ports=[idle_port]),
            ),
            correlation_id="perf-2",
        )

        mon_svc = MonitoringService(session)
        proc = psutil.Process(os.getpid())
        rss_before = proc.memory_info().rss

        t0 = time.perf_counter()
        for idx in range(10):
            res = mon_svc.run_project_check(proj.id, force=False, correlation_id=f"sleep-{idx}")
            assert res.slept is True
        sleep_elapsed_ms = (time.perf_counter() - t0) * 1000

        t1 = time.perf_counter()
        for idx in range(5):
            res = mon_svc.run_project_check(proj.id, force=True, correlation_id=f"active-{idx}")
            assert res.slept is False
        active_elapsed_ms = (time.perf_counter() - t1) * 1000

        rss_delta_mb = (proc.memory_info().rss - rss_before) / (1024 * 1024)
        assert sleep_elapsed_ms < 5000
        assert active_elapsed_ms < 5000
        assert rss_delta_mb < 50.0
    finally:
        session.close()
        engine.dispose()
