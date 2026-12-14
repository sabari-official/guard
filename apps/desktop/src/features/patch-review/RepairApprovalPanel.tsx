import { type ReactElement, useEffect, useState } from "react";
import type {
  RepairDetailResponse,
  RepairPlanSummary,
  VersioningMode,
  VersionRecordSummary,
} from "@guardian/shared-types";

interface RepairApprovalPanelProps {
  repairs: RepairPlanSummary[];
  versions: VersionRecordSummary[];
  defaultVersioningMode: VersioningMode;
  saving: boolean;
  onLoadRepairDetail: (repairId: string) => Promise<RepairDetailResponse>;
  onRebaseRepair: (repairId: string) => Promise<void>;
  onApproveRepair: (repairId: string, patchSha256: string, mode: VersioningMode) => Promise<void>;
  onRejectRepair: (repairId: string) => Promise<void>;
  onRollbackRepair: (repairId: string) => Promise<void>;
}

function riskBadgeClass(risk: RepairPlanSummary["risk_class"]): string {
  if (risk === "high" || risk === "unknown") return "locked";
  if (risk === "medium") return "warn";
  return "ok";
}

function repairStatusClass(status: RepairPlanSummary["status"]): string {
  if (status === "applied" || status === "awaiting_approval") return "ok";
  if (status === "rolled_back" || status === "recommend_only") return "warn";
  return "locked";
}

export function RepairApprovalPanel({
  repairs,
  versions,
  defaultVersioningMode,
  saving,
  onLoadRepairDetail,
  onRebaseRepair,
  onApproveRepair,
  onRejectRepair,
  onRollbackRepair,
}: RepairApprovalPanelProps): ReactElement {
  const [selectedId, setSelectedId] = useState<string | null>(repairs[0]?.id ?? null);
  const [detail, setDetail] = useState<RepairDetailResponse | null>(null);
  const [mode, setMode] = useState<VersioningMode>(defaultVersioningMode);
  const [detailError, setDetailError] = useState<string | null>(null);

  const activeRepairId =
    selectedId && repairs.some((item) => item.id === selectedId)
      ? selectedId
      : (repairs[0]?.id ?? null);

  useEffect(() => {
    if (!activeRepairId) return;
    let cancelled = false;
    void onLoadRepairDetail(activeRepairId)
      .then((res) => {
        if (!cancelled) {
          setDetail(res);
          setDetailError(null);
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setDetailError(error instanceof Error ? error.message : "Failed to load repair detail.");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [activeRepairId, repairs, onLoadRepairDetail]);

  return (
    <div>
      <div className="status-card" aria-label="Candidate Repairs">
        <h3>Candidate Repairs &amp; Human Approvals ({repairs.length})</h3>
        {repairs.length === 0 ? (
          <p className="subtitle">No repair packages generated for this project yet.</p>
        ) : (
          repairs.map((rep) => (
            <div key={rep.id} className="status-row">
              <div>
                <strong>{rep.rationale}</strong>
                <div className="subtitle">
                  Files: {String(rep.files_changed)} · Lines: {String(rep.lines_changed)} · Base FP:{" "}
                  {rep.baseline_fingerprint_sha256.slice(0, 12)}
                </div>
              </div>
              <div className="inline-form">
                <span className={`badge ${riskBadgeClass(rep.risk_class)}`}>
                  Risk: {rep.risk_class}
                </span>
                <span className={`badge ${repairStatusClass(rep.status)}`}>{rep.status}</span>
                <button
                  type="button"
                  onClick={() => {
                    setSelectedId(rep.id);
                  }}
                >
                  Inspect Patch
                </button>
              </div>
            </div>
          ))
        )}
      </div>

      {detailError && <p className="subtitle">{detailError}</p>}

      {activeRepairId && detail && detail.repair.id === activeRepairId && (
        <div className="status-card" aria-label="Patch Review and Hash-Bound Approval">
          <div className="status-row">
            <div>
              <h3>Patch Review · {detail.repair.risk_class.toUpperCase()} Risk</h3>
              <p className="subtitle">
                Rollback Plan: {detail.repair.rollback_plan}
                {detail.latest_patch
                  ? ` · SHA-256: ${detail.latest_patch.patch_sha256.slice(0, 16)}`
                  : ""}
              </p>
            </div>
            <div className="inline-form">
              <label htmlFor="repair-versioning-mode">Git Mode:</label>
              <select
                id="repair-versioning-mode"
                value={mode}
                disabled={saving || detail.repair.status !== "awaiting_approval"}
                onChange={(e) => {
                  setMode(e.target.value as VersioningMode);
                }}
              >
                <option value="surgical-commit">Surgical Commit + Tag</option>
                <option value="repair-branch">Dedicated Repair Branch</option>
                <option value="snapshot-only">Apply + Snapshot Only</option>
              </select>
            </div>
          </div>

          {detail.latest_patch && (
            <div className="diff-surface" role="region" aria-label="Candidate patch diff">
              {detail.latest_patch.diff_text.split("\n").map((line, lineIdx) => {
                let kind = "";
                if (line.startsWith("+") && !line.startsWith("+++")) kind = "add";
                else if (line.startsWith("-") && !line.startsWith("---")) kind = "del";
                else if (line.startsWith("@@")) kind = "hunk";
                return (
                  <span
                    key={`${String(lineIdx)}-${line.slice(0, 16)}`}
                    className={`diff-line ${kind}`}
                  >
                    <span className="diff-gutter" aria-hidden="true">
                      {String(lineIdx + 1)}
                    </span>
                    <span>{line || " "}</span>
                  </span>
                );
              })}
            </div>
          )}

          <div className="inline-form">
            {detail.repair.status === "awaiting_approval" && detail.latest_patch && (
              <>
                <button
                  type="button"
                  className="primary"
                  disabled={saving}
                  onClick={() => {
                    if (!detail.latest_patch) return;
                    void onApproveRepair(detail.repair.id, detail.latest_patch.patch_sha256, mode);
                  }}
                >
                  Approve Hash &amp; Apply Locally
                </button>
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => void onRebaseRepair(detail.repair.id)}
                >
                  Re-check / 3-Way Rebase
                </button>
                <button
                  type="button"
                  className="danger"
                  disabled={saving}
                  onClick={() => void onRejectRepair(detail.repair.id)}
                >
                  Reject
                </button>
              </>
            )}

            {detail.repair.status === "applied" && (
              <button
                type="button"
                className="danger"
                disabled={saving}
                onClick={() => void onRollbackRepair(detail.repair.id)}
              >
                1-Click Undo / Rollback
              </button>
            )}

            {detail.repair.status === "recommend_only" && (
              <span className="badge warn">
                High/Unknown Risk — Manual Review Only (Auto-Apply Blocked)
              </span>
            )}
          </div>
        </div>
      )}

      <div className="status-card" aria-label="Local Git Version History">
        <h3>Local Git Version History ({versions.length})</h3>
        {versions.length === 0 ? (
          <p className="subtitle">No local Guardian version commits or snapshots applied yet.</p>
        ) : (
          versions.map((ver) => (
            <div key={ver.id} className="status-row">
              <div>
                <strong>{ver.versioning_mode}</strong>
                {ver.git_branch ? ` · Branch: ${ver.git_branch}` : ""}
                {ver.git_tag ? ` · Tag: ${ver.git_tag}` : ""}
                <div className="subtitle">
                  Commit: {ver.git_commit_sha ?? "Snapshot only"} · Remote Push:{" "}
                  {ver.pushed_to_remote ? "Yes" : "Never (Local Only)"}
                </div>
              </div>
              <span className="badge ok">LOCAL VERSION</span>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
