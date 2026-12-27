import type { ReactElement } from "react";
import type { AuditEventSummary } from "@guardian/shared-types";

interface AuditActivityPanelProps {
  events: AuditEventSummary[];
  projectNamesById?: Record<string, string>;
}

const ACTION_LABELS: Record<string, string> = {
  "monitoring.check.executed": "Monitor Check",
  "project.registered": "Project Added",
  "project.updated": "Project Updated",
  "project.controls.updated": "Controls Updated",
  "project.unregistered": "Project Removed",
  "project.discovered": "Project Scanned",
  "settings.preferences.updated": "Settings Saved",
  "provider.credential.updated": "API Key Saved",
  "provider.credential.deleted": "API Key Removed",
  "provider.harness.tested": "Model Tested",
  "repair.created": "Patch Staged",
  "repair.approved": "Patch Approved",
  "repair.rejected": "Patch Rejected",
  "repair.rolled_back": "Patch Rolled Back",
  "incident.analyzed": "Incident Analyzed",
  "ai.orchestration.completed": "AI Diagnosis Completed",
};

function formatActionLabel(action: string): string {
  if (ACTION_LABELS[action]) {
    return ACTION_LABELS[action];
  }
  return action
    .split(".")
    .map((part) => (part ? `${part[0]?.toUpperCase() ?? ""}${part.slice(1)}` : ""))
    .join(" ");
}

function formatFriendlyTime(iso: string): string {
  const parsed = Date.parse(iso);
  if (Number.isNaN(parsed)) {
    return iso;
  }
  const diffSec = Math.max(0, Math.floor((Date.now() - parsed) / 1000));
  if (diffSec < 60) {
    return "Just now";
  }
  if (diffSec < 3600) {
    return `${String(Math.floor(diffSec / 60))}m ago`;
  }
  if (diffSec < 86400) {
    return `${String(Math.floor(diffSec / 3600))}h ago`;
  }
  return new Date(parsed).toLocaleString();
}

export function AuditActivityPanel({
  events,
  projectNamesById = {},
}: AuditActivityPanelProps): ReactElement {
  return (
    <div className="status-card" aria-label="Recent Activity">
      <h3>Recent Activity ({events.length})</h3>
      {events.length === 0 ? (
        <p className="subtitle">No activity recorded yet.</p>
      ) : (
        events.slice(0, 12).map((evt) => {
          const targetLabel = projectNamesById[evt.resource] ?? evt.resource;
          const okResult = evt.result === "ok" || evt.result === "success";
          return (
            <div key={evt.id} className="status-row">
              <div>
                <strong>{formatActionLabel(evt.action)}</strong>{" "}
                <span className="subtitle">· {targetLabel}</span>
                <div className="subtitle">{formatFriendlyTime(evt.timestamp)}</div>
              </div>
              <span className={`badge ${okResult ? "ok" : ""}`}>{evt.result.toUpperCase()}</span>
            </div>
          );
        })
      )}
    </div>
  );
}
