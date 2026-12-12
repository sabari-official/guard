# API Contract

Shared machine-readable contract schemas live in `packages/contracts/json-schema/common.schema.json` and `packages/shared-types/src/index.ts`. Endpoint resources below represent the planned `/api/v1` surface; `/api/v1/health` and the `ErrorResponse` envelope are implemented and contract-tested in Phase 0.

## API principles

- Version externally exposed APIs (`/api/v1`).
- Validate every request and response with Pydantic v2.
- Return consistent `ErrorResponse` JSON (`code`, `message`, `correlation_id`, `details`) with secret redaction across all error paths.
- Bind strictly to loopback (`127.0.0.1` / `localhost`) and require per-launch bearer authentication from Phase 1 (`VAL-001`).
- Enforce per-project controls and authorization in services, not only route handlers.
- Paginate list endpoints and bound request sizes and durations.
- Never expose arbitrary shell execution.

## Implemented & planned `/api/v1` endpoints

| Method | Resource | Purpose | Status |
|---|---|---|---|
| GET | `/api/v1/health` | Guardian runtime health & `₹0` policy flags | **Implemented (Phase 0)** |
| GET | `/api/v1/dashboard/summary` | Common Dashboard summary (self-health, attention queue, projects) | Planned (Phase 2–3) |
| GET/POST | `/api/v1/projects` | List/register project folder | Planned (Phase 2) |
| GET/PATCH/DELETE | `/api/v1/projects/{id}` | Inspect/pause/remove project | Planned (Phase 2) |
| GET/PATCH | `/api/v1/projects/{id}/controls` | Read/update per-project checkboxes & controls | Planned (Phase 2) |
| GET | `/api/v1/projects/{id}/dashboard` | Per-Project Dashboard overview | Planned (Phase 2–3) |
| POST | `/api/v1/projects/{id}/discover` | Trigger read-only project discovery | Planned (Phase 2) |
| GET | `/api/v1/incidents` | List incidents (global or by project) | Planned (Phase 3) |
| GET | `/api/v1/incidents/{id}` | Incident details & timeline | Planned (Phase 3) |
| GET | `/api/v1/incidents/{id}/evidence` | Evidence references (facts vs hypotheses) | Planned (Phase 3) |
| POST | `/api/v1/incidents/{id}/analyze` | Request bounded deterministic/free-AI diagnosis | Planned (Phase 4) |
| GET | `/api/v1/repairs/{id}` | Repair package, diff, blast radius & status | Planned (Phase 5–6) |
| POST | `/api/v1/repairs/{id}/approve` | Approve exact patch hash + versioning mode | Planned (Phase 6) |
| POST | `/api/v1/repairs/{id}/reject` | Reject candidate | Planned (Phase 6) |
| POST | `/api/v1/repairs/{id}/rollback` | 1-click Undo / restore recovery snapshot | Planned (Phase 6) |
| GET | `/api/v1/repairs/{id}/verification` | Sandbox verification results & skipped tests | Planned (Phase 5–6) |
| GET | `/api/v1/projects/{id}/versions` | Local Git version history applied by Guardian | Planned (Phase 6) |
| GET | `/api/v1/providers/status` | Free provider availability/quota state (`₹0`) | Planned (Phase 4) |
| POST | `/api/v1/telemetry/otlp` | Optional loopback OTLP ingestion | Planned (Phase 3.5) |

## Approval contract

Approval must bind to:
- Repair ID.
- Exact SHA-256 patch artifact hash.
- Affected project/workspace identity.
- Risk classification & blast-radius summary.
- Verification report reference.
- Selected local Git versioning mode.
- Approving actor and timestamp.

If the patch or main workspace changes after review, prior approval is invalidated (triggering sandbox 3-way rebase or fresh review).

## Canonical error categories (`ErrorCode`)

`VALIDATION_ERROR`, `NOT_FOUND`, `PERMISSION_DENIED`, `CONFLICT`, `QUOTA_EXHAUSTED`, `PROVIDER_UNAVAILABLE`, `SANDBOX_DENIED`, `EXECUTION_TIMEOUT`, `VERIFICATION_INCOMPLETE`, `INTERNAL_ERROR`.
