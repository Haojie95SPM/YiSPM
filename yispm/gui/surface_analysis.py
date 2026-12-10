# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Windows of the surface analyses: terraces and step heights, grain analysis, curvature.

* :class:`TerraceDialog` - the terraces found between the step edges (coloured), the image levelled by the
  common background, the step height with its uncertainty, each terrace's level and height; OK (the image levelled)
  or Create window, Copy results, Height histogram
* :class:`GrainDialog` - grains (particles, islands; or holes) marked by a level (Otsu's level), split along the
  valleys between their summits if asked, filtered by size / any quantity / the image's edge: their number, coverage,
  density and statistics, the table of every grain (click a grain on the picture: its values), histograms,
  the grains as the image's mask, Create window (window stays open beside the others)
* :class:`CurvatureDialog` - the quadric surface fitted to the image (every pixel, or inside / outside its mask): its
  centre, principal curvatures and radii, their directions drawn on the picture, the profiles along them; Create
  window (the profiles as curves), Copy results (window stays open beside the others)

The computations are in :mod:`yispm.processing.terraces`, :mod:`~yispm.processing.grains` and
:mod:`~yispm.processing.curvature`.
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import Axis, Channel, ImageData, SpectrumData
from ..core.units import format_quantity, parse_unit, prefixed_unit
from ..processing import curvature as curvature_tools
from ..processing import grains as grain_tools
from ..processing import terraces
from . import clipboard, colormaps
from .analysis_tools import _length_unit, _pixel, analysis_levels, area_text
from .colour_bar import set_axis_label
from .correction_tools import LabelPreview
from .data_windows import style_plot
from .image_tools import ImagePreview
from .tool_help import HELP_TIP, show_tool_help

TERRACE_HELP = """
<h3>Terraces &amp; Step Height</h3>
<p><b>What it does</b><br>
Cuts a stepped surface into its flat terraces along the step edges, fits one background common to all of them (the
tilt of the sample, the bow of the scanner) and measures the height of the steps between them, with its
uncertainty.  OK then levels the image: every terrace flat, at its own height.</p>
<p><b>How to use it</b></p>
<ol>
<li>Watch <i>Terraces found</i>: each terrace is tinted in its own colour and outlined in yellow; the step edges and
the pieces too small are left untinted.</li>
<li><i>Edge threshold</i>: how steep a pixel must be to count as a step edge — lower finds more edges (smaller
terraces), higher fewer.  <i>Edge width</i> widens the edges, so that the slope of a step stays out of the terraces;
<i>Minimum area</i> leaves out small pieces (adsorbates, noise).</li>
<li><i>Background degree</i>: 1 for a tilted plane, 2 or 3 when the scanner's bow curves the image as well.</li>
<li><i>Heights</i>: <i>Common step height</i> when every step is a whole number of one height (e.g. the monatomic
step of a crystal: give it in <i>Step height to start from</i> if you know it); <i>Independent heights</i> gives each
terrace its own height.</li>
<li>Read the step height ± its error, the residual RMS and the table; <i>Height histogram</i> shows a peak at each
terrace, <i>Copy results</i> copies them.  OK levels the image (Undo: Ctrl+Z), <i>Create window</i> opens the
levelled image in a new window.</li>
</ol>
<p><b>Good for</b><br>
Stepped surfaces (cleaved crystals, vicinal surfaces, layered materials, films and islands): measuring step or layer
heights, and levelling an image that a plane fit cannot level because of its steps.  Correct scan-line jumps first
(Remove Lines ▸ Remove Scars, Flatten): they are taken for step edges.  An image without steps gives one terrace and
no step height.</p>
"""

GRAIN_HELP = """
<h3>Grain Analysis</h3>
<p><b>What it does</b><br>
Marks the grains of an image — particles, islands or clusters above a level, or holes and pits below it — counts
them and measures each one (area, equivalent diameter, height, volume, shape and orientation), with the coverage and
density of the whole image.</p>
<p><b>How to use it</b></p>
<ol>
<li>Level the image first, so that the background between the grains is flat (with a tilt, one side is all
grain).</li>
<li>Choose <i>Hills</i> or <i>Holes</i> and the <i>Level</i> that separates them from the background (<i>Otsu</i>
proposes one), then <i>Apply</i>: the grains are tinted on the picture.</li>
<li>Grains that touch count as one unless <i>Split touching grains</i> is ticked: they are then cut along the valleys
between their summits (summits closer than <i>Summit distance</i> belong to one grain).</li>
<li>Clean up: <i>Minimum area</i> leaves out specks of noise, <i>Leave out grains touching the edge</i> the grains cut
by the frame (their size is wrong), <i>Keep</i> only a range of any quantity.  <i>Use the image's mask</i> takes the
parts of a mask made in the Mask Editor as the grains.</li>
<li>Click a grain on the picture for its values; <i>Show table</i> / <i>Copy table</i> lists every grain,
<i>Histogram</i> the distribution of the quantity chosen; <i>Set as mask</i> gives the grains to the image as its
mask, <i>Create window</i> opens them as an image.  The window stays open: change the settings and <i>Apply</i>
again.</li>
</ol>
<p><b>Good for</b><br>
Nanoparticles, adatom and vacancy islands, clusters, molecules, pits: their number, size distribution, coverage and
density.  A grain should span several pixels to be measured well.</p>
"""


CURVATURE_HELP = """
<h3>Curvature</h3>
<p><b>What it does</b><br>
Fits the image with a quadric surface — a dome, a hollow, a saddle or a cylinder — and gives its two principal
curvatures with their radii of curvature and directions, and its centre (where the surface is level), with the
image's profiles along the two directions through the centre.</p>
<p><b>How to use it</b></p>
<ol>
<li><i>Pixels fitted</i>: every pixel of the image, or only those inside or outside its mask (Mask Editor), e.g. the
top of a particle, or the substrate around it.</li>
<li>Read the centre (x0, y0) and the surface's value z0 there, the curvatures κ1 ≤ κ2 with their radii R = 1/κ and
their directions φ (angle to the X axis, counter-clockwise).  κ &gt; 0: the surface bends up along that direction (a
hollow); κ &lt; 0: it bends down (a dome).  A saddle has one of each.</li>
<li>The picture shows the two directions through the centre (red: κ1, blue: κ2), the graph the image's values
along them (solid) and the fitted surface (dashed).  <i>Create window</i> opens the profiles as curves, <i>Copy
results</i> copies the numbers.  The window stays open: change the image's mask and open it again to compare.</li>
</ol>
<p><b>Good for</b><br>
The radius of nanoparticles, bubbles, blisters, wrinkles and of the end of a tip imaged by a sharp feature; the bow
of a scanner or of a bent sample.  The radii are lengths when the image's values are heights in the unit of its frame
(topography).  A tilt does not change the curvatures (a plane has none) but moves the centre along a direction in
which the surface hardly bends.</p>
"""

CURVATURE_COLOURS = ((215, 30, 30), (30, 90, 220))  # κ1, κ2: their lines on the picture and their profiles


class _CurvaturePreview(ImagePreview):
    """The image with the two principal directions through the centre (red: κ1, blue: κ2) and the centre (a cross,
    when it lies on the image)."""

    def __init__(self, size: int = 280, parent=None):
        super().__init__(size, parent)
        self.lines: list[tuple[tuple[float, float], tuple[float, float], tuple[int, int, int]]] = []  # (row, col)
        self.centre: tuple[float, float] | None = None  # (row, col)

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt name)
        super().paintEvent(event)
        if not self._shape[0]:
            return
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        frame = self._frame()
        rows, cols = self._shape

        def point(row: float, col: float) -> QtCore.QPointF:
            return QtCore.QPointF(frame.left() + col / cols * frame.width(), frame.top() + row / rows * frame.height())

        for start, end, colour in self.lines:
            painter.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255), 3.4))
            painter.drawLine(point(*start), point(*end))
            painter.setPen(QtGui.QPen(QtGui.QColor(*colour), 1.8))
            painter.drawLine(point(*start), point(*end))
        if self.centre is not None:
            c = point(*self.centre)
            painter.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0), 1.6))
            painter.drawLine(c + QtCore.QPointF(-5, 0), c + QtCore.QPointF(5, 0))
            painter.drawLine(c + QtCore.QPointF(0, -5), c + QtCore.QPointF(0, 5))
        painter.end()


class CurvatureDialog(QtWidgets.QDialog):
    """Curvature: the quadric z = a0 + a1·x + a2·y + a3·x² + a4·x·y + a5·y² fitted by least squares to the image's
    values (*Pixels fitted*: every pixel, or those inside / outside its mask), :func:`.curvature.fit_curvature` — its
    centre (x0, y0), where the surface is level, and z0 there; the principal curvatures κ1 ≤ κ2 (the eigenvalues of its
    second derivatives), their radii R = 1/κ and directions φ1, φ2.  The picture shows the two directions through the
    centre, the graph the image's profiles along them (solid) and the fitted surface (dashed); *Create window* opens
    the profiles as curves, *Copy results* copies the numbers; *Help*: :data:`CURVATURE_HELP`.  The window stays open
    beside the others (computed from the image as it was when it opened)."""

    open_dataset = QtCore.Signal(object, dict)
    status = QtCore.Signal(str)

    FIELDS = (("x0", "Centre x0:"), ("y0", "Centre y0:"), ("z0", "Value z0:"), ("k1", "Curvature κ1:"),
              ("k2", "Curvature κ2:"), ("r1", "Radius R1:"), ("r2", "Radius R2:"), ("phi1", "Direction φ1:"),
              ("phi2", "Direction φ2:"))

    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Curvature — {window.dataset.name}")
        self.data = np.asarray(window.processed_data(), dtype=float)
        self.name = window.dataset.name
        self.base = window.processed_dataset()[0]
        self.quantity = window.displayed_quantity()
        rect, unit = window.frame()
        self.frame = (rect.x(), rect.y(), rect.width(), rect.height())
        units = unit.split("|")
        self.mixed_axes = len(set(units)) > 1  # (a map against two quantities: its curvature means nothing)
        self.xy_unit = "" if self.mixed_axes else units[0]
        self.lengths = (not self.mixed_axes and self.xy_unit not in ("", "px")
                        and parse_unit(self.quantity[1])[1] == parse_unit(self.xy_unit)[1])
        mask = getattr(window, "mask", None)
        self.mask = mask if mask is not None and mask.shape == self.data.shape else None
        self.lut = colormaps.lookup_table(window.colormap_name, reverse=window.reversed_colours)
        self.fit: curvature_tools.CurvatureFit | None = None
        self.profiles: list[tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]] = []
        self.combo_pixels = QtWidgets.QComboBox()
        for key, text in curvature_tools.CURVATURE_PIXELS.items():
            self.combo_pixels.addItem(text, key)
        if self.mask is None:
            for row in (1, 2):
                self.combo_pixels.model().item(row).setEnabled(False)
            self.combo_pixels.setToolTip("The pixels fitted (the image has no mask: Process ▸ Mask ▸ Mask Editor "
                                         "makes one)")
        else:
            self.combo_pixels.setToolTip("The pixels fitted: every pixel, or only those inside or outside the "
                                         "image's mask (e.g. a particle, or the substrate around it)")
        results = QtWidgets.QGroupBox("Results")
        form = QtWidgets.QFormLayout(results)
        self.fields: dict[str, QtWidgets.QLineEdit] = {}
        for key, text in self.FIELDS:
            field = QtWidgets.QLineEdit()
            field.setReadOnly(True)
            field.setMinimumWidth(130)
            form.addRow(text, field)
            self.fields[key] = field
        for key, tip in (("k1", "The smaller principal curvature (red line): > 0 bends up, < 0 bends down"),
                         ("k2", "The larger principal curvature (blue line): > 0 bends up, < 0 bends down"),
                         ("r1", "R1 = 1/κ1 (negative: a dome along that direction; ∞: no bending)"),
                         ("r2", "R2 = 1/κ2 (negative: a dome along that direction; ∞: no bending)"),
                         ("phi1", "Angle of the κ1 direction to the X axis, counter-clockwise"),
                         ("phi2", "Angle of the κ2 direction to the X axis, counter-clockwise"),
                         ("z0", "The fitted surface's value at the centre")):
            self.fields[key].setToolTip(tip)
        self.label_note = QtWidgets.QLabel()
        self.label_note.setWordWrap(True)
        self.label_note.setStyleSheet("color: #555;")
        self.label_note.setMaximumWidth(330)
        self.picture = _CurvaturePreview(280)
        self.graph = pg.PlotWidget(background="w")
        style_plot(self.graph)
        self.graph.setMinimumSize(380, 260)
        self.graph.addLegend(offset=(8, 8))
        set_axis_label(self.graph.getAxis("bottom"), "Distance from the centre", "" if self.xy_unit == "px"
                       else self.xy_unit)
        set_axis_label(self.graph.getAxis("left"), self.quantity[0], self.quantity[1])
        self.btn_copy = QtWidgets.QPushButton("Copy results")
        self.btn_create = QtWidgets.QPushButton("Create window")
        self.btn_create.setToolTip("Open the two profiles (and the fitted surface along them) as curves in a new "
                                   "window")
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close
                                             | QtWidgets.QDialogButtonBox.StandardButton.Help)
        self.btn_help = buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Help)
        self.btn_help.setToolTip(HELP_TIP)
        top = QtWidgets.QFormLayout()
        top.addRow("Pixels fitted:", self.combo_pixels)
        left = QtWidgets.QVBoxLayout()
        left.addLayout(top)
        left.addWidget(results)
        left.addWidget(self.label_note)
        left.addStretch(1)
        right = QtWidgets.QVBoxLayout()
        pictures = QtWidgets.QHBoxLayout()
        pictures.addWidget(self.picture)
        pictures.addWidget(self.graph, 1)
        right.addLayout(pictures, 1)
        actions = QtWidgets.QHBoxLayout()
        for button in (self.btn_copy, self.btn_create):
            actions.addWidget(button)
        actions.addStretch(1)
        actions.addWidget(buttons)
        right.addLayout(actions)
        layout = QtWidgets.QHBoxLayout(self)
        layout.addLayout(left)
        layout.addLayout(right, 1)
        self.combo_pixels.currentIndexChanged.connect(self.compute)
        self.btn_copy.clicked.connect(self.copy)
        self.btn_create.clicked.connect(self._create)
        buttons.rejected.connect(self.reject)
        buttons.helpRequested.connect(self.show_help)
        self.compute()

    def show_help(self) -> QtWidgets.QDialog:
        return show_tool_help(self, "Curvature", CURVATURE_HELP)

    def pixels(self) -> str:
        return self.combo_pixels.currentData()

    def _rc(self, x: float, y: float) -> tuple[float, float]:
        """A point of the frame as (row, column) of the picture, from its top left corner."""
        left, bottom, width, height = self.frame
        rows, cols = self.data.shape
        return (bottom + height - y) / height * rows, (x - left) / width * cols

    def compute(self, *_args) -> curvature_tools.CurvatureFit | None:
        self.picture.set_data(self.data, self.lut, levels=analysis_levels(self.data))
        self.graph.clear()
        try:
            self.fit = curvature_tools.fit_curvature(self.data, self.frame, self.mask, self.pixels())
        except ValueError as exc:
            self.fit, self.profiles = None, []
            for field in self.fields.values():
                field.clear()
            self.label_note.setText(f"<span style='color:#b00020'>{exc}</span>")
            self.picture.lines, self.picture.centre = [], None
            self.picture.update()
            self._update_buttons()
            return None
        fit = self.fit
        self.profiles = [curvature_tools.principal_profile(self.data, self.frame, fit, k) for k in (0, 1)]
        self._show_numbers()
        lines = []
        for k, (_t, _values, _surface, points) in enumerate(self.profiles):
            if len(points):
                lines.append((self._rc(*points[0]), self._rc(*points[-1]), CURVATURE_COLOURS[k]))
        self.picture.lines = lines
        row, col = self._rc(*fit.centre)
        rows, cols = self.data.shape
        self.picture.centre = (row, col) if 0 <= row <= rows and 0 <= col <= cols else None
        self.picture.update()
        for k, (t, values, surface, _points) in enumerate(self.profiles):
            if not len(t):
                continue
            colour = CURVATURE_COLOURS[k]
            self.graph.plot(t, values, pen=pg.mkPen(colour, width=1.6), connect="finite",
                            name=f"Profile {k + 1} (κ{k + 1})")
            self.graph.plot(t, surface, pen=pg.mkPen(colour, width=1.2, style=QtCore.Qt.PenStyle.DashLine))
        self._update_buttons()
        return fit

    def _length(self, value: float) -> str:
        if self.xy_unit in ("", "px"):
            return f"{value:.5g} px" if self.xy_unit == "px" else f"{value:.5g}"
        return format_quantity(value, self.xy_unit, 5)

    def curvature_text(self, kappa: float, flat: bool) -> str:
        """A curvature as shown: in 1/length (a prefix that suits its radius) when the values are heights, else in
        value unit / length unit²."""
        if flat or kappa == 0:
            return "0"
        if self.lengths:
            factor, shown = prefixed_unit(abs(1.0 / kappa), parse_unit(self.xy_unit)[1])
            return f"{kappa * factor:.5g} 1/{shown}"
        per = f"{self.xy_unit}²" if self.xy_unit else "px²"
        return f"{kappa:.5g} {self.quantity[1]}/{per}".strip()

    def radius_text(self, radius: float) -> str:
        if not self.lengths:
            return "—"
        if not math.isfinite(radius):
            return "∞ (no bending)"
        return format_quantity(radius, parse_unit(self.xy_unit)[1], 5)

    def _show_numbers(self) -> None:
        fit = self.fit
        texts = {"x0": self._length(fit.centre[0]), "y0": self._length(fit.centre[1]),
                 "z0": format_quantity(fit.z0, self.quantity[1], 5)}
        for k in (0, 1):
            texts[f"k{k + 1}"] = self.curvature_text(fit.curvatures[k], fit.flat[k])
            texts[f"r{k + 1}"] = self.radius_text(fit.radii[k])
            texts[f"phi{k + 1}"] = f"{math.degrees(fit.angles[k]) + 0.0:.2f}°"
        for key, text in texts.items():
            self.fields[key].setText(text)
            self.fields[key].setCursorPosition(0)
        notes = [f"{fit.pixels} pixels fitted; residual RMS {format_quantity(fit.residual_rms, self.quantity[1], 4)}."]
        if self.mixed_axes:
            notes.append("The X and Y axes of this map are different quantities: its curvature has no geometric "
                         "meaning.")
        elif not self.lengths:
            notes.append("The radii need the values to be heights in the unit of the frame: the curvatures are in "
                         "value per length².")
        rows, cols = self.data.shape
        row, col = self._rc(*fit.centre)
        if not (0 <= row <= rows and 0 <= col <= cols):
            notes.append("The centre lies outside the image" + (
                "; a principal direction through it misses the image (no profile)."
                if not all(len(t) for t, *_rest in self.profiles) else "."))
        if any(fit.flat):
            notes.append("The surface does not bend along one direction: the centre is the point closest to the "
                         "middle of the image.")
        self.label_note.setText(" ".join(notes))

    def _update_buttons(self) -> None:
        self.btn_copy.setEnabled(self.fit is not None)
        self.btn_create.setEnabled(self.fit is not None and any(len(t) for t, *_rest in self.profiles))

    def results(self) -> str:
        """The numbers as text (Copy results), tab-separated, in SI units."""
        fit = self.fit
        if fit is None:
            return ""
        xy = self.xy_unit or "px"
        z_unit = self.quantity[1]
        k_unit = f"1/{parse_unit(xy)[1]}" if self.lengths else f"{z_unit}/{xy}²"
        lines = [f"Curvature of\t{self.name}", f"Pixels fitted\t{self.combo_pixels.currentText()} ({fit.pixels})",
                 f"Centre x0\t{fit.centre[0]:.8g}\t{xy}", f"Centre y0\t{fit.centre[1]:.8g}\t{xy}",
                 f"Value z0\t{fit.z0:.8g}\t{z_unit}"]
        for k in (0, 1):
            lines.append(f"Curvature k{k + 1}\t{fit.curvatures[k]:.8g}\t{k_unit}")
        if self.lengths:
            for k in (0, 1):
                radius = fit.radii[k]
                lines.append(f"Radius R{k + 1}\t{radius:.8g}\t{parse_unit(xy)[1]}" if math.isfinite(radius)
                             else f"Radius R{k + 1}\tinf")
        for k in (0, 1):
            lines.append(f"Direction phi{k + 1}\t{math.degrees(fit.angles[k]) + 0.0:.4f}\tdeg")
        lines.append(f"Residual RMS\t{fit.residual_rms:.6g}\t{z_unit}")
        names = ("a0", "a1 (x)", "a2 (y)", "a3 (x²)", "a4 (x·y)", "a5 (y²)")
        lines.append("Surface z = a0 + a1·x + a2·y + a3·x² + a4·x·y + a5·y², x and y from the centre of the frame")
        lines += [f"{name}\t{value:.8g}" for name, value in zip(names, fit.coefficients)]
        return "\n".join(lines) + "\n"

    def copy(self) -> str:
        text = self.results()
        clipboard.copy_text(text)
        self.status.emit("Curvature: the results copied to the clipboard")
        return text

    def profiles_dataset(self) -> SpectrumData:
        """The two principal profiles (and the fitted surface along them, not shown) as curves against the distance
        from the centre."""
        channels = []
        for k, (t, values, surface, _points) in enumerate(self.profiles):
            if not len(t):
                continue
            angle = f"{math.degrees(self.fit.angles[k]) + 0.0:.2f}°"
            channels.append(Channel(name=f"Profile {k + 1} (κ{k + 1}, φ = {angle})", unit=self.quantity[1],
                                    data=np.array(values, dtype=float), x=np.array(t, dtype=float),
                                    meta={"Signal": self.quantity[0], "Curvature of": self.name}))
        for k, (t, values, surface, _points) in enumerate(self.profiles):
            if len(t):
                channels.append(Channel(name=f"Fitted surface {k + 1}", unit=self.quantity[1],
                                        data=np.array(surface, dtype=float), x=np.array(t, dtype=float),
                                        meta={"Signal": self.quantity[0], "Curvature of": self.name}))
        if not channels:
            raise ValueError("No profile: the principal directions miss the image")
        unit = "" if self.xy_unit == "px" else self.xy_unit
        info = {"Curvature of": self.name, "Centre": f"x0 = {self._length(self.fit.centre[0])}, "
                                                     f"y0 = {self._length(self.fit.centre[1])}"}
        for k in (0, 1):
            info[f"Curvature {k + 1}"] = (f"{self.curvature_text(self.fit.curvatures[k], self.fit.flat[k])}, "
                                          f"R = {self.radius_text(self.fit.radii[k])}")
        return SpectrumData(name=f"{self.name} (curvature profiles)", source_path=self.base.source_path,
                            source_format="Curvature", channels=channels,
                            x=Axis(name="Distance from the centre", unit=unit, values=channels[0].x.copy()), info=info)

    def _create(self) -> None:
        try:
            dataset = self.profiles_dataset()
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, "Curvature", str(exc))
            return
        profiles = sum(1 for channel in dataset.channels if channel.name.startswith("Profile"))
        self.open_dataset.emit(dataset, {"shown": [True] * profiles + [False] * (len(dataset.channels) - profiles)})


def _height_scale(data: np.ndarray, unit: str) -> tuple[float, str]:
    finite = data[np.isfinite(data)]
    span = float(np.ptp(finite)) if finite.size else 1.0
    return prefixed_unit(span or 1.0, unit)


def _table_dialog(parent, title: str, header: list[str], rows: list[list[float]]) -> QtWidgets.QDialog:
    """A window with a sortable table of numbers."""
    dialog = QtWidgets.QDialog(parent)
    dialog.setWindowTitle(title)
    dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
    table = QtWidgets.QTableWidget(len(rows), len(header))
    table.setHorizontalHeaderLabels(header)
    table.verticalHeader().hide()
    table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
    for i, row in enumerate(rows):
        for j, value in enumerate(row):
            item = QtWidgets.QTableWidgetItem()
            item.setData(QtCore.Qt.ItemDataRole.DisplayRole, float(f"{value:.6g}") if math.isfinite(value) else "—")
            table.setItem(i, j, item)
    table.setSortingEnabled(True)
    table.resizeColumnsToContents()
    layout = QtWidgets.QVBoxLayout(dialog)
    layout.addWidget(table)
    dialog.resize(min(140 * len(header), 1200), 460)
    dialog.show()
    return dialog


# =========================================================================== terraces
class TerraceDialog(QtWidgets.QDialog):
    """Terraces & step height: the image cut into terraces along its step edges (pixels steeper than the median
    slope + *Edge threshold* × its spread, widened by *Edge width* pixels; pieces under *Minimum area* left out),
    then one polynomial background of *Degree* 0 … 3 fitted with a height per terrace — **Common step height**: the
    heights whole numbers of one step h (a *Step height to start from*, or 0: found from the terraces), or
    **Independent heights**.  The result: h ± its standard error (how consistently the terraces are whole steps
    apart), the residual RMS, and for each terrace its area, level and height.  The left picture shows the terraces
    found (coloured), the right one the image without the background.  OK levels the image (Undo: Ctrl+Z), *Create
    window* opens it in a new window; *Copy results*, *Height histogram* (peaks at the terrace heights); *Help*:
    :data:`TERRACE_HELP`."""

    open_dataset = QtCore.Signal(object, dict)

    def __init__(self, window, parent=None, store: QtCore.QSettings | None = None):
        super().__init__(parent)
        self.setWindowTitle(f"Terraces & Step Height — {window.dataset.name}")
        self.data = np.asarray(window.processed_data(), dtype=float)
        self.name = window.dataset.name
        self.base = window.processed_dataset()[0]
        self.quantity = window.displayed_quantity()
        self.pixel = _pixel(window)
        self.length_unit = _length_unit(window)
        self.colormap, self.reverse = window.colormap_name, window.reversed_colours
        self.lut = colormaps.lookup_table(self.colormap, reverse=self.reverse)
        self.store = store
        self.create_window = False
        self.fit: terraces.TerraceFit | None = None
        self.height_factor, self.height_unit = _height_scale(self.data, self.quantity[1])
        get = (lambda key, default, kind: store.value(f"terraces/{key}", default, type=kind)) if store else \
            (lambda key, default, kind: default)
        self.spin_degree = QtWidgets.QSpinBox()
        self.spin_degree.setRange(0, 3)
        self.spin_degree.setValue(get("degree", 1, int))
        self.spin_degree.setToolTip("The background common to every terrace: 0 none, 1 a plane (tilt), 2 and 3 with "
                                    "the scanner's bow")
        self.spin_threshold = QtWidgets.QDoubleSpinBox()
        self.spin_threshold.setRange(0.5, 100.0)
        self.spin_threshold.setDecimals(1)
        self.spin_threshold.setValue(get("threshold", 5.0, float))
        self.spin_threshold.setToolTip("A pixel is on a step edge when its slope exceeds the median slope by this "
                                       "many times the spread of the slopes (lower: more edges, smaller terraces)")
        self.spin_area = QtWidgets.QSpinBox()
        self.spin_area.setRange(1, 10_000_000)
        self.spin_area.setSuffix(" px")
        self.spin_area.setValue(get("min_area", max(20, self.data.size // 400), int))
        self.spin_area.setToolTip("Pieces between the edges smaller than this are not terraces")
        self.spin_grow = QtWidgets.QSpinBox()
        self.spin_grow.setRange(0, 20)
        self.spin_grow.setSuffix(" px")
        self.spin_grow.setValue(get("grow", 1, int))
        self.spin_grow.setToolTip("The step edges widened by this many pixels (the slope of an edge spreads)")
        self.combo_mode = QtWidgets.QComboBox()
        for key, text in terraces.TERRACE_MODES.items():
            self.combo_mode.addItem(text, key)
        self.combo_mode.setCurrentIndex(max(0, self.combo_mode.findData(get("mode", "step", str))))
        self.spin_expected = QtWidgets.QDoubleSpinBox()
        self.spin_expected.setDecimals(5)
        self.spin_expected.setRange(0.0, 1e12)
        self.spin_expected.setSpecialValueText("auto")
        self.spin_expected.setToolTip("A step height to start from (e.g. the monatomic step of the crystal); "
                                      "auto: found from the terraces")
        settings = QtWidgets.QGroupBox("Settings")
        form = QtWidgets.QFormLayout(settings)
        form.addRow("Background degree:", self.spin_degree)
        form.addRow("Edge threshold:", self.spin_threshold)
        form.addRow("Edge width:", self.spin_grow)
        form.addRow("Minimum area:", self.spin_area)
        form.addRow("Heights:", self.combo_mode)
        form.addRow(f"Step height to start from ({self.height_unit}):" if self.height_unit else
                    "Step height to start from:", self.spin_expected)
        self.label_result = QtWidgets.QLabel()
        self.label_result.setWordWrap(True)
        self.label_result.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.label_result.setMinimumWidth(280)
        self.table = QtWidgets.QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Terrace", "Area", "Level", f"Height ({self.height_unit})"])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.terraces_picture, self.levelled_picture = LabelPreview(280), ImagePreview(280)
        self.btn_copy = QtWidgets.QPushButton("Copy results")
        self.btn_histogram = QtWidgets.QPushButton("Height histogram")
        self.btn_histogram.setToolTip("The height histogram of the levelled image, as curves: a peak at each terrace")
        self.btn_create = QtWidgets.QPushButton("Create window")
        self.btn_create.setToolTip("Open the levelled image in a new window (this window is not changed)")
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel
                                             | QtWidgets.QDialogButtonBox.StandardButton.Help)
        self.btn_ok = buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
        self.btn_ok.setToolTip("Level the image of the window: the background taken away (Undo: Ctrl+Z)")
        self.btn_help = buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Help)
        self.btn_help.setToolTip(HELP_TIP)
        left = QtWidgets.QVBoxLayout()
        left.addWidget(settings)
        left.addWidget(self.label_result)
        left.addWidget(self.table, 1)
        pictures = QtWidgets.QGridLayout()
        for column, (text, picture) in enumerate((("Terraces found", self.terraces_picture),
                                                  ("Without the background", self.levelled_picture))):
            label = QtWidgets.QLabel(text)
            label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            pictures.addWidget(label, 0, column)
            pictures.addWidget(picture, 1, column)
        actions = QtWidgets.QHBoxLayout()
        for button in (self.btn_copy, self.btn_histogram, self.btn_create):
            actions.addWidget(button)
        actions.addStretch(1)
        actions.addWidget(buttons)
        right = QtWidgets.QVBoxLayout()
        right.addLayout(pictures)
        right.addStretch(1)
        right.addLayout(actions)
        layout = QtWidgets.QHBoxLayout(self)
        layout.addLayout(left)
        layout.addLayout(right, 1)
        self._timer = QtCore.QTimer(self, singleShot=True, interval=250)
        self._timer.timeout.connect(self.compute)
        for spin in (self.spin_degree, self.spin_threshold, self.spin_area, self.spin_grow, self.spin_expected):
            spin.valueChanged.connect(self._timer.start)
        self.combo_mode.currentIndexChanged.connect(self._timer.start)
        self.btn_copy.clicked.connect(self.copy)
        self.btn_histogram.clicked.connect(lambda: self.open_dataset.emit(self.histogram_dataset(), {"shown": [True]}))
        self.btn_create.clicked.connect(self._create)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.helpRequested.connect(self.show_help)
        self.compute()

    def show_help(self) -> QtWidgets.QDialog:
        return show_tool_help(self, "Terraces & Step Height", TERRACE_HELP)

    def settings(self) -> dict:
        return {"degree": int(self.spin_degree.value()), "threshold": float(self.spin_threshold.value()),
                "min_area": int(self.spin_area.value()), "grow": int(self.spin_grow.value()),
                "mode": self.combo_mode.currentData(),
                "expected": float(self.spin_expected.value()) * self.height_factor}

    def compute(self) -> terraces.TerraceFit | None:
        self._timer.stop()
        s = self.settings()
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            labels = terraces.segment_terraces(self.data, s["threshold"], s["min_area"], s["grow"])
            self.fit = terraces.fit_terraces(self.data, labels, s["degree"], s["mode"], s["expected"])
        except ValueError as exc:
            self.fit = None
            self.label_result.setText(f"<span style='color:#b00020'>{exc}</span>")
            self.terraces_picture.show_labels(self.data, self.lut, labels if "labels" in locals() else None)
            self.levelled_picture.set_data(self.data, self.lut)
            self.table.setRowCount(0)
            self._update_buttons()
            return None
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        fit = self.fit
        self.terraces_picture.show_labels(self.data, self.lut, fit.labels)
        self.levelled_picture.set_data(fit.levelled(self.data), self.lut)
        self.label_result.setText(self.result_text())
        self.table.setRowCount(fit.count)
        for k in range(fit.count):
            values = [str(k + 1), area_text(fit.areas[k] * self.pixel[0] * self.pixel[1], self.length_unit, 4),
                      str(int(fit.levels[k])) if fit.levels[k] >= 0 else "—",
                      f"{fit.heights[k] / self.height_factor:.5g}"]
            for j, value in enumerate(values):
                self.table.setItem(k, j, QtWidgets.QTableWidgetItem(value))
        self.table.resizeColumnsToContents()
        self._update_buttons()
        return fit

    def _update_buttons(self) -> None:
        for button in (self.btn_copy, self.btn_histogram, self.btn_create, self.btn_ok):
            button.setEnabled(self.fit is not None)

    def _height(self, value: float) -> str:
        return f"{value / self.height_factor:.5g} {self.height_unit}".strip() if math.isfinite(value) else "—"

    def result_text(self) -> str:
        fit = self.fit
        lines = [f"<b>{fit.count} terraces</b>"]
        if fit.mode == "step":
            if math.isfinite(fit.step):
                error = f" ± {self._height(fit.step_error)}" if math.isfinite(fit.step_error) else ""
                lines.append(f"Step height: <b>{self._height(fit.step)}</b>{error}")
                lines.append("Levels: " + ", ".join(str(int(n)) for n in sorted(set(fit.levels.tolist()))))
            else:
                lines.append("Step height: — (the terraces are all at one level)")
        else:
            lines.append("Heights above the lowest terrace: "
                         + ", ".join(self._height(h) for h in sorted(fit.heights)))
        lines.append(f"Residual RMS: {self._height(fit.residual_rms)}")
        return "<br>".join(lines)

    def results(self) -> str:
        """The results as text (Copy results): the step height, then a table of the terraces."""
        fit = self.fit
        lines = [f"Terraces of {self.name}", f"Background degree\t{fit.degree}",
                 f"Heights\t{terraces.TERRACE_MODES[fit.mode]}"]
        if math.isfinite(fit.step):
            lines.append(f"Step height ({self.height_unit})\t{fit.step / self.height_factor:.6g}")
            if math.isfinite(fit.step_error):
                lines.append(f"Step height error ({self.height_unit})\t{fit.step_error / self.height_factor:.6g}")
        lines.append(f"Residual RMS ({self.height_unit})\t{fit.residual_rms / self.height_factor:.6g}")
        lines.append(f"Terrace\tArea (px)\tLevel\tHeight ({self.height_unit})")
        for k in range(fit.count):
            lines.append(f"{k + 1}\t{int(fit.areas[k])}\t{int(fit.levels[k])}\t{fit.heights[k] / self.height_factor:.6g}")
        return "\n".join(lines) + "\n"

    def copy(self) -> str:
        text = self.results()
        clipboard.copy_text(text)
        return text

    def histogram_dataset(self) -> SpectrumData:
        """The height histogram of the image without the background (terrace pixels), as curves."""
        flat = self.fit.levelled(self.data)[self.fit.labels > 0]
        flat = flat[np.isfinite(flat)]
        counts, edges = np.histogram(flat / self.height_factor, bins=200)
        return SpectrumData(name=f"{self.name} (terrace heights)", source_path=self.base.source_path,
                            source_format="Terraces", x=Axis(name="Height", unit=self.height_unit,
                                                             values=(edges[:-1] + edges[1:]) / 2),
                            channels=[Channel(name="Pixels", unit="", data=counts.astype(float))],
                            info={"Terraces of": self.name, "Terraces": self.fit.count})

    def _create(self) -> None:
        self.create_window = True
        self.accept()

    def done(self, result: int) -> None:
        self._timer.stop()
        if result == QtWidgets.QDialog.DialogCode.Accepted and self.store is not None:
            s = self.settings()
            for key in ("degree", "threshold", "min_area", "grow", "mode"):
                self.store.setValue(f"terraces/{key}", s[key])
        super().done(result)

    def step(self) -> dict:
        return {"step": terraces.TERRACE_LEVEL, **self.settings()}


# ============================================================================ grains
class GrainDialog(QtWidgets.QDialog):
    """Grain analysis: the grains — *Hills* above the *Level* (particles, islands) or *Holes* below it — marked
    (*Otsu*: the level that best splits the heights in two), touching grains split along the valleys between their
    summits (*Split touching grains*: summits at least *Summit distance* pixels apart), holes in grains filled,
    grains under *Minimum area* left out, those touching the image's edge too if asked, and those outside a range
    of any quantity (*Keep*).  *Use the image's mask*: the parts of the window's mask as the grains.

    The summary gives their number, coverage, density and the mean ± standard deviation of their area, equivalent
    diameter, height and volume; *Show table* / *Copy table* every grain (area, equivalent diameter, boundary length,
    height, mean / highest / lowest value, volume above the level, the axes and orientation of the ellipse with the
    same second moments, the centre); a click on a grain gives its values; *Histogram* of the quantity chosen, as
    curves; *Set as mask* gives the grains to the image as its mask; *Create window*: the grains as an image (their
    numbers, and the values inside them); *Help*: :data:`GRAIN_HELP`.  The window stays open beside the others."""

    open_dataset = QtCore.Signal(object, dict)
    status = QtCore.Signal(str)
    set_mask = QtCore.Signal(object, object)  # (the image window, the mask)

    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Grain Analysis — {window.dataset.name}")
        self.window_ = window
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
        self.grains: grain_tools.Grains | None = None
        self.labels: np.ndarray | None = None
        self.height_factor, self.height_unit = _height_scale(self.data, self.quantity[1])
        self.radio_kind = {}
        kind_row = QtWidgets.QHBoxLayout()
        for key, text in grain_tools.GRAIN_KINDS.items():
            radio = QtWidgets.QRadioButton(text)
            kind_row.addWidget(radio)
            self.radio_kind[key] = radio
        self.radio_kind["hills"].setChecked(True)
        self.spin_level = QtWidgets.QDoubleSpinBox()
        self.spin_level.setDecimals(5)
        self.spin_level.setRange(-1e12, 1e12)
        self.btn_otsu = QtWidgets.QPushButton("Otsu")
        self.btn_otsu.setToolTip("The level that best splits the values in two groups (Otsu's method)")
        self.chk_split = QtWidgets.QCheckBox("Split touching grains")
        self.chk_split.setToolTip("Cut grains that touch along the valleys between their summits (watershed)")
        self.spin_distance = QtWidgets.QSpinBox()
        self.spin_distance.setRange(1, 1000)
        self.spin_distance.setValue(5)
        self.spin_distance.setSuffix(" px")
        self.spin_distance.setToolTip("Two summits closer than this belong to one grain")
        self.chk_fill = QtWidgets.QCheckBox("Fill holes in grains")
        self.chk_fill.setChecked(True)
        self.spin_area = QtWidgets.QSpinBox()
        self.spin_area.setRange(1, 10_000_000)
        self.spin_area.setValue(4)
        self.spin_area.setSuffix(" px")
        self.chk_edge = QtWidgets.QCheckBox("Leave out grains touching the edge")
        self.combo_filter = QtWidgets.QComboBox()
        self.combo_filter.addItem("(all grains)", "")
        for key, (title, _kind) in grain_tools.QUANTITIES.items():
            if key not in ("centre_x", "centre_y"):
                self.combo_filter.addItem(title, key)
        self.edit_low, self.edit_high = QtWidgets.QLineEdit(), QtWidgets.QLineEdit()
        for edit, text in ((self.edit_low, "from"), (self.edit_high, "to")):
            edit.setPlaceholderText(text)
            edit.setToolTip("In the unit shown in the table (empty: no limit)")
            edit.setMaximumWidth(90)
        self.btn_mask = QtWidgets.QPushButton("Use the image's mask")
        self.btn_mask.setToolTip("The parts of the window's mask (Process ▸ Mask) as the grains")
        self.btn_mask.setEnabled(getattr(window, "mask", None) is not None)
        self.btn_apply = QtWidgets.QPushButton("Apply")
        self.btn_apply.setDefault(True)
        marking = QtWidgets.QGroupBox("Marking")
        form = QtWidgets.QFormLayout(marking)
        form.addRow(kind_row)
        level_row = QtWidgets.QHBoxLayout()
        level_row.addWidget(self.spin_level, 1)
        level_row.addWidget(self.btn_otsu)
        form.addRow(f"Level ({self.height_unit}):" if self.height_unit else "Level:", level_row)
        form.addRow(self.chk_split)
        form.addRow("Summit distance:", self.spin_distance)
        form.addRow(self.chk_fill)
        form.addRow("Minimum area:", self.spin_area)
        form.addRow(self.chk_edge)
        keep_row = QtWidgets.QHBoxLayout()
        keep_row.addWidget(self.combo_filter, 1)
        keep_row.addWidget(self.edit_low)
        keep_row.addWidget(self.edit_high)
        form.addRow("Keep:", keep_row)
        form.addRow(self.btn_mask)
        form.addRow(self.btn_apply)
        self.label_summary = QtWidgets.QLabel()
        self.label_summary.setWordWrap(True)
        self.label_summary.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.label_grain = QtWidgets.QLabel("Click a grain on the picture: its values")
        self.label_grain.setWordWrap(True)
        self.label_grain.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.picture = LabelPreview(340)
        self.combo_histogram = QtWidgets.QComboBox()
        for key, (title, _kind) in grain_tools.QUANTITIES.items():
            self.combo_histogram.addItem(title, key)
        self.btn_histogram = QtWidgets.QPushButton("Histogram")
        self.btn_table = QtWidgets.QPushButton("Show table")
        self.btn_copy = QtWidgets.QPushButton("Copy table")
        self.btn_set_mask = QtWidgets.QPushButton("Set as mask")
        self.btn_set_mask.setToolTip("Give the grains to the image as its mask (Process ▸ Mask)")
        self.btn_window = QtWidgets.QPushButton("Create window")
        self.btn_help = QtWidgets.QPushButton("Help")
        self.btn_help.setToolTip(HELP_TIP)
        self.btn_exit = QtWidgets.QPushButton("Exit")
        left = QtWidgets.QVBoxLayout()
        left.addWidget(marking)
        left.addWidget(self.label_summary, 1)
        histogram_row = QtWidgets.QHBoxLayout()
        histogram_row.addWidget(self.combo_histogram, 1)
        histogram_row.addWidget(self.btn_histogram)
        actions = QtWidgets.QGridLayout()
        actions.addLayout(histogram_row, 0, 0, 1, 3)
        actions.addWidget(self.btn_table, 1, 0)
        actions.addWidget(self.btn_copy, 1, 1)
        actions.addWidget(self.btn_set_mask, 1, 2)
        actions.addWidget(self.btn_window, 2, 0)
        actions.addWidget(self.btn_help, 2, 1)
        actions.addWidget(self.btn_exit, 2, 2)
        right = QtWidgets.QVBoxLayout()
        right.addWidget(self.picture, 0, QtCore.Qt.AlignmentFlag.AlignHCenter)
        right.addWidget(self.label_grain)
        right.addStretch(1)
        right.addLayout(actions)
        layout = QtWidgets.QHBoxLayout(self)
        layout.addLayout(left)
        layout.addLayout(right, 1)
        finite = self.data[np.isfinite(self.data)]
        level = grain_tools.otsu_threshold(self.data) if finite.size else 0.0
        self.spin_level.setValue(level / self.height_factor)
        self.btn_otsu.clicked.connect(self._otsu)
        self.btn_apply.clicked.connect(self.apply)
        self.btn_mask.clicked.connect(self.use_mask)
        self.btn_histogram.clicked.connect(lambda: self.open_dataset.emit(
            self.histogram_dataset(self.combo_histogram.currentData()), {"shown": [True]}))
        self.btn_table.clicked.connect(self.show_table)
        self.btn_copy.clicked.connect(self.copy)
        self.btn_set_mask.clicked.connect(lambda: self.set_mask.emit(self.window_, self.labels > 0))
        self.btn_window.clicked.connect(lambda: self.open_dataset.emit(self.grain_image(), self._state()))
        self.btn_help.clicked.connect(self.show_help)
        self.btn_exit.clicked.connect(self.close)
        self.picture.label_clicked.connect(self.show_grain)
        self.apply()

    def show_help(self) -> QtWidgets.QDialog:
        return show_tool_help(self, "Grain Analysis", GRAIN_HELP)

    # -- helpers ------------------------------------------------------------------
    def kind(self) -> str:
        return next(key for key, radio in self.radio_kind.items() if radio.isChecked())

    def _otsu(self) -> None:
        self.spin_level.setValue(grain_tools.otsu_threshold(self.data) / self.height_factor)

    def _state(self) -> dict:
        return {"colormap": self.colormap, "palette": colormaps.colormap_state(self.colormap), "reverse": self.reverse}

    def _scale(self, key: str) -> tuple[float, str]:
        """(SI value of the unit shown, its name) of a quantity."""
        kind = grain_tools.QUANTITIES[key][1]
        values = self.grains.values[key] if self.grains is not None and self.grains.count else np.array([1.0])
        largest = float(np.nanmax(np.abs(values))) if np.isfinite(values).any() else 1.0
        if kind == "height":
            return self.height_factor, self.height_unit
        if kind == "length":
            return prefixed_unit(largest or 1.0, self.length_unit)
        if kind == "area":
            text = area_text(largest or 1.0, self.length_unit)
            name = text.split(" ", 1)[1] if " " in text else ""
            return {"nm²": 1e-18, "µm²": 1e-12, "mm²": 1e-6}.get(name, 1.0), name
        if kind == "volume":
            area_factor, area_unit = self._scale("area")
            if area_unit == f"{self.height_unit}²" and self.height_unit:  # e.g. nm × nm² = nm³
                return area_factor * self.height_factor, f"{self.height_unit}³"
            return area_factor * self.height_factor, "·".join(u for u in (self.height_unit, area_unit) if u)
        return 1.0, "°" if kind == "angle" else ""

    def _limits(self) -> dict:
        key = self.combo_filter.currentData()
        if not key:
            return {}
        factor = self._scale(key)[0]

        def number(edit):
            try:
                return float(edit.text().replace(",", ".")) * factor if edit.text().strip() else None
            except ValueError:
                return None
        return {key: (number(self.edit_low), number(self.edit_high))}

    # -- marking ------------------------------------------------------------------
    def apply(self, labels: np.ndarray | None = None) -> grain_tools.Grains:
        """Apply: the grains with the settings chosen (or the parts of ``labels``), the picture and the summary."""
        kind, level = self.kind(), self.spin_level.value() * self.height_factor
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            if labels is None or isinstance(labels, bool):
                labels, level = grain_tools.mark_grains(self.data, level, kind, self.chk_split.isChecked(),
                                                        self.spin_distance.value(), self.spin_area.value(),
                                                        self.chk_fill.isChecked())
            measured = grain_tools.measure_grains(self.data, labels, self.pixel, level, kind, self.frame_origin)
            self.grains = measured  # (the limits are read in the units of these grains)
            kept = grain_tools.filter_grains(measured, self._limits(), self.chk_edge.isChecked())
            self.labels = kept
            self.grains = grain_tools.measure_grains(self.data, kept, self.pixel, level, kind, self.frame_origin)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.picture.show_labels(self.data, self.lut, self.labels, self.levels)
        self.label_summary.setText(self.summary_text())
        self.label_grain.setText("Click a grain on the picture: its values")
        found = self.grains.count > 0
        for button in (self.btn_histogram, self.btn_table, self.btn_copy, self.btn_set_mask, self.btn_window):
            button.setEnabled(found)
        self.status.emit(f"Grain analysis: {self.grains.count} grains, {100 * self.grains.coverage():.3g} % covered")
        return self.grains

    def use_mask(self) -> grain_tools.Grains | None:
        from scipy import ndimage

        mask = getattr(self.window_, "mask", None)
        if mask is None or mask.shape != self.data.shape:
            return None
        labels, _ = ndimage.label(mask)
        return self.apply(labels.astype(np.int64))

    # -- results ------------------------------------------------------------------
    def summary_text(self) -> str:
        g = self.grains
        lines = [f"<b>{g.count} grains</b>, covering {100 * g.coverage():.4g} % of the image"]
        if self.length_unit == "m" and g.count:
            lines.append(f"Density: {g.density() * 1e-12:.4g} per µm²")
        for key in ("area", "diameter", "height", "volume"):
            if not g.count:
                break
            mean, sd, _low, _high = g.statistics(key)
            factor, unit = self._scale(key)
            lines.append(f"{grain_tools.QUANTITIES[key][0]}: {mean / factor:.4g} ± {sd / factor:.3g} {unit}".rstrip())
        lines.append(f"Level: {self.grains.level / self.height_factor:.5g} {self.height_unit}".rstrip())
        return "<br>".join(lines)

    def show_grain(self, label: int) -> None:
        """The values of the grain clicked (highlighted on the picture)."""
        if self.grains is None or label <= 0 or label > self.grains.count:
            self.label_grain.setText("Click a grain on the picture: its values")
            self.picture.show_labels(self.data, self.lut, self.labels, self.levels)
            return
        k = label - 1
        parts = []
        for key in ("area", "diameter", "height", "volume", "major", "minor", "orientation"):
            factor, unit = self._scale(key)
            parts.append(f"{grain_tools.QUANTITIES[key][0]} {self.grains.values[key][k] / factor:.4g} {unit}".rstrip())
        edge = " (touches the edge)" if self.grains.touches_edge[k] else ""
        self.label_grain.setText(f"<b>Grain {label}</b>{edge}: " + ", ".join(parts))
        self.picture.show_labels(self.data, self.lut, self.labels, self.levels, highlight=label)

    def table(self) -> tuple[list[str], list[list[float]]]:
        header, columns = ["Grain"], []
        for key, (title, _kind) in grain_tools.QUANTITIES.items():
            factor, unit = self._scale(key)
            header.append(f"{title} ({unit})" if unit else title)
            columns.append(self.grains.values[key] / factor)
        header.append("Touches the edge")
        rows = [[k + 1, *(float(c[k]) for c in columns), float(self.grains.touches_edge[k])]
                for k in range(self.grains.count)]
        return header, rows

    def table_text(self) -> str:
        header, rows = self.table()
        lines = ["\t".join(header)] + ["\t".join(f"{v:.6g}" for v in row) for row in rows]
        return "\n".join(lines) + "\n"

    def copy(self) -> str:
        text = self.table_text()
        clipboard.copy_text(text)
        self.status.emit(f"Copied the {self.grains.count} grains to the clipboard")
        return text

    def show_table(self) -> QtWidgets.QDialog:
        header, rows = self.table()
        return _table_dialog(self, f"Grains — {self.name}", header, rows)

    def histogram_dataset(self, key: str) -> SpectrumData:
        factor, unit = self._scale(key)
        values = self.grains.values[key] / factor
        values = values[np.isfinite(values)]
        bins = int(min(50, max(5, round(math.sqrt(max(values.size, 1)) * 2))))
        counts, edges = np.histogram(values, bins=bins)
        title = grain_tools.QUANTITIES[key][0]
        return SpectrumData(name=f"{self.name} (grain {title.lower()} histogram)", source_path=self.base.source_path,
                            source_format="Grain analysis",
                            x=Axis(name=title, unit=unit, values=(edges[:-1] + edges[1:]) / 2),
                            channels=[Channel(name="Number of grains", unit="", data=counts.astype(float))],
                            info={"Grains of": self.name, "Grains": self.grains.count, "Intervals": bins})

    def grain_image(self) -> ImageData:
        """Create window: the values inside the grains (no data outside) and the grains' numbers, as an image."""
        name, unit = self.quantity
        channel = self.base.channels[self.channel_index]
        inside = np.where(self.labels > 0, self.data, np.nan)
        values = dataclasses.replace(channel, name=f"{name} (grains)", unit=unit, data=inside,
                                     meta={**channel.meta, "Processing": f"grain analysis: {self.grains.count} grains"})
        numbers = Channel(name="Grains", unit="", data=self.labels.astype(float),
                          meta={"Processing": "grain analysis: grain numbers"})
        return dataclasses.replace(self.base, name=f"{self.name} (grains)", channels=[values, numbers])
