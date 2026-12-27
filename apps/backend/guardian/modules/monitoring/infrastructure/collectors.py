"""Deterministic, secret-redacting monitoring collectors (AI-independent)."""

from __future__ import annotations

import re
import socket
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

import httpx
import psutil

from guardian.core.permissions import resolve_confined_path
from guardian.core.redaction import redact_text, redact_value
from guardian.modules.monitoring.application.schemas import ObservationSeverity, ResourceStatus
from guardian.modules.monitoring.domain.log_clustering import cluster_log_lines
from guardian.modules.projects.application.discovery import discover_project_readonly

_SKIP_DB_SCAN_DIRS = frozenset(
    {".git", "node_modules", ".venv", "venv", ".cargo-target", "__pycache__", "dist", "build"}
)
_KNOWN_LOCAL_DB_PORTS: dict[int, str] = {
    5432: "postgresql",
    6379: "redis",
    3306: "mysql",
    27017: "mongodb",
}

_DEFAULT_LOG_ERROR_RE = re.compile(
    r"(?:ERROR|CRITICAL|FATAL|Exception|Traceback|EADDRINUSE|Unhandled)",
    re.IGNORECASE,
)
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


@dataclass(slots=True)
class CollectedObservation:
    collector: str
    severity: ObservationSeverity
    signal_key: str
    summary: str
    metrics: dict[str, object] = field(default_factory=dict)


@dataclass(slots=True)
class CollectedResource:
    resource_type: str
    target: str
    status: ResourceStatus
    details: dict[str, object] = field(default_factory=dict)


@dataclass(slots=True)
class CollectorBatch:
    resources: list[CollectedResource] = field(default_factory=list)
    observations: list[CollectedObservation] = field(default_factory=list)


def collect_process_state(patterns: list[str]) -> CollectorBatch:
    """Inspect running processes matching configured patterns (read-only)."""
    batch = CollectorBatch()
    targets = [p.strip() for p in patterns if p.strip()]
    if not targets:
        batch.resources.append(
            CollectedResource(
                resource_type="process",
                target="configured-processes",
                status="stale",
                details={"note": "No process patterns configured"},
            )
        )
        return batch

    procs: list[tuple[int, str, str]] = []
    for proc in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            pid = int(proc.info["pid"])
            name = str(proc.info.get("name") or "")
            cmd = " ".join(proc.info.get("cmdline") or [])
            procs.append((pid, name, redact_text(cmd)))
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue

    for pat in targets:
        low = pat.lower()
        matches = [p for p in procs if low in p[1].lower() or low in p[2].lower()]
        if matches:
            batch.resources.append(
                CollectedResource(
                    resource_type="process",
                    target=pat,
                    status="healthy",
                    details={"pids": [m[0] for m in matches[:10]]},
                )
            )
        else:
            batch.resources.append(
                CollectedResource(
                    resource_type="process",
                    target=pat,
                    status="degraded",
                    details={"matched_pids": 0},
                )
            )
            batch.observations.append(
                CollectedObservation(
                    collector="process_monitoring",
                    severity="warning",
                    signal_key=f"process.missing:{pat}",
                    summary=f"Configured process '{pat}' is not currently running.",
                    metrics={"pattern": pat, "matched_count": 0},
                )
            )
    return batch


def collect_port_conflicts(ports: list[int]) -> CollectorBatch:
    """Probe local loopback ports cleanly without elevated privileges."""
    batch = CollectorBatch()
    for port in ports:
        if port <= 0 or port > 65535:
            continue
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.25)
            is_open = sock.connect_ex(("127.0.0.1", port)) == 0
        status: ResourceStatus = "healthy" if is_open else "degraded"
        batch.resources.append(
            CollectedResource(
                resource_type="port",
                target=f"127.0.0.1:{port}",
                status=status,
                details={"listening": is_open},
            )
        )
        if not is_open:
            batch.observations.append(
                CollectedObservation(
                    collector="port_monitoring",
                    severity="warning",
                    signal_key=f"port.down:{port}",
                    summary=f"Expected local port 127.0.0.1:{port} is not listening.",
                    metrics={"port": port, "listening": False},
                )
            )
    return batch


def collect_log_tail(
    project_root: Path,
    log_paths: list[str],
    filter_regex: str | None = None,
) -> CollectorBatch:
    """Read bounded, path-confined log tails and redact any secrets before storage."""
    batch = CollectorBatch()
    compiled_filter = _DEFAULT_LOG_ERROR_RE
    if filter_regex:
        try:
            compiled_filter = re.compile(filter_regex, re.IGNORECASE)
        except re.error:
            compiled_filter = _DEFAULT_LOG_ERROR_RE

    for rel_path in log_paths:
        try:
            target_file = resolve_confined_path(project_root, rel_path)
        except Exception:
            batch.resources.append(
                CollectedResource(
                    resource_type="log_file",
                    target=rel_path,
                    status="error",
                    details={"error": "Path escapes project root"},
                )
            )
            continue

        if not target_file.is_file():
            batch.resources.append(
                CollectedResource(
                    resource_type="log_file",
                    target=rel_path,
                    status="stale",
                    details={"exists": False},
                )
            )
            continue

        try:
            size = target_file.stat().st_size
            with target_file.open("rb") as fh:
                if size > 65536:
                    fh.seek(size - 65536)
                tail_text = fh.read().decode("utf-8", errors="replace")
        except OSError as exc:
            batch.resources.append(
                CollectedResource(
                    resource_type="log_file",
                    target=rel_path,
                    status="error",
                    details={"error": redact_text(str(exc))},
                )
            )
            continue

        lines = tail_text.splitlines()[-200:]
        matched_lines = [redact_text(line) for line in lines if compiled_filter.search(line)]
        status: ResourceStatus = "degraded" if matched_lines else "healthy"
        batch.resources.append(
            CollectedResource(
                resource_type="log_file",
                target=rel_path,
                status=status,
                details={"lines_scanned": len(lines), "matched_errors": len(matched_lines)},
            )
        )
        if matched_lines:
            clusters = cluster_log_lines(matched_lines, max_clusters=5)
            snippet = " | ".join(matched_lines[-3:])[:500]
            top_tpl = clusters[0].template if clusters else ""
            batch.observations.append(
                CollectedObservation(
                    collector="log_analysis",
                    severity="error",
                    signal_key=f"log.error:{rel_path}",
                    summary=f"Log matches in {rel_path}: {snippet}",
                    metrics={
                        "path": rel_path,
                        "match_count": len(matched_lines),
                        "unique_templates": len(clusters),
                        "top_template": top_tpl,
                        "clusters": [{"template": c.template, "count": c.count} for c in clusters],
                    },
                )
            )
    return batch


def collect_http_health(health_urls: list[str]) -> CollectorBatch:
    """Probe loopback-only HTTP health endpoints (blocks non-loopback SSRF)."""
    batch = CollectorBatch()
    for url in health_urls:
        parsed = urlparse(url)
        hostname = (parsed.hostname or "").lower()
        if parsed.scheme not in {"http", "https"} or hostname not in _LOOPBACK_HOSTS:
            batch.resources.append(
                CollectedResource(
                    resource_type="http_endpoint",
                    target=url,
                    status="error",
                    details={"error": "Only loopback health URLs are permitted"},
                )
            )
            continue

        started = time.perf_counter()
        try:
            with httpx.Client(timeout=3.0) as client:
                resp = client.get(url)
            latency_ms = round((time.perf_counter() - started) * 1000, 2)
            ok = 200 <= resp.status_code < 400
            batch.resources.append(
                CollectedResource(
                    resource_type="http_endpoint",
                    target=url,
                    status="healthy" if ok else "degraded",
                    details={"status_code": resp.status_code, "latency_ms": latency_ms},
                )
            )
            if not ok:
                batch.observations.append(
                    CollectedObservation(
                        collector="health_monitoring",
                        severity="error",
                        signal_key=f"http.unhealthy:{url}",
                        summary=f"Health endpoint {url} returned HTTP {resp.status_code}.",
                        metrics={
                            "url": url,
                            "status_code": resp.status_code,
                            "latency_ms": latency_ms,
                        },
                    )
                )
        except httpx.HTTPError as exc:
            batch.resources.append(
                CollectedResource(
                    resource_type="http_endpoint",
                    target=url,
                    status="error",
                    details={"error": redact_text(str(exc))},
                )
            )
            batch.observations.append(
                CollectedObservation(
                    collector="health_monitoring",
                    severity="error",
                    signal_key=f"http.unreachable:{url}",
                    summary=f"Health endpoint {url} unreachable: {redact_text(str(exc))}",
                    metrics={"url": url},
                )
            )
    return batch


def _find_sqlite_files(project_root: Path, *, max_depth: int = 2) -> list[Path]:
    found: list[Path] = []

    def _walk(directory: Path, depth: int) -> None:
        if len(found) >= 10:
            return
        try:
            entries = sorted(directory.iterdir())
        except OSError:
            return
        for entry in entries:
            if entry.is_symlink():
                continue
            if entry.is_file() and entry.suffix.lower() in {".db", ".sqlite", ".sqlite3"}:
                found.append(entry)
                if len(found) >= 10:
                    return
            elif entry.is_dir() and depth < max_depth and entry.name not in _SKIP_DB_SCAN_DIRS:
                _walk(entry, depth + 1)

    _walk(project_root, 0)
    return found


def collect_db_probe(
    project_root: Path,
    *,
    configured_ports: list[int] | None = None,
) -> CollectorBatch:
    """Check local SQLite readability (depth <= 2) and configured loopback DB service ports."""
    batch = CollectorBatch()
    sqlite_files = _find_sqlite_files(project_root, max_depth=2)
    db_ports = [p for p in (configured_ports or []) if p in _KNOWN_LOCAL_DB_PORTS]

    if not sqlite_files and not db_ports:
        batch.resources.append(
            CollectedResource(
                resource_type="db_probe",
                target="local-sqlite",
                status="stale",
                details={"files_found": 0, "note": "No SQLite files or DB ports found"},
            )
        )
        return batch

    for db_file in sqlite_files[:5]:
        try:
            rel = db_file.relative_to(project_root).as_posix()
        except ValueError:
            rel = db_file.name
        try:
            with db_file.open("rb") as fh:
                header = fh.read(16)
            valid = header.startswith(b"SQLite format 3") or len(header) == 0
            batch.resources.append(
                CollectedResource(
                    resource_type="db_probe",
                    target=rel,
                    status="healthy" if valid else "degraded",
                    details={"size_bytes": db_file.stat().st_size, "valid_header": valid},
                )
            )
            if not valid:
                batch.observations.append(
                    CollectedObservation(
                        collector="db_probe",
                        severity="warning",
                        signal_key=f"db.invalid_header:{rel}",
                        summary=f"Database file {rel} failed SQLite header check.",
                        metrics={"path": rel},
                    )
                )
        except OSError as exc:
            batch.resources.append(
                CollectedResource(
                    resource_type="db_probe",
                    target=rel,
                    status="error",
                    details={"error": redact_text(str(exc))},
                )
            )
            batch.observations.append(
                CollectedObservation(
                    collector="db_probe",
                    severity="warning",
                    signal_key=f"db.probe_error:{rel}",
                    summary=f"Database file {rel} probe failed: {redact_text(str(exc))}",
                )
            )

    for port in db_ports:
        db_kind = _KNOWN_LOCAL_DB_PORTS[port]
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.25)
            reachable = sock.connect_ex(("127.0.0.1", port)) == 0
        batch.resources.append(
            CollectedResource(
                resource_type="db_probe",
                target=f"{db_kind}://127.0.0.1:{port}",
                status="healthy" if reachable else "degraded",
                details={"engine": db_kind, "port": port, "reachable": reachable},
            )
        )
        if not reachable:
            batch.observations.append(
                CollectedObservation(
                    collector="db_probe",
                    severity="warning",
                    signal_key=f"db.port_unreachable:{port}",
                    summary=(
                        f"Configured local {db_kind} service on 127.0.0.1:{port} is unreachable."
                    ),
                    metrics={"engine": db_kind, "port": port},
                )
            )
    return batch


def collect_config_git_drift(
    project_root: Path,
    previous_fingerprint: str | None,
) -> tuple[CollectorBatch, str]:
    """Compare read-only workspace fingerprint against prior snapshot."""
    batch = CollectorBatch()
    discovery = discover_project_readonly(project_root)
    drifted = bool(previous_fingerprint and discovery.fingerprint_sha256 != previous_fingerprint)
    branch = discovery.git.branch if discovery.git else None
    is_dirty = discovery.git.is_dirty if discovery.git else False

    batch.resources.append(
        CollectedResource(
            resource_type="config_git",
            target=branch or "workspace",
            status="degraded" if drifted else "healthy",
            details={
                "drifted": drifted,
                "is_dirty": is_dirty,
                "fingerprint_sha256": discovery.fingerprint_sha256,
            },
        )
    )
    if drifted:
        batch.observations.append(
            CollectedObservation(
                collector="config_git_drift",
                severity="info",
                signal_key="git.fingerprint_changed",
                summary=f"Workspace manifests or Git state changed (branch={branch or 'none'}).",
                metrics=redact_value(
                    {
                        "branch": branch,
                        "is_dirty": is_dirty,
                        "changed_files": discovery.git.changed_files[:10] if discovery.git else [],
                    }
                ),
            )
        )
    return batch, discovery.fingerprint_sha256


def collect_resource_thresholds(
    patterns: list[str],
    *,
    cpu_threshold_pct: int,
    ram_threshold_mb: int,
) -> CollectorBatch:
    """Measure CPU and RSS memory of matched processes against configured thresholds."""
    batch = CollectorBatch()
    lowered = [p.strip().lower() for p in patterns if p.strip()]
    if not lowered:
        vm = psutil.virtual_memory()
        status: ResourceStatus = "degraded" if vm.percent >= cpu_threshold_pct else "healthy"
        batch.resources.append(
            CollectedResource(
                resource_type="resource_host",
                target="host-memory",
                status=status,
                details={"ram_percent": float(vm.percent)},
            )
        )
        return batch

    for proc in psutil.process_iter(["pid", "name", "cmdline", "memory_info"]):
        try:
            name = str(proc.info.get("name") or "")
            cmd = " ".join(proc.info.get("cmdline") or [])
            haystack = f"{name} {cmd}".lower()
            if not any(pat in haystack for pat in lowered):
                continue
            rss_mb = round(proc.info["memory_info"].rss / (1024 * 1024), 2)
            cpu = float(proc.cpu_percent(interval=None))
            exceeded = rss_mb > ram_threshold_mb or cpu > cpu_threshold_pct
            batch.resources.append(
                CollectedResource(
                    resource_type="resource_host",
                    target=f"pid:{proc.info['pid']} ({name})",
                    status="degraded" if exceeded else "healthy",
                    details={"rss_mb": rss_mb, "cpu_percent": cpu},
                )
            )
            if exceeded:
                batch.observations.append(
                    CollectedObservation(
                        collector="resource_monitoring",
                        severity="warning",
                        signal_key=f"resource.threshold:{name}",
                        summary=(
                            f"Process {name} (PID {proc.info['pid']}) exceeded threshold: "
                            f"RAM={rss_mb}MB, CPU={cpu}%."
                        ),
                        metrics={"pid": proc.info["pid"], "rss_mb": rss_mb, "cpu_percent": cpu},
                    )
                )
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess, KeyError):
            continue
    return batch
