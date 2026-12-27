import { type KeyboardEvent, type ReactElement, useEffect, useState } from "react";
import type {
  DiagnosticBundleExportResponse,
  DockerEnvironmentStatus,
  GitDiffResponse,
  IncidentStatus,
  IncidentSummary,
  IncidentTimelineResponse,
  KnowledgeEntrySummary,
  MonitoredResourceSummary,
  ObservationSummary,
  OperationalMetricsSummary,
  OrchestrationRunSummary,
  OtlpTraceSummary,
  ProjectControlsUpdate,
  ProjectDashboardSummary,
  ProjectGitOverviewResponse,
  ProjectUpdateRequest,
  RepairDetailResponse,
  RepairPlanSummary,
  RetentionPruneResponse,
  SandboxBackendMode,
  SandboxCacheInfo,
  SandboxPrepareResponse,
  VerificationRunSummary,
  VersioningMode,
  VersionRecordSummary,
} from "@guardian/shared-types";
import { AnalyticsAndKnowledgePanel } from "../../features/analytics/AnalyticsAndKnowledgePanel";
import { GitHistoryPanel } from "../../features/git/GitHistoryPanel";
import { IncidentEvidencePanel } from "../../features/incidents/IncidentEvidencePanel";
import { TraceWaterfallPanel } from "../../features/monitoring/TraceWaterfallPanel";
import { RepairApprovalPanel } from "../../features/patch-review/RepairApprovalPanel";
import { ProjectControlsPanel } from "../../features/project-management/ProjectControlsPanel";
import { VerificationPanel } from "../../features/test-results/VerificationPanel";

export type ProjectTab =
  "overview" | "incidents" | "verification" | "repairs" | "git" | "analytics" | "controls";

interface ProjectDashboardPageProps {
  dashboard: ProjectDashboardSummary;
  resources: MonitoredResourceSummary[];
  observations: ObservationSummary[];
  incidents: IncidentSummary[];
  dockerStatus: DockerEnvironmentStatus | null;
  sandboxCache: SandboxCacheInfo | null;
  verifications: VerificationRunSummary[];
  sandboxBackend?: SandboxBackendMode;
  autoStartDocker?: boolean;
  repairs: RepairPlanSummary[];
  versions: VersionRecordSummary[];
  gitOverview?: ProjectGitOverviewResponse | null;
  projectMetrics: OperationalMetricsSummary | null;
  projectKnowledge: KnowledgeEntrySummary[];
  traces?: OtlpTraceSummary[];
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
  onUpdateSandboxMode?: (patch: {
    sandbox_backend?: SandboxBackendMode;
    auto_start_docker?: boolean;
  }) => Promise<void>;
  onPrepareSandbox: () => Promise<SandboxPrepareResponse>;
  onRunHarnessSmokeTest: () => Promise<VerificationRunSummary>;
  onRunVerification: (command: string | null) => Promise<void>;
  onLoadRepairDetail: (repairId: string) => Promise<RepairDetailResponse>;
  onTabChange?: (tab: ProjectTab) => void;
  onRebaseRepair: (repairId: string) => Promise<void>;
  onApproveRepair: (repairId: string, patchSha256: string, mode: VersioningMode) => Promise<void>;
  onRejectRepair: (repairId: string) => Promise<void>;
  onRollbackRepair: (repairId: string) => Promise<void>;
  onRefreshGit?: () => Promise<void>;
  onLoadGitDiff?: (params: {
    commitSha?: string | null;
    filePath?: string | null;
  }) => Promise<GitDiffResponse>;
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
  sandboxBackend = "docker",
  autoStartDocker = false,
  repairs,
  versions,
  gitOverview = null,
  projectMetrics,
  projectKnowledge,
  traces = [],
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
  onUpdateSandboxMode,
  onPrepareSandbox,
  onRunHarnessSmokeTest,
  onRunVerification,
  onLoadRepairDetail,
  onTabChange,
  onRebaseRepair,
  onApproveRepair,
  onRejectRepair,
  onRollbackRepair,
  onRefreshGit = async () => Promise.resolve(),
  onLoadGitDiff = async () =>
    Promise.resolve({ target: "working-tree", file_path: null, diff_text: "", truncated: false }),
  onSearchProjectKnowledge,
  onExportProjectDiagnostics,
  onPruneProjectHistory,
  onTransitionIncident,
  onUnregister,
}: ProjectDashboardPageProps): ReactElement {
  const [activeTab, setActiveTab] = useState<ProjectTab>(initialTab);
  const { project, controls } = dashboard;

  useEffect(() => {
    const main = document.getElementById("main-content");
    if (main) {
      main.scrollTop = 0;
    }
  }, [activeTab]);

  const selectTab = (next: ProjectTab): void => {
    setActiveTab(next);
    onTabChange?.(next);
  };

  useEffect(() => {
    const tabOrder: ProjectTab[] = [
      "overview",
      "incidents",
      "verification",
      "repairs",
      "git",
      "analytics",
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
          onTabChange?.(nextTab);
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [onTabChange]);

  const handleTabListKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const tabOrder: ProjectTab[] = [
      "overview",
      "incidents",
      "verification",
      "repairs",
      "git",
      "analytics",
      "controls",
    ];
    const idx = tabOrder.indexOf(activeTab);
    if (event.key === "ArrowRight") {
      event.preventDefault();
      const next = tabOrder[(idx + 1) % tabOrder.length];
      if (next) selectTab(next);
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      const prev = tabOrder[(idx - 1 + tabOrder.length) % tabOrder.length];
      if (prev) selectTab(prev);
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
    <div key={project.id} className="view-enter">
      <header className="project-head">
        <div className="project-crumb">
          <span>Workspaces</span>
          <span aria-hidden="true">/</span>
          <strong>{project.name}</strong>
        </div>
        <div className="project-title-row">
          <div className="project-title">
            <h2>Project Workspace · {project.name}</h2>
            <p className="project-meta">
              {project.root_path} · {project.stack_preset}
            </p>
          </div>
          <div className="inline-form">
            <button type="button" onClick={onBackToCommon}>
              Back to Dashboard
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
        </div>
      </header>

      <div className="project-summary" aria-label="Project state">
        <div className="summary-item">
          <span className="summary-label">Status</span>
          <span className="summary-value">
            <span className={`badge ${project.status === "active" ? "ok" : "warn"}`}>
              {project.status.toUpperCase()}
            </span>
          </span>
        </div>
        <div className="summary-item">
          <span className="summary-label">Git</span>
          <span className="summary-value mono">
            {project.discovery.git.is_git_repo
              ? `${project.discovery.git.branch ?? "detached"}${project.discovery.git.is_dirty ? " (dirty)" : " (clean)"}`
              : "Not a Git repo"}
          </span>
        </div>
        <div className="summary-item">
          <span className="summary-label">Mode</span>
          <span className="summary-value">
            {controls.modes.monitoring_only
              ? "Monitoring Only"
              : controls.modes.fix_in_sandbox
                ? "Fix in Sandbox"
                : "AI Diagnosis"}
          </span>
        </div>
        <div className="summary-item">
          <span className="summary-label">Monitors</span>
          <span className="summary-value mono-num">{enabledMonitorNames.length} active</span>
        </div>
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
          className={activeTab === "overview" ? "active" : ""}
          onClick={() => {
            selectTab("overview");
          }}
        >
          Overview &amp; Monitors
        </button>
        <button
          type="button"
          role="tab"
          title="Shortcut: Alt+2"
          aria-selected={activeTab === "incidents"}
          className={activeTab === "incidents" ? "active" : ""}
          onClick={() => {
            selectTab("incidents");
          }}
        >
          Incidents &amp; Evidence ({incidents.length})
        </button>
        <button
          type="button"
          role="tab"
          title="Shortcut: Alt+3"
          aria-selected={activeTab === "verification"}
          className={activeTab === "verification" ? "active" : ""}
          onClick={() => {
            selectTab("verification");
          }}
        >
          Sandbox &amp; Verification ({verifications.length})
        </button>
        <button
          type="button"
          role="tab"
          title="Shortcut: Alt+4"
          aria-selected={activeTab === "repairs"}
          className={activeTab === "repairs" ? "active" : ""}
          onClick={() => {
            selectTab("repairs");
          }}
        >
          Repairs &amp; Recovery ({repairs.length})
        </button>
        <button
          type="button"
          role="tab"
          title="Shortcut: Alt+5"
          aria-selected={activeTab === "git"}
          className={activeTab === "git" ? "active" : ""}
          onClick={() => {
            selectTab("git");
          }}
        >
          Git &amp; History (
          {gitOverview && Array.isArray(gitOverview.changed_files)
            ? gitOverview.changed_files.length
            : project.discovery.git.changed_files.length}
          )
        </button>
        <button
          type="button"
          role="tab"
          title="Shortcut: Alt+6"
          aria-selected={activeTab === "analytics"}
          className={activeTab === "analytics" ? "active" : ""}
          onClick={() => {
            selectTab("analytics");
          }}
        >
          Knowledge &amp; Analytics
        </button>
        <button
          type="button"
          role="tab"
          title="Shortcut: Alt+7"
          aria-selected={activeTab === "controls"}
          className={activeTab === "controls" ? "active" : ""}
          onClick={() => {
            selectTab("controls");
          }}
        >
          Project Controls
        </button>
      </div>

      <div key={activeTab} className="view-enter">
        {activeTab === "overview" && (
          <div className="overview-stack">
            <div className="overview-split">
              <div className="status-card">
                <div className="section-head">
                  <h3>Enabled Monitors ({enabledMonitorNames.length})</h3>
                  <span className="subtitle mono-num">
                    {resources.length} {resources.length === 1 ? "check" : "checks"} recorded
                  </span>
                </div>
                <div className="checkbox-bar">
                  {enabledMonitorNames.map((name) => (
                    <span key={name} className="badge ok">
                      {name}
                    </span>
                  ))}
                </div>
                {resources.length === 0 ? (
                  <p className="empty-note">
                    No probe results yet. Run Check Now to take a first reading.
                  </p>
                ) : (
                  resources.map((res) => (
                    <div key={res.id} className="status-row">
                      <span>
                        <strong>{res.resource_type}</strong> ·{" "}
                        <span className="mono-num">{res.target}</span>
                      </span>
                      <span className={`badge ${res.status === "healthy" ? "ok" : "warn"}`}>
                        {res.status}
                      </span>
                    </div>
                  ))
                )}
              </div>

              <div className="status-card">
                <div className="section-head">
                  <h3>Project Scan</h3>
                  <span className="subtitle">Read-only discovery</span>
                </div>
                <div className="status-row">
                  <span className="instrument-label">Languages</span>
                  <span className="summary-value">
                    {project.discovery.languages.length > 0
                      ? project.discovery.languages.join(", ")
                      : "None detected"}
                  </span>
                </div>
                <div className="status-row">
                  <span className="instrument-label">Manifests</span>
                  <span className="summary-value">
                    {project.discovery.manifests.length > 0
                      ? project.discovery.manifests.join(", ")
                      : "None detected"}
                  </span>
                </div>
                <div className="status-row">
                  <span className="instrument-label">Suggested commands</span>
                  <span className="summary-value mono">
                    {project.discovery.suggested_commands.length > 0
                      ? project.discovery.suggested_commands.join(", ")
                      : "None suggested"}
                  </span>
                </div>
                <div className="status-row">
                  <span className="instrument-label">Latest snapshot</span>
                  <span className="summary-value mono">
                    {dashboard.latest_snapshot_id ?? "None"}
                  </span>
                </div>
              </div>
            </div>

            <div className="status-card">
              <div className="section-head">
                <h3>Recent Redacted Observations ({observations.length})</h3>
                <span className="subtitle">Secret-shaped values are removed before storage.</span>
              </div>
              {observations.length === 0 ? (
                <p className="empty-note">No observations captured yet.</p>
              ) : (
                observations.map((obs) => (
                  <div key={obs.id} className="status-row">
                    <div>
                      <strong>{obs.collector}</strong>: {obs.summary}
                      <div className="subtitle mono-num">{obs.observed_at}</div>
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

            {(controls.monitors.watch_otlp || traces.length > 0) && (
              <TraceWaterfallPanel traces={traces} otlpEnabled={controls.monitors.watch_otlp} />
            )}
          </div>
        )}

        {activeTab === "incidents" && (
          <IncidentEvidencePanel
            incidents={incidents}
            verifications={verifications}
            repairs={repairs}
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
            sandboxBackend={sandboxBackend}
            autoStartDocker={autoStartDocker}
            saving={saving}
            {...(onUpdateSandboxMode ? { onUpdateSandboxMode } : {})}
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

        {activeTab === "git" && (
          <GitHistoryPanel
            overview={gitOverview}
            versions={versions}
            saving={saving}
            onRefreshGit={onRefreshGit}
            onLoadGitDiff={onLoadGitDiff}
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
    </div>
  );
}
