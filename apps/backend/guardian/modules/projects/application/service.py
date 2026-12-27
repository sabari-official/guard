"""Application service for Project Registry, Discovery, Controls, and Dashboards."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import cast
from uuid import uuid4

from sqlalchemy.orm import Session

from guardian.core.exceptions import ConflictError, NotFoundError
from guardian.core.permissions import validate_project_root
from guardian.infrastructure.database.models import (
    ProjectControlsRecord,
    ProjectRecord,
    WorkspaceSnapshotRecord,
)
from guardian.modules.projects.application.discovery import (
    DiscoveryResult,
    discover_project_readonly,
)
from guardian.modules.projects.application.schemas import (
    DEFAULT_IGNORED_PATHS,
    DEFAULT_PROTECTED_CORE_FILES,
    AiPolicyControls,
    CommonDashboardSummary,
    GitSummary,
    McpControls,
    MonitorControls,
    ProjectControls,
    ProjectControlsUpdate,
    ProjectCreateRequest,
    ProjectDashboardSummary,
    ProjectDiscoverySummary,
    ProjectModes,
    ProjectStatus,
    ProjectSummary,
    ProjectUpdateRequest,
    RetentionControls,
    SandboxControls,
    ScheduleControls,
    StackPreset,
    VersioningControls,
)
from guardian.modules.projects.infrastructure.repository import ProjectRepository


def _count_enabled_monitors(monitors: MonitorControls) -> int:
    flags = (
        monitors.watch_processes,
        monitors.watch_ports,
        monitors.watch_logs,
        monitors.watch_http_health,
        monitors.watch_db_probe,
        monitors.watch_config_git_drift,
        monitors.watch_otlp,
        monitors.watch_resources,
    )
    return sum(1 for flag in flags if flag)


def _discovery_to_schema(result: DiscoveryResult) -> ProjectDiscoverySummary:
    git_summary = (
        GitSummary(
            is_git_repo=result.git.is_git_repo,
            branch=result.git.branch,
            commit=result.git.commit,
            is_dirty=result.git.is_dirty,
            changed_files=result.git.changed_files,
        )
        if result.git is not None
        else GitSummary()
    )
    return ProjectDiscoverySummary(
        languages=result.languages,
        manifests=result.manifests,
        suggested_commands=result.suggested_commands,
        discovered_ports=result.discovered_ports,
        detected_log_paths=result.detected_log_paths,
        has_virtualenv=result.has_virtualenv,
        has_node_modules=result.has_node_modules,
        git=git_summary,
        fingerprint_sha256=result.fingerprint_sha256,
    )


def _controls_record_to_schema(record: ProjectControlsRecord) -> ProjectControls:
    return ProjectControls(
        project_id=record.project_id,
        modes=ProjectModes(
            monitoring_only=record.monitoring_only,
            ai_diagnosis=record.ai_diagnosis,
            fix_in_sandbox=record.fix_in_sandbox,
            allow_safe_restart=record.allow_safe_restart,
        ),
        monitors=MonitorControls.model_validate(json.loads(record.monitors_json)),
        schedule=ScheduleControls.model_validate(json.loads(record.schedule_json)),
        sandbox=SandboxControls.model_validate(json.loads(record.sandbox_json)),
        ai_policy=AiPolicyControls.model_validate(json.loads(record.ai_policy_json)),
        versioning=VersioningControls.model_validate(json.loads(record.versioning_json)),
        mcp=McpControls.model_validate(json.loads(record.mcp_json)),
        retention=RetentionControls.model_validate(json.loads(record.retention_json)),
        updated_at=record.updated_at,
    )


def _project_record_to_summary(record: ProjectRecord) -> ProjectSummary:
    assert record.controls is not None
    controls = _controls_record_to_schema(record.controls)
    discovery = ProjectDiscoverySummary.model_validate(json.loads(record.discovery_summary_json))
    ignored = [str(x) for x in json.loads(record.ignored_paths_json)]
    protected = [str(x) for x in json.loads(record.protected_core_files_json)]

    return ProjectSummary(
        id=record.id,
        name=record.name,
        root_path=record.root_path,
        status=cast(ProjectStatus, record.status),
        stack_preset=cast(StackPreset, record.stack_preset),
        ignored_paths=ignored,
        protected_core_files=protected,
        discovery=discovery,
        modes=controls.modes,
        mcp_enabled=controls.mcp.mcp_enabled,
        enabled_monitor_count=_count_enabled_monitors(controls.monitors),
        last_discovered_at=record.last_discovered_at,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


class ProjectService:
    """Coordinate read-only project discovery, controls persistence, and dashboard views."""

    def __init__(self, session: Session) -> None:
        self._repo = ProjectRepository(session)

    def _require_project(self, project_id: str) -> ProjectRecord:
        record = self._repo.get_by_id(project_id)
        if record is None:
            raise NotFoundError(f"Project '{project_id}' was not found.")
        return record

    def list_projects(self) -> list[ProjectSummary]:
        return [_project_record_to_summary(rec) for rec in self._repo.list_projects()]

    def get_project(self, project_id: str) -> ProjectSummary:
        return _project_record_to_summary(self._require_project(project_id))

    def register_project(
        self,
        payload: ProjectCreateRequest,
        *,
        correlation_id: str,
    ) -> ProjectSummary:
        canonical_root = validate_project_root(payload.root_path)
        root_str = str(canonical_root)
        if self._repo.get_by_root_path(root_str) is not None:
            raise ConflictError("This project folder is already registered in Guard.")

        now = datetime.now(UTC)
        project_id = str(uuid4())
        name = payload.name.strip() if payload.name else canonical_root.name

        discovery_raw = discover_project_readonly(canonical_root)
        discovery_schema = _discovery_to_schema(discovery_raw)

        default_monitors = MonitorControls(log_paths=discovery_schema.detected_log_paths)
        default_sandbox = SandboxControls(allowed_commands=discovery_schema.suggested_commands)
        default_schedule = ScheduleControls()
        default_ai = AiPolicyControls()
        default_versioning = VersioningControls()
        default_mcp = McpControls()
        default_retention = RetentionControls()

        project = ProjectRecord(
            id=project_id,
            name=name,
            root_path=root_str,
            status="active",
            stack_preset=payload.stack_preset,
            ignored_paths_json=json.dumps(DEFAULT_IGNORED_PATHS),
            protected_core_files_json=json.dumps(DEFAULT_PROTECTED_CORE_FILES),
            discovery_summary_json=discovery_schema.model_dump_json(),
            last_discovered_at=now,
            created_at=now,
            updated_at=now,
        )
        controls = ProjectControlsRecord(
            project_id=project_id,
            monitoring_only=True,
            ai_diagnosis=False,
            fix_in_sandbox=False,
            allow_safe_restart=False,
            monitors_json=default_monitors.model_dump_json(),
            schedule_json=default_schedule.model_dump_json(),
            sandbox_json=default_sandbox.model_dump_json(),
            ai_policy_json=default_ai.model_dump_json(),
            versioning_json=default_versioning.model_dump_json(),
            mcp_json=default_mcp.model_dump_json(),
            retention_json=default_retention.model_dump_json(),
            updated_at=now,
        )
        snapshot = WorkspaceSnapshotRecord(
            id=str(uuid4()),
            project_id=project_id,
            git_branch=discovery_schema.git.branch,
            git_commit=discovery_schema.git.commit,
            is_dirty=discovery_schema.git.is_dirty,
            fingerprint_sha256=discovery_schema.fingerprint_sha256,
            captured_at=now,
        )

        created = self._repo.create_project(
            project=project,
            controls=controls,
            snapshot=snapshot,
            correlation_id=correlation_id,
        )
        return _project_record_to_summary(created)

    def update_project(
        self,
        project_id: str,
        payload: ProjectUpdateRequest,
        *,
        correlation_id: str,
    ) -> ProjectSummary:
        record = self._require_project(project_id)
        changed: list[str] = []
        if payload.name is not None:
            record.name = payload.name.strip()
            changed.append("name")
        if payload.status is not None:
            record.status = payload.status
            changed.append("status")
        if payload.stack_preset is not None:
            record.stack_preset = payload.stack_preset
            changed.append("stack_preset")
        if payload.ignored_paths is not None:
            record.ignored_paths_json = json.dumps(payload.ignored_paths)
            changed.append("ignored_paths")
        if payload.protected_core_files is not None:
            record.protected_core_files_json = json.dumps(payload.protected_core_files)
            changed.append("protected_core_files")

        if changed:
            record.updated_at = datetime.now(UTC)
            record = self._repo.save_with_audit(
                project=record,
                action="project.updated",
                correlation_id=correlation_id,
                details={"changed_fields": changed},
            )
        return _project_record_to_summary(record)

    def discover_project(
        self,
        project_id: str,
        *,
        correlation_id: str,
    ) -> ProjectSummary:
        record = self._require_project(project_id)
        canonical_root = validate_project_root(Path(record.root_path))
        discovery_raw = discover_project_readonly(canonical_root)
        discovery_schema = _discovery_to_schema(discovery_raw)
        now = datetime.now(UTC)

        record.discovery_summary_json = discovery_schema.model_dump_json()
        record.last_discovered_at = now
        record.updated_at = now

        if record.controls is not None and discovery_schema.suggested_commands:
            sandbox_cfg = SandboxControls.model_validate(json.loads(record.controls.sandbox_json))
            if not sandbox_cfg.allowed_commands:
                sandbox_cfg.allowed_commands = list(discovery_schema.suggested_commands)
                record.controls.sandbox_json = sandbox_cfg.model_dump_json()
                record.controls.updated_at = now

        snapshot = WorkspaceSnapshotRecord(
            id=str(uuid4()),
            project_id=record.id,
            git_branch=discovery_schema.git.branch,
            git_commit=discovery_schema.git.commit,
            is_dirty=discovery_schema.git.is_dirty,
            fingerprint_sha256=discovery_schema.fingerprint_sha256,
            captured_at=now,
        )
        refreshed = self._repo.save_with_audit(
            project=record,
            action="project.discovered",
            correlation_id=correlation_id,
            details={"fingerprint_sha256": discovery_schema.fingerprint_sha256},
            snapshot=snapshot,
        )
        return _project_record_to_summary(refreshed)

    def unregister_project(self, project_id: str, *, correlation_id: str) -> None:
        record = self._require_project(project_id)
        self._repo.delete_project(record, correlation_id=correlation_id)

    def get_controls(self, project_id: str) -> ProjectControls:
        record = self._require_project(project_id)
        assert record.controls is not None
        return _controls_record_to_schema(record.controls)

    def update_controls(
        self,
        project_id: str,
        payload: ProjectControlsUpdate,
        *,
        correlation_id: str,
    ) -> ProjectControls:
        record = self._require_project(project_id)
        assert record.controls is not None
        ctrl = record.controls
        changed: list[str] = []

        if payload.modes is not None:
            ctrl.monitoring_only = payload.modes.monitoring_only
            ctrl.ai_diagnosis = payload.modes.ai_diagnosis
            ctrl.fix_in_sandbox = payload.modes.fix_in_sandbox
            ctrl.allow_safe_restart = payload.modes.allow_safe_restart
            changed.append("modes")
        if payload.monitors is not None:
            ctrl.monitors_json = payload.monitors.model_dump_json()
            changed.append("monitors")
        if payload.schedule is not None:
            ctrl.schedule_json = payload.schedule.model_dump_json()
            changed.append("schedule")
        if payload.sandbox is not None:
            ctrl.sandbox_json = payload.sandbox.model_dump_json()
            changed.append("sandbox")
        if payload.ai_policy is not None:
            ctrl.ai_policy_json = payload.ai_policy.model_dump_json()
            changed.append("ai_policy")
        if payload.versioning is not None:
            ctrl.versioning_json = payload.versioning.model_dump_json()
            changed.append("versioning")
        if payload.mcp is not None:
            ctrl.mcp_json = payload.mcp.model_dump_json()
            changed.append("mcp")
        if payload.retention is not None:
            ctrl.retention_json = payload.retention.model_dump_json()
            changed.append("retention")

        if changed:
            now = datetime.now(UTC)
            ctrl.updated_at = now
            record.updated_at = now
            record = self._repo.save_with_audit(
                project=record,
                action="project.controls.updated",
                correlation_id=correlation_id,
                details={"changed_sections": changed},
            )

        assert record.controls is not None
        return _controls_record_to_schema(record.controls)

    def get_common_dashboard(self) -> CommonDashboardSummary:
        projects = self.list_projects()
        return CommonDashboardSummary(
            total_projects=len(projects),
            active_projects=sum(1 for p in projects if p.status == "active"),
            paused_projects=sum(1 for p in projects if p.status == "paused"),
            sandbox_enabled_projects=sum(1 for p in projects if p.modes.fix_in_sandbox),
            mcp_enabled_projects=sum(1 for p in projects if p.mcp_enabled),
            projects=projects,
        )

    def get_project_dashboard(self, project_id: str) -> ProjectDashboardSummary:
        record = self._require_project(project_id)
        assert record.controls is not None
        latest_snapshot = self._repo.get_latest_snapshot(project_id)
        return ProjectDashboardSummary(
            project=_project_record_to_summary(record),
            controls=_controls_record_to_schema(record.controls),
            latest_snapshot_id=latest_snapshot.id if latest_snapshot else None,
            latest_snapshot_at=latest_snapshot.captured_at if latest_snapshot else None,
        )
