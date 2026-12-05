"""A shape is selected right after it is drawn; opacity can't go below 5 %."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor, QUndoStack
from PyQt6.QtWidgets import QGraphicsScene

from waysnip.config import AppConfig
from waysnip.editor.properties_panel import PropertiesPanel
from waysnip.editor.tools.rectangle import RectangleItem, RectangleTool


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


def _scene() -> QGraphicsScene:
    scene = QGraphicsScene()
    scene.undo_stack = QUndoStack()
    scene.drawing_properties = {"pen_color": "#ffff0000"}
    return scene


def _draw_rect(scene, start: QPointF, end: QPointF) -> RectangleItem:
    tool = RectangleTool()
    tool.mouse_press(scene, _Event(start))
    tool.mouse_move(scene, _Event(end))
    tool.mouse_release(scene, _Event(end))
    return [i for i in scene.items() if isinstance(i, RectangleItem)][0]


def test_drawn_shape_is_selected(qapp):
    scene = _scene()
    rect = _draw_rect(scene, QPointF(10, 10), QPointF(60, 50))
    assert rect.isSelected()
    assert all(h.isVisible() for h in rect._handles)


def test_next_shape_takes_over_selection(qapp):
    scene = _scene()
    _draw_rect(scene, QPointF(10, 10), QPointF(60, 50))
    tool = RectangleTool()
    tool.mouse_press(scene, _Event(QPointF(100, 100)))
    tool.mouse_move(scene, _Event(QPointF(150, 150)))
    tool.mouse_release(scene, _Event(QPointF(150, 150)))
    selected = scene.selectedItems()
    assert len(selected) == 1 and selected[0].pos() == QPointF(100, 100)


def test_property_change_applies_to_drawn_shape(qapp):
    scene = _scene()
    rect = _draw_rect(scene, QPointF(10, 10), QPointF(60, 50))
    for item in scene.selectedItems():
        item.pen_color = QColor("#ff00ff00")
    assert rect.pen_color == QColor("#ff00ff00")


def test_opacity_minimum_is_5_percent(qapp):
    panel = PropertiesPanel(AppConfig())
    assert panel._opacity_slider.minimum() == 5
