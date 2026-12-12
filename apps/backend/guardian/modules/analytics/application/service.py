"""Common/Per-Project operational metrics and secret-redacted diagnostic bundle export."""

from __future__ import annotations

import json
import uuid
import zipfile
from collections import Counter
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from guardian.core.config import GuardianSettings
from guardian.core.redaction import redact_text, redact_value
from guardian.infrastructure.database.models import (
    AuditEvent,
    DiagnosisRecord,
    IncidentRecord,
    ProviderUsageRecord,
    RepairPlanRecord,
    VerificationRunRecord,
)
from guardian.modules.guardian_health.application.service import GuardianHealthService
from guardian.modules.incidents.application.service import IncidentService
from guardian.modules.incidents.domain.state_machine import OPEN_INCIDENT_STATUSES
from guardian.modules.knowledge.application.schemas import (
    DiagnosticBundleExportResponse,
    OperationalMetricsSummary,
    SignatureCountItem,
)
from guardian.modules.projects.application.service import ProjectService


class AnalyticsService:
    """Compute operational metrics and generate secret-free ZIP diagnostic bundles."""

    def __init__(self, session: Session, *, settings: GuardianSettings) -> None:
        self._session = session
        self._settings = settings
        self._projects = ProjectService(session)
        self._incidents = IncidentService(session)
        self._health = GuardianHealthService()

    def compute_metrics(self, *, project_id: str | None = None) -> OperationalMetricsSummary:
        if project_id:
            self._projects.get_project(project_id)

        inc_stmt = select(IncidentRecord)
        rep_stmt = select(RepairPlanRecord)
        ver_stmt = select(VerificationRunRecord)
        usage_stmt = select(ProviderUsageRecord)
        diag_stmt = select(DiagnosisRecord)

        if project_id:
            inc_stmt = inc_stmt.where(IncidentRecord.project_id == project_id)
            rep_stmt = rep_stmt.where(RepairPlanRecord.project_id == project_id)
            ver_stmt = ver_stmt.where(VerificationRunRecord.project_id == project_id)
            usage_stmt = usage_stmt.where(ProviderUsageRecord.project_id == project_id)
            diag_stmt = diag_stmt.where(DiagnosisRecord.project_id == project_id)

        incidents = list(self._session.scalars(inc_stmt).all())
        repairs = list(self._session.scalars(rep_stmt).all())
        ver_runs = list(self._session.scalars(ver_stmt).all())
        usages = list(self._session.scalars(usage_stmt).all())
        diags = list(self._session.scalars(diag_stmt).all())

        total_inc = len(incidents)
        resolved_inc = sum(1 for i in incidents if i.status == "resolved")
        open_inc = sum(1 for i in incidents if i.status in OPEN_INCIDENT_STATUSES)

        total_rep = len(repairs)
        applied_rep = sum(1 for r in repairs if r.status == "applied")
        rolled_rep = sum(1 for r in repairs if r.status == "rolled_back")
        rejected_rep = sum(1 for r in repairs if r.status == "rejected")
        decided = applied_rep + rolled_rep + rejected_rep
        acceptance_rate = round(applied_rep / decided, 3) if decided > 0 else 0.0

        ver_total = len(ver_runs)
        ver_passed = sum(1 for v in ver_runs if v.status == "passed")
        ver_rate = round(ver_passed / ver_total, 3) if ver_total > 0 else 0.0

        ai_ok = sum(1 for u in usages if u.outcome == "succeeded")
        ai_other = sum(1 for u in usages if u.outcome != "succeeded")
        billing_zero = all(u.billing_verified_zero for u in usages)

        sig_counts = Counter(d.signature_id for d in diags if d.signature_id)
        top_sigs = [
            SignatureCountItem(signature_id=sig, count=cnt)
            for sig, cnt in sig_counts.most_common(5)
        ]

        return OperationalMetricsSummary(
            scope="project" if project_id else "global",
            project_id=project_id,
            total_incidents=total_inc,
            resolved_incidents=resolved_inc,
            open_incidents=open_inc,
            total_repairs=total_rep,
            applied_repairs=applied_rep,
            rolled_back_repairs=rolled_rep,
            rejected_repairs=rejected_rep,
            patch_acceptance_rate=acceptance_rate,
            verification_runs_total=ver_total,
            verification_runs_passed=ver_passed,
            verification_pass_rate=ver_rate,
            ai_calls_succeeded=ai_ok,
            ai_calls_blocked_or_queued=ai_other,
            billing_verified_zero=billing_zero,
            top_recurring_signatures=top_sigs,
        )

    def export_diagnostic_bundle(
        self,
        *,
        project_id: str | None = None,
        correlation_id: str = "-",
    ) -> DiagnosticBundleExportResponse:
        """Create a secret-redacted ZIP bundle containing non-sensitive diagnostics."""
        if project_id:
            self._projects.get_project(project_id)

        bundle_id = str(uuid.uuid4())
        diag_dir = self._settings.resolved_data_dir() / "diagnostics"
        diag_dir.mkdir(parents=True, exist_ok=True)
        bundle_path = diag_dir / f"guardian-diagnostics-{bundle_id[:8]}.zip"

        now = datetime.now(UTC)
        metrics = self.compute_metrics(project_id=project_id)
        self_health = self._health.collect_self_health(self._session, self._settings)
        incidents = self._incidents.list_incidents(project_id=project_id, limit=50)
        incident_details = [
            self._incidents.get_incident_detail(inc.id).model_dump(mode="json") for inc in incidents
        ]
        audit_rows = [
            row.model_dump(mode="json") for row in self._incidents.list_audit_events(limit=100)
        ]

        payload_map: dict[str, object] = {
            "manifest.json": {
                "bundle_id": bundle_id,
                "guardian_version": self._settings.app_version,
                "project_id": project_id,
                "exported_at": now.isoformat(),
                "ai_enabled": self._settings.ai_enabled,
                "paid_providers_allowed": self._settings.paid_providers_allowed,
                "secrets_redacted": True,
            },
            "metrics.json": metrics.model_dump(mode="json"),
            "self_health.json": self_health.model_dump(mode="json"),
            "incidents_and_evidence.json": incident_details,
            "recent_audit_events.json": audit_rows,
        }

        files_included: list[str] = []
        with zipfile.ZipFile(bundle_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            for filename, obj in payload_map.items():
                sanitized = redact_value(obj)
                rendered = redact_text(json.dumps(sanitized, indent=2, default=str))
                zf.writestr(filename, rendered)
                files_included.append(filename)

        total_bytes = bundle_path.stat().st_size
        self._session.add(
            AuditEvent(
                timestamp=now,
                actor="analytics_exporter",
                action="diagnostics.bundle.exported",
                resource=project_id or "global",
                result="success",
                correlation_id=correlation_id,
                details_json=json.dumps(
                    {
                        "bundle_id": bundle_id,
                        "total_bytes": total_bytes,
                        "secrets_redacted": True,
                    }
                ),
            )
        )
        self._session.commit()

        return DiagnosticBundleExportResponse(
            bundle_id=bundle_id,
            project_id=project_id,
            bundle_path=str(bundle_path),
            files_included=files_included,
            total_bytes=total_bytes,
            secrets_redacted=True,
            created_at=now,
        )
