# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Process ▸ Palette Settings: change the colour palette of a map.

* :class:`CurveEditor` - the red, green and blue curves of the palette, with control points to drag
* :class:`PaletteBar` - the palette as a colour bar with the two values of the map's colour range
* :class:`MergePaletteDialog` - "Create new merged palette": two palettes side by side
* :class:`PaletteDialog` - the window: preview, brightness / contrast, curves, the palettes of the
  palette folder (the one source of colour maps, also File ▸ Settings ▸ Palette
  folder), a colour for one entry, continuous or discrete colours, Undo / Redo, Save palette
  (``*.lut`` in this program's format)

It is the only way to change the colours of a map (the windows have no colour box of their own).
"""

from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from . import colormaps, palettes, representation
from .colour_bar import colour_bar_unit
from .image_tools import ImagePreview, copy_colour_scale
from .palettes import AUTOMATIC, COLOURS, LAST, PROGRAM_FORMAT, ZERO, Palette, merge_palettes, read_palette
from .representation import ColourButton
from .spin_field import SpinArrows, spin_field  # noqa: F401 (SpinArrows: used by tests)

CURVE_COLOURS = {"red": QtGui.QColor(255, 50, 50), "green": QtGui.QColor(40, 220, 60), "blue": QtGui.QColor(70, 110, 255)}


# ------------------------------------------------------------------ small controls
def smooth_glyph() -> QtGui.QPixmap:
    """Beside Smooth: a red spline through three control points."""
    pixmap = QtGui.QPixmap(30, 16)
    pixmap.fill(QtCore.Qt.GlobalColor.transparent)
    painter = QtGui.QPainter(pixmap)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    path = QtGui.QPainterPath(QtCore.QPointF(3, 13))
    path.cubicTo(QtCore.QPointF(8, 1), QtCore.QPointF(22, 1), QtCore.QPointF(27, 13))
    painter.setPen(QtGui.QPen(QtGui.QColor(220, 30, 30), 1.8))
    painter.drawPath(path)
    painter.setPen(QtGui.QPen(QtGui.QColor(150, 20, 20), 1))
    painter.setBrush(QtGui.QColor("white"))
    for x, y in ((3, 13), (15, 4), (27, 13)):
        painter.drawRect(QtCore.QRectF(x - 2, y - 2, 4, 4))
    painter.end()
    return pixmap


def curve_ends_glyph(row_height: int) -> QtGui.QPixmap:
    """Beside Derivate's choices, one row each: a curve reaching its end with the slope of its end segment
    (Automatic) and one reaching it flat (Zero), in grey."""
    width = 30
    pixmap = QtGui.QPixmap(width, 2 * row_height)
    pixmap.fill(QtCore.Qt.GlobalColor.transparent)
    painter = QtGui.QPainter(pixmap)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    for k, flat in enumerate((False, True)):
        top, bottom = k * row_height + 3, (k + 1) * row_height - 3
        path = QtGui.QPainterPath(QtCore.QPointF(3, bottom))
        if flat:  # flat at both ends
            path.cubicTo(QtCore.QPointF(10, bottom), QtCore.QPointF(10, top), QtCore.QPointF(15, top))
            path.cubicTo(QtCore.QPointF(20, top), QtCore.QPointF(20, bottom), QtCore.QPointF(27, bottom))
        else:     # with the slope of the end segments
            path.cubicTo(QtCore.QPointF(7, top + 2), QtCore.QPointF(10, top), QtCore.QPointF(15, top))
            path.cubicTo(QtCore.QPointF(20, top), QtCore.QPointF(23, top + 2), QtCore.QPointF(27, bottom))
        painter.setPen(QtGui.QPen(QtGui.QColor(110, 110, 110), 1.6))
        painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.setPen(QtGui.QPen(QtGui.QColor(90, 90, 90), 1))
        painter.setBrush(QtGui.QColor(200, 200, 200))
        for x, y in ((3, bottom), (15, top), (27, bottom)):
            painter.drawRect(QtCore.QRectF(x - 1.5, y - 1.5, 3, 3))
    painter.end()
    return pixmap


# ------------------------------------------------------------------ curves
class CurveEditor(QtWidgets.QWidget):
    """The red, green and blue curves of a palette in a black frame (entries to the right, intensity
    upwards).  The control points of the selected colour can be dragged; a click
    elsewhere adds a point there, a right click on a point removes it (two stay at least)."""

    edit_started = QtCore.Signal()  # before a change made with the mouse (for Undo)
    changed = QtCore.Signal()       # a point moved, added or removed
    hovered = QtCore.Signal(str)    # "Entry 128: R 221, G 128, B 44"
    MARGIN = 6
    GRAB = 7  # pixels

    def __init__(self, parent=None):
        super().__init__(parent)
        self.palette = Palette()
        self.selected = "red"
        self._drag: int | None = None
        self._hover = ""  # the entry and colour under the mouse, written in the frame
        self.setMinimumSize(200, 200)
        self.setMouseTracking(True)
        self.setCursor(QtCore.Qt.CursorShape.CrossCursor)
        self.setToolTip("Drag the points of the selected colour; click to add a point, right-click a point "
                        "to remove it")

    def sizeHint(self) -> QtCore.QSize:  # noqa: N802 (Qt name)
        return QtCore.QSize(236, 256)

    def set_palette(self, palette: Palette) -> None:
        self.palette = palette
        self.update()

    def set_selected(self, colour: str) -> None:
        self.selected = colour
        self.update()

    def frame(self) -> QtCore.QRectF:
        m = self.MARGIN
        return QtCore.QRectF(m, m, self.width() - 2 * m, self.height() - 2 * m)

    def to_screen(self, x: float, v: float) -> QtCore.QPointF:
        f = self.frame()
        return QtCore.QPointF(f.left() + x / LAST * f.width(), f.bottom() - v / 255 * f.height())

    def from_screen(self, point: QtCore.QPointF) -> tuple[int, int]:
        f = self.frame()
        x = round((point.x() - f.left()) / max(f.width(), 1) * LAST)
        v = round((f.bottom() - point.y()) / max(f.height(), 1) * 255)
        return int(np.clip(x, 0, LAST)), int(np.clip(v, 0, 255))

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt name)
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QtGui.QColor(0, 0, 0))
        for colour in [c for c in COLOURS if c != self.selected] + [self.selected]:
            values = self.palette.channel(colour)
            path = QtGui.QPainterPath(self.to_screen(0, values[0]))
            for x in range(1, len(values)):
                path.lineTo(self.to_screen(x, values[x]))
            selected = colour == self.selected
            painter.setPen(QtGui.QPen(CURVE_COLOURS[colour], 2.0 if selected else 1.2))
            painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
            if selected:
                painter.setPen(QtGui.QPen(CURVE_COLOURS[colour], 1.5))
                painter.setBrush(QtGui.QColor(255, 255, 255))
                for x, v in self.palette.points[colour]:
                    painter.drawRect(QtCore.QRectF(self.to_screen(x, v) - QtCore.QPointF(3, 3), QtCore.QSizeF(6, 6)))
        if self._hover:
            font = painter.font()
            font.setPixelSize(10)
            painter.setFont(font)
            painter.setPen(QtGui.QColor(200, 200, 200))
            painter.drawText(self.frame().adjusted(4, 2, -4, -2),
                             QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignTop, self._hover)

    def _nearest(self, point: QtCore.QPointF) -> int | None:
        best, best_distance = None, float(self.GRAB)
        for k, (x, v) in enumerate(self.palette.points[self.selected]):
            p = self.to_screen(x, v)
            distance = math.hypot(p.x() - point.x(), p.y() - point.y())
            if distance <= best_distance:
                best, best_distance = k, distance
        return best

    def mousePressEvent(self, event) -> None:  # noqa: N802
        points = self.palette.points[self.selected]
        k = self._nearest(event.position())
        if event.button() == QtCore.Qt.MouseButton.RightButton:
            if k is not None and len(points) > 2:
                self.edit_started.emit()
                del self.palette.points[self.selected][k]
                self.changed.emit()
                self.update()
            return
        if event.button() != QtCore.Qt.MouseButton.LeftButton:
            return
        self.edit_started.emit()
        points = self.palette.points[self.selected]  # (Undo may have given the palette new lists)
        if k is None:  # a new point here (or the one at this entry moved here)
            x, v = self.from_screen(event.position())
            same = [i for i, p in enumerate(points) if p[0] == x]
            if same:
                k = same[0]
                points[k] = (x, v)
            else:
                points.append((x, v))
                points.sort()
                k = points.index((x, v))
            self.changed.emit()
            self.update()
        self._drag = k

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        x, v = self.from_screen(event.position())
        r, g, b = self.palette.table()[x]
        self._hover = f"Entry {x}: R {r}, G {g}, B {b}"
        self.hovered.emit(self._hover)
        if self._drag is None:
            self.update()
            return
        points = self.palette.points[self.selected]
        k = self._drag
        low = points[k - 1][0] + 1 if k > 0 else 0
        high = points[k + 1][0] - 1 if k < len(points) - 1 else LAST
        points[k] = (int(np.clip(x, low, high)), v)
        self.changed.emit()
        self.update()

    def mouseReleaseEvent(self, _event) -> None:  # noqa: N802
        self._drag = None

    def leaveEvent(self, _event) -> None:  # noqa: N802
        self._hover = ""
        self.hovered.emit("")
        self.update()


class PaletteBar(QtWidgets.QWidget):
    """The palette as a vertical colour bar (last entry at the top) with the two values of the map's
    colour range and ticks."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.table = Palette().table()
        self.low, self.high, self.unit = 0.0, 1.0, ""
        self.setMinimumSize(80, 200)

    def set_palette(self, table: np.ndarray, low: float, high: float, unit: str) -> None:
        self.table, self.low, self.high, self.unit = table, float(low), float(high), unit
        self.update()

    def texts(self) -> tuple[str, str]:
        factor, shown = colour_bar_unit(self.low, self.high, self.unit)
        return tuple(f"{value / factor:.4g} {shown}".strip() for value in (self.high, self.low))

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QtGui.QPainter(self)
        font = painter.font()
        font.setPixelSize(11)
        painter.setFont(font)
        bar = QtCore.QRectF(12, 18, 26, self.height() - 36)
        column = np.ascontiguousarray(np.repeat(self.table[::-1, None, :3], 2, axis=1)).astype(np.uint8)
        pixels = column.tobytes()  # kept alive until the QImage is copied
        image = QtGui.QImage(pixels, 2, len(self.table), 6, QtGui.QImage.Format.Format_RGB888).copy()
        painter.drawImage(bar, image)
        painter.setPen(QtGui.QPen(self.palette().color(QtGui.QPalette.ColorRole.WindowText), 1))
        painter.drawRect(bar)
        for k in range(6):  # ticks on the left
            y = bar.top() + bar.height() * k / 5
            painter.drawLine(QtCore.QPointF(bar.left() - 6, y), QtCore.QPointF(bar.left(), y))
        top, bottom = self.texts()
        painter.drawText(QtCore.QRectF(bar.left(), 0, self.width() - bar.left(), 16),
                         QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter, top)
        painter.drawText(QtCore.QRectF(bar.left(), self.height() - 16, self.width() - bar.left(), 16),
                         QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter, bottom)


class MergePaletteDialog(QtWidgets.QDialog):
    """Create new merged palette: one palette over the lower entries, another over the upper ones."""

    def __init__(self, names: list[str], load, current: str = "", parent=None):
        """``load(name)`` gives the palette of an entry of ``names``."""
        super().__init__(parent)
        self.setWindowTitle("Create new merged palette")
        self._load = load
        self.combo_first, self.combo_second = QtWidgets.QComboBox(), QtWidgets.QComboBox()
        for combo in (self.combo_first, self.combo_second):
            combo.addItems(names)
            combo.setMaxVisibleItems(20)
        if current in names:
            self.combo_first.setCurrentText(current)
        self.spin_at = QtWidgets.QSpinBox()
        self.spin_at.setRange(1, LAST - 1)
        self.spin_at.setValue(128)
        self.spin_at.setToolTip("The first palette over the entries 0 … this one, the second above")
        self.bar = QtWidgets.QLabel()
        self.bar.setFixedHeight(22)
        self.bar.setMinimumWidth(256)
        form = QtWidgets.QFormLayout()
        form.addRow("Lower entries:", self.combo_first)
        form.addRow("Upper entries:", self.combo_second)
        form.addRow("Join at entry:", self.spin_at)
        form.addRow("Result:", self.bar)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)
        for signal in (self.combo_first.currentTextChanged, self.combo_second.currentTextChanged,
                       self.spin_at.valueChanged):
            signal.connect(self._show)
        self._show()

    def merged(self) -> Palette:
        return merge_palettes(self._load(self.combo_first.currentText()), self._load(self.combo_second.currentText()),
                              self.spin_at.value())

    def _show(self, *_args) -> None:
        try:
            table = self.merged().table()
        except (OSError, ValueError):
            return
        row = np.ascontiguousarray(table[None, :, :3]).astype(np.uint8)
        pixels = row.tobytes()
        image = QtGui.QImage(pixels, len(table), 1, 3 * len(table), QtGui.QImage.Format.Format_RGB888).copy()
        self.bar.setPixmap(QtGui.QPixmap.fromImage(image.scaled(self.bar.minimumWidth(), self.bar.height())))


class PaletteList(QtWidgets.QListWidget):
    """The list of palettes.  Getting the keyboard focus makes no palette the current one: Qt makes the first entry
    current then (when none is), which would show that palette in place of the map's."""

    def focusInEvent(self, event):  # noqa: N802 (Qt name)
        if self.currentItem() is not None:
            super().focusInEvent(event)
            return
        blocked = self.blockSignals(True)
        try:
            super().focusInEvent(event)
            self.setCurrentItem(None)  # (the arrow keys still start from the first entry)
        finally:
            self.blockSignals(blocked)


MAP_ENTRY = "map"  # the kind of the list's entry of the map's own palette (not a file of the palette folder)


# ------------------------------------------------------------------ window
class PaletteDialog(QtWidgets.QDialog):
    """Palette settings: the map with the palette, its red, green and blue curves (drag their
    control points; Invert, Undo, Redo), Brightness and Contrast, Smooth curves (with their end slope:
    Automatic or Zero), the palettes of the palette folder (Selected Folder: the one folder of colour
    maps, the same as Settings ▸ Palette folder; two files with the same name are listed
    once), one entry in a colour of its own, Continuous or Discrete colours, *Save palette* (``*.lut``,
    this program's format, in the palette folder) and *Create new merged palette*.  OK gives the
    palette to the map (:meth:`chosen_colormap`).  It opens on the map's palette: its file chosen in the
    list, or — a palette of no file of the folder (edited and not saved, brought by a window or a session)
    — an entry of its own, first in the list."""

    def __init__(self, palette: Palette, data: np.ndarray | None = None, levels: tuple[float, float] = (0.0, 1.0),
                 quantity: tuple[str, str] = ("", ""), reverse: bool = False, parent=None,
                 store: QtCore.QSettings | None = None):
        """``store``: where the palette folder is saved when it is changed here (default: QSettings())."""
        super().__init__(parent)
        self.setWindowTitle("Palette settings")
        self.current = palette.copy()
        self.loaded = palette.copy()  # as chosen (to know whether it was changed)
        self.original = palette.copy()  # the map's palette (an entry of its own when no file of the folder is it)
        self.data = None if data is None else np.asarray(data, dtype=float)
        self.levels = tuple(float(v) for v in levels)
        self.unit = quantity[1]
        self.reverse = bool(reverse)
        self._store = store
        self._undo: list[Palette] = []
        self._redo: list[Palette] = []
        self._adjust_from: Palette | None = None  # what Brightness / Contrast act on
        self._busy = False
        self.folder = str(palettes.palette_folder())

        # the map and the brightness / contrast, colour, smooth controls (compact)
        self.preview = ImagePreview(256)
        self.spin_brightness = QtWidgets.QSpinBox()
        self.spin_brightness.setRange(-255, 255)
        self.slider_brightness = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.slider_brightness.setRange(-255, 255)
        self.spin_contrast = QtWidgets.QDoubleSpinBox()
        self.spin_contrast.setRange(0.1, 10.0)
        self.spin_contrast.setDecimals(2)
        self.spin_contrast.setSingleStep(0.05)
        self.spin_contrast.setValue(1.0)
        self.slider_contrast = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.slider_contrast.setRange(-100, 100)  # contrast = 10^(value / 100)
        for spin, tip in ((self.spin_brightness, "Added to the red, green and blue intensities (0 … 255)"),
                          (self.spin_contrast, "Spreads the intensities around the middle (1: unchanged)")):
            spin.setToolTip(tip)
        colours = QtWidgets.QGroupBox("Color Selection")
        colours_layout = QtWidgets.QVBoxLayout(colours)
        self.radio_colour = {}
        for colour in COLOURS:
            radio = QtWidgets.QRadioButton(colour.capitalize())
            radio.setToolTip(f"Edit the {colour} curve")
            self.radio_colour[colour] = radio
            colours_layout.addWidget(radio)
        self.radio_colour["red"].setChecked(True)
        self.check_smooth = QtWidgets.QCheckBox("Smooth")
        self.check_smooth.setToolTip("The selected curve drawn as a spline through its points, not straight lines")
        derivative = QtWidgets.QGroupBox("Derivate")
        derivative_layout = QtWidgets.QHBoxLayout(derivative)  # the choices, each with its curve end beside it
        self.radio_automatic = QtWidgets.QRadioButton("Automatic")
        self.radio_automatic.setToolTip("A smooth curve reaches its ends with the slope of its end segments")
        self.radio_zero = QtWidgets.QRadioButton("Zero")
        self.radio_zero.setToolTip("A smooth curve reaches its ends flat")
        choices = QtWidgets.QVBoxLayout()
        choices.setSpacing(0)
        choices.addWidget(self.radio_automatic)
        choices.addWidget(self.radio_zero)
        ends = QtWidgets.QLabel()
        ends.setPixmap(curve_ends_glyph(self.radio_zero.sizeHint().height()))
        ends.setToolTip("Automatic: the curve reaches its ends with the slope of its end segments; Zero: flat")
        derivative_layout.addLayout(choices)
        derivative_layout.addStretch(1)
        derivative_layout.addWidget(ends)
        self.group_derivative = derivative
        for group_layout in (colours_layout, derivative_layout):
            group_layout.setContentsMargins(6, 0, 4, 2)
            group_layout.setSpacing(0)

        # one narrow column, no gaps: label and field on a line, the slider right under it
        controls_panel = QtWidgets.QWidget()  # as narrow as its contents
        controls_panel.setSizePolicy(QtWidgets.QSizePolicy.Policy.Fixed, QtWidgets.QSizePolicy.Policy.Preferred)
        controls = QtWidgets.QVBoxLayout(controls_panel)
        controls.setContentsMargins(0, 0, 0, 0)
        controls.setSpacing(0)
        self.field_brightness = spin_field(self.spin_brightness, "10.00")  # the two fields equally wide
        self.field_contrast = spin_field(self.spin_contrast, "10.00")
        for label, field, slider in (("Brightness", self.field_brightness, self.slider_brightness),
                                     ("Contrast", self.field_contrast, self.slider_contrast)):
            row = QtWidgets.QHBoxLayout()
            row.setSpacing(4)
            row.addWidget(QtWidgets.QLabel(label))
            row.addStretch(1)
            row.addWidget(field)
            controls.addLayout(row)
            controls.addWidget(slider)
            controls.addSpacing(2)
        controls.addWidget(colours)
        smooth_row = QtWidgets.QHBoxLayout()
        smooth_row.setContentsMargins(6, 2, 4, 2)
        smooth_row.addWidget(self.check_smooth)
        smooth_row.addStretch(1)
        smooth_sign = QtWidgets.QLabel()
        smooth_sign.setPixmap(smooth_glyph())
        smooth_sign.setToolTip(self.check_smooth.toolTip())
        smooth_row.addWidget(smooth_sign)
        controls.addLayout(smooth_row)
        controls.addWidget(derivative)
        controls.addStretch(1)

        # the curves (the entry and colour under the mouse are written in their frame), Invert / Undo / Redo
        self.editor = CurveEditor()
        self.editor.set_palette(self.current)
        self.btn_invert = QtWidgets.QPushButton("Invert")
        self.btn_invert.setToolTip("The palette from the high end to the low end")
        self.btn_undo, self.btn_redo = QtWidgets.QPushButton("Undo"), QtWidgets.QPushButton("Redo")
        curve_buttons = QtWidgets.QHBoxLayout()
        curve_buttons.setSpacing(4)
        for button in (self.btn_invert, self.btn_undo, self.btn_redo):
            curve_buttons.addWidget(button)
        curves = QtWidgets.QVBoxLayout()
        curves.setSpacing(3)
        curves.addWidget(self.editor, 1)
        curves.addLayout(curve_buttons)

        # the colour bar, over the whole height of the window, Copy to Clipboard below it
        self.bar = PaletteBar()
        self.btn_copy = QtWidgets.QPushButton("Copy to\nClipboard")
        self.btn_copy.setToolTip("Copy the colour scale (the palette with its two values) as vector graphics, to "
                                 "edit in a presentation or drawing program")

        # the palettes (the arrow keys go through them), one entry in its own colour, continuous / discrete
        self.list_palettes = PaletteList()
        row_height = self.list_palettes.fontMetrics().height() + 2
        self._row_height = row_height
        self.list_palettes.setFixedSize(256, 4 * row_height + 6)
        self.list_palettes.setToolTip("The palettes of the palette folder (*.lut; the arrow keys go through them; "
                                      "two files with the same name: listed once, this program's rather than the "
                                      "classic one)")
        replace = QtWidgets.QGroupBox("Replace a palette position with other color")
        replace_layout = QtWidgets.QHBoxLayout(replace)
        replace_layout.setContentsMargins(8, 4, 8, 6)
        self.btn_particular = ColourButton(self.current.particular_colour, title="Colour of the palette position")
        self.spin_index = QtWidgets.QSpinBox()
        self.spin_index.setRange(0, LAST)
        self.spin_index.setToolTip("The palette entry (0: the lowest value of the map, 255: the highest)")
        self.check_active = QtWidgets.QCheckBox("Active")
        self.check_active.setToolTip("Show that entry in the chosen colour")
        self.field_index = spin_field(self.spin_index, "255")
        replace_layout.addWidget(self.btn_particular)
        replace_layout.addWidget(QtWidgets.QLabel("Color Index:"))
        replace_layout.addWidget(self.field_index)
        replace_layout.addWidget(self.check_active)
        replace_layout.addStretch(1)
        mode = QtWidgets.QGroupBox("Palette Mode")
        mode_layout = QtWidgets.QVBoxLayout(mode)
        mode_layout.setContentsMargins(8, 2, 8, 4)
        mode_layout.setSpacing(1)
        self.radio_continuous = QtWidgets.QRadioButton("Continuous")
        self.radio_continuous.setToolTip("Colours change gradually between the control points")
        self.radio_discrete = QtWidgets.QRadioButton("Discrete")
        self.radio_discrete.setToolTip("Bands: each control point's colour up to the next point")
        mode_layout.addWidget(self.radio_continuous)
        mode_layout.addWidget(self.radio_discrete)

        # folder, save, merge, OK / Cancel
        self.edit_folder = QtWidgets.QLineEdit(self.folder)
        self.edit_folder.setReadOnly(True)
        self.btn_folder = QtWidgets.QPushButton("...")
        self.btn_folder.setFixedWidth(30)
        self.btn_folder.setToolTip("Choose the palette folder (any folder of *.lut palettes): the one folder of "
                                   "colour maps of the program, as in File ▸ Settings")
        self.btn_save = QtWidgets.QToolButton()
        self.btn_save.setIcon(self.style().standardIcon(QtWidgets.QStyle.StandardPixmap.SP_DialogSaveButton))
        self.btn_save.setToolTip("Save the palette in the palette folder (*.lut, in this program's format)")
        self.btn_merge = QtWidgets.QPushButton("Create new merged palette")
        self.btn_merge.setToolTip("A new palette made of two palettes: one over the lower entries, one over the upper")
        self.btn_ok = QtWidgets.QPushButton("OK")
        self.btn_ok.setDefault(True)
        self.btn_cancel = QtWidgets.QPushButton("Cancel")

        grid = QtWidgets.QGridLayout(self)
        grid.setContentsMargins(8, 8, 8, 8)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(5)
        grid.addWidget(self.preview, 0, 0, QtCore.Qt.AlignmentFlag.AlignTop)
        grid.addWidget(controls_panel, 0, 1)
        grid.addLayout(curves, 0, 2)
        right = QtWidgets.QVBoxLayout()  # the colour bar over the whole height, Copy to Clipboard below it
        right.setSpacing(4)
        right.addWidget(self.bar, 1)
        right.addWidget(self.btn_copy)
        grid.addLayout(right, 0, 3, 4, 1)
        grid.addWidget(self.list_palettes, 1, 0, QtCore.Qt.AlignmentFlag.AlignTop)
        middle = QtWidgets.QHBoxLayout()
        middle.setSpacing(6)
        for group in (replace, mode):  # at their own height, at the top of the row
            group.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Maximum)
        middle.addWidget(replace, 1, QtCore.Qt.AlignmentFlag.AlignTop)
        middle.addWidget(mode, 0, QtCore.Qt.AlignmentFlag.AlignTop)
        grid.addLayout(middle, 1, 1, 1, 2)
        folder_row = QtWidgets.QHBoxLayout()
        folder_row.setSpacing(6)
        folder_row.addWidget(QtWidgets.QLabel("Selected Folder:"))
        folder_row.addWidget(self.edit_folder, 1)
        folder_row.addWidget(self.btn_folder)
        grid.addLayout(folder_row, 2, 0, 1, 3)
        bottom = QtWidgets.QHBoxLayout()
        bottom.setSpacing(6)
        bottom.addWidget(QtWidgets.QLabel("Save palette:"))
        bottom.addWidget(self.btn_save)
        bottom.addSpacing(12)
        bottom.addWidget(self.btn_merge)
        bottom.addStretch(1)
        bottom.addWidget(self.btn_ok)
        bottom.addWidget(self.btn_cancel)
        grid.addLayout(bottom, 3, 0, 1, 3)
        grid.setColumnStretch(2, 1)
        grid.setRowStretch(0, 1)

        # connections
        self.spin_brightness.valueChanged.connect(self._brightness_from_spin)
        self.slider_brightness.valueChanged.connect(self.spin_brightness.setValue)
        self.spin_contrast.valueChanged.connect(self._contrast_from_spin)
        self.slider_contrast.valueChanged.connect(lambda v: self.spin_contrast.setValue(10 ** (v / 100)))
        for colour, radio in self.radio_colour.items():
            radio.toggled.connect(lambda on, c=colour: on and self._select_colour(c))
        self.check_smooth.toggled.connect(self._set_smooth)
        self.radio_zero.toggled.connect(self._set_derivative)
        self.editor.edit_started.connect(self._begin_edit)
        self.editor.changed.connect(self._refresh)
        self.btn_invert.clicked.connect(self.invert)
        self.btn_undo.clicked.connect(self.undo)
        self.btn_redo.clicked.connect(self.redo)
        self.btn_copy.clicked.connect(self.copy_scale)
        # the palette shown as soon as it is the current one: a click, or the arrow keys (Page Up/Down, Home…)
        self.list_palettes.currentItemChanged.connect(lambda item, _previous: item is not None and self._load_item(item))
        self.list_palettes.itemActivated.connect(self._load_item)  # Enter, double-click: back to the file's palette
        self.btn_particular.colour_changed.connect(lambda c: self._set_particular(colour=c))
        self.spin_index.valueChanged.connect(lambda i: self._set_particular(index=i))
        self.check_active.toggled.connect(lambda on: self._set_particular(active=on))
        self.radio_discrete.toggled.connect(self._set_discrete)
        self.btn_folder.clicked.connect(self.choose_folder)
        self.btn_save.clicked.connect(self.save_palette)
        self.btn_merge.clicked.connect(self.merge_palettes)
        self.btn_ok.clicked.connect(self.accept)
        self.btn_cancel.clicked.connect(self.reject)

        self.refresh_list(select=str(self.loaded.path) if self.loaded.path else None, map_entry=True)
        self._show_settings()
        self._refresh()
        self.resize(self.sizeHint())  # compact
        self.list_palettes.setFocus()  # the arrow keys go through the palettes at once

    # ----------------------------------------------------------- state
    def palette(self) -> Palette:
        """The palette as it is now (brightness and contrast included)."""
        return self.current.copy()

    def modified(self) -> bool:
        return not self.current.same_colours(self.loaded)

    def chosen_colormap(self) -> str:
        """Offer the palette in the "Colours" boxes and return its name: the palette chosen as it is, or
        "<name> (edited)" when it was changed (a built-in map keeps its name if unchanged)."""
        if not self.modified():
            if self.loaded.path is None and self.loaded.name in colormaps.builtin_names():
                return self.loaded.name
            return colormaps.register_palette(self.loaded)
        edited = self.current.copy()
        base = re.sub(r" \(edited\)$", "", self.loaded.name)
        edited.name = f"{base} (edited)"
        edited.path, edited.file_format = None, ""
        return colormaps.register_palette(edited)

    def _set_current(self, palette: Palette, record: bool = True, loaded: bool = False) -> None:
        """Show ``palette`` (``record``: undoable; ``loaded``: as the palette chosen)."""
        if record:
            self._begin_edit()
        self.current = palette.copy()
        if loaded:
            self.loaded = palette.copy()
        self.editor.set_palette(self.current)
        self._show_settings()
        self._refresh()

    def _begin_edit(self) -> None:
        """Before a change: the brightness / contrast become part of the palette; Undo can come back."""
        self._end_adjust()
        self._undo.append(self.current.copy())
        self._redo.clear()

    def _end_adjust(self) -> None:
        if self._adjust_from is not None:
            self._adjust_from = None
            self._busy = True
            for widget, value in ((self.spin_brightness, 0), (self.slider_brightness, 0),
                                  (self.spin_contrast, 1.0), (self.slider_contrast, 0)):
                widget.setValue(value)
            self._busy = False

    def _show_settings(self) -> None:
        """The controls as the palette and the selected colour say."""
        self._busy = True
        colour = self.editor.selected
        self.check_smooth.setChecked(self.current.smooth[colour])
        (self.radio_zero if self.current.derivative[colour] == ZERO else self.radio_automatic).setChecked(True)
        self.group_derivative.setEnabled(self.current.smooth[colour])
        self.btn_particular.set_colour(self.current.particular_colour)
        self.spin_index.setValue(self.current.particular_index)
        self.check_active.setChecked(self.current.particular_active)
        (self.radio_discrete if self.current.discrete else self.radio_continuous).setChecked(True)
        self._busy = False

    def _refresh(self) -> None:
        table = self.current.table()
        shown = table[::-1] if self.reverse else table  # as the map shows it (Reverse)
        if self.data is not None:
            self.preview.set_data(self.data, shown, levels=self.levels)
        self.bar.set_palette(shown, self.levels[0], self.levels[1], self.unit)
        self.editor.update()
        self.btn_undo.setEnabled(bool(self._undo))
        self.btn_redo.setEnabled(bool(self._redo))

    # ------------------------------------------------- the controls
    def _brightness_from_spin(self, value: int) -> None:
        if not self._busy:
            self.slider_brightness.blockSignals(True)
            self.slider_brightness.setValue(value)
            self.slider_brightness.blockSignals(False)
            self._adjust()

    def _contrast_from_spin(self, value: float) -> None:
        if not self._busy:
            self.slider_contrast.blockSignals(True)
            self.slider_contrast.setValue(round(100 * math.log10(max(value, 0.1))))
            self.slider_contrast.blockSignals(False)
            self._adjust()

    def _adjust(self) -> None:
        """Brightness / Contrast: on the palette as it was before they were first changed."""
        if self._adjust_from is None:
            self._undo.append(self.current.copy())
            self._redo.clear()
            self._adjust_from = self.current.copy()
        adjusted = self._adjust_from.adjusted(self.spin_brightness.value(), self.spin_contrast.value())
        self.current.points = adjusted.points
        self._refresh()

    def _select_colour(self, colour: str) -> None:
        self.editor.set_selected(colour)
        self._show_settings()

    def _set_smooth(self, on: bool) -> None:
        if self._busy:
            return
        self._begin_edit()
        self.current.smooth[self.editor.selected] = on
        self.group_derivative.setEnabled(on)
        self._refresh()

    def _set_derivative(self, *_args) -> None:
        if self._busy:
            return
        self._begin_edit()
        self.current.derivative[self.editor.selected] = ZERO if self.radio_zero.isChecked() else AUTOMATIC
        self._refresh()

    def _set_particular(self, colour=None, index=None, active=None) -> None:
        if self._busy:
            return
        self._begin_edit()
        if colour is not None:
            self.current.particular_colour = tuple(colour)
        if index is not None:
            self.current.particular_index = int(index)
        if active is not None:
            self.current.particular_active = bool(active)
        self._refresh()

    def _set_discrete(self, on: bool) -> None:
        if self._busy:
            return
        self._begin_edit()
        self.current.discrete = on
        self._refresh()

    def invert(self) -> None:
        self._begin_edit()
        self._set_current(self.current.inverted(), record=False)

    def undo(self) -> None:
        if self._undo:
            self._end_adjust()
            self._redo.append(self.current.copy())
            self._set_current(self._undo.pop(), record=False)

    def redo(self) -> None:
        if self._redo:
            self._end_adjust()
            self._undo.append(self.current.copy())
            self._set_current(self._redo.pop(), record=False)

    # ---------------------------------------------------- the palettes
    def refresh_list(self, select: str | None = None, map_entry: bool = False) -> None:
        """The palette files of the palette folder (one entry per name: this program's file rather than
        a classic one) — first, when the map's palette is none of them (edited and not saved, brought by a
        window or a session, of another folder), an entry of its own —; ``select`` (a file) being the
        current one, else with ``map_entry`` the map's own entry — without loading anything."""
        self.list_palettes.blockSignals(True)
        try:
            self.list_palettes.clear()
            entries = palettes.palette_files(self.folder)
            current = None
            own = self.original.path
            if own is None or all(Path(own) != entry.path for entry in entries):
                item = QtWidgets.QListWidgetItem(self.original.name)
                item.setData(QtCore.Qt.ItemDataRole.UserRole, (MAP_ENTRY, ""))
                item.setSizeHint(QtCore.QSize(0, self._row_height))
                font = item.font()
                font.setItalic(True)
                item.setFont(font)
                item.setToolTip("The palette of this map — no file of the palette folder (edited and not saved, "
                                "brought by a copied window or a session, or of another folder)")
                self.list_palettes.addItem(item)
                if map_entry:
                    current = item
            for entry in entries:
                item = QtWidgets.QListWidgetItem(entry.path.name)
                item.setData(QtCore.Qt.ItemDataRole.UserRole, ("file", str(entry.path)))
                item.setSizeHint(QtCore.QSize(0, self._row_height))  # compact rows
                kind = "this program's palette" if entry.file_format == PROGRAM_FORMAT else "classic palette"
                item.setToolTip(f"{entry.path}\n({kind})")
                self.list_palettes.addItem(item)
                if select is not None and Path(select) == entry.path:
                    current = item
            if current is not None:
                self.list_palettes.setCurrentItem(current)
                self.list_palettes.scrollToItem(current)
        finally:
            self.list_palettes.blockSignals(False)

    def palette_names(self) -> list[str]:
        return [self.list_palettes.item(k).text() for k in range(self.list_palettes.count())]

    def load_palette(self, text: str) -> Palette:
        """The palette of an entry of the list (by its text): its file, or the map's own palette."""
        for k in range(self.list_palettes.count()):
            item = self.list_palettes.item(k)
            if item.text() == text:
                kind, path = item.data(QtCore.Qt.ItemDataRole.UserRole)
                return self.original.copy() if kind == MAP_ENTRY else read_palette(path)
        raise ValueError(f"No palette {text!r}")

    def _load_item(self, item: QtWidgets.QListWidgetItem) -> None:
        try:
            palette = self.load_palette(item.text())
        except (OSError, ValueError) as error:
            QtWidgets.QMessageBox.warning(self, "Palette settings", str(error))
            return
        self._set_current(palette, loaded=True)

    def choose_folder(self) -> None:
        start = self.folder if Path(self.folder).is_dir() else str(palettes.DEFAULT_FOLDER)
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Palette folder (*.lut)", start)
        if folder:
            self.set_folder(folder)

    def set_folder(self, folder: str) -> None:
        """Another palette folder: for the whole program (Settings ▸ Palette folder too)."""
        representation.set_palette_folder(str(folder), self._store)
        self.folder = str(palettes.palette_folder())
        self.edit_folder.setText(self.folder)
        self.refresh_list(select=str(self.current.path) if self.current.path else None,
                          map_entry=self.current.same_colours(self.original))

    def save_palette(self) -> None:
        name = re.sub(r'[\\/:*?"<>|]', "_", re.sub(r" \(edited\)$", "", self.current.name)) or "Palette"
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save palette", str(Path(self.folder) / f"{name}.lut"),
                                                        "Palettes (*.lut)")
        if path:
            self.save_to(path)

    def save_to(self, path: str | Path) -> Path:
        """Save the palette (this program's format); it becomes the palette chosen, offered everywhere."""
        palette = self.current.copy()
        path = palettes.write_palette(Path(path).with_suffix(".lut"), palette)
        colormaps.register_palette(palette)
        self.current, self.loaded = palette.copy(), palette.copy()
        self.editor.set_palette(self.current)
        self.refresh_list(select=str(path))
        return path

    def merge_palettes(self) -> None:
        dialog = MergePaletteDialog(self.palette_names(), self.load_palette, parent=self)
        try:
            if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
                self._set_current(dialog.merged(), loaded=True)
        finally:
            dialog.deleteLater()

    def copy_scale(self) -> str:
        """Copy to Clipboard: the colour scale as vector graphics (shapes and text to edit in a
        presentation or drawing program); returns the format used."""
        table = self.current.table()
        return copy_colour_scale(table[::-1] if self.reverse else table, self.levels[0], self.levels[1], self.unit, self)
