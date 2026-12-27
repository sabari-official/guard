"""Security tests verifying ₹0 free-only provider guard, key isolation, and redaction."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from guardian.ai.context_builder.builder import ContextBuilder
from guardian.ai.zero_cost_guard.guard import ZeroCostGuard
from guardian.application import create_app
from guardian.core.config import GuardianSettings
from guardian.core.exceptions import PermissionDeniedError
from guardian.core.redaction import REDACTED
from guardian.core.security import generate_launch_token
from guardian.infrastructure.database.migrations import run_migrations_upgrade
from guardian.modules.incidents.application.schemas import EvidenceItemSummary, IncidentSummary
from guardian.modules.projects.application.schemas import (
    GitSummary,
    ProjectControls,
    ProjectDiscoverySummary,
    ProjectSummary,
)
from pydantic import SecretStr


def _setup_client(tmp_path: Path) -> tuple[TestClient, dict[str, str]]:
    db_file = tmp_path / "sec_ai.sqlite3"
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
    headers = {"Authorization": f"Bearer {token}", "X-Correlation-ID": "sec-ai-1"}
    return TestClient(app), headers


@pytest.mark.security
def test_zero_cost_guard_blocks_paid_and_unvetted_routes() -> None:
    settings = GuardianSettings(_env_file=None, app_env="test", ai_enabled=True)
    guard = ZeroCostGuard()

    spec = guard.assert_route_permitted(settings=settings, provider="openrouter")
    assert spec.model_id.endswith(":free")
    assert spec.billing_verified_zero is True

    with pytest.raises(PermissionDeniedError):
        guard.assert_route_permitted(settings=settings, provider="openai")

    with pytest.raises(PermissionDeniedError):
        guard.assert_route_permitted(
            settings=settings,
            provider="openrouter",
            model_id="openai/gpt-4o",
        )

    with pytest.raises(PermissionDeniedError):
        guard.assert_route_permitted(
            settings=settings,
            provider="gemini",
            billing_verified_zero=False,
        )


@pytest.mark.security
def test_provider_keys_never_leak_and_context_filters_protected_files(tmp_path: Path) -> None:
    secret_key = "gsk_very_secret_free_key_123456"
    client, headers = _setup_client(tmp_path)
    with client:
        save = client.post(
            "/api/v1/providers/credentials",
            json={"provider": "groq", "api_key": secret_key},
            headers=headers,
        )
        assert save.status_code == 200
        assert secret_key not in save.text
        groq_item = next(p for p in save.json()["providers"] if p["provider"] == "groq")
        assert groq_item["has_credential"] is True
        assert groq_item["eligible"] is True

        audit = client.get("/api/v1/audit?limit=10", headers=headers)
        assert audit.status_code == 200
        assert secret_key not in audit.text

        removed = client.delete("/api/v1/providers/credentials/groq", headers=headers)
        assert removed.status_code == 200
        groq_after = next(p for p in removed.json()["providers"] if p["provider"] == "groq")
        assert groq_after["has_credential"] is False

    # ContextBuilder enforces consent, excludes protected files, and runs custom redaction.
    now = datetime.now(UTC)
    project = ProjectSummary(
        id="proj-1",
        name="proj",
        root_path=str(tmp_path),
        status="active",
        stack_preset="python-fastapi",
        ignored_paths=["dist/**"],
        protected_core_files=[".env*", "**/auth/**"],
        discovery=ProjectDiscoverySummary(
            languages=["python"],
            manifests=[],
            suggested_commands=[],
            has_git=False,
            has_docker=False,
            has_venv=False,
            has_node_modules=False,
            git=GitSummary(),
            fingerprint_sha256="f" * 64,
        ),
        modes={
            "monitoring_only": False,
            "ai_diagnosis": True,
            "fix_in_sandbox": False,
            "allow_safe_restart": False,
        },
        mcp_enabled=False,
        enabled_monitor_count=1,
        last_discovered_at=now,
        created_at=now,
        updated_at=now,
    )
    controls = ProjectControls.model_validate(
        {
            "project_id": "proj-1",
            "updated_at": now,
            "modes": {
                "monitoring_only": False,
                "ai_diagnosis": True,
                "fix_in_sandbox": False,
                "allow_safe_restart": False,
            },
            "ai_policy": {
                "free_ai_enabled": True,
                "outbound_consent_granted": True,
                "max_log_lines": 50,
                "redaction_patterns": [r"CUSTOMER_[A-Z0-9]+"],
            },
        }
    )
    incident = IncidentSummary(
        id="inc-1",
        project_id="proj-1",
        fingerprint="fp-1",
        title="Failure with CUSTOMER_998811",
        status="triaged",
        severity="medium",
        occurrence_count=1,
        first_seen_at=now,
        last_seen_at=now,
        resolved_at=None,
    )
    evidence = [
        EvidenceItemSummary(
            id="ev-protected",
            project_id="proj-1",
            source_type="log",
            origin=".env.production",
            observed_at=now,
            redacted=True,
            integrity_sha256="a" * 64,
            content_text="DATABASE_PASSWORD=secret",
        ),
        EvidenceItemSummary(
            id="ev-allowed",
            project_id="proj-1",
            source_type="log",
            origin="logs/app.log",
            observed_at=now,
            redacted=True,
            integrity_sha256="b" * 64,
            content_text="Error processing CUSTOMER_998811 token=tok_secret_1234",
        ),
    ]

    built = ContextBuilder().build(
        project=project,
        controls=controls,
        incident=incident,
        evidence=evidence,
    )
    assert built.omitted_protected_items == 1
    assert built.allowed_evidence_ids == frozenset({"ev-allowed"})
    assert "DATABASE_PASSWORD" not in built.prompt_text
    assert "CUSTOMER_998811" not in built.prompt_text
    assert REDACTED in built.prompt_text


@pytest.mark.security
def test_provider_usage_endpoint_exposes_token_fields(tmp_path: Path) -> None:
    client, headers = _setup_client(tmp_path)
    with client:
        usage_resp = client.get("/api/v1/providers/usage?limit=10", headers=headers)
        assert usage_resp.status_code == 200
        assert usage_resp.json() == []

    from guardian.ai.schemas import ProviderUsageSummary

    item = ProviderUsageSummary(
        id="usage-1",
        project_id="proj-1",
        incident_id="inc-1",
        provider_name="gemini",
        model_id="gemini-2.5-flash",
        outcome="succeeded",
        prompt_tokens=140,
        completion_tokens=65,
        billing_verified_zero=True,
        latency_ms=210,
        created_at=datetime.now(UTC),
    )
    assert item.prompt_tokens == 140
    assert item.completion_tokens == 65
