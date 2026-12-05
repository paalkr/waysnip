"""The Pen/Fill color dialog and its quick colors."""

from __future__ import annotations

from PyQt6.QtCore import QRectF
from PyQt6.QtGui import QColor, QPixmap

from waysnip.config import AppConfig
from waysnip.editor.commands import AddItemCommand
from waysnip.editor.editor_window import EditorWindow
from waysnip.editor.properties_panel import PenFillDialog
from waysnip.editor.tools.rectangle import RectangleItem

RED, BLUE, GREEN = QColor("#ffff0000"), QColor("#ff0000ff"), QColor("#ff00ff00")


def test_dialog_starts_on_the_clicked_color(qapp):
    dlg = PenFillDialog(RED, BLUE, [], start="fill")
    assert dlg._picker.currentColor() == BLUE
    dlg.select("pen")
    assert dlg._picker.currentColor() == RED


def test_dialog_edits_both_colors(qapp):
    dlg = PenFillDialog(RED, BLUE, [], start="pen")
    dlg._picker.setCurrentColor(GREEN)
    dlg.select("fill")
    dlg._picker.setCurrentColor(QColor("#80123456"))
    assert dlg.pen_color() == GREEN
    assert dlg.fill_color() == QColor("#80123456")


def test_quick_colors_start_with_transparent_and_set_selected(qapp):
    dlg = PenFillDialog(RED, BLUE, ["#ff00ff00", "#00000000"], start="fill")
    assert dlg._quick[0].toolTip() == "Transparent"
    assert len(dlg._quick) == 2  # transparent once, then green
    dlg._quick[0].click()
    assert dlg.fill_color().alpha() == 0
    assert dlg.pen_color() == RED


def test_both_colors_are_one_undo_step(qapp, tmp_path):
    cfg = AppConfig()
    cfg.save.directory = str(tmp_path / "shots")
    pm = QPixmap(200, 150)
    pm.fill(QColor("steelblue"))
    win = EditorWindow(pm, cfg)
    scene = win._scene
    item = RectangleItem()
    item.set_rect(QRectF(0, 0, 40, 30))
    scene.undo_stack.push(AddItemCommand(scene, item))
    before = scene.undo_stack.count()
    old_pen, old_fill = QColor(item.pen_color), QColor(item.fill_color)
    win._properties.apply_dialog_colors(GREEN, QColor("#00000000"))
    assert item.pen_color == GREEN and item.fill_color.alpha() == 0
    assert scene.undo_stack.count() == before + 1
    scene.undo_stack.undo()
    assert item.pen_color == old_pen and item.fill_color == old_fill
