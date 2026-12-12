# Testing Strategy

## Test layers

- **Unit:** Domain rules, per-project checkbox guards (`Monitoring Only` vs `Fix in Sandbox`), state transitions, risk classification, blast-radius limits, secret redaction, and `₹0` billing policy (`Phase 0` unit tests active).
- **Contract:** Pydantic schemas vs `packages/contracts/json-schema/` vs `packages/shared-types` and MCP tool schemas (`Phase 0` contract tests active).
- **API & Integration:** FastAPI endpoints, error envelope sanitization, SQLite/Alembic repositories, collectors, `shell=False` Git adapter, and provider adapters (`Phase 0` API tests active).
- **UI & Accessibility:** Common Dashboard, Per-Project Dashboard, Per-Project Controls checkboxes, diff review, approval/reject/rollback, `Ctrl+K` keyboard flow, and error states (`Phase 0` Vitest UI tests active).
- **End-to-End:** Controlled local incident from detection through sandbox verification, hash-bound approval, local Git versioning, and 1-click rollback.
- **Security:** Path traversal, symlink escapes, command injection, secret leakage, loopback IPC token auth (`VAL-001`), sandbox escape/network/credential containment (`VAL-003`), opt-in MCP scope isolation (`VAL-006`), and approval hash substitution.
- **Performance & Laptop Resilience:** Process-aware sleep idle overhead (`VAL-002`), battery/RAM pause triggers, cached sandbox image startup latency, provider outage/quota exhaustion, and interrupted repair recovery.

## Golden incident corpus

Create reproducible labelled scenarios:
- Process exits unexpectedly / crash loop.
- Port conflict (`EADDRINUSE`).
- HTTP health endpoint fails.
- Disk/resource threshold exceeded.
- Dependency version change breaks startup.
- Configuration error or broken script.
- Known exception in application logs.
- Git change introduces regression.
- Test or build failure.
- Sandbox timeout or unapproved protected file touched.
- Workspace changes after candidate patch (testing 3-way sandbox auto-rebase + conflict block).
- Provider quota exhausted (`₹0` fail-closed queue).
- Post-repair health degradation (testing 1-click / safe rollback).

## Release gates

No repair application until approval hash binding, protected-file checks, conflict/rebase checks, byte-for-byte recovery point, local Git versioning, `VAL-003` sandbox containment, and verification tests pass.
