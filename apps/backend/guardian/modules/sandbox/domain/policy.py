"""Fail-closed sandbox security policy (VAL-003)."""

from __future__ import annotations

import fnmatch
import os
import re
import shlex
from collections.abc import Mapping
from pathlib import Path

from guardian.core.exceptions import SandboxDeniedError
from guardian.core.redaction import is_sensitive_key
from guardian.modules.projects.application.schemas import ProjectControls

_FORBIDDEN_SHELL_TOKENS = (";", "&&", "||", "|", ">", "<", "`", "$(", "\n", "\r")

_FORBIDDEN_MOUNT_PATTERNS = (
    ".ssh",
    ".gnupg",
    ".aws",
    ".kube",
    "docker.sock",
    "\\\\.\\pipe\\docker_engine",
    ".env",
    ".git/config",
    ".git-credentials",
)

_SENSITIVE_ENV_PREFIXES = (
    "GUARDIAN_",
    "AWS_",
    "AZURE_",
    "GCP_",
    "GOOGLE_",
    "GITHUB_",
    "GH_",
    "GITLAB_",
    "OPENAI_",
    "ANTHROPIC_",
    "GEMINI_",
    "GROQ_",
    "OPENROUTER_",
    "CLOUDFLARE_",
    "SSH_",
    "NPM_TOKEN",
    "PYPI_",
    "DOCKER_",
)

_SAFE_PASSTHROUGH_ENV_KEYS = frozenset(
    {
        "PATH",
        "PATHEXT",
        "SYSTEMROOT",
        "COMSPEC",
        "LANG",
        "LC_ALL",
        "TEMP",
        "TMP",
    }
)

_DIFF_HEADER_RE = re.compile(r"^(?:---|\+\+\+)\s+(?:[ab]/)?(.+?)(?:\t.*)?$")


class SandboxPolicyEngine:
    """Enforce project controls, command allowlists, path confinement, and env scrubbing."""

    def validate_execution_request(
        self,
        *,
        controls: ProjectControls,
        requested_command: str | None,
    ) -> tuple[str, list[str]]:
        """Validate mode checkboxes, allowlist membership, and argument tokenization."""
        if controls.modes.monitoring_only:
            raise SandboxDeniedError(
                "Sandbox execution blocked because Monitoring Only mode is enabled.",
            )
        if not controls.modes.fix_in_sandbox:
            raise SandboxDeniedError(
                "Fix in Sandbox checkbox is disabled for this project.",
            )

        allowed = [cmd.strip() for cmd in controls.sandbox.allowed_commands if cmd.strip()]
        if not allowed:
            raise SandboxDeniedError(
                "No allowlisted verification commands configured for this project.",
            )

        selected = (requested_command or allowed[0]).strip()
        if selected not in allowed:
            raise SandboxDeniedError(
                f"Command '{selected}' is not in the project's sandbox allowlist.",
            )

        for token in _FORBIDDEN_SHELL_TOKENS:
            if token in selected:
                raise SandboxDeniedError(
                    "Shell control operators are strictly forbidden in sandbox commands.",
                )

        raw_argv = shlex.split(selected, posix=os.name != "nt")
        argv = [
            tok[1:-1] if (len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in ('"', "'")) else tok
            for tok in raw_argv
        ]
        if not argv:
            raise SandboxDeniedError("Allowlisted sandbox command parsed to empty argument list.")
        return selected, argv

    def assert_safe_mount_path(self, candidate: Path, allowed_root: Path) -> Path:
        """Block path traversal, symlink escapes, and sensitive host credential mounts."""
        raw_str = str(candidate).replace("\\", "/").lower()
        for forbidden in _FORBIDDEN_MOUNT_PATTERNS:
            if forbidden in raw_str:
                raise SandboxDeniedError(
                    f"Mounting sensitive path matching '{forbidden}' into sandbox is forbidden.",
                )

        try:
            root_resolved = allowed_root.resolve(strict=True)
            resolved = candidate.resolve(strict=False)
            resolved.relative_to(root_resolved)
        except (OSError, ValueError) as exc:
            raise SandboxDeniedError(
                f"Sandbox mount/path '{candidate}' escapes confined root '{allowed_root}'.",
            ) from exc

        if candidate.is_symlink():
            try:
                link_target = candidate.resolve(strict=True)
                link_target.relative_to(root_resolved)
            except (OSError, ValueError) as exc:
                raise SandboxDeniedError(
                    f"Symlink '{candidate}' points outside confined sandbox root.",
                ) from exc

        return resolved

    def validate_candidate_diff(
        self,
        diff_text: str,
        *,
        protected_core_files: list[str],
        max_files_changed: int,
        max_lines_changed: int,
    ) -> list[str]:
        """Inspect diff headers and blast radius before applying inside isolated worktree."""
        touched_files: list[str] = []
        changed_lines = 0

        for line in diff_text.splitlines():
            header_match = _DIFF_HEADER_RE.match(line)
            if header_match:
                raw_path = header_match.group(1).strip()
                if raw_path == "/dev/null":
                    continue
                norm = raw_path.replace("\\", "/")
                if norm.startswith("/") or ".." in norm.split("/"):
                    raise SandboxDeniedError(
                        f"Diff target '{raw_path}' escapes sandbox worktree.",
                    )
                if any(fnmatch.fnmatch(norm, pat) for pat in protected_core_files):
                    raise SandboxDeniedError(
                        f"Diff touches protected core file '{raw_path}'.",
                    )
                if norm not in touched_files:
                    touched_files.append(norm)
            elif (line.startswith("+") and not line.startswith("+++")) or (
                line.startswith("-") and not line.startswith("---")
            ):
                changed_lines += 1

        if len(touched_files) > max_files_changed:
            raise SandboxDeniedError(
                f"Diff touches {len(touched_files)} files (limit: {max_files_changed}).",
            )
        if changed_lines > max_lines_changed:
            raise SandboxDeniedError(
                f"Diff modifies {changed_lines} lines (limit: {max_lines_changed}).",
            )
        return touched_files

    def build_scrubbed_env(
        self,
        base_env: Mapping[str, str] | None = None,
        *,
        extra_safe_env: Mapping[str, str] | None = None,
    ) -> dict[str, str]:
        """Strip all credentials, tokens, and host Guardian secrets from sandbox env."""
        source = os.environ if base_env is None else base_env
        clean: dict[str, str] = {}

        for key, value in source.items():
            upper = key.upper()
            if upper.startswith(_SENSITIVE_ENV_PREFIXES) or is_sensitive_key(key):
                continue
            if upper in _SAFE_PASSTHROUGH_ENV_KEYS:
                clean[key] = value

        clean["GUARDIAN_SANDBOX"] = "1"
        clean["PYTHONDONTWRITEBYTECODE"] = "1"
        clean["CI"] = "true"
        if extra_safe_env:
            for key, value in extra_safe_env.items():
                if not key.upper().startswith(_SENSITIVE_ENV_PREFIXES) and not is_sensitive_key(
                    key
                ):
                    clean[key] = value
        return clean
