"""Autonomous rule-governed pipeline: Detected Incident -> AI -> Sandbox Fix -> Approval."""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from guardian.ai.adapters.clients import FreeProviderClient
from guardian.core.config import GuardianSettings
from guardian.core.exceptions import GuardianError
from guardian.infrastructure.encryption.credential_store import SecretStore
from guardian.modules.ai_orchestration.application.service import AiOrchestrationService
from guardian.modules.incidents.application.service import IncidentService
from guardian.modules.patch_management.application.rebase_service import PatchRebaseService
from guardian.modules.projects.application.service import ProjectService
from guardian.modules.repair_planning.application.service import RepairPlanningService
from guardian.modules.sandbox.infrastructure.backends import SandboxBackend

logger = logging.getLogger("guardian.ai.autonomous")


class AutonomousAiPipeline:
    """Automatically execute diagnosis, sandbox fix staging, and auto-rebase under rules.

    Non-negotiable rule gates enforced:
    - Global ai_enabled + per-project ai_diagnosis + free_ai_enabled + outbound_consent_granted
      must all be True, and monitoring_only must be False.
    - Every external call stays ₹0 via FreeProviderRouter / ZeroCostGuard.
    - Candidate patches only execute inside isolated sandboxes and halt at awaiting_approval
      requiring explicit SHA-256 hash-bound human approval.
    """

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
        self._secret_store = secret_store
        self._provider_client = provider_client
        self._sandbox_backend = sandbox_backend
        self._projects = ProjectService(session)
        self._incidents = IncidentService(session)

    def run_for_project(
        self,
        project_id: str,
        *,
        correlation_id: str = "autopilot",
        max_incidents: int = 3,
    ) -> list[str]:
        """Process open 'detected' incidents and auto-rebase pending repairs for one project."""
        if not self._settings.ai_enabled or self._settings.paid_providers_allowed:
            return []

        project = self._projects.get_project(project_id)
        controls = self._projects.get_controls(project_id)
        if project.status != "active" or controls.modes.monitoring_only:
            return []
        if not (
            controls.modes.ai_diagnosis
            and controls.ai_policy.free_ai_enabled
            and controls.ai_policy.outbound_consent_granted
        ):
            return []

        orchestrator = AiOrchestrationService(
            self._session,
            settings=self._settings,
            secret_store=self._secret_store,
            provider_client=self._provider_client,
            sandbox_backend=self._sandbox_backend,
        )

        processed_run_ids: list[str] = []
        detected = self._incidents.list_incidents(
            project_id=project_id,
            status="detected",
            limit=max_incidents,
        )
        for inc in detected:
            try:
                run = orchestrator.orchestrate_incident(
                    inc.id,
                    topology="four_role_sequential",
                    bypass_deterministic=not controls.ai_policy.deterministic_first,
                    auto_create_repair=controls.modes.fix_in_sandbox,
                    correlation_id=correlation_id,
                )
                if (
                    controls.modes.fix_in_sandbox
                    and controls.sandbox.allowed_commands
                    and run.model_id == "deterministic-local"
                    and run.generated_repair_id is None
                ):
                    run = orchestrator.orchestrate_incident(
                        inc.id,
                        topology="four_role_sequential",
                        bypass_deterministic=True,
                        auto_create_repair=True,
                        correlation_id=correlation_id,
                    )
                processed_run_ids.append(run.id)
            except GuardianError as exc:
                logger.warning(
                    "Autonomous AI pipeline skipped incident safely: %s",
                    exc.message,
                )

        if controls.modes.fix_in_sandbox and controls.sandbox.auto_rebase_pending:
            repairs = RepairPlanningService(
                self._session,
                settings=self._settings,
                sandbox_backend=self._sandbox_backend,
            ).list_project_repairs(project_id)
            rebaser = PatchRebaseService(
                self._session,
                settings=self._settings,
                sandbox_backend=self._sandbox_backend,
            )
            for rep in repairs:
                if rep.status != "awaiting_approval":
                    continue
                try:
                    rebaser.rebase_if_stale(rep.id, correlation_id=correlation_id)
                except GuardianError as exc:
                    logger.warning("Autonomous auto-rebase notice for %s: %s", rep.id, exc.message)

        return processed_run_ids
