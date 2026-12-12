"""Cached per-project sandbox image & lockfile digest manager (GUA-013)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import cast

from guardian.modules.projects.application.schemas import StackPreset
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
    """Compute dependency lockfile digests and track warm per-project cache keys."""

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
        self._index_path.write_text(json.dumps(entries, indent=2), encoding="utf-8")
