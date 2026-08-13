# Smart Organizer

A lightweight filesystem watcher that keeps your Downloads folder tidy by automatically moving new files into hidden category folders (`.d-images`, `.d-videos`, etc.) based on file extension.

Designed for Linux with safety checks for in-progress downloads, including partial files from Chrome, Firefox, and Surge.

## Features

- **Automatic organization** — new files dropped into Downloads are classified and moved into `.d-*` folders
- **Hidden destination folders** — dot-prefixed folders stay out of the way in file managers
- **Download-safe** — waits for files to finish downloading before moving them
- **Top-level only** — existing subfolders in Downloads are never touched
- **Configurable** — categories, extensions, paths, and timing are all driven by `config.yaml`
- **Dry-run mode** — preview moves without changing anything
- **One-shot scan** — organize files that were already in Downloads before the watcher was enabled
- **systemd integration** — run persistently as a user service

## How It Works

```text
/mnt/storage/Downloads/
├── photo.jpg              →  .d-images/photo.jpg
├── movie.mkv              →  .d-videos/movie.mkv
├── archive.zip            →  .d-archives/archive.zip
├── model.fbx              →  .d-3d/model.fbx
├── unknown-file.bin       →  (stays in Downloads)
├── MyProject/             →  (ignored — already a folder)
└── .d-images/             →  (never used as a source)
    └── ...
```

When a file appears at the root of Downloads:

1. Partial/in-progress extensions (`.crdownload`, `.part`, `.surge`, etc.) are ignored
2. The watcher waits until the file has **not been modified for 30 seconds** and its size has been **stable for 2 seconds**
3. The file extension is matched against configured categories
4. If matched, the file is moved into the corresponding `.d-*` folder (with collision handling)
5. If unmatched, the file stays where it is

## Categories

| Folder | File types |
|--------|------------|
| `.d-images` | jpg, jpeg, png, gif, webp, svg, heic, bmp, ico |
| `.d-videos` | mp4, mkv, avi, mov, webm, m4v |
| `.d-audio` | mp3, flac, wav, aac, ogg, opus, m4a, wma, aiff |
| `.d-archives` | zip, rar, 7z, tar, gz, bz2, xz, tgz |
| `.d-documents` | pdf, doc, docx, txt, md, odt, rtf |
| `.d-spreadsheets` | xlsx, xls, csv, ods |
| `.d-torrents` | torrent |
| `.d-scripts` | sh, py, bash, zsh |
| `.d-3d` | usd, usda, usdc, usdz, fbx, obj, ma, mb |

Extension matching is case-insensitive (e.g. `.PDF` and `.pdf` are treated the same).

## Requirements

- Python 3.10+
- Linux with filesystem event support (inotify)

### Python dependencies

```bash
pip install -r requirements.txt
```

| Package | Purpose |
|---------|---------|
| `watchdog` | Filesystem event monitoring |
| `PyYAML` | Configuration file parsing |

## Installation

```bash
git clone <repo-url> ~/scripts/smart_organizer
cd ~/scripts/smart_organizer
pip install -r requirements.txt
```

Edit `config.yaml` if your Downloads path differs from the default:

```yaml
downloads_dir: /mnt/storage/Downloads
```

## Usage

All commands are run from the project directory:

```bash
cd ~/scripts/smart_organizer
```

### Preview changes (recommended first step)

```bash
python3 cli.py --scan-existing --dry-run
```

### Organize files already in Downloads

Skips the age and stability checks — useful for an initial cleanup:

```bash
python3 cli.py --scan-existing
```

### Run the live watcher

Watches for new files and organizes them automatically. Press `Ctrl+C` to stop:

```bash
python3 cli.py --watch
```

If no mode flag is given, `--watch` is the default behavior.

### Verbose logging

```bash
python3 cli.py --watch -v
```

### Custom config path

```bash
python3 cli.py --config /path/to/config.yaml --watch
```

## CLI Reference

| Flag | Description |
|------|-------------|
| `--watch` | Run the filesystem watcher (default mode) |
| `--scan-existing` | One-shot scan of existing top-level files |
| `--dry-run` | Show what would be moved without moving anything |
| `-v`, `--verbose` | Enable debug logging |
| `--config PATH` | Path to config file (default: `./config.yaml`) |

## Configuration

All behavior is controlled by `config.yaml`.

### Safety settings

```yaml
safety:
  min_age_seconds: 30        # File must be unmodified for this long before moving
  stable_seconds: 2          # File size must be unchanged for this long
  recheck_interval_seconds: 5  # How often pending files are re-evaluated
```

### Ignored extensions

These are treated as in-progress downloads and are never moved:

```yaml
ignore_extensions:
  - crdownload   # Chrome
  - part         # Firefox
  - tmp
  - download
  - surge        # Surge downloader
```

Hidden files (names starting with `.`) are also skipped.

### Adding a category

Add an entry under `categories` in `config.yaml`:

```yaml
categories:
  audio:
    folder: .d-audio
    extensions: [mp3, flac, wav]
```

Restart the watcher (or systemd service) after config changes.

## Running as a systemd User Service

To keep the organizer running in the background across sessions:

```bash
mkdir -p ~/.config/systemd/user
cp ~/scripts/smart_organizer/smart-organizer.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now smart-organizer.service
```

> **Note:** Update the paths in `smart-organizer.service` if you install the project somewhere other than `~/scripts/smart_organizer`.

### Service management

```bash
# Check status
systemctl --user status smart-organizer.service

# View logs
journalctl --user -u smart-organizer.service -f

# Stop / start / restart
systemctl --user stop smart-organizer.service
systemctl --user start smart-organizer.service
systemctl --user restart smart-organizer.service

# Disable (prevent start on login)
systemctl --user disable smart-organizer.service
```

If you started the watcher manually in a terminal before enabling the service, stop it with `Ctrl+C` — you only need one watcher running.

### Run without being logged in (optional)

```bash
loginctl enable-linger "$USER"
```

## Project Structure

```text
smart_organizer/
├── config.yaml              # Paths, categories, safety settings
├── cli.py                   # Command-line entry point
├── organizer.py             # Classification and move logic
├── watcher.py               # Filesystem watcher with debounce
├── requirements.txt         # Python dependencies
├── smart-organizer.service  # systemd user unit template
└── README.md
```

## Behavior Details

### What gets moved

- Regular **files** at the **top level** of the configured Downloads directory
- Files whose extension matches a configured category

### What is ignored

- Directories and subfolders
- Files inside `.d-*` destination folders (watcher is non-recursive)
- Hidden files (names starting with `.`)
- Partial download extensions (see config)
- Files with unrecognized extensions

### Name collisions

If `photo.jpg` already exists in `.d-images/`, the new file is moved as `photo (1).jpg`, then `photo (2).jpg`, and so on.

### Moves are atomic

Files are moved with `shutil.move` (same-filesystem rename), which is instant when source and destination share a mount.

## Troubleshooting

**Files aren't being moved**

- Check the extension is listed in `config.yaml`
- For the live watcher, wait at least 30 seconds after the download completes
- Run with `-v` to see debug output about queued and skipped files

**Files moved too early**

- Increase `min_age_seconds` in `config.yaml`
- Add any downloader-specific partial extension to `ignore_extensions`

**Service won't start**

- Confirm Python dependencies are installed for the user running the service
- Check logs: `journalctl --user -u smart-organizer.service`
- Verify `downloads_dir` in `config.yaml` exists

**Duplicate moves / conflicts**

- Make sure only one watcher is running (either terminal or systemd, not both)

## License

MIT
