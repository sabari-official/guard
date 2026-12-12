# Free-Only AI Provider Adapters

Candidate optional free-tier provider adapters vetted under Guardian's fail-closed `₹0` billing guard (`guardian.ai.zero_cost_guard`):

- **Google Gemini Free Tier** (`gemini` / `gemini-2.5-flash`)
- **Groq Free Tier** (`groq` / `llama-3.3-70b-versatile`)
- **OpenRouter `:free` Models** (`openrouter` / `meta-llama/llama-3.3-70b-instruct:free` — non-`:free` routes blocked)
- **Cloudflare Workers AI Free Allocation** (`cloudflare` / `@cf/meta/llama-3.3-70b-instruct-fp8-fast`)

Provider HTTP adapters live behind `FreeProviderClient` in `apps/backend/guardian/ai/adapters/clients.py`, while API keys live strictly in Windows Credential Manager (`apps/backend/guardian/infrastructure/encryption/credential_store.py`).
