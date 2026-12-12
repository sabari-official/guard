# Sandbox Infrastructure & Hardening Profiles (`VAL-003`)

Guardian AI enforces isolated execution via:

1. **Isolated Staging Worktree** (`apps/backend/guardian/modules/sandbox/infrastructure/worktree.py`): never alters original developer workspace files, omits `.env*` and symlinks pointing outside the project, and cleans up inside `try/finally`.
2. **Lockfile-Hashed Sandbox Cache** (`apps/backend/guardian/modules/sandbox/infrastructure/image_cache.py`): generates deterministic tags keyed by dependency lockfiles.
3. **Hardened Container Flags** (`apps/backend/guardian/modules/sandbox/infrastructure/backends.py`): enforces `--rm`, `--network=none` (or `--internal` zero-internet test network), `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`, `--user=65534:65534`, `--read-only`, memory/CPU/PID caps, single-slot queue (`max 1`), and stripped environment variables.
4. **Security Containment Suite:** Verified by `apps/backend/tests/security/test_sandbox_containment.py` and `apps/backend/tests/modules/test_verification_runner.py`.
