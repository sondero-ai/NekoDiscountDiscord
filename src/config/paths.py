"""Resolve every runtime state file against a single data directory.

The bot used to open ``config.json``, ``wishlists.json`` and friends relative to the
process working directory, so starting it from anywhere but the project root silently
created a second, empty state. Everything now resolves through :func:`data_file`, and
``NEKO_DATA_DIR`` can point the whole set somewhere else (the systemd unit pins it, the
tests redirect it into ``tmp_path``).

State stays plain files on purpose: it is a handful of small JSON documents that an
operator inspects with ``cat`` during an incident.
"""

from __future__ import annotations

import os
import shutil
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR_ENV = "NEKO_DATA_DIR"

# The token lives in this file; resolve it explicitly so the bot can start from any cwd.
ENV_FILE = PROJECT_ROOT / ".env"

# Files created by releases that resolved paths against the working directory.
LEGACY_STATE_FILES = (
    "config.json",
    "user_settings.json",
    "global_settings.json",
    "wishlists.json",
    "feedback.json",
    "cache_data.xlsx",
)


def data_dir() -> Path:
    """Return the directory that holds all runtime state."""
    configured = os.getenv(DATA_DIR_ENV)
    if configured:
        return Path(configured).expanduser()
    return PROJECT_ROOT / "data"


def data_file(name: str) -> Path:
    """Return the absolute path of one state file inside :func:`data_dir`."""
    return data_dir() / name


def ensure_data_dir() -> Path:
    """Create the data directory when missing and return it."""
    directory = data_dir()
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def migrate_legacy_files(source_dir: Path | str | None = None) -> list[dict[str, str]]:
    """Move state files left in the working directory into :func:`data_dir`.

    Each file is copied, size-checked, and only then moved into a timestamped backup
    directory, so a failure mid-way never leaves the operator without a copy.

    Returns:
        One entry per file touched: ``{"file": ..., "action": ...}`` where action is
        ``migrated``, ``kept_existing`` (both copies present, target wins) or
        ``copy_failed``.
    """
    target_dir = ensure_data_dir()
    source = Path(source_dir) if source_dir is not None else Path.cwd()
    if source.resolve() == target_dir.resolve():
        return []

    report: list[dict[str, str]] = []
    backup_dir = target_dir / f"backup-{datetime.now():%Y%m%d-%H%M%S}"

    for name in LEGACY_STATE_FILES:
        legacy = source / name
        if not legacy.is_file():
            continue

        target = target_dir / name
        if target.exists():
            report.append({"file": name, "action": "kept_existing"})
            continue

        backup_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(legacy, target)
        if target.stat().st_size != legacy.stat().st_size:
            target.unlink(missing_ok=True)
            report.append({"file": name, "action": "copy_failed"})
            continue

        backup_path = backup_dir / name
        shutil.move(str(legacy), str(backup_path))
        report.append({"file": name, "action": "migrated", "backup": str(backup_path)})

    return report
