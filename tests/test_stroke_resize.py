"""Freehand and highlight strokes resize with their handles, with undo."""

from __future__ import annotations

import pytest
from PyQt6.QtCore import QPointF, QRectF
from PyQt6.QtGui import QUndoStack
from PyQt6.QtWidgets import QGraphicsScene

from waysnip.editor.commands import ResizeItemCommand
from waysnip.editor.tools.freehand import FreehandItem
from waysnip.editor.tools.highlight import HighlightItem


def _stroke(cls, points):
    item = cls()
    for x, y in points:
        item.add_point(QPointF(x, y))
    return item


@pytest.mark.parametrize("cls", [FreehandItem, HighlightItem])
def test_stroke_scales_to_new_rect(qapp, cls):
    item = _stroke(cls, [(0, 0), (10, 20), (40, 10)])
    item.set_rect(QRectF(0, 0, 80, 40))
    assert item._content_rect() == QRectF(0, 0, 80, 40)
    assert item._points[1] == (20, 40)


@pytest.mark.parametrize("cls", [FreehandItem, HighlightItem])
def test_straight_stroke_moves_without_dividing_by_zero(qapp, cls):
    item = _stroke(cls, [(0, 5), (30, 5)])
    item.set_rect(QRectF(0, 10, 60, 5))
    assert [x for x, _ in item._points] == [0, 60]
    assert [y for _, y in item._points] == [10, 10]


@pytest.mark.parametrize("cls", [FreehandItem, HighlightItem])
def test_stroke_resize_undo_and_save(qapp, cls):
    scene = QGraphicsScene()
    stack = QUndoStack()
    item = _stroke(cls, [(0, 0), (10, 20), (40, 10)])
    scene.addItem(item)
    old = QRectF(item._content_rect())
    item.set_rect(QRectF(0, 0, 80, 40))
    stack.push(ResizeItemCommand(scene, item, old, QRectF(0, 0, 80, 40)))
    copy = cls.deserialize(item.serialize())
    assert copy._content_rect() == QRectF(0, 0, 80, 40)
    stack.undo()
    assert item._content_rect() == old
