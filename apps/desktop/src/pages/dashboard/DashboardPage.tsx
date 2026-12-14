import {
  type FormEvent,
  type ReactElement,
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";
import type {
  AppPreferences,
  AppPreferencesUpdate,
  AuditEventSummary,
  CommonDashboardSummary,
  DiagnosticBundleExportResponse,
  DockerEnvironmentStatus,
  GuardianSelfHealth,
  HealthResponse,
  HostResourceBudget,
  IdeClientId,
  IncidentStatus,
  IncidentSummary,
  KnowledgeEntrySummary,
  MonitoredResourceSummary,
  ObservationSummary,
  OperationalMetricsSummary,
  OrchestrationRunSummary,
  ProjectControlsUpdate,
  ProjectDashboardSummary,
  ProjectUpdateRequest,
  ProviderName,
  ProvidersStatusResponse,
  RepairPlanSummary,
  RetentionPruneResponse,
  SandboxCacheInfo,
  StackPreset,
  ThemeMode,
  VerificationRunSummary,
  VersioningMode,
  VersionRecordSummary,
} from "@guardian/shared-types";
import { BrandMark } from "../../components/BrandMark";
import { CommandPalette, type PaletteCommand } from "../../components/CommandPalette";
import { MeterBar } from "../../components/MeterBar";
import { StatusFooterBar } from "../../components/StatusFooterBar";
import { WindowTitlebar } from "../../components/WindowTitlebar";
import { AnalyticsAndKnowledgePanel } from "../../features/analytics/AnalyticsAndKnowledgePanel";
import { AuditActivityPanel } from "../../features/audit/AuditActivityPanel";
import { FreeProvidersPanel } from "../../features/diagnosis/FreeProvidersPanel";
import {
  analyzeIncident,
  approveRepair,
  deleteProviderCredential,
  discoverProject,
  exportDiagnosticBundle,
  fetchAuditEvents,
  fetchCommonDashboard,
  fetchDockerStatus,
  fetchHealth,
  fetchHostBudget,
  fetchIdeMcpConfig,
  fetchIncidents,
  fetchIncidentTimeline,
  fetchOperationalMetrics,
  fetchPreferences,
  fetchProjectDashboard,
  fetchProjectObservations,
  fetchProjectRepairs,
  fetchProjectResources,
  fetchProjectVerifications,
  fetchProjectVersions,
  fetchProvidersStatus,
  fetchRepairDetail,
  fetchSandboxCache,
  fetchSelfHealth,
  GuardianApiError,
  orchestrateIncident,
  prepareProjectSandbox,
  pruneProjectRetention,
  rebaseRepair,
  registerProject,
  rejectRepair,
  rollbackRepair,
  runSandboxHarnessSmokeTest,
  saveProviderCredential,
  searchKnowledgeHistory,
  testProviderConnection,
  transitionIncident,
  triggerProjectCheck,
  triggerProjectVerification,
  unregisterProject,
  updatePreferences,
  updateProject,
  updateProjectControls,
} from "../../services/api/client";
import {
  type BackendConnection,
  getBackendConnection,
  getSidecarStatus,
  isTauriRuntime,
  restartBackendSidecar,
  type SidecarStatus,
  syncTrayPreference,
  syncWindowsAutostart,
} from "../../services/desktop/tauriBridge";
import { ProjectDashboardPage, type ProjectTab } from "../projects/ProjectDashboardPage";

type LoadState =
  | { kind: "loading" }
  | {
      kind: "ready";
      health: HealthResponse;
      connection: BackendConnection | null;
      sidecar: SidecarStatus | null;
      preferences: AppPreferences | null;
      commonDashboard: CommonDashboardSummary | null;
      hostBudget: HostResourceBudget | null;
      selfHealth: GuardianSelfHealth | null;
      recentIncidents: IncidentSummary[];
      providersStatus: ProvidersStatusResponse | null;
      dockerStatus: DockerEnvironmentStatus | null;
      globalMetrics: OperationalMetricsSummary | null;
      globalKnowledge: KnowledgeEntrySummary[];
      auditEvents: AuditEventSummary[];
    }
  | { kind: "error"; message: string; code?: string; correlationId?: string };

function toErrorMessage(error: unknown): {
  message: string;
  code?: string;
  correlationId?: string;
} {
  if (error instanceof GuardianApiError) {
    return {
      message: error.message,
      code: error.code,
      correlationId: error.correlationId,
    };
  }
  return {
    message: error instanceof Error ? error.message : "Backend unreachable.",
  };
}

async function loadInitialState(signal?: AbortSignal): Promise<LoadState> {
  const connection = await getBackendConnection();
  const baseUrl = connection?.base_url;
  const health = await fetchHealth(baseUrl, signal);
  const sidecar = await getSidecarStatus();

  let preferences: AppPreferences | null = null;
  let commonDashboard: CommonDashboardSummary | null = null;
  let hostBudget: HostResourceBudget | null = null;
  let selfHealth: GuardianSelfHealth | null = null;
  let recentIncidents: IncidentSummary[] = [];
  let providersStatus: ProvidersStatusResponse | null = null;
  let dockerStatus: DockerEnvironmentStatus | null = null;
  let globalMetrics: OperationalMetricsSummary | null = null;
  let globalKnowledge: KnowledgeEntrySummary[] = [];
  let auditEvents: AuditEventSummary[] = [];
  if (connection) {
    const reqOpts: { baseUrl: string; authToken: string; signal?: AbortSignal } = {
      baseUrl: connection.base_url,
      authToken: connection.auth_token,
    };
    if (signal !== undefined) {
      reqOpts.signal = signal;
    }
    [
      preferences,
      commonDashboard,
      hostBudget,
      selfHealth,
      recentIncidents,
      providersStatus,
      dockerStatus,
      globalMetrics,
      globalKnowledge,
      auditEvents,
    ] = await Promise.all([
      fetchPreferences(reqOpts),
      fetchCommonDashboard(reqOpts),
      fetchHostBudget(reqOpts),
      fetchSelfHealth(reqOpts),
      fetchIncidents({ limit: 25 }, reqOpts),
      fetchProvidersStatus(reqOpts),
      fetchDockerStatus(reqOpts),
      fetchOperationalMetrics(undefined, reqOpts),
      searchKnowledgeHistory({ limit: 20 }, reqOpts),
      fetchAuditEvents(20, reqOpts),
    ]);
  }

  return {
    kind: "ready",
    health,
    connection,
    sidecar,
    preferences,
    commonDashboard,
    hostBudget,
    selfHealth,
    recentIncidents,
    providersStatus,
    dockerStatus,
    globalMetrics,
    globalKnowledge,
    auditEvents,
  };
}

export function DashboardPage(): ReactElement {
  const [state, setState] = useState<LoadState>({ kind: "loading" });
  const [selectedProject, setSelectedProject] = useState<ProjectDashboardSummary | null>(null);
  const [projectResources, setProjectResources] = useState<MonitoredResourceSummary[]>([]);
  const [projectObservations, setProjectObservations] = useState<ObservationSummary[]>([]);
  const [projectIncidents, setProjectIncidents] = useState<IncidentSummary[]>([]);
  const [projectSandboxCache, setProjectSandboxCache] = useState<SandboxCacheInfo | null>(null);
  const [projectVerifications, setProjectVerifications] = useState<VerificationRunSummary[]>([]);
  const [projectRepairs, setProjectRepairs] = useState<RepairPlanSummary[]>([]);
  const [projectVersions, setProjectVersions] = useState<VersionRecordSummary[]>([]);
  const [projectMetrics, setProjectMetrics] = useState<OperationalMetricsSummary | null>(null);
  const [projectKnowledge, setProjectKnowledge] = useState<KnowledgeEntrySummary[]>([]);
  const [lastDiagnosticExport, setLastDiagnosticExport] =
    useState<DiagnosticBundleExportResponse | null>(null);
  const [lastRetentionPrune, setLastRetentionPrune] = useState<RetentionPruneResponse | null>(null);
  const [initialProjectTab, setInitialProjectTab] = useState<ProjectTab>("overview");
  const [lastOrchestration, setLastOrchestration] = useState<OrchestrationRunSummary | null>(null);
  const [saving, setSaving] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [newProjectPath, setNewProjectPath] = useState("");
  const [newProjectName, setNewProjectName] = useState("");
  const [newProjectPreset, setNewProjectPreset] = useState<StackPreset>("auto");
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [railCollapsed, setRailCollapsed] = useState(false);
  const [sidebarQuery, setSidebarQuery] = useState("");
  const [actionToast, setActionToast] = useState<string | null>(null);

  const activeTheme: ThemeMode =
    state.kind === "ready" && state.preferences ? state.preferences.theme : "dark";
  const reducedMotion: boolean =
    state.kind === "ready" && state.preferences ? state.preferences.reduced_motion : false;

  useEffect(() => {
    document.documentElement.dataset["theme"] = activeTheme;
    document.documentElement.dataset["reducedMotion"] = reducedMotion ? "true" : "false";
  }, [activeTheme, reducedMotion]);

  useEffect(() => {
    const controller = new AbortController();
    void loadInitialState(controller.signal)
      .then((nextState) => {
        setState(nextState);
      })
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }
        setState({ kind: "error", ...toErrorMessage(error) });
      });
    return () => {
      controller.abort();
    };
  }, []);

  const refreshCommon = useCallback(async () => {
    setActionError(null);
    setState({ kind: "loading" });
    try {
      const next = await loadInitialState();
      setState(next);
    } catch (error: unknown) {
      setState({ kind: "error", ...toErrorMessage(error) });
    }
  }, []);

  const loadProjectBundle = useCallback(
    async (projectId: string, opts: { baseUrl: string; authToken: string }) => {
      const [
        dash,
        resources,
        observations,
        incidents,
        sandboxCache,
        verifications,
        repairs,
        versions,
        metrics,
        knowledge,
      ] = await Promise.all([
        fetchProjectDashboard(projectId, opts),
        fetchProjectResources(projectId, opts),
        fetchProjectObservations(projectId, 25, opts),
        fetchIncidents({ projectId, limit: 50 }, opts),
        fetchSandboxCache(projectId, opts),
        fetchProjectVerifications(projectId, 20, opts),
        fetchProjectRepairs(projectId, opts),
        fetchProjectVersions(projectId, opts),
        fetchOperationalMetrics(projectId, opts),
        searchKnowledgeHistory({ projectId, limit: 25 }, opts),
      ]);
      setSelectedProject(dash);
      setProjectResources(resources);
      setProjectObservations(observations);
      setProjectIncidents(incidents);
      setProjectSandboxCache(sandboxCache);
      setProjectVerifications(verifications);
      setProjectRepairs(repairs);
      setProjectVersions(versions);
      setProjectMetrics(metrics);
      setProjectKnowledge(knowledge);
    },
    [],
  );

  const openProjectDashboard = useCallback(
    async (projectId: string, tab: ProjectTab = "overview") => {
      if (state.kind !== "ready" || !state.connection) {
        return;
      }
      setActionError(null);
      setInitialProjectTab(tab);
      setSaving(true);
      try {
        await loadProjectBundle(projectId, {
          baseUrl: state.connection.base_url,
          authToken: state.connection.auth_token,
        });
      } catch (error: unknown) {
        setActionError(toErrorMessage(error).message);
      } finally {
        setSaving(false);
      }
    },
    [loadProjectBundle, state],
  );

  const handleLoadIncidentTimeline = useCallback(
    async (incidentId: string) => {
      if (state.kind !== "ready" || !state.connection) {
        throw new Error("Backend connection unavailable.");
      }
      return fetchIncidentTimeline(incidentId, {
        baseUrl: state.connection.base_url,
        authToken: state.connection.auth_token,
      });
    },
    [state],
  );

  const handleLoadRepairDetail = useCallback(
    async (repairId: string) => {
      if (state.kind !== "ready" || !state.connection) {
        throw new Error("Backend connection unavailable.");
      }
      return fetchRepairDetail(repairId, {
        baseUrl: state.connection.base_url,
        authToken: state.connection.auth_token,
      });
    },
    [state],
  );

  const handleLoadIdeConfig = useCallback(
    async (projectId: string, clientId: IdeClientId) => {
      if (state.kind !== "ready" || !state.connection) {
        throw new Error("Backend connection unavailable.");
      }
      return fetchIdeMcpConfig(projectId, clientId, {
        baseUrl: state.connection.base_url,
        authToken: state.connection.auth_token,
      });
    },
    [state],
  );

  const handleAddProject = useCallback(
    async (event: FormEvent) => {
      event.preventDefault();
      if (state.kind !== "ready" || !state.connection || !newProjectPath.trim()) {
        return;
      }
      setActionError(null);
      setSaving(true);
      try {
        const opts = {
          baseUrl: state.connection.base_url,
          authToken: state.connection.auth_token,
        };
        const created = await registerProject(
          {
            root_path: newProjectPath.trim(),
            name: newProjectName.trim() || null,
            stack_preset: newProjectPreset,
          },
          opts,
        );
        const common = await fetchCommonDashboard(opts);
        setState({ ...state, commonDashboard: common });
        setNewProjectPath("");
        setNewProjectName("");
        await loadProjectBundle(created.id, opts);
      } catch (error: unknown) {
        setActionError(toErrorMessage(error).message);
      } finally {
        setSaving(false);
      }
    },
    [loadProjectBundle, newProjectName, newProjectPath, newProjectPreset, state],
  );

  const handleRestartEngine = useCallback(async () => {
    setActionError(null);
    setState({ kind: "loading" });
    try {
      await restartBackendSidecar();
      setState(await loadInitialState());
    } catch (error: unknown) {
      setState({ kind: "error", ...toErrorMessage(error) });
    }
  }, []);

  const handleUpdatePreference = useCallback(
    async (patch: AppPreferencesUpdate) => {
      if (state.kind !== "ready" || !state.connection) {
        return;
      }
      setActionError(null);
      setSaving(true);
      try {
        const updated = await updatePreferences(patch, {
          baseUrl: state.connection.base_url,
          authToken: state.connection.auth_token,
        });
        if (patch.minimize_to_tray !== undefined) {
          await syncTrayPreference(updated.minimize_to_tray);
        }
        if (patch.start_with_windows !== undefined) {
          await syncWindowsAutostart(updated.start_with_windows);
        }
        setState({ ...state, preferences: updated });
        setActionToast("Preferences updated and persisted locally.");
      } catch (error: unknown) {
        setActionError(toErrorMessage(error).message);
      } finally {
        setSaving(false);
      }
    },
    [state],
  );

  const projects = useMemo(
    () => (state.kind === "ready" ? (state.commonDashboard?.projects ?? []) : []),
    [state],
  );

  const handleToggleThemeShortcut = useCallback(() => {
    if (state.kind !== "ready" || !state.preferences) {
      return;
    }
    const nextTheme: ThemeMode =
      state.preferences.theme === "high-contrast" ? "dark" : "high-contrast";
    void handleUpdatePreference({ theme: nextTheme });
  }, [handleUpdatePreference, state]);

  const handleToggleReducedMotionShortcut = useCallback(() => {
    if (state.kind !== "ready" || !state.preferences) {
      return;
    }
    void handleUpdatePreference({ reduced_motion: !state.preferences.reduced_motion });
  }, [handleUpdatePreference, state]);

  useEffect(() => {
    const onGlobalKeyDown = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPaletteOpen((prev) => !prev);
        return;
      }

      if (event.key === "Escape") {
        if (paletteOpen) {
          event.preventDefault();
          setPaletteOpen(false);
          return;
        }
        const tagName = (event.target as HTMLElement | null)?.tagName;
        if (
          selectedProject !== null &&
          tagName !== "INPUT" &&
          tagName !== "TEXTAREA" &&
          tagName !== "SELECT"
        ) {
          event.preventDefault();
          setSelectedProject(null);
        }
        return;
      }

      if (event.altKey && !event.ctrlKey && !event.metaKey && !event.shiftKey) {
        const key = event.key.toLowerCase();
        if (key === "0" || key === "h") {
          event.preventDefault();
          setSelectedProject(null);
          return;
        }
        if (key === "r") {
          event.preventDefault();
          if (selectedProject && state.kind === "ready" && state.connection) {
            const opts = {
              baseUrl: state.connection.base_url,
              authToken: state.connection.auth_token,
            };
            void triggerProjectCheck(selectedProject.project.id, true, opts).then(() =>
              loadProjectBundle(selectedProject.project.id, opts),
            );
          } else {
            void refreshCommon();
          }
          return;
        }
        if (key === "t") {
          event.preventDefault();
          handleToggleThemeShortcut();
          return;
        }
        if (key === "m") {
          event.preventDefault();
          handleToggleReducedMotionShortcut();
        }
      }
    };

    window.addEventListener("keydown", onGlobalKeyDown);
    return () => {
      window.removeEventListener("keydown", onGlobalKeyDown);
    };
  }, [
    handleToggleReducedMotionShortcut,
    handleToggleThemeShortcut,
    loadProjectBundle,
    paletteOpen,
    refreshCommon,
    selectedProject,
    state,
  ]);

  const paletteCommands: PaletteCommand[] = useMemo(() => {
    const list: PaletteCommand[] = [
      {
        id: "nav-common",
        category: "Navigation",
        label: "Go to Common Dashboard",
        shortcut: "Alt+0",
        keywords: "home overview global",
        onExecute: () => {
          setSelectedProject(null);
        },
      },
      {
        id: "action-refresh",
        category: "Action",
        label: "Refresh Guardian Status",
        shortcut: "Alt+R",
        keywords: "reload check health",
        onExecute: () => {
          void refreshCommon();
        },
      },
      {
        id: "pref-theme",
        category: "Accessibility",
        label:
          activeTheme === "high-contrast"
            ? "Switch to Dark Theme"
            : "Switch to High-Contrast Theme (WCAG AAA)",
        shortcut: "Alt+T",
        keywords: "theme contrast accessibility",
        onExecute: handleToggleThemeShortcut,
      },
      {
        id: "pref-motion",
        category: "Accessibility",
        label: reducedMotion ? "Disable Reduced Motion" : "Enable Reduced Motion",
        shortcut: "Alt+M",
        keywords: "motion animation accessibility",
        onExecute: handleToggleReducedMotionShortcut,
      },
    ];

    for (const proj of projects) {
      list.push({
        id: `open-proj-${proj.id}`,
        category: "Project",
        label: `Open Project: ${proj.name}`,
        keywords: `${proj.root_path} ${proj.stack_preset}`,
        onExecute: () => {
          void openProjectDashboard(proj.id, "overview");
        },
      });
    }

    if (selectedProject) {
      const pid = selectedProject.project.id;
      const tabItems: Array<{ tab: ProjectTab; label: string; shortcut: string }> = [
        { tab: "overview", label: "Tab: Overview & Monitors", shortcut: "Alt+1" },
        { tab: "incidents", label: "Tab: Incidents & Evidence", shortcut: "Alt+2" },
        { tab: "verification", label: "Tab: Sandbox & Verification", shortcut: "Alt+3" },
        { tab: "repairs", label: "Tab: Repairs & Recovery", shortcut: "Alt+4" },
        { tab: "analytics", label: "Tab: Knowledge & Analytics", shortcut: "Alt+5" },
        { tab: "integrations", label: "Tab: IDE & MCP", shortcut: "Alt+6" },
        { tab: "controls", label: "Tab: Project Controls", shortcut: "Alt+7" },
      ];
      for (const item of tabItems) {
        list.push({
          id: `tab-${pid}-${item.tab}`,
          category: "Project Tab",
          label: item.label,
          shortcut: item.shortcut,
          onExecute: () => {
            setInitialProjectTab(item.tab);
          },
        });
      }
    }

    return list;
  }, [
    activeTheme,
    handleToggleReducedMotionShortcut,
    handleToggleThemeShortcut,
    openProjectDashboard,
    projects,
    reducedMotion,
    refreshCommon,
    selectedProject,
  ]);

  const filteredSidebarProjects = useMemo(() => {
    const q = sidebarQuery.trim().toLowerCase();
    if (!q) {
      return projects;
    }
    return projects.filter(
      (proj) => proj.name.toLowerCase().includes(q) || proj.root_path.toLowerCase().includes(q),
    );
  }, [projects, sidebarQuery]);

  const titlebarHealthy =
    state.kind === "ready" && (state.selfHealth?.status ?? "healthy") === "healthy";
  const titlebarSidecarLabel =
    state.kind === "ready" && state.sidecar?.running
      ? `127.0.0.1:${String(state.sidecar.port)} · PID ${String(state.sidecar.pid)}`
      : state.kind === "ready"
        ? "₹0 Local Policy"
        : "Connecting...";
  const titlebarBreadcrumb = selectedProject
    ? `projects / ${selectedProject.project.name} / ${initialProjectTab}`
    : "workbench / common";

  return (
    <div
      className="desktop-shell"
      data-theme={activeTheme}
      data-reduced-motion={reducedMotion ? "true" : "false"}
    >
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>
      <CommandPalette
        open={paletteOpen}
        commands={paletteCommands}
        onClose={() => {
          setPaletteOpen(false);
        }}
      />
      <WindowTitlebar
        healthy={titlebarHealthy}
        breadcrumb={titlebarBreadcrumb}
        sidecarLabel={titlebarSidecarLabel}
        activeTheme={activeTheme}
        onOpenPalette={() => {
          setPaletteOpen(true);
        }}
        onToggleTheme={handleToggleThemeShortcut}
      />
      <div className={`layout-frame ${railCollapsed ? "rail-collapsed" : ""}`}>
        <aside className="sidebar" aria-label="Guardian navigation">
          <div className="sidebar-top">
            <div className="sidebar-brand">
              <BrandMark healthy={titlebarHealthy} />
              {!railCollapsed && (
                <div>
                  <h1>Guardian AI</h1>
                  <p className="subtitle">Solo Dev Console</p>
                </div>
              )}
            </div>
            <button
              type="button"
              className="rail-toggle"
              aria-label={railCollapsed ? "Expand navigation rail" : "Collapse navigation rail"}
              title={railCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              onClick={() => {
                setRailCollapsed((prev) => !prev);
              }}
            >
              {railCollapsed ? ">>" : "<<"}
            </button>
          </div>

          <button
            type="button"
            className="nav-btn"
            title="Open Command Palette (Ctrl+K)"
            onClick={() => {
              setPaletteOpen(true);
            }}
          >
            <span>{railCollapsed ? "Cmd" : "Command Palette"}</span>
            {!railCollapsed && <kbd className="kbd-hint">Ctrl+K</kbd>}
          </button>

          {!railCollapsed && projects.length > 1 && (
            <input
              type="text"
              className="sidebar-search"
              aria-label="Filter registered projects"
              placeholder="Filter projects..."
              value={sidebarQuery}
              onChange={(e) => {
                setSidebarQuery(e.target.value);
              }}
            />
          )}

          <nav className="sidebar-nav">
            {!railCollapsed && <span className="sidebar-section-label">Workspace</span>}
            <button
              type="button"
              className={`nav-btn ${selectedProject === null ? "active" : ""}`}
              onClick={() => {
                setSelectedProject(null);
              }}
            >
              <span>{railCollapsed ? "Home" : "Common Dashboard"}</span>
              {!railCollapsed && state.kind === "ready" && (
                <span className="nav-pill-meta">{projects.length}</span>
              )}
            </button>

            {!railCollapsed && projects.length > 0 && (
              <span className="sidebar-section-label">Monitored Folders</span>
            )}
            {filteredSidebarProjects.map((proj) => (
              <button
                key={proj.id}
                type="button"
                className={`nav-btn ${selectedProject?.project.id === proj.id ? "active" : ""}`}
                title={proj.root_path}
                onClick={() => {
                  void openProjectDashboard(proj.id);
                }}
              >
                <span>{railCollapsed ? proj.name.slice(0, 3).toUpperCase() : proj.name}</span>
                {!railCollapsed && (
                  <span className="nav-pill-meta">{proj.modes.fix_in_sandbox ? "SBX" : "MON"}</span>
                )}
              </button>
            ))}
          </nav>
        </aside>

        <main id="main-content" className="app-shell">
          <div className="app-shell-inner">
            {actionToast && (
              <div className="toast-banner" role="status">
                <span>{actionToast}</span>
                <button
                  type="button"
                  aria-label="Dismiss notification"
                  onClick={() => {
                    setActionToast(null);
                  }}
                >
                  Dismiss
                </button>
              </div>
            )}
            {actionError && (
              <div className="error-banner" role="alert">
                <strong>Action failed</strong>
                <p>{actionError}</p>
              </div>
            )}

            {state.kind === "loading" && <p>Checking local Guardian backend status...</p>}

            {state.kind === "error" && (
              <div className="error-banner" role="alert">
                <strong>Backend unavailable</strong>
                <p>{state.message}</p>
                {!isTauriRuntime() && (
                  <p className="subtitle">
                    Browser tab mode detected without Tauri sidecar IPC. Launch the Desktop app with{" "}
                    <code>.\scripts\development\start-desktop.ps1</code> (or run{" "}
                    <code>.\scripts\development\start-backend.ps1</code> on 127.0.0.1:8765).
                  </p>
                )}
                {state.code && (
                  <p>
                    Code: <code>{state.code}</code>
                    {state.correlationId ? ` | Correlation ID: ${state.correlationId}` : ""}
                  </p>
                )}
                <button type="button" onClick={() => void refreshCommon()}>
                  Retry
                </button>
              </div>
            )}

            {state.kind === "ready" && selectedProject && state.connection && (
              <ProjectDashboardPage
                key={`${selectedProject.project.id}-${initialProjectTab}`}
                dashboard={selectedProject}
                resources={projectResources}
                observations={projectObservations}
                incidents={projectIncidents}
                dockerStatus={state.dockerStatus}
                sandboxCache={projectSandboxCache}
                verifications={projectVerifications}
                repairs={projectRepairs}
                versions={projectVersions}
                projectMetrics={projectMetrics}
                projectKnowledge={projectKnowledge}
                lastDiagnosticExport={lastDiagnosticExport}
                lastRetentionPrune={lastRetentionPrune}
                initialTab={initialProjectTab}
                lastOrchestration={lastOrchestration}
                saving={saving}
                onBackToCommon={() => {
                  setSelectedProject(null);
                  void refreshCommon();
                }}
                onCheckNow={async () => {
                  if (!state.connection) return;
                  const opts = {
                    baseUrl: state.connection.base_url,
                    authToken: state.connection.auth_token,
                  };
                  setSaving(true);
                  try {
                    await triggerProjectCheck(selectedProject.project.id, true, opts);
                    await loadProjectBundle(selectedProject.project.id, opts);
                  } finally {
                    setSaving(false);
                  }
                }}
                onRediscover={async () => {
                  if (!state.connection) return;
                  const opts = {
                    baseUrl: state.connection.base_url,
                    authToken: state.connection.auth_token,
                  };
                  setSaving(true);
                  try {
                    await discoverProject(selectedProject.project.id, opts);
                    await loadProjectBundle(selectedProject.project.id, opts);
                  } finally {
                    setSaving(false);
                  }
                }}
                onUpdateProject={async (patch: ProjectUpdateRequest) => {
                  if (!state.connection) return;
                  const opts = {
                    baseUrl: state.connection.base_url,
                    authToken: state.connection.auth_token,
                  };
                  setSaving(true);
                  try {
                    await updateProject(selectedProject.project.id, patch, opts);
                    await loadProjectBundle(selectedProject.project.id, opts);
                    setState({ ...state, commonDashboard: await fetchCommonDashboard(opts) });
                  } finally {
                    setSaving(false);
                  }
                }}
                onUpdateControls={async (patch: ProjectControlsUpdate) => {
                  if (!state.connection) return;
                  const opts = {
                    baseUrl: state.connection.base_url,
                    authToken: state.connection.auth_token,
                  };
                  setSaving(true);
                  try {
                    await updateProjectControls(selectedProject.project.id, patch, opts);
                    await loadProjectBundle(selectedProject.project.id, opts);
                    setState({ ...state, commonDashboard: await fetchCommonDashboard(opts) });
                  } finally {
                    setSaving(false);
                  }
                }}
                onLoadIncidentTimeline={handleLoadIncidentTimeline}
                onAnalyzeIncident={async (incidentId: string, forceRefresh: boolean) => {
                  if (!state.connection) return;
                  const opts = {
                    baseUrl: state.connection.base_url,
                    authToken: state.connection.auth_token,
                  };
                  setSaving(true);
                  try {
                    await analyzeIncident(incidentId, forceRefresh, opts);
                    await loadProjectBundle(selectedProject.project.id, opts);
                  } finally {
                    setSaving(false);
                  }
                }}
                onOrchestrateIncident={async (incidentId: string) => {
                  if (!state.connection) return;
                  const opts = {
                    baseUrl: state.connection.base_url,
                    authToken: state.connection.auth_token,
                  };
                  setSaving(true);
                  try {
                    const run = await orchestrateIncident(
                      incidentId,
                      "four_role_sequential",
                      false,
                      opts,
                    );
                    setLastOrchestration(run);
                    await loadProjectBundle(selectedProject.project.id, opts);
                  } finally {
                    setSaving(false);
                  }
                }}
                onRefreshDocker={async () => {
                  if (!state.connection) return;
                  const opts = {
                    baseUrl: state.connection.base_url,
                    authToken: state.connection.auth_token,
                  };
                  const refreshed = await fetchDockerStatus(opts);
                  setState({ ...state, dockerStatus: refreshed });
                }}
                onPrepareSandbox={async () => {
                  if (!state.connection) {
                    throw new Error("Backend connection unavailable.");
                  }
                  const opts = {
                    baseUrl: state.connection.base_url,
                    authToken: state.connection.auth_token,
                  };
                  setSaving(true);
                  try {
                    const res = await prepareProjectSandbox(selectedProject.project.id, opts);
                    setState({ ...state, dockerStatus: res.docker_status });
                    await loadProjectBundle(selectedProject.project.id, opts);
                    setActionToast(
                      res.image_built_on_daemon
                        ? `Docker sandbox image ready: ${res.cache.image_tag}`
                        : "Docker daemon check returned build warning.",
                    );
                    return res;
                  } finally {
                    setSaving(false);
                  }
                }}
                onRunHarnessSmokeTest={async () => {
                  if (!state.connection) {
                    throw new Error("Backend connection unavailable.");
                  }
                  const opts = {
                    baseUrl: state.connection.base_url,
                    authToken: state.connection.auth_token,
                  };
                  setSaving(true);
                  try {
                    const res = await runSandboxHarnessSmokeTest(selectedProject.project.id, opts);
                    await loadProjectBundle(selectedProject.project.id, opts);
                    setActionToast(`Container smoke probe finished (${res.status}).`);
                    return res;
                  } finally {
                    setSaving(false);
                  }
                }}
                onRunVerification={async (command: string | null) => {
                  if (!state.connection) return;
                  const opts = {
                    baseUrl: state.connection.base_url,
                    authToken: state.connection.auth_token,
                  };
                  setSaving(true);
                  try {
                    await triggerProjectVerification(selectedProject.project.id, { command }, opts);
                    await loadProjectBundle(selectedProject.project.id, opts);
                  } finally {
                    setSaving(false);
                  }
                }}
                onLoadRepairDetail={handleLoadRepairDetail}
                onLoadIdeConfig={handleLoadIdeConfig}
                onRebaseRepair={async (repairId: string) => {
                  if (!state.connection) return;
                  const opts = {
                    baseUrl: state.connection.base_url,
                    authToken: state.connection.auth_token,
                  };
                  setSaving(true);
                  try {
                    await rebaseRepair(repairId, opts);
                    await loadProjectBundle(selectedProject.project.id, opts);
                  } finally {
                    setSaving(false);
                  }
                }}
                onApproveRepair={async (
                  repairId: string,
                  patchSha256: string,
                  mode: VersioningMode,
                ) => {
                  if (!state.connection) return;
                  const opts = {
                    baseUrl: state.connection.base_url,
                    authToken: state.connection.auth_token,
                  };
                  setSaving(true);
                  try {
                    await approveRepair(
                      repairId,
                      patchSha256,
                      mode,
                      "Approved in desktop UI",
                      opts,
                    );
                    await loadProjectBundle(selectedProject.project.id, opts);
                  } finally {
                    setSaving(false);
                  }
                }}
                onRejectRepair={async (repairId: string) => {
                  if (!state.connection) return;
                  const opts = {
                    baseUrl: state.connection.base_url,
                    authToken: state.connection.auth_token,
                  };
                  setSaving(true);
                  try {
                    await rejectRepair(repairId, "Rejected by user", opts);
                    await loadProjectBundle(selectedProject.project.id, opts);
                  } finally {
                    setSaving(false);
                  }
                }}
                onRollbackRepair={async (repairId: string) => {
                  if (!state.connection) return;
                  const opts = {
                    baseUrl: state.connection.base_url,
                    authToken: state.connection.auth_token,
                  };
                  setSaving(true);
                  try {
                    await rollbackRepair(repairId, "1-click Undo clicked by user", opts);
                    await loadProjectBundle(selectedProject.project.id, opts);
                  } finally {
                    setSaving(false);
                  }
                }}
                onSearchProjectKnowledge={async (query: string) => {
                  if (!state.connection) return;
                  const opts = {
                    baseUrl: state.connection.base_url,
                    authToken: state.connection.auth_token,
                  };
                  setProjectKnowledge(
                    await searchKnowledgeHistory(
                      { projectId: selectedProject.project.id, query },
                      opts,
                    ),
                  );
                }}
                onExportProjectDiagnostics={async () => {
                  if (!state.connection) return;
                  const opts = {
                    baseUrl: state.connection.base_url,
                    authToken: state.connection.auth_token,
                  };
                  setSaving(true);
                  try {
                    setLastDiagnosticExport(
                      await exportDiagnosticBundle(selectedProject.project.id, opts),
                    );
                  } finally {
                    setSaving(false);
                  }
                }}
                onPruneProjectHistory={async () => {
                  if (!state.connection) return;
                  const opts = {
                    baseUrl: state.connection.base_url,
                    authToken: state.connection.auth_token,
                  };
                  setSaving(true);
                  try {
                    setLastRetentionPrune(
                      await pruneProjectRetention(selectedProject.project.id, undefined, opts),
                    );
                    await loadProjectBundle(selectedProject.project.id, opts);
                  } finally {
                    setSaving(false);
                  }
                }}
                onTransitionIncident={async (
                  incidentId: string,
                  targetStatus: IncidentStatus,
                  reason?: string | null,
                ) => {
                  if (!state.connection) return;
                  const opts = {
                    baseUrl: state.connection.base_url,
                    authToken: state.connection.auth_token,
                  };
                  setSaving(true);
                  try {
                    await transitionIncident(incidentId, targetStatus, reason ?? null, opts);
                    await loadProjectBundle(selectedProject.project.id, opts);
                  } finally {
                    setSaving(false);
                  }
                }}
                onUnregister={async () => {
                  if (!state.connection) return;
                  const opts = {
                    baseUrl: state.connection.base_url,
                    authToken: state.connection.auth_token,
                  };
                  setSaving(true);
                  try {
                    await unregisterProject(selectedProject.project.id, opts);
                    setSelectedProject(null);
                    setState({ ...state, commonDashboard: await fetchCommonDashboard(opts) });
                  } finally {
                    setSaving(false);
                  }
                }}
              />
            )}

            {state.kind === "ready" && selectedProject === null && (
              <section aria-live="polite">
                <header className="app-header">
                  <div>
                    <span className="section-eyebrow">WORKBENCH // OVERVIEW</span>
                    <h2>Common Dashboard</h2>
                    <p className="subtitle">
                      Global overview across all registered local projects and Guardian engine
                      health
                    </p>
                  </div>
                  <div className="inline-form">
                    <button type="button" onClick={() => void refreshCommon()}>
                      Refresh status
                    </button>
                    {state.connection && (
                      <button type="button" onClick={() => void handleRestartEngine()}>
                        Restart engine
                      </button>
                    )}
                  </div>
                </header>

                <section className="hero-telemetry" aria-label="Guardian Runtime Telemetry">
                  <div className="hero-telemetry-top">
                    <div className="inline-form">
                      <span className="badge ok">{state.health.status.toUpperCase()}</span>
                      <span className="badge">
                        {state.health.ai_enabled
                          ? "AI diagnosis: Enabled (Free-only)"
                          : "AI diagnosis: Disabled (AI-free mode)"}
                      </span>
                      <span className="badge ok">
                        {state.health.paid_providers_allowed
                          ? "Paid providers allowed"
                          : "No (₹0 policy enforced)"}
                      </span>
                    </div>
                    <div className="inline-form">
                      {state.sidecar && (
                        <span className="badge mono-num">
                          {state.sidecar.running
                            ? `PID ${String(state.sidecar.pid)} on 127.0.0.1:${String(state.sidecar.port)}`
                            : "Sidecar Stopped"}
                        </span>
                      )}
                      {state.dockerStatus && (
                        <span
                          className={`badge ${state.dockerStatus.ready_for_containers ? "ok" : "warn"}`}
                        >
                          {state.dockerStatus.ready_for_containers
                            ? `Docker v${state.dockerStatus.server_version ?? "ready"}`
                            : state.dockerStatus.docker_cli_found
                              ? "Docker Daemon Stopped"
                              : "Docker Missing"}
                        </span>
                      )}
                      {state.selfHealth && (
                        <span
                          className={`badge ${state.selfHealth.status === "healthy" ? "ok" : "warn"}`}
                        >
                          Self-Health: {state.selfHealth.status.toUpperCase()}
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="telemetry-kpi-strip">
                    {state.commonDashboard && (
                      <>
                        <div className="telemetry-stat accent-top">
                          <span>Registered projects</span>
                          <strong className="mono-num">
                            {state.commonDashboard.total_projects}
                          </strong>
                        </div>
                        <div className="telemetry-stat mint-top">
                          <span>Active monitors</span>
                          <strong className="mono-num">
                            {state.commonDashboard.active_projects}
                          </strong>
                        </div>
                        <div className="telemetry-stat iris-top">
                          <span>Fix in Sandbox enabled</span>
                          <strong className="mono-num">
                            {state.commonDashboard.sandbox_enabled_projects}
                          </strong>
                        </div>
                        <div className="telemetry-stat iris-top">
                          <span>Opt-in IDE MCP enabled</span>
                          <strong className="mono-num">
                            {state.commonDashboard.mcp_enabled_projects}
                          </strong>
                        </div>
                      </>
                    )}
                    {state.selfHealth && (
                      <>
                        <div className="telemetry-stat accent-top">
                          <span>Open incidents</span>
                          <strong className="mono-num">{state.selfHealth.open_incidents}</strong>
                        </div>
                        <div className="telemetry-stat mint-top">
                          <span>Local SQLite &amp; logs</span>
                          <strong className="mono-num">
                            {state.selfHealth.database_ok ? "OK" : "Degraded"} ·{" "}
                            {state.selfHealth.data_dir_mb.toFixed(1)} MB
                          </strong>
                        </div>
                      </>
                    )}
                  </div>

                  {state.hostBudget && (
                    <div className="meter-grid">
                      <MeterBar
                        label="Host CPU load"
                        valuePct={state.hostBudget.cpu_percent}
                        detail={`${state.hostBudget.cpu_percent.toFixed(1)}%`}
                        tone={state.hostBudget.cpu_percent > 85 ? "warn" : "accent"}
                      />
                      <MeterBar
                        label="Host RAM usage"
                        valuePct={state.hostBudget.ram_percent}
                        detail={`${state.hostBudget.ram_percent.toFixed(1)}%`}
                        tone={state.hostBudget.ram_percent > 85 ? "warn" : "ok"}
                      />
                      <MeterBar
                        label="Battery & Power"
                        valuePct={state.hostBudget.battery_percent ?? 100}
                        detail={
                          state.hostBudget.battery_percent !== null
                            ? `${String(state.hostBudget.battery_percent)}% (${state.hostBudget.power_plugged ? "AC" : "Battery"})`
                            : "AC / Desktop"
                        }
                        tone={
                          state.hostBudget.battery_percent !== null &&
                          state.hostBudget.battery_percent < 25 &&
                          !state.hostBudget.power_plugged
                            ? "danger"
                            : "ok"
                        }
                      />
                      <div className="telemetry-stat">
                        <span>
                          Sandbox queue · RSS {state.hostBudget.guardian_rss_mb.toFixed(1)} MB
                        </span>
                        <span
                          className={`badge ${state.hostBudget.sandbox_paused ? "warn" : "ok"}`}
                        >
                          {state.hostBudget.sandbox_paused ? "Paused" : "Ready"}
                        </span>
                      </div>
                    </div>
                  )}
                </section>

                <div className="split-workbench">
                  <div>
                    {state.connection && (
                      <div className="status-card">
                        <h3>Add Project Folder</h3>
                        <form className="inline-form" onSubmit={(e) => void handleAddProject(e)}>
                          <input
                            type="text"
                            aria-label="Project folder path"
                            placeholder="D:\\Projects\\my-app"
                            value={newProjectPath}
                            onChange={(e) => {
                              setNewProjectPath(e.target.value);
                            }}
                          />
                          <input
                            type="text"
                            aria-label="Optional project name"
                            placeholder="Optional name"
                            value={newProjectName}
                            onChange={(e) => {
                              setNewProjectName(e.target.value);
                            }}
                          />
                          <select
                            aria-label="Stack preset"
                            value={newProjectPreset}
                            onChange={(e) => {
                              setNewProjectPreset(e.target.value as StackPreset);
                            }}
                          >
                            <option value="auto">Auto-detect</option>
                            <option value="python-fastapi">Python (FastAPI)</option>
                            <option value="node-react-vite">Node (React/Vite)</option>
                            <option value="fullstack">Fullstack</option>
                            <option value="docker-compose">Docker Compose</option>
                            <option value="custom">Custom</option>
                          </select>
                          <button
                            type="submit"
                            className="primary"
                            disabled={saving || !newProjectPath.trim()}
                          >
                            Add Project
                          </button>
                        </form>
                      </div>
                    )}

                    {state.commonDashboard && (
                      <div className="status-card">
                        <h3>Registered Projects</h3>
                        {state.commonDashboard.projects.length === 0 ? (
                          <p className="subtitle">
                            No project folders added yet. Add a local directory above to begin
                            read-only discovery and monitoring.
                          </p>
                        ) : (
                          state.commonDashboard.projects.map((proj) => (
                            <div key={proj.id} className="status-row">
                              <div>
                                <strong>{proj.name}</strong>
                                <div className="subtitle mono-num">{proj.root_path}</div>
                              </div>
                              <div className="inline-form">
                                <span
                                  className={`badge ${proj.status === "active" ? "ok" : "warn"}`}
                                >
                                  {proj.status}
                                </span>
                                <span className="badge">
                                  {proj.modes.monitoring_only
                                    ? "Monitoring Only"
                                    : proj.modes.fix_in_sandbox
                                      ? "Fix in Sandbox"
                                      : "AI Diagnosis"}
                                </span>
                                <span className="badge">
                                  Monitors: {proj.enabled_monitor_count}
                                </span>
                                <span className="badge">
                                  MCP: {proj.mcp_enabled ? "On" : "Off"}
                                </span>
                                <button
                                  type="button"
                                  className="primary"
                                  onClick={() => {
                                    void openProjectDashboard(proj.id);
                                  }}
                                >
                                  Open Dashboard
                                </button>
                              </div>
                            </div>
                          ))
                        )}
                      </div>
                    )}
                  </div>

                  <div>
                    {state.connection && (
                      <div className="status-card">
                        <h3>Active Incidents Queue ({state.recentIncidents.length})</h3>
                        {state.recentIncidents.length === 0 ? (
                          <p className="subtitle">
                            No correlated incidents across monitored projects.
                          </p>
                        ) : (
                          state.recentIncidents.map((inc) => (
                            <div key={inc.id} className="status-row">
                              <div>
                                <strong>{inc.title}</strong>
                                <div className="subtitle">
                                  Severity: {inc.severity} · Status: {inc.status} · Occurrences:{" "}
                                  {String(inc.occurrence_count)}
                                </div>
                              </div>
                              <button
                                type="button"
                                onClick={() =>
                                  void openProjectDashboard(inc.project_id, "incidents")
                                }
                              >
                                Inspect
                              </button>
                            </div>
                          ))
                        )}
                      </div>
                    )}
                  </div>
                </div>

                {state.providersStatus && state.connection && (
                  <FreeProvidersPanel
                    providersStatus={state.providersStatus}
                    saving={saving}
                    onToggleAiEnabled={async (enabled: boolean) => {
                      if (!state.connection) return;
                      const opts = {
                        baseUrl: state.connection.base_url,
                        authToken: state.connection.auth_token,
                      };
                      setSaving(true);
                      try {
                        const updatedPrefs = await updatePreferences({ ai_enabled: enabled }, opts);
                        const [updatedProviders, updatedHealth] = await Promise.all([
                          fetchProvidersStatus(opts),
                          fetchHealth(opts.baseUrl),
                        ]);
                        setState({
                          ...state,
                          preferences: updatedPrefs,
                          providersStatus: updatedProviders,
                          health: updatedHealth,
                        });
                        setActionToast(
                          enabled
                            ? "Free-Only AI Engine enabled globally (₹0 guard active)."
                            : "Free-Only AI Engine disabled (deterministic mode only).",
                        );
                      } finally {
                        setSaving(false);
                      }
                    }}
                    onSaveKey={async (provider: ProviderName, apiKey: string) => {
                      if (!state.connection) return;
                      const opts = {
                        baseUrl: state.connection.base_url,
                        authToken: state.connection.auth_token,
                      };
                      setSaving(true);
                      try {
                        const updated = await saveProviderCredential(provider, apiKey, opts);
                        setState({ ...state, providersStatus: updated });
                        setActionToast(`Saved ${provider} free-tier key to Credential Manager.`);
                      } finally {
                        setSaving(false);
                      }
                    }}
                    onDeleteKey={async (provider: ProviderName) => {
                      if (!state.connection) return;
                      const opts = {
                        baseUrl: state.connection.base_url,
                        authToken: state.connection.auth_token,
                      };
                      setSaving(true);
                      try {
                        const updated = await deleteProviderCredential(provider, opts);
                        setState({ ...state, providersStatus: updated });
                        setActionToast(`Removed ${provider} credential.`);
                      } finally {
                        setSaving(false);
                      }
                    }}
                    onTestProvider={async (provider: ProviderName) => {
                      if (!state.connection) {
                        throw new Error("Backend connection unavailable.");
                      }
                      const opts = {
                        baseUrl: state.connection.base_url,
                        authToken: state.connection.auth_token,
                      };
                      setSaving(true);
                      try {
                        const res = await testProviderConnection(provider, opts);
                        setActionToast(res.message);
                        return res;
                      } finally {
                        setSaving(false);
                      }
                    }}
                  />
                )}

                {state.connection && (
                  <AnalyticsAndKnowledgePanel
                    title="Common Operational Analytics & Knowledge"
                    metrics={state.globalMetrics}
                    entries={state.globalKnowledge}
                    lastExport={lastDiagnosticExport}
                    saving={saving}
                    onSearch={async (query: string) => {
                      if (!state.connection) return;
                      const opts = {
                        baseUrl: state.connection.base_url,
                        authToken: state.connection.auth_token,
                      };
                      const results = await searchKnowledgeHistory({ query, limit: 20 }, opts);
                      setState({ ...state, globalKnowledge: results });
                    }}
                    onExportDiagnostics={async () => {
                      if (!state.connection) return;
                      const opts = {
                        baseUrl: state.connection.base_url,
                        authToken: state.connection.auth_token,
                      };
                      setSaving(true);
                      try {
                        setLastDiagnosticExport(await exportDiagnosticBundle(undefined, opts));
                      } finally {
                        setSaving(false);
                      }
                    }}
                  />
                )}

                <AuditActivityPanel events={state.auditEvents} />

                {state.preferences && (
                  <div className="status-card">
                    <h3>Global Preferences</h3>
                    <div className="status-row">
                      <label htmlFor="pref-autostart">Start with Windows</label>
                      <input
                        id="pref-autostart"
                        type="checkbox"
                        disabled={saving}
                        checked={state.preferences.start_with_windows}
                        onChange={(e) =>
                          void handleUpdatePreference({ start_with_windows: e.target.checked })
                        }
                      />
                    </div>
                    <div className="status-row">
                      <label htmlFor="pref-tray">Minimize to system tray</label>
                      <input
                        id="pref-tray"
                        type="checkbox"
                        disabled={saving}
                        checked={state.preferences.minimize_to_tray}
                        onChange={(e) =>
                          void handleUpdatePreference({ minimize_to_tray: e.target.checked })
                        }
                      />
                    </div>
                    <div className="status-row">
                      <label htmlFor="pref-battery">Pause sandbox on battery</label>
                      <input
                        id="pref-battery"
                        type="checkbox"
                        disabled={saving}
                        checked={state.preferences.pause_sandbox_on_battery}
                        onChange={(e) =>
                          void handleUpdatePreference({
                            pause_sandbox_on_battery: e.target.checked,
                          })
                        }
                      />
                    </div>
                    <div className="status-row">
                      <label htmlFor="pref-theme">Interface theme (Alt+T)</label>
                      <select
                        id="pref-theme"
                        disabled={saving}
                        value={state.preferences.theme}
                        onChange={(e) =>
                          void handleUpdatePreference({ theme: e.target.value as ThemeMode })
                        }
                      >
                        <option value="dark">Dark (Default)</option>
                        <option value="high-contrast">High Contrast (WCAG AAA)</option>
                      </select>
                    </div>
                    <div className="status-row">
                      <label htmlFor="pref-reduced-motion">Reduced motion (Alt+M)</label>
                      <input
                        id="pref-reduced-motion"
                        type="checkbox"
                        disabled={saving}
                        checked={state.preferences.reduced_motion}
                        onChange={(e) =>
                          void handleUpdatePreference({ reduced_motion: e.target.checked })
                        }
                      />
                    </div>
                    <div className="status-row">
                      <span>Keyboard shortcuts</span>
                      <span className="subtitle">
                        <kbd className="kbd-hint">Ctrl+K</kbd> Palette ·{" "}
                        <kbd className="kbd-hint">Alt+0</kbd> Common ·{" "}
                        <kbd className="kbd-hint">Alt+1..7</kbd> Tabs ·{" "}
                        <kbd className="kbd-hint">Alt+T</kbd> Contrast
                      </span>
                    </div>
                  </div>
                )}
              </section>
            )}
          </div>
        </main>
      </div>
      <StatusFooterBar
        healthy={titlebarHealthy}
        aiEnabled={state.kind === "ready" ? state.health.ai_enabled : false}
        paidAllowed={state.kind === "ready" ? state.health.paid_providers_allowed : false}
        projectCount={projects.length}
        openIncidents={state.kind === "ready" ? (state.selfHealth?.open_incidents ?? 0) : 0}
        sandboxPaused={state.kind === "ready" ? (state.hostBudget?.sandbox_paused ?? false) : false}
        hostSummary={
          state.kind === "ready" && state.hostBudget
            ? `CPU ${state.hostBudget.cpu_percent.toFixed(0)}% · RAM ${state.hostBudget.ram_percent.toFixed(0)}%`
            : "Idle"
        }
        onOpenPalette={() => {
          setPaletteOpen(true);
        }}
      />
    </div>
  );
}
