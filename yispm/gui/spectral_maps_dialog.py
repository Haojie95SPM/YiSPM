# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Advanced process ▸ Spectroscopic maps: maps made of the spectra of a grid spectroscopy (and the radial average of
a map), each in a window of its own beside the data window it was opened from (which is not changed: the window keeps
a copy of the spectra as shown in it — channel, sweep direction, normalisation, lock-in calibration).  The maths:
:mod:`yispm.processing.spectral_maps`.

* :class:`GridFitDialog` — **Fit every spectrum of a grid**: with the settings of an open fit window (Superconducting
  gap fit, Kondo fit — opened on the grid, they fit the spectrum of the point clicked —, Nonlinear curve fit, Custom
  defined fit — e.g. on a curve of the grid made by Select points): its function, range, range left out, fixed
  parameters, bounds, weighting and fit control.  Starting values from the neighbouring point's result
  (continuation), the fit window's values, or found from each spectrum; the spectra averaged k × k first if wanted.
  The maps of the parameters, their errors, R², the reduced χ² and whether each fit converged; a click on the map
  shows that point's spectrum with its fit; fits below an R² or not converged can be hidden.
* :class:`FeatureMapDialog` — **Feature and integral maps**: measures on every spectrum — the value at an energy (e.g.
  the zero-bias conductance), the mean or the integral over a range (spectral weight), a peak or a dip in a range (its
  energy, value, prominence, FWHM, area, on the spectrum less the straight line joining the range's ends).
* :class:`RatioMapDialog` — **Setpoint-free ratio maps**: Z(r, E) = g(r, +E)/g(r, −E) or R(r, E) = I(r, +E)/|I(r,
  −E)| (Y. Kohsaka et al., Science 315, 1380 (2007)): the setpoint effect cancels; a stack against E > 0, opened as a
  QPI stack (its Fourier transform: the QPI of the Z maps).
* :class:`RadialAverageDialog` — **Radial average around a point**: of an image or of the maps of a grid, about one or
  several centres clicked (moved to the nearest maximum or minimum if wanted): the profile with its spread, a vortex
  core fitted (ξ), the profile in a window of curves — of a grid also every map: the signal against the distance and
  the energy (a line spectroscopy window).

Each map and each graph also has a *Create window* of its own in its lower left corner, shown only while the mouse is
over it (user's wish; the windows' *Create window* buttons stay): the fit and feature maps as their window's *Create
window* (every map, the one shown first), a ratio map and the map of a radial average as shown (an image window: its
colours, contrast and zoom), the radial profile as *Create window: the profile*, a spectrum — with its fit, or the
ratio against E — as plotted in a window of curves.
"""

from __future__ import annotations

import dataclasses
import math
import time
from collections.abc import Callable

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtWidgets

from ..core.data import Axis, Channel, GridData, ImageData, SpectrumData
from ..core.units import format_quantity
from ..processing import robust_levels
from ..processing import spectral_maps as sm
from ..processing.fitting import fit_mask, fit_weights
from ..processing.nonlinear import parameter_unit
from ..processing.qpi import STACK_FORMAT, is_qpi_stack, map_rect
from .colormaps import colormap_state
from .colour_bar import set_axis_label
from .data_windows import (GridWindow, ImagePlot, add_create_window_button, add_grid_button,
                           add_map_create_window_button, open_graph_curves, open_plot_map, style_plot)
from .fft_window import SMALLER_UNITS, length_text

GOOD, BAD = "#1d7a1d", "#c0262d"
MARK_PEN = pg.mkPen((0, 200, 255), width=2)
DATA_PEN = pg.mkPen((30, 90, 200), width=1.5)
FIT_PEN = pg.mkPen((220, 40, 40), width=2)
RANGE_BRUSH = pg.mkBrush(255, 200, 0, 45)
EXCLUDE_BRUSH = pg.mkBrush(150, 150, 150, 60)
MEASURE_COLOURS = ((220, 40, 40), (0, 150, 80), (150, 60, 200), (230, 120, 0), (0, 130, 200), (200, 0, 120),
                   (120, 120, 0), (0, 0, 0))
MAX_MEASURES = 8
SIGNED_UNITS = ("m", "V", "A", "S", "rad", "eV")


# ============================================================================ helpers
def energy_scale(unit: str) -> tuple[float, str]:
    """The energies typed and shown in mV / meV when the sweep is in V / eV."""
    return (1e-3, f"m{unit}") if unit in ("V", "eV") else (1.0, unit)


def value_text(value: float, unit: str, digits: int = 4) -> str:
    if not math.isfinite(value):
        return "—"
    if unit in SIGNED_UNITS:
        return format_quantity(value, unit, digits)
    return f"{value:.{digits}g} {unit}".strip()


def length_pair(value: float, error: float, unit: str) -> str:
    """A length with its error in one unit, the value's as :func:`.fft_window.length_text` chooses it (under 1 nm in
    Å): e.g. "2.981 ± 0.004 nm"."""
    if not math.isfinite(value):
        return "—"
    while unit in SMALLER_UNITS and abs(value) < 1.0:
        factor, unit = SMALLER_UNITS[unit]
        value, error = value * factor, error * factor
    return f"{value:.4g} ± {error:.2g} {unit}" if math.isfinite(error) else f"{value:.4g} {unit}"


def statistics_text(values: np.ndarray, unit: str) -> str:
    """Mean ± standard deviation and median of the finite values, and how many there are."""
    finite = np.asarray(values, dtype=float)
    total = finite.size
    finite = finite[np.isfinite(finite)]
    if not finite.size:
        return "No value"
    return (f"{value_text(float(np.mean(finite)), unit)} ± {value_text(float(np.std(finite)), unit, 3)} (mean ± "
            f"standard deviation), median {value_text(float(np.median(finite)), unit)} — {finite.size} of {total} "
            "points")


def spectrum_plot() -> pg.PlotWidget:
    plot = pg.PlotWidget(background="w")
    style_plot(plot)
    add_grid_button(plot)
    return plot


def energy_spin(scale: float, unit: str, low: float, high: float, tooltip: str) -> QtWidgets.QDoubleSpinBox:
    spin = QtWidgets.QDoubleSpinBox()
    spin.setRange(low / scale, high / scale)
    spin.setDecimals(4)
    spin.setSuffix(f" {unit}")
    spin.setToolTip(tooltip)
    return spin


class _GridSource:
    """What a dialog takes from a grid window, copied (the window may be closed meanwhile): the spectra as shown in it
    (channel, sweep direction, normalisation, lock-in calibration, curve processing; energies ascending), their name
    and unit, the frame, the palette."""

    def __init__(self, window: GridWindow):
        ds: GridData = window.dataset
        if ds.is_line or ds.shape[0] < 2 or ds.shape[1] < 2:
            raise ValueError("This needs a grid spectroscopy (a map of spectra), not a line")
        self.window = window
        self.dataset = ds
        self.energies = np.asarray(window.v, dtype=float)
        self.cube = np.array(window.cube(), dtype=float)
        self.signal = (window.label(), window.unit())
        self.palette, self.reverse = window.colormap_name, bool(window.reversed_colours)
        self.rect, self.length_unit = map_rect(ds)
        self.sweep = ds.sweep
        self.scale, self.shown_unit = energy_scale(ds.sweep.unit)
        self.index = int(window.slider.value()) if hasattr(window, "slider") else len(self.energies) // 2

    @property
    def shape(self) -> tuple[int, int]:
        return self.cube.shape[0], self.cube.shape[1]

    def point_xy(self, row: float, col: float, shape: tuple[int, int] | None = None) -> tuple[float, float]:
        """The place on the map of a point (rows downwards; pixel centres at whole numbers) of a map of ``shape``."""
        rows, cols = shape or self.shape
        x0, y0, w, h = self.rect
        return x0 + (col + 0.5) * w / cols, y0 + h - (row + 0.5) * h / rows

    def image(self, name: str, channels: list[Channel], info: dict) -> ImageData:
        """An image of the grid's frame with ``channels``."""
        ds = self.dataset
        sized = ds.x_size > 0 and ds.y_size > 0
        return ImageData(name=name, source_path=ds.source_path, source_format="Spectroscopic maps",
                         channels=channels, metadata=ds.metadata, info=info, x_size=ds.x_size, y_size=ds.y_size,
                         x_offset=ds.x_offset, y_offset=ds.y_offset, angle=ds.angle,
                         xy_unit=ds.xy_unit if sized else "px")

    def state(self, channel: int = 0) -> dict:
        return {"channel": channel, "colormap": self.palette, "palette": colormap_state(self.palette),
                "reverse": self.reverse}

    def energy_text(self, value: float) -> str:
        return format_quantity(float(value), self.sweep.unit, 4)


def _made_or_said(widget: QtWidgets.QWidget, made, text: str):
    """(A plot's *Create window* that reuses its dialog's own) ``made``; None — nothing to put in a window yet —:
    ``text`` in a message."""
    if made is None:
        QtWidgets.QMessageBox.information(widget, "Create window", text)
    return made


class _MapAndSpectrum(QtWidgets.QWidget):
    """A map (a click chooses a point, marked by a cross; then the arrow keys move it) over a graph of the spectrum
    there; each with *Create window* in its lower left corner, shown while the mouse is over it — beside the map's "A"
    button, the graph's grid lines button —, what it opens given by the dialog (:meth:`add_create_buttons`)."""

    def __init__(self, palette: str, reverse: bool):
        super().__init__()
        self.map = ImagePlot()
        self.map.robust = True
        self.map.set_colormap(palette, reverse)
        self.map.setMinimumSize(320, 280)
        self.marker = pg.ScatterPlotItem(size=14, symbol="+", pen=MARK_PEN)
        self.marker.setZValue(10)
        self.map.plot.vb.addItem(self.marker, ignoreBounds=True)
        self.title = QtWidgets.QLabel()
        self.title.setWordWrap(True)
        self.spectrum = spectrum_plot()
        self.spectrum.setMinimumHeight(200)
        self.readout = QtWidgets.QLabel()
        self.readout.setWordWrap(True)
        self.readout.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        split = QtWidgets.QSplitter(QtCore.Qt.Orientation.Vertical)
        split.addWidget(self.map)
        bottom = QtWidgets.QWidget()
        lower = QtWidgets.QVBoxLayout(bottom)
        lower.setContentsMargins(0, 0, 0, 0)
        lower.addWidget(self.spectrum, 1)
        lower.addWidget(self.readout)
        split.addWidget(bottom)
        split.setSizes([520, 300])
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.title)
        layout.addWidget(split, 1)

    def add_create_buttons(self, create_map: Callable, map_tip: str, create_spectrum: Callable,
                           spectrum_tip: str) -> None:
        """*Create window* in the corner of the map (``create_map()``) and of the graph (``create_spectrum()``), shown
        while the mouse is over it (user's wish): ``self.map.create_button``, ``self.spectrum.create_button``."""
        add_map_create_window_button(self.map, create_map, map_tip)
        add_create_window_button(self.spectrum, create_spectrum).setToolTip(spectrum_tip)


def _settings_scroll(widget: QtWidgets.QWidget, width: int = 400) -> QtWidgets.QScrollArea:
    scroll = QtWidgets.QScrollArea()
    scroll.setWidget(widget)
    scroll.setWidgetResizable(True)
    scroll.setFixedWidth(width)
    return scroll


def _section(title: str) -> QtWidgets.QLabel:
    label = QtWidgets.QLabel(f"<b>{title}</b>")
    label.setContentsMargins(0, 8, 0, 0)
    return label


def _explain(text: str) -> QtWidgets.QLabel:
    label = QtWidgets.QLabel(text)
    label.setWordWrap(True)
    label.setStyleSheet("QLabel { color: #555; }")
    return label


# ============================================================================ 1. fit every spectrum of a grid
@dataclasses.dataclass
class FitRecipe:
    """What a fit window gives for every spectrum (taken when Fit every spectrum is pressed)."""

    title: str
    function_name: str
    make: Callable
    select: Callable
    weigh: Callable | None
    values: np.ndarray
    fixed: dict
    bounds: list
    iterations: int
    tolerance: float
    confidence: float
    scale_error: bool
    kinds: list[str]           # the parameters' unit kinds
    x_unit: str
    y_unit: str
    low: float
    high: float
    exclude: tuple | None
    weighting: str


def fit_window_name(dialog) -> str:
    """e.g. "Superconducting Gap Fit (Dynes) — grid.3ds"."""
    try:
        return f"{dialog.title} ({dialog.function.name}) — {dialog.window.dataset.name}"
    except RuntimeError:
        return "(closed)"


def recipe_of(dialog) -> FitRecipe:
    """The settings of a fit window (Nonlinear curve fit and the windows built on it: Custom defined, Superconducting
    gap, Kondo fit) as a :class:`FitRecipe`.  ValueError when they cannot be used for every spectrum."""
    setup = None
    if hasattr(dialog, "setup"):  # (the gap and Kondo fits: their model, built for each spectrum)
        setup = dialog.setup()
        if getattr(setup, "background", "") == "curve":
            raise ValueError("The fit window's background is another curve: choose another background there")
    low, high = dialog.range.values()
    exclude = tuple(dialog.exclude.values()) if dialog.check_exclude.isChecked() else None
    kind = dialog.combo_weight.currentData() if hasattr(dialog, "combo_weight") else None
    weigh = None
    weighting = dialog.combo_weight.currentText() if hasattr(dialog, "combo_weight") else ""
    if kind == "statistical":  # (from each spectrum alone: w = 1/|y|)
        weigh = lambda y: fit_weights("statistical", y)  # noqa: E731
    elif kind in ("instrumental", "direct"):
        weighting += " — not used here (it needs another curve of the fit window's graph)"
    function_for = dialog._function_for
    make = (lambda x, y: function_for(x, y, setup)) if setup is not None else (lambda x, y: function_for(x, y))
    x_unit, y_unit = dialog._unit()
    return FitRecipe(title=dialog.title, function_name=dialog.function.name, make=make,
                     select=lambda x, y: fit_mask(x, y, low, high, exclude), weigh=weigh,
                     values=np.array(dialog.values, dtype=float), fixed=dict(dialog.fixed()),
                     bounds=list(dialog.bounds()), iterations=int(dialog.spin_iterations.value()),
                     tolerance=float(dialog.field_tolerance.value()),
                     confidence=float(dialog.spin_confidence.value()) / 100.0,
                     scale_error=bool(dialog.check_scale.isChecked()),
                     kinds=[p.kind for p in dialog.function.parameters], x_unit=x_unit, y_unit=y_unit, low=low,
                     high=high, exclude=exclude, weighting=weighting)


class GridFitDialog(QtWidgets.QDialog):
    """Fit every spectrum of a grid (see the module's description)."""

    open_dataset = QtCore.Signal(object, dict)
    status = QtCore.Signal(str)

    def __init__(self, window: GridWindow, fit_windows: Callable[[], list], open_fit: Callable[[str], object] | None
                 = None, parent=None):
        super().__init__(parent)
        self.source = _GridSource(window)
        self._fit_windows = fit_windows
        self._open_fit = open_fit
        self.result: sm.GridFit | None = None
        self.recipe: FitRecipe | None = None
        self.cube_fitted: np.ndarray | None = None  # (the spectra fitted: binned)
        self.binning = 1
        self.start_mode = "neighbour"
        self.point = (0, 0)
        ds = self.source.dataset
        rows, cols = self.source.shape
        self.setWindowTitle(f"Fit every spectrum — {ds.name}")

        self.combo_fit = QtWidgets.QComboBox()
        self.combo_fit.setToolTip("The fit window whose settings fit every spectrum: its function, range, range left "
                                  "out, fixed parameters, bounds, weighting and fit control")
        self.btn_refresh = QtWidgets.QToolButton()
        self.btn_refresh.setText("↻")
        self.btn_refresh.setToolTip("The fit windows open, again")
        self.btn_gap = QtWidgets.QPushButton("Open a gap fit on this grid")
        self.btn_kondo = QtWidgets.QPushButton("Open a Kondo fit on this grid")
        for button, text in ((self.btn_gap, "a superconducting gap"), (self.btn_kondo, "a Kondo resonance")):
            button.setToolTip(f"A fit window of {text} on this grid's spectrum (the point clicked in the grid window): "
                              "choose the model there and test it, then come back")
            button.setVisible(open_fit is not None)
        self.label_fit = QtWidgets.QLabel()
        self.label_fit.setWordWrap(True)
        self.combo_start = QtWidgets.QComboBox()
        for key, text in sm.STARTS.items():
            self.combo_start.addItem(text, key)
        self.combo_start.setToolTip("The starting values of each fit: the result of the point fitted just before (the "
                                    "points taken row by row, back and forth: always a neighbour; fast and steady), "
                                    "the fit window's values, or found from each spectrum.  A fit from other values "
                                    "that fails or ends far worse than the others is made again from its own.")
        self.combo_binning = QtWidgets.QComboBox()
        for k in sm.BINNINGS:
            if rows // k >= 1 and cols // k >= 1:
                count = (rows // k) * (cols // k)
                self.combo_binning.addItem("Every point" if k == 1 else f"{k} × {k} points averaged", k)
                self.combo_binning.setItemData(self.combo_binning.count() - 1, f"{count} fits",
                                               QtCore.Qt.ItemDataRole.ToolTipRole)
        self.combo_binning.setToolTip("The spectra averaged over blocks of points first: less noise, fewer fits (the "
                                      "maps have fewer points)")
        self.btn_fit = QtWidgets.QPushButton("Fit every spectrum")
        self.btn_fit.setToolTip("Every spectrum of the grid fitted (progress shown; Stop keeps the fits made)")
        self.label_done = QtWidgets.QLabel()
        self.label_done.setWordWrap(True)
        self.combo_show = QtWidgets.QComboBox()
        self.combo_show.setToolTip("The map shown: a parameter, its error, R², the reduced χ², or whether each fit "
                                   "converged")
        self.spin_r2 = QtWidgets.QDoubleSpinBox()
        self.spin_r2.setRange(0.0, 1.0)
        self.spin_r2.setDecimals(3)
        self.spin_r2.setSingleStep(0.05)
        self.spin_r2.setToolTip("Points whose fit has a lower R² left blank (0: none) — in the maps shown and made")
        self.check_converged = QtWidgets.QCheckBox("Hide fits not converged")
        self.check_converged.setToolTip("Points whose fit did not converge left blank")
        self.label_statistics = QtWidgets.QLabel()
        self.label_statistics.setWordWrap(True)
        self.label_statistics.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.btn_create = QtWidgets.QPushButton("Create window")
        self.btn_create.setToolTip("Every map (parameters, errors, R², reduced χ², converged) in an image window, one "
                                   "channel each — the one shown first")

        settings = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(settings)
        form.addRow(QtWidgets.QLabel(f"<b>{ds.name}</b>"))
        form.addRow(_explain(f"{rows} × {cols} spectra of {self.source.signal[0]} (as shown in the grid window), "
                             f"{len(self.source.energies)} points from "
                             f"{self.source.energy_text(self.source.energies[0])} to "
                             f"{self.source.energy_text(self.source.energies[-1])}"))
        form.addRow(_section("Fit"))
        fit_row = QtWidgets.QHBoxLayout()
        fit_row.addWidget(self.combo_fit, 1)
        fit_row.addWidget(self.btn_refresh)
        form.addRow(fit_row)
        form.addRow(self.btn_gap)
        form.addRow(self.btn_kondo)
        form.addRow(self.label_fit)
        form.addRow("Starting values:", self.combo_start)
        form.addRow("Spectra:", self.combo_binning)
        form.addRow(self.btn_fit)
        form.addRow(self.label_done)
        form.addRow(_section("Maps"))
        form.addRow("Show:", self.combo_show)
        form.addRow("Hide R² below:", self.spin_r2)
        form.addRow(self.check_converged)
        form.addRow(self.label_statistics)
        form.addRow(self.btn_create)
        self.view = _MapAndSpectrum(self.source.palette, self.source.reverse)
        self.view.title.setText("Fit every spectrum, then click the map: the spectrum of that point with its fit")
        self.curve_data = self.view.spectrum.plot(pen=DATA_PEN, connect="finite")
        self.curve_fit = self.view.spectrum.plot(pen=FIT_PEN, connect="finite", name="Fit")  # (its curve's name)
        self.region = pg.LinearRegionItem(movable=False, brush=RANGE_BRUSH)
        self.region_out = pg.LinearRegionItem(movable=False, brush=EXCLUDE_BRUSH)
        for item in (self.region, self.region_out):
            self.view.spectrum.addItem(item)
        self.view.add_create_buttons(
            lambda: _made_or_said(self, self.create_window(), "Fit every spectrum first"),
            "The map shown in an image window, with the other maps (parameters, errors, R², reduced χ², converged) as "
            "more channels — as Create window",
            self.create_spectrum_window, "The spectrum of the point chosen (as fitted) with its fit, in a window of "
                                         "curves")
        layout = QtWidgets.QHBoxLayout(self)
        layout.addWidget(_settings_scroll(settings))
        layout.addWidget(self.view, 1)

        self.btn_refresh.clicked.connect(self.refresh_fits)
        self.combo_fit.currentIndexChanged.connect(self._fit_chosen)
        self.btn_gap.clicked.connect(lambda: self._open("gap"))
        self.btn_kondo.clicked.connect(lambda: self._open("kondo"))
        self.btn_fit.clicked.connect(self.fit_all)
        self.combo_show.currentIndexChanged.connect(lambda *_args: self.show_map())
        self.spin_r2.valueChanged.connect(lambda *_args: self.show_map())
        self.check_converged.toggled.connect(lambda *_args: self.show_map())
        self.view.map.clicked.connect(self._clicked)
        self.view.map.enable_arrow_keys(lambda: self.point)
        self.btn_create.clicked.connect(self.create_window)
        self.refresh_fits()
        self._enable()
        self.resize(1250, 860)

    # ------------------------------------------------------------------ the fit window
    def fit_windows(self) -> list:
        out = []
        for dialog in self._fit_windows():
            try:
                dialog.title  # noqa: B018  (a window deleted meanwhile: RuntimeError)
                out.append(dialog)
            except RuntimeError:
                continue
        return out

    def refresh_fits(self, *_args) -> None:
        current = self.combo_fit.currentData()
        self.combo_fit.blockSignals(True)
        self.combo_fit.clear()
        windows = self.fit_windows()
        for dialog in windows:
            self.combo_fit.addItem(fit_window_name(dialog), dialog)
        mine = [k for k, d in enumerate(windows) if getattr(d, "window", None) is self.source.window]
        index = self.combo_fit.findData(current) if current is not None else -1
        self.combo_fit.setCurrentIndex(index if index >= 0 else (mine[0] if mine else 0))
        self.combo_fit.blockSignals(False)
        self._fit_chosen()

    def _open(self, kind: str) -> None:
        if self._open_fit is None:
            return
        try:
            self._open_fit(kind)
        except RuntimeError:  # (the grid window was closed)
            self.status.emit("The grid window was closed: open the fit on a curve of it")
        QtCore.QTimer.singleShot(0, self.refresh_fits)

    def fit_window(self):
        return self.combo_fit.currentData()

    def _fit_chosen(self, *_args) -> None:
        dialog = self.fit_window()
        if dialog is None:
            self.label_fit.setText(
                f"<span style='color:{BAD}'>No fit window open.</span> Open one and set it up on a spectrum of this "
                "grid — <i>Open a gap fit / a Kondo fit on this grid</i> (they fit the spectrum of the point clicked "
                "in the grid window), or Advanced process ▸ Fitting ▸ Nonlinear / Custom defined fit on a curve of it "
                "(the grid window's Select points) —: the function, the range, the fixed parameters; test it there, "
                "then ↻.")
            self._enable()
            return
        try:
            recipe = recipe_of(dialog)
        except (ValueError, RuntimeError) as exc:
            self.label_fit.setText(f"<span style='color:{BAD}'>{exc}</span>")
            self._enable()
            return
        names = dialog.function.names
        free = [n for k, n in enumerate(names) if k not in recipe.fixed]
        fixed = [f"{names[k]} = {v:.4g}" for k, v in recipe.fixed.items() if k < len(names)]
        scale, unit = energy_scale(recipe.x_unit)
        text = (f"{recipe.title}: <b>{recipe.function_name}</b>; fitted: {', '.join(free) or '—'}"
                + (f"; fixed: {', '.join(fixed)}" if fixed else "")
                + f"; range {recipe.low / scale:.4g} … {recipe.high / scale:.4g} {unit}"
                + (f", {recipe.exclude[0] / scale:.4g} … {recipe.exclude[1] / scale:.4g} {unit} left out"
                   if recipe.exclude else "")
                + f"; weighting: {recipe.weighting or 'none'}; at most {recipe.iterations} iterations")
        if recipe.x_unit and self.source.sweep.unit and recipe.x_unit != self.source.sweep.unit:
            text += (f"<br><span style='color:{BAD}'>⚠ Its x is in {recipe.x_unit}, the grid's sweep in "
                     f"{self.source.sweep.unit}</span>")
        self.label_fit.setText(text)
        self._enable()

    def _enable(self) -> None:
        ready = self.fit_window() is not None
        self.btn_fit.setEnabled(ready)
        done = self.result is not None
        for widget in (self.combo_show, self.spin_r2, self.check_converged, self.btn_create):
            widget.setEnabled(done)

    # ------------------------------------------------------------------ the fits
    def fit_all(self) -> sm.GridFit | None:
        """Every spectrum fitted with the fit window's settings (progress with the time left; Stop keeps the fits
        made), the maps shown."""
        dialog = self.fit_window()
        if dialog is None:
            return None
        try:
            recipe = recipe_of(dialog)
        except (ValueError, RuntimeError) as exc:
            QtWidgets.QMessageBox.information(self, "Fit every spectrum", str(exc))
            return None
        self.binning = int(self.combo_binning.currentData() or 1)
        self.start_mode = self.combo_start.currentData()
        try:
            cube = sm.binned(self.source.cube, self.binning)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, "Fit every spectrum", str(exc))
            return None
        total = cube.shape[0] * cube.shape[1]
        progress = QtWidgets.QProgressDialog("Fitting the spectra…", "Stop", 0, total, self)
        progress.setWindowTitle("Fit every spectrum")
        progress.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(300)
        began = time.perf_counter()
        shown = [0.0]

        def report(done: int, count: int, partial: sm.GridFit) -> bool:
            progress.setValue(done)
            elapsed = time.perf_counter() - began
            left = elapsed / done * (count - done) if done else math.nan
            progress.setLabelText(f"Spectrum {done + 1} of {count}" + (f" — about {left:.0f} s left"
                                                                        if math.isfinite(left) else ""))
            if elapsed - shown[0] > 0.8 and partial.names:  # (the maps filling in, now and then)
                shown[0] = elapsed
                self.result, self.cube_fitted, self.recipe = partial, cube, recipe
                self._fill_maps()
                self.show_map()
            QtWidgets.QApplication.processEvents()
            return not progress.wasCanceled()

        self.btn_fit.setEnabled(False)
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            result = sm.fit_grid(recipe.make, self.source.energies, cube, recipe.select,
                                 window_values=recipe.values, fixed=recipe.fixed, bounds=recipe.bounds,
                                 start=self.start_mode, weigh=recipe.weigh, iterations=recipe.iterations,
                                 tolerance=recipe.tolerance, confidence=recipe.confidence,
                                 scale_error=recipe.scale_error, progress=report)
        except ValueError as exc:
            QtWidgets.QApplication.restoreOverrideCursor()
            QtWidgets.QMessageBox.information(self, "Fit every spectrum", str(exc))
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
            return None
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
            progress.close()
            progress.deleteLater()
            self.btn_fit.setEnabled(True)
        self.result, self.cube_fitted, self.recipe = result, cube, recipe
        failed = len(result.messages)
        converged = int(result.converged.sum())
        self.label_done.setText(f"{result.done} of {total} spectra fitted in {result.seconds:.1f} s — {converged} "
                                f"converged" + (f", {failed} could not be fitted (e.g. "
                                                f"{next(iter(result.messages.values()))})" if failed else ""))
        self.point = (cube.shape[0] // 2, cube.shape[1] // 2)
        self._fill_maps()
        self.show_map()
        self._enable()
        self.status.emit(f"Fit every spectrum: {result.done} spectra fitted")
        return result

    # ------------------------------------------------------------------ the maps
    def map_keys(self) -> list[tuple[str, str, str]]:
        """(key, name, unit) of the maps: each parameter fitted and its error, R², the reduced χ², converged."""
        result, recipe = self.result, self.recipe
        if result is None or recipe is None:
            return []
        out = []
        for k, name in enumerate(result.names):
            if k in recipe.fixed:
                continue
            kind = recipe.kinds[k] if k < len(recipe.kinds) else ""
            unit = parameter_unit(kind, recipe.x_unit, recipe.y_unit)
            out.append((f"value:{k}", name, unit))
            out.append((f"error:{k}", f"σ({name})", unit))
        out += [("r2", "R²", ""), ("chi2", "Reduced χ²", ""), ("converged", "Converged (1: yes)", "")]
        return out

    def _fill_maps(self) -> None:
        keys = self.map_keys()
        current = self.combo_show.currentData()
        self.combo_show.blockSignals(True)
        self.combo_show.clear()
        for key, name, unit in keys:
            self.combo_show.addItem(f"{name} ({unit})" if unit else name, key)
        index = self.combo_show.findData(current)
        self.combo_show.setCurrentIndex(index if index >= 0 else 0)
        self.combo_show.blockSignals(False)

    def hidden(self) -> np.ndarray:
        """The points left blank: not fitted, R² below the limit, not converged (if asked)."""
        result = self.result
        hide = ~result.fitted
        threshold = self.spin_r2.value()
        if threshold > 0:
            with np.errstate(invalid="ignore"):
                hide |= ~(result.r2 >= threshold)
        if self.check_converged.isChecked():
            hide |= ~result.converged
        return hide

    def map_values(self, key: str) -> np.ndarray:
        result = self.result
        if key.startswith("value:"):
            values = result.values[..., int(key[6:])]
        elif key.startswith("error:"):
            values = result.errors[..., int(key[6:])]
        elif key == "r2":
            values = result.r2
        elif key == "chi2":
            values = result.chi2
        else:
            values = np.where(result.fitted, result.converged.astype(float), np.nan)
        return np.where(self.hidden(), np.nan, values)

    def show_map(self) -> None:
        key = self.combo_show.currentData()
        if self.result is None or key is None:
            return
        name, unit = next(((n, u) for k, n, u in self.map_keys() if k == key), ("", ""))
        values = self.map_values(key)
        plot = self.view.map
        plot.set_image(values, self.source.rect, levels=robust_levels(values) if np.isfinite(values).any() else None)
        length = self.source.length_unit
        plot.set_labels(("X", length), ("Y", length), (name, unit))
        self.view.title.setText(f"<b>{name}</b> — {self.recipe.title} ({self.recipe.function_name}), "
                                f"{'every point' if self.binning == 1 else f'{self.binning} × {self.binning} averaged'}"
                                "; click a point: its spectrum and fit")
        self.label_statistics.setText(f"{name}: {statistics_text(values, unit)}")
        self._show_point()

    def _clicked(self, row: int, col: int) -> None:
        self.point = (int(row), int(col))
        self._show_point()

    def _show_point(self) -> None:
        """The spectrum of the point chosen (as fitted: averaged when binned) with its fit and the range fitted."""
        if self.result is None or self.cube_fitted is None:
            return
        rows, cols = self.cube_fitted.shape[:2]
        r, c = min(self.point[0], rows - 1), min(self.point[1], cols - 1)
        x0, y0 = self.source.point_xy(r, c, (rows, cols))
        self.view.marker.setData([x0], [y0])
        x = self.source.energies
        y = self.cube_fitted[r, c]
        self.curve_data.setData(x, y)
        recipe = self.recipe
        self.region.setRegion((recipe.low, recipe.high))
        self.region_out.setVisible(recipe.exclude is not None)
        if recipe.exclude is not None:
            self.region_out.setRegion(recipe.exclude)
        set_axis_label(self.view.spectrum.getAxis("bottom"), self.source.sweep.name, self.source.sweep.unit)
        set_axis_label(self.view.spectrum.getAxis("left"), self.source.signal[0], self.source.signal[1])
        result = self.result
        if not result.fitted[r, c]:
            self.curve_fit.setData([], [])
            why = result.messages.get((r, c), "not fitted")
            self.view.readout.setText(f"Point ({c}, {r}): {why}")
            return
        keep = np.isfinite(x) & np.isfinite(y)
        try:
            function = recipe.make(x[keep], y[keep])
            mask = recipe.select(x[keep], y[keep])
            xs = x[keep][mask]
            fine = np.linspace(xs.min(), xs.max(), max(200, 3 * xs.size))
            self.curve_fit.setData(fine, function.evaluate(fine, result.values[r, c]))
        except (ValueError, IndexError):
            self.curve_fit.setData([], [])
        parts = []
        for k, name in enumerate(result.names):
            unit = parameter_unit(recipe.kinds[k] if k < len(recipe.kinds) else "", recipe.x_unit, recipe.y_unit)
            text = f"{name} = {value_text(float(result.values[r, c, k]), unit, 5)}"
            if k not in recipe.fixed:
                text += f" ± {value_text(float(result.errors[r, c, k]), unit, 2)}"
            parts.append(text)
        status = "converged" if result.converged[r, c] else "not converged"
        self.view.readout.setText(f"Point ({c}, {r}): " + "; ".join(parts)
                                  + f"; R² = {result.r2[r, c]:.5f}, reduced χ² = {result.chi2[r, c]:.4g} ({status})")

    def info(self) -> dict:
        recipe = self.recipe
        scale, unit = energy_scale(recipe.x_unit)
        info = {"Fits of": f"{self.source.dataset.name}: {self.source.signal[0]}",
                "Fit": f"{recipe.title}: {recipe.function_name}",
                "Range": f"{recipe.low / scale:.6g} … {recipe.high / scale:.6g} {unit}"
                         + (f" ({recipe.exclude[0] / scale:.6g} … {recipe.exclude[1] / scale:.6g} {unit} left out)"
                            if recipe.exclude else ""),
                "Starting values": sm.STARTS[self.start_mode],
                "Spectra": "every point" if self.binning == 1 else f"{self.binning} × {self.binning} points averaged",
                "Fitted": f"{self.result.done} spectra in {self.result.seconds:.1f} s, "
                          f"{int(self.result.converged.sum())} converged"}
        names = self.result.names
        if recipe.fixed:
            info["Fixed"] = ", ".join(f"{names[k]} = {v:.6g}" for k, v in recipe.fixed.items() if k < len(names))
        hidden = []
        if self.spin_r2.value() > 0:
            hidden.append(f"R² below {self.spin_r2.value():g}")
        if self.check_converged.isChecked():
            hidden.append("not converged")
        if hidden:
            info["Left blank"] = " or ".join(hidden)
        return info

    def create_window(self) -> ImageData | None:
        """Every map in an image window (one channel each, the one shown first)."""
        if self.result is None:
            return None
        keys = self.map_keys()
        channels = [Channel(name=name, unit=unit, data=self.map_values(key)) for key, name, unit in keys]
        shown = [k for k, _n, _u in keys].index(self.combo_show.currentData()) if self.combo_show.currentData() in \
            [k for k, _n, _u in keys] else 0
        image = self.source.image(f"{self.source.dataset.name} (fit maps: {self.recipe.function_name})", channels,
                                  self.info())
        self.open_dataset.emit(image, self.source.state(shown))
        return image

    def create_spectrum_window(self) -> SpectrumData | None:
        """*Create window* of the graph: the spectrum of the point chosen (as fitted: averaged when binned) with its
        fit, as plotted, in a window of curves (:func:`.open_graph_curves`)."""
        ds = self.source.dataset
        r, c = self.point
        info = {}
        if self.result is not None and self.cube_fitted is not None:
            rows, cols = self.cube_fitted.shape[:2]
            r, c = min(r, rows - 1), min(c, cols - 1)
            info = {**self.info(), "Point": f"row {r}, column {c}" + (
                "" if self.binning == 1 else f" of the {self.binning} × {self.binning} averaged spectra"),
                    "Fit of this spectrum": self.view.readout.text()}
        return open_graph_curves(self, self.view.spectrum, f"{ds.name} (spectrum at [{r}, {c}] with its fit)",
                                 self.open_dataset.emit, source_path=ds.source_path, info=info)


# ============================================================================ 2. feature and integral maps
class _MeasureRow(QtWidgets.QWidget):
    """One measure: its kind, from, to, and a button to remove it."""

    changed = QtCore.Signal()
    removed = QtCore.Signal(object)

    def __init__(self, source: _GridSource, measure: sm.Measure, colour: tuple[int, int, int]):
        super().__init__()
        span = float(np.nanmax(np.abs(source.energies))) if source.energies.size else 1.0
        low_end = float(np.nanmin(source.energies)) if source.energies.size else -1.0
        high_end = float(np.nanmax(source.energies)) if source.energies.size else 1.0
        self.kind = QtWidgets.QComboBox()
        for key, text in sm.MEASURES.items():
            self.kind.addItem(text, key)
        self.kind.setCurrentIndex(self.kind.findData(measure.kind))
        self.low = energy_spin(source.scale, source.shown_unit, low_end - span, high_end + span,
                               "The energy (Value at), or the start of the range")
        self.high = energy_spin(source.scale, source.shown_unit, low_end - span, high_end + span,
                                "The end of the range")
        self.low.setValue(measure.low / source.scale)
        self.high.setValue(measure.high / source.scale)
        self.scale = source.scale
        self.remove = QtWidgets.QToolButton()
        self.remove.setText("✕")
        self.remove.setToolTip("Remove this measure")
        swatch = QtWidgets.QLabel("■")
        swatch.setStyleSheet(f"QLabel {{ color: rgb{colour}; }}")
        layout = QtWidgets.QGridLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.addWidget(swatch, 0, 0)
        layout.addWidget(self.kind, 0, 1, 1, 3)
        layout.addWidget(self.remove, 0, 4)
        layout.addWidget(QtWidgets.QLabel("from" if measure.kind != "value" else "at"), 1, 1)
        self.label_low = layout.itemAtPosition(1, 1).widget()
        layout.addWidget(self.low, 1, 2)
        self.label_high = QtWidgets.QLabel("to")
        layout.addWidget(self.label_high, 1, 3)
        layout.addWidget(self.high, 1, 4)
        self.kind.currentIndexChanged.connect(self._kind_changed)
        self.low.valueChanged.connect(lambda *_args: self.changed.emit())
        self.high.valueChanged.connect(lambda *_args: self.changed.emit())
        self.remove.clicked.connect(lambda: self.removed.emit(self))
        self._kind_changed(emit=False)

    def _kind_changed(self, *_args, emit: bool = True) -> None:
        single = self.kind.currentData() == "value"
        self.label_low.setText("at" if single else "from")
        self.label_high.setVisible(not single)
        self.high.setVisible(not single)
        if emit:
            self.changed.emit()

    def measure(self) -> sm.Measure:
        return sm.Measure(self.kind.currentData(), self.low.value() * self.scale, self.high.value() * self.scale)


class FeatureMapDialog(QtWidgets.QDialog):
    """Feature and integral maps of a grid (see the module's description)."""

    open_dataset = QtCore.Signal(object, dict)
    status = QtCore.Signal(str)

    def __init__(self, window: GridWindow, parent=None):
        super().__init__(parent)
        self.source = _GridSource(window)
        self.maps: list[dict[str, np.ndarray]] | None = None
        self.measures: list[sm.Measure] = []
        self.point = (self.source.shape[0] // 2, self.source.shape[1] // 2)
        ds = self.source.dataset
        self.setWindowTitle(f"Feature and integral maps — {ds.name}")
        span = float(np.nanmax(np.abs(self.source.energies))) if self.source.energies.size else 1.0

        self.rows: list[_MeasureRow] = []
        self.measure_box = QtWidgets.QVBoxLayout()
        self.measure_box.setSpacing(2)
        self.btn_add = QtWidgets.QPushButton("Add a measure")
        self.btn_add.setToolTip(f"Another measure (up to {MAX_MEASURES})")
        self.spin_smooth = QtWidgets.QDoubleSpinBox()
        self.spin_smooth.setRange(0.0, 50.0)
        self.spin_smooth.setDecimals(1)
        self.spin_smooth.setSuffix(" points")
        self.spin_smooth.setToolTip("The spectra smoothed first (Gaussian of this many points) — 0: as they are")
        self.combo_show = QtWidgets.QComboBox()
        self.combo_show.setToolTip("The map shown")
        self.label_statistics = QtWidgets.QLabel()
        self.label_statistics.setWordWrap(True)
        self.label_statistics.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.btn_create = QtWidgets.QPushButton("Create window")
        self.btn_create.setToolTip("Every map of every measure in an image window, one channel each — the one shown "
                                   "first")

        settings = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(settings)
        form.addRow(QtWidgets.QLabel(f"<b>{ds.name}</b>"))
        form.addRow(_explain(f"The spectra of {self.source.signal[0]} as shown in the grid window.  Each measure on "
                             "every spectrum: the value at an energy (e.g. the zero-bias conductance), the mean or the "
                             "integral over a range (spectral weight), a peak or a dip in a range — its energy, value, "
                             "prominence, FWHM and area, measured on the spectrum less the straight line joining the "
                             "ends of the range (none when the highest / lowest point is at an end: no peak inside)."))
        form.addRow(_section("Measures"))
        form.addRow(self.measure_box)
        form.addRow(self.btn_add)
        form.addRow("Smooth:", self.spin_smooth)
        form.addRow(_section("Maps"))
        form.addRow("Show:", self.combo_show)
        form.addRow(self.label_statistics)
        form.addRow(self.btn_create)
        self.view = _MapAndSpectrum(self.source.palette, self.source.reverse)
        self.curve_data = self.view.spectrum.plot(pen=DATA_PEN, connect="finite")
        self.overlays: list = []
        self.view.add_create_buttons(
            lambda: _made_or_said(self, self.create_window(), "No map: see the measures"),
            "The map shown in an image window, with the other maps of every measure as more channels — as Create "
            "window",
            self.create_spectrum_window, "The spectrum of the point chosen as plotted (smoothed when the measures are) "
                                         "in a window of curves")
        layout = QtWidgets.QHBoxLayout(self)
        layout.addWidget(_settings_scroll(settings, 420))
        layout.addWidget(self.view, 1)

        self._timer = QtCore.QTimer(self, singleShot=True, interval=250)
        self._timer.timeout.connect(self.update_maps)
        self.btn_add.clicked.connect(lambda: self.add_measure())
        self.spin_smooth.valueChanged.connect(lambda *_args: self._timer.start())
        self.combo_show.currentIndexChanged.connect(lambda *_args: self.show_map())
        self.view.map.clicked.connect(self._clicked)
        self.view.map.enable_arrow_keys(lambda: self.point)
        self.btn_create.clicked.connect(self.create_window)
        self.add_measure(sm.Measure("value", 0.0), update=False)
        self.add_measure(sm.Measure("peak", 0.1 * span, 0.8 * span), update=False)
        self.update_maps()
        self.resize(1250, 860)

    # ------------------------------------------------------------------ the measures
    def add_measure(self, measure: sm.Measure | None = None, update: bool = True) -> _MeasureRow | None:
        if len(self.rows) >= MAX_MEASURES:
            return None
        if measure is None:
            span = float(np.nanmax(np.abs(self.source.energies))) if self.source.energies.size else 1.0
            measure = sm.Measure("mean", -0.1 * span, 0.1 * span)
        row = _MeasureRow(self.source, measure, MEASURE_COLOURS[len(self.rows) % len(MEASURE_COLOURS)])
        row.changed.connect(self._timer.start)
        row.removed.connect(self.remove_measure)
        self.rows.append(row)
        self.measure_box.addWidget(row)
        self.btn_add.setEnabled(len(self.rows) < MAX_MEASURES)
        if update:
            self._timer.start()
        return row

    def remove_measure(self, row: _MeasureRow) -> None:
        if row not in self.rows or len(self.rows) <= 1:
            return
        self.rows.remove(row)
        self.measure_box.removeWidget(row)
        row.deleteLater()
        self.btn_add.setEnabled(True)
        self._timer.start()

    def update_maps(self) -> None:
        self.measures = [row.measure() for row in self.rows]
        try:
            self.maps = sm.feature_maps(self.source.cube, self.source.energies, self.measures,
                                        self.spin_smooth.value())
        except ValueError as exc:
            self.maps = None
            self.label_statistics.setText(f"<span style='color:{BAD}'>{exc}</span>")
            self.btn_create.setEnabled(False)
            return
        self.btn_create.setEnabled(True)
        self._fill_show()
        self.show_map()

    def quantity_unit(self, quantity: str) -> str:
        kind = sm.FEATURE_QUANTITIES[quantity][1]
        signal, energy = self.source.signal[1], self.source.sweep.unit
        if kind == "energy":
            return energy
        if kind == "signal":
            return signal
        return f"{signal}·{energy}" if signal and energy else signal or energy

    def map_items(self) -> list[tuple[int, str, str, str]]:
        """(measure index, quantity, name, unit) of every map."""
        out = []
        for k, measure in enumerate(self.measures):
            text = measure.text(self.source.shown_unit, self.source.scale)
            for quantity in sm.MEASURE_QUANTITIES[measure.kind]:
                name = text if quantity in ("value", "mean", "integral") else \
                    f"{text}: {sm.FEATURE_QUANTITIES[quantity][0]}"
                out.append((k, quantity, name, self.quantity_unit(quantity)))
        return out

    def _fill_show(self) -> None:
        current = self.combo_show.currentText()
        index_before = self.combo_show.currentIndex()
        self.combo_show.blockSignals(True)
        self.combo_show.clear()
        for k, quantity, name, _unit in self.map_items():
            self.combo_show.addItem(name, (k, quantity))
        index = self.combo_show.findText(current)
        self.combo_show.setCurrentIndex(index if index >= 0 else min(max(index_before, 0),
                                                                     self.combo_show.count() - 1))
        self.combo_show.blockSignals(False)

    def show_map(self) -> None:
        data = self.combo_show.currentData()
        if self.maps is None or data is None:
            return
        k, quantity = data
        name, unit = next(((n, u) for i, q, n, u in self.map_items() if (i, q) == (k, quantity)), ("", ""))
        values = self.maps[k][quantity]
        plot = self.view.map
        plot.set_image(values, self.source.rect, levels=robust_levels(values) if np.isfinite(values).any() else None)
        length = self.source.length_unit
        plot.set_labels(("X", length), ("Y", length), (name, unit))
        self.view.title.setText(f"<b>{name}</b> — click a point: its spectrum, the ranges shaded and what was found")
        self.label_statistics.setText(statistics_text(values, unit))
        self._show_point()

    def _clicked(self, row: int, col: int) -> None:
        self.point = (int(row), int(col))
        self._show_point()

    def _show_point(self) -> None:
        if self.maps is None:
            return
        r, c = self.point
        self.view.marker.setData(*[[v] for v in self.source.point_xy(r, c)])
        x = self.source.energies
        y = self.source.cube[r, c]
        if self.spin_smooth.value() > 0:
            from scipy.ndimage import gaussian_filter1d

            finite = np.isfinite(y)
            if finite.any():
                y = np.where(finite, gaussian_filter1d(np.where(finite, y, np.nanmean(y)), self.spin_smooth.value(),
                                                       mode="nearest"), np.nan)
        self.curve_data.setData(x, y)
        plot = self.view.spectrum
        for item in self.overlays:
            plot.removeItem(item)
        self.overlays = []
        texts = []
        for k, measure in enumerate(self.measures):
            colour = MEASURE_COLOURS[k % len(MEASURE_COLOURS)]
            maps = self.maps[k]
            if measure.kind == "value":
                line = pg.InfiniteLine(measure.low, angle=90, pen=pg.mkPen(colour, width=1.5,
                                                                            style=QtCore.Qt.PenStyle.DashLine))
                self.overlays.append(line)
            else:
                region = pg.LinearRegionItem((min(measure.low, measure.high), max(measure.low, measure.high)),
                                             movable=False, brush=pg.mkBrush(*colour, 35))
                self.overlays.append(region)
                if measure.kind in ("peak", "dip") and np.isfinite(maps["energy"][r, c]):
                    self.overlays.append(pg.InfiniteLine(float(maps["energy"][r, c]), angle=90,
                                                         pen=pg.mkPen(colour, width=2)))
            parts = [f"{sm.FEATURE_QUANTITIES[q][0]} {value_text(float(maps[q][r, c]), self.quantity_unit(q))}"
                     for q in sm.MEASURE_QUANTITIES[measure.kind]]
            texts.append(f"<span style='color:rgb{colour}'>■</span> "
                         f"{measure.text(self.source.shown_unit, self.source.scale)}: {', '.join(parts)}")
        for item in self.overlays:
            plot.addItem(item)
        set_axis_label(plot.getAxis("bottom"), self.source.sweep.name, self.source.sweep.unit)
        set_axis_label(plot.getAxis("left"), self.source.signal[0], self.source.signal[1])
        self.view.readout.setText(f"Point ({c}, {r}):<br>" + "<br>".join(texts))

    def create_window(self) -> ImageData | None:
        if self.maps is None:
            return None
        items = self.map_items()
        channels = [Channel(name=name, unit=unit, data=np.asarray(self.maps[k][q], dtype=float))
                    for k, q, name, unit in items]
        shown = max(self.combo_show.currentIndex(), 0)
        info = {"Maps of": f"{self.source.dataset.name}: {self.source.signal[0]}",
                "Measures": "; ".join(m.text(self.source.shown_unit, self.source.scale) for m in self.measures),
                "Peaks and dips": "on the spectrum less the straight line joining the ends of the range; none when "
                                  "the extremum is at an end"}
        if self.spin_smooth.value() > 0:
            info["Smoothed"] = f"the spectra, over {self.spin_smooth.value():g} points (Gaussian) first"
        image = self.source.image(f"{self.source.dataset.name} (feature maps)", channels, info)
        self.open_dataset.emit(image, self.source.state(shown))
        return image

    def create_spectrum_window(self) -> SpectrumData | None:
        """*Create window* of the graph: the spectrum of the point chosen as plotted (smoothed when the measures are),
        in a window of curves (:func:`.open_graph_curves`)."""
        ds = self.source.dataset
        r, c = self.point
        info = {"Spectrum of": f"{ds.name}: {self.source.signal[0]}", "Point": f"row {r}, column {c}"}
        if self.measures:
            info["Measures"] = "; ".join(m.text(self.source.shown_unit, self.source.scale) for m in self.measures)
        if self.spin_smooth.value() > 0:
            info["Smoothed"] = f"over {self.spin_smooth.value():g} points (Gaussian)"
        return open_graph_curves(self, self.view.spectrum, f"{ds.name} (spectrum at [{r}, {c}])",
                                 self.open_dataset.emit, source_path=ds.source_path, info=info)


# ============================================================================ 3. setpoint-free ratio maps
class RatioMapDialog(QtWidgets.QDialog):
    """Setpoint-free ratio maps Z and R of a grid (see the module's description)."""

    open_dataset = QtCore.Signal(object, dict)
    status = QtCore.Signal(str)

    def __init__(self, window: GridWindow, parent=None):
        super().__init__(parent)
        self.source = _GridSource(window)
        self.current = self._current_cube(window)
        self.energies_out: np.ndarray | None = None
        self.stack: np.ndarray | None = None
        self.mismatch = 0.0
        self._shown_once = False
        self.point = (self.source.shape[0] // 2, self.source.shape[1] // 2)
        ds = self.source.dataset
        self.setWindowTitle(f"Setpoint-free ratio maps — {ds.name}")
        span = float(np.nanmax(np.abs(self.source.energies))) if self.source.energies.size else 1.0

        self.radio_z = QtWidgets.QRadioButton("Z(r, E) = g(r, +E) / g(r, −E)")
        self.radio_z.setToolTip(f"The conductance: {self.source.signal[0]} as shown in the grid window")
        self.radio_r = QtWidgets.QRadioButton("R(r, E) = I(r, +E) / |I(r, −E)|")
        self.radio_r.setToolTip("The current recorded with the spectra (its sweep direction as the window's)")
        self.radio_z.setChecked(True)
        self.radio_r.setEnabled(self.current is not None)
        if self.current is None:
            self.radio_r.setToolTip("No current recorded with the spectra")
        self.spin_low = energy_spin(self.source.scale, self.source.shown_unit, 0.0, span,
                                    "The lowest E > 0 kept (near 0 the maps at ±E are both small: noisy ratios)")
        self.spin_high = energy_spin(self.source.scale, self.source.shown_unit, 0.0, span, "The highest E kept")
        self.spin_low.setValue(0.0)
        self.spin_high.setValue(span / self.source.scale)
        self.slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.slider.setToolTip("The energy of the map shown")
        self.label_energy = QtWidgets.QLabel()
        self.label_result = QtWidgets.QLabel()
        self.label_result.setWordWrap(True)
        self.btn_create = QtWidgets.QPushButton("Create window")
        self.btn_create.setToolTip("The stack of ratio maps against E > 0 in a QPI window (its Fourier transform: the "
                                   "QPI of the ratio maps, free of the setpoint effect)")

        settings = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(settings)
        form.addRow(QtWidgets.QLabel(f"<b>{ds.name}</b>"))
        form.addRow(_explain(
            "A dI/dV map measured with the feedback loop opened at a setpoint (V_s, I_s) is g(r, E) = "
            "e·I_s·N(r, E) / ∫ N(r, ε) dε, the integral from 0 to e·V_s: the factor in front of N changes from point "
            "to point with the density of states up to the setpoint (the setpoint effect) and mimics or hides "
            "modulations.  It cancels in the "
            "ratio of the maps at +E and −E (Y. Kohsaka et al., Science 315, 1380 (2007)) — at the price of mixing "
            "the two energies.  −E is interpolated between the energies measured when they are not symmetric."))
        form.addRow(_section("Ratio"))
        form.addRow(self.radio_z)
        form.addRow(self.radio_r)
        energy_row = QtWidgets.QHBoxLayout()
        energy_row.addWidget(self.spin_low)
        energy_row.addWidget(QtWidgets.QLabel("to"))
        energy_row.addWidget(self.spin_high)
        form.addRow("E from:", energy_row)
        form.addRow(self.label_result)
        form.addRow(_section("Map shown"))
        slider_row = QtWidgets.QHBoxLayout()
        slider_row.addWidget(self.slider, 1)
        slider_row.addWidget(self.label_energy)
        form.addRow("E:", slider_row)
        form.addRow(self.btn_create)
        self.view = _MapAndSpectrum(self.source.palette, self.source.reverse)
        self.curve_ratio = self.view.spectrum.plot(pen=DATA_PEN, connect="finite", symbol="o", symbolSize=4,
                                                   symbolBrush=(30, 90, 200))
        self.energy_line = pg.InfiniteLine(angle=90, pen=pg.mkPen((220, 40, 40), width=1.5))
        self.view.spectrum.addItem(self.energy_line, ignoreBounds=True)
        self.view.add_create_buttons(
            self.create_map_window, "The ratio map shown (at this E) in an image window, as shown: its colours, "
                                    "contrast and zoom (Create window: the stack of every E in a QPI window)",
            self.create_spectrum_window, "The ratio of the point chosen against E in a window of curves")
        layout = QtWidgets.QHBoxLayout(self)
        layout.addWidget(_settings_scroll(settings, 420))
        layout.addWidget(self.view, 1)

        self._timer = QtCore.QTimer(self, singleShot=True, interval=250)
        self._timer.timeout.connect(self.update_stack)
        for widget in (self.radio_z, self.radio_r):
            widget.toggled.connect(lambda *_args: self._timer.start())
        for spin in (self.spin_low, self.spin_high):
            spin.valueChanged.connect(lambda *_args: self._timer.start())
        self.slider.valueChanged.connect(lambda *_args: self.show_map())
        self.view.map.clicked.connect(self._clicked)
        self.view.map.enable_arrow_keys(lambda: self.point)
        self.btn_create.clicked.connect(self.create_window)
        self.update_stack()
        self.resize(1200, 860)

    @staticmethod
    def _current_cube(window: GridWindow) -> np.ndarray | None:
        """The current recorded with the spectra (sweep ascending), in the window's sweep direction; None without."""
        name = getattr(window, "current_name", None)
        ds = window.dataset
        if not name:
            return None
        channels = [c for c in ds.channels if c.name == name]
        if not channels:
            return None
        direction = window.direction() if hasattr(window, "direction") else ""
        by_direction = {c.direction: c for c in channels}
        if direction == "average" and "forward" in by_direction and "backward" in by_direction:
            data = (np.asarray(by_direction["forward"].data, dtype=float)
                    + np.asarray(by_direction["backward"].data, dtype=float)) / 2
        else:
            data = np.asarray(by_direction.get(direction, channels[0]).data, dtype=float)
        return data[..., np.asarray(window.order)]

    def kind(self) -> str:
        return "R" if self.radio_r.isChecked() else "Z"

    def update_stack(self) -> None:
        cube = self.current if self.kind() == "R" else self.source.cube
        try:
            self.energies_out, self.stack, self.mismatch = sm.ratio_stack(
                cube, self.source.energies, self.spin_low.value() * self.source.scale,
                self.spin_high.value() * self.source.scale, absolute=self.kind() == "R")
        except ValueError as exc:
            self.energies_out = self.stack = None
            self.label_result.setText(f"<span style='color:{BAD}'>{exc}</span>")
            self.btn_create.setEnabled(False)
            return
        self.btn_create.setEnabled(True)
        count = len(self.energies_out)
        text = f"{count} maps from {self.source.energy_text(self.energies_out[0])} to " \
               f"{self.source.energy_text(self.energies_out[-1])}"
        if self.mismatch > 0:
            text += f"; −E interpolated (up to {self.source.energy_text(self.mismatch)} from an energy measured)"
        self.label_result.setText(text)
        self.slider.blockSignals(True)
        self.slider.setRange(0, count - 1)
        if not self._shown_once:  # (at first the map in the middle of the energies: near 0 both maps are small)
            self.slider.setValue(count // 2)
            self._shown_once = True
        elif self.slider.value() >= count:
            self.slider.setValue(count - 1)
        self.slider.blockSignals(False)
        self.show_map()

    def name(self) -> str:
        if self.kind() == "R":
            return "R = I(+E)/|I(−E)|"
        return f"Z = g(+E)/g(−E) of {self.source.signal[0]}"

    def show_map(self) -> None:
        if self.stack is None:
            return
        k = self.slider.value()
        energy = float(self.energies_out[k])
        self.label_energy.setText(self.source.energy_text(energy))
        values = self.stack[:, :, k]
        plot = self.view.map
        plot.set_image(values, self.source.rect, levels=robust_levels(values) if np.isfinite(values).any() else None)
        length = self.source.length_unit
        plot.set_labels(("X", length), ("Y", length), (self.name(), ""))
        self.view.title.setText(f"<b>{self.name()}</b> at E = {self.source.energy_text(energy)} — click a point: its "
                                "ratio against E")
        self.energy_line.setValue(energy)
        self._show_point()

    def _clicked(self, row: int, col: int) -> None:
        self.point = (int(row), int(col))
        self._show_point()

    def _show_point(self) -> None:
        if self.stack is None:
            return
        r, c = self.point
        self.view.marker.setData(*[[v] for v in self.source.point_xy(r, c)])
        self.curve_ratio.setData(self.energies_out, self.stack[r, c])
        set_axis_label(self.view.spectrum.getAxis("bottom"), self.source.sweep.name, self.source.sweep.unit)
        set_axis_label(self.view.spectrum.getAxis("left"), self.name(), "")
        k = self.slider.value()
        self.view.readout.setText(f"Point ({c}, {r}): {self.name()} = {self.stack[r, c, k]:.5g} at E = "
                                  f"{self.source.energy_text(self.energies_out[k])}")

    def create_window(self) -> GridData | None:
        """The stack of ratio maps (against E > 0) in a QPI window."""
        if self.stack is None:
            return None
        ds = self.source.dataset
        sweep = self.source.sweep
        stack_meta = dict((ds.metadata or {}).get(STACK_FORMAT) or {}) if is_qpi_stack(ds) else {"Grid": ds.name}
        stack_meta["Ratio"] = self.kind()
        info = {"Ratio maps of": f"{ds.name}: {self.source.signal[0] if self.kind() == 'Z' else 'the current'}",
                "Ratio": sm.RATIOS[self.kind()],
                "Why": "the setpoint effect cancels (Kohsaka et al., Science 315, 1380 (2007))"}
        if self.mismatch > 0:
            info["−E"] = f"interpolated (up to {self.source.energy_text(self.mismatch)} from an energy measured)"
        channel = Channel(name=self.name(), unit="", data=np.asarray(self.stack, dtype=float))
        dataset = dataclasses.replace(ds, name=f"{ds.name} ({self.kind()} maps)", source_format=STACK_FORMAT,
                                      channels=[channel], metadata={**(ds.metadata or {}), STACK_FORMAT: stack_meta},
                                      info=info, parameters=[],
                                      sweep=Axis(name=sweep.name, unit=sweep.unit,
                                                 values=np.asarray(self.energies_out, dtype=float)))
        state = {"colormap": self.source.palette, "palette": colormap_state(self.source.palette),
                 "reverse": self.source.reverse, "sweep_index": int(self.slider.value())}
        self.open_dataset.emit(dataset, state)
        return dataset

    def _ratio_info(self) -> dict:
        info = {"Ratio of": f"{self.source.dataset.name}: "
                            f"{self.source.signal[0] if self.kind() == 'Z' else 'the current'}",
                "Ratio": sm.RATIOS[self.kind()]}
        if self.mismatch > 0:
            info["−E"] = f"interpolated (up to {self.source.energy_text(self.mismatch)} from an energy measured)"
        return info

    def create_map_window(self) -> ImageData | None:
        """*Create window* of the map: the ratio map shown (at the E chosen) in an image window, as shown
        (:func:`.open_plot_map`)."""
        ds = self.source.dataset
        info, at = self._ratio_info(), ""
        if self.stack is not None:
            energy = float(self.energies_out[self.slider.value()])
            at = f" at E = {self.source.energy_text(energy)}"
            info["E"] = (energy, self.source.sweep.unit)
        return open_plot_map(self, self.view.map, f"{ds.name} ({self.kind()} map{at})", self.open_dataset.emit,
                             source_path=ds.source_path, info=info, metadata=ds.metadata)

    def create_spectrum_window(self) -> SpectrumData | None:
        """*Create window* of the graph: the ratio of the point chosen against E, as plotted, in a window of curves
        (:func:`.open_graph_curves`)."""
        ds = self.source.dataset
        r, c = self.point
        info = {**self._ratio_info(), "Point": f"row {r}, column {c}"}
        return open_graph_curves(self, self.view.spectrum, f"{ds.name} ({self.kind()} against E at [{r}, {c}])",
                                 self.open_dataset.emit, source_path=ds.source_path, info=info)


# ============================================================================ 4. radial average
class RadialAverageDialog(QtWidgets.QDialog):
    """The radial average of an image or of the maps of a grid about centres clicked (see the module's
    description)."""

    open_dataset = QtCore.Signal(object, dict)
    status = QtCore.Signal(str)

    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.window = window
        self.grid = isinstance(window, GridWindow)
        ds = window.dataset
        self.dataset = ds
        if self.grid:
            self.source = _GridSource(window)
            rows, cols = self.source.shape
            self.rect, length_unit = self.source.rect, self.source.length_unit
            self.palette, self.reverse = self.source.palette, self.source.reverse
        else:
            self.source = None
            rows, cols = ds.shape
            self.processed = [np.array(window.processed_data(k), dtype=float) for k in range(len(ds.channels))]
            sized = ds.x_size > 0 and ds.y_size > 0 and not getattr(ds, "axes", None)
            self.rect = (0.0, 0.0, ds.x_size, ds.y_size) if sized else (0.0, 0.0, float(cols), float(rows))
            length_unit = ds.xy_unit if sized else "px"
            self.palette, self.reverse = window.colormap_name, bool(window.reversed_colours)
        self.shape = (rows, cols)
        physical = length_unit == "m"
        self.unit = "nm" if physical else length_unit
        self.factor = 1e-9 if physical else 1.0  # (axis units per unit shown)
        self.length_unit = length_unit
        self.step = (self.rect[3] / rows / self.factor, self.rect[2] / cols / self.factor)  # (along Y, along X)
        self.centres: list[tuple[float, float]] = []
        self.profile: tuple | None = None
        self.core: sm.CoreFit | None = None
        self.setWindowTitle(f"Radial average — {ds.name}")

        self.combo_channel = QtWidgets.QComboBox()
        self.check_processed = QtWidgets.QCheckBox("As shown (with the window's processing)")
        self.slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.label_energy = QtWidgets.QLabel()
        if self.grid:
            self.combo_channel.addItem(f"{self.source.signal[0]} (as shown in the grid window)")
            self.combo_channel.setEnabled(False)
            self.slider.setRange(0, len(self.source.energies) - 1)
            self.slider.setValue(self.source.index)
            self.slider.setToolTip("The map whose profile is shown and fitted (e.g. the zero-bias map of vortices)")
        else:
            self.combo_channel.addItems(ds.channel_labels())
            self.combo_channel.setCurrentIndex(window.combo_channel.currentIndex())
            self.check_processed.setChecked(True)
        self.list_centres = QtWidgets.QListWidget()
        self.list_centres.setMaximumHeight(110)
        self.list_centres.setToolTip("The centres: a click on the map adds one; their profiles are averaged together")
        self.btn_remove = QtWidgets.QPushButton("Remove")
        self.btn_clear = QtWidgets.QPushButton("Clear")
        self.combo_move = QtWidgets.QComboBox()
        for key, text in sm.CENTRES.items():
            self.combo_move.addItem(text, key)
        self.combo_move.setCurrentIndex(self.combo_move.findData("max"))
        self.combo_move.setToolTip("Where a click puts a centre: where clicked, or on the nearest highest / lowest "
                                   "point (the map smoothed over a pixel), within the reach")
        pixel = max(self.step)
        side = min(rows * self.step[0], cols * self.step[1])
        self.spin_reach = self._length_spin(pixel, side, "How far from the click the maximum / minimum is looked for")
        self.spin_reach.setValue(min(5 * pixel, side / 4))
        self.spin_radius = self._length_spin(pixel, math.hypot(rows * self.step[0], cols * self.step[1]),
                                             "The profile out to this distance from the centres")
        self.spin_radius.setValue(side / 4)
        self.spin_width = self._length_spin(min(self.step) / 4, side / 4, "The width of the rings averaged")
        self.spin_width.setValue(pixel)
        self.combo_model = QtWidgets.QComboBox()
        self.combo_model.addItem("No fit", "")
        for key, (formula, _f) in sm.CORE_MODELS.items():
            self.combo_model.addItem(formula, key)
        self.combo_model.setCurrentIndex(1)
        self.combo_model.setToolTip("The profile of a vortex core (or any bump) fitted: f∞ far away, A at the centre, "
                                    "ξ its length — e.g. the zero-bias conductance about a vortex: ξ (with tanh) is "
                                    "the core size, close to the coherence length")
        self.spin_fit_low = self._length_spin(0.0, 1e6, "The fit from this distance")
        self.spin_fit_high = self._length_spin(0.0, 1e6, "…to this one")
        self.spin_fit_low.setValue(0.0)
        self.spin_fit_high.setValue(self.spin_radius.value())
        self.label_fit = QtWidgets.QLabel()
        self.label_fit.setWordWrap(True)
        self.label_fit.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.btn_profile = QtWidgets.QPushButton("Create window: the profile")
        self.btn_profile.setToolTip("The profile (mean, standard deviation, pixels per ring, the fit) in a window of "
                                    "curves")
        self.btn_map = QtWidgets.QPushButton("Create window: against the distance and the energy")
        self.btn_map.setToolTip("The radial average of every map of the grid: the signal against the distance from the "
                                "centres and the energy, in a line spectroscopy window (its cuts: the spectrum at a "
                                "distance, the profile at an energy)")
        self.btn_map.setVisible(self.grid)
        # Circle cut (user's wish): the map along a circle about the centres, against the angle
        self.combo_mode = QtWidgets.QComboBox()
        self.combo_mode.addItem("Radial: against the distance", "radial")
        self.combo_mode.addItem("Circle cut: against the angle", "circle")
        self.combo_mode.setToolTip("Radial: the mean in rings against the distance from the centres; circle cut: the "
                                   "map along a circle of the radius chosen, against the angle (0° along +X, "
                                   "counter-clockwise), averaged across the width and over the centres — e.g. the "
                                   "symmetry of an impurity's pattern, or the intensity around a ring of a QPI map")
        self.spin_points = QtWidgets.QSpinBox()
        self.spin_points.setRange(0, 20000)
        self.spin_points.setSpecialValueText("Auto")
        self.spin_points.setToolTip("Points along the circle (Auto: about one per pixel)")
        self.label_radius = QtWidgets.QLabel("Out to:")
        self.label_width = QtWidgets.QLabel("Rings:")

        settings = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(settings)
        form.addRow(QtWidgets.QLabel(f"<b>{ds.name}</b>"))
        form.addRow(_explain("The mean of the map in rings about one or several centres — a vortex, an impurity —, "
                             "e.g. the decay of a vortex core or of Friedel oscillations; or a circle cut: the map "
                             "along a circle against the angle (Profile).  Several centres (e.g. several vortices) are "
                             "averaged together.  Click the map to add a centre."))
        form.addRow("Map:", self.combo_channel)
        if self.grid:
            row = QtWidgets.QHBoxLayout()
            row.addWidget(self.slider, 1)
            row.addWidget(self.label_energy)
            form.addRow(f"{ds.sweep.name}:", row)
        else:
            form.addRow(self.check_processed)
        form.addRow(_section("Centres"))
        form.addRow(self.list_centres)
        buttons = QtWidgets.QHBoxLayout()
        buttons.addWidget(self.btn_remove)
        buttons.addWidget(self.btn_clear)
        form.addRow(buttons)
        form.addRow("A click goes to:", self.combo_move)
        form.addRow("Within:", self.spin_reach)
        form.addRow(_section("Profile"))
        form.addRow("Profile:", self.combo_mode)
        form.addRow(self.label_radius, self.spin_radius)
        form.addRow(self.label_width, self.spin_width)
        form.addRow("Points:", self.spin_points)
        self.section_fit = _section("Core fit")
        form.addRow(self.section_fit)
        form.addRow(self.combo_model)
        self.fit_range = QtWidgets.QWidget()
        fit_row = QtWidgets.QHBoxLayout(self.fit_range)
        fit_row.setContentsMargins(0, 0, 0, 0)
        fit_row.addWidget(self.spin_fit_low)
        fit_row.addWidget(QtWidgets.QLabel("to"))
        fit_row.addWidget(self.spin_fit_high)
        form.addRow("From:", self.fit_range)
        self.settings_form = form
        form.addRow(self.label_fit)
        form.addRow(self.btn_profile)
        form.addRow(self.btn_map)

        self.view = _MapAndSpectrum(self.palette, self.reverse)
        self.view.map.robust = self.grid  # (an image: from its lowest to its highest value, as its window)
        self.marks = pg.ScatterPlotItem(size=14, symbol="x", pen=pg.mkPen((255, 40, 40), width=2))
        self.marks.setZValue(11)
        self.view.map.plot.vb.addItem(self.marks, ignoreBounds=True)
        self.circles = pg.PlotCurveItem(pen=pg.mkPen((255, 255, 255), width=1, style=QtCore.Qt.PenStyle.DashLine),
                                        connect="finite")
        self.circles.setZValue(10)
        self.view.map.plot.vb.addItem(self.circles, ignoreBounds=True)
        self.view.marker.setData([], [])
        self.curve_mean = self.view.spectrum.plot(pen=DATA_PEN, symbol="o", symbolSize=4, symbolBrush=(30, 90, 200),
                                                  connect="finite")
        self.curve_upper = pg.PlotDataItem(pen=None)
        self.curve_lower = pg.PlotDataItem(pen=None)
        self.band = pg.FillBetweenItem(self.curve_lower, self.curve_upper, brush=pg.mkBrush(30, 90, 200, 40))
        self.view.spectrum.addItem(self.band)
        self.curve_core = self.view.spectrum.plot(pen=pg.mkPen((220, 40, 40), width=2,
                                                               style=QtCore.Qt.PenStyle.DashLine))
        self.view.add_create_buttons(
            self.create_map_window, "The map shown in an image window, as shown: its colours, contrast and zoom",
            lambda: _made_or_said(self, self.create_profile(), "Click the map to add a centre first"),
            "The profile (mean, standard deviation, pixels per ring, the fit) in a window of curves — as Create "
            "window: the profile")
        layout = QtWidgets.QHBoxLayout(self)
        layout.addWidget(_settings_scroll(settings, 420))
        layout.addWidget(self.view, 1)

        self._timer = QtCore.QTimer(self, singleShot=True, interval=200)
        self._timer.timeout.connect(self.update_profile)
        self.combo_channel.currentIndexChanged.connect(self._map_changed)
        self.check_processed.toggled.connect(self._map_changed)
        self.slider.valueChanged.connect(self._map_changed)
        self.view.map.clicked.connect(self.add_centre)
        self.btn_remove.clicked.connect(self.remove_centre)
        self.btn_clear.clicked.connect(self.clear_centres)
        for spin in (self.spin_radius, self.spin_width, self.spin_fit_low, self.spin_fit_high):
            spin.valueChanged.connect(lambda *_args: self._timer.start())
        self.spin_radius.valueChanged.connect(lambda *_args: self._draw_centres())
        self.combo_model.currentIndexChanged.connect(lambda *_args: self._timer.start())
        self.btn_profile.clicked.connect(self.create_profile)
        self.btn_map.clicked.connect(self.create_map)
        self.combo_mode.currentIndexChanged.connect(self._mode_changed)
        self.spin_points.valueChanged.connect(lambda *_args: self._timer.start())
        self._mode_changed()
        self._map_changed()
        self._timer.stop()
        self.update_profile()
        self.resize(1250, 860)

    def circle(self) -> bool:
        """The circle cut chosen (else the radial average)."""
        return self.combo_mode.currentData() == "circle"

    def _mode_changed(self, *_args) -> None:
        circle = self.circle()
        self.label_radius.setText("Radius:" if circle else "Out to:")
        self.label_width.setText("Width:" if circle else "Rings:")
        self.spin_radius.setToolTip("The radius of the circle cut" if circle
                                    else "The profile out to this distance from the centres")
        self.spin_width.setToolTip("The width averaged across the circle (radially; 0: on the circle)" if circle
                                   else "The width of the rings averaged")
        self.spin_width.setMinimum(0.0 if circle else min(self.step) / 4)
        self.settings_form.setRowVisible(self.spin_points, circle)
        for widget in (self.section_fit, self.combo_model, self.fit_range):
            self.settings_form.setRowVisible(widget, not circle)
        self.btn_profile.setText("Create window: the circle cut" if circle else "Create window: the profile")
        self.btn_map.setText("Create window: against the angle and the energy" if circle
                             else "Create window: against the distance and the energy")
        self.setWindowTitle(f"{'Circle cut' if circle else 'Radial average'} — {self.dataset.name}")
        self._timer.start()

    def _length_spin(self, low: float, high: float, tooltip: str) -> QtWidgets.QDoubleSpinBox:
        spin = QtWidgets.QDoubleSpinBox()
        spin.setRange(low, max(high, low))
        spin.setDecimals(4)
        spin.setSuffix(f" {self.unit}")
        spin.setToolTip(tooltip)
        return spin

    # ------------------------------------------------------------------ the map
    def current_map(self) -> np.ndarray:
        if self.grid:
            return self.source.cube[:, :, self.slider.value()]
        index = self.combo_channel.currentIndex()
        if self.check_processed.isChecked():
            return self.processed[index]
        return np.asarray(self.dataset.channels[index].data, dtype=float)

    def signal(self) -> tuple[str, str]:
        if self.grid:
            return self.source.signal
        channel = self.dataset.channels[self.combo_channel.currentIndex()]
        return channel.label, channel.unit

    def _map_changed(self, *_args) -> None:
        values = self.current_map()
        plot = self.view.map
        plot.set_image(values, self.rect)
        name, unit = self.signal()
        plot.set_labels(("X", self.length_unit), ("Y", self.length_unit), (name, unit))
        if self.grid:
            energy = float(self.source.energies[self.slider.value()])
            self.label_energy.setText(self.source.energy_text(energy))
            self.view.title.setText(f"<b>{name}</b> at {self.dataset.sweep.name} = {self.source.energy_text(energy)} "
                                    "— click to add a centre")
        else:
            self.view.title.setText(f"<b>{name}</b> — click to add a centre")
        self._timer.start()

    def _point(self, row: float, col: float) -> tuple[float, float]:
        rows, cols = self.shape
        x0, y0, w, h = self.rect
        return x0 + (col + 0.5) * w / cols, y0 + h - (row + 0.5) * h / rows

    def add_centre(self, row: int, col: int) -> tuple[float, float]:
        """A centre where clicked, moved to the nearest maximum / minimum when asked."""
        reach = self.spin_reach.value() / max(min(self.step), 1e-30)
        centre = sm.refine_centre(self.current_map(), float(row), float(col), self.combo_move.currentData(), reach)
        self.centres.append(centre)
        self._centres_changed()
        return centre

    def remove_centre(self) -> None:
        """The centre chosen in the list (none chosen: the last one) removed."""
        row = self.list_centres.currentRow()
        if 0 <= row < len(self.centres):
            self.centres.pop(row)
        elif self.centres:
            self.centres.pop()
        self._centres_changed()

    def clear_centres(self) -> None:
        self.centres = []
        self._centres_changed()

    def _centres_changed(self) -> None:
        """(a click: the profile at once)"""
        self._fill_centres()
        self._timer.stop()
        self.update_profile()

    def _fill_centres(self) -> None:
        self.list_centres.clear()
        for k, (row, col) in enumerate(self.centres):
            x, y = self._point(row, col)
            self.list_centres.addItem(f"{k + 1}: X {format_quantity(x, self.length_unit, 4)}, Y "
                                      f"{format_quantity(y, self.length_unit, 4)}")
        self._draw_centres()

    def _draw_centres(self) -> None:
        points = [self._point(r, c) for r, c in self.centres]
        self.marks.setData([p[0] for p in points], [p[1] for p in points])
        radius = self.spin_radius.value() * self.factor
        xs, ys = [], []
        t = np.linspace(0, 2 * math.pi, 90)
        for x, y in points:
            xs += list(x + radius * np.cos(t)) + [np.nan]
            ys += list(y + radius * np.sin(t)) + [np.nan]
        self.circles.setData(np.array(xs, dtype=float), np.array(ys, dtype=float))

    # ------------------------------------------------------------------ the profile
    def update_profile(self) -> None:
        if self.circle():
            self.update_circle()
            return
        name, unit = self.signal()
        plot = self.view.spectrum
        set_axis_label(plot.getAxis("bottom"), "Distance from the centre", self.length_unit)
        set_axis_label(plot.getAxis("left"), name, unit)
        if not self.centres:
            self.profile = self.core = None
            for curve in (self.curve_mean, self.curve_upper, self.curve_lower, self.curve_core):
                curve.setData([], [])
            self.label_fit.setText("Click the map to add a centre")
            self._enable()
            return
        try:
            r, mean, spread, number = sm.radial_profile(self.current_map(), self.centres, self.step,
                                                        self.spin_radius.value(), self.spin_width.value())
        except ValueError as exc:
            self.label_fit.setText(f"<span style='color:{BAD}'>{exc}</span>")
            return
        self.profile = (r, mean, spread, number)
        x = r * self.factor
        self.curve_mean.setData(x, mean)
        self.curve_upper.setData(x, mean + spread)
        self.curve_lower.setData(x, mean - spread)
        model = self.combo_model.currentData()
        self.core = None
        if model:
            try:
                self.core = sm.fit_core(r, mean, model, self.spin_fit_low.value(), self.spin_fit_high.value())
            except ValueError as exc:
                self.label_fit.setText(f"<span style='color:{BAD}'>{exc}</span>")
        if self.core is not None:
            fine = np.linspace(max(self.spin_fit_low.value(), 0.0), min(self.spin_fit_high.value(), float(r[-1])), 200)
            self.curve_core.setData(fine * self.factor, self.core.curve(fine))
            far, height, xi = self.core.values
            e_far, e_height, e_xi = self.core.errors
            self.label_fit.setText(
                f"<span style='color:{GOOD}'>ξ = {length_pair(xi, e_xi, self.unit)}</span>"
                f"; f∞ = {value_text(far, unit)} ± {value_text(e_far, unit, 2)}, A = {value_text(height, unit)} ± "
                f"{value_text(e_height, unit, 2)}; R² = {self.core.r2:.4f} — {len(self.centres)} centre"
                f"{'s' if len(self.centres) != 1 else ''}")
        else:
            self.curve_core.setData([], [])
            if not model:
                self.label_fit.setText(f"{len(self.centres)} centre{'s' if len(self.centres) != 1 else ''}, "
                                       f"{int(np.sum(number > 0))} rings")
        self.view.readout.setText("The mean in each ring (the band: ± its standard deviation)"
                                  + ("; dashed: the core fit" if self.core is not None else ""))
        self._enable()

    def update_circle(self) -> None:
        """The circle cut: the map along the circle against the angle (the band: ± the standard deviation of the
        samples averaged), the strongest angular harmonic (a pattern of n-fold symmetry: cos nθ)."""
        name, unit = self.signal()
        plot = self.view.spectrum
        set_axis_label(plot.getAxis("bottom"), "Angle", "°")
        set_axis_label(plot.getAxis("left"), name, unit)
        self.curve_core.setData([], [])
        self.core = None
        if not self.centres:
            self.profile = None
            for curve in (self.curve_mean, self.curve_upper, self.curve_lower):
                curve.setData([], [])
            self.label_fit.setText("Click the map to add a centre")
            self._enable()
            return
        try:
            angles, mean, spread, number = sm.circle_cut(self.current_map(), self.centres, self.step,
                                                         self.spin_radius.value(), self.spin_width.value(),
                                                         self.spin_points.value())
        except ValueError as exc:
            self.label_fit.setText(f"<span style='color:{BAD}'>{exc}</span>")
            return
        self.profile = (angles, mean, spread, number)
        self.curve_mean.setData(angles, mean)
        self.curve_upper.setData(angles, mean + spread)
        self.curve_lower.setData(angles, mean - spread)
        text = (f"{len(self.centres)} centre{'s' if len(self.centres) != 1 else ''}, {len(angles)} points along the "
                f"circle")
        finite = np.isfinite(mean)
        if finite.all() and len(mean) >= 8:
            harmonics = np.abs(np.fft.rfft(mean - mean.mean())) * 2 / len(mean)
            if len(harmonics) > 2 and harmonics[1:].max() > 0:
                n = 1 + int(np.argmax(harmonics[1:min(len(harmonics), 13)]))
                text += (f"; strongest harmonic: n = {n} (a {n}-fold pattern, cos {n}θ: amplitude "
                         f"{value_text(float(harmonics[n]), unit)})")
        elif not finite.all():
            text += f"; {int((~finite).sum())} points outside the map"
        self.label_fit.setText(text)
        self.view.readout.setText("The map along the circle (the band: ± the standard deviation across the width and "
                                  "the centres)")
        self._enable()

    def _enable(self) -> None:
        ready = self.profile is not None
        self.btn_profile.setEnabled(ready)
        self.btn_map.setEnabled(ready and self.grid)

    def info(self) -> dict:
        name, _unit = self.signal()
        centres = "; ".join(f"({format_quantity(x, self.length_unit, 4)}, {format_quantity(y, self.length_unit, 4)})"
                            for x, y in (self._point(r, c) for r, c in self.centres))
        if self.circle():
            info = {"Circle cut of": f"{self.dataset.name}: {name}", "Centres": centres,
                    "Circle": f"radius {length_text(self.spin_radius.value(), self.unit)}, width "
                              f"{length_text(self.spin_width.value(), self.unit)}",
                    "Angle": "0° along +X, counter-clockwise",
                    "Centres moved to": sm.CENTRES[self.combo_move.currentData()]}
            if self.grid:
                info["Map"] = f"{self.dataset.sweep.name} = " \
                              f"{self.source.energy_text(self.source.energies[self.slider.value()])}"
            return info
        info = {"Radial average of": f"{self.dataset.name}: {name}", "Centres": centres,
                "Rings": f"{length_text(self.spin_width.value(), self.unit)} wide, out to "
                         f"{length_text(self.spin_radius.value(), self.unit)}",
                "Centres moved to": sm.CENTRES[self.combo_move.currentData()]}
        if self.core is not None:
            formula = sm.CORE_MODELS[self.core.model][0]
            info["Core fit"] = (f"{formula}: ξ = {length_pair(self.core.values[2], self.core.errors[2], self.unit)}, "
                                f"R² = {self.core.r2:.4f}")
        if self.grid:
            info["Map"] = f"{self.dataset.sweep.name} = " \
                          f"{self.source.energy_text(self.source.energies[self.slider.value()])}"
        return info

    def create_map_window(self) -> ImageData | None:
        """*Create window* of the map: the map shown (the grid's at the energy chosen, or the image's channel) in an
        image window, as shown (:func:`.open_plot_map`)."""
        ds = self.dataset
        name, _unit = self.signal()
        info, at = {"Map of": ds.name}, ""
        if self.grid:
            energy = float(self.source.energies[self.slider.value()])
            at = f" at {self.source.energy_text(energy)}"
            info[ds.sweep.name] = (energy, ds.sweep.unit)
        elif self.check_processed.isChecked():
            info["Processing"] = "as shown in its window"
        return open_plot_map(self, self.view.map, f"{ds.name} ({name}{at})", self.open_dataset.emit,
                             source_path=ds.source_path, info=info, metadata=ds.metadata)

    def create_profile(self) -> SpectrumData | None:
        """The profile in a window of curves: the mean, its standard deviation, the pixels of each ring, the fit (a
        circle cut: the map against the angle, its standard deviation, the samples at each angle)."""
        if self.profile is None:
            return None
        if self.circle():
            angles, mean, spread, number = self.profile
            name, unit = self.signal()
            channels = [Channel(name=f"{name} (circle cut)", unit=unit, data=mean),
                        Channel(name="Standard deviation", unit=unit, data=spread),
                        Channel(name="Samples averaged", unit="", data=number.astype(float))]
            dataset = SpectrumData(name=f"{self.dataset.name} (circle cut)", source_path=self.dataset.source_path,
                                   source_format="Circle cut", channels=channels, metadata=self.dataset.metadata,
                                   info=self.info(), x=Axis(name="Angle", unit="°", values=np.array(angles)))
            self.open_dataset.emit(dataset, {"shown": [True, False, False]})
            return dataset
        r, mean, spread, number = self.profile
        name, unit = self.signal()
        channels = [Channel(name=f"{name} (radial mean)", unit=unit, data=mean),
                    Channel(name="Standard deviation", unit=unit, data=spread),
                    Channel(name="Pixels in the ring", unit="", data=number.astype(float))]
        if self.core is not None:
            channels.append(Channel(name="Core fit", unit=unit, data=self.core.curve(r)))
        dataset = SpectrumData(name=f"{self.dataset.name} (radial average)", source_path=self.dataset.source_path,
                               source_format="Radial average", channels=channels, metadata=self.dataset.metadata,
                               info=self.info(), x=Axis(name="Distance from the centre", unit=self.length_unit,
                                                        values=r * self.factor))
        shown = [True, False, False] + ([True] if self.core is not None else [])
        self.open_dataset.emit(dataset, {"shown": shown})
        return dataset

    def create_map(self) -> GridData | None:
        """The radial average of every map of the grid: a line spectroscopy (distance × energy)."""
        if not self.grid or not self.centres:
            return None
        if self.circle():
            return self.create_circle_map()
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            r, profiles, _pixels = sm.radial_stack(self.source.cube, self.centres, self.step, self.spin_radius.value(),
                                                   self.spin_width.value())
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        name, unit = self.source.signal
        ds = self.dataset
        info = self.info()
        info.pop("Map", None)
        channel = Channel(name=f"{name} (radial mean)", unit=unit, data=profiles[np.newaxis])
        dataset = GridData(name=f"{ds.name} (radial average)", source_path=ds.source_path,
                           source_format="Radial average", channels=[channel], metadata=ds.metadata, info=info,
                           sweep=Axis(name=ds.sweep.name, unit=ds.sweep.unit, values=self.source.energies.copy()),
                           line_axis=Axis(name="Distance from the centre", unit=self.length_unit,
                                          values=r * self.factor),
                           x_size=float(r[-1] * self.factor), xy_unit=self.length_unit)
        self.open_dataset.emit(dataset, {"colormap": self.palette, "palette": colormap_state(self.palette),
                                         "reverse": self.reverse})
        return dataset

    def create_circle_map(self) -> GridData | None:
        """The circle cut of every map of the grid: a line spectroscopy (angle × energy)."""
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            angles, profiles = sm.circle_stack(self.source.cube, self.centres, self.step, self.spin_radius.value(),
                                               self.spin_width.value(), self.spin_points.value())
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        name, unit = self.source.signal
        ds = self.dataset
        info = self.info()
        info.pop("Map", None)
        channel = Channel(name=f"{name} (circle cut)", unit=unit, data=profiles[np.newaxis])
        dataset = GridData(name=f"{ds.name} (circle cut)", source_path=ds.source_path, source_format="Circle cut",
                           channels=[channel], metadata=ds.metadata, info=info,
                           sweep=Axis(name=ds.sweep.name, unit=ds.sweep.unit, values=self.source.energies.copy()),
                           line_axis=Axis(name="Angle", unit="°", values=np.array(angles, dtype=float)),
                           x_size=float(angles[-1]) if len(angles) else 0.0, xy_unit="°")
        self.open_dataset.emit(dataset, {"colormap": self.palette, "palette": colormap_state(self.palette),
                                         "reverse": self.reverse})
        return dataset
