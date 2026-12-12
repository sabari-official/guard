"""Tests for structured knowledge search, operational analytics, retention & redacted ZIP export."""

from __future__ import annotations

import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from guardian.application import create_app
from guardian.core.config import GuardianSettings
from guardian.core.redaction import REDACTED
from guardian.core.security import generate_launch_token
from guardian.infrastructure.database.migrations import run_migrations_upgrade
from guardian.infrastructure.database.models import (
    AuditEvent,
    IncidentRecord,
    ObservationRecord,
)
from pydantic import SecretStr
from sqlalchemy import func, select


def _setup_client(tmp_path: Path) -> tuple[TestClient, dict[str, str]]:
    db_file = tmp_path / "analytics.sqlite3"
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
    headers = {"Authorization": f"Bearer {token}", "X-Correlation-ID": "ana-test-1"}
    return TestClient(app), headers


@pytest.mark.api
def test_knowledge_search_metrics_redacted_zip_export_and_retention(tmp_path: Path) -> None:
    proj_dir = tmp_path / "ana-proj"
    proj_dir.mkdir()
    (proj_dir / "pyproject.toml").write_text("[project]\nname='ana'\n", encoding="utf-8")
    (proj_dir / "logs").mkdir()
    secret_tok = "sk_live_export_secret_must_never_leak_999"
    (proj_dir / "logs" / "app.log").write_text(
        f"ERROR ModuleNotFoundError: No module named 'redis' Bearer {secret_tok}\n",
        encoding="utf-8",
    )

    client, headers = _setup_client(tmp_path)
    with client:
        p = client.post("/api/v1/projects", json={"root_path": str(proj_dir)}, headers=headers)
        assert p.status_code == 201
        project_id = p.json()["id"]

        client.patch(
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
                    "ram_pause_threshold_pct": 98,
                    "anti_flap_failures": 1,
                    "anti_flap_window_sec": 300,
                    "quiet_hours_enabled": False,
                },
            },
            headers=headers,
        )

        client.post(f"/api/v1/projects/{project_id}/monitoring/check?force=true", headers=headers)
        inc_res = client.get(f"/api/v1/incidents?project_id={project_id}", headers=headers)
        inc_id = inc_res.json()[0]["id"]
        client.post(f"/api/v1/incidents/{inc_id}/analyze", json={}, headers=headers)

        # 1. Knowledge search finds deterministic root cause without vector DB.
        search_res = client.get("/api/v1/knowledge/search?q=dependency", headers=headers)
        assert search_res.status_code == 200
        entries = search_res.json()
        assert len(entries) == 1
        assert entries[0]["signature_id"] == "MISSING_DEPENDENCY"

        # 2. Global & Per-Project operational metrics reflect open incident & signature count.
        metrics = client.get(
            f"/api/v1/analytics/metrics?project_id={project_id}",
            headers=headers,
        ).json()
        assert metrics["scope"] == "project"
        assert metrics["total_incidents"] == 1
        assert metrics["open_incidents"] == 1
        assert metrics["billing_verified_zero"] is True
        assert metrics["top_recurring_signatures"][0]["signature_id"] == "MISSING_DEPENDENCY"

        # 3. Export redacted diagnostic ZIP bundle and verify zero secrets inside every entry.
        exp_res = client.post(
            f"/api/v1/analytics/diagnostics/export?project_id={project_id}",
            headers=headers,
        )
        assert exp_res.status_code == 200
        bundle = exp_res.json()
        assert bundle["secrets_redacted"] is True
        bundle_path = Path(bundle["bundle_path"])
        assert bundle_path.is_file()

        with zipfile.ZipFile(bundle_path, "r") as zf:
            names = set(zf.namelist())
            assert {
                "manifest.json",
                "metrics.json",
                "self_health.json",
                "incidents_and_evidence.json",
                "recent_audit_events.json",
            } <= names
            joined = "\n".join(zf.read(name).decode("utf-8") for name in names)
            assert secret_tok not in joined
            assert REDACTED in joined

        # 4. Retention pruning deletes old resolved incidents/observations, keeps active & audit!
        sf = client.app.state.session_factory  # type: ignore[union-attr]
        old_dt = datetime.now(UTC) - timedelta(days=45)
        with sf() as db:
            db.add(
                IncidentRecord(
                    id="old-resolved-inc",
                    project_id=project_id,
                    fingerprint="fp-old",
                    title="Old closed incident",
                    status="resolved",
                    severity="low",
                    occurrence_count=1,
                    first_seen_at=old_dt,
                    last_seen_at=old_dt,
                    resolved_at=old_dt,
                )
            )
            db.add(
                ObservationRecord(
                    id="old-obs-1",
                    project_id=project_id,
                    collector="log",
                    severity="info",
                    signal_key="old",
                    summary="Old obs",
                    metrics_json="{}",
                    observed_at=old_dt,
                )
            )
            db.commit()

        prune = client.post(
            f"/api/v1/projects/{project_id}/retention/prune",
            json={"retention_days": 14},
            headers=headers,
        )
        assert prune.status_code == 200
        p_body = prune.json()
        assert p_body["deleted_resolved_incidents"] == 1
        assert p_body["deleted_observations"] == 1

        # Active open incident and audit trail remain preserved!
        remaining_inc = client.get(
            f"/api/v1/incidents?project_id={project_id}",
            headers=headers,
        ).json()
        assert [row["id"] for row in remaining_inc] == [inc_id]
        with sf() as db:
            audit_cnt = int(db.scalar(select(func.count(AuditEvent.id))) or 0)
            assert audit_cnt >= 3
