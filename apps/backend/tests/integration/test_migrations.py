"""Integration tests for Alembic SQLite migrations and Settings persistence (GUA-012)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from guardian.application import create_app
from guardian.core.config import GuardianSettings
from guardian.core.security import generate_launch_token
from guardian.infrastructure.database.migrations import (
    run_migrations_downgrade,
    run_migrations_upgrade,
)
from guardian.infrastructure.database.models import AuditEvent
from guardian.infrastructure.database.session import create_db_engine, create_session_factory
from pydantic import SecretStr
from sqlalchemy import inspect, select


def test_alembic_upgrade_and_downgrade_roundtrip(tmp_path: Path) -> None:
    db_file = tmp_path / "db" / "guardian.sqlite3"
    db_url = f"sqlite:///{db_file.as_posix()}"

    run_migrations_upgrade(db_url, "head")
    assert db_file.exists()

    engine = create_db_engine(db_url)
    try:
        tables = set(inspect(engine).get_table_names())
        assert {
            "app_settings",
            "audit_events",
            "projects",
            "project_controls",
            "workspace_snapshots",
            "monitored_resources",
            "observations",
            "incidents",
            "evidence_items",
            "incident_evidence",
            "diagnoses",
            "provider_usage",
            "agent_runs",
            "verification_runs",
            "repair_plans",
            "patch_artifacts",
            "approvals",
            "recovery_points",
            "version_records",
            "alembic_version",
        } <= tables
    finally:
        engine.dispose()

    run_migrations_downgrade(db_url, "base")
    engine_after = create_db_engine(db_url)
    try:
        tables_after = set(inspect(engine_after).get_table_names())
        assert "app_settings" not in tables_after
        assert "audit_events" not in tables_after
        assert "projects" not in tables_after
        assert "observations" not in tables_after
        assert "incidents" not in tables_after
        assert "evidence_items" not in tables_after
        assert "incident_evidence" not in tables_after
        assert "diagnoses" not in tables_after
        assert "provider_usage" not in tables_after
        assert "agent_runs" not in tables_after
        assert "verification_runs" not in tables_after
        assert "repair_plans" not in tables_after
        assert "patch_artifacts" not in tables_after
        assert "approvals" not in tables_after
        assert "recovery_points" not in tables_after
        assert "version_records" not in tables_after
    finally:
        engine_after.dispose()


def test_settings_patch_persists_and_records_audit_event(tmp_path: Path) -> None:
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
    headers = {"Authorization": f"Bearer {token}", "X-Correlation-ID": "settings-test-1"}

    with TestClient(app) as client:
        initial = client.get("/api/v1/settings", headers=headers)
        assert initial.status_code == 200
        assert initial.json()["theme"] == "dark"
        assert initial.json()["minimize_to_tray"] is True

        updated = client.patch(
            "/api/v1/settings",
            json={
                "start_with_windows": True,
                "theme": "high-contrast",
                "battery_pause_threshold_pct": 30,
            },
            headers=headers,
        )
        assert updated.status_code == 200
        body = updated.json()
        assert body["start_with_windows"] is True
        assert body["theme"] == "high-contrast"
        assert body["battery_pause_threshold_pct"] == 30

        # Confirm persistence across fresh request, including Daylight Blueprint theme.
        fetched = client.get("/api/v1/settings", headers=headers)
        assert fetched.status_code == 200
        assert fetched.json()["theme"] == "high-contrast"

        daylight = client.patch(
            "/api/v1/settings",
            json={"theme": "daylight"},
            headers=headers,
        )
        assert daylight.status_code == 200
        assert daylight.json()["theme"] == "daylight"

    # Verify audit event was written in SQLite.
    engine = create_db_engine(db_url)
    try:
        session = create_session_factory(engine)()
        try:
            events = session.scalars(select(AuditEvent)).all()
            assert len(events) == 2
            assert events[0].action == "settings.preferences.updated"
            assert events[1].action == "settings.preferences.updated"
            assert events[0].correlation_id == "settings-test-1"
            assert events[0].result == "success"
        finally:
            session.close()
    finally:
        engine.dispose()
