"""Comparative benchmark comparing single-agent vs 4-role sequential orchestration (VAL-005)."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from tests.agents.test_orchestrator_state_machine import (
    _FakeProviderClient,
    _setup_project_and_incident,
)


@pytest.mark.performance
def test_val005_single_vs_four_role_benchmark(tmp_path: Path) -> None:
    single_dir = tmp_path / "single"
    four_dir = tmp_path / "four"
    single_dir.mkdir()
    four_dir.mkdir()

    c_single, h_single, _p1, inc_single = _setup_project_and_incident(
        single_dir,
        fake_client=_FakeProviderClient(),
    )
    c_four, h_four, _p2, inc_four = _setup_project_and_incident(
        four_dir,
        fake_client=_FakeProviderClient(),
    )

    with c_single:
        c_single.post(
            "/api/v1/providers/credentials",
            json={"provider": "groq", "api_key": "gsk_bench_key_single_123456"},
            headers=h_single,
        )
        t0 = time.perf_counter()
        r_single = c_single.post(
            f"/api/v1/incidents/{inc_single}/orchestrate",
            json={"topology": "single_agent_baseline", "bypass_deterministic": True},
            headers=h_single,
        ).json()
        dt_single_ms = (time.perf_counter() - t0) * 1000

    with c_four:
        c_four.post(
            "/api/v1/providers/credentials",
            json={"provider": "groq", "api_key": "gsk_bench_key_four_123456"},
            headers=h_four,
        )
        t1 = time.perf_counter()
        r_four = c_four.post(
            f"/api/v1/incidents/{inc_four}/orchestrate",
            json={"topology": "four_role_sequential", "bypass_deterministic": True},
            headers=h_four,
        ).json()
        dt_four_ms = (time.perf_counter() - t1) * 1000

    assert r_single["status"] == "completed"
    assert r_single["roles_executed"] == 1
    assert r_four["status"] == "completed"
    assert r_four["roles_executed"] == 4
    assert dt_single_ms < 2000.0
    assert dt_four_ms < 2000.0
