import { type ReactElement, useState } from "react";
import type { OtlpTraceSummary } from "@guardian/shared-types";

interface TraceWaterfallPanelProps {
  traces: OtlpTraceSummary[];
  otlpEnabled: boolean;
}

export function TraceWaterfallPanel({
  traces,
  otlpEnabled,
}: TraceWaterfallPanelProps): ReactElement {
  const [selectedTraceId, setSelectedTraceId] = useState<string | null>(
    traces[0]?.trace_id ?? null,
  );

  const activeTrace =
    (selectedTraceId ? traces.find((t) => t.trace_id === selectedTraceId) : null) ??
    traces[0] ??
    null;

  return (
    <div className="status-card">
      <div className="section-head">
        <h3>Local OTLP Trace Waterfall ({traces.length})</h3>
        <span className="subtitle">
          {otlpEnabled
            ? "Loopback OTLP/HTTP traces & spans (secret-redacted)"
            : "Enable Local OTLP in Project Controls to ingest local traces"}
        </span>
      </div>

      {traces.length === 0 ? (
        <p className="empty-note">
          {otlpEnabled
            ? "No OTLP traces ingested yet. Send spans to /api/v1/telemetry/otlp/v1/traces or loopback :4318."
            : "Local OTLP trace collection is off for this project."}
        </p>
      ) : (
        <div className="trace-waterfall-layout">
          <div className="trace-list">
            {traces.map((trace) => (
              <button
                key={trace.trace_id}
                type="button"
                className={`trace-select-row${
                  activeTrace?.trace_id === trace.trace_id ? " active" : ""
                }`}
                onClick={() => {
                  setSelectedTraceId(trace.trace_id);
                }}
              >
                <div>
                  <strong>{trace.root_span}</strong>
                  <div className="subtitle mono-num">
                    {trace.service_name} · {trace.trace_id.slice(0, 12)} ·{" "}
                    {String(trace.spans.length)} span(s)
                  </div>
                </div>
                <span className={`badge ${trace.has_error ? "locked" : "ok"} mono-num`}>
                  {trace.has_error ? "ERR" : "OK"} · {String(trace.total_duration_ms)}ms
                </span>
              </button>
            ))}
          </div>

          {activeTrace && (
            <div className="trace-spans-panel" aria-label="Selected trace spans">
              <div className="status-row">
                <span className="mono-num">
                  Trace <strong>{activeTrace.trace_id}</strong> · {activeTrace.service_name}
                </span>
                <span className="subtitle mono-num">
                  Total {String(activeTrace.total_duration_ms)}ms
                </span>
              </div>
              {activeTrace.spans.map((span) => {
                const denom = Math.max(activeTrace.total_duration_ms, span.duration_ms, 1);
                const leftPct = Math.min(92, Math.max(0, (span.offset_ms / denom) * 100));
                const widthPct = Math.min(
                  100 - leftPct,
                  Math.max(4, ((span.duration_ms || 1) / denom) * 100),
                );
                const isErr =
                  span.status === "ERROR" ||
                  span.severity === "error" ||
                  span.severity === "critical";
                return (
                  <div key={span.span_id} className="trace-span-row">
                    <div className="trace-span-meta">
                      <span className="mono-num">
                        {span.parent_span_id ? "↳ " : ""}
                        {span.span_name}
                      </span>
                      <span className="subtitle mono-num">
                        +{String(span.offset_ms)}ms · {String(span.duration_ms)}ms
                      </span>
                    </div>
                    <div className="trace-span-track">
                      <div
                        className={`trace-span-bar ${isErr ? "error" : "ok"}`}
                        style={{ left: `${String(leftPct)}%`, width: `${String(widthPct)}%` }}
                        title={span.summary}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
