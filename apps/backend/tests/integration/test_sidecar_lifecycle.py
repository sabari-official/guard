"""Real subprocess lifecycle and IPC auth tests for guardian.sidecar (VAL-001)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
from guardian.core.security import generate_launch_token


@pytest.mark.integration
def test_sidecar_ephemeral_port_auth_and_graceful_shutdown(tmp_path: Path) -> None:
    token = generate_launch_token()
    backend_dir = Path(__file__).resolve().parents[2]
    env = os.environ.copy()
    env.update(
        {
            "GUARDIAN_APP_ENV": "test",
            "GUARDIAN_HOST": "127.0.0.1",
            "GUARDIAN_PORT": "0",
            "GUARDIAN_REQUIRE_AUTH": "true",
            "GUARDIAN_API_AUTH_TOKEN": token,
            "GUARDIAN_DATA_DIR": str(tmp_path / "data"),
            "GUARDIAN_LOG_DIR": str(tmp_path / "logs"),
            "GUARDIAN_DATABASE_URL": f"sqlite:///{(tmp_path / 'sidecar.sqlite3').as_posix()}",
        }
    )

    proc = subprocess.Popen(
        [sys.executable, "-m", "guardian.sidecar"],
        cwd=str(backend_dir),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert proc.stdout is not None
        ready_line = proc.stdout.readline().strip()
        if not ready_line:
            stderr_text = proc.stderr.read() if proc.stderr else ""
            pytest.fail(f"Sidecar produced no readiness line; stderr={stderr_text}")
        readiness = json.loads(ready_line)
        assert readiness["event"] == "ready"
        assert readiness["host"] == "127.0.0.1"
        port = int(readiness["port"])
        assert port > 0
        # Ensure token was never emitted on stdout readiness output.
        assert token not in ready_line

        base_url = f"http://127.0.0.1:{port}"
        with httpx.Client(base_url=base_url, timeout=5.0) as client:
            health = client.get("/api/v1/health")
            assert health.status_code == 200
            assert health.json()["status"] == "ok"

            unauth = client.get("/api/v1/settings")
            assert unauth.status_code == 401

            authed = client.get(
                "/api/v1/settings",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert authed.status_code == 200

            shutdown = client.post(
                "/api/v1/internal/shutdown",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert shutdown.status_code == 200
            assert shutdown.json()["status"] == "shutting_down"

        exit_code = proc.wait(timeout=10)
        assert exit_code == 0
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
