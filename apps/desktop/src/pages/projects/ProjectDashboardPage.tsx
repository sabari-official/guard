import { type KeyboardEvent, type ReactElement, useEffect, useState } from "react";
import type {
  DiagnosticBundleExportResponse,
  DockerEnvironmentStatus,
  IdeClientId,
  IdeConfigSnippetResponse,
  IncidentStatus,
  IncidentSummary,
  IncidentTimelineResponse,
  KnowledgeEntrySummary,
  MonitoredResourceSummary,
  ObservationSummary,
  OperationalMetricsSummary,
  OrchestrationRunSummary,
  ProjectControlsUpdate,
  ProjectDashboardSummary,
  ProjectUpdateRequest,
  RepairDetailResponse,
  RepairPlanSummary,
  RetentionPruneResponse,
  SandboxCacheInfo,
  SandboxPrepareResponse,
  VerificationRunSummary,
  VersioningMode,
  VersionRecordSummary,
} from "@guardian/shared-types";
import { AnalyticsAndKnowledgePanel } from "../../features/analytics/AnalyticsAndKnowledgePanel";
import { IncidentEvidencePanel } from "../../features/incidents/IncidentEvidencePanel";
import { IdeIntegrationsPanel } from "../../features/integrations/IdeIntegrationsPanel";
import { RepairApprovalPanel } from "../../features/patch-review/RepairApprovalPanel";
import { ProjectControlsPanel } from "../../features/project-management/ProjectControlsPanel";
import { VerificationPanel } from "../../features/test-results/VerificationPanel";

export type ProjectTab =
  "overview" | "incidents" | "verification" | "repairs" | "analytics" | "integrations" | "controls";

interface ProjectDashboardPageProps {
  dashboard: ProjectDashboardSummary;
  resources: MonitoredResourceSummary[];
  observations: ObservationSummary[];
  incidents: IncidentSummary[];
  dockerStatus: DockerEnvironmentStatus | null;
  sandboxCache: SandboxCacheInfo | null;
  verifications: VerificationRunSummary[];
  repairs: RepairPlanSummary[];
  versions: VersionRecordSummary[];
  projectMetrics: OperationalMetricsSummary | null;
  projectKnowledge: KnowledgeEntrySummary[];
  lastDiagnosticExport: DiagnosticBundleExportResponse | null;
  lastRetentionPrune: RetentionPruneResponse | null;
  initialTab?: ProjectTab;
  lastOrchestration: OrchestrationRunSummary | null;
  saving: boolean;
  onBackToCommon: () => void;
  onCheckNow: () => Promise<void>;
  onRediscover: () => Promise<void>;
  onUpdateProject: (patch: ProjectUpdateRequest) => Promise<void>;
  onUpdateControls: (patch: ProjectControlsUpdate) => Promise<void>;
  onLoadIncidentTimeline: (incidentId: string) => Promise<IncidentTimelineResponse>;
  onAnalyzeIncident: (incidentId: string, forceRefresh: boolean) => Promise<void>;
  onOrchestrateIncident: (incidentId: string) => Promise<void>;
  onRefreshDocker: () => Promise<void>;
  onPrepareSandbox: () => Promise<SandboxPrepareResponse>;
  onRunHarnessSmokeTest: () => Promise<VerificationRunSummary>;
  onRunVerification: (command: string | null) => Promise<void>;
  onLoadRepairDetail: (repairId: string) => Promise<RepairDetailResponse>;
  onLoadIdeConfig: (projectId: string, clientId: IdeClientId) => Promise<IdeConfigSnippetResponse>;
  onRebaseRepair: (repairId: string) => Promise<void>;
  onApproveRepair: (repairId: string, patchSha256: string, mode: VersioningMode) => Promise<void>;
  onRejectRepair: (repairId: string) => Promise<void>;
  onRollbackRepair: (repairId: string) => Promise<void>;
  onSearchProjectKnowledge: (query: string) => Promise<void>;
  onExportProjectDiagnostics: () => Promise<void>;
  onPruneProjectHistory: () => Promise<void>;
  onTransitionIncident: (
    incidentId: string,
    targetStatus: IncidentStatus,
    reason?: string | null,
  ) => Promise<void>;
  onUnregister: () => Promise<void>;
}

export function ProjectDashboardPage({
  dashboard,
  resources,
  observations,
  incidents,
  dockerStatus,
  sandboxCache,
  verifications,
  repairs,
  versions,
  projectMetrics,
  projectKnowledge,
  lastDiagnosticExport,
  lastRetentionPrune,
  initialTab = "overview",
  lastOrchestration,
  saving,
  onBackToCommon,
  onCheckNow,
  onRediscover,
  onUpdateProject,
  onUpdateControls,
  onLoadIncidentTimeline,
  onAnalyzeIncident,
  onOrchestrateIncident,
  onRefreshDocker,
  onPrepareSandbox,
  onRunHarnessSmokeTest,
  onRunVerification,
  onLoadRepairDetail,
  onLoadIdeConfig,
  onRebaseRepair,
  onApproveRepair,
  onRejectRepair,
  onRollbackRepair,
  onSearchProjectKnowledge,
  onExportProjectDiagnostics,
  onPruneProjectHistory,
  onTransitionIncident,
  onUnregister,
}: ProjectDashboardPageProps): ReactElement {
  const [activeTab, setActiveTab] = useState<ProjectTab>(initialTab);
  const { project, controls } = dashboard;

  useEffect(() => {
    const tabOrder: ProjectTab[] = [
      "overview",
      "incidents",
      "verification",
      "repairs",
      "analytics",
      "integrations",
      "controls",
    ];
    const onKeyDown = (event: globalThis.KeyboardEvent) => {
      if (!event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) {
        return;
      }
      const num = Number.parseInt(event.key, 10);
      if (num >= 1 && num <= tabOrder.length) {
        event.preventDefault();
        const nextTab = tabOrder[num - 1];
        if (nextTab) {
          setActiveTab(nextTab);
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  const handleTabListKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const tabOrder: ProjectTab[] = [
      "overview",
      "incidents",
      "verification",
      "repairs",
      "analytics",
      "integrations",
      "controls",
    ];
    const idx = tabOrder.indexOf(activeTab);
    if (event.key === "ArrowRight") {
      event.preventDefault();
      const next = tabOrder[(idx + 1) % tabOrder.length];
      if (next) setActiveTab(next);
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      const prev = tabOrder[(idx - 1 + tabOrder.length) % tabOrder.length];
      if (prev) setActiveTab(prev);
    }
  };

  const enabledMonitorNames: string[] = [];
  if (controls.monitors.watch_processes) enabledMonitorNames.push("Processes / PID");
  if (controls.monitors.watch_ports) enabledMonitorNames.push("Port Conflicts");
  if (controls.monitors.watch_logs) enabledMonitorNames.push("Log Files");
  if (controls.monitors.watch_http_health) enabledMonitorNames.push("HTTP Health");
  if (controls.monitors.watch_db_probe) enabledMonitorNames.push("Local DB Probe");
  if (controls.monitors.watch_config_git_drift) enabledMonitorNames.push("Config & Git Drift");
  if (controls.monitors.watch_otlp) enabledMonitorNames.push("Local OTLP");
  if (controls.monitors.watch_resources) enabledMonitorNames.push("Resource Thresholds");

  return (
    <div>
      <header className="app-header">
        <div>
          <span className="section-eyebrow">PROJECT WORKBENCH // {project.stack_preset}</span>
          <h2>{project.name}</h2>
          <p className="subtitle mono-num">{project.root_path}</p>
        </div>
        <div className="inline-form">
          <button type="button" onClick={onBackToCommon}>
            Common Dashboard
          </button>
          <button
            type="button"
            className="primary"
            disabled={saving}
            onClick={() => void onCheckNow()}
          >
            Check Now
          </button>
          <button type="button" disabled={saving} onClick={() => void onRediscover()}>
            Discover Now
          </button>
          <button
            type="button"
            disabled={saving}
            onClick={() => {
              void onUpdateProject({
                status: project.status === "active" ? "paused" : "active",
              });
            }}
          >
            {project.status === "active" ? "Pause Project" : "Resume Project"}
          </button>
          <button
            type="button"
            className="danger"
            disabled={saving}
            onClick={() => void onUnregister()}
          >
            Remove
          </button>
        </div>
      </header>

      <div className="checkbox-bar" aria-label="Quick project mode switches">
        <span className={`badge ${project.status === "active" ? "ok" : "warn"}`}>
          {project.status.toUpperCase()}
        </span>
        <span className="badge">
          Git:{" "}
          {project.discovery.git.is_git_repo
            ? `${project.discovery.git.branch ?? "detached"}${project.discovery.git.is_dirty ? " (dirty)" : " (clean)"}`
            : "Not a Git repo"}
        </span>
        <span className="badge">
          Mode:{" "}
          {controls.modes.monitoring_only
            ? "Monitoring Only"
            : controls.modes.fix_in_sandbox
              ? "Fix in Sandbox"
              : "AI Diagnosis"}
        </span>
        <span className="badge">MCP: {controls.mcp.mcp_enabled ? "Enabled" : "Off"}</span>
      </div>

      <div
        className="tab-row"
        role="tablist"
        aria-label="Project sections"
        onKeyDown={handleTabListKeyDown}
      >
        <button
          type="button"
          role="tab"
          title="Shortcut: Alt+1"
          aria-selected={activeTab === "overview"}
          className={activeTab === "overview" ? "primary" : ""}
          onClick={() => {
            setActiveTab("overview");
          }}
        >
          Overview &amp; Monitors
        </button>
        <button
          type="button"
          role="tab"
          title="Shortcut: Alt+2"
          aria-selected={activeTab === "incidents"}
          className={activeTab === "incidents" ? "primary" : ""}
          onClick={() => {
            setActiveTab("incidents");
          }}
        >
          Incidents &amp; Evidence ({incidents.length})
        </button>
        <button
          type="button"
          role="tab"
          title="Shortcut: Alt+3"
          aria-selected={activeTab === "verification"}
          className={activeTab === "verification" ? "primary" : ""}
          onClick={() => {
            setActiveTab("verification");
          }}
        >
          Sandbox &amp; Verification ({verifications.length})
        </button>
        <button
          type="button"
          role="tab"
          title="Shortcut: Alt+4"
          aria-selected={activeTab === "repairs"}
          className={activeTab === "repairs" ? "primary" : ""}
          onClick={() => {
            setActiveTab("repairs");
          }}
        >
          Repairs &amp; Recovery ({repairs.length})
        </button>
        <button
          type="button"
          role="tab"
          title="Shortcut: Alt+5"
          aria-selected={activeTab === "analytics"}
          className={activeTab === "analytics" ? "primary" : ""}
          onClick={() => {
            setActiveTab("analytics");
          }}
        >
          Knowledge &amp; Analytics
        </button>
        <button
          type="button"
          role="tab"
          title="Shortcut: Alt+6"
          aria-selected={activeTab === "integrations"}
          className={activeTab === "integrations" ? "primary" : ""}
          onClick={() => {
            setActiveTab("integrations");
          }}
        >
          IDE &amp; MCP
        </button>
        <button
          type="button"
          role="tab"
          title="Shortcut: Alt+7"
          aria-selected={activeTab === "controls"}
          className={activeTab === "controls" ? "primary" : ""}
          onClick={() => {
            setActiveTab("controls");
          }}
        >
          Project Controls
        </button>
      </div>

      {activeTab === "overview" && (
        <div>
          <div className="status-card">
            <h3>Enabled Monitors ({enabledMonitorNames.length})</h3>
            <div className="checkbox-bar">
              {enabledMonitorNames.map((name) => (
                <span key={name} className="badge ok">
                  {name}
                </span>
              ))}
            </div>
            {resources.length === 0 ? (
              <p className="subtitle">No monitor checks recorded yet. Click Check Now to probe.</p>
            ) : (
              resources.map((res) => (
                <div key={res.id} className="status-row">
                  <span>
                    <strong>{res.resource_type}</strong> — {res.target}
                  </span>
                  <span className={`badge ${res.status === "healthy" ? "ok" : "warn"}`}>
                    {res.status}
                  </span>
                </div>
              ))
            )}
          </div>

          <div className="status-card">
            <h3>Recent Redacted Observations ({observations.length})</h3>
            {observations.length === 0 ? (
              <p className="subtitle">No observations captured yet.</p>
            ) : (
              observations.map((obs) => (
                <div key={obs.id} className="status-row">
                  <div>
                    <strong>{obs.collector}</strong>: {obs.summary}
                    <div className="subtitle">{obs.observed_at}</div>
                  </div>
                  <span
                    className={`badge ${
                      obs.severity === "info"
                        ? "ok"
                        : obs.severity === "warning"
                          ? "warn"
                          : "locked"
                    }`}
                  >
                    {obs.severity}
                  </span>
                </div>
              ))
            )}
          </div>

          <div className="status-card">
            <h3>Read-Only Discovery</h3>
            <div className="status-row">
              <span>Languages</span>
              <span>
                {project.discovery.languages.length > 0
                  ? project.discovery.languages.join(", ")
                  : "None detected"}
              </span>
            </div>
            <div className="status-row">
              <span>Manifests</span>
              <span>
                {project.discovery.manifests.length > 0
                  ? project.discovery.manifests.join(", ")
                  : "None detected"}
              </span>
            </div>
            <div className="status-row">
              <span>Suggested sandbox commands</span>
              <span>
                {project.discovery.suggested_commands.length > 0
                  ? project.discovery.suggested_commands.join(", ")
                  : "None suggested"}
              </span>
            </div>
            <div className="status-row">
              <span>Latest snapshot</span>
              <span>{dashboard.latest_snapshot_id ?? "None"}</span>
            </div>
          </div>
        </div>
      )}

      {activeTab === "incidents" && (
        <IncidentEvidencePanel
          incidents={incidents}
          saving={saving}
          aiEligibleForProject={
            !controls.modes.monitoring_only &&
            controls.modes.ai_diagnosis &&
            controls.ai_policy.free_ai_enabled &&
            controls.ai_policy.outbound_consent_granted
          }
          lastOrchestration={lastOrchestration}
          onLoadTimeline={onLoadIncidentTimeline}
          onAnalyzeIncident={onAnalyzeIncident}
          onOrchestrateIncident={onOrchestrateIncident}
          onTransition={onTransitionIncident}
        />
      )}

      {activeTab === "verification" && (
        <VerificationPanel
          controls={controls}
          dockerStatus={dockerStatus}
          sandboxCache={sandboxCache}
          verifications={verifications}
          saving={saving}
          onRefreshDocker={onRefreshDocker}
          onPrepareSandbox={onPrepareSandbox}
          onRunHarnessSmokeTest={onRunHarnessSmokeTest}
          onRunVerification={onRunVerification}
        />
      )}

      {activeTab === "repairs" && (
        <RepairApprovalPanel
          repairs={repairs}
          versions={versions}
          defaultVersioningMode={controls.versioning.versioning_mode}
          saving={saving}
          onLoadRepairDetail={onLoadRepairDetail}
          onRebaseRepair={onRebaseRepair}
          onApproveRepair={onApproveRepair}
          onRejectRepair={onRejectRepair}
          onRollbackRepair={onRollbackRepair}
        />
      )}

      {activeTab === "integrations" && (
        <IdeIntegrationsPanel
          projectId={project.id}
          mcpControls={controls.mcp}
          onLoadIdeConfig={onLoadIdeConfig}
        />
      )}

      {activeTab === "analytics" && (
        <AnalyticsAndKnowledgePanel
          title={`Project Analytics · ${project.name}`}
          metrics={projectMetrics}
          entries={projectKnowledge}
          lastExport={lastDiagnosticExport}
          lastPrune={lastRetentionPrune}
          saving={saving}
          onSearch={onSearchProjectKnowledge}
          onExportDiagnostics={onExportProjectDiagnostics}
          onPruneRetention={onPruneProjectHistory}
        />
      )}

      {activeTab === "controls" && (
        <ProjectControlsPanel controls={controls} saving={saving} onUpdate={onUpdateControls} />
      )}
    </div>
  );
}
