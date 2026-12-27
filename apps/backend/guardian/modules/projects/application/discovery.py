"""Read-only project stack, dependency, command, and workspace fingerprint discovery."""

from __future__ import annotations

import hashlib
import json
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from guardian.core.permissions import resolve_confined_path
from guardian.integrations.git.client import GitCliAdapter, GitStatusSnapshot

_MANIFEST_CANDIDATES: tuple[tuple[str, str], ...] = (
    ("pyproject.toml", "python"),
    ("requirements.txt", "python"),
    ("requirements-dev.txt", "python"),
    ("package.json", "node"),
    ("pnpm-workspace.yaml", "node"),
    ("tsconfig.json", "typescript"),
    ("Cargo.toml", "rust"),
    ("go.mod", "go"),
    ("pom.xml", "java"),
    ("build.gradle", "java"),
    ("build.gradle.kts", "java"),
    ("docker-compose.yml", "docker"),
    ("compose.yaml", "docker"),
    ("Dockerfile", "docker"),
)
_COMPOSE_PORT_RE = re.compile(
    r"^\s*-\s*['\"]?(?:127\.0\.0\.1:)?(\d{2,5}):\d{2,5}(?:/(?:tcp|udp))?['\"]?"
)


@dataclass(slots=True)
class DiscoveryResult:
    """Read-only metadata discovered from a project folder."""

    languages: list[str] = field(default_factory=list)
    manifests: list[str] = field(default_factory=list)
    suggested_commands: list[str] = field(default_factory=list)
    discovered_ports: list[int] = field(default_factory=list)
    detected_log_paths: list[str] = field(default_factory=list)
    has_virtualenv: bool = False
    has_node_modules: bool = False
    git: GitStatusSnapshot | None = None
    fingerprint_sha256: str = ""


def _discover_python_commands(pyproject_path: Path) -> list[str]:
    commands: list[str] = []
    try:
        parsed = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError):
        return commands

    tool_section = parsed.get("tool")
    if isinstance(tool_section, dict):
        if "pytest" in tool_section:
            commands.append("pytest")
        if "ruff" in tool_section:
            commands.append("ruff check .")
        if "mypy" in tool_section:
            commands.append("mypy .")
    return commands


def _discover_node_commands(package_json_path: Path) -> list[str]:
    commands: list[str] = []
    try:
        parsed = json.loads(package_json_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return commands

    scripts = parsed.get("scripts")
    if isinstance(scripts, dict):
        for script_name in ("test", "lint", "typecheck", "build"):
            if script_name in scripts:
                commands.append(f"npm run {script_name}")
    return commands


def _extract_compose_ports(compose_path: Path) -> list[int]:
    ports: list[int] = []
    try:
        content = compose_path.read_text(encoding="utf-8", errors="replace")[:65536]
    except OSError:
        return ports
    for line in content.splitlines():
        match = _COMPOSE_PORT_RE.match(line)
        if match:
            port_num = int(match.group(1))
            if 1 <= port_num <= 65535 and port_num not in ports:
                ports.append(port_num)
    return ports


def _discover_subdir_manifests(
    project_root: Path,
    parent_dir_name: str,
    languages: list[str],
    manifests: list[str],
    suggested_commands: list[str],
) -> None:
    parent_dir = resolve_confined_path(project_root, parent_dir_name)
    if not parent_dir.is_dir():
        return
    for child in sorted(parent_dir.iterdir()):
        if not child.is_dir() or child.is_symlink():
            continue
        prefix = f"{parent_dir_name}/{child.name}"
        sub_py = resolve_confined_path(project_root, f"{prefix}/pyproject.toml")
        if sub_py.is_file():
            manifests.append(f"{prefix}/pyproject.toml")
            if "python" not in languages:
                languages.append("python")
            suggested_commands.extend(_discover_python_commands(sub_py))
        sub_pkg = resolve_confined_path(project_root, f"{prefix}/package.json")
        if sub_pkg.is_file():
            manifests.append(f"{prefix}/package.json")
            if "node" not in languages:
                languages.append("node")
            suggested_commands.extend(_discover_node_commands(sub_pkg))
        sub_cargo = resolve_confined_path(project_root, f"{prefix}/Cargo.toml")
        if sub_cargo.is_file():
            manifests.append(f"{prefix}/Cargo.toml")
            if "rust" not in languages:
                languages.append("rust")
            suggested_commands.extend(["cargo test", "cargo check"])
        sub_go = resolve_confined_path(project_root, f"{prefix}/go.mod")
        if sub_go.is_file():
            manifests.append(f"{prefix}/go.mod")
            if "go" not in languages:
                languages.append("go")
            suggested_commands.extend(["go test ./...", "go vet ./..."])


def _compute_workspace_fingerprint(
    project_root: Path,
    manifests: list[str],
    git_snapshot: GitStatusSnapshot,
) -> str:
    hasher = hashlib.sha256()
    hasher.update(f"git:{git_snapshot.branch or ''}:{git_snapshot.commit or ''}\n".encode())
    for changed in git_snapshot.changed_files:
        hasher.update(f"dirty:{changed}\n".encode())
    for rel_manifest in sorted(manifests):
        manifest_file = resolve_confined_path(project_root, rel_manifest)
        if manifest_file.is_file():
            try:
                hasher.update(manifest_file.read_bytes()[:65536])
            except OSError:
                continue
    return hasher.hexdigest()


def discover_project_readonly(
    project_root: Path,
    *,
    git_adapter: GitCliAdapter | None = None,
) -> DiscoveryResult:
    """Inspect a project root read-only without executing project code."""
    adapter = git_adapter or GitCliAdapter()
    languages: list[str] = []
    manifests: list[str] = []
    suggested_commands: list[str] = []
    discovered_ports: list[int] = []

    for rel_file, lang in _MANIFEST_CANDIDATES:
        candidate = resolve_confined_path(project_root, rel_file)
        if candidate.is_file():
            manifests.append(rel_file)
            if lang not in languages:
                languages.append(lang)

    # Detect .NET *.csproj / *.sln manifests at project root
    for entry in sorted(project_root.iterdir()):
        if (
            entry.is_file()
            and not entry.is_symlink()
            and entry.suffix.lower() in {".csproj", ".sln"}
        ):
            manifests.append(entry.name)
            if "dotnet" not in languages:
                languages.append("dotnet")
            suggested_commands.append("dotnet test")

    if "pyproject.toml" in manifests:
        suggested_commands.extend(
            _discover_python_commands(resolve_confined_path(project_root, "pyproject.toml"))
        )
    if "python" in languages:
        suggested_commands.append("python -m compileall -q .")
        has_tests = resolve_confined_path(project_root, "tests").is_dir() or any(
            p.is_file() and p.name.startswith("test_") and p.suffix == ".py"
            for p in project_root.iterdir()
        )
        if has_tests and "pytest" not in suggested_commands:
            suggested_commands.append("pytest")
    if "package.json" in manifests:
        suggested_commands.extend(
            _discover_node_commands(resolve_confined_path(project_root, "package.json"))
        )
    if "Cargo.toml" in manifests:
        suggested_commands.extend(["cargo test", "cargo check"])
    if "go.mod" in manifests:
        suggested_commands.extend(["go test ./...", "go vet ./..."])
    if "pom.xml" in manifests:
        suggested_commands.append("mvn test")
    if "build.gradle" in manifests or "build.gradle.kts" in manifests:
        suggested_commands.append("gradle test")
    for compose_name in ("docker-compose.yml", "compose.yaml"):
        if compose_name in manifests:
            for port in _extract_compose_ports(resolve_confined_path(project_root, compose_name)):
                if port not in discovered_ports:
                    discovered_ports.append(port)

    # Check common sub-project folders (depth 1, e.g., apps/, packages/, services/)
    for subdir_name in ("apps", "packages", "services"):
        _discover_subdir_manifests(
            project_root,
            subdir_name,
            languages,
            manifests,
            suggested_commands,
        )

    # Deduplicate suggested commands while preserving order
    unique_commands = list(dict.fromkeys(suggested_commands))

    has_venv = (
        resolve_confined_path(project_root, ".venv").is_dir()
        or resolve_confined_path(project_root, "venv").is_dir()
        or resolve_confined_path(project_root, "vemv").is_dir()
        or resolve_confined_path(project_root, "env").is_dir()
        or resolve_confined_path(project_root, "apps/backend/.venv").is_dir()
        or any(
            entry.is_dir() and not entry.is_symlink() and (entry / "pyvenv.cfg").is_file()
            for entry in project_root.iterdir()
        )
    )
    has_node_modules = resolve_confined_path(project_root, "node_modules").is_dir()

    detected_logs: list[str] = []
    logs_dir = resolve_confined_path(project_root, "logs")
    if logs_dir.is_dir():
        for entry in sorted(logs_dir.iterdir()):
            if entry.is_file() and entry.suffix.lower() in {".log", ".txt"}:
                detected_logs.append(f"logs/{entry.name}")
                if len(detected_logs) >= 10:
                    break

    git_snapshot = adapter.inspect_status(project_root)
    fingerprint = _compute_workspace_fingerprint(project_root, manifests, git_snapshot)

    return DiscoveryResult(
        languages=languages,
        manifests=manifests,
        suggested_commands=unique_commands,
        discovered_ports=discovered_ports,
        detected_log_paths=detected_logs,
        has_virtualenv=has_venv,
        has_node_modules=has_node_modules,
        git=git_snapshot,
        fingerprint_sha256=fingerprint,
    )
