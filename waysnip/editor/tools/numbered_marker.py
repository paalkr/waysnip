"""Numbered marker annotation tool and item."""

from __future__ import annotations

from typing import Any

from PyQt6.QtCore import Qt, QRectF
from PyQt6.QtGui import QPainter, QColor, QFont, QPen
from PyQt6.QtWidgets import (
    QGraphicsScene,
    QGraphicsSceneMouseEvent,
    QStyleOptionGraphicsItem,
    QWidget,
)

from waysnip.editor.tools.base import BaseTool, BaseAnnotationItem, register_item_type
from waysnip.constants import HANDLE_HALF


@register_item_type
class NumberedMarkerItem(BaseAnnotationItem):
    """A numbered circle marker."""

    item_type = "numbered_marker"
    corner_handles_only = True

    # Class-level creation counter for ordering
    _creation_counter: int = 0

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._number: int = 1
        self._size: float = 28.0
        self._circle_color = QColor(255, 0, 0)
        self._text_color = QColor(255, 255, 255)
        self._pen_color = QColor(255, 0, 0)
        self._fill_color = QColor(255, 0, 0)

        NumberedMarkerItem._creation_counter += 1
        self._creation_order: int = NumberedMarkerItem._creation_counter

    def apply_drawing_properties(self, props: dict) -> None:
        """Apply properties, mapping fill_color→circle_color, pen_color→text_color."""
        super().apply_drawing_properties(props)
        if "fill_color" in props:
            color = props["fill_color"]
            self._circle_color = QColor(color) if isinstance(color, str) else color
        if "pen_color" in props:
            color = props["pen_color"]
            self._text_color = QColor(color) if isinstance(color, str) else color

    @property
    def number(self) -> int:
        return self._number

    @number.setter
    def number(self, value: int) -> None:
        self._number = value
        self.update()

    # The properties panel sets pen_color and fill_color on the selected
    # item; for a marker fill is the circle and pen is the number, as when
    # the marker is created (apply_drawing_properties).

    @property
    def pen_color(self) -> QColor:
        return self._text_color

    @pen_color.setter
    def pen_color(self, color: QColor) -> None:
        self._pen_color = color
        self.text_color = color

    @property
    def fill_color(self) -> QColor:
        return self._circle_color

    @fill_color.setter
    def fill_color(self, color: QColor) -> None:
        self._fill_color = color
        self.circle_color = color

    @property
    def circle_color(self) -> QColor:
        return self._circle_color

    @circle_color.setter
    def circle_color(self, color: QColor) -> None:
        self._circle_color = color
        self.update()

    @property
    def text_color(self) -> QColor:
        return self._text_color

    @text_color.setter
    def text_color(self, color: QColor) -> None:
        self._text_color = color
        self.update()

    @property
    def size(self) -> float:
        return self._size

    @size.setter
    def size(self, value: float) -> None:
        self.prepareGeometryChange()
        self._size = max(16.0, value)
        self._update_handles()
        self.update()

    # --- Resizing: the corner handles scale the marker proportionally ---

    def resize_state(self) -> tuple[float, float, float]:
        return (self._size, self.pos().x(), self.pos().y())

    def resize_start_state(self) -> tuple[float, float, float]:
        return self._resize_start_state

    def apply_resize_state(self, state: tuple[float, float, float]) -> None:
        size, x, y = state
        self.size = size
        self.setPos(x, y)

    def begin_resize(self, handle_position: str) -> None:
        """Remember where a handle drag started; set_rect works from it."""
        self._resize_handle_position = handle_position
        self._resize_start_state = self.resize_state()
        self._resize_start_rect = QRectF(self._content_rect())

    def set_rect(self, rect: QRectF) -> None:
        """Scale the marker to fit RECT, given relative to where the drag
        started; the corner opposite the dragged one stays in place."""
        start = self._resize_start_rect
        sx = rect.width() / start.width()
        sy = rect.height() / start.height()
        scale = sx if abs(sx - 1) > abs(sy - 1) else sy
        start_size, x0, y0 = self._resize_start_state
        self.size = start_size * scale
        half = self._size / 2
        handle = self._resize_handle_position
        x = x0 + start.right() - half if "left" in handle else x0 + start.left() + half
        y = y0 + start.bottom() - half if "top" in handle else y0 + start.top() + half
        self.setPos(x, y)

    def _content_rect(self) -> QRectF:
        r = self._size / 2
        return QRectF(-r, -r, self._size, self._size)

    def boundingRect(self) -> QRectF:
        margin = HANDLE_HALF + 2
        cr = self._content_rect()
        return cr.adjusted(-margin, -margin, margin, margin)

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        r = self._size / 2
        rect = QRectF(-r, -r, self._size, self._size)

        # Circle
        painter.setBrush(self._circle_color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(rect)

        # Number text
        painter.setPen(QPen(self._text_color))
        font = QFont("Sans", int(self._size * 0.5))
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, str(self._number))

    def serialize(self) -> dict[str, Any]:
        data = super().serialize()
        data.update({
            "number": self._number,
            "size": self._size,
            "circle_color": self._circle_color.name(QColor.NameFormat.HexArgb),
            "text_color": self._text_color.name(QColor.NameFormat.HexArgb),
            "creation_order": self._creation_order,
        })
        return data

    @classmethod
    def _from_data(cls, data: dict[str, Any]) -> NumberedMarkerItem:
        item = cls()
        item._apply_base_data(data)
        item._number = data.get("number", 1)
        item._size = data.get("size", 28.0)
        item._circle_color = QColor(data.get("circle_color", "#ffff0000"))
        item._text_color = QColor(data.get("text_color", "#ffffffff"))
        item._creation_order = data.get("creation_order", item._creation_order)
        return item

    @staticmethod
    def renumber_all(scene: QGraphicsScene) -> None:
        """Renumber all markers in the scene by creation order."""
        markers: list[NumberedMarkerItem] = []
        for item in scene.items():
            if isinstance(item, NumberedMarkerItem):
                markers.append(item)
        markers.sort(key=lambda m: m._creation_order)
        for i, marker in enumerate(markers, start=1):
            marker.number = i


class NumberedMarkerTool(BaseTool):
    """Tool for placing numbered circle markers."""

    name = "numbered_marker"
    icon = "numbered_marker"
    shortcut = "N"
    cursor_shape = Qt.CursorShape.CrossCursor

    def __init__(self) -> None:
        self._counter: int = 0

    def activate(self, scene: QGraphicsScene) -> None:
        """Reset counter based on existing markers in the scene."""
        existing = [
            item for item in scene.items() if isinstance(item, NumberedMarkerItem)
        ]
        self._counter = len(existing)

    def mouse_press(self, scene: QGraphicsScene, event: QGraphicsSceneMouseEvent) -> None:
        scene.clearSelection()
        self._counter += 1
        item = NumberedMarkerItem()
        item.apply_drawing_properties(scene.drawing_properties)
        item.number = self._counter
        item.setPos(event.scenePos())

        from waysnip.editor.commands import AddItemCommand

        cmd = AddItemCommand(scene, item)
        if hasattr(scene, "undo_stack"):
            scene.undo_stack.push(cmd)
        else:
            scene.addItem(item)
        event.accept()

    def mouse_move(self, scene: QGraphicsScene, event: QGraphicsSceneMouseEvent) -> None:
        event.accept()

    def mouse_release(self, scene: QGraphicsScene, event: QGraphicsSceneMouseEvent) -> None:
        event.accept()
