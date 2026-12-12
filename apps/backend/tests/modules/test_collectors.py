"""Tests for selectable monitoring collectors, process-aware sleep, watchdog, and OTLP."""

from __future__ import annotations

import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from guardian.application import create_app
from guardian.core.config import GuardianSettings
from guardian.core.redaction import REDACTED
from guardian.core.resource_limits import read_host_resource_budget
from guardian.core.security import generate_launch_token
from guardian.infrastructure.database.migrations import run_migrations_upgrade
from guardian.modules.monitoring.infrastructure.fs_watcher import ProjectFileWatcher
from pydantic import SecretStr


def _setup_client(tmp_path: Path) -> tuple[TestClient, dict[str, str]]:
    db_file = tmp_path / "guardian.sqlite3"
    db_url = f"sqlite:///{db_file.as_posix()}"
    run_migrations_upgrade(db_url, "head")
    token = generate_launch_token()
    settings = GuardianSettings(
        _env_file=None,
        app_env="test",
        require_auth=True,
        api_auth_token=SecretStr(token),
        database_url=db_url,
    )
    app = create_app(settings=settings, enable_file_logging=False, auto_create_tables=False)
    headers = {"Authorization": f"Bearer {token}", "X-Correlation-ID": "mon-test-1"}
    return TestClient(app), headers


@pytest.mark.api
def test_selectable_monitors_process_aware_sleep_and_redaction(tmp_path: Path) -> None:
    project_dir = tmp_path / "mon-proj"
    project_dir.mkdir()
    (project_dir / "pyproject.toml").write_text("[project]\nname='mon'\n", encoding="utf-8")
    logs_dir = project_dir / "logs"
    logs_dir.mkdir()
    (logs_dir / "app.log").write_text(
        "INFO ok\nERROR crash with Bearer super_secret_token_9999\n",
        encoding="utf-8",
    )

    # Pick an unused local port to trigger process-aware idle sleep.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        unused_port = int(s.getsockname()[1])

    client, headers = _setup_client(tmp_path)
    with client:
        res = client.post(
            "/api/v1/projects",
            json={"root_path": str(project_dir)},
            headers=headers,
        )
        assert res.status_code == 201
        project_id = res.json()["id"]

        # Enable only logs & port (disable processes, config drift, resources), keep process-aware.
        ctrl = client.patch(
            f"/api/v1/projects/{project_id}/controls",
            json={
                "monitors": {
                    "watch_processes": False,
                    "process_patterns": [],
                    "watch_ports": True,
                    "ports": [unused_port],
                    "watch_logs": True,
                    "log_paths": ["logs/app.log", "../outside.log"],
                    "log_filter_regex": None,
                    "watch_http_health": False,
                    "health_urls": [],
                    "health_interval_sec": 30,
                    "watch_db_probe": False,
                    "watch_config_git_drift": False,
                    "watch_otlp": False,
                    "watch_resources": False,
                    "cpu_threshold_pct": 85,
                    "ram_threshold_mb": 2048,
                }
            },
            headers=headers,
        )
        assert ctrl.status_code == 200

        # Non-forced check sleeps because unused_port is not active (process-aware).
        slept_check = client.post(
            f"/api/v1/projects/{project_id}/monitoring/check",
            headers=headers,
        )
        assert slept_check.status_code == 200
        assert slept_check.json()["slept"] is True
        assert slept_check.json()["sleep_reason"] == "process_aware_idle"

        # Forced check (Check Now) runs ONLY checked monitors (port + logs).
        forced_check = client.post(
            f"/api/v1/projects/{project_id}/monitoring/check?force=true",
            headers=headers,
        )
        assert forced_check.status_code == 200
        body = forced_check.json()
        assert body["slept"] is False
        res_types = {r["resource_type"] for r in body["resources"]}
        assert res_types == {"port", "log_file"}

        # Log observation must redact secret token; traversal path marked error.
        log_obs = [o for o in body["observations"] if o["collector"] == "log_analysis"]
        assert len(log_obs) == 1
        assert "super_secret_token_9999" not in log_obs[0]["summary"]
        assert REDACTED in log_obs[0]["summary"]

        traversal_res = [r for r in body["resources"] if r["target"] == "../outside.log"]
        assert traversal_res[0]["status"] == "error"

        # OTLP fails closed when watch_otlp is False.
        otlp_denied = client.post(
            "/api/v1/telemetry/otlp",
            json={
                "project_id": project_id,
                "service_name": "api",
                "severity": "error",
                "message": "fail",
            },
            headers=headers,
        )
        assert otlp_denied.status_code == 403

        # Host budget endpoint returns live laptop stats.
        budget = client.get("/api/v1/monitoring/host-budget", headers=headers)
        assert budget.status_code == 200
        assert budget.json()["guardian_rss_mb"] > 0


@pytest.mark.api
def test_http_health_and_opt_in_otlp_ingestion(tmp_path: Path) -> None:
    class _OkHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, format: str, *args: object) -> None:
            return

    server = HTTPServer(("127.0.0.1", 0), _OkHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        project_dir = tmp_path / "web-proj"
        project_dir.mkdir()
        client, headers = _setup_client(tmp_path)
        with client:
            created = client.post(
                "/api/v1/projects",
                json={"root_path": str(project_dir)},
                headers=headers,
            )
            project_id = created.json()["id"]

            client.patch(
                f"/api/v1/projects/{project_id}/controls",
                json={
                    "monitors": {
                        "watch_processes": False,
                        "process_patterns": [],
                        "watch_ports": False,
                        "ports": [],
                        "watch_logs": False,
                        "log_paths": [],
                        "log_filter_regex": None,
                        "watch_http_health": True,
                        "health_urls": [f"http://127.0.0.1:{port}/health", "https://example.com"],
                        "health_interval_sec": 15,
                        "watch_db_probe": False,
                        "watch_config_git_drift": False,
                        "watch_otlp": True,
                        "watch_resources": False,
                        "cpu_threshold_pct": 85,
                        "ram_threshold_mb": 2048,
                    }
                },
                headers=headers,
            )

            check = client.post(
                f"/api/v1/projects/{project_id}/monitoring/check?force=true",
                headers=headers,
            )
            assert check.status_code == 200
            http_res = check.json()["resources"]
            ok_entry = next(r for r in http_res if f":{port}/health" in r["target"])
            ssrf_entry = next(r for r in http_res if "example.com" in r["target"])
            assert ok_entry["status"] == "healthy"
            assert ssrf_entry["status"] == "error"

            otlp_ok = client.post(
                "/api/v1/telemetry/otlp",
                json={
                    "project_id": project_id,
                    "service_name": "worker",
                    "severity": "error",
                    "message": "Crash with sk-proj-abcdefghijklmnop1234",
                    "attributes": {"api_key": "should-be-masked"},
                },
                headers=headers,
            )
            assert otlp_ok.status_code == 201
            obs = otlp_ok.json()
            assert "sk-proj-" not in obs["summary"]
            assert obs["metrics"]["api_key"] == REDACTED
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.unit
def test_watchdog_observer_filters_ignored_paths(tmp_path: Path) -> None:
    proj = tmp_path / "watch-proj"
    proj.mkdir()
    (proj / "node_modules").mkdir()
    (proj / "src").mkdir()

    watcher = ProjectFileWatcher(proj, ["node_modules/**", ".git/**"])
    watcher.start()
    try:
        time.sleep(0.15)
        (proj / "node_modules" / "ignored.js").write_text("x", encoding="utf-8")
        (proj / "src" / "app.py").write_text("print('hi')\n", encoding="utf-8")
        time.sleep(0.3)
        events = watcher.drain_events()
    finally:
        watcher.stop()

    assert not any("node_modules" in e for e in events)
    assert any("src/app.py" in e for e in events)


@pytest.mark.unit
def test_battery_pause_logic() -> None:
    budget = read_host_resource_budget(pause_on_high_ram=True, ram_threshold_pct=1)
    assert budget.sandbox_paused is True
    assert budget.pause_reason is not None
