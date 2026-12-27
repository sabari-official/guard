"""Cached per-project sandbox image & lockfile digest manager (GUA-013)."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import cast

from guardian.core.redaction import redact_text
from guardian.modules.projects.application.schemas import StackPreset
from guardian.modules.sandbox.infrastructure.backends import _windows_low_priority_flags
from guardian.modules.verification.application.schemas import SandboxCacheInfo

_LOCKFILES = (
    "pyproject.toml",
    "requirements.txt",
    "poetry.lock",
    "package.json",
    "package-lock.json",
    "pnpm-lock.yaml",
    "Cargo.toml",
    "Cargo.lock",
)

_BASE_IMAGE_MAP: dict[StackPreset, str] = {
    "auto": "python:3.11-slim",
    "python-fastapi": "python:3.11-slim",
    "node-react-vite": "node:22-alpine",
    "fullstack": "node:22-bookworm-slim",
    "docker-compose": "docker:27-cli",
    "custom": "python:3.11-slim",
}


class SandboxImageCacheManager:
    """Compute dependency lockfile digests and track/build warm per-project container images."""

    def __init__(self, cache_index_path: Path) -> None:
        self._index_path = cache_index_path

    def compute_lockfile_hash(self, project_root: Path) -> str:
        hasher = hashlib.sha256()
        found_any = False
        for rel in _LOCKFILES:
            target = project_root / rel
            if target.is_file():
                found_any = True
                hasher.update(rel.encode("utf-8"))
                hasher.update(b"\x00")
                hasher.update(target.read_bytes())
        if not found_any:
            hasher.update(b"no-lockfiles")
        return hasher.hexdigest()

    def resolve_cache(
        self,
        *,
        project_id: str,
        project_root: Path,
        stack_preset: StackPreset,
        record_build: bool = False,
    ) -> SandboxCacheInfo:
        lockfile_hash = self.compute_lockfile_hash(project_root)
        cache_id = f"sbx-{project_id[:12]}-{lockfile_hash[:12]}"
        image_tag = f"guardian-sandbox/{project_id[:12]}:{lockfile_hash[:12]}"
        base_image = _BASE_IMAGE_MAP.get(stack_preset, "python:3.11-slim")

        entries = self._load_index()
        cache_hit = entries.get(project_id) == lockfile_hash
        if record_build and not cache_hit:
            entries[project_id] = lockfile_hash
            self._save_index(entries)

        return SandboxCacheInfo(
            cache_id=cache_id,
            project_id=project_id,
            stack_preset=stack_preset,
            lockfile_hash=lockfile_hash,
            image_tag=image_tag,
            cache_hit=cache_hit,
            base_image=base_image,
        )

    def has_docker_image(self, *, docker_bin: str, image_tag: str) -> bool:
        """Return True when `image_tag` exists locally on the Docker daemon."""
        low_flags = _windows_low_priority_flags()
        try:
            inspect_proc = subprocess.run(  # noqa: S603
                [docker_bin, "image", "inspect", image_tag],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=5.0,
                shell=False,
                check=False,
                creationflags=low_flags,
            )
            return inspect_proc.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False

    def ensure_base_docker_image(
        self,
        *,
        docker_bin: str,
        base_image: str,
        image_tag: str,
        timeout_sec: float = 90.0,
    ) -> tuple[bool, str]:
        """Build a minimal base image without project dependencies for syntax-only checks."""
        low_flags = _windows_low_priority_flags()
        if self.has_docker_image(docker_bin=docker_bin, image_tag=image_tag):
            return True, f"Base Docker image already available: {image_tag}"

        with tempfile.TemporaryDirectory(prefix="guardian-docker-base-") as tmp_dir:
            ctx = Path(tmp_dir)
            dockerfile_path = ctx / "Dockerfile"
            dockerfile_path.write_text(
                f"FROM {base_image}\nWORKDIR /workspace\n",
                encoding="utf-8",
            )
            build_env = dict(os.environ)
            build_env["DOCKER_CLI_HINTS"] = "false"
            build_proc = subprocess.run(  # noqa: S603
                [
                    docker_bin,
                    "build",
                    "-t",
                    image_tag,
                    "-f",
                    str(dockerfile_path),
                    str(ctx),
                ],
                env=build_env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_sec,
                shell=False,
                check=False,
                creationflags=low_flags,
            )
            combined = redact_text(f"{build_proc.stdout}\n{build_proc.stderr}".strip())[-2000:]
            if build_proc.returncode == 0:
                return True, combined or f"Built base Docker image {image_tag}"
            return False, combined or f"Base Docker build exited with code {build_proc.returncode}"

    def ensure_docker_image_built(
        self,
        *,
        docker_bin: str,
        project_root: Path,
        cache_info: SandboxCacheInfo,
        timeout_sec: float = 120.0,
    ) -> tuple[bool, str]:
        """Inspect or build a per-project non-root container image cleanly (no secrets baked in)."""
        low_flags = _windows_low_priority_flags()
        if self.has_docker_image(docker_bin=docker_bin, image_tag=cache_info.image_tag):
            return True, f"Warm Docker image already available: {cache_info.image_tag}"

        with tempfile.TemporaryDirectory(prefix="guardian-docker-ctx-") as tmp_dir:
            ctx = Path(tmp_dir)
            dockerfile_lines = [
                f"FROM {cache_info.base_image}",
                "WORKDIR /workspace",
            ]
            # Copy only non-secret dependency manifests when present for fast pre-cached layers.
            req_file = project_root / "requirements.txt"
            if req_file.is_file() and cache_info.base_image.startswith("python:"):
                shutil.copy2(req_file, ctx / "requirements.txt")
                dockerfile_lines.append("COPY requirements.txt /tmp/requirements.txt")
                dockerfile_lines.append(
                    "RUN pip install --no-cache-dir -r /tmp/requirements.txt pytest"
                )
            elif cache_info.base_image.startswith("python:"):
                dockerfile_lines.append("RUN pip install --no-cache-dir pytest")

            dockerfile_path = ctx / "Dockerfile"
            dockerfile_path.write_text("\n".join(dockerfile_lines) + "\n", encoding="utf-8")

            build_env = dict(os.environ)
            build_env["DOCKER_CLI_HINTS"] = "false"
            build_proc = subprocess.run(  # noqa: S603
                [
                    docker_bin,
                    "build",
                    "-t",
                    cache_info.image_tag,
                    "-f",
                    str(dockerfile_path),
                    str(ctx),
                ],
                env=build_env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_sec,
                shell=False,
                check=False,
                creationflags=low_flags,
            )
            combined = redact_text(
                f"{build_proc.stdout}\n{build_proc.stderr}".strip(),
            )[-3000:]
            if build_proc.returncode == 0:
                return True, combined or f"Built Docker sandbox image {cache_info.image_tag}"
            return False, combined or f"Docker build exited with code {build_proc.returncode}"

    def _load_index(self) -> dict[str, str]:
        if not self._index_path.is_file():
            return {}
        try:
            raw = json.loads(self._index_path.read_text(encoding="utf-8"))
            return cast(dict[str, str], raw) if isinstance(raw, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    def _save_index(self, entries: dict[str, str]) -> None:
        self._index_path.parent.mkdir(parents=True, exist_ok=True)
        self._save_text(json.dumps(entries, indent=2))

    def _save_text(self, text: str) -> None:
        self._index_path.write_text(text, encoding="utf-8")
