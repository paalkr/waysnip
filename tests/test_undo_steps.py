"""Moves of several items and property changes are undoable steps."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPixmap

from waysnip.config import AppConfig
from waysnip.editor.commands import AddItemCommand, ChangePropertiesCommand
from waysnip.editor.editor_window import EditorWindow
from waysnip.editor.tools.rectangle import RectangleItem
from waysnip.editor.tools.select_tool import SelectTool


class _Event:
    def __init__(self, pos: QPointF) -> None:
        self._pos = pos

    def scenePos(self) -> QPointF:
        return self._pos

    def button(self):
        return Qt.MouseButton.LeftButton

    def modifiers(self):
        return Qt.KeyboardModifier.NoModifier

    def accept(self) -> None:
        pass


def _editor(tmp_path) -> EditorWindow:
    cfg = AppConfig()
    cfg.save.directory = str(tmp_path / "shots")
    pm = QPixmap(400, 300)
    pm.fill(QColor("steelblue"))
    return EditorWindow(pm, cfg)


def _rect(scene, x, y) -> RectangleItem:
    item = RectangleItem()
    item.setPos(x, y)
    item.set_rect(QRectF(0, 0, 40, 30))
    scene.undo_stack.push(AddItemCommand(scene, item))
    return item


def test_moving_two_items_is_one_undo_step(qapp, tmp_path):
    win = _editor(tmp_path)
    scene = win._scene
    a, b = _rect(scene, 10, 10), _rect(scene, 100, 100)
    a.setSelected(True)
    b.setSelected(True)
    tool = SelectTool()
    tool.mouse_press(scene, _Event(QPointF(20, 20)))
    tool.mouse_move(scene, _Event(QPointF(70, 50)))
    tool.mouse_release(scene, _Event(QPointF(70, 50)))
    assert a.pos() == QPointF(60, 40) and b.pos() == QPointF(150, 130)
    scene.undo_stack.undo()
    assert a.pos() == QPointF(10, 10) and b.pos() == QPointF(100, 100)
    scene.undo_stack.redo()
    assert a.pos() == QPointF(60, 40) and b.pos() == QPointF(150, 130)


def test_property_change_is_undoable(qapp, tmp_path):
    win = _editor(tmp_path)
    scene = win._scene
    a = _rect(scene, 10, 10)
    scene.clearSelection()
    a.setSelected(True)
    win._on_properties_changed({"pen_color": QColor("#ff00ff00")})
    assert a.pen_color == QColor("#ff00ff00")
    scene.undo_stack.undo()
    assert a.pen_color == QColor("#ffff0000")
    scene.undo_stack.redo()
    assert a.pen_color == QColor("#ff00ff00")


def test_slider_drag_merges_into_one_step(qapp, tmp_path):
    win = _editor(tmp_path)
    scene = win._scene
    a = _rect(scene, 10, 10)
    scene.clearSelection()
    a.setSelected(True)
    before = scene.undo_stack.count()
    for value in (0.9, 0.8, 0.7, 0.6):
        win._on_properties_changed({"item_opacity": value})
    assert scene.undo_stack.count() == before + 1
    scene.undo_stack.undo()
    assert a.item_opacity == 1.0


def test_changes_far_apart_are_separate_steps(qapp, tmp_path, monkeypatch):
    win = _editor(tmp_path)
    scene = win._scene
    a = _rect(scene, 10, 10)
    scene.clearSelection()
    a.setSelected(True)
    before = scene.undo_stack.count()
    win._on_properties_changed({"pen_width": 5})
    monkeypatch.setattr(ChangePropertiesCommand, "MERGE_SECONDS", -1.0)
    win._on_properties_changed({"pen_width": 8})
    assert scene.undo_stack.count() == before + 2


def test_undo_redo_buttons_after_crop(qapp, tmp_path):
    win = _editor(tmp_path)
    actions = [a for a in win._toolbar.actions() if not a.isSeparator()]
    names = [a.text() for a in actions]
    crop = names.index("Crop")
    assert names[crop + 1:crop + 3] == ["&Undo", "&Redo"]
    assert not actions[crop + 1].icon().isNull()


def test_undo_redo_buttons_follow_history(qapp, tmp_path):
    win = _editor(tmp_path)
    scene = win._scene
    assert not win._undo_action.isEnabled() and not win._redo_action.isEnabled()
    _rect(scene, 10, 10)
    assert win._undo_action.isEnabled()
    assert "Add rectangle" in win._undo_action.toolTip()
    win._undo_action.trigger()
    assert win._redo_action.isEnabled() and not win._undo_action.isEnabled()
    assert "Add rectangle" in win._redo_action.toolTip()


def test_restyling_selected_text_sets_text_defaults(qapp, tmp_path):
    from waysnip.editor.tools.text import TextItem

    win = _editor(tmp_path)
    scene = win._scene
    item = TextItem()
    scene.undo_stack.push(AddItemCommand(scene, item))
    win._toolbar._actions["select"].trigger()
    assert win._current_tool_name == "select"
    scene.clearSelection()
    item.setSelected(True)
    win._on_properties_changed({"pen_color": QColor("#ff123456"), "fill_color": QColor("#00000000")})
    defaults = win._tool_store.get("text")
    assert defaults["pen_color"] == "#ff123456"
    assert defaults["fill_color"] == "#00000000"
    assert win._tool_store.get("rectangle")["pen_color"] == "#ffff0000"
