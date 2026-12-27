/**
 * Shared API contracts aligned with packages/contracts/json-schema/*.json
 * and docs/architecture/API.md. Do not duplicate these types inside individual apps.
 */

export const ERROR_CODES = [
  "VALIDATION_ERROR",
  "NOT_FOUND",
  "PERMISSION_DENIED",
  "CONFLICT",
  "QUOTA_EXHAUSTED",
  "PROVIDER_UNAVAILABLE",
  "SANDBOX_DENIED",
  "EXECUTION_TIMEOUT",
  "VERIFICATION_INCOMPLETE",
  "INTERNAL_ERROR",
] as const;

export type ErrorCode = (typeof ERROR_CODES)[number];

export interface ErrorDetail {
  field?: string | null;
  reason: string;
  code?: string | null;
}

export interface ErrorResponse {
  code: ErrorCode;
  message: string;
  correlation_id: string;
  details: ErrorDetail[];
}

export type HealthStatus = "ok" | "degraded";

export interface HealthResponse {
  status: HealthStatus;
  service: string;
  version: string;
  environment: string;
  timestamp: string;
  ai_enabled: boolean;
  paid_providers_allowed: boolean;
}

export type ThemeMode = "dark" | "daylight" | "high-contrast";
export type SandboxBackendMode = "docker" | "local_worktree" | "static_only";

export interface AppPreferences {
  start_with_windows: boolean;
  minimize_to_tray: boolean;
  theme: ThemeMode;
  reduced_motion: boolean;
  default_log_retention_days: number;
  pause_sandbox_on_battery: boolean;
  battery_pause_threshold_pct: number;
  ai_enabled: boolean;
  sandbox_backend?: SandboxBackendMode;
  auto_start_docker?: boolean;
}

export type AppPreferencesUpdate = Partial<AppPreferences>;

export type ProjectStatus = "active" | "paused" | "archived";
export type StackPreset =
  | "auto"
  | "python-fastapi"
  | "node-react-vite"
  | "fullstack"
  | "docker-compose"
  | "custom";
export type ActivityMode = "process-aware" | "always-on" | "manual";
export type VerificationDepth = "failing-test" | "affected-module" | "full-suite";
export type MaxAutoRisk = "low" | "medium";
export type SandboxNetworkMode = "none" | "internal";
export type VersioningMode = "surgical-commit" | "repair-branch" | "snapshot-only";

export interface ProjectModes {
  monitoring_only: boolean;
  ai_diagnosis: boolean;
  fix_in_sandbox: boolean;
  allow_safe_restart: boolean;
}

export interface MonitorControls {
  watch_processes: boolean;
  process_patterns: string[];
  watch_ports: boolean;
  ports: number[];
  watch_logs: boolean;
  log_paths: string[];
  log_filter_regex: string | null;
  watch_http_health: boolean;
  health_urls: string[];
  health_interval_sec: number;
  watch_db_probe: boolean;
  watch_config_git_drift: boolean;
  watch_otlp: boolean;
  watch_resources: boolean;
  cpu_threshold_pct: number;
  ram_threshold_mb: number;
}

export interface ScheduleControls {
  activity_mode: ActivityMode;
  pause_on_battery: boolean;
  battery_threshold_pct: number;
  pause_on_high_ram: boolean;
  ram_pause_threshold_pct: number;
  anti_flap_failures: number;
  anti_flap_window_sec: number;
  quiet_hours_enabled: boolean;
}

export interface SandboxControls {
  allowed_commands: string[];
  verification_depth: VerificationDepth;
  strict_verification_gate: boolean;
  max_files_changed: number;
  max_lines_changed: number;
  max_auto_risk: MaxAutoRisk;
  network_mode: SandboxNetworkMode;
  auto_rebase_pending: boolean;
}

export interface AiPolicyControls {
  free_ai_enabled: boolean;
  deterministic_first: boolean;
  daily_quota_cap: number;
  cooldown_minutes: number;
  max_log_lines: number;
  redaction_patterns: string[];
  outbound_consent_granted: boolean;
}

export interface VersioningControls {
  versioning_mode: VersioningMode;
  commit_prefix: string;
  stabilization_minutes: number;
  auto_rollback_if_safe: boolean;
}

export interface McpScopes {
  health: boolean;
  incidents: boolean;
  evidence: boolean;
  diagnosis: boolean;
  pending_diffs: boolean;
}

export interface McpControls {
  mcp_enabled: boolean;
  scopes: McpScopes;
}

export interface RetentionControls {
  retention_days: number;
  max_disk_mb: number;
}

export interface ProjectControls {
  project_id: string;
  modes: ProjectModes;
  monitors: MonitorControls;
  schedule: ScheduleControls;
  sandbox: SandboxControls;
  ai_policy: AiPolicyControls;
  versioning: VersioningControls;
  mcp: McpControls;
  retention: RetentionControls;
  updated_at: string;
}

export type ProjectControlsUpdate = Partial<{
  modes: ProjectModes;
  monitors: MonitorControls;
  schedule: ScheduleControls;
  sandbox: SandboxControls;
  ai_policy: AiPolicyControls;
  versioning: VersioningControls;
  mcp: McpControls;
  retention: RetentionControls;
}>;

export interface GitSummary {
  is_git_repo: boolean;
  branch: string | null;
  commit: string | null;
  is_dirty: boolean;
  changed_files: string[];
}

export interface ProjectDiscoverySummary {
  languages: string[];
  manifests: string[];
  suggested_commands: string[];
  discovered_ports?: number[];
  detected_log_paths: string[];
  has_virtualenv: boolean;
  has_node_modules: boolean;
  git: GitSummary;
  fingerprint_sha256: string;
}

export interface ProjectCreateRequest {
  root_path: string;
  name?: string | null;
  stack_preset?: StackPreset;
}

export interface ProjectUpdateRequest {
  name?: string | null;
  status?: ProjectStatus | null;
  stack_preset?: StackPreset | null;
  ignored_paths?: string[] | null;
  protected_core_files?: string[] | null;
}

export interface ProjectSummary {
  id: string;
  name: string;
  root_path: string;
  status: ProjectStatus;
  stack_preset: StackPreset;
  ignored_paths: string[];
  protected_core_files: string[];
  discovery: ProjectDiscoverySummary;
  modes: ProjectModes;
  mcp_enabled: boolean;
  enabled_monitor_count: number;
  last_discovered_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface CommonDashboardSummary {
  total_projects: number;
  active_projects: number;
  paused_projects: number;
  sandbox_enabled_projects: number;
  mcp_enabled_projects: number;
  projects: ProjectSummary[];
}

export interface ProjectDashboardSummary {
  project: ProjectSummary;
  controls: ProjectControls;
  latest_snapshot_id: string | null;
  latest_snapshot_at: string | null;
}

export type ResourceStatus = "healthy" | "degraded" | "sleeping" | "stale" | "error";
export type ObservationSeverity = "info" | "warning" | "error" | "critical";

export interface HostResourceBudget {
  cpu_percent: number;
  ram_percent: number;
  ram_available_mb: number;
  battery_percent: number | null;
  power_plugged: boolean | null;
  guardian_rss_mb: number;
  sandbox_paused: boolean;
  pause_reason: string | null;
  hardware_profile?: "standard" | "low_power";
  physical_cores?: number;
  free_disk_gb?: number;
  low_disk_warning?: string | null;
}

export interface MonitoredResourceSummary {
  id: string;
  project_id: string;
  resource_type: string;
  target: string;
  status: ResourceStatus;
  last_checked_at: string;
  details: Record<string, unknown>;
}

export interface ObservationSummary {
  id: string;
  project_id: string;
  collector: string;
  severity: ObservationSeverity;
  signal_key: string;
  summary: string;
  metrics: Record<string, unknown>;
  observed_at: string;
}

export interface MonitoringCheckResponse {
  project_id: string;
  slept: boolean;
  sleep_reason: string | null;
  recommended_interval_sec: number;
  resources: MonitoredResourceSummary[];
  observations: ObservationSummary[];
}

export interface OtlpSpanSummary {
  trace_id: string;
  span_id: string;
  parent_span_id: string | null;
  service_name: string;
  span_name: string;
  severity: ObservationSeverity;
  duration_ms: number;
  offset_ms: number;
  status: string;
  summary: string;
  observed_at: string;
  attributes: Record<string, unknown>;
}

export interface OtlpTraceSummary {
  trace_id: string;
  service_name: string;
  root_span: string;
  total_duration_ms: number;
  has_error: boolean;
  started_at: string;
  spans: OtlpSpanSummary[];
}

export type IncidentStatus =
  | "detected"
  | "triaged"
  | "investigating"
  | "diagnosed"
  | "remediation_planned"
  | "verifying_candidate"
  | "awaiting_approval"
  | "applying"
  | "monitoring_recovery"
  | "resolved"
  | "rejected"
  | "suppressed"
  | "paused"
  | "escalated"
  | "failed"
  | "rolled_back";

export type IncidentSeverity = "low" | "medium" | "high" | "critical";

export interface EvidenceItemSummary {
  id: string;
  project_id: string;
  source_type: string;
  origin: string;
  observed_at: string;
  redacted: boolean;
  integrity_sha256: string;
  content_text: string;
  metadata: Record<string, unknown>;
}

export interface IncidentSummary {
  id: string;
  project_id: string;
  fingerprint: string;
  title: string;
  status: IncidentStatus;
  severity: IncidentSeverity;
  occurrence_count: number;
  first_seen_at: string;
  last_seen_at: string;
  resolved_at: string | null;
}

export interface IncidentDetailResponse {
  incident: IncidentSummary;
  evidence: EvidenceItemSummary[];
}

export interface GuardianSelfHealth {
  status: "healthy" | "degraded";
  database_ok: boolean;
  active_projects: number;
  open_incidents: number;
  data_dir_mb: number;
  guardian_rss_mb: number;
  alerts: string[];
}

export type DiagnosisSource = "deterministic" | "ai";

export interface HypothesisItem {
  title: string;
  rationale: string;
  likelihood: "low" | "medium" | "high";
  evidence_refs: string[];
}

export interface ReproductionPlan {
  reproducible: boolean;
  mode: "dry-run-plan" | "sandbox-ready";
  command: string | null;
  rationale: string;
  blocked_reason: string | null;
}

export interface DiagnosisSummary {
  id: string;
  incident_id: string;
  project_id: string;
  source: DiagnosisSource;
  signature_id: string;
  what_broke: string;
  why: string;
  next_step: string;
  confidence: number;
  is_uncertain: boolean;
  missing_evidence: string[];
  supporting_evidence_refs: string[];
  contradicting_evidence_refs: string[];
  hypotheses: HypothesisItem[];
  reproduction_plan: ReproductionPlan;
  created_at: string;
}

export interface IncidentAnalyzeRequest {
  force_refresh?: boolean;
}

export interface IncidentTimelineResponse {
  incident: IncidentSummary;
  observed_facts: EvidenceItemSummary[];
  diagnoses: DiagnosisSummary[];
}

export type ProviderName = "gemini" | "groq" | "openrouter" | "cloudflare";
export type AgentRole = "triage" | "diagnosis" | "repair" | "verification";
export type AgentTopology = "four_role_sequential" | "single_agent_baseline";

export interface ProviderStatusItem {
  provider: ProviderName;
  model_id: string;
  tier: string;
  has_credential: boolean;
  billing_verified_zero: boolean;
  eligible: boolean;
  reason: string;
}

export interface ProvidersStatusResponse {
  ai_enabled: boolean;
  paid_providers_allowed: boolean;
  providers: ProviderStatusItem[];
}

export interface ProviderHarnessTestResponse {
  provider: ProviderName;
  model_id: string;
  ok: boolean;
  latency_ms: number;
  message: string;
  billing_verified_zero: boolean;
}

export interface ProviderKeyUpdateRequest {
  provider: ProviderName;
  api_key: string;
}

export interface ProviderUsageSummary {
  id: string;
  project_id: string;
  incident_id: string | null;
  provider_name: ProviderName;
  model_id: string;
  outcome: string;
  prompt_tokens?: number;
  completion_tokens?: number;
  billing_verified_zero: boolean;
  latency_ms: number;
  created_at: string;
}

export interface AgentRoleOutput {
  task_id: string;
  incident_id: string;
  role: AgentRole;
  summary: string;
  claims: string[];
  evidence_refs: string[];
  alternatives: string[];
  confidence: number;
  recommended_next_step: string;
  limitations: string[];
  proposed_diff?: string | null;
  risk_hint?: RiskClass | null;
  target_files?: string[];
}

export interface OrchestrationRunSummary {
  id: string;
  incident_id: string;
  project_id: string;
  topology: AgentTopology;
  status: "completed" | "queued" | "failed";
  provider_name: ProviderName | null;
  model_id: string | null;
  roles_executed: number;
  steps: AgentRoleOutput[];
  diagnosis_id: string | null;
  queued_reason: string | null;
  latency_ms: number;
  created_at: string;
  generated_repair_id?: string | null;
  generated_repair_status?: string | null;
  generated_repair_error?: string | null;
}

export interface OrchestrateIncidentRequest {
  topology?: AgentTopology;
  bypass_deterministic?: boolean;
  auto_create_repair?: boolean;
}

export type VerificationStatus =
  | "passed"
  | "failed"
  | "incomplete"
  | "timed_out"
  | "denied"
  | "paused";

export interface SkippedTestRecord {
  name: string;
  reason: string;
}

export interface SandboxCacheInfo {
  cache_id: string;
  project_id: string;
  stack_preset: StackPreset;
  lockfile_hash: string;
  image_tag: string;
  cache_hit: boolean;
  base_image: string;
}

export interface DockerEnvironmentStatus {
  docker_cli_found: boolean;
  docker_binary_path: string | null;
  docker_version: string | null;
  daemon_running: boolean;
  server_version: string | null;
  daemon_error: string | null;
  internal_network_ready: boolean;
  ready_for_containers: boolean;
  remediation_hint: string | null;
}

export interface SandboxPrepareResponse {
  cache: SandboxCacheInfo;
  docker_status: DockerEnvironmentStatus;
  image_built_on_daemon: boolean;
  network_prepared: boolean;
  build_log_excerpt: string;
}

export interface VerificationRunRequest {
  command?: string | null;
  incident_id?: string | null;
  verification_depth?: VerificationDepth | null;
  candidate_diff?: string | null;
}

export interface VerificationRunSummary {
  id: string;
  project_id: string;
  incident_id: string | null;
  command: string;
  verification_depth: VerificationDepth;
  sandbox_cache_id: string;
  network_mode: SandboxNetworkMode;
  status: VerificationStatus;
  exit_code: number | null;
  passed_count: number;
  failed_count: number;
  skipped_tests: SkippedTestRecord[];
  duration_ms: number;
  patch_sha256: string | null;
  stdout_excerpt: string;
  stderr_excerpt: string;
  environment: Record<string, unknown>;
  created_at: string;
}

export type RiskClass = "low" | "medium" | "high" | "unknown";

export type RepairStatus =
  | "planned"
  | "verifying_candidate"
  | "awaiting_approval"
  | "recommend_only"
  | "rebased"
  | "rebase_conflict"
  | "approved"
  | "applied"
  | "rejected"
  | "rolled_back"
  | "failed";

export interface PatchArtifactSummary {
  id: string;
  repair_id: string;
  patch_sha256: string;
  diff_text: string;
  affected_files: string[];
  rebase_count: number;
  parent_patch_sha256: string | null;
  created_at: string;
}

export interface RepairPlanSummary {
  id: string;
  project_id: string;
  incident_id: string;
  diagnosis_id: string | null;
  status: RepairStatus;
  risk_class: RiskClass;
  rationale: string;
  evidence_refs: string[];
  affected_files: string[];
  files_changed: number;
  lines_changed: number;
  baseline_fingerprint_sha256: string;
  latest_verification_run_id: string | null;
  rollback_plan: string;
  created_at: string;
  updated_at: string;
}

export interface ApprovalRecordSummary {
  id: string;
  repair_id: string;
  project_id: string;
  patch_sha256: string;
  baseline_fingerprint_sha256: string;
  verification_run_id: string | null;
  versioning_mode: VersioningMode;
  decision: "approved" | "rejected";
  actor: string;
  reason: string | null;
  created_at: string;
}

export interface RecoveryPointSummary {
  id: string;
  repair_id: string;
  project_id: string;
  pre_apply_git_commit: string | null;
  pre_apply_git_branch: string | null;
  status: "ready" | "restored" | "superseded";
  created_at: string;
}

export interface VersionRecordSummary {
  id: string;
  project_id: string;
  repair_id: string;
  approval_id: string;
  recovery_point_id: string;
  versioning_mode: VersioningMode;
  git_commit_sha: string | null;
  git_branch: string | null;
  git_tag: string | null;
  pushed_to_remote: boolean;
  created_at: string;
}

export interface CreateRepairPackageRequest {
  incident_id: string;
  diagnosis_id?: string | null;
  rationale: string;
  risk_class?: RiskClass;
  diff_text: string;
  evidence_refs?: string[];
  run_sandbox_verification?: boolean;
}

export interface ApproveRepairRequest {
  patch_sha256: string;
  versioning_mode?: VersioningMode | null;
  reason?: string | null;
}

export interface RepairDetailResponse {
  repair: RepairPlanSummary;
  latest_patch: PatchArtifactSummary | null;
  verification_run: VerificationRunSummary | null;
  approvals: ApprovalRecordSummary[];
  recovery_points: RecoveryPointSummary[];
}

export interface RebaseResultSummary {
  rebased: boolean;
  conflict: boolean;
  new_patch_sha256: string | null;
  verification_status: string | null;
  message: string;
}

export type IdeClientId = "vscode" | "cursor" | "antigravity" | "claude-code" | "opencode";
export type McpToolScope = "health" | "incidents" | "evidence" | "diagnosis" | "pending_diffs";

export interface IdeClientInfo {
  client_id: IdeClientId;
  display_name: string;
  transport: string;
  config_path_hint: string;
  supported: boolean;
}

export interface McpToolInvokeRequest {
  project_id: string;
  tool_name: string;
  arguments?: Record<string, unknown>;
  client_id?: string;
}

export interface McpToolInvokeResponse {
  tool_name: string;
  project_id: string;
  scope_used: McpToolScope;
  data: Record<string, unknown>;
}

export interface IdeConfigSnippetResponse {
  project_id: string;
  client_id: IdeClientId;
  display_name: string;
  config_path_hint: string;
  mcp_enabled_for_project: boolean;
  enabled_scopes: McpToolScope[];
  config_json: string;
}

export interface McpProjectStatusItem {
  project_id: string;
  project_name: string;
  root_path: string;
  mcp_enabled: boolean;
  enabled_scopes: McpToolScope[];
}

export interface McpToolInfo {
  name: string;
  scope: McpToolScope;
  description: string;
}

export interface CommonIdeConfigResponse {
  scope_mode: "common" | "project";
  project_id: string | null;
  client_id: IdeClientId;
  display_name: string;
  transport: string;
  config_path_hint: string;
  config_json: string;
  opted_in_project_count: number;
  total_project_count: number;
  projects: McpProjectStatusItem[];
}

export interface McpGatewayStatusResponse {
  gateway_ready: boolean;
  transport: string;
  readonly_tools: McpToolInfo[];
  projects: McpProjectStatusItem[];
  clients: IdeClientInfo[];
  opted_in_project_count: number;
  total_project_count: number;
}

export interface SignatureCountItem {
  signature_id: string;
  count: number;
}

export interface KnowledgeEntrySummary {
  incident_id: string;
  project_id: string;
  fingerprint: string;
  title: string;
  signature_id: string | null;
  resolution_summary: string | null;
  status: IncidentStatus;
  occurrence_count: number;
  verified_repair_id: string | null;
  last_seen_at: string;
  resolved_at: string | null;
}

export interface OperationalMetricsSummary {
  scope: "global" | "project";
  project_id: string | null;
  total_incidents: number;
  resolved_incidents: number;
  open_incidents: number;
  total_repairs: number;
  applied_repairs: number;
  rolled_back_repairs: number;
  rejected_repairs: number;
  patch_acceptance_rate: number;
  verification_runs_total: number;
  verification_runs_passed: number;
  verification_pass_rate: number;
  ai_calls_succeeded: number;
  ai_calls_blocked_or_queued: number;
  billing_verified_zero: boolean;
  top_recurring_signatures: SignatureCountItem[];
}

export interface DiagnosticBundleExportResponse {
  bundle_id: string;
  project_id: string | null;
  bundle_path: string;
  files_included: string[];
  total_bytes: number;
  secrets_redacted: boolean;
  created_at: string;
}

export interface RetentionPruneResponse {
  project_id: string;
  deleted_observations: number;
  deleted_resolved_incidents: number;
  deleted_verification_runs: number;
  cutoff_iso: string;
}

export interface AuditEventSummary {
  id: number;
  timestamp: string;
  actor: string;
  action: string;
  resource: string;
  result: string;
  correlation_id: string;
  details: Record<string, unknown>;
}

export type GitFileChangeStatus =
  | "modified"
  | "added"
  | "deleted"
  | "renamed"
  | "copied"
  | "untracked"
  | "conflicted"
  | "typechange";

export interface GitChangedFileItem {
  path: string;
  status: GitFileChangeStatus;
  previous_path?: string | null;
  staged: boolean;
  unstaged: boolean;
  additions: number;
  deletions: number;
}

export interface GitBranchItem {
  name: string;
  commit_sha: string;
  is_current: boolean;
}

export interface GitCommitItem {
  sha: string;
  short_sha: string;
  author_name: string;
  authored_at: string;
  subject: string;
  refs: string[];
  is_guardian_commit: boolean;
  files_changed: number;
  insertions: number;
  deletions: number;
  files: GitChangedFileItem[];
}

export interface ProjectGitOverviewResponse {
  project_id: string;
  is_git_repo: boolean;
  branch: string | null;
  head_commit: string | null;
  is_dirty: boolean;
  changed_files: GitChangedFileItem[];
  commits: GitCommitItem[];
  branches: GitBranchItem[];
  tags: string[];
  guardian_versions: VersionRecordSummary[];
}

export interface GitDiffResponse {
  target: string;
  file_path: string | null;
  diff_text: string;
  truncated: boolean;
}
