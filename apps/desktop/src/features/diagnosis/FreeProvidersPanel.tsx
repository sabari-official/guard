import { type FormEvent, type ReactElement, useState } from "react";
import type {
  ProviderHarnessTestResponse,
  ProviderName,
  ProvidersStatusResponse,
} from "@guardian/shared-types";

interface FreeProvidersPanelProps {
  providersStatus: ProvidersStatusResponse;
  saving: boolean;
  onToggleAiEnabled: (enabled: boolean) => Promise<void>;
  onSaveKey: (provider: ProviderName, apiKey: string) => Promise<void>;
  onDeleteKey: (provider: ProviderName) => Promise<void>;
  onTestProvider: (provider: ProviderName) => Promise<ProviderHarnessTestResponse>;
}

export function FreeProvidersPanel({
  providersStatus,
  saving,
  onToggleAiEnabled,
  onSaveKey,
  onDeleteKey,
  onTestProvider,
}: FreeProvidersPanelProps): ReactElement {
  const [selectedProvider, setSelectedProvider] = useState<ProviderName>("gemini");
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [lastTest, setLastTest] = useState<ProviderHarnessTestResponse | null>(null);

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
        <div className="inline-form">
          <label className="checkbox-pill">
            <input
              type="checkbox"
              disabled={saving}
              checked={providersStatus.ai_enabled}
              onChange={(e) => {
                void onToggleAiEnabled(e.target.checked);
              }}
            />
            Enable Free AI Engine
          </label>
          <span className={`badge ${providersStatus.ai_enabled ? "ok" : "warn"}`}>
            {providersStatus.ai_enabled ? "AI Engine Active" : "AI Disabled (0 Tokens)"}
          </span>
        </div>
      </div>

      {lastTest && (
        <div className="status-row">
          <div>
            <span className={`badge ${lastTest.ok ? "ok" : "warn"}`}>
              {lastTest.provider.toUpperCase()} HARNESS:{" "}
              {lastTest.ok ? "CONNECTED" : "CHECK FAILED"}
            </span>{" "}
            <span>{lastTest.message}</span>
          </div>
          <span className="badge mono-num">₹0 Verified</span>
        </div>
      )}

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
              <>
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => {
                    void onTestProvider(prov.provider).then(setLastTest);
                  }}
                >
                  Test Model
                </button>
                <button
                  type="button"
                  className="danger"
                  disabled={saving}
                  onClick={() => void onDeleteKey(prov.provider)}
                >
                  Remove Key
                </button>
              </>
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
          placeholder="Paste free-tier API key (or acct:token for Cloudflare)"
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
