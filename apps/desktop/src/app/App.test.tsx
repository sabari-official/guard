import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";

const SAMPLE_PROJECT = {
  id: "proj-1",
  name: "demo-app",
  root_path: "D:/Projects/demo-app",
  status: "active",
  stack_preset: "python-fastapi",
  ignored_paths: ["node_modules/**", ".venv/**"],
  protected_core_files: [".env*"],
  discovery: {
    languages: ["python"],
    manifests: ["pyproject.toml"],
    suggested_commands: ["pytest"],
    detected_log_paths: [],
    has_virtualenv: true,
    has_node_modules: false,
    git: {
      is_git_repo: true,
      branch: "main",
      commit: "abc123",
      is_dirty: false,
      changed_files: [],
    },
    fingerprint_sha256: "a".repeat(64),
  },
  modes: {
    monitoring_only: true,
    ai_diagnosis: false,
    fix_in_sandbox: false,
    allow_safe_restart: false,
  },
  mcp_enabled: false,
  enabled_monitor_count: 3,
  last_discovered_at: "2026-12-12T00:00:00Z",
  created_at: "2026-12-12T00:00:00Z",
  updated_at: "2026-12-12T00:00:00Z",
};

const SAMPLE_CONTROLS = {
  project_id: "proj-1",
  modes: {
    monitoring_only: true,
    ai_diagnosis: false,
    fix_in_sandbox: false,
    allow_safe_restart: false,
  },
  monitors: {
    watch_processes: true,
    process_patterns: [],
    watch_ports: false,
    ports: [],
    watch_logs: false,
    log_paths: [],
    log_filter_regex: null,
    watch_http_health: false,
    health_urls: [],
    health_interval_sec: 30,
    watch_db_probe: false,
    watch_config_git_drift: true,
    watch_otlp: false,
    watch_resources: true,
    cpu_threshold_pct: 85,
    ram_threshold_mb: 2048,
  },
  schedule: {
    activity_mode: "process-aware",
    pause_on_battery: true,
    battery_threshold_pct: 25,
    pause_on_high_ram: true,
    ram_pause_threshold_pct: 80,
    anti_flap_failures: 2,
    anti_flap_window_sec: 30,
    quiet_hours_enabled: false,
  },
  sandbox: {
    allowed_commands: ["pytest"],
    verification_depth: "affected-module",
    strict_verification_gate: true,
    max_files_changed: 5,
    max_lines_changed: 150,
    max_auto_risk: "medium",
    network_mode: "none",
    auto_rebase_pending: true,
  },
  ai_policy: {
    free_ai_enabled: false,
    deterministic_first: true,
    daily_quota_cap: 20,
    cooldown_minutes: 10,
    max_log_lines: 100,
    redaction_patterns: [],
    outbound_consent_granted: false,
  },
  versioning: {
    versioning_mode: "surgical-commit",
    commit_prefix: "fix(guardian):",
    stabilization_minutes: 5,
    auto_rollback_if_safe: true,
  },
  mcp: {
    mcp_enabled: false,
    scopes: {
      health: true,
      incidents: true,
      evidence: true,
      diagnosis: true,
      pending_diffs: false,
    },
  },
  retention: {
    retention_days: 14,
    max_disk_mb: 500,
  },
  updated_at: "2026-12-12T00:00:00Z",
};

describe("App", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    delete (window as unknown as Record<string, unknown>)["__TAURI_INTERNALS__"];
  });

  it("renders backend health state when available", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            status: "ok",
            service: "Guard",
            version: "0.1.0",
            environment: "test",
            timestamp: "2026-12-12T00:00:00Z",
            ai_enabled: false,
            paid_providers_allowed: false,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    render(<App />);
    expect(await screen.findByText(/Live · OK/)).toBeInTheDocument();
    expect(screen.getByText("AI: Off")).toBeInTheDocument();
    expect(screen.getByText("Free Tier Only")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Maximize window" })).not.toBeInTheDocument();
  });

  it("renders Guard Dashboard views, opens Project Workspace, and updates controls", async () => {
    (window as unknown as Record<string, unknown>)["__TAURI_INTERNALS__"] = {
      invoke: vi.fn((cmd: string) => {
        if (cmd === "get_backend_connection") {
          return Promise.resolve({
            base_url: "http://127.0.0.1:9123",
            auth_token: "test-token",
            port: 9123,
            pid: 4321,
          });
        }
        if (cmd === "get_sidecar_status") {
          return Promise.resolve({
            running: true,
            port: 9123,
            pid: 4321,
            restart_count: 0,
          });
        }
        return Promise.resolve(null);
      }),
    };

    let fixInSandbox = false;
    let monitoringOnly = true;
    let currentPrefs = {
      start_with_windows: false,
      minimize_to_tray: true,
      theme: "dark" as "dark" | "high-contrast",
      reduced_motion: false,
      default_log_retention_days: 14,
      pause_sandbox_on_battery: true,
      battery_pause_threshold_pct: 25,
      ai_enabled: false,
    };

    const mockFetch = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url =
        typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;

      if (url.endsWith("/api/v1/health")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              status: "ok",
              service: "Guard",
              version: "0.1.0",
              environment: "test",
              timestamp: "2026-12-12T00:00:00Z",
              ai_enabled: currentPrefs.ai_enabled,
              paid_providers_allowed: false,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/monitoring/host-budget")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              cpu_percent: 12.5,
              ram_percent: 48.0,
              ram_available_mb: 8192,
              battery_percent: 85,
              power_plugged: true,
              guardian_rss_mb: 42.1,
              sandbox_paused: false,
              pause_reason: null,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/guardian/self-health")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              status: "healthy",
              database_ok: true,
              active_projects: 1,
              open_incidents: 1,
              data_dir_mb: 1.25,
              guardian_rss_mb: 42.1,
              alerts: [],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/incidents/inc-1/transition") && init?.method === "POST") {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: "inc-1",
              project_id: "proj-1",
              fingerprint: "abc123def456",
              title: "Log error in logs/app.log",
              status: "triaged",
              severity: "medium",
              occurrence_count: 2,
              first_seen_at: "2026-12-12T00:00:00Z",
              last_seen_at: "2026-12-12T00:05:00Z",
              resolved_at: null,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/incidents/inc-1/analyze") && init?.method === "POST") {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: "diag-1",
              incident_id: "inc-1",
              project_id: "proj-1",
              source: "deterministic",
              signature_id: "PORT_CONFLICT",
              what_broke: "Local port failed to bind.",
              why: "Another process owns port 8000.",
              next_step: "Stop stale server and run Check Now.",
              confidence: 0.9,
              is_uncertain: false,
              missing_evidence: [],
              supporting_evidence_refs: ["ev-1"],
              contradicting_evidence_refs: [],
              hypotheses: [
                {
                  title: "TCP port collision",
                  rationale: "Matched EADDRINUSE in evidence.",
                  likelihood: "high",
                  evidence_refs: ["ev-1"],
                },
              ],
              reproduction_plan: {
                reproducible: false,
                mode: "dry-run-plan",
                command: "pytest -q",
                rationale: "Read-only plan.",
                blocked_reason: "Monitoring Only is enabled.",
              },
              created_at: "2026-12-12T00:05:00Z",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/incidents/inc-1/timeline")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              incident: {
                id: "inc-1",
                project_id: "proj-1",
                fingerprint: "abc123def456",
                title: "Log error in logs/app.log",
                status: "diagnosed",
                severity: "medium",
                occurrence_count: 2,
                first_seen_at: "2026-12-12T00:00:00Z",
                last_seen_at: "2026-12-12T00:05:00Z",
                resolved_at: null,
              },
              observed_facts: [
                {
                  id: "ev-1",
                  project_id: "proj-1",
                  source_type: "log",
                  origin: "logs/app.log",
                  observed_at: "2026-12-12T00:05:00Z",
                  redacted: true,
                  integrity_sha256: "a".repeat(64),
                  content_text: "ERROR token=[REDACTED]",
                  metadata: {},
                },
              ],
              diagnoses: [
                {
                  id: "diag-1",
                  incident_id: "inc-1",
                  project_id: "proj-1",
                  source: "deterministic",
                  signature_id: "PORT_CONFLICT",
                  what_broke: "Local port failed to bind.",
                  why: "Another process owns port 8000.",
                  next_step: "Stop stale server and run Check Now.",
                  confidence: 0.9,
                  is_uncertain: false,
                  missing_evidence: [],
                  supporting_evidence_refs: ["ev-1"],
                  contradicting_evidence_refs: [],
                  hypotheses: [
                    {
                      title: "TCP port collision",
                      rationale: "Matched EADDRINUSE in evidence.",
                      likelihood: "high",
                      evidence_refs: ["ev-1"],
                    },
                  ],
                  reproduction_plan: {
                    reproducible: false,
                    mode: "dry-run-plan",
                    command: "pytest -q",
                    rationale: "Read-only plan.",
                    blocked_reason: "Monitoring Only is enabled.",
                  },
                  created_at: "2026-12-12T00:05:00Z",
                },
              ],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/incidents/inc-1")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              incident: {
                id: "inc-1",
                project_id: "proj-1",
                fingerprint: "abc123def456",
                title: "Log error in logs/app.log",
                status: "detected",
                severity: "medium",
                occurrence_count: 2,
                first_seen_at: "2026-12-12T00:00:00Z",
                last_seen_at: "2026-12-12T00:05:00Z",
                resolved_at: null,
              },
              evidence: [
                {
                  id: "ev-1",
                  project_id: "proj-1",
                  source_type: "log",
                  origin: "logs/app.log",
                  observed_at: "2026-12-12T00:05:00Z",
                  redacted: true,
                  integrity_sha256: "a".repeat(64),
                  content_text: "ERROR token=[REDACTED]",
                  metadata: {},
                },
              ],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.includes("/api/v1/incidents")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                id: "inc-1",
                project_id: "proj-1",
                fingerprint: "abc123def456",
                title: "Log error in logs/app.log",
                status: "detected",
                severity: "medium",
                occurrence_count: 2,
                first_seen_at: "2026-12-12T00:00:00Z",
                last_seen_at: "2026-12-12T00:05:00Z",
                resolved_at: null,
              },
            ]),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/projects/proj-1/monitoring/resources")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                id: "res-1",
                project_id: "proj-1",
                resource_type: "process",
                target: "configured-processes",
                status: "healthy",
                last_checked_at: "2026-12-12T00:00:00Z",
                details: {},
              },
            ]),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.includes("/api/v1/projects/proj-1/monitoring/observations")) {
        return Promise.resolve(new Response(JSON.stringify([]), { status: 200 }));
      }

      if (url.includes("/api/v1/projects/proj-1/monitoring/check")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              project_id: "proj-1",
              slept: false,
              sleep_reason: null,
              recommended_interval_sec: 30,
              resources: [],
              observations: [],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/dashboard/summary")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              total_projects: 1,
              active_projects: 1,
              paused_projects: 0,
              sandbox_enabled_projects: fixInSandbox ? 1 : 0,
              mcp_enabled_projects: 0,
              projects: [
                {
                  ...SAMPLE_PROJECT,
                  modes: {
                    ...SAMPLE_PROJECT.modes,
                    monitoring_only: monitoringOnly,
                    fix_in_sandbox: fixInSandbox,
                  },
                },
              ],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/projects/proj-1/controls") && init?.method === "PATCH") {
        let patchedPolicy = SAMPLE_CONTROLS.ai_policy;
        if (typeof init.body === "string") {
          const parsed = JSON.parse(init.body) as {
            modes?: Partial<typeof SAMPLE_CONTROLS.modes>;
            ai_policy?: typeof SAMPLE_CONTROLS.ai_policy;
          };
          if (parsed.modes) {
            if (typeof parsed.modes.monitoring_only === "boolean") {
              monitoringOnly = parsed.modes.monitoring_only;
            }
            if (typeof parsed.modes.fix_in_sandbox === "boolean") {
              fixInSandbox = parsed.modes.fix_in_sandbox;
            }
          }
          if (parsed.ai_policy) {
            patchedPolicy = { ...SAMPLE_CONTROLS.ai_policy, ...parsed.ai_policy };
          }
        }
        return Promise.resolve(
          new Response(
            JSON.stringify({
              ...SAMPLE_CONTROLS,
              modes: {
                ...SAMPLE_CONTROLS.modes,
                monitoring_only: monitoringOnly,
                fix_in_sandbox: fixInSandbox,
              },
              ai_policy: patchedPolicy,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/providers/status")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              ai_enabled: currentPrefs.ai_enabled,
              paid_providers_allowed: false,
              providers: [
                {
                  provider: "gemini",
                  model_id: "gemini-3.5-flash-lite",
                  tier: "free-tier",
                  has_credential: true,
                  billing_verified_zero: true,
                  eligible: currentPrefs.ai_enabled,
                  reason: "Verified ₹0 free-tier route ready.",
                },
              ],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.includes("/api/v1/providers/usage")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                id: "usage-1",
                project_id: "proj-1",
                incident_id: "inc-1",
                provider_name: "gemini",
                model_id: "gemini-3.5-flash-lite",
                outcome: "succeeded",
                prompt_tokens: 240,
                completion_tokens: 110,
                billing_verified_zero: true,
                latency_ms: 19,
                created_at: "2026-12-12T00:05:00Z",
              },
            ]),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/providers/gemini/test") && init?.method === "POST") {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              provider: "gemini",
              model_id: "gemini-3.5-flash-lite",
              ok: true,
              latency_ms: 19,
              message: "Connected to gemini-3.5-flash-lite in 19 ms (₹0 verified).",
              billing_verified_zero: true,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/sandbox/docker/status")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              docker_cli_found: true,
              docker_binary_path: "D:/Docker/docker.EXE",
              docker_version: "Docker version 29.9.3",
              daemon_running: true,
              server_version: "29.9.3",
              daemon_error: null,
              internal_network_ready: true,
              ready_for_containers: true,
              remediation_hint: null,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/projects/proj-1/sandbox/prepare") && init?.method === "POST") {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              cache: {
                cache_id: "sbx-proj-1-abc123",
                project_id: "proj-1",
                stack_preset: "python-fastapi",
                lockfile_hash: "a".repeat(64),
                image_tag: "guardian-sandbox/proj-1:aaaaaaaaaaaa",
                cache_hit: true,
                base_image: "python:3.11-slim",
              },
              docker_status: {
                docker_cli_found: true,
                docker_binary_path: "D:/Docker/docker.EXE",
                docker_version: "Docker version 29.9.3",
                daemon_running: true,
                server_version: "29.9.3",
                daemon_error: null,
                internal_network_ready: true,
                ready_for_containers: true,
                remediation_hint: null,
              },
              image_built_on_daemon: true,
              network_prepared: true,
              build_log_excerpt: "Warm Docker image already available",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/projects/proj-1/sandbox/harness-test") && init?.method === "POST") {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: "ver-smoke",
              project_id: "proj-1",
              incident_id: null,
              command: "python -c print",
              verification_depth: "failing-test",
              sandbox_cache_id: "sbx-proj-1-abc123",
              network_mode: "none",
              status: "passed",
              exit_code: 0,
              passed_count: 1,
              failed_count: 0,
              skipped_tests: [],
              duration_ms: 42,
              patch_sha256: null,
              stdout_excerpt: "guardian-sandbox-smoke-ok",
              stderr_excerpt: "",
              environment: { smoke_harness: true },
              created_at: "2026-12-12T00:05:00Z",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/projects/proj-1/sandbox-cache")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              cache_id: "sbx-proj-1-abc123",
              project_id: "proj-1",
              stack_preset: "python-fastapi",
              lockfile_hash: "a".repeat(64),
              image_tag: "guardian-sandbox/proj-1:aaaaaaaaaaaa",
              cache_hit: true,
              base_image: "python:3.11-slim",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.includes("/api/v1/projects/proj-1/verification")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                id: "ver-1",
                project_id: "proj-1",
                incident_id: null,
                command: "pytest -q",
                verification_depth: "affected-module",
                sandbox_cache_id: "sbx-proj-1-abc123",
                network_mode: "none",
                status: "passed",
                exit_code: 0,
                passed_count: 4,
                failed_count: 0,
                skipped_tests: [],
                duration_ms: 145,
                patch_sha256: null,
                stdout_excerpt: "4 passed in 0.14s",
                stderr_excerpt: "",
                environment: { cache_hit: true },
                created_at: "2026-12-12T00:05:00Z",
              },
            ]),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/projects/proj-1/repairs")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                id: "rep-1",
                project_id: "proj-1",
                incident_id: "inc-1",
                diagnosis_id: "diag-1",
                status: "awaiting_approval",
                risk_class: "low",
                rationale: "Fix compute return value",
                evidence_refs: ["ev-1"],
                affected_files: ["calc.py"],
                files_changed: 1,
                lines_changed: 2,
                baseline_fingerprint_sha256: "f".repeat(64),
                latest_verification_run_id: "ver-1",
                rollback_plan: "Pre-apply snapshot + surgical-commit",
                created_at: "2026-12-12T00:05:00Z",
                updated_at: "2026-12-12T00:05:00Z",
              },
            ]),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/repairs/rep-1")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              repair: {
                id: "rep-1",
                project_id: "proj-1",
                incident_id: "inc-1",
                diagnosis_id: "diag-1",
                status: "awaiting_approval",
                risk_class: "low",
                rationale: "Fix compute return value",
                evidence_refs: ["ev-1"],
                affected_files: ["calc.py"],
                files_changed: 1,
                lines_changed: 2,
                baseline_fingerprint_sha256: "f".repeat(64),
                latest_verification_run_id: "ver-1",
                rollback_plan: "Pre-apply snapshot + surgical-commit",
                created_at: "2026-12-12T00:05:00Z",
                updated_at: "2026-12-12T00:05:00Z",
              },
              latest_patch: {
                id: "pat-1",
                repair_id: "rep-1",
                patch_sha256: "b".repeat(64),
                diff_text: "--- a/calc.py\n+++ b/calc.py\n@@ -1 +1 @@\n-41\n+42\n",
                affected_files: ["calc.py"],
                rebase_count: 0,
                parent_patch_sha256: null,
                created_at: "2026-12-12T00:05:00Z",
              },
              verification_run: null,
              approvals: [],
              recovery_points: [],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/projects/proj-1/versions")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                id: "ver-rec-1",
                project_id: "proj-1",
                repair_id: "rep-1",
                approval_id: "app-1",
                recovery_point_id: "rp-1",
                versioning_mode: "surgical-commit",
                git_commit_sha: "deadbeef1234",
                git_branch: "main",
                git_tag: "guardian-recovery-rep-1",
                pushed_to_remote: false,
                created_at: "2026-12-12T00:06:00Z",
              },
            ]),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.includes("/api/v1/projects/proj-1/integrations/ide-config")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              project_id: "proj-1",
              client_id: "vscode",
              display_name: "VS Code",
              config_path_hint: ".vscode/mcp.json",
              mcp_enabled_for_project: false,
              enabled_scopes: ["health", "incidents", "evidence", "diagnosis"],
              config_json: JSON.stringify({
                servers: {
                  guardian: {
                    command: "python",
                    args: ["-m", "guardian_mcp.server", "--project-id", "proj-1"],
                  },
                },
              }),
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.includes("/api/v1/analytics/metrics")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              scope: url.includes("project_id=") ? "project" : "global",
              project_id: url.includes("project_id=") ? "proj-1" : null,
              total_incidents: 1,
              resolved_incidents: 0,
              open_incidents: 1,
              total_repairs: 1,
              applied_repairs: 1,
              rolled_back_repairs: 0,
              rejected_repairs: 0,
              patch_acceptance_rate: 1.0,
              verification_runs_total: 1,
              verification_runs_passed: 1,
              verification_pass_rate: 1.0,
              ai_calls_succeeded: 0,
              ai_calls_blocked_or_queued: 0,
              billing_verified_zero: true,
              top_recurring_signatures: [{ signature_id: "PORT_CONFLICT", count: 1 }],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.includes("/api/v1/knowledge/search")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                incident_id: "inc-1",
                project_id: "proj-1",
                fingerprint: "abc123def456",
                title: "Log error in logs/app.log",
                signature_id: "PORT_CONFLICT",
                resolution_summary: "Stop stale dev process holding port 8000",
                status: "diagnosed",
                occurrence_count: 2,
                verified_repair_id: null,
                last_seen_at: "2026-12-12T00:05:00Z",
                resolved_at: null,
              },
            ]),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.includes("/api/v1/audit")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                id: 1,
                timestamp: "2026-12-12T00:05:00Z",
                actor: "repair_planner",
                action: "repair.package.created",
                resource: "rep-1",
                result: "awaiting_approval",
                correlation_id: "cid-1",
                details: {},
              },
            ]),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/projects/proj-1/dashboard")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              project: {
                ...SAMPLE_PROJECT,
                modes: {
                  ...SAMPLE_PROJECT.modes,
                  monitoring_only: monitoringOnly,
                  fix_in_sandbox: fixInSandbox,
                },
              },
              controls: {
                ...SAMPLE_CONTROLS,
                modes: {
                  ...SAMPLE_CONTROLS.modes,
                  monitoring_only: monitoringOnly,
                  fix_in_sandbox: fixInSandbox,
                },
              },
              latest_snapshot_id: "snap-1",
              latest_snapshot_at: "2026-12-12T00:00:00Z",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/settings")) {
        if (init?.method === "PATCH" && typeof init.body === "string") {
          const patch = JSON.parse(init.body) as Partial<typeof currentPrefs>;
          currentPrefs = { ...currentPrefs, ...patch };
        }
        return Promise.resolve(
          new Response(JSON.stringify(currentPrefs), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }

      return Promise.resolve(
        new Response(JSON.stringify(currentPrefs), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      );
    });
    vi.stubGlobal("fetch", mockFetch);

    render(<App />);
    expect(await screen.findByText(/127\.0\.0\.1:9123/)).toBeInTheDocument();
    expect(screen.getByText(/Workspaces \(1\)/)).toBeInTheDocument();
    expect(screen.getByText(/Click to upload a project folder/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Enter path manually" }));
    expect(screen.getByLabelText("Project folder path")).toBeInTheDocument();
    expect(screen.getByText(/Incidents \(1\)/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Open Workspace" })).toBeInTheDocument();

    // Verify custom frameless Window Titlebar (always maximized: no Maximize/Restore control) and Footer
    expect(screen.getByRole("button", { name: "Minimize window" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Maximize window" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Close window" })).toBeInTheDocument();
    expect(screen.getByLabelText("Guard status bar")).toHaveTextContent("Engine Nominal");
    expect(screen.getByText(/Docker v29\.9\.3/)).toBeInTheDocument();

    // Verify telemetry progress meters on Dashboard & zero-flash Refresh
    expect(screen.getByRole("progressbar", { name: "CPU Load" })).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: "Memory Usage" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Refresh" }));
    expect(screen.getByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Open Workspace" })).toBeInTheDocument();

    // Navigate to Patch Queue view & inspect Quick Inspector Drawer
    fireEvent.click(screen.getByRole("button", { name: /Patch Queue/i }));
    expect(await screen.findByRole("heading", { name: "Patch Queue" })).toBeInTheDocument();
    expect(screen.getByLabelText("Global Pending Approvals Airlock")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Quick Inspector" }));
    expect(await screen.findByLabelText("Live Inspector Drawer")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Close inspector drawer" }));
    expect(screen.queryByLabelText("Live Inspector Drawer")).not.toBeInTheDocument();

    // Navigate to AI & Quotas view: verify live token usage counters, sliders & Model Harness test
    fireEvent.click(screen.getByRole("button", { name: /AI & Quotas/i }));
    expect(await screen.findByText("AI Models & Token Quotas")).toBeInTheDocument();
    expect(screen.getByText("350")).toBeInTheDocument();
    expect(screen.getByText(/In: 240 · Out: 110/i)).toBeInTheDocument();
    expect(screen.getByText(/Recent Token Usage \(1\)/)).toBeInTheDocument();
    expect(await screen.findByLabelText("Daily Request Cap")).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("Enable Free AI Engine"));
    await waitFor(() => {
      expect(screen.getByText("AI Engine Active")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: "Test Model" }));
    expect(await screen.findByText(/GEMINI HARNESS: CONNECTED/i)).toBeInTheDocument();

    // Navigate to Activity & Settings views independently
    fireEvent.click(screen.getByRole("button", { name: /^Activity$/i }));
    expect(await screen.findByText("Insights & Knowledge")).toBeInTheDocument();
    expect(screen.getByText(/Recent Activity \(1\)/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^Settings$/i }));
    expect(await screen.findByText("Desktop Preferences")).toBeInTheDocument();

    // Return to Dashboard & test collapsible navigation rail
    fireEvent.click(screen.getByRole("button", { name: /^Dashboard/i }));
    expect(await screen.findByText(/Workspaces \(1\)/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Collapse navigation rail" }));
    expect(screen.getByRole("button", { name: "Expand navigation rail" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Expand navigation rail" }));

    // Open Project Workspace
    fireEvent.click(screen.getByRole("button", { name: "Open Workspace" }));
    expect(await screen.findByRole("button", { name: "Back to Dashboard" })).toBeInTheDocument();
    expect(screen.getByText("Project Scan")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Incidents & Evidence \(1\)/ }));
    expect(await screen.findByLabelText("Execution Flight Recorder")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /04 \/\/ SANDBOX/ }));
    expect(await screen.findByText(/04 \/\/ Isolated Docker Verification/)).toBeInTheDocument();
    expect(await screen.findByText("OBSERVED FACT (AI-FREE)")).toBeInTheDocument();
    expect(screen.getByText(/Local port failed to bind\./)).toBeInTheDocument();
    expect(screen.getByText(/DERIVED HYPOTHESIS \(DETERMINISTIC\)/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Investigate with Free AI" })).toBeDisabled();
    expect(screen.getByText(/ERROR token=\[REDACTED\]/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Sandbox & Verification \(1\)/ }));
    expect(await screen.findByText(/Isolated Sandbox Verification/)).toBeInTheDocument();
    expect(screen.getByText(/Connected \(v29\.9\.3\)/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Prepare Docker Image" }));
    expect(await screen.findByText("DOCKER IMAGE READY")).toBeInTheDocument();
    expect(screen.getByText("Warm Cache")).toBeInTheDocument();
    expect(screen.getByText(/4 passed in 0\.14s/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Repairs & Recovery \(1\)/ }));
    expect(await screen.findByText(/Approve Hash & Apply Locally/)).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Candidate patch diff" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Side-by-Side" }));
    expect(screen.getByRole("region", { name: "Candidate patch diff" })).toHaveClass("diff-split");
    expect(screen.getByText(/Never \(Local Only\)/)).toBeInTheDocument();

    // IDE & MCP is managed in the top-level Common hub, not per project workspace tab.
    expect(screen.queryByRole("tab", { name: "IDE & MCP" })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Knowledge & Analytics" }));
    expect(await screen.findByText(/Project Analytics · demo-app/)).toBeInTheDocument();
    expect(screen.getByText(/Stop stale dev process holding port 8000/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Project Controls" }));
    expect(screen.getByLabelText("Operational Mode Presets")).toBeInTheDocument();
    expect(screen.getByLabelText("Full AI Autopilot (Rule-Bound)")).toBeInTheDocument();
    expect(screen.getByText("Hybrid Rules & Free AI Policy")).toBeInTheDocument();
    expect(screen.getByLabelText(/Run deterministic signature rules first/i)).toBeChecked();
    const sandboxCheckbox = await screen.findByLabelText("Fix in Sandbox");
    expect(sandboxCheckbox).not.toBeChecked();
    fireEvent.click(sandboxCheckbox);
    expect(await screen.findByLabelText("Fix in Sandbox")).toBeChecked();
    expect(screen.getByLabelText("Monitoring Only")).not.toBeChecked();

    // Verify Alt+4 keyboard shortcut switches directly to Repairs & Recovery tab.
    fireEvent.keyDown(window, { key: "4", altKey: true });
    expect(await screen.findByText(/Approve Hash & Apply Locally/)).toBeInTheDocument();

    // Verify Ctrl+K Command Palette switches to Daylight Blueprint, then High-Contrast WCAG AAA.
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const paletteInputDaylight = await screen.findByLabelText("Filter commands");
    fireEvent.change(paletteInputDaylight, { target: { value: "Daylight" } });
    fireEvent.click(await screen.findByRole("option", { name: /Switch to Daylight Blueprint/i }));
    await waitFor(() => {
      expect(document.documentElement.dataset["theme"]).toBe("daylight");
    });

    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const paletteInput = await screen.findByLabelText("Filter commands");
    fireEvent.change(paletteInput, { target: { value: "High-Contrast" } });
    fireEvent.click(await screen.findByRole("option", { name: /Switch to High-Contrast Theme/i }));
    await waitFor(() => {
      expect(document.documentElement.dataset["theme"]).toBe("high-contrast");
    });

    // Verify Alt+0 navigates back to Dashboard and Alt+M enables Reduced Motion + toast feedback.
    fireEvent.keyDown(window, { key: "0", altKey: true });
    expect(await screen.findByText(/Workspaces \(1\)/)).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "m", altKey: true });
    await waitFor(() => {
      expect(document.documentElement.dataset["reducedMotion"]).toBe("true");
    });
    expect(await screen.findByRole("status")).toHaveTextContent(
      /Preferences updated and persisted locally/i,
    );
    fireEvent.click(screen.getByRole("button", { name: "Dismiss notification" }));
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  }, 15_000);

  it("shows accessible error alert when backend is unreachable", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("Connection refused")));

    render(<App />);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Connection refused");
  });
});
