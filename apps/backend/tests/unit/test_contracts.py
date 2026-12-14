"""Contract alignment tests between Pydantic schemas and packages/contracts JSON Schema."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from guardian.ai.schemas import (
    AgentRole,
    AgentRoleOutput,
    AgentTopology,
    OrchestrateIncidentRequest,
    OrchestrationRunSummary,
    ProviderHarnessTestResponse,
    ProviderKeyUpdateRequest,
    ProviderName,
    ProvidersStatusResponse,
    ProviderStatusItem,
    ProviderUsageSummary,
)
from guardian.core.exceptions import ErrorCode
from guardian.core.resource_limits import HostResourceBudget
from guardian.modules.diagnosis.application.schemas import (
    DiagnosisSource,
    DiagnosisSummary,
    HypothesisItem,
    IncidentAnalyzeRequest,
    IncidentTimelineResponse,
    ReproductionPlan,
)
from guardian.modules.guardian_health.application.service import GuardianSelfHealth
from guardian.modules.incidents.application.schemas import (
    EvidenceItemSummary,
    IncidentDetailResponse,
    IncidentSeverity,
    IncidentSummary,
)
from guardian.modules.incidents.domain.state_machine import IncidentStatus
from guardian.modules.integrations.application.schemas import (
    IdeClientId,
    IdeClientInfo,
    IdeConfigSnippetResponse,
    McpToolInvokeRequest,
    McpToolInvokeResponse,
    McpToolScope,
)
from guardian.modules.knowledge.application.schemas import (
    DiagnosticBundleExportResponse,
    KnowledgeEntrySummary,
    OperationalMetricsSummary,
    RetentionPruneRequest,
    RetentionPruneResponse,
    SignatureCountItem,
)
from guardian.modules.monitoring.application.schemas import (
    MonitoredResourceSummary,
    MonitoringCheckResponse,
    ObservationSeverity,
    ObservationSummary,
    ResourceStatus,
)
from guardian.modules.projects.application.schemas import (
    CommonDashboardSummary,
    ProjectControls,
    ProjectDashboardSummary,
    ProjectModes,
    ProjectSummary,
)
from guardian.modules.repair_planning.application.schemas import (
    ApprovalRecordSummary,
    ApproveRepairRequest,
    CreateRepairPackageRequest,
    PatchArtifactSummary,
    RebaseResultSummary,
    RecoveryPointSummary,
    RepairDetailResponse,
    RepairPlanSummary,
    RepairStatus,
    RiskClass,
    VersionRecordSummary,
)
from guardian.modules.settings.application.schemas import AppPreferences
from guardian.modules.verification.application.schemas import (
    DockerEnvironmentStatus,
    SandboxCacheInfo,
    SandboxPrepareResponse,
    SkippedTestRecord,
    VerificationRunRequest,
    VerificationRunSummary,
    VerificationStatus,
)
from guardian.schemas.common import ErrorResponse, HealthResponse


@pytest.mark.contract
def test_common_json_schema_matches_pydantic_models() -> None:
    repo_root = Path(__file__).resolve().parents[4]
    schema_path = repo_root / "packages" / "contracts" / "json-schema" / "common.schema.json"
    contract = json.loads(schema_path.read_text(encoding="utf-8"))
    defs = contract["$defs"]

    assert defs["ErrorCode"]["enum"] == [code.value for code in ErrorCode]

    error_schema = ErrorResponse.model_json_schema()
    assert set(error_schema["properties"].keys()) == set(defs["ErrorResponse"]["properties"].keys())
    assert set(error_schema["required"]) == set(defs["ErrorResponse"]["required"])

    health_schema = HealthResponse.model_json_schema()
    assert set(health_schema["properties"].keys()) == set(
        defs["HealthResponse"]["properties"].keys()
    )
    assert set(health_schema["required"]) == set(defs["HealthResponse"]["required"])

    prefs_schema = AppPreferences.model_json_schema()
    assert set(prefs_schema["properties"].keys()) == set(
        defs["AppPreferences"]["properties"].keys()
    )


@pytest.mark.contract
def test_projects_json_schema_matches_pydantic_models() -> None:
    repo_root = Path(__file__).resolve().parents[4]
    schema_path = repo_root / "packages" / "contracts" / "json-schema" / "projects.schema.json"
    contract = json.loads(schema_path.read_text(encoding="utf-8"))
    defs = contract["$defs"]

    modes_schema = ProjectModes.model_json_schema()
    assert set(modes_schema["properties"].keys()) == set(defs["ProjectModes"]["properties"].keys())

    for model_cls, key in (
        (ProjectSummary, "ProjectSummary"),
        (ProjectControls, "ProjectControls"),
        (CommonDashboardSummary, "CommonDashboardSummary"),
        (ProjectDashboardSummary, "ProjectDashboardSummary"),
    ):
        schema = model_cls.model_json_schema()
        assert set(schema["required"]) == set(defs[key]["required"])


@pytest.mark.contract
def test_monitoring_json_schema_matches_pydantic_models() -> None:
    repo_root = Path(__file__).resolve().parents[4]
    schema_path = repo_root / "packages" / "contracts" / "json-schema" / "monitoring.schema.json"
    contract = json.loads(schema_path.read_text(encoding="utf-8"))
    defs = contract["$defs"]

    _ = (ResourceStatus, ObservationSeverity)
    for model_cls, key in (
        (HostResourceBudget, "HostResourceBudget"),
        (MonitoredResourceSummary, "MonitoredResourceSummary"),
        (ObservationSummary, "ObservationSummary"),
        (MonitoringCheckResponse, "MonitoringCheckResponse"),
    ):
        schema = model_cls.model_json_schema()
        assert set(schema["required"]) == set(defs[key]["required"])


@pytest.mark.contract
def test_incidents_json_schema_matches_pydantic_models() -> None:
    repo_root = Path(__file__).resolve().parents[4]
    schema_path = repo_root / "packages" / "contracts" / "json-schema" / "incidents.schema.json"
    contract = json.loads(schema_path.read_text(encoding="utf-8"))
    defs = contract["$defs"]

    _ = (IncidentStatus, IncidentSeverity)
    for model_cls, key in (
        (EvidenceItemSummary, "EvidenceItemSummary"),
        (IncidentSummary, "IncidentSummary"),
        (IncidentDetailResponse, "IncidentDetailResponse"),
        (GuardianSelfHealth, "GuardianSelfHealth"),
    ):
        schema = model_cls.model_json_schema()
        assert set(schema["required"]) == set(defs[key]["required"])


@pytest.mark.contract
def test_diagnosis_json_schema_matches_pydantic_models() -> None:
    repo_root = Path(__file__).resolve().parents[4]
    schema_path = repo_root / "packages" / "contracts" / "json-schema" / "diagnosis.schema.json"
    contract = json.loads(schema_path.read_text(encoding="utf-8"))
    defs = contract["$defs"]

    _ = DiagnosisSource
    for model_cls, key in (
        (HypothesisItem, "HypothesisItem"),
        (ReproductionPlan, "ReproductionPlan"),
        (DiagnosisSummary, "DiagnosisSummary"),
        (IncidentAnalyzeRequest, "IncidentAnalyzeRequest"),
        (IncidentTimelineResponse, "IncidentTimelineResponse"),
    ):
        schema = model_cls.model_json_schema()
        assert set(schema.get("required", [])) == set(defs[key]["required"])


@pytest.mark.contract
def test_ai_json_schema_matches_pydantic_models() -> None:
    repo_root = Path(__file__).resolve().parents[4]
    schema_path = repo_root / "packages" / "contracts" / "json-schema" / "ai.schema.json"
    contract = json.loads(schema_path.read_text(encoding="utf-8"))
    defs = contract["$defs"]

    _ = (ProviderName, AgentRole, AgentTopology)
    for model_cls, key in (
        (ProviderStatusItem, "ProviderStatusItem"),
        (ProvidersStatusResponse, "ProvidersStatusResponse"),
        (ProviderHarnessTestResponse, "ProviderHarnessTestResponse"),
        (ProviderKeyUpdateRequest, "ProviderKeyUpdateRequest"),
        (ProviderUsageSummary, "ProviderUsageSummary"),
        (AgentRoleOutput, "AgentRoleOutput"),
        (OrchestrationRunSummary, "OrchestrationRunSummary"),
        (OrchestrateIncidentRequest, "OrchestrateIncidentRequest"),
    ):
        schema = model_cls.model_json_schema()
        assert set(schema.get("required", [])) == set(defs[key]["required"])


@pytest.mark.contract
def test_verification_json_schema_matches_pydantic_models() -> None:
    repo_root = Path(__file__).resolve().parents[4]
    schema_path = repo_root / "packages" / "contracts" / "json-schema" / "verification.schema.json"
    contract = json.loads(schema_path.read_text(encoding="utf-8"))
    defs = contract["$defs"]

    _ = VerificationStatus
    for model_cls, key in (
        (SkippedTestRecord, "SkippedTestRecord"),
        (SandboxCacheInfo, "SandboxCacheInfo"),
        (DockerEnvironmentStatus, "DockerEnvironmentStatus"),
        (SandboxPrepareResponse, "SandboxPrepareResponse"),
        (VerificationRunRequest, "VerificationRunRequest"),
        (VerificationRunSummary, "VerificationRunSummary"),
    ):
        schema = model_cls.model_json_schema()
        assert set(schema.get("required", [])) == set(defs[key]["required"])


@pytest.mark.contract
def test_repairs_json_schema_matches_pydantic_models() -> None:
    repo_root = Path(__file__).resolve().parents[4]
    schema_path = repo_root / "packages" / "contracts" / "json-schema" / "repairs.schema.json"
    contract = json.loads(schema_path.read_text(encoding="utf-8"))
    defs = contract["$defs"]

    _ = (RiskClass, RepairStatus)
    for model_cls, key in (
        (PatchArtifactSummary, "PatchArtifactSummary"),
        (RepairPlanSummary, "RepairPlanSummary"),
        (ApprovalRecordSummary, "ApprovalRecordSummary"),
        (RecoveryPointSummary, "RecoveryPointSummary"),
        (VersionRecordSummary, "VersionRecordSummary"),
        (CreateRepairPackageRequest, "CreateRepairPackageRequest"),
        (ApproveRepairRequest, "ApproveRepairRequest"),
        (RepairDetailResponse, "RepairDetailResponse"),
        (RebaseResultSummary, "RebaseResultSummary"),
    ):
        schema = model_cls.model_json_schema()
        assert set(schema.get("required", [])) == set(defs[key]["required"])


@pytest.mark.contract
def test_integrations_json_schema_matches_pydantic_models() -> None:
    repo_root = Path(__file__).resolve().parents[4]
    schema_path = repo_root / "packages" / "contracts" / "json-schema" / "integrations.schema.json"
    contract = json.loads(schema_path.read_text(encoding="utf-8"))
    defs = contract["$defs"]

    _ = (IdeClientId, McpToolScope)
    for model_cls, key in (
        (IdeClientInfo, "IdeClientInfo"),
        (McpToolInvokeRequest, "McpToolInvokeRequest"),
        (McpToolInvokeResponse, "McpToolInvokeResponse"),
        (IdeConfigSnippetResponse, "IdeConfigSnippetResponse"),
    ):
        schema = model_cls.model_json_schema()
        assert set(schema.get("required", [])) == set(defs[key]["required"])


@pytest.mark.contract
def test_analytics_json_schema_matches_pydantic_models() -> None:
    repo_root = Path(__file__).resolve().parents[4]
    schema_path = repo_root / "packages" / "contracts" / "json-schema" / "analytics.schema.json"
    contract = json.loads(schema_path.read_text(encoding="utf-8"))
    defs = contract["$defs"]

    for model_cls, key in (
        (SignatureCountItem, "SignatureCountItem"),
        (KnowledgeEntrySummary, "KnowledgeEntrySummary"),
        (OperationalMetricsSummary, "OperationalMetricsSummary"),
        (DiagnosticBundleExportResponse, "DiagnosticBundleExportResponse"),
        (RetentionPruneRequest, "RetentionPruneRequest"),
        (RetentionPruneResponse, "RetentionPruneResponse"),
    ):
        schema = model_cls.model_json_schema()
        assert set(schema.get("required", [])) == set(defs[key]["required"])
