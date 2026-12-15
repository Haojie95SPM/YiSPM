# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Process ▸ Centred Zoom (Image tool bar: its own button, right of Zoom, Polygon zoom in its list; user's wish):
an area of the size typed, about a centre, cut out of the image into a new window — as Zoom does with an area
dragged with the mouse, on the same windows (images and
movies; the maps of grid, QPI and gate imaging windows; of line, gate dependent STS and dispersion windows) and with
the same result (:meth:`.MainWindow._zoom_drawn`: the map as displayed, every channel; a grid's spectra as a new grid,
a line's as a new line).

* The size along X and along Y, each its own (a rectangle), in the units of the map's axes (an image: nm; a line
  spectroscopy: distance and bias...); at first half the image along each.
* The centre: the image's at first, or typed, or **Click on the image** — a click (or a drag) on the map puts the
  centre there (a right click ends it) —, or **the area dragged on the image** (user's wish): while the window is
  open, the dashed rectangle is moved with the left mouse button (the pointer, over it, the four arrows), its centre
  and the window's numbers following it as it goes.  Its **sides** are dragged too (user's wish: a rectangle or a
  square as wished): a press on a side takes it (the pointer ↔ or ↕; at a corner both sides), which then reaches as far
  from the centre as the mouse — that side alone (*Set each side* chosen if it was not), or, with **Shift**, both
  sides of that axis together, symmetric about the centre; a side does not cross the centre.
* **Symmetric about the centre** (half the size on each side, at first), or **Set each side**: how far the area
  reaches from the centre towards −X, +X, −Y and +Y (the rows "−" and "+" under the columns X and Y).
* **Keep square** (user's wish; off at first, and only on a frame — an image, the map of a grid, QPI or gate imaging
  stack: X and Y in one unit): the size along Y follows the size along X and back, in that unit — typed (Set each
  side: the other axis' sides in proportion, :func:`fit_sides`), or the sides dragged on the image (a corner: the
  other axis' side dragged too, the opposite corner kept) —, and the area takes as many pixels along each axis
  (:func:`snapped_region` with ``whole``); off, each its own.
* The area is shown on the map as it is set: the blue cross at its centre and a dashed rectangle around the pixels it
  takes (as Zoom draws them) — its edges snapped to the nearest pixel edges (:func:`snapped_region`: a size of n pixels
  takes n pixels) and cut at the image's (said in the window).  **OK** opens it and closes the window, **Apply** opens
  it and keeps the window for another area.

* :func:`area_rect`          - the area from its centre and how far it reaches on each side
* :func:`snapped_region`     - the pixels it takes
* :func:`fit_sides`          - Keep square: the sides of an axis made to reach a size
* :class:`CentredZoomDialog` - the window
"""

from __future__ import annotations

import math

from PySide6 import QtCore, QtWidgets

from ..core.units import format_quantity, parse_unit, prefixed_unit
from .image_tools import ZOOM_MINIMUM, zoom_area_items

EDGE_TOLERANCE = 1e-6  # pixels: an edge this near half a pixel is rounded as exactly there (float errors)
SIDE_REACH = 6         # screen pixels: a press this near a side of the area takes that side (near a corner: both)
SIDES = ("minus_x", "plus_x", "minus_y", "plus_y")


def area_rect(cx: float, cy: float, minus_x: float, plus_x: float, minus_y: float, plus_y: float) -> QtCore.QRectF:
    """The area (axis units) about the centre (``cx``, ``cy``), reaching ``minus_x`` towards −X, ``plus_x`` towards +X,
    ``minus_y`` towards −Y and ``plus_y`` towards +Y (lengths ≥ 0)."""
    return QtCore.QRectF(cx - minus_x, cy - minus_y, minus_x + plus_x, minus_y + plus_y)


def snapped_region(plot, rect: QtCore.QRectF, whole: bool = False) -> tuple[list[int] | None, bool]:
    """The pixels of the map ``plot`` (an :class:`.ImagePlot`) the area ``rect`` (axis units) takes — its edges snapped
    to the nearest pixel edges, so that a size of n pixels takes n pixels and not n + 1 for a rounding — as
    [row0, row1, col0, col1] (ends excluded, row 0 = the first data row, as :meth:`.ImagePlot.pixel_region`); and
    whether the area reached beyond the image (it is cut at its edges).  None: the area takes no pixel.

    ``whole`` (Keep square): along each axis, the whole number of pixels nearest to the area's size, about its middle —
    so that a square of 125.6 pixels takes 126 × 126 wherever it is, where its edges each to the nearest pixel edge
    could take 125 along one axis and 126 along the other (the same pixels when the size is a whole number of
    pixels)."""
    data = plot.data
    if data is None:
        return None, False
    x0, y0, w, h = (float(v) for v in plot.extent)
    rows, cols = data.shape
    if not (w and h and rows and cols):
        return None, False

    def edges(low: float, high: float, start: float, length: float, count: int) -> tuple[int, int, bool]:
        a, b = sorted((v - start) / length * count for v in (low, high))  # (in pixels)
        if whole:
            n = math.floor(b - a + 0.5 + EDGE_TOLERANCE)
            first = math.floor((a + b) / 2 - n / 2 + 0.5 + EDGE_TOLERANCE)
            ends = (first, first + n)
        else:
            ends = (math.floor(a + 0.5 + EDGE_TOLERANCE), math.floor(b + 0.5 + EDGE_TOLERANCE))
        return max(ends[0], 0), min(ends[1], count), ends[0] < 0 or ends[1] > count

    rect = rect.normalized()
    col0, col1, cut_x = edges(rect.left(), rect.right(), x0, w, cols)
    bottom0, bottom1, cut_y = edges(rect.top(), rect.bottom(), y0, h, rows)  # (counted from y0)
    cut = cut_x or cut_y
    if col1 - col0 < 1 or bottom1 - bottom0 < 1:
        return None, cut
    # (the pixels themselves, a quarter of a pixel inside their edges: pixel_region gives them in its own row order)
    dx, dy = w / cols, h / rows
    inner = QtCore.QRectF(QtCore.QPointF(x0 + (col0 + 0.25) * dx, y0 + (bottom0 + 0.25) * dy),
                          QtCore.QPointF(x0 + (col1 - 0.25) * dx, y0 + (bottom1 - 0.25) * dy))
    return plot.pixel_region(inner.normalized()), cut


def fit_sides(minus: float, plus: float, size: float, length: float, keep: str | None = None) -> tuple[float, float]:
    """Keep square, Set each side: how far an axis' area reaches towards − and + (``minus``, ``plus``) made to reach
    ``size`` in all — the side ``keep`` ("minus" or "plus": a corner dragged, the opposite one kept) left as it is when
    the other can take the rest, else both in proportion (halves when both are 0) —, each at most ``length`` (the
    image's along the axis: so at most twice that in all)."""
    size = min(max(size, 0.0), 2 * length)
    if keep == "minus" and 0.0 <= size - minus <= length:
        return minus, size - minus
    if keep == "plus" and 0.0 <= size - plus <= length:
        return size - plus, plus
    total = minus + plus
    new_minus = min(size * (minus / total if total > 0 else 0.5), length)
    new_plus = min(size - new_minus, length)
    return size - new_plus, new_plus


class CentredZoomDialog(QtWidgets.QDialog):
    """Centred zoom of the map of ``window`` (see the module): not modal, so that the centre can be clicked on the image;
    ``busy(plot)``: another mouse tool uses the map (its clicks are then left to it)."""

    zoom = QtCore.Signal(list)    # [row0, row1, col0, col1]: the pixels of the area to open (OK, Apply)
    status = QtCore.Signal(str)   # a message for the status bar

    def __init__(self, window, parent=None, busy=None):
        super().__init__(parent)
        self.window = window
        self.plot = window.map_plot()
        self._busy = busy or (lambda plot: False)
        self._viewport = self.plot.viewport()
        self._dragging = False      # the centre dragged on the image (Click on the image)
        # the area dragged: (what — ("move",) or its sides —, its centre and the mouse at first)
        self._moving: tuple[tuple[str, ...], QtCore.QPointF, QtCore.QPointF] | None = None
        self._cursor_set = False
        self._hover_cursor: QtCore.Qt.CursorShape | None = None  # (over the area: what a press would take)
        self._syncing = False
        self._cleaned = False
        self._last_axis = 0  # the axis typed in or dragged last (0: X, 1: Y): Keep square makes the other follow it
        dataset = getattr(window, "dataset", None)
        name = getattr(dataset, "name", "")
        self.setWindowTitle(f"Centred zoom — {name}" if name else "Centred zoom")
        x0, y0, w, h = (float(v) for v in self.plot.extent)
        rows, cols = self.plot.data.shape
        self.bounds = QtCore.QRectF(x0, y0, w, h).normalized()
        self.counts = (cols, rows)
        self.pixel = (abs(w) / cols, abs(h) / rows)  # (axis units)
        # per axis: (name, factor, unit shown) — the spin boxes in a prefixed unit (nm, mV...), the values in SI
        self.axes = []
        for key, length in (("x", abs(w)), ("y", abs(h))):
            axis_name, unit = self.plot.labels[key]
            factor, shown = prefixed_unit(length, unit) if unit and unit != "px" else (1.0, unit or "")
            self.axes.append((axis_name or key.upper(), factor, shown))
        self.lengths = lengths = (abs(w), abs(h))

        # ---- the size, the centre, how far the area reaches on each side (columns X and Y)
        self.size = [self._spin(k, self.pixel[k], 2 * lengths[k], "The length of the area along " + self.axes[k][0])
                     for k in (0, 1)]
        self._size_ranges = [(spin.minimum(), spin.maximum()) for spin in self.size]  # (Keep square off)
        self.centre = [self._spin(k, (self.bounds.left(), self.bounds.top())[k],
                                  (self.bounds.right(), self.bounds.bottom())[k],
                                  "The centre of the area along " + self.axes[k][0]) for k in (0, 1)]
        self.minus = [self._spin(k, 0.0, lengths[k], f"How far the area reaches from the centre towards lower "
                                                     f"{self.axes[k][0]} (−{'XY'[k]})") for k in (0, 1)]
        self.plus = [self._spin(k, 0.0, lengths[k], f"How far the area reaches from the centre towards higher "
                                                    f"{self.axes[k][0]} (+{'XY'[k]})") for k in (0, 1)]
        middle = self.bounds.center()
        for k in (0, 1):  # at first: half the image (whole pixels), about its centre
            half = max(ZOOM_MINIMUM, round(self.counts[k] / 2)) * self.pixel[k]
            self.size[k].setValue(half / self.axes[k][1])
            self.centre[k].setValue((middle.x(), middle.y())[k] / self.axes[k][1])
        self.btn_image_centre = QtWidgets.QPushButton("Centre of the image")
        self.btn_image_centre.setToolTip("Put the centre of the area at the centre of the image")
        self.btn_pick = QtWidgets.QPushButton("Click on the image")
        self.btn_pick.setCheckable(True)
        self.btn_pick.setToolTip("On: a click on the image puts the centre of the area there (drag to move it); "
                                 "a right click on the image, or this button again, ends")
        self.radio_symmetric = QtWidgets.QRadioButton("Symmetric about the centre")
        self.radio_symmetric.setToolTip("The area reaches half its size on each side of the centre")
        self.radio_sides = QtWidgets.QRadioButton("Set each side")
        self.radio_sides.setToolTip("How far the area reaches from the centre towards −X, +X, −Y and +Y, each its "
                                    "own (the rows − and +)")
        self.radio_symmetric.setChecked(True)
        # Keep square (user's wish): on frames only, off at first
        self.check_square = QtWidgets.QCheckBox("Keep square")
        self.can_square = self._one_frame()
        if self.can_square:
            self.check_square.setToolTip("On: the area stays a square — its size along Y follows its size along X and "
                                         "back (typed, or its sides dragged on the image) — and takes as many pixels "
                                         "along each; off: each its own")
        else:
            self.check_square.setEnabled(False)
            self.check_square.setToolTip("Keep square: only on maps whose X and Y are in one unit (an image, the map "
                                         "of a grid), not on this one")
        self.result = QtWidgets.QLabel()
        self.result.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.warning = QtWidgets.QLabel("Beyond the image: cut at its edges")
        self.warning.setToolTip("The area reaches beyond the image: the new image is the part of it on the image")
        self.warning.setVisible(False)

        grid = QtWidgets.QGridLayout()
        for k in (0, 1):
            header = QtWidgets.QLabel(self.axes[k][0])
            header.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            grid.addWidget(header, 0, k + 1)
        for row, (label, spins) in zip((1, 3), (("Size", self.size), ("Centre", self.centre))):
            grid.addWidget(QtWidgets.QLabel(label), row, 0)
            for k, spin in enumerate(spins):
                grid.addWidget(spin, row, k + 1)
        grid.addWidget(self.check_square, 2, 1, 1, 2)  # (under the sizes it binds)
        centre_row = QtWidgets.QHBoxLayout()
        centre_row.addWidget(self.btn_image_centre)
        centre_row.addWidget(self.btn_pick)
        centre_row.addStretch(1)
        grid.addLayout(centre_row, 4, 1, 1, 2)
        sides_row = QtWidgets.QHBoxLayout()
        sides_row.addWidget(self.radio_symmetric)
        sides_row.addWidget(self.radio_sides)
        sides_row.addStretch(1)
        grid.addLayout(sides_row, 5, 0, 1, 3)
        for row, (label, spins) in enumerate((("−", self.minus), ("+", self.plus)), start=6):
            sign = QtWidgets.QLabel(label)
            sign.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
            grid.addWidget(sign, row, 0)
            for k, spin in enumerate(spins):
                grid.addWidget(spin, row, k + 1)
        grid.addWidget(QtWidgets.QLabel("New image"), 8, 0)
        grid.addWidget(self.result, 8, 1, 1, 2)
        grid.addWidget(self.warning, 9, 1, 1, 2)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 1)
        self.buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                                  | QtWidgets.QDialogButtonBox.StandardButton.Apply
                                                  | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setToolTip(
            "Open the area in a new window and close this one")
        self.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Apply).setToolTip(
            "Open the area in a new window and keep this one open for another area")
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(grid)
        layout.addWidget(self.buttons)

        # ---- the area on the map: the blue cross at its centre, the pixels it takes (dashed), as Zoom draws them
        self._items = zoom_area_items(self.plot)
        for k in (0, 1):
            for spin in (self.size[k], self.minus[k], self.plus[k]):
                spin.valueChanged.connect(lambda _value, k=k: self._changed(k))
            self.centre[k].valueChanged.connect(lambda _value: self._changed())
        self.radio_symmetric.toggled.connect(self._mode_changed)
        self.check_square.toggled.connect(self._square_toggled)
        self.btn_image_centre.clicked.connect(lambda: self.set_centre(self.bounds.center()))
        self.btn_pick.toggled.connect(self._pick_toggled)
        self.buttons.accepted.connect(lambda: self.apply(close=True))
        self.buttons.rejected.connect(self.reject)
        self.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Apply).clicked.connect(
            lambda: self.apply(close=False))
        self._viewport.installEventFilter(self)
        self.finished.connect(self._clean_up)
        window.destroyed.connect(self.close)  # (its image closed: nothing to zoom)
        self._mode_changed()

    def _spin(self, axis: int, low: float, high: float, tip: str) -> QtWidgets.QDoubleSpinBox:
        """A length or a place along ``axis`` (0: X, 1: Y) in its unit shown, a pixel per step."""
        _name, factor, unit = self.axes[axis]
        pixel = self.pixel[axis] / factor
        decimals = max(2, min(8, 2 - math.floor(math.log10(pixel)))) if pixel > 0 else 3
        spin = QtWidgets.QDoubleSpinBox()
        spin.setDecimals(decimals)
        spin.setRange(low / factor, high / factor)
        spin.setSingleStep(pixel)
        spin.setSuffix(f" {unit}" if unit else "")
        spin.setToolTip(tip)
        return spin

    # ------------------------------------------------------------------ the area
    def symmetric(self) -> bool:
        return self.radio_symmetric.isChecked()

    def set_symmetric(self, symmetric: bool) -> None:
        (self.radio_symmetric if symmetric else self.radio_sides).setChecked(True)

    def _one_frame(self) -> bool:
        """X and Y are in one unit, the frame of an image (or of a grid's map, a QPI stack's...): a square is a square
        there — not on maps whose axes are their own (distance and bias, gate and bias, q and energy)."""
        own_axes = getattr(self.window, "own_axes", None)
        if own_axes is not None and own_axes():
            return False
        (_, x_unit), (_, y_unit) = self.plot.labels["x"], self.plot.labels["y"]
        return parse_unit(x_unit)[1] == parse_unit(y_unit)[1]

    def square(self) -> bool:
        """Keep square is on (see the module)."""
        return self.can_square and self.check_square.isChecked()

    def set_square(self, on: bool) -> None:
        self.check_square.setChecked(bool(on) and self.can_square)

    def _square_toggled(self, on: bool) -> None:
        """Keep square on: the size along the other axis made the size along the one changed last (X at first), both
        sizes then within what each axis can take; off: each its own again."""
        self._syncing = True
        try:
            if on and self.can_square:
                low, high = max(self.pixel), 2 * min(self.lengths)
                for spin, (_name, factor, _unit) in zip(self.size, self.axes):
                    spin.setRange(low / factor, high / factor)
            else:
                for spin, (low, high) in zip(self.size, self._size_ranges):
                    spin.setRange(low, high)
        finally:
            self._syncing = False
        self._changed()

    def _make_square(self, lead: int, keep: str | None = None) -> None:
        """Keep square: the size along the other axis made the size along ``lead`` (the axis typed in or dragged), in
        their unit — symmetric, its size; Set each side, its sides (:func:`fit_sides`: the side ``keep`` left as it is
        if it can be, else both in proportion) —; the size along ``lead`` brought down to what the other axis can
        take."""
        other = 1 - lead
        f_lead, f_other = self.axes[lead][1], self.axes[other][1]
        if self.symmetric():
            size = self.size[lead].value() * f_lead
            self.size[other].setValue(size / f_other)  # (the ranges of both: what a square can take)
            taken = self.size[other].value() * f_other
            if size - taken > 0.1 * self.pixel[lead]:
                self.size[lead].setValue(taken / f_lead)
            return
        size = (self.minus[lead].value() + self.plus[lead].value()) * f_lead
        minus, plus = fit_sides(self.minus[other].value() * f_other, self.plus[other].value() * f_other, size,
                                self.lengths[other], keep)
        self.minus[other].setValue(minus / f_other)
        self.plus[other].setValue(plus / f_other)
        if size - (minus + plus) > 0.1 * self.pixel[lead]:  # (the other axis reaches less far: so does this one)
            minus, plus = fit_sides(self.minus[lead].value() * f_lead, self.plus[lead].value() * f_lead, minus + plus,
                                    self.lengths[lead])
            self.minus[lead].setValue(minus / f_lead)
            self.plus[lead].setValue(plus / f_lead)

    def set_centre(self, point: QtCore.QPointF) -> None:
        """The centre of the area at ``point`` (axis units; kept on the image)."""
        x = min(max(point.x(), self.bounds.left()), self.bounds.right())
        y = min(max(point.y(), self.bounds.top()), self.bounds.bottom())
        self._set_values([(self.centre[0], x / self.axes[0][1]), (self.centre[1], y / self.axes[1][1])])

    def set_size(self, width: float, height: float) -> None:
        """The size of the area (axis units; symmetric about the centre; Keep square: the size along the axis changed
        last for both, X at first)."""
        self._set_values([(self.size[0], width / self.axes[0][1]), (self.size[1], height / self.axes[1][1])])

    def set_sides(self, minus_x: float, plus_x: float, minus_y: float, plus_y: float) -> None:
        """How far the area reaches on each side of the centre (axis units; Set each side)."""
        fx, fy = self.axes[0][1], self.axes[1][1]
        self._set_values([(self.minus[0], minus_x / fx), (self.plus[0], plus_x / fx),
                          (self.minus[1], minus_y / fy), (self.plus[1], plus_y / fy)])

    def _set_values(self, values, lead: int | None = None, keep: str | None = None) -> None:
        """The boxes set (``lead``, ``keep``: as :meth:`_changed` takes them), then the others following them."""
        self._syncing = True
        try:
            for spin, value in values:
                spin.setValue(value)
        finally:
            self._syncing = False
        self._changed(lead, keep)

    def area(self) -> QtCore.QRectF:
        """The area (axis units) as set."""
        fx, fy = self.axes[0][1], self.axes[1][1]
        cx, cy = self.centre[0].value() * fx, self.centre[1].value() * fy
        if self.symmetric():
            half_x, half_y = self.size[0].value() * fx / 2, self.size[1].value() * fy / 2
            return area_rect(cx, cy, half_x, half_x, half_y, half_y)
        return area_rect(cx, cy, self.minus[0].value() * fx, self.plus[0].value() * fx, self.minus[1].value() * fy,
                         self.plus[1].value() * fy)

    def region(self) -> tuple[list[int] | None, bool]:
        """The pixels the area takes, and whether it is cut at the image's edges (:func:`snapped_region`; Keep square:
        as many along each axis)."""
        return snapped_region(self.plot, self.area(), whole=self.square())

    def _mode_changed(self, *_args) -> None:
        """Symmetric: the size typed, the sides half of it; Set each side: the sides typed (from the halves at first),
        the size their sum."""
        symmetric = self.symmetric()
        for spin in self.size:
            spin.setEnabled(symmetric)
        for spin in (*self.minus, *self.plus):
            spin.setEnabled(not symmetric)
        self._changed()

    def _changed(self, lead: int | None = None, keep: str | None = None) -> None:
        """The other boxes follow the ones typed in: symmetric, the sides half the size; Set each side, the size their
        sum; Keep square, the other axis the size along ``lead`` — the axis typed in or dragged (None: the one changed
        last) —, ``keep`` its side kept (:meth:`_make_square`)."""
        if self._syncing:
            return
        if lead is not None:
            self._last_axis = lead
        self._syncing = True
        try:
            if self.square():
                self._make_square(self._last_axis, keep)
            for k in (0, 1):
                if self.symmetric():
                    half = self.size[k].value() / 2
                    self.minus[k].setValue(half)
                    self.plus[k].setValue(half)
                else:
                    self.size[k].setValue(self.minus[k].value() + self.plus[k].value())
        finally:
            self._syncing = False
        self._show()

    def _show(self) -> None:
        """The area on the map and its size in pixels (what the new image will be)."""
        region, cut = self.region()
        usable = region is not None and region[1] - region[0] >= ZOOM_MINIMUM and region[3] - region[2] >= ZOOM_MINIMUM
        for button in (QtWidgets.QDialogButtonBox.StandardButton.Ok, QtWidgets.QDialogButtonBox.StandardButton.Apply):
            self.buttons.button(button).setEnabled(usable)
        self.warning.setVisible(cut and region is not None)
        if region is None:
            self.result.setText("—")
        else:
            rows, cols = region[1] - region[0], region[3] - region[2]
            covered = self.plot.region_rect(region)
            (_, x_unit), (_, y_unit) = self.plot.labels["x"], self.plot.labels["y"]
            pixels = f"{cols} × {rows} px"
            if x_unit and y_unit and "px" not in (x_unit, y_unit):
                pixels = (f"{format_quantity(covered.width(), x_unit, 4)} × "
                          f"{format_quantity(covered.height(), y_unit, 4)}  ({pixels})")
            self.result.setText(pixels if usable else f"{pixels} — at least {ZOOM_MINIMUM} × {ZOOM_MINIMUM} px")
        vertical, horizontal, dark, light = self._items
        try:
            centre = QtCore.QPointF(self.centre[0].value() * self.axes[0][1], self.centre[1].value() * self.axes[1][1])
            vertical.setValue(centre.x())
            horizontal.setValue(centre.y())
            vertical.show()
            horizontal.show()
            for item in (dark, light):
                if region is None:
                    item.hide()
                else:
                    item.setRect(self.plot.region_rect(region).normalized())
                    item.show()
        except RuntimeError:  # (the image was closed)
            pass

    # ------------------------------------------------------------ zoom, close
    def apply(self, close: bool = False) -> list[int] | None:
        """OK (``close``) or Apply: the area opens in a new window (:attr:`zoom`); its pixels, or None if it takes
        too few."""
        region, _cut = self.region()
        if region is None or region[1] - region[0] < ZOOM_MINIMUM or region[3] - region[2] < ZOOM_MINIMUM:
            return None
        self.zoom.emit(list(region))
        if close:
            self.accept()
        return region

    def _clean_up(self, *_args) -> None:
        """The window closed: the area and the cross leave the map, its clicks go back to it."""
        if self._cleaned:
            return
        self._cleaned = True
        self._set_pick_cursor(False)
        self._set_hover_cursor(None)
        self._moving = None
        try:
            self._viewport.removeEventFilter(self)
            for item in self._items:
                self.plot.plot.vb.removeItem(item)
        except RuntimeError:  # (the image was closed)
            pass

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        self._clean_up()
        super().closeEvent(event)

    # ---------------------------------------------------- the centre clicked
    def picking(self, plot=None) -> bool:
        """Click on the image is on (on ``plot``, when given: the map of this window)."""
        try:
            return self.btn_pick.isChecked() and not self._cleaned and (plot is None or plot is self.plot)
        except RuntimeError:  # (closed)
            return False

    def set_picking(self, on: bool) -> None:
        self.btn_pick.setChecked(bool(on))

    def _pick_toggled(self, on: bool) -> None:
        self._dragging = False
        self._moving = None
        self._set_hover_cursor(None)
        self._set_pick_cursor(on)
        if on:
            self.status.emit("Centred zoom: click (or drag) on the image to put the centre of the area there; a right "
                             "click on the image ends")

    def _set_pick_cursor(self, on: bool) -> None:
        try:
            if on and not self._cursor_set:
                self._viewport.setCursor(QtCore.Qt.CursorShape.CrossCursor)
                self._cursor_set = True
            elif not on and self._cursor_set:
                self._viewport.unsetCursor()
                self._cursor_set = False
        except RuntimeError:  # (the image was closed)
            self._cursor_set = False

    def _view_point(self, event) -> QtCore.QPointF | None:
        """The axis coordinates of a mouse event on the map, None off the plot."""
        scene = self.plot.mapToScene(event.position().toPoint())
        box = self.plot.plot.vb
        return box.mapSceneToView(scene) if box.sceneBoundingRect().contains(scene) else None

    def area_on_image(self) -> QtCore.QRectF | None:
        """The dashed rectangle as drawn on the map (axis units: the pixels the area takes), None if it takes none."""
        region, _cut = self.region()
        return self.plot.region_rect(region).normalized() if region is not None else None

    def centre_point(self) -> QtCore.QPointF:
        """The centre of the area (axis units)."""
        return QtCore.QPointF(self.centre[0].value() * self.axes[0][1], self.centre[1].value() * self.axes[1][1])

    def _set_hover_cursor(self, shape: QtCore.Qt.CursorShape | None) -> None:
        """Over the area (Click on the image off): what a press takes — the four arrows (the area), ↔ or ↕ (a side), a
        diagonal (a corner); None: the image's pointer again."""
        if shape == self._hover_cursor or self._cursor_set:
            return
        try:
            if shape is not None:
                self._viewport.setCursor(shape)
            else:
                self._viewport.unsetCursor()
            self._hover_cursor = shape
        except RuntimeError:  # (the image was closed)
            self._hover_cursor = None

    def _screen_edges(self) -> dict[str, float] | None:
        """Where the sides of the area are on the screen (viewport pixels): "minus_x" / "plus_x" their X, "minus_y" /
        "plus_y" their Y (the sides towards lower and higher values of the axes); None without an area."""
        area = self.area_on_image()
        if area is None:
            return None
        box = self.plot.plot.vb

        def screen(x: float, y: float) -> QtCore.QPointF:
            return QtCore.QPointF(self.plot.mapFromScene(box.mapViewToScene(QtCore.QPointF(x, y))))

        middle = area.center()
        return {"minus_x": screen(area.left(), middle.y()).x(), "plus_x": screen(area.right(), middle.y()).x(),
                "minus_y": screen(middle.x(), area.top()).y(), "plus_y": screen(middle.x(), area.bottom()).y()}

    def hit(self, position: QtCore.QPointF) -> tuple[str, ...] | None:
        """What a press at ``position`` (viewport pixels) takes: the side of the area near it (:data:`SIDES`), both
        sides at a corner, ("move",) inside the area; None elsewhere."""
        edges = self._screen_edges()
        if edges is None:
            return None
        x, y = position.x(), position.y()
        left, right = sorted((edges["minus_x"], edges["plus_x"]))
        upper, lower = sorted((edges["minus_y"], edges["plus_y"]))
        if not (left - SIDE_REACH <= x <= right + SIDE_REACH and upper - SIDE_REACH <= y <= lower + SIDE_REACH):
            return None
        sides = []
        for pair, coordinate in ((("minus_x", "plus_x"), x), (("minus_y", "plus_y"), y)):
            near = min(pair, key=lambda side: abs(edges[side] - coordinate))
            if abs(edges[near] - coordinate) <= SIDE_REACH:
                sides.append(near)
        if sides:
            return tuple(sides)
        return ("move",) if left < x < right and upper < y < lower else None

    def _cursor_of(self, hit: tuple[str, ...] | None) -> QtCore.Qt.CursorShape | None:
        shapes = QtCore.Qt.CursorShape
        if hit is None:
            return None
        if hit == ("move",):
            return shapes.SizeAllCursor
        if len(hit) == 1:
            return shapes.SizeHorCursor if hit[0].endswith("_x") else shapes.SizeVerCursor
        edges = self._screen_edges()  # (a corner: the diagonal it lies on, as the screen shows it)
        x_side, y_side = hit
        dx = edges[x_side] - (edges["minus_x"] + edges["plus_x"]) / 2
        dy = edges[y_side] - (edges["minus_y"] + edges["plus_y"]) / 2
        return shapes.SizeFDiagCursor if dx * dy > 0 else shapes.SizeBDiagCursor

    def _on_pixel_edges(self, point: QtCore.QPointF) -> QtCore.QPointF:
        """``point`` (axis units) on the nearest edges between the map's pixels."""
        x0, y0, w, h = (float(v) for v in self.plot.extent)
        cols, rows = self.counts
        dx, dy = w / cols, h / rows
        return QtCore.QPointF(x0 + round((point.x() - x0) / dx) * dx, y0 + round((point.y() - y0) / dy) * dy)

    def _drag_sides(self, sides: tuple[str, ...], point: QtCore.QPointF, together: bool) -> None:
        """The ``sides`` of the area reaching as far from the centre as ``point`` (axis units; not across the centre):
        each alone, or (``together``: Shift) both sides of its axis, symmetric about the centre.  Keep square: the
        other axis follows the axis dragged — at a corner, the one reaching farther, the other's side dragged then
        following it alone (the opposite corner stays)."""
        fx, fy = self.axes[0][1], self.axes[1][1]
        centre = self.centre_point()
        point = self._on_pixel_edges(point)  # (the side moves pixel by pixel: what the zoom takes)
        reach = {"minus_x": centre.x() - point.x(), "plus_x": point.x() - centre.x(),
                 "minus_y": centre.y() - point.y(), "plus_y": point.y() - centre.y()}
        dragged = sorted({"xy".index(side[-1]) for side in sides})  # (the axes: 0 X, 1 Y)
        if together and self.symmetric():
            sizes = [self.size[0].value() * fx, self.size[1].value() * fy]
            for side in sides:
                sizes["xy".index(side[-1])] = 2 * abs(reach[side])
            lead = dragged[0] if len(dragged) == 1 else int(sizes[1] > sizes[0])
            self._set_values([(self.size[0], sizes[0] / fx), (self.size[1], sizes[1] / fy)], lead)
            return
        values = {"minus_x": self.minus[0].value() * fx, "plus_x": self.plus[0].value() * fx,
                  "minus_y": self.minus[1].value() * fy, "plus_y": self.plus[1].value() * fy}
        for side in sides:
            if together:
                axis = side[-1]
                values[f"minus_{axis}"] = values[f"plus_{axis}"] = abs(reach[side])
            else:
                values[side] = max(reach[side], 0.0)
        sizes = [values["minus_x"] + values["plus_x"], values["minus_y"] + values["plus_y"]]
        lead = dragged[0] if len(dragged) == 1 else int(sizes[1] > sizes[0])
        keep = None
        if len(dragged) == 2 and not together:  # (a corner: the other axis keeps its side not dragged)
            follower = next(side for side in sides if side[-1] == "xy"[1 - lead])
            keep = "plus" if follower.startswith("minus") else "minus"
        self._set_values([(self.minus[0], values["minus_x"] / fx), (self.plus[0], values["plus_x"] / fx),
                          (self.minus[1], values["minus_y"] / fy), (self.plus[1], values["plus_y"] / fy)], lead, keep)

    def _area_moved(self, event) -> bool:
        """The area dragged on the image (user's wish): a left press inside the dashed rectangle takes it, the mouse
        moves it — the centre (and the window's numbers) following —; a press on a side (a corner) takes that side
        (both), which then reaches as far as the mouse from the centre (:meth:`_drag_sides`; Shift: symmetric about
        it); the release leaves it there."""
        kind = event.type()
        if kind == QtCore.QEvent.Type.MouseMove:
            if self._moving is not None:
                what, start_centre, start_mouse = self._moving
                scene = self.plot.mapToScene(event.position().toPoint())
                point = self.plot.plot.vb.mapSceneToView(scene)  # (also beyond the plot: the centre kept on the image)
                if what == ("move",):
                    self.set_centre(start_centre + (point - start_mouse))
                else:
                    together = bool(event.modifiers() & QtCore.Qt.KeyboardModifier.ShiftModifier)
                    self._drag_sides(what, point, together)
            elif not event.buttons():
                self._set_hover_cursor(self._cursor_of(self.hit(event.position())))
            return False  # (the read-out line still follows the mouse)
        if kind == QtCore.QEvent.Type.Leave and self._moving is None:
            self._set_hover_cursor(None)
            return False
        if kind == QtCore.QEvent.Type.MouseButtonPress and event.button() == QtCore.Qt.MouseButton.LeftButton:
            what = self.hit(event.position())
            point = self._view_point(event)
            if what is None or point is None:
                return False  # (elsewhere: the image's own)
            together = bool(event.modifiers() & QtCore.Qt.KeyboardModifier.ShiftModifier)
            if what != ("move",) and self.symmetric() and not together:
                self.set_symmetric(False)  # (a side alone: each side its own — from the halves, the area as it was)
                self.status.emit("Centred zoom: Set each side — the side dragged alone (Shift: both sides of its axis "
                                 "together, about the centre)")
            self._moving = (what, self.centre_point(), point)
            return True  # (the image does not move)
        if kind == QtCore.QEvent.Type.MouseButtonRelease and self._moving is not None \
                and event.button() == QtCore.Qt.MouseButton.LeftButton:
            what, self._moving = self._moving[0], None
            if what == ("move",):
                self.status.emit("Centred zoom: the area moved — its centre at " + self._centre_text())
            else:
                self.status.emit("Centred zoom: the area now " + self.result.text())
            return True
        return False

    def _centre_text(self) -> str:
        return ", ".join(f"{spin.value():.{spin.decimals()}f}{spin.suffix()}" for spin in self.centre)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 (Qt name)
        if watched is not self._viewport or self._cleaned or self._busy(self.plot):
            return False
        if not self.picking():
            return self._area_moved(event)
        kind = event.type()
        if kind == QtCore.QEvent.Type.MouseButtonPress:
            if event.button() == QtCore.Qt.MouseButton.RightButton:
                self.set_picking(False)
                return True
            if event.button() == QtCore.Qt.MouseButton.LeftButton:
                point = self._view_point(event)
                if point is not None:
                    self._dragging = True
                    self.set_centre(point)
                return True  # (the image does not move)
            return False
        if kind == QtCore.QEvent.Type.MouseMove and self._dragging:
            point = self._view_point(event)
            if point is not None:
                self.set_centre(point)
            return False  # (the read-out line still follows the mouse)
        if kind == QtCore.QEvent.Type.MouseButtonRelease and self._dragging:
            self._dragging = False
            return True
        if kind in (QtCore.QEvent.Type.MouseButtonRelease, QtCore.QEvent.Type.MouseButtonDblClick,
                    QtCore.QEvent.Type.ContextMenu):
            return True  # (no menu of the image, no automatic range)
        return False
