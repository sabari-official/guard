import { type ReactElement, useEffect, useState } from "react";
import type { IdeClientId, IdeConfigSnippetResponse, McpControls } from "@guardian/shared-types";

interface IdeIntegrationsPanelProps {
  projectId: string;
  mcpControls: McpControls;
  onLoadIdeConfig: (projectId: string, clientId: IdeClientId) => Promise<IdeConfigSnippetResponse>;
}

const IDE_OPTIONS: Array<{ id: IdeClientId; label: string }> = [
  { id: "vscode", label: "VS Code" },
  { id: "cursor", label: "Cursor" },
  { id: "antigravity", label: "Antigravity IDE" },
  { id: "claude-code", label: "Claude Code" },
  { id: "opencode", label: "OpenCode" },
];

export function IdeIntegrationsPanel({
  projectId,
  mcpControls,
  onLoadIdeConfig,
}: IdeIntegrationsPanelProps): ReactElement {
  const [clientId, setClientId] = useState<IdeClientId>("vscode");
  const [snippet, setSnippet] = useState<IdeConfigSnippetResponse | null>(null);
  const [copied, setCopied] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    void onLoadIdeConfig(projectId, clientId)
      .then((res) => {
        if (!cancelled) {
          setSnippet(res);
          setErrorMsg(null);
          setCopied(false);
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setErrorMsg(error instanceof Error ? error.message : "Failed to generate IDE config.");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [clientId, mcpControls.mcp_enabled, onLoadIdeConfig, projectId]);

  const handleCopy = (): void => {
    if (!snippet) return;
    if ("clipboard" in navigator) {
      void navigator.clipboard.writeText(snippet.config_json).then(() => {
        setCopied(true);
      });
    }
  };

  return (
    <div className="status-card" aria-label="IDE and Local MCP Integration">
      <div className="status-row">
        <div>
          <h3>Opt-In IDE &amp; Local MCP Server (`guardian-mcp` stdio)</h3>
          <p className="subtitle">
            Disabled by default per project. Read-only scopes enforced centrally; never executes
            shell commands or bypasses approvals.
          </p>
        </div>
        <span className={`badge ${mcpControls.mcp_enabled ? "ok" : "warn"}`}>
          {mcpControls.mcp_enabled ? "MCP Opted-In" : "MCP Disabled (Off)"}
        </span>
      </div>

      <div className="checkbox-bar">
        <span className={`badge ${mcpControls.scopes.health ? "ok" : "warn"}`}>
          Health: {mcpControls.scopes.health ? "On" : "Off"}
        </span>
        <span className={`badge ${mcpControls.scopes.incidents ? "ok" : "warn"}`}>
          Incidents: {mcpControls.scopes.incidents ? "On" : "Off"}
        </span>
        <span className={`badge ${mcpControls.scopes.evidence ? "ok" : "warn"}`}>
          Evidence: {mcpControls.scopes.evidence ? "On" : "Off"}
        </span>
        <span className={`badge ${mcpControls.scopes.diagnosis ? "ok" : "warn"}`}>
          Diagnosis: {mcpControls.scopes.diagnosis ? "On" : "Off"}
        </span>
        <span className={`badge ${mcpControls.scopes.pending_diffs ? "ok" : "warn"}`}>
          Pending Diffs: {mcpControls.scopes.pending_diffs ? "On" : "Off"}
        </span>
      </div>

      <div className="inline-form">
        <label htmlFor="ide-client-select">1-Click IDE Config:</label>
        <select
          id="ide-client-select"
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
        <div>
          <p className="subtitle">
            Target file for <strong>{snippet.display_name}</strong>:{" "}
            <code>{snippet.config_path_hint}</code>
          </p>
          <pre aria-label="Generated IDE MCP Config JSON">{snippet.config_json}</pre>
        </div>
      )}
    </div>
  );
}
