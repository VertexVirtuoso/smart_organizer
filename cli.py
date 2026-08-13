#!/usr/bin/env python3
"""Smart Downloads organizer CLI."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from organizer import Config, load_config, organize_file, ready_to_move
from watcher import watch_downloads

DEFAULT_CONFIG = Path(__file__).resolve().parent / "config.yaml"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Organize Downloads into hidden .d-* folders.")
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG,
        help=f"Config file path (default: {DEFAULT_CONFIG})",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print moves without executing them")
    parser.add_argument("--verbose", "-v", action="store_true", help="Enable debug logging")

    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--watch",
        action="store_true",
        help="Watch Downloads for new files (default when no other mode is given)",
    )
    mode.add_argument(
        "--scan-existing",
        action="store_true",
        help="Organize files already sitting in Downloads (skips age check)",
    )
    return parser


def configure_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )


def scan_existing(config: Config, *, dry_run: bool = False) -> int:
    moved = 0
    for entry in sorted(config.downloads_dir.iterdir()):
        if not entry.is_file():
            continue
        state: dict[str, float | int | None] = {"last_size": None, "stable_since": None}
        if not ready_to_move(
            entry, config, state, skip_age_check=True, skip_stability_check=True
        ):
            continue
        if organize_file(entry, config, dry_run=dry_run):
            moved += 1
    logging.info("Scan complete: %d file(s) %s", moved, "would move" if dry_run else "moved")
    return moved


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    configure_logging(args.verbose)

    try:
        config = load_config(args.config)
    except FileNotFoundError:
        logging.error("Config not found: %s", args.config)
        return 1
    except (KeyError, TypeError, ValueError) as exc:
        logging.error("Invalid config: %s", exc)
        return 1

    if not config.downloads_dir.is_dir():
        logging.error("Downloads directory does not exist: %s", config.downloads_dir)
        return 1

    if args.scan_existing:
        scan_existing(config, dry_run=args.dry_run)
        return 0

    watch_downloads(config, dry_run=args.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
