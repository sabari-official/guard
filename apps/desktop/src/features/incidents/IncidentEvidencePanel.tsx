import { type ReactElement, useEffect, useState } from "react";
import type {
  IncidentStatus,
  IncidentSummary,
  IncidentTimelineResponse,
  OrchestrationRunSummary,
  RepairPlanSummary,
  VerificationRunSummary,
} from "@guardian/shared-types";
import { DiagnosisClarityCard } from "../diagnosis/DiagnosisClarityCard";
import { FlightRecorderRail } from "../diagnosis/FlightRecorderRail";

interface IncidentEvidencePanelProps {
  incidents: IncidentSummary[];
  verifications?: VerificationRunSummary[];
  repairs?: RepairPlanSummary[];
  saving: boolean;
  aiEligibleForProject: boolean;
  lastOrchestration: OrchestrationRunSummary | null;
  onLoadTimeline: (incidentId: string) => Promise<IncidentTimelineResponse>;
  onAnalyzeIncident: (incidentId: string, forceRefresh: boolean) => Promise<void>;
  onOrchestrateIncident: (incidentId: string) => Promise<void>;
  onTransition: (
    incidentId: string,
    targetStatus: IncidentStatus,
    reason?: string | null,
  ) => Promise<void>;
}

function severityBadgeClass(severity: IncidentSummary["severity"]): string {
  if (severity === "critical" || severity === "high") return "locked";
  if (severity === "medium") return "warn";
  return "ok";
}

function statusBadgeClass(status: IncidentStatus): string {
  if (status === "resolved") return "ok";
  if (status === "suppressed" || status === "paused" || status === "rejected") return "warn";
  return "locked";
}

export function IncidentEvidencePanel({
  incidents,
  verifications = [],
  repairs = [],
  saving,
  aiEligibleForProject,
  lastOrchestration,
  onLoadTimeline,
  onAnalyzeIncident,
  onOrchestrateIncident,
  onTransition,
}: IncidentEvidencePanelProps): ReactElement {
  const [selectedId, setSelectedId] = useState<string | null>(incidents[0]?.id ?? null);
  const [timeline, setTimeline] = useState<IncidentTimelineResponse | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);

  const activeIncidentId =
    selectedId && incidents.some((item) => item.id === selectedId)
      ? selectedId
      : (incidents[0]?.id ?? null);

  useEffect(() => {
    if (!activeIncidentId) {
      return;
    }
    let cancelled = false;
    void onLoadTimeline(activeIncidentId)
      .then((res) => {
        if (!cancelled) {
          setTimeline(res);
          setDetailError(null);
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setDetailError(
            error instanceof Error ? error.message : "Failed to load incident timeline.",
          );
        }
      });
    return () => {
      cancelled = true;
    };
  }, [activeIncidentId, incidents, onLoadTimeline]);

  return (
    <div>
      <div className="status-card">
        <h3>Correlated Incidents ({incidents.length})</h3>
        {incidents.length === 0 ? (
          <p className="subtitle">No incidents detected for this project.</p>
        ) : (
          incidents.map((inc) => (
            <div key={inc.id} className="status-row">
              <div>
                <strong>{inc.title}</strong>
                <div className="subtitle">
                  Occurrences: {String(inc.occurrence_count)} · Fingerprint: {inc.fingerprint}
                </div>
              </div>
              <div className="inline-form">
                <span className={`badge ${severityBadgeClass(inc.severity)}`}>{inc.severity}</span>
                <span className={`badge ${statusBadgeClass(inc.status)}`}>{inc.status}</span>
                <button
                  type="button"
                  onClick={() => {
                    setSelectedId(inc.id);
                  }}
                >
                  Inspect Evidence
                </button>
              </div>
            </div>
          ))
        )}
      </div>

      {detailError && <p className="subtitle">{detailError}</p>}

      {activeIncidentId && timeline && timeline.incident.id === activeIncidentId && (
        <div>
          <FlightRecorderRail
            incident={timeline.incident}
            evidenceCount={timeline.observed_facts.length}
            diagnosis={timeline.diagnoses[0] ?? null}
            orchestration={
              lastOrchestration && lastOrchestration.incident_id === timeline.incident.id
                ? lastOrchestration
                : null
            }
            verification={
              verifications.find((v) => v.incident_id === timeline.incident.id) ??
              verifications[0] ??
              null
            }
            repair={
              repairs.find((r) => r.incident_id === timeline.incident.id) ?? repairs[0] ?? null
            }
            running={saving}
          />
          <DiagnosisClarityCard
            incidentId={timeline.incident.id}
            diagnoses={timeline.diagnoses}
            saving={saving}
            aiEligibleForProject={aiEligibleForProject}
            lastOrchestration={lastOrchestration}
            onAnalyze={onAnalyzeIncident}
            onOrchestrate={onOrchestrateIncident}
          />

          <div className="status-card">
            <div className="status-row">
              <div>
                <h3>Captured Evidence · {timeline.incident.title}</h3>
                <p className="subtitle">
                  Recorded logs &amp; telemetry · First seen {timeline.incident.first_seen_at}
                </p>
              </div>
              <div className="inline-form">
                {timeline.incident.status === "detected" && (
                  <button
                    type="button"
                    disabled={saving}
                    onClick={() => {
                      void onTransition(
                        timeline.incident.id,
                        "triaged",
                        "Confirmed via desktop UI",
                      );
                    }}
                  >
                    Triage
                  </button>
                )}
                {(timeline.incident.status === "detected" ||
                  timeline.incident.status === "triaged" ||
                  timeline.incident.status === "diagnosed") && (
                  <>
                    <button
                      type="button"
                      disabled={saving}
                      onClick={() => {
                        void onTransition(timeline.incident.id, "suppressed", "Muted by operator");
                      }}
                    >
                      Suppress
                    </button>
                    <button
                      type="button"
                      className="primary"
                      disabled={saving}
                      onClick={() => {
                        void onTransition(timeline.incident.id, "resolved", "Resolved by operator");
                      }}
                    >
                      Resolve
                    </button>
                  </>
                )}
              </div>
            </div>

            {timeline.observed_facts.length === 0 ? (
              <p className="subtitle">No evidence items linked.</p>
            ) : (
              timeline.observed_facts.map((ev) => (
                <div key={ev.id} className="status-row">
                  <div>
                    <div>
                      <span className="badge ok">OBSERVED FACT (AI-FREE)</span>{" "}
                      <strong>{ev.source_type}</strong> · {ev.origin} ·{" "}
                      <code>{ev.id.slice(0, 8)}</code>
                    </div>
                    <div>{ev.content_text}</div>
                    <div className="subtitle">
                      SHA-256: {ev.integrity_sha256.slice(0, 16)} · Redacted:{" "}
                      {ev.redacted ? "Yes" : "No"} · {ev.observed_at}
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
