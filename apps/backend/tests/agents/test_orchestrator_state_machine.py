"""Tests for central AI orchestrator, role contracts, failover, and queuing (VAL-005)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from guardian.ai.adapters.clients import ProviderCompletion
from guardian.ai.zero_cost_guard.guard import FreeRouteSpec
from guardian.application import create_app
from guardian.core.config import GuardianSettings
from guardian.core.exceptions import QuotaExhaustedError
from guardian.core.security import generate_launch_token
from guardian.infrastructure.database.migrations import run_migrations_upgrade
from pydantic import SecretStr


class _FakeProviderClient:
    """Offline mock FreeProviderClient testing failover, grounding, and role calls."""

    def __init__(self, *, fail_gemini: bool = False, hallucinate_ref: bool = False) -> None:
        self.calls: list[str] = []
        self.fail_gemini = fail_gemini
        self.hallucinate_ref = hallucinate_ref

    def complete_structured(
        self,
        *,
        route: FreeRouteSpec,
        system_prompt: str,
        user_prompt: str,
        api_key: str,
        timeout_sec: float = 15.0,
    ) -> ProviderCompletion:
        _ = system_prompt, api_key, timeout_sec
        self.calls.append(route.provider)

        if self.fail_gemini and route.provider == "gemini":
            raise QuotaExhaustedError("Gemini free RPM exhausted")

        role_match = re.search(r"Role:\s*(\w+)", user_prompt)
        inc_match = re.search(r"Incident ID:\s*([^\n]+)", user_prompt)
        ev_match = re.search(r"Allowed evidence_refs:\s*(\[[^\]]*\])", user_prompt)
        role = role_match.group(1) if role_match else "diagnosis"
        incident_id = inc_match.group(1).strip() if inc_match else "inc-1"
        allowed_refs = json.loads(ev_match.group(1).replace("'", '"')) if ev_match else []
        cited_refs = ["ev-hallucinated"] if self.hallucinate_ref else allowed_refs

        payload = {
            "task_id": f"task-{role}",
            "incident_id": incident_id,
            "role": role,
            "summary": f"{role.title()} assessment grounded in observed output.",
            "claims": [f"Verified signal in {role} step"],
            "evidence_refs": cited_refs,
            "alternatives": ["Intermittent transient fault"],
            "confidence": 0.82,
            "recommended_next_step": "Reproduce failing command in isolated sandbox.",
            "limitations": [],
        }
        return ProviderCompletion(
            provider=route.provider,
            model_id=route.model_id,
            text=json.dumps(payload),
            prompt_tokens=40,
            completion_tokens=30,
            latency_ms=12,
        )


def _setup_project_and_incident(
    tmp_path: Path,
    *,
    fake_client: _FakeProviderClient,
    log_line: str = "ERROR obscure failure without standard signature xyz_991\n",
) -> tuple[TestClient, dict[str, str], str, str]:
    db_file = tmp_path / "orch.sqlite3"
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
        ai_enabled=True,
        paid_providers_allowed=False,
    )
    app = create_app(settings=settings, enable_file_logging=False, auto_create_tables=False)
    app.state.provider_client = fake_client
    headers = {"Authorization": f"Bearer {token}", "X-Correlation-ID": "orch-test-1"}
    client = TestClient(app)

    proj_dir = tmp_path / "proj"
    proj_dir.mkdir()
    (proj_dir / "pyproject.toml").write_text("[project]\nname='orch'\n", encoding="utf-8")
    (proj_dir / "logs").mkdir()
    (proj_dir / "logs" / "app.log").write_text(log_line, encoding="utf-8")

    with client:
        proj_res = client.post(
            "/api/v1/projects",
            json={"root_path": str(proj_dir)},
            headers=headers,
        )
        assert proj_res.status_code == 201
        project_id = proj_res.json()["id"]

        ctrl_res = client.patch(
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
                    "ram_pause_threshold_pct": 80,
                    "anti_flap_failures": 1,
                    "anti_flap_window_sec": 300,
                    "quiet_hours_enabled": False,
                },
                "ai_policy": {
                    "free_ai_enabled": True,
                    "deterministic_first": True,
                    "daily_quota_cap": 10,
                    "cooldown_minutes": 10,
                    "max_log_lines": 50,
                    "redaction_patterns": [],
                    "outbound_consent_granted": True,
                },
            },
            headers=headers,
        )
        assert ctrl_res.status_code == 200

        chk = client.post(
            f"/api/v1/projects/{project_id}/monitoring/check?force=true",
            headers=headers,
        )
        assert chk.status_code == 200
        incidents = client.get(f"/api/v1/incidents?project_id={project_id}", headers=headers).json()
        assert len(incidents) == 1
        return client, headers, project_id, incidents[0]["id"]


@pytest.mark.api
def test_orchestrator_four_role_failover_and_deterministic_first(tmp_path: Path) -> None:
    fake = _FakeProviderClient(fail_gemini=True)
    client, headers, project_id, incident_id = _setup_project_and_incident(
        tmp_path,
        fake_client=fake,
    )
    with client:
        # Save both Gemini (will 429) and Groq (will succeed on failover).
        assert (
            client.post(
                "/api/v1/providers/credentials",
                json={"provider": "gemini", "api_key": "AIzaSyFakeKeyForTestOnly123456"},
                headers=headers,
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/v1/providers/credentials",
                json={"provider": "groq", "api_key": "gsk_fake_key_for_test_12345678"},
                headers=headers,
            ).status_code
            == 200
        )

        # Runs 4 sequential roles and automatically fails over gemini -> groq.
        res = client.post(
            f"/api/v1/incidents/{incident_id}/orchestrate",
            json={"topology": "four_role_sequential", "bypass_deterministic": False},
            headers=headers,
        )
        assert res.status_code == 200
        run = res.json()
        assert run["status"] == "completed"
        assert run["roles_executed"] == 4
        assert [step["role"] for step in run["steps"]] == [
            "triage",
            "diagnosis",
            "repair",
            "verification",
        ]
        assert run["provider_name"] == "groq"
        assert run["diagnosis_id"] is not None

        # Verify cooldown blocks immediate repeat run cleanly (queued, 0 new calls).
        calls_before = len(fake.calls)
        res2 = client.post(
            f"/api/v1/incidents/{incident_id}/orchestrate",
            json={"topology": "four_role_sequential", "bypass_deterministic": False},
            headers=headers,
        )
        assert res2.status_code == 200
        assert res2.json()["status"] == "queued"
        assert "cooldown" in (res2.json()["queued_reason"] or "").lower()
        assert len(fake.calls) == calls_before

        # Check usage records all have billing_verified_zero=True.
        usage = client.get(
            f"/api/v1/providers/usage?project_id={project_id}",
            headers=headers,
        ).json()
        assert len(usage) >= 5
        assert all(row["billing_verified_zero"] is True for row in usage)


@pytest.mark.api
def test_deterministic_first_short_circuits_zero_ai_tokens(tmp_path: Path) -> None:
    fake = _FakeProviderClient()
    client, headers, _project_id, incident_id = _setup_project_and_incident(
        tmp_path,
        fake_client=fake,
        log_line="ERROR ModuleNotFoundError: No module named 'sqlalchemy'\n",
    )
    with client:
        client.post(
            "/api/v1/providers/credentials",
            json={"provider": "groq", "api_key": "gsk_fake_key_for_test_12345678"},
            headers=headers,
        )
        res = client.post(
            f"/api/v1/incidents/{incident_id}/orchestrate",
            json={"topology": "four_role_sequential", "bypass_deterministic": False},
            headers=headers,
        )
        assert res.status_code == 200
        run = res.json()
        assert run["status"] == "completed"
        assert run["model_id"] == "deterministic-local"
        assert len(fake.calls) == 0


@pytest.mark.api
def test_ungrounded_hallucination_rejected_and_missing_keys_queue(tmp_path: Path) -> None:
    fake = _FakeProviderClient(hallucinate_ref=True)
    client, headers, _project_id, incident_id = _setup_project_and_incident(
        tmp_path,
        fake_client=fake,
    )
    with client:
        # With 0 keys saved, orchestrator queues safely without error.
        queued = client.post(
            f"/api/v1/incidents/{incident_id}/orchestrate",
            json={"topology": "four_role_sequential"},
            headers=headers,
        )
        assert queued.status_code == 200
        assert queued.json()["status"] == "queued"

        # Save a key and verify hallucinated evidence_refs causes run status="failed".
        client.post(
            "/api/v1/providers/credentials",
            json={"provider": "groq", "api_key": "gsk_fake_key_for_test_12345678"},
            headers=headers,
        )
        failed = client.post(
            f"/api/v1/incidents/{incident_id}/orchestrate",
            json={"topology": "four_role_sequential"},
            headers=headers,
        )
        assert failed.status_code == 200
        assert failed.json()["status"] == "failed"
        assert failed.json()["diagnosis_id"] is None
