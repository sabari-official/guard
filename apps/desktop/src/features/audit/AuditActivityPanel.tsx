import type { ReactElement } from "react";
import type { AuditEventSummary } from "@guardian/shared-types";

interface AuditActivityPanelProps {
  events: AuditEventSummary[];
}

export function AuditActivityPanel({ events }: AuditActivityPanelProps): ReactElement {
  return (
    <div className="status-card" aria-label="Recent Audit Activity">
      <h3>Security &amp; Audit Activity Feed ({events.length})</h3>
      {events.length === 0 ? (
        <p className="subtitle">No audit events recorded yet.</p>
      ) : (
        events.slice(0, 10).map((evt) => (
          <div key={evt.id} className="status-row">
            <div>
              <strong>{evt.action}</strong> · Actor: {evt.actor} · Resource: {evt.resource}
              <div className="subtitle">{evt.timestamp}</div>
            </div>
            <span className="badge">{evt.result}</span>
          </div>
        ))
      )}
    </div>
  );
}
