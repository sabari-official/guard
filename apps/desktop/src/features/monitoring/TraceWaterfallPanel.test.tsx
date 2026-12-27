import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { OtlpTraceSummary } from "@guardian/shared-types";
import { TraceWaterfallPanel } from "./TraceWaterfallPanel";

const SAMPLE_TRACES: OtlpTraceSummary[] = [
  {
    trace_id: "4bf92f3577b34da6a3ce929d0e0e4736",
    service_name: "checkout-api",
    root_span: "GET /checkout",
    total_duration_ms: 50,
    has_error: true,
    started_at: "2026-12-14T10:00:00Z",
    spans: [
      {
        trace_id: "4bf92f3577b34da6a3ce929d0e0e4736",
        span_id: "00f067aa0ba902b7",
        parent_span_id: null,
        service_name: "checkout-api",
        span_name: "GET /checkout",
        severity: "info",
        duration_ms: 50,
        offset_ms: 0,
        status: "OK",
        summary: "GET /checkout (50ms)",
        observed_at: "2026-12-14T10:00:00Z",
        attributes: {},
      },
      {
        trace_id: "4bf92f3577b34da6a3ce929d0e0e4736",
        span_id: "11f067aa0ba902b8",
        parent_span_id: "00f067aa0ba902b7",
        service_name: "checkout-api",
        span_name: "db.query",
        severity: "error",
        duration_ms: 35,
        offset_ms: 10,
        status: "ERROR",
        summary: "DB query failed",
        observed_at: "2026-12-14T10:00:00Z",
        attributes: {},
      },
    ],
  },
  {
    trace_id: "99992f3577b34da6a3ce929d0e0e4700",
    service_name: "auth-api",
    root_span: "POST /health",
    total_duration_ms: 12,
    has_error: false,
    started_at: "2026-12-14T10:01:00Z",
    spans: [
      {
        trace_id: "99992f3577b34da6a3ce929d0e0e4700",
        span_id: "22f067aa0ba902b9",
        parent_span_id: null,
        service_name: "auth-api",
        span_name: "POST /health",
        severity: "info",
        duration_ms: 12,
        offset_ms: 0,
        status: "OK",
        summary: "POST /health (12ms)",
        observed_at: "2026-12-14T10:01:00Z",
        attributes: {},
      },
    ],
  },
];

describe("TraceWaterfallPanel", () => {
  it("renders trace waterfall spans and allows switching active trace", () => {
    render(<TraceWaterfallPanel traces={SAMPLE_TRACES} otlpEnabled={true} />);

    expect(screen.getByText(/Local OTLP Trace Waterfall \(2\)/)).toBeInTheDocument();
    expect(screen.getByText(/db\.query/)).toBeInTheDocument();
    expect(screen.getByText(/\+10ms · 35ms/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /POST \/health/ }));
    expect(screen.getByText(/Total 12ms/)).toBeInTheDocument();
  });
});
