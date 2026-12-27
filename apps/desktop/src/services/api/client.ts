import type {
  AgentTopology,
  AppPreferences,
  AppPreferencesUpdate,
  AuditEventSummary,
  CommonDashboardSummary,
  CommonIdeConfigResponse,
  DiagnosticBundleExportResponse,
  DiagnosisSummary,
  DockerEnvironmentStatus,
  ErrorResponse,
  GitDiffResponse,
  GuardianSelfHealth,
  HealthResponse,
  HostResourceBudget,
  IdeClientId,
  IdeClientInfo,
  IdeConfigSnippetResponse,
  IncidentStatus,
  IncidentSummary,
  IncidentTimelineResponse,
  KnowledgeEntrySummary,
  McpGatewayStatusResponse,
  McpToolInvokeRequest,
  McpToolInvokeResponse,
  MonitoredResourceSummary,
  MonitoringCheckResponse,
  ObservationSummary,
  OperationalMetricsSummary,
  OrchestrationRunSummary,
  OtlpTraceSummary,
  ProjectControls,
  ProjectControlsUpdate,
  ProjectCreateRequest,
  ProjectDashboardSummary,
  ProjectGitOverviewResponse,
  ProjectSummary,
  ProjectUpdateRequest,
  ProviderHarnessTestResponse,
  ProviderName,
  ProvidersStatusResponse,
  ProviderUsageSummary,
  RebaseResultSummary,
  RepairDetailResponse,
  RepairPlanSummary,
  RetentionPruneResponse,
  SandboxCacheInfo,
  SandboxPrepareResponse,
  VerificationRunRequest,
  VerificationRunSummary,
  VersioningMode,
  VersionRecordSummary,
} from "@guardian/shared-types";

const LOOPBACK_HOSTS = new Set(["127.0.0.1", "localhost", "::1"]);

export interface ApiRequestOptions {
  baseUrl?: string;
  authToken?: string;
  signal?: AbortSignal;
}

export class GuardianApiError extends Error {
  readonly code: ErrorResponse["code"];
  readonly correlationId: string;
  readonly details: ErrorResponse["details"];
  readonly status: number;

  constructor(status: number, payload: ErrorResponse) {
    super(payload.message);
    this.name = "GuardianApiError";
    this.status = status;
    this.code = payload.code;
    this.correlationId = payload.correlation_id;
    this.details = payload.details;
  }
}

export function resolveLoopbackBaseUrl(rawUrl?: string): string {
  const candidate = rawUrl ?? "http://127.0.0.1:8765";
  const parsed = new URL(candidate);
  const hostname = parsed.hostname.replace(/^\[|\]$/g, "");
  if (parsed.protocol !== "http:" || !LOOPBACK_HOSTS.has(hostname)) {
    throw new Error("Guardian API base URL must use http:// on a loopback host.");
  }
  return parsed.origin;
}

function isErrorResponse(value: unknown): value is ErrorResponse {
  if (typeof value !== "object" || value === null) {
    return false;
  }
  const obj = value as Record<string, unknown>;
  return (
    typeof obj["code"] === "string" &&
    typeof obj["message"] === "string" &&
    typeof obj["correlation_id"] === "string"
  );
}

async function requestJson<T>(
  path: string,
  init: RequestInit,
  options: ApiRequestOptions = {},
): Promise<T> {
  const defaultOrigin = resolveLoopbackBaseUrl(
    import.meta.env.VITE_GUARDIAN_API_BASE_URL as string | undefined,
  );
  const safeOrigin = resolveLoopbackBaseUrl(options.baseUrl ?? defaultOrigin);
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (typeof init.body === "string" && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (options.authToken) {
    headers.set("Authorization", `Bearer ${options.authToken}`);
  }

  const response = await fetch(`${safeOrigin}${path}`, {
    ...init,
    headers,
    ...(options.signal !== undefined ? { signal: options.signal } : {}),
  });

  if (response.status === 204) {
    return undefined as T;
  }

  const body: unknown = await response.json();
  if (!response.ok) {
    if (isErrorResponse(body)) {
      throw new GuardianApiError(response.status, body);
    }
    throw new GuardianApiError(response.status, {
      code: "INTERNAL_ERROR",
      message: `Unexpected HTTP ${String(response.status)} response.`,
      correlation_id: response.headers.get("X-Correlation-ID") ?? "unknown",
      details: [],
    });
  }

  return body as T;
}

export async function fetchHealth(baseUrl?: string, signal?: AbortSignal): Promise<HealthResponse> {
  const options: ApiRequestOptions = {};
  if (baseUrl !== undefined) {
    options.baseUrl = baseUrl;
  }
  if (signal !== undefined) {
    options.signal = signal;
  }
  return requestJson<HealthResponse>("/api/v1/health", { method: "GET" }, options);
}

export async function fetchPreferences(options: ApiRequestOptions = {}): Promise<AppPreferences> {
  return requestJson<AppPreferences>("/api/v1/settings", { method: "GET" }, options);
}

export async function updatePreferences(
  patch: AppPreferencesUpdate,
  options: ApiRequestOptions = {},
): Promise<AppPreferences> {
  return requestJson<AppPreferences>(
    "/api/v1/settings",
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    },
    options,
  );
}

export async function fetchCommonDashboard(
  options: ApiRequestOptions = {},
): Promise<CommonDashboardSummary> {
  return requestJson<CommonDashboardSummary>(
    "/api/v1/dashboard/summary",
    { method: "GET" },
    options,
  );
}

export async function registerProject(
  payload: ProjectCreateRequest,
  options: ApiRequestOptions = {},
): Promise<ProjectSummary> {
  return requestJson<ProjectSummary>(
    "/api/v1/projects",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
    options,
  );
}

export async function updateProject(
  projectId: string,
  payload: ProjectUpdateRequest,
  options: ApiRequestOptions = {},
): Promise<ProjectSummary> {
  return requestJson<ProjectSummary>(
    `/api/v1/projects/${encodeURIComponent(projectId)}`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
    options,
  );
}

export async function unregisterProject(
  projectId: string,
  options: ApiRequestOptions = {},
): Promise<void> {
  await requestJson<undefined>(
    `/api/v1/projects/${encodeURIComponent(projectId)}`,
    { method: "DELETE" },
    options,
  );
}

export async function discoverProject(
  projectId: string,
  options: ApiRequestOptions = {},
): Promise<ProjectSummary> {
  return requestJson<ProjectSummary>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/discover`,
    { method: "POST" },
    options,
  );
}

export async function fetchProjectDashboard(
  projectId: string,
  options: ApiRequestOptions = {},
): Promise<ProjectDashboardSummary> {
  return requestJson<ProjectDashboardSummary>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/dashboard`,
    { method: "GET" },
    options,
  );
}

export async function updateProjectControls(
  projectId: string,
  payload: ProjectControlsUpdate,
  options: ApiRequestOptions = {},
): Promise<ProjectControls> {
  return requestJson<ProjectControls>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/controls`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
    options,
  );
}

export async function fetchHostBudget(
  options: ApiRequestOptions = {},
): Promise<HostResourceBudget> {
  return requestJson<HostResourceBudget>(
    "/api/v1/monitoring/host-budget",
    { method: "GET" },
    options,
  );
}

export async function triggerProjectCheck(
  projectId: string,
  force = true,
  options: ApiRequestOptions = {},
): Promise<MonitoringCheckResponse> {
  const qs = force ? "?force=true" : "";
  return requestJson<MonitoringCheckResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/monitoring/check${qs}`,
    { method: "POST" },
    options,
  );
}

export async function fetchProjectResources(
  projectId: string,
  options: ApiRequestOptions = {},
): Promise<MonitoredResourceSummary[]> {
  return requestJson<MonitoredResourceSummary[]>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/monitoring/resources`,
    { method: "GET" },
    options,
  );
}

export async function fetchProjectObservations(
  projectId: string,
  limit = 25,
  options: ApiRequestOptions = {},
): Promise<ObservationSummary[]> {
  return requestJson<ObservationSummary[]>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/monitoring/observations?limit=${String(limit)}`,
    { method: "GET" },
    options,
  );
}

export async function fetchProjectTraces(
  projectId: string,
  limit = 15,
  options: ApiRequestOptions = {},
): Promise<OtlpTraceSummary[]> {
  return requestJson<OtlpTraceSummary[]>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/monitoring/traces?limit=${String(limit)}`,
    { method: "GET" },
    options,
  );
}

export async function fetchSelfHealth(
  options: ApiRequestOptions = {},
): Promise<GuardianSelfHealth> {
  return requestJson<GuardianSelfHealth>(
    "/api/v1/guardian/self-health",
    { method: "GET" },
    options,
  );
}

export async function fetchIncidents(
  params: { projectId?: string; status?: IncidentStatus; limit?: number } = {},
  options: ApiRequestOptions = {},
): Promise<IncidentSummary[]> {
  const search = new URLSearchParams();
  if (params.projectId) {
    search.set("project_id", params.projectId);
  }
  if (params.status) {
    search.set("status", params.status);
  }
  if (params.limit !== undefined) {
    search.set("limit", String(params.limit));
  }
  const suffix = search.size > 0 ? `?${search.toString()}` : "";
  return requestJson<IncidentSummary[]>(`/api/v1/incidents${suffix}`, { method: "GET" }, options);
}

export async function fetchIncidentTimeline(
  incidentId: string,
  options: ApiRequestOptions = {},
): Promise<IncidentTimelineResponse> {
  return requestJson<IncidentTimelineResponse>(
    `/api/v1/incidents/${encodeURIComponent(incidentId)}/timeline`,
    { method: "GET" },
    options,
  );
}

export async function analyzeIncident(
  incidentId: string,
  forceRefresh = false,
  options: ApiRequestOptions = {},
): Promise<DiagnosisSummary> {
  return requestJson<DiagnosisSummary>(
    `/api/v1/incidents/${encodeURIComponent(incidentId)}/analyze`,
    {
      method: "POST",
      body: JSON.stringify({ force_refresh: forceRefresh }),
    },
    options,
  );
}

export async function transitionIncident(
  incidentId: string,
  targetStatus: IncidentStatus,
  reason: string | null = null,
  options: ApiRequestOptions = {},
): Promise<IncidentSummary> {
  return requestJson<IncidentSummary>(
    `/api/v1/incidents/${encodeURIComponent(incidentId)}/transition`,
    {
      method: "POST",
      body: JSON.stringify({ target_status: targetStatus, reason }),
    },
    options,
  );
}

export async function fetchProvidersStatus(
  options: ApiRequestOptions = {},
): Promise<ProvidersStatusResponse> {
  return requestJson<ProvidersStatusResponse>(
    "/api/v1/providers/status",
    { method: "GET" },
    options,
  );
}

export async function saveProviderCredential(
  provider: ProviderName,
  apiKey: string,
  options: ApiRequestOptions = {},
): Promise<ProvidersStatusResponse> {
  return requestJson<ProvidersStatusResponse>(
    "/api/v1/providers/credentials",
    {
      method: "POST",
      body: JSON.stringify({ provider, api_key: apiKey }),
    },
    options,
  );
}

export async function deleteProviderCredential(
  provider: ProviderName,
  options: ApiRequestOptions = {},
): Promise<ProvidersStatusResponse> {
  return requestJson<ProvidersStatusResponse>(
    `/api/v1/providers/credentials/${encodeURIComponent(provider)}`,
    { method: "DELETE" },
    options,
  );
}

export async function testProviderConnection(
  provider: ProviderName,
  options: ApiRequestOptions = {},
): Promise<ProviderHarnessTestResponse> {
  return requestJson<ProviderHarnessTestResponse>(
    `/api/v1/providers/${encodeURIComponent(provider)}/test`,
    { method: "POST" },
    options,
  );
}

export async function fetchProviderUsage(
  projectId?: string,
  limit = 50,
  options: ApiRequestOptions = {},
): Promise<ProviderUsageSummary[]> {
  const params = new URLSearchParams({ limit: String(limit) });
  if (projectId) {
    params.set("project_id", projectId);
  }
  return requestJson<ProviderUsageSummary[]>(
    `/api/v1/providers/usage?${params.toString()}`,
    { method: "GET" },
    options,
  );
}

export async function fetchDockerStatus(
  options: ApiRequestOptions = {},
): Promise<DockerEnvironmentStatus> {
  return requestJson<DockerEnvironmentStatus>(
    "/api/v1/sandbox/docker/status",
    { method: "GET" },
    options,
  );
}

export async function prepareProjectSandbox(
  projectId: string,
  options: ApiRequestOptions = {},
): Promise<SandboxPrepareResponse> {
  return requestJson<SandboxPrepareResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/sandbox/prepare`,
    { method: "POST" },
    options,
  );
}

export async function runSandboxHarnessSmokeTest(
  projectId: string,
  options: ApiRequestOptions = {},
): Promise<VerificationRunSummary> {
  return requestJson<VerificationRunSummary>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/sandbox/harness-test`,
    { method: "POST" },
    options,
  );
}

export async function orchestrateIncident(
  incidentId: string,
  topology: AgentTopology = "four_role_sequential",
  bypassDeterministic = false,
  options: ApiRequestOptions = {},
  autoCreateRepair = true,
): Promise<OrchestrationRunSummary> {
  return requestJson<OrchestrationRunSummary>(
    `/api/v1/incidents/${encodeURIComponent(incidentId)}/orchestrate`,
    {
      method: "POST",
      body: JSON.stringify({
        topology,
        bypass_deterministic: bypassDeterministic,
        auto_create_repair: autoCreateRepair,
      }),
    },
    options,
  );
}

export async function fetchSandboxCache(
  projectId: string,
  options: ApiRequestOptions = {},
): Promise<SandboxCacheInfo> {
  return requestJson<SandboxCacheInfo>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/sandbox-cache`,
    { method: "GET" },
    options,
  );
}

export async function fetchProjectVerifications(
  projectId: string,
  limit = 20,
  options: ApiRequestOptions = {},
): Promise<VerificationRunSummary[]> {
  return requestJson<VerificationRunSummary[]>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/verification?limit=${String(limit)}`,
    { method: "GET" },
    options,
  );
}

export async function triggerProjectVerification(
  projectId: string,
  payload: VerificationRunRequest = {},
  options: ApiRequestOptions = {},
): Promise<VerificationRunSummary> {
  return requestJson<VerificationRunSummary>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/verify`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    options,
  );
}

export async function fetchProjectRepairs(
  projectId: string,
  options: ApiRequestOptions = {},
): Promise<RepairPlanSummary[]> {
  return requestJson<RepairPlanSummary[]>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/repairs`,
    { method: "GET" },
    options,
  );
}

export async function fetchRepairDetail(
  repairId: string,
  options: ApiRequestOptions = {},
): Promise<RepairDetailResponse> {
  return requestJson<RepairDetailResponse>(
    `/api/v1/repairs/${encodeURIComponent(repairId)}`,
    { method: "GET" },
    options,
  );
}

export async function rebaseRepair(
  repairId: string,
  options: ApiRequestOptions = {},
): Promise<RebaseResultSummary> {
  return requestJson<RebaseResultSummary>(
    `/api/v1/repairs/${encodeURIComponent(repairId)}/rebase`,
    { method: "POST" },
    options,
  );
}

export async function approveRepair(
  repairId: string,
  patchSha256: string,
  versioningMode: VersioningMode | null = null,
  reason: string | null = null,
  options: ApiRequestOptions = {},
): Promise<RepairDetailResponse> {
  return requestJson<RepairDetailResponse>(
    `/api/v1/repairs/${encodeURIComponent(repairId)}/approve`,
    {
      method: "POST",
      body: JSON.stringify({
        patch_sha256: patchSha256,
        versioning_mode: versioningMode,
        reason,
      }),
    },
    options,
  );
}

export async function rejectRepair(
  repairId: string,
  reason: string | null = null,
  options: ApiRequestOptions = {},
): Promise<RepairDetailResponse> {
  return requestJson<RepairDetailResponse>(
    `/api/v1/repairs/${encodeURIComponent(repairId)}/reject`,
    {
      method: "POST",
      body: JSON.stringify({ reason }),
    },
    options,
  );
}

export async function rollbackRepair(
  repairId: string,
  reason: string | null = null,
  options: ApiRequestOptions = {},
): Promise<RepairDetailResponse> {
  return requestJson<RepairDetailResponse>(
    `/api/v1/repairs/${encodeURIComponent(repairId)}/rollback`,
    {
      method: "POST",
      body: JSON.stringify({ reason }),
    },
    options,
  );
}

export async function fetchProjectVersions(
  projectId: string,
  options: ApiRequestOptions = {},
): Promise<VersionRecordSummary[]> {
  return requestJson<VersionRecordSummary[]>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/versions`,
    { method: "GET" },
    options,
  );
}

export async function fetchProjectGitOverview(
  projectId: string,
  limit = 25,
  options: ApiRequestOptions = {},
): Promise<ProjectGitOverviewResponse> {
  return requestJson<ProjectGitOverviewResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/git/overview?limit=${String(limit)}`,
    { method: "GET" },
    options,
  );
}

export async function fetchProjectGitDiff(
  projectId: string,
  params: { commitSha?: string | null; filePath?: string | null } = {},
  options: ApiRequestOptions = {},
): Promise<GitDiffResponse> {
  const search = new URLSearchParams();
  if (params.commitSha) {
    search.set("commit_sha", params.commitSha);
  }
  if (params.filePath) {
    search.set("file_path", params.filePath);
  }
  const suffix = search.size > 0 ? `?${search.toString()}` : "";
  return requestJson<GitDiffResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/git/diff${suffix}`,
    { method: "GET" },
    options,
  );
}

export async function fetchIdeClients(options: ApiRequestOptions = {}): Promise<IdeClientInfo[]> {
  return requestJson<IdeClientInfo[]>(
    "/api/v1/integrations/ide-clients",
    { method: "GET" },
    options,
  );
}

export async function fetchIdeMcpConfig(
  projectId: string,
  clientId: IdeClientId,
  options: ApiRequestOptions = {},
): Promise<IdeConfigSnippetResponse> {
  return requestJson<IdeConfigSnippetResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/integrations/ide-config?client_id=${encodeURIComponent(clientId)}`,
    { method: "GET" },
    options,
  );
}

export async function fetchCommonIdeConfig(
  clientId: IdeClientId,
  projectId?: string | null,
  options: ApiRequestOptions = {},
): Promise<CommonIdeConfigResponse> {
  const sp = new URLSearchParams({ client_id: clientId });
  if (projectId) {
    sp.set("project_id", projectId);
  }
  return requestJson<CommonIdeConfigResponse>(
    `/api/v1/integrations/ide-config?${sp.toString()}`,
    { method: "GET" },
    options,
  );
}

export async function fetchMcpGatewayStatus(
  options: ApiRequestOptions = {},
): Promise<McpGatewayStatusResponse> {
  return requestJson<McpGatewayStatusResponse>(
    "/api/v1/integrations/mcp/status",
    { method: "GET" },
    options,
  );
}

export async function invokeMcpTool(
  payload: McpToolInvokeRequest,
  options: ApiRequestOptions = {},
): Promise<McpToolInvokeResponse> {
  return requestJson<McpToolInvokeResponse>(
    "/api/v1/integrations/mcp/invoke",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    options,
  );
}

export async function fetchOperationalMetrics(
  projectId?: string,
  options: ApiRequestOptions = {},
): Promise<OperationalMetricsSummary> {
  const qs = projectId ? `?project_id=${encodeURIComponent(projectId)}` : "";
  return requestJson<OperationalMetricsSummary>(
    `/api/v1/analytics/metrics${qs}`,
    { method: "GET" },
    options,
  );
}

export async function searchKnowledgeHistory(
  params: { query?: string; projectId?: string; limit?: number } = {},
  options: ApiRequestOptions = {},
): Promise<KnowledgeEntrySummary[]> {
  const sp = new URLSearchParams();
  if (params.query) sp.set("q", params.query);
  if (params.projectId) sp.set("project_id", params.projectId);
  if (params.limit !== undefined) sp.set("limit", String(params.limit));
  const suffix = sp.size > 0 ? `?${sp.toString()}` : "";
  return requestJson<KnowledgeEntrySummary[]>(
    `/api/v1/knowledge/search${suffix}`,
    { method: "GET" },
    options,
  );
}

export async function exportDiagnosticBundle(
  projectId?: string,
  options: ApiRequestOptions = {},
): Promise<DiagnosticBundleExportResponse> {
  const qs = projectId ? `?project_id=${encodeURIComponent(projectId)}` : "";
  return requestJson<DiagnosticBundleExportResponse>(
    `/api/v1/analytics/diagnostics/export${qs}`,
    { method: "POST" },
    options,
  );
}

export async function pruneProjectRetention(
  projectId: string,
  retentionDays?: number,
  options: ApiRequestOptions = {},
): Promise<RetentionPruneResponse> {
  return requestJson<RetentionPruneResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/retention/prune`,
    {
      method: "POST",
      body: JSON.stringify({ retention_days: retentionDays ?? null }),
    },
    options,
  );
}

export async function fetchAuditEvents(
  limit = 25,
  options: ApiRequestOptions = {},
): Promise<AuditEventSummary[]> {
  return requestJson<AuditEventSummary[]>(
    `/api/v1/audit?limit=${String(limit)}`,
    { method: "GET" },
    options,
  );
}
