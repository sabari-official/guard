import { type ReactElement, useState } from "react";
import type {
  DockerEnvironmentStatus,
  ProjectControls,
  SandboxCacheInfo,
  SandboxPrepareResponse,
  VerificationRunSummary,
} from "@guardian/shared-types";

interface VerificationPanelProps {
  controls: ProjectControls;
  dockerStatus: DockerEnvironmentStatus | null;
  sandboxCache: SandboxCacheInfo | null;
  verifications: VerificationRunSummary[];
  saving: boolean;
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
  saving,
  onRefreshDocker,
  onPrepareSandbox,
  onRunHarnessSmokeTest,
  onRunVerification,
}: VerificationPanelProps): ReactElement {
  const allowedCommands = controls.sandbox.allowed_commands;
  const [selectedCommand, setSelectedCommand] = useState<string>(allowedCommands[0] ?? "");
  const [lastPrepare, setLastPrepare] = useState<SandboxPrepareResponse | null>(null);
  const effectiveCommand =
    selectedCommand && allowedCommands.includes(selectedCommand)
      ? selectedCommand
      : (allowedCommands[0] ?? "");

  const canRun =
    !controls.modes.monitoring_only && controls.modes.fix_in_sandbox && allowedCommands.length > 0;

  return (
    <div>
      <div className="status-card" aria-label="Cached Sandbox Environment">
        <div className="status-row">
          <div>
            <h3>Isolated Sandbox &amp; Docker Container Harness</h3>
            <p className="subtitle">
              Single low-priority queue (`max 1`) · Network:{" "}
              <strong>{controls.sandbox.network_mode}</strong> · Strict Gate:{" "}
              <strong>{controls.sandbox.strict_verification_gate ? "Enforced" : "Off"}</strong>
            </p>
          </div>
          <span className={`badge ${canRun ? "ok" : "warn"}`}>
            {canRun ? "Sandbox Ready" : "Read-Only / Gated"}
          </span>
        </div>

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
                <div className="subtitle">{dockerStatus.remediation_hint}</div>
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
          <div className="status-row">
            <div>
              <span className={`badge ${lastPrepare.image_built_on_daemon ? "ok" : "warn"}`}>
                {lastPrepare.image_built_on_daemon ? "DOCKER IMAGE READY" : "PREPARE INCOMPLETE"}
              </span>
              <pre>{lastPrepare.build_log_excerpt}</pre>
            </div>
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
          verifications.map((run) => (
            <div key={run.id} className="status-row">
              <div>
                <div>
                  <span className={`badge ${statusBadgeClass(run.status)}`}>
                    {run.status.toUpperCase()}
                  </span>{" "}
                  <strong>{run.command}</strong> ({run.verification_depth})
                </div>
                <div className="subtitle">
                  Passed: {String(run.passed_count)} · Failed: {String(run.failed_count)} · Skipped:{" "}
                  {String(run.skipped_tests.length)} · Duration: {String(run.duration_ms)}ms
                </div>
                {run.skipped_tests.length > 0 && (
                  <div className="subtitle">
                    Skipped reasons:{" "}
                    {run.skipped_tests.map((s) => `${s.name} (${s.reason})`).join(", ")}
                  </div>
                )}
                {(run.stdout_excerpt || run.stderr_excerpt) && (
                  <pre className="subtitle">
                    {run.stdout_excerpt}
                    {run.stderr_excerpt ? `\n${run.stderr_excerpt}` : ""}
                  </pre>
                )}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
