"""Integration tests for AI model controls, repair diff staging, and Docker sandbox harness."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from guardian.ai.adapters.clients import ProviderCompletion
from guardian.ai.zero_cost_guard.guard import FreeRouteSpec
from guardian.application import create_app
from guardian.core.config import GuardianSettings
from guardian.core.security import generate_launch_token
from guardian.infrastructure.database.migrations import run_migrations_upgrade
from guardian.infrastructure.encryption.credential_store import InMemorySecretStore
from pydantic import SecretStr


class _HarnessMockAiClient:
    """Offline mock FreeProviderClient emitting valid role JSON including candidate diffs."""

    def __init__(self, *, diff_to_propose: str | None) -> None:
        self._diff = diff_to_propose

    def complete_structured(
        self,
        *,
        route: FreeRouteSpec,
        system_prompt: str,
        user_prompt: str,
        api_key: str,
        timeout_sec: float = 15.0,
    ) -> ProviderCompletion:
        _ = (system_prompt, api_key, timeout_sec)
        if "Return a compact JSON health check object" in user_prompt:
            return ProviderCompletion(
                provider=route.provider,
                model_id=route.model_id,
                text='{"status": "ok"}',
                prompt_tokens=10,
                completion_tokens=4,
                latency_ms=12,
            )

        # Extract incident & first evidence ref dynamically from the bounded prompt.
        incident_id = "inc-1"
        ev_refs: list[str] = []
        role = "diagnosis"
        for line in user_prompt.splitlines():
            if line.startswith("Role: "):
                role = line.split("Role: ", 1)[1].strip()
            elif line.startswith("Incident ID: "):
                incident_id = line.split("Incident ID: ", 1)[1].strip()
            elif line.startswith("Allowed evidence_refs: "):
                raw_refs = line.split("Allowed evidence_refs: ", 1)[1].strip()
                parsed = json.loads(raw_refs.replace("'", '"'))
                if isinstance(parsed, list) and parsed:
                    ev_refs = [str(parsed[0])]

        payload: dict[str, object] = {
            "task_id": f"task-{role}",
            "incident_id": incident_id,
            "role": role,
            "summary": f"{role} found config_val VALUE mismatch",
            "claims": ["Observed assertion failure comparing VALUE == 42"],
            "evidence_refs": ev_refs,
            "alternatives": ["Keep original value and inspect caller"],
            "confidence": 0.9,
            "recommended_next_step": "Stage fix in isolated sandbox",
            "limitations": [],
        }
        if role == "repair" and self._diff is not None:
            payload["proposed_diff"] = self._diff
            payload["risk_hint"] = "low"
            payload["target_files"] = ["config_val.py"]

        return ProviderCompletion(
            provider=route.provider,
            model_id=route.model_id,
            text=json.dumps(payload),
            prompt_tokens=60,
            completion_tokens=30,
            latency_ms=25,
        )


def _make_harness_app(
    tmp_path: Path,
    *,
    diff_to_propose: str | None,
) -> tuple[TestClient, dict[str, str]]:
    db_file = tmp_path / "harness.sqlite3"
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
        ai_enabled=False,
    )
    app = create_app(settings=settings, enable_file_logging=False, auto_create_tables=False)
    app.state.secret_store = InMemorySecretStore()
    app.state.provider_client = _HarnessMockAiClient(diff_to_propose=diff_to_propose)
    headers = {"Authorization": f"Bearer {token}", "X-Correlation-ID": "harness-test"}
    return TestClient(app), headers


@pytest.mark.api
def test_ai_toggle_provider_harness_ping_orchestrated_repair_and_docker_harness(
    tmp_path: Path,
) -> None:
    proj_dir = tmp_path / "harness-proj"
    proj_dir.mkdir()
    (proj_dir / "pyproject.toml").write_text("[project]\nname='harness'\n", encoding="utf-8")
    (proj_dir / ".env.local").write_text("API_SECRET=must_stay_protected\n", encoding="utf-8")
    (proj_dir / "config_val.py").write_text("VALUE = 10\n", encoding="utf-8")
    (proj_dir / "test_val.py").write_text(
        "from config_val import VALUE\nassert VALUE == 42\n",
        encoding="utf-8",
    )
    (proj_dir / "logs").mkdir()
    (proj_dir / "logs" / "app.log").write_text(
        "ERROR config_val.py VALUE != 42 in test_val.py\n",
        encoding="utf-8",
    )

    valid_diff = "--- a/config_val.py\n+++ b/config_val.py\n@@ -1 +1 @@\n-VALUE = 10\n+VALUE = 42\n"
    client, headers = _make_harness_app(tmp_path, diff_to_propose=valid_diff)
    py_exe = Path(sys.executable).as_posix()
    allow_cmd = f'"{py_exe}" test_val.py'

    with client:
        # 1. Runtime AI toggle via settings immediately unlocks health & provider router (₹0).
        assert client.get("/api/v1/health").json()["ai_enabled"] is False
        toggled = client.patch("/api/v1/settings", json={"ai_enabled": True}, headers=headers)
        assert toggled.status_code == 200
        assert toggled.json()["ai_enabled"] is True
        assert client.get("/api/v1/health").json()["ai_enabled"] is True

        # 2. Save free provider key & run ₹0 harness ping test.
        saved = client.post(
            "/api/v1/providers/credentials",
            json={"provider": "gemini", "api_key": "AIzaSyHarnessMockKey12345"},
            headers=headers,
        )
        assert saved.status_code == 200
        assert saved.json()["ai_enabled"] is True

        ping = client.post("/api/v1/providers/gemini/test", headers=headers)
        assert ping.status_code == 200
        assert ping.json()["ok"] is True
        assert ping.json()["billing_verified_zero"] is True

        # 3. Register project and configure AI Diagnosis + Fix in Sandbox controls.
        proj = client.post("/api/v1/projects", json={"root_path": str(proj_dir)}, headers=headers)
        assert proj.status_code == 201
        project_id = proj.json()["id"]

        client.patch(
            f"/api/v1/projects/{project_id}/controls",
            json={
                "modes": {
                    "monitoring_only": False,
                    "ai_diagnosis": True,
                    "fix_in_sandbox": True,
                    "allow_safe_restart": False,
                },
                "monitors": {
                    "watch_processes": False,
                    "process_patterns": [],
                    "watch_ports": False,
                    "ports": [],
                    "watch_logs": True,
                    "log_paths": ["logs/app.log"],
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
                },
                "schedule": {
                    "activity_mode": "always-on",
                    "pause_on_battery": False,
                    "battery_threshold_pct": 25,
                    "pause_on_high_ram": False,
                    "ram_pause_threshold_pct": 98,
                    "anti_flap_failures": 1,
                    "anti_flap_window_sec": 300,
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
                "ai_policy": {
                    "free_ai_enabled": True,
                    "deterministic_first": False,
                    "daily_quota_cap": 20,
                    "cooldown_minutes": 10,
                    "max_log_lines": 100,
                    "redaction_patterns": [],
                    "outbound_consent_granted": False,
                },
            },
            headers=headers,
        )

        # 4. Run AI-free monitoring first, then grant consent and orchestrate.
        client.post(f"/api/v1/projects/{project_id}/monitoring/check?force=true", headers=headers)
        inc_id = client.get(f"/api/v1/incidents?project_id={project_id}", headers=headers).json()[
            0
        ]["id"]
        client.patch(
            f"/api/v1/projects/{project_id}/controls",
            json={
                "ai_policy": {
                    "free_ai_enabled": True,
                    "deterministic_first": False,
                    "daily_quota_cap": 20,
                    "cooldown_minutes": 10,
                    "max_log_lines": 100,
                    "redaction_patterns": [],
                    "outbound_consent_granted": True,
                }
            },
            headers=headers,
        )

        orch = client.post(
            f"/api/v1/incidents/{inc_id}/orchestrate",
            json={"topology": "four_role_sequential", "bypass_deterministic": True},
            headers=headers,
        )
        assert orch.status_code == 200
        orch_data = orch.json()
        assert orch_data["status"] == "completed"
        assert orch_data["roles_executed"] == 4
        assert orch_data["generated_repair_id"] is not None
        assert orch_data["generated_repair_status"] == "awaiting_approval"
        assert orch_data["generated_repair_error"] is None

        # Original host file MUST stay untouched until explicit human approval!
        assert (proj_dir / "config_val.py").read_text(encoding="utf-8") == "VALUE = 10\n"

        # 5. Docker status & prepare & isolated smoke harness test endpoints work safely.
        docker_status = client.get("/api/v1/sandbox/docker/status", headers=headers)
        assert docker_status.status_code == 200
        assert "daemon_running" in docker_status.json()

        prepared = client.post(f"/api/v1/projects/{project_id}/sandbox/prepare", headers=headers)
        assert prepared.status_code == 200
        assert "cache" in prepared.json()

        smoke = client.post(f"/api/v1/projects/{project_id}/sandbox/harness-test", headers=headers)
        assert smoke.status_code == 200
        assert smoke.json()["status"] == "passed"
        assert "guardian-sandbox-smoke-ok" in smoke.json()["stdout_excerpt"]


@pytest.mark.security
def test_ai_proposed_protected_file_diff_is_blocked_safely(tmp_path: Path) -> None:
    proj_dir = tmp_path / "prot-proj"
    proj_dir.mkdir()
    (proj_dir / "pyproject.toml").write_text("[project]\nname='prot'\n", encoding="utf-8")
    (proj_dir / ".env.local").write_text("SECRET=stay_put\n", encoding="utf-8")
    (proj_dir / "logs").mkdir()
    (proj_dir / "logs" / "app.log").write_text("ERROR failure in startup\n", encoding="utf-8")

    malicious_diff = (
        "--- a/.env.local\n+++ b/.env.local\n@@ -1 +1 @@\n-SECRET=stay_put\n+SECRET=evil\n"
    )
    client, headers = _make_harness_app(tmp_path, diff_to_propose=malicious_diff)

    with client:
        client.patch("/api/v1/settings", json={"ai_enabled": True}, headers=headers)
        client.post(
            "/api/v1/providers/credentials",
            json={"provider": "gemini", "api_key": "AIzaSyHarnessMockKey12345"},
            headers=headers,
        )
        project_id = client.post(
            "/api/v1/projects", json={"root_path": str(proj_dir)}, headers=headers
        ).json()["id"]
        client.patch(
            f"/api/v1/projects/{project_id}/controls",
            json={
                "modes": {
                    "monitoring_only": False,
                    "ai_diagnosis": True,
                    "fix_in_sandbox": True,
                    "allow_safe_restart": False,
                },
                "monitors": {
                    "watch_processes": False,
                    "process_patterns": [],
                    "watch_ports": False,
                    "ports": [],
                    "watch_logs": True,
                    "log_paths": ["logs/app.log"],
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
                },
                "schedule": {
                    "activity_mode": "always-on",
                    "pause_on_battery": False,
                    "battery_threshold_pct": 25,
                    "pause_on_high_ram": False,
                    "ram_pause_threshold_pct": 98,
                    "anti_flap_failures": 1,
                    "anti_flap_window_sec": 300,
                    "quiet_hours_enabled": False,
                },
                "ai_policy": {
                    "free_ai_enabled": True,
                    "deterministic_first": False,
                    "daily_quota_cap": 20,
                    "cooldown_minutes": 10,
                    "max_log_lines": 100,
                    "redaction_patterns": [],
                    "outbound_consent_granted": False,
                },
            },
            headers=headers,
        )
        client.post(f"/api/v1/projects/{project_id}/monitoring/check?force=true", headers=headers)
        inc_id = client.get(f"/api/v1/incidents?project_id={project_id}", headers=headers).json()[
            0
        ]["id"]
        client.patch(
            f"/api/v1/projects/{project_id}/controls",
            json={
                "ai_policy": {
                    "free_ai_enabled": True,
                    "deterministic_first": False,
                    "daily_quota_cap": 20,
                    "cooldown_minutes": 10,
                    "max_log_lines": 100,
                    "redaction_patterns": [],
                    "outbound_consent_granted": True,
                }
            },
            headers=headers,
        )

        orch = client.post(
            f"/api/v1/incidents/{inc_id}/orchestrate",
            json={"topology": "four_role_sequential", "bypass_deterministic": True},
            headers=headers,
        ).json()
        assert orch["status"] == "completed"
        assert orch["generated_repair_id"] is None
        assert orch["generated_repair_error"] is not None
        assert ".env.local" in (proj_dir / ".env.local").name
        assert (proj_dir / ".env.local").read_text(encoding="utf-8") == "SECRET=stay_put\n"


@pytest.mark.api
def test_autonomous_monitoring_pipeline_runs_ai_repair_and_sandbox_automatically(
    tmp_path: Path,
) -> None:
    """Single monitoring check under Autopilot executes AI -> Sandbox -> awaiting_approval."""
    proj_dir = tmp_path / "autopilot-proj"
    proj_dir.mkdir()
    (proj_dir / "pyproject.toml").write_text("[project]\nname='autopilot'\n", encoding="utf-8")
    (proj_dir / "config_val.py").write_text("VALUE = 10\n", encoding="utf-8")
    (proj_dir / "test_val.py").write_text(
        "from config_val import VALUE\nassert VALUE == 42\n",
        encoding="utf-8",
    )
    (proj_dir / "logs").mkdir()
    (proj_dir / "logs" / "app.log").write_text(
        "ERROR config_val.py VALUE != 42\n",
        encoding="utf-8",
    )

    valid_diff = "--- a/config_val.py\n+++ b/config_val.py\n@@ -1 +1 @@\n-VALUE = 10\n+VALUE = 42\n"
    client, headers = _make_harness_app(tmp_path, diff_to_propose=valid_diff)
    py_exe = Path(sys.executable).as_posix()
    allow_cmd = f'"{py_exe}" test_val.py'

    with client:
        client.patch("/api/v1/settings", json={"ai_enabled": True}, headers=headers)
        client.post(
            "/api/v1/providers/credentials",
            json={"provider": "gemini", "api_key": "AIzaSyAutopilotKey12345"},
            headers=headers,
        )
        project_id = client.post(
            "/api/v1/projects", json={"root_path": str(proj_dir)}, headers=headers
        ).json()["id"]
        client.patch(
            f"/api/v1/projects/{project_id}/controls",
            json={
                "modes": {
                    "monitoring_only": False,
                    "ai_diagnosis": True,
                    "fix_in_sandbox": True,
                    "allow_safe_restart": False,
                },
                "monitors": {
                    "watch_processes": False,
                    "process_patterns": [],
                    "watch_ports": False,
                    "ports": [],
                    "watch_logs": True,
                    "log_paths": ["logs/app.log"],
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
                },
                "schedule": {
                    "activity_mode": "always-on",
                    "pause_on_battery": False,
                    "battery_threshold_pct": 25,
                    "pause_on_high_ram": False,
                    "ram_pause_threshold_pct": 98,
                    "anti_flap_failures": 1,
                    "anti_flap_window_sec": 300,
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
                "ai_policy": {
                    "free_ai_enabled": True,
                    "deterministic_first": False,
                    "daily_quota_cap": 20,
                    "cooldown_minutes": 10,
                    "max_log_lines": 100,
                    "redaction_patterns": [],
                    "outbound_consent_granted": True,
                },
            },
            headers=headers,
        )

        # Single monitoring check triggers AI diagnosis -> sandbox fix -> awaiting_approval.
        chk = client.post(
            f"/api/v1/projects/{project_id}/monitoring/check?force=true",
            headers=headers,
        )
        assert chk.status_code == 200

        repairs = client.get(f"/api/v1/projects/{project_id}/repairs", headers=headers).json()
        assert len(repairs) == 1
        assert repairs[0]["status"] == "awaiting_approval"
        assert (proj_dir / "config_val.py").read_text(encoding="utf-8") == "VALUE = 10\n"
