import { type ReactElement, useState } from "react";
import type {
  DockerEnvironmentStatus,
  ProjectControls,
  SandboxBackendMode,
  SandboxCacheInfo,
  SandboxPrepareResponse,
  VerificationRunSummary,
} from "@guardian/shared-types";

interface VerificationPanelProps {
  controls: ProjectControls;
  dockerStatus: DockerEnvironmentStatus | null;
  sandboxCache: SandboxCacheInfo | null;
  verifications: VerificationRunSummary[];
  sandboxBackend?: SandboxBackendMode;
  autoStartDocker?: boolean;
  saving: boolean;
  onUpdateSandboxMode?: (patch: {
    sandbox_backend?: SandboxBackendMode;
    auto_start_docker?: boolean;
  }) => Promise<void>;
  onRefreshDocker: () => Promise<void>;
  onPrepareSandbox: () => Promise<SandboxPrepareResponse>;
  onRunHarnessSmokeTest: () => Promise<VerificationRunSummary>;
  onRunVerification: (command: string | null) => Promise<void>;
}

function statusBadgeClass(status: VerificationRunSummary["status"]): string {
  if (status === "passed") return "ok";
  if (status === "paused" || status === "incomplete") return "warn";
  return "locked";
}

export function VerificationPanel({
  controls,
  dockerStatus,
  sandboxCache,
  verifications,
  sandboxBackend = "docker",
  autoStartDocker = false,
  saving,
  onUpdateSandboxMode,
  onRefreshDocker,
  onPrepareSandbox,
  onRunHarnessSmokeTest,
  onRunVerification,
}: VerificationPanelProps): ReactElement {
  const allowedCommands = controls.sandbox.allowed_commands;
  const [selectedCommand, setSelectedCommand] = useState<string>(allowedCommands[0] ?? "");
  const [lastPrepare, setLastPrepare] = useState<SandboxPrepareResponse | null>(null);
  const [errorsOnlyByRun, setErrorsOnlyByRun] = useState<Record<string, boolean>>({});
  const [collapsedRuns, setCollapsedRuns] = useState<Record<string, boolean>>({});
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const effectiveCommand =
    selectedCommand && allowedCommands.includes(selectedCommand)
      ? selectedCommand
      : (allowedCommands[0] ?? "");

  const canRun =
    !controls.modes.monitoring_only && controls.modes.fix_in_sandbox && allowedCommands.length > 0;
  const dockerReady = dockerStatus ? dockerStatus.ready_for_containers : true;
  const sandboxReady =
    canRun && (sandboxBackend === "local_worktree" || (sandboxBackend === "docker" && dockerReady));
  const headerBadgeText = !canRun
    ? "Read-Only / Gated"
    : sandboxBackend === "static_only"
      ? "Static Only (No Exec)"
      : sandboxBackend === "local_worktree"
        ? "Local Worktree Ready"
        : !dockerReady
          ? "Docker Stopped"
          : "Sandbox Ready";

  return (
    <div>
      <div className="status-card" aria-label="Cached Sandbox Environment">
        <div className="status-row">
          <div>
            <h3>Isolated Sandbox Verification</h3>
            <p className="subtitle">
              Network: <strong>{controls.sandbox.network_mode}</strong> · Verification Gate:{" "}
              <strong>{controls.sandbox.strict_verification_gate ? "Strict" : "Standard"}</strong>
            </p>
          </div>
          <span className={`badge ${sandboxReady ? "ok" : "warn"}`}>{headerBadgeText}</span>
        </div>

        {onUpdateSandboxMode && (
          <div className="status-row" style={{ flexWrap: "wrap", gap: "0.75rem" }}>
            <div className="inline-form" style={{ flexWrap: "wrap" }}>
              <label htmlFor="sandbox-backend-select">
                <strong>Sandbox Mode:</strong>
              </label>
              <select
                id="sandbox-backend-select"
                disabled={saving}
                value={sandboxBackend}
                onChange={(e) => {
                  void onUpdateSandboxMode({
                    sandbox_backend: e.target.value as SandboxBackendMode,
                  });
                }}
              >
                <option value="local_worktree">
                  Local Worktree (Zero Docker · Windows Job Object)
                </option>
                <option value="docker">Docker Container (Full Isolation)</option>
                <option value="static_only">Static Only (No Code Execution)</option>
              </select>
            </div>
            <label className="checkbox-pill" style={{ cursor: saving ? "not-allowed" : "pointer" }}>
              <input
                type="checkbox"
                disabled={saving || sandboxBackend !== "docker"}
                checked={autoStartDocker}
                onChange={(e) => {
                  void onUpdateSandboxMode({ auto_start_docker: e.target.checked });
                }}
              />
              <span>Auto-start Docker when needed</span>
            </label>
          </div>
        )}

        {dockerStatus && (
          <div className="status-row">
            <div>
              <strong>Docker Engine:</strong>{" "}
              <span className={`badge ${dockerStatus.ready_for_containers ? "ok" : "warn"}`}>
                {dockerStatus.ready_for_containers
                  ? `Connected (v${dockerStatus.server_version ?? "ready"})`
                  : dockerStatus.docker_cli_found
                    ? "Daemon Stopped"
                    : "CLI Missing"}
              </span>{" "}
              <span className="badge">
                Internal Net: {dockerStatus.internal_network_ready ? "Ready" : "Not Created"}
              </span>
              {dockerStatus.remediation_hint && (
                <div className="subtitle">
                  {dockerStatus.remediation_hint} (Docker stays on-demand to keep low-end laptops
                  responsive; optional <code>local_worktree</code> and <code>static_only</code>{" "}
                  modes run with zero Docker/WSL2 overhead.)
                </div>
              )}
            </div>
            <div className="inline-form">
              <button type="button" disabled={saving} onClick={() => void onRefreshDocker()}>
                Re-check Docker
              </button>
              <button
                type="button"
                disabled={saving}
                onClick={() => {
                  void onPrepareSandbox().then(setLastPrepare);
                }}
              >
                Prepare Docker Image
              </button>
              <button
                type="button"
                disabled={saving}
                onClick={() => {
                  void onRunHarnessSmokeTest();
                }}
              >
                Run Container Smoke Test
              </button>
            </div>
          </div>
        )}

        {lastPrepare && (
          <div className="exec-block">
            <div className="exec-block-head">
              <span className={`badge ${lastPrepare.image_built_on_daemon ? "ok" : "warn"}`}>
                {lastPrepare.image_built_on_daemon ? "DOCKER IMAGE READY" : "PREPARE INCOMPLETE"}
              </span>
              <span className="subtitle mono-num">docker build</span>
            </div>
            <pre className="exec-block-body">{lastPrepare.build_log_excerpt}</pre>
          </div>
        )}

        {sandboxCache && (
          <div className="status-row">
            <div>
              <strong>Cached Image:</strong> <code>{sandboxCache.image_tag}</code> (Base:{" "}
              {sandboxCache.base_image})
              <div className="subtitle">
                Lockfile Hash: {sandboxCache.lockfile_hash.slice(0, 16)}
              </div>
            </div>
            <span className={`badge ${sandboxCache.cache_hit ? "ok" : "warn"}`}>
              {sandboxCache.cache_hit ? "Warm Cache" : "Unbuilt"}
            </span>
          </div>
        )}

        <div className="inline-form">
          <select
            aria-label="Allowlisted verification command"
            value={effectiveCommand}
            disabled={allowedCommands.length === 0}
            onChange={(e) => {
              setSelectedCommand(e.target.value);
            }}
          >
            {allowedCommands.length === 0 ? (
              <option value="">No allowlisted commands configured</option>
            ) : (
              allowedCommands.map((cmd) => (
                <option key={cmd} value={cmd}>
                  {cmd}
                </option>
              ))
            )}
          </select>
          <button
            type="button"
            className="primary"
            disabled={saving || !canRun}
            onClick={() => void onRunVerification(effectiveCommand || null)}
          >
            Run Sandbox Verification
          </button>
        </div>

        {!canRun && (
          <p className="subtitle">
            Enable Fix in Sandbox (disable Monitoring Only) and add an allowlisted command under
            Project Controls to run sandboxed tests.
          </p>
        )}
      </div>

      <div className="status-card">
        <h3>Verification Runs ({verifications.length})</h3>
        {verifications.length === 0 ? (
          <p className="subtitle">No sandbox verification runs recorded yet.</p>
        ) : (
          verifications.map((run) => {
            const errorsOnly = errorsOnlyByRun[run.id] ?? false;
            const collapsed = collapsedRuns[run.id] ?? false;
            const combinedOutput = [run.stdout_excerpt, run.stderr_excerpt]
              .filter(Boolean)
              .join("\n");
            const filteredLines = errorsOnly
              ? combinedOutput
                  .split("\n")
                  .filter((line) => /error|fail|assert|exception|traceback/i.test(line))
              : combinedOutput.split("\n");
            return (
              <div key={run.id} className="exec-block">
                <div className="exec-block-head">
                  <div className="inline-form">
                    <span className={`badge ${statusBadgeClass(run.status)}`}>
                      {run.status.toUpperCase()}
                    </span>
                    <strong className="mono-num">{run.command}</strong>
                    <span className="subtitle">({run.verification_depth})</span>
                  </div>
                  <div className="inline-form">
                    <span className="subtitle mono-num">
                      Passed: {String(run.passed_count)} · Failed: {String(run.failed_count)} ·
                      Skipped: {String(run.skipped_tests.length)} · {String(run.duration_ms)}ms
                    </span>
                    {combinedOutput && (
                      <button
                        type="button"
                        onClick={() => {
                          setErrorsOnlyByRun((prev) => ({ ...prev, [run.id]: !errorsOnly }));
                        }}
                      >
                        {errorsOnly ? "All Output" : "Errors Only"}
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => {
                        void navigator.clipboard.writeText(run.command);
                        setCopiedId(run.id);
                      }}
                    >
                      {copiedId === run.id ? "Copied" : "Copy"}
                    </button>
                    {combinedOutput && (
                      <button
                        type="button"
                        onClick={() => {
                          setCollapsedRuns((prev) => ({ ...prev, [run.id]: !collapsed }));
                        }}
                      >
                        {collapsed ? "Expand" : "Collapse"}
                      </button>
                    )}
                  </div>
                </div>
                {run.skipped_tests.length > 0 && (
                  <div className="status-row">
                    <span className="subtitle">
                      Skipped reasons:{" "}
                      {run.skipped_tests.map((s) => `${s.name} (${s.reason})`).join(", ")}
                    </span>
                  </div>
                )}
                {!collapsed && combinedOutput && (
                  <pre className="exec-block-body">
                    {filteredLines.length > 0
                      ? filteredLines.join("\n")
                      : "No matching error lines."}
                  </pre>
                )}
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
