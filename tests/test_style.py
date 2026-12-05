"""Tests for the stylesheet's arrow icons and the font field."""

from __future__ import annotations

import re
from pathlib import Path

import waysnip
from waysnip.config import AppConfig
from waysnip.editor.properties_panel import PropertiesPanel

RESOURCES = Path(waysnip.__file__).parent / "resources"


def test_stylesheet_icons_exist():
    qss = (RESOURCES / "style.qss").read_text()
    names = re.findall(r"url\(@ICONS@/([^)]+)\)", qss)
    assert names, "expected arrow icons in the stylesheet"
    for name in names:
        assert (RESOURCES / "icons" / name).is_file(), name


def test_font_field_opens_list_on_click(qapp):
    panel = PropertiesPanel(AppConfig())
    assert not panel._font_combo.isEditable()
