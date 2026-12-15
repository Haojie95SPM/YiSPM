# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Image tool bar ▸ Remove Lines, Correlation, Roughness Analysis, Flooding and Image to curve.

* :class:`RemoveLinesDialog` - lines (rows) chosen with the vertical slider, the columns with the range bar on
  top (also with the arrow keys: Up / Down the lines, Left / Right a handle of the bar), previewed removed as they
  are chosen; Set Zero / Average; Apply (keeps the preview), Undo last, Redo next; OK (the image) or Create window
  (a new one)
* :class:`AutoRemoveLinesDialog` - the line jumps found automatically (width, threshold, whole lines or parts of them,
  up / down), tinted on the image and removed (Set Zero / Average) as Remove Lines does; the graph of each line's
  deviation, the list of the jumps (untick one to keep it); OK (the image) or Create window (a new one)
* :class:`CorrelationDialog`, :func:`correlation_dataset` - autocorrelation / cross-correlation settings and
  the result as an image of the shifts
* :class:`RoughnessDialog` - the roughness numbers and the height histogram
* :class:`FloodingDialog` - holes / hills / intervals of heights: their number, areas, volumes, perimeters,
  histograms, fractal analysis, centre map
* :func:`image_to_curves` - the lines of an image as curves

The computations are in :mod:`yispm.processing.analysis` and :func:`~yispm.processing.remove_lines`.
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import Axis, Channel, ImageData, SpectrumData
from ..core.units import format_quantity, parse_unit, prefixed_unit
from ..processing import REMOVE_LINES, REMOVE_STYLES, analysis, geometry, line_jumps, remove_lines
from . import clipboard, colormaps, language, representation
from . import graph_colours
from .colour_bar import set_axis_label
from .curve_tools import _unit_choices
from .data_windows import style_plot
from .image_tools import ImagePreview
from .tool_help import HELP_TIP, show_tool_help


def _pixel(window) -> tuple[float, float]:
    """(size along Y, size along X) of a pixel of an image window (scans: lengths; else 1 pixel / axis steps)."""
    ds: ImageData = window.dataset
    rows, cols = ds.shape
    if ds.axes:
        return tuple(abs(float(np.diff(axis.values[:2])[0])) if len(axis.values) > 1 else 1.0
                     for axis in (ds.axes[1], ds.axes[0]))
    if ds.x_size > 0 and ds.y_size > 0:
        return ds.y_size / rows, ds.x_size / cols
    return 1.0, 1.0


def _length_unit(window) -> str:
    ds: ImageData = window.dataset
    return ds.axes[0].unit if ds.axes else window.frame()[1]


def area_text(value: float, unit: str, digits: int = 5) -> str:
    """An area in a readable unit: nm², µm² (lengths in m), else "value unit²"."""
    if not math.isfinite(value):
        return "—"
    if unit == "m":
        for factor, name in ((1e-18, "nm²"), (1e-12, "µm²"), (1e-6, "mm²")):
            if value < factor * 1e6 or name == "mm²":
                return f"{value / factor:.{digits}g} {name}"
    return f"{value:.{digits}g} {unit}²".strip()


# ===================================================================== remove lines
class RangeSlider(QtWidgets.QWidget):
    """A bar with two handles: the columns ``low`` … ``high`` − 1 (Remove Lines' horizontal range).  The handle
    clicked or dragged last is the :attr:`active` one (highlighted): :meth:`nudge` moves it (the Left / Right keys)."""

    changed = QtCore.Signal(int, int)

    HANDLE = 7

    def __init__(self, maximum: int, parent=None):
        super().__init__(parent)
        self.maximum = max(1, int(maximum))
        self._low, self._high = 0, self.maximum
        self._drag: str | None = None
        self.active = "low"  # (the handle the Left / Right keys move: "low" or "high")
        self.setMinimumHeight(26)
        self.setMinimumWidth(120)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.ClickFocus)  # (clicked: the arrow keys act on the lines and handle)
        self.setToolTip("Drag the two handles: the columns of the lines to remove.  The Left / Right keys move the "
                        "handle clicked last (highlighted) one column, Shift + Left / Right ten")

    def values(self) -> tuple[int, int]:
        return self._low, self._high

    def set_values(self, low: int, high: int) -> None:
        low = int(min(max(low, 0), self.maximum - 1))
        high = int(min(max(high, low + 1), self.maximum))
        if (low, high) != (self._low, self._high):
            self._low, self._high = low, high
            self.update()
            self.changed.emit(low, high)

    def set_active(self, handle: str) -> None:
        """The handle the Left / Right keys move: "low" (left) or "high" (right)."""
        if handle != self.active:
            self.active = handle
            self.update()

    def nudge(self, step: int) -> None:
        """The active handle ``step`` columns to the right (negative: to the left); the other one stays (the left
        handle stops a column before the right one, and the other way round)."""
        if self.active == "low":
            self.set_values(min(max(self._low + step, 0), self._high - 1), self._high)
        else:
            self.set_values(self._low, min(max(self._high + step, self._low + 1), self.maximum))

    def _x(self, value: float) -> float:
        span = self.width() - 2 * self.HANDLE
        return self.HANDLE + value / self.maximum * span

    def _value(self, x: float) -> int:
        span = max(1, self.width() - 2 * self.HANDLE)
        return int(round((x - self.HANDLE) / span * self.maximum))

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt name)
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        groove = QtCore.QRectF(self.HANDLE, self.height() / 2 - 4, self.width() - 2 * self.HANDLE, 8)
        painter.fillRect(groove, QtGui.QColor(200, 205, 215))
        chosen = QtCore.QRectF(self._x(self._low), groove.top(), self._x(self._high) - self._x(self._low), 8)
        painter.fillRect(chosen, QtGui.QColor(15, 40, 110))
        for handle, value in (("low", self._low), ("high", self._high)):
            if handle == self.active:  # (the one the Left / Right keys move: as before, outlined)
                painter.setPen(QtGui.QPen(QtGui.QColor(10, 40, 110), 2))
                painter.setBrush(QtGui.QColor(30, 120, 220))
            else:
                painter.setPen(QtGui.QPen(QtGui.QColor(110, 140, 190), 1))
                painter.setBrush(QtGui.QColor(160, 190, 230))
            x = self._x(value)
            painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x - 5, 2), QtCore.QPointF(x + 5, 2),
                                                 QtCore.QPointF(x + 5, self.height() - 9),
                                                 QtCore.QPointF(x, self.height() - 3),
                                                 QtCore.QPointF(x - 5, self.height() - 9)]))

    def mousePressEvent(self, event) -> None:  # noqa: N802
        x = event.position().x()
        self._drag = "low" if abs(x - self._x(self._low)) <= abs(x - self._x(self._high)) else "high"
        self.set_active(self._drag)
        self.mouseMoveEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag is None:
            return
        value = self._value(event.position().x())
        if self._drag == "low":
            self.set_values(min(value, self._high - 1), self._high)
        else:
            self.set_values(self._low, max(value, self._low + 1))

    def mouseReleaseEvent(self, _event) -> None:  # noqa: N802
        self._drag = None


def _in_number_field(widget) -> bool:
    """A number field (a spin box) or its text: it keeps the arrow keys for itself."""
    return widget is not None and (isinstance(widget, QtWidgets.QAbstractSpinBox)
                                   or isinstance(widget.parentWidget(), QtWidgets.QAbstractSpinBox))


class _LinePreview(ImagePreview):
    """The image of Remove Lines: a click chooses the first line to remove.  The lines chosen are see-through (user's
    wish: the line removed is the one meant, not its neighbour): a light tint over them, nothing opaque on them —
    beside the image, left and right, an arrow points at them, with a bar as tall as they are; when they do not go
    from edge to edge, short ticks above and below mark where they begin and end.  All in :attr:`mark`, a colour
    that stands out on the image's palette (user's wish: :func:`.colormaps.mark_colour`)."""

    row_clicked = QtCore.Signal(int)

    MARGIN = 10  # (room beside the image, left and right, for the arrows)
    TINT = 110  # (the opacity of the tint, of 255: under half — the lines show through)
    ARROW = 5  # (half the height of an arrow)
    TICK = 4  # (the length of a tick, above and below the lines)

    def __init__(self, size: int = 260, parent=None):
        super().__init__(size, parent)
        self.side_margin = self.MARGIN
        self.setFixedSize(size + 2 * self.MARGIN, size)  # (the image as large as before, the arrows beside it)
        self.show_regions = False  # (drawn here, see-through)
        self.mark = QtGui.QColor(255, 0, 220)  # (the colour of the tint, arrows, bars and ticks)

    def set_mark_colour(self, rgb) -> None:
        self.mark = QtGui.QColor(*rgb[:3])
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt name)
        super().paintEvent(event)
        if not self._shape[0] or not self._shape[1]:
            return
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        frame = self._frame()
        for region in self.regions:
            band = self._rect(region)
            middle = band.center().y()
            if band.height() < 1:  # (more lines than the picture's pixels: at least one pixel, to be seen)
                band = QtCore.QRectF(band.left(), middle - 0.5, band.width(), 1.0)
            tint = QtGui.QColor(self.mark)
            tint.setAlpha(self.TINT)
            painter.fillRect(band, tint)
            mark = self.mark
            for col, x in ((region[2], band.left()), (region[3], band.right())):
                if 0 < col < self._shape[1]:  # (an end inside the image: ticks above and below it, not on the lines)
                    for y0, y1 in ((band.top() - self.TICK, band.top()), (band.bottom(), band.bottom() + self.TICK)):
                        painter.fillRect(QtCore.QRectF(x - 1, y0, 2, y1 - y0), mark)
            painter.setPen(QtGui.QPen(mark.darker(250), 1))  # (a dark outline: the arrows seen on the light grey too)
            painter.setBrush(mark)
            for edge, side in ((frame.left(), -1), (frame.right(), 1)):  # (outside the image: -1 left, 1 right)
                # a bar as tall as the lines chosen, just off the image, and an arrow pointing at their middle
                painter.fillRect(QtCore.QRectF(edge + side * 3 - 1, band.top(), 2, band.height()), mark)
                tip, base = edge + side * 4, edge + side * (self.MARGIN - 0.5)
                painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(tip, middle),
                                                     QtCore.QPointF(base, middle - self.ARROW),
                                                     QtCore.QPointF(base, middle + self.ARROW)]))
        painter.end()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        row, _col = self._pixel(event.position())
        rows = self._shape[0]
        if rows and event.button() == QtCore.Qt.MouseButton.LeftButton:
            self.row_clicked.emit(int(min(max(math.floor(row), 0), rows - 1)))

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if event.buttons() & QtCore.Qt.MouseButton.LeftButton:
            self.mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        pass


class RemoveLinesDialog(QtWidgets.QDialog):
    """Remove Lines: the vertical slider (or a click on the image) chooses the first line, *Number of Lines* how
    many; the bar on top (two handles; ``|<`` / ``>|``: to the left / right edge) the columns.  The lines chosen are
    tinted, see-through, with arrows beside the image, in a colour that stands out on its palette
    (:class:`_LinePreview`).  The keyboard (user's wish): Up / Down move the lines up / down, as a block; Left / Right move
    the handle of the bar clicked last (highlighted; ``|<`` / ``>|`` choose theirs) left / right — one line or column
    at a time, ten with Shift; in a number field its own arrows stay.  *Removing style*: Set Zero (the zero of the
    values shown) or Average (the lines above and below, interpolated).

    The picture previews the removal as the lines are chosen (user's wish): the tinted lines are shown already
    repaired — a spike line vanishes when the lines chosen are on it — but only *Apply* keeps it (and others can be
    chosen); *Undo last* / *Redo next*.  OK puts the removals applied on the image (Ctrl+Z undoes), *Create window*
    opens the result in a new window; the preview, not applied, is left out of both."""

    PREVIEW = 330
    # The arrow keys: (what they move, the direction) — lines: down the image; columns: to the right
    ARROWS = {QtCore.Qt.Key.Key_Up: ("lines", -1), QtCore.Qt.Key.Key_Down: ("lines", 1),
              QtCore.Qt.Key.Key_Left: ("columns", -1), QtCore.Qt.Key.Key_Right: ("columns", 1)}
    FAST = 10  # (with Shift: lines or columns at a time)

    def __init__(self, data: np.ndarray, colormap: str, reverse: bool = False, zero: float = 0.0, parent=None,
                 title: str = "Remove Lines"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.original = np.asarray(data, dtype=float)
        self.zero = float(zero)
        self.removals: list[list] = []
        self.undone: list[list] = []
        self._applied = self.original.copy()  # (the image with the removals applied: the preview's starting point)
        self.create_window = False
        self.lut = colormaps.lookup_table(colormap, reverse=reverse)
        rows, cols = self.original.shape
        self.levels = analysis_levels(self.original)
        self.range = RangeSlider(cols)
        self.btn_start, self.btn_end = QtWidgets.QPushButton("|<"), QtWidgets.QPushButton(">|")
        for button, tip in ((self.btn_start, "From the left edge (then the Left / Right keys move the left handle)"),
                            (self.btn_end, "To the right edge (then the Left / Right keys move the right handle)")):
            button.setFixedWidth(28)
            button.setToolTip(tip)
        self.spin_cols, self.spin_first_col = QtWidgets.QSpinBox(), QtWidgets.QSpinBox()
        self.spin_lines, self.spin_first_line = QtWidgets.QSpinBox(), QtWidgets.QSpinBox()
        self.spin_cols.setRange(1, cols)
        self.spin_cols.setValue(cols)
        self.spin_first_col.setRange(0, cols - 1)
        self.spin_lines.setRange(1, rows)
        self.spin_first_line.setRange(0, rows - 1)
        self.slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Vertical)
        self.slider.setRange(0, rows - 1)
        self.slider.setInvertedAppearance(True)  # line 0 (the top) at the top...
        self.slider.setInvertedControls(True)    # ...and the Up / Down keys and the wheel move the line up / down
        self.slider.setToolTip("The first line to remove (also: click the image).  The Up / Down keys move the lines "
                               "one line, Shift + Up / Down ten")
        self.preview = _LinePreview(self.PREVIEW)
        self.preview.set_mark_colour(colormaps.mark_colour(self.lut, self.original, self.levels))
        style = QtWidgets.QGroupBox("Removing style")
        style_layout = QtWidgets.QVBoxLayout(style)
        self.style_radios = {}
        for key, text in REMOVE_STYLES.items():
            radio = QtWidgets.QRadioButton(text)
            radio.setToolTip("The lines take the value 0 of the image shown" if key == "zero"
                             else "The lines take the values of the lines above and below (interpolated)")
            style_layout.addWidget(radio)
            self.style_radios[key] = radio
        self.style_radios["average"].setChecked(True)
        self.btn_apply = QtWidgets.QPushButton("Apply")
        self.btn_apply.setToolTip("Keep the removal previewed on the tinted lines; then other lines can be chosen")
        self.btn_undo, self.btn_redo = QtWidgets.QPushButton("Undo last"), QtWidgets.QPushButton("Redo next")
        self.label_state = QtWidgets.QLabel()  # (what is applied, what only previewed)
        self.label_state.setWordWrap(True)
        self.label_state.setStyleSheet("color: #555;")
        buttons = QtWidgets.QHBoxLayout()
        self.btn_create = QtWidgets.QPushButton("Create window")
        self.btn_create.setToolTip("The image with the removals applied in a new window (Apply first)")
        self.btn_ok, self.btn_cancel = QtWidgets.QPushButton("OK"), QtWidgets.QPushButton("Cancel")
        self.btn_ok.setToolTip("Put the removals applied on the image (Ctrl+Z undoes); the preview, not applied, is "
                               "left out")
        buttons.addStretch(1)
        for button in (self.btn_create, self.btn_ok, self.btn_cancel):
            buttons.addWidget(button)
        form = QtWidgets.QFormLayout()
        form.addRow("Number of Columns:", self.spin_cols)
        form.addRow("First Column:", self.spin_first_col)
        form.addRow(QtWidgets.QLabel(" "))
        form.addRow("Number of Lines:", self.spin_lines)
        form.addRow("First Line:", self.spin_first_line)
        left = QtWidgets.QVBoxLayout()
        left.addStretch(1)
        left.addLayout(form)
        left.addWidget(style)
        left.addWidget(self.btn_apply)
        undo_row = QtWidgets.QHBoxLayout()
        undo_row.addWidget(self.btn_undo)
        undo_row.addWidget(self.btn_redo)
        left.addLayout(undo_row)
        left.addWidget(self.label_state)
        left.addStretch(2)
        top = QtWidgets.QHBoxLayout()
        top.addWidget(self.range, 1)
        top_buttons = QtWidgets.QHBoxLayout()
        top_buttons.addWidget(self.btn_start)
        top_buttons.addWidget(self.btn_end)
        top_buttons.addStretch(1)
        right = QtWidgets.QGridLayout()
        right.addLayout(top, 0, 1)
        right.addLayout(top_buttons, 1, 1)
        right.addWidget(self.slider, 2, 0)
        right.addWidget(self.preview, 2, 1)
        body = QtWidgets.QHBoxLayout()
        body.addLayout(left)
        body.addLayout(right, 1)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(body, 1)
        layout.addLayout(buttons)
        self._busy = False
        self.range.changed.connect(self._from_range)
        self.btn_start.clicked.connect(lambda: (self.range.set_active("low"),
                                                self.range.set_values(0, self.range.values()[1])))
        self.btn_end.clicked.connect(lambda: (self.range.set_active("high"),
                                              self.range.set_values(self.range.values()[0], cols)))
        for spin in (self.spin_cols, self.spin_first_col, self.spin_lines, self.spin_first_line):
            spin.valueChanged.connect(self._from_fields)
        for radio in self.style_radios.values():  # (the other style: previewed at once)
            radio.toggled.connect(lambda checked: checked and self._update())
        self.slider.valueChanged.connect(self.spin_first_line.setValue)
        self.preview.row_clicked.connect(self.spin_first_line.setValue)
        self.preview.row_clicked.connect(lambda _row: self.slider.setFocus())  # (then the arrow keys move the line)
        self.btn_apply.clicked.connect(self.apply)
        self.btn_undo.clicked.connect(self.undo)
        self.btn_redo.clicked.connect(self.redo)
        self.btn_create.clicked.connect(self._create)
        self.btn_ok.clicked.connect(self.accept)
        self.btn_cancel.clicked.connect(self.reject)
        for widget in self.findChildren(QtWidgets.QWidget):  # (the arrow keys, wherever the focus — but in a number
            if not _in_number_field(widget):                   # field: its own)
                widget.installEventFilter(self)
        self.slider.setFocus()  # (the arrow keys move the lines at once)
        self._update()

    # -- the keyboard ---------------------------------------------------------------
    def eventFilter(self, watched, event) -> bool:  # noqa: N802 (Qt name)
        if event.type() == QtCore.QEvent.Type.KeyPress and self.arrow_key(event):
            return True
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt name)
        # (a key a number field let through, e.g. Left at the start of its text: not for the lines)
        if _in_number_field(QtWidgets.QApplication.focusWidget()) or not self.arrow_key(event):
            super().keyPressEvent(event)

    def arrow_key(self, event: QtGui.QKeyEvent) -> bool:
        """Up / Down: the lines up / down; Left / Right: the active handle of the bar left / right — one at a time,
        :attr:`FAST` with Shift.  False: not one of these keys."""
        move = self.ARROWS.get(event.key())
        modifiers = event.modifiers() & ~QtCore.Qt.KeyboardModifier.KeypadModifier
        if move is None or modifiers not in (QtCore.Qt.KeyboardModifier.NoModifier,
                                             QtCore.Qt.KeyboardModifier.ShiftModifier):
            return False
        what, direction = move
        step = direction * (self.FAST if modifiers == QtCore.Qt.KeyboardModifier.ShiftModifier else 1)
        if what == "lines":
            self.move_lines(step)
        else:
            self.range.nudge(step)
        return True

    def move_lines(self, step: int) -> None:
        """The lines chosen ``step`` lines down the image (negative: up), as a block: they stop at the top and bottom
        edges, their number kept."""
        rows = self.original.shape[0]
        self.spin_first_line.setValue(min(max(self.spin_first_line.value() + step, 0), rows - self.spin_lines.value()))

    # -- the lines chosen ---------------------------------------------------------
    def selection(self) -> list:
        """The lines chosen as a removal [first line, lines, first column, columns, style, zero]."""
        style = next(key for key, radio in self.style_radios.items() if radio.isChecked())
        return [self.spin_first_line.value(), self.spin_lines.value(), self.spin_first_col.value(),
                self.spin_cols.value(), style, self.zero]

    def _from_range(self, low: int, high: int) -> None:
        if self._busy:
            return
        self._busy = True
        self.spin_first_col.setValue(low)
        self.spin_cols.setMaximum(self.range.maximum - low)  # (first: else the columns of the bar could be cut short)
        self.spin_cols.setValue(high - low)
        self._busy = False
        self._update()

    def _from_fields(self, *_args) -> None:
        if self._busy:
            return
        self._busy = True
        cols = self.range.maximum
        first = self.spin_first_col.value()
        self.spin_cols.setMaximum(cols - first)
        self.range.set_values(first, first + self.spin_cols.value())
        rows = self.original.shape[0]
        self.spin_lines.setMaximum(rows - self.spin_first_line.value())
        self.slider.setValue(self.spin_first_line.value())
        self._busy = False
        self._update()

    def result(self) -> np.ndarray:
        """The image with the removals applied so far (Apply) — not the preview."""
        return self._applied.copy()

    def preview_result(self) -> np.ndarray:
        """The image as the picture shows it: the removals applied so far and, on top, the lines chosen removed — a
        preview only, until Apply."""
        return remove_lines(self._applied, [self.selection()])

    def _update(self) -> None:
        first, lines, col0, cols = self.selection()[:4]
        self.preview.set_data(self.preview_result(), self.lut, levels=self.levels)
        self.preview.regions = [[first, first + lines, col0, col0 + cols]]
        self.preview.selected = 0
        self.preview.update()
        applied = len(self.removals)
        self.btn_undo.setEnabled(bool(applied))
        self.btn_redo.setEnabled(bool(self.undone))
        self.btn_create.setEnabled(bool(applied))
        self.label_state.setText(f"Tinted lines: a preview, not applied.  Applied: {applied} "
                                 f"removal{'s' if applied != 1 else ''}.")

    # -- apply, undo, redo --------------------------------------------------------
    def _set_removals(self, removals: list[list]) -> None:
        self.removals = removals
        self._applied = remove_lines(self.original, self.removals)
        self._update()

    def apply(self) -> None:
        """The removal previewed kept: on the image when OK or Create window is pressed."""
        self.undone = []
        self._set_removals([*self.removals, self.selection()])

    def undo(self) -> None:
        if self.removals:
            self.undone.append(self.removals[-1])
            self._set_removals(self.removals[:-1])

    def redo(self) -> None:
        if self.undone:
            self._set_removals([*self.removals, self.undone.pop()])

    def _create(self) -> None:
        self.create_window = True
        self.accept()

    def step(self) -> dict:
        """The history step: the removals applied (Apply) — none: nothing to do (the preview is not applied)."""
        return {"step": REMOVE_LINES, "removals": [list(r) for r in self.removals]}


# ================================================================ auto remove lines
AUTO_LINES_HELP = """
<h3>Auto Remove Lines</h3>
<p><b>What it does</b><br>
Finds the <b>line jumps</b> of the image by itself — bands of one to a few scan lines that sit higher (up) or lower
(down) than <i>both</i> the line above and the line below them, e.g. when the tip changes for a few lines — and removes
them as <i>Remove Lines</i> does: <b>Average</b> (the line above and the line below, interpolated across the band) or
<b>Set Zero</b> (the zero of the values shown).</p>
<p><b>How to use it</b></p>
<ol>
<li><i>Width of the jumps</i>: the widest band corrected, in lines — a band of 3 lines that jumps together needs 3.</li>
<li><i>Look at</i>: <b>Whole lines</b> (each line compared with its neighbours by the median over the line: atoms,
adsorbates or steps on the line do not count — a line is found when more than half of it jumps) or <b>Parts of
lines</b> (along each line, the running median over <i>Minimum length</i> pixels: a jump that starts or ends inside the
line; only that part is removed).</li>
<li><i>Threshold</i>: how far the lines must be off, in units of the <b>line noise</b> (the typical difference between
neighbouring lines, shown below the settings) — lower finds more.  The graph shows each line's deviation in those
units, with the threshold dashed: the lines beyond it are the jumps.  <i>Jumps</i>: up and down, up only or down
only; <i>First and last lines too</i>: those compared with their one neighbour.</li>
<li>The left picture tints the jumps found, the right one shows the image without them.  The list gives each jump
(lines, columns, how far it is off): untick one to keep it; click one to outline it on the picture (a click on the
picture chooses the jump there).</li>
<li>OK removes the jumps ticked from the image (one step: Ctrl+Z undoes it), <i>Create window</i> opens the result in a
new window.  The settings are remembered.</li>
</ol>
<p><b>Good for</b><br>
Tip changes and noise bursts that offset a few scan lines.  A step that lasts (everything below it higher) is never a
jump: it differs from one neighbour only — level it with Flatten.  Flatten the image first when every line has an
offset of its own: otherwise the line noise is large and only the largest jumps stand out.  Short streaks of a few
pixels are better found by Remove Scars; lines chosen by hand, by Remove Lines.</p>
"""


class _JumpPreview(_LinePreview):
    """The image with the line jumps found tinted (:class:`_LinePreview`); the one chosen in the list (:attr:`outline`:
    [row0, row1, col0, col1]) outlined by a dashed frame."""

    def __init__(self, size: int = 260, parent=None):
        super().__init__(size, parent)
        self.outline: list[int] | None = None

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt name)
        super().paintEvent(event)
        if self.outline is None or not self._shape[0] or not self._shape[1]:
            return
        painter = QtGui.QPainter(self)
        band = self._rect(self.outline)
        if band.height() < 1:
            band = QtCore.QRectF(band.left(), band.center().y() - 0.5, band.width(), 1.0)
        painter.setPen(QtGui.QPen(self.mark, 1.5, QtCore.Qt.PenStyle.DashLine))
        painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        painter.drawRect(band.adjusted(-2, -3, 2, 3))
        painter.end()


class AutoRemoveLinesDialog(QtWidgets.QDialog):
    """Auto Remove Lines (user's wish): the line jumps found automatically (:class:`~.line_jumps.LineJumpFinder`) and
    removed as Remove Lines removes the lines chosen by hand — *Width of the jumps* (the widest band, in lines),
    *Removing style* Set Zero / Average.  Also: whole lines or parts of lines (*Minimum length*), the *Threshold* in
    units of the line noise, up / down jumps, the first and last lines; the jumps tinted on the left picture and removed
    on the right one; the graph of each line's deviation with the threshold; the list of the jumps (untick one to keep
    it).  OK removes them from the image (Undo: Ctrl+Z), *Create window* opens the result in a new window.

    ``multiple``: the settings are used on several images, each one's own jumps found (the list shows those of the
    image shown, all removed)."""

    PREVIEW = 280
    COLUMNS = ("", "Lines", "Columns", "Offset", "× noise")

    def __init__(self, data: np.ndarray, colormap: str, reverse: bool = False, zero: float = 0.0, unit: str = "",
                 parent=None, title: str = "Auto Remove Lines", multiple: bool = False, max_width: int = 2,
                 threshold: float = 5.0, mode: str = "lines", min_length: int = 16, kind: str = "both",
                 edges: bool = True, style: str = "average"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.original = np.asarray(data, dtype=float)
        self.zero, self.unit, self.multiple = float(zero), unit, multiple
        self.create_window = False
        self.lut = colormaps.lookup_table(colormap, reverse=reverse)
        self.levels = analysis_levels(self.original)
        rows, cols = self.original.shape
        self._finders: dict[tuple[str, int], line_jumps.LineJumpFinder] = {}
        self.found = line_jumps.LineJumps([], np.zeros(rows), 0.0, 0.0)
        self.excluded: set[tuple[int, int, int, int]] = set()  # (first, lines, col0, cols) of the jumps unticked
        # settings
        self.spin_width = QtWidgets.QSpinBox()
        self.spin_width.setRange(1, line_jumps.MAX_JUMP_WIDTH)
        self.spin_width.setSuffix(" lines")
        self.spin_width.setValue(int(max_width))
        self.spin_width.setToolTip("The widest line jump corrected: a band of up to this many neighbouring lines that "
                                   "jump together")
        self.combo_mode = QtWidgets.QComboBox()
        for key, text in line_jumps.AUTO_LINE_MODES.items():
            self.combo_mode.addItem(text, key)
        self.combo_mode.setCurrentIndex(max(0, self.combo_mode.findData(mode)))
        self.combo_mode.setToolTip("Whole lines: each line compared with its neighbours by the median over the line "
                                   "(features on it do not count).  Parts of lines: along each line, the running "
                                   "median over Minimum length pixels — jumps that start or end inside a line")
        self.spin_length = QtWidgets.QSpinBox()
        self.spin_length.setRange(1, max(1, cols))
        self.spin_length.setSuffix(" px")
        self.spin_length.setValue(min(max(1, int(min_length)), max(1, cols)))
        self.spin_length.setToolTip("Parts of lines: the shortest jump along a line (and the length of the running "
                                    "median)")
        self.spin_threshold = QtWidgets.QDoubleSpinBox()
        self.spin_threshold.setRange(1.0, 1000.0)
        self.spin_threshold.setSingleStep(0.5)
        self.spin_threshold.setDecimals(1)
        self.spin_threshold.setValue(float(threshold))
        self.spin_threshold.setToolTip("How far every line of a jump is off from the lines above and below it, in units "
                                       "of the line noise (lower: more jumps found)")
        self.combo_kind = QtWidgets.QComboBox()
        for key, text in line_jumps.AUTO_LINE_KINDS.items():
            self.combo_kind.addItem(text, key)
        self.combo_kind.setCurrentIndex(max(0, self.combo_kind.findData(kind)))
        self.check_edges = QtWidgets.QCheckBox("First and last lines too")
        self.check_edges.setChecked(bool(edges))
        self.check_edges.setToolTip("The first and last lines of the image compared with their one neighbour")
        settings = QtWidgets.QGroupBox("Line jumps")
        form = QtWidgets.QFormLayout(settings)
        form.addRow("Width of the jumps (up to):", self.spin_width)
        form.addRow("Look at:", self.combo_mode)
        form.addRow("Minimum length:", self.spin_length)
        form.addRow("Threshold (× line noise):", self.spin_threshold)
        form.addRow("Jumps:", self.combo_kind)
        form.addRow(self.check_edges)
        style_box = QtWidgets.QGroupBox("Removing style")
        style_layout = QtWidgets.QHBoxLayout(style_box)
        self.style_radios: dict[str, QtWidgets.QRadioButton] = {}
        for key, text in REMOVE_STYLES.items():
            radio = QtWidgets.QRadioButton(text)
            radio.setToolTip("The lines take the value 0 of the image shown" if key == "zero"
                             else "The lines take the values of the lines above and below (interpolated)")
            style_layout.addWidget(radio)
            self.style_radios[key] = radio
        self.style_radios[style if style in REMOVE_STYLES else "average"].setChecked(True)
        self.label_noise = QtWidgets.QLabel()
        self.label_noise.setWordWrap(True)
        self.label_noise.setStyleSheet("color: #555;")
        # the jumps found
        self.table = QtWidgets.QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(list(self.COLUMNS))
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        self.table.setToolTip("The line jumps found (lines and columns from 0, line 0 at the top): untick one to keep "
                              "it; click one to outline it on the picture")
        self.btn_all, self.btn_none = QtWidgets.QPushButton("Tick all"), QtWidgets.QPushButton("Untick all")
        self.label_count = QtWidgets.QLabel()
        self.label_count.setWordWrap(True)
        # pictures and graph
        self.preview_found = _JumpPreview(self.PREVIEW)
        self.preview_found.set_mark_colour(colormaps.mark_colour(self.lut, self.original, self.levels))
        self.preview_found.set_data(self.original, self.lut, levels=self.levels)
        self.preview_found.setToolTip("The line jumps found, tinted (a click chooses the jump there)")
        self.preview_removed = ImagePreview(self.PREVIEW)
        self.preview_removed.setToolTip("The image without the jumps ticked")
        self.graph = pg.PlotWidget()
        self.graph.setBackground("w")
        self.graph.setMinimumHeight(150)
        self.graph.setMenuEnabled(False)
        style_plot(self.graph)
        set_axis_label(self.graph.getPlotItem().getAxis("bottom"), "Line", "")
        set_axis_label(self.graph.getPlotItem().getAxis("left"), "Deviation (× noise)", "")
        self.curve = graph_colours.ink(self.graph.plot([], [], pen=pg.mkPen((40, 40, 40), width=1)), self.graph)
        self.dots = self.graph.plot([], [], pen=None, symbol="o", symbolSize=6,
                                    symbolBrush=pg.mkBrush(220, 30, 30), symbolPen=None)
        dash = pg.mkPen((30, 90, 220), width=1, style=QtCore.Qt.PenStyle.DashLine)
        self.limits = [pg.InfiniteLine(angle=0, pen=dash, movable=False) for _ in range(2)]
        for line in self.limits:
            self.graph.addItem(line)
        self.graph.setToolTip("Each line's deviation from the lines above and below it, in units of the line noise; "
                              "dashed: the threshold, red: the lines of the jumps found")
        # buttons
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel
                                             | QtWidgets.QDialogButtonBox.StandardButton.Help)
        self.btn_ok = buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
        self.btn_ok.setToolTip("Remove the jumps ticked from the image (Undo: Ctrl+Z)" if not multiple
                               else "Remove the jumps found in each image (Undo: Ctrl+Z in each window)")
        self.btn_help = buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Help)
        self.btn_help.setToolTip(HELP_TIP)
        self.btn_create = QtWidgets.QPushButton("Create window")
        self.btn_create.setToolTip("Open the image without the jumps in a new window (this window is not changed)")
        bottom = QtWidgets.QHBoxLayout()
        bottom.addWidget(self.btn_create)
        bottom.addStretch(1)
        bottom.addWidget(buttons)
        # layout: settings and the list on the left, the pictures over the graph on the right
        left = QtWidgets.QVBoxLayout()
        left.addWidget(settings)
        left.addWidget(style_box)
        left.addWidget(self.label_noise)
        left.addWidget(self.table, 1)
        ticks = QtWidgets.QHBoxLayout()
        ticks.addWidget(self.btn_all)
        ticks.addWidget(self.btn_none)
        left.addLayout(ticks)
        left.addWidget(self.label_count)
        if multiple:
            note = QtWidgets.QLabel("Several images: each one's own jumps are found with these settings and removed "
                                    "(the list shows those of the first image).")
            note.setWordWrap(True)
            note.setStyleSheet("color: #555;")
            left.addWidget(note)
            self.btn_all.setEnabled(False)
            self.btn_none.setEnabled(False)
        pictures = QtWidgets.QGridLayout()
        for column, (text, preview) in enumerate((("Line jumps found (tinted)", self.preview_found),
                                                  ("Without them", self.preview_removed))):
            label = QtWidgets.QLabel(text)
            label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            pictures.addWidget(label, 0, column)
            pictures.addWidget(preview, 1, column, QtCore.Qt.AlignmentFlag.AlignHCenter)
        pictures.addWidget(self.graph, 2, 0, 1, 2)
        body = QtWidgets.QHBoxLayout()
        body.addLayout(left)
        body.addLayout(pictures, 1)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(body, 1)
        layout.addLayout(bottom)
        # signals
        self._timer = QtCore.QTimer(self, singleShot=True, interval=150)
        self._timer.timeout.connect(self.update_found)
        for spin in (self.spin_width, self.spin_length, self.spin_threshold):
            spin.valueChanged.connect(self._timer.start)
        for combo in (self.combo_mode, self.combo_kind):
            combo.currentIndexChanged.connect(self._timer.start)
        self.combo_mode.currentIndexChanged.connect(self._mode_changed)
        self.check_edges.toggled.connect(self._timer.start)
        for radio in self.style_radios.values():
            radio.toggled.connect(lambda checked: checked and self._show())
        self.table.itemChanged.connect(self._ticked)
        self.table.itemSelectionChanged.connect(self._chosen)
        self.preview_found.row_clicked.connect(self.choose_line)
        self.btn_all.clicked.connect(lambda: self._tick_all(True))
        self.btn_none.clicked.connect(lambda: self._tick_all(False))
        self.btn_create.clicked.connect(self._create)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.helpRequested.connect(self.show_help)
        self._mode_changed()
        self.update_found()

    def show_help(self) -> QtWidgets.QDialog:
        return show_tool_help(self, "Auto Remove Lines", AUTO_LINES_HELP)

    # -- the settings ----------------------------------------------------------------
    def settings(self) -> dict:
        """The settings of the search: max_width, threshold, mode, min_length, kind, edges."""
        return {"max_width": int(self.spin_width.value()), "threshold": float(self.spin_threshold.value()),
                "mode": self.combo_mode.currentData(), "min_length": int(self.spin_length.value()),
                "kind": self.combo_kind.currentData(), "edges": self.check_edges.isChecked()}

    def style(self) -> str:
        return next(key for key, radio in self.style_radios.items() if radio.isChecked())

    def _mode_changed(self, *_args) -> None:
        self.spin_length.setEnabled(self.combo_mode.currentData() == "segments")

    def _finder(self, mode: str, length: int) -> line_jumps.LineJumpFinder:
        """The finder of the image for ``mode`` and ``length`` (kept: the differences between lines are worked out once
        — another threshold, width or kind is quick)."""
        key = (mode, length if mode == "segments" else 0)
        if key not in self._finders:
            self._finders[key] = line_jumps.LineJumpFinder(self.original, mode, length)
        return self._finders[key]

    # -- the jumps found ---------------------------------------------------------------
    def update_found(self) -> None:
        """The jumps found again with the settings shown; those unticked before stay unticked."""
        self._timer.stop()
        settings = self.settings()
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            finder = self._finder(settings["mode"], settings["min_length"])
            self.found = finder.find(settings["max_width"], settings["threshold"], settings["kind"], settings["edges"])
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self._fill_table()
        noise = self.found.noise
        self.label_noise.setText(f"Line noise: {format_quantity(noise, self.unit, 3)}; threshold: "
                                 f"{format_quantity(self.found.limit, self.unit, 3)}" if noise > 0
                                 else "The image has too few lines or no data")
        self._show()

    @staticmethod
    def _key(jump: line_jumps.LineJump) -> tuple[int, int, int, int]:
        return jump.first, jump.lines, jump.col0, jump.cols

    def _fill_table(self) -> None:
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.found.jumps))
        for row, jump in enumerate(self.found.jumps):
            tick = QtWidgets.QTableWidgetItem()
            flags = QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsSelectable
            if not self.multiple:
                flags |= QtCore.Qt.ItemFlag.ItemIsUserCheckable
            tick.setFlags(flags)
            tick.setCheckState(QtCore.Qt.CheckState.Unchecked if self._key(jump) in self.excluded
                               else QtCore.Qt.CheckState.Checked)
            last = jump.first + jump.lines - 1
            texts = [f"{jump.first}" if jump.lines == 1 else f"{jump.first}–{last}",
                     "all" if jump.cols == self.original.shape[1] else f"{jump.col0}–{jump.col0 + jump.cols - 1}",
                     format_quantity(jump.offset, self.unit, 3), f"{jump.score:.3g}"]
            self.table.setItem(row, 0, tick)
            for column, text in enumerate(texts, start=1):
                item = QtWidgets.QTableWidgetItem(text)
                item.setTextAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(row, column, item)
        self.table.blockSignals(False)
        self.preview_found.outline = None

    def chosen_jumps(self) -> list[line_jumps.LineJump]:
        """The jumps found and ticked (removed by OK / Create window)."""
        return [j for j in self.found.jumps if self._key(j) not in self.excluded]

    def _ticked(self, item: QtWidgets.QTableWidgetItem) -> None:
        if item.column() != 0 or not 0 <= item.row() < len(self.found.jumps):
            return
        key = self._key(self.found.jumps[item.row()])
        if item.checkState() == QtCore.Qt.CheckState.Checked:
            self.excluded.discard(key)
        else:
            self.excluded.add(key)
        self._show()

    def _tick_all(self, ticked: bool) -> None:
        keys = {self._key(j) for j in self.found.jumps}
        self.excluded = self.excluded - keys if ticked else self.excluded | keys
        self._fill_table()
        self._show()

    def _chosen(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        jump = self.found.jumps[rows[0].row()] if rows else None
        self.preview_found.outline = (None if jump is None
                                      else [jump.first, jump.first + jump.lines, jump.col0, jump.col0 + jump.cols])
        self.preview_found.update()

    def choose_line(self, line: int) -> None:
        """A click on the picture at ``line``: the jump on it (else the nearest one) chosen in the list."""
        if not self.found.jumps:
            return
        distances = [0 if j.first <= line < j.first + j.lines else min(abs(line - j.first),
                                                                         abs(line - j.first - j.lines + 1))
                     for j in self.found.jumps]
        row = int(np.argmin(distances))
        self.table.selectRow(row)
        self.table.scrollToItem(self.table.item(row, 0))

    def _show(self) -> None:
        """The pictures, the graph and the count for the jumps ticked."""
        chosen = self.chosen_jumps()
        self.preview_found.regions = [[j.first, j.first + j.lines, j.col0, j.col0 + j.cols] for j in chosen]
        self.preview_found.update()
        self.preview_removed.set_data(self.result(), self.lut)
        scores = self.found.scores
        lines = np.arange(len(scores), dtype=float)
        self.curve.setData(lines, scores)
        marked = np.zeros(len(scores), dtype=bool)
        for jump in chosen:
            marked[jump.first:jump.first + jump.lines] = True
        self.dots.setData(lines[marked], scores[marked])
        threshold = float(self.spin_threshold.value())
        kind = self.combo_kind.currentData()
        for line, value, shown in ((self.limits[0], threshold, kind in ("both", "up")),
                                   (self.limits[1], -threshold, kind in ("both", "down"))):
            line.setValue(value)
            line.setVisible(shown)
        found, count = len(self.found.jumps), len(chosen)
        lines_count = sum(j.lines for j in chosen)
        left_out = found - count
        self.label_count.setText(
            "No line jump found: lower the threshold, or look at parts of lines" if not found else
            f"{count} jump{'s' if count != 1 else ''} to remove ({lines_count} line{'s' if lines_count != 1 else ''})"
            + (f"; {left_out} left out" if left_out else ""))
        self.btn_create.setEnabled(bool(count))

    # -- the result ----------------------------------------------------------------------
    def result(self) -> np.ndarray:
        """The image without the jumps ticked."""
        return remove_lines(self.original, [j.removal(self.style(), self.zero) for j in self.chosen_jumps()])

    def step(self) -> dict:
        """The history step: a Remove Lines step of the jumps ticked (none: nothing to do), noted as automatic."""
        settings = self.settings()
        return line_jumps.auto_lines_step(self.chosen_jumps(), self.style(), self.zero, **settings)

    def done(self, result: int) -> None:
        self._timer.stop()
        super().done(result)

    def accept(self) -> None:
        if self._timer.isActive():  # (a setting just changed: its jumps)
            self.update_found()
        super().accept()

    def _create(self) -> None:
        self.create_window = True
        self.accept()


def analysis_levels(z: np.ndarray) -> tuple[float, float]:
    finite = np.asarray(z, dtype=float)
    finite = finite[np.isfinite(finite)]
    return (float(finite.min()), float(finite.max())) if finite.size and np.ptp(finite) > 0 else (0.0, 1.0)


# ======================================================================= correlation
class CorrelationDialog(QtWidgets.QDialog):
    """Correlation settings: *Duplicate size with zeros* (every shift once, no wrap-around), *Padding for
    non-square images* (Zeros / Image (Periodic)), *Normalize* (1 at no shift for the autocorrelation); for a
    cross-correlation, the second image."""

    def __init__(self, others: list | None = None, parent=None, title: str = "Correlation settings",
                 duplicate: bool = True, periodic: bool = False, normalize: bool = False):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.others = list(others or [])
        layout = QtWidgets.QVBoxLayout(self)
        self.combo_other = QtWidgets.QComboBox()
        if others is not None:
            box = QtWidgets.QGroupBox("Correlate with")
            box_layout = QtWidgets.QVBoxLayout(box)
            for window in self.others:
                self.combo_other.addItem(window.windowTitle())
            box_layout.addWidget(self.combo_other)
            layout.addWidget(box)
        duplicate_box = QtWidgets.QGroupBox("Duplicate size with zeros")
        duplicate_layout = QtWidgets.QVBoxLayout(duplicate_box)
        self.radio_duplicate, self.radio_same = QtWidgets.QRadioButton("Yes"), QtWidgets.QRadioButton("No")
        self.radio_duplicate.setToolTip("Twice as large, filled with zeros: every shift once (no wrap-around)")
        self.radio_same.setToolTip("The image's size: the shifts wrap around (periodic correlation)")
        (self.radio_duplicate if duplicate else self.radio_same).setChecked(True)
        duplicate_layout.addWidget(self.radio_duplicate)
        duplicate_layout.addWidget(self.radio_same)
        padding_box = QtWidgets.QGroupBox("Padding for non-square images")
        padding_layout = QtWidgets.QVBoxLayout(padding_box)
        self.radio_zeros, self.radio_periodic = QtWidgets.QRadioButton("Zeros"), QtWidgets.QRadioButton("Image (Periodic)")
        (self.radio_periodic if periodic else self.radio_zeros).setChecked(True)
        padding_layout.addWidget(self.radio_zeros)
        padding_layout.addWidget(self.radio_periodic)
        self.chk_normalize = QtWidgets.QCheckBox("Normalize")
        self.chk_normalize.setChecked(normalize)
        self.chk_normalize.setToolTip("Divided by √(Σa² Σb²): the autocorrelation is 1 at no shift")
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        if others is not None and not self.others:
            buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setEnabled(False)
        layout.addWidget(duplicate_box)
        layout.addWidget(padding_box)
        layout.addWidget(self.chk_normalize, 0, QtCore.Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(buttons)

    def options(self) -> dict:
        return {"duplicate": self.radio_duplicate.isChecked(), "periodic": self.radio_periodic.isChecked(),
                "normalize": self.chk_normalize.isChecked()}

    def other(self):
        return self.others[self.combo_other.currentIndex()] if self.others else None


def correlation_dataset(window, other=None, duplicate: bool = True, periodic: bool = False,
                        normalize: bool = False) -> ImageData:
    """The autocorrelation of the image shown in ``window`` (``other``: its cross-correlation with that window's
    image, redimensioned to its pixels if needed) as an image of the shifts ΔX, ΔY (0 at the centre)."""
    a = window.processed_data()
    b = None
    if other is not None:
        b = other.processed_data()
        if b.shape != a.shape:
            b = geometry.redimension(b, *a.shape)
    values = analysis.correlation(a, b, duplicate=duplicate, periodic=periodic, normalize=normalize)
    size = values.shape[0]
    dy, dx = _pixel(window)
    ds: ImageData = window.dataset
    name, unit = window.displayed_quantity()
    if normalize:
        value_unit = ""
    elif other is None:
        value_unit = f"{unit}²" if unit else ""
    else:
        other_unit = other.displayed_quantity()[1]
        value_unit = f"{unit}²" if other_unit == unit else "·".join(u for u in (unit, other_unit) if u)
    kind = "autocorrelation" if other is None else "cross-correlation"
    settings = ", ".join(t for t in ("size × 2 with zeros" if duplicate else "periodic",
                                     "made square by repeating it" if periodic and a.shape[0] != a.shape[1] else "",
                                     "normalized" if normalize else "") if t)
    with_other = f" with [{other.dataset.name}]" if other is not None else ""
    channel = Channel(name=f"{kind.capitalize()} of {name}", unit=value_unit, data=values,
                      meta={"Processing": f"{kind}{with_other} ({settings})"})
    changes = {}
    if not ds.axes and ds.x_size > 0 and ds.y_size > 0:  # the shifts, 0 at the centre
        changes.update(x_size=size * dx, y_size=size * dy, xy_unit=ds.xy_unit,
                       origin=(-(size // 2 + 0.5) * dx, -(size - size // 2 - 0.5) * dy))
    else:
        x_axis = ds.axes[0] if ds.axes else Axis(name="X", unit="px", values=np.arange(size, dtype=float))
        y_axis = ds.axes[1] if ds.axes else Axis(name="Y", unit="px", values=np.arange(size, dtype=float))
        changes.update(x_size=0.0, y_size=0.0, axes=[
            Axis(name=f"Δ{x_axis.name}", unit=x_axis.unit, values=(np.arange(size) - size // 2) * dx),
            Axis(name=f"Δ{y_axis.name}", unit=y_axis.unit, values=-(np.arange(size)[::-1] - size // 2) * dy)])
    title = f"{ds.name} ({kind})" if other is None else f"{ds.name} × {other.dataset.name} ({kind})"
    return ImageData(name=title, source_path=ds.source_path, source_format="Correlation", channels=[channel],
                     info={kind.capitalize(): f"{ds.name}{with_other}", "Settings": settings}, **changes)


# ================================================================ intensity histogram
def intensity_histogram_dataset(window, other, bins: int = 100, sigma: float | None = 3.0) -> ImageData:
    """Correlation ▸ Intensity Histogram (user's wish): the 2-D histogram of the values of the image shown in ``window``
    (X) and of ``other``'s (Y; redimensioned to its pixels if needed), pixel by pixel, as an image of counts against
    the two values — with r and the least-squares line in its Info (:func:`.analysis.intensity_histogram`)."""
    a = np.asarray(window.processed_data(), dtype=float)
    b = np.asarray(other.processed_data(), dtype=float)
    if b.shape != a.shape:
        b = geometry.redimension(b, *a.shape)
    result = analysis.intensity_histogram(a, b, bins, sigma)
    (a_name, a_unit), (b_name, b_unit) = window.displayed_quantity(), other.displayed_quantity()
    ds: ImageData = window.dataset
    within = f"within ± {sigma:g} σ of their means" if sigma is not None else "all"
    channel = Channel(name="Count", unit="", data=np.ascontiguousarray(result.counts[::-1]),  # row 0: the top
                      meta={"Processing": f"intensity histogram of [{ds.name}] (X) and [{other.dataset.name}] (Y), "
                                          f"{bins} × {bins} bins, pixels {within}"})
    info = {"Intensity histogram": f"X: {ds.name}; Y: {other.dataset.name}",
            "Pixels counted": f"{result.used} of {result.total} ({within})",
            "Correlation coefficient r": f"{result.r:.4f}",
            "Least-squares line": f"Y = {result.slope:.4g} · X + {result.intercept:.4g}"}
    return ImageData(name=f"{ds.name} × {other.dataset.name} (intensity histogram)", source_path=ds.source_path,
                     source_format="Intensity histogram", channels=[channel], info=info, x_size=0.0, y_size=0.0,
                     axes=[Axis(name=a_name, unit=a_unit, values=result.a_centres),
                           Axis(name=b_name, unit=b_unit, values=result.b_centres)])


class IntensityHistogramDialog(QtWidgets.QDialog):
    """Correlation ▸ Intensity Histogram (user's wish): the image shown against another one of the same area — the
    second image, the number of bins, the range (the values within ± σ of their means, or all); a preview of the counts
    (logarithmic colours) with the correlation coefficient r and the least-squares line."""

    def __init__(self, window, others: list, parent=None, bins: int = 100, sigma: float = 3.0,
                 use_sigma: bool = True):
        super().__init__(parent)
        self.setWindowTitle("Intensity histogram")
        self.window, self.others = window, list(others)
        self.combo_other = QtWidgets.QComboBox()
        for other in self.others:
            self.combo_other.addItem(other.windowTitle() or other.dataset.name)
        self.combo_other.setToolTip("The second image (Y): of the same area; another number of pixels is "
                                    "redimensioned to the first image's")
        self.spin_bins = QtWidgets.QSpinBox()
        self.spin_bins.setRange(10, 1024)
        self.spin_bins.setValue(int(bins))
        self.spin_bins.setToolTip("Bins along each value (the histogram: bins × bins cells)")
        self.chk_sigma = QtWidgets.QCheckBox("Only the values within ±")
        self.chk_sigma.setChecked(use_sigma)
        self.chk_sigma.setToolTip("Leave out the pixels whose value (in either image) is farther from its image's mean "
                                  "than this many standard deviations: spikes do not squeeze the histogram")
        self.spin_sigma = QtWidgets.QDoubleSpinBox()
        self.spin_sigma.setRange(0.5, 20.0)
        self.spin_sigma.setDecimals(1)
        self.spin_sigma.setSingleStep(0.5)
        self.spin_sigma.setSuffix(" σ")
        self.spin_sigma.setValue(float(sigma))
        sigma_row = QtWidgets.QHBoxLayout()
        sigma_row.addWidget(self.chk_sigma)
        sigma_row.addWidget(self.spin_sigma)
        sigma_row.addStretch(1)
        form = QtWidgets.QFormLayout()
        form.addRow("X: ", QtWidgets.QLabel(window.windowTitle() or window.dataset.name))
        form.addRow("Y: ", self.combo_other)
        form.addRow("Bins:", self.spin_bins)
        form.addRow("Range:", sigma_row)
        self.preview = ImagePreview(240)
        self.label_result = QtWidgets.QLabel("")
        self.label_result.setWordWrap(True)
        self.label_result.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setText("Create window")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.btn_ok = buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
        left = QtWidgets.QVBoxLayout()
        left.addLayout(form)
        left.addWidget(self.label_result)
        left.addStretch(1)
        top = QtWidgets.QHBoxLayout()
        top.addLayout(left, 1)
        top.addWidget(self.preview)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(buttons)
        self.lut = colormaps.lookup_table(window.colormap_name)
        self.combo_other.currentIndexChanged.connect(self._update)
        self.spin_bins.valueChanged.connect(self._update)
        self.chk_sigma.toggled.connect(self._update)
        self.spin_sigma.valueChanged.connect(self._update)
        self.result: ImageData | None = None
        self._update()

    def other(self):
        return self.others[self.combo_other.currentIndex()] if self.others else None

    def sigma(self) -> float | None:
        return self.spin_sigma.value() if self.chk_sigma.isChecked() else None

    def options(self) -> dict:
        return {"bins": self.spin_bins.value(), "sigma": self.spin_sigma.value(), "use_sigma": self.chk_sigma.isChecked()}

    def _update(self, *_args) -> None:
        self.spin_sigma.setEnabled(self.chk_sigma.isChecked())
        other = self.other()
        self.result = None
        if other is None:
            self.label_result.setText("Open a second image of the same area.")
            self.btn_ok.setEnabled(False)
            return
        try:
            self.result = intensity_histogram_dataset(self.window, other, self.spin_bins.value(), self.sigma())
        except ValueError as exc:
            self.label_result.setText(str(exc))
            self.preview.set_data(np.full((2, 2), np.nan), self.lut)
            self.btn_ok.setEnabled(False)
            return
        counts = self.result.channels[0].data
        with np.errstate(divide="ignore"):
            shown = np.where(counts > 0, np.log10(np.maximum(counts, 1)), np.nan)  # (log: the rare cells seen too)
        self.preview.set_data(shown, self.lut)
        info = self.result.info
        self.label_result.setText(f"Pixels counted: {info['Pixels counted']}<br>"
                                  f"Correlation coefficient <b>r = {info['Correlation coefficient r']}</b><br>"
                                  f"Least-squares line: {info['Least-squares line']}<br>"
                                  "<span style='color:#777'>Preview: logarithm of the counts; X across, Y up</span>")
        self.btn_ok.setEnabled(True)


# ========================================================================= roughness
class RoughnessDialog(QtWidgets.QDialog):
    """Roughness Analysis: the heights shown (relative Z as shown) — RMS roughness, minimum, maximum,
    peak to peak, roughness average, average height, skewness, kurtosis, plane offset (the measured value of
    the zero of the heights shown) and the ironed surface (the surface's own area) — and their histogram in
    *Number of intervals*; *Limits*: all heights (Auto) or those between Min and Max (Customize).  *Copy to
    clipboard*: the numbers and the histogram as a table."""

    FIELDS = (("rms", "RMS roughness:"), ("minimum", "Minimum value:"), ("maximum", "Maximum value:"),
              ("peak_to_peak", "Peak  to peak:"), ("average_roughness", "Roughness average:"),
              ("average_height", "Average height:"), ("skewness", "Surface skewness:"),
              ("kurtosis", "Surface kurtosis:"), ("offset", "Plane offset:"), ("ironed", "Ironed surface:"))

    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Roughness Analysis")
        self.data = np.asarray(window.displayed_data(), dtype=float)
        self.name = window.dataset.name
        self.quantity = window.displayed_quantity()
        self.pixel = _pixel(window)
        self.length_unit = _length_unit(window)
        self.offset = float(window.z_offset())
        self.heights_are_lengths = parse_unit(self.quantity[1])[1] == self.length_unit == "m"
        self.result: analysis.Roughness | None = None
        unit = self.quantity[1]
        finite = self.data[np.isfinite(self.data)]
        largest = float(np.abs(finite).max()) if finite.size else 0.0
        _factor, shown = prefixed_unit(largest, unit)
        self.combo_unit = QtWidgets.QComboBox()
        self.combo_unit.addItems(_unit_choices(unit))
        self.combo_unit.setCurrentText(shown)
        self.combo_unit.setToolTip("The unit of the heights shown")
        self.spin_bins = QtWidgets.QSpinBox()
        self.spin_bins.setRange(2, 5000)
        self.spin_bins.setValue(100)
        self.spin_bins.setToolTip("Number of intervals of the histogram")
        results = QtWidgets.QGroupBox("Roughness results:")
        grid = QtWidgets.QFormLayout(results)
        self.fields: dict[str, QtWidgets.QLineEdit] = {}
        for key, text in self.FIELDS:
            field = QtWidgets.QLineEdit()
            field.setReadOnly(True)
            field.setMaximumWidth(110)
            grid.addRow(text, field)
            self.fields[key] = field
        self.label_ironed = grid.labelForField(self.fields["ironed"])
        limits = QtWidgets.QGroupBox("Limits:")
        limits_layout = QtWidgets.QGridLayout(limits)
        self.edit_min, self.edit_max = QtWidgets.QLineEdit(), QtWidgets.QLineEdit()
        validator = QtGui.QDoubleValidator(self)
        validator.setNotation(QtGui.QDoubleValidator.Notation.ScientificNotation)
        for edit in (self.edit_min, self.edit_max):
            edit.setValidator(validator)
            edit.setMaximumWidth(80)
        self.radio_auto, self.radio_custom = QtWidgets.QRadioButton("Auto"), QtWidgets.QRadioButton("Customize")
        self.radio_auto.setChecked(True)
        limits_layout.addWidget(QtWidgets.QLabel("Min:"), 0, 0)
        limits_layout.addWidget(self.edit_min, 0, 1)
        limits_layout.addWidget(QtWidgets.QLabel("Max:"), 0, 2)
        limits_layout.addWidget(self.edit_max, 0, 3)
        limits_layout.addWidget(self.radio_auto, 1, 0, 1, 2)
        limits_layout.addWidget(self.radio_custom, 1, 2, 1, 2)
        self.plot = pg.PlotWidget(background="w")
        style_plot(self.plot)
        self.plot.setMouseEnabled(False, False)
        self.plot.hideButtons()
        self.bars = pg.BarGraphItem(x0=[], x1=[], height=[], brush=(20, 170, 30), pen=pg.mkPen((10, 110, 20)))
        self.plot.addItem(self.bars)
        set_axis_label(self.plot.getAxis("left"), "Number of Events", "")
        buttons = QtWidgets.QHBoxLayout()
        self.btn_copy = QtWidgets.QPushButton("Copy to clipboard")
        self.btn_apply = QtWidgets.QPushButton("Apply")
        self.btn_ok, self.btn_cancel = QtWidgets.QPushButton("OK"), QtWidgets.QPushButton("Cancel")
        for button in (self.btn_copy, self.btn_apply, self.btn_ok, self.btn_cancel):
            buttons.addWidget(button)
        left = QtWidgets.QVBoxLayout()
        units = QtWidgets.QFormLayout()
        units.addRow("Height units:", self.combo_unit)
        units.addRow("Number of intervals:", self.spin_bins)
        left.addLayout(units)
        left.addWidget(results)
        left.addWidget(limits)
        right = QtWidgets.QVBoxLayout()
        right.addWidget(self.plot, 1)
        right.addLayout(buttons)
        layout = QtWidgets.QHBoxLayout(self)
        layout.addLayout(left)
        layout.addLayout(right, 1)
        self.btn_copy.clicked.connect(self.copy)
        self.btn_apply.clicked.connect(self.apply)
        self.btn_ok.clicked.connect(self.accept)
        self.btn_cancel.clicked.connect(self.reject)
        self.radio_custom.toggled.connect(self._limits_mode)
        self.combo_unit.currentTextChanged.connect(lambda *_: self.apply())
        self._limits_mode(False)
        self.resize(640, 470)
        self.apply()

    def scale(self) -> float:
        """SI value of one height unit shown (e.g. 1e-12 for pm)."""
        factor, base = parse_unit(self.combo_unit.currentText())
        return factor if base == parse_unit(self.quantity[1])[1] else 1.0

    def _limits_mode(self, custom: bool) -> None:
        self.edit_min.setEnabled(custom)
        self.edit_max.setEnabled(custom)

    def limits(self) -> tuple[float, float] | None:
        """The limits in SI (None: Auto)."""
        if not self.radio_custom.isChecked():
            return None
        try:
            low, high = (float(e.text().replace(",", ".")) * self.scale() for e in (self.edit_min, self.edit_max))
        except ValueError:
            return None
        return (low, high) if high > low else None

    def apply(self) -> analysis.Roughness | None:
        """Apply: the numbers and the histogram with the intervals, limits and unit chosen."""
        try:
            self.result = analysis.roughness(self.data, self.pixel, self.spin_bins.value(), self.limits(),
                                             self.heights_are_lengths)
        except ValueError as exc:
            for field in self.fields.values():
                field.clear()
            self.fields["rms"].setText(str(exc))
            return None
        r, scale = self.result, self.scale()
        for key in ("rms", "minimum", "maximum", "peak_to_peak", "average_roughness", "average_height"):
            self.fields[key].setText(f"{getattr(r, key) / scale:.5g}")
        self.fields["skewness"].setText(f"{r.skewness:.5g}")
        self.fields["kurtosis"].setText(f"{r.kurtosis:.5g}")
        self.fields["offset"].setText(f"{self.offset / scale:.6g}")
        ironed = area_text(r.ironed_area, self.length_unit)
        unit = ironed.split(" ", 1)[1] if " " in ironed else ""
        self.label_ironed.setText(f"Ironed surface ({unit}):" if unit else "Ironed surface:")
        self.fields["ironed"].setText(ironed.split(" ", 1)[0])
        if not self.radio_custom.isChecked():
            self.edit_min.setText(f"{r.minimum / scale:.5g}")
            self.edit_max.setText(f"{r.maximum / scale:.5g}")
        edges = r.edges / scale
        self.bars.setOpts(x0=edges[:-1], x1=edges[1:], height=r.counts)
        self.plot.setXRange(edges[0], edges[-1], padding=0)
        self.plot.setYRange(0, max(1, int(r.counts.max())), padding=0.02)
        set_axis_label(self.plot.getAxis("bottom"), "Height", self.combo_unit.currentText())
        return r

    def text(self) -> str:
        """The numbers and the histogram, tab-separated (Copy to clipboard)."""
        r, scale, unit = self.result, self.scale(), self.combo_unit.currentText()
        if r is None:
            return ""
        lines = [f"Roughness analysis of\t{self.name}", f"Heights\t{self.quantity[0]} ({unit})",
                 f"Heights counted\t{r.count}"]
        for key, text in self.FIELDS:
            lines.append(f"{text.rstrip(':')}\t{self.fields[key].text()}" +
                         (f"\t{unit}" if key not in ("skewness", "kurtosis", "ironed") else ""))
        lines.append("")
        lines.append(f"Height from ({unit})\tHeight to ({unit})\tNumber of events")
        for low, high, count in zip(r.edges[:-1] / scale, r.edges[1:] / scale, r.counts):
            lines.append(f"{low:.6g}\t{high:.6g}\t{int(count)}")
        return "\n".join(lines) + "\n"

    def copy(self) -> str:
        text = self.text()
        clipboard.copy_text(text)
        return text


# =========================================================================== flooding
class _FloodPreview(ImagePreview):
    """The Flooded picture: the image with the regions found in blue (two-colour flooding: blue on white), their
    perimeters in yellow and their centres as red crosses."""

    def __init__(self, size: int = 230, parent=None):
        super().__init__(size, parent)
        self.centres: list[tuple[float, float]] = []  # (row, col)

    def show_flood(self, z: np.ndarray, lut: np.ndarray, levels, labels: np.ndarray | None, perimeters: bool,
                   centres: list[tuple[float, float]], two_colours: bool = False) -> None:
        if labels is None:
            self._image = QtGui.QImage()
            self._shape = (0, 0)
            self.centres = []
            self.update()
            return
        z = np.asarray(z, dtype=float)
        lo, hi = levels
        scaled = np.clip((z - lo) / ((hi - lo) or 1.0), 0.0, 1.0)
        rgb = lut[(np.nan_to_num(scaled) * (len(lut) - 1)).astype(np.intp)][..., :3].astype(float)
        inside = labels > 0
        if two_colours:
            rgb[:] = 255.0
            rgb[inside] = (40, 90, 230)
        else:
            rgb[inside] = 0.35 * rgb[inside] + 0.65 * np.array([40.0, 110.0, 255.0])
        if perimeters:
            rgb[analysis.region_perimeters(labels)] = (255, 230, 0)
        rgb = np.ascontiguousarray(rgb.astype(np.uint8))
        rows, cols = z.shape
        self._shape = (rows, cols)
        pixels = rgb.tobytes()
        self._image = QtGui.QImage(pixels, cols, rows, 3 * cols, QtGui.QImage.Format.Format_RGB888).copy()
        self.centres = list(centres)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt name)
        super().paintEvent(event)
        if not self.centres or not self._shape[0]:
            return
        painter = QtGui.QPainter(self)
        painter.setPen(QtGui.QPen(QtGui.QColor(230, 20, 20), 1.4))
        frame = self._frame()
        rows, cols = self._shape
        for row, col in self.centres:
            x = frame.left() + (col + 0.5) / cols * frame.width()
            y = frame.top() + (row + 0.5) / rows * frame.height()
            painter.drawLine(QtCore.QPointF(x - 3, y), QtCore.QPointF(x + 3, y))
            painter.drawLine(QtCore.QPointF(x, y - 3), QtCore.QPointF(x, y + 3))


class FloodingDialog(QtWidgets.QDialog):
    """Flooding: the image (heights as shown) flooded to *Max. Height* — *Find Holes*: the regions below
    it; *Find Hills*: above it; *Find Intervals*: between *Min. Height* and *Max. Height* — regions smaller than
    *Min. Size* left out; *Ignore borders*: without those touching the edge; *Include hills in holes*: what a
    region encloses belongs to it; *View centers* / *View perimeters* on the Flooded picture.  *Info*: their
    number, the mean distance between first neighbours (centres), total area, volume and perimeter length, the
    area / perimeter ratio and the bearing ratio (the share of the image covered).  Histograms, fractal analysis
    (perimeter–area dimension), the table of the regions (Copy Data to Clipboard, Show All Holes), the centre map
    and the flooded image (Create Window) open as windows.  The window stays open beside the others."""

    open_dataset = QtCore.Signal(object, dict)
    status = QtCore.Signal(str)

    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Flooding — {window.dataset.name}")
        self.data = np.asarray(window.displayed_data(), dtype=float)
        self.base = window.processed_dataset()[0]
        self.channel_index = window.combo_channel.currentIndex()
        self.name = window.dataset.name
        self.quantity = window.displayed_quantity()
        self.pixel = _pixel(window)
        self.length_unit = _length_unit(window)
        x0, y0, _w, _h = window.plot.extent
        self.frame_origin = (x0, y0)
        self.colormap, self.reverse = window.colormap_name, window.reversed_colours
        self.lut = colormaps.lookup_table(self.colormap, reverse=self.reverse)
        self.levels = analysis_levels(self.data)
        self.result: analysis.Flooding | None = None
        finite = self.data[np.isfinite(self.data)]
        low, high = (float(finite.min()), float(finite.max())) if finite.size else (0.0, 1.0)
        self.height_factor, self.height_unit = prefixed_unit(max(abs(low), abs(high)), self.quantity[1])
        self.area_factor, self.area_unit = self._area_scale()
        settings = QtWidgets.QGroupBox("Settings")
        settings_layout = QtWidgets.QGridLayout(settings)
        self.chk_centres = QtWidgets.QCheckBox()
        self.chk_borders = QtWidgets.QCheckBox()
        self.chk_perimeters = QtWidgets.QCheckBox()
        self.chk_fill = QtWidgets.QCheckBox()
        for row, (text, box) in enumerate((("View centers", self.chk_centres), ("Ignore borders", self.chk_borders),
                                           ("View perimeters", self.chk_perimeters),
                                           ("Include hills in holes", self.chk_fill))):
            settings_layout.addWidget(QtWidgets.QLabel(text), row, 0)
            settings_layout.addWidget(box, row, 1)
        self.mode_radios = {}
        for row, (key, text) in enumerate(analysis.FLOOD_MODES.items(), start=4):
            radio = QtWidgets.QRadioButton(text)
            settings_layout.addWidget(radio, row, 0, 1, 2)
            self.mode_radios[key] = radio
        self.mode_radios["holes"].setChecked(True)
        self.spin_size = self._spin(f"Min. Size ({self.area_unit}):" if self.area_unit else "Min. Size:")
        self.spin_max = self._spin(f"Max. Height ({self.height_unit}):")
        self.spin_min = self._spin(f"Min. Height ({self.height_unit}):")
        self.spin_size.setValue(self.pixel[0] * self.pixel[1] / self.area_factor)  # one pixel
        self.spin_max.setValue((low + high) / 2 / self.height_factor)
        self.spin_min.setValue(low / self.height_factor)
        values = QtWidgets.QFormLayout()
        values.addRow(self.spin_size.label, self.spin_size)
        values.addRow(self.spin_max.label, self.spin_max)
        values.addRow(self.spin_min.label, self.spin_min)
        info = QtWidgets.QGroupBox("Info")
        info_layout = QtWidgets.QFormLayout(info)
        self.info: dict[str, QtWidgets.QLabel] = {}
        for key, text in (("count", "Number of Holes"), ("neighbours", "First neighbours distance"),
                          ("area", "Holes area"), ("volume", "Holes volume"), ("perimeter", "Total Length Perimeters"),
                          ("ratio", "Area-Perimeter Ratio"), ("bearing", "Bearing Ratio")):
            label = QtWidgets.QLabel()
            label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
            info_layout.addRow(text, label)
            self.info[key] = label
        self.info_names = {key: info_layout.labelForField(label) for key, label in self.info.items()}
        self.actual = ImagePreview(230)
        self.actual.set_data(self.data, self.lut, levels=self.levels)
        self.flooded = _FloodPreview(230)
        self.btn_histograms = {}
        histograms = QtWidgets.QVBoxLayout()
        for key, text in (("volume", "Volume Histogram"), ("perimeter", "Perimeter Histogram"),
                          ("max_height", "Maximum Height Histogram"), ("average_height", "Average Height Histogram"),
                          ("area", "Area Histogram")):
            button = QtWidgets.QPushButton(text)
            button.clicked.connect(lambda *_args, k=key: self.open_histogram(k))
            histograms.addWidget(button)
            self.btn_histograms[key] = button
        self.btn_fractal = QtWidgets.QPushButton("Fractal Analysis")
        histograms.addWidget(self.btn_fractal)
        actions = QtWidgets.QVBoxLayout()
        self.btn_copy = QtWidgets.QPushButton("Copy Data to Clipboard")
        self.btn_all = QtWidgets.QPushButton("Show All Holes")
        self.btn_centres = QtWidgets.QPushButton("Create Center Map")
        self.btn_window = QtWidgets.QPushButton("Create Window")
        self.btn_apply = QtWidgets.QPushButton("Apply")
        self.btn_exit = QtWidgets.QPushButton("Exit")
        for button in (self.btn_copy, self.btn_all, self.btn_centres, self.btn_window, self.btn_apply, self.btn_exit):
            actions.addWidget(button)
        left = QtWidgets.QVBoxLayout()
        left.addWidget(settings)
        left.addLayout(values)
        left.addWidget(info, 1)
        pictures = QtWidgets.QGridLayout()
        for column, (text, picture) in enumerate((("Actual", self.actual), ("Flooded", self.flooded))):
            label = QtWidgets.QLabel(text)
            label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            pictures.addWidget(label, 0, column)
            pictures.addWidget(picture, 1, column, QtCore.Qt.AlignmentFlag.AlignHCenter)
        pictures.addLayout(histograms, 2, 0)
        pictures.addLayout(actions, 2, 1)
        pictures.setRowStretch(1, 1)
        layout = QtWidgets.QHBoxLayout(self)
        layout.addLayout(left)
        layout.addLayout(pictures, 1)
        for radio in self.mode_radios.values():
            radio.toggled.connect(self._mode_changed)
        for box in (self.chk_centres, self.chk_perimeters):
            box.toggled.connect(self._show)
        self.btn_fractal.clicked.connect(self.fractal_analysis)
        self.btn_copy.clicked.connect(self.copy)
        self.btn_all.clicked.connect(self.show_all)
        self.btn_centres.clicked.connect(lambda: self.open_dataset.emit(self.centre_map(), self._state()))
        self.btn_window.clicked.connect(lambda: self.open_dataset.emit(self.flooded_image(), self._state()))
        self.btn_apply.clicked.connect(self.apply)
        self.btn_exit.clicked.connect(self.close)
        self._mode_changed()
        self._update_buttons()

    # -- helpers ------------------------------------------------------------------
    def _area_scale(self) -> tuple[float, str]:
        """(SI value of one area unit shown, its name): nm², µm² for lengths in m."""
        text = area_text(self.pixel[0] * self.pixel[1] * self.data.size, self.length_unit)
        name = text.split(" ", 1)[1] if " " in text else ""
        return {"nm²": 1e-18, "µm²": 1e-12, "mm²": 1e-6}.get(name, 1.0), name

    def _spin(self, label: str) -> QtWidgets.QDoubleSpinBox:
        spin = QtWidgets.QDoubleSpinBox()
        spin.setDecimals(5)
        spin.setRange(-1e12, 1e12)
        spin.label = label
        return spin

    def mode(self) -> str:
        return next(key for key, radio in self.mode_radios.items() if radio.isChecked())

    def _mode_changed(self, *_args) -> None:
        mode = self.mode()
        self.spin_min.setEnabled(mode == "intervals")
        self.chk_fill.setEnabled(mode != "intervals")
        noun = {"holes": "Holes", "hills": "Hills", "intervals": "Regions"}[mode]
        for key, text in (("count", f"Number of {noun}"), ("area", f"{noun} area"), ("volume", f"{noun} volume")):
            self.info_names[key].setText(text)
        self.btn_all.setText(f"Show All {noun}")

    def _state(self) -> dict:
        return {"colormap": self.colormap, "palette": colormaps.colormap_state(self.colormap), "reverse": self.reverse}

    def _update_buttons(self) -> None:
        found = self.result is not None and self.result.count > 0
        for button in [*self.btn_histograms.values(), self.btn_fractal, self.btn_copy, self.btn_all, self.btn_centres,
                       self.btn_window]:
            button.setEnabled(found)

    def _height(self, value: float) -> str:
        return f"{value / self.height_factor:.5g} {self.height_unit}".strip()

    def _volume_unit(self) -> str:
        return "·".join(u for u in (self.height_unit, self.area_unit) if u)

    # -- flooding -----------------------------------------------------------------
    def apply(self) -> analysis.Flooding:
        """Apply: the regions with the settings chosen, the Flooded picture and the Info."""
        mode = self.mode()
        self.result = analysis.flood(self.data, self.pixel, level=self.spin_max.value() * self.height_factor,
                                     mode=mode, low=self.spin_min.value() * self.height_factor,
                                     min_area=self.spin_size.value() * self.area_factor,
                                     ignore_borders=self.chk_borders.isChecked(),
                                     fill_hills=self.chk_fill.isChecked() and mode != "intervals",
                                     frame=self.frame_origin)
        r = self.result
        length = self.length_unit
        total_area, perimeter = float(r.area.sum()), float(r.perimeter.sum())
        self.info["count"].setText(str(r.count))
        distance = r.nearest_distance()
        self.info["neighbours"].setText(format_quantity(distance, length, 5) if math.isfinite(distance) else "—")
        self.info["area"].setText(f"{total_area / self.area_factor:.5g} {self.area_unit}".strip())
        self.info["volume"].setText(f"{float(r.volume.sum()) / self.area_factor / self.height_factor:.5g} "
                                    f"{self._volume_unit()}".strip())
        self.info["perimeter"].setText(format_quantity(perimeter, length, 5))
        ratio = total_area / perimeter if perimeter > 0 else math.nan
        self.info["ratio"].setText(format_quantity(ratio, length, 5) if math.isfinite(ratio) else "—")
        self.info["bearing"].setText(f"{100 * r.bearing_ratio():.4g} %")
        self._show()
        self._update_buttons()
        noun = {"holes": "holes", "hills": "hills", "intervals": "regions"}[mode]
        self.status.emit(f"Flooding: {r.count} {noun}, {self.info['area'].text()}, bearing ratio "
                         f"{self.info['bearing'].text()}")
        return r

    def _centres_rc(self) -> list[tuple[float, float]]:
        """The centres in pixels (row, col) of the picture."""
        r = self.result
        rows, _cols = self.data.shape
        dy, dx = self.pixel
        x0, y0 = self.frame_origin
        return [(rows - (y - y0) / dy - 0.5, (x - x0) / dx - 0.5) for x, y in zip(r.centre_x, r.centre_y)]

    def _show(self, *_args) -> None:
        if self.result is None:
            self.flooded.show_flood(self.data, self.lut, self.levels, None, False, [])
            return
        self.flooded.show_flood(self.data, self.lut, self.levels, self.result.labels, self.chk_perimeters.isChecked(),
                                self._centres_rc() if self.chk_centres.isChecked() else [],
                                representation.current().two_colour_flooding)

    # -- results --------------------------------------------------------------------
    def table(self) -> str:
        """The regions as a tab-separated table (Copy Data to Clipboard)."""
        r = self.result
        if r is None:
            return ""
        largest = float(np.nanmax(np.abs(np.concatenate([r.centre_x, r.centre_y])))) if r.count else 0.0
        l_factor, l_unit = prefixed_unit(largest, self.length_unit)
        header = ["Number", f"X ({l_unit})", f"Y ({l_unit})", f"Area ({self.area_unit})",
                  f"Perimeter ({l_unit})", f"Volume ({self._volume_unit()})",
                  f"Maximum height ({self.height_unit})", f"Average height ({self.height_unit})"]
        lines = ["\t".join(header)]
        for k in range(r.count):
            lines.append("\t".join(f"{v:.6g}" for v in (
                k + 1, r.centre_x[k] / l_factor, r.centre_y[k] / l_factor, r.area[k] / self.area_factor,
                r.perimeter[k] / l_factor, r.volume[k] / self.area_factor / self.height_factor,
                r.max_height[k] / self.height_factor, r.average_height[k] / self.height_factor)))
        return "\n".join(lines) + "\n"

    def copy(self) -> str:
        text = self.table()
        clipboard.copy_text(text)
        self.status.emit(f"Copied the {self.result.count} regions to the clipboard")
        return text

    def show_all(self) -> QtWidgets.QDialog:
        """Show All Holes: a table of every region found."""
        text = self.table().splitlines()
        dialog = QtWidgets.QDialog(self)
        # ("All Holes", "All Islands": from the button's English text — File ▸ Settings ▸ Language)
        what = language.source_text(self.btn_all).replace("&", "").replace("Show ", "")
        dialog.setWindowTitle(f"{language.tr(what)} — {self.name}")
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        header, rows = text[0].split("\t"), [line.split("\t") for line in text[1:]]
        table = QtWidgets.QTableWidget(len(rows), len(header))
        table.setHorizontalHeaderLabels(header)
        table.verticalHeader().hide()
        table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        for i, row in enumerate(rows):
            for j, value in enumerate(row):
                item = QtWidgets.QTableWidgetItem()
                item.setData(QtCore.Qt.ItemDataRole.DisplayRole, float(value))
                table.setItem(i, j, item)
        table.setSortingEnabled(True)
        table.resizeColumnsToContents()
        layout = QtWidgets.QVBoxLayout(dialog)
        layout.addWidget(table)
        dialog.resize(760, 420)
        dialog.show()
        return dialog

    def histogram_dataset(self, key: str) -> SpectrumData:
        """A histogram of the regions' areas, volumes, perimeters, maximum or average heights, as curves."""
        r = self.result
        length = self.length_unit
        values, unit, scale = {
            "area": (r.area, self.area_unit, self.area_factor),
            "volume": (r.volume, self._volume_unit(), self.area_factor * self.height_factor),
            "perimeter": (r.perimeter, length, 1.0),
            "max_height": (r.max_height, self.height_unit, self.height_factor),
            "average_height": (r.average_height, self.height_unit, self.height_factor)}[key]
        title = {"area": "Area", "volume": "Volume", "perimeter": "Perimeter", "max_height": "Maximum height",
                 "average_height": "Average height"}[key]
        shown = np.asarray(values, dtype=float) / scale  # (perimeters stay in SI: the axis takes their prefix)
        bins = int(min(50, max(5, round(math.sqrt(max(r.count, 1)) * 2))))
        counts, edges = np.histogram(shown, bins=bins)
        centres = (edges[:-1] + edges[1:]) / 2
        x_unit = unit
        noun = {"holes": "holes", "hills": "hills", "intervals": "regions"}[r.mode]
        return SpectrumData(name=f"{self.name} ({title.lower()} histogram)", source_path=self.base.source_path,
                            source_format="Flooding", x=Axis(name=title, unit=x_unit, values=centres),
                            channels=[Channel(name=f"Number of {noun}", unit="", data=counts.astype(float))],
                            info={"Flooding of": self.name, "Regions": r.count, "Intervals": bins})

    def open_histogram(self, key: str) -> None:
        self.open_dataset.emit(self.histogram_dataset(key), {"shown": [True]})

    def fractal_analysis(self) -> float:
        """Fractal Analysis: the perimeter–area dimension D (log perimeter against log area of the regions), shown
        with its plot (log₁₀ perimeter against log₁₀ area) in a new window."""
        r = self.result
        dimension, used = r.fractal_dimension()
        keep = (r.area > 2 * r.extra["pixel_area"]) & (r.perimeter > 0)
        order = np.argsort(r.area[keep])
        if used >= 2:
            dataset = SpectrumData(
                name=f"{self.name} (fractal analysis)", source_path=self.base.source_path, source_format="Flooding",
                x=Axis(name=f"log10 area ({self.area_unit})", unit="",
                       values=np.log10(r.area[keep][order] / self.area_factor)),
                channels=[Channel(name="log10 perimeter (m)", unit="", data=np.log10(r.perimeter[keep][order]))],
                info={"Fractal dimension": f"{dimension:.4g}", "Regions": used})
            self.open_dataset.emit(dataset, {"shown": [True]})
        text = (f"Fractal dimension (perimeter–area): D = {dimension:.4g} from {used} regions"
                if math.isfinite(dimension) else "Fractal analysis needs at least 2 regions of more than 2 pixels")
        self.status.emit(text)
        QtWidgets.QMessageBox.information(self, "Fractal Analysis", text)
        return dimension

    def flooded_image(self) -> ImageData:
        """Create Window: the image flooded (the regions at the flooding level: water in the holes, hills cut) and
        the regions' numbers, as an image of two channels."""
        r = self.result
        values = np.where(r.labels > 0, r.level, self.data)
        name, unit = self.quantity
        channel = self.base.channels[self.channel_index]
        flooded = dataclasses.replace(channel, name=f"{name} flooded", unit=unit, data=values,
                                      meta={**channel.meta, "Processing": f"flooded to {self._height(r.level)}"})
        regions = Channel(name="Regions", unit="", data=r.labels.astype(float), meta={"Processing": "flooding regions"})
        return dataclasses.replace(self.base, name=f"{self.name} (flooded)", channels=[flooded, regions])

    def centre_map(self) -> ImageData:
        """Create Center Map: an image with 1 at the pixel of each region's centre, 0 elsewhere."""
        rows, cols = self.data.shape
        values = np.zeros((rows, cols))
        for row, col in self._centres_rc():
            values[int(min(max(round(row), 0), rows - 1)), int(min(max(round(col), 0), cols - 1))] = 1.0
        channel = Channel(name="Centres", unit="", data=values, meta={"Processing": "flooding: centre map"})
        return dataclasses.replace(self.base, name=f"{self.name} (center map)", channels=[channel])


# ====================================================================== image to curve
def image_to_curves(window) -> SpectrumData:
    """Image to curve: every line (row) of the image as shown (its processing, relative Z) as a curve
    against X — the first curve the bottom line (as Curve to image takes them)."""
    ds: ImageData = window.dataset
    data = np.asarray(window.displayed_data(), dtype=float)
    rows, cols = data.shape
    name, unit = window.displayed_quantity()
    x0, y0, width, height = window.plot.extent
    if ds.axes:
        x_axis = Axis(name=ds.axes[0].name, unit=ds.axes[0].unit, values=np.array(ds.axes[0].values, dtype=float))
        y_values, y_name, y_unit = ds.axes[1].values, ds.axes[1].name, ds.axes[1].unit
    else:
        x_unit = window.frame()[1]
        x_axis = Axis(name="X", unit=x_unit, values=x0 + (np.arange(cols) + 0.5) * width / cols)
        y_values, y_name, y_unit = y0 + (np.arange(rows) + 0.5) * height / rows, "Y", x_unit
    channels = []
    for k in range(rows):  # from the bottom line up
        row = rows - 1 - k
        channels.append(Channel(name=f"Line {k}", unit=unit, data=data[row].copy(),
                                meta={"Signal": name, y_name: format_quantity(float(y_values[k]), y_unit, 5)}))
    earlier = " → ".join(t for t in (window.earlier_processing(), window.processing_text()) if t)
    info = {"Lines of": f"{ds.name}: {ds.channels[window.combo_channel.currentIndex()].label}", "Lines": rows}
    if earlier:
        info["Processed before"] = earlier
    return SpectrumData(name=f"{ds.name} (lines)", source_path=ds.source_path, source_format="Image to curve",
                        channels=channels, x=x_axis, info=info)
