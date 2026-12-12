# Contributing

## Workflow

1. Select an open task in `TASKS.md`.
2. Read applicable requirements, architecture and security docs.
3. Create a focused branch.
4. Implement the smallest coherent change.
5. Add/update tests.
6. Run relevant checks.
7. Update docs and `CHANGELOG.md`.
8. Submit a completion report with evidence.

## Change discipline

- No unrelated refactors.
- No unapproved stack changes.
- No schema edits without migrations.
- No new dependencies without rationale.
- No security boundary changes without explicit review.
- Record significant decisions in `DECISIONS.md`.

## Commit guidance

Use descriptive, focused commits. Do not commit secrets, local databases, logs, generated artifacts or user project data.
