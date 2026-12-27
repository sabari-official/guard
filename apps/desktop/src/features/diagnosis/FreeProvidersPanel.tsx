import { type FormEvent, type ReactElement, useMemo, useState } from "react";
import type {
  AiPolicyControls,
  ProjectSummary,
  ProviderHarnessTestResponse,
  ProviderName,
  ProvidersStatusResponse,
  ProviderUsageSummary,
} from "@guardian/shared-types";
import { MeterBar } from "../../components/MeterBar";

interface FreeProvidersPanelProps {
  providersStatus: ProvidersStatusResponse;
  usageRecords?: ProviderUsageSummary[];
  projects?: ProjectSummary[];
  quotaProjectId?: string | null;
  quotaPolicy?: AiPolicyControls | null;
  saving: boolean;
  onSelectQuotaProject?: (projectId: string) => void;
  onUpdateQuotaPolicy?: (projectId: string, patch: AiPolicyControls) => Promise<void>;
  onToggleAiEnabled: (enabled: boolean) => Promise<void>;
  onSaveKey: (provider: ProviderName, apiKey: string) => Promise<void>;
  onDeleteKey: (provider: ProviderName) => Promise<void>;
  onTestProvider: (provider: ProviderName) => Promise<ProviderHarnessTestResponse>;
}

export function FreeProvidersPanel({
  providersStatus,
  usageRecords = [],
  projects = [],
  quotaProjectId = null,
  quotaPolicy = null,
  saving,
  onSelectQuotaProject,
  onUpdateQuotaPolicy,
  onToggleAiEnabled,
  onSaveKey,
  onDeleteKey,
  onTestProvider,
}: FreeProvidersPanelProps): ReactElement {
  const [selectedProvider, setSelectedProvider] = useState<ProviderName>("gemini");
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [lastTest, setLastTest] = useState<ProviderHarnessTestResponse | null>(null);
  const [batchSummary, setBatchSummary] = useState<string | null>(null);

  const [draftEdits, setDraftEdits] = useState<{
    projectId: string | null;
    cap?: number;
    cooldown?: number;
    lines?: number;
  } | null>(null);
  const [cutoffMs] = useState<number>(() => Date.now() - 24 * 60 * 60 * 1000);

  const draftCap =
    draftEdits && draftEdits.projectId === quotaProjectId && draftEdits.cap !== undefined
      ? draftEdits.cap
      : (quotaPolicy?.daily_quota_cap ?? 20);
  const draftCooldown =
    draftEdits && draftEdits.projectId === quotaProjectId && draftEdits.cooldown !== undefined
      ? draftEdits.cooldown
      : (quotaPolicy?.cooldown_minutes ?? 10);
  const draftLines =
    draftEdits && draftEdits.projectId === quotaProjectId && draftEdits.lines !== undefined
      ? draftEdits.lines
      : (quotaPolicy?.max_log_lines ?? 100);

  const tokenStats = useMemo(() => {
    let promptTokens = 0;
    let completionTokens = 0;
    let calls24h = 0;
    const perProvider: Record<string, { calls: number; tokens: number }> = {};

    for (const rec of usageRecords) {
      const pTok = rec.prompt_tokens ?? 0;
      const cTok = rec.completion_tokens ?? 0;
      promptTokens += pTok;
      completionTokens += cTok;

      const ts = Date.parse(rec.created_at);
      if (rec.outcome === "succeeded" && !Number.isNaN(ts) && ts >= cutoffMs) {
        if (!quotaProjectId || rec.project_id === quotaProjectId) {
          calls24h += 1;
        }
      }

      const bucket = perProvider[rec.provider_name] ?? { calls: 0, tokens: 0 };
      bucket.calls += 1;
      bucket.tokens += pTok + cTok;
      perProvider[rec.provider_name] = bucket;
    }

    return {
      promptTokens,
      completionTokens,
      totalTokens: promptTokens + completionTokens,
      calls24h,
      perProvider,
    };
  }, [cutoffMs, usageRecords, quotaProjectId]);

  const dailyCap = quotaPolicy?.daily_quota_cap ?? draftCap;
  const quotaPct = dailyCap > 0 ? Math.min(100, (tokenStats.calls24h / dailyCap) * 100) : 100;

  async function handleSubmit(event: FormEvent): Promise<void> {
    event.preventDefault();
    const cleaned = apiKeyInput.trim();
    if (!cleaned) return;
    await onSaveKey(selectedProvider, cleaned);
    setApiKeyInput("");
  }

  async function handlePingAll(): Promise<void> {
    const withCreds = providersStatus.providers.filter((p) => p.has_credential);
    if (withCreds.length === 0) {
      setBatchSummary("No provider keys saved yet.");
      return;
    }
    const results: string[] = [];
    for (const prov of withCreds) {
      const res = await onTestProvider(prov.provider);
      setLastTest(res);
      results.push(`${prov.provider}: ${res.ok ? `${String(res.latency_ms)}ms` : "failed"}`);
    }
    setBatchSummary(`All keys checked (${results.join(" · ")})`);
  }

  return (
    <div>
      <div className="status-card" aria-label="AI Models and Token Quotas">
        <div className="status-row">
          <div>
            <h3>AI Models &amp; Token Quotas</h3>
            <p className="subtitle">Zero-cost free tier · Keys secured in Windows Vault</p>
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
            <button
              type="button"
              disabled={
                saving ||
                !providersStatus.ai_enabled ||
                !providersStatus.providers.some((p) => p.has_credential)
              }
              onClick={() => void handlePingAll()}
            >
              Ping All Saved Keys
            </button>
          </div>
        </div>

        <div className="quota-grid" aria-label="Token and Quota Telemetry">
          <div className="quota-card">
            <span className="subtitle">Tokens Used (Recent Ledger)</span>
            <strong className="quota-metric">{tokenStats.totalTokens.toLocaleString()}</strong>
            <span className="subtitle mono-num">
              In: {tokenStats.promptTokens.toLocaleString()} · Out:{" "}
              {tokenStats.completionTokens.toLocaleString()}
            </span>
          </div>
          <div className="quota-card">
            <MeterBar
              label="24h Request Quota"
              valuePct={quotaPct}
              detail={`${String(tokenStats.calls24h)} / ${String(dailyCap)}`}
              tone={quotaPct >= 90 ? "danger" : quotaPct >= 70 ? "warn" : "ok"}
            />
            <span className="subtitle">Resets automatically over rolling 24h window</span>
          </div>
          <div className="quota-card">
            <span className="subtitle">Duplicate Cooldown</span>
            <strong className="quota-metric">{String(draftCooldown)} min</strong>
            <span className="subtitle">Prevents repeat token burn on identical errors</span>
          </div>
          <div className="quota-card">
            <span className="subtitle">Context Budget</span>
            <strong className="quota-metric">{String(draftLines)} lines</strong>
            <span className="subtitle">Max sanitized log lines sent per request</span>
          </div>
        </div>

        {projects.length > 0 && quotaPolicy && onUpdateQuotaPolicy && quotaProjectId && (
          <div className="status-card" aria-label="Interactive Quota Limits">
            <div className="status-row">
              <div>
                <h3>Interactive Quota Limits</h3>
                <p className="subtitle">
                  Tune request caps, cooldowns, and context size per project
                </p>
              </div>
              <div className="inline-form">
                <label htmlFor="quota-project-select">Project:</label>
                <select
                  id="quota-project-select"
                  value={quotaProjectId}
                  onChange={(e) => {
                    onSelectQuotaProject?.(e.target.value);
                  }}
                >
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  className="primary"
                  disabled={saving}
                  onClick={() => {
                    void onUpdateQuotaPolicy(quotaProjectId, {
                      ...quotaPolicy,
                      daily_quota_cap: draftCap,
                      cooldown_minutes: draftCooldown,
                      max_log_lines: draftLines,
                    }).then(() => {
                      setDraftEdits(null);
                    });
                  }}
                >
                  Apply Quota Limits
                </button>
              </div>
            </div>

            <div className="quota-grid">
              <div className="quota-card">
                <div className="meter-head">
                  <label htmlFor="range-daily-cap">Daily Request Cap</label>
                  <strong className="mono-num">{String(draftCap)} / day</strong>
                </div>
                <input
                  id="range-daily-cap"
                  type="range"
                  className="quota-range"
                  min={0}
                  max={100}
                  step={5}
                  value={Math.min(100, draftCap)}
                  onChange={(e) => {
                    const val = Number(e.target.value);
                    setDraftEdits((prev) => ({
                      ...(prev?.projectId === quotaProjectId ? prev : {}),
                      projectId: quotaProjectId,
                      cap: val,
                    }));
                  }}
                />
              </div>
              <div className="quota-card">
                <div className="meter-head">
                  <label htmlFor="range-cooldown">Error Cooldown</label>
                  <strong className="mono-num">{String(draftCooldown)} min</strong>
                </div>
                <input
                  id="range-cooldown"
                  type="range"
                  className="quota-range"
                  min={1}
                  max={120}
                  step={1}
                  value={Math.min(120, draftCooldown)}
                  onChange={(e) => {
                    const val = Number(e.target.value);
                    setDraftEdits((prev) => ({
                      ...(prev?.projectId === quotaProjectId ? prev : {}),
                      projectId: quotaProjectId,
                      cooldown: val,
                    }));
                  }}
                />
              </div>
              <div className="quota-card">
                <div className="meter-head">
                  <label htmlFor="range-log-lines">Max Log Lines</label>
                  <strong className="mono-num">{String(draftLines)} lines</strong>
                </div>
                <input
                  id="range-log-lines"
                  type="range"
                  className="quota-range"
                  min={10}
                  max={250}
                  step={10}
                  value={Math.min(250, draftLines)}
                  onChange={(e) => {
                    const val = Number(e.target.value);
                    setDraftEdits((prev) => ({
                      ...(prev?.projectId === quotaProjectId ? prev : {}),
                      projectId: quotaProjectId,
                      lines: val,
                    }));
                  }}
                />
              </div>
            </div>
          </div>
        )}

        {lastTest && (
          <div className="status-row">
            <div>
              <span className={`badge ${lastTest.ok ? "ok" : "warn"}`}>
                {lastTest.provider.toUpperCase()} HARNESS:{" "}
                {lastTest.ok ? "CONNECTED" : "CHECK FAILED"}
              </span>{" "}
              <span>{lastTest.message}</span>
            </div>
            <span className="badge mono-num">Free Tier</span>
          </div>
        )}

        <div className="status-row" aria-label="Free AI Failover Chain">
          <span className="subtitle">Automatic Failover Order:</span>
          <div className="inline-form">
            {providersStatus.providers.map((prov, idx) => (
              <span
                key={`chain-${prov.provider}`}
                className={`badge ${prov.eligible ? "ok" : prov.has_credential ? "warn" : ""}`}
              >
                {String(idx + 1)}. {prov.provider}
                {idx < providersStatus.providers.length - 1 ? " →" : ""}
              </span>
            ))}
          </div>
        </div>

        {batchSummary && (
          <div className="status-row">
            <span className="badge ok">CHAIN HEALTH</span>
            <span className="subtitle mono-num">{batchSummary}</span>
          </div>
        )}

        {providersStatus.providers.map((prov) => {
          const provStats = tokenStats.perProvider[prov.provider];
          return (
            <div key={prov.provider} className="status-row">
              <div>
                <strong>{prov.provider}</strong> · <code>{prov.model_id}</code>
                <div className="subtitle">
                  {prov.has_credential ? "Ready" : prov.reason}
                  {provStats
                    ? ` · ${String(provStats.calls)} calls · ${provStats.tokens.toLocaleString()} tokens`
                    : ""}
                </div>
              </div>
              <div className="inline-form">
                <span className={`badge ${prov.eligible ? "ok" : "warn"}`}>
                  {prov.has_credential ? "Connected" : "No Key"}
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
          );
        })}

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
            placeholder="Paste API key (or acct:token for Cloudflare)"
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
            Save Key
          </button>
        </form>
      </div>

      {usageRecords.length > 0 && (
        <div className="status-card" aria-label="Recent AI Usage">
          <h3>Recent Token Usage ({usageRecords.length})</h3>
          {usageRecords.slice(0, 6).map((rec) => (
            <div key={rec.id} className="status-row">
              <div>
                <strong>{rec.provider_name}</strong> · <code>{rec.model_id}</code>
                <div className="subtitle mono-num">
                  Tokens: {String((rec.prompt_tokens ?? 0) + (rec.completion_tokens ?? 0))} (In{" "}
                  {String(rec.prompt_tokens ?? 0)} / Out {String(rec.completion_tokens ?? 0)}) ·{" "}
                  {String(rec.latency_ms)}ms
                </div>
              </div>
              <span className={`badge ${rec.outcome === "succeeded" ? "ok" : "warn"}`}>
                {rec.outcome}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
