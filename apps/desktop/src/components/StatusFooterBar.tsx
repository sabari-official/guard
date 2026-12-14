import type { ReactElement } from "react";

interface StatusFooterBarProps {
  healthy: boolean;
  aiEnabled: boolean;
  paidAllowed: boolean;
  projectCount: number;
  openIncidents: number;
  sandboxPaused: boolean;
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
  hostSummary,
  onOpenPalette,
}: StatusFooterBarProps): ReactElement {
  return (
    <footer className="workbench-statusbar" aria-label="Guardian status bar">
      <div className="statusbar-group">
        <span className={`statusbar-segment ${healthy ? "tone-mint" : "tone-amber"}`}>
          <span className={`status-pip ${healthy ? "mint" : "amber"}`} aria-hidden="true" />
          Engine {healthy ? "Nominal" : "Attention"}
        </span>
        <span className="statusbar-segment mono-num">
          {paidAllowed ? "Paid Unverified" : "₹0 Free-Only Guard"}
        </span>
        <span className="statusbar-segment">
          {aiEnabled ? "AI: Free Tier Ready" : "AI: Disabled (Local Deterministic)"}
        </span>
      </div>

      <div className="statusbar-group">
        <span className="statusbar-segment mono-num">Projects: {String(projectCount)}</span>
        <span className={`statusbar-segment mono-num ${openIncidents > 0 ? "tone-coral" : ""}`}>
          Open Incidents: {String(openIncidents)}
        </span>
        <span className={`statusbar-segment ${sandboxPaused ? "tone-amber" : "tone-mint"}`}>
          Sandbox: {sandboxPaused ? "Paused" : "Ready"}
        </span>
        <span className="statusbar-segment mono-num">{hostSummary}</span>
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
