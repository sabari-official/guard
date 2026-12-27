import { type ReactElement, useEffect, useMemo, useState } from "react";
import type { IncidentSummary, ProjectSummary, RepairPlanSummary } from "@guardian/shared-types";
import { AirlockIcon } from "../../components/Icons";

export interface GlobalRepairItem {
  project: ProjectSummary;
  repair: RepairPlanSummary;
}

interface AirlockInboxPanelProps {
  items: GlobalRepairItem[];
  incidents: IncidentSummary[];
  onInspectRepair: (projectId: string) => void;
  onInspectIncident: (projectId: string) => void;
  onOpenInspector: (title: string, lines: string[]) => void;
}

function riskBadgeClass(risk: RepairPlanSummary["risk_class"]): string {
  if (risk === "high" || risk === "unknown") return "locked";
  if (risk === "medium") return "warn";
  return "ok";
}

export function AirlockInboxPanel({
  items,
  incidents,
  onInspectRepair,
  onInspectIncident,
  onOpenInspector,
}: AirlockInboxPanelProps): ReactElement {
  const pendingItems = useMemo(
    () => items.filter((entry) => entry.repair.status === "awaiting_approval"),
    [items],
  );
  const displayItems = pendingItems.length > 0 ? pendingItems : items;
  const [selectedId, setSelectedId] = useState<string | null>(displayItems[0]?.repair.id ?? null);

  const activeItem =
    displayItems.find((entry) => entry.repair.id === selectedId) ?? displayItems[0] ?? null;

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (displayItems.length === 0) return;
      const tag = (event.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (event.ctrlKey || event.metaKey || event.altKey) return;

      const idx = displayItems.findIndex((entry) => entry.repair.id === activeItem?.repair.id);
      if (event.key === "j") {
        event.preventDefault();
        const next = displayItems[(idx + 1) % displayItems.length];
        if (next) setSelectedId(next.repair.id);
      } else if (event.key === "k") {
        event.preventDefault();
        const prev = displayItems[(idx - 1 + displayItems.length) % displayItems.length];
        if (prev) setSelectedId(prev.repair.id);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [activeItem, displayItems]);

  const firstIncident = incidents[0] ?? null;

  if (displayItems.length === 0) {
    return (
      <section className="airlock-slim" aria-label="Global Pending Approvals Airlock">
        <div className="airlock-slim-main">
          <AirlockIcon size={17} />
          <strong>Pending Approvals Airlock (0)</strong>
          <span className="badge ok">Airlock Clear</span>
          <span className="subtitle">
            {firstIncident
              ? `${String(incidents.length)} correlated incident(s) detected locally.`
              : "Watchdog active. Verified Docker sandbox patches appear here before host apply."}
          </span>
        </div>
        {firstIncident && (
          <button
            type="button"
            className="primary"
            onClick={() => {
              onInspectIncident(firstIncident.project_id);
            }}
          >
            Inspect Latest Incident
          </button>
        )}
      </section>
    );
  }

  return (
    <section className="airlock-chassis" aria-label="Global Pending Approvals Airlock">
      <div className="airlock-plate">
        <div className="status-row">
          <div className="inline-form">
            <AirlockIcon size={18} />
            <div>
              <h3>Pending Approvals Airlock ({pendingItems.length})</h3>
              <p className="subtitle">
                Verified sandbox patches waiting for your SHA-256 sign-off · Navigate with{" "}
                <kbd className="kbd-hint">j</kbd> / <kbd className="kbd-hint">k</kbd>
              </p>
            </div>
          </div>
          <span className={`badge ${pendingItems.length > 0 ? "warn" : "ok"}`}>
            {pendingItems.length > 0
              ? `${String(pendingItems.length)} Awaiting Human Approval`
              : "Airlock Clear"}
          </span>
        </div>

        <div className="master-detail-grid">
          <div className="master-pane" role="listbox" aria-label="Airlock repair queue">
            {displayItems.map((entry) => {
              const isSelected = activeItem?.repair.id === entry.repair.id;
              return (
                <button
                  key={entry.repair.id}
                  type="button"
                  role="option"
                  aria-selected={isSelected}
                  className={`hairline-row ${isSelected ? "active" : ""}`}
                  onClick={() => {
                    setSelectedId(entry.repair.id);
                  }}
                >
                  <div className="inline-form">
                    <span className={`badge ${riskBadgeClass(entry.repair.risk_class)}`}>
                      {entry.repair.risk_class.toUpperCase()}
                    </span>
                    <strong>{entry.project.name}</strong>
                  </div>
                  <span className="subtitle">{entry.repair.rationale}</span>
                  <span className="subtitle mono-num">
                    {entry.repair.status} · {String(entry.repair.files_changed)}f /{" "}
                    {String(entry.repair.lines_changed)}L
                  </span>
                </button>
              );
            })}
          </div>

          {activeItem && (
            <div className="detail-pane">
              <div className="status-row">
                <div>
                  <h4>{activeItem.repair.rationale}</h4>
                  <p className="subtitle mono-num">
                    Project: {activeItem.project.name} · Base FP:{" "}
                    {activeItem.repair.baseline_fingerprint_sha256.slice(0, 12)}
                  </p>
                </div>
                <span className={`badge ${riskBadgeClass(activeItem.repair.risk_class)}`}>
                  Risk: {activeItem.repair.risk_class}
                </span>
              </div>

              <div className="status-row">
                <span>Rollback Plan</span>
                <span>{activeItem.repair.rollback_plan}</span>
              </div>
              <div className="status-row">
                <span>Impact Scope</span>
                <span className="mono-num">
                  {String(activeItem.repair.files_changed)} file(s),{" "}
                  {String(activeItem.repair.lines_changed)} line(s)
                </span>
              </div>
              <div className="status-row">
                <span>Workflow Gate</span>
                <span className="badge ok">{activeItem.repair.status}</span>
              </div>

              <div className="inline-form">
                <button
                  type="button"
                  className="primary"
                  onClick={() => {
                    onInspectRepair(activeItem.project.id);
                  }}
                >
                  Review Diff &amp; Sign SHA-256
                </button>
                <button
                  type="button"
                  onClick={() => {
                    onOpenInspector(`Repair · ${activeItem.project.name}`, [
                      `Repair ID: ${activeItem.repair.id}`,
                      `Project: ${activeItem.project.name} (${activeItem.project.root_path})`,
                      `Status: ${activeItem.repair.status}`,
                      `Risk Class: ${activeItem.repair.risk_class}`,
                      `Files Changed: ${String(activeItem.repair.files_changed)}`,
                      `Lines Changed: ${String(activeItem.repair.lines_changed)}`,
                      `Baseline Git/FS Hash: ${activeItem.repair.baseline_fingerprint_sha256}`,
                      `Rollback Plan: ${activeItem.repair.rollback_plan}`,
                    ]);
                  }}
                >
                  Quick Inspector
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
