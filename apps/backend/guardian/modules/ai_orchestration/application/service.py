"""Central state-machine AI orchestrator with deterministic-first & fail-closed guards."""

from __future__ import annotations

import json
import time
import uuid
from datetime import UTC, datetime
from typing import Literal, cast

from sqlalchemy.orm import Session

from guardian.agents.roles.runners import execute_role_step
from guardian.ai.adapters.clients import FreeProviderClient
from guardian.ai.context_builder.builder import ContextBuilder
from guardian.ai.quotas.service import QuotaService
from guardian.ai.router.router import FreeProviderRouter
from guardian.ai.schemas import (
    AgentRole,
    AgentRoleOutput,
    AgentTopology,
    OrchestrationRunSummary,
    ProviderName,
)
from guardian.ai.structured_output.validator import StructuredOutputValidator
from guardian.core.config import GuardianSettings
from guardian.core.exceptions import ConflictError, GuardianError
from guardian.core.redaction import redact_text
from guardian.infrastructure.database.models import AgentRunRecord, AuditEvent
from guardian.infrastructure.encryption.credential_store import SecretStore
from guardian.modules.diagnosis.application.schemas import DiagnosisSummary, HypothesisItem
from guardian.modules.diagnosis.application.service import DiagnosisService
from guardian.modules.diagnosis.domain.signatures import match_deterministic_signatures
from guardian.modules.diagnosis.infrastructure.repository import DiagnosisRepository
from guardian.modules.incidents.application.schemas import IncidentTransitionRequest
from guardian.modules.incidents.application.service import IncidentService
from guardian.modules.incidents.domain.state_machine import IncidentStatus
from guardian.modules.projects.application.service import ProjectService
from guardian.modules.repair_planning.application.schemas import (
    CreateRepairPackageRequest,
    RiskClass,
)
from guardian.modules.repair_planning.application.service import RepairPlanningService
from guardian.modules.reproduction.application.planner import ReproductionPlanner
from guardian.modules.sandbox.infrastructure.backends import SandboxBackend
from guardian.modules.verification.application.schemas import VerificationRunSummary


def _format_sandbox_failure_feedback(
    *,
    previous_diff: str,
    verification: VerificationRunSummary,
) -> str:
    """Format bounded, secret-redacted sandbox verification failure details for patch retry."""
    stderr_lines = [ln for ln in verification.stderr_excerpt.splitlines() if ln.strip()][-15:]
    stdout_lines = [ln for ln in verification.stdout_excerpt.splitlines() if ln.strip()][-15:]
    parts = [
        f"Command: {verification.command}",
        f"Status: {verification.status} (exit_code={verification.exit_code}, "
        f"passed={verification.passed_count}, failed={verification.failed_count})",
        "Previous diff:",
        previous_diff[:1600],
    ]
    if stderr_lines:
        parts.append("Stderr tail:")
        parts.extend(stderr_lines)
    if stdout_lines:
        parts.append("Stdout tail:")
        parts.extend(stdout_lines)
    return redact_text("\n".join(parts))[:3200]


def _to_run_summary(record: AgentRunRecord) -> OrchestrationRunSummary:
    raw_steps = cast(list[dict[str, object]], json.loads(record.steps_json))
    steps = [AgentRoleOutput.model_validate(item) for item in raw_steps]
    return OrchestrationRunSummary(
        id=record.id,
        incident_id=record.incident_id,
        project_id=record.project_id,
        topology=cast(AgentTopology, record.topology),
        status=cast(Literal["completed", "queued", "failed"], record.status),
        provider_name=cast(ProviderName | None, record.provider_name),
        model_id=record.model_id,
        roles_executed=len(steps),
        steps=steps,
        diagnosis_id=record.diagnosis_id,
        queued_reason=record.queued_reason,
        latency_ms=record.latency_ms,
        created_at=record.created_at,
    )


class AiOrchestrationService:
    """Coordinate deterministic-first check, privacy redaction, quotas, and agent roles."""

    def __init__(
        self,
        session: Session,
        *,
        settings: GuardianSettings,
        secret_store: SecretStore,
        provider_client: FreeProviderClient | None = None,
        sandbox_backend: SandboxBackend | None = None,
    ) -> None:
        self._session = session
        self._settings = settings
        self._sandbox_backend = sandbox_backend
        self._quotas = QuotaService(session)
        self._router = FreeProviderRouter(
            settings=settings,
            secret_store=secret_store,
            quota_service=self._quotas,
            client=provider_client,
        )
        self._incidents = IncidentService(session)
        self._projects = ProjectService(session)
        self._diagnosis_service = DiagnosisService(session)
        self._diagnosis_repo = DiagnosisRepository(session)
        self._context_builder = ContextBuilder()
        self._validator = StructuredOutputValidator()
        self._planner = ReproductionPlanner()

    def orchestrate_incident(
        self,
        incident_id: str,
        *,
        topology: AgentTopology = "four_role_sequential",
        bypass_deterministic: bool = False,
        auto_create_repair: bool = True,
        correlation_id: str = "-",
    ) -> OrchestrationRunSummary:
        """Run bounded AI diagnosis pipeline after deterministic & policy checks."""
        started = time.perf_counter()
        detail = self._incidents.get_incident_detail(incident_id)
        project = self._projects.get_project(detail.incident.project_id)
        controls = self._projects.get_controls(detail.incident.project_id)

        # Validate per-project policy and redact/minimize context first (raises 403 if disallowed).
        context = self._context_builder.build(
            project=project,
            controls=controls,
            incident=detail.incident,
            evidence=detail.evidence,
        )

        # 1. Deterministic signatures first (0 AI tokens).
        if controls.ai_policy.deterministic_first and not bypass_deterministic:
            sig = match_deterministic_signatures(detail.evidence)
            if not sig.is_uncertain:
                det_diag: DiagnosisSummary = self._diagnosis_service.analyze_incident(
                    incident_id,
                    force_refresh=True,
                    correlation_id=correlation_id,
                )
                return self._save_run(
                    incident_id=incident_id,
                    project_id=project.id,
                    topology=topology,
                    status="completed",
                    provider_name=None,
                    model_id="deterministic-local",
                    diagnosis_id=det_diag.id,
                    queued_reason=None,
                    steps=[],
                    latency_ms=max(1, int((time.perf_counter() - started) * 1000)),
                    correlation_id=correlation_id,
                )

        # 2. Enforce per-project quota cap & fingerprint cooldown before external inference.
        quota_block = self._quotas.check_project_quota(
            project_id=project.id,
            fingerprint=detail.incident.fingerprint,
            policy=controls.ai_policy,
        )
        if quota_block is not None:
            return self._save_run(
                incident_id=incident_id,
                project_id=project.id,
                topology=topology,
                status="queued",
                provider_name=None,
                model_id=None,
                diagnosis_id=None,
                queued_reason=quota_block,
                steps=[],
                latency_ms=max(1, int((time.perf_counter() - started) * 1000)),
                correlation_id=correlation_id,
            )

        # 3. Advance incident into investigating if currently detected/triaged.
        self._advance_status(
            incident_id=incident_id,
            current_status=detail.incident.status,
            target_status="investigating",
            reason="Starting bounded free-only AI orchestration",
            correlation_id=correlation_id,
        )

        # 4. Determine allowed sequence of logical roles based on topology & project controls.
        roles: list[AgentRole]
        if topology == "single_agent_baseline":
            roles = ["diagnosis"]
        elif controls.modes.fix_in_sandbox:
            roles = ["triage", "diagnosis", "repair", "verification"]
        else:
            roles = ["triage", "diagnosis", "verification"]

        executed_steps: list[AgentRoleOutput] = []
        used_provider: str | None = None
        used_model: str | None = None

        for role in roles:
            try:
                step_output, routed = execute_role_step(
                    role=role,
                    context=context,
                    fingerprint=detail.incident.fingerprint,
                    prior_steps=executed_steps,
                    router=self._router,
                    validator=self._validator,
                )
            except ConflictError as exc:
                return self._save_run(
                    incident_id=incident_id,
                    project_id=project.id,
                    topology=topology,
                    status="failed",
                    provider_name=used_provider,
                    model_id=used_model,
                    diagnosis_id=None,
                    queued_reason=f"Rejected ungrounded/malformed role output: {exc.message}",
                    steps=executed_steps,
                    latency_ms=max(1, int((time.perf_counter() - started) * 1000)),
                    correlation_id=correlation_id,
                )

            if step_output is None or routed.completion is None:
                return self._save_run(
                    incident_id=incident_id,
                    project_id=project.id,
                    topology=topology,
                    status="queued",
                    provider_name=used_provider,
                    model_id=used_model,
                    diagnosis_id=None,
                    queued_reason=routed.queued_reason,
                    steps=executed_steps,
                    latency_ms=max(1, int((time.perf_counter() - started) * 1000)),
                    correlation_id=correlation_id,
                )

            used_provider = routed.completion.provider
            used_model = routed.completion.model_id
            executed_steps.append(step_output)

        # 5. Synthesize persisted AI DiagnosisRecord (kept separate from observed facts).
        diag_step = next((s for s in reversed(executed_steps) if s.role == "diagnosis"), None)
        primary_step = diag_step or executed_steps[-1]
        repro_plan = self._planner.build_plan(
            evidence=detail.evidence,
            controls=controls,
            suggested_commands=project.discovery.suggested_commands,
        )
        all_refs = sorted({ref for step in executed_steps for ref in step.evidence_refs})
        hypotheses = [
            HypothesisItem(
                title=f"[{step.role.upper()}] {step.summary[:120]}",
                rationale="; ".join(step.claims) or step.summary,
                likelihood=(
                    "high"
                    if step.confidence >= 0.75
                    else ("medium" if step.confidence >= 0.5 else "low")
                ),
                evidence_refs=step.evidence_refs,
            ).model_dump()
            for step in executed_steps
        ]
        limitations = [lim for step in executed_steps for lim in step.limitations]
        is_uncertain = primary_step.confidence < 0.65 or not all_refs

        diag_record = self._diagnosis_repo.create_diagnosis(
            incident_id=incident_id,
            project_id=project.id,
            source="ai",
            signature_id=f"AI_{topology.upper()}",
            what_broke=primary_step.summary,
            why="; ".join(primary_step.claims) or primary_step.summary,
            next_step=primary_step.recommended_next_step,
            confidence=primary_step.confidence,
            is_uncertain=is_uncertain,
            missing_evidence=limitations,
            supporting_evidence_refs=all_refs,
            contradicting_evidence_refs=[],
            hypotheses=hypotheses,
            reproduction_plan=repro_plan.model_dump(),
            correlation_id=correlation_id,
        )

        generated_repair_id: str | None = None
        generated_repair_status: str | None = None
        generated_repair_error: str | None = None

        repair_step = next((s for s in reversed(executed_steps) if s.role == "repair"), None)
        if (
            auto_create_repair
            and controls.modes.fix_in_sandbox
            and not controls.modes.monitoring_only
            and repair_step is not None
            and repair_step.proposed_diff
        ):
            risk_class: RiskClass = repair_step.risk_hint or "low"
            try:
                repair_service = RepairPlanningService(
                    self._session,
                    settings=self._settings,
                    sandbox_backend=self._sandbox_backend,
                )
                created_repair = repair_service.create_repair_package(
                    project.id,
                    CreateRepairPackageRequest(
                        incident_id=incident_id,
                        diagnosis_id=diag_record.id,
                        rationale=repair_step.summary[:480] or "AI-proposed candidate repair",
                        risk_class=risk_class,
                        diff_text=repair_step.proposed_diff,
                        evidence_refs=repair_step.evidence_refs,
                        run_sandbox_verification=True,
                    ),
                    correlation_id=correlation_id,
                )

                # Closed-loop sandbox self-correction: if candidate failed tests/build in
                # isolated sandbox, feed redacted failure output back to repair role (max 2x).
                refinement_attempt = 0
                max_refinements = 2
                last_diff = repair_step.proposed_diff
                while (
                    created_repair.repair.status == "failed"
                    and created_repair.verification_run is not None
                    and created_repair.verification_run.status == "failed"
                    and refinement_attempt < max_refinements
                    and self._quotas.has_daily_quota_remaining(
                        project_id=project.id,
                        policy=controls.ai_policy,
                    )
                ):
                    refinement_attempt += 1
                    feedback = _format_sandbox_failure_feedback(
                        previous_diff=last_diff,
                        verification=created_repair.verification_run,
                    )
                    refined_step, refined_routed = execute_role_step(
                        role="repair",
                        context=context,
                        fingerprint=detail.incident.fingerprint,
                        prior_steps=executed_steps,
                        router=self._router,
                        validator=self._validator,
                        repair_feedback=feedback,
                    )
                    if (
                        refined_step is None
                        or refined_routed.completion is None
                        or not refined_step.proposed_diff
                        or refined_step.proposed_diff.strip() == last_diff.strip()
                    ):
                        break
                    executed_steps.append(refined_step)
                    last_diff = refined_step.proposed_diff
                    created_repair = repair_service.refine_and_verify_repair(
                        created_repair.repair.id,
                        diff_text=refined_step.proposed_diff,
                        rationale=refined_step.summary[:480] or "AI-refined candidate repair",
                        risk_class=refined_step.risk_hint or risk_class,
                        correlation_id=correlation_id,
                    )

                generated_repair_id = created_repair.repair.id
                generated_repair_status = created_repair.repair.status
            except GuardianError as exc:
                generated_repair_error = redact_text(exc.message)

        refreshed = self._incidents.get_incident_detail(incident_id).incident
        if refreshed.status == "investigating" and not is_uncertain:
            self._advance_status(
                incident_id=incident_id,
                current_status=refreshed.status,
                target_status="diagnosed",
                reason=f"Grounded AI diagnosis ({used_provider}/{used_model})",
                correlation_id=correlation_id,
            )

        summary = self._save_run(
            incident_id=incident_id,
            project_id=project.id,
            topology=topology,
            status="completed",
            provider_name=used_provider,
            model_id=used_model,
            diagnosis_id=diag_record.id,
            queued_reason=None,
            steps=executed_steps,
            latency_ms=max(1, int((time.perf_counter() - started) * 1000)),
            correlation_id=correlation_id,
        )
        return summary.model_copy(
            update={
                "generated_repair_id": generated_repair_id,
                "generated_repair_status": generated_repair_status,
                "generated_repair_error": generated_repair_error,
            }
        )

    def _advance_status(
        self,
        *,
        incident_id: str,
        current_status: str,
        target_status: IncidentStatus,
        reason: str,
        correlation_id: str,
    ) -> None:
        if current_status == "detected":
            self._incidents.transition_incident(
                incident_id,
                IncidentTransitionRequest(target_status="triaged", reason="Orchestrator triage"),
                correlation_id=correlation_id,
            )
            current_status = "triaged"
        if current_status in {"triaged", "investigating"} and current_status != target_status:
            self._incidents.transition_incident(
                incident_id,
                IncidentTransitionRequest(
                    target_status=target_status,
                    reason=reason,
                ),
                correlation_id=correlation_id,
            )

    def _save_run(
        self,
        *,
        incident_id: str,
        project_id: str,
        topology: AgentTopology,
        status: str,
        provider_name: str | None,
        model_id: str | None,
        diagnosis_id: str | None,
        queued_reason: str | None,
        steps: list[AgentRoleOutput],
        latency_ms: int,
        correlation_id: str,
    ) -> OrchestrationRunSummary:
        rec = AgentRunRecord(
            id=str(uuid.uuid4()),
            incident_id=incident_id,
            project_id=project_id,
            topology=topology,
            status=status,
            provider_name=provider_name,
            model_id=model_id,
            diagnosis_id=diagnosis_id,
            queued_reason=queued_reason,
            steps_json=json.dumps([step.model_dump() for step in steps]),
            latency_ms=latency_ms,
            created_at=datetime.now(UTC),
        )
        self._session.add(rec)
        self._session.add(
            AuditEvent(
                timestamp=datetime.now(UTC),
                actor="ai_orchestrator",
                action=f"orchestrator.run.{status}",
                resource=incident_id,
                result=status,
                correlation_id=correlation_id,
                details_json=json.dumps(
                    {
                        "run_id": rec.id,
                        "topology": topology,
                        "provider_name": provider_name,
                        "roles_executed": len(steps),
                    }
                ),
            )
        )
        self._session.commit()
        self._session.refresh(rec)
        return _to_run_summary(rec)
