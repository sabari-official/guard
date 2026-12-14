import type { ReactElement } from "react";
import type { DiagnosisSummary, OrchestrationRunSummary } from "@guardian/shared-types";

interface DiagnosisClarityCardProps {
  incidentId: string;
  diagnoses: DiagnosisSummary[];
  saving: boolean;
  aiEligibleForProject: boolean;
  lastOrchestration: OrchestrationRunSummary | null;
  onAnalyze: (incidentId: string, forceRefresh: boolean) => Promise<void>;
  onOrchestrate: (incidentId: string) => Promise<void>;
}

export function DiagnosisClarityCard({
  incidentId,
  diagnoses,
  saving,
  aiEligibleForProject,
  lastOrchestration,
  onAnalyze,
  onOrchestrate,
}: DiagnosisClarityCardProps): ReactElement {
  const latest = diagnoses[0] ?? null;

  return (
    <div className="status-card" aria-label="Two-Layer Clarity Diagnosis">
      <div className="status-row">
        <div>
          <h3>Diagnosis &amp; Controlled Reproduction</h3>
          <p className="subtitle">
            Layer 1: Plain-language clarity (0 AI tokens deterministic rules first)
          </p>
        </div>
        <div className="inline-form">
          <button
            type="button"
            className="primary"
            disabled={saving}
            onClick={() => {
              void onAnalyze(incidentId, Boolean(latest));
            }}
          >
            {latest ? "Re-run Analysis" : "Run Deterministic Analysis"}
          </button>
          <button
            type="button"
            disabled={saving || !aiEligibleForProject}
            title={
              aiEligibleForProject
                ? "Run bounded 4-role ₹0 free AI orchestration"
                : "Enable AI Diagnosis, Free AI Enabled, and Outbound Consent in Project Controls first"
            }
            onClick={() => {
              void onOrchestrate(incidentId);
            }}
          >
            Investigate with Free AI
          </button>
        </div>
      </div>

      {lastOrchestration && lastOrchestration.incident_id === incidentId && (
        <div className="status-row">
          <div>
            <span className={`badge ${lastOrchestration.status === "completed" ? "ok" : "warn"}`}>
              ORCHESTRATOR: {lastOrchestration.status.toUpperCase()}
            </span>{" "}
            <span>
              Topology: {lastOrchestration.topology} · Roles executed:{" "}
              {String(lastOrchestration.roles_executed)}
            </span>
            {lastOrchestration.queued_reason && (
              <div className="subtitle">{lastOrchestration.queued_reason}</div>
            )}
            {lastOrchestration.generated_repair_id && (
              <div className="subtitle">
                <span className="badge ok">
                  AI REPAIR STAGED ({lastOrchestration.generated_repair_status ?? "planned"})
                </span>{" "}
                Inspect Patch #{lastOrchestration.generated_repair_id.slice(0, 8)} in Repairs &amp;
                Recovery tab before approving.
              </div>
            )}
            {lastOrchestration.generated_repair_error && (
              <div className="subtitle">
                AI repair rejected by safety guard: {lastOrchestration.generated_repair_error}
              </div>
            )}
          </div>
        </div>
      )}

      {!latest ? (
        <p className="subtitle">
          No diagnosis persisted yet. Click Run Deterministic Analysis to evaluate linked evidence.
        </p>
      ) : (
        <div>
          <div className="checkbox-bar">
            <span className="badge warn">DERIVED HYPOTHESIS ({latest.source.toUpperCase()})</span>
            <span className="badge">{latest.signature_id}</span>
            <span className={`badge ${latest.is_uncertain ? "warn" : "ok"}`}>
              Confidence: {String(Math.round(latest.confidence * 100))}%
              {latest.is_uncertain ? " (Uncertain)" : ""}
            </span>
          </div>

          <div className="status-row">
            <div>
              <strong>What broke:</strong> {latest.what_broke}
            </div>
          </div>
          <div className="status-row">
            <div>
              <strong>Why:</strong> {latest.why}
            </div>
          </div>
          <div className="status-row">
            <div>
              <strong>Next step:</strong> {latest.next_step}
            </div>
          </div>

          {latest.is_uncertain && latest.missing_evidence.length > 0 && (
            <div className="status-row">
              <div>
                <span className="badge warn">INCOMPLETE EVIDENCE</span>{" "}
                <strong>Missing context:</strong> {latest.missing_evidence.join(" · ")}
              </div>
            </div>
          )}

          <div className="status-row">
            <div>
              <strong>Controlled Reproduction Plan:</strong>{" "}
              <span className={`badge ${latest.reproduction_plan.reproducible ? "ok" : "warn"}`}>
                {latest.reproduction_plan.mode}
              </span>{" "}
              {latest.reproduction_plan.command ? (
                <code>{latest.reproduction_plan.command}</code>
              ) : (
                <span>No command suggested</span>
              )}
              <div className="subtitle">
                {latest.reproduction_plan.rationale}
                {latest.reproduction_plan.blocked_reason
                  ? ` — Blocked: ${latest.reproduction_plan.blocked_reason}`
                  : ""}
              </div>
            </div>
          </div>

          {latest.hypotheses.length > 0 && (
            <div>
              <h4>Derived Hypotheses &amp; Evidence Citations</h4>
              {latest.hypotheses.map((hyp, index) => (
                <div key={`${hyp.title}-${String(index)}`} className="status-row">
                  <div>
                    <div>
                      <span className="badge warn">HYPOTHESIS ({hyp.likelihood})</span>{" "}
                      <strong>{hyp.title}</strong>
                    </div>
                    <div>{hyp.rationale}</div>
                    <div className="subtitle">
                      Cited evidence_refs:{" "}
                      {hyp.evidence_refs.length > 0
                        ? hyp.evidence_refs.map((id) => id.slice(0, 8)).join(", ")
                        : "None"}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
