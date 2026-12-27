import { type ReactElement, useEffect, useState } from "react";
import type {
  CommonIdeConfigResponse,
  IdeClientId,
  McpGatewayStatusResponse,
  McpToolInvokeResponse,
  McpToolScope,
} from "@guardian/shared-types";

interface CommonIntegrationsPanelProps {
  gatewayStatus: McpGatewayStatusResponse | null;
  saving: boolean;
  onLoadCommonConfig: (
    clientId: IdeClientId,
    projectId?: string | null,
  ) => Promise<CommonIdeConfigResponse>;
  onRefreshGatewayStatus: () => Promise<void>;
  onUpdateProjectMcp: (
    projectId: string,
    patch: { mcp_enabled?: boolean; toggle_scope?: { scope: McpToolScope; enabled: boolean } },
  ) => Promise<void>;
  onTestProjectMcp: (projectId: string) => Promise<McpToolInvokeResponse>;
}

const IDE_OPTIONS: Array<{ id: IdeClientId; label: string }> = [
  { id: "vscode", label: "VS Code" },
  { id: "cursor", label: "Cursor" },
  { id: "antigravity", label: "Antigravity IDE" },
  { id: "claude-code", label: "Claude Code" },
  { id: "opencode", label: "OpenCode" },
];

const ALL_SCOPES: Array<{ id: McpToolScope; label: string }> = [
  { id: "health", label: "Health" },
  { id: "incidents", label: "Incidents" },
  { id: "evidence", label: "Evidence" },
  { id: "diagnosis", label: "Diagnosis" },
  { id: "pending_diffs", label: "Pending Diffs" },
];

export function CommonIntegrationsPanel({
  gatewayStatus,
  saving,
  onLoadCommonConfig,
  onRefreshGatewayStatus,
  onUpdateProjectMcp,
  onTestProjectMcp,
}: CommonIntegrationsPanelProps): ReactElement {
  const [clientId, setClientId] = useState<IdeClientId>("antigravity");
  const [scopeProjectId, setScopeProjectId] = useState<string>("");
  const [snippet, setSnippet] = useState<CommonIdeConfigResponse | null>(null);
  const [copied, setCopied] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [probeMsg, setProbeMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [probingId, setProbingId] = useState<string | null>(null);

  const projects = gatewayStatus?.projects ?? [];

  useEffect(() => {
    let cancelled = false;
    void onLoadCommonConfig(clientId, scopeProjectId || null)
      .then((res) => {
        if (!cancelled) {
          setSnippet(res);
          setErrorMsg(null);
          setCopied(false);
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setErrorMsg(error instanceof Error ? error.message : "Failed to load IDE MCP config.");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [clientId, scopeProjectId, gatewayStatus?.opted_in_project_count, onLoadCommonConfig]);

  const handleCopy = (): void => {
    if (!snippet) return;
    if ("clipboard" in navigator) {
      void navigator.clipboard.writeText(snippet.config_json).then(() => {
        setCopied(true);
      });
    }
  };

  const handleVerifyProject = async (projectId: string, projectName: string): Promise<void> => {
    setProbingId(projectId);
    setProbeMsg(null);
    try {
      const res = await onTestProjectMcp(projectId);
      setProbeMsg({
        ok: true,
        text: `MCP OK for ${projectName}: '${res.tool_name}' succeeded under scope '${res.scope_used}'.`,
      });
    } catch (error: unknown) {
      setProbeMsg({
        ok: false,
        text:
          error instanceof Error
            ? `MCP check for ${projectName}: ${error.message}`
            : `MCP check failed for ${projectName}.`,
      });
    } finally {
      setProbingId(null);
    }
  };

  return (
    <div className="overview-stack" aria-label="Common and Project-Wise IDE MCP Integrations">
      <div className="status-card">
        <div className="section-head">
          <div>
            <h3>Centralized IDE &amp; MCP Configuration Hub</h3>
            <p className="subtitle">
              All project MCP permissions, scopes, and IDE config snippets are managed here in one
              place. Generate one Common multi-project config or lock a snippet to one workspace.
            </p>
          </div>
          <div className="inline-form">
            <span
              className={`badge ${
                gatewayStatus && gatewayStatus.opted_in_project_count > 0 ? "ok" : "warn"
              }`}
            >
              {gatewayStatus
                ? `${String(gatewayStatus.opted_in_project_count)} / ${String(
                    gatewayStatus.total_project_count,
                  )} Projects Opted-In`
                : "Checking Gateway..."}
            </span>
            <button type="button" disabled={saving} onClick={() => void onRefreshGatewayStatus()}>
              Refresh MCP
            </button>
          </div>
        </div>

        <div className="inline-form" style={{ marginTop: "0.75rem", flexWrap: "wrap" }}>
          <label htmlFor="common-mcp-scope">Config Mode:</label>
          <select
            id="common-mcp-scope"
            value={scopeProjectId}
            onChange={(e) => {
              setScopeProjectId(e.target.value);
            }}
          >
            <option value="">Common (All Opted-In Workspaces)</option>
            {projects.map((p) => (
              <option key={p.project_id} value={p.project_id}>
                Project Only: {p.project_name}
              </option>
            ))}
          </select>

          <label htmlFor="common-ide-client">IDE Client:</label>
          <select
            id="common-ide-client"
            value={clientId}
            onChange={(e) => {
              setClientId(e.target.value as IdeClientId);
            }}
          >
            {IDE_OPTIONS.map((opt) => (
              <option key={opt.id} value={opt.id}>
                {opt.label}
              </option>
            ))}
          </select>

          <button type="button" className="primary" disabled={!snippet} onClick={handleCopy}>
            {copied ? "Copied!" : "Copy IDE MCP Config"}
          </button>
        </div>

        {errorMsg && <p className="subtitle">{errorMsg}</p>}

        {snippet && (
          <div style={{ marginTop: "0.75rem" }}>
            <p className="subtitle">
              Mode:{" "}
              <strong>
                {snippet.scope_mode === "common" ? "Common (Multi-Project)" : "Project-Scoped"}
              </strong>{" "}
              · Target file for <strong>{snippet.display_name}</strong>:{" "}
              <code>{snippet.config_path_hint}</code>
            </p>
            <pre aria-label="Generated Common IDE MCP Config JSON">{snippet.config_json}</pre>
          </div>
        )}
      </div>

      <div className="status-card" aria-label="Project MCP Opt-In Controls">
        <div className="section-head">
          <h3>Project MCP Access &amp; Scopes ({projects.length})</h3>
          <span className="subtitle">
            Toggle MCP and exact read-only scopes per project (disabled projects remain blocked)
          </span>
        </div>
        {probeMsg && (
          <div
            className={`toast-inline ${probeMsg.ok ? "ok" : "err"}`}
            role="status"
            style={{ marginBottom: "0.6rem" }}
          >
            {probeMsg.text}
          </div>
        )}
        {projects.length === 0 ? (
          <p className="empty-note">Register a project workspace first to enable MCP access.</p>
        ) : (
          projects.map((proj) => (
            <div
              key={proj.project_id}
              className="status-row"
              style={{ flexDirection: "column", alignItems: "stretch", gap: "0.55rem" }}
            >
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  gap: "0.75rem",
                  flexWrap: "wrap",
                }}
              >
                <div>
                  <strong>{proj.project_name}</strong>{" "}
                  <span className="subtitle mono">{proj.root_path}</span>
                </div>
                <div className="inline-form">
                  <span className={`badge ${proj.mcp_enabled ? "ok" : "warn"}`}>
                    {proj.mcp_enabled ? "ENABLED" : "OFF"}
                  </span>
                  <button
                    type="button"
                    disabled={saving}
                    onClick={() =>
                      void onUpdateProjectMcp(proj.project_id, { mcp_enabled: !proj.mcp_enabled })
                    }
                  >
                    {proj.mcp_enabled ? "Disable MCP" : "Enable MCP"}
                  </button>
                  <button
                    type="button"
                    disabled={saving || probingId === proj.project_id}
                    onClick={() => void handleVerifyProject(proj.project_id, proj.project_name)}
                  >
                    {probingId === proj.project_id ? "Testing..." : "Verify MCP"}
                  </button>
                </div>
              </div>

              <div className="checkbox-bar" aria-label={`MCP scopes for ${proj.project_name}`}>
                {ALL_SCOPES.map((sc) => {
                  const active = proj.enabled_scopes.includes(sc.id);
                  return (
                    <label
                      key={sc.id}
                      className={`checkbox-pill ${active ? "checked" : ""}`}
                      style={{ cursor: saving ? "not-allowed" : "pointer" }}
                    >
                      <input
                        type="checkbox"
                        disabled={saving}
                        checked={active}
                        onChange={(e) =>
                          void onUpdateProjectMcp(proj.project_id, {
                            toggle_scope: { scope: sc.id, enabled: e.target.checked },
                          })
                        }
                      />
                      <span>{sc.label}</span>
                    </label>
                  );
                })}
              </div>
            </div>
          ))
        )}
      </div>

      {gatewayStatus && (
        <div className="status-card" aria-label="Read-Only MCP Tool Catalog">
          <div className="section-head">
            <h3>Allowed Read-Only MCP Tools ({gatewayStatus.readonly_tools.length})</h3>
            <span className="subtitle">Transport: {gatewayStatus.transport} · Zero mutations</span>
          </div>
          {gatewayStatus.readonly_tools.map((tool) => (
            <div key={tool.name} className="status-row">
              <div>
                <strong className="mono">{tool.name}</strong>
                <div className="subtitle">{tool.description}</div>
              </div>
              <span className="badge ok">scope: {tool.scope}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
