"""Undo/redo command classes for the annotation editor."""

from __future__ import annotations

import time
from typing import Any

from PyQt6.QtCore import QPointF, QRectF
from PyQt6.QtGui import QUndoCommand
from PyQt6.QtWidgets import QGraphicsScene

from waysnip.editor.tools.base import BaseAnnotationItem


class AddItemCommand(QUndoCommand):
    """Add an annotation item to the scene."""

    def __init__(self, scene: QGraphicsScene, item: BaseAnnotationItem) -> None:
        super().__init__("Add " + (item.item_type or "item"))
        self._scene = scene
        self._item = item

    def redo(self) -> None:
        self._scene.addItem(self._item)
        # Select what was just drawn, so property changes apply to it.
        # (The drawing tools clear the selection when a new shape starts.)
        self._item.setSelected(True)

    def undo(self) -> None:
        self._scene.removeItem(self._item)


class RemoveItemCommand(QUndoCommand):
    """Remove an annotation item from the scene."""

    def __init__(self, scene: QGraphicsScene, item: BaseAnnotationItem) -> None:
        super().__init__("Remove " + (item.item_type or "item"))
        self._scene = scene
        self._item = item

    def redo(self) -> None:
        self._scene.removeItem(self._item)

    def undo(self) -> None:
        self._scene.addItem(self._item)


class MoveItemCommand(QUndoCommand):
    """Move an annotation item to a new position."""

    def __init__(
        self,
        scene: QGraphicsScene,
        item: BaseAnnotationItem,
        old_pos: QPointF,
        new_pos: QPointF,
    ) -> None:
        super().__init__("Move " + (item.item_type or "item"))
        self._scene = scene
        self._item = item
        self._old_pos = old_pos
        self._new_pos = new_pos

    def redo(self) -> None:
        self._item.setPos(self._new_pos)

    def undo(self) -> None:
        self._item.setPos(self._old_pos)


class ResizeItemCommand(QUndoCommand):
    """Resize an annotation item."""

    def __init__(
        self,
        scene: QGraphicsScene,
        item: BaseAnnotationItem,
        old_rect: QRectF,
        new_rect: QRectF,
    ) -> None:
        super().__init__("Resize " + (item.item_type or "item"))
        self._scene = scene
        self._item = item
        self._old_rect = old_rect
        self._new_rect = new_rect

    def redo(self) -> None:
        if hasattr(self._item, "set_rect"):
            self._item.set_rect(self._new_rect)

    def undo(self) -> None:
        if hasattr(self._item, "set_rect"):
            self._item.set_rect(self._old_rect)


class ResizeStateCommand(QUndoCommand):
    """Resize an item whose size is not a plain rect (a text box scales its font).

    The item provides resize_state() and apply_resize_state(state).
    """

    def __init__(self, item: BaseAnnotationItem, old_state: Any, new_state: Any) -> None:
        super().__init__("Resize " + (item.item_type or "item"))
        self._item = item
        self._old_state = old_state
        self._new_state = new_state

    def redo(self) -> None:
        self._item.apply_resize_state(self._new_state)

    def undo(self) -> None:
        self._item.apply_resize_state(self._old_state)


class ReorderItemCommand(QUndoCommand):
    """Change the z-order of one or two items (for swap operations)."""

    def __init__(
        self,
        scene: QGraphicsScene,
        item: BaseAnnotationItem,
        old_z: float,
        new_z: float,
        other_item: BaseAnnotationItem | None = None,
        other_old_z: float = 0,
        other_new_z: float = 0,
    ) -> None:
        super().__init__("Reorder " + (item.item_type or "item"))
        self._scene = scene
        self._item = item
        self._old_z = old_z
        self._new_z = new_z
        self._other_item = other_item
        self._other_old_z = other_old_z
        self._other_new_z = other_new_z

    def redo(self) -> None:
        self._item.setZValue(self._new_z)
        if self._other_item is not None:
            self._other_item.setZValue(self._other_new_z)

    def undo(self) -> None:
        self._item.setZValue(self._old_z)
        if self._other_item is not None:
            self._other_item.setZValue(self._other_old_z)


class ChangePropertyCommand(QUndoCommand):
    """Change a property on an annotation item."""

    def __init__(
        self,
        scene: QGraphicsScene,
        item: BaseAnnotationItem,
        property_name: str,
        old_value: Any,
        new_value: Any,
    ) -> None:
        super().__init__(f"Change {property_name}")
        self._scene = scene
        self._item = item
        self._property_name = property_name
        self._old_value = old_value
        self._new_value = new_value

    def redo(self) -> None:
        setattr(self._item, self._property_name, self._new_value)

    def undo(self) -> None:
        setattr(self._item, self._property_name, self._old_value)


class ChangePropertiesCommand(QUndoCommand):
    """Change properties (colors, width, opacity, font) on selected items.

    CHANGES is a list of (item, property name, old value, new value).
    Repeated changes to the same properties of the same items within
    MERGE_SECONDS (a slider drag, spin box steps) become one undo step.
    """

    MERGE_SECONDS = 1.0

    def __init__(self, changes: list[tuple[BaseAnnotationItem, str, Any, Any]]) -> None:
        names = sorted({name for _, name, _, _ in changes})
        super().__init__("Change " + ", ".join(n.replace("_", " ") for n in names))
        self._changes = changes
        self._time = time.monotonic()

    def _key(self) -> list[tuple[int, str]]:
        return [(id(item), name) for item, name, _, _ in self._changes]

    def id(self) -> int:  # noqa: A003 - QUndoCommand API
        return 0x5741  # any fixed id: lets mergeWith be called

    def mergeWith(self, other: QUndoCommand) -> bool:  # noqa: N802
        if not isinstance(other, ChangePropertiesCommand):
            return False
        if other._key() != self._key():
            return False
        if other._time - self._time > self.MERGE_SECONDS:
            return False
        self._changes = [
            (item, name, old, new)
            for (item, name, old, _), (_, _, _, new) in zip(self._changes, other._changes)
        ]
        self._time = other._time
        return True

    def redo(self) -> None:
        for item, name, _, new in self._changes:
            setattr(item, name, new)

    def undo(self) -> None:
        for item, name, old, _ in reversed(self._changes):
            setattr(item, name, old)
