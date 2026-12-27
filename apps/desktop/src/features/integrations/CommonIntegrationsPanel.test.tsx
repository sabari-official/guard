import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { McpGatewayStatusResponse } from "@guardian/shared-types";
import { CommonIntegrationsPanel } from "./CommonIntegrationsPanel";

const GATEWAY_STATUS: McpGatewayStatusResponse = {
  gateway_ready: true,
  transport: "stdio",
  opted_in_project_count: 1,
  total_project_count: 2,
  readonly_tools: [
    {
      name: "guardian.get_project_health",
      scope: "health",
      description: "Read self-health and project resources.",
    },
  ],
  clients: [],
  projects: [
    {
      project_id: "proj-1",
      project_name: "DriverFatigueAI",
      root_path: "D:/Projects/DriverFatigueAI",
      mcp_enabled: true,
      enabled_scopes: ["health", "incidents"],
    },
    {
      project_id: "proj-2",
      project_name: "Eye Game",
      root_path: "D:/Projects/EyeGame",
      mcp_enabled: false,
      enabled_scopes: ["health"],
    },
  ],
};

describe("CommonIntegrationsPanel", () => {
  it("loads Common and Project-Scoped MCP configs, toggles opt-in, and verifies MCP", async () => {
    const onLoadCommonConfig = vi.fn().mockResolvedValue({
      scope_mode: "common",
      project_id: null,
      client_id: "antigravity",
      display_name: "Antigravity IDE",
      transport: "stdio",
      config_path_hint: "~/.gemini/antigravity/mcp_config.json",
      config_json: '{"mcpServers":{"guardian":{"command":"python"}}}',
      opted_in_project_count: 1,
      total_project_count: 2,
      projects: GATEWAY_STATUS.projects,
    });
    const onRefreshGatewayStatus = vi.fn().mockResolvedValue(undefined);
    const onUpdateProjectMcp = vi.fn().mockResolvedValue(undefined);
    const onTestProjectMcp = vi.fn().mockResolvedValue({
      tool_name: "guardian.get_project_health",
      project_id: "proj-1",
      scope_used: "health",
      data: {},
    });

    render(
      <CommonIntegrationsPanel
        gatewayStatus={GATEWAY_STATUS}
        saving={false}
        onLoadCommonConfig={onLoadCommonConfig}
        onRefreshGatewayStatus={onRefreshGatewayStatus}
        onUpdateProjectMcp={onUpdateProjectMcp}
        onTestProjectMcp={onTestProjectMcp}
      />,
    );

    await waitFor(() => {
      expect(onLoadCommonConfig).toHaveBeenCalledWith("antigravity", null);
    });
    expect(screen.getByText(/1 \/ 2 Projects Opted-In/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Config Mode:"), { target: { value: "proj-1" } });
    await waitFor(() => {
      expect(onLoadCommonConfig).toHaveBeenCalledWith("antigravity", "proj-1");
    });

    fireEvent.click(screen.getByRole("button", { name: "Enable MCP" }));
    expect(onUpdateProjectMcp).toHaveBeenCalledWith("proj-2", { mcp_enabled: true });

    const verifyButtons = screen.getAllByRole("button", { name: "Verify MCP" });
    const firstVerify = verifyButtons[0];
    expect(firstVerify).toBeDefined();
    if (firstVerify) {
      fireEvent.click(firstVerify);
    }
    await waitFor(() => {
      expect(onTestProjectMcp).toHaveBeenCalledWith("proj-1");
    });
    expect(screen.getByText(/MCP OK for DriverFatigueAI/)).toBeInTheDocument();
  });
});
