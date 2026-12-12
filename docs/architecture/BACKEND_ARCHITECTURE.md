# Backend Architecture

## Baseline

Python 3.11 + FastAPI + Pydantic v2 + SQLAlchemy + Alembic (`SQLite`), structured as a local-first modular monolith under `apps/backend/guardian/` per [CODEBASE_STRUCTURE.md](CODEBASE_STRUCTURE.md).

## Canonical package boundaries (`ADR-010`)

```text
apps/backend/
  guardian/
    __init__.py
    main.py                         # ASGI entrypoint (app = create_app())
    application.py                  # FastAPI app factory & middleware wiring
    api/
      router.py                     # /api/v1 router
      dependencies.py               # Loopback auth & service dependencies
      middleware/                   # CorrelationIdMiddleware & request guards
      exception_handlers/           # Canonical ErrorResponse envelope + redaction
      v1/                           # health, projects, monitoring, incidents, repairs, etc.
    core/
      config.py                     # GuardianSettings (GUARDIAN_* prefix, loopback, ₹0 guard)
      logging.py                    # Structured JSON/console logging + rotation
      redaction.py                  # Centralized secret & credential masking
      exceptions.py                 # Canonical ErrorCode enum & GuardianError hierarchy
      permissions.py                # Path confinement, symlink checks & policy locks
      lifecycle.py                  # Sidecar readiness & shutdown hooks
      scheduler.py                  # Process-aware monitoring scheduler
      resource_limits.py            # CPU/RAM/battery caps & single sandbox queue
    schemas/                        # Shared API Pydantic models synced with packages/contracts
    modules/                        # Vertical-slice feature modules (no duplicate domain layer)
      <module_name>/
        domain/                     # Entities, value objects, events, exceptions
        application/                # Interfaces, schemas, service, use_cases
        infrastructure/             # Repository & external adapters
        tests/
    agents/                         # Triage, diagnosis, repair & verification role contracts
    ai/                             # Free-only provider registry, zero_cost_guard, redaction
    integrations/                   # Narrow MCP, Git (shell=False), and IDE adapters
    infrastructure/                 # Shared SQLite/Alembic DB, OS, process, encryption & platform
  migrations/                       # Alembic SQLite migrations
  tests/                            # unit, api, contract, integration, security, performance
```

## Rules

- Keep one vertical-slice convention inside `modules/<name>/` (avoid competing `domain/` vs `modules/` trees).
- API routes validate with Pydantic and delegate; they never contain domain logic.
- Services enforce per-project checkboxes (`Monitoring Only`, `AI Diagnosis`, `Fix in Sandbox`), blast-radius limits, and policy locks.
- Repositories own all SQLite writes transactionally.
- Adapters isolate OS, Git (`shell=False`), OTLP, free-only providers, and cached sandboxes behind narrow interfaces.
- Orchestrator owns all incident and repair state transitions.
- Agent outputs and repository contents are untrusted input and must be schema- and evidence-validated.
- Never expose unrestricted shell execution through any API, CLI, or MCP endpoint.
