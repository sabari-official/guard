# Shared Contracts

Authoritative machine-readable contracts shared across the Guardian AI backend, desktop frontend, and future MCP server.

- `json-schema/common.schema.json`: Canonical `ErrorCode`, `ErrorDetail`, `ErrorResponse`, and `HealthResponse` schemas aligned with `API.md`.
- Backend contract tests (`apps/backend/tests/unit/test_contracts.py`) verify that Pydantic models stay synchronized with these JSON schemas.
- `packages/shared-types` mirrors these exact types for TypeScript consumers.
