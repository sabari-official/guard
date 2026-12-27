import { type ReactElement, useState } from "react";
import type {
  DiagnosisSummary,
  IncidentSummary,
  OrchestrationRunSummary,
  RepairPlanSummary,
  VerificationRunSummary,
} from "@guardian/shared-types";

export type FlightStageId = "probe" | "triage" | "diagnose" | "sandbox" | "gate";

interface FlightRecorderRailProps {
  incident?: IncidentSummary | null;
  evidenceCount?: number;
  diagnosis?: DiagnosisSummary | null;
  orchestration?: OrchestrationRunSummary | null;
  verification?: VerificationRunSummary | null;
  repair?: RepairPlanSummary | null;
  running?: boolean;
}

export function FlightRecorderRail({
  incident = null,
  evidenceCount = 0,
  diagnosis = null,
  orchestration = null,
  verification = null,
  repair = null,
  running = false,
}: FlightRecorderRailProps): ReactElement {
  const [selectedStage, setSelectedStage] = useState<FlightStageId>("probe");

  const hasProbe = incident !== null || evidenceCount > 0;
  const hasTriage = diagnosis !== null || orchestration !== null;
  const hasDiagnose = diagnosis !== null;
  const hasSandbox = verification !== null;

  const nodes: Array<{
    id: FlightStageId;
    step: string;
    label: string;
    stateText: string;
    done: boolean;
    active: boolean;
  }> = [
    {
      id: "probe",
      step: "01 // PROBE",
      label: "Observe Host",
      stateText: hasProbe ? `${String(evidenceCount)} evidence` : "Watching",
      done: hasProbe,
      active: running && !hasProbe,
    },
    {
      id: "triage",
      step: "02 // TRIAGE",
      label: "Rules / AI Route",
      stateText: orchestration
        ? `${orchestration.provider_name ?? "local"} (${String(orchestration.roles_executed)}r)`
        : hasTriage
          ? "0t local"
          : "Pending",
      done: hasTriage,
      active: running && hasProbe && !hasTriage,
    },
    {
      id: "diagnose",
      step: "03 // DIAGNOSE",
      label: "Root Cause",
      stateText: diagnosis ? `${String(Math.round(diagnosis.confidence * 100))}% conf` : "Pending",
      done: hasDiagnose,
      active: running && hasTriage && !hasDiagnose,
    },
    {
      id: "sandbox",
      step: "04 // SANDBOX",
      label: "Docker Verify",
      stateText: verification ? verification.status.toUpperCase() : "Not Run",
      done: verification?.status === "passed",
      active: running && hasDiagnose && !hasSandbox,
    },
    {
      id: "gate",
      step: "05 // HASH GATE",
      label: "Human Approval",
      stateText: repair ? repair.status : "No Patch",
      done: repair?.status === "applied",
      active: repair?.status === "awaiting_approval",
    },
  ];

  let detailHeading = "01 // Observed Host Probe";
  let detailBody = incident
    ? `Incident "${incident.title}" (${incident.severity}, ${String(incident.occurrence_count)}x) backed by ${String(evidenceCount)} redacted AI-free observation(s).`
    : "No incident selected yet. Local watchers collect redacted evidence before any AI step.";

  if (selectedStage === "triage") {
    detailHeading = "02 // Hybrid Triage & Cost Guard";
    detailBody = orchestration
      ? `Topology: ${orchestration.topology} · Provider: ${orchestration.provider_name ?? "deterministic-local"} · Model: ${orchestration.model_id ?? "local-rules"} · Latency: ${String(orchestration.latency_ms)} ms`
      : "Deterministic rule engine checked first at 0 API tokens; Free AI activates only when policy permits and rules are uncertain.";
  } else if (selectedStage === "diagnose") {
    detailHeading = "03 // Grounded Hypothesis";
    detailBody = diagnosis
      ? `[${diagnosis.source.toUpperCase()}] ${diagnosis.what_broke} — Next step: ${diagnosis.next_step}`
      : "Run Deterministic Analysis or Free AI Orchestration to synthesize a grounded diagnosis.";
  } else if (selectedStage === "sandbox") {
    detailHeading = "04 // Isolated Docker Verification";
    detailBody = verification
      ? `Command "${verification.command}" -> ${verification.status.toUpperCase()} (${String(verification.passed_count)} passed, ${String(verification.failed_count)} failed, ${String(verification.skipped_tests.length)} skipped).`
      : "Candidate fixes execute inside a non-root ephemeral sandbox with network=none before reaching the Hash Gate.";
  } else if (selectedStage === "gate") {
    detailHeading = "05 // SHA-256 Hash-Bound Human Airlock";
    detailBody = repair
      ? `Repair "${repair.rationale}" (${repair.risk_class} risk) is ${repair.status}. Rollback: ${repair.rollback_plan}.`
      : "Host source files remain untouched until a sandbox-verified patch is staged and explicitly hash-signed by you.";
  }

  return (
    <div className="airlock-chassis" aria-label="Execution Flight Recorder">
      <div className="airlock-plate">
        <div className="status-row">
          <strong>Pipeline Flight Recorder</strong>
          <span className="subtitle">Click any stage to inspect evidence &amp; guardrails</span>
        </div>
        <div className="flight-rail" role="group" aria-label="Pipeline execution stages">
          {nodes.map((node) => (
            <button
              key={node.id}
              type="button"
              aria-pressed={selectedStage === node.id}
              className={`flight-node ${selectedStage === node.id ? "selected" : ""} ${node.done ? "done" : ""} ${node.active ? "active-run" : ""}`}
              onClick={() => {
                setSelectedStage(node.id);
              }}
            >
              <span className="flight-node-step">{node.step}</span>
              <strong>{node.label}</strong>
              <span className="subtitle mono-num">{node.stateText}</span>
            </button>
          ))}
        </div>
        <div className="status-row">
          <div>
            <strong>{detailHeading}</strong>
            <div className="subtitle">{detailBody}</div>
          </div>
        </div>
      </div>
    </div>
  );
}
