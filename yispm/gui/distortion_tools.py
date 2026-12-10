# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Image tool bar ▸ Distortion: the windows of the corrections of global distortions.

Each window shows the image (the channel shown, as processed) with what the correction uses drawn on it — points to
drag or click, lattice vectors —, the corrected image beside it, and its settings; *Create window* opens the corrected
image in a new window, **every channel** corrected the same way (the window itself unchanged), as Rotate and Mirror do.

* :class:`DriftDialog` - drift along the fast scan axis, found from the scan lines and smoothed (its graph)
* :class:`AffineDialog` - the measured lattice vectors (from the Bragg peaks, or typed) brought onto the lattice wanted
* :class:`PerspectiveDialog` - four corners (dragged) brought onto a rectangle
* :class:`PolynomialDialog` - a distortion given by two polynomials of the coordinates
* :class:`StraightenDialog` - the band along a path (points clicked) straightened
* :class:`UnrotateDialog` - the rotation that brings the image's main directions onto the axes
* :class:`DisplacementDialog` - a displacement field applied (random, torn lines, or from images)

The computations are in :mod:`yispm.processing.distortion`.
"""

from __future__ import annotations

import math

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import ImageData
from ..core.units import format_quantity, parse_unit
from ..processing import distortion as dist
from ..processing import drift as lattice
from ..processing import geometry
from . import colormaps
from .analysis_tools import analysis_levels
from .colour_bar import set_axis_label
from .data_windows import style_plot
from .image_tools import ImagePreview
from .image_transforms import derived_image
from .tool_help import HELP_TIP, show_tool_help

POINT_COLOUR = QtGui.QColor(255, 210, 0)
VECTOR_COLOURS = (QtGui.QColor(230, 30, 30), QtGui.QColor(30, 110, 240))


class PointsPreview(ImagePreview):
    """A picture of the image with points on it: ``mode`` "quad" — exactly four points to drag (a closed
    quadrilateral) —, "path" — a click adds a point at the end, a drag moves one, a right click removes the nearest — or
    "none"; and arrows (``vectors``: ((row, col), (row, col), colour)).  :attr:`points_changed` after each change."""

    points_changed = QtCore.Signal()
    GRAB = 9.0  # screen pixels: a point is grabbed within this distance

    def __init__(self, size: int = 330, mode: str = "none", parent=None):
        super().__init__(size, parent)
        self.mode = mode
        self.points: list[list[float]] = []  # [row, col]
        self.closed = mode == "quad"
        self.smooth: np.ndarray | None = None  # (a curve drawn through the points: (n, 2) rows, cols)
        self.vectors: list[tuple[tuple[float, float], tuple[float, float], QtGui.QColor]] = []
        self._dragged: int | None = None
        self.setMouseTracking(True)

    def _screen(self, row: float, col: float) -> QtCore.QPointF:
        frame = self._frame()
        rows, cols = self._shape
        return QtCore.QPointF(frame.left() + col / cols * frame.width(), frame.top() + row / rows * frame.height())

    def _nearest(self, position: QtCore.QPointF) -> int | None:
        best, found = self.GRAB, None
        for k, (row, col) in enumerate(self.points):
            p = self._screen(row, col)
            distance = math.hypot(p.x() - position.x(), p.y() - position.y())
            if distance <= best:
                best, found = distance, k
        return found

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt name)
        super().paintEvent(event)
        if not self._shape[0]:
            return
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        for start, end, colour in self.vectors:
            a, b = self._screen(*start), self._screen(*end)
            for pen in (QtGui.QPen(QtGui.QColor(255, 255, 255), 3.6), QtGui.QPen(colour, 1.8)):
                painter.setPen(pen)
                painter.drawLine(a, b)
            angle = math.atan2(b.y() - a.y(), b.x() - a.x())
            head = QtGui.QPolygonF([b, b - QtCore.QPointF(9 * math.cos(angle - 0.4), 9 * math.sin(angle - 0.4)),
                                    b - QtCore.QPointF(9 * math.cos(angle + 0.4), 9 * math.sin(angle + 0.4))])
            painter.setBrush(colour)
            painter.drawPolygon(head)
        if self.points:
            outline = self.smooth if self.smooth is not None else np.array(self.points + (
                self.points[:1] if self.closed and len(self.points) > 2 else []))
            polygon = QtGui.QPolygonF([self._screen(r, c) for r, c in outline])
            for pen in (QtGui.QPen(QtGui.QColor(0, 0, 0), 3.0), QtGui.QPen(POINT_COLOUR, 1.4)):
                painter.setPen(pen)
                painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
                painter.drawPolyline(polygon)
            painter.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0), 1.2))
            for k, (row, col) in enumerate(self.points):
                painter.setBrush(POINT_COLOUR if k else QtGui.QColor(255, 120, 0))  # (the first point: orange)
                painter.drawEllipse(self._screen(row, col), 4.5, 4.5)
        painter.end()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self.mode == "none" or not self._shape[0]:
            return super().mousePressEvent(event)
        position = event.position()
        hit = self._nearest(position)
        if event.button() == QtCore.Qt.MouseButton.RightButton and self.mode == "path" and hit is not None:
            del self.points[hit]
            self.points_changed.emit()
        elif event.button() == QtCore.Qt.MouseButton.LeftButton:
            if hit is not None:
                self._dragged = hit
            elif self.mode == "path":
                row, col = self._pixel(position)
                rows, cols = self._shape
                if 0 <= row <= rows and 0 <= col <= cols:
                    self.points.append([row, col])
                    self._dragged = len(self.points) - 1
                    self.points_changed.emit()
        self.update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._dragged is None:
            self.setCursor(QtCore.Qt.CursorShape.OpenHandCursor if self.mode != "none" and self._nearest(
                event.position()) is not None else QtCore.Qt.CursorShape.CrossCursor if self.mode == "path"
                else QtCore.Qt.CursorShape.ArrowCursor)
            return
        row, col = self._pixel(event.position())
        rows, cols = self._shape
        self.points[self._dragged] = [min(max(row, 0.0), rows), min(max(col, 0.0), cols)]
        self.update()
        self.points_changed.emit()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._dragged = None


# ===================================================================== the base window
class DistortionDialog(QtWidgets.QDialog):
    """The window of a correction (see the module's description): subclasses build their settings in :attr:`form`,
    give :meth:`transform` (one channel → corrected; the same for every channel), :meth:`changes` (the new frame, if
    the size changes) and :meth:`note` (written in the processing bar of the new image)."""

    TITLE = "Distortion"
    HELP = ""
    SUFFIX = "corrected"
    MODE = "none"  # of the picture of the image (PointsPreview)

    def __init__(self, window, parent=None, store: QtCore.QSettings | None = None, others=None):
        super().__init__(parent)
        self.setWindowTitle(f"{self.TITLE} — {window.dataset.name}")
        self.window, self.store = window, store
        self._others = others or (lambda: [])
        ds: ImageData = window.dataset
        self.dataset = ds
        self.data = np.asarray(window.processed_data(), dtype=float)
        rows, cols = self.data.shape
        self.physical = ds.x_size > 0 and ds.y_size > 0 and ds.xy_unit == "m"
        self.pixel = (ds.y_size / rows, ds.x_size / cols) if ds.x_size > 0 and ds.y_size > 0 else (1.0, 1.0)
        self.length_unit = "m" if self.physical else (ds.xy_unit if ds.x_size > 0 and ds.y_size > 0 else "px")
        self.lut = colormaps.lookup_table(window.colormap_name, reverse=window.reversed_colours)
        self.picture = PointsPreview(330, self.MODE)
        self.corrected = ImagePreview(330)
        self.picture.set_data(self.data, self.lut, levels=analysis_levels(self.data))
        self.form = QtWidgets.QFormLayout()
        self.combo_exterior = QtWidgets.QComboBox()
        for key, text in dist.EXTERIORS.items():
            self.combo_exterior.addItem(text, key)
        self.combo_exterior.setToolTip("What the places outside the measured image get: no data, the nearest edge "
                                       "value, or the image mirrored at its edges")
        self.combo_order = QtWidgets.QComboBox()
        for key, text in dist.INTERPOLATIONS.items():
            self.combo_order.addItem(text, key)
        self.combo_order.setToolTip("How the image is read between its pixels: linear (no overshoot) or cubic "
                                    "(sharper)")
        self.label_note = QtWidgets.QLabel()
        self.label_note.setWordWrap(True)
        self.label_note.setStyleSheet("color: #555;")
        self.label_note.setMinimumWidth(300)
        self.extra = QtWidgets.QVBoxLayout()  # (a subclass's graph)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel
                                             | QtWidgets.QDialogButtonBox.StandardButton.Help)
        self.btn_ok = buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
        self.btn_ok.setText("Create window")
        self.btn_ok.setToolTip("Open the corrected image (every channel) in a new window; this window is not changed")
        self.btn_help = buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Help)
        self.btn_help.setToolTip(HELP_TIP)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.helpRequested.connect(self.show_help)
        self._timer = QtCore.QTimer(self, singleShot=True, interval=150)  # (before build: it may ask for a preview)
        self._timer.timeout.connect(self.update_preview)
        self.build()
        self.form.addRow("Outside the image:", self.combo_exterior)
        self.form.addRow("Interpolation:", self.combo_order)
        left = QtWidgets.QVBoxLayout()
        left.addLayout(self.form)
        left.addLayout(self.extra)
        left.addWidget(self.label_note)
        left.addStretch(1)
        pictures = QtWidgets.QGridLayout()
        for column, (text, picture) in enumerate((("Image", self.picture), ("Corrected", self.corrected))):
            label = QtWidgets.QLabel(text)
            label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            pictures.addWidget(label, 0, column)
            pictures.addWidget(picture, 1, column)
        right = QtWidgets.QVBoxLayout()
        right.addLayout(pictures)
        right.addStretch(1)
        right.addWidget(buttons)
        layout = QtWidgets.QHBoxLayout(self)
        layout.addLayout(left)
        layout.addLayout(right, 1)
        self.combo_exterior.setCurrentIndex(max(0, self.combo_exterior.findData(self._stored("exterior", "nan"))))
        self.combo_order.setCurrentIndex(max(0, self.combo_order.findData(self._stored("order", 1, int))))
        self.combo_exterior.currentIndexChanged.connect(self.changed)
        self.combo_order.currentIndexChanged.connect(self.changed)
        self.picture.points_changed.connect(self.changed)
        self.update_preview()

    # -- what subclasses give
    def build(self) -> None:
        """The settings of the correction, in :attr:`form`."""

    def transform(self, z: np.ndarray) -> np.ndarray:
        raise NotImplementedError

    def changes(self) -> dict:
        """The dataset's fields changed by the correction (the frame, when the size changes)."""
        return {}

    def note(self) -> str:
        return self.SUFFIX

    # -- common
    def _stored(self, key: str, default, kind=str):
        if self.store is None:
            return default
        return self.store.value(f"distortion/{self.SUFFIX.split()[0]}_{key}", default, type=kind)

    def _store(self, key: str, value) -> None:
        if self.store is not None:
            self.store.setValue(f"distortion/{self.SUFFIX.split()[0]}_{key}", value)

    def exterior(self) -> str:
        return self.combo_exterior.currentData()

    def order(self) -> int:
        return int(self.combo_order.currentData())

    def show_help(self) -> QtWidgets.QDialog:
        return show_tool_help(self, self.TITLE, self.HELP)

    def changed(self, *_args) -> None:
        self._timer.start()

    def prepare(self) -> None:
        """Anything computed once from the settings before the preview (e.g. the drift found)."""

    def length_text(self, pixels: float) -> str:
        """A length given in pixels along X, in the image's unit."""
        if self.length_unit == "px":
            return f"{pixels:.4g} px"
        return format_quantity(pixels * self.pixel[1], self.length_unit, 4)

    def update_preview(self) -> np.ndarray | None:
        self._timer.stop()
        try:
            self.prepare()
            corrected = self.transform(self.data)
        except ValueError as exc:
            self.corrected.set_data(np.full((2, 2), np.nan), self.lut)
            self.label_note.setText(f"<span style='color:#b00020'>{exc}</span>")
            self.btn_ok.setEnabled(False)
            self.after_preview(None)
            return None
        self.corrected.set_data(corrected, self.lut, levels=analysis_levels(corrected))
        self.label_note.setText(self.description())
        self.btn_ok.setEnabled(True)
        self.after_preview(corrected)
        return corrected

    def after_preview(self, corrected: np.ndarray | None) -> None:
        """Drawings on the pictures after the preview (vectors...)."""
        self.picture.update()

    def description(self) -> str:
        return ""

    def result_dataset(self) -> ImageData:
        """The corrected image, every channel, as a new dataset "… (``SUFFIX``)"."""
        self.prepare()
        return derived_image(self.window, self.transform, self.SUFFIX, self.note(), **self.changes())

    def done(self, result: int) -> None:
        self._timer.stop()
        if result == QtWidgets.QDialog.DialogCode.Accepted:
            self._store("exterior", self.exterior())
            self._store("order", self.order())
            self.save()
        super().done(result)

    def save(self) -> None:
        """The settings kept for the next time (subclasses)."""


def _spin(low: float, high: float, value: float, decimals: int = 0, suffix: str = "", tip: str = "",
          step: float = 1.0) -> QtWidgets.QAbstractSpinBox:
    if decimals:
        spin = QtWidgets.QDoubleSpinBox()
        spin.setDecimals(decimals)
        spin.setSingleStep(step)
    else:
        spin = QtWidgets.QSpinBox()
    spin.setRange(low, high)
    spin.setValue(value)
    if suffix:
        spin.setSuffix(suffix)
    spin.setToolTip(tip)
    return spin


# =============================================================================== drift
DRIFT_HELP = """
<h3>Drift compensation</h3>
<p><b>What it does</b><br>
Finds how the image drifted along the fast scan axis while it was recorded — each scan line displaced a little more
than the one before (thermal drift, piezo creep) — and moves every line back.</p>
<p><b>How to use it</b></p>
<ol>
<li>The graph shows the drift of each line (grey: as measured, blue: smoothed).  <i>Search range</i>: how many lines
after each one it is compared with; <i>Largest shift</i>: the most two such lines may be shifted.</li>
<li><i>Match needed</i>: lines that look less alike than this (correlation 0 … 1) count for nothing — raise it when
noisy lines spoil the drift.  <i>Smoothing</i>: a polynomial of this degree through the drift (as measured: none).</li>
<li><i>Keep a steady drift</i>: its straight-line part is not corrected (a skew of the image that you want to keep, or
correct with Affine correction).  <i>Create window</i> opens the corrected image.</li>
</ol>
<p><b>Good for</b><br>
Images whose features bend as the scan goes on: a slow drift during a long scan, creep after a large move.  The
correction compares neighbouring lines, so structure that is tilted by itself (a lattice at an angle) looks like drift
too: keep the smoothing strong, or keep the steady part.</p>
"""


class DriftDialog(DistortionDialog):
    """Drift compensation along the fast scan axis (:func:`.distortion.scan_drift`): the drift of each line, its graph,
    each line moved back (:func:`.distortion.shift_rows`)."""

    TITLE = "Drift compensation"
    HELP = DRIFT_HELP
    SUFFIX = "drift corrected"

    def build(self) -> None:
        rows, cols = self.data.shape
        self.drift: dist.Drift | None = None
        self.spin_search = _spin(1, 50, self._stored("search", 12, int), suffix=" lines",
                                 tip="Each line is compared with this many lines after it")
        self.spin_largest = _spin(1, max(1, cols // 2), min(self._stored("largest", max(3, cols // 32), int),
                                                           max(1, cols // 2)), suffix=" px",
                                  tip="The most two compared lines may be shifted against each other")
        self.spin_match = _spin(0.0, 0.95, self._stored("match", 0.5, float), 2, step=0.05,
                                tip="Lines that look less alike (correlation 0 … 1) count for nothing")
        self.spin_degree = _spin(0, 12, self._stored("degree", 3, int),
                                 tip="A polynomial of this degree through the drift found (0: as measured)")
        self.spin_degree.setSpecialValueText("as measured")
        self.check_linear = QtWidgets.QCheckBox("Keep a steady drift (the image's skew)")
        self.check_linear.setChecked(self._stored("keep_linear", False, bool))
        self.check_linear.setToolTip("The straight-line part of the drift is not corrected")
        self.form.addRow("Search range:", self.spin_search)
        self.form.addRow("Largest shift:", self.spin_largest)
        self.form.addRow("Match needed:", self.spin_match)
        self.form.addRow("Smoothing (degree):", self.spin_degree)
        self.form.addRow(self.check_linear)
        self.graph = pg.PlotWidget(background="w")
        style_plot(self.graph)
        self.graph.setMinimumHeight(170)
        set_axis_label(self.graph.getAxis("bottom"), "Line", "")
        set_axis_label(self.graph.getAxis("left"), "Drift", "m" if self.physical else "px")
        self.measured_item = self.graph.plot(pen=pg.mkPen((150, 150, 150), width=1))
        self.smoothed_item = self.graph.plot(pen=pg.mkPen((30, 90, 220), width=2))
        self.extra.addWidget(self.graph)
        for spin in (self.spin_search, self.spin_largest, self.spin_match, self.spin_degree):
            spin.valueChanged.connect(self.changed)
        self.check_linear.toggled.connect(self.changed)

    def prepare(self) -> None:
        self.drift = dist.scan_drift(self.data, self.spin_search.value(), self.spin_largest.value(),
                                     self.spin_degree.value(), self.check_linear.isChecked(), self.spin_match.value())

    def transform(self, z: np.ndarray) -> np.ndarray:
        return dist.shift_rows(z, self.drift.smoothed, self.exterior(), self.order())

    def after_preview(self, corrected) -> None:
        scale = self.pixel[1] if self.physical else 1.0
        lines = np.arange(self.data.shape[0])
        if self.drift is None:
            self.measured_item.setData([], [])
            self.smoothed_item.setData([], [])
            return
        self.measured_item.setData(lines, self.drift.measured * scale)
        self.smoothed_item.setData(lines, self.drift.smoothed * scale)

    def description(self) -> str:
        d = self.drift
        return (f"Drift from {self.length_text(float(d.smoothed.min()))} to {self.length_text(float(d.smoothed.max()))} "
                f"(lines matching: {100 * float(np.mean(d.match > self.spin_match.value())):.0f} %)")

    def note(self) -> str:
        span = float(np.ptp(self.drift.smoothed))
        return f"drift corrected (fast scan axis, {self.length_text(span)} over the image)"

    def save(self) -> None:
        for key, value in (("search", self.spin_search.value()), ("largest", self.spin_largest.value()),
                           ("match", self.spin_match.value()), ("degree", self.spin_degree.value()),
                           ("keep_linear", self.check_linear.isChecked())):
            self._store(key, value)


# ============================================================================== affine
AFFINE_HELP = """
<h3>Affine correction</h3>
<p><b>What it does</b><br>
Corrects a uniform distortion of the image — a stretch along one direction, a shear, a wrong angle between the axes
(an uncalibrated or non-orthogonal scanner, a steady drift) — by bringing the lattice measured on the image onto the
lattice it should be: square, hexagonal or as you give it.</p>
<p><b>How to use it</b></p>
<ol>
<li><i>Measured lattice</i>: the two lattice vectors a₁, a₂ (red and blue on the image), found from the two strongest
Bragg peaks of its Fourier transform (<i>Find from the FFT</i>), or typed.</li>
<li><i>Lattice wanted</i>: square, hexagonal (the angle between the vectors, 60° or 120°, as measured), or typed
(lengths and angle); its constant <i>a</i>, and the direction of a₁ (<i>As measured</i>: the image is not turned).</li>
<li><i>Keep the area</i>: only the shape is corrected, not the scale.  The corrected picture shows the lattice wanted;
<i>Create window</i> opens the corrected image.</li>
</ol>
<p><b>Good for</b><br>
Atomically resolved images of a known lattice (graphite, a metal surface, a calibration grating): the lattice is
brought back to its known shape and size.  For distortions that vary over the image use Lawler–Fujita correction.</p>
"""


class AffineDialog(DistortionDialog):
    """Affine correction (:func:`.distortion.affine_matrix`, :func:`.distortion.affine_correct`): the measured lattice
    vectors (from the Bragg peaks, or typed) and the lattice wanted."""

    TITLE = "Affine correction"
    HELP = AFFINE_HELP
    SUFFIX = "affine corrected"
    LATTICES = {"square": "Square", "hexagonal": "Hexagonal", "typed": "As typed"}

    def build(self) -> None:
        self.factor = 1e-9 if self.physical else 1.0  # (lengths typed in nm, or in pixels)
        unit = " nm" if self.physical else " px"
        self.matrix = np.eye(2)
        self.fields_measured = []
        for name in ("a₁", "a₂"):
            length = _spin(0.0, 1e6, 1.0, 4, unit, f"Length of the measured {name}", 0.01)
            angle = _spin(-180.0, 180.0, 0.0, 2, "°", f"Direction of the measured {name} (counter-clockwise from X)", 1)
            row = QtWidgets.QHBoxLayout()
            row.addWidget(length)
            row.addWidget(angle)
            self.fields_measured.append((length, angle))
            self.form.addRow(f"Measured {name}:", row)
        self.btn_find = QtWidgets.QPushButton("Find from the FFT")
        self.btn_find.setToolTip("The lattice vectors of the two strongest Bragg peaks of the image's transform")
        self.form.addRow(self.btn_find)
        self.combo_lattice = QtWidgets.QComboBox()
        for key, text in self.LATTICES.items():
            self.combo_lattice.addItem(text, key)
        self.combo_lattice.setCurrentIndex(max(0, self.combo_lattice.findData(self._stored("lattice", "square"))))
        self.spin_a = _spin(0.0, 1e6, 1.0, 4, unit, "Lattice constant wanted (length of a₁)", 0.01)
        self.spin_b = _spin(0.0, 1e6, 1.0, 4, unit, "Length of a₂ wanted (As typed)", 0.01)
        self.spin_gamma = _spin(1.0, 179.0, 90.0, 2, "°", "Angle from a₁ to a₂ wanted (As typed)")
        self.check_as_measured = QtWidgets.QCheckBox("Direction of a₁ as measured")
        self.check_as_measured.setChecked(True)
        self.check_as_measured.setToolTip("a₁ keeps its direction: the image is not turned")
        self.spin_angle = _spin(-180.0, 180.0, 0.0, 2, "°", "Direction of a₁ wanted (counter-clockwise from X)")
        self.check_area = QtWidgets.QCheckBox("Keep the area (correct the shape only)")
        self.check_area.setChecked(self._stored("keep_area", False, bool))
        self.form.addRow("Lattice wanted:", self.combo_lattice)
        self.form.addRow("Constant a:", self.spin_a)
        self.form.addRow("Length of a₂:", self.spin_b)
        self.form.addRow("Angle a₁ → a₂:", self.spin_gamma)
        self.form.addRow(self.check_as_measured)
        self.form.addRow("Direction of a₁:", self.spin_angle)
        self.form.addRow(self.check_area)
        self.btn_find.clicked.connect(self.find_lattice)
        widgets = [self.spin_a, self.spin_b, self.spin_gamma, self.spin_angle] + [w for pair in self.fields_measured
                                                                                for w in pair]
        for widget in widgets:
            widget.valueChanged.connect(self.changed)
        for widget in (self.check_as_measured, self.check_area):
            widget.toggled.connect(self.changed)
        self.combo_lattice.currentIndexChanged.connect(self.changed)
        self.find_lattice()

    def find_lattice(self) -> None:
        """The measured vectors from the two strongest Bragg peaks (the constant wanted: their mean length)."""
        peaks = lattice.lattice_peaks(self.data, self.pixel)
        if len(peaks) < 2:
            self.label_note.setText("No lattice found in the transform: type the measured vectors")
            return
        try:
            vectors = dist.lattice_vectors(peaks, self.data.shape, self.pixel)
        except ValueError as exc:
            self.label_note.setText(str(exc))
            return
        for (length, angle), vector in zip(self.fields_measured, vectors):
            size, direction = dist.vector_text(vector)
            for widget, value in ((length, size / self.factor), (angle, direction)):
                widget.blockSignals(True)
                widget.setValue(value)
                widget.blockSignals(False)
        mean = float(np.mean([dist.vector_text(v)[0] for v in vectors])) / self.factor
        for spin in (self.spin_a, self.spin_b):
            spin.blockSignals(True)
            spin.setValue(mean)
            spin.blockSignals(False)
        kind = lattice.lattice_kind(peaks[:2], self.data.shape, self.pixel)  # (the lattice wanted: of the kind seen)
        if kind in self.LATTICES:
            self.combo_lattice.blockSignals(True)
            self.combo_lattice.setCurrentIndex(self.combo_lattice.findData(kind))
            self.combo_lattice.blockSignals(False)
        self.changed()

    def measured(self) -> tuple[np.ndarray, np.ndarray]:
        vectors = []
        for length, angle in self.fields_measured:
            size, direction = length.value() * self.factor, math.radians(angle.value())
            vectors.append(np.array([size * math.cos(direction), size * math.sin(direction)]))
        return vectors[0], vectors[1]

    def target(self) -> tuple[np.ndarray, np.ndarray]:
        a1, a2 = self.measured()
        kind = self.combo_lattice.currentData()
        measured_gamma = (math.degrees(math.atan2(a2[1], a2[0]) - math.atan2(a1[1], a1[0]))) % 360.0
        gamma = self.spin_gamma.value()
        if kind == "hexagonal":
            gamma = 120.0 if abs(measured_gamma - 120.0) < abs(measured_gamma - 60.0) else 60.0
            if measured_gamma > 180.0:
                gamma = -gamma
        elif kind == "square" and measured_gamma > 180.0:
            gamma = -90.0
        angle = dist.vector_text(a1)[1] if self.check_as_measured.isChecked() else self.spin_angle.value()
        return dist.target_vectors(kind if kind != "typed" else "", self.spin_a.value() * self.factor, angle,
                                   self.spin_b.value() * self.factor, gamma)

    def prepare(self) -> None:
        kind = self.combo_lattice.currentData()
        self.spin_b.setEnabled(kind == "typed")
        self.spin_gamma.setEnabled(kind == "typed")
        self.spin_angle.setEnabled(not self.check_as_measured.isChecked())
        a1, a2 = self.measured()
        if min(np.hypot(*a1), np.hypot(*a2)) <= 0:
            raise ValueError("Give the measured lattice vectors (Find from the FFT, or type them)")
        self.matrix = dist.affine_matrix((a1, a2), self.target(), self.check_area.isChecked())

    def transform(self, z: np.ndarray) -> np.ndarray:
        return dist.affine_correct(z, self.matrix, self.pixel, self.exterior(), self.order())

    def _arrows(self, vectors) -> list:
        rows, cols = self.data.shape
        centre = (rows / 2, cols / 2)
        return [(centre, (centre[0] - v[1] / self.pixel[0], centre[1] + v[0] / self.pixel[1]), colour)
                for v, colour in zip(vectors, VECTOR_COLOURS)]

    def after_preview(self, corrected) -> None:
        try:
            self.picture.vectors = self._arrows(self.measured())
        except ValueError:
            self.picture.vectors = []
        self.picture.update()

    def description(self) -> str:
        m = self.matrix
        return (f"Matrix [[{m[0, 0]:.4f}, {m[0, 1]:.4f}], [{m[1, 0]:.4f}, {m[1, 1]:.4f}]] — the area scaled by "
                f"{abs(np.linalg.det(m)):.4f}")

    def note(self) -> str:
        m = self.matrix
        return (f"affine correction to a {self.combo_lattice.currentText().lower()} lattice (matrix {m[0, 0]:.4g}, "
                f"{m[0, 1]:.4g}; {m[1, 0]:.4g}, {m[1, 1]:.4g})")

    def save(self) -> None:
        self._store("lattice", self.combo_lattice.currentData())
        self._store("keep_area", self.check_area.isChecked())


# ========================================================================= perspective
PERSPECTIVE_HELP = """
<h3>Perspective correction</h3>
<p><b>What it does</b><br>
Brings a quadrilateral of the image onto a rectangle by a projective map — the correction of a perspective view, of a
trapezoid-shaped scan, or the cut-out of a tilted rectangular feature.</p>
<p><b>How to use it</b></p>
<ol>
<li>Drag the four corners on the image (the orange one: the top left of the result; then clockwise) onto the corners of
what should become a rectangle.</li>
<li><i>Size of the result</i>: from the lengths of the sides (<i>From the corners</i>), or typed.
<i>Create window</i> opens it.</li>
</ol>
<p><b>Good for</b><br>
Optical or SEM pictures of a sample taken at an angle, a calibration grating seen in perspective, a rectangular region
of interest that is not aligned with the scan.</p>
"""


class PerspectiveDialog(DistortionDialog):
    """Perspective correction (:func:`.distortion.perspective_correct`): four corners dragged on the image, brought onto
    a rectangle of the size chosen."""

    TITLE = "Perspective correction"
    HELP = PERSPECTIVE_HELP
    SUFFIX = "perspective corrected"
    MODE = "quad"

    def build(self) -> None:
        rows, cols = self.data.shape
        self.reset_corners()
        self.check_auto = QtWidgets.QCheckBox("From the corners")
        self.check_auto.setChecked(True)
        self.check_auto.setToolTip("The size of the result from the mean lengths of opposite sides (pixels)")
        self.spin_cols = _spin(2, 20000, cols, suffix=" px", tip="Columns of the result")
        self.spin_rows = _spin(2, 20000, rows, suffix=" px", tip="Rows of the result")
        self.btn_reset = QtWidgets.QPushButton("Reset corners")
        self.form.addRow("Size of the result:", self.check_auto)
        self.form.addRow("Columns:", self.spin_cols)
        self.form.addRow("Rows:", self.spin_rows)
        self.form.addRow(self.btn_reset)
        self.check_auto.toggled.connect(self.changed)
        self.spin_cols.valueChanged.connect(self.changed)
        self.spin_rows.valueChanged.connect(self.changed)
        self.btn_reset.clicked.connect(lambda: (self.reset_corners(), self.changed()))

    def reset_corners(self) -> None:
        rows, cols = self.data.shape
        m_r, m_c = 0.1 * rows, 0.1 * cols
        self.picture.points = [[m_r, m_c], [m_r, cols - m_c], [rows - m_r, cols - m_c], [rows - m_r, m_c]]
        self.picture.update()

    def corners(self) -> list[tuple[float, float]]:
        """The corners as pixel places (centres at integers)."""
        return [(r - 0.5, c - 0.5) for r, c in self.picture.points]

    def size(self) -> tuple[int, int]:
        auto = self.check_auto.isChecked()
        self.spin_cols.setEnabled(not auto)
        self.spin_rows.setEnabled(not auto)
        if auto:
            height, width = dist.quad_size(self.corners())
            for spin, value in ((self.spin_rows, height), (self.spin_cols, width)):
                spin.blockSignals(True)
                spin.setValue(max(2, int(round(value))))
                spin.blockSignals(False)
        return self.spin_rows.value(), self.spin_cols.value()

    def prepare(self) -> None:
        self._size = self.size()

    def transform(self, z: np.ndarray) -> np.ndarray:
        return dist.perspective_correct(z, self.corners(), self._size, self.exterior(), self.order())

    def changes(self) -> dict:
        height, width = dist.quad_size(self.corners())
        if self.dataset.x_size > 0 and self.dataset.y_size > 0:
            return {"x_size": width * self.pixel[1], "y_size": height * self.pixel[0], "origin": (0.0, 0.0)}
        return {}

    def description(self) -> str:
        rows, cols = self._size
        height, width = dist.quad_size(self.corners())
        return (f"Result: {cols} × {rows} px for {self.length_text(width)} × "
                f"{format_quantity(height * self.pixel[0], self.length_unit, 4) if self.length_unit != 'px' else f'{height:.4g} px'}")

    def note(self) -> str:
        rows, cols = self._size
        corners = "; ".join(f"({c:.0f}, {r:.0f})" for r, c in self.corners())
        return f"perspective corrected (corners x, y in px: {corners}; {cols}×{rows} px)"


# ========================================================================== polynomial
POLYNOMIAL_HELP = """
<h3>Polynomial distortion</h3>
<p><b>What it does</b><br>
Distorts (or undistorts) the image by two polynomials of the coordinates, up to the third degree: each pixel of the
result, at u, v (−1 … 1 across the image, u to the right, v upwards), is read at u′ = Σ aᵢⱼ uⁱ vʲ, v′ = Σ bᵢⱼ uⁱ vʲ.</p>
<p><b>How to use it</b></p>
<ol>
<li>No distortion: a for u = 1, b for v = 1, all others 0 (<i>Reset</i>).  A stretch along X: a for u = 0.9 (the result
shows 0.9 of the width); a bow of the lines: b for u² ≠ 0; a scanner's non-linearity along X: a for u³.</li>
<li>Watch the corrected picture; <i>Create window</i> opens the result.</li>
</ol>
<p><b>Good for</b><br>
Correcting a known non-linearity of a scanner (a calibration measured on a grating), the bow of large scans, or
making a distorted test image.</p>
"""


class PolynomialDialog(DistortionDialog):
    """Polynomial distortion (:func:`.distortion.polynomial_distort`): the coefficients of the two polynomials (the
    terms up to the third degree)."""

    TITLE = "Polynomial distortion"
    HELP = POLYNOMIAL_HELP
    SUFFIX = "polynomial distortion"

    def build(self) -> None:
        grid = QtWidgets.QGridLayout()
        grid.addWidget(QtWidgets.QLabel("<b>Term</b>"), 0, 0)
        grid.addWidget(QtWidgets.QLabel("<b>u′ (a)</b>"), 0, 1)
        grid.addWidget(QtWidgets.QLabel("<b>v′ (b)</b>"), 0, 2)
        self.spins: dict[tuple[int, int], tuple[QtWidgets.QDoubleSpinBox, QtWidgets.QDoubleSpinBox]] = {}
        for row, term in enumerate(dist.POLY_TERMS, start=1):
            grid.addWidget(QtWidgets.QLabel(dist.term_text(term)), row, 0)
            pair = []
            for column in (1, 2):
                spin = _spin(-10.0, 10.0, 0.0, 4, tip=f"Coefficient of {dist.term_text(term)} in "
                             f"{'u′' if column == 1 else 'v′'}", step=0.01)
                spin.valueChanged.connect(self.changed)
                grid.addWidget(spin, row, column)
                pair.append(spin)
            self.spins[term] = (pair[0], pair[1])
        self.btn_reset = QtWidgets.QPushButton("Reset (no distortion)")
        self.btn_reset.clicked.connect(self.reset)
        self.form.addRow(grid)
        self.form.addRow(self.btn_reset)
        self.reset(stored=True)

    def reset(self, *_args, stored: bool = False) -> None:
        ax, ay = dist.identity_coefficients()
        if stored:
            saved = self._stored("coefficients", "")
            try:
                values = [float(v) for v in str(saved).split(",")] if saved else []
            except ValueError:
                values = []
            if len(values) == 2 * len(dist.POLY_TERMS):
                ax = dict(zip(dist.POLY_TERMS, values[0::2]))
                ay = dict(zip(dist.POLY_TERMS, values[1::2]))
        for term, (sx, sy) in self.spins.items():
            for spin, value in ((sx, ax.get(term, 0.0)), (sy, ay.get(term, 0.0))):
                spin.blockSignals(True)
                spin.setValue(value)
                spin.blockSignals(False)
        self.changed()

    def coefficients(self) -> tuple[dict, dict]:
        return ({t: sx.value() for t, (sx, _sy) in self.spins.items()},
                {t: sy.value() for t, (_sx, sy) in self.spins.items()})

    def transform(self, z: np.ndarray) -> np.ndarray:
        ax, ay = self.coefficients()
        return dist.polynomial_distort(z, ax, ay, self.exterior(), self.order())

    def _polynomial_text(self, coefficients: dict, name: str) -> str:
        terms = [f"{value:+.4g}·{dist.term_text(term)}".replace("·1", "") for term, value in coefficients.items()
                 if value]
        return f"{name} = {' '.join(terms) or '0'}"

    def note(self) -> str:
        ax, ay = self.coefficients()
        return f"polynomial distortion ({self._polynomial_text(ax, 'u′')}; {self._polynomial_text(ay, 'v′')})"

    def description(self) -> str:
        ax, ay = self.coefficients()
        return f"{self._polynomial_text(ax, 'u′')}<br>{self._polynomial_text(ay, 'v′')}"

    def save(self) -> None:
        ax, ay = self.coefficients()
        self._store("coefficients", ",".join(f"{ax[t]:.6g},{ay[t]:.6g}" for t in dist.POLY_TERMS))


# ========================================================================== straighten
STRAIGHTEN_HELP = """
<h3>Straighten path</h3>
<p><b>What it does</b><br>
Takes the band of the image along a curved path — a smooth curve through points you click — and straightens it: the
result has one column per pixel along the path and its rows across it.</p>
<p><b>How to use it</b></p>
<ol>
<li>Click points along the feature on the image (the first one orange); drag a point to move it, right-click it to
remove it.  <i>Closed path</i>: the curve goes back to the first point (a ring).</li>
<li><i>Thickness</i>: how wide the band is across the path.  <i>Reverse</i> runs the path the other way; <i>Clear</i>
starts again.  <i>Create window</i> opens the straightened band.</li>
</ol>
<p><b>Good for</b><br>
Curved features — step edges, domain walls, nanotubes, wires, rings — made straight for profiles averaged along them,
or for their Fourier transform.</p>
"""


class StraightenDialog(DistortionDialog):
    """Straighten path (:func:`.distortion.straighten`): points clicked on the image, the band along the smooth curve
    through them straightened."""

    TITLE = "Straighten path"
    HELP = STRAIGHTEN_HELP
    SUFFIX = "straightened"
    MODE = "path"

    def build(self) -> None:
        rows, cols = self.data.shape
        self.spin_thickness = _spin(1, 20000, self._stored("thickness", max(5, min(rows, cols) // 8), int),
                                    suffix=" px", tip="Width of the band across the path")
        self.check_closed = QtWidgets.QCheckBox("Closed path (back to the first point)")
        self.btn_reverse = QtWidgets.QPushButton("Reverse")
        self.btn_reverse.setToolTip("The path the other way (the result mirrored)")
        self.btn_clear = QtWidgets.QPushButton("Clear")
        self.btn_clear.setToolTip("Remove every point")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.btn_reverse)
        row.addWidget(self.btn_clear)
        self.form.addRow("Thickness:", self.spin_thickness)
        self.form.addRow(self.check_closed)
        self.form.addRow(row)
        self.spin_thickness.valueChanged.connect(self.changed)
        self.check_closed.toggled.connect(self.changed)
        self.btn_reverse.clicked.connect(lambda: (self.picture.points.reverse(), self.changed()))
        self.btn_clear.clicked.connect(lambda: (self.picture.points.clear(), self.changed()))

    def points(self) -> list[tuple[float, float]]:
        return [(r - 0.5, c - 0.5) for r, c in self.picture.points]

    def prepare(self) -> None:
        self.picture.closed = self.check_closed.isChecked()
        if len(self.picture.points) < 2:
            self.picture.smooth = None
            raise ValueError("Click points along the feature on the image (two at least)")
        places, _tangents = dist.path_points(self.points(), self.picture.closed)
        self.picture.smooth = places + 0.5
        self.length = len(places)

    def transform(self, z: np.ndarray) -> np.ndarray:
        return dist.straighten(z, self.points(), self.spin_thickness.value(), self.picture.closed, self.exterior(),
                               self.order())

    def changes(self) -> dict:
        if self.dataset.x_size > 0 and self.dataset.y_size > 0:
            step = self.pixel[1]  # (the path's steps: one pixel along X)
            return {"x_size": self.length * step, "y_size": self.spin_thickness.value() * step, "origin": (0.0, 0.0),
                    "angle": 0.0}
        return {}

    def description(self) -> str:
        return (f"Path of {self.length_text(self.length)} through {len(self.picture.points)} points; band "
                f"{self.length_text(self.spin_thickness.value())} wide")

    def note(self) -> str:
        return (f"straightened along a path of {len(self.picture.points)} points ({self.length} px, band "
                f"{self.spin_thickness.value()} px)")

    def save(self) -> None:
        self._store("thickness", self.spin_thickness.value())


# ============================================================================ unrotate
UNROTATE_HELP = """
<h3>Unrotate</h3>
<p><b>What it does</b><br>
Finds how much the main directions of the image — of its step edges, rows, lattice — are turned from the axes, and
turns the image back: for a symmetry of 2 (parallel lines), 3, 4 (square) or 6 (hexagonal), or the one the image
shows most.</p>
<p><b>How to use it</b></p>
<ol>
<li><i>Symmetry</i>: <i>Automatic</i> takes the one the image's slopes show most; each line gives the rotation found and
how strongly the image has that symmetry (0 … 1).</li>
<li><i>Whole image</i>: the turned image with empty corners; else cut to the image's size.  <i>Create window</i> opens
it.</li>
</ol>
<p><b>Good for</b><br>
Aligning stepped surfaces, rows of molecules or a lattice with the axes before profiles, averages along lines, or
comparing images taken at different scan angles.</p>
"""


class UnrotateDialog(DistortionDialog):
    """Unrotate (:func:`.distortion.rotation_corrections`): the rotation found for each symmetry, the image turned."""

    TITLE = "Unrotate"
    HELP = UNROTATE_HELP
    SUFFIX = "unrotated"

    def build(self) -> None:
        self.results, self.best = dist.rotation_corrections(self.data, self.pixel)
        self.combo_symmetry = QtWidgets.QComboBox()
        best = self.results[self.best]
        self.combo_symmetry.addItem(f"Automatic: {dist.SYMMETRIES[self.best]}, {best.angle:+.2f}°", self.best)
        for order, text in dist.SYMMETRIES.items():
            r = self.results[order]
            self.combo_symmetry.addItem(f"{text}: {r.angle:+.2f}° (strength {r.strength:.2f})", order)
        self.check_expand = QtWidgets.QCheckBox("Whole image (corners without data)")
        self.check_expand.setChecked(self._stored("expand", True, bool))
        self.check_expand.setToolTip("The whole turned image, its corners empty; else cut to the image's size")
        self.form.addRow("Symmetry:", self.combo_symmetry)
        self.form.addRow(self.check_expand)
        self.combo_symmetry.currentIndexChanged.connect(self.changed)
        self.check_expand.toggled.connect(self.changed)

    def angle(self) -> float:
        return self.results[int(self.combo_symmetry.currentData())].angle

    def transform(self, z: np.ndarray) -> np.ndarray:
        if abs(self.angle()) < 1e-6:
            return np.array(z, dtype=float)
        return geometry.rotate(z, self.angle(), self.pixel, self.check_expand.isChecked())

    def changes(self) -> dict:
        ds = self.dataset
        rows, cols = geometry.rotated_shape(ds.shape, self.angle(), self.pixel, self.check_expand.isChecked()) \
            if abs(self.angle()) >= 1e-6 else ds.shape
        changes = {"origin": (0.0, 0.0), "angle": (ds.angle - self.angle() + 180.0) % 360.0 - 180.0}
        if ds.x_size > 0 and ds.y_size > 0:
            changes.update(x_size=cols * self.pixel[1], y_size=rows * self.pixel[0])
        return changes

    def description(self) -> str:
        order = int(self.combo_symmetry.currentData())
        strength = f"{dist.SYMMETRIES[order]} symmetry (strength {self.results[order].strength:.2f})"
        if abs(self.angle()) < 0.005:
            return f"No rotation needed: the main directions are on the axes, for a {strength}"
        return (f"Rotation {self.angle():+.2f}° ({'counter-clockwise' if self.angle() > 0 else 'clockwise'}) for a "
                f"{strength}")

    def note(self) -> str:
        order = int(self.combo_symmetry.currentData())
        return f"unrotated by {self.angle():+.2f}° ({dist.SYMMETRIES[order]})"

    def save(self) -> None:
        self._store("expand", self.check_expand.isChecked())


# ======================================================================== displacement
DISPLACEMENT_HELP = """
<h3>Displacement field</h3>
<p><b>What it does</b><br>
Moves the content of the image by a displacement field u(r): random (along the scan lines, or in two dimensions), torn
scan lines, or the X and Y displacement given by two images — e.g. a displacement measured on the image, applied with
factor −1 to undo it.</p>
<p><b>How to use it</b></p>
<ol>
<li><i>Field</i>: <i>Random</i> — its RMS <i>Amplitude</i> and <i>Lateral scale</i> (over which it changes), a
<i>Seed</i> to get another one; <i>Torn scan lines</i> — jumps along the lines (<i>Density</i>: per pixel);
<i>From images</i> — the images of the X and Y displacement (in pixels, or lengths in the image's unit) and a
<i>Factor</i>.</li>
<li><i>Create window</i> opens the displaced image.</li>
</ol>
<p><b>Good for</b><br>
Undoing a displacement measured elsewhere (two images of it), or making realistically distorted test images to try
the other corrections on.</p>
"""


class DisplacementDialog(DistortionDialog):
    """Displacement field (:func:`.distortion.displace`): random, torn lines, or from two images, with a factor."""

    TITLE = "Displacement field"
    HELP = DISPLACEMENT_HELP
    SUFFIX = "displaced"

    def build(self) -> None:
        self.field = (np.zeros(self.data.shape), np.zeros(self.data.shape))
        self.combo_method = QtWidgets.QComboBox()
        for key, text in dist.DISPLACEMENTS.items():
            self.combo_method.addItem(text, key)
        self.combo_method.setCurrentIndex(max(0, self.combo_method.findData(self._stored("method", "random_lines"))))
        self.spin_amplitude = _spin(0.0, 1000.0, self._stored("amplitude", 2.0, float), 2, " px",
                                    "RMS displacement (random), or of each jump (torn lines)", 0.5)
        self.spin_scale = _spin(0.1, 10000.0, self._stored("scale", 20.0, float), 1, " px",
                                "The distance over which the random field changes", 1.0)
        self.spin_density = _spin(0.0001, 0.25, self._stored("density", 0.01, float), 4, " /px",
                                  "Jumps per pixel along each scan line", 0.005)
        self.spin_seed = _spin(0, 999999, self._stored("seed", 1, int), tip="Another number: another random field")
        self.combo_x, self.combo_y = QtWidgets.QComboBox(), QtWidgets.QComboBox()
        rows, cols = self.data.shape
        self.images = [w for w in self._others() if w is not self.window and getattr(w, "dataset", None) is not None
                       and w.dataset.shape == (rows, cols)]
        for combo in (self.combo_x, self.combo_y):
            combo.addItem("none (0)", -1)
            for k, other in enumerate(self.images):
                combo.addItem(other.dataset.name, k)
        self.combo_x.setToolTip("The image whose values are the X displacement (to the right)")
        self.combo_y.setToolTip("The image whose values are the Y displacement (upwards)")
        self.spin_factor = _spin(-100.0, 100.0, 1.0, 3, "", "The displacement of the images × this (−1: undo it)", 0.5)
        self.form.addRow("Field:", self.combo_method)
        self.form.addRow("Amplitude:", self.spin_amplitude)
        self.form.addRow("Lateral scale:", self.spin_scale)
        self.form.addRow("Density:", self.spin_density)
        self.form.addRow("Seed:", self.spin_seed)
        self.form.addRow("X displacement:", self.combo_x)
        self.form.addRow("Y displacement:", self.combo_y)
        self.form.addRow("Factor:", self.spin_factor)
        for spin in (self.spin_amplitude, self.spin_scale, self.spin_density, self.spin_seed, self.spin_factor):
            spin.valueChanged.connect(self.changed)
        for combo in (self.combo_method, self.combo_x, self.combo_y):
            combo.currentIndexChanged.connect(self.changed)

    def _image_field(self, combo: QtWidgets.QComboBox, along: int) -> np.ndarray:
        index = int(combo.currentData())
        if index < 0:
            return np.zeros(self.data.shape)
        other = self.images[index]
        values = np.nan_to_num(np.asarray(other.processed_data(), dtype=float))
        unit = other.displayed_quantity()[1]
        factor, base = parse_unit(unit)
        if base == "m" and self.physical:  # (lengths: to pixels)
            values = values * factor / self.pixel[1 if along == 0 else 0]
        return values * self.spin_factor.value()

    def prepare(self) -> None:
        method = self.combo_method.currentData()
        random = method in ("random_lines", "random_2d")
        for widget, on in ((self.spin_amplitude, method != "images"), (self.spin_scale, random),
                           (self.spin_density, method == "tear"), (self.spin_seed, method != "images"),
                           (self.combo_x, method == "images"), (self.combo_y, method == "images"),
                           (self.spin_factor, method == "images")):
            widget.setEnabled(on)
        shape = self.data.shape
        if random:
            self.field = dist.random_displacement(shape, self.spin_amplitude.value(), self.spin_scale.value(),
                                                  method == "random_2d", self.spin_seed.value())
        elif method == "tear":
            self.field = (dist.torn_lines(shape, self.spin_density.value(), self.spin_amplitude.value(),
                                          self.spin_seed.value()), np.zeros(shape))
        else:
            if not self.images:
                raise ValueError("No other image of the same size to take the displacement from")
            self.field = (self._image_field(self.combo_x, 0), self._image_field(self.combo_y, 1))

    def transform(self, z: np.ndarray) -> np.ndarray:
        return dist.displace(z, self.field[0], self.field[1], self.exterior(), self.order())

    def description(self) -> str:
        ux, uy = self.field
        return (f"Displacement up to {float(np.max(np.hypot(ux, uy))):.3g} px "
                f"(RMS {float(np.sqrt(np.mean(ux * ux + uy * uy))):.3g} px)")

    def note(self) -> str:
        method = self.combo_method.currentData()
        if method == "images":
            names = [c.currentText() for c in (self.combo_x, self.combo_y)]
            return f"displaced by the images X: {names[0]}, Y: {names[1]} (× {self.spin_factor.value():g})"
        if method == "tear":
            return (f"torn scan lines (density {self.spin_density.value():g}/px, jumps {self.spin_amplitude.value():g} "
                    f"px, seed {self.spin_seed.value()})")
        return (f"random displacement ({dist.DISPLACEMENTS[method].split(', ')[1]}, RMS {self.spin_amplitude.value():g} "
                f"px over {self.spin_scale.value():g} px, seed {self.spin_seed.value()})")

    def save(self) -> None:
        for key, value in (("method", self.combo_method.currentData()), ("amplitude", self.spin_amplitude.value()),
                           ("scale", self.spin_scale.value()), ("density", self.spin_density.value()),
                           ("seed", self.spin_seed.value())):
            self._store(key, value)


DISTORTION_DIALOGS = {"drift": DriftDialog, "affine": AffineDialog, "perspective": PerspectiveDialog,
                      "polynomial": PolynomialDialog, "straighten": StraightenDialog, "unrotate": UnrotateDialog,
                      "displacement": DisplacementDialog}
