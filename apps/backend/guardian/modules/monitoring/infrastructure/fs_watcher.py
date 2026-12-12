"""Watchdog filesystem observer with ignored-path filtering and bounded buffering."""

from __future__ import annotations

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
