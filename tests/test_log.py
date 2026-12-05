"""Persistent log file: location, append, rotation by size."""

from __future__ import annotations

import logging

import pytest

from waysnip import log as wlog


@pytest.fixture()
def fresh_logger(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    saved = list(wlog.log.handlers)
    for h in saved:
        wlog.log.removeHandler(h)
    yield tmp_path / "waysnip" / "waysnip.log"
    for h in list(wlog.log.handlers):
        h.close()
        wlog.log.removeHandler(h)
    for h in saved:
        wlog.log.addHandler(h)


def test_logs_to_state_dir_and_appends(fresh_logger):
    wlog.setup_logging()
    logging.getLogger("waysnip.test").info("first")
    for h in list(wlog.log.handlers):
        h.close()
        wlog.log.removeHandler(h)
    wlog.setup_logging()
    logging.getLogger("waysnip.test").info("second")
    text = fresh_logger.read_text()
    assert "first" in text and "second" in text


def test_rotates_past_size_cap(fresh_logger, monkeypatch):
    monkeypatch.setattr(wlog, "MAX_BYTES", 200)
    wlog.setup_logging()
    for i in range(20):
        logging.getLogger("waysnip.test").info("line %d %s", i, "x" * 40)
    rotated = [p for p in fresh_logger.parent.iterdir() if p.name != "waysnip.log"]
    assert len(rotated) >= 3, "every pass over the cap should rotate, also on the same day"
    assert fresh_logger.stat().st_size < 400


def test_old_rotated_files_are_deleted(fresh_logger, monkeypatch):
    import os
    import time

    monkeypatch.setattr(wlog, "MAX_BYTES", 200)
    fresh_logger.parent.mkdir(parents=True, exist_ok=True)
    old = fresh_logger.parent / "waysnip.log.2026-01-01"
    old.write_text("old")
    week_ago = time.time() - 8 * 86400
    os.utime(old, (week_ago, week_ago))
    wlog.setup_logging()
    for i in range(10):
        logging.getLogger("waysnip.test").info("line %d %s", i, "x" * 40)
    assert not old.exists()
