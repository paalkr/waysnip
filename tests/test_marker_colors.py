"""The properties panel's colors apply to a selected numbered marker."""

from __future__ import annotations

from PyQt6.QtGui import QColor

from waysnip.editor.tools.numbered_marker import NumberedMarkerItem


def test_fill_color_sets_circle(qapp):
    item = NumberedMarkerItem()
    item.fill_color = QColor("#ff00ff00")
    assert item.circle_color == QColor("#ff00ff00")
    assert item.fill_color == QColor("#ff00ff00")


def test_pen_color_sets_number(qapp):
    item = NumberedMarkerItem()
    item.pen_color = QColor("#ff000000")
    assert item.text_color == QColor("#ff000000")
    assert item.pen_color == QColor("#ff000000")


def test_colors_survive_serialize_round_trip(qapp):
    item = NumberedMarkerItem()
    item.fill_color = QColor("#ff0000ff")
    item.pen_color = QColor("#ffffff00")
    copy = NumberedMarkerItem.deserialize(item.serialize())
    assert copy.circle_color == QColor("#ff0000ff")
    assert copy.text_color == QColor("#ffffff00")


def test_new_marker_fill_is_circle_pen_is_number(qapp):
    item = NumberedMarkerItem()
    item.apply_drawing_properties({"pen_color": "#ffffffff", "fill_color": "#ffff0000"})
    assert item.circle_color == QColor("#ffff0000")
    assert item.text_color == QColor("#ffffffff")


def _drag_corner(scene, item, position, delta):
    from PyQt6.QtCore import QPointF, QRectF, Qt
    from PyQt6.QtGui import QUndoStack

    from waysnip.editor.tools.select_tool import SelectTool

    class _Event:
        def __init__(self, pos):
            self._pos = pos

        def scenePos(self):
            return self._pos

        def button(self):
            return Qt.MouseButton.LeftButton

        def modifiers(self):
            return Qt.KeyboardModifier.NoModifier

        def accept(self):
            pass

    scene.undo_stack = QUndoStack()
    item.setSelected(True)
    handle = next(h for h in item._handles if h.position == position)
    start = item.mapToScene(handle.pos())
    tool = SelectTool()
    tool._resizing = True
    tool._resize_handle = handle
    tool._resize_item = item
    tool._resize_start_pos = start
    tool._resize_start_rect = QRectF(item._content_rect())
    item.begin_resize(position)
    tool.mouse_move(scene, _Event(start + delta))
    tool.mouse_release(scene, _Event(start + delta))


def test_marker_has_only_corner_handles(qapp):
    from PyQt6.QtWidgets import QGraphicsScene

    scene = QGraphicsScene()
    item = NumberedMarkerItem()
    scene.addItem(item)
    item.setSelected(True)
    visible = {h.position for h in item._handles if h.isVisible()}
    assert visible == {"top-left", "top-right", "bottom-right", "bottom-left"}


def test_marker_corner_drag_scales_and_keeps_opposite_corner(qapp):
    from PyQt6.QtCore import QPointF
    from PyQt6.QtWidgets import QGraphicsScene

    scene = QGraphicsScene()
    item = NumberedMarkerItem()
    scene.addItem(item)
    item.setPos(100, 100)
    before = item.mapRectToScene(item._content_rect())
    _drag_corner(scene, item, "bottom-right", QPointF(28, 28))
    after = item.mapRectToScene(item._content_rect())
    assert item.size == 56
    assert after.topLeft() == before.topLeft()
    scene.undo_stack.undo()
    assert item.size == 28 and item.pos() == QPointF(100, 100)


def test_marker_top_left_drag_keeps_bottom_right(qapp):
    from PyQt6.QtCore import QPointF
    from PyQt6.QtWidgets import QGraphicsScene

    scene = QGraphicsScene()
    item = NumberedMarkerItem()
    scene.addItem(item)
    item.setPos(100, 100)
    before = item.mapRectToScene(item._content_rect())
    _drag_corner(scene, item, "top-left", QPointF(-14, 0))
    after = item.mapRectToScene(item._content_rect())
    assert item.size == 42
    assert after.bottomRight() == before.bottomRight()
