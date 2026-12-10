# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Advanced process ▸ KPFM analysis: the contact potential difference V_CPD of Kelvin probe force spectroscopy — each
Δf(V) curve fitted by a parabola (:mod:`yispm.processing.kpfm`) —, in a window of its own beside the data (which are
not changed).  The data:

* **a window of curves**: its frequency shift curves (found by their name, else their unit Hz; else every curve);
  **the files selected in the data browser** (*Use the files selected in the data browser*): the frequency shift of
  each — one curve: its parabola and V_CPD; several: the table of every V_CPD and their map, one pixel per curve in
  their order, left to right (*Columns*: the curves of a raster folded into rows, top to bottom);
* **a line spectroscopy** (line or gate map): V_CPD against the position along the line;
* **a grid spectroscopy**: the V_CPD map, with a line cut (drag its ends; *Width*: parallel lines averaged) and its
  profile.

Line, gate and grid maps: the signal shown in their window (the frequency shift is shown there when the panel opens).
Curves measured both ways ("… (forward)" / "… (backward)", or the backward sweeps of the files): **Compare forward and
backward** fits both, the hysteresis V_CPD(fwd) − V_CPD(bwd) in the table and the summary, both curves drawn.
**Detect charging steps**: the jumps of Δf(V) where an electron hops (larger than a number of times the noise) are
marked, each branch (charge state) with its own parabola and V*.  **Profile against** the curve number or the tip
height (the first and the step typed: a series of heights), the profile showing V_CPD, Δf*, the curvature or
∂²C/∂z² — e.g. V_CPD(z).
*Range* limits the biases fitted; *Bias applied to* sets the sign of V_CPD; f0 and k (optional) give ∂²C/∂z².  A
click on the map or on a row of the table shows that curve with its parabola.  *Create window*: the curve shown with
its parabola, the V_CPD map (an image window: Δf*, the curvature, σ and R² as more channels — its profiles and image
tools), V_CPD of each curve or along the line, and along the line cut; *Copy table*: every curve or point.  Each
picture has its own *Create window* too, in its lower left corner, shown only while the mouse is over it (user's
wish): what it shows, as the menu makes it — the curve with its parabola, the V_CPD map, the profile (along the line
cut, along the line, of each curve).
"""

from __future__ import annotations

import html
import math
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtWidgets

from ..core.data import Axis, Channel, GridData, ImageData, SpectrumData
from ..core.units import format_quantity
from ..io import load_file
from ..processing import kpfm
from ..processing.force_deconvolution import frequency_shift_curves
from ..processing.qpi import line_cut
from . import representation
from .colormaps import colormap_state
from .curve_style import LineStyle
from .data_windows import (GridWindow, ImagePlot, SpectrumWindow, add_create_window_button, add_grid_button,
                           add_map_create_window_button, style_plot)
from .fit_tools import NumberField, curve_output_style, data_line, fill_table, number, results_table
from .formula_view import FormulaView
from .line_window import LineWindow
from .portable import figure_pt  # (texts of figures as large on macOS as elsewhere)

CUT_PEN = pg.mkPen((255, 190, 0), width=2)
TABLE_ROWS = 2000  # the table of a grid: its statistics (every point copied with Copy table)
STEP_PEN = pg.mkPen((150, 60, 170), width=1.4, style=QtCore.Qt.PenStyle.DashLine)  # a charging step
BRANCH_PEN = pg.mkPen((230, 120, 0), width=1.6)                                     # a branch's parabola
BACK_PEN = pg.mkPen((30, 90, 200), width=1.2, style=QtCore.Qt.PenStyle.DashLine)    # the backward sweep
# Profile shows: key -> (item, quantity, unit)
PROFILE_QUANTITIES = {"vcpd": ("V_CPD", "V_CPD", "V"), "top": ("Δf* (at the vertex)", "Δf*", "Hz"),
                      "curvature": ("Curvature c2", "c2", "Hz/V²"),
                      "capacitance": ("∂²C/∂z² (with f0, k)", "∂²C/∂z²", "F/m²")}


def frequency_shift_name(channels) -> str | None:
    """The name of the frequency shift among channels (by name, else unit Hz)."""
    found = frequency_shift_curves([(c.name, None, None, c.unit) for c in channels])
    return channels[found[0]].name if found else None


class KPFMDialog(QtWidgets.QDialog):
    """KPFM analysis of curves, a line or a grid of Δf(V) spectra (see the module's description)."""

    open_dataset = QtCore.Signal(object, dict)  # a window to open: (dataset, its display settings)
    status = QtCore.Signal(str)

    def __init__(self, window=None, paths: list[Path] | None = None, parent=None,
                 store: QtCore.QSettings | None = None, browser_paths=None):
        """``window``: a window of curves, a line (gate) or a grid window; else ``paths``: files of Δf(V) spectra;
        ``browser_paths()``: the files selected in the data browser.  ValueError without Δf(V) data."""
        super().__init__(parent)
        self.store = store
        self._browser_paths = browser_paths
        self.window = None
        self._watched = None  # (the line or grid window whose channel and direction are followed)
        self._paths = None
        self.kind = "curves"
        self.fits: kpfm.ParabolaFits | None = None
        self.back_fits: kpfm.ParabolaFits | None = None  # (Compare forward and backward: the backward sweeps')
        self.steps: list | None = None                   # (Detect charging steps: the steps of each curve)
        self._path_backward: list | None = None           # (files: the backward sweep of each, or None)
        self.selected = 0
        self._cut: tuple | None = None

        # ---- settings
        self.label_source = QtWidgets.QLabel()
        self.label_source.setWordWrap(True)
        self.btn_browser = QtWidgets.QPushButton("Use the files selected in the data browser")
        self.btn_browser.setToolTip("The frequency shift spectra selected in the data browser (Ctrl / Shift + "
                                    "click), one curve each, in the browser's order")
        self.btn_browser.setEnabled(browser_paths is not None)
        self.btn_refresh = QtWidgets.QPushButton("Refresh")
        self.btn_refresh.setToolTip("The data again (e.g. another channel or direction shown in the window)")
        formula = FormulaView()
        formula.set_latex(kpfm.LATEX, kpfm.FORMULA)
        formula.setToolTip("The frequency shift of the electrostatic force (small amplitude): a parabola of vertex V*")
        reference = QtWidgets.QLabel(kpfm.REFERENCES)
        reference.setWordWrap(True)
        reference.setStyleSheet("color: #555;")
        stored = (lambda key, default: float(store.value(f"kpfm/{key}", default))) if store else \
            (lambda key, default: default)
        self.field_low = NumberField(1.0, math.nan, 80)
        self.field_high = NumberField(1.0, math.nan, 80)
        for field in (self.field_low, self.field_high):
            field.setToolTip("The biases fitted (V; empty: the whole sweep)")
        self.btn_whole = QtWidgets.QPushButton("Whole")
        self.btn_whole.setToolTip("The whole sweep")
        self.combo_bias = QtWidgets.QComboBox()
        for key, text in kpfm.BIAS_ON.items():
            self.combo_bias.addItem(text, key)
        self.combo_bias.setCurrentIndex(max(0, self.combo_bias.findData(
            str(store.value("kpfm/bias_on", "sample")) if store else "sample")))
        self.combo_bias.setToolTip("The electrode the bias is applied to: V_CPD = V* (sample) or −V* (tip)")
        self.field_f0 = NumberField(1.0, stored("f0", math.nan), 100)
        self.field_f0.setToolTip("Optional: the resonance frequency (Hz) — with k, ∂²C/∂z² = −4k·c2/f0")
        self.field_k = NumberField(1.0, stored("k", math.nan), 100)
        self.field_k.setToolTip("Optional: the spring constant (N/m)")
        self.check_sweeps = QtWidgets.QCheckBox("Compare forward and backward")
        self.check_sweeps.setToolTip("Curves measured both ways (forward and backward sweeps): both fitted, the "
                                     "hysteresis V_CPD(fwd) − V_CPD(bwd) in the table and the summary, both curves "
                                     "drawn (e.g. a charge state changed on the way)")
        self.check_steps = QtWidgets.QCheckBox("Detect charging steps")
        self.check_steps.setToolTip("Jumps of Δf(V) between two points — an electron hopping between the tip and an "
                                    "adsorbate or a quantum dot — marked on the curve, each branch (charge state) "
                                    "fitted by its own parabola (its V*); the steps of each curve in the table")
        self.spin_steps = QtWidgets.QDoubleSpinBox()
        self.spin_steps.setRange(3.0, 50.0)
        self.spin_steps.setDecimals(1)
        self.spin_steps.setValue(stored("step_threshold", kpfm.STEP_THRESHOLD))
        self.spin_steps.setPrefix("jumps > ")
        self.spin_steps.setSuffix(" × noise")
        self.spin_steps.setToolTip("A step: a jump of Δf larger than this many times the noise of the curve (lower: "
                                   "more sensitive)")
        self.combo_against = QtWidgets.QComboBox()
        self.combo_against.addItem("Curve number", "number")
        self.combo_against.addItem("Tip height", "height")
        self.combo_against.setToolTip("The X of the profile (and of Create window ▸ V_CPD of each curve): the number of "
                                      "the curve, or the tip height of each — the first and the step typed (curves "
                                      "measured at heights one step apart, in their order)")
        self.field_z0 = NumberField(1e-12, stored("z_first", 0.0), 70)
        self.field_z0.setToolTip("The tip height of the first curve (pm; e.g. Δz from the setpoint)")
        self.field_dz = NumberField(1e-12, stored("z_step", 10e-12), 70)
        self.field_dz.setToolTip("The height step from one curve to the next (pm; negative: closer)")
        self.combo_profile = QtWidgets.QComboBox()
        for key, text in PROFILE_QUANTITIES.items():
            self.combo_profile.addItem(text[0], key)
        self.combo_profile.setToolTip("What the profile shows: V_CPD, Δf* (the frequency shift at the vertex: the "
                                      "non-electrostatic part), the curvature c2 or ∂²C/∂z² (with f0 and k)")
        self.spin_columns = QtWidgets.QSpinBox()
        self.spin_columns.setRange(1, 100_000)
        self.spin_columns.setToolTip("The map of several curves: this many per row, left to right, the rows from the "
                                     "top (one row: all the curves side by side)")
        self.spin_width = QtWidgets.QSpinBox()
        self.spin_width.setRange(1, 99)
        self.spin_width.setValue(1)
        self.spin_width.setSuffix(" px")
        self.spin_width.setToolTip("The line cut: parallel lines one pixel apart averaged")
        self.label_summary = QtWidgets.QLabel()
        self.label_summary.setWordWrap(True)
        self.label_summary.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.table = results_table()
        self.table.setToolTip("Click a row: that curve with its parabola")
        self.btn_copy = QtWidgets.QPushButton("Copy table")
        self.btn_copy.setToolTip("Every curve (or every point of the grid) as tab-separated text")
        self.btn_create = QtWidgets.QPushButton("Create window")
        menu = QtWidgets.QMenu(self.btn_create)
        self.act_curve = menu.addAction("Curve shown with its parabola", lambda: self.create_window("curve"))
        self.act_map = menu.addAction("V_CPD map (image window)", lambda: self.create_window("map"))
        self.act_each = menu.addAction("V_CPD of each curve", lambda: self.create_window("each"))
        self.act_cut = menu.addAction("V_CPD along the line cut", lambda: self.create_window("cut"))
        self.btn_create.setMenu(menu)

        settings = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(settings)
        form.setContentsMargins(4, 4, 4, 4)
        form.addRow(self.label_source)
        sources = QtWidgets.QHBoxLayout()
        sources.addWidget(self.btn_browser, 1)
        sources.addWidget(self.btn_refresh)
        form.addRow(sources)
        form.addRow(formula)
        form.addRow(reference)
        range_row = QtWidgets.QHBoxLayout()
        range_row.addWidget(self.field_low)
        range_row.addWidget(QtWidgets.QLabel("to"))
        range_row.addWidget(self.field_high)
        range_row.addWidget(QtWidgets.QLabel("V"))
        range_row.addWidget(self.btn_whole)
        range_row.addStretch(1)
        form.addRow("Range:", range_row)
        form.addRow("Bias applied to:", self.combo_bias)
        form.addRow("Sweeps:", self.check_sweeps)
        steps_row = QtWidgets.QHBoxLayout()
        steps_row.addWidget(self.check_steps)
        steps_row.addWidget(self.spin_steps)
        steps_row.addStretch(1)
        form.addRow("Charging steps:", steps_row)
        against_row = QtWidgets.QHBoxLayout()
        against_row.addWidget(self.combo_against)
        self.label_z0, self.label_dz = QtWidgets.QLabel("first (pm):"), QtWidgets.QLabel("step (pm):")
        for widget in (self.label_z0, self.field_z0, self.label_dz, self.field_dz):
            against_row.addWidget(widget)
        against_row.addStretch(1)
        form.addRow("Profile against:", against_row)
        form.addRow("Profile shows:", self.combo_profile)
        cantilever = QtWidgets.QHBoxLayout()
        cantilever.addWidget(QtWidgets.QLabel("f0 (Hz):"))
        cantilever.addWidget(self.field_f0)
        cantilever.addWidget(QtWidgets.QLabel("k (N/m):"))
        cantilever.addWidget(self.field_k)
        cantilever.addStretch(1)
        form.addRow("∂²C/∂z²:", cantilever)
        form.addRow("Columns of the map:", self.spin_columns)
        form.addRow("Line cut width:", self.spin_width)
        form.addRow(self.label_summary)
        form.addRow(self.table)
        buttons = QtWidgets.QHBoxLayout()
        buttons.addWidget(self.btn_copy)
        buttons.addStretch(1)
        buttons.addWidget(self.btn_create)
        form.addRow(buttons)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidget(settings)
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(470)

        # ---- the pictures
        self.plot_fit = pg.PlotWidget(background="w")
        style_plot(self.plot_fit)
        self.plot_fit.addLegend(offset=(-10, 10))
        self.plot_fit.setLabel("bottom", "Bias", units="V")
        self.plot_fit.setLabel("left", "Δf", units="Hz")
        self.curve_data = self.plot_fit.plot(pen=None, symbol="o", symbolSize=4, symbolPen=pg.mkPen((90, 90, 90)),
                                             symbolBrush=None, name="Δf")
        self.curve_parabola = self.plot_fit.plot(pen=pg.mkPen((210, 40, 40), width=2), name="parabola")
        self.line_vertex = pg.InfiniteLine(angle=90, pen=pg.mkPen((30, 90, 200), width=1.5,
                                                                  style=QtCore.Qt.PenStyle.DashLine))
        self.plot_fit.addItem(self.line_vertex)
        self.curve_back = self.plot_fit.plot(pen=None, symbol="o", symbolSize=4, symbolPen=pg.mkPen((30, 90, 200)),
                                             symbolBrush=None, name="Δf backward")
        self.curve_back_parabola = self.plot_fit.plot(pen=BACK_PEN, name="parabola backward")
        self._step_items: list = []  # (Detect charging steps: the lines of the steps, the branches' parabolas)
        self.map = ImagePlot()
        self.map.set_colormap(representation.current().palette_name())
        self.map.set_interpolation("none")  # (each pixel a curve or a point of the grid: sharp blocks)
        self.marker = pg.ScatterPlotItem(size=14, symbol="+", pen=pg.mkPen((0, 200, 255), width=2))
        self.map.plot.addItem(self.marker)
        self.roi = pg.LineSegmentROI([(0.0, 0.0), (1.0, 0.0)], pen=CUT_PEN)
        self.roi.setZValue(15)
        self.roi.setToolTip("The line cut: drag its ends or the line")
        self.map.plot.vb.addItem(self.roi, ignoreBounds=True)
        self.plot_profile = pg.PlotWidget(background="w")
        style_plot(self.plot_profile)
        self.curve_profile = self.plot_profile.plot(pen=pg.mkPen((20, 120, 60), width=2), symbol="o", symbolSize=4,
                                                    symbolBrush=(20, 120, 60))
        self.error_profile = pg.ErrorBarItem(pen=pg.mkPen((20, 120, 60, 120)))
        self.plot_profile.addItem(self.error_profile)
        self.curve_profile_back = self.plot_profile.plot(pen=BACK_PEN, symbol="o", symbolSize=4,
                                                         symbolBrush=(30, 90, 200))
        # Create window in each picture's corner — beside the map's "A" button, the graphs' grid lines button —, shown
        # while the mouse is over it (user's wish): what the picture shows, as the menu of Create window makes it
        for plot in (self.plot_fit, self.plot_profile):
            add_grid_button(plot)
        add_create_window_button(self.plot_fit, lambda: self.create_shown("curve")).setToolTip(
            "The curve shown with its parabola in a window of curves (as Create window ▸ Curve shown with its "
            "parabola)")
        add_map_create_window_button(self.map, lambda: self.create_shown("map"),
                                     "The V_CPD map in an image window, with σ(V_CPD), Δf*, the curvature and R² as "
                                     "more channels (as Create window ▸ V_CPD map)")
        add_create_window_button(self.plot_profile, lambda: self.create_shown("profile")).setToolTip(
            "The V_CPD profile shown — along the line cut, along the line or of each curve — in a window of curves (as "
            "Create window ▸ V_CPD along the line cut, V_CPD of each curve)")
        self.split = QtWidgets.QSplitter(QtCore.Qt.Orientation.Vertical)
        for widget in (self.plot_fit, self.map, self.plot_profile):
            self.split.addWidget(widget)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(scroll)
        layout.addWidget(self.split, 1)

        self._timer = QtCore.QTimer(self, singleShot=True, interval=120)
        self._timer.timeout.connect(self.update_results)
        for signal in (self.field_low.edited, self.field_high.edited, self.combo_bias.currentIndexChanged,
                       self.field_f0.edited, self.field_k.edited, self.check_sweeps.toggled, self.check_steps.toggled,
                       self.spin_steps.valueChanged):
            signal.connect(lambda *_args: self._timer.start())
        for signal in (self.combo_against.currentIndexChanged, self.field_z0.edited, self.field_dz.edited,
                       self.combo_profile.currentIndexChanged):
            signal.connect(lambda *_args: self._profile_changed())
        self.spin_columns.valueChanged.connect(self._show_map)
        self.spin_width.valueChanged.connect(self._update_cut)
        self.btn_whole.clicked.connect(self._whole_range)
        self.btn_browser.clicked.connect(self.use_browser_files)
        self.btn_refresh.clicked.connect(lambda: self.update_results())
        self.btn_copy.clicked.connect(self.copy_table)
        self.table.cellClicked.connect(lambda row, _col: self.select(row))
        self.map.clicked.connect(self._map_clicked)
        self.map.enable_arrow_keys(self._map_point)  # (the map clicked: the arrow keys move the point)
        self.roi.sigRegionChanged.connect(self._update_cut)
        self._profile_changed()
        if window is not None:
            self.set_window(window)
        elif paths:
            self.set_paths(paths)
        else:
            raise ValueError("KPFM analysis: select a window of Δf(V) curves, a line or grid spectroscopy, or the "
                             "spectra in the data browser")
        self.resize(1350, 860)

    # ------------------------------------------------------------------ the data
    def set_window(self, window) -> None:
        """The data of a window of curves, a line (gate) or a grid window."""
        if isinstance(window, GridWindow):
            self.kind = "grid"
        elif isinstance(window, LineWindow):
            self.kind = "line"
        elif isinstance(window, SpectrumWindow):
            self.kind = "curves"
        else:
            raise ValueError("KPFM analysis: a window of Δf(V) curves, a line or a grid spectroscopy")
        self.window = window
        self._paths = None
        self._path_backward = None
        if self.kind in ("line", "grid"):
            name = frequency_shift_name(window.dataset.channels)
            if name is not None and window.combo_channel.currentText() != name:
                window.combo_channel.setCurrentText(name)  # (the frequency shift shown in its window)
            for combo in (window.combo_channel, window.combo_direction):
                combo.currentIndexChanged.connect(self._source_changed)
            self._watched = window
        self.setWindowTitle(f"KPFM analysis — {window.dataset.name}")
        self._new_data()

    def set_paths(self, paths: list[Path]) -> None:
        """The frequency shift spectra of files (one curve each, in their order)."""
        curves, failed, backward = [], [], []
        for path in paths:
            try:
                datasets = [d for d in load_file(Path(path)) if isinstance(d, SpectrumData)]
            except Exception as exc:  # noqa: BLE001 (listed to the user instead)
                failed.append(f"{Path(path).name}: {exc}")
                continue
            for dataset in datasets[:1]:
                channels = [c for c in dataset.channels if c.direction != "backward"] or dataset.channels
                index = frequency_shift_curves([(c.name, None, None, c.unit) for c in channels])
                if not index:
                    failed.append(f"{Path(path).name}: no frequency shift")
                    continue
                channel = channels[index[0]]
                x = channel.x if channel.x is not None else dataset.x.values
                curves.append((Path(path).stem, np.asarray(x, dtype=float), np.asarray(channel.data, dtype=float)))
                back = next((c for c in dataset.channels if c.direction == "backward" and c.name == channel.name
                             and channel.direction != "backward"), None)
                backward.append(None if back is None else (
                    f"{Path(path).stem} (backward)",
                    np.asarray(back.x if back.x is not None else dataset.x.values, dtype=float),
                    np.asarray(back.data, dtype=float)))
        if not curves:
            raise ValueError("KPFM analysis: no frequency shift spectrum in the files" + (
                ":\n" + "\n".join(failed[:8]) if failed else ""))
        if failed:
            self.status.emit("KPFM analysis: left out " + "; ".join(failed[:4]))
        self.window, self.kind, self._paths = None, "curves", curves
        self._path_backward = backward if any(b is not None for b in backward) else None
        self.setWindowTitle(f"KPFM analysis — {len(curves)} files")
        self._new_data()

    def use_browser_files(self) -> None:
        paths = self._browser_paths() if self._browser_paths is not None else []
        if not paths:
            QtWidgets.QMessageBox.information(self, "KPFM analysis", "Select the Δf(V) spectra in the data browser "
                                                                     "first (Ctrl+click or Shift+click)")
            return
        try:
            self.set_paths(list(paths))
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, "KPFM analysis", str(exc))

    def _source_changed(self, *_args) -> None:
        self._timer.start()

    def all_curves(self) -> list[tuple[str, np.ndarray, np.ndarray]]:
        """(name, bias, Δf) of every curve (kind "curves"): the files', or the frequency shifts plotted."""
        if self._paths is not None:
            return self._paths
        plotted = self.window.plotted_curves(self.window.plot)
        found = frequency_shift_curves(plotted) or list(range(len(plotted)))
        return [(plotted[k][0], plotted[k][1], plotted[k][2]) for k in found]

    def sweep_pairs(self) -> list[tuple[int, tuple]]:
        """(index in :meth:`all_curves`, its backward curve (name, bias, Δf)) of the curves measured both ways."""
        if self.kind != "curves":
            return []
        if self._paths is not None:
            return [(n, back) for n, back in enumerate(self._path_backward or []) if back is not None]
        curves = self.all_curves()
        return [(i, curves[j]) for i, j in kpfm.direction_pairs([name for name, _x, _y in curves])]

    def comparing(self) -> bool:
        """Compare forward and backward: ticked, with curves measured both ways."""
        return self.check_sweeps.isChecked() and bool(self.sweep_pairs())

    def curves(self) -> list[tuple[str, np.ndarray, np.ndarray]]:
        """(name, bias, Δf) of the curves fitted (kind "curves"): every one, or — Compare forward and backward — the
        forward ones of the pairs."""
        curves = self.all_curves()
        if self.comparing():
            return [curves[n] for n, _back in self.sweep_pairs()]
        return curves

    def backward_curves(self) -> list[tuple[str, np.ndarray, np.ndarray]]:
        """Compare forward and backward: the backward curve of each curve of :meth:`curves`."""
        return [back for _n, back in self.sweep_pairs()] if self.comparing() else []

    def heights(self) -> np.ndarray | None:
        """Profile against the tip height: the height of each curve (m; the first and the step typed), else None."""
        if self.combo_against.currentData() != "height" or self.kind != "curves" or self.fits is None:
            return None
        first, step = self.field_z0.value(), self.field_dz.value()
        if not (math.isfinite(first) and math.isfinite(step)):
            return None
        return first + step * np.arange(len(self.fits), dtype=float)

    def _spectra(self) -> tuple[np.ndarray, np.ndarray]:
        """(bias, spectra: points × bias) of a line or grid window, as its window shows them."""
        w = self.window
        if self.kind == "line":
            data, _label, _unit = w.displayed_spectra()
            return np.asarray(w.v, dtype=float), np.asarray(data, dtype=float)
        cube = np.asarray(w.cube(), dtype=float)
        return np.asarray(w.v, dtype=float), cube.reshape(-1, cube.shape[2])

    def _signal(self) -> tuple[str, str]:
        w = self.window
        if self.kind == "line":
            return w.label or "Signal", w.unit
        if self.kind == "grid":
            return w.label(), w.unit()
        return "Δf", "Hz"

    def _biases(self) -> np.ndarray:
        if self.kind == "curves":
            return np.concatenate([x for _name, x, _y in self.curves()])
        return self._spectra()[0]

    def _new_data(self) -> None:
        """Other data: the range, the columns and the pictures set for them."""
        v = self._biases()
        finite = v[np.isfinite(v)]
        for field, value in ((self.field_low, finite.min() if finite.size else math.nan),
                             (self.field_high, finite.max() if finite.size else math.nan)):
            field.set_value(float(value))
        count = len(self.curves()) if self.kind == "curves" else None
        self.spin_columns.blockSignals(True)
        self.spin_columns.setValue(max(1, count or 1))
        self.spin_columns.blockSignals(False)
        self.spin_columns.setEnabled(self.kind == "curves" and (count or 0) > 1)
        self.selected = 0
        self._cut = None
        self.update_results()

    def _whole_range(self) -> None:
        v = self._biases()
        finite = v[np.isfinite(v)]
        if finite.size:
            self.field_low.set_value(float(finite.min()))
            self.field_high.set_value(float(finite.max()))
        self.update_results()

    def _range(self) -> tuple[float | None, float | None]:
        low, high = self.field_low.value(), self.field_high.value()
        low, high = (low if math.isfinite(low) else None), (high if math.isfinite(high) else None)
        if low is not None and high is not None and low > high:
            low, high = high, low
        return low, high

    # ------------------------------------------------------------------ the results
    def update_results(self) -> kpfm.ParabolaFits | None:
        """Every curve fitted again (the range, the data or the settings changed), the pictures and the table."""
        low, high = self._range()
        try:
            if self.kind == "curves":
                curves = self.curves()
                self.fits = kpfm.fit_curves([(x, y) for _name, x, y in curves], low, high)
                self.names = [name for name, _x, _y in curves]
                backward = self.backward_curves()
                self.back_fits = (kpfm.fit_curves([(x, y) for _name, x, y in backward], low, high) if backward
                                  else None)
                self.steps = ([kpfm.find_steps(x, y, self.spin_steps.value(), low, high) for _name, x, y in curves]
                              if self.check_steps.isChecked() else None)
            else:
                v, spectra = self._spectra()
                self.fits = kpfm.fit_parabolas(v, spectra, low, high)
                self.names = [str(k) for k in range(len(self.fits))]
                self.back_fits, self.steps = None, None  # (a map: the steps of the point shown only)
        except ValueError as exc:
            self.fits = None
            self.back_fits = None
            self.label_summary.setText(f"<span style='color:#b00000'>{html.escape(str(exc))}</span>")
            return None
        self.selected = min(self.selected, len(self.fits) - 1)
        self._describe_source()
        self._fill_table()
        self._show_map()
        self.select(self.selected)
        self._update_enabled()
        return self.fits

    def vcpd(self) -> np.ndarray:
        return self.fits.vcpd(self.combo_bias.currentData())

    def _describe_source(self) -> None:
        signal = " ".join(t for t in self._signal() if t)
        if self.kind == "curves":
            where = (f"{len(self.fits)} file(s)" if self._paths is not None
                     else f"{len(self.fits)} curve(s) of {self.window.dataset.name}")
        elif self.kind == "line":
            where = f"the {len(self.fits)} spectra of the line {self.window.dataset.name} ({signal}, as shown there)"
        else:
            rows, cols = self.window.dataset.shape[:2]
            where = f"the {rows}×{cols} spectra of the grid {self.window.dataset.name} ({signal}, as shown there)"
        self.label_source.setText(f"<b>Data:</b> {html.escape(where)}")

    def _capacitance(self) -> np.ndarray | None:
        f0, k = self.field_f0.value(), self.field_k.value()
        return self.fits.capacitance(f0, k) if math.isfinite(f0) and math.isfinite(k) and f0 > 0 and k > 0 else None

    def rows(self) -> tuple[list[str], list[list[str]]]:
        """The header and the rows of every curve (point) — the table, Copy table —: with the tip height (Profile
        against the tip height), the backward sweep and the hysteresis (Compare forward and backward), the charging
        steps (Detect charging steps)."""
        fits, values = self.fits, self.vcpd()
        capacitance = self._capacitance()
        heights = self.heights()
        back = self.back_fits.vcpd(self.combo_bias.currentData()) if self.back_fits is not None else None
        cols = self.window.dataset.shape[1] if self.kind == "grid" else 1

        def where(n: int) -> str:
            if self.kind == "curves":
                return self.names[n]
            if self.kind == "line":
                return format_quantity(float(self.window.r[n]), self.window.r_unit, 6)
            return f"{n // cols}, {n % cols}"

        columns = [("#", lambda n: str(n + 1)),
                   ("Curve" if self.kind == "curves" else ("Position" if self.kind == "line" else "Row, column"),
                    where)]
        if heights is not None:
            columns.append(("Tip height (m)", lambda n: number(heights[n], 6)))
        columns += [("V_CPD (V)", lambda n: number(values[n], 7)),
                    ("σ(V_CPD) (V)", lambda n: number(fits.vertex_error[n], 3))]
        if back is not None:
            columns += [("V_CPD backward (V)", lambda n: number(back[n], 7)),
                        ("Hysteresis fwd − bwd (V)", lambda n: number(values[n] - back[n], 5))]
        columns += [("Δf* (Hz)", lambda n: number(fits.top[n], 6)),
                    ("c2 (Hz/V²)", lambda n: number(fits.curvature[n], 6)), ("R²", lambda n: number(fits.r2[n], 5))]
        if capacitance is not None:
            columns.append(("∂²C/∂z² (F/m²)", lambda n: number(capacitance[n], 4)))
        columns.append(("Points", lambda n: str(int(fits.points[n]))))
        if self.steps is not None:
            columns.append(("Charging steps (V)",
                            lambda n: ", ".join(f"{step.bias:.4g}" for step in self.steps[n]) or "none"))
        columns.append(("Status", lambda n: fits.status[n]))
        return ([title for title, _value in columns],
                [[value(n) for _title, value in columns] for n in range(len(fits))])

    def _fill_table(self) -> None:
        values = self.vcpd()
        stats = kpfm.statistics(values)
        flagged = sum(1 for s in self.fits.status if s != "ok")
        if len(self.fits) == 1:
            n = 0
            capacitance = self._capacitance()
            self.label_summary.setText(
                f"<b>V_CPD = {format_quantity(float(values[0]), 'V', 5)} ± "
                f"{format_quantity(float(self.fits.vertex_error[0]), 'V', 3)}</b><br>Δf* = "
                f"{format_quantity(float(self.fits.top[0]), 'Hz', 5)}, curvature c2 = {number(self.fits.curvature[0], 5)} "
                f"Hz/V², R² = {number(self.fits.r2[0], 5)}"
                + (f", ∂²C/∂z² = {number(capacitance[n], 4)} F/m²" if capacitance is not None else "")
                + (f"<br><span style='color:#b00000'>{html.escape(self.fits.status[0])}</span>"
                   if self.fits.status[0] != "ok" else ""))
        else:
            self.label_summary.setText(
                f"<b>V_CPD</b> of {stats['count']} curves: mean {format_quantity(stats['mean'], 'V', 5)}, standard "
                f"deviation {format_quantity(stats['std'], 'V', 3)}, from {format_quantity(stats['min'], 'V', 4)} to "
                f"{format_quantity(stats['max'], 'V', 4)}" + (f"; {flagged} flagged (see Status)" if flagged else ""))
        extra = []
        if self.back_fits is not None:
            hysteresis = kpfm.statistics(values - self.back_fits.vcpd(self.combo_bias.currentData()))
            extra.append(f"<b>Hysteresis</b> V_CPD(fwd) − V_CPD(bwd): mean {format_quantity(hysteresis['mean'], 'V', 4)}"
                         + (f", standard deviation {format_quantity(hysteresis['std'], 'V', 3)}"
                            if hysteresis["count"] > 1 else ""))
        if self.steps is not None:
            stepped = sum(1 for steps in self.steps if steps)
            extra.append(f"<b>Charging steps</b> in {stepped} of {len(self.steps)} curve(s)"
                         + (" (see the table; each branch fitted on the graph)" if stepped else ""))
        if extra:
            self.label_summary.setText(self.label_summary.text() + "<br>" + "<br>".join(extra))
        header, rows = self.rows()
        if self.kind == "grid":  # (its statistics; every point with Copy table)
            fill_table(self.table, ["Statistic", "Value"],
                       [["Points", str(len(self.fits))], ["Fitted", str(stats["count"])],
                        ["Mean V_CPD", format_quantity(stats["mean"], "V", 5)],
                        ["Standard deviation", format_quantity(stats["std"], "V", 3)],
                        ["Minimum", format_quantity(stats["min"], "V", 5)],
                        ["Maximum", format_quantity(stats["max"], "V", 5)], ["Flagged", str(flagged)]])
        else:
            fill_table(self.table, header, rows[:TABLE_ROWS])
        self.table.setVisible(len(self.fits) > 1)

    def _map_values(self) -> tuple[np.ndarray, tuple[float, float, float, float], tuple, tuple] | None:
        """(the V_CPD map, its rect, its X and Y quantities) of a grid or several curves; None otherwise."""
        values = self.vcpd()
        if self.kind == "grid":
            ds: GridData = self.window.dataset
            rows, cols = ds.shape[:2]
            sized = ds.x_size > 0 and ds.y_size > 0
            rect = (0.0, 0.0, ds.x_size, ds.y_size) if sized else (0.0, 0.0, float(cols), float(rows))
            unit = ds.xy_unit if sized else "px"
            return values.reshape(rows, cols), rect, ("X", unit), ("Y", unit)
        if self.kind == "curves" and len(values) > 1:
            grid = kpfm.arrange(values, self.spin_columns.value())
            return grid, (0.0, 0.0, float(grid.shape[1]), float(grid.shape[0])), ("Column", ""), ("Row", "")
        return None

    def _show_map(self, *_args) -> None:
        shown = self._map_values()
        self.map.setVisible(shown is not None)
        if shown is None:
            self._show_profile()
            return
        values, rect, x, y = shown
        self.map.set_image(values, rect)
        self.map.set_labels(x, y, ("V_CPD", "V"))
        QtCore.QTimer.singleShot(0, self.map.show_whole_image)  # (once the layout follows another shape)
        self.roi.setVisible(values.shape[0] > 1)
        if values.shape[0] > 1 and self._cut is None:  # (across the middle, at first)
            x0, y0, w, h = rect
            self._set_cut((x0 + 0.05 * w, y0 + h / 2), (x0 + 0.95 * w, y0 + h / 2))
        self._show_marker()
        self._show_profile()

    def _set_cut(self, start, end) -> None:
        handles = self.roi.getHandles()
        self.roi.blockSignals(True)
        self.roi.movePoint(handles[0], QtCore.QPointF(*start), finish=False)
        self.roi.movePoint(handles[1], QtCore.QPointF(*end), finish=False)
        self.roi.blockSignals(False)
        self._cut = (tuple(start), tuple(end))

    def _update_cut(self, *_args) -> None:
        points = [self.roi.mapToParent(handle.pos()) for handle in self.roi.getHandles()]
        self._cut = ((points[0].x(), points[0].y()), (points[1].x(), points[1].y()))
        self._show_profile()

    def cut_profile(self) -> tuple[np.ndarray, np.ndarray] | None:
        """(places along the line cut, V_CPD there) of a map of several rows; None otherwise."""
        shown = self._map_values()
        if shown is None or shown[0].shape[0] < 2 or self._cut is None:
            return None
        values, rect, _x, _y = shown
        places, cut = line_cut(values[:, :, np.newaxis], rect, *self._cut, self.spin_width.value())
        return places, cut[:, 0]

    def _show_profile(self) -> None:
        """The V_CPD profile: along the line cut (a map of several rows), along the line, or of each curve."""
        values = self.vcpd()
        errors = self.fits.vertex_error
        profile = self.cut_profile()
        if profile is not None:
            x, y = profile
            shown = self._map_values()
            name, unit = ("Distance", shown[2][1]) if shown is not None else ("Distance", "")
            e = np.zeros_like(y)
            self.plot_profile.setTitle("V_CPD along the line cut", size=f"{figure_pt(9)}pt")
        elif self.kind == "line":
            x, y, e = np.asarray(self.window.r, dtype=float), values, errors
            name, unit = self.window.r_name, self.window.r_unit
            self.plot_profile.setTitle("V_CPD along the line", size=f"{figure_pt(9)}pt")
        else:
            self._show_curves_profile()
            return
        self.curve_profile_back.setData([], [])
        self.plot_profile.setLabel("bottom", name, units=unit)
        self.plot_profile.setLabel("left", "V_CPD", units="V")
        self.curve_profile.setData(x, y, connect="finite")
        finite = np.isfinite(x) & np.isfinite(y) & np.isfinite(e)
        self.error_profile.setData(x=x[finite], y=y[finite], height=2 * e[finite])
        self.plot_profile.setVisible(len(values) > 1)

    def _show_curves_profile(self) -> None:
        """The profile of several curves: the quantity chosen (Profile shows) of each, against its number or its tip
        height (Profile against), the backward sweeps' too (Compare forward and backward)."""
        heights = self.heights()
        quantity, quantity_unit = PROFILE_QUANTITIES[self.combo_profile.currentData()][1:]
        y, e = self.profile_values(self.fits)
        if heights is not None:
            x, name, unit = heights, "Tip height", "m"
        else:
            x, name, unit = np.arange(1, len(y) + 1, dtype=float), "Curve", ""
        self.plot_profile.setTitle(f"{quantity} of each curve" + (" against the tip height" if heights is not None
                                                                  else ""), size=f"{figure_pt(9)}pt")
        self.plot_profile.setLabel("bottom", name, units=unit)
        self.plot_profile.setLabel("left", quantity, units=quantity_unit)
        self.curve_profile.setData(x, y, connect="finite")
        finite = np.isfinite(x) & np.isfinite(y) & np.isfinite(e)
        self.error_profile.setData(x=x[finite], y=y[finite], height=2 * e[finite])
        back = self.profile_values(self.back_fits)[0] if self.back_fits is not None else None
        self.curve_profile_back.setData(*((x, back) if back is not None else ([], [])), connect="finite")
        self.plot_profile.setVisible(len(y) > 1)

    def profile_values(self, fits: kpfm.ParabolaFits) -> tuple[np.ndarray, np.ndarray]:
        """(values, errors) of the quantity the profile shows (Profile shows), of ``fits``."""
        key = self.combo_profile.currentData()
        if key == "vcpd":
            return fits.vcpd(self.combo_bias.currentData()), fits.vertex_error
        zeros = np.zeros(len(fits))
        if key == "top":
            return fits.top, zeros
        if key == "curvature":
            return fits.curvature, zeros
        f0, k = self.field_f0.value(), self.field_k.value()
        return fits.capacitance(f0 if math.isfinite(f0) else 0.0, k if math.isfinite(k) else 0.0), zeros

    def _profile_changed(self) -> None:
        """Profile against / Profile shows changed: the profile and the table again."""
        height = self.combo_against.currentData() == "height"
        for widget in (self.label_z0, self.field_z0, self.label_dz, self.field_dz):
            widget.setVisible(height)
        if self.fits is not None:
            self._fill_table()
            self._show_profile()

    # ------------------------------------------------------------------ one curve
    def spectrum(self, n: int) -> tuple[str, np.ndarray, np.ndarray]:
        """(name, bias, Δf) of curve (point) ``n``."""
        if self.kind == "curves":
            return self.curves()[n]
        v, spectra = self._spectra()
        return self.names[n], v, spectra[n]

    def select(self, n: int) -> None:
        """Curve (point) ``n`` shown with its parabola, marked on the map."""
        if self.fits is None or not 0 <= n < len(self.fits):
            return
        self.selected = n
        name, v, y = self.spectrum(n)
        self.curve_data.setData(v, y, connect="finite")
        low, high = self._range()
        finite = v[np.isfinite(v)]
        lo = low if low is not None else float(finite.min())
        hi = high if high is not None else float(finite.max())
        fine = np.linspace(lo, hi, 300)
        self.curve_parabola.setData(fine, kpfm.parabola(self.fits.coefficients[n], fine))
        vertex = float(self.fits.vertex[n])
        self.line_vertex.setVisible(math.isfinite(vertex))
        if math.isfinite(vertex):
            self.line_vertex.setValue(vertex)
        where = (name if self.kind == "curves" else
                 format_quantity(float(self.window.r[n]), self.window.r_unit, 4) if self.kind == "line" else
                 f"row {n // self.window.dataset.shape[1]}, column {n % self.window.dataset.shape[1]}")
        title = (f"{html.escape(where)}: V* = {format_quantity(vertex, 'V', 4)}, V_CPD = "
                 f"{format_quantity(float(self.vcpd()[n]), 'V', 4)} ± "
                 f"{format_quantity(float(self.fits.vertex_error[n]), 'V', 3)}")
        if self.back_fits is not None:
            _back_name, back_v, back_y = self.backward_curves()[n]
            self.curve_back.setData(back_v, back_y, connect="finite")
            self.curve_back_parabola.setData(fine, kpfm.parabola(self.back_fits.coefficients[n], fine))
            back = float(self.back_fits.vcpd(self.combo_bias.currentData())[n])
            title += (f"; backward {format_quantity(back, 'V', 4)} (hysteresis "
                      f"{format_quantity(float(self.vcpd()[n]) - back, 'V', 3)})")
        else:
            self.curve_back.setData([], [])
            self.curve_back_parabola.setData([], [])
        title += self._show_steps(v, y, low, high)
        self.plot_fit.setTitle(title, size=f"{figure_pt(9)}pt")
        self._show_marker()

    def _show_steps(self, v: np.ndarray, y: np.ndarray, low, high) -> str:
        """Detect charging steps: the steps of the curve shown marked (dashed lines), each branch with its parabola;
        what to add to the graph's title."""
        for item in self._step_items:
            self.plot_fit.removeItem(item)
        self._step_items = []
        if not self.check_steps.isChecked():
            return ""
        steps = (self.steps[self.selected] if self.steps is not None
                 else kpfm.find_steps(v, y, self.spin_steps.value(), low, high))
        if not steps:
            return " · no charging step"
        for step in steps:
            line = pg.InfiniteLine(step.bias, angle=90, pen=STEP_PEN)
            line.setToolTip(f"Charging step at {format_quantity(step.bias, 'V', 4)}: Δf jumps by "
                            f"{format_quantity(step.jump, 'Hz', 3)}")
            self.plot_fit.addItem(line, ignoreBounds=True)
            self._step_items.append(line)
        vertices = []
        for branch in kpfm.fit_branches(v, y, steps, low, high):
            if branch.fit is None:
                continue
            fine = np.linspace(branch.low, branch.high, 120)
            curve = pg.PlotDataItem(fine, kpfm.parabola(branch.fit.coefficients[0], fine), pen=BRANCH_PEN)
            self.plot_fit.addItem(curve)
            self._step_items.append(curve)
            vertices.append(format_quantity(float(branch.fit.vcpd(self.combo_bias.currentData())[0]), "V", 4))
        biases = ", ".join(format_quantity(step.bias, "V", 4) for step in steps)
        return (f" · {len(steps)} charging step{'s' if len(steps) > 1 else ''} at {biases}"
                + (f"; branches V_CPD = {', '.join(vertices)}" if vertices else ""))

    def _show_marker(self) -> None:
        shown = self._map_values()
        if shown is None:
            self.marker.setData([], [])
            return
        values, (x0, y0, w, h), _x, _y = shown
        rows, cols = values.shape
        n = self.selected
        row, col = (n // cols, n % cols)
        self.marker.setData([x0 + (col + 0.5) * w / cols], [y0 + h - (row + 0.5) * h / rows])

    def _map_point(self) -> tuple[int, int] | None:
        """(row, column) of the curve or grid point chosen, on the map shown (None: no map)."""
        data = self.map.data
        return divmod(self.selected, data.shape[1]) if data is not None and self.map.isVisible() else None

    def _map_clicked(self, row: int, col: int) -> None:
        shown = self._map_values()
        if shown is None:
            return
        n = row * shown[0].shape[1] + col
        if n < len(self.fits):
            self.select(n)
            if self.table.isVisible() and n < self.table.rowCount() and self.kind != "grid":
                self.table.selectRow(n)

    def _update_enabled(self) -> None:
        several = len(self.fits) > 1
        pairs = bool(self.sweep_pairs())
        self.check_sweeps.setEnabled(pairs)
        self.check_sweeps.setText("Compare forward and backward" if pairs or self.kind != "curves" else
                                  "Compare forward and backward (no curve measured both ways)")
        curves = self.kind == "curves" and several
        self.combo_against.setEnabled(curves)
        self.combo_profile.setEnabled(curves)
        self.act_map.setEnabled(self._map_values() is not None)
        self.act_each.setEnabled(several and self.kind != "grid")
        self.act_cut.setEnabled(self.cut_profile() is not None)
        self.spin_width.setEnabled(self.cut_profile() is not None)
        self.btn_copy.setEnabled(several)

    # ------------------------------------------------------------------ out
    def copy_table(self) -> str:
        header, rows = self.rows()
        text = "\n".join("\t".join(r) for r in [header, *rows])
        QtWidgets.QApplication.clipboard().setText(text)
        self.status.emit(f"KPFM analysis: {len(rows)} rows copied")
        return text

    def _info(self) -> dict:
        low, high = self._range()
        source = (self.window.dataset.name if self.window is not None else f"{len(self.fits)} files")
        return {"KPFM analysis of": source, "Signal": " ".join(t for t in self._signal() if t),
                "Fit": kpfm.FORMULA, "Bias applied to": kpfm.BIAS_ON[self.combo_bias.currentData()],
                "Range": (f"{format_quantity(low, 'V', 5) if low is not None else 'start'} … "
                          f"{format_quantity(high, 'V', 5) if high is not None else 'end'}"),
                "References": kpfm.REFERENCES}

    def create_window(self, what: str):
        """Create window: ``curve`` (the curve shown with its parabola), ``map`` (the V_CPD map as an image),
        ``each`` (V_CPD of each curve, or along the line), ``cut`` (V_CPD along the line cut)."""
        if self.fits is None:
            return None
        fits, values = self.fits, self.vcpd()
        source = self.window.dataset if self.window is not None else None
        name = source.name if source is not None else f"{len(fits)} files"
        path = source.source_path if source is not None else Path(name)
        info = self._info()
        if what == "curve":
            label, v, y = self.spectrum(self.selected)
            low, high = self._range()
            keep = np.isfinite(v) & np.isfinite(y)
            fine = np.linspace(low if low is not None else float(np.min(v[keep])),
                               high if high is not None else float(np.max(v[keep])), 400)
            channels = [Channel(name=f"Δf {label}", unit="Hz", data=y[keep], x=v[keep], meta={"Signal": "Δf"}),
                        Channel(name="Parabola", unit="Hz", data=kpfm.parabola(fits.coefficients[self.selected], fine),
                                x=fine, meta={"Signal": "Δf"})]
            info["V_CPD"] = (float(values[self.selected]), "V")
            info["σ(V_CPD)"] = (float(fits.vertex_error[self.selected]), "V")
            dataset = SpectrumData(name=f"{name} (KPFM parabola, {label})", source_path=path,
                                   source_format="KPFM analysis", channels=channels,
                                   x=Axis(name="Bias", unit="V", values=v[keep]), info=info)
            lines = {0: data_line(), 1: LineStyle(colour=(210, 40, 40), width=2.0)}
            self.open_dataset.emit(dataset, {"shown": [True, True], "curve_styles": {"0": curve_output_style(lines)}})
            return dataset
        if what == "map":
            shown = self._map_values()
            if shown is None:
                return None
            _values, _rect, _x, _y = shown
            reshape = (lambda a: np.asarray(a, dtype=float).reshape(_values.shape)) if self.kind == "grid" else \
                (lambda a: kpfm.arrange(a, self.spin_columns.value()))
            channels = [Channel(name="V_CPD", unit="V", data=reshape(values)),
                        Channel(name="σ(V_CPD)", unit="V", data=reshape(fits.vertex_error)),
                        Channel(name="Δf*", unit="Hz", data=reshape(fits.top)),
                        Channel(name="Curvature c2", unit="Hz/V²", data=reshape(fits.curvature)),
                        Channel(name="R²", unit="", data=reshape(fits.r2))]
            capacitance = self._capacitance()
            if capacitance is not None:
                channels.append(Channel(name="∂²C/∂z²", unit="F/m²", data=reshape(capacitance)))
            if self.kind == "grid" and source.x_size > 0 and source.y_size > 0:
                geometry = dict(x_size=source.x_size, y_size=source.y_size, x_offset=source.x_offset,
                                y_offset=source.y_offset, angle=source.angle, xy_unit=source.xy_unit)
            else:
                geometry = dict(x_size=0.0, y_size=0.0)
            image = ImageData(name=f"{name} (V_CPD)", source_path=path, source_format="KPFM analysis",
                              channels=channels, info=info, **geometry)
            palette = representation.current().palette_name()
            self.open_dataset.emit(image, {"channel": 0, "colormap": palette, "palette": colormap_state(palette)})
            return image
        if what == "each":
            if self.kind == "line":
                x = Axis(name=self.window.r_name, unit=self.window.r_unit, values=np.asarray(self.window.r, dtype=float))
            elif self.heights() is not None:
                x = Axis(name="Tip height", unit="m", values=self.heights())
            else:
                x = Axis(name="Curve", unit="", values=np.arange(1, len(fits) + 1, dtype=float))
        elif what == "cut":
            profile = self.cut_profile()
            if profile is None:
                return None
            places, cut = profile
            shown = self._map_values()
            channels = [Channel(name="V_CPD", unit="V", data=cut, meta={"Signal": "V_CPD"})]
            (sx, sy), (ex, ey) = self._cut
            info["Line cut"] = (f"from ({sx:.4g}, {sy:.4g}) to ({ex:.4g}, {ey:.4g}) {shown[2][1]}, "
                                f"{self.spin_width.value()} px wide")
            dataset = SpectrumData(name=f"{name} (V_CPD along the cut)", source_path=path,
                                   source_format="KPFM analysis", channels=channels,
                                   x=Axis(name="Distance", unit=shown[2][1], values=places), info=info)
            self.open_dataset.emit(dataset, {"shown": [True]})
            return dataset
        else:
            return None
        channels = [Channel(name="V_CPD", unit="V", data=np.asarray(values, dtype=float), meta={"Signal": "V_CPD"}),
                    Channel(name="σ(V_CPD)", unit="V", data=fits.vertex_error.copy(), meta={"Signal": "σ"}),
                    Channel(name="Δf*", unit="Hz", data=fits.top.copy(), meta={"Signal": "Δf*"}),
                    Channel(name="Curvature c2", unit="Hz/V²", data=fits.curvature.copy(), meta={"Signal": "c2"}),
                    Channel(name="R²", unit="", data=fits.r2.copy(), meta={"Signal": "R²"})]
        if self.back_fits is not None:
            back = self.back_fits.vcpd(self.combo_bias.currentData())
            channels += [Channel(name="V_CPD backward", unit="V", data=np.asarray(back, dtype=float),
                                 meta={"Signal": "V_CPD"}),
                         Channel(name="Hysteresis fwd − bwd", unit="V", data=np.asarray(values - back, dtype=float),
                                 meta={"Signal": "V_CPD"})]
        if self.kind == "curves":
            info["Curves"] = "; ".join(f"{n + 1}: {label}" for n, label in enumerate(self.names))
        dataset = SpectrumData(name=f"{name} (V_CPD of each {'curve' if self.kind == 'curves' else 'spectrum'})",
                               source_path=path, source_format="KPFM analysis", channels=channels, x=x, info=info)
        shown = [True] + [False] * (len(channels) - 1)
        if self.back_fits is not None:
            shown[5] = True  # (V_CPD backward, with the forward one)
        self.open_dataset.emit(dataset, {"shown": shown})
        return dataset

    def create_shown(self, what: str):
        """*Create window* in a picture's corner: ``curve`` (the graph of the curve and its parabola), ``map``, or
        ``profile`` (the graph under the map: V_CPD along the line cut when it shows it, else of each curve or along
        the line) — as :meth:`create_window` makes them; nothing to put in a window: a message."""
        made = None
        if self.fits is not None:
            if what == "profile":
                what = "cut" if self.cut_profile() is not None else "each"
            made = self.create_window(what)
        if made is None:
            QtWidgets.QMessageBox.information(self, "Create window", "No V_CPD to put in a window")
        return made

    # ------------------------------------------------------------------ closing
    def closeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        if self._watched is not None:
            for combo in (self._watched.combo_channel, self._watched.combo_direction):
                try:
                    combo.currentIndexChanged.disconnect(self._source_changed)
                except (RuntimeError, TypeError):
                    pass
            self._watched = None
        if self.store is not None:
            self.store.setValue("kpfm/bias_on", self.combo_bias.currentData())
            for key, field in (("f0", self.field_f0), ("k", self.field_k), ("z_first", self.field_z0),
                               ("z_step", self.field_dz)):
                if math.isfinite(field.value()):
                    self.store.setValue(f"kpfm/{key}", field.value())
            self.store.setValue("kpfm/step_threshold", self.spin_steps.value())
        super().closeEvent(event)
