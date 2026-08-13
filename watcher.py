"""Filesystem watcher with safety debouncing."""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from organizer import Config, organize_file, ready_to_move

log = logging.getLogger(__name__)


class DownloadsHandler(FileSystemEventHandler):
    def __init__(self, config: Config, *, dry_run: bool = False, skip_age_check: bool = False) -> None:
        super().__init__()
        self.config = config
        self.dry_run = dry_run
        self.skip_age_check = skip_age_check
        self._pending: dict[str, dict[str, float | int | None]] = {}
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._worker = threading.Thread(target=self._process_pending, daemon=True)
        self._worker.start()

    def stop(self) -> None:
        self._stop.set()
        self._worker.join(timeout=self.config.safety.recheck_interval_seconds + 1)

    def _normalize_path(self, raw_path: str) -> Path | None:
        path = Path(raw_path)
        try:
            path = path.resolve()
        except OSError:
            return None
        if not path.is_file():
            return None
        if path.parent.resolve() != self.config.downloads_dir:
            return None
        return path

    def _queue(self, raw_path: str) -> None:
        path = self._normalize_path(raw_path)
        if path is None:
            return
        with self._lock:
            key = str(path)
            if key not in self._pending:
                self._pending[key] = {"last_size": None, "stable_since": None}
                log.debug("Queued %s", path.name)

    def on_created(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        self._queue(event.src_path)

    def on_moved(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        self._queue(event.dest_path)

    def _process_pending(self) -> None:
        interval = self.config.safety.recheck_interval_seconds
        while not self._stop.wait(interval):
            self._tick()

    def _tick(self) -> None:
        with self._lock:
            items = list(self._pending.items())

        for key, state in items:
            path = Path(key)
            if not path.exists():
                with self._lock:
                    self._pending.pop(key, None)
                continue

            if not ready_to_move(
                path,
                self.config,
                state,
                skip_age_check=self.skip_age_check,
            ):
                continue

            result = organize_file(path, self.config, dry_run=self.dry_run)
            with self._lock:
                self._pending.pop(key, None)
            if result is None:
                log.debug("Skipped %s", path.name)


def watch_downloads(config: Config, *, dry_run: bool = False, skip_age_check: bool = False) -> None:
    handler = DownloadsHandler(config, dry_run=dry_run, skip_age_check=skip_age_check)
    observer = Observer()
    observer.schedule(handler, str(config.downloads_dir), recursive=False)
    observer.start()
    log.info(
        "Watching %s (min_age=%ss, dry_run=%s)",
        config.downloads_dir,
        config.safety.min_age_seconds,
        dry_run,
    )

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        log.info("Stopping watcher...")
    finally:
        observer.stop()
        handler.stop()
        observer.join()
