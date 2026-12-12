"""Security containment tests for Isolated Sandbox & VAL-003 gates."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from guardian.core.exceptions import SandboxDeniedError
from guardian.modules.projects.application.schemas import ProjectControls
from guardian.modules.sandbox.domain.policy import SandboxPolicyEngine
from guardian.modules.sandbox.infrastructure.backends import build_docker_run_args
from guardian.modules.sandbox.infrastructure.worktree import IsolatedWorktreeManager


@pytest.mark.security
def test_sandbox_policy_blocks_traversal_symlinks_secrets_and_shell_injection(
    tmp_path: Path,
) -> None:
    policy = SandboxPolicyEngine()

    sandbox_controls = ProjectControls.model_validate(
        {
            "project_id": "proj-1",
            "updated_at": datetime.now(UTC),
            "modes": {
                "monitoring_only": False,
                "ai_diagnosis": False,
                "fix_in_sandbox": True,
                "allow_safe_restart": False,
            },
            "sandbox": {"allowed_commands": ["pytest -q"]},
        }
    )

    # Disallowed command or shell metacharacters denied.
    with pytest.raises(SandboxDeniedError):
        policy.validate_execution_request(
            controls=sandbox_controls,
            requested_command="pytest -q && whoami",
        )
    with pytest.raises(SandboxDeniedError):
        policy.validate_execution_request(
            controls=sandbox_controls,
            requested_command="rm -rf /",
        )

    # Traversal and sensitive credential mounts denied.
    worktree = tmp_path / "wt"
    worktree.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")

    with pytest.raises(SandboxDeniedError):
        policy.assert_safe_mount_path(outside, worktree)
    with pytest.raises(SandboxDeniedError):
        policy.assert_safe_mount_path(worktree / ".ssh" / "id_rsa", worktree)
    with pytest.raises(SandboxDeniedError):
        policy.assert_safe_mount_path(worktree / ".env.local", worktree)
    with pytest.raises(SandboxDeniedError):
        policy.assert_safe_mount_path(Path("/var/run/docker.sock"), worktree)

    # Candidate diff touching protected files or escaping via '..' denied.
    bad_diff_traversal = "--- a/../outside.py\n+++ b/../outside.py\n+bad\n"
    with pytest.raises(SandboxDeniedError):
        policy.validate_candidate_diff(
            bad_diff_traversal,
            protected_core_files=[".env*"],
            max_files_changed=5,
            max_lines_changed=150,
        )

    bad_diff_protected = "--- a/.env.production\n+++ b/.env.production\n+KEY=hack\n"
    with pytest.raises(SandboxDeniedError):
        policy.validate_candidate_diff(
            bad_diff_protected,
            protected_core_files=[".env*"],
            max_files_changed=5,
            max_lines_changed=150,
        )

    # Blast-radius limit enforced.
    oversized_diff = "--- a/app.py\n+++ b/app.py\n" + "".join(f"+line_{i}\n" for i in range(15))
    with pytest.raises(SandboxDeniedError):
        policy.validate_candidate_diff(
            oversized_diff,
            protected_core_files=[],
            max_files_changed=5,
            max_lines_changed=10,
        )


@pytest.mark.security
def test_sandbox_env_scrubbing_and_docker_hardening_flags(tmp_path: Path) -> None:
    policy = SandboxPolicyEngine()
    host_env = {
        "PATH": "C:\\Windows\\System32",
        "GUARDIAN_API_AUTH_TOKEN": "super_secret_ipc_token",
        "OPENAI_API_KEY": "sk-live-secret-key",
        "AWS_SECRET_ACCESS_KEY": "aws-secret",
        "GITHUB_TOKEN": "ghp_secret12345678901234567890",
        "DATABASE_PASSWORD": "db-password",
    }
    clean = policy.build_scrubbed_env(host_env)
    assert clean["GUARDIAN_SANDBOX"] == "1"
    assert "GUARDIAN_API_AUTH_TOKEN" not in clean
    assert "OPENAI_API_KEY" not in clean
    assert "AWS_SECRET_ACCESS_KEY" not in clean
    assert "GITHUB_TOKEN" not in clean
    assert "DATABASE_PASSWORD" not in clean

    args = build_docker_run_args(
        docker_bin="docker",
        worktree_path=tmp_path,
        argv=["pytest", "-q"],
        env=clean,
        image_tag="guardian-sandbox/proj:abc123",
        network_mode="none",
    )
    assert "--rm" in args
    assert "--network=none" in args
    assert "--cap-drop=ALL" in args
    assert "--security-opt=no-new-privileges:true" in args
    assert "--user=65534:65534" in args
    assert "--read-only" in args
    assert "docker.sock" not in " ".join(args)
    assert "super_secret_ipc_token" not in " ".join(args)


@pytest.mark.security
def test_worktree_excludes_env_and_never_modifies_original_workspace(tmp_path: Path) -> None:
    project_root = tmp_path / "real-project"
    project_root.mkdir()
    target_py = project_root / "app.py"
    target_py.write_text("def greet():\n    return 'broken'\n", encoding="utf-8")
    env_file = project_root / ".env"
    env_file.write_text("SECRET_KEY=must_not_enter_sandbox\n", encoding="utf-8")

    diff = (
        "--- a/app.py\n"
        "+++ b/app.py\n"
        "@@ -1,2 +1,2 @@\n"
        " def greet():\n"
        "-    return 'broken'\n"
        "+    return 'fixed'\n"
    )
    mgr = IsolatedWorktreeManager()
    wt = mgr.stage_isolated_copy(
        project_root=project_root,
        staging_base=tmp_path / "staging",
        run_id="run-sec-1",
        candidate_diff=diff,
        protected_core_files=[".env*"],
    )
    try:
        assert wt.patch_sha256 is not None
        assert (wt.path / "app.py").read_text(encoding="utf-8") == (
            "def greet():\n    return 'fixed'\n"
        )
        # Sensitive .env was omitted from isolated worktree.
        assert not (wt.path / ".env").exists()
        # Original real workspace file remained 100% untouched.
        assert target_py.read_text(encoding="utf-8") == "def greet():\n    return 'broken'\n"
    finally:
        wt.cleanup()

    assert not wt.path.exists()
