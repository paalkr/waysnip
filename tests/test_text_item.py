"""Tests for text box selection, moving and colors."""

from __future__ import annotations

import pytest
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QGraphicsScene

from waysnip.editor.tools.select_tool import SelectTool
from waysnip.editor.tools.text import TextItem


@pytest.fixture()
def scene_with_text(qapp):
    scene = QGraphicsScene()
    item = TextItem()
    scene.addItem(item)
    item.setPos(100, 100)
    item._ensure_text_item().setPlainText("Hello world")
    return scene, item


class _Event:
    """Stand-in for QGraphicsSceneMouseEvent, which PyQt can't construct."""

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


def _press(pos: QPointF) -> _Event:
    return _Event(pos)


def _text_center(item: TextItem) -> QPointF:
    return item.pos() + item._content_rect().center()


def test_no_text_selection_left_after_editing(scene_with_text):
    _, item = scene_with_text
    item.start_editing()
    assert item._text_item.textCursor().hasSelection()
    item.stop_editing()
    assert not item._text_item.textCursor().hasSelection()


def test_click_on_text_selects_the_text_box(scene_with_text):
    scene, item = scene_with_text
    tool = SelectTool()
    tool.mouse_press(scene, _press(_text_center(item)))
    assert item.isSelected()
    assert tool._dragging and tool._drag_item is item


def test_drag_on_text_moves_the_text_box(scene_with_text):
    scene, item = scene_with_text
    tool = SelectTool()
    start = _text_center(item)
    tool.mouse_press(scene, _press(start))
    tool.mouse_move(scene, _Event(start + QPointF(30, 20)))
    assert item.pos() == QPointF(130, 120)


def test_pen_color_sets_text_color(scene_with_text):
    _, item = scene_with_text
    setattr(item, "pen_color", QColor("#00ff00"))
    assert item.text_color == QColor("#00ff00")
    assert item._text_item.defaultTextColor() == QColor("#00ff00")
    assert item.pen_color == QColor("#00ff00")


def test_fill_color_sets_background(scene_with_text):
    _, item = scene_with_text
    setattr(item, "fill_color", QColor("#80000000"))
    assert item.background_color == QColor("#80000000")
    assert item.fill_color == QColor("#80000000")


def test_new_text_box_takes_fill_color_from_tool(qapp):
    item = TextItem()
    item.apply_drawing_properties({"pen_color": "#ff0000ff", "fill_color": "#ffffff00"})
    assert item.text_color == QColor("#ff0000ff")
    assert item.background_color == QColor("#ffffff00")


def test_colors_survive_serialize_round_trip(scene_with_text):
    _, item = scene_with_text
    item.pen_color = QColor("#ff00ff00")
    item.fill_color = QColor("#ff000000")
    copy = TextItem.deserialize(item.serialize())
    assert copy.text_color == QColor("#ff00ff00")
    assert copy.background_color == QColor("#ff000000")


def _handle(item: TextItem, position: str):
    return next(h for h in item._handles if h.position == position)


def test_box_and_handles_follow_font_size(scene_with_text):
    _, item = scene_with_text
    item.setSelected(True)
    before = item._content_rect()
    item.font_size = item.font_size * 3
    after = item._content_rect()
    assert after.width() > before.width() and after.height() > before.height()
    assert _handle(item, "bottom-right").pos() == after.bottomRight()


def test_box_and_handles_follow_typing(scene_with_text):
    _, item = scene_with_text
    item.setSelected(True)
    before = item._content_rect()
    item._text_item.setPlainText("Hello world, and a much longer line")
    after = item._content_rect()
    assert after.width() > before.width()
    assert _handle(item, "bottom-right").pos() == after.bottomRight()


def test_handles_ignore_item_opacity(scene_with_text):
    _, item = scene_with_text
    item.item_opacity = 0.3
    assert item.effectiveOpacity() == pytest.approx(0.3)
    assert item._text_item.effectiveOpacity() == pytest.approx(0.3)
    for handle in item._handles:
        assert handle.effectiveOpacity() == pytest.approx(1.0)


def _drag_handle(scene, item, position: str, delta: QPointF) -> None:
    from PyQt6.QtGui import QUndoStack

    scene.undo_stack = QUndoStack()
    tool = SelectTool()
    item.setSelected(True)
    handle = _handle(item, position)
    start = item.mapToScene(handle.pos())
    tool._resizing = True
    tool._resize_handle = handle
    tool._resize_item = item
    tool._resize_start_pos = start
    tool._resize_start_rect = QRectF(item._content_rect())
    item.begin_resize(position)
    tool.mouse_move(scene, _Event(start + delta))
    tool.mouse_release(scene, _Event(start + delta))


def test_side_handles_hidden_for_text(scene_with_text):
    _, item = scene_with_text
    item.setSelected(True)
    visible = {h.position for h in item._handles if h.isVisible()}
    assert visible == {"top-left", "top-right", "bottom-right", "bottom-left"}


def test_corner_drag_scales_font_and_keeps_opposite_corner(scene_with_text):
    scene, item = scene_with_text
    size_before = item.font_size
    _drag_handle(scene, item, "bottom-right", QPointF(0, item._content_rect().height()))
    assert item.font_size > size_before * 1.5
    assert item.pos() == QPointF(100, 100)


def test_top_left_drag_keeps_bottom_right_corner(scene_with_text):
    scene, item = scene_with_text
    before = item.mapRectToScene(item._content_rect())
    _drag_handle(scene, item, "top-left", QPointF(0, before.height() / 2))
    after = item.mapRectToScene(item._content_rect())
    assert item.font_size < 16
    assert after.right() == pytest.approx(before.right(), abs=1)
    assert after.bottom() == pytest.approx(before.bottom(), abs=1)


def test_text_resize_undo_redo(scene_with_text):
    scene, item = scene_with_text
    size_before = item.font_size
    _drag_handle(scene, item, "bottom-right", QPointF(0, item._content_rect().height()))
    size_after = item.font_size
    scene.undo_stack.undo()
    assert item.font_size == size_before and item.pos() == QPointF(100, 100)
    scene.undo_stack.redo()
    assert item.font_size == size_after
