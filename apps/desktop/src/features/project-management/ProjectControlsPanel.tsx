import { type ReactElement, useState } from "react";
import type {
  ActivityMode,
  MaxAutoRisk,
  ProjectControls,
  ProjectControlsUpdate,
  SandboxNetworkMode,
  VerificationDepth,
  VersioningMode,
} from "@guardian/shared-types";

interface ProjectControlsPanelProps {
  controls: ProjectControls;
  saving: boolean;
  onUpdate: (patch: ProjectControlsUpdate) => Promise<void>;
}

export function ProjectControlsPanel({
  controls,
  saving,
  onUpdate,
}: ProjectControlsPanelProps): ReactElement {
  const [showAdvanced, setShowAdvanced] = useState(false);

  const applyPreset = (preset: "watchdog" | "sandbox-copilot" | "autopilot") => {
    if (preset === "watchdog") {
      void onUpdate({
        modes: {
          ...controls.modes,
          monitoring_only: true,
          ai_diagnosis: false,
          fix_in_sandbox: false,
        },
        ai_policy: { ...controls.ai_policy, free_ai_enabled: false },
      });
      return;
    }
    if (preset === "sandbox-copilot") {
      void onUpdate({
        modes: {
          ...controls.modes,
          monitoring_only: false,
          ai_diagnosis: false,
          fix_in_sandbox: true,
        },
        ai_policy: { ...controls.ai_policy, deterministic_first: true },
      });
      return;
    }
    void onUpdate({
      modes: {
        ...controls.modes,
        monitoring_only: false,
        ai_diagnosis: true,
        fix_in_sandbox: true,
      },
      ai_policy: {
        ...controls.ai_policy,
        free_ai_enabled: true,
        outbound_consent_granted: true,
      },
    });
  };
  const handleToggleMonitoringOnly = (checked: boolean) => {
    void onUpdate({
      modes: {
        ...controls.modes,
        monitoring_only: checked,
        ai_diagnosis: checked ? false : controls.modes.ai_diagnosis,
        fix_in_sandbox: checked ? false : controls.modes.fix_in_sandbox,
      },
    });
  };

  const handleToggleAiDiagnosis = (checked: boolean) => {
    void onUpdate({
      modes: {
        ...controls.modes,
        monitoring_only: checked ? false : controls.modes.monitoring_only,
        ai_diagnosis: checked,
      },
    });
  };

  const handleToggleFixInSandbox = (checked: boolean) => {
    void onUpdate({
      modes: {
        ...controls.modes,
        monitoring_only: checked ? false : controls.modes.monitoring_only,
        fix_in_sandbox: checked,
      },
    });
  };

  const fullAutopilotActive =
    !controls.modes.monitoring_only &&
    controls.modes.ai_diagnosis &&
    controls.modes.fix_in_sandbox &&
    controls.ai_policy.free_ai_enabled &&
    controls.ai_policy.outbound_consent_granted;

  const handleToggleFullAutopilot = (checked: boolean) => {
    if (checked) {
      void onUpdate({
        modes: {
          ...controls.modes,
          monitoring_only: false,
          ai_diagnosis: true,
          fix_in_sandbox: true,
        },
        ai_policy: {
          ...controls.ai_policy,
          free_ai_enabled: true,
          outbound_consent_granted: true,
        },
      });
    } else {
      void onUpdate({
        ai_policy: {
          ...controls.ai_policy,
          free_ai_enabled: false,
        },
      });
    }
  };

  return (
    <div>
      <div className="status-card" aria-label="Operational Mode Presets">
        <div className="status-row">
          <div>
            <h3>Operational Mode Presets</h3>
            <p className="subtitle">
              Choose an automation posture, or customize individual watchers &amp; policies below.
            </p>
          </div>
          <div className="inline-form">
            <button
              type="button"
              disabled={saving}
              aria-pressed={controls.modes.monitoring_only}
              className={controls.modes.monitoring_only ? "primary" : ""}
              onClick={() => {
                applyPreset("watchdog");
              }}
            >
              Silent Watchdog
            </button>
            <button
              type="button"
              disabled={saving}
              aria-pressed={
                !controls.modes.monitoring_only &&
                !controls.modes.ai_diagnosis &&
                controls.modes.fix_in_sandbox
              }
              className={
                !controls.modes.monitoring_only &&
                !controls.modes.ai_diagnosis &&
                controls.modes.fix_in_sandbox
                  ? "primary"
                  : ""
              }
              onClick={() => {
                applyPreset("sandbox-copilot");
              }}
            >
              Safe Sandbox Copilot
            </button>
            <button
              type="button"
              disabled={saving}
              aria-pressed={fullAutopilotActive}
              className={fullAutopilotActive ? "primary" : ""}
              onClick={() => {
                applyPreset("autopilot");
              }}
            >
              Full AI Autopilot
            </button>
          </div>
        </div>
      </div>

      <div className="status-card">
        <div className="status-row">
          <div>
            <h3>Primary Action Checkboxes</h3>
            <p className="subtitle">
              Enable Full AI Autopilot to let Guard automatically monitor, AI-diagnose, stage fixes
              in Docker sandbox, verify tests, and pause only at Hash-Bound Human Approval.
            </p>
          </div>
          <label className="checkbox-pill">
            <input
              type="checkbox"
              disabled={saving}
              checked={fullAutopilotActive}
              onChange={(e) => {
                handleToggleFullAutopilot(e.target.checked);
              }}
            />
            Full AI Autopilot (Rule-Bound)
          </label>
        </div>
        <div className="checkbox-bar">
          <label className="checkbox-pill">
            <input
              type="checkbox"
              disabled={saving}
              checked={controls.modes.monitoring_only}
              onChange={(e) => {
                handleToggleMonitoringOnly(e.target.checked);
              }}
            />
            Monitoring Only
          </label>
          <label className="checkbox-pill">
            <input
              type="checkbox"
              disabled={saving}
              checked={controls.modes.ai_diagnosis}
              onChange={(e) => {
                handleToggleAiDiagnosis(e.target.checked);
              }}
            />
            AI Diagnosis
          </label>
          <label className="checkbox-pill">
            <input
              type="checkbox"
              disabled={saving}
              checked={controls.modes.fix_in_sandbox}
              onChange={(e) => {
                handleToggleFixInSandbox(e.target.checked);
              }}
            />
            Fix in Sandbox
          </label>
          <label className="checkbox-pill">
            <input
              type="checkbox"
              disabled={saving}
              checked={controls.modes.allow_safe_restart}
              onChange={(e) => {
                void onUpdate({
                  modes: { ...controls.modes, allow_safe_restart: e.target.checked },
                });
              }}
            />
            Allow Safe Process Restart
          </label>
        </div>
      </div>

      <div className="status-card">
        <div className="status-row">
          <div>
            <h3>Watchers, Schedule &amp; Sandbox Rules</h3>
            <p className="subtitle">
              Granular toggles for process/log/OTLP monitors, laptop battery pause guards, and
              Docker risk boundaries.
            </p>
          </div>
          <button
            type="button"
            aria-expanded={showAdvanced}
            onClick={() => {
              setShowAdvanced((prev) => !prev);
            }}
          >
            {showAdvanced ? "Hide Watchers & Schedule" : "Customize Watchers, Schedule & Sandbox"}
          </button>
        </div>
      </div>

      {showAdvanced && (
        <>
          <div className="status-card">
            <h3>Selectable Monitors (Only Checked Watchers Run)</h3>
            <div className="checkbox-bar">
              <label className="checkbox-pill">
                <input
                  type="checkbox"
                  disabled={saving}
                  checked={controls.monitors.watch_processes}
                  onChange={(e) => {
                    void onUpdate({
                      monitors: { ...controls.monitors, watch_processes: e.target.checked },
                    });
                  }}
                />
                Processes / PID
              </label>
              <label className="checkbox-pill">
                <input
                  type="checkbox"
                  disabled={saving}
                  checked={controls.monitors.watch_ports}
                  onChange={(e) => {
                    void onUpdate({
                      monitors: { ...controls.monitors, watch_ports: e.target.checked },
                    });
                  }}
                />
                Port Conflicts
              </label>
              <label className="checkbox-pill">
                <input
                  type="checkbox"
                  disabled={saving}
                  checked={controls.monitors.watch_logs}
                  onChange={(e) => {
                    void onUpdate({
                      monitors: { ...controls.monitors, watch_logs: e.target.checked },
                    });
                  }}
                />
                Log Files
              </label>
              <label className="checkbox-pill">
                <input
                  type="checkbox"
                  disabled={saving}
                  checked={controls.monitors.watch_http_health}
                  onChange={(e) => {
                    void onUpdate({
                      monitors: { ...controls.monitors, watch_http_health: e.target.checked },
                    });
                  }}
                />
                HTTP Health Endpoints
              </label>
              <label className="checkbox-pill">
                <input
                  type="checkbox"
                  disabled={saving}
                  checked={controls.monitors.watch_db_probe}
                  onChange={(e) => {
                    void onUpdate({
                      monitors: { ...controls.monitors, watch_db_probe: e.target.checked },
                    });
                  }}
                />
                Local DB Probe
              </label>
              <label className="checkbox-pill">
                <input
                  type="checkbox"
                  disabled={saving}
                  checked={controls.monitors.watch_config_git_drift}
                  onChange={(e) => {
                    void onUpdate({
                      monitors: { ...controls.monitors, watch_config_git_drift: e.target.checked },
                    });
                  }}
                />
                Config &amp; Git Drift
              </label>
              <label className="checkbox-pill">
                <input
                  type="checkbox"
                  disabled={saving}
                  checked={controls.monitors.watch_otlp}
                  onChange={(e) => {
                    void onUpdate({
                      monitors: { ...controls.monitors, watch_otlp: e.target.checked },
                    });
                  }}
                />
                Local OTLP Receiver
              </label>
              <label className="checkbox-pill">
                <input
                  type="checkbox"
                  disabled={saving}
                  checked={controls.monitors.watch_resources}
                  onChange={(e) => {
                    void onUpdate({
                      monitors: { ...controls.monitors, watch_resources: e.target.checked },
                    });
                  }}
                />
                Resource Thresholds
              </label>
            </div>
          </div>

          <div className="status-card">
            <h3>Schedule &amp; Laptop Power Guards</h3>
            <div className="status-row">
              <label htmlFor="ctrl-activity-mode">Activity mode</label>
              <select
                id="ctrl-activity-mode"
                disabled={saving}
                value={controls.schedule.activity_mode}
                onChange={(e) => {
                  void onUpdate({
                    schedule: {
                      ...controls.schedule,
                      activity_mode: e.target.value as ActivityMode,
                    },
                  });
                }}
              >
                <option value="process-aware">Process-Aware (Recommended)</option>
                <option value="always-on">Always-On</option>
                <option value="manual">Manual Only</option>
              </select>
            </div>
            <div className="status-row">
              <label htmlFor="ctrl-battery">Pause sandbox on battery</label>
              <input
                id="ctrl-battery"
                type="checkbox"
                disabled={saving}
                checked={controls.schedule.pause_on_battery}
                onChange={(e) => {
                  void onUpdate({
                    schedule: { ...controls.schedule, pause_on_battery: e.target.checked },
                  });
                }}
              />
            </div>
            <div className="status-row">
              <label htmlFor="ctrl-ram">Pause sandbox on high host RAM</label>
              <input
                id="ctrl-ram"
                type="checkbox"
                disabled={saving}
                checked={controls.schedule.pause_on_high_ram}
                onChange={(e) => {
                  void onUpdate({
                    schedule: { ...controls.schedule, pause_on_high_ram: e.target.checked },
                  });
                }}
              />
            </div>
          </div>

          <div className="status-card">
            <h3>Sandbox, Blast Radius &amp; Versioning</h3>
            <div className="status-row">
              <label htmlFor="ctrl-ver-depth">Verification depth</label>
              <select
                id="ctrl-ver-depth"
                disabled={saving}
                value={controls.sandbox.verification_depth}
                onChange={(e) => {
                  void onUpdate({
                    sandbox: {
                      ...controls.sandbox,
                      verification_depth: e.target.value as VerificationDepth,
                    },
                  });
                }}
              >
                <option value="failing-test">Failing test only</option>
                <option value="affected-module">Affected module</option>
                <option value="full-suite">Full test suite</option>
              </select>
            </div>
            <div className="status-row">
              <label htmlFor="ctrl-net-mode">Sandbox network isolation</label>
              <select
                id="ctrl-net-mode"
                disabled={saving}
                value={controls.sandbox.network_mode}
                onChange={(e) => {
                  void onUpdate({
                    sandbox: {
                      ...controls.sandbox,
                      network_mode: e.target.value as SandboxNetworkMode,
                    },
                  });
                }}
              >
                <option value="none">Blocked (--network=none)</option>
                <option value="internal">Internal Test DB Network (Zero Internet)</option>
              </select>
            </div>
            <div className="status-row">
              <label htmlFor="ctrl-max-risk">Max candidate patch risk</label>
              <select
                id="ctrl-max-risk"
                disabled={saving}
                value={controls.sandbox.max_auto_risk}
                onChange={(e) => {
                  void onUpdate({
                    sandbox: {
                      ...controls.sandbox,
                      max_auto_risk: e.target.value as MaxAutoRisk,
                    },
                  });
                }}
              >
                <option value="low">Low only</option>
                <option value="medium">Low + Medium</option>
              </select>
            </div>
            <div className="status-row">
              <label htmlFor="ctrl-rebase">Auto-rebase pending sandbox fix on edit</label>
              <input
                id="ctrl-rebase"
                type="checkbox"
                disabled={saving}
                checked={controls.sandbox.auto_rebase_pending}
                onChange={(e) => {
                  void onUpdate({
                    sandbox: { ...controls.sandbox, auto_rebase_pending: e.target.checked },
                  });
                }}
              />
            </div>
            <div className="status-row">
              <label htmlFor="ctrl-version-mode">Local Git versioning on approval</label>
              <select
                id="ctrl-version-mode"
                disabled={saving}
                value={controls.versioning.versioning_mode}
                onChange={(e) => {
                  void onUpdate({
                    versioning: {
                      ...controls.versioning,
                      versioning_mode: e.target.value as VersioningMode,
                    },
                  });
                }}
              >
                <option value="surgical-commit">Surgical Commit + Recovery Tag</option>
                <option value="repair-branch">Dedicated Repair Branch</option>
                <option value="snapshot-only">Apply + Snapshot Only</option>
              </select>
            </div>
          </div>
        </>
      )}

      <div className="status-card">
        <h3>Hybrid Rules &amp; Free AI Policy</h3>
        <div className="status-row">
          <label htmlFor="ctrl-det-first">
            Run deterministic signature rules first before calling AI (Recommended Hybrid)
          </label>
          <input
            id="ctrl-det-first"
            type="checkbox"
            disabled={saving}
            checked={controls.ai_policy.deterministic_first}
            onChange={(e) => {
              void onUpdate({
                ai_policy: { ...controls.ai_policy, deterministic_first: e.target.checked },
              });
            }}
          />
        </div>
        <div className="status-row">
          <label htmlFor="ctrl-free-ai">Allow Free-Only AI calls for this project (₹0 cap)</label>
          <input
            id="ctrl-free-ai"
            type="checkbox"
            disabled={saving}
            checked={controls.ai_policy.free_ai_enabled}
            onChange={(e) => {
              void onUpdate({
                ai_policy: { ...controls.ai_policy, free_ai_enabled: e.target.checked },
              });
            }}
          />
        </div>
        <div className="status-row">
          <label htmlFor="ctrl-outbound-consent">
            Grant redacted outbound prompt consent (50-150 sanitized lines max)
          </label>
          <input
            id="ctrl-outbound-consent"
            type="checkbox"
            disabled={saving}
            checked={controls.ai_policy.outbound_consent_granted}
            onChange={(e) => {
              void onUpdate({
                ai_policy: { ...controls.ai_policy, outbound_consent_granted: e.target.checked },
              });
            }}
          />
        </div>
      </div>

      <div className="status-card">
        <h3>Locked Safety Policies</h3>
        <p className="subtitle" style={{ marginBottom: "0.6rem" }}>
          IDE &amp; MCP access for all projects is configured centrally from the sidebar{" "}
          <strong>IDE &amp; MCP</strong> hub.
        </p>
        <div className="checkbox-bar">
          <span className="badge locked">LOCKED: Human approval required</span>
          <span className="badge locked">LOCKED: Main workspace never mutated</span>
          <span className="badge locked">LOCKED: ₹0 free-only AI enforced</span>
          <span className="badge locked">LOCKED: No autonomous git push</span>
        </div>
      </div>
    </div>
  );
}
