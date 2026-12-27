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
    OtlpSpanSummary,
    OtlpTraceSummary,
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
from guardian.modules.monitoring.infrastructure.fs_watcher import FileWatcherRegistry
from guardian.modules.monitoring.infrastructure.repository import MonitoringRepository
from guardian.modules.monitoring.infrastructure.static_health import (
    collect_static_and_dependency_health,
)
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

    def __init__(
        self,
        session: Session,
        *,
        watcher_registry: FileWatcherRegistry | None = None,
    ) -> None:
        self._session = session
        self._projects = ProjectRepository(session)
        self._repo = MonitoringRepository(session)
        self._incidents = IncidentService(session)
        self._watcher_registry = watcher_registry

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
        project_root = Path(project.root_path)
        fs_events: list[str] = []
        if self._watcher_registry is not None:
            ignored_paths = [str(p) for p in json.loads(project.ignored_paths_json)]
            watcher_enabled = (
                project.status == "active"
                and controls.schedule.activity_mode != "manual"
                and (controls.monitors.watch_config_git_drift or controls.monitors.watch_logs)
            )
            self._watcher_registry.sync_project(
                project_id=project_id,
                project_root=project_root,
                ignored_patterns=ignored_paths,
                enabled=watcher_enabled,
            )
            fs_events = self._watcher_registry.drain_events(project_id)

        slept, sleep_reason = evaluate_project_sleep_state(
            project_status=project.status,
            schedule=controls.schedule,
            monitors=controls.monitors,
            force=force or bool(fs_events),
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

        monitors = controls.monitors
        all_resources: list[CollectedResource] = []
        all_observations: list[CollectedObservation] = []

        if fs_events:
            safe_events = [redact_text(ev) for ev in fs_events[-10:]]
            all_resources.append(
                CollectedResource(
                    resource_type="fs_watcher",
                    target="watchdog",
                    status="healthy",
                    details={"event_count": len(fs_events), "recent_events": safe_events},
                )
            )
            all_observations.append(
                CollectedObservation(
                    collector="fs_watcher",
                    severity="info",
                    signal_key="fs.changes_detected",
                    summary=f"Watchdog detected {len(fs_events)} workspace change(s).",
                    metrics={"event_count": len(fs_events), "recent_events": safe_events},
                )
            )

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
            res_batch = collect_db_probe(project_root, configured_ports=monitors.ports)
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

            ignored_globs = [str(p) for p in json.loads(project.ignored_paths_json)]
            static_batch = collect_static_and_dependency_health(
                project_root,
                ignored_paths=ignored_globs,
            )
            all_resources.extend(static_batch.resources)
            all_observations.extend(static_batch.observations)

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
            protected_globs = [str(p) for p in json.loads(project.protected_core_files_json)]
            self._incidents.correlate_observations(
                project_id=project_id,
                observations=saved_obs,
                schedule=controls.schedule,
                correlation_id=correlation_id,
                project_root=project_root,
                protected_core_files=protected_globs,
                recent_fs_events=fs_events,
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

        metrics_payload = cast(dict[str, object], redact_value(payload.attributes))
        if payload.trace_id:
            metrics_payload["trace_id"] = payload.trace_id
        if payload.span_id:
            metrics_payload["span_id"] = payload.span_id
        if payload.parent_span_id:
            metrics_payload["parent_span_id"] = payload.parent_span_id
        if payload.span_name:
            metrics_payload["span_name"] = redact_text(payload.span_name)
        if payload.duration_ms is not None:
            metrics_payload["duration_ms"] = payload.duration_ms
        if payload.status_code:
            metrics_payload["status_code"] = payload.status_code
        metrics_payload["service_name"] = redact_text(payload.service_name)

        obs = CollectedObservation(
            collector="otlp",
            severity=payload.severity,
            signal_key=f"otlp:{payload.service_name}",
            summary=redact_text(payload.message),
            metrics=metrics_payload,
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

    def ingest_otlp_batch(
        self,
        items: list[OtlpIngestRequest],
        *,
        correlation_id: str,
    ) -> list[ObservationSummary]:
        """Ingest parsed OTLP spans/logs per opted-in project."""
        results: list[ObservationSummary] = []
        for item in items:
            results.append(self.ingest_otlp(item, correlation_id=correlation_id))
        return results

    def list_traces(self, project_id: str, *, limit: int = 20) -> list[OtlpTraceSummary]:
        """Group recent OTLP span observations into trace waterfalls for UI inspection."""
        if self._projects.get_by_id(project_id) is None:
            raise NotFoundError(f"Project '{project_id}' was not found.")
        rows = self._repo.list_observations(project_id, limit=200)
        grouped: dict[str, list[tuple[ObservationRecord, dict[str, object]]]] = {}
        for row in rows:
            if row.collector != "otlp":
                continue
            metrics = cast(dict[str, object], json.loads(row.metrics_json))
            trace_id = str(metrics.get("trace_id") or "").strip()
            if not trace_id:
                continue
            grouped.setdefault(trace_id, []).append((row, metrics))

        traces: list[OtlpTraceSummary] = []
        for trace_id, entries in grouped.items():
            entries.sort(
                key=lambda item: (
                    int(str(item[1].get("start_time_unix_nano") or 0)),
                    item[0].observed_at,
                )
            )
            base_ns_vals = [
                int(str(m.get("start_time_unix_nano") or 0))
                for _r, m in entries
                if str(m.get("start_time_unix_nano") or "0").isdigit()
                and int(str(m.get("start_time_unix_nano") or 0)) > 0
            ]
            base_ns = min(base_ns_vals) if base_ns_vals else 0
            base_dt = entries[0][0].observed_at

            spans: list[OtlpSpanSummary] = []
            max_end_ms = 0.0
            has_error = False
            root_span_name = ""
            service_name = "unknown-service"

            for idx, (row, m) in enumerate(entries):
                svc = str(
                    m.get("service_name") or row.signal_key.removeprefix("otlp:") or "service"
                )
                if idx == 0:
                    service_name = svc
                span_name = str(m.get("span_name") or row.summary[:80])
                span_id = str(m.get("span_id") or row.id[:16])
                parent_raw = m.get("parent_span_id")
                parent_span_id = str(parent_raw) if parent_raw else None
                dur_raw = m.get("duration_ms")
                duration_ms = float(str(dur_raw)) if isinstance(dur_raw, (int, float)) else 0.0
                start_ns_raw = str(m.get("start_time_unix_nano") or "0")
                if base_ns > 0 and start_ns_raw.isdigit() and int(start_ns_raw) >= base_ns:
                    offset_ms = round((int(start_ns_raw) - base_ns) / 1_000_000.0, 2)
                else:
                    offset_ms = round(
                        max(0.0, (row.observed_at - base_dt).total_seconds() * 1000.0),
                        2,
                    )
                status_str = str(
                    m.get("status_code")
                    or ("ERROR" if row.severity in {"error", "critical"} else "OK")
                )
                if status_str == "ERROR" or row.severity in {"error", "critical"}:
                    has_error = True
                if not root_span_name and parent_span_id is None:
                    root_span_name = span_name
                max_end_ms = max(max_end_ms, offset_ms + duration_ms)
                spans.append(
                    OtlpSpanSummary(
                        trace_id=trace_id,
                        span_id=span_id,
                        parent_span_id=parent_span_id,
                        service_name=svc,
                        span_name=span_name,
                        severity=cast(ObservationSeverity, row.severity),
                        duration_ms=duration_ms,
                        offset_ms=offset_ms,
                        status=status_str,
                        summary=row.summary,
                        observed_at=row.observed_at,
                        attributes=m,
                    )
                )

            if not root_span_name and spans:
                root_span_name = spans[0].span_name
            traces.append(
                OtlpTraceSummary(
                    trace_id=trace_id,
                    service_name=service_name,
                    root_span=root_span_name,
                    total_duration_ms=round(max_end_ms, 2),
                    has_error=has_error,
                    started_at=base_dt,
                    spans=spans,
                )
            )
            if len(traces) >= limit:
                break

        traces.sort(key=lambda t: t.started_at, reverse=True)
        return traces[:limit]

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
