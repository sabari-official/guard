"""Tests for Batch 1 & 2 upgrades: watcher wake, multi-stack discovery, log clustering,
expanded signatures, change-delta correlation, AST slicing, closed-loop repair, and OTLP traces.
"""

from __future__ import annotations

import json
import re
import shutil
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from guardian.ai.adapters.clients import ProviderCompletion
from guardian.ai.context_builder.ast_slicer import (
    extract_stack_frame_targets,
    slice_source_for_context,
)
from guardian.ai.zero_cost_guard.guard import FreeRouteSpec
from guardian.application import create_app
from guardian.core.config import GuardianSettings
from guardian.core.redaction import REDACTED
from guardian.core.security import generate_launch_token
from guardian.infrastructure.database.migrations import run_migrations_upgrade
from guardian.modules.diagnosis.domain.change_delta import collect_change_delta_summary
from guardian.modules.diagnosis.domain.signatures import match_deterministic_signatures
from guardian.modules.incidents.application.schemas import EvidenceItemSummary
from guardian.modules.monitoring.application.schemas import OtlpIngestRequest
from guardian.modules.monitoring.domain.log_clustering import cluster_log_lines
from guardian.modules.monitoring.infrastructure.collectors import collect_db_probe
from guardian.modules.monitoring.infrastructure.fs_watcher import FileWatcherRegistry
from guardian.modules.monitoring.infrastructure.otlp_receiver import (
    LoopbackOtlpHttpServer,
    parse_otlp_protobuf_traces,
    parse_otlp_traces_json,
)
from guardian.modules.projects.application.discovery import discover_project_readonly
from guardian.modules.verification.application.service import evaluate_verification_outcome
from pydantic import SecretStr


def _setup_client(
    tmp_path: Path,
    *,
    ai_enabled: bool = False,
) -> tuple[TestClient, dict[str, str]]:
    db_file = tmp_path / "upgrades.sqlite3"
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
        ai_enabled=ai_enabled,
        paid_providers_allowed=False,
    )
    app = create_app(settings=settings, enable_file_logging=False, auto_create_tables=False)
    headers = {"Authorization": f"Bearer {token}", "X-Correlation-ID": "upg-test-1"}
    return TestClient(app), headers


@pytest.mark.unit
def test_multi_stack_discovery_and_compose_ports(tmp_path: Path) -> None:
    proj = tmp_path / "polyglot-repo"
    proj.mkdir()
    (proj / "go.mod").write_text("module example.com/app\ngo 1.23\n", encoding="utf-8")
    (proj / "Cargo.toml").write_text(
        "[package]\nname='worker'\nversion='0.1.0'\n",
        encoding="utf-8",
    )
    (proj / "pom.xml").write_text("<project></project>\n", encoding="utf-8")
    (proj / "App.csproj").write_text(
        "<Project Sdk='Microsoft.NET.Sdk'></Project>\n",
        encoding="utf-8",
    )
    (proj / "docker-compose.yml").write_text(
        "services:\n  db:\n    ports:\n      - '127.0.0.1:5432:5432'\n      - '8080:80'\n",
        encoding="utf-8",
    )
    pkg = proj / "packages" / "core"
    pkg.mkdir(parents=True)
    (pkg / "package.json").write_text(
        json.dumps({"name": "core", "scripts": {"test": "vitest run"}}),
        encoding="utf-8",
    )

    res = discover_project_readonly(proj)
    assert {"go", "rust", "java", "dotnet", "docker", "node"}.issubset(set(res.languages))
    assert "go test ./..." in res.suggested_commands
    assert "cargo test" in res.suggested_commands
    assert "mvn test" in res.suggested_commands
    assert "dotnet test" in res.suggested_commands
    assert "npm run test" in res.suggested_commands
    assert res.discovered_ports == [5432, 8080]


@pytest.mark.unit
def test_multi_runner_verification_parsers() -> None:
    assert evaluate_verification_outcome(
        command="cargo test",
        exit_code=0,
        timed_out=False,
        stdout="test result: ok. 12 passed; 0 failed; 1 ignored; 0 measured",
        stderr="",
        strict_gate=True,
    )[:3] == ("passed", 12, 0)

    assert evaluate_verification_outcome(
        command="go test ./...",
        exit_code=0,
        timed_out=False,
        stdout="--- PASS: TestAdd (0.00s)\n--- PASS: TestSub (0.00s)\nok  example/pkg 0.012s\n",
        stderr="",
        strict_gate=True,
    )[:3] == ("passed", 2, 0)

    assert evaluate_verification_outcome(
        command="npm run test",
        exit_code=1,
        timed_out=False,
        stdout="Tests: 1 failed, 2 skipped, 4 passed, 7 total",
        stderr="",
        strict_gate=True,
    )[:3] == ("failed", 4, 1)

    assert evaluate_verification_outcome(
        command="mvn test",
        exit_code=0,
        timed_out=False,
        stdout="Tests run: 5, Failures: 0, Errors: 0, Skipped: 1",
        stderr="",
        strict_gate=True,
    )[:3] == ("passed", 4, 0)

    assert evaluate_verification_outcome(
        command="dotnet test",
        exit_code=0,
        timed_out=False,
        stdout="Passed!  - Failed:     0, Passed:     6, Skipped:     0, Total:     6",
        stderr="",
        strict_gate=True,
    )[:3] == ("passed", 6, 0)


@pytest.mark.unit
def test_log_clustering_db_probe_and_expanded_signatures(tmp_path: Path) -> None:
    clusters = cluster_log_lines(
        [
            "ERROR req 11111111-2222-3333-4444-555555555555 failed on 127.0.0.1:8000",
            "ERROR req aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee failed on 127.0.0.1:8001",
            "ERROR KeyError: 'JWT_SECRET'",
        ]
    )
    assert len(clusters) == 2
    assert clusters[0].count == 2
    assert "<UUID>" in clusters[0].template
    assert "<ADDR>" in clusters[0].template

    # Nested SQLite detection + invalid header observation + unreachable configured DB port.
    data_sub = tmp_path / "data"
    data_sub.mkdir()
    (data_sub / "corrupt.sqlite3").write_bytes(b"not-a-valid-sqlite-header")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        unused_port = int(s.getsockname()[1])
    # Probe using a known DB port (5432 if closed, or just verify SQLite nested probe).
    batch = collect_db_probe(tmp_path, configured_ports=[unused_port])
    assert any(
        r.target == "data/corrupt.sqlite3" and r.status == "degraded" for r in batch.resources
    )
    assert any(o.signal_key == "db.invalid_header:data/corrupt.sqlite3" for o in batch.observations)

    from datetime import UTC, datetime

    now = datetime.now(UTC)

    def _ev(ev_id: str, text: str, src: str = "log") -> EvidenceItemSummary:
        return EvidenceItemSummary(
            id=ev_id,
            project_id="p1",
            source_type=src,
            origin="logs/app.log",
            observed_at=now,
            redacted=True,
            integrity_sha256="a" * 64,
            content_text=text,
            metadata={},
        )

    assert (
        match_deterministic_signatures(
            [_ev("1", "OperationalError: no such table: users")]
        ).signature_id
        == "PENDING_DB_MIGRATION"
    )
    assert (
        match_deterministic_signatures([_ev("2", "KeyError: 'API_SECRET_KEY'")]).signature_id
        == "MISSING_ENV_VAR"
    )
    assert (
        match_deterministic_signatures(
            [_ev("3", "Cannot connect to the Docker daemon at unix:///var/run/docker.sock")]
        ).signature_id
        == "CONTAINER_OR_RUNTIME_BIND_ERROR"
    )
    assert (
        match_deterministic_signatures(
            [_ev("4", "Request blocked by CORS policy: No Access-Control-Allow-Origin")]
        ).signature_id
        == "TLS_OR_CORS_LOCAL_ERROR"
    )
    assert (
        match_deterministic_signatures(
            [_ev("5", "error: unsupported engine: Node.js v22 required")]
        ).signature_id
        == "RUNTIME_VERSION_MISMATCH"
    )

    # Change-delta secondary hypothesis when change_delta evidence exists.
    with_delta = match_deterministic_signatures(
        [
            _ev("e1", "KeyError: 'STRIPE_MODE'"),
            _ev("d1", "Dirty files: src/config.py", src="change_delta"),
        ]
    )
    assert "d1" in with_delta.supporting_evidence_refs
    assert len(with_delta.hypotheses) == 2


@pytest.mark.unit
def test_ast_slicer_extracts_enclosing_function_for_failing_line(tmp_path: Path) -> None:
    src_file = tmp_path / "app.py"
    lines = ["import os", "import sys", ""]
    for i in range(1, 35):
        lines.append(f"def helper_{i}():\n    return {i}\n")
    lines.extend(
        [
            "def failing_handler(user_id: int) -> int:",
            "    total = user_id * 2",
            "    return total / 0",
        ]
    )
    src_text = "\n".join(lines)
    src_file.write_text(src_text, encoding="utf-8")
    failing_line = src_text.splitlines().index("    return total / 0") + 1

    trace = (
        f'Traceback (most recent call last):\n  File "{src_file}", line {failing_line}, '
        "in failing_handler\nZeroDivisionError: division by zero"
    )
    targets = extract_stack_frame_targets(trace, project_root=tmp_path)
    assert targets == {"app.py": failing_line}

    sliced = slice_source_for_context(
        src_text,
        rel_path="app.py",
        target_line=failing_line,
        max_lines=15,
    )
    rendered = "\n".join(text for _ln, text in sliced.lines)
    assert "def failing_handler" in rendered
    assert "return total / 0" in rendered
    assert "failing_handler(" in sliced.symbol_map


@pytest.mark.api
def test_file_watcher_registry_wakes_sleeping_project_and_change_delta_correlates(
    tmp_path: Path,
) -> None:
    git_bin = shutil.which("git")
    assert git_bin is not None

    proj = tmp_path / "git-wake-proj"
    proj.mkdir()
    (proj / "pyproject.toml").write_text("[project]\nname='wake'\n", encoding="utf-8")
    (proj / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    (proj / "logs").mkdir()
    (proj / "logs" / "app.log").write_text("ERROR KeyError: 'MISSING_KEY'\n", encoding="utf-8")

    for args in (
        ["init"],
        ["config", "user.name", "Tester"],
        ["config", "user.email", "tester@example.com"],
        ["add", "."],
        ["commit", "-m", "init"],
    ):
        subprocess.run([git_bin, *args], cwd=str(proj), check=True, capture_output=True)  # noqa: S603

    # Dirty the repo and create a protected file to ensure protected names are masked.
    (proj / "app.py").write_text("VALUE = 2\n", encoding="utf-8")
    (proj / ".env").write_text("SECRET=abc\n", encoding="utf-8")

    delta = collect_change_delta_summary(proj, protected_core_files=[".env*"])
    assert delta is not None
    assert "<protected-core-file>" in delta.changed_files
    assert "app.py" in delta.changed_files

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        unused_port = int(s.getsockname()[1])

    client, headers = _setup_client(tmp_path)
    registry = FileWatcherRegistry()
    client.app.state.watcher_registry = registry  # type: ignore[attr-defined]
    try:
        with client:
            created = client.post(
                "/api/v1/projects",
                json={"root_path": str(proj)},
                headers=headers,
            )
            assert created.status_code == 201
            pid = created.json()["id"]

            client.patch(
                f"/api/v1/projects/{pid}/controls",
                json={
                    "monitors": {
                        "watch_processes": False,
                        "process_patterns": [],
                        "watch_ports": True,
                        "ports": [unused_port],
                        "watch_logs": True,
                        "log_paths": ["logs/app.log"],
                        "log_filter_regex": None,
                        "watch_http_health": False,
                        "health_urls": [],
                        "health_interval_sec": 30,
                        "watch_db_probe": False,
                        "watch_config_git_drift": True,
                        "watch_otlp": False,
                        "watch_resources": False,
                        "cpu_threshold_pct": 85,
                        "ram_threshold_mb": 2048,
                    },
                    "schedule": {
                        "activity_mode": "process-aware",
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

            # 1st non-forced check registers watcher & sleeps (no FS events yet).
            first = client.post(f"/api/v1/projects/{pid}/monitoring/check", headers=headers)
            assert first.status_code == 200
            assert first.json()["slept"] is True

            # Edit a watched file -> watcher wakes the next non-forced check!
            time.sleep(0.15)
            (proj / "app.py").write_text("VALUE = 3\n", encoding="utf-8")
            time.sleep(0.35)

            woke = client.post(f"/api/v1/projects/{pid}/monitoring/check", headers=headers)
            assert woke.status_code == 200
            woke_body = woke.json()
            assert woke_body["slept"] is False
            assert any(r["resource_type"] == "fs_watcher" for r in woke_body["resources"])

            incidents = client.get(f"/api/v1/incidents?project_id={pid}", headers=headers).json()
            assert incidents
            detail = client.get(
                f"/api/v1/incidents/{incidents[0]['id']}",
                headers=headers,
            ).json()
            assert any(ev["source_type"] == "change_delta" for ev in detail["evidence"])
    finally:
        registry.stop_all()


class _IterativeRepairProviderClient:
    """Mock provider whose first repair diff fails sandbox tests, then fixes it on retry."""

    def __init__(self) -> None:
        self.repair_attempts = 0
        self.saw_failure_feedback = False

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
        role_match = re.search(r"Role:\s*(\w+)", user_prompt)
        inc_match = re.search(r"Incident ID:\s*([^\n]+)", user_prompt)
        ev_match = re.search(r"Allowed evidence_refs:\s*(\[[^\]]*\])", user_prompt)
        role = role_match.group(1) if role_match else "diagnosis"
        incident_id = inc_match.group(1).strip() if inc_match else "inc-1"
        allowed_refs = json.loads(ev_match.group(1).replace("'", '"')) if ev_match else []

        payload: dict[str, object] = {
            "task_id": f"task-{role}",
            "incident_id": incident_id,
            "role": role,
            "summary": f"{role} output",
            "claims": ["Grounded in observed trace"],
            "evidence_refs": allowed_refs,
            "alternatives": [],
            "confidence": 0.9,
            "recommended_next_step": "Verify patch in sandbox.",
            "limitations": [],
        }

        if role == "repair":
            self.repair_attempts += 1
            if "Previous Sandbox Failure Feedback" in user_prompt:
                self.saw_failure_feedback = True
                payload["proposed_diff"] = (
                    "--- a/calc.py\n+++ b/calc.py\n@@ -1 +1 @@\n-VAL = 41\n+VAL = 42\n"
                )
            else:
                payload["proposed_diff"] = (
                    "--- a/calc.py\n+++ b/calc.py\n@@ -1 +1 @@\n-VAL = 41\n+VAL = 40\n"
                )
            payload["risk_hint"] = "low"
            payload["target_files"] = ["calc.py"]

        return ProviderCompletion(
            provider=route.provider,
            model_id=route.model_id,
            text=json.dumps(payload),
            prompt_tokens=50,
            completion_tokens=40,
            latency_ms=10,
        )


@pytest.mark.api
def test_closed_loop_sandbox_self_correction_refines_failed_patch(tmp_path: Path) -> None:
    proj = tmp_path / "loop-proj"
    proj.mkdir()
    (proj / "pyproject.toml").write_text("[project]\nname='loop'\n", encoding="utf-8")
    (proj / "calc.py").write_text("VAL = 41\n", encoding="utf-8")
    (proj / "test_calc.py").write_text(
        "from calc import VAL\nassert VAL == 42, f'Expected 42 got {VAL}'\n",
        encoding="utf-8",
    )
    (proj / "logs").mkdir()
    (proj / "logs" / "app.log").write_text(
        "ERROR obscure calc mismatch fault xyz_777\n",
        encoding="utf-8",
    )
    py_exe = Path(sys.executable).as_posix()
    allow_cmd = f'"{py_exe}" test_calc.py'

    fake_ai = _IterativeRepairProviderClient()
    client, headers = _setup_client(tmp_path, ai_enabled=True)
    client.app.state.provider_client = fake_ai  # type: ignore[attr-defined]

    with client:
        proj_res = client.post("/api/v1/projects", json={"root_path": str(proj)}, headers=headers)
        pid = proj_res.json()["id"]

        client.patch(
            f"/api/v1/projects/{pid}/controls",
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
                    "max_log_lines": 80,
                    "redaction_patterns": [],
                    "outbound_consent_granted": True,
                },
            },
            headers=headers,
        )
        client.post(f"/api/v1/projects/{pid}/monitoring/check?force=true", headers=headers)
        incidents = client.get(f"/api/v1/incidents?project_id={pid}", headers=headers).json()
        assert len(incidents) == 1
        inc_id = incidents[0]["id"]

        client.post(
            "/api/v1/providers/credentials",
            json={"provider": "groq", "api_key": "gsk_test_fake_key_12345678"},
            headers=headers,
        )
        orch = client.post(
            f"/api/v1/incidents/{inc_id}/orchestrate",
            json={"topology": "four_role_sequential", "bypass_deterministic": True},
            headers=headers,
        )
        assert orch.status_code == 200
        body = orch.json()
        assert fake_ai.repair_attempts == 2
        assert fake_ai.saw_failure_feedback is True
        assert body["generated_repair_error"] is None, body
        assert body["generated_repair_status"] == "awaiting_approval"
        assert body["generated_repair_id"] is not None

        repair_detail = client.get(
            f"/api/v1/repairs/{body['generated_repair_id']}",
            headers=headers,
        ).json()
        assert repair_detail["latest_patch"]["parent_patch_sha256"] is not None
        assert "VAL = 42" in repair_detail["latest_patch"]["diff_text"]
        assert repair_detail["verification_run"]["status"] == "passed"
        # Host workspace remains untouched!
        assert (proj / "calc.py").read_text(encoding="utf-8") == "VAL = 41\n"


def _encode_varint(val: int) -> bytes:
    out = bytearray()
    while True:
        b = val & 0x7F
        val >>= 7
        if val:
            out.append(b | 0x80)
        else:
            out.append(b)
            break
    return bytes(out)


def _pb_bytes(field_num: int, data: bytes) -> bytes:
    return _encode_varint((field_num << 3) | 2) + _encode_varint(len(data)) + data


def _pb_fixed64(field_num: int, val: int) -> bytes:
    return _encode_varint((field_num << 3) | 1) + struct.pack("<Q", val)


def _pb_varint(field_num: int, val: int) -> bytes:
    return _encode_varint((field_num << 3) | 0) + _encode_varint(val)


def _pb_kv(key: str, val: str) -> bytes:
    any_val = _pb_bytes(1, val.encode("utf-8"))
    return _pb_bytes(1, key.encode("utf-8")) + _pb_bytes(2, any_val)


@pytest.mark.api
def test_standard_otlp_json_protobuf_traces_and_loopback_receiver(tmp_path: Path) -> None:
    proj = tmp_path / "otlp-proj"
    proj.mkdir()
    client, headers = _setup_client(tmp_path)

    with client:
        created = client.post("/api/v1/projects", json={"root_path": str(proj)}, headers=headers)
        pid = created.json()["id"]

        client.patch(
            f"/api/v1/projects/{pid}/controls",
            json={
                "monitors": {
                    "watch_processes": False,
                    "process_patterns": [],
                    "watch_ports": False,
                    "ports": [],
                    "watch_logs": False,
                    "log_paths": [],
                    "log_filter_regex": None,
                    "watch_http_health": False,
                    "health_urls": [],
                    "health_interval_sec": 30,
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

        # 1. Standard OTLP/HTTP JSON trace payload with root + failing child span.
        otlp_json: dict[str, object] = {
            "resourceSpans": [
                {
                    "resource": {
                        "attributes": [
                            {"key": "service.name", "value": {"stringValue": "checkout-api"}},
                            {"key": "guardian.project_id", "value": {"stringValue": pid}},
                        ]
                    },
                    "scopeSpans": [
                        {
                            "spans": [
                                {
                                    "traceId": "4bf92f3577b34da6a3ce929d0e0e4736",
                                    "spanId": "00f067aa0ba902b7",
                                    "name": "GET /checkout",
                                    "startTimeUnixNano": "1000000000",
                                    "endTimeUnixNano": "1050000000",
                                    "status": {"code": 1},
                                },
                                {
                                    "traceId": "4bf92f3577b34da6a3ce929d0e0e4736",
                                    "spanId": "11f067aa0ba902b8",
                                    "parentSpanId": "00f067aa0ba902b7",
                                    "name": "db.query",
                                    "startTimeUnixNano": "1010000000",
                                    "endTimeUnixNano": "1045000000",
                                    "status": {
                                        "code": 2,
                                        "message": "DB fail Bearer secret_token_xyz99",
                                    },
                                },
                            ]
                        }
                    ],
                }
            ]
        }
        parsed_json = parse_otlp_traces_json(otlp_json)
        assert len(parsed_json) == 2

        resp = client.post(
            "/api/v1/telemetry/otlp/v1/traces",
            json=otlp_json,
            headers=headers,
        )
        assert resp.status_code == 201
        assert len(resp.json()) == 2

        traces_resp = client.get(
            f"/api/v1/projects/{pid}/monitoring/traces",
            headers=headers,
        )
        assert traces_resp.status_code == 200
        traces = traces_resp.json()
        assert len(traces) == 1
        assert traces[0]["has_error"] is True
        assert traces[0]["root_span"] == "GET /checkout"
        assert len(traces[0]["spans"]) == 2
        assert traces[0]["spans"][1]["offset_ms"] == 10.0
        assert REDACTED in traces[0]["spans"][1]["summary"]
        assert "secret_token_xyz99" not in traces[0]["spans"][1]["summary"]

        # 2. Pure-Python OTLP Protobuf wire decoder & LoopbackOtlpHttpServer on ephemeral port.
        pb_span = (
            _pb_bytes(1, bytes.fromhex("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"))
            + _pb_bytes(2, bytes.fromhex("bbbbbbbbbbbbbbbb"))
            + _pb_bytes(5, b"pb.worker.task")
            + _pb_fixed64(7, 2_000_000_000)
            + _pb_fixed64(8, 2_025_000_000)
            + _pb_bytes(15, _pb_bytes(2, b"ok") + _pb_varint(3, 1))
        )
        pb_resource = _pb_bytes(1, _pb_kv("service.name", "pb-worker")) + _pb_bytes(
            1, _pb_kv("guardian.project_id", pid)
        )
        pb_req = _pb_bytes(1, _pb_bytes(1, pb_resource) + _pb_bytes(2, _pb_bytes(2, pb_span)))
        decoded = parse_otlp_protobuf_traces(pb_req)
        assert len(decoded) == 1
        assert decoded[0].span_name == "pb.worker.task"
        assert decoded[0].duration_ms == 25.0

        ingested_via_loopback: list[OtlpIngestRequest] = []

        def _record_loopback(items: list[OtlpIngestRequest]) -> int:
            ingested_via_loopback.extend(items)
            return len(items)

        srv = LoopbackOtlpHttpServer(
            port=0,
            on_ingest=_record_loopback,
        )
        srv.start()
        try:
            with httpx.Client(timeout=3.0) as hc:
                r = hc.post(
                    f"http://127.0.0.1:{srv.bound_port}/v1/traces",
                    content=pb_req,
                    headers={"Content-Type": "application/x-protobuf"},
                )
            assert r.status_code == 200
            assert r.json()["accepted"] == 1
            assert len(ingested_via_loopback) == 1
        finally:
            srv.stop()


@pytest.mark.api
def test_static_code_dependency_and_env_health_detects_real_flaws(tmp_path: Path) -> None:
    from guardian.modules.monitoring.infrastructure.collectors import collect_process_state
    from guardian.modules.monitoring.infrastructure.static_health import (
        collect_static_and_dependency_health,
    )

    assert collect_process_state([]).resources[0].status == "stale"

    proj = tmp_path / "fatigue-style-proj"
    proj.mkdir()
    (proj / "requirements.txt").write_text(
        "mediapipe==0.10.9\nnumpy\ngoogle-generativeai\n",
        encoding="utf-8",
    )
    (proj / ".env").write_text("OTHER_KEY=super_secret_should_never_appear\n", encoding="utf-8")
    (proj / "local_pkg").mkdir()
    (proj / "local_pkg" / "__init__.py").write_text("", encoding="utf-8")
    (proj / "app.py").write_text(
        "import os\nfrom PIL import Image\nfrom local_pkg.missing_mod import fn\n"
        "k = os.environ['MISSING_API_KEY']\n",
        encoding="utf-8",
    )
    (proj / "broken.py").write_text("def bad(:\n    pass\n", encoding="utf-8")
    vemv = proj / "vemv"
    (vemv / "Lib" / "site-packages").mkdir(parents=True)
    (vemv / "pyvenv.cfg").write_text("version = 3.11.8\n", encoding="utf-8")

    disc = discover_project_readonly(proj)
    assert disc.has_virtualenv is True
    assert "python -m compileall -q ." in disc.suggested_commands

    static_batch = collect_static_and_dependency_health(proj)
    assert "super_secret_should_never_appear" not in str(static_batch)
    signals = {obs.signal_key for obs in static_batch.observations}
    assert "static.syntax_error:broken.py" in signals
    assert "static.broken_local_import" in signals
    assert "deps.missing_packages" in signals
    assert "deps.undeclared_import" in signals
    assert "env.missing_keys" in signals

    client, headers = _setup_client(tmp_path)
    with client:
        created = client.post("/api/v1/projects", json={"root_path": str(proj)}, headers=headers)
        assert created.status_code == 201
        pid = created.json()["id"]
        assert "python -m compileall -q ." in created.json()["discovery"]["suggested_commands"]

        # First Check Now (default controls) immediately surfaces real flaws & incidents.
        chk = client.post(
            f"/api/v1/projects/{pid}/monitoring/check?force=true",
            headers=headers,
        )
        assert chk.status_code == 200
        res_by_type = {r["resource_type"]: r["status"] for r in chk.json()["resources"]}
        assert res_by_type["code_health"] == "error"
        assert res_by_type["dependency_health"] == "error"
        assert res_by_type["process"] == "stale"

        incidents = client.get(f"/api/v1/incidents?project_id={pid}", headers=headers).json()
        assert len(incidents) >= 4

        # Verify deterministic diagnosis classifies missing deps, broken import, and syntax error.
        sig_ids: set[str] = set()
        for inc in incidents:
            diag = client.post(
                f"/api/v1/incidents/{inc['id']}/analyze",
                json={"force_refresh": False},
                headers=headers,
            ).json()
            sig_ids.add(diag["signature_id"])
        assert {"MISSING_DEPENDENCY", "BROKEN_LOCAL_IMPORT", "SYNTAX_OR_TYPE_ERROR"}.issubset(
            sig_ids
        )


@pytest.mark.unit
def test_node_missing_node_modules_detected(tmp_path: Path) -> None:
    from guardian.modules.monitoring.infrastructure.static_health import (
        collect_static_and_dependency_health,
    )

    proj = tmp_path / "node-broken"
    proj.mkdir()
    (proj / "package.json").write_text(
        json.dumps({"name": "web", "dependencies": {"express": "^4.18.0"}}),
        encoding="utf-8",
    )
    batch = collect_static_and_dependency_health(proj)
    assert any(
        r.resource_type == "dependency_health" and r.status == "error" for r in batch.resources
    )
    assert any(o.signal_key == "deps.node_missing_packages" for o in batch.observations)


@pytest.mark.unit
def test_ensure_docker_daemon_running_autostarts_with_cooldown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import guardian.modules.sandbox.infrastructure.backends as backends_mod
    from guardian.modules.verification.application.schemas import DockerEnvironmentStatus

    monkeypatch.setattr(backends_mod, "_LAST_AUTOSTART_MONOTONIC", 0.0)

    stopped = DockerEnvironmentStatus(
        docker_cli_found=True,
        docker_binary_path="docker",
        docker_version="Docker version 29.0.0",
        daemon_running=False,
        server_version=None,
        daemon_error="pipe missing",
        internal_network_ready=False,
        ready_for_containers=False,
        remediation_hint="Start Docker",
    )
    ready = DockerEnvironmentStatus(
        docker_cli_found=True,
        docker_binary_path="docker",
        docker_version="Docker version 29.0.0",
        daemon_running=True,
        server_version="29.0.0",
        daemon_error=None,
        internal_network_ready=False,
        ready_for_containers=True,
        remediation_hint=None,
    )

    probes = {"count": 0}
    launches: list[str] = []

    def _fake_probe() -> DockerEnvironmentStatus:
        probes["count"] += 1
        return ready if probes["count"] >= 4 else stopped

    def _fake_launch(docker_bin: str) -> bool:
        launches.append(docker_bin)
        return True

    result = backends_mod.ensure_docker_daemon_running(
        timeout_sec=5.0,
        poll_interval_sec=0.01,
        inspector=_fake_probe,
        launcher=_fake_launch,
    )
    assert result.daemon_running is True
    assert launches == ["docker"]

    # Cooldown prevents immediate re-launch if daemon is stopped again within 45s.
    probes["count"] = 0
    monkeypatch.setattr(backends_mod, "_LAST_AUTOSTART_MONOTONIC", 10_000_000.0)
    monkeypatch.setattr(backends_mod.time, "monotonic", lambda: 10_000_005.0)
    cooldown_res = backends_mod.ensure_docker_daemon_running(
        timeout_sec=1.0,
        poll_interval_sec=0.01,
        inspector=lambda: stopped,
        launcher=_fake_launch,
    )
    assert cooldown_res.daemon_running is False
    assert len(launches) == 1


@pytest.mark.integration
def test_whole_codebase_static_analysis_finds_bugs_security_configs_and_diagnoses(
    tmp_path: Path,
) -> None:
    from guardian.modules.monitoring.infrastructure.static_health import (
        collect_static_and_dependency_health,
    )

    proj = tmp_path / "full-stack-flawed"
    proj.mkdir()
    (proj / "helpers.py").write_text(
        "def compute_risk(score: int, weight: float = 1.0) -> float:\n    return score * weight\n",
        encoding="utf-8",
    )
    (proj / "worker.py").write_text(
        "import subprocess\n"
        "from helpers import compute_risk, missing_helper\n"
        "\n"
        "def run_job(items=[]):\n"
        "    total = compute_risk(10, unknown_kw=2)\n"
        "    subprocess.run('echo hi', shell=True)\n"
        "    sql = f'SELECT * FROM users WHERE id = {unknown_var}'\n"
        "    if sql is 'x':\n"
        "        return total\n"
        "        unreachable = 1\n"
        "    try:\n"
        "        return total\n"
        "    except:\n"
        "        return 0\n",
        encoding="utf-8",
    )
    (proj / "ui_view.py").write_text(
        "def render(st, name: str) -> None:\n"
        "    st.markdown(f'<b>{name}</b>', unsafe_allow_html=True)\n",
        encoding="utf-8",
    )
    (proj / "web").mkdir()
    (proj / "web" / "App.tsx").write_text(
        "import { missingComp } from './MissingComp';\n"
        "export function App({ html }: { html: string }) {\n"
        "  return <div dangerouslySetInnerHTML={{ __html: html }} />;\n"
        "}\n",
        encoding="utf-8",
    )
    (proj / "settings.json").write_text("{ invalid json", encoding="utf-8")
    (proj / "README.md").write_text(
        "# App\n<<<<<<< HEAD\nfoo\n=======\nbar\n>>>>>>> branch\n",
        encoding="utf-8",
    )

    batch = collect_static_and_dependency_health(proj)
    signals = {obs.signal_key for obs in batch.observations}
    assert {
        "static.broken_symbol_import",
        "static.call_signature_mismatch",
        "static.undefined_name",
        "static.runtime_bug_pattern",
        "security.static_anti_pattern",
        "static.js_broken_import",
        "security.js_anti_pattern",
        "static.config_parse_error",
        "static.merge_conflict_markers",
    }.issubset(signals)

    res_map = {r.resource_type: r.status for r in batch.resources}
    assert res_map["code_health"] == "error"
    assert res_map["js_code_health"] == "error"
    assert res_map["config_health"] == "error"
    assert res_map["security_health"] == "degraded"

    client, headers = _setup_client(tmp_path)
    with client:
        created = client.post("/api/v1/projects", json={"root_path": str(proj)}, headers=headers)
        assert created.status_code == 201
        pid = created.json()["id"]

        chk = client.post(
            f"/api/v1/projects/{pid}/monitoring/check?force=true",
            headers=headers,
        )
        assert chk.status_code == 200
        incidents = client.get(f"/api/v1/incidents?project_id={pid}", headers=headers).json()
        sig_ids: set[str] = set()
        for inc in incidents:
            diag = client.post(
                f"/api/v1/incidents/{inc['id']}/analyze",
                json={"force_refresh": False},
                headers=headers,
            ).json()
            sig_ids.add(diag["signature_id"])

        assert {
            "BROKEN_LOCAL_IMPORT",
            "CALL_SIGNATURE_MISMATCH",
            "UNDEFINED_SYMBOL_OR_NAME_ERROR",
            "STATIC_RUNTIME_BUG",
            "SECURITY_ANTI_PATTERN",
            "CONFIG_OR_CONFLICT_ERROR",
        }.issubset(sig_ids)


@pytest.mark.unit
def test_whole_codebase_static_analysis_clean_project_has_zero_false_positives(
    tmp_path: Path,
) -> None:
    from guardian.modules.monitoring.infrastructure.static_health import (
        collect_static_and_dependency_health,
    )

    proj = tmp_path / "clean-proj"
    proj.mkdir()
    (proj / "constants.py").write_text("MAX_SCORE = 100\n", encoding="utf-8")
    (proj / "app.py").write_text(
        "from __future__ import annotations\n"
        "from constants import *\n"
        "\n"
        "def summarize(values: list[int], prefix: str = 'ok') -> str:\n"
        "    items = [v * 2 for v in values if v > 0]\n"
        "    total = sum(items)\n"
        "    match total:\n"
        "        case 0:\n"
        "            return f'{prefix}:zero'\n"
        "        case matched:\n"
        "            return f'{prefix}:{min(matched, MAX_SCORE)}'\n",
        encoding="utf-8",
    )
    (proj / "web").mkdir()
    (proj / "web" / "helper.ts").write_text("export const ok = 1;\n", encoding="utf-8")
    (proj / "web" / "main.ts").write_text("import { ok } from './helper';\nexport { ok };\n")
    (proj / "config.json").write_text('{"ok": true}\n', encoding="utf-8")

    batch = collect_static_and_dependency_health(proj)
    assert batch.observations == []
    res_map = {r.resource_type: r.status for r in batch.resources}
    assert res_map["code_health"] == "healthy"
    assert res_map["js_code_health"] == "healthy"
    assert res_map["config_health"] == "healthy"


@pytest.mark.unit
def test_lightweight_docker_caps_host_guard_and_single_flight_throttle(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import guardian.modules.sandbox.infrastructure.backends as backends_mod
    from guardian.core.resource_limits import HostResourceBudget, can_autostart_docker_lightweight

    args = backends_mod.build_docker_run_args(
        docker_bin="docker",
        worktree_path=tmp_path,
        argv=["pytest", "-q"],
        env={"GUARDIAN_SANDBOX": "1"},
        image_tag="guardian-sandbox/demo:latest",
        network_mode="none",
    )
    assert "--memory=384m" in args
    assert "--memory-swap=384m" in args
    assert "--cpus=0.5" in args
    assert "--pids-limit=48" in args
    assert "--tmpfs=/tmp:rw,noexec,nosuid,size=96m" in args

    # Host pressure guard defers heavy Docker boot when CPU or RAM is already high.
    busy_cpu = HostResourceBudget(
        cpu_percent=82.0,
        ram_percent=45.0,
        ram_available_mb=4096,
        battery_percent=90,
        power_plugged=True,
        guardian_rss_mb=120.0,
        sandbox_paused=False,
        pause_reason=None,
    )
    ok_cpu, reason_cpu = can_autostart_docker_lightweight(busy_cpu)
    assert ok_cpu is False
    assert reason_cpu is not None and "CPU" in reason_cpu

    busy_ram = busy_cpu.model_copy(update={"cpu_percent": 20.0, "ram_percent": 78.0})
    ok_ram, reason_ram = can_autostart_docker_lightweight(busy_ram)
    assert ok_ram is False
    assert reason_ram is not None and "RAM" in reason_ram

    idle_host = busy_cpu.model_copy(update={"cpu_percent": 25.0, "ram_percent": 50.0})
    assert can_autostart_docker_lightweight(idle_host) == (True, None)

    # Async trigger skips spawning any thread while within cooldown or already in-flight.
    monkeypatch.setattr(backends_mod, "_AUTOSTART_IN_FLIGHT", True)
    assert backends_mod.trigger_docker_daemon_autostart_async() is False

    monkeypatch.setattr(backends_mod, "_AUTOSTART_IN_FLIGHT", False)
    monkeypatch.setattr(backends_mod, "_LAST_AUTOSTART_MONOTONIC", 10_000_000.0)
    monkeypatch.setattr(backends_mod.time, "monotonic", lambda: 10_000_010.0)
    assert backends_mod.trigger_docker_daemon_autostart_async(cooldown_sec=180.0) is False


@pytest.mark.integration
def test_git_version_control_file_changes_commit_history_and_redacted_diffs(
    tmp_path: Path,
) -> None:
    git_bin = shutil.which("git")
    if git_bin is None:
        pytest.skip("Git CLI unavailable in environment.")

    repo = tmp_path / "git-repo-proj"
    repo.mkdir()
    plain = tmp_path / "non-git-proj"
    plain.mkdir()

    def _git(*args: str) -> None:
        subprocess.run(  # noqa: S603
            [git_bin, "-C", str(repo), *args],
            check=True,
            capture_output=True,
            text=True,
        )

    _git("init", "-b", "main")
    _git("config", "user.name", "Dev User")
    _git("config", "user.email", "dev@example.com")

    app_py = repo / "app.py"
    utils_py = repo / "utils.py"
    app_py.write_text("VALUE = 1\n", encoding="utf-8")
    utils_py.write_text("def helper():\n    return 1\n", encoding="utf-8")
    _git("add", ".")
    _git("commit", "-m", "feat: initial commit")
    _git("tag", "v0.1.0")

    app_py.write_text("VALUE = 2\nNAME = 'ok'\n", encoding="utf-8")
    _git("add", "app.py")
    _git("commit", "-m", "fix(guardian): update default value")

    # Introduce working tree modifications, untracked file, and sensitive .env file.
    utils_py.write_text("def helper():\n    return 42\n", encoding="utf-8")
    (repo / "new_module.py").write_text("def fresh():\n    return True\n", encoding="utf-8")
    (repo / ".env").write_text("API_SECRET=super_secret_value_12345\n", encoding="utf-8")

    client, headers = _setup_client(tmp_path)
    with client:
        # Non-git project returns clean empty overview.
        plain_id = client.post(
            "/api/v1/projects", json={"root_path": str(plain)}, headers=headers
        ).json()["id"]
        plain_git = client.get(f"/api/v1/projects/{plain_id}/git/overview", headers=headers)
        assert plain_git.status_code == 200
        assert plain_git.json()["is_git_repo"] is False

        pid = client.post(
            "/api/v1/projects", json={"root_path": str(repo)}, headers=headers
        ).json()["id"]
        ov = client.get(f"/api/v1/projects/{pid}/git/overview?limit=10", headers=headers)
        assert ov.status_code == 200
        data = ov.json()
        assert data["is_git_repo"] is True
        assert data["branch"] == "main"
        assert data["is_dirty"] is True
        assert "v0.1.0" in data["tags"]
        assert any(b["name"] == "main" and b["is_current"] for b in data["branches"])

        changed_by_path = {f["path"]: f for f in data["changed_files"]}
        assert changed_by_path["utils.py"]["status"] == "modified"
        assert changed_by_path["utils.py"]["additions"] == 1
        assert changed_by_path["utils.py"]["deletions"] == 1
        assert changed_by_path["new_module.py"]["status"] == "untracked"
        assert changed_by_path["new_module.py"]["additions"] == 2

        assert len(data["commits"]) == 2
        latest_commit = data["commits"][0]
        assert latest_commit["subject"] == "fix(guardian): update default value"
        assert latest_commit["is_guardian_commit"] is True
        assert latest_commit["files_changed"] == 1
        assert latest_commit["files"][0]["path"] == "app.py"
        assert latest_commit["files"][0]["additions"] == 2

        # File diff in working tree.
        wf_diff = client.get(
            f"/api/v1/projects/{pid}/git/diff?file_path=utils.py",
            headers=headers,
        )
        assert wf_diff.status_code == 200
        assert "+    return 42" in wf_diff.json()["diff_text"]

        # Specific commit diff.
        c_diff = client.get(
            f"/api/v1/projects/{pid}/git/diff?commit_sha={latest_commit['short_sha']}",
            headers=headers,
        )
        assert c_diff.status_code == 200
        assert "+VALUE = 2" in c_diff.json()["diff_text"]

        # Sensitive .env diffs are never exposed.
        env_diff = client.get(
            f"/api/v1/projects/{pid}/git/diff?file_path=.env",
            headers=headers,
        )
        assert env_diff.status_code == 200
        assert "super_secret_value_12345" not in env_diff.json()["diff_text"]

        # Path traversal is blocked.
        bad_diff = client.get(
            f"/api/v1/projects/{pid}/git/diff?file_path=../outside.txt",
            headers=headers,
        )
        assert bad_diff.status_code in {400, 403, 422}


@pytest.mark.integration
def test_common_and_project_wise_ide_mcp_configs_and_opt_in_gating(tmp_path: Path) -> None:
    proj_a = tmp_path / "proj-a"
    proj_b = tmp_path / "proj-b"
    proj_a.mkdir()
    proj_b.mkdir()
    (proj_a / "app.py").write_text("x = 1\n", encoding="utf-8")
    (proj_b / "app.py").write_text("y = 2\n", encoding="utf-8")

    client, headers = _setup_client(tmp_path)
    with client:
        id_a = client.post(
            "/api/v1/projects", json={"root_path": str(proj_a)}, headers=headers
        ).json()["id"]
        id_b = client.post(
            "/api/v1/projects", json={"root_path": str(proj_b)}, headers=headers
        ).json()["id"]

        # Enable MCP on proj_a only (proj_b stays opted-out).
        patch_a = client.patch(
            f"/api/v1/projects/{id_a}/controls",
            json={"mcp": {"mcp_enabled": True}},
            headers=headers,
        )
        assert patch_a.status_code == 200

        gw = client.get("/api/v1/integrations/mcp/status", headers=headers)
        assert gw.status_code == 200
        gw_data = gw.json()
        assert gw_data["gateway_ready"] is True
        assert gw_data["opted_in_project_count"] == 1
        assert gw_data["total_project_count"] == 2
        assert len(gw_data["readonly_tools"]) == 9

        # Common multi-project config does not lock to a single --project-id.
        common_cfg = client.get(
            "/api/v1/integrations/ide-config?client_id=antigravity",
            headers=headers,
        )
        assert common_cfg.status_code == 200
        c_data = common_cfg.json()
        assert c_data["scope_mode"] == "common"
        assert c_data["project_id"] is None
        parsed_common = json.loads(c_data["config_json"])
        assert parsed_common["mcpServers"]["guardian"]["args"] == ["-m", "guardian_mcp.server"]

        # Project-scoped config explicitly pins --project-id.
        proj_cfg = client.get(
            f"/api/v1/integrations/ide-config?client_id=vscode&project_id={id_a}",
            headers=headers,
        )
        assert proj_cfg.status_code == 200
        p_data = proj_cfg.json()
        assert p_data["scope_mode"] == "project"
        assert p_data["project_id"] == id_a
        parsed_proj = json.loads(p_data["config_json"])
        assert "--project-id" in parsed_proj["servers"]["guardian"]["args"]

        # Invoking MCP works for opted-in proj_a and is denied for disabled proj_b.
        ok_invoke = client.post(
            "/api/v1/integrations/mcp/invoke",
            json={
                "project_id": id_a,
                "tool_name": "guardian.get_project_health",
                "arguments": {},
                "client_id": "antigravity",
            },
            headers=headers,
        )
        assert ok_invoke.status_code == 200

        denied_invoke = client.post(
            "/api/v1/integrations/mcp/invoke",
            json={
                "project_id": id_b,
                "tool_name": "guardian.get_project_health",
                "arguments": {},
                "client_id": "antigravity",
            },
            headers=headers,
        )
        assert denied_invoke.status_code == 403


@pytest.mark.unit
def test_low_power_hardware_profile_disk_guard_backend_routing_and_job_object(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import os

    from guardian.core.exceptions import SandboxDeniedError
    from guardian.core.resource_limits import check_disk_space_for_docker, detect_hardware_profile
    from guardian.modules.sandbox.infrastructure.backends import (
        DockerCliSandboxBackend,
        IsolatedWorktreeSubprocessBackend,
        StaticOnlySandboxBackend,
        build_sandbox_backend,
    )

    # Defaults avoid eager Docker boot on low-end laptops.
    defaults = GuardianSettings()
    assert defaults.auto_start_docker is False
    assert defaults.sandbox_backend == "docker"

    # Hardware profile classifies dual-core or tight-disk laptops as low_power.
    assert detect_hardware_profile(physical_cores=2, ram_available_mb=6600, free_disk_gb=6.0) == (
        "low_power"
    )
    assert detect_hardware_profile(physical_cores=8, ram_available_mb=12000, free_disk_gb=50.0) == (
        "standard"
    )

    # Disk space guard blocks builds below min_free_gb and warns below warn_free_gb.
    monkeypatch.setattr(
        shutil,
        "disk_usage",
        lambda _p: type("U", (), {"free": int(2.5 * (1024**3))})(),
    )
    ok_low, _free_low, msg_low = check_disk_space_for_docker(
        tmp_path, min_free_gb=4.0, warn_free_gb=8.0
    )
    assert ok_low is False
    assert msg_low is not None and "Blocked" in msg_low

    monkeypatch.setattr(
        shutil,
        "disk_usage",
        lambda _p: type("U", (), {"free": int(6.0 * (1024**3))})(),
    )
    ok_warn, _free_warn, msg_warn = check_disk_space_for_docker(
        tmp_path, min_free_gb=4.0, warn_free_gb=8.0
    )
    assert ok_warn is True
    assert msg_warn is not None and "Low disk warning" in msg_warn

    # Backend routing respects static_only, local_worktree, and docker modes.
    s_static = GuardianSettings(app_env="development", sandbox_backend="static_only")
    static_backend = build_sandbox_backend(s_static)
    assert isinstance(static_backend, StaticOnlySandboxBackend)
    with pytest.raises(SandboxDeniedError):
        static_backend.execute(
            worktree_path=tmp_path,
            argv=[sys.executable, "-c", "print(1)"],
            env={},
            image_tag="none",
            network_mode="none",
        )

    s_docker = GuardianSettings(app_env="development", sandbox_backend="docker")
    assert isinstance(build_sandbox_backend(s_docker), DockerCliSandboxBackend)

    s_worktree = GuardianSettings(app_env="development", sandbox_backend="local_worktree")
    wt_backend = build_sandbox_backend(s_worktree)
    assert isinstance(wt_backend, IsolatedWorktreeSubprocessBackend)

    res = wt_backend.execute(
        worktree_path=tmp_path,
        argv=[sys.executable, "-c", "print('job-ok')"],
        env={"GUARDIAN_SANDBOX": "1", "PATH": os.environ.get("PATH", "")},
        image_tag="local",
        network_mode="none",
        timeout_sec=10.0,
    )
    assert res.exit_code == 0
    assert "job-ok" in res.stdout
    assert res.environment_summary["backend"] == "local_worktree"
    if os.name == "nt":
        assert "windows_job_object" in res.environment_summary


@pytest.mark.integration
def test_settings_persists_sandbox_backend_and_auto_start_docker(tmp_path: Path) -> None:
    from guardian.api.dependencies import resolve_effective_settings

    client, headers = _setup_client(tmp_path)
    with client:
        for mode, auto_docker in (
            ("local_worktree", False),
            ("static_only", False),
            ("docker", True),
        ):
            patch_res = client.patch(
                "/api/v1/settings",
                json={"sandbox_backend": mode, "auto_start_docker": auto_docker},
                headers=headers,
            )
            assert patch_res.status_code == 200
            data = patch_res.json()
            assert data["sandbox_backend"] == mode
            assert data["auto_start_docker"] is auto_docker

            get_res = client.get("/api/v1/settings", headers=headers)
            assert get_res.status_code == 200
            assert get_res.json()["sandbox_backend"] == mode
            assert get_res.json()["auto_start_docker"] is auto_docker

            session = client.app.state.session_factory()  # type: ignore[attr-defined]
            try:
                eff = resolve_effective_settings(client.app.state.settings, session)  # type: ignore[attr-defined]
                assert eff.sandbox_backend == mode
                assert eff.auto_start_docker is auto_docker
            finally:
                session.close()
