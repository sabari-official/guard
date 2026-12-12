# Product Baseline

**Status: Approved finalized solo-local product baseline — v0.2.0**

## Vision

Make software failures in local developer projects effortless to detect, understand, verify in isolation, and recover from safely—even when you don't actively revisit the app every day.

## Product definition

Guardian AI is a **solo-developer, 100% local downloadable reliability and recovery companion**. Running standalone in the background from laptop startup, it watches only the projects and signals you choose, correlates runtime evidence when failures occur, reproduces and verifies candidate fixes inside an isolated sandbox without disturbing your main project, and applies + versionizes approved changes safely.

## Goals

- Provide one local Windows download (`Desktop + Tray`, `Background Engine`, `guardian CLI`, opt-in `guardian-mcp`).
- Run independently of IDEs while exposing opt-in per-project MCP status/evidence to any IDE when enabled.
- Offer both a **Common Dashboard** (global command center) and dedicated **Per-Project Dashboards**.
- Let developers control exact scope per project (`Monitoring Only` vs `Fix in Sandbox`, selectable watchers, resource/battery caps, versioning mode).
- Operate core monitoring, incident persistence, and local recovery with **zero AI dependency**.
- Cache per-project sandbox environments for fast, isolated verification without touching the main project core.
- Refresh stale background candidate patches automatically via 3-way sandbox rebase if the developer edits files before reviewing.
- Require explicit human approval bound to patch hash, create byte-for-byte recovery snapshots, and versionize approved fixes cleanly in local Git.

## Non-goals (Excluded Permanently or Deferred Out of Solo Local v1)

- Cloud SaaS control plane, hosted web app, or remote team/organization management.
- Multi-tenant RBAC, shared team databases, or enterprise control planes.
- Requiring a proprietary app SDK (`import guardian`) inside user projects.
- Unrestricted shell execution by AI agents, API routes, or external MCP clients.
- Autonomous application of repairs to the real project without human approval.
- Autonomous `git push`, remote GitHub writes, or mounting host SSH/GitHub tokens in sandboxes.
- Paid inference routes, purchased credits, trial-credit dependencies, or automatic billing.
- Vector databases / RAG systems without demonstrated need.

## Scope & Users

- **Primary & Target User:** Individual **solo developer** running local projects on Windows.
- **Operating Environment:** Local Windows desktop (`Tauri 2` + `Tray` + `FastAPI` sidecar + `SQLite`).

## Product workflow

1. Add a project folder inside Guardian Desktop and select its controls (`Monitoring Only`, `AI Diagnosis`, `Fix in Sandbox`, watchers, schedule, versioning mode, and optional MCP toggle).
2. Discover repository, stack, dependencies, services, and test commands read-only.
3. Monitor configured signals in the background (using process-aware sleep when the project is inactive).
4. Detect and correlate an incident deterministically; store timestamped, redacted evidence.
5. Triage and diagnose root cause (deterministic rules first; optional free-only AI if enabled and within quota).
6. Reproduce and prepare a minimal candidate patch inside an isolated Git worktree + cached hardened sandbox.
7. Run allowlisted tests/builds inside sandbox; silently 3-way rebase in sandbox if the main project changed before review.
8. Surface exact diff, risk class, tests passed/failed/skipped, and recovery plan on the **Common** and **Per-Project Dashboards** (plus quiet tray notification).
9. Obtain explicit human approval bound to exact patch hash and workspace fingerprint.
10. Recheck conflicts, create a byte-for-byte pre-apply recovery snapshot (including uncommitted WIP), apply patch, monitor post-repair health, and **versionize** via the project's selected Git mode.
11. Roll back with 1-click Undo or escalate if post-repair health degrades.

## Success measures to establish

- Detection precision and recall on a labelled incident corpus.
- Time from incident to useful diagnosis and sandbox verification.
- Candidate patch acceptance rate and verified repair success rate.
- Regression rate and false-positive rate.
- Idle (process-aware sleep) and active CPU, memory, battery, and disk overhead.
- Percentage of workflows completed without AI availability.
- Inference spend: strictly `₹0`.

## Product risks

- Overlap with IDE coding agents if Guardian requires heavy manual setup instead of zero-config background black-box value + opt-in MCP.
- Laptop CPU/RAM/battery impact on 2-core hardware if background monitors or sandboxes are not strictly throttled.
- Free model quota limits, policy changes, or data-retention terms on free tiers.
- Windows 10 / Docker Desktop / WSL2 sandbox containment limitations (`VAL-003`).
- Stale background patches conflicting with active developer edits if not rebased cleanly.
