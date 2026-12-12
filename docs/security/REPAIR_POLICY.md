# Repair and Recovery Policy

## Core policy

**Every repair requires explicit human approval.** Guardian AI prepares and verifies fixes strictly inside an isolated sandbox (`Fix in Sandbox` checkbox enabled) and never modifies the main project core or runs autonomous `git push`.

## Protected Core Files

Each project can define Protected Core Files (never-patch globs such as `.env*`, `auth/**`, `migrations/**`). Guardian must reject any candidate patch touching a protected path.

## Risk classes

### Low
Narrow, reversible changes (runtime exceptions, missing null guards, broken imports, simple config typos) within configured blast-radius limits (max files/lines). Generated and verified in sandbox; human approval required.

### Medium
Application logic, API payload/wiring fixes, dependency pins, or startup scripts. Requires sandbox verification, impact analysis, and explicit human approval.

### High
Database schema migrations, destructive data operations, authentication/authorization/security redesign, broad refactors, irreversible external side effects, or remote Git pushes. **Diagnosis and manual recommendations only.**

### Unknown
Treat as high risk.

## Required repair package

- Incident and diagnosis references (distinguishing facts from AI hypotheses).
- Root-cause rationale and cited `evidence_refs`.
- Affected files/resources and blast-radius stats (files/lines changed).
- Risk level and impact analysis.
- Exact patch diff and SHA-256 artifact hash.
- Tests passed, failed, and **not executed + reasons**.
- Rollback/recovery plan and selected local Git versioning mode.

## Pre-approval & application rules

- **Strict Verification Gate (configurable, default ON):** Candidate patch must pass required build + lint + tests in sandbox before entering `awaiting_approval`.
- **Silent 3-Way Auto-Rebase:** If the developer edits the real project while a patch awaits review, Guardian attempts a fresh isolated 3-way rebase and re-tests automatically; unresolvable conflicts block application.
- **Approval Binding & Expiry:** User approves `(repair_id, patch_sha256, project_id, workspace_snapshot, versioning_mode)`. Any edit or expiry invalidates approval.
- **Pre-Apply Recovery Snapshot:** Create a byte-for-byte local recovery point (capturing uncommitted WIP too) before modifying files.
- **No Unrelated WIP Loss:** Never overwrite uncommitted developer changes.

## Local Git Versioning Modes (On Approval)

1. **Surgical Commit + Recovery Tag (Default):** Save hidden pre-apply snapshot, apply patch, verify health, then commit *only* the approved files (`git commit --only ...`) + recovery tag, leaving unrelated uncommitted WIP untouched.
2. **Dedicated Repair Branch (`guardian/fix-<id>`):** Apply and commit onto a dedicated local branch so `main` stays untouched until the developer merges.
3. **Apply + Snapshot Only:** Apply patch cleanly with a local recovery point so the developer commits manually.

## Post-apply recovery

Monitor health for the project's configured stabilization window after apply. If health degrades, trigger 1-click safe rollback (or prompt/escalate if rollback is unsafe). Remote `git push` remains strictly manual.
