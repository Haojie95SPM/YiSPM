# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Line spectroscopy viewer: a signal against position and sweep, e.g. dI/dV(r, V), with linecuts.

* The map shows the position along the line (horizontal, from the recorded tip
  positions) against the sweep (vertical, increasing upwards); with its axes
  swapped (Image tool bar ▸ Rotate ±90°) the sweep is horizontal and the
  position vertical, and the cuts swap places.  Every data point is a square on
  screen: the map's proportions are its numbers of points (80 spectra of 400
  points: 1 wide, 5 high); Redimension gives it others (400 × 400: a square).
* Two cursors (dashed lines) select the cuts: drag them, click on the map, or
  use the arrow keys (left/right, up/down: along the map's X and Y axes).
  - "Spectrum": the signal against the sweep at the selected position;
  - "Profile": the signal along the line at the selected sweep value.
  Both cuts can average neighbouring spectra / sweep points (shaded bands).
  "Line cuts" (on in a new window) turns them off: no cursors, and the map
  takes the room of the graphs of the cuts.
  With the line drawn on an image (Localize acquisition) a cross on it, and on
  the profile along it, shows where the spectrum cut was measured, in the colour
  of its cursor (:meth:`LineWindow.spectrum_cuts`, :attr:`LineWindow.cuts_moved`).
* The "Waterfall" tab shows all spectra shifted vertically.
* *Create window* on every plot, shown while the mouse is over it: the map (beside its "A" button) as an image
  window — its processing, colours, contrast and zoom —, each cut and the waterfall as a window of curves (the
  waterfall's spectra unshifted, drawn as a waterfall there).
* The rows of controls wrap onto more lines when the window is narrower than them (:mod:`.flow_layout`): the
  window can be made as narrow as wanted; with Line cuts off, the cuts' own controls (averaging, Show cursors) hide.
* Options: channel, sweep direction (forward / backward / average of both),
  normalisation of each spectrum (:data:`~yispm.processing.spectra.NORMALISATIONS`,
  e.g. (dI/dV) ÷ (I/V)), and a numerical dI/dV computed from the current.
  Right-click a plot ▸ Export to save a cut (CSV) or an image.
* Image tools on the map (Image tool bar): Smooth, Flatten, Equalize, Derivative
  (in the units of the axis it is taken along, e.g. S/V along the bias), Derivative
  advanced and Nonlinear filters process the map as shown
  (:attr:`LineWindow.history`) — the cuts and the waterfall show the processed
  map —; Zoom, Redimension, Recalibrate, Mirror and Rotate ±90° open a new line
  window made of this one as displayed; 2D FFT, Profile and Find Maximum and
  Minimum take the map as shown (a profile against its X or Y quantity when
  horizontal or vertical).
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import Axis, Channel, GridData, ImageData, SpectrumData
from ..core.units import format_quantity, parse_unit
from ..processing import (DERIVATIVE_ADVANCED, NEEDS_CURRENT, apply_curve_steps, apply_history, current_channel_name,
                          curve_step_text, curve_steps_name, derivative, derivative_advanced_text, derivative_unit,
                          didv_channel_names, distances_along, image_step_name, image_step_text, is_image_step,
                          nanmean, normalise, normalised_name, robust_levels)
from ..processing.grid import MIRROR_NOTES, crop_line, mirror_line, redimension_line
from ..processing.lockin import mean_spectra
from . import representation
from . import graph_colours
from .clipboard import curve_data, matrix_text
from .colormaps import colormap_state, restore_colormap
from .curve_style import CurveStyle, set_legend_shown
from .data_windows import (DIRECTIONS, FREE_ASPECT_INFO, FREE_ASPECT_TEXT, ROBUST_INFO, ROBUST_TEXT, DataWindow,
                           ImagePlot, Normalisation, SweepOffset, add_arrow_keys, add_create_window_button,
                           add_grid_button, add_map_create_window_button, cut_box, pixel_span, set_axis_label,
                           style_plot)
from .flow_layout import flow_rows
from .scale_bar import new_scale_bar
from .portable import figure_pt  # (texts of figures as large on macOS as elsewhere)

NUMERICAL_DIDV = "dI/dV (numerical, from Current)"
# The cursors of the cuts: dashed, to tell them from the lines of the map and of the curves
POSITION_PEN = pg.mkPen((0, 190, 255), width=2, style=QtCore.Qt.PenStyle.DashLine)
SWEEP_PEN = pg.mkPen((230, 40, 40), width=2, style=QtCore.Qt.PenStyle.DashLine)
HOVER_PEN = pg.mkPen((255, 160, 0), width=3, style=QtCore.Qt.PenStyle.DashLine)  # (a cursor under the mouse)
POSITION_BRUSH = pg.mkBrush(0, 190, 255, 45)
SWEEP_BRUSH = pg.mkBrush(230, 40, 40, 45)
# What a new window made of a line (Zoom, Redimension, Recalibrate, Rotate) takes of its display settings.
DERIVED_STATE = ("tab", "curve_styles", "legend_places", "channel", "direction", "normalisation", "normalisation_point",
                 "colormap",
                 "palette", "reverse", "average_spectra", "average_points", "cursors", "linecuts", "cut_mode",
                 "curve_steps", "waterfall_offset", "waterfall_every", "swapped")
# Line cuts: the two kinds of cut — "pos": at a place along the line (the spectrum there, against the sweep), "sweep": at
# a sweep value (the profile along the line) — shown alone, both, or several of each in their graph ("multi_…")
MULTIPLE_MODES = ("multi_pos", "multi_sweep", "multi_both")
POS_SHOWN = ("pos", "both", "multi_pos", "multi_both")       # the modes with the cut(s) at a place along the line
SWEEP_SHOWN = ("sweep", "both", "multi_sweep", "multi_both")  # the modes with the cut(s) at a sweep value
# Image tool bar ▸ Derivative (along X, the neighbouring pixels) taken along Y: the same central difference
CONVENTIONAL_Y = {"step": DERIVATIVE_ADVANCED, "interval": "auto", "model": "difference", "direction": "y"}


def cut_colour(k: int) -> QtGui.QColor:
    """The colour of the k-th of several cuts — that of the k-th curve of a curve window (Create window keeps it)."""
    return pg.intColor(k, hues=9, values=1, maxValue=200)


class CutLine(pg.InfiniteLine):
    """A cursor of the cuts on the map: dragged with the left mouse button.  With :attr:`own_clicks` (Multiple line
    cuts) a click on it is its own (:attr:`sigClicked`: the cut chosen, or removed), not the map's — the image's
    ``clicked`` / ``right_clicked`` leave it alone —, it is dragged with the right button too, and only when movable
    (the cut chosen): the others stay where they are."""

    own_clicks = False

    def _buttons(self) -> tuple:
        left, right = QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.MouseButton.RightButton
        return (left, right) if self.own_clicks else (left,)

    def hoverEvent(self, ev):  # noqa: N802 (pyqtgraph name)
        hovered = False
        if not ev.isExit():
            if self.movable:
                for button in self._buttons():
                    hovered = ev.acceptDrags(button) or hovered
            if self.own_clicks:  # (shown under the mouse though not movable: a click chooses it)
                hovered = ev.acceptClicks(QtCore.Qt.MouseButton.LeftButton) or hovered
                ev.acceptClicks(QtCore.Qt.MouseButton.RightButton)
        self.setMouseHover(hovered)

    def mouseDragEvent(self, ev):  # noqa: N802 (pyqtgraph name; as pyqtgraph's, for either button)
        if not (self.movable and ev.button() in self._buttons()):
            return
        if ev.isStart():
            self.moving = True
            self.cursorOffset = self.pos() - self.mapToParent(ev.buttonDownPos())
            self.startPosition = self.pos()
        ev.accept()
        if not self.moving:
            return
        self.setPos(self.cursorOffset + self.mapToParent(ev.pos()))
        self.sigDragged.emit(self)
        if ev.isFinish():
            self.moving = False
            self.sigPositionChangeFinished.emit(self)


@dataclasses.dataclass(eq=False)
class ExtraCut:
    """One more cut of Multiple line cuts: its place along the line or sweep point (``index``), its line and averaging
    band on the map, its curve in the graph of its kind."""

    index: int
    line: CutLine
    band: pg.LinearRegionItem
    curve: pg.PlotDataItem


class LineWindow(SweepOffset, DataWindow):
    preferred_size = (1170, 660)  # map, both cuts and the two control rows (each on one line; narrower: they wrap)
    X_OFFSET_SHOWN = "the map, the cuts, the waterfall"  # (Bias auto offset correction: what shows the corrected bias)
    split_sizes = (450, 400)  # the widths of the map and of the cuts beside it (in this proportion when resized)
    supports_curve_steps = True  # Curve tool bar ▸ Derivative... act on every spectrum of the line
    default_swapped = False  # a new window: the position along X (True: the sweep along X)
    square_points = True  # every data point a square on screen (False: the map fills its room)
    #: each cut's graph under a row of its tools (its title; a gate window adds Smooth and Derivative)
    cut_headers = False
    #: the cuts' Y axis fitted to the curves each time they are drawn again (a gate window's)
    refit_cut_y = False
    #: Line cuts: the names of its modes (a gate window: its own)
    CUT_MODE_NAMES = {"off": "Off", "pos": "Spectrum cut", "sweep": "Profile cut", "both": "Both",
                      "multi_pos": "Multiple spectrum cuts", "multi_sweep": "Multiple profile cuts",
                      "multi_both": "Multiple (both)"}
    CUT_MODES_TIP = ("Line cuts: the spectrum at a position (Spectrum cut), the profile at a sweep value (Profile "
                     "cut), or both — in the graphs beside the map (both graphs in every mode: a cut not chosen leaves "
                     "its graph empty).\nDrag the cursors, click the map or use the arrow keys.  Off: no cursors, the "
                     "map takes the room of the graphs.\nMultiple: several cuts in each graph, each in its colour (two "
                     "at first) — right-click the map to add one there (one per spectrum or sweep point at most), drag "
                     "a cut with the left or right mouse button, right-click a cut to remove it.")
    #: the cuts drawn again — moved, added, removed, shown or hidden (Localize acquisition: the crosses of the spectrum
    #: cuts on the line drawn on an image, :meth:`spectrum_cuts`)
    cuts_moved = QtCore.Signal()

    def __init__(self, dataset: GridData, parent=None, reverse: bool = False):
        super().__init__(dataset, parent)
        # Line cuts: the mode, and the cuts of Multiple line cuts after the window's own one of each kind (kept, though
        # hidden, in the other modes)
        self.cut_mode = "both"
        self.extra_cuts: dict[str, list[ExtraCut]] = {"pos": [], "sweep": []}
        self.active_line: CutLine | None = None  # Multiple line cuts: the line of the cut chosen (the one that moves)
        self._dressed = {"pos": False, "sweep": False}  # (the window's own cuts in the colours of several cuts)
        self._cut_labels = {"pos": ("", ""), "sweep": ("", "")}  # (the signal of each graph: name, unit)
        ds = dataset
        n_positions = ds.shape[1]
        distances = distances_along(ds.positions[0]) if ds.positions is not None else None
        if ds.line_axis is not None and len(ds.line_axis) == n_positions:  # (a zoom, a recalibrated line...)
            axis = ds.line_axis
            self.r, self.r_name, self.r_unit = np.asarray(axis.values, dtype=float), axis.name, axis.unit
        elif distances is None or distances[-1] <= 0:
            self.r, self.r_name, self.r_unit = np.arange(n_positions, dtype=float), "Spectrum", ""
        else:
            self.r, self.r_name, self.r_unit = distances, "Distance", ds.xy_unit
        sweep = np.asarray(ds.sweep.values, dtype=float)
        self.order = np.argsort(np.where(np.isfinite(sweep), sweep, np.inf))
        self.v_measured = sweep[self.order]  # ascending, as recorded
        self.v = self.v_measured.copy()  # as shown: less the bias offset of Bias auto offset correction (_set_sweep)
        self.i_pos, self.i_sweep = n_positions // 2, len(self.v) // 2
        self.data = np.zeros((n_positions, len(self.v)))  # the signal as shown (positions × sweep ascending)
        self.map_data = np.zeros((len(self.v), n_positions))  # the map as shown, first row on top
        self.history: list[str | dict] = []  # image processing of the map (Smooth, Flatten, Equalize), in order
        self._undo_kinds: list[str] = []  # "map" / "curve": the order of the processing steps (Undo)
        self.swapped = self.default_swapped  # the axes of the map swapped (Rotate ±90°): the sweep along X
        self.label, self.unit = "", ""
        self._waterfall_dirty = True

        # ---- controls
        names = list(dict.fromkeys(c.name for c in ds.channels))
        if "Current" in names:
            names.append(NUMERICAL_DIDV)
        self.combo_channel = self._combo(names, "Signal shown in the map and the cuts")
        # Shown first: dI/dV — a lock-in output when measured, else the numerical one from the current
        preferred = didv_channel_names(ds.channels) or [n for n in names if n == NUMERICAL_DIDV]
        if preferred:
            self.combo_channel.setCurrentText(preferred[0])
        self.combo_direction = self._combo(list(DIRECTIONS), "Sweep direction (Average = mean of both)")
        self.current_name = current_channel_name(ds.channels)  # for (dI/dV) ÷ (I/V)
        self.norm = Normalisation(self, self.current_name is not None, self.v, (ds.sweep.name, ds.sweep.unit))
        self.combo_norm = self.norm.combo
        self.colormap_name = representation.current().palette_name()
        self.spin_avg_pos = self._spin("Spectrum cut: average the selected spectrum with ± this many neighbours")
        self.spin_avg_sweep = self._spin("Profile cut: average ± this many sweep points")
        bar = QtWidgets.QHBoxLayout()
        for label, widget in (("Channel:", self.combo_channel), ("Sweep:", self.combo_direction),
                              ("Normalise:", self.combo_norm)):
            bar.addWidget(QtWidgets.QLabel(label))
            bar.addWidget(widget)
            bar.addSpacing(6)
        # Bias auto offset correction (spectra against a voltage with their current; off at first),
        # before the lock-in calibration as in the curve tool bar
        if self._make_x_offset_check("Bias auto offset") is not None:
            bar.addWidget(self.x_offset_check)
        if self._make_lockin("curves", bias=ds.sweep.unit == "V", current=self.current_name is not None):
            bar.addWidget(self.lockin.check)  # (dI/dV spectra: their lock-in calibration, off at first)
        bar.addStretch(1)
        if ds.topography is not None:
            button = QtWidgets.QPushButton("Topography")
            button.setToolTip("Open the image the line was measured on")
            button.clicked.connect(lambda: self.open_dataset.emit(ds.topography))
            bar.addWidget(button)
        self.check_linecuts = QtWidgets.QCheckBox("Line cuts")  # (the cuts on / off: set by Line cuts, not shown)
        self.check_linecuts.setChecked(True)
        self.combo_cuts = self._combo(list(self.CUT_MODE_NAMES.values()), self.CUT_MODES_TIP)
        self.combo_cuts.setCurrentText(self.CUT_MODE_NAMES["both"])
        self.check_cursors = QtWidgets.QCheckBox("Show cursors")
        self.check_cursors.setChecked(True)
        self.check_cursors.setToolTip("Show or hide the draggable lines (and the averaging bands).\n"
                                      "Hidden cursors still select the cuts: click the map or use the arrow keys.")
        self.cut_controls = QtWidgets.QWidget()  # (off with the line cuts)
        controls = QtWidgets.QHBoxLayout(self.cut_controls)
        controls.setContentsMargins(0, 0, 0, 0)
        controls.addWidget(QtWidgets.QLabel("Spectrum cut: average ±"))
        controls.addWidget(self.spin_avg_pos)
        controls.addWidget(QtWidgets.QLabel("spectra"))
        controls.addSpacing(16)
        controls.addWidget(QtWidgets.QLabel("Profile cut: average ±"))
        controls.addWidget(self.spin_avg_sweep)
        controls.addWidget(QtWidgets.QLabel("points"))
        bar2 = QtWidgets.QHBoxLayout()
        bar2.addWidget(self.cut_controls)
        bar2.addSpacing(16)
        bar2.addWidget(QtWidgets.QLabel("Line cuts:"))
        bar2.addWidget(self.combo_cuts)
        bar2.addWidget(self.check_linecuts)
        self.check_linecuts.hide()
        bar2.addSpacing(8)
        bar2.addWidget(self.check_cursors)
        bar2.addStretch(1)

        # ---- map with cursors
        self.map = ImagePlot()
        self.map.robust = True  # a single spike must not hide the map
        self.map.set_scale_bar(new_scale_bar())  # (as on images: in the unit of its X axis)
        self.reversed_colours = reverse
        self.map.set_colormap(self.colormap_name, reverse)
        self.band_pos: pg.LinearRegionItem | None = None  # the averaging bands (made by _orient_cursors)
        self.band_sweep: pg.LinearRegionItem | None = None
        self.cursor_pos = CutLine(angle=90, movable=True, pen=POSITION_PEN, hoverPen=HOVER_PEN)
        self.cursor_sweep = CutLine(angle=0, movable=True, pen=SWEEP_PEN, hoverPen=HOVER_PEN)
        for item in (self.cursor_pos, self.cursor_sweep):
            item.setZValue(10)  # (above the bands)
            self.map.plot.addItem(item)
        self._orient_cursors()

        # ---- cuts
        self.spectrum = self._plot()
        self.spectrum_curve = self.spectrum.plot(pen=pg.mkPen((0, 120, 200), width=1.5), connect="finite")
        self.spectrum_marker = pg.InfiniteLine(angle=90, movable=True, pen=SWEEP_PEN, hoverPen=HOVER_PEN)
        self.spectrum.addItem(self.spectrum_marker)
        self.profile = self._plot()
        self.profile.zero_marker_x = False  # x = distance along the line: 0 is its first point
        self.profile_curve = self.profile.plot(pen=pg.mkPen((200, 40, 40), width=1.5), connect="finite",
                                               symbol="o", symbolSize=4, symbolBrush=(200, 40, 40))
        self.profile_marker = pg.InfiniteLine(angle=90, movable=True, pen=POSITION_PEN, hoverPen=HOVER_PEN)
        self.profile.addItem(self.profile_marker)
        # (the look of the window's own cuts, back from Multiple line cuts)
        self._single_look = {kind: (pg.mkPen(curve.opts["pen"]), curve.opts.get("symbolPen"), curve.opts.get("symbolBrush"))
                             for kind, curve in (("pos", self.spectrum_curve), ("sweep", self.profile_curve))}
        # The cursors cannot be dragged out of the measured positions / sweep values.
        for line in (self.cursor_pos, self.profile_marker):
            line.setBounds((float(self.r[0]), float(self.r[-1])))
        self._set_sweep()

        # Create window in the map's corner, beside its "A" button (user's wish): the map shown in an image window
        add_map_create_window_button(self.map, lambda: self.open_map_window(),
                                     "The map as shown in an image window of its own: its processing, colours, "
                                     "contrast and zoom")
        self.cuts = QtWidgets.QSplitter(QtCore.Qt.Orientation.Vertical)  # (the profile on top: axes swapped)
        for plot, title in ((self.spectrum, "Spectrum cut"), (self.profile, "Profile cut")):
            # Create window in the graph's corner, beside its grid lines button; a gate window's graph under a row of
            # its own tools too
            add_create_window_button(plot, lambda plot=plot: self.create_curve_window(plot))
            self.cuts.addWidget(cut_box(plot, title) if self.cut_headers else plot)
        self._arrange_cuts()
        split = QtWidgets.QSplitter()
        split.addWidget(self.map)
        split.addWidget(self.cuts)
        split.setSizes(list(self.split_sizes))
        layout = QtWidgets.QVBoxLayout(self.view)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(bar)
        layout.addLayout(bar2)
        layout.addWidget(split, 1)
        self._show_x_offset_option()
        self._build_waterfall()
        self.norm.attach(self.spectrum, self.waterfall)  # the graphs against the sweep
        # The window as narrow as wanted (user's wish): the rows of controls (the waterfall's too) wrap onto more lines
        # when it is narrower than them (a subclass adds its own controls to self.controls); the read-out line is cut
        # rather than keep the window wide
        self.controls = flow_rows(self.view.layout(), rows=2)
        flow_rows(self.waterfall_tab.layout(), rows=1)
        self.readout.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)

        # ---- connections
        for combo in (self.combo_channel, self.combo_direction):
            combo.currentIndexChanged.connect(self._update_data)
        self.norm.changed.connect(self._update_data)
        self.spin_avg_pos.valueChanged.connect(self._update_cuts)
        self.spin_avg_sweep.valueChanged.connect(self._update_cuts)
        self.check_linecuts.toggled.connect(self.set_linecuts)
        self.combo_cuts.currentIndexChanged.connect(lambda index: self.set_cut_mode(list(self.CUT_MODE_NAMES)[index]))
        self.check_cursors.toggled.connect(self.set_cursors_visible)
        self.map.right_clicked.connect(self._on_map_right_clicked)  # (Multiple line cuts: one more cut there)
        self.cursor_pos.sigClicked.connect(lambda _line, ev: self._cut_clicked("pos", None, ev))
        self.cursor_sweep.sigClicked.connect(lambda _line, ev: self._cut_clicked("sweep", None, ev))
        self.cursor_pos.sigPositionChanged.connect(lambda line: self._on_line(line, "pos"))
        self.profile_marker.sigPositionChanged.connect(lambda line: self._on_line(line, "pos"))
        self.cursor_sweep.sigPositionChanged.connect(lambda line: self._on_line(line, "sweep"))
        self.spectrum_marker.sigPositionChanged.connect(lambda line: self._on_line(line, "sweep"))
        self.map.clicked.connect(self._on_map_clicked)
        self.map.hovered.connect(self._on_hover)
        self.register_plots(self.map, self.spectrum, self.profile, self.waterfall)
        self.tabs.currentChanged.connect(lambda _: self._update_waterfall())
        # Arrow keys move the cursors along the map's axes when the map or a cut has the focus (click on it first).
        for widget in (self.map, self.spectrum, self.profile):
            add_arrow_keys(widget, self._arrow)
        self._update_data()

    # ------------------------------------------------------------- copying
    def data_text(self, plot, digits: int = 6, header: bool = True) -> tuple[str, str]:
        """Map: matrix as displayed (top row = highest value of the Y axis); cuts (as shown; several: a column each,
        after its place) and waterfall: columns."""
        sweep = self.dataset.sweep
        for kind, cut, curve, quantity in (("pos", self.spectrum, self.spectrum_curve, (sweep.name, sweep.unit)),
                                           ("sweep", self.profile, self.profile_curve, (self.r_name, self.r_unit))):
            if plot is cut:
                x, values = curve.getData()
                if x is None:  # (a kind not chosen: its graph empty)
                    x, values = np.zeros(0), np.zeros(0)
                label, unit = self._cut_labels[kind]
                extras = self._extras_in(kind)
                if not extras:
                    return curve_data([(*quantity, x), (label, unit, values)], self._cut_description(kind, 1),
                                      digits, header)
                columns = [(*quantity, x)] + [(f"{label} at {item.name()}", unit, item.getData()[1])
                                               for item in (curve, *(extra.curve for extra in extras))]
                return curve_data(columns, self._cut_description(kind, len(columns) - 1), digits, header)
        if plot is self.waterfall:
            columns = [(sweep.name, sweep.unit, self.v)]
            columns += [(f"{self.label} #{k + 1}", self.unit, self.data[k]) for k in range(len(self.r))]
            return curve_data(columns, f"{len(self.r)} spectra (without offset)", digits, header)
        text, unit = matrix_text(self.map.data, self.unit, digits)
        rows, cols = self.map.data.shape
        (_, x_name, _), (_, y_name, _) = self.map_axes()
        return text, (f"{rows}×{cols} map of {self.label} in {unit} "
                      f"(rows: {y_name} from high to low, columns: {x_name.lower()})")

    # -------------------------------------------------------------- saving
    def export_details(self, plot) -> dict[str, str]:
        details = super().export_details(plot)
        details["Channel"] = self.label
        return details

    def _signal_steps(self) -> list[str]:
        """The processing of the signal (before the processing of the map): first the bias corrected (on the bias as
        recorded)."""
        shown = self.combo_channel.currentText()
        steps = [self.x_offset_text()] if self.x_offset() else []
        steps += [text for text in (self.lockin_text(shown),) if text]
        if self._is_average():
            steps.append("average of the forward and backward sweeps")
        if shown == NUMERICAL_DIDV:
            steps.append("numerical dI/dV from the current")
        steps += [curve_step_text(step) for step in self.curve_steps]
        if self.normalisation() != "none":
            steps.append(self.norm.text())
        return steps

    def processing_steps(self) -> list[str]:
        """The processing of the signal, then the map's — its derivatives named by the quantity they are taken
        along."""
        steps = []
        for step in self.history:
            axis = self._derivative_axis(step)
            if axis is None:
                steps.append(f"map {image_step_text(step)}")
            elif step in ("derivative", CONVENTIONAL_Y):
                steps.append(f"map derivative along {axis[1].lower()}")
            else:
                text = derivative_advanced_text(step).replace(f"along {step.get('direction', 'x')}",
                                                              f"along {axis[1].lower()}", 1)
                steps.append(f"map {text}")
        return self._signal_steps() + steps

    def display_notes(self) -> list[str]:
        notes = super().display_notes()
        if self.swapped:
            notes.append(f"axes swapped ({self.dataset.sweep.name} along X)")
        return notes

    def _channel_notes(self) -> str:
        """The processing noted on the channel shown (a line made by another window: a zoom, a processed signal
        saved...)."""
        shown = self.combo_channel.currentText()
        name = "Current" if shown == NUMERICAL_DIDV else shown
        channel = next((c for c in self.dataset.channels if c.name == name), None)
        return str(channel.meta.get("Processing", "")) if channel is not None else ""

    def earlier_processing(self) -> str:
        """The processing the data had before this window: in a .wsxm session, and that of the channel shown."""
        return " → ".join(t for t in (super().earlier_processing(), self._channel_notes()) if t)

    def processed_dataset(self):
        """The file's channels plus, when processing is selected, the displayed signal (with the processing of the
        map) as a new first channel (shown when the file is opened again).  With Bias auto offset correction: every
        channel against the corrected bias (the line's sweep less the offset)."""
        dataset, state = super().processed_dataset()
        dataset, state = self._with_corrected_sweep(dataset, state)
        steps = self.processing_steps()
        if len(steps) <= (1 if self.x_offset() else 0):  # (none, or the bias corrected only: the channels as they are)
            return dataset, state
        shown = self.combo_channel.currentText()
        base = "dI/dV numerical" if shown == NUMERICAL_DIDV else shown
        base = curve_steps_name(base + (" (fwd/bwd average)" if self._is_average() else ""), self.curve_steps,
                                self.dataset.sweep.name)
        name = normalised_name(base, self.normalisation()) + (" (map processed)" if self.history else "")
        if any(c.name == name for c in dataset.channels):  # (e.g. only calibrated: another name than the file's)
            name += " (processed)"
        values = np.empty_like(self.data)
        values[:, self.order] = self.data  # back to the sweep order of the file
        channel = Channel(name=name, unit=self.unit, data=values[np.newaxis],
                          meta={"Processing": " → ".join(t for t in (self._channel_notes(), *steps) if t)})
        state.update(channel=name, normalisation=0, direction=DIRECTIONS[0], curve_steps=[], map_processing=[])
        state.pop("lockin", None)  # (the signal shown: already in siemens)
        return dataclasses.replace(dataset, channels=[channel, *dataset.channels]), state

    def _is_average(self) -> bool:
        shown = self.combo_channel.currentText()
        name = "Current" if shown == NUMERICAL_DIDV else shown
        return self._has_both_directions(name) and self.combo_direction.currentText() == "Average"

    # ---------------------------------------------------- display settings
    def view_state(self) -> dict:
        state = super().view_state()
        state.update(channel=self.combo_channel.currentText(), direction=self.combo_direction.currentText(),
                     **self.norm.state(), colormap=self.colormap_name,
                     palette=colormap_state(self.colormap_name), reverse=self.reversed_colours,
                     average_spectra=self.spin_avg_pos.value(), average_points=self.spin_avg_sweep.value(),
                     position=self.i_pos, sweep_index=self.i_sweep, cursors=self.check_cursors.isChecked(),
                     linecuts=self.check_linecuts.isChecked(), cut_mode=self.cut_mode,
                     multiple_cuts={kind: [extra.index for extra in extras] for kind, extras in self.extra_cuts.items()},
                     curve_steps=[dict(s) for s in self.curve_steps],
                     map_processing=[dict(s) if isinstance(s, dict) else s for s in self.history],
                     swapped=self.swapped,
                     waterfall_offset=self.spin_offset.value(), waterfall_every=self.spin_every.value(),
                     map=self.map.view_state(), spectrum_range=self._plot_range(self.spectrum),
                     profile_range=self._plot_range(self.profile))
        return state

    def apply_view_state(self, state: dict) -> None:
        self._apply_lockin_state(state)
        if self.x_offset_check is not None:  # (the bias corrected or not, before the signal is shown again)
            self._apply_x_offset_state(state)
            self._set_sweep()
        for combo, key in ((self.combo_channel, "channel"), (self.combo_direction, "direction")):
            if state.get(key):
                combo.setCurrentText(state[key])
        self.curve_steps = [dict(step) for step in state.get("curve_steps", [])]
        # The orientation first: the processing of the map applies to the map as shown.
        self.history = [dict(step) if isinstance(step, dict) else step for step in state.get("map_processing", [])
                        if is_image_step(step)]
        self._undo_kinds = []
        self.set_swapped(bool(state.get("swapped", False)), update=False)
        self.norm.apply_state(state)  # shows the signal again (with the curve processing and the map's)
        self.spin_avg_pos.setValue(state.get("average_spectra", 0))
        self.spin_avg_sweep.setValue(state.get("average_points", 0))
        self.spin_offset.setValue(state.get("waterfall_offset", self.spin_offset.value()))
        self.spin_every.setValue(state.get("waterfall_every", 1))
        self.select(state.get("position", self.i_pos), state.get("sweep_index", self.i_sweep))
        self.set_cursors_visible(bool(state.get("cursors", True)))
        self._set_extras(state.get("multiple_cuts"))  # (before the mode: no cut added at first then)
        self.set_cut_mode(state.get("cut_mode", "both" if state.get("linecuts", True) else "off"))
        self.set_colormap(restore_colormap(state.get("colormap", self.colormap_name), state.get("palette")))
        self.set_colours_reversed(bool(state.get("reverse", False)))
        self.map.apply_view_state(state.get("map", {}))
        self._set_plot_range(self.spectrum, state.get("spectrum_range"))
        self._set_plot_range(self.profile, state.get("profile_range"))
        super().apply_view_state(state)

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _spin(tooltip: str) -> QtWidgets.QSpinBox:
        spin = QtWidgets.QSpinBox()
        spin.setRange(0, 500)
        spin.setToolTip(tooltip)
        return spin

    @staticmethod
    def _plot() -> pg.PlotWidget:
        plot = pg.PlotWidget(background="w")  # no grid at first (grid button in the graph)
        style_plot(plot)
        add_grid_button(plot)
        return plot

    def _channel(self, name: str, direction: str):
        """The channel ``name`` measured in ``direction`` ("forward"/"backward"), else None."""
        return next((c for c in self.dataset.channels if c.name == name and c.direction == direction), None)

    def _has_both_directions(self, name: str) -> bool:
        return self._channel(name, "forward") is not None and self._channel(name, "backward") is not None

    # ------------------------------------------------------- the map's axes
    def axis_title(self, name: str) -> str:
        """The title of an axis showing the quantity ``name`` (the map's, the cuts'): the name itself (a gate window:
        "Bias voltage", "Gate voltage")."""
        return name

    def map_axes(self) -> tuple[tuple[np.ndarray, str, str], tuple[np.ndarray, str, str]]:
        """(values, name, unit) of the map's X and Y axes: the position along the line and the sweep (each
        ascending), or the other way round when the axes are swapped."""
        sweep = self.dataset.sweep
        position, values = (self.r, self.r_name, self.r_unit), (self.v, sweep.name, sweep.unit)
        return (values, position) if self.swapped else (position, values)

    def _shown(self, data: np.ndarray) -> np.ndarray:
        """A (positions × sweep ascending) array as the map shows it: first row on top."""
        return data[::-1] if self.swapped else data.T[::-1]

    def _unshown(self, image: np.ndarray) -> np.ndarray:
        """The inverse of :meth:`_shown`."""
        return image[::-1] if self.swapped else image[::-1].T

    def _indices(self, row: int, col: int) -> tuple[int, int]:
        """(position, sweep) indices of the pixel (``row``, ``col``) of the map (row 0 on top)."""
        if self.swapped:
            return len(self.r) - 1 - row, col
        return col, len(self.v) - 1 - row

    def data_point(self, row: int, col: int) -> tuple[float, float]:
        """(x, y) in the map's axis units of the data point shown at the pixel (``row``, ``col``) of the map (row 0 on
        top): its spectrum's place along the line and its sweep value (axes swapped: the other way round) — a gate
        map of uneven gate voltages: the gate voltage of the spectrum of that row's band, not the row's own place."""
        i_pos, i_sweep = self._indices(row, col)
        position, sweep = float(self.r[i_pos]), float(self.v[i_sweep])
        return (sweep, position) if self.swapped else (position, sweep)

    def _region_indices(self, region: list[int]) -> tuple[tuple[int, int], tuple[int, int]]:
        """The spectra (first, end) and the sweep points (first, end; sweep ascending) under the pixels ``region`` =
        [row0, row1, col0, col1] of the map (row 0 on top, ends excluded)."""
        row0, row1, col0, col1 = (int(v) for v in region)
        if self.swapped:
            return (len(self.r) - row1, len(self.r) - row0), (col0, col1)
        return (col0, col1), (len(self.v) - row1, len(self.v) - row0)

    def set_swapped(self, swapped: bool, update: bool = True) -> None:
        """The axes of the map swapped: the sweep along X and the position along Y (both increasing to the right
        and upwards) — the cursors turn with them and the cuts swap places (the profile on top).  The processing
        of the map (:attr:`history`) applies to the map as shown."""
        self.swapped = bool(swapped)
        self._orient_cursors()
        self._arrange_cuts()
        if update:
            self._update_data()

    def _arrange_cuts(self) -> None:
        """The graphs of the cuts in their places: the cut along the map's Y axis on top."""
        plot = self.profile if self.swapped else self.spectrum
        self.cuts.insertWidget(0, getattr(plot, "cut_box", plot))  # (with its row of tools, if it has one)

    def _orient_cursors(self) -> None:
        """The cursors and averaging bands of the map across its axes: the position's across X (axes swapped:
        across Y), the sweep's across Y (X)."""
        for band in (self.band_pos, self.band_sweep):
            if band is not None:
                self.map.plot.removeItem(band)
        across_x, across_y = "vertical", "horizontal"  # (the orientation of the band's lines)
        self.band_pos = pg.LinearRegionItem(orientation=across_y if self.swapped else across_x, movable=False,
                                            brush=POSITION_BRUSH, pen=pg.mkPen(None))
        self.band_sweep = pg.LinearRegionItem(orientation=across_x if self.swapped else across_y, movable=False,
                                              brush=SWEEP_BRUSH, pen=pg.mkPen(None))
        for band in (self.band_pos, self.band_sweep):
            band.setZValue(5)
            self.map.plot.addItem(band)
        self.cursor_pos.setAngle(0 if self.swapped else 90)
        self.cursor_sweep.setAngle(90 if self.swapped else 0)
        for kind, extras in getattr(self, "extra_cuts", {}).items():  # the cuts of Multiple line cuts too
            indices = [extra.index for extra in extras]
            for extra in extras:
                self._drop_extra(kind, extra)
            extras.clear()
            for index in indices:
                self._add_extra(kind, index)

    def frame(self) -> tuple[QtCore.QRectF, str]:
        """Where the map is drawn (axis units) and the units of its axes (Zoom)."""
        (_, _, x_unit), (_, _, y_unit) = self.map_axes()
        return QtCore.QRectF(*self.map.extent), f"{x_unit}|{y_unit}"

    # ---------------------------------------------------------------- data
    def normalisation(self) -> str:
        """Key of the normalisation applied (see :data:`NORMALISATIONS`)."""
        return self.norm.key()

    def _measured(self, name: str) -> tuple[np.ndarray, str]:
        """A channel as measured — in siemens when it is the signal of the lock-in calibration —, (positions × sweep
        ascending), in the selected sweep direction."""
        if self._has_both_directions(name):
            direction = self.combo_direction.currentText().lower()
            if direction == "average":
                pair = [self._channel(name, d).data[0][:, self.order] for d in ("forward", "backward")]
                return self.calibrated(name, nanmean(np.stack(pair), axis=0), self._channel(name, "forward").unit)
            channel = self._channel(name, direction)
        else:  # one direction only (e.g. .3ds lines)
            channel = next(c for c in self.dataset.channels if c.name == name)
        return self.calibrated(name, channel.data[0][:, self.order], channel.unit)

    def signal(self) -> tuple[np.ndarray, str, str]:
        """The signal as a (positions × sweep) array (sweep ascending), its name and unit — before the processing
        of the map."""
        shown = self.combo_channel.currentText()
        name = "Current" if shown == NUMERICAL_DIDV else shown
        data, unit = self._measured(name)
        label = shown
        if shown == NUMERICAL_DIDV:
            data = derivative(data, self.v, axis=1)
            sweep_unit = self.dataset.sweep.unit
            unit = "S" if (unit, sweep_unit) == ("A", "V") else f"{unit}/{sweep_unit}"
            label = "dI/dV"
        if self.curve_steps:  # Curve tool bar ▸ Derivative...
            data, unit = apply_curve_steps(data, self.v, self.curve_steps, unit, self.dataset.sweep.unit)
            label = curve_steps_name(label, self.curve_steps, self.dataset.sweep.name)
        data, label, unit = self._after_curve_steps(data, label, unit)
        method = self.normalisation()
        if method != "none":
            current = None
            if method in NEEDS_CURRENT and self.current_name is not None:
                current = self._measured(self.current_name)[0]  # same sweep direction as the signal
            is_current = shown == self.current_name and not self.curve_steps  # derived: already dI/dV
            data, unit = normalise(data, self.v, method, current, signal_is_current=is_current,
                                   unit=unit, x_unit=self.dataset.sweep.unit, at=self.norm.point)
            label = normalised_name(label, method)
        return data, label, unit

    def _lockin_data(self, signal: str) -> dict:
        """The average spectrum of the signal along the line (each direction) with the current's of the same
        direction — against the bias only."""
        ds: GridData = self.dataset
        if ds.sweep.unit != "V":
            return {}
        currents = [c for c in ds.channels if c.name == self.current_name]
        curves = []
        for channel in ds.channels:
            if channel.name == signal:
                current = next((c for c in currents if c.direction == channel.direction),
                               currents[0] if currents else None)
                curves.append((ds.sweep.values, mean_spectra(channel.data),
                               mean_spectra(current.data) if current is not None else None))
        return {"curves": curves}

    def _lockin_changed(self) -> None:
        self._update_data()

    # ------------------------------------------- Bias auto offset correction (SweepOffset)
    def bias_plots(self) -> list[pg.PlotWidget]:
        """The spectrum cut(s) and the waterfall: against the bias."""
        return [self.spectrum, self.waterfall]

    def _set_sweep(self) -> None:
        """The sweep as shown (:attr:`v`): as recorded, less the bias offset while Bias auto offset correction is
        on; the sweep cursors kept within it (the window's own, those of Multiple line cuts), the normalisation on it.
        The cuts stay on their sweep points."""
        self.v = self.v_measured - self.x_offset()
        finite = self.v[np.isfinite(self.v)]
        if finite.size:
            bounds = (float(finite.min()), float(finite.max()))
            for line in (self.cursor_sweep, self.spectrum_marker, *(extra.line for extra in self.extra_cuts["sweep"])):
                line.blockSignals(True)  # (placed again on their sweep points when the cuts are drawn)
                line.setBounds(bounds)
                line.blockSignals(False)
        self.norm.sweep = np.sort(finite)

    def _x_offset_changed(self, *_args) -> None:
        """On or off: the map, the cuts and the waterfall against the bias as corrected (or as recorded), the graphs
        against the bias shown whole."""
        self._set_sweep()
        self._update_data()
        for plot in self.bias_plots():
            self._show_whole_x(plot)

    def _after_curve_steps(self, data: np.ndarray, label: str, unit: str) -> tuple[np.ndarray, str, str]:
        """More processing of the signal (positions × sweep, in the file's order of the positions) after the curve
        processing, before the normalisation (subclasses: the gate window's derivatives)."""
        return data, label, unit

    def displayed_spectra(self) -> tuple[np.ndarray, str, str]:
        """Every spectrum of the line as displayed (Average spectrum): (spectra × sweep ascending, name, unit)."""
        return self.data, self.label, self.unit

    def _curve_steps_changed(self) -> None:
        self._update_data()

    def _derivative_axis(self, step) -> tuple[np.ndarray, str, str] | None:
        """(values, name, unit) of the map's axis a step of its processing derives along (Image tool bar ▸
        Derivative: X; Derivative advanced: X or Y); None for any other step."""
        kind = image_step_name(step)
        if kind not in ("derivative", DERIVATIVE_ADVANCED):
            return None
        along_y = isinstance(step, dict) and step.get("direction", "x") == "y"
        return self.map_axes()[1 if along_y else 0]

    def _process_map(self, shown: np.ndarray, label: str, unit: str) -> tuple[np.ndarray, str, str]:
        """The map as shown (first row on top) with its image processing (:attr:`history`), and the name and unit of
        its values: its derivatives in the units of the axis they are taken along, e.g. d(dI/dV)/d(Bias) in S/V or
        d(dI/dV)/d(Distance) in S/m — not per pixel (the change per pixel ÷ the step of the axis: sweep points,
        spectra, rows of gate)."""
        if not any(self._derivative_axis(step) is not None for step in self.history):
            return (apply_history(shown, self.history) if self.history else shown), label, unit
        z = shown
        for step in self.history:
            z = apply_history(z, [step])
            axis = self._derivative_axis(step)
            if axis is None:
                continue
            values, name, axis_unit = axis
            values = np.asarray(values, dtype=float)
            values = values[np.isfinite(values)]
            pitch = (values[-1] - values[0]) / (len(values) - 1) if len(values) > 1 else 0.0
            if pitch > 0:
                z = z / pitch
                label, unit = f"d({label})/d({name})", derivative_unit(unit, axis_unit)
            else:  # (one point along it: a change per pixel)
                label = f"d({label})/d({name}) (per pixel)"
        return z, label, unit

    def _update_data(self) -> None:
        name = self.combo_channel.currentText()
        name = "Current" if name == NUMERICAL_DIDV else name
        self.combo_direction.setEnabled(self._has_both_directions(name))
        signal, label, unit = self.signal()
        self.map_data, self.label, self.unit = self._process_map(self._shown(signal), label, unit)
        self.data = self._unshown(self.map_data)  # the cuts and the waterfall: the map as processed
        (x, x_name, x_unit), (y, y_name, y_unit) = self.map_axes()
        x0, width = pixel_span(x)
        y0, height = pixel_span(y)
        # Every data point a square on screen: the map's proportions are its numbers of points (80 spectra of 400
        # points: 1 wide, 5 high); Redimension gives it others.
        point_x, point_y = width / len(x), height / len(y)
        square = self.square_points and all(math.isfinite(v) and v > 0 for v in (point_x, point_y))
        self.map.set_aspect_locked(square, point_y / point_x if square else 1.0)
        self.map.set_image(self.map_data, (x0, y0, width, height))
        # Axis ends: the first/last position and sweep value (pixel centres), not the pixel edges.
        finite_x, finite_y = x[np.isfinite(x)], y[np.isfinite(y)]
        if finite_x.size and finite_y.size:
            self.map.set_axis_ranges((finite_x.min(), finite_x.max()), (finite_y.min(), finite_y.max()))
        sweep = self.dataset.sweep
        title = self.axis_title
        self.map.set_labels((title(x_name), x_unit), (title(y_name), y_unit), (self.label, self.unit))
        set_axis_label(self.spectrum.getAxis("bottom"), title(sweep.name), sweep.unit)
        set_axis_label(self.spectrum.getAxis("left"), self.label, self.unit)
        set_axis_label(self.profile.getAxis("bottom"), title(self.r_name), self.r_unit)
        set_axis_label(self.profile.getAxis("left"), self.label, self.unit)
        self._waterfall_dirty = True
        self.select(self.i_pos, self.i_sweep)
        self._update_waterfall()
        self.update_processing_label()
        self.displayed_changed.emit()  # (the profiles drawn on the map follow)

    # ------------------------------------------------- profiles (Image tool bar ▸ Profile)
    def own_axes(self) -> list[Axis]:
        """The place along the line and the sweep (axes swapped: the other way round)."""
        return [Axis(name=name, unit=unit, values=np.asarray(values, dtype=float))
                for values, name, unit in self.map_axes()]

    def profile_signal(self) -> tuple[str, str]:
        shown = self.combo_channel.currentText()
        name = "Current" if shown == NUMERICAL_DIDV else shown
        direction = self.combo_direction.currentText().lower() if self._has_both_directions(name) else ""
        return (f"{self.label} ({direction})" if direction else self.label), direction

    # ------------------------------------------- image processing of the map
    def processed_data(self) -> np.ndarray:
        """The map as shown (first row on top) with its processing (as an image window's: Flatten, Equalize...)."""
        return self.map_data

    def displayed_quantity(self) -> tuple[str, str]:
        return self.label, self.unit

    @staticmethod
    def z_offset(index: int | None = None) -> float:
        return 0.0  # (absolute values)

    @staticmethod
    def relative_z(index: int | None = None) -> bool:
        return False

    def apply_step(self, step: str | dict) -> None:
        """One more image processing step on the map as shown (Smooth, Flatten, Equalize, Derivative, Nonlinear
        filters...); the cuts and the waterfall follow.  Raises ValueError (and keeps the previous steps) for an
        impossible one."""
        if not is_image_step(step):
            raise ValueError(f"Unknown processing step {step!r}")
        previous = list(self.history)
        try:
            self.set_history([*previous, dict(step) if isinstance(step, dict) else step])
        except ValueError:
            self.set_history(previous)
            raise
        self._undo_kinds.append("map")

    def set_history(self, steps: list) -> None:
        self.history = [dict(step) if isinstance(step, dict) else step for step in steps if is_image_step(step)]
        self._update_data()

    def apply_curve_step(self, step: dict) -> None:
        super().apply_curve_step(step)
        self._undo_kinds.append("curve")

    def undo_last(self) -> bool:
        """Undo the last processing step, of the map or of the spectra (in the order applied); False: none."""
        kind = self._undo_kinds.pop() if self._undo_kinds else ("map" if self.history else "curve")
        if kind == "map" and self.history:
            self.set_history(self.history[:-1])
            return True
        if self.curve_steps:
            self.undo_curve_step()
            return True
        return False

    def map_dataset(self) -> tuple[ImageData, dict]:
        """The map as shown (the signal with the processing of the map) as an image with its own axes (X: the
        position along the line or, axes swapped, the sweep), and its window's display (the colours)."""
        ds: GridData = self.dataset
        (x, x_name, x_unit), (y, y_name, y_unit) = self.map_axes()
        meta = {"Map of": ds.name}
        processing = " → ".join(t for t in (self.earlier_processing(), self.processing_text()) if t)
        if processing:
            meta["Processing"] = processing
        channel = Channel(name=self.label, unit=self.unit, data=np.array(self.map_data, dtype=float), meta=meta)
        image = ImageData(name=f"{ds.name} ({self.label} map)", source_path=ds.source_path,
                          source_format=ds.source_format, channels=[channel], metadata=ds.metadata,
                          info={**ds.info, "Map of": ds.name}, x_size=0.0, y_size=0.0, xy_unit=ds.xy_unit,
                          axes=[Axis(name=x_name, unit=x_unit, values=np.array(x, dtype=float)),
                                Axis(name=y_name, unit=y_unit, values=np.array(y, dtype=float))])
        state = {"channel": 0, "colormap": self.colormap_name, "palette": colormap_state(self.colormap_name),
                 "processing": [], "reverse": self.reversed_colours}
        return image, state

    def map_image(self) -> tuple[ImageData, dict]:
        """The map as shown, as an image (Create window, in the map's corner beside its "A" button): :meth:`map_dataset`
        — its processing applied, its axes titled as here (a gate map: "Bias voltage", "Gate voltage") — and its
        window's display: the colours, the contrast (and the colour scale without spikes, as here:
        :data:`ROBUST_INFO`), the zoom, the drawn settings; a map filling its room here (not :attr:`square_points`: a
        gate map, a QPI cut) fills its window there too (:data:`FREE_ASPECT_INFO`)."""
        image, state = self.map_dataset()
        axes = [dataclasses.replace(axis, name=self.axis_title(axis.name)) for axis in image.axes]
        info = {**image.info, ROBUST_INFO: ROBUST_TEXT,
                **({} if self.square_points else {FREE_ASPECT_INFO: FREE_ASPECT_TEXT})}
        return dataclasses.replace(image, axes=axes, info=info), {**state, "map": self.map.view_state()}

    def open_map_window(self) -> ImageData:
        """Create window of the map: the map as shown in an image window of its own (:meth:`map_image`)."""
        image, state = self.map_image()
        self.open_with_state.emit(image, state)
        return image

    # ------------------------------------- new windows made of this line
    def _derived(self, note: str) -> tuple[GridData, dict]:
        """This line as displayed, for a new window made of it (Zoom, Redimension, Recalibrate, Rotate): the file's
        channels — the signal shown first, with its processing, when processed (:meth:`processed_dataset`) — with
        the sweep ascending and the place of each spectrum along the line (``line_axis``), ``note`` added to the
        processing of every channel; and the display of the new window (the same signal, colours and axes)."""
        processed, state = self.processed_dataset()
        channels = []
        for c in processed.channels:
            meta = dict(c.meta)
            if note:
                meta["Processing"] = " → ".join(t for t in (meta.get("Processing", ""), note) if t)
            channels.append(dataclasses.replace(c, data=np.asarray(c.data, dtype=float)[..., self.order], meta=meta))
        line = dataclasses.replace(processed, channels=channels,
                                   sweep=dataclasses.replace(processed.sweep, values=np.array(self.v, dtype=float)),
                                   line_axis=Axis(name=self.r_name, unit=self.r_unit,
                                                  values=np.array(self.r, dtype=float)))
        return line, {key: state[key] for key in DERIVED_STATE if key in state}

    def zoomed(self, region: list[int]) -> tuple[GridData, dict]:
        """Zoom: the spectra and sweep points under the pixels ``region`` = [row0, row1, col0, col1] of the map (row
        0 on top, ends excluded) as a new line "… (zoom)", as displayed (its processing applied), and its window's
        display.  The place along the line and the sweep keep their values."""
        (s0, s1), (p0, p1) = self._region_indices(region)
        sweep = self.dataset.sweep
        note = (f"zoom {s1 - s0} spectra × {p1 - p0} points ({self.r_name} "
                f"{format_quantity(self.r[s0], self.r_unit, 4)} … {format_quantity(self.r[s1 - 1], self.r_unit, 4)}, "
                f"{sweep.name} {format_quantity(self.v[p0], sweep.unit, 4)} … "
                f"{format_quantity(self.v[p1 - 1], sweep.unit, 4)})")
        line, state = self._derived(note)
        return crop_line(line, (s0, s1), (p0, p1)), state

    def redimensioned(self, rows: int, cols: int) -> tuple[GridData, dict]:
        """Redimension: the map on ``rows`` × ``cols`` pixels as shown (axes swapped: rows of spectra), i.e. a new
        line "… (redimension)" of other numbers of spectra and sweep points over the same ranges."""
        spectra, points = (rows, cols) if self.swapped else (cols, rows)
        note = f"redimension {len(self.r)} spectra × {len(self.v)} points → {spectra} × {points}"
        line, state = self._derived(note)
        return redimension_line(line, spectra, points), state

    def recalibrated(self, x_cal, y_cal, z_cal) -> tuple[GridData, dict]:
        """Recalibrate (``*_cal``: :class:`~.curve_tools.AxisRecalibration` of the map's X, Y and Z): new values =
        value × factor + offset (other units possible) of the place along the line, of the sweep and of the signal
        shown, as a new line "… (recalibrated)".  A negative factor of the place along the line takes the spectra
        in the other order (its values increase along the line)."""
        position_cal, sweep_cal = (y_cal, x_cal) if self.swapped else (x_cal, y_cal)
        notes = [f"{axis} {cal.text()}" for axis, cal in (("X", x_cal), ("Y", y_cal)) if not cal.is_identity()]
        notes += [z_cal.note("Z")] if z_cal.note("Z") else []  # (Z in another unit: the colour bar's numbers in it)
        line, state = self._derived("recalibrated: " + "; ".join(notes) if notes else "recalibrated (no change)")
        changes: dict = {"name": f"{self.dataset.name} (recalibrated)"}
        channels = line.channels
        if not position_cal.is_identity():
            values, unit = position_cal.apply(line.line_axis.values)
            name = "Distance" if self.r_name == "Spectrum" and parse_unit(unit)[1] == "m" else self.r_name
            if len(values) > 1 and values[-1] < values[0]:  # the spectra in the other order
                values = values[::-1]
                channels = [dataclasses.replace(c, data=np.array(c.data[:, ::-1])) for c in channels]
                if line.positions is not None:
                    changes["positions"] = np.array(line.positions[:, ::-1])
                changes["parameters"] = [dataclasses.replace(p, data=np.array(p.data[:, ::-1]))
                                         if np.ndim(p.data) >= 2 and np.shape(p.data)[:2] == (1, len(values)) else p
                                         for p in line.parameters]
            changes["line_axis"] = Axis(name=name, unit=unit, values=values)
        if not sweep_cal.is_identity():
            values, unit = sweep_cal.apply(line.sweep.values)
            changes["sweep"] = Axis(name=line.sweep.name, unit=unit, values=values)  # (shown ascending again)
        if not z_cal.is_identity():  # the signal shown
            shown = state.get("channel")
            channels = [dataclasses.replace(c, **dict(zip(("data", "unit"), z_cal.apply(c.data))))
                        if c.name == shown else c for c in channels]
        return dataclasses.replace(line, channels=channels, **changes), state

    def turned(self, degrees: float = 90.0) -> tuple[GridData, dict]:
        """Rotate ±90° (a line map turns by a quarter turn only): this line with the axes of its map swapped — the
        sweep along X and the position along Y, or back —, for a new window "… (rotated +90°)"; the cuts swap places.
        Both axes keep increasing to the right and upwards."""
        line, state = self._derived("")
        state["swapped"] = not self.swapped
        suffix = f"rotated {'+' if degrees > 0 else ''}{degrees:g}°"
        return dataclasses.replace(line, name=f"{self.dataset.name} ({suffix})"), state

    def mirrored(self, kind: str) -> tuple[GridData, dict]:
        """Horizontal mirror (left ↔ right) or vertical mirror (top ↔ bottom) of the map: this line as displayed (the
        processing of the map included) as a new line "… (horizontal mirror)" — the spectra in the other order when
        the place along the line is across the mirror (along X; axes swapped: along Y), else each spectrum's points
        in the other order —, both axes keeping their values, and its window's display (the same orientation)."""
        along = "sweep" if (kind == "horizontal") == self.swapped else "position"
        line, state = self._derived(MIRROR_NOTES[kind])
        return dataclasses.replace(mirror_line(line, along), name=f"{self.dataset.name} ({kind} mirror)"), state

    # ------------------------------------------------------------- cursors
    def set_linecuts(self, enabled: bool) -> None:
        """The line cuts on or off ("Line cuts", on in a new window).  Off: no cursors nor averaging bands on the map,
        clicks and arrow keys leave the cuts alone, and the graphs of the cuts are hidden — the map takes their room;
        on again, the cuts are where they were."""
        if self.check_linecuts.isChecked() != enabled:
            self.check_linecuts.setChecked(enabled)  # calls this method again through the signal
            return
        self.cuts.setVisible(enabled)
        self.cut_controls.setEnabled(enabled)
        self.check_cursors.setEnabled(enabled)
        # (off: hidden too, not only greyed out — the rows of controls shorter for a narrower window, user's wish)
        self.cut_controls.setVisible(enabled)
        self.check_cursors.setVisible(enabled)
        self.set_cursors_visible(self.check_cursors.isChecked())

    def linecuts(self) -> bool:
        return self.check_linecuts.isChecked()

    def _cursors_shown(self) -> bool:
        return self.linecuts() and self.check_cursors.isChecked()

    def set_cursors_visible(self, visible: bool) -> None:
        """Show or hide the draggable lines of the map and the cuts (the cuts keep their position)."""
        if self.check_cursors.isChecked() != visible:
            self.check_cursors.setChecked(visible)  # calls this method again through the signal
            return
        for line in (self.cursor_pos, self.cursor_sweep, self.spectrum_marker, self.profile_marker):
            line.setVisible(self._cursors_shown())
        self._update_cuts()  # the averaging bands

    def _on_map_clicked(self, row: int, col: int) -> None:
        if not self.linecuts():
            return
        if self.multiple():  # (the cuts move only once chosen: a click beside them chooses none, moves none)
            if self.active_line is not None:
                self.set_active_cut(None)
            return
        self.select(*self._indices(row, col))

    def select(self, i_pos: int | None = None, i_sweep: int | None = None, source=None) -> None:
        """Move the cuts to a position index and/or sweep index (``source``: the line being dragged)."""
        if i_pos is not None:
            self.i_pos = int(np.clip(i_pos, 0, len(self.r) - 1))
        if i_sweep is not None:
            self.i_sweep = int(np.clip(i_sweep, 0, len(self.v) - 1))
        for line, value in ((self.cursor_pos, self.r[self.i_pos]), (self.profile_marker, self.r[self.i_pos]),
                            (self.cursor_sweep, self.v[self.i_sweep]),
                            (self.spectrum_marker, self.v[self.i_sweep])):
            if line is not source:
                line.blockSignals(True)
                line.setValue(float(value))
                line.blockSignals(False)
        self._update_cuts()

    def _arrow(self, dx: int, dy: int) -> None:
        """An arrow key: the cursors one point along the map's X (``dx``) or Y (``dy``) axis — Multiple line cuts: the
        cut chosen only (none chosen: nothing moves)."""
        if not self.linecuts():
            return
        d_pos, d_sweep = (dy, dx) if self.swapped else (dx, dy)
        if not self.multiple():
            self.select(self.i_pos + d_pos, self.i_sweep + d_sweep)
            return
        found = self._line_cut(self.active_line)
        if found is None:
            return
        kind, extra = found
        step = d_pos if kind == "pos" else d_sweep
        if not step:
            return
        if extra is None:
            self.select(**({"i_pos": self.i_pos + step} if kind == "pos" else {"i_sweep": self.i_sweep + step}))
        else:
            extra.index = int(np.clip(extra.index + step, 0, self._count(kind) - 1))
            self._update_cuts()

    def _on_line(self, line: pg.InfiniteLine, kind: str) -> None:
        axis = self.r if kind == "pos" else self.v
        index = int(np.nanargmin(np.abs(axis - line.value())))
        if kind == "pos" and index != self.i_pos:
            self.select(i_pos=index, source=line)
        elif kind == "sweep" and index != self.i_sweep:
            self.select(i_sweep=index, source=line)

    # ------------------------------------------------------------ line cuts
    def multiple(self) -> bool:
        """Multiple line cuts: several cuts in each graph shown (:data:`MULTIPLE_MODES`)."""
        return self.cut_mode in MULTIPLE_MODES

    def _kind_shown(self, kind: str) -> bool:
        """The cut(s) of ``kind`` ("pos": at a place along the line, "sweep": at a sweep value) are chosen."""
        return self.cut_mode in (POS_SHOWN if kind == "pos" else SWEEP_SHOWN)

    def set_cut_mode(self, mode: str) -> None:
        """Line cuts (:attr:`CUT_MODE_NAMES`): "off", "pos" (the spectrum at a place), "sweep" (the profile at a sweep
        value), "both", or several cuts in each graph chosen — "multi_pos", "multi_sweep", "multi_both" (two of each
        kind at first; the cuts added are kept, though hidden, in the other modes).  Both graphs stay in every mode:
        the one of a kind not chosen is empty."""
        self.cut_mode = mode if mode in self.CUT_MODE_NAMES else "both"
        self.combo_cuts.blockSignals(True)
        self.combo_cuts.setCurrentText(self.CUT_MODE_NAMES[self.cut_mode])
        self.combo_cuts.blockSignals(False)
        self.active_line = None  # (Multiple line cuts: none chosen at first)
        if self.multiple():
            for kind in ("pos", "sweep"):
                if self._kind_shown(kind) and not self.extra_cuts[kind]:
                    self._add_extra(kind, self._second_index(kind))
        self.set_linecuts(self.cut_mode != "off")
        self._update_cuts()

    def _apply_cut_mode(self) -> None:
        """The cursors and averaging bands of the cuts chosen (Multiple: each cut's; a right click on the map adds a
        cut rather than opening its menu)."""
        pos, sweep, multiple = self._kind_shown("pos"), self._kind_shown("sweep"), self.multiple()
        shown = self._cursors_shown()
        self.cursor_pos.setVisible(shown and pos)
        # (the place of the other cut in a graph: when both are drawn; several cuts: their legend instead)
        self.profile_marker.setVisible(shown and pos and sweep and not multiple)
        self.cursor_sweep.setVisible(shown and sweep)
        self.spectrum_marker.setVisible(shown and sweep and pos and not multiple)
        self.band_pos.setVisible(shown and pos and self.spin_avg_pos.value() > 0)
        self.band_sweep.setVisible(shown and sweep and self.spin_avg_sweep.value() > 0)
        for kind, on, spin in (("pos", pos, self.spin_avg_pos), ("sweep", sweep, self.spin_avg_sweep)):
            for extra in self.extra_cuts[kind]:
                extra.line.setVisible(shown and on and multiple)
                extra.band.setVisible(shown and on and multiple and spin.value() > 0)
        # Multiple: a cut moves only once chosen (a click on its line), the others stay where they are
        lines = [self.cursor_pos, self.cursor_sweep, *(e.line for extras in self.extra_cuts.values() for e in extras)]
        if self.active_line is not None and not any(line is self.active_line for line in lines if line.isVisible()):
            self.active_line = None  # (its cut removed, or not shown any more)
        for line in lines:
            line.own_clicks = multiple
            line.setMovable(not multiple or line is self.active_line)
            line.setAcceptHoverEvents(True)  # (not chosen: still shown under the mouse, a click chooses it)
            line.setToolTip("A line cut: click it to choose it, then drag it (left or right mouse button) or move it "
                            "with the arrow keys; right-click it to remove it" if multiple else "")
        self.map.plot.vb.setMenuEnabled(not multiple)

    def _line_cut(self, line) -> tuple[str, ExtraCut | None] | None:
        """(kind, its cut of Multiple line cuts — None: the window's own) of a cut's line on the map; None: none."""
        for kind in ("pos", "sweep"):
            if line is self._cut_parts(kind)[0]:
                return kind, None
            for extra in self.extra_cuts[kind]:
                if line is extra.line:
                    return kind, extra
        return None

    def set_active_cut(self, line) -> None:
        """Multiple line cuts: the cut chosen — its line on the map (``line``; None: none) drawn solid and thicker,
        the only one the mouse drags and the arrow keys move."""
        self.active_line = line if self._line_cut(line) is not None else None
        self._update_cuts()

    def spectrum_cuts(self) -> list[tuple[int, QtGui.QColor]]:
        """The cuts at a place along the line shown with their cursors — the spectrum cut, with Multiple line cuts
        each one —: the index of the spectrum of each and the colour of its cursor on the map; none when the line cuts
        are off, without the spectrum cut, or with the cursors hidden.  Localize acquisition marks them on the line
        drawn on an image (user's wish: which spectrum was measured where)."""
        if not (self._cursors_shown() and self._kind_shown("pos")):
            return []
        if not self.multiple():
            return [(self.i_pos, QtGui.QColor(POSITION_PEN.color()))]
        return [(index, cut_colour(k)) for k, index in enumerate(self.cut_indices("pos"))]

    def cut_indices(self, kind: str) -> list[int]:
        """The places along the line (``kind`` "pos": indices of the spectra) or sweep points ("sweep") of the cuts:
        the window's own first, then the others of Multiple line cuts."""
        return [self.i_pos if kind == "pos" else self.i_sweep, *(extra.index for extra in self.extra_cuts[kind])]

    def _count(self, kind: str) -> int:
        return len(self.r) if kind == "pos" else len(self.v)

    def add_cut(self, kind: str, index: int) -> bool:
        """Multiple line cuts: one more cut of ``kind`` at ``index``; False when one is there already (one per spectrum
        / sweep point at most)."""
        index = int(np.clip(index, 0, self._count(kind) - 1))
        if index in self.cut_indices(kind):
            return False
        self._add_extra(kind, index)
        self._update_cuts()
        return True

    def remove_cut(self, kind: str, extra: ExtraCut | None = None) -> bool:
        """Multiple line cuts: a cut removed — ``extra``, or (None) the window's own one, the next one taking its place;
        the last cut of a kind stays (False)."""
        extras = self.extra_cuts[kind]
        if not extras or (extra is not None and extra not in extras):
            return False
        if self.active_line is (self._cut_parts(kind)[0] if extra is None else extra.line):
            self.active_line = None  # (the cut chosen goes)
        if extra is None:
            extra = extras[0]
            if kind == "pos":
                self.i_pos = extra.index
            else:
                self.i_sweep = extra.index
        extras.remove(extra)
        self._drop_extra(kind, extra)
        self.select(self.i_pos, self.i_sweep)  # (the cursors placed, the cuts drawn again)
        return True

    def _second_index(self, kind: str) -> int | None:
        """Where the second cut goes at first: a quarter of the axis from the first one (None: a single point)."""
        count = self._count(kind)
        if count < 2:
            return None
        first, step = self.cut_indices(kind)[0], max(1, count // 4)
        return first + step if first + step < count else max(first - step, 0)

    def _cut_parts(self, kind: str):
        """(map line, averaging band, curve, graph) of the window's own cut of ``kind``."""
        if kind == "pos":
            return self.cursor_pos, self.band_pos, self.spectrum_curve, self.spectrum
        return self.cursor_sweep, self.band_sweep, self.profile_curve, self.profile

    def _axis_values(self, kind: str) -> np.ndarray:
        return self.r if kind == "pos" else self.v

    def _add_extra(self, kind: str, index: int | None) -> None:
        """One more cut (its line and band on the map, its curve — put in its graph when shown), nothing drawn yet."""
        if index is None:
            return
        main_line, main_band, _curve, _plot = self._cut_parts(kind)
        line = CutLine(angle=main_line.angle, movable=False, hoverPen=HOVER_PEN)  # (moved once chosen)
        line.own_clicks = True
        line.setAcceptHoverEvents(True)
        line.setZValue(10)
        line.setBounds(main_line.maxRange)
        line.setValue(float(self._axis_values(kind)[index]))
        band = pg.LinearRegionItem(orientation=main_band.orientation, movable=False, pen=pg.mkPen(None))
        band.setZValue(5)  # (under the lines)
        self.map.plot.addItem(band)
        self.map.plot.addItem(line)
        curve = pg.PlotDataItem(connect="finite")
        if kind == "sweep":  # (as the window's own profile: its points marked)
            curve.setSymbol("o")
            curve.setSymbolSize(4)
        extra = ExtraCut(index=int(index), line=line, band=band, curve=curve)
        line.sigPositionChanged.connect(lambda _line: self._extra_moved(kind, extra))
        line.sigPositionChangeFinished.connect(lambda _line: self._extra_placed(kind, extra))
        line.sigClicked.connect(lambda _line, ev: self._cut_clicked(kind, extra, ev))
        self.extra_cuts[kind].append(extra)

    def _drop_extra(self, kind: str, extra: ExtraCut) -> None:
        for item in (extra.line, extra.band):
            if item.scene() is not None:
                self.map.plot.removeItem(item)
        plot = self._cut_parts(kind)[3].getPlotItem()
        if any(item is extra.curve for item in plot.listDataItems()):
            plot.removeItem(extra.curve)

    def _set_extras(self, saved) -> None:
        """The cuts of Multiple line cuts after the window's own ones: those of ``saved`` ({"pos": [indices], "sweep":
        [...]}, a window's settings; the indices outside the axes or repeated left out), or none."""
        for kind, extras in self.extra_cuts.items():
            for extra in list(extras):
                self._drop_extra(kind, extra)
            extras.clear()
        if not isinstance(saved, dict):
            return
        for kind in ("pos", "sweep"):
            for index in saved.get(kind) or []:
                try:
                    index = int(index)
                except (TypeError, ValueError):
                    continue
                if 0 <= index < self._count(kind) and index not in self.cut_indices(kind):
                    self._add_extra(kind, index)

    def _extra_moved(self, kind: str, extra: ExtraCut) -> None:
        """A cut of Multiple line cuts dragged: its curve at the spectrum / sweep point nearest to it."""
        index = int(np.nanargmin(np.abs(self._axis_values(kind) - extra.line.value())))
        if index != extra.index:
            extra.index = index
            self._update_cuts()

    def _extra_placed(self, kind: str, extra: ExtraCut) -> None:
        """A cut let go: on its spectrum / sweep point."""
        extra.line.blockSignals(True)
        extra.line.setValue(float(self._axis_values(kind)[extra.index]))
        extra.line.blockSignals(False)

    def _cut_clicked(self, kind: str, extra: ExtraCut | None, ev) -> None:
        """Multiple line cuts — a click on a cut's line: chosen (the only one that moves), or no longer when chosen
        already; a right click: the cut goes (once the click is over)."""
        if not self.multiple():
            return
        if ev.button() == QtCore.Qt.MouseButton.RightButton:
            ev.accept()  # (not a new cut there too)
            QtCore.QTimer.singleShot(0, lambda: self.remove_cut(kind, extra))
        elif ev.button() == QtCore.Qt.MouseButton.LeftButton:
            ev.accept()  # (the map's own click: none)
            line = self._cut_parts(kind)[0] if extra is None else extra.line
            self.set_active_cut(None if line is self.active_line else line)

    def _on_map_right_clicked(self, row: int, col: int) -> None:
        """Multiple line cuts: a right click on the map adds a cut there (of each kind chosen) — the one cut added
        chosen, to be moved at once."""
        if not self.multiple() or not self.linecuts():
            return
        i_pos, i_sweep = self._indices(row, col)
        added = [kind for kind, index in (("pos", i_pos), ("sweep", i_sweep))
                 if self._kind_shown(kind) and self.add_cut(kind, index)]
        if len(added) == 1:
            self.set_active_cut(self.extra_cuts[added[0]][-1].line)

    def _average_range(self, kind: str, index: int) -> tuple[int, int]:
        """The first and last spectrum / sweep point averaged into the cut of ``kind`` at ``index``."""
        n = (self.spin_avg_pos if kind == "pos" else self.spin_avg_sweep).value()
        return max(index - n, 0), min(index + n, self._count(kind) - 1)

    def _cut_values(self, kind: str, index: int) -> np.ndarray:
        """The signal of the cut of ``kind`` at ``index`` from the map as processed (its averaging included)."""
        low, high = self._average_range(kind, index)
        return nanmean(self.data[low:high + 1], axis=0) if kind == "pos" else nanmean(self.data[:, low:high + 1],
                                                                                     axis=1)

    def _band_region(self, kind: str, index: int) -> tuple[float, float]:
        """The averaging band of the cut of ``kind`` at ``index`` on the map."""
        values = self._axis_values(kind)
        low, high = self._average_range(kind, index)
        half = (values[1] - values[0]) / 2 if len(values) > 1 else 0.5
        return float(values[low] - half), float(values[high] + half)

    def _cut_name(self, kind: str, index: int) -> str:
        """The place of a cut, e.g. "Distance = 2 nm" (its name in the legend, and in a window made of the graph)."""
        if kind == "pos":
            return f"{self.r_name} = {format_quantity(self.r[index], self.r_unit, 4)}"
        sweep = self.dataset.sweep
        return f"{sweep.name} = {format_quantity(self.v[index], sweep.unit, 4)}"

    @staticmethod
    def _curve_look(curve, pen, symbol_pen=None, symbol_brush=None) -> None:
        """A curve's pen (and symbols) — also as the window's own look for Curve drawn settings."""
        curve.setPen(pen)
        if symbol_pen is not None:
            curve.setSymbolPen(symbol_pen)
        if symbol_brush is not None:
            curve.setSymbolBrush(symbol_brush)
        if hasattr(curve, "_window_pen"):
            curve._window_pen = pg.mkPen(pen)

    @staticmethod
    def _name_curve(curve, name: str | None) -> None:
        curve.opts["name"] = name
        if hasattr(curve, "_window_name"):
            curve._window_name = name

    def _extras_in(self, kind: str) -> list[ExtraCut]:
        """The cuts of Multiple line cuts drawn in the graph of ``kind`` now."""
        return self.extra_cuts[kind] if self.multiple() and self._kind_shown(kind) else []

    def _show_extra_curves(self, kind: str, plot) -> None:
        """The curves of the cuts of ``kind`` in their graph, in order after the window's own; none there when not
        shown."""
        item = plot.getPlotItem()
        wanted = [extra.curve for extra in self._extras_in(kind)]
        ours = [extra.curve for extra in self.extra_cuts[kind]]
        present = [c for c in item.listDataItems() if any(c is o for o in ours)]
        if len(present) == len(wanted) and all(a is b for a, b in zip(present, wanted)):
            return
        for curve in present:
            item.removeItem(curve)
        for curve in wanted:
            item.addItem(curve)

    def _dress_cuts(self, kind: str, plot) -> None:
        """Multiple line cuts: each cut of ``kind`` in its colour — line and band on the map, curve —, named after its
        place, the graph's legend listing them; else the window's own look again."""
        line, band, curve, _plot = self._cut_parts(kind)
        extras = self._extras_in(kind)
        parts = [(line, band, curve, self.cut_indices(kind)[0])] + [(e.line, e.band, e.curve, e.index) for e in extras]
        legend = plot.getPlotItem().legend
        if self.multiple() and self._kind_shown(kind):
            values = self._axis_values(kind)
            names = []
            for k, (cut_line, cut_band, cut_curve, index) in enumerate(parts):
                colour = cut_colour(k)
                if cut_line is self.active_line:  # (the cut chosen: solid and thicker — it is the one that moves)
                    cut_line.setPen(pg.mkPen(colour, width=3.5))
                else:
                    cut_line.setPen(pg.mkPen(colour, width=2, style=QtCore.Qt.PenStyle.DashLine))
                fill = QtGui.QColor(colour)
                fill.setAlpha(45)
                cut_band.setBrush(pg.mkBrush(fill))
                symbols = (pg.mkPen(colour), pg.mkBrush(colour)) if kind == "sweep" else (None, None)
                self._curve_look(cut_curve, pg.mkPen(colour, width=1.5), *symbols)
                names.append(self._cut_name(kind, index))
                self._name_curve(cut_curve, names[-1])
                if k:  # (a cut of Multiple line cuts: its line at its place unless it is being dragged)
                    if not cut_line.moving:
                        cut_line.blockSignals(True)
                        cut_line.setValue(float(values[index]))
                        cut_line.blockSignals(False)
                    cut_band.setRegion(self._band_region(kind, index))
            if legend is None:
                legend = plot.getPlotItem().addLegend(offset=(-10, 10))
            if getattr(plot, "_cut_legend", None) != names or len(legend.items) != len(names):
                legend.clear()
                for (_l, _b, cut_curve, _i), name in zip(parts, names):
                    legend.addItem(cut_curve, name)
                plot._cut_legend = names
            set_legend_shown(legend, True)  # (removed from the graph with Delete: until Show legend)
            self._dressed[kind] = True
        else:
            if self._dressed[kind]:  # (back from Multiple line cuts: the window's own look)
                line.setPen(POSITION_PEN if kind == "pos" else SWEEP_PEN)
                band.setBrush(POSITION_BRUSH if kind == "pos" else SWEEP_BRUSH)
                pen, symbol_pen, symbol_brush = self._single_look[kind]
                self._curve_look(curve, pen, symbol_pen, symbol_brush)
                self._name_curve(curve, None)
                self._dressed[kind] = False
            if legend is not None and getattr(plot, "_cut_legend", None) is not None:
                legend.clear()
                set_legend_shown(legend, False)
                plot._cut_legend = None

    # ------------------------------------------- the cuts drawn (subclasses: their own processing, titles)
    def _cut_processed(self, kind: str, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        """A cut as its graph shows it (a gate window: its own smoothing and derivative)."""
        return y

    def _cut_quantity(self, kind: str, x_name: str, x_unit: str) -> tuple[str, str]:
        """(name, unit) of the values of the cuts of ``kind``."""
        return self.label, self.unit

    def _cut_title(self, kind: str) -> str:
        """The title of the graph of ``kind``: the place of its cut (several: how many), its averaging."""
        sweep = self.dataset.sweep
        count = len(self.cut_indices(kind)) if self._extras_in(kind) else 1
        low, high = self._average_range(kind, self.cut_indices(kind)[0])
        if count > 1:
            n = (self.spin_avg_pos if kind == "pos" else self.spin_avg_sweep).value()
            name = self.r_name if kind == "pos" else sweep.name
            return f"At {count} values of {name}" + (f" (mean of ±{n})" if n else "")
        if kind == "pos":
            where = format_quantity(self.r[self.i_pos], self.r_unit, 4)
            return f"Spectrum at {self.r_name.lower()} {where}" + (f" (mean of {high - low + 1})" if high > low else "")
        at = format_quantity(self.v[self.i_sweep], sweep.unit, 4)
        return f"Profile at {sweep.name} = {at}" + (f" (mean of {high - low + 1} points)" if high > low else "")

    def _cut_description(self, kind: str, count: int) -> str:
        """What Edit ▸ Copy of a cut's graph holds, e.g. "spectrum cut", "3 profile cuts"."""
        what = "spectrum cut" if kind == "pos" else "profile cut"
        return f"{count} {what}s" if count > 1 else what

    @staticmethod
    def _fit_cut_y(plot) -> None:
        """A cut drawn again (a cursor dragged, another channel...): its Y axis on the curves as they are now (the
        automatic range: the whole curves within round values) — a range kept from before (a mouse zoom, a window made
        of another one) would leave them outside or squeezed.  Graph settings with their own Y range (or Max/Min,
        already fitted at each redraw) keep it."""
        style = getattr(plot, "curve_style", None)
        if style is not None and style.scale["y"].mode != "auto":
            return
        plot.getPlotItem().enableAutoRange(axis="y", enable=True)

    def _update_cuts(self) -> None:
        """The cuts from the map as processed (each averaged with its neighbours, as chosen) in the graphs beside it:
        the window's own — the spectrum at a place, the profile at a sweep value — and with Multiple line cuts the
        others, each in its colour, with a legend; the graph of a kind not chosen kept, empty (the same layout in every
        mode); the cursors and bands of the mode chosen."""
        sweep = self.dataset.sweep
        for kind, curve, plot, x, (x_name, x_unit) in (
                ("pos", self.spectrum_curve, self.spectrum, self.v, (sweep.name, sweep.unit)),
                ("sweep", self.profile_curve, self.profile, self.r, (self.r_name, self.r_unit))):
            first = self.cut_indices(kind)[0]
            self._cut_parts(kind)[1].setRegion(self._band_region(kind, first))
            x = np.asarray(x, dtype=float)
            if self._kind_shown(kind):
                curve.setData(x, self._cut_processed(kind, x, self._cut_values(kind, first)))
                for extra in self._extras_in(kind):
                    extra.curve.setData(x, self._cut_processed(kind, x, self._cut_values(kind, extra.index)))
            else:  # (its graph kept in its place, empty)
                curve.setData([], [])
            self._show_extra_curves(kind, plot)
            self._dress_cuts(kind, plot)
            label, unit = self._cut_quantity(kind, x_name, x_unit) if self._kind_shown(kind) else (self.label,
                                                                                                    self.unit)
            set_axis_label(plot.getAxis("left"), label, unit)
            set_axis_label(plot.getAxis("bottom"), self.axis_title(x_name), x_unit)
            self._cut_labels[kind] = (label, unit)
            self.curves_drawn(plot)  # Curve drawn settings, measurement
            if self.refit_cut_y:
                self._fit_cut_y(plot)
            plot.setTitle(self._cut_title(kind) if self._kind_shown(kind) else
                          f"No cut (Line cuts: {self.CUT_MODE_NAMES[self.cut_mode]})", size=f"{figure_pt(9)}pt")
        if self.tabs.currentWidget() is self.waterfall_tab:
            self._update_waterfall(highlight_only=True)
        self._apply_cut_mode()
        self.cuts_moved.emit()

    def map_sample(self, plot, row: int, col: int) -> dict | None:
        """Data readout and Measure data on the map: the place along the line and the sweep value of the data point
        (their own values, named as such) and the map's value there; the indices of the spectrum and sweep point."""
        if plot is not self.map:
            return super().map_sample(plot, row, col)
        data = plot.data
        if data is None or not (0 <= row < data.shape[0] and 0 <= col < data.shape[1]):
            return None
        i_pos, i_sweep = self._indices(row, col)
        sweep = self.dataset.sweep
        position = (self.r_name, self.r_unit, float(self.r[i_pos]))
        value = (sweep.name, sweep.unit, float(self.v[i_sweep]))
        x, y = (value, position) if self.swapped else (position, value)
        return {"x": x, "y": y, "z": (self.label or "Value", self.unit, float(data[row, col])), "pos": (x[2], y[2]),
                "extra": [], "index": (int(i_pos), int(i_sweep))}

    def _on_hover(self, hit) -> None:
        if self.measurement is not None:  # the read-out line shows the measurement
            return
        if hit is None:
            self.readout.setText(" ")
            return
        _, _, row, col, value = hit
        i_pos, i_sweep = self._indices(row, col)
        sweep = self.dataset.sweep
        self.readout.setText(f"{self.r_name} = {format_quantity(self.r[i_pos], self.r_unit)}   "
                             f"{sweep.name} = {format_quantity(self.v[i_sweep], sweep.unit)}   [{i_pos}, {i_sweep}]   "
                             f"{self.label} = {format_quantity(value, self.unit)}")

    # ----------------------------------------------------------- waterfall
    def _build_waterfall(self) -> None:
        self.waterfall_tab = QtWidgets.QWidget()
        self.spin_offset = QtWidgets.QDoubleSpinBox()
        self.spin_offset.setRange(0.0, 1000.0)
        self.spin_offset.setValue(30.0)
        self.spin_offset.setSuffix(" %")
        self.spin_offset.setToolTip("Vertical shift between spectra, in % of the signal range")
        self.spin_every = QtWidgets.QSpinBox()
        self.spin_every.setRange(1, 1000)
        self.spin_every.setToolTip("Plot one spectrum out of this many")
        bar = QtWidgets.QHBoxLayout()
        bar.addWidget(QtWidgets.QLabel("Offset:"))
        bar.addWidget(self.spin_offset)
        bar.addSpacing(12)
        bar.addWidget(QtWidgets.QLabel("Plot every"))
        bar.addWidget(self.spin_every)
        bar.addWidget(QtWidgets.QLabel("spectra (the selected one in black)"))
        bar.addStretch(1)
        self.waterfall = self._plot()
        # Create window in its corner (user's wish): its spectra in a window of curves, drawn there as a waterfall
        add_create_window_button(self.waterfall, self.create_waterfall_window)
        layout = QtWidgets.QVBoxLayout(self.waterfall_tab)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(bar)
        layout.addWidget(self.waterfall, 1)
        self.tabs.insertTab(1, self.waterfall_tab, "Waterfall")
        self._highlight = None
        self.spin_offset.valueChanged.connect(self._redraw_waterfall)
        self.spin_every.valueChanged.connect(self._redraw_waterfall)

    def waterfall_dataset(self) -> tuple[SpectrumData, dict]:
        """Create window of the waterfall: its spectra (one in every *Plot every*) as shown — processed, against the
        corrected bias —, not shifted, each named after its place; and the display of their window: a waterfall, each
        curve moved from the one before as here (Curve drawn settings ▸ Waterfall), from the graph's drawn settings."""
        ds, sweep = self.dataset, self.dataset.sweep
        every = self.spin_every.value()
        corrected = self.x_offset_meta()
        channels = []
        for k in range(0, len(self.r), every):
            place = self._cut_name("pos", k)
            channels.append(Channel(name=f"{self.label} at {place}", unit=self.unit,
                                    data=np.array(self.data[k], dtype=float),
                                    meta={"Signal": self.label, "Curve of": ds.name, "Cut": place, **corrected}))
        info = {"Curves of": ds.name, "Graph": "Waterfall",
                "Processing": " → ".join(t for t in (self.earlier_processing(), self.processing_text()) if t) or "none"}
        dataset = SpectrumData(name=f"{ds.name} (waterfall)", source_path=ds.source_path,
                               source_format="Curves of a graph", channels=channels,
                               x=Axis(name=sweep.name, unit=sweep.unit, values=np.array(self.v, dtype=float)),
                               info=info)
        own = getattr(self.waterfall, "curve_style", None)
        style = CurveStyle.from_dict(own.to_dict()) if own is not None else CurveStyle()
        style.stack_y = every * self._waterfall_offset()  # (here: spectrum k moved by k × the offset)
        return dataset, {"shown": [True] * len(channels), "curve_styles": {"0": style.to_dict()}}

    def create_waterfall_window(self) -> SpectrumData:
        """Create window of the waterfall (:meth:`waterfall_dataset`)."""
        dataset, state = self.waterfall_dataset()
        self.open_with_state.emit(dataset, state)
        return dataset

    def _waterfall_offset(self) -> float:
        lo, hi = robust_levels(self.data, 1, 99)
        return (hi - lo) * self.spin_offset.value() / 100.0

    def _redraw_waterfall(self) -> None:
        self._waterfall_dirty = True
        self._update_waterfall()

    def _update_waterfall(self, highlight_only: bool = False) -> None:
        if self.tabs.currentWidget() is not self.waterfall_tab:
            return
        offset = self._waterfall_offset()
        if self._waterfall_dirty and not highlight_only:
            self.waterfall.clear()
            colours = pg.colormap.get("viridis")
            n = len(self.r)
            for k in range(0, n, self.spin_every.value()):
                pen = pg.mkPen(colours.map(k / max(n - 1, 1), mode="qcolor"), width=1)
                self.waterfall.plot(self.v, self.data[k] + k * offset, pen=pen, connect="finite")
            self._highlight = graph_colours.ink(self.waterfall.plot(pen=pg.mkPen("k", width=2.5), connect="finite"),
                                                self.waterfall)  # (the lines' colour: light on dark graphs)
            sweep = self.dataset.sweep
            set_axis_label(self.waterfall.getAxis("bottom"), sweep.name, sweep.unit)
            set_axis_label(self.waterfall.getAxis("left"), f"{self.label} + offset", self.unit)
            self._waterfall_dirty = False
        if self._highlight is not None:
            self._highlight.setData(self.v, self.data[self.i_pos] + self.i_pos * offset)
        self.curves_drawn(self.waterfall)  # Curve drawn settings, measurement
