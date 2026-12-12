"""Application service coordinating selectable per-project monitoring."""

from __future__ import annotations

import json
from pathlib import Path
from typing import cast

from sqlalchemy.orm import Session

from guardian.core.exceptions import NotFoundError, PermissionDeniedError
from guardian.core.redaction import redact_text, redact_value
from guardian.core.scheduler import (
    evaluate_project_sleep_state,
    recommended_poll_interval_seconds,
)
from guardian.infrastructure.database.models import MonitoredResourceRecord, ObservationRecord
from guardian.modules.incidents.application.service import IncidentService
from guardian.modules.monitoring.application.schemas import (
    CliObservationIngest,
    MonitoredResourceSummary,
    MonitoringCheckResponse,
    ObservationSeverity,
    ObservationSummary,
    OtlpIngestRequest,
    ResourceStatus,
)
from guardian.modules.monitoring.infrastructure.collectors import (
    CollectedObservation,
    CollectedResource,
    collect_config_git_drift,
    collect_db_probe,
    collect_http_health,
    collect_log_tail,
    collect_port_conflicts,
    collect_process_state,
    collect_resource_thresholds,
)
from guardian.modules.monitoring.infrastructure.repository import MonitoringRepository
from guardian.modules.projects.application.schemas import (
    ProjectDiscoverySummary,
    ScheduleControls,
)
from guardian.modules.projects.application.service import _controls_record_to_schema
from guardian.modules.projects.infrastructure.repository import ProjectRepository


def _to_resource_summary(rec: MonitoredResourceRecord) -> MonitoredResourceSummary:
    return MonitoredResourceSummary(
        id=rec.id,
        project_id=rec.project_id,
        resource_type=rec.resource_type,
        target=rec.target,
        status=cast(ResourceStatus, rec.status),
        last_checked_at=rec.last_checked_at,
        details=cast(dict[str, object], json.loads(rec.details_json)),
    )


def _to_observation_summary(rec: ObservationRecord) -> ObservationSummary:
    return ObservationSummary(
        id=rec.id,
        project_id=rec.project_id,
        collector=rec.collector,
        severity=cast(ObservationSeverity, rec.severity),
        signal_key=rec.signal_key,
        summary=rec.summary,
        metrics=cast(dict[str, object], json.loads(rec.metrics_json)),
        observed_at=rec.observed_at,
    )


class MonitoringService:
    """Execute only user-selected monitors for registered projects without AI."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._projects = ProjectRepository(session)
        self._repo = MonitoringRepository(session)
        self._incidents = IncidentService(session)

    def list_resources(self, project_id: str) -> list[MonitoredResourceSummary]:
        if self._projects.get_by_id(project_id) is None:
            raise NotFoundError(f"Project '{project_id}' was not found.")
        return [_to_resource_summary(r) for r in self._repo.list_resources(project_id)]

    def list_observations(
        self,
        project_id: str,
        *,
        limit: int = 50,
    ) -> list[ObservationSummary]:
        if self._projects.get_by_id(project_id) is None:
            raise NotFoundError(f"Project '{project_id}' was not found.")
        return [
            _to_observation_summary(o)
            for o in self._repo.list_observations(project_id, limit=limit)
        ]

    def run_project_check(
        self,
        project_id: str,
        *,
        force: bool = False,
        correlation_id: str,
    ) -> MonitoringCheckResponse:
        project = self._projects.get_by_id(project_id)
        if project is None or project.controls is None:
            raise NotFoundError(f"Project '{project_id}' was not found.")

        controls = _controls_record_to_schema(project.controls)
        slept, sleep_reason = evaluate_project_sleep_state(
            project_status=project.status,
            schedule=controls.schedule,
            monitors=controls.monitors,
            force=force,
        )

        if slept:
            sleeping_res = [
                CollectedResource(
                    resource_type="scheduler",
                    target=project.name,
                    status="sleeping",
                    details={"reason": sleep_reason},
                )
            ]
            saved_res, saved_obs = self._repo.save_check_results(
                project_id=project_id,
                resources=sleeping_res,
                observations=[],
                correlation_id=correlation_id,
                slept=True,
            )
            return MonitoringCheckResponse(
                project_id=project_id,
                slept=True,
                sleep_reason=sleep_reason,
                recommended_interval_sec=recommended_poll_interval_seconds(unstable=False),
                resources=[_to_resource_summary(r) for r in saved_res],
                observations=[_to_observation_summary(o) for o in saved_obs],
            )

        project_root = Path(project.root_path)
        monitors = controls.monitors
        all_resources: list[CollectedResource] = []
        all_observations: list[CollectedObservation] = []

        if monitors.watch_processes:
            res_batch = collect_process_state(monitors.process_patterns)
            all_resources.extend(res_batch.resources)
            all_observations.extend(res_batch.observations)

        if monitors.watch_ports:
            res_batch = collect_port_conflicts(monitors.ports)
            all_resources.extend(res_batch.resources)
            all_observations.extend(res_batch.observations)

        if monitors.watch_logs:
            res_batch = collect_log_tail(
                project_root,
                monitors.log_paths,
                monitors.log_filter_regex,
            )
            all_resources.extend(res_batch.resources)
            all_observations.extend(res_batch.observations)

        if monitors.watch_http_health:
            res_batch = collect_http_health(monitors.health_urls)
            all_resources.extend(res_batch.resources)
            all_observations.extend(res_batch.observations)

        if monitors.watch_db_probe:
            res_batch = collect_db_probe(project_root)
            all_resources.extend(res_batch.resources)
            all_observations.extend(res_batch.observations)

        if monitors.watch_config_git_drift:
            discovery = ProjectDiscoverySummary.model_validate(
                json.loads(project.discovery_summary_json)
            )
            res_batch, _new_fp = collect_config_git_drift(
                project_root,
                discovery.fingerprint_sha256 or None,
            )
            all_resources.extend(res_batch.resources)
            all_observations.extend(res_batch.observations)

        if monitors.watch_resources:
            res_batch = collect_resource_thresholds(
                monitors.process_patterns,
                cpu_threshold_pct=monitors.cpu_threshold_pct,
                ram_threshold_mb=monitors.ram_threshold_mb,
            )
            all_resources.extend(res_batch.resources)
            all_observations.extend(res_batch.observations)

        saved_res, saved_obs = self._repo.save_check_results(
            project_id=project_id,
            resources=all_resources,
            observations=all_observations,
            correlation_id=correlation_id,
            slept=False,
        )
        if saved_obs:
            self._incidents.correlate_observations(
                project_id=project_id,
                observations=saved_obs,
                schedule=controls.schedule,
                correlation_id=correlation_id,
            )
        unstable = any(r.status in {"degraded", "error"} for r in saved_res)
        return MonitoringCheckResponse(
            project_id=project_id,
            slept=False,
            sleep_reason=None,
            recommended_interval_sec=recommended_poll_interval_seconds(unstable=unstable),
            resources=[_to_resource_summary(r) for r in saved_res],
            observations=[_to_observation_summary(o) for o in saved_obs],
        )

    def ingest_otlp(
        self,
        payload: OtlpIngestRequest,
        *,
        correlation_id: str,
    ) -> ObservationSummary:
        project = self._projects.get_by_id(payload.project_id)
        if project is None or project.controls is None:
            raise NotFoundError(f"Project '{payload.project_id}' was not found.")
        controls = _controls_record_to_schema(project.controls)
        if not controls.monitors.watch_otlp:
            raise PermissionDeniedError(
                "Local OTLP ingestion is disabled for this project.",
            )

        obs = CollectedObservation(
            collector="otlp",
            severity=payload.severity,
            signal_key=f"otlp:{payload.service_name}",
            summary=redact_text(payload.message),
            metrics=cast(dict[str, object], redact_value(payload.attributes)),
        )
        saved = self._repo.add_single_observation(
            project_id=payload.project_id,
            obs=obs,
            actor="otlp",
            action="monitoring.otlp.ingested",
            correlation_id=correlation_id,
        )
        self._incidents.correlate_observations(
            project_id=payload.project_id,
            observations=[saved],
            schedule=controls.schedule,
            correlation_id=correlation_id,
        )
        return _to_observation_summary(saved)

    def ingest_cli_run(
        self,
        project_id: str,
        payload: CliObservationIngest,
        *,
        correlation_id: str,
    ) -> ObservationSummary:
        project = self._projects.get_by_id(project_id)
        if project is None:
            raise NotFoundError(f"Project '{project_id}' was not found.")

        severity: ObservationSeverity = "error" if payload.exit_code != 0 else "info"
        summary = (
            f"CLI command exited {payload.exit_code} in {payload.duration_ms}ms: "
            f"{redact_text(payload.command)}"
        )
        obs = CollectedObservation(
            collector="guardian_cli_run",
            severity=severity,
            signal_key=f"cli.exit:{payload.exit_code}",
            summary=summary,
            metrics={
                "command": redact_text(payload.command),
                "exit_code": payload.exit_code,
                "duration_ms": payload.duration_ms,
                "output_tail": redact_text(payload.output_tail),
            },
        )
        saved = self._repo.add_single_observation(
            project_id=project_id,
            obs=obs,
            actor="guardian-cli",
            action="monitoring.cli_run.ingested",
            correlation_id=correlation_id,
        )
        if payload.exit_code != 0:
            self._incidents.correlate_observations(
                project_id=project_id,
                observations=[saved],
                schedule=ScheduleControls(anti_flap_failures=1),
                correlation_id=correlation_id,
            )
        return _to_observation_summary(saved)
