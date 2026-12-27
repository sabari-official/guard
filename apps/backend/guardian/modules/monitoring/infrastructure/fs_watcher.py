"""Watchdog filesystem observer with ignored-path filtering and bounded buffering."""

from __future__ import annotations

import contextlib
from collections import deque
from fnmatch import fnmatch
from pathlib import Path, PurePosixPath
from threading import Lock
from typing import Any

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer


def _matches_ignored(rel_posix: str, ignored_patterns: list[str]) -> bool:
    for pattern in ignored_patterns:
        cleaned = pattern.rstrip("/")
        if fnmatch(rel_posix, pattern) or fnmatch(rel_posix, cleaned):
            return True
        if PurePosixPath(rel_posix).match(pattern):
            return True
        top_part = rel_posix.split("/", 1)[0]
        if cleaned.endswith("/**") and top_part == cleaned[:-3]:
            return True
    return False


class _FilteredHandler(FileSystemEventHandler):
    def __init__(
        self,
        project_root: Path,
        ignored_patterns: list[str],
        buffer: deque[str],
        lock: Lock,
    ) -> None:
        super().__init__()
        self._root = project_root.resolve()
        self._ignored = ignored_patterns
        self._buffer = buffer
        self._lock = lock

    def on_any_event(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        try:
            src_path = Path(str(event.src_path)).resolve()
            rel_posix = src_path.relative_to(self._root).as_posix()
        except ValueError:
            return
        if _matches_ignored(rel_posix, self._ignored):
            return
        with self._lock:
            self._buffer.append(f"{event.event_type}:{rel_posix}")


class ProjectFileWatcher:
    """Bounded watchdog observer for one project root."""

    def __init__(
        self,
        project_root: Path,
        ignored_patterns: list[str],
        *,
        max_events: int = 200,
    ) -> None:
        self._root = project_root.resolve()
        self._buffer: deque[str] = deque(maxlen=max_events)
        self._lock = Lock()
        self._handler = _FilteredHandler(self._root, ignored_patterns, self._buffer, self._lock)
        self._observer: Any = Observer()

    def start(self) -> None:
        self._observer.schedule(self._handler, str(self._root), recursive=True)
        self._observer.start()

    def drain_events(self) -> list[str]:
        with self._lock:
            items = list(self._buffer)
            self._buffer.clear()
            return items

    def stop(self) -> None:
        self._observer.stop()
        self._observer.join(timeout=3.0)


class FileWatcherRegistry:
    """Thread-safe registry managing per-project watchdog observers."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._watchers: dict[str, tuple[tuple[str, tuple[str, ...]], ProjectFileWatcher]] = {}

    def sync_project(
        self,
        *,
        project_id: str,
        project_root: Path,
        ignored_patterns: list[str],
        enabled: bool,
    ) -> None:
        """Ensure an active watcher matches project config, or stop it if disabled."""
        if not enabled or not project_root.is_dir():
            self.stop_project(project_id)
            return

        config_key = (str(project_root.resolve()), tuple(ignored_patterns))
        with self._lock:
            existing = self._watchers.get(project_id)
            if existing is not None and existing[0] == config_key:
                return
            if existing is not None:
                with contextlib.suppress(Exception):
                    existing[1].stop()
                self._watchers.pop(project_id, None)

            watcher = ProjectFileWatcher(project_root, ignored_patterns)
            try:
                watcher.start()
            except Exception:
                return
            self._watchers[project_id] = (config_key, watcher)

    def drain_events(self, project_id: str) -> list[str]:
        """Return and clear pending filesystem events for one project."""
        with self._lock:
            entry = self._watchers.get(project_id)
        if entry is None:
            return []
        return entry[1].drain_events()

    def stop_project(self, project_id: str) -> None:
        """Stop and remove the watcher for one project if present."""
        with self._lock:
            entry = self._watchers.pop(project_id, None)
        if entry is not None:
            with contextlib.suppress(Exception):
                entry[1].stop()

    def stop_all(self) -> None:
        """Stop all active project file watchers during graceful shutdown."""
        with self._lock:
            entries = list(self._watchers.values())
            self._watchers.clear()
        for _cfg, watcher in entries:
            with contextlib.suppress(Exception):
                watcher.stop()

    def active_project_ids(self) -> list[str]:
        """Return project IDs with running watchers."""
        with self._lock:
            return list(self._watchers.keys())
