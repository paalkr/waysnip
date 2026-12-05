"""Persistent logging to ~/.local/state/waysnip/waysnip.log.

The log is appended to (never truncated at startup), rotated at midnight
and whenever it passes MAX_BYTES, and BACKUP_DAYS old files are kept.
"""

from __future__ import annotations

import logging
import os
import sys
import time
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

MAX_BYTES = 5 * 1024 * 1024
BACKUP_DAYS = 7

log = logging.getLogger("waysnip")


def log_dir() -> Path:
    state = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(state) / "waysnip"


class _DailyOrSizeHandler(TimedRotatingFileHandler):
    """Rotate at midnight, or earlier when the file grows past MAX_BYTES.

    The standard handler names rotated files by date only and skips a
    rotation when that name exists, so a second size rotation on the same
    day would never happen; here it gets ".1", ".2", ...  Old files are
    deleted by age (BACKUP_DAYS), which also covers those numbered ones.
    """

    def rotation_filename(self, default_name: str) -> str:
        name, n = default_name, 1
        while os.path.exists(name):
            name = f"{default_name}.{n}"
            n += 1
        return name

    def getFilesToDelete(self) -> list[str]:  # noqa: N802
        cutoff = time.time() - BACKUP_DAYS * 86400
        base = Path(self.baseFilename)
        return [
            str(p) for p in base.parent.glob(base.name + ".*")
            if p.stat().st_mtime < cutoff
        ]

    def shouldRollover(self, record: logging.LogRecord) -> int:  # noqa: N802
        if super().shouldRollover(record):
            return 1
        try:
            if self.stream is not None and self.stream.tell() >= MAX_BYTES:
                return 1
        except (OSError, ValueError):
            pass
        return 0


def setup_logging() -> None:
    """Log to the file and to stderr.  Safe to call more than once."""
    if log.handlers:
        return
    log.setLevel(logging.DEBUG)
    fmt = logging.Formatter(
        "%(asctime)s %(process)d %(levelname)s %(name)s: %(message)s"
    )
    try:
        directory = log_dir()
        directory.mkdir(parents=True, exist_ok=True)
        file_handler = _DailyOrSizeHandler(
            directory / "waysnip.log",
            when="midnight",
            backupCount=BACKUP_DAYS,
            encoding="utf-8",
        )
        file_handler.setFormatter(fmt)
        file_handler.setLevel(logging.DEBUG)
        log.addHandler(file_handler)
    except OSError as exc:
        print(f"waysnip: no log file ({exc})", file=sys.stderr)
    console = logging.StreamHandler(sys.stderr)
    console.setFormatter(fmt)
    console.setLevel(logging.INFO)
    log.addHandler(console)

    def _excepthook(kind, value, tb):
        log.critical("uncaught exception", exc_info=(kind, value, tb))
        sys.__excepthook__(kind, value, tb)

    sys.excepthook = _excepthook
