"""Tests for opening the gallery from the editor (File > Open Gallery, Ctrl+G)."""

from __future__ import annotations

import pytest
from PyQt6.QtGui import QColor, QKeySequence, QPixmap

from waysnip.config import AppConfig
from waysnip.editor.editor_window import EditorWindow


@pytest.fixture()
def editor(qapp, tmp_path) -> EditorWindow:
    cfg = AppConfig()
    cfg.save.directory = str(tmp_path / "shots")
    pm = QPixmap(120, 80)
    pm.fill(QColor("steelblue"))
    return EditorWindow(pm, cfg)


def _gallery_action(win: EditorWindow):
    for action in win.menuBar().actions():
        for sub in action.menu().actions():
            if sub.text() == "Open &Gallery":
                return sub
    return None


def test_file_menu_has_open_gallery_with_ctrl_g(editor):
    action = _gallery_action(editor)
    assert action is not None
    assert action.shortcut() == QKeySequence("Ctrl+G")


def test_open_gallery_emits_gallery_requested(editor):
    emitted: list[bool] = []
    editor.gallery_requested.connect(lambda: emitted.append(True))
    _gallery_action(editor).trigger()
    assert emitted == [True]
