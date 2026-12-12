import { afterEach, describe, expect, it, vi } from "vitest";
import {
  fetchHealth,
  fetchPreferences,
  GuardianApiError,
  resolveLoopbackBaseUrl,
  updatePreferences,
} from "./client";

describe("resolveLoopbackBaseUrl", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("allows loopback http URLs", () => {
    expect(resolveLoopbackBaseUrl("http://127.0.0.1:8765/")).toBe("http://127.0.0.1:8765");
    expect(resolveLoopbackBaseUrl("http://localhost:8765")).toBe("http://localhost:8765");
  });

  it("rejects non-loopback hosts", () => {
    expect(() => resolveLoopbackBaseUrl("https://example.com")).toThrow();
    expect(() => resolveLoopbackBaseUrl("http://192.168.1.50:8765")).toThrow();
  });
});

describe("fetchHealth", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("parses structured ErrorResponse on failure", async () => {
    const mockFetch = vi
      .fn<(input: RequestInfo | URL, init?: RequestInit) => Promise<Response>>()
      .mockResolvedValue(
        new Response(
          JSON.stringify({
            code: "PROVIDER_UNAVAILABLE",
            message: "Service starting",
            correlation_id: "corr-99",
            details: [],
          }),
          { status: 503, headers: { "Content-Type": "application/json" } },
        ),
      );
    vi.stubGlobal("fetch", mockFetch);

    await expect(fetchHealth("http://127.0.0.1:8765")).rejects.toMatchObject({
      name: "GuardianApiError",
      code: "PROVIDER_UNAVAILABLE",
      correlationId: "corr-99",
      status: 503,
    } satisfies Partial<GuardianApiError>);
  });
});

describe("authenticated preferences endpoints", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("sends Bearer token on fetchPreferences and updatePreferences", async () => {
    const mockFetch = vi
      .fn<(input: RequestInfo | URL, init?: RequestInit) => Promise<Response>>()
      .mockImplementation(() =>
        Promise.resolve(
          new Response(
            JSON.stringify({
              start_with_windows: false,
              minimize_to_tray: true,
              theme: "high-contrast",
              reduced_motion: true,
              default_log_retention_days: 14,
              pause_sandbox_on_battery: true,
              battery_pause_threshold_pct: 25,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        ),
      );
    vi.stubGlobal("fetch", mockFetch);

    await fetchPreferences({ baseUrl: "http://127.0.0.1:9001", authToken: "tok-123" });
    await updatePreferences(
      { theme: "high-contrast" },
      { baseUrl: "http://127.0.0.1:9001", authToken: "tok-123" },
    );

    expect(mockFetch).toHaveBeenCalledTimes(2);
    const firstCallHeaders = mockFetch.mock.calls[0]?.[1]?.headers as Headers;
    expect(firstCallHeaders.get("Authorization")).toBe("Bearer tok-123");
  });
});
