import { type FormEvent, type ReactElement, useState } from "react";
import { MeterBar } from "../../components/MeterBar";
import type {
  DiagnosticBundleExportResponse,
  KnowledgeEntrySummary,
  OperationalMetricsSummary,
  RetentionPruneResponse,
} from "@guardian/shared-types";

interface AnalyticsAndKnowledgePanelProps {
  title: string;
  metrics: OperationalMetricsSummary | null;
  entries: KnowledgeEntrySummary[];
  lastExport: DiagnosticBundleExportResponse | null;
  lastPrune?: RetentionPruneResponse | null;
  saving: boolean;
  onSearch: (query: string) => Promise<void>;
  onExportDiagnostics: () => Promise<void>;
  onPruneRetention?: () => Promise<void>;
}

export function AnalyticsAndKnowledgePanel({
  title,
  metrics,
  entries,
  lastExport,
  lastPrune = null,
  saving,
  onSearch,
  onExportDiagnostics,
  onPruneRetention,
}: AnalyticsAndKnowledgePanelProps): ReactElement {
  const [searchQuery, setSearchQuery] = useState("");

  async function handleSearchSubmit(event: FormEvent): Promise<void> {
    event.preventDefault();
    await onSearch(searchQuery);
  }

  return (
    <div>
      <div className="status-card" aria-label={title}>
        <div className="status-row">
          <div>
            <h3>{title}</h3>
            <p className="subtitle">
              Structured incident memory (no vector DB), operational reliability KPIs, and
              secret-redacted diagnostic export
            </p>
          </div>
          <div className="inline-form">
            <button
              type="button"
              className="primary"
              disabled={saving}
              onClick={() => void onExportDiagnostics()}
            >
              Export Redacted Diagnostics
            </button>
            {onPruneRetention && (
              <button type="button" disabled={saving} onClick={() => void onPruneRetention()}>
                Prune Old History
              </button>
            )}
          </div>
        </div>

        {metrics && (
          <div className="grid-cards">
            <div className="status-card">
              <div className="status-row">
                <span>Total / Resolved Incidents</span>
                <strong>
                  {metrics.total_incidents} / {metrics.resolved_incidents}
                </strong>
              </div>
              <div className="status-row">
                <span>Open Incidents</span>
                <span>{metrics.open_incidents}</span>
              </div>
            </div>
            <div className="status-card">
              <MeterBar
                label="Patch Acceptance Rate"
                valuePct={metrics.patch_acceptance_rate * 100}
                detail={`${String(Math.round(metrics.patch_acceptance_rate * 100))}%`}
                tone="accent"
              />
              <MeterBar
                label="Verification Pass Rate"
                valuePct={metrics.verification_pass_rate * 100}
                detail={`${String(Math.round(metrics.verification_pass_rate * 100))}%`}
                tone="ok"
              />
            </div>
            <div className="status-card">
              <div className="status-row">
                <span>Free AI Calls (₹0)</span>
                <strong>{metrics.ai_calls_succeeded}</strong>
              </div>
              <div className="status-row">
                <span>Billing Policy Verified</span>
                <span className="badge ok">
                  {metrics.billing_verified_zero ? "₹0 Verified" : "Check Policy"}
                </span>
              </div>
            </div>
          </div>
        )}

        {lastExport && (
          <div className="status-row">
            <div>
              <span className="badge ok">REDACTED DIAGNOSTIC ZIP SAVED</span>{" "}
              <code>{lastExport.bundle_path}</code> ({String(lastExport.total_bytes)} bytes)
            </div>
          </div>
        )}

        {lastPrune && (
          <div className="status-row">
            <div className="subtitle">
              Pruned before {lastPrune.cutoff_iso}: {String(lastPrune.deleted_observations)}{" "}
              observations, {String(lastPrune.deleted_resolved_incidents)} closed incidents,{" "}
              {String(lastPrune.deleted_verification_runs)} verification runs.
            </div>
          </div>
        )}
      </div>

      <div className="status-card" aria-label="Structured Incident Knowledge Search">
        <h3>Verified Incident History &amp; Knowledge Search ({entries.length})</h3>
        <form className="inline-form" onSubmit={(e) => void handleSearchSubmit(e)}>
          <input
            type="text"
            aria-label="Search incident knowledge"
            placeholder="Search root cause, signature, or fix..."
            value={searchQuery}
            onChange={(e) => {
              setSearchQuery(e.target.value);
            }}
          />
          <button type="submit" disabled={saving}>
            Search History
          </button>
        </form>

        {entries.length === 0 ? (
          <p className="subtitle">No matching incident knowledge entries found.</p>
        ) : (
          entries.map((entry) => (
            <div key={entry.incident_id} className="status-row">
              <div>
                <strong>{entry.title}</strong>
                {entry.signature_id ? ` · ${entry.signature_id}` : ""}
                <div className="subtitle">
                  {entry.resolution_summary ?? "No resolution summary recorded yet."}
                </div>
              </div>
              <div className="inline-form">
                <span className="badge">Occurrences: {String(entry.occurrence_count)}</span>
                <span className={`badge ${entry.status === "resolved" ? "ok" : "warn"}`}>
                  {entry.status}
                </span>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
