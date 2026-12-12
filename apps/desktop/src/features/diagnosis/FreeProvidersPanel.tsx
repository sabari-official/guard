import { type FormEvent, type ReactElement, useState } from "react";
import type { ProviderName, ProvidersStatusResponse } from "@guardian/shared-types";

interface FreeProvidersPanelProps {
  providersStatus: ProvidersStatusResponse;
  saving: boolean;
  onSaveKey: (provider: ProviderName, apiKey: string) => Promise<void>;
  onDeleteKey: (provider: ProviderName) => Promise<void>;
}

export function FreeProvidersPanel({
  providersStatus,
  saving,
  onSaveKey,
  onDeleteKey,
}: FreeProvidersPanelProps): ReactElement {
  const [selectedProvider, setSelectedProvider] = useState<ProviderName>("gemini");
  const [apiKeyInput, setApiKeyInput] = useState("");

  async function handleSubmit(event: FormEvent): Promise<void> {
    event.preventDefault();
    const cleaned = apiKeyInput.trim();
    if (!cleaned) return;
    await onSaveKey(selectedProvider, cleaned);
    setApiKeyInput("");
  }

  return (
    <div className="status-card" aria-label="Free AI Providers">
      <div className="status-row">
        <div>
          <h3>Free-Only AI Providers (Windows Credential Manager)</h3>
          <p className="subtitle">
            Keys are stored exclusively in Windows Credential Manager (never SQLite or logs). Paid
            providers allowed:{" "}
            <strong>{providersStatus.paid_providers_allowed ? "Yes" : "No (₹0 Enforced)"}</strong>
          </p>
        </div>
        <span className={`badge ${providersStatus.ai_enabled ? "ok" : "warn"}`}>
          {providersStatus.ai_enabled ? "AI Engine Active" : "AI Disabled (0 Tokens)"}
        </span>
      </div>

      {providersStatus.providers.map((prov) => (
        <div key={prov.provider} className="status-row">
          <div>
            <strong>{prov.provider}</strong> · <code>{prov.model_id}</code>
            <div className="subtitle">
              Tier: {prov.tier} · {prov.reason}
            </div>
          </div>
          <div className="inline-form">
            <span className={`badge ${prov.eligible ? "ok" : "warn"}`}>
              {prov.has_credential ? "Key Saved" : "No Key"}
            </span>
            {prov.has_credential && (
              <button
                type="button"
                className="danger"
                disabled={saving}
                onClick={() => void onDeleteKey(prov.provider)}
              >
                Remove Key
              </button>
            )}
          </div>
        </div>
      ))}

      <form className="inline-form" onSubmit={(e) => void handleSubmit(e)}>
        <select
          aria-label="Free AI provider"
          value={selectedProvider}
          onChange={(e) => {
            setSelectedProvider(e.target.value as ProviderName);
          }}
        >
          {providersStatus.providers.map((p) => (
            <option key={p.provider} value={p.provider}>
              {p.provider} ({p.tier})
            </option>
          ))}
        </select>
        <input
          type="password"
          aria-label="Free-tier provider API key"
          placeholder="Paste free-tier API key"
          value={apiKeyInput}
          onChange={(e) => {
            setApiKeyInput(e.target.value);
          }}
        />
        <button
          type="submit"
          className="primary"
          disabled={saving || apiKeyInput.trim().length < 8}
        >
          Save Free Key
        </button>
      </form>
    </div>
  );
}
