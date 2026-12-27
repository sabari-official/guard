import type { ReactElement } from "react";
import type { SandboxBackendMode } from "@guardian/shared-types";

interface StatusFooterBarProps {
  healthy: boolean;
  aiEnabled: boolean;
  paidAllowed: boolean;
  projectCount: number;
  openIncidents: number;
  sandboxPaused: boolean;
  dockerReady?: boolean;
  sandboxBackend?: SandboxBackendMode;
  hostSummary: string;
  onOpenPalette: () => void;
}

export function StatusFooterBar({
  healthy,
  aiEnabled,
  paidAllowed,
  projectCount,
  openIncidents,
  sandboxPaused,
  dockerReady = true,
  sandboxBackend = "docker",
  hostSummary,
  onOpenPalette,
}: StatusFooterBarProps): ReactElement {
  const sandboxLabel = sandboxPaused
    ? "Paused"
    : sandboxBackend === "local_worktree"
      ? "Local Worktree"
      : sandboxBackend === "static_only"
        ? "Static Only"
        : dockerReady
          ? "Docker Ready"
          : "Docker (On-Demand)";
  const sandboxTone =
    sandboxPaused || (sandboxBackend === "docker" && !dockerReady) ? "tone-amber" : "tone-mint";

  return (
    <footer className="workbench-statusbar" aria-label="Guard status bar">
      <div className="statusbar-group">
        <span className={`statusbar-segment ${healthy ? "tone-mint" : "tone-amber"}`}>
          <span className={`status-pip ${healthy ? "mint" : "amber"}`} aria-hidden="true" />
          Engine {healthy ? "Nominal" : "Attention"}
        </span>
        <span className="statusbar-segment">{paidAllowed ? "Paid route" : "Free-only guard"}</span>
        <span className="statusbar-segment">
          {aiEnabled ? "AI: free tier ready" : "AI: off (deterministic)"}
        </span>
      </div>

      <div className="statusbar-group">
        <span className="statusbar-segment mono-num">Projects: {String(projectCount)}</span>
        <span className={`statusbar-segment mono-num ${openIncidents > 0 ? "tone-coral" : ""}`}>
          Open incidents: {String(openIncidents)}
        </span>
        <span className={`statusbar-segment ${sandboxTone}`}>Sandbox: {sandboxLabel}</span>
        <span className={`statusbar-segment mono-num statusbar-host`}>{hostSummary}</span>
        <button
          type="button"
          className="statusbar-btn"
          onClick={onOpenPalette}
          title="Open Command Palette (Ctrl+K)"
        >
          Palette
        </button>
      </div>
    </footer>
  );
}
