# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Process ▸ Polygon Zoom (Image tool bar ▸ the Centred zoom button's list, user's wish): a part of the image in a
shape — a circle, an ellipse, a rectangle, a regular polygon (3 … 24 sides) or a star (3 … 24 tips) — cut out into a
new window: the pixels whose centres lie inside the shape, in its bounding box, the others left without data (blank,
left out of the processing), or made zero, or the mean inside (e.g. for a 2D FFT).  On images and movies (every frame)
and on the maps of grid, QPI and gate imaging windows (the spectra inside the shape; the others without data) — not on
line maps (a shape in distance × bias means nothing) nor on maps whose X and Y are not in one unit.

* The shape and its numbers: its centre (the image's at first; typed; or the shape dragged on the image), its radius
  (circle; polygon and star: the circle through their corners), semi-axes (ellipse), width and height (rectangle),
  number of sides or tips, inner radius of a star (a fraction of its radius), the angle it is turned by.
* It is drawn on the image as it is set (light dashes on a dark line, the blue cross at its centre): drag it inside to
  move it, drag its edge to make it larger or smaller (about its centre); the window's numbers follow.
* OK opens it and closes the window; Apply opens it and keeps the window for another one.

* :class:`ShapeZoomDialog` - the window (the geometry: :mod:`yispm.processing.shapes`)
"""

from __future__ import annotations

import math

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.units import prefixed_unit
from ..processing.shapes import FILLS, KINDS, MAX_SIDES, MIN_SIDES, Shape, bounds, describe, inside, outline, pixel_mask
from .image_tools import ZOOM_CROSS_COLOUR, ZOOM_MINIMUM

EDGE_REACH = 6  # screen pixels: a press this near the shape's edge resizes it (inside it: moves it)


class ShapeZoomDialog(QtWidgets.QDialog):
    """Polygon zoom of the map of ``window`` (see the module): not modal — the shape is dragged on the image meanwhile;
    ``spectra``: the map of a grid (the pixels outside: no data only); ``busy(plot)``: another mouse tool uses the
    map (its clicks are then left to it)."""

    zoom = QtCore.Signal(list, object, str, str)  # region [row0, row1, col0, col1], mask (inside), fill, description
    status = QtCore.Signal(str)

    def __init__(self, window, parent=None, busy=None, spectra: bool = False):
        super().__init__(parent)
        self.window = window
        self.plot = window.map_plot()
        self._busy = busy or (lambda plot: False)
        self._viewport = self.plot.viewport()
        self._syncing = False
        self._cleaned = False
        self._dragging: tuple[str, Shape, QtCore.QPointF] | None = None  # ("move" / "resize", shape, mouse) at first
        self._hover: QtCore.Qt.CursorShape | None = None
        name = getattr(getattr(window, "dataset", None), "name", "")
        self.setWindowTitle(f"Polygon zoom — {name}" if name else "Polygon zoom")
        x0, y0, w, h = (float(v) for v in self.plot.extent)
        self.bounds = QtCore.QRectF(x0, y0, w, h).normalized()
        rows, cols = self.plot.data.shape
        self.counts = (cols, rows)
        unit = self.plot.labels["x"][1] or ""
        self.unit = unit
        self.factor, shown = prefixed_unit(max(abs(w), abs(h)), unit) if unit and unit != "px" else (1.0, unit)
        pixel = min(abs(w) / cols, abs(h) / rows) / self.factor
        decimals = max(2, min(8, 2 - math.floor(math.log10(pixel)))) if pixel > 0 else 3
        longest = max(abs(w), abs(h)) / self.factor

        def length(tip: str, low: float = 0.0, high: float = 2 * longest) -> QtWidgets.QDoubleSpinBox:
            spin = QtWidgets.QDoubleSpinBox()
            spin.setDecimals(decimals)
            spin.setRange(low, high)
            spin.setSingleStep(pixel)
            spin.setSuffix(f" {shown}" if shown else "")
            spin.setToolTip(tip)
            return spin

        self.combo_shape = QtWidgets.QComboBox()
        for key, text in KINDS.items():
            self.combo_shape.addItem(text, key)
        self.combo_shape.setToolTip("The shape of the area cut out of the image")
        self.spin_cx = length("The centre of the shape along X", self.bounds.left() / self.factor,
                              self.bounds.right() / self.factor)
        self.spin_cy = length("The centre of the shape along Y", self.bounds.top() / self.factor,
                              self.bounds.bottom() / self.factor)
        self.btn_image_centre = QtWidgets.QPushButton("Centre of the image")
        self.btn_image_centre.setToolTip("Put the centre of the shape at the centre of the image")
        self.spin_radius = length("A circle's radius; a polygon's or a star's: the circle through its corners or tips",
                                  pixel / 2)
        self.spin_a = length("Half the ellipse's length along its own X (before it is turned)", pixel / 2)
        self.spin_b = length("Half the ellipse's length along its own Y (before it is turned)", pixel / 2)
        self.spin_width = length("The rectangle's width (along its own X, before it is turned)", pixel)
        self.spin_height = length("The rectangle's height (along its own Y, before it is turned)", pixel)
        self.spin_sides = QtWidgets.QSpinBox()
        self.spin_sides.setRange(MIN_SIDES, MAX_SIDES)
        self.spin_sides.setToolTip(f"The number of sides of the polygon ({MIN_SIDES} … {MAX_SIDES}; 3: a triangle, "
                                   "4: a square, 6: a hexagon)")
        self.spin_tips = QtWidgets.QSpinBox()  # (a row of its own: its label never changes, translated as shown)
        self.spin_tips.setRange(MIN_SIDES, MAX_SIDES)
        self.spin_tips.setToolTip(f"The number of tips of the star ({MIN_SIDES} … {MAX_SIDES})")
        self.spin_inner = QtWidgets.QSpinBox()
        self.spin_inner.setRange(5, 95)
        self.spin_inner.setSuffix(" %")
        self.spin_inner.setToolTip("The star's inner corners: this much of its radius from its centre")
        self.spin_angle = QtWidgets.QDoubleSpinBox()
        self.spin_angle.setRange(-180.0, 180.0)
        self.spin_angle.setDecimals(1)
        self.spin_angle.setSingleStep(5.0)
        self.spin_angle.setWrapping(True)
        self.spin_angle.setSuffix(" °")
        self.spin_angle.setToolTip("The shape turned by this angle about its centre (counter-clockwise)")
        self.combo_fill = QtWidgets.QComboBox()
        for key, text in FILLS.items():
            self.combo_fill.addItem(text, key)
        self.combo_fill.setToolTip("The pixels of the new image outside the shape: no data (blank, left out of the "
                                   "processing), zero, or the mean inside the shape (e.g. for a 2D FFT)")
        if spectra:  # (a grid: spectra outside the shape have no data)
            self.combo_fill.setEnabled(False)
            self.combo_fill.setToolTip("A grid: the spectra outside the shape have no data")
        self.result = QtWidgets.QLabel()
        self.result.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.warning = QtWidgets.QLabel("Beyond the image: cut at its edges")
        self.warning.setToolTip("The shape reaches beyond the image: the new image is the part of it on the image")
        self.warning.setVisible(False)

        form = QtWidgets.QFormLayout()
        form.addRow("Shape:", self.combo_shape)
        centre_row = QtWidgets.QHBoxLayout()
        centre_row.addWidget(self.spin_cx, 1)
        centre_row.addWidget(self.spin_cy, 1)
        form.addRow("Centre:", centre_row)
        form.addRow("", self.btn_image_centre)
        form.addRow("Radius:", self.spin_radius)
        form.addRow("Semi-axis a:", self.spin_a)
        form.addRow("Semi-axis b:", self.spin_b)
        form.addRow("Width:", self.spin_width)
        form.addRow("Height:", self.spin_height)
        form.addRow("Number of sides:", self.spin_sides)
        form.addRow("Number of tips:", self.spin_tips)
        form.addRow("Inner radius:", self.spin_inner)
        form.addRow("Rotation:", self.spin_angle)
        form.addRow("Outside the shape:", self.combo_fill)
        form.addRow("New image:", self.result)
        form.addRow("", self.warning)
        self.form = form
        self.buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                                  | QtWidgets.QDialogButtonBox.StandardButton.Apply
                                                  | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setToolTip(
            "Open the shape in a new window and close this one")
        self.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Apply).setToolTip(
            "Open the shape in a new window and keep this one open for another one")
        self.btn_image_centre.setAutoDefault(False)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.buttons)

        # ---- at first: a circle about the image's centre, half as wide as its smaller side
        middle = self.bounds.center()
        radius = min(self.bounds.width(), self.bounds.height()) / 4
        self.spin_tips.setValue(5)
        self._set_values(Shape("circle", middle.x(), middle.y(), radius=radius, a=radius, b=radius / 2,
                               width=2 * radius, height=radius, sides=6, inner=0.5), update=False)

        # ---- the shape on the map: dark and light dashes (as Zoom's), the blue cross at its centre
        self._items = []
        for colour, style in ((QtGui.QColor(0, 0, 0), QtCore.Qt.PenStyle.SolidLine),
                              (QtGui.QColor(255, 255, 255), QtCore.Qt.PenStyle.DashLine)):
            pen = QtGui.QPen(colour, 1.2, style)
            pen.setCosmetic(True)
            curve = pg.PlotCurveItem(pen=pen)
            curve.setZValue(24)
            self.plot.plot.vb.addItem(curve, ignoreBounds=True)
            self._items.append(curve)
        for angle in (90, 0):
            pen = QtGui.QPen(ZOOM_CROSS_COLOUR, 1)
            pen.setCosmetic(True)
            line = pg.InfiniteLine(angle=angle, movable=False, pen=pen)
            line.setZValue(25)
            self.plot.plot.vb.addItem(line, ignoreBounds=True)
            self._items.append(line)

        self.combo_shape.currentIndexChanged.connect(self._shape_changed)
        for spin in (self.spin_cx, self.spin_cy, self.spin_radius, self.spin_a, self.spin_b, self.spin_width,
                     self.spin_height, self.spin_sides, self.spin_tips, self.spin_inner, self.spin_angle):
            spin.valueChanged.connect(self._changed)
        self.combo_fill.currentIndexChanged.connect(self._changed)
        self.btn_image_centre.clicked.connect(lambda: self.set_centre(self.bounds.center()))
        self.buttons.accepted.connect(lambda: self.apply(close=True))
        self.buttons.rejected.connect(self.reject)
        self.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Apply).clicked.connect(
            lambda: self.apply(close=False))
        self._viewport.installEventFilter(self)
        self.finished.connect(self._clean_up)
        window.destroyed.connect(self.close)  # (its image closed: nothing to zoom)
        self._shape_changed()

    # ------------------------------------------------------------------ the shape
    def shape(self) -> Shape:
        """The shape as set (axis units)."""
        f = self.factor
        kind = self.combo_shape.currentData()
        return Shape(kind=kind, cx=self.spin_cx.value() * f, cy=self.spin_cy.value() * f,
                     radius=self.spin_radius.value() * f, a=self.spin_a.value() * f, b=self.spin_b.value() * f,
                     width=self.spin_width.value() * f, height=self.spin_height.value() * f,
                     sides=(self.spin_tips if kind == "star" else self.spin_sides).value(),
                     inner=self.spin_inner.value() / 100, angle=self.spin_angle.value())

    def set_shape(self, shape: Shape) -> None:
        """Another shape (axis units): the window's numbers, the drawing and the result follow."""
        self._set_values(shape)

    def set_centre(self, point: QtCore.QPointF) -> None:
        """The centre of the shape at ``point`` (axis units; kept on the image)."""
        x = min(max(point.x(), self.bounds.left()), self.bounds.right())
        y = min(max(point.y(), self.bounds.top()), self.bounds.bottom())
        self._set_values(self.shape().moved(x, y))

    def set_kind(self, kind: str) -> None:
        self.combo_shape.setCurrentIndex(max(0, self.combo_shape.findData(kind)))

    def fill(self) -> str:
        return self.combo_fill.currentData() if self.combo_fill.isEnabled() else "none"

    def _set_values(self, shape: Shape, update: bool = True) -> None:
        f = self.factor
        self._syncing = True
        try:
            index = self.combo_shape.findData(shape.kind)
            if index >= 0:
                self.combo_shape.setCurrentIndex(index)
            for spin, value in ((self.spin_cx, shape.cx), (self.spin_cy, shape.cy), (self.spin_radius, shape.radius),
                                (self.spin_a, shape.a), (self.spin_b, shape.b), (self.spin_width, shape.width),
                                (self.spin_height, shape.height)):
                spin.setValue(value / f)
            (self.spin_tips if shape.kind == "star" else self.spin_sides).setValue(int(shape.sides))
            self.spin_inner.setValue(int(round(shape.inner * 100)))
            self.spin_angle.setValue(shape.angle)
        finally:
            self._syncing = False
        if update:
            self._changed()

    def _shape_changed(self, *_args) -> None:
        """The numbers of the shape chosen shown, the others hidden."""
        kind = self.combo_shape.currentData()
        shown = {self.spin_radius: kind in ("circle", "polygon", "star"), self.spin_a: kind == "ellipse",
                 self.spin_b: kind == "ellipse", self.spin_width: kind == "rectangle",
                 self.spin_height: kind == "rectangle", self.spin_sides: kind == "polygon",
                 self.spin_tips: kind == "star", self.spin_inner: kind == "star", self.spin_angle: kind != "circle"}
        for widget, visible in shown.items():
            self.form.setRowVisible(widget, visible)
        self.adjustSize()  # (rows shown or hidden: the window as tall as they need)
        self._changed()

    def region_mask(self) -> tuple[list[int] | None, np.ndarray | None, bool]:
        """The pixels the shape takes: their bounding box [row0, row1, col0, col1] (rows as the map's), which of its
        pixels are inside, and whether the shape reaches beyond the image."""
        shape = self.shape()
        cols, rows = self.counts
        first, second = self.plot.region_rect([0, 1, 0, 1]).center(), self.plot.region_rect([1, 2, 1, 2]).center()
        xs = first.x() + np.arange(cols) * (second.x() - first.x())   # (the centres of the columns)
        ys = first.y() + np.arange(rows) * (second.y() - first.y())   # (… of the rows, in the map's order)
        region, mask = pixel_mask(shape, xs, ys)
        x0, y0, x1, y1 = bounds(shape)
        tolerance = 1e-9 * max(self.bounds.width(), self.bounds.height())
        cut = (x0 < self.bounds.left() - tolerance or x1 > self.bounds.right() + tolerance
               or y0 < self.bounds.top() - tolerance or y1 > self.bounds.bottom() + tolerance)
        return region, mask, cut

    def _usable(self, region, mask) -> bool:
        return (region is not None and region[1] - region[0] >= ZOOM_MINIMUM and region[3] - region[2] >= ZOOM_MINIMUM
                and int(mask.sum()) >= ZOOM_MINIMUM ** 2)

    def _changed(self, *_args) -> None:
        if self._syncing:
            return
        region, mask, cut = self.region_mask()
        usable = self._usable(region, mask)
        for button in (QtWidgets.QDialogButtonBox.StandardButton.Ok, QtWidgets.QDialogButtonBox.StandardButton.Apply):
            self.buttons.button(button).setEnabled(usable)
        self.warning.setVisible(cut and region is not None)
        if region is None:
            self.result.setText("—")
        else:
            rows, cols = region[1] - region[0], region[3] - region[2]
            text = f"{cols} × {rows} px, {int(mask.sum())} inside the shape"
            self.result.setText(text if usable else f"{text} — too small")
        self._draw()

    def _draw(self) -> None:
        """The shape on the map and the cross at its centre."""
        shape = self.shape()
        points = outline(shape)
        try:
            for curve in self._items[:2]:
                curve.setData(points[:, 0], points[:, 1])
            vertical, horizontal = self._items[2:]
            vertical.setValue(shape.cx)
            horizontal.setValue(shape.cy)
        except RuntimeError:  # (the image was closed)
            pass

    # ------------------------------------------------------------------ zoom, close
    def apply(self, close: bool = False) -> list[int] | None:
        """OK (``close``) or Apply: the shape opens in a new window (:attr:`zoom`); its bounding box, or None if it
        takes too few pixels."""
        region, mask, _cut = self.region_mask()
        if not self._usable(region, mask):
            return None
        self.zoom.emit(list(region), mask, self.fill(), describe(self.shape(), self.unit))
        if close:
            self.accept()
        return region

    def _clean_up(self, *_args) -> None:
        if self._cleaned:
            return
        self._cleaned = True
        self._set_cursor(None)
        self._dragging = None
        try:
            self._viewport.removeEventFilter(self)
            for item in self._items:
                self.plot.plot.vb.removeItem(item)
        except RuntimeError:  # (the image was closed)
            pass

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        self._clean_up()
        super().closeEvent(event)

    # ------------------------------------------------------------------ the mouse
    def _set_cursor(self, shape: QtCore.Qt.CursorShape | None) -> None:
        if shape == self._hover:
            return
        try:
            if shape is None:
                self._viewport.unsetCursor()
            else:
                self._viewport.setCursor(shape)
            self._hover = shape
        except RuntimeError:  # (the image was closed)
            self._hover = None

    def _view_point(self, position: QtCore.QPointF, on_plot: bool = True) -> QtCore.QPointF | None:
        scene = self.plot.mapToScene(position.toPoint())
        box = self.plot.plot.vb
        if on_plot and not box.sceneBoundingRect().contains(scene):
            return None
        return box.mapSceneToView(scene)

    def hit(self, position: QtCore.QPointF) -> str | None:
        """What a press at ``position`` (viewport pixels) takes: "resize" near the shape's edge, "move" inside it, None
        elsewhere."""
        point = self._view_point(position)
        if point is None:
            return None
        shape = self.shape()
        box = self.plot.plot.vb
        edge = outline(shape)
        screen = np.array([[p.x(), p.y()] for p in (self.plot.mapFromScene(box.mapViewToScene(QtCore.QPointF(x, y)))
                                                       for x, y in edge)], dtype=float)
        a, b = screen[:-1], screen[1:]
        d = b - a
        length2 = np.maximum((d ** 2).sum(axis=1), 1e-12)
        at = np.array([position.x(), position.y()])
        t = np.clip(((at - a) * d).sum(axis=1) / length2, 0.0, 1.0)
        nearest = a + t[:, None] * d
        if np.min(np.hypot(*(nearest - at).T)) <= EDGE_REACH:
            return "resize"
        return "move" if bool(inside(shape, point.x(), point.y())) else None

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 (Qt name)
        """The shape dragged on the image: inside it, moved; at its edge, larger or smaller about its centre."""
        if watched is not self._viewport or self._cleaned or self._busy(self.plot):
            return False
        kind = event.type()
        if kind == QtCore.QEvent.Type.MouseMove:
            if self._dragging is not None:
                what, start, mouse = self._dragging
                point = self._view_point(event.position(), on_plot=False)
                if what == "move":
                    self.set_centre(QtCore.QPointF(start.cx, start.cy) + (point - mouse))
                else:
                    before = math.hypot(mouse.x() - start.cx, mouse.y() - start.cy)
                    now = math.hypot(point.x() - start.cx, point.y() - start.cy)
                    if before > 0:
                        self._set_values(start.scaled(now / before))
            elif not event.buttons():
                what = self.hit(event.position())
                self._set_cursor({"move": QtCore.Qt.CursorShape.SizeAllCursor,
                                  "resize": QtCore.Qt.CursorShape.SizeFDiagCursor}.get(what))
            return False  # (the read-out line still follows the mouse)
        if kind == QtCore.QEvent.Type.Leave and self._dragging is None:
            self._set_cursor(None)
            return False
        if kind == QtCore.QEvent.Type.MouseButtonPress and event.button() == QtCore.Qt.MouseButton.LeftButton:
            what = self.hit(event.position())
            if what is None:
                return False  # (elsewhere: the image's own)
            self._dragging = (what, self.shape(), self._view_point(event.position()))
            return True  # (the image does not move)
        if kind == QtCore.QEvent.Type.MouseButtonRelease and self._dragging is not None \
                and event.button() == QtCore.Qt.MouseButton.LeftButton:
            self._dragging = None
            self.status.emit(f"Polygon zoom: {describe(self.shape(), self.unit)}")
            return True
        return False


def same_units(plot) -> bool:
    """Whether the X and Y of the map ``plot`` are in one unit (a shape there has its true proportions)."""
    return (plot.labels["x"][1] or "") == (plot.labels["y"][1] or "")


def shape_note(description: str, fill: str) -> str:
    """What a polygon zoom did, for the processing notes of the new image."""
    outside = {"none": "no data", "mean": "the mean inside", "zero": "zero"}.get(fill, fill)
    return f"{description} (outside: {outside})"
