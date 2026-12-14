"""Strict sandbox verification & regression verification service (GUA-027)."""

from __future__ import annotations

import json
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from sqlalchemy.orm import Session

from guardian.core.config import GuardianSettings
from guardian.core.exceptions import NotFoundError
from guardian.core.resource_limits import read_host_resource_budget
from guardian.infrastructure.database.models import AuditEvent, VerificationRunRecord
from guardian.modules.projects.application.schemas import (
    SandboxNetworkMode,
    VerificationDepth,
)
from guardian.modules.projects.application.service import ProjectService
from guardian.modules.sandbox.domain.policy import SandboxPolicyEngine
from guardian.modules.sandbox.infrastructure.backends import (
    DockerCliSandboxBackend,
    SandboxBackend,
    SandboxExecutionResult,
    ensure_docker_internal_network,
    inspect_docker_environment,
)
from guardian.modules.sandbox.infrastructure.image_cache import SandboxImageCacheManager
from guardian.modules.sandbox.infrastructure.worktree import IsolatedWorktreeManager
from guardian.modules.verification.application.schemas import (
    DockerEnvironmentStatus,
    SandboxCacheInfo,
    SandboxPrepareResponse,
    SkippedTestRecord,
    VerificationRunRequest,
    VerificationRunSummary,
    VerificationStatus,
)
from guardian.modules.verification.infrastructure.repository import VerificationRepository

_PASSED_RE = re.compile(r"(\d+)\s+passed\b", re.IGNORECASE)
_FAILED_RE = re.compile(r"(\d+)\s+failed\b", re.IGNORECASE)
_SKIPPED_RE = re.compile(r"(\d+)\s+skipped\b", re.IGNORECASE)
_TEST_RUNNER_TOKENS = ("pytest", "unittest", "vitest", "jest", "npm test")


def evaluate_verification_outcome(
    *,
    command: str,
    exit_code: int | None,
    timed_out: bool,
    stdout: str,
    stderr: str,
    strict_gate: bool,
) -> tuple[VerificationStatus, int, int, list[SkippedTestRecord]]:
    """Evaluate raw execution result without ever passing incomplete or timed-out runs."""
    combined = f"{stdout}\n{stderr}"
    passed_match = _PASSED_RE.search(combined)
    failed_match = _FAILED_RE.search(combined)
    skipped_match = _SKIPPED_RE.search(combined)

    passed_count = int(passed_match.group(1)) if passed_match else 0
    failed_count = int(failed_match.group(1)) if failed_match else 0
    skipped_count = int(skipped_match.group(1)) if skipped_match else 0

    skipped_tests: list[SkippedTestRecord] = []
    if skipped_count > 0:
        skipped_tests.append(
            SkippedTestRecord(
                name=f"{skipped_count} skipped test(s)",
                reason="Reported skipped in verification runner summary.",
            )
        )

    if timed_out or exit_code is None:
        return "timed_out", passed_count, failed_count, skipped_tests

    if exit_code != 0 or failed_count > 0:
        return "failed", passed_count, failed_count, skipped_tests

    is_test_cmd = any(tok in command.lower() for tok in _TEST_RUNNER_TOKENS)
    if strict_gate and is_test_cmd and passed_count == 0:
        return "incomplete", passed_count, failed_count, skipped_tests

    return "passed", passed_count, failed_count, skipped_tests


def _to_summary(record: VerificationRunRecord) -> VerificationRunSummary:
    raw_skipped = cast(list[dict[str, str]], json.loads(record.skipped_tests_json))
    raw_env = cast(dict[str, object], json.loads(record.environment_json))
    return VerificationRunSummary(
        id=record.id,
        project_id=record.project_id,
        incident_id=record.incident_id,
        command=record.command,
        verification_depth=cast(VerificationDepth, record.verification_depth),
        sandbox_cache_id=record.sandbox_cache_id,
        network_mode=cast(SandboxNetworkMode, record.network_mode),
        status=cast(VerificationStatus, record.status),
        exit_code=record.exit_code,
        passed_count=record.passed_count,
        failed_count=record.failed_count,
        skipped_tests=[SkippedTestRecord.model_validate(item) for item in raw_skipped],
        duration_ms=record.duration_ms,
        patch_sha256=record.patch_sha256,
        stdout_excerpt=record.stdout_excerpt,
        stderr_excerpt=record.stderr_excerpt,
        environment=raw_env,
        created_at=record.created_at,
    )


class VerificationService:
    """Coordinate sandbox policy, cache, isolated worktree staging, execution, and strict gate."""

    def __init__(
        self,
        session: Session,
        *,
        settings: GuardianSettings,
        backend: SandboxBackend | None = None,
    ) -> None:
        self._session = session
        self._settings = settings
        self._projects = ProjectService(session)
        self._repo = VerificationRepository(session)
        self._policy = SandboxPolicyEngine()
        self._worktrees = IsolatedWorktreeManager(policy=self._policy)
        self._cache = SandboxImageCacheManager(
            settings.resolved_data_dir() / "sandbox_cache.json",
        )
        self._backend: SandboxBackend = backend or DockerCliSandboxBackend()

    def get_docker_status(self) -> DockerEnvironmentStatus:
        """Probe Docker CLI, daemon engine connectivity, and guardian-internal network."""
        return inspect_docker_environment()

    def prepare_sandbox(
        self,
        project_id: str,
        *,
        correlation_id: str = "-",
    ) -> SandboxPrepareResponse:
        """Inspect Docker readiness, ensure isolated network, and build cached sandbox image."""
        project = self._projects.get_project(project_id)
        controls = self._projects.get_controls(project_id)
        cache_info = self._cache.resolve_cache(
            project_id=project.id,
            project_root=Path(project.root_path),
            stack_preset=project.stack_preset,
            record_build=False,
        )
        docker_status = inspect_docker_environment()
        if not docker_status.daemon_running or not docker_status.docker_binary_path:
            return SandboxPrepareResponse(
                cache=cache_info,
                docker_status=docker_status,
                image_built_on_daemon=False,
                network_prepared=False,
                build_log_excerpt=docker_status.daemon_error
                or docker_status.remediation_hint
                or "Docker daemon unavailable.",
            )

        network_prepared = docker_status.internal_network_ready
        net_msg = ""
        if controls.sandbox.network_mode == "internal" and not network_prepared:
            network_prepared, net_msg = ensure_docker_internal_network(
                docker_status.docker_binary_path,
            )

        built, build_log = self._cache.ensure_docker_image_built(
            docker_bin=docker_status.docker_binary_path,
            project_root=Path(project.root_path),
            cache_info=cache_info,
        )
        if built:
            cache_info = self._cache.resolve_cache(
                project_id=project.id,
                project_root=Path(project.root_path),
                stack_preset=project.stack_preset,
                record_build=True,
            )

        refreshed_status = inspect_docker_environment()
        self._session.add(
            AuditEvent(
                timestamp=datetime.now(UTC),
                actor="sandbox_manager",
                action="sandbox.image.prepared",
                resource=project.id,
                result="ok" if built else "failed",
                correlation_id=correlation_id,
                details_json=json.dumps({"image_tag": cache_info.image_tag, "built": built}),
            )
        )
        self._session.commit()
        excerpt = f"{net_msg}\n{build_log}".strip()
        return SandboxPrepareResponse(
            cache=cache_info,
            docker_status=refreshed_status,
            image_built_on_daemon=built,
            network_prepared=network_prepared,
            build_log_excerpt=excerpt,
        )

    def run_harness_smoke_test(
        self,
        project_id: str,
        *,
        correlation_id: str = "-",
    ) -> VerificationRunSummary:
        """Run a non-destructive isolation smoke probe inside the configured sandbox backend."""
        project = self._projects.get_project(project_id)
        controls = self._projects.get_controls(project_id)
        project_root = Path(project.root_path)
        cache_info = self._cache.resolve_cache(
            project_id=project.id,
            project_root=project_root,
            stack_preset=project.stack_preset,
            record_build=False,
        )
        probe_argv = (
            ["node", "-e", "console.log('guardian-sandbox-smoke-ok')"]
            if project.stack_preset in {"node-react-vite", "fullstack"}
            else ["python", "-c", "print('guardian-sandbox-smoke-ok')"]
        )
        run_id = str(uuid.uuid4())
        staging_base = self._settings.resolved_data_dir() / "sandbox_worktrees"
        worktree = self._worktrees.stage_isolated_copy(
            project_root=project_root,
            staging_base=staging_base,
            run_id=run_id,
            candidate_diff=None,
            protected_core_files=project.protected_core_files,
            max_files_changed=controls.sandbox.max_files_changed,
            max_lines_changed=controls.sandbox.max_lines_changed,
        )
        scrubbed_env = self._policy.build_scrubbed_env()
        try:
            exec_result = self._backend.execute(
                worktree_path=worktree.path,
                argv=probe_argv,
                env=scrubbed_env,
                image_tag=cache_info.base_image,
                network_mode="none",
                timeout_sec=20.0,
            )
        finally:
            worktree.cleanup()

        status: VerificationStatus = (
            "timed_out"
            if exec_result.timed_out
            else ("passed" if exec_result.exit_code == 0 else "failed")
        )
        saved = self._repo.create_run(
            run_id=run_id,
            project_id=project.id,
            incident_id=None,
            command=" ".join(probe_argv),
            verification_depth="failing-test",
            sandbox_cache_id=cache_info.cache_id,
            network_mode="none",
            status=status,
            exit_code=exec_result.exit_code,
            passed_count=1 if status == "passed" else 0,
            failed_count=0 if status == "passed" else 1,
            skipped_tests=[],
            duration_ms=exec_result.duration_ms,
            patch_sha256=None,
            stdout_excerpt=exec_result.stdout,
            stderr_excerpt=exec_result.stderr,
            environment={**exec_result.environment_summary, "smoke_harness": True},
            correlation_id=correlation_id,
        )
        return _to_summary(saved)

    def get_sandbox_cache(self, project_id: str) -> SandboxCacheInfo:
        project = self._projects.get_project(project_id)
        return self._cache.resolve_cache(
            project_id=project.id,
            project_root=Path(project.root_path),
            stack_preset=project.stack_preset,
            record_build=False,
        )

    def run_verification(
        self,
        project_id: str,
        payload: VerificationRunRequest,
        *,
        correlation_id: str = "-",
        timeout_sec: float = 60.0,
    ) -> VerificationRunSummary:
        """Execute an allowlisted verification command strictly inside an isolated sandbox."""
        project = self._projects.get_project(project_id)
        controls = self._projects.get_controls(project_id)
        selected_command, argv = self._policy.validate_execution_request(
            controls=controls,
            requested_command=payload.command,
        )

        depth = payload.verification_depth or controls.sandbox.verification_depth
        project_root = Path(project.root_path)
        cache_info = self._cache.resolve_cache(
            project_id=project.id,
            project_root=project_root,
            stack_preset=project.stack_preset,
            record_build=True,
        )

        # Respect laptop battery/RAM protection before launching sandbox jobs.
        budget = read_host_resource_budget(
            pause_on_battery=controls.schedule.pause_on_battery,
            battery_threshold_pct=controls.schedule.battery_threshold_pct,
            pause_on_high_ram=controls.schedule.pause_on_high_ram,
            ram_threshold_pct=controls.schedule.ram_pause_threshold_pct,
        )
        if budget.sandbox_paused:
            rec = self._repo.create_run(
                project_id=project.id,
                incident_id=payload.incident_id,
                command=selected_command,
                verification_depth=depth,
                sandbox_cache_id=cache_info.cache_id,
                network_mode=controls.sandbox.network_mode,
                status="paused",
                exit_code=None,
                passed_count=0,
                failed_count=0,
                skipped_tests=[],
                duration_ms=0,
                patch_sha256=None,
                stdout_excerpt="",
                stderr_excerpt=budget.pause_reason or "Host resource budget paused sandbox.",
                environment={"cache_hit": cache_info.cache_hit, "paused_by_budget": True},
                correlation_id=correlation_id,
            )
            return _to_summary(rec)

        run_id = str(uuid.uuid4())
        staging_base = self._settings.resolved_data_dir() / "sandbox_worktrees"
        worktree = self._worktrees.stage_isolated_copy(
            project_root=project_root,
            staging_base=staging_base,
            run_id=run_id,
            candidate_diff=payload.candidate_diff,
            protected_core_files=project.protected_core_files,
            max_files_changed=controls.sandbox.max_files_changed,
            max_lines_changed=controls.sandbox.max_lines_changed,
        )

        scrubbed_env = self._policy.build_scrubbed_env()
        exec_result: SandboxExecutionResult
        try:
            exec_result = self._backend.execute(
                worktree_path=worktree.path,
                argv=argv,
                env=scrubbed_env,
                image_tag=cache_info.image_tag,
                network_mode=controls.sandbox.network_mode,
                timeout_sec=timeout_sec,
            )
        finally:
            worktree.cleanup()

        status, passed_count, failed_count, skipped_tests = evaluate_verification_outcome(
            command=selected_command,
            exit_code=exec_result.exit_code,
            timed_out=exec_result.timed_out,
            stdout=exec_result.stdout,
            stderr=exec_result.stderr,
            strict_gate=controls.sandbox.strict_verification_gate,
        )
        env_meta = {
            **exec_result.environment_summary,
            "cache_hit": cache_info.cache_hit,
            "lockfile_hash": cache_info.lockfile_hash[:12],
        }
        saved = self._repo.create_run(
            run_id=run_id,
            project_id=project.id,
            incident_id=payload.incident_id,
            command=selected_command,
            verification_depth=depth,
            sandbox_cache_id=cache_info.cache_id,
            network_mode=controls.sandbox.network_mode,
            status=status,
            exit_code=exec_result.exit_code,
            passed_count=passed_count,
            failed_count=failed_count,
            skipped_tests=[item.model_dump() for item in skipped_tests],
            duration_ms=exec_result.duration_ms,
            patch_sha256=worktree.patch_sha256,
            stdout_excerpt=exec_result.stdout,
            stderr_excerpt=exec_result.stderr,
            environment=env_meta,
            correlation_id=correlation_id,
        )
        return _to_summary(saved)

    def list_project_runs(
        self, project_id: str, *, limit: int = 30
    ) -> list[VerificationRunSummary]:
        self._projects.get_project(project_id)
        return [_to_summary(row) for row in self._repo.list_for_project(project_id, limit=limit)]

    def get_run(self, run_id: str) -> VerificationRunSummary:
        row = self._repo.get_by_id(run_id)
        if row is None:
            raise NotFoundError(f"Verification run '{run_id}' was not found.")
        return _to_summary(row)
