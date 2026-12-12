# Monitoring & Guardian Self-Monitoring

Guardian AI performs two layers of monitoring **without depending on AI**:
1. **Project Monitoring** (strictly controlled by each project's selectable checkboxes).
2. **Guardian Self-Monitoring** (ensuring the always-on daemon stays lightweight, bounded, and healthy).

---

## 1. Selectable Project Monitors (Per-Project Controls)

Only monitors explicitly enabled for a project run:

- **Process / Service Watcher (`psutil`):** Track registered commands/PIDs, exit codes, crash loops, and optional safe auto-restart (rate-capped).
- **Port & Socket Conflict Watcher:** Detect `EADDRINUSE` and conflicting PIDs on configured local ports.
- **Log File Watcher (`watchdog`):** Tail selected log paths with configurable severity/regex filters and ignore lists.
- **HTTP Health Endpoints:** Poll local URLs with user-defined interval, timeout, and expected status.
- **Local DB / Container Probe:** Check SQLite lock state or local Postgres/Redis port readiness.
- **Config, Dependency & Git Drift Watcher:** Watch lockfiles, config manifests, `.env.example`, and local Git `HEAD`/branch changes.
- **CLI Wrapper (`guardian run -- <cmd>`):** Capture exact exit codes, stdout/stderr, and duration from terminal commands without requiring log files.
- **Loopback `OTLP` Receiver (Opt-In):** Accept standard OpenTelemetry traces/logs on `127.0.0.1` without any proprietary app SDK.
- **Resource Thresholds:** Optional CPU %, RAM MB, and log disk MB alerts.

## 2. Smooth Resource & Anti-Noise Controls

- **Process-Aware Sleep Mode (Default):** When a project's dev process/port is inactive, deep HTTP/log polling sleeps at ~0% CPU.
- **Anti-Flap Thresholds:** Require `N` consecutive failures within `T` seconds before raising an incident; respect service startup dependency order.
- **Adaptive Sampling:** Calm interval (`30s–60s`) when healthy; fast interval (`5s`) during instability.
- **Deduplication & Cooldown:** Group repeated identical errors under one incident fingerprint before triggering diagnosis/sandbox jobs.
- **Laptop Guards:** Auto-pause background sandbox jobs on battery `< 25%` or host RAM `> 80%`.

---

## 3. Guardian Self-Monitoring

- Backend heartbeat, sidecar uptime, and restart count.
- Collector health and last successful collection per active project.
- Sandbox queue depth (`max 1` active job) and cleanup status.
- SQLite availability, size, and Alembic migration state.
- Artifact storage usage vs. configured retention caps.
- Free-provider quota/availability metadata (`₹0` policy).
- Guardian CPU, memory, and disk overhead (`VAL-002`).

## 4. Logging & Redaction (Implemented in Phase 0)

- Structured JSON/console logs (`guardian/core/logging.py`) with validated correlation IDs and bounded file rotation.
- Centralized secret redaction (`guardian/core/redaction.py`) masking Bearer/Basic tokens, provider keys, private keys, URL credentials, and sensitive fields (`NFR-002`).
