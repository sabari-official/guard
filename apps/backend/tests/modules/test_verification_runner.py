"""Tests for strict verification runner, lockfile sandbox cache, and API endpoints."""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from guardian.application import create_app
from guardian.core.config import GuardianSettings
from guardian.core.redaction import REDACTED
from guardian.core.security import generate_launch_token
from guardian.infrastructure.database.migrations import run_migrations_upgrade
from guardian.modules.projects.application.schemas import SandboxNetworkMode
from guardian.modules.sandbox.infrastructure.backends import SandboxExecutionResult
from guardian.modules.verification.application.service import evaluate_verification_outcome
from pydantic import SecretStr


class _TimeoutFakeBackend:
    """Simulated crashing/timing-out sandbox backend verifying cleanup & strict gate."""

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
        _ = argv, env, image_tag, network_mode, timeout_sec
        assert worktree_path.exists()
        return SandboxExecutionResult(
            exit_code=None,
            timed_out=True,
            stdout="collecting ... token=sk_live_secretvalue9999\n",
            stderr="Timed out after 1s",
            duration_ms=1000,
            environment_summary={"backend": "fake-timeout"},
        )


def _setup_client(tmp_path: Path) -> tuple[TestClient, dict[str, str]]:
    db_file = tmp_path / "verify.sqlite3"
    db_url = f"sqlite:///{db_file.as_posix()}"
    run_migrations_upgrade(db_url, "head")
    token = generate_launch_token()
    settings = GuardianSettings(
        _env_file=None,
        app_env="test",
        require_auth=True,
        api_auth_token=SecretStr(token),
        database_url=db_url,
        data_dir=tmp_path / "guardian-data",
    )
    app = create_app(settings=settings, enable_file_logging=False, auto_create_tables=False)
    headers = {"Authorization": f"Bearer {token}", "X-Correlation-ID": "ver-test-1"}
    return TestClient(app), headers


@pytest.mark.unit
def test_strict_verification_gate_never_passes_incomplete_or_timed_out() -> None:
    status_to, *_ = evaluate_verification_outcome(
        command="pytest -q",
        exit_code=None,
        timed_out=True,
        stdout="2 passed in 0.1s",
        stderr="",
        strict_gate=True,
    )
    assert status_to == "timed_out"

    status_inc, passed_inc, _failed_inc, skipped_inc = evaluate_verification_outcome(
        command="pytest -q",
        exit_code=0,
        timed_out=False,
        stdout="0 passed, 2 skipped in 0.1s",
        stderr="",
        strict_gate=True,
    )
    assert status_inc == "incomplete"
    assert passed_inc == 0
    assert len(skipped_inc) == 1

    status_fail, *_ = evaluate_verification_outcome(
        command="pytest -q",
        exit_code=1,
        timed_out=False,
        stdout="1 passed, 1 failed in 0.2s",
        stderr="",
        strict_gate=True,
    )
    assert status_fail == "failed"

    status_ok, passed_ok, _, _ = evaluate_verification_outcome(
        command="pytest -q",
        exit_code=0,
        timed_out=False,
        stdout="3 passed in 0.2s",
        stderr="",
        strict_gate=True,
    )
    assert status_ok == "passed"
    assert passed_ok == 3


@pytest.mark.api
def test_verification_api_sandbox_execution_cache_redaction_and_cleanup(tmp_path: Path) -> None:
    project_dir = tmp_path / "ver-proj"
    project_dir.mkdir()
    (project_dir / "pyproject.toml").write_text("[project]\nname='ver'\n", encoding="utf-8")
    (project_dir / "calc.py").write_text("VAL = 41\n", encoding="utf-8")
    (project_dir / "test_calc.py").write_text(
        "from calc import VAL\nassert VAL == 42\n",
        encoding="utf-8",
    )

    py_exe = Path(sys.executable).as_posix()
    allow_cmd = f'"{py_exe}" test_calc.py'

    client, headers = _setup_client(tmp_path)
    with client:
        create_res = client.post(
            "/api/v1/projects",
            json={"root_path": str(project_dir)},
            headers=headers,
        )
        assert create_res.status_code == 201
        project_id = create_res.json()["id"]

        # Monitoring-only blocks verification by default.
        blocked = client.post(
            f"/api/v1/projects/{project_id}/verify",
            json={"command": allow_cmd},
            headers=headers,
        )
        assert blocked.status_code == 403
        assert blocked.json()["code"] == "SANDBOX_DENIED"

        # Enable Fix in Sandbox + disable battery/RAM guard flakes on CI/laptop + allow command.
        ctrl = client.patch(
            f"/api/v1/projects/{project_id}/controls",
            json={
                "modes": {
                    "monitoring_only": False,
                    "ai_diagnosis": False,
                    "fix_in_sandbox": True,
                    "allow_safe_restart": False,
                },
                "schedule": {
                    "activity_mode": "process-aware",
                    "pause_on_battery": False,
                    "battery_threshold_pct": 25,
                    "pause_on_high_ram": False,
                    "ram_pause_threshold_pct": 98,
                    "anti_flap_failures": 2,
                    "anti_flap_window_sec": 30,
                    "quiet_hours_enabled": False,
                },
                "sandbox": {
                    "allowed_commands": [allow_cmd],
                    "verification_depth": "affected-module",
                    "strict_verification_gate": True,
                    "max_files_changed": 5,
                    "max_lines_changed": 150,
                    "max_auto_risk": "medium",
                    "network_mode": "none",
                    "auto_rebase_pending": True,
                },
            },
            headers=headers,
        )
        assert ctrl.status_code == 200

        # Non-allowlisted command denied.
        disallowed = client.post(
            f"/api/v1/projects/{project_id}/verify",
            json={"command": "python -c 'print(1)'"},
            headers=headers,
        )
        assert disallowed.status_code == 403

        # 1st check: cold sandbox cache; current workspace fails assert VAL == 42 -> failed.
        cache_before = client.get(
            f"/api/v1/projects/{project_id}/sandbox-cache",
            headers=headers,
        ).json()
        assert cache_before["cache_hit"] is False

        fail_run = client.post(
            f"/api/v1/projects/{project_id}/verify",
            json={"command": allow_cmd},
            headers=headers,
        )
        assert fail_run.status_code == 200
        assert fail_run.json()["status"] == "failed"

        # 2nd check: cache is warm (cache_hit=True); apply candidate diff inside sandbox -> pass.
        candidate_diff = "--- a/calc.py\n+++ b/calc.py\n@@ -1 +1 @@\n-VAL = 41\n+VAL = 42\n"
        pass_run = client.post(
            f"/api/v1/projects/{project_id}/verify",
            json={"command": allow_cmd, "candidate_diff": candidate_diff},
            headers=headers,
        )
        assert pass_run.status_code == 200
        body = pass_run.json()
        assert body["status"] == "passed"
        assert body["environment"]["cache_hit"] is True
        assert body["patch_sha256"] is not None
        # Original calc.py was NOT altered during candidate diff verification!
        assert (project_dir / "calc.py").read_text(encoding="utf-8") == "VAL = 41\n"

        # Simulate timed-out sandbox run -> status="timed_out", secret redacted, worktree cleaned!
        client.app.state.sandbox_backend = _TimeoutFakeBackend()  # type: ignore[union-attr]
        to_run = client.post(
            f"/api/v1/projects/{project_id}/verify",
            json={"command": allow_cmd},
            headers=headers,
        )
        assert to_run.status_code == 200
        to_body = to_run.json()
        assert to_body["status"] == "timed_out"
        assert "sk_live_secretvalue9999" not in to_body["stdout_excerpt"]
        assert REDACTED in to_body["stdout_excerpt"]

        # Staging directory is completely empty (worktrees cleaned up).
        staging_dir = tmp_path / "guardian-data" / "sandbox_worktrees"
        if staging_dir.exists():
            assert list(os.scandir(staging_dir)) == []
