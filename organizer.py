"""Core file classification and move logic."""

from __future__ import annotations

import logging
import os
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

import yaml

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class SafetyConfig:
    min_age_seconds: int
    stable_seconds: int
    recheck_interval_seconds: int


@dataclass(frozen=True)
class Category:
    name: str
    folder: str
    extensions: frozenset[str]


@dataclass(frozen=True)
class Config:
    downloads_dir: Path
    safety: SafetyConfig
    ignore_extensions: frozenset[str]
    categories: tuple[Category, ...]
    extension_map: dict[str, str]

    def destination_folder(self, extension: str) -> str | None:
        return self.extension_map.get(extension.lower())


@dataclass(frozen=True)
class MoveResult:
    source: Path
    destination: Path
    category: str


def load_config(path: Path) -> Config:
    with path.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)

    downloads_dir = Path(raw["downloads_dir"]).expanduser().resolve()
    safety_raw = raw["safety"]
    safety = SafetyConfig(
        min_age_seconds=int(safety_raw["min_age_seconds"]),
        stable_seconds=int(safety_raw["stable_seconds"]),
        recheck_interval_seconds=int(safety_raw["recheck_interval_seconds"]),
    )
    ignore_extensions = frozenset(ext.lower().lstrip(".") for ext in raw["ignore_extensions"])

    categories: list[Category] = []
    extension_map: dict[str, str] = {}
    for name, info in raw["categories"].items():
        extensions = frozenset(ext.lower().lstrip(".") for ext in info["extensions"])
        category = Category(name=name, folder=info["folder"], extensions=extensions)
        categories.append(category)
        for ext in extensions:
            extension_map[ext] = category.folder

    return Config(
        downloads_dir=downloads_dir,
        safety=safety,
        ignore_extensions=ignore_extensions,
        categories=tuple(categories),
        extension_map=extension_map,
    )


def file_extension(path: Path) -> str:
    suffix = path.suffix.lower()
    return suffix.lstrip(".")


def is_ignored(path: Path, config: Config) -> bool:
    name = path.name
    if name.startswith("."):
        return True
    ext = file_extension(path)
    if ext in config.ignore_extensions:
        return True
    return any(name.lower().endswith(f".{ignored}") for ignored in config.ignore_extensions)


def is_top_level_download(path: Path, config: Config) -> bool:
    try:
        return path.parent.resolve() == config.downloads_dir
    except OSError:
        return False


def classify(path: Path, config: Config) -> str | None:
    ext = file_extension(path)
    if not ext:
        return None
    return config.destination_folder(ext)


def unique_destination(dest_dir: Path, filename: str) -> Path:
    candidate = dest_dir / filename
    if not candidate.exists():
        return candidate

    stem = Path(filename).stem
    suffix = Path(filename).suffix
    counter = 1
    while True:
        candidate = dest_dir / f"{stem} ({counter}){suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def file_is_stable(path: Path, stable_seconds: float, state: dict[str, float | int | None]) -> bool:
    try:
        size = path.stat().st_size
        mtime = path.stat().st_mtime
    except OSError:
        return False

    now = time.time()
    last_size = state.get("last_size")
    stable_since = state.get("stable_since")

    if last_size != size:
        state["last_size"] = size
        state["stable_since"] = now
        return False

    if stable_since is None:
        state["stable_since"] = now
        return False

    if now - stable_since < stable_seconds:
        return False

    if now - mtime < stable_seconds:
        return False

    return True


def file_is_old_enough(path: Path, min_age_seconds: float) -> bool:
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return False
    return time.time() - mtime >= min_age_seconds


def ready_to_move(
    path: Path,
    config: Config,
    state: dict[str, float | int | None],
    *,
    skip_age_check: bool = False,
    skip_stability_check: bool = False,
) -> bool:
    if not path.is_file():
        return False
    if is_ignored(path, config):
        return False
    if not is_top_level_download(path, config):
        return False
    if classify(path, config) is None:
        return False
    if not skip_stability_check and not file_is_stable(path, config.safety.stable_seconds, state):
        return False
    if skip_age_check:
        return True
    return file_is_old_enough(path, config.safety.min_age_seconds)


def organize_file(path: Path, config: Config, *, dry_run: bool = False) -> MoveResult | None:
    path = path.resolve()
    if not path.is_file():
        return None
    if is_ignored(path, config):
        return None
    if not is_top_level_download(path, config):
        return None

    folder = classify(path, config)
    if folder is None:
        return None

    dest_dir = config.downloads_dir / folder
    destination = unique_destination(dest_dir, path.name)

    category = next(cat.name for cat in config.categories if cat.folder == folder)

    if dry_run:
        log.info("[dry-run] %s -> %s", path.name, destination)
        return MoveResult(source=path, destination=destination, category=category)

    dest_dir.mkdir(exist_ok=True)
    shutil.move(str(path), str(destination))
    log.info("Moved %s -> %s", path.name, destination.relative_to(config.downloads_dir))
    return MoveResult(source=path, destination=destination, category=category)
