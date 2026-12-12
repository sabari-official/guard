# Risk Register

| ID | Risk | Impact | Mitigation / gate | Status |
|---|---|---|---|---|
| R-001 | Sandbox escape or host damage | Critical | Cached isolated containers + `--network=none`/`--internal`, zero host creds, `VAL-003` escape tests | Open |
| R-002 | AI patch damages project or WIP | High | Isolated worktree, blast-radius caps, strict test gate, hash-bound approval, byte-for-byte recovery snapshot, surgical commit | Controlled by policy |
| R-003 | Paid provider route used accidentally | High | Fail-closed `paid_providers_allowed=False` (`Phase 0` verified) + billing guard tests (`VAL-004`) | Guard active (Phase 0) |
| R-004 | Sensitive source/log data disclosed | High | Phase 0 `redaction.py`, one-time project consent, custom redaction rules, context limits, provider review | Guard active (Phase 0) |
| R-005 | False diagnosis | High | Deterministic rules first, evidence grounding, alternatives, uncertainty, human review | Open |
| R-006 | Local monitoring overhead | Medium | Selectable monitors, process-aware sleep, event-driven `watchdog`, `VAL-002` benchmark | Open |
| R-007 | Windows/WSL compatibility issue | Medium | Supported Windows matrix, `D:` cache/target placement, packaging tests (`VAL-001`) | Open |
| R-008 | Free quotas change or become unavailable | Medium | Deterministic-first rules, per-project quota caps, provider failover/queue, `₹0` offline continuity | Ongoing |
| R-009 | Overlap with IDE coding agents | High | Standalone black-box reliability + sandbox safety harness + opt-in MCP feeding IDE agents (`VAL-007`) | Open |
| R-010 | Workspace changes after patch review | High | SHA-256 hash binding, conflict recheck, silent 3-way sandbox auto-rebase | Policy defined |
| R-011 | Always-on battery/RAM strain on 2-core laptop | Medium | Single low-priority sandbox queue (`max 1`), auto-pause on battery `<25%` or host RAM `>80%` | Policy defined |
| R-012 | Unattended crash loop burns free AI quota | Medium | Anti-flap failure thresholds, fingerprint deduplication/cooldown, per-project daily/hourly quota caps | Policy defined |
