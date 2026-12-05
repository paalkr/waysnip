"""Properties panel — color, width, opacity, and font controls."""

from __future__ import annotations

from PyQt6.QtCore import QSize, pyqtSignal, Qt
from PyQt6.QtGui import QColor, QPixmap, QPainter, QIcon
from PyQt6.QtWidgets import (
    QDockWidget,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QSpinBox,
    QSlider,
    QPushButton,
    QButtonGroup,
    QColorDialog,
    QDialog,
    QDialogButtonBox,
    QToolButton,
    QFontComboBox,
    QGroupBox,
)

from waysnip.config import AppConfig


TRANSPARENT = "#00000000"


def _color_icon(color: QColor, size: int = 20) -> QIcon:
    pixmap = QPixmap(size, size)
    pixmap.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pixmap)
    if color.alpha() < 255:
        # Checkerboard behind, so (partly) transparent colors are visible.
        cell = max(3, size // 4)
        for y in range(0, size, cell):
            for x in range(0, size, cell):
                light = (x // cell + y // cell) % 2 == 0
                painter.fillRect(x, y, cell, cell, QColor(200, 200, 200) if light else QColor(120, 120, 120))
    painter.setBrush(color)
    painter.setPen(QColor(80, 80, 80))
    painter.drawRect(0, 0, size - 1, size - 1)
    painter.end()
    return QIcon(pixmap)


class _ColorButton(QPushButton):
    """A button that shows a color and opens a color dialog on click."""

    def __init__(self, color: QColor, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._color = color
        self.setFixedSize(28, 28)
        self._update_icon()

    @property
    def color(self) -> QColor:
        return self._color

    @color.setter
    def color(self, c: QColor) -> None:
        self._color = c
        self._update_icon()

    def _update_icon(self) -> None:
        self.setIcon(_color_icon(self._color, 20))
        self.setIconSize(self.size())


class _RecentColorsRow(QWidget):
    """Row of clickable recent color swatches."""

    color_picked = pyqtSignal(QColor)

    def __init__(self, colors: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(2)
        self._buttons: list[QPushButton] = []
        self._colors = colors
        self._rebuild()

    def _rebuild(self) -> None:
        # Clear existing
        for btn in self._buttons:
            self._layout.removeWidget(btn)
            btn.deleteLater()
        self._buttons.clear()

        for hex_color in self._colors[:8]:
            btn = QPushButton()
            btn.setFixedSize(20, 20)
            color = QColor(hex_color)
            btn.setIcon(_color_icon(color, 16))
            btn.setIconSize(btn.size())
            btn.setFlat(True)
            btn.clicked.connect(lambda checked, c=color: self.color_picked.emit(c))
            self._layout.addWidget(btn)
            self._buttons.append(btn)

        self._layout.addStretch()

    def update_colors(self, colors: list[str]) -> None:
        self._colors = colors
        self._rebuild()


class PenFillDialog(QDialog):
    """One dialog for both colors: pick Pen or Fill at the top, then the
    color below; quick colors (transparent first, then recent) set the one
    selected.  OK returns both."""

    def __init__(
        self,
        pen: QColor,
        fill: QColor,
        recent: list[str],
        start: str = "pen",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Colors")
        self._colors = {"pen": QColor(pen), "fill": QColor(fill)}
        self._active = start
        layout = QVBoxLayout(self)

        # Pen / Fill selector
        selector = QHBoxLayout()
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._tabs: dict[str, QToolButton] = {}
        for key, label in (("pen", "Pen"), ("fill", "Fill")):
            btn = QToolButton()
            btn.setText(label)
            btn.setCheckable(True)
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            btn.setIconSize(QSize(20, 20))
            btn.clicked.connect(lambda _checked, k=key: self.select(k))
            self._group.addButton(btn)
            selector.addWidget(btn)
            self._tabs[key] = btn
        selector.addStretch()
        layout.addLayout(selector)

        # Quick colors: transparent always first, then recent ones
        quick = QHBoxLayout()
        quick.addWidget(QLabel("Quick:"))
        self._quick: list[QPushButton] = []
        colors = [TRANSPARENT] + [c for c in recent if QColor(c).alpha() > 0][:8]
        for hex_color in colors:
            color = QColor(hex_color)
            btn = QPushButton()
            btn.setFixedSize(22, 22)
            btn.setIcon(_color_icon(color, 18))
            btn.setIconSize(QSize(18, 18))
            btn.setFlat(True)
            btn.setToolTip("Transparent" if color.alpha() == 0 else hex_color)
            btn.clicked.connect(lambda _checked, c=color: self._picker.setCurrentColor(c))
            quick.addWidget(btn)
            self._quick.append(btn)
        quick.addStretch()
        layout.addLayout(quick)

        # Qt's color picker, embedded
        self._picker = QColorDialog(self)
        self._picker.setWindowFlags(Qt.WindowType.Widget)
        self._picker.setOptions(
            QColorDialog.ColorDialogOption.NoButtons
            | QColorDialog.ColorDialogOption.ShowAlphaChannel
            | QColorDialog.ColorDialogOption.DontUseNativeDialog
        )
        self._picker.currentColorChanged.connect(self._on_color_changed)
        layout.addWidget(self._picker)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._update_tabs()
        self.select(start)

    def select(self, key: str) -> None:
        self._active = key
        self._tabs[key].setChecked(True)
        self._picker.blockSignals(True)
        self._picker.setCurrentColor(self._colors[key])
        self._picker.blockSignals(False)

    def _on_color_changed(self, color: QColor) -> None:
        self._colors[self._active] = QColor(color)
        self._update_tabs()

    def _update_tabs(self) -> None:
        for key, btn in self._tabs.items():
            btn.setIcon(_color_icon(self._colors[key], 20))

    def pen_color(self) -> QColor:
        return QColor(self._colors["pen"])

    def fill_color(self) -> QColor:
        return QColor(self._colors["fill"])


class PropertiesPanel(QDockWidget):
    """Right-side dock widget for editing annotation properties."""

    properties_changed = pyqtSignal(dict)

    def __init__(self, config: AppConfig, parent: QWidget | None = None) -> None:
        super().__init__("Properties", parent)
        self._config = config
        self.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        self.setMinimumWidth(200)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(8)

        # --- Colors ---
        self._color_group = QGroupBox("Colors")
        color_group = self._color_group
        color_layout = QVBoxLayout(color_group)

        pen_row = QHBoxLayout()
        pen_row.addWidget(QLabel("Pen:"))
        self._pen_color_btn = _ColorButton(QColor(255, 0, 0))
        self._pen_color_btn.clicked.connect(lambda: self.open_color_dialog("pen"))
        pen_row.addWidget(self._pen_color_btn)
        pen_row.addStretch()
        color_layout.addLayout(pen_row)

        fill_row = QHBoxLayout()
        fill_row.addWidget(QLabel("Fill:"))
        self._fill_color_btn = _ColorButton(QColor(0, 0, 0, 0))
        self._fill_color_btn.clicked.connect(lambda: self.open_color_dialog("fill"))
        fill_row.addWidget(self._fill_color_btn)
        fill_row.addStretch()
        color_layout.addLayout(fill_row)

        # Recent colors
        self._recent_row = _RecentColorsRow(config.editor.recent_colors)
        self._recent_row.color_picked.connect(self._on_recent_color_picked)
        color_layout.addWidget(QLabel("Recent:"))
        color_layout.addWidget(self._recent_row)

        layout.addWidget(color_group)

        # --- Line ---
        self._stroke_group = QGroupBox("Stroke")
        line_group = self._stroke_group
        line_layout = QVBoxLayout(line_group)

        width_row = QHBoxLayout()
        width_row.addWidget(QLabel("Width:"))
        self._width_spin = QSpinBox()
        self._width_spin.setRange(1, 50)
        self._width_spin.setValue(3)
        self._width_spin.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._width_spin.valueChanged.connect(self._on_width_changed)
        width_row.addWidget(self._width_spin)
        line_layout.addLayout(width_row)

        opacity_row = QHBoxLayout()
        opacity_row.addWidget(QLabel("Opacity:"))
        self._opacity_slider = QSlider(Qt.Orientation.Horizontal)
        # Not 0: a fully transparent annotation can't be seen or clicked.
        self._opacity_slider.setRange(5, 100)
        self._opacity_slider.setValue(100)
        self._opacity_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._opacity_slider.valueChanged.connect(self._on_opacity_changed)
        opacity_row.addWidget(self._opacity_slider)
        self._opacity_label = QLabel("100%")
        self._opacity_label.setFixedWidth(36)
        opacity_row.addWidget(self._opacity_label)
        line_layout.addLayout(opacity_row)

        layout.addWidget(line_group)

        # --- Font (shown only for text tool) ---
        self._font_group = QGroupBox("Font")
        font_layout = QVBoxLayout(self._font_group)

        family_row = QHBoxLayout()
        family_row.addWidget(QLabel("Family:"))
        self._font_combo = QFontComboBox()
        # Not editable, so a click anywhere in the field opens the list.
        self._font_combo.setEditable(False)
        self._font_combo.setCurrentFont(
            __import__("PyQt6.QtGui", fromlist=["QFont"]).QFont("Sans")
        )
        self._font_combo.currentFontChanged.connect(self._on_font_changed)
        family_row.addWidget(self._font_combo)
        font_layout.addLayout(family_row)

        size_row = QHBoxLayout()
        size_row.addWidget(QLabel("Size:"))
        self._font_size_spin = QSpinBox()
        self._font_size_spin.setRange(6, 200)
        self._font_size_spin.setValue(16)
        self._font_size_spin.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._font_size_spin.valueChanged.connect(self._on_font_size_changed)
        size_row.addWidget(self._font_size_spin)
        font_layout.addLayout(size_row)

        layout.addWidget(self._font_group)
        self._font_group.setVisible(False)

        # --- Pixelation (shown only for blur tool) ---
        self._blur_group = QGroupBox("Pixelation")
        blur_layout = QVBoxLayout(self._blur_group)

        block_row = QHBoxLayout()
        block_row.addWidget(QLabel("Block size:"))
        self._block_size_spin = QSpinBox()
        self._block_size_spin.setRange(2, 50)
        self._block_size_spin.setValue(10)
        self._block_size_spin.setSuffix(" px")
        self._block_size_spin.setToolTip("Larger = more pixelated")
        self._block_size_spin.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._block_size_spin.valueChanged.connect(self._on_block_size_changed)
        block_row.addWidget(self._block_size_spin)
        blur_layout.addLayout(block_row)

        layout.addWidget(self._blur_group)
        self._blur_group.setVisible(False)

        layout.addStretch()
        self.setWidget(container)

    # --- Public API ---

    def set_tool_name(self, name: str) -> None:
        """Show/hide tool-specific controls based on the active tool."""
        self._font_group.setVisible(name == "text")
        self._blur_group.setVisible(name == "blur")
        # Hide stroke/color controls for pixelate — it doesn't use them
        self._stroke_group.setVisible(name != "blur")
        self._color_group.setVisible(name != "blur")

    def set_pen_color(self, color: QColor) -> None:
        self._pen_color_btn.color = color

    def set_fill_color(self, color: QColor) -> None:
        self._fill_color_btn.color = color

    def set_pen_width(self, width: int) -> None:
        self._width_spin.setValue(width)

    def set_opacity(self, opacity: float) -> None:
        self._opacity_slider.setValue(int(opacity * 100))

    def set_font_family(self, family: str) -> None:
        from PyQt6.QtGui import QFont
        self._font_combo.setCurrentFont(QFont(family))

    def set_font_size(self, size: int) -> None:
        self._font_size_spin.setValue(size)

    def set_block_size(self, size: int) -> None:
        self._block_size_spin.setValue(size)

    def current_properties(self) -> dict:
        """Return the current property values as a dict."""
        return {
            "pen_color": self._pen_color_btn.color,
            "fill_color": self._fill_color_btn.color,
            "pen_width": self._width_spin.value(),
            "item_opacity": self._opacity_slider.value() / 100.0,
            "font_family": self._font_combo.currentFont().family(),
            "font_size": self._font_size_spin.value(),
        }

    # --- Slots ---

    def open_color_dialog(self, start: str) -> None:
        dlg = PenFillDialog(
            self._pen_color_btn.color,
            self._fill_color_btn.color,
            self._config.editor.recent_colors,
            start,
            self,
        )
        if dlg.exec():
            self.apply_dialog_colors(dlg.pen_color(), dlg.fill_color())

    def apply_dialog_colors(self, pen: QColor, fill: QColor) -> None:
        """Apply the dialog's colors; both together are one change."""
        changed: dict = {}
        if pen != self._pen_color_btn.color:
            changed["pen_color"] = pen
        if fill != self._fill_color_btn.color:
            changed["fill_color"] = fill
        if not changed:
            return
        for color in changed.values():
            if color.alpha() > 0:
                self._config.add_recent_color(color.name(QColor.NameFormat.HexArgb))
        self._recent_row.update_colors(self._config.editor.recent_colors)
        self._pen_color_btn.color = pen
        self._fill_color_btn.color = fill
        self.properties_changed.emit(changed)

    def _on_recent_color_picked(self, color: QColor) -> None:
        self._pen_color_btn.color = color
        self.properties_changed.emit({"pen_color": color})

    def _on_width_changed(self, value: int) -> None:
        self.properties_changed.emit({"pen_width": value})

    def _on_opacity_changed(self, value: int) -> None:
        self._opacity_label.setText(f"{value}%")
        self.properties_changed.emit({"item_opacity": value / 100.0})

    def _on_font_changed(self, font) -> None:
        self.properties_changed.emit({"font_family": font.family()})

    def _on_font_size_changed(self, value: int) -> None:
        self.properties_changed.emit({"font_size": value})

    def _on_block_size_changed(self, value: int) -> None:
        self.properties_changed.emit({"block_size": value})
