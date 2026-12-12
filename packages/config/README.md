# Shared Non-Secret Configuration Defaults

Holds non-secret default configuration templates and schema documentation shared across Guardian AI apps (`apps/backend`, `apps/desktop`, `apps/guardian-cli`).

- Secrets and API keys must **never** live here; use Windows Credential Manager / OS secure storage.
- Authoritative runtime validation lives in `apps/backend/guardian/core/config.py`.
