import { type ReactElement, useCallback, useEffect, useMemo, useRef, useState } from "react";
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
  IncidentStatus,
  IncidentSummary,
  KnowledgeEntrySummary,
  McpGatewayStatusResponse,
  MonitoredResourceSummary,
  ObservationSummary,
  OperationalMetricsSummary,
  OrchestrationRunSummary,
  OtlpTraceSummary,
  ProjectControls,
  ProjectControlsUpdate,
  ProjectDashboardSummary,
  ProjectGitOverviewResponse,
  ProjectUpdateRequest,
  ProviderName,
  ProvidersStatusResponse,
  ProviderUsageSummary,
  RepairPlanSummary,
  RetentionPruneResponse,
  SandboxBackendMode,
  SandboxCacheInfo,
  StackPreset,
  ThemeMode,
  VerificationRunSummary,
  VersioningMode,
  VersionRecordSummary,
} from "@guardian/shared-types";
import { CommandPalette, type PaletteCommand } from "../../components/CommandPalette";
import {
  ActivityIcon,
  AirlockIcon,
  DashboardIcon,
  DockerCubeIcon,
  FolderIcon,
  InspectorIcon,
  RefreshIcon,
  RestartIcon,
  SettingsGearIcon,
  SidebarToggleIcon,
  SparkAiIcon,
} from "../../components/Icons";
import { MeterBar } from "../../components/MeterBar";
import { StatusFooterBar } from "../../components/StatusFooterBar";
import { WindowTitlebar } from "../../components/WindowTitlebar";
import { AnalyticsAndKnowledgePanel } from "../../features/analytics/AnalyticsAndKnowledgePanel";
import { AuditActivityPanel } from "../../features/audit/AuditActivityPanel";
import { CommonIntegrationsPanel } from "../../features/integrations/CommonIntegrationsPanel";
import { FreeProvidersPanel } from "../../features/diagnosis/FreeProvidersPanel";
import {
  AirlockInboxPanel,
  type GlobalRepairItem,
} from "../../features/patch-review/AirlockInboxPanel";
import { UploadFolderCard } from "../../features/project-management/UploadFolderCard";
import {
  analyzeIncident,
  approveRepair,
  deleteProviderCredential,
  discoverProject,
  exportDiagnosticBundle,
  fetchAuditEvents,
  fetchCommonDashboard,
  fetchCommonIdeConfig,
  fetchDockerStatus,
  fetchHealth,
  fetchHostBudget,
  fetchIncidents,
  fetchIncidentTimeline,
  fetchMcpGatewayStatus,
  fetchOperationalMetrics,
  fetchPreferences,
  fetchProjectDashboard,
  fetchProjectGitDiff,
  fetchProjectGitOverview,
  fetchProjectObservations,
  fetchProjectRepairs,
  fetchProjectResources,
  fetchProjectTraces,
  fetchProjectVerifications,
  fetchProjectVersions,
  fetchProvidersStatus,
  fetchProviderUsage,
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
  invokeMcpTool,
} from "../../services/api/client";
import {
  type BackendConnection,
  getBackendConnection,
  getSidecarStatus,
  isTauriRuntime,
  pickProjectFolder,
  restartBackendSidecar,
  type SidecarStatus,
  syncTrayPreference,
  syncWindowsAutostart,
} from "../../services/desktop/tauriBridge";
import { ProjectDashboardPage, type ProjectTab } from "../projects/ProjectDashboardPage";

type WorkbenchMode = "dashboard" | "approvals" | "ai" | "activity" | "integrations" | "settings";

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
      providerUsage: ProviderUsageSummary[];
      dockerStatus: DockerEnvironmentStatus | null;
      globalMetrics: OperationalMetricsSummary | null;
      globalKnowledge: KnowledgeEntrySummary[];
      auditEvents: AuditEventSummary[];
      globalRepairs: GlobalRepairItem[];
      mcpGatewayStatus: McpGatewayStatusResponse | null;
    }
  | { kind: "error"; message: string; code?: string; correlationId?: string };

function toErrorMessage(error: unknown): {
  message: string;
  code?: string;
  correlationId?: string;
} {
  if (error instanceof GuardianApiError) {
    const firstDetail = error.details[0];
    const detailSuffix =
      firstDetail && firstDetail.reason
        ? ` (${firstDetail.field ? `${firstDetail.field}: ` : ""}${firstDetail.reason})`
        : "";
    return {
      message: `${error.message}${detailSuffix}`,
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
  let providerUsage: ProviderUsageSummary[] = [];
  let dockerStatus: DockerEnvironmentStatus | null = null;
  let globalMetrics: OperationalMetricsSummary | null = null;
  let globalKnowledge: KnowledgeEntrySummary[] = [];
  let auditEvents: AuditEventSummary[] = [];
  let globalRepairs: GlobalRepairItem[] = [];
  let mcpGatewayStatus: McpGatewayStatusResponse | null = null;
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
      providerUsage,
      dockerStatus,
      globalMetrics,
      globalKnowledge,
      auditEvents,
      mcpGatewayStatus,
    ] = await Promise.all([
      fetchPreferences(reqOpts),
      fetchCommonDashboard(reqOpts),
      fetchHostBudget(reqOpts),
      fetchSelfHealth(reqOpts),
      fetchIncidents({ limit: 25 }, reqOpts),
      fetchProvidersStatus(reqOpts),
      fetchProviderUsage(undefined, 50, reqOpts).catch(() => []),
      fetchDockerStatus(reqOpts),
      fetchOperationalMetrics(undefined, reqOpts),
      searchKnowledgeHistory({ limit: 20 }, reqOpts),
      fetchAuditEvents(20, reqOpts),
      fetchMcpGatewayStatus(reqOpts)
        .then((res) => (Array.isArray(res.projects) ? res : null))
        .catch(() => null),
    ]);
    if (commonDashboard.projects.length > 0) {
      const perProjRepairs = await Promise.all(
        commonDashboard.projects.map(async (proj) => {
          try {
            const list = await fetchProjectRepairs(proj.id, reqOpts);
            return list.map((repair) => ({ project: proj, repair }));
          } catch {
            return [];
          }
        }),
      );
      globalRepairs = perProjRepairs.flat();
    }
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
    providerUsage,
    dockerStatus,
    globalMetrics,
    globalKnowledge,
    auditEvents,
    globalRepairs,
    mcpGatewayStatus,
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
  const [projectGitOverview, setProjectGitOverview] = useState<ProjectGitOverviewResponse | null>(
    null,
  );
  const [projectMetrics, setProjectMetrics] = useState<OperationalMetricsSummary | null>(null);
  const [projectKnowledge, setProjectKnowledge] = useState<KnowledgeEntrySummary[]>([]);
  const [projectTraces, setProjectTraces] = useState<OtlpTraceSummary[]>([]);
  const [lastDiagnosticExport, setLastDiagnosticExport] =
    useState<DiagnosticBundleExportResponse | null>(null);
  const [lastRetentionPrune, setLastRetentionPrune] = useState<RetentionPruneResponse | null>(null);
  const [initialProjectTab, setInitialProjectTab] = useState<ProjectTab>("overview");
  const [activeProjectTab, setActiveProjectTab] = useState<ProjectTab>("overview");
  const [lastOrchestration, setLastOrchestration] = useState<OrchestrationRunSummary | null>(null);
  const [saving, setSaving] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [railCollapsed, setRailCollapsed] = useState(false);
  const [sidebarQuery, setSidebarQuery] = useState("");
  const [actionToast, setActionToast] = useState<string | null>(null);
  const [workbenchMode, setWorkbenchMode] = useState<WorkbenchMode>("dashboard");
  const [inspectorOpen, setInspectorOpen] = useState(false);
  const [inspectorData, setInspectorData] = useState<{ title: string; lines: string[] } | null>(
    null,
  );
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [lastSyncedAt, setLastSyncedAt] = useState<number | null>(null);
  const [quotaProjectId, setQuotaProjectId] = useState<string | null>(null);
  const [quotaControls, setQuotaControls] = useState<ProjectControls | null>(null);
  const syncInFlightRef = useRef(false);
  const mainRef = useRef<HTMLElement | null>(null);

  const activeTheme: ThemeMode =
    state.kind === "ready" && state.preferences ? state.preferences.theme : "dark";
  const reducedMotion: boolean =
    state.kind === "ready" && state.preferences ? state.preferences.reduced_motion : false;

  useEffect(() => {
    document.documentElement.dataset["theme"] = activeTheme;
    document.documentElement.dataset["reducedMotion"] = reducedMotion ? "true" : "false";
  }, [activeTheme, reducedMotion]);

  useEffect(() => {
    if (mainRef.current) {
      mainRef.current.scrollTop = 0;
    }
  }, [selectedProject?.project.id, workbenchMode]);

  useEffect(() => {
    if (!actionToast) {
      return;
    }
    const timer = window.setTimeout(() => {
      setActionToast(null);
    }, 4500);
    return () => {
      window.clearTimeout(timer);
    };
  }, [actionToast]);

  useEffect(() => {
    const controller = new AbortController();
    void loadInitialState(controller.signal)
      .then((nextState) => {
        setState(nextState);
        if (nextState.kind === "ready") {
          setLastSyncedAt(Date.now());
        }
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

  const loadProjectBundle = useCallback(
    async (projectId: string, opts: { baseUrl: string; authToken: string }, includeGit = true) => {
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
        traces,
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
        fetchProjectTraces(projectId, 15, opts).catch(() => []),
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
      setProjectTraces(traces);
      if (includeGit) {
        void fetchProjectGitOverview(projectId, 25, opts)
          .then((res) => (Array.isArray(res.changed_files) ? res : null))
          .catch(() => null)
          .then((gitRes) => {
            if (gitRes !== null) {
              setProjectGitOverview(gitRes);
            }
          });
      }
    },
    [],
  );

  const refreshCommon = useCallback(
    async (silent = false) => {
      if (syncInFlightRef.current) {
        return;
      }
      syncInFlightRef.current = true;
      if (!silent) {
        setActionError(null);
        setIsRefreshing(true);
      }
      try {
        const next = await loadInitialState();
        setState(next);
        if (next.kind === "ready") {
          setLastSyncedAt(Date.now());
          if (selectedProject && next.connection) {
            await loadProjectBundle(
              selectedProject.project.id,
              {
                baseUrl: next.connection.base_url,
                authToken: next.connection.auth_token,
              },
              !silent,
            );
          }
        }
      } catch (error: unknown) {
        if (!silent) {
          setState((prev) =>
            prev.kind === "ready" ? prev : { kind: "error", ...toErrorMessage(error) },
          );
          setActionError(toErrorMessage(error).message);
        }
      } finally {
        syncInFlightRef.current = false;
        if (!silent) {
          setIsRefreshing(false);
        }
      }
    },
    [loadProjectBundle, selectedProject],
  );

  const openProjectDashboard = useCallback(
    async (projectId: string, tab: ProjectTab = "overview") => {
      if (state.kind !== "ready" || !state.connection) {
        return;
      }
      setActionError(null);
      setInitialProjectTab(tab);
      setActiveProjectTab(tab);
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

  const handleRegisterFolderProject = useCallback(
    async ({
      rootPath,
      name,
      stackPreset,
    }: {
      rootPath: string;
      name: string | null;
      stackPreset: StackPreset;
    }) => {
      if (state.kind !== "ready" || !state.connection || !rootPath.trim()) {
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
            root_path: rootPath.trim(),
            name: name?.trim() ? name.trim() : null,
            stack_preset: stackPreset,
          },
          opts,
        );
        const common = await fetchCommonDashboard(opts);
        setState((prev) => (prev.kind === "ready" ? { ...prev, commonDashboard: common } : prev));
        await loadProjectBundle(created.id, opts, true);
        setActionToast(`Registered workspace '${created.name}'.`);
      } catch (error: unknown) {
        setActionError(toErrorMessage(error).message);
        throw error;
      } finally {
        setSaving(false);
      }
    },
    [loadProjectBundle, state],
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
        setState((prev) => (prev.kind === "ready" ? { ...prev, preferences: updated } : prev));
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

  const projectNamesById = useMemo(() => {
    const map: Record<string, string> = {};
    for (const proj of projects) {
      map[proj.id] = proj.name;
    }
    return map;
  }, [projects]);

  useEffect(() => {
    if (state.kind !== "ready" || !state.connection || state.health.environment === "test") {
      return;
    }
    const timer = window.setInterval(() => {
      if (saving || syncInFlightRef.current) {
        return;
      }
      if (typeof document !== "undefined" && document.visibilityState === "hidden") {
        return;
      }
      void refreshCommon(true);
    }, 30000);
    return () => {
      window.clearInterval(timer);
    };
  }, [refreshCommon, saving, state]);

  useEffect(() => {
    if (projects.length === 0) {
      if (quotaProjectId !== null) {
        setQuotaProjectId(null);
        setQuotaControls(null);
      }
      return;
    }
    const activeId =
      quotaProjectId && projects.some((p) => p.id === quotaProjectId)
        ? quotaProjectId
        : (projects[0]?.id ?? null);
    if (activeId !== quotaProjectId) {
      setQuotaProjectId(activeId);
    }
    if (workbenchMode === "ai" && activeId && state.kind === "ready" && state.connection) {
      const opts = {
        baseUrl: state.connection.base_url,
        authToken: state.connection.auth_token,
      };
      void fetchProjectDashboard(activeId, opts)
        .then((dash) => {
          setQuotaControls(dash.controls);
        })
        .catch(() => {});
    }
  }, [projects, quotaProjectId, state, workbenchMode]);

  const handleToggleThemeShortcut = useCallback(() => {
    if (state.kind !== "ready" || !state.preferences) {
      return;
    }
    const order: ThemeMode[] = ["dark", "daylight", "high-contrast"];
    const idx = order.indexOf(state.preferences.theme);
    const nextTheme: ThemeMode = order[(idx + 1) % order.length] ?? "dark";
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

      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "i") {
        event.preventDefault();
        setInspectorOpen((prev) => !prev);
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
        id: "nav-dashboard",
        category: "Navigation",
        label: "Go to Dashboard",
        shortcut: "Alt+0",
        keywords: "home overview global workspaces",
        onExecute: () => {
          setSelectedProject(null);
          setWorkbenchMode("dashboard");
        },
      },
      {
        id: "nav-approvals",
        category: "Navigation",
        label: "Go to Patch Queue (Pending Approvals)",
        keywords: "inbox queue approvals pending repairs",
        onExecute: () => {
          setSelectedProject(null);
          setWorkbenchMode("approvals");
        },
      },
      {
        id: "nav-ai",
        category: "Navigation",
        label: "Go to AI & Quotas",
        keywords: "providers tokens quotas gemini groq openrouter cloudflare",
        onExecute: () => {
          setSelectedProject(null);
          setWorkbenchMode("ai");
        },
      },
      {
        id: "nav-activity",
        category: "Navigation",
        label: "Go to Activity & History",
        keywords: "activity audit history analytics logs",
        onExecute: () => {
          setSelectedProject(null);
          setWorkbenchMode("activity");
        },
      },
      {
        id: "nav-integrations",
        category: "Navigation",
        label: "Go to Common IDE & MCP",
        keywords: "mcp ide vscode cursor antigravity claude opencode common",
        onExecute: () => {
          setSelectedProject(null);
          setWorkbenchMode("integrations");
        },
      },
      {
        id: "nav-settings",
        category: "Navigation",
        label: "Go to Settings",
        keywords: "settings preferences theme startup tray",
        onExecute: () => {
          setSelectedProject(null);
          setWorkbenchMode("settings");
        },
      },
      {
        id: "toggle-inspector",
        category: "Workbench",
        label: inspectorOpen ? "Close Inspector Drawer" : "Open Inspector Drawer",
        shortcut: "Ctrl+I",
        keywords: "inspector drawer details",
        onExecute: () => {
          setInspectorOpen((prev) => !prev);
        },
      },
      {
        id: "action-refresh",
        category: "Action",
        label: "Refresh Guard Status",
        shortcut: "Alt+R",
        keywords: "reload check health",
        onExecute: () => {
          void refreshCommon();
        },
      },
      {
        id: "pref-theme-cycle",
        category: "Accessibility",
        label: "Cycle Interface Theme (Ledger / Daylight / AAA)",
        shortcut: "Alt+T",
        keywords: "theme dark light daylight contrast",
        onExecute: handleToggleThemeShortcut,
      },
      {
        id: "pref-theme-dark",
        category: "Accessibility",
        label: "Switch to Ledger Dark",
        keywords: "theme dark obsidian",
        onExecute: () => {
          void handleUpdatePreference({ theme: "dark" });
        },
      },
      {
        id: "pref-theme-daylight",
        category: "Accessibility",
        label: "Switch to Daylight Blueprint (Light)",
        keywords: "theme light daylight blueprint",
        onExecute: () => {
          void handleUpdatePreference({ theme: "daylight" });
        },
      },
      {
        id: "pref-theme-hc",
        category: "Accessibility",
        label: "Switch to High-Contrast Theme (WCAG AAA)",
        keywords: "theme contrast accessibility aaa",
        onExecute: () => {
          void handleUpdatePreference({ theme: "high-contrast" });
        },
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
        { tab: "git", label: "Tab: Git & History", shortcut: "Alt+5" },
        { tab: "analytics", label: "Tab: Knowledge & Analytics", shortcut: "Alt+6" },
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
            setActiveProjectTab(item.tab);
          },
        });
      }
    }

    return list;
  }, [
    handleToggleReducedMotionShortcut,
    handleToggleThemeShortcut,
    handleUpdatePreference,
    inspectorOpen,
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
  const titlebarLiveSyncLabel = useMemo(() => {
    if (isRefreshing) {
      return "Syncing live...";
    }
    if (state.kind !== "ready") {
      return "Connecting...";
    }
    const syncTime = lastSyncedAt
      ? new Date(lastSyncedAt).toLocaleTimeString([], {
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
        })
      : "Live";
    return state.sidecar?.running
      ? `Live · ${syncTime} · :${String(state.sidecar.port)}`
      : `Live · ${syncTime}`;
  }, [isRefreshing, lastSyncedAt, state]);

  const titlebarBreadcrumb = selectedProject
    ? `workspaces / ${selectedProject.project.name} / ${activeProjectTab}`
    : `guard / ${workbenchMode}`;

  const pendingRepairCount =
    state.kind === "ready"
      ? state.globalRepairs.filter((entry) => entry.repair.status === "awaiting_approval").length
      : 0;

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
        liveSyncLabel={titlebarLiveSyncLabel}
        activeTheme={activeTheme}
        onOpenPalette={() => {
          setPaletteOpen(true);
        }}
        onToggleTheme={handleToggleThemeShortcut}
      />
      <div
        className={`layout-frame ${railCollapsed ? "rail-collapsed" : ""} ${inspectorOpen ? "with-inspector" : ""}`}
      >
        <aside className="sidebar" aria-label="Guard navigation">
          <div className="sidebar-top">
            {!railCollapsed && (
              <div className="sidebar-brand">
                <span className="sidebar-workspace-label">Local instrument</span>
                <span className="sidebar-brand-name">Watch Ledger</span>
              </div>
            )}
            <button
              type="button"
              className="rail-toggle"
              aria-label={railCollapsed ? "Expand navigation rail" : "Collapse navigation rail"}
              title={railCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              onClick={() => {
                setRailCollapsed((prev) => !prev);
              }}
            >
              <SidebarToggleIcon collapsed={railCollapsed} size={15} />
            </button>
          </div>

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

          <nav className="sidebar-nav" aria-label="Guard sections">
            {!railCollapsed && <span className="sidebar-section-label">Control</span>}
            <button
              type="button"
              className={`nav-btn ${selectedProject === null && workbenchMode === "dashboard" ? "active" : ""}`}
              title="Dashboard (Alt+0)"
              onClick={() => {
                setSelectedProject(null);
                setWorkbenchMode("dashboard");
              }}
            >
              <span className="nav-btn-label">
                <DashboardIcon size={15} />
                {!railCollapsed && <span>Dashboard</span>}
              </span>
              {!railCollapsed && state.kind === "ready" && (
                <span className="nav-pill-meta">{projects.length}</span>
              )}
            </button>
            <button
              type="button"
              className={`nav-btn ${selectedProject === null && workbenchMode === "approvals" ? "active" : ""}`}
              title="Patch Queue"
              onClick={() => {
                setSelectedProject(null);
                setWorkbenchMode("approvals");
              }}
            >
              <span className="nav-btn-label">
                <AirlockIcon size={15} />
                {!railCollapsed && <span>Patch Queue</span>}
              </span>
              {!railCollapsed && (
                <span className={`nav-pill-meta ${pendingRepairCount > 0 ? "cyan" : ""}`}>
                  {pendingRepairCount}
                </span>
              )}
            </button>
            <button
              type="button"
              className={`nav-btn ${selectedProject === null && workbenchMode === "ai" ? "active" : ""}`}
              title="AI & Quotas"
              onClick={() => {
                setSelectedProject(null);
                setWorkbenchMode("ai");
              }}
            >
              <span className="nav-btn-label">
                <SparkAiIcon size={15} />
                {!railCollapsed && <span>AI &amp; Quotas</span>}
              </span>
            </button>
            <button
              type="button"
              className={`nav-btn ${selectedProject === null && workbenchMode === "activity" ? "active" : ""}`}
              title="Activity"
              onClick={() => {
                setSelectedProject(null);
                setWorkbenchMode("activity");
              }}
            >
              <span className="nav-btn-label">
                <ActivityIcon size={15} />
                {!railCollapsed && <span>Activity</span>}
              </span>
            </button>
            <button
              type="button"
              className={`nav-btn ${selectedProject === null && workbenchMode === "integrations" ? "active" : ""}`}
              title="Common IDE & MCP"
              onClick={() => {
                setSelectedProject(null);
                setWorkbenchMode("integrations");
              }}
            >
              <span className="nav-btn-label">
                <DockerCubeIcon size={15} />
                {!railCollapsed && <span>IDE &amp; MCP</span>}
              </span>
              {!railCollapsed && state.kind === "ready" && state.mcpGatewayStatus && (
                <span className="nav-pill-meta">
                  {state.mcpGatewayStatus.opted_in_project_count}
                </span>
              )}
            </button>
            <button
              type="button"
              className={`nav-btn ${selectedProject === null && workbenchMode === "settings" ? "active" : ""}`}
              title="Settings"
              onClick={() => {
                setSelectedProject(null);
                setWorkbenchMode("settings");
              }}
            >
              <span className="nav-btn-label">
                <SettingsGearIcon size={15} />
                {!railCollapsed && <span>Settings</span>}
              </span>
            </button>

            {!railCollapsed && <span className="sidebar-section-label">Monitored folders</span>}
            {filteredSidebarProjects.map((proj) => (
              <button
                key={proj.id}
                type="button"
                className={`nav-btn nav-btn-project ${selectedProject?.project.id === proj.id ? "active" : ""}`}
                title={proj.root_path}
                onClick={() => {
                  void openProjectDashboard(proj.id);
                }}
              >
                <span className="nav-btn-label">
                  <FolderIcon size={14} />
                  <span>{railCollapsed ? proj.name.slice(0, 2).toUpperCase() : proj.name}</span>
                </span>
                {!railCollapsed && (
                  <span className="nav-pill-meta">{proj.modes.fix_in_sandbox ? "SBX" : "MON"}</span>
                )}
              </button>
            ))}
            {!railCollapsed && filteredSidebarProjects.length === 0 && (
              <span className="empty-note sidebar-empty">No folders registered.</span>
            )}
          </nav>

          {!railCollapsed && (
            <div className="sidebar-foot">
              <span>
                Engine{" "}
                <strong>
                  {state.kind === "ready" && state.sidecar?.running
                    ? "online"
                    : state.kind === "ready"
                      ? "connected"
                      : "offline"}
                </strong>
              </span>
              <span>Local only · free tier locked</span>
            </div>
          )}
        </aside>

        <main id="main-content" className="app-shell" ref={mainRef}>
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

            {state.kind === "loading" && <p>Checking local Guard backend status...</p>}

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
                sandboxBackend={state.preferences?.sandbox_backend ?? "docker"}
                autoStartDocker={state.preferences?.auto_start_docker ?? false}
                repairs={projectRepairs}
                versions={projectVersions}
                gitOverview={projectGitOverview}
                projectMetrics={projectMetrics}
                projectKnowledge={projectKnowledge}
                traces={projectTraces}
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
                  setActionError(null);
                  setSaving(true);
                  try {
                    await triggerProjectCheck(selectedProject.project.id, true, opts);
                    await loadProjectBundle(selectedProject.project.id, opts, true);
                    setActionToast("Check complete — monitors and static analysis updated.");
                  } catch (error: unknown) {
                    setActionError(toErrorMessage(error).message);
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
                  setActionError(null);
                  setSaving(true);
                  try {
                    await discoverProject(selectedProject.project.id, opts);
                    await loadProjectBundle(selectedProject.project.id, opts, true);
                    setActionToast("Read-only workspace discovery refreshed.");
                  } catch (error: unknown) {
                    setActionError(toErrorMessage(error).message);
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
                  setActionError(null);
                  setSaving(true);
                  try {
                    await updateProject(selectedProject.project.id, patch, opts);
                    await loadProjectBundle(selectedProject.project.id, opts, false);
                    const nextCommon = await fetchCommonDashboard(opts);
                    setState((prev) =>
                      prev.kind === "ready" ? { ...prev, commonDashboard: nextCommon } : prev,
                    );
                    setActionToast("Project settings saved.");
                  } catch (error: unknown) {
                    setActionError(toErrorMessage(error).message);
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
                  setActionError(null);
                  setSaving(true);
                  try {
                    await updateProjectControls(selectedProject.project.id, patch, opts);
                    await loadProjectBundle(selectedProject.project.id, opts, false);
                    const nextCommon = await fetchCommonDashboard(opts);
                    setState((prev) =>
                      prev.kind === "ready" ? { ...prev, commonDashboard: nextCommon } : prev,
                    );
                    setActionToast("Project controls updated.");
                  } catch (error: unknown) {
                    setActionError(toErrorMessage(error).message);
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
                  setActionError(null);
                  setSaving(true);
                  try {
                    await analyzeIncident(incidentId, forceRefresh, opts);
                    await loadProjectBundle(selectedProject.project.id, opts, false);
                    setActionToast("Incident diagnosis updated.");
                  } catch (error: unknown) {
                    setActionError(toErrorMessage(error).message);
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
                  setActionError(null);
                  setSaving(true);
                  try {
                    const bypassDet = selectedProject.controls.modes.fix_in_sandbox;
                    const run = await orchestrateIncident(
                      incidentId,
                      "four_role_sequential",
                      bypassDet,
                      opts,
                    );
                    setLastOrchestration(run);
                    await loadProjectBundle(selectedProject.project.id, opts, false);
                    setActionToast(`AI orchestration finished (${run.status}).`);
                  } catch (error: unknown) {
                    setActionError(toErrorMessage(error).message);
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
                  setActionError(null);
                  try {
                    const refreshed = await fetchDockerStatus(opts);
                    setState((prev) =>
                      prev.kind === "ready" ? { ...prev, dockerStatus: refreshed } : prev,
                    );
                  } catch (error: unknown) {
                    setActionError(toErrorMessage(error).message);
                  }
                }}
                onUpdateSandboxMode={async (patch) => {
                  await handleUpdatePreference(patch);
                }}
                onPrepareSandbox={async () => {
                  if (!state.connection) {
                    throw new Error("Backend connection unavailable.");
                  }
                  const opts = {
                    baseUrl: state.connection.base_url,
                    authToken: state.connection.auth_token,
                  };
                  setActionError(null);
                  setSaving(true);
                  try {
                    const res = await prepareProjectSandbox(selectedProject.project.id, opts);
                    setState((prev) =>
                      prev.kind === "ready" ? { ...prev, dockerStatus: res.docker_status } : prev,
                    );
                    await loadProjectBundle(selectedProject.project.id, opts, false);
                    setActionToast(
                      res.image_built_on_daemon
                        ? `Docker sandbox image ready: ${res.cache.image_tag}`
                        : "Docker daemon check returned build warning.",
                    );
                    return res;
                  } catch (error: unknown) {
                    setActionError(toErrorMessage(error).message);
                    throw error;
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
                  setActionError(null);
                  setSaving(true);
                  try {
                    const res = await runSandboxHarnessSmokeTest(selectedProject.project.id, opts);
                    await loadProjectBundle(selectedProject.project.id, opts, false);
                    setActionToast(`Container smoke probe finished (${res.status}).`);
                    return res;
                  } catch (error: unknown) {
                    setActionError(toErrorMessage(error).message);
                    throw error;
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
                  setActionError(null);
                  setSaving(true);
                  try {
                    await triggerProjectVerification(selectedProject.project.id, { command }, opts);
                    await loadProjectBundle(selectedProject.project.id, opts, false);
                    setActionToast("Sandbox verification run recorded.");
                  } catch (error: unknown) {
                    setActionError(toErrorMessage(error).message);
                  } finally {
                    setSaving(false);
                  }
                }}
                onLoadRepairDetail={handleLoadRepairDetail}
                onTabChange={setActiveProjectTab}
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
                    await loadProjectBundle(selectedProject.project.id, opts, true);
                    setActionToast("Repair approved and applied with recovery snapshot.");
                  } catch (error: unknown) {
                    setActionError(toErrorMessage(error).message);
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
                  setActionError(null);
                  setSaving(true);
                  try {
                    await rejectRepair(repairId, "Rejected by user", opts);
                    await loadProjectBundle(selectedProject.project.id, opts, false);
                    setActionToast("Repair package rejected.");
                  } catch (error: unknown) {
                    setActionError(toErrorMessage(error).message);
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
                  setActionError(null);
                  setSaving(true);
                  try {
                    await rollbackRepair(repairId, "1-click Undo clicked by user", opts);
                    await loadProjectBundle(selectedProject.project.id, opts, true);
                    setActionToast("Workspace rolled back from recovery snapshot.");
                  } catch (error: unknown) {
                    setActionError(toErrorMessage(error).message);
                  } finally {
                    setSaving(false);
                  }
                }}
                onRefreshGit={async () => {
                  if (!state.connection) return;
                  const opts = {
                    baseUrl: state.connection.base_url,
                    authToken: state.connection.auth_token,
                  };
                  setActionError(null);
                  try {
                    const nextGit = await fetchProjectGitOverview(
                      selectedProject.project.id,
                      25,
                      opts,
                    );
                    setProjectGitOverview(nextGit);
                  } catch (error: unknown) {
                    setActionError(toErrorMessage(error).message);
                  }
                }}
                onLoadGitDiff={async (params) => {
                  if (!state.connection) {
                    throw new Error("Backend connection unavailable.");
                  }
                  const opts = {
                    baseUrl: state.connection.base_url,
                    authToken: state.connection.auth_token,
                  };
                  return fetchProjectGitDiff(selectedProject.project.id, params, opts);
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
                  setActionError(null);
                  try {
                    await transitionIncident(incidentId, targetStatus, reason ?? null, opts);
                    await loadProjectBundle(selectedProject.project.id, opts, false);
                    setActionToast(`Incident moved to '${targetStatus}'.`);
                  } catch (error: unknown) {
                    setActionError(toErrorMessage(error).message);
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
                  setActionError(null);
                  setSaving(true);
                  try {
                    await unregisterProject(selectedProject.project.id, opts);
                    setSelectedProject(null);
                    const nextCommon = await fetchCommonDashboard(opts);
                    setState((prev) =>
                      prev.kind === "ready" ? { ...prev, commonDashboard: nextCommon } : prev,
                    );
                    setActionToast("Project removed from Watch Ledger.");
                  } catch (error: unknown) {
                    setActionError(toErrorMessage(error).message);
                  } finally {
                    setSaving(false);
                  }
                }}
              />
            )}

            {state.kind === "ready" && selectedProject === null && (
              <section key={workbenchMode} className="view-enter" aria-live="polite">
                <header className="app-header">
                  <div>
                    <div className="page-kicker">
                      {workbenchMode === "dashboard"
                        ? "Observe · verify · approve"
                        : workbenchMode === "approvals"
                          ? "Human authority required"
                          : workbenchMode === "ai"
                            ? "Free tier only"
                            : workbenchMode === "activity"
                              ? "Local record"
                              : workbenchMode === "integrations"
                                ? "Common & project-wise sync"
                                : "Instrument setup"}
                    </div>
                    <h2>
                      {workbenchMode === "dashboard"
                        ? "Dashboard"
                        : workbenchMode === "approvals"
                          ? "Patch Queue"
                          : workbenchMode === "ai"
                            ? "AI & Quotas"
                            : workbenchMode === "activity"
                              ? "Activity"
                              : workbenchMode === "integrations"
                                ? "IDE & MCP"
                                : "Settings"}
                    </h2>
                    <p className="subtitle">
                      {workbenchMode === "dashboard"
                        ? "What Guard observed on this machine, what it verified in the sandbox, and what is waiting for your approval."
                        : workbenchMode === "approvals"
                          ? "Verified sandbox fixes. Each one is bound to a patch hash and cannot touch your project until you approve it."
                          : workbenchMode === "ai"
                            ? "Free-tier keys, live token use, and daily caps. Paid routes stay rejected."
                            : workbenchMode === "activity"
                              ? "Reliability metrics, resolved incidents, and the audit trail of every action Guard took."
                              : workbenchMode === "integrations"
                                ? "Generate Common (multi-project) or project-scoped IDE MCP configs and verify live read-only access."
                                : "Startup behavior, power rules, theme, and keyboard shortcuts."}
                    </p>
                  </div>
                  <div className="inline-form">
                    <button
                      type="button"
                      aria-expanded={inspectorOpen}
                      title="Toggle Inspector Drawer (Ctrl+I)"
                      onClick={() => {
                        setInspectorOpen((prev) => !prev);
                      }}
                    >
                      <InspectorIcon size={14} />
                      <span>{inspectorOpen ? "Hide Inspector" : "Inspector (Ctrl+I)"}</span>
                    </button>
                    <button
                      type="button"
                      className={isRefreshing ? "spin-active" : ""}
                      disabled={isRefreshing}
                      onClick={() => void refreshCommon()}
                    >
                      <RefreshIcon size={14} />
                      <span>{isRefreshing ? "Syncing..." : "Refresh"}</span>
                    </button>
                    {state.connection &&
                      (workbenchMode === "dashboard" || workbenchMode === "settings") && (
                        <button type="button" onClick={() => void handleRestartEngine()}>
                          <RestartIcon size={14} />
                          <span>Restart engine</span>
                        </button>
                      )}
                  </div>
                </header>

                {workbenchMode === "dashboard" && (
                  <>
                    <section className="hero-telemetry" aria-label="Guard Runtime Telemetry">
                      <div className="hero-telemetry-top">
                        <div className="inline-form">
                          <span className="badge ok">
                            <span className="live-dot" aria-hidden="true" />
                            <span>Live · {state.health.status.toUpperCase()}</span>
                          </span>
                          <span className="badge">
                            {state.health.ai_enabled ? "AI: Active" : "AI: Off"}
                          </span>
                          <span className="badge ok">
                            {state.health.paid_providers_allowed
                              ? "Paid Allowed"
                              : "Free Tier Only"}
                          </span>
                        </div>
                        <div className="inline-form">
                          {state.sidecar?.running && (
                            <span className="badge mono-num">
                              127.0.0.1:{String(state.sidecar.port)}
                            </span>
                          )}
                          {state.dockerStatus && (
                            <span
                              className={`badge ${state.dockerStatus.ready_for_containers ? "ok" : "warn"}`}
                            >
                              <DockerCubeIcon size={13} />
                              <span>
                                {state.dockerStatus.ready_for_containers
                                  ? `Docker v${state.dockerStatus.server_version ?? "ready"}`
                                  : state.dockerStatus.docker_cli_found
                                    ? "Docker Stopped"
                                    : "Docker Missing"}
                              </span>
                            </span>
                          )}
                          {state.selfHealth && (
                            <span
                              className={`badge ${state.selfHealth.status === "healthy" ? "ok" : "warn"}`}
                            >
                              Health: {state.selfHealth.status.toUpperCase()}
                            </span>
                          )}
                        </div>
                      </div>

                      <div className="telemetry-kpi-strip">
                        {state.commonDashboard && (
                          <>
                            <div className="telemetry-stat accent-top">
                              <span>Projects</span>
                              <strong className="mono-num">
                                {state.commonDashboard.total_projects}
                              </strong>
                            </div>
                            <div className="telemetry-stat mint-top">
                              <span>Active Monitors</span>
                              <strong className="mono-num">
                                {state.commonDashboard.active_projects}
                              </strong>
                            </div>
                            <div className="telemetry-stat iris-top">
                              <span>Sandbox Auto-Fix</span>
                              <strong className="mono-num">
                                {state.commonDashboard.sandbox_enabled_projects}
                              </strong>
                            </div>
                            <div className="telemetry-stat iris-top">
                              <span>IDE Sync</span>
                              <strong className="mono-num">
                                {state.commonDashboard.mcp_enabled_projects}
                              </strong>
                            </div>
                          </>
                        )}
                        {state.selfHealth && (
                          <>
                            <div className="telemetry-stat accent-top">
                              <span>Open Incidents</span>
                              <strong className="mono-num">
                                {state.selfHealth.open_incidents}
                              </strong>
                            </div>
                            <div className="telemetry-stat mint-top">
                              <span>Storage</span>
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
                            label="CPU Load"
                            valuePct={state.hostBudget.cpu_percent}
                            detail={`${state.hostBudget.cpu_percent.toFixed(1)}%`}
                            tone={state.hostBudget.cpu_percent > 85 ? "warn" : "accent"}
                          />
                          <MeterBar
                            label="Memory Usage"
                            valuePct={state.hostBudget.ram_percent}
                            detail={`${state.hostBudget.ram_percent.toFixed(1)}%`}
                            tone={state.hostBudget.ram_percent > 85 ? "warn" : "ok"}
                          />
                          <MeterBar
                            label="Battery"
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
                          <MeterBar
                            label="Engine Memory"
                            valuePct={Math.min(100, (state.hostBudget.guardian_rss_mb / 512) * 100)}
                            detail={`${state.hostBudget.guardian_rss_mb.toFixed(1)} MB (${state.hostBudget.sandbox_paused ? "Paused" : "Ready"})`}
                            tone={state.hostBudget.sandbox_paused ? "warn" : "iris"}
                          />
                        </div>
                      )}
                    </section>

                    {pendingRepairCount > 0 && (
                      <div
                        className="decision-plate"
                        role="region"
                        aria-label="Pending repair approvals"
                      >
                        <div className="decision-copy">
                          <span className="instrument-label">Human decision required</span>
                          <h3>
                            {pendingRepairCount} sandbox{" "}
                            {pendingRepairCount === 1 ? "fix is" : "fixes are"} verified and waiting
                          </h3>
                          <p className="subtitle">
                            Each patch is sealed to a hash. Nothing is written to your project until
                            you approve it.
                          </p>
                        </div>
                        <div className="decision-actions">
                          <button
                            type="button"
                            className="primary"
                            onClick={() => {
                              setWorkbenchMode("approvals");
                            }}
                          >
                            Review queue
                          </button>
                        </div>
                      </div>
                    )}

                    <div className="split-workbench">
                      <div className="split-main">
                        {state.commonDashboard && state.commonDashboard.projects.length === 0 && (
                          <section className="onboarding-plate" aria-label="Getting started">
                            <div className="onboarding-head">
                              <div className="page-kicker">Start here</div>
                              <h3>Register your first project</h3>
                              <p className="subtitle">
                                Guard watches only the folders you choose. Nothing else on this
                                machine is read.
                              </p>
                            </div>
                            <div className="onboarding-steps">
                              <div className="onboarding-step">
                                <span className="onboarding-index">01</span>
                                <div className="onboarding-body">
                                  <strong>Add a project folder</strong>
                                  <p>
                                    Point Guard at a local repository. It records a read-only
                                    baseline of languages, manifests, and Git state.
                                  </p>
                                </div>
                              </div>
                              <div className="onboarding-step">
                                <span className="onboarding-index">02</span>
                                <div className="onboarding-body">
                                  <strong>Let it observe</strong>
                                  <p>
                                    Monitors watch logs, ports, processes, health checks, and config
                                    drift. Evidence stays local and redacted.
                                  </p>
                                </div>
                              </div>
                              <div className="onboarding-step">
                                <span className="onboarding-index">03</span>
                                <div className="onboarding-body">
                                  <strong>Approve only what you trust</strong>
                                  <p>
                                    Candidate fixes are tested in a sandbox first. You approve the
                                    exact hash before anything changes.
                                  </p>
                                </div>
                              </div>
                            </div>
                          </section>
                        )}

                        {state.connection && (
                          <UploadFolderCard
                            saving={saving}
                            tauriAvailable={isTauriRuntime()}
                            onBrowseFolder={pickProjectFolder}
                            onRegisterProject={handleRegisterFolderProject}
                          />
                        )}

                        {state.commonDashboard && (
                          <div className="status-card">
                            <div className="section-head">
                              <h3>Workspaces ({state.commonDashboard.projects.length})</h3>
                              <span className="subtitle">
                                Open a project to inspect its evidence.
                              </span>
                            </div>
                            {state.commonDashboard.projects.length === 0 ? (
                              <p className="empty-note">
                                No folders registered yet. Add one above and Guard starts from a
                                clean baseline.
                              </p>
                            ) : (
                              <div className="workspace-list">
                                {state.commonDashboard.projects.map((proj) => (
                                  <article key={proj.id} className="workspace-row">
                                    <div className="workspace-row-main">
                                      <div className="workspace-row-title">
                                        <strong>{proj.name}</strong>
                                        <span
                                          className={`badge ${proj.status === "active" ? "ok" : "warn"}`}
                                        >
                                          {proj.status}
                                        </span>
                                        <span className="badge">
                                          {proj.modes.monitoring_only
                                            ? "Monitoring only"
                                            : proj.modes.fix_in_sandbox
                                              ? "Fix in sandbox"
                                              : "AI diagnosis"}
                                        </span>
                                      </div>
                                      <div className="workspace-row-path">{proj.root_path}</div>
                                      <div className="workspace-row-meta">
                                        <span className="badge">
                                          IDE sync {proj.mcp_enabled ? "on" : "off"}
                                        </span>
                                      </div>
                                    </div>
                                    <div className="workspace-row-side">
                                      <div className="workspace-stat">
                                        <span>Monitors</span>
                                        <strong>{proj.enabled_monitor_count}</strong>
                                      </div>
                                      <button
                                        type="button"
                                        className="primary"
                                        onClick={() => {
                                          void openProjectDashboard(proj.id);
                                        }}
                                      >
                                        Open Workspace
                                      </button>
                                    </div>
                                  </article>
                                ))}
                              </div>
                            )}
                          </div>
                        )}
                      </div>

                      <div className="split-side">
                        {state.connection && (
                          <div className="status-card">
                            <div className="section-head">
                              <h3>Incidents ({state.recentIncidents.length})</h3>
                              {state.recentIncidents.length > 0 && (
                                <span className="badge locked">Needs attention</span>
                              )}
                            </div>
                            {state.recentIncidents.length === 0 ? (
                              <p className="empty-note">
                                Nothing is open. Guard is watching every registered folder and
                                recording evidence as it appears.
                              </p>
                            ) : (
                              state.recentIncidents.map((inc) => (
                                <div key={inc.id} className="status-row">
                                  <div>
                                    <strong>{inc.title}</strong>
                                    <div className="subtitle">
                                      {projectNamesById[inc.project_id] ?? "Workspace"} ·{" "}
                                      {inc.severity} · {inc.status} · {String(inc.occurrence_count)}
                                      ×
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

                        <div className="status-card">
                          <div className="section-head">
                            <h3>Guardrails</h3>
                            <span className="subtitle">Always on</span>
                          </div>
                          <div className="status-row">
                            <span>Sandbox verification</span>
                            <span
                              className={`badge ${
                                state.dockerStatus?.ready_for_containers ? "ok" : "warn"
                              }`}
                            >
                              {state.dockerStatus?.ready_for_containers ? "Ready" : "Unavailable"}
                            </span>
                          </div>
                          <div className="status-row">
                            <span>Paid AI routes</span>
                            <span className="badge ok">Rejected</span>
                          </div>
                          <div className="status-row">
                            <span>Project writes</span>
                            <span className="badge ok">Approval required</span>
                          </div>
                          <div className="status-row">
                            <span>Recovery point</span>
                            <span className="badge ok">Before apply</span>
                          </div>
                        </div>
                      </div>
                    </div>
                  </>
                )}

                {workbenchMode === "approvals" && state.connection && (
                  <>
                    <AirlockInboxPanel
                      items={state.globalRepairs}
                      incidents={state.recentIncidents}
                      onInspectRepair={(projectId) => {
                        void openProjectDashboard(projectId, "repairs");
                      }}
                      onInspectIncident={(projectId) => {
                        void openProjectDashboard(projectId, "incidents");
                      }}
                      onOpenInspector={(title, lines) => {
                        setInspectorData({ title, lines });
                        setInspectorOpen(true);
                      }}
                    />

                    <div className="status-card">
                      <h3>Active Incidents ({state.recentIncidents.length})</h3>
                      {state.recentIncidents.length === 0 ? (
                        <p className="subtitle">
                          No open incidents across your monitored workspaces.
                        </p>
                      ) : (
                        state.recentIncidents.map((inc) => (
                          <div key={inc.id} className="status-row">
                            <div>
                              <strong>{inc.title}</strong>
                              <div className="subtitle">
                                {projectNamesById[inc.project_id] ?? "Workspace"} · {inc.severity} ·{" "}
                                {inc.status}
                              </div>
                            </div>
                            <button
                              type="button"
                              onClick={() => void openProjectDashboard(inc.project_id, "incidents")}
                            >
                              Inspect Incident
                            </button>
                          </div>
                        ))
                      )}
                    </div>
                  </>
                )}

                {workbenchMode === "ai" && state.providersStatus && state.connection && (
                  <FreeProvidersPanel
                    providersStatus={state.providersStatus}
                    usageRecords={state.providerUsage}
                    projects={projects}
                    quotaProjectId={quotaProjectId}
                    quotaPolicy={quotaControls?.ai_policy ?? null}
                    saving={saving}
                    onSelectQuotaProject={(projectId) => {
                      setQuotaProjectId(projectId);
                    }}
                    onUpdateQuotaPolicy={async (projectId, patch) => {
                      if (!state.connection) {
                        return;
                      }
                      const opts = {
                        baseUrl: state.connection.base_url,
                        authToken: state.connection.auth_token,
                      };
                      setSaving(true);
                      try {
                        const updated = await updateProjectControls(
                          projectId,
                          { ai_policy: patch },
                          opts,
                        );
                        setQuotaControls(updated);
                        setSelectedProject((prev) =>
                          prev && prev.project.id === projectId
                            ? { ...prev, controls: updated }
                            : prev,
                        );
                        setActionToast("AI token limits & quota policy saved.");
                      } finally {
                        setSaving(false);
                      }
                    }}
                    onToggleAiEnabled={async (enabled: boolean) => {
                      if (!state.connection) return;
                      const opts = {
                        baseUrl: state.connection.base_url,
                        authToken: state.connection.auth_token,
                      };
                      setSaving(true);
                      try {
                        const updatedPrefs = await updatePreferences({ ai_enabled: enabled }, opts);
                        const [updatedProviders, updatedHealth, updatedUsage] = await Promise.all([
                          fetchProvidersStatus(opts),
                          fetchHealth(opts.baseUrl),
                          fetchProviderUsage(undefined, 50, opts).catch(() => []),
                        ]);
                        setState({
                          ...state,
                          preferences: updatedPrefs,
                          providersStatus: updatedProviders,
                          health: updatedHealth,
                          providerUsage: updatedUsage,
                        });
                        setActionToast(
                          enabled
                            ? "Free-tier AI engine enabled."
                            : "AI engine paused (deterministic monitoring only).",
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
                      setActionError(null);
                      setSaving(true);
                      try {
                        const updated = await saveProviderCredential(provider, apiKey, opts);
                        setState((prev) =>
                          prev.kind === "ready" ? { ...prev, providersStatus: updated } : prev,
                        );
                        setActionToast(`Saved ${provider} key securely.`);
                      } catch (error: unknown) {
                        setActionError(toErrorMessage(error).message);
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
                      setActionError(null);
                      setSaving(true);
                      try {
                        const updated = await deleteProviderCredential(provider, opts);
                        setState((prev) =>
                          prev.kind === "ready" ? { ...prev, providersStatus: updated } : prev,
                        );
                        setActionToast(`Removed ${provider} key.`);
                      } catch (error: unknown) {
                        setActionError(toErrorMessage(error).message);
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
                      setActionError(null);
                      setSaving(true);
                      try {
                        const res = await testProviderConnection(provider, opts);
                        const updatedUsage = await fetchProviderUsage(undefined, 50, opts).catch(
                          () => null,
                        );
                        setState((prev) =>
                          prev.kind === "ready"
                            ? {
                                ...prev,
                                providerUsage: updatedUsage ?? prev.providerUsage,
                              }
                            : prev,
                        );
                        setActionToast(res.message);
                        return res;
                      } catch (error: unknown) {
                        setActionError(toErrorMessage(error).message);
                        throw error;
                      } finally {
                        setSaving(false);
                      }
                    }}
                  />
                )}

                {workbenchMode === "activity" && state.connection && (
                  <>
                    <AnalyticsAndKnowledgePanel
                      title="Insights & Knowledge"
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
                        setActionError(null);
                        try {
                          const results = await searchKnowledgeHistory({ query, limit: 20 }, opts);
                          setState((prev) =>
                            prev.kind === "ready" ? { ...prev, globalKnowledge: results } : prev,
                          );
                        } catch (error: unknown) {
                          setActionError(toErrorMessage(error).message);
                        }
                      }}
                      onExportDiagnostics={async () => {
                        if (!state.connection) return;
                        const opts = {
                          baseUrl: state.connection.base_url,
                          authToken: state.connection.auth_token,
                        };
                        setActionError(null);
                        setSaving(true);
                        try {
                          setLastDiagnosticExport(await exportDiagnosticBundle(undefined, opts));
                          setActionToast("Diagnostic bundle exported locally.");
                        } catch (error: unknown) {
                          setActionError(toErrorMessage(error).message);
                        } finally {
                          setSaving(false);
                        }
                      }}
                    />

                    <AuditActivityPanel
                      events={state.auditEvents}
                      projectNamesById={projectNamesById}
                    />
                  </>
                )}

                {workbenchMode === "integrations" && state.connection && (
                  <CommonIntegrationsPanel
                    gatewayStatus={state.mcpGatewayStatus}
                    saving={saving}
                    onLoadCommonConfig={async (clientId, projectId) => {
                      if (!state.connection) {
                        throw new Error("Backend connection unavailable.");
                      }
                      return fetchCommonIdeConfig(clientId, projectId, {
                        baseUrl: state.connection.base_url,
                        authToken: state.connection.auth_token,
                      });
                    }}
                    onRefreshGatewayStatus={async () => {
                      if (!state.connection) return;
                      try {
                        const nextGw = await fetchMcpGatewayStatus({
                          baseUrl: state.connection.base_url,
                          authToken: state.connection.auth_token,
                        });
                        setState((prev) =>
                          prev.kind === "ready" ? { ...prev, mcpGatewayStatus: nextGw } : prev,
                        );
                      } catch (error: unknown) {
                        setActionError(toErrorMessage(error).message);
                      }
                    }}
                    onUpdateProjectMcp={async (projectId, mcpPatch) => {
                      if (!state.connection) return;
                      const opts = {
                        baseUrl: state.connection.base_url,
                        authToken: state.connection.auth_token,
                      };
                      setActionError(null);
                      setSaving(true);
                      try {
                        const dash = await fetchProjectDashboard(projectId, opts);
                        const nextScopes = { ...dash.controls.mcp.scopes };
                        if (mcpPatch.toggle_scope) {
                          nextScopes[mcpPatch.toggle_scope.scope] = mcpPatch.toggle_scope.enabled;
                        }
                        await updateProjectControls(
                          projectId,
                          {
                            mcp: {
                              mcp_enabled:
                                mcpPatch.mcp_enabled !== undefined
                                  ? mcpPatch.mcp_enabled
                                  : dash.controls.mcp.mcp_enabled,
                              scopes: nextScopes,
                            },
                          },
                          opts,
                        );
                        const [nextGw, nextDash] = await Promise.all([
                          fetchMcpGatewayStatus(opts),
                          fetchCommonDashboard(opts),
                        ]);
                        setState((prev) =>
                          prev.kind === "ready"
                            ? { ...prev, mcpGatewayStatus: nextGw, commonDashboard: nextDash }
                            : prev,
                        );
                        setActionToast("Project MCP permissions updated.");
                      } catch (error: unknown) {
                        setActionError(toErrorMessage(error).message);
                      } finally {
                        setSaving(false);
                      }
                    }}
                    onTestProjectMcp={async (projectId) => {
                      if (!state.connection) {
                        throw new Error("Backend connection unavailable.");
                      }
                      return invokeMcpTool(
                        {
                          project_id: projectId,
                          tool_name: "guardian.get_project_health",
                          arguments: {},
                          client_id: "desktop-common-verify",
                        },
                        {
                          baseUrl: state.connection.base_url,
                          authToken: state.connection.auth_token,
                        },
                      );
                    }}
                  />
                )}

                {workbenchMode === "settings" && state.preferences && (
                  <>
                    <div className="status-card">
                      <h3>Desktop Preferences</h3>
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
                        <label htmlFor="pref-sandbox-backend">Sandbox Execution Mode</label>
                        <select
                          id="pref-sandbox-backend"
                          disabled={saving}
                          value={state.preferences.sandbox_backend ?? "docker"}
                          onChange={(e) =>
                            void handleUpdatePreference({
                              sandbox_backend: e.target.value as SandboxBackendMode,
                            })
                          }
                        >
                          <option value="local_worktree">
                            Local Worktree (Zero Docker · Windows Job Object)
                          </option>
                          <option value="docker">Docker Container (Full Isolation)</option>
                          <option value="static_only">Static Only (No Code Execution)</option>
                        </select>
                      </div>
                      <div className="status-row">
                        <label htmlFor="pref-autostart-docker">
                          Auto-start Docker silently when needed
                        </label>
                        <input
                          id="pref-autostart-docker"
                          type="checkbox"
                          disabled={
                            saving || (state.preferences.sandbox_backend ?? "docker") !== "docker"
                          }
                          checked={state.preferences.auto_start_docker ?? false}
                          onChange={(e) =>
                            void handleUpdatePreference({
                              auto_start_docker: e.target.checked,
                            })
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
                          <option value="dark">Void (Pitch-Black Dark default)</option>
                          <option value="daylight">Daylight (Crisp Light)</option>
                          <option value="high-contrast">High Contrast (AAA)</option>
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
                          <kbd className="kbd-hint">Ctrl+I</kbd> Inspector ·{" "}
                          <kbd className="kbd-hint">Alt+0</kbd> Dashboard ·{" "}
                          <kbd className="kbd-hint">Alt+1..7</kbd> Tabs ·{" "}
                          <kbd className="kbd-hint">Alt+T</kbd> Theme
                        </span>
                      </div>
                    </div>

                    <div className="status-card">
                      <h3>Engine Connection</h3>
                      <div className="status-row">
                        <span>Local API</span>
                        <span className="badge mono-num">
                          {state.sidecar?.running
                            ? `127.0.0.1:${String(state.sidecar.port)} · PID ${String(state.sidecar.pid)}`
                            : "Connected"}
                        </span>
                      </div>
                      <div className="status-row">
                        <span>Free-tier protection</span>
                        <span className="badge ok">Active (Zero Paid Billing)</span>
                      </div>
                    </div>
                  </>
                )}
              </section>
            )}
          </div>
        </main>
        {inspectorOpen && (
          <aside className="inspector-drawer" aria-label="Live Inspector Drawer">
            <div className="status-row">
              <div>
                <h3>{inspectorData?.title ?? "Workbench Inspector"}</h3>
                <p className="subtitle">Ctrl+I to toggle · Patch hash &amp; rollback preview</p>
              </div>
              <button
                type="button"
                aria-label="Close inspector drawer"
                onClick={() => {
                  setInspectorOpen(false);
                }}
              >
                Close
              </button>
            </div>
            {inspectorData ? (
              <div className="exec-block">
                <div className="exec-block-head">
                  <strong>Selected Payload</strong>
                  <span className="badge ok">VERIFIED</span>
                </div>
                <pre className="exec-block-body">{inspectorData.lines.join("\n")}</pre>
              </div>
            ) : (
              <div className="status-card">
                <p className="subtitle">
                  Select a repair in the Patch Queue and click <strong>Quick Inspector</strong> to
                  preview its patch hash, affected files, and rollback plan.
                </p>
                {state.kind === "ready" && (
                  <div className="status-row">
                    <span>Pending Approvals</span>
                    <span className="badge mono-num">{pendingRepairCount}</span>
                  </div>
                )}
              </div>
            )}
          </aside>
        )}
      </div>
      <StatusFooterBar
        healthy={titlebarHealthy}
        aiEnabled={state.kind === "ready" ? state.health.ai_enabled : false}
        paidAllowed={state.kind === "ready" ? state.health.paid_providers_allowed : false}
        projectCount={projects.length}
        openIncidents={state.kind === "ready" ? (state.selfHealth?.open_incidents ?? 0) : 0}
        sandboxPaused={state.kind === "ready" ? (state.hostBudget?.sandbox_paused ?? false) : false}
        dockerReady={
          state.kind === "ready" ? (state.dockerStatus?.ready_for_containers ?? false) : false
        }
        sandboxBackend={
          state.kind === "ready" ? (state.preferences?.sandbox_backend ?? "docker") : "docker"
        }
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
