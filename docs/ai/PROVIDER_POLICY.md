# Free-Only AI Provider Policy

## Non-negotiable financial rule

Guardian AI may use only provider/model access that is genuinely available without payment under the user's account and applicable terms (`₹0` spend).

- No paid API keys, subscriptions, purchased credits, trial-credit dependencies, or automatic billing.
- `GuardianSettings.paid_providers_allowed` is enforced `False` at config validation time (fail closed).
- If free quota is exhausted, queue or pause the AI task while deterministic monitoring continues uninterrupted.
- Provider eligibility must be checked at runtime and revalidated periodically.

## Candidate providers

Gemini API free tier, Groq free tier, OpenRouter `:free` model variants, and Cloudflare Workers AI free allocation are candidates, not permanent guarantees.

## Deterministic-First & Per-Project Quota Controls

- **Deterministic Signatures First (`0` AI tokens):** Local signature rules handle common known failures before requesting cloud inference.
- **Anti-Flap & Deduplication Cooldown:** Group repeated errors into one incident with a per-fingerprint cooldown so unattended background monitoring cannot burn free quotas.
- **Per-Project Quota Caps:** Enforce configurable hourly/daily AI call limits per project so one noisy project cannot starve other projects.
- **Automatic Free Failover:** Fail over only to another verified free provider; never to a paid route.

## Privacy & OS Credential Storage

- Store provider API keys strictly in Windows Credential Manager / OS secure storage (never in source code, SQLite, frontend bundles, `.env.example`, or logs).
- Enforce one-time per-project consent, secret redaction (`guardian/core/redaction.py`), custom project redaction regexes, excluded folders/extensions, and minimal log line limits (`50–150` lines, never full repositories).

## Fail-closed behaviour

If billing eligibility is ambiguous, provider status cannot be verified, or a route may incur charges, disable that route immediately.
