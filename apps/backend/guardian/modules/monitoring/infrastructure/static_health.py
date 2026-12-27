"""Read-only static code, dependency, virtualenv, and env-key health collectors (0 AI tokens)."""

from __future__ import annotations

import ast
import json
import re
import sys
import tomllib
from fnmatch import fnmatch
from pathlib import Path

from guardian.core.redaction import redact_text
from guardian.modules.monitoring.application.schemas import ResourceStatus
from guardian.modules.monitoring.infrastructure.codebase_analyzer import (
    collect_whole_codebase_static_analysis,
)
from guardian.modules.monitoring.infrastructure.collectors import (
    CollectedObservation,
    CollectedResource,
    CollectorBatch,
)

_SKIP_DIRS = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        ".venv",
        "venv",
        "env",
        "vemv",
        ".cargo-target",
        "__pycache__",
        "dist",
        "build",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
    }
)
_MAX_PY_FILES = 200
_MAX_FILE_BYTES = 262_144

_IMPORT_TO_PYPI: dict[str, str] = {
    "cv2": "opencv-python",
    "pil": "pillow",
    "dotenv": "python-dotenv",
    "yaml": "pyyaml",
    "bs4": "beautifulsoup4",
    "sklearn": "scikit-learn",
    "fitz": "pymupdf",
    "jose": "python-jose",
    "jwt": "pyjwt",
    "google": "google-generativeai",
    "serial": "pyserial",
    "usb": "pyusb",
    "wx": "wxpython",
    "gi": "pygobject",
    "magic": "python-magic",
    "dateutil": "python-dateutil",
    "docx": "python-docx",
    "pptx": "python-pptx",
    "openpyxl": "openpyxl",
    "git": "gitpython",
    "crypto": "pycryptodome",
    "cryptodome": "pycryptodome",
}
_GOOGLE_PYPI_VARIANTS = frozenset(
    {
        "google-generativeai",
        "google-genai",
        "google-cloud-storage",
        "google-auth",
        "google-api-python-client",
        "protobuf",
    }
)
_REQ_SPLIT_RE = re.compile(r"[<>=!~;\[\s]")
_ENV_KEY_LINE_RE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=")
_OS_ENV_INDEX_RE = re.compile(r"""os\.environ\[\s*['"]([A-Za-z_][A-Za-z0-9_]*)['"]\s*\]""")
_STDLIB_MODULES: frozenset[str] = frozenset(getattr(sys, "stdlib_module_names", set()))


def _normalize_pkg(name: str) -> str:
    return name.strip().lower().replace("_", "-")


def _is_ignored(rel_posix: str, ignored_globs: list[str]) -> bool:
    for pat in ignored_globs:
        cleaned = pat.rstrip("/")
        if fnmatch(rel_posix, pat) or fnmatch(rel_posix, cleaned):
            return True
        if cleaned.endswith("/**") and rel_posix.split("/", 1)[0] == cleaned[:-3]:
            return True
    return False


def find_python_virtualenvs(project_root: Path) -> list[Path]:
    """Locate local Python virtualenvs (e.g. .venv, venv, vemv, apps/backend/.venv)."""
    venvs: list[Path] = []
    candidates = [
        project_root / ".venv",
        project_root / "venv",
        project_root / "env",
        project_root / "vemv",
        project_root / "apps" / "backend" / ".venv",
    ]
    try:
        for child in sorted(project_root.iterdir()):
            if (
                child.is_dir()
                and not child.is_symlink()
                and (child / "pyvenv.cfg").is_file()
                and child not in candidates
            ):
                candidates.append(child)
    except OSError:
        pass

    for cand in candidates:
        if cand.is_dir() and not cand.is_symlink() and (cand / "pyvenv.cfg").is_file():
            venvs.append(cand)
    return venvs


def _installed_dist_packages(venv_dir: Path) -> set[str]:
    installed: set[str] = set()
    site_candidates = [venv_dir / "Lib" / "site-packages"]
    lib_dir = venv_dir / "lib"
    if lib_dir.is_dir():
        try:
            for py_dir in lib_dir.iterdir():
                if py_dir.is_dir() and py_dir.name.startswith("python"):
                    site_candidates.append(py_dir / "site-packages")
        except OSError:
            pass

    for sp in site_candidates:
        if not sp.is_dir():
            continue
        try:
            for entry in sp.iterdir():
                name = entry.name
                if name.endswith(".dist-info"):
                    pkg = name.split("-", 1)[0]
                    installed.add(_normalize_pkg(pkg))
                elif name.endswith(".egg-info"):
                    pkg = name.split("-", 1)[0].removesuffix(".egg")
                    installed.add(_normalize_pkg(pkg))
        except OSError:
            continue
    return installed


def _parse_requirements_txt(req_path: Path) -> tuple[list[tuple[str, str]], list[str]]:
    """Return ([(normalized_pkg, raw_spec)], manifest_flaws)."""
    declared: list[tuple[str, str]] = []
    flaws: list[str] = []
    seen_specs: dict[str, str] = {}
    try:
        raw_lines = req_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return declared, flaws

    for line in raw_lines:
        stripped = line.split("#", 1)[0].strip()
        if not stripped or stripped.startswith(("-", "--")):
            continue
        pkg_raw = _REQ_SPLIT_RE.split(stripped, maxsplit=1)[0].strip()
        if not pkg_raw:
            continue
        norm = _normalize_pkg(pkg_raw)
        if norm in seen_specs and seen_specs[norm] != stripped:
            flaws.append(
                f"Conflicting/duplicate entry for '{pkg_raw}' in {req_path.name}: "
                f"'{seen_specs[norm]}' vs '{stripped}'"
            )
        seen_specs[norm] = stripped
        declared.append((norm, stripped))

    if (
        "mediapipe" in seen_specs
        and "mediapipe==0.10." in seen_specs["mediapipe"]
        and "numpy" in seen_specs
        and seen_specs["numpy"] == "numpy"
    ):
        flaws.append(
            "mediapipe==0.10.x paired with unpinned 'numpy' often breaks on numpy>=2.0 "
            "(pin 'numpy<2' or upgrade mediapipe)."
        )
    if "google-generativeai" in seen_specs:
        flaws.append(
            "'google-generativeai' in requirements.txt is deprecated; migrate to 'google-genai'."
        )
    return declared, flaws


def _parse_pyproject_dependencies(pyproject_path: Path) -> list[str]:
    try:
        parsed = tomllib.loads(pyproject_path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError):
        return []

    deps: list[str] = []
    project_tbl = parsed.get("project")
    if isinstance(project_tbl, dict):
        raw_deps = project_tbl.get("dependencies")
        if isinstance(raw_deps, list):
            for item in raw_deps:
                if isinstance(item, str):
                    pkg = _REQ_SPLIT_RE.split(item.strip(), maxsplit=1)[0].strip()
                    if pkg:
                        deps.append(_normalize_pkg(pkg))
    return deps


def _collect_python_files(project_root: Path, ignored_globs: list[str]) -> list[Path]:
    found: list[Path] = []

    def _walk(directory: Path, depth: int) -> None:
        if len(found) >= _MAX_PY_FILES or depth > 5:
            return
        try:
            entries = sorted(directory.iterdir())
        except OSError:
            return
        for entry in entries:
            if entry.is_symlink():
                continue
            if entry.is_dir():
                if entry.name in _SKIP_DIRS or (entry / "pyvenv.cfg").is_file():
                    continue
                rel_dir = entry.relative_to(project_root).as_posix()
                if _is_ignored(rel_dir, ignored_globs):
                    continue
                _walk(entry, depth + 1)
            elif entry.is_file() and entry.suffix == ".py":
                rel_file = entry.relative_to(project_root).as_posix()
                if not _is_ignored(rel_file, ignored_globs):
                    found.append(entry)
                    if len(found) >= _MAX_PY_FILES:
                        return

    _walk(project_root, 0)
    return found


def _read_env_key_names(env_path: Path) -> set[str]:
    """Extract ONLY environment variable key names (never secret values)."""
    keys: set[str] = set()
    try:
        for line in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            m = _ENV_KEY_LINE_RE.match(stripped)
            if m:
                keys.add(m.group(1))
    except OSError:
        pass
    return keys


def _local_module_exists(project_root: Path, mod_parts: list[str]) -> bool:
    if not mod_parts:
        return False
    base = project_root.joinpath(*mod_parts)
    if (base.with_suffix(".py")).is_file() or (base / "__init__.py").is_file():
        return True
    if base.is_dir():
        return True
    src_base = project_root / "src" / Path(*mod_parts)
    return (
        src_base.with_suffix(".py").is_file()
        or (src_base / "__init__.py").is_file()
        or src_base.is_dir()
    )


def _audit_python_project(
    project_root: Path,
    ignored_globs: list[str],
    batch: CollectorBatch,
) -> None:
    py_files = _collect_python_files(project_root, ignored_globs)
    req_path = project_root / "requirements.txt"
    pyproject_path = project_root / "pyproject.toml"
    has_python_manifests = req_path.is_file() or pyproject_path.is_file()
    if not py_files and not has_python_manifests:
        return

    local_roots: set[str] = set()
    try:
        for entry in project_root.iterdir():
            if entry.is_symlink():
                continue
            if (
                entry.is_dir()
                and entry.name not in _SKIP_DIRS
                and not (entry / "pyvenv.cfg").is_file()
            ):
                local_roots.add(entry.name)
            elif entry.is_file() and entry.suffix == ".py":
                local_roots.add(entry.stem)
    except OSError:
        pass
    src_dir = project_root / "src"
    if src_dir.is_dir():
        try:
            for entry in src_dir.iterdir():
                if entry.is_dir() and not entry.is_symlink():
                    local_roots.add(entry.name)
        except OSError:
            pass

    syntax_errors: list[str] = []
    broken_local_imports: list[str] = []
    imported_third_party: dict[str, list[str]] = {}
    referenced_env_keys: set[str] = set()

    for py_file in py_files:
        try:
            if py_file.stat().st_size > _MAX_FILE_BYTES:
                continue
            source = py_file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue

        rel = py_file.relative_to(project_root).as_posix()
        for env_match in _OS_ENV_INDEX_RE.finditer(source):
            referenced_env_keys.add(env_match.group(1))

        try:
            tree = ast.parse(source, filename=rel)
        except SyntaxError as exc:
            msg = f"{rel}:{exc.lineno or 1}: SyntaxError: {exc.msg}"
            syntax_errors.append(msg)
            batch.observations.append(
                CollectedObservation(
                    collector="static_code_analysis",
                    severity="error",
                    signal_key=f"static.syntax_error:{rel}",
                    summary=redact_text(msg),
                    metrics={"path": rel, "line": exc.lineno or 1, "error": exc.msg or "syntax"},
                )
            )
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".", 1)[0]
                    if top in local_roots:
                        parts = alias.name.split(".")
                        if not _local_module_exists(project_root, parts):
                            broken = f"{rel}:{node.lineno}: broken local import '{alias.name}'"
                            broken_local_imports.append(broken)
                    elif top and top not in _STDLIB_MODULES:
                        imported_third_party.setdefault(top, []).append(rel)
            elif isinstance(node, ast.ImportFrom) and node.module:
                if node.level > 0:
                    parent_dir = py_file.parent
                    for _ in range(node.level - 1):
                        parent_dir = parent_dir.parent
                    mod_parts = node.module.split(".")
                    target_py = parent_dir.joinpath(*mod_parts).with_suffix(".py")
                    target_pkg = parent_dir.joinpath(*mod_parts) / "__init__.py"
                    if not target_py.is_file() and not target_pkg.is_file():
                        broken_local_imports.append(
                            f"{rel}:{node.lineno}: broken relative import '{node.module}'"
                        )
                    continue
                top = node.module.split(".", 1)[0]
                if top in local_roots:
                    parts = node.module.split(".")
                    if not _local_module_exists(project_root, parts):
                        broken_local_imports.append(
                            f"{rel}:{node.lineno}: broken local import '{node.module}'"
                        )
                elif top and top not in _STDLIB_MODULES:
                    imported_third_party.setdefault(top, []).append(rel)

    if broken_local_imports:
        batch.observations.append(
            CollectedObservation(
                collector="static_code_analysis",
                severity="error",
                signal_key="static.broken_local_import",
                summary=redact_text(
                    f"Broken local import(s) detected: {'; '.join(broken_local_imports[:4])}"
                ),
                metrics={"broken_imports": broken_local_imports[:10]},
            )
        )

    batch.resources.append(
        CollectedResource(
            resource_type="code_health",
            target=f"python ({len(py_files)} files)",
            status="error" if (syntax_errors or broken_local_imports) else "healthy",
            details={
                "files_scanned": len(py_files),
                "syntax_errors": len(syntax_errors),
                "broken_local_imports": len(broken_local_imports),
            },
        )
    )

    # Dependency & virtualenv audit
    req_declared, req_flaws = _parse_requirements_txt(req_path) if req_path.is_file() else ([], [])
    pyproject_declared = (
        _parse_pyproject_dependencies(pyproject_path) if pyproject_path.is_file() else []
    )
    declared_pkgs = {pkg for pkg, _ in req_declared} | set(pyproject_declared)
    venvs = find_python_virtualenvs(project_root)

    missing_in_venv: list[str] = []
    if declared_pkgs and venvs:
        installed = set()
        for v in venvs:
            installed |= _installed_dist_packages(v)
        missing_in_venv = sorted(pkg for pkg in declared_pkgs if pkg not in installed)
    elif declared_pkgs and not venvs:
        missing_in_venv = sorted(declared_pkgs)

    undeclared_imports: list[str] = []
    if has_python_manifests:
        for mod, files in sorted(imported_third_party.items()):
            low = mod.lower()
            if low == "google" and any(g in declared_pkgs for g in _GOOGLE_PYPI_VARIANTS):
                continue
            mapped = _IMPORT_TO_PYPI.get(low, _normalize_pkg(mod))
            if _normalize_pkg(mod) not in declared_pkgs and mapped not in declared_pkgs:
                undeclared_imports.append(f"{mod} (expected '{mapped}', in {files[0]})")

    if missing_in_venv:
        venv_label = venvs[0].name if venvs else "no virtualenv found"
        batch.observations.append(
            CollectedObservation(
                collector="dependency_health",
                severity="error",
                signal_key="deps.missing_packages",
                summary=(
                    f"Missing {len(missing_in_venv)} declared Python package(s) in {venv_label}: "
                    f"{', '.join(missing_in_venv[:8])}"
                ),
                metrics={
                    "missing_count": len(missing_in_venv),
                    "missing_packages": missing_in_venv[:25],
                    "virtualenv": venv_label,
                },
            )
        )

    if undeclared_imports:
        batch.observations.append(
            CollectedObservation(
                collector="dependency_health",
                severity="error",
                signal_key="deps.undeclared_import",
                summary=(
                    f"Imported module(s) missing from manifest: {'; '.join(undeclared_imports[:5])}"
                ),
                metrics={"undeclared_imports": undeclared_imports[:15]},
            )
        )

    if req_flaws:
        batch.observations.append(
            CollectedObservation(
                collector="dependency_health",
                severity="warning",
                signal_key="deps.manifest_flaw",
                summary=f"Dependency manifest flaw(s): {'; '.join(req_flaws[:3])}",
                metrics={"flaws": req_flaws[:10]},
            )
        )

    if has_python_manifests:
        dep_status: ResourceStatus = (
            "error"
            if (missing_in_venv or undeclared_imports)
            else ("degraded" if req_flaws else "healthy")
        )
        batch.resources.append(
            CollectedResource(
                resource_type="dependency_health",
                target="requirements.txt" if req_path.is_file() else "pyproject.toml",
                status=dep_status,
                details={
                    "declared_count": len(declared_pkgs),
                    "virtualenvs": [v.name for v in venvs],
                    "missing_in_venv": len(missing_in_venv),
                    "undeclared_imports": len(undeclared_imports),
                    "manifest_flaws": len(req_flaws),
                },
            )
        )

    # Safe .env key-name comparison (never reads or logs secret values)
    env_file = project_root / ".env"
    env_example = project_root / ".env.example"
    if env_example.is_file() or (env_file.is_file() and referenced_env_keys):
        expected_keys = _read_env_key_names(env_example) if env_example.is_file() else set()
        expected_keys |= referenced_env_keys
        present_keys = _read_env_key_names(env_file) if env_file.is_file() else set()
        missing_keys = sorted(expected_keys - present_keys)
        if missing_keys:
            batch.observations.append(
                CollectedObservation(
                    collector="dependency_health",
                    severity="warning",
                    signal_key="env.missing_keys",
                    summary=(
                        "Missing environment variable key(s) in .env: "
                        f"{', '.join(missing_keys[:8])}"
                    ),
                    metrics={"missing_keys": missing_keys[:20]},
                )
            )


def _audit_node_project(project_root: Path, batch: CollectorBatch) -> None:
    pkg_json = project_root / "package.json"
    if not pkg_json.is_file():
        return
    try:
        parsed = json.loads(pkg_json.read_text(encoding="utf-8", errors="replace"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        batch.resources.append(
            CollectedResource(
                resource_type="dependency_health",
                target="package.json",
                status="error",
                details={"error": redact_text(str(exc))},
            )
        )
        batch.observations.append(
            CollectedObservation(
                collector="static_code_analysis",
                severity="error",
                signal_key="static.syntax_error:package.json",
                summary=f"Invalid JSON in package.json: {redact_text(str(exc))}",
            )
        )
        return

    deps: dict[str, object] = {}
    if isinstance(parsed, dict):
        for key in ("dependencies", "devDependencies"):
            section = parsed.get(key)
            if isinstance(section, dict):
                deps.update(section)
    if not deps:
        return

    nm_dir = project_root / "node_modules"
    missing_node_pkgs: list[str] = []
    if not nm_dir.is_dir():
        missing_node_pkgs = sorted(deps.keys())
    else:
        for pkg_name in sorted(deps.keys()):
            if not (nm_dir / Path(*pkg_name.split("/"))).is_dir():
                missing_node_pkgs.append(pkg_name)

    if missing_node_pkgs:
        batch.observations.append(
            CollectedObservation(
                collector="dependency_health",
                severity="error",
                signal_key="deps.node_missing_packages",
                summary=(
                    f"Missing {len(missing_node_pkgs)} Node package(s) in node_modules: "
                    f"{', '.join(missing_node_pkgs[:8])}"
                ),
                metrics={"missing_packages": missing_node_pkgs[:25]},
            )
        )
    batch.resources.append(
        CollectedResource(
            resource_type="dependency_health",
            target="package.json",
            status="error" if missing_node_pkgs else "healthy",
            details={
                "declared_count": len(deps),
                "missing_in_node_modules": len(missing_node_pkgs),
            },
        )
    )


def _reconcile_whole_codebase_findings(
    batch: CollectorBatch,
    deep_batch: CollectorBatch,
) -> None:
    """Merge whole-codebase findings into *batch* and update aggregate health resources."""
    batch.observations.extend(deep_batch.observations)
    batch.resources.extend(deep_batch.resources)

    def _finding_count(obs: CollectedObservation) -> int:
        findings = obs.metrics.get("findings")
        return len(findings) if isinstance(findings, list) and findings else 1

    py_err = 0
    py_warn = 0
    sec_total = 0
    counts_by_key: dict[str, int] = {}

    for obs in deep_batch.observations:
        count = _finding_count(obs)
        counts_by_key[obs.signal_key] = counts_by_key.get(obs.signal_key, 0) + count
        if obs.signal_key in {
            "static.broken_symbol_import",
            "static.call_signature_mismatch",
            "static.undefined_name",
        }:
            py_err += count
        elif obs.signal_key in {"static.runtime_bug_pattern", "security.static_anti_pattern"}:
            py_warn += count
        if obs.signal_key.startswith("security."):
            sec_total += count

    for res in batch.resources:
        if res.resource_type == "code_health":
            if py_err > 0:
                res.status = "error"
            elif py_warn > 0 and res.status == "healthy":
                res.status = "degraded"
            res.details.update(
                {
                    "broken_symbol_imports": counts_by_key.get("static.broken_symbol_import", 0),
                    "call_signature_mismatches": counts_by_key.get(
                        "static.call_signature_mismatch", 0
                    ),
                    "undefined_names": counts_by_key.get("static.undefined_name", 0),
                    "runtime_bug_patterns": counts_by_key.get("static.runtime_bug_pattern", 0),
                    "security_anti_patterns": counts_by_key.get("security.static_anti_pattern", 0),
                }
            )

    if sec_total > 0:
        batch.resources.append(
            CollectedResource(
                resource_type="security_health",
                target="static-code-security",
                status="degraded",
                details={"findings": sec_total},
            )
        )


def collect_static_and_dependency_health(
    project_root: Path,
    *,
    ignored_paths: list[str] | None = None,
) -> CollectorBatch:
    """Run fast, read-only whole-codebase syntax, bug, security, import, and dep checks."""
    batch = CollectorBatch()
    if not project_root.is_dir():
        return batch
    ignored = ignored_paths or []
    _audit_python_project(project_root, ignored, batch)
    _audit_node_project(project_root, batch)
    deep_batch = collect_whole_codebase_static_analysis(project_root, ignored_paths=ignored)
    _reconcile_whole_codebase_findings(batch, deep_batch)
    return batch
