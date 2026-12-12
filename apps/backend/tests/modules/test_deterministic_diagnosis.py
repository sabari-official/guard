"""Tests for Phase 5 deterministic signature diagnosis and controlled reproduction planner."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from guardian.application import create_app
from guardian.core.config import GuardianSettings
from guardian.core.exceptions import ConflictError
from guardian.core.security import generate_launch_token
from guardian.infrastructure.database.migrations import run_migrations_upgrade
from guardian.modules.diagnosis.application.schemas import HypothesisItem
from guardian.modules.diagnosis.application.service import _validate_evidence_grounding
from guardian.modules.diagnosis.domain.signatures import match_deterministic_signatures
from guardian.modules.incidents.application.schemas import EvidenceItemSummary
from guardian.modules.projects.application.schemas import ProjectControls
from guardian.modules.reproduction.application.planner import ReproductionPlanner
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
        data_dir=tmp_path / "guardian-data",
        ai_enabled=False,
        paid_providers_allowed=False,
    )
    app = create_app(settings=settings, enable_file_logging=False, auto_create_tables=False)
    headers = {"Authorization": f"Bearer {token}", "X-Correlation-ID": "diag-test-1"}
    return TestClient(app), headers


def _evidence(ev_id: str, text: str, *, source_type: str = "log") -> EvidenceItemSummary:
    return EvidenceItemSummary(
        id=ev_id,
        project_id="proj-1",
        source_type=source_type,
        origin="logs/app.log",
        observed_at=datetime.now(UTC),
        redacted=True,
        integrity_sha256="a" * 64,
        content_text=text,
        metadata={},
    )


@pytest.mark.unit
def test_deterministic_signatures_grounding_and_uncertainty() -> None:
    ev1 = _evidence("ev-1", "ERROR listen EADDRINUSE: address already in use 127.0.0.1:8000")
    match = match_deterministic_signatures([ev1])
    assert match.signature_id == "PORT_CONFLICT"
    assert match.is_uncertain is False
    assert match.supporting_evidence_refs == ["ev-1"]
    assert match.hypotheses[0].evidence_refs == ["ev-1"]

    # Contradictory healthy observation lowers confidence & marks uncertainty.
    ev2 = _evidence("ev-2", "Health probe status 200 healthy")
    contradicted = match_deterministic_signatures([ev1, ev2])
    assert contradicted.is_uncertain is True
    assert contradicted.confidence < match.confidence
    assert contradicted.contradicting_evidence_refs == ["ev-2"]

    # Incomplete / unmatched evidence avoids inventing root cause.
    uncertain = match_deterministic_signatures([])
    assert uncertain.signature_id == "INSUFFICIENT_EVIDENCE"
    assert uncertain.is_uncertain is True
    assert uncertain.missing_evidence

    # Hallucinated evidence reference fails closed.
    with pytest.raises(ConflictError):
        _validate_evidence_grounding(
            allowed_ids={"ev-1"},
            supporting_refs=["ev-missing"],
            contradicting_refs=[],
            hypotheses=[
                HypothesisItem(
                    title="Fake",
                    rationale="Fake",
                    likelihood="high",
                    evidence_refs=["ev-1"],
                )
            ],
        )


@pytest.mark.unit
def test_controlled_reproduction_planner_respects_mode_and_allowlist() -> None:
    planner = ReproductionPlanner()
    ev = [_evidence("ev-1", "ModuleNotFoundError: No module named 'fastapi'")]

    readonly_controls = ProjectControls(
        project_id="proj-1",
        updated_at=datetime.now(UTC),
    )
    readonly_plan = planner.build_plan(
        evidence=ev,
        controls=readonly_controls,
        suggested_commands=["pytest -q"],
    )
    assert readonly_plan.reproducible is False
    assert readonly_plan.mode == "dry-run-plan"
    assert readonly_plan.command == "pytest -q"
    assert readonly_plan.blocked_reason is not None

    sandbox_controls = ProjectControls.model_validate(
        {
            "project_id": "proj-1",
            "updated_at": datetime.now(UTC),
            "modes": {
                "monitoring_only": False,
                "ai_diagnosis": False,
                "fix_in_sandbox": True,
                "allow_safe_restart": False,
            },
            "sandbox": {"allowed_commands": ["pytest -q"]},
        }
    )
    sandbox_plan = planner.build_plan(
        evidence=ev,
        controls=sandbox_controls,
        suggested_commands=["pytest -q"],
    )
    assert sandbox_plan.reproducible is True
    assert sandbox_plan.mode == "sandbox-ready"
    assert sandbox_plan.command == "pytest -q"
    assert sandbox_plan.blocked_reason is None


@pytest.mark.api
def test_incident_analyze_and_timeline_endpoints_without_ai(tmp_path: Path) -> None:
    project_dir = tmp_path / "diag-proj"
    project_dir.mkdir()
    (project_dir / "pyproject.toml").write_text("[project]\nname='diag'\n", encoding="utf-8")
    logs_dir = project_dir / "logs"
    logs_dir.mkdir()
    (logs_dir / "app.log").write_text(
        "ERROR ModuleNotFoundError: No module named 'httpx'\n",
        encoding="utf-8",
    )

    client, headers = _setup_client(tmp_path)
    with client:
        proj_res = client.post(
            "/api/v1/projects",
            json={"root_path": str(project_dir)},
            headers=headers,
        )
        assert proj_res.status_code == 201
        project_id = proj_res.json()["id"]

        ctrl_res = client.patch(
            f"/api/v1/projects/{project_id}/controls",
            json={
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
        incident_id = incidents[0]["id"]

        analyze_res = client.post(
            f"/api/v1/incidents/{incident_id}/analyze",
            json={"force_refresh": False},
            headers=headers,
        )
        assert analyze_res.status_code == 200
        diag = analyze_res.json()
        assert diag["source"] == "deterministic"
        assert diag["signature_id"] == "MISSING_DEPENDENCY"
        assert diag["is_uncertain"] is False
        assert len(diag["supporting_evidence_refs"]) == 1
        assert diag["reproduction_plan"]["mode"] == "dry-run-plan"

        # Deterministic match transitioned incident to diagnosed and separated layers in timeline.
        timeline_res = client.get(f"/api/v1/incidents/{incident_id}/timeline", headers=headers)
        assert timeline_res.status_code == 200
        timeline = timeline_res.json()
        assert timeline["incident"]["status"] == "diagnosed"
        assert len(timeline["observed_facts"]) == 1
        assert len(timeline["diagnoses"]) == 1
        assert timeline["diagnoses"][0]["id"] == diag["id"]
        assert (
            timeline["diagnoses"][0]["supporting_evidence_refs"][0]
            == timeline["observed_facts"][0]["id"]
        )

        # List diagnoses returns the persisted deterministic record.
        list_res = client.get(f"/api/v1/incidents/{incident_id}/diagnoses", headers=headers)
        assert list_res.status_code == 200
        assert len(list_res.json()) == 1
