# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""QPI windows (Advanced process ▸ QPI data analysis): a stack of dI/dV maps against x, y and the energy, or its
Fourier transform against qx, qy and the energy (the QPI stack, the analogue of ARPES data), with a line cut
through it: the dispersion, as an ARPES cut.

A :class:`QPIWindow` is a grid window (:class:`~.data_windows.GridWindow`): the map at the energy chosen (the slider,
or the red line of the spectrum), the spectrum at the point clicked, the expanded mode (maps at several energies side
by side), Select points / areas, the map as an image (its Create window), Zoom, Smooth / Flatten / Equalize / Derivative / Nonlinear filters of
every map (the line cut, the dispersion, the 3D view and the Fourier transform take the maps so processed), Find
Maximum and Minimum, the palettes and the copies work as there.  Mirror opens the stack mirrored with its line cut (in
q-space about q = 0, exactly).  Its own:

* **the colour scale**: maps measured one at a time keep that of their image windows — from the lowest to the
  highest value of each map —; in q-space and for the maps of a grid, without the 0.5 % most extreme values (the peaks
  at q = 0 and of the lattice, the spikes of a grid), as grid windows (:attr:`QPIWindow.robust_maps`);
* **Each map**: every map normalised, so that the maps of different energies compare — as is, ÷ its mean, 0 … 1 or
  (x − mean) ÷ σ (:data:`~yispm.processing.qpi.ENERGY_NORMALISATIONS`) —; the spectra, the cut, the 3D view, the
  Fourier transform, the map's Create window and Save As take the maps normalised;
* **the line cut**: a line on the map (drag its ends, or the line itself) and, beside the map, the **dispersion** —
  the signal along the line against the energy —, averaged over *Width* parallel lines one pixel apart, at the
  *Angle* typed (or dragged).  In q-space the line goes through q = 0 (*Through q = 0*: its two ends mirror each
  other) and the cut may be averaged with its mirror image (*Average ±q*).  *Each energy* normalises the energies
  of the dispersion (:data:`~yispm.processing.qpi.ENERGY_NORMALISATIONS`).  On the dispersion the red line is the
  energy of the map (drag it) and the blue one a place on the cut, whose spectrum the graph below shows (drag it); a
  click on the dispersion chooses both, a click on the map shows the spectrum of that point again;
* **the 3D view** (shown at first, on the left; *3D view* hides it): the maps at several energies stacked along the
  energy axis in perspective, the map shown outlined in red, the line cut on each of them and the dispersion as a
  sheet through the stack (:mod:`.stack3d`; mouse: rotate, tilt, zoom, move); Edit ▸ Copy and File ▸ Save As take it
  when it was clicked last;
* **Open cut**: the dispersion (as shown) in a line spectroscopy window (:class:`DispersionWindow`): its cuts at a
  fixed place (a spectrum, EDC) and at a fixed energy (a profile, MDC) with averaging, the waterfall, the curve and
  image tools of line windows;
* **Create window** in the corner of each panel, beside its "A" button (shown with the mouse over it): the map shown as
  an image window (as the grid window's), the dispersion (as Open cut), the 3D view in a window of its
  own (:class:`.stack3d_window.Stack3DWindow`, from :meth:`QPIWindow.stack3d_dataset`), the spectrum as curves;
* **Drift correction...** (real space): the maps aligned on one another and their distortions corrected
  (Lawler–Fujita) from a reference — the topography recorded with each map — (:class:`.drift_dialog.DriftCorrectionDialog`),
  the corrected stack in a new window;
* **Fourier transform (QPI)...** (real space): each map as shown Fourier transformed with the settings chosen
  (:class:`~.qpi_dialog.QPITransformDialog`) — the QPI stack in a new window.
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import Axis, Channel, GridData
from ..core.units import format_quantity
from ..processing import drift, history_key, robust_levels
from ..processing.grid import frame_of, to_sample
from ..processing.qpi import (ENERGY_NORMALISATIONS, TRANSFORM_FORMAT, Cancelled, QPISettings, cut_dataset,
                              even_rows, is_grid_stack, is_qpi_transform, line_cut, map_rect, per_energy, pixel_step,
                              qpi_transform, symmetric_cut)
from .clipboard import curve_data, matrix_text
from .colormaps import colormap_state, lookup_table
from .data_windows import GridWindow, ImagePlot, add_map_create_window_button, pixel_span
from .line_window import HOVER_PEN, POSITION_PEN, SWEEP_PEN, LineWindow
from .stack3d import STACK3D_FORMAT, Stack3DPanel, Stack3DSettings, StackScene
from .portable import figure_pt  # (texts of figures as large on macOS as elsewhere)

CUT_PEN = pg.mkPen((255, 190, 0), width=2)        # the line of the cut on the map
CUT_HOVER_PEN = pg.mkPen((255, 110, 0), width=3)
DEFAULT_WIDTH = 3                                  # lines averaged across the cut, at first


def normalisation_tips(combo: QtWidgets.QComboBox, what: str) -> None:
    """A list of :data:`~yispm.processing.qpi.ENERGY_NORMALISATIONS`: each item explained under the mouse, the list
    itself by ``what`` it normalises and every choice."""
    for k, (_name, text) in enumerate(ENERGY_NORMALISATIONS.values()):
        combo.setItemData(k, text, QtCore.Qt.ItemDataRole.ToolTipRole)
    combo.setToolTip(f"{what}\n" + "\n".join(f"• {name}: {text}" for name, text in ENERGY_NORMALISATIONS.values()))


def map_picture(values: np.ndarray, lut: np.ndarray, levels: tuple[float, float] | None = None) -> QtGui.QImage:
    """A map (first row on top) in the colours of ``lut`` from ``levels`` (default: without its 0.5 % most extreme
    values, as the maps of grids); points without data transparent."""
    values = np.asarray(values, dtype=float)
    lo, hi = levels if levels is not None else robust_levels(values)
    with np.errstate(invalid="ignore"):
        scaled = np.clip((values - lo) / ((hi - lo) or 1.0), 0.0, 1.0)
    rows, cols = values.shape
    rgba = np.zeros((rows, cols, 4), np.uint8)
    rgba[..., :3] = lut[(np.nan_to_num(scaled) * (len(lut) - 1)).astype(np.intp)]
    rgba[..., 3] = np.where(np.isfinite(values), 255, 0)
    return QtGui.QImage(np.ascontiguousarray(rgba).tobytes(), cols, rows, 4 * cols,
                        QtGui.QImage.Format.Format_RGBA8888).copy()


def dispersion_image(cube: np.ndarray, values: np.ndarray, rect: tuple[float, float, float, float],
                     start: tuple[float, float], end: tuple[float, float], width: int = 1, centred: bool = False,
                     averaged: bool = False, normalisation: str = "none"
                     ) -> tuple[np.ndarray, np.ndarray, tuple[float, float, float, float]]:
    """The dispersion of a line cut as the QPI window draws it: (the places along the cut, the picture — rows the
    values of the stack on an even grid, the highest on top: :func:`~yispm.processing.qpi.even_rows` —, its extent
    (left, bottom, width, height) along the cut and the values)."""
    places, cut = line_cut(cube, rect, start, end, width, centred=centred)
    if averaged:
        cut = symmetric_cut(cut)
    grid, pick = even_rows(values)
    image = per_energy(cut, normalisation)[:, pick].T[::-1]
    (x0, w), (y0, h) = pixel_span(places), pixel_span(grid)
    return places, image, (x0, y0, w, h)


def stack_scene_of(cube: np.ndarray, values: np.ndarray, indices: list[int], rect: tuple[float, float, float, float],
                   lut: np.ndarray, levels_of, current: float | None, quantity: tuple[str, str],
                   cut: tuple[tuple[float, float], tuple[float, float]] | None = None,
                   dispersion: tuple | None = None) -> StackScene:
    """What a 3D view draws (:class:`.stack3d.StackScene`): the maps ``indices`` of ``cube`` (rows × columns × the
    values, ascending) in the colours of ``lut`` — each from ``levels_of(map)`` —, drawn over ``rect`` (axis units),
    the map at ``current`` outlined; the line ``cut`` (start, end) and its ``dispersion`` — (picture, extent along
    the cut and the values, (first, last place of the cut), colour levels) — as a sheet through the stack."""
    x0, y0, w, h = rect
    largest = max(w, h) or 1.0
    maps = [(float(values[k]), map_picture(cube[:, :, k], lut, levels_of(cube[:, :, k]))) for k in indices]
    scene = StackScene(maps=maps, width=w / largest, length=h / largest, current=current, energy_quantity=quantity)
    if cut is not None and dispersion is not None:
        picture, (dx0, dy0, dw, dh), (first, last), levels = dispersion
        if last > first:
            (sx, sy), (ex, ey) = cut
            span = last - first
            scene.cut = (((sx - x0) / w, (sy - y0) / h), ((ex - x0) / w, (ey - y0) / h))
            scene.dispersion = map_picture(picture, lut, levels)
            scene.dispersion_edges = ((dx0 - first) / span, (dx0 + dw - first) / span, dy0 + dh, dy0)
    return scene


def spread_indices(count: int, slices: int, current: int | None = None) -> list[int]:
    """The maps a 3D view draws: ``slices`` spread evenly over ``count`` (one: the middle one), and ``current``."""
    if not count:
        return []
    slices = min(max(int(slices), 1), count)
    spread = np.round(np.linspace(0, count - 1, slices)).astype(int) if slices > 1 else np.array([count // 2])
    return sorted({*(int(k) for k in spread), *([int(current)] if current is not None else [])})




class QPIWindow(GridWindow):
    """A stack of maps against the energy, in real space or in q-space, with a line cut (see the module's
    description)."""

    preferred_size = (1500, 760)  # the 3D view, the map, the dispersion and the spectrum, the three control rows
    lockin_offered = False  # (a stack made of maps, or its transform: calibrated in the maps' windows)
    x_offset_supported = False  # (its energies: the bias corrected in the grid's window if need be)
    axis_word = "energy"  # what the maps are stacked against, in the texts (a stack against the gate: its own)
    transform_title = "Fourier transform (QPI)"  # the button, the settings window and its progress
    expanded_spectrum = False  # the expanded mode: the maps alone, to compare (user's wish: a grid's spectrum only)

    def __init__(self, dataset: GridData, parent=None, reverse: bool = False):
        self._cut_ready = False  # (the grid window's own set-up calls the methods overridden here)
        self.store: QtCore.QSettings | None = None  # the main window's settings (the Fourier transform's choices)
        self.q_space = is_qpi_transform(dataset)
        self._map_norm = "none"  # Each map: ENERGY_NORMALISATIONS
        self._per_map: tuple | None = None  # (cube, normalisation, the maps normalised)
        self._shown: tuple | None = None  # (cube, history key, the maps as shown)
        self._cut: tuple[tuple[float, float], tuple[float, float]] | None = None  # (start, end) in axis units
        self.cut_places = np.zeros(0)  # the places along the cut
        self.cut_values = np.zeros((0, 0))  # the cut: places × energy (ascending), before Each energy
        self._place_t = 0.5  # the blue line: its fraction of the way along the cut
        self._cut_index: int | None = None  # the spectrum of a place on the cut (None: of the point clicked)
        self._rows = (np.zeros(0), np.zeros(0, dtype=int))  # the energy of each row of the dispersion
        self._moving = False
        self._view3d_active = False  # the 3D view clicked last (Edit ▸ Copy, File ▸ Save As take it)
        super().__init__(dataset, parent, reverse)
        self._build_cut()
        self._cut_ready = True
        self.set_cut(*self.default_cut())

    # ================================================================ set-up
    def _build_cut(self) -> None:
        self.spin_width = QtWidgets.QSpinBox()
        self.spin_width.setRange(1, 99)
        self.spin_width.setValue(DEFAULT_WIDTH)
        self.spin_width.setSuffix(" px")
        self.spin_width.setToolTip("Parallel lines one pixel apart averaged across the cut (1: the line alone)")
        self.spin_angle = QtWidgets.QDoubleSpinBox()
        self.spin_angle.setRange(-180.0, 180.0)
        self.spin_angle.setDecimals(1)
        self.spin_angle.setWrapping(True)
        self.spin_angle.setSuffix("°")
        self.spin_angle.setToolTip("Direction of the cut, counter-clockwise from the X axis (it turns about its "
                                   "middle" + (", q = 0 when it goes through it)" if self.q_space else ")"))
        self.check_centred = QtWidgets.QCheckBox("Through q = 0")
        self.check_centred.setChecked(True)
        self.check_centred.setToolTip("The cut goes through q = 0: its two ends mirror each other (drag one, the other "
                                      "follows); the dispersion against q from −q to +q")
        self._middle_wanted = False  # Symmetric axis as chosen (with Through q = 0: on, whatever was chosen)
        self.check_middle = QtWidgets.QCheckBox("Symmetric axis")
        self.check_middle.setToolTip("The axis of the cut from −length/2 to +length/2: the middle of the line is its "
                                     "0 — as for a cut through q = 0 — wherever the line is drawn (with Through q = 0: "
                                     "always)")
        self.check_symmetric = QtWidgets.QCheckBox("Average ±q")
        self.check_symmetric.setToolTip("With Symmetric axis, for a line that does not go through q = 0 (e.g. "
                                        "through a Bragg peak): the cut averaged with its mirror image about its "
                                        "middle (+q and −q from there) — less noise, symmetric.\nThrough q = 0 the "
                                        "cut is symmetric already (|F(q)| = |F(−q)| for maps of real values): off")
        for widget in (self.check_centred, self.check_symmetric):
            widget.setVisible(self.q_space)
        self.combo_energy = self._combo([name for name, _ in ENERGY_NORMALISATIONS.values()])
        normalisation_tips(self.combo_energy, f"Each {self.axis_word} (row) of the dispersion normalised, over the "
                                              "places of the cut:")
        self.length_label = QtWidgets.QLabel()
        self.btn_open_cut = QtWidgets.QPushButton("Open cut")
        self.btn_open_cut.setToolTip("The dispersion as shown in a window of its own: its cuts at a fixed place "
                                     "(spectrum) and at a fixed energy (profile), the waterfall, the curve and image "
                                     "tools of line spectroscopy windows")
        self.btn_fft = QtWidgets.QPushButton(f"{self.transform_title}...")
        self.btn_fft.setToolTip("Each map as shown (signal, normalisation, processing of the maps) Fourier "
                                f"transformed: the stack against qx, qy and the {self.axis_word}, in a new window")
        self.btn_fft.setVisible(not self.q_space)
        self.btn_drift = QtWidgets.QPushButton("Drift correction...")
        self.btn_drift.setToolTip("The maps aligned on one another and their distortions corrected (Lawler–Fujita, "
                                  "from the atomic lattice of a reference: the topography recorded with each map), "
                                  "in a new window")
        self.btn_drift.setVisible(not self.q_space)
        self.cut_bar = QtWidgets.QWidget()  # (hidden in the expanded mode)
        bar_row = QtWidgets.QHBoxLayout(self.cut_bar)
        bar_row.setContentsMargins(0, 0, 0, 0)
        self.cut_controls = QtWidgets.QWidget()  # the cut's own (hidden with the line cut; Drift, FFT stay)
        bar_row.addWidget(self.cut_controls, 1)
        row = QtWidgets.QHBoxLayout(self.cut_controls)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(QtWidgets.QLabel("<b>Line cut</b>  Width:"))
        row.addWidget(self.spin_width)
        row.addSpacing(6)
        row.addWidget(QtWidgets.QLabel("Angle:"))
        row.addWidget(self.spin_angle)
        row.addSpacing(6)
        row.addWidget(self.check_centred)
        row.addWidget(self.check_middle)
        row.addWidget(self.check_symmetric)
        row.addSpacing(6)
        row.addWidget(QtWidgets.QLabel(f"Each {self.axis_word}:"))
        row.addWidget(self.combo_energy)
        row.addSpacing(6)
        row.addWidget(self.length_label)
        row.addStretch(1)
        row.addWidget(self.btn_open_cut)
        bar_row.addStretch(0)  # (the line cut hidden: the buttons stay on the right, at their size)
        bar_row.addWidget(self.btn_drift)
        bar_row.addWidget(self.btn_fft)
        self.view.layout().insertWidget(2, self.cut_bar)
        self.check_cut = QtWidgets.QCheckBox("Line cut")
        self.check_cut.setChecked(True)
        self.check_cut.setToolTip(f"The line cut: its line on the map, its controls, the signal along it against the "
                                  f"{self.axis_word} (beside the map) and its sheet in the 3D view — off: the maps "
                                  "alone, the spectrum of the point clicked below")
        self.check_3d = QtWidgets.QCheckBox("3D view")
        self.check_3d.setChecked(True)
        self.check_3d.setToolTip("The maps at several energies stacked in 3D, with the line cut and its dispersion "
                                 "(on the left of the window)")
        bar = self.view.layout().itemAt(0).layout()  # (the grid window's first row: before its Topography button)
        bar.insertWidget(bar.indexOf(self.btn_topography), self.check_cut)
        bar.insertWidget(bar.indexOf(self.btn_topography), self.check_3d)
        self.combo_maps = self._combo([name for name, _ in ENERGY_NORMALISATIONS.values()])
        normalisation_tips(self.combo_maps, "Each map (energy) of the stack normalised over all its pixels, so that "
                                            "the maps of different energies compare — the spectra, the cut, the 3D "
                                            "view and the Fourier transform take them so:")
        index = bar.indexOf(self.combo_norm) + 2  # (after Normalise and its spacing)
        bar.insertWidget(index, QtWidgets.QLabel("Each map:"))
        bar.insertWidget(index + 1, self.combo_maps)

        # the dispersion: the cut against the energy, beside the map, the spectrum below it
        self.dispersion = ImagePlot()
        self.dispersion.robust = self.robust_maps
        self.dispersion.set_aspect_locked(False)  # (fills its room: a few energies over many places)
        self.dispersion.set_colormap(self.colormap_name, self.reversed_colours)
        self.energy_line = pg.InfiniteLine(angle=0, movable=True, pen=SWEEP_PEN, hoverPen=HOVER_PEN)
        self.energy_line.setToolTip(f"The {self.dataset.sweep.name} of the map: drag it")
        self.place_line = pg.InfiniteLine(angle=90, movable=True, pen=POSITION_PEN, hoverPen=HOVER_PEN)
        self.place_line.setToolTip("A place on the cut: drag it, the spectrum below shows its spectrum")
        for line in (self.energy_line, self.place_line):
            line.setZValue(10)
            self.dispersion.plot.addItem(line)
        # Create window in the corner of the dispersion and of the 3D view, as in the map's and the spectrum's (the grid
        # window's), beside the "A" button (user's wish)
        what = self.axis_word
        add_map_create_window_button(self.dispersion, self.open_cut,
                                     f"The cut as shown (the signal along the line against the {what}) in a window of "
                                     "its own (as Open cut)")
        self.right = QtWidgets.QSplitter(QtCore.Qt.Orientation.Vertical)
        self.right.addWidget(self.dispersion)
        self.right.addWidget(self.spectrum)  # (taken out of the grid window's splitter)
        self.split.addWidget(self.right)
        # the 3D view, on the left
        self.panel3d = Stack3DPanel(self.stack_scene)
        self.panel3d.add_create_button(self.open_3d_window,
                                       f"The 3D view as it is — the maps stacked along the {what}, the line cut and "
                                       "its sheet — in a window of its own: turned, zoomed, copied and saved apart")
        self.split.insertWidget(0, self.panel3d)
        self.split.setSizes([420, 500, 580])
        self.right.setSizes([440, 240])
        self.panel3d.view.installEventFilter(self)

        self.roi = pg.LineSegmentROI([(0.0, 0.0), (1.0, 0.0)], pen=CUT_PEN, hoverPen=CUT_HOVER_PEN)
        self.roi.setZValue(15)
        self.roi.setToolTip("The line cut: drag its ends or the line")
        self.map.plot.vb.addItem(self.roi, ignoreBounds=True)

        self.roi.sigRegionChanged.connect(self._on_roi_changed)
        self.spin_width.valueChanged.connect(self._update_cut)
        self.spin_angle.valueChanged.connect(self._on_angle_changed)
        self.check_centred.toggled.connect(self._on_centred_toggled)
        self.check_middle.toggled.connect(self._on_middle_toggled)
        self.check_symmetric.toggled.connect(self._update_cut)
        self.combo_energy.currentIndexChanged.connect(self._update_cut)
        self.combo_maps.currentIndexChanged.connect(self._on_map_normalisation_changed)
        self.btn_open_cut.clicked.connect(self.open_cut)
        self.btn_fft.clicked.connect(self.fourier_transform_dialog)
        self.btn_drift.clicked.connect(self.drift_correction_dialog)
        self.check_cut.toggled.connect(self.set_cut_shown)
        self.check_3d.toggled.connect(self.set_3d_shown)
        self.panel3d.changed.connect(self.refresh_3d)
        self.panel3d.view.settings_changed.connect(self._3d_used)
        self.energy_line.sigPositionChanged.connect(self._on_energy_line_moved)
        self.place_line.sigPositionChanged.connect(self._on_place_line_moved)
        self.dispersion.clicked.connect(self._on_dispersion_clicked)
        self.dispersion.hovered.connect(self._on_dispersion_hover)
        self.register_plots(self.dispersion)
        self._sync_middle()

    def _3d_used(self) -> None:
        """The 3D view turned with the mouse: Edit ▸ Copy and File ▸ Save As take it."""
        if not self._view3d_active:
            self._view3d_active = True
            self.active_plot_changed.emit()

    # ================================================================ the frame of the maps
    @property
    def robust_maps(self) -> bool:
        """The colour scale without the 0.5 % most extreme values in q-space (the peaks at q = 0 and of the lattice)
        and for the maps of a grid (as its window shows them); maps measured one at a time keep that of their image
        windows, from the lowest to the highest value."""
        return self.q_space or is_grid_stack(self.dataset)

    def _spatial_rect(self) -> tuple[tuple[float, float, float, float], str]:
        """From 0 in real space (as grids), centred on q = 0 in q-space."""
        return map_rect(self.dataset)

    def _update_layer(self, keep_levels: bool) -> None:
        super()._update_layer(keep_levels)
        if self.q_space:
            unit = self._spatial_rect()[1]
            self.map.set_labels(("qx", unit), ("qy", unit), self.displayed_quantity())
        self.refresh_3d()

    # ================================================================ the 3D view
    def stack_indices(self) -> list[int]:
        """The maps the 3D view draws (indices of the energies, ascending): spread evenly, and the map shown."""
        return spread_indices(len(self.v), self.panel3d.settings.slices, int(self.slider.value()))

    def stack_scene(self) -> StackScene:
        """What the 3D view draws: the maps as shown (each with its own colour range, or the whole stack's with the
        movie palette), the line cut, the dispersion as shown (its colours and contrast)."""
        cube = self.shown_cube()
        lut = lookup_table(self.colormap_name, reverse=self.reversed_colours)
        levels = self._cube_levels() if self.movie_palette() else None
        rect, _unit = self._spatial_rect()
        sweep = self.dataset.sweep
        places, data = self.cut_places, self.dispersion.data
        dispersion = None
        if self._cut is not None and data is not None and len(places) > 1 and self.cut_shown():
            dispersion = (data, self.dispersion.extent, (float(places[0]), float(places[-1])),
                          tuple(self.dispersion.colorbar.levels()))
        return stack_scene_of(cube, self.v, self.stack_indices(), rect, lut,
                              lambda values: levels or self.map_levels(values),
                              float(self.v[self.slider.value()]) if len(self.v) else None, (sweep.name, sweep.unit),
                              self.cut() if dispersion is not None else None, dispersion)

    def refresh_3d(self, *_args) -> None:
        """The 3D view drawn again (the maps, the cut, the colours or the energy shown changed; its scene is made when
        it is drawn)."""
        if self._cut_ready:
            self.panel3d.view.refresh()

    def cut_shown(self) -> bool:
        """The line cut shown (*Line cut* ticked): its line, controls, dispersion and sheet in the 3D view."""
        check = getattr(self, "check_cut", None)
        return check is None or check.isChecked()

    def set_cut_shown(self, shown: bool) -> None:
        """*Line cut* on or off: off, the line on the map, its controls (Drift correction and the Fourier transform
        stay), the dispersion and its sheet in the 3D view go — the maps alone, the spectrum (against the energy or
        the gate) of the point clicked below the map; on, the cut again where it was."""
        shown = bool(shown)
        self.check_cut.blockSignals(True)
        self.check_cut.setChecked(shown)
        self.check_cut.blockSignals(False)
        for widget in (self.cut_controls, self.dispersion):
            widget.setVisible(shown)
        self.roi.setVisible(shown)
        if shown:
            self._update_cut()
        else:
            self._cut_index = None  # (the spectrum of the point clicked)
            self._update_spectrum()
            self.refresh_3d()
        self.active_plot_changed.emit()  # (the dispersion clicked last: the map's tools again)

    def set_3d_shown(self, shown: bool) -> None:
        """The 3D view shown (on the left) or hidden."""
        self.check_3d.blockSignals(True)
        self.check_3d.setChecked(bool(shown))
        self.check_3d.blockSignals(False)
        self.panel3d.setVisible(bool(shown))
        if not shown:
            self._view3d_active = False
        self.refresh_3d()
        self.active_plot_changed.emit()

    def picture_view(self) -> QtWidgets.QWidget | None:
        """The 3D view, when it was clicked last (Edit ▸ Copy, File ▸ Save As)."""
        view = self.panel3d.view if self._cut_ready else None
        return view if view is not None and self._view3d_active and view.isVisible() else None

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QtCore.QEvent.Type.MouseButtonPress and self._cut_ready:
            active = watched is self.panel3d.view
            if active != self._view3d_active:
                self._view3d_active = active
                self.active_plot_changed.emit()
        return super().eventFilter(watched, event)

    def place_quantity(self) -> tuple[str, str]:
        """(name, unit) of the places along the cut: q in q-space, the distance in real space."""
        return ("q" if self.q_space else "Distance"), self._spatial_rect()[1]

    def k_convention(self) -> str:
        """The q convention of a q-space stack ("2pi", "inverse"...)."""
        return str((self.dataset.metadata or {}).get(TRANSFORM_FORMAT, {}).get("k", "2pi"))

    # ================================================================ the maps as shown
    def map_normalisation(self) -> str:
        """Each map: a key of :data:`~yispm.processing.qpi.ENERGY_NORMALISATIONS`."""
        return self._map_norm

    def _map_note(self) -> str:
        return f"each map {ENERGY_NORMALISATIONS[self._map_norm][0]}"

    def cube(self) -> np.ndarray:
        """The signal shown (as a grid window's) with each map normalised (*Each map*; cached)."""
        cube = super().cube()
        if self._map_norm == "none":
            return cube
        if self._per_map is None or self._per_map[0] is not cube or self._per_map[1] != self._map_norm:
            self._per_map = (cube, self._map_norm, per_energy(cube, self._map_norm))
        return self._per_map[2]

    def unit(self) -> str:
        return "" if self._map_norm != "none" else super().unit()

    def label(self) -> str:
        name = super().label()
        return name if self._map_norm == "none" else f"{name} ({self._map_note()})"

    def _signal_steps(self) -> list[str]:
        return super()._signal_steps() + ([self._map_note()] if self._map_norm != "none" else [])

    def set_map_normalisation(self, kind: str) -> None:
        """Each map normalised (``kind``: :data:`~yispm.processing.qpi.ENERGY_NORMALISATIONS`); everything shown
        follows."""
        self.combo_maps.setCurrentIndex(list(ENERGY_NORMALISATIONS).index(kind) if kind in ENERGY_NORMALISATIONS
                                        else 0)

    def _on_map_normalisation_changed(self, index: int) -> None:
        self._map_norm = list(ENERGY_NORMALISATIONS)[index]
        self._on_channel_changed()  # (the map, the spectrum, the cut, the processing bar)

    def shown_cube(self) -> np.ndarray:
        """The maps as shown — the signal with the image processing of the maps (Smooth, Flatten...) —, rows ×
        columns × energy ascending (cached)."""
        cube = self.cube()
        if not self.history:
            return cube
        key = history_key(self.history)
        if self._shown is None or self._shown[0] is not cube or self._shown[1] != key:
            maps = np.stack([self.processed_map(k) for k in range(cube.shape[2])], axis=2)
            self._shown = (cube, key, maps)
        return self._shown[2]

    def _on_channel_changed(self) -> None:
        super()._on_channel_changed()
        self._update_cut()

    def set_history(self, steps: list) -> None:
        super().set_history(steps)
        self._update_cut()

    # ================================================================ the cut
    def default_cut(self) -> tuple[tuple[float, float], tuple[float, float]]:
        """In q-space along qx through q = 0, over half the frame (a transform kept to a q range: nearly all of it);
        in real space across the middle of the map."""
        (x0, y0, w, h), _unit = self._spatial_rect()
        if self.q_space:
            kept = float((self.dataset.metadata or {}).get(TRANSFORM_FORMAT, {}).get("q_max", 0) or 0) > 0
            half = (0.45 if kept else 0.25) * min(w, h)
            return (-half, 0.0), (half, 0.0)
        return (x0 + 0.05 * w, y0 + h / 2), (x0 + 0.95 * w, y0 + h / 2)

    def cut(self) -> tuple[tuple[float, float], tuple[float, float]]:
        """(start, end) of the line cut, in the map's axis units."""
        return self._cut if self._cut is not None else self.default_cut()

    def centred(self) -> bool:
        """The cut goes through q = 0 (q-space only)."""
        return self.q_space and self.check_centred.isChecked()

    def axis_centred(self) -> bool:
        """The places along the cut counted from its middle (−length/2 … +length/2): through q = 0, or *Symmetric
        axis* (the middle of the line its 0, wherever it is)."""
        return self.centred() or self.check_middle.isChecked()

    def _sync_middle(self) -> None:
        """*Symmetric axis* on (and fixed) through q = 0, else as chosen; *Average ±q* only with *Symmetric axis* on
        a line elsewhere (through q = 0 the cut is its own mirror image: |F(q)| = |F(−q)|)."""
        through = self.centred()
        self.check_middle.blockSignals(True)
        self.check_middle.setChecked(through or self._middle_wanted)
        self.check_middle.setEnabled(not through)
        self.check_middle.blockSignals(False)
        self.check_symmetric.setEnabled(self.axis_centred() and not through)

    def _on_middle_toggled(self, on: bool) -> None:
        self._middle_wanted = on
        self._sync_middle()
        self._update_cut()

    def _averaged(self) -> bool:
        """The cut averaged with its mirror image about its middle (*Average ±q*: a line not through q = 0)."""
        return self.q_space and self.axis_centred() and not self.centred() and self.check_symmetric.isChecked()

    def energy_normalisation(self) -> str:
        return list(ENERGY_NORMALISATIONS)[self.combo_energy.currentIndex()]

    def set_cut(self, start, end) -> None:
        """The line cut from ``start`` to ``end`` (axis units); the dispersion follows."""
        start, end = (float(start[0]), float(start[1])), (float(end[0]), float(end[1]))
        if self.centred():
            middle = ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
            start = (start[0] - middle[0], start[1] - middle[1])
            end = (end[0] - middle[0], end[1] - middle[1])
        self._moving = True
        try:
            handles = self.roi.getHandles()
            self.roi.movePoint(handles[0], QtCore.QPointF(*start), finish=False)
            self.roi.movePoint(handles[1], QtCore.QPointF(*end), finish=False)
        finally:
            self._moving = False
        self._cut = (start, end)
        self._show_angle()
        self._update_cut()

    def _roi_points(self) -> tuple[tuple[float, float], tuple[float, float]]:
        points = [self.roi.mapToParent(handle.pos()) for handle in self.roi.getHandles()]
        return (points[0].x(), points[0].y()), (points[1].x(), points[1].y())

    def _on_roi_changed(self, *_args) -> None:
        if self._moving or not self._cut_ready:
            return
        start, end = self._roi_points()
        if self.centred():  # the end dragged moves the other one to its mirror image; the line dragged: back on 0
            old_start, old_end = self.cut()
            moved_start = not np.allclose(start, old_start, rtol=0, atol=1e-12 * max(1.0, abs(start[0])))
            moved_end = not np.allclose(end, old_end, rtol=0, atol=1e-12 * max(1.0, abs(end[0])))
            if moved_start and not moved_end:
                end = (-start[0], -start[1])
            elif moved_end and not moved_start:
                start = (-end[0], -end[1])
            self.set_cut(start, end)
            return
        self._cut = (start, end)
        self._show_angle()
        self._update_cut()

    def _show_angle(self) -> None:
        (x0, y0), (x1, y1) = self.cut()
        self.spin_angle.blockSignals(True)
        self.spin_angle.setValue(math.degrees(math.atan2(y1 - y0, x1 - x0)) if (x1, y1) != (x0, y0) else 0.0)
        self.spin_angle.blockSignals(False)
        _name, unit = self.place_quantity()
        self.length_label.setText(f"Length: {format_quantity(math.hypot(x1 - x0, y1 - y0), unit, 3)}")

    def _on_angle_changed(self, degrees: float) -> None:
        """The cut turned to ``degrees`` about its middle (q = 0 when it goes through it), its length kept."""
        (x0, y0), (x1, y1) = self.cut()
        half = math.hypot(x1 - x0, y1 - y0) / 2
        cx, cy = (0.0, 0.0) if self.centred() else ((x0 + x1) / 2, (y0 + y1) / 2)
        a = math.radians(degrees)
        self.set_cut((cx - half * math.cos(a), cy - half * math.sin(a)), (cx + half * math.cos(a),
                                                                           cy + half * math.sin(a)))

    def _on_centred_toggled(self, on: bool) -> None:
        self._sync_middle()
        self.set_cut(*self.cut())  # (through q = 0: moved there)

    def _update_cut(self, *_args) -> None:
        """The cut along the line, the dispersion and its lines again (*Line cut* off: when it is on again)."""
        if not self._cut_ready or not self.cut_shown():
            return
        start, end = self.cut()
        rect, _unit = self._spatial_rect()
        places, values = line_cut(self.shown_cube(), rect, start, end, self.spin_width.value(),
                                  centred=self.axis_centred())
        if self._averaged():
            values = symmetric_cut(values)
        self.cut_places, self.cut_values = places, values
        grid, pick = even_rows(self.v)
        self._rows = (grid, pick)
        shown = per_energy(values, self.energy_normalisation())
        image = shown[:, pick].T[::-1]  # (rows: the energy, the highest on top)
        (x0, width), (y0, height) = pixel_span(places), pixel_span(grid)
        self.dispersion.set_image(image, (x0, y0, width, height))
        self.dispersion.set_axis_ranges((places[0], places[-1]), (grid[0], grid[-1]))
        sweep = self.dataset.sweep
        self.dispersion.set_labels(self.place_quantity(), (sweep.name, sweep.unit), self.dispersion_quantity())
        finite = self.v[np.isfinite(self.v)]
        self.energy_line.setBounds((float(finite.min()), float(finite.max())) if finite.size else (None, None))
        self.place_line.setBounds((float(places[0]), float(places[-1])))
        self._show_lines()
        if self._cut_index is not None:
            self._cut_index = self._place_index()
            self._update_spectrum()
        self.refresh_3d()

    def dispersion_quantity(self) -> tuple[str, str]:
        """(name, unit) of the values of the dispersion: the maps' (the signal with their processing, e.g. a
        derivative), or normalised at each energy."""
        name, unit = self.displayed_quantity()
        if self.energy_normalisation() == "none":
            return name, unit
        return f"{name} (each {self.axis_word} {ENERGY_NORMALISATIONS[self.energy_normalisation()][0]})", ""

    def _place_index(self) -> int:
        return int(round(self._place_t * (len(self.cut_places) - 1))) if len(self.cut_places) else 0

    def _show_lines(self) -> None:
        """The red line at the energy of the map, the blue one at the place chosen on the cut."""
        places = self.cut_places
        for line, value in ((self.energy_line, self.v[self.slider.value()] if len(self.v) else 0.0),
                            (self.place_line, places[0] + self._place_t * (places[-1] - places[0])
                             if len(places) else 0.0)):
            line.blockSignals(True)
            line.setValue(float(value))
            line.blockSignals(False)

    def cut_point(self, index: int) -> tuple[float, float]:
        """Where place ``index`` of the cut is on the map (axis units)."""
        (x0, y0), (x1, y1) = self.cut()
        t = index / (len(self.cut_places) - 1) if len(self.cut_places) > 1 else 0.5
        return x0 + t * (x1 - x0), y0 + t * (y1 - y0)

    # -- the lines of the dispersion, clicks
    def _on_sweep_changed(self, index: int, keep_levels: bool | None = None) -> None:
        super()._on_sweep_changed(index, keep_levels)
        if self._cut_ready:
            self._show_lines()

    def _on_energy_line_moved(self) -> None:
        index = int(np.nanargmin(np.abs(self.v - self.energy_line.value())))
        if index != self.slider.value():
            self.slider.setValue(index)

    def _on_place_line_moved(self) -> None:
        places = self.cut_places
        if len(places) < 2:
            return
        self._place_t = float(np.clip((self.place_line.value() - places[0]) / (places[-1] - places[0]), 0.0, 1.0))
        self._cut_index = self._place_index()
        self._update_spectrum()

    def _on_dispersion_clicked(self, row: int, col: int) -> None:
        grid, pick = self._rows
        if not len(grid) or not len(self.cut_places):
            return
        self.slider.setValue(int(pick[len(grid) - 1 - row]))
        self._place_t = col / (len(self.cut_places) - 1) if len(self.cut_places) > 1 else 0.5
        self._cut_index = self._place_index()
        self._show_lines()
        self._update_spectrum()

    def _on_dispersion_hover(self, hit) -> None:
        if self.measurement is not None:
            return
        if hit is None:
            self.readout.setText(" ")
            return
        _x, _y, row, col, value = hit
        grid, pick = self._rows
        name, unit = self.place_quantity()
        sweep = self.dataset.sweep
        energy = self.v[pick[len(grid) - 1 - row]]
        label, value_unit = self.dispersion_quantity()
        self.readout.setText(f"{name} = {format_quantity(float(self.cut_places[col]), unit, 4)}   {sweep.name} = "
                             f"{format_quantity(float(energy), sweep.unit, 4)}   {label} = "
                             f"{format_quantity(value, value_unit)}   (click: this {self.axis_word} and this place)")

    def _on_hover(self, hit) -> None:
        if not self.q_space or hit is None or self.measurement is not None:
            super()._on_hover(hit)
            return
        x, y, row, col, value = hit
        unit = self._spatial_rect()[1]
        q = math.hypot(x, y)
        text = (f"qx = {format_quantity(x, unit, 4)}   qy = {format_quantity(y, unit, 4)}   |q| = "
                f"{format_quantity(q, unit, 4)}")
        factor = {"2pi": 2 * math.pi, "pi": math.pi}.get(self.k_convention(), 1.0)
        if q > 0 and unit.startswith("1/"):
            text += f"   λ = {factor / q:.4g} {unit[2:]}"
        name, value_unit = self.displayed_quantity()  # (the map's value: e.g. its derivative)
        self.readout.setText(f"{text}   [{row}, {col}]   {name} = {format_quantity(value, value_unit)}")

    # -- the spectrum: of the point clicked on the map, or of a place on the cut
    def _on_map_clicked(self, row: int, col: int) -> None:
        self._cut_index = None
        super()._on_map_clicked(row, col)

    def _update_spectrum(self) -> None:
        index = self._cut_index if self._cut_ready else None
        if index is None or index >= len(self.cut_places):
            super()._update_spectrum()
            return
        x, y = self.cut_point(index)
        rows, cols = self.dataset.shape[:2]
        row, col = self.map.pixel_coordinates(QtCore.QPointF(x, y)) if self.map.data is not None else (0, 0)
        self.selected = (int(np.clip(round(row), 0, rows - 1)), int(np.clip(round(col), 0, cols - 1)))
        self.curve.setData(self.v, self.cut_values[index])
        self.marker.setData([x], [y])
        name, unit = self.place_quantity()
        self.spectrum.setTitle(f"Spectrum on the cut at {name} = {format_quantity(float(self.cut_places[index]), unit, 4)}",
                               size=f"{figure_pt(9)}pt")
        self.curves_drawn(self.spectrum)
        self._update_topography_marker()
        if self.expanded is not None:
            self.expanded.refresh_overlays()

    # ================================================================ new windows
    def cut_state(self) -> dict:
        """The display of a window of the cut: this window's palette, its energy at the profile cut."""
        grid = self.v
        return {"colormap": self.colormap_name, "palette": colormap_state(self.colormap_name),
                "reverse": self.reversed_colours, "position": self._place_index(),
                "sweep_index": int(self.slider.value()) if len(grid) else 0}

    def cut_dataset(self) -> GridData:
        """The dispersion as shown (the cut, ±q averaged, each energy normalised) as a line spectroscopy."""
        start, end = self.cut()
        steps = [f"cut {self.spin_width.value()} px wide"]
        if self.axis_centred() and not self.centred():
            steps.append("axis from the middle of the line (0 there)")
        if self._averaged():
            steps.append("averaged with its mirror image about its middle (±q)")
        if self.energy_normalisation() != "none":
            steps.append(f"each {self.axis_word} {ENERGY_NORMALISATIONS[self.energy_normalisation()][0]}")
        earlier = self.processing_text()
        processing = " → ".join(t for t in (earlier, *steps) if t)
        positions = None
        ds = self.dataset
        if not self.q_space and ds.x_size > 0 and ds.y_size > 0 and ds.xy_unit == "m":
            (x0, y0, w, h), _unit = self._spatial_rect()
            positions = np.array([to_sample(frame_of(ds), (x - x0) / w, (y - y0) / h)
                                  for x, y in (self.cut_point(k) for k in range(len(self.cut_places)))])
        values = per_energy(self.cut_values, self.energy_normalisation())
        return cut_dataset(ds, self.cut_places, values, self.v, self.dispersion_quantity(), start, end,
                           self.spin_width.value(), self.centred(), processing, positions)

    def open_cut(self) -> GridData:
        """Open cut (and Create window under the dispersion): the dispersion in a line spectroscopy window of its
        own."""
        dataset = self.cut_dataset()
        self.open_with_state.emit(dataset, self.cut_state())
        return dataset

    def stack3d_dataset(self) -> tuple[GridData, dict]:
        """The 3D view as a window of its own (Create window under it; :class:`.stack3d_window.Stack3DWindow`): the
        maps as shown (their processing, *Each map*), the frame they are drawn over, the line cut and how its
        dispersion is shown, the colour scale of the maps; and the window's display (palette, the 3D view's angles,
        zoom, maps drawn...)."""
        ds = self.dataset
        sweep = ds.sweep
        name, unit = self.displayed_quantity()
        rect, xy_unit = self._spatial_rect()
        (sx, sy), (ex, ey) = self.cut()
        levels = self._cube_levels() if self.movie_palette() else None
        view = {"from": ds.name, "rect": [float(v) for v in rect], "unit": xy_unit, "robust": bool(self.robust_maps),
                "levels": [float(v) for v in levels] if levels is not None else None,
                "current": int(self.slider.value()), "place": list(self.place_quantity()),
                "cut": {"start": [float(sx), float(sy)], "end": [float(ex), float(ey)], "width": self.spin_width.value(),
                        "centred": self.axis_centred(), "averaged": self._averaged(),
                        "normalisation": self.energy_normalisation(),
                        "levels": [float(v) for v in self.dispersion.colorbar.levels()]} if self.cut_shown() else {}}
        processing = " → ".join(t for t in (self.earlier_processing(), self.processing_text()) if t)
        info = {"3D view of": ds.name, sweep.name: f"{len(self.v)} values", "Signal": f"{name} ({unit})" if unit
                else name}
        if processing:
            info["Processing"] = processing
        info.update({k: v for k, v in ds.info.items() if k not in info and not k.startswith("Note")})
        channel = Channel(name=name, unit=unit, data=self.shown_cube(),
                          meta={"Processing": processing} if processing else {})
        dataset = GridData(name=f"{ds.name} (3D view)", source_path=ds.source_path, source_format=STACK3D_FORMAT,
                           channels=[channel], metadata={STACK3D_FORMAT: view}, info=info,
                           sweep=Axis(name=sweep.name, unit=sweep.unit, values=np.array(self.v, dtype=float)),
                           x_size=ds.x_size, y_size=ds.y_size, x_offset=ds.x_offset, y_offset=ds.y_offset,
                           angle=ds.angle, xy_unit=ds.xy_unit)
        state = {"colormap": self.colormap_name, "palette": colormap_state(self.colormap_name),
                 "reverse": self.reversed_colours, "stack3d": self.panel3d.settings.to_dict()}
        return dataset, state

    def open_3d_window(self) -> GridData:
        """Create window under the 3D view: the 3D view as it is in a window of its own (:meth:`stack3d_dataset`)."""
        dataset, state = self.stack3d_dataset()
        self.open_with_state.emit(dataset, state)
        return dataset

    def transform_source(self) -> tuple[np.ndarray, tuple[str, str]]:
        """The maps the Fourier transform takes: as shown (their processing, e.g. a derivative, included), and their
        (name, unit)."""
        return self.shown_cube(), self.displayed_quantity()

    def fourier_transform(self, settings: QPISettings, progress=None) -> GridData:
        """The QPI stack of the maps as shown (:func:`~yispm.processing.qpi.qpi_transform`)."""
        cube, signal = self.transform_source()
        processing = "; ".join(t for t in (str(self.dataset.info.get("Processing", "")), self.processing_text()) if t)
        stack = dataclasses.replace(self.dataset, sweep=Axis(name=self.dataset.sweep.name,
                                                             unit=self.dataset.sweep.unit, values=self.v),
                                    info={**self.dataset.info, **({"Processing": processing} if processing else {})})
        return qpi_transform(stack, settings, progress, cube=cube, signal=signal)

    def fourier_transform_dialog(self) -> GridData | None:
        """Fourier transform (QPI)...: the settings, then the QPI stack in a new window (progress shown; Cancel
        stops)."""
        from .qpi_dialog import QPITransformDialog  # here: the dialogs build on the windows

        dialog = QPITransformDialog(store=self.store, parent=self.window(), step=pixel_step(self.dataset),
                                    title=self.transform_title, axis=self.axis_word)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return None
            settings = dialog.settings()
        finally:
            dialog.deleteLater()
        count = len(self.v)
        progress = QtWidgets.QProgressDialog("Fourier transform of each map...", "Cancel", 0, count, self.window())
        progress.setWindowTitle(self.transform_title)
        progress.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(400)

        def step(done: int, total: int) -> bool:
            progress.setValue(done)
            QtWidgets.QApplication.processEvents()
            return not progress.wasCanceled()

        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            dataset = self.fourier_transform(settings, step)
        except Cancelled:
            return None
        except ValueError as exc:
            QtWidgets.QApplication.restoreOverrideCursor()
            QtWidgets.QMessageBox.warning(self.window(), self.transform_title, str(exc))
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
            return None
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
            progress.close()
            progress.deleteLater()
        state = {"colormap": self.colormap_name, "palette": colormap_state(self.colormap_name),
                 "reverse": self.reversed_colours, "sweep_index": int(self.slider.value()),
                 "stack3d": self.stack3d_state()}
        self.open_with_state.emit(dataset, state)
        return dataset

    def drift_corrected(self, settings: "drift.DriftSettings", reference: np.ndarray,
                        progress=None) -> tuple[GridData, dict]:
        """The stack (every channel) corrected for drift (:func:`~yispm.processing.drift.correct_stack`), the maps
        aligned on the map shown; what was done noted in its Info."""
        ds = self.dataset
        index = int(self.order[self.slider.value()]) if len(self.order) else 0
        corrected, found = drift.correct_stack(ds, reference, settings, index, progress)
        rows, cols, _ = ds.shape
        metres = ds.x_size / cols if ds.x_size > 0 and ds.xy_unit == "m" else None
        pixel, unit = (metres / 1e-9, "nm") if metres else (1.0, "px")
        notes = {"Drift correction": settings.text(pixel, unit)}
        shifts = [float(np.hypot(*shift)) for shift in found["shifts"]]
        if settings.align and not settings.single and shifts:
            notes["Drift: largest shift"] = f"{max(shifts) * pixel:.3g} {unit}"
        if found["peaks"]:
            notes["Drift: Bragg peaks (transform pixels)"] = "; ".join(f"({kx:.3f}, {ky:.3f})"
                                                                      for kx, ky in found["peaks"])
            notes["Drift: largest displacement"] = f"{found['displacement'] * pixel:.3g} {unit}"
        r0, r1, c0, c1 = found["area"]
        if (r1 - r0, c1 - c0) != (rows, cols):
            notes["Drift: area kept"] = f"{c1 - c0}×{r1 - r0} of {cols}×{rows} pixels"
        info = {**corrected.info, **notes}
        metadata = {**(corrected.metadata or {}), "Drift correction": {
            **dataclasses.asdict(settings), "shifts (pixels)": [list(s) for s in found["shifts"]], "area": found["area"],
            "reference map": index}}
        return dataclasses.replace(corrected, info=info, metadata=metadata), found

    def drift_correction_dialog(self) -> GridData | None:
        """Drift correction...: the reference and the corrections chosen (:class:`.drift_dialog.DriftCorrectionDialog`),
        then the corrected stack in a new window, shown as this one (progress shown; Cancel stops)."""
        from .drift_dialog import DriftCorrectionDialog  # here: the dialog builds on the windows

        dialog = DriftCorrectionDialog(self, parent=self.window())
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return None
            settings, reference = dialog.settings(), dialog.reference()
        finally:
            dialog.deleteLater()
        progress = QtWidgets.QProgressDialog("Drift correction of each map...", "Cancel", 0, len(self.v), self.window())
        progress.setWindowTitle("Drift correction")
        progress.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(400)

        def step(done: int, total: int) -> bool:
            progress.setValue(done)
            QtWidgets.QApplication.processEvents()
            return not progress.wasCanceled()

        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            corrected, _found = self.drift_corrected(settings, reference, step)
        except drift.Cancelled:
            return None
        except ValueError as exc:
            QtWidgets.QApplication.restoreOverrideCursor()
            QtWidgets.QMessageBox.warning(self.window(), "Drift correction", str(exc))
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
            return None
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
            progress.close()
            progress.deleteLater()
        state = self.view_state()
        for key in ("map", "expanded"):  # (another frame: its own zoom and colour range)
            state.pop(key, None)
        self.open_with_state.emit(corrected, state)
        return corrected

    def mirrored(self, kind: str) -> tuple[GridData, dict]:
        """Mirror (horizontal: left ↔ right, vertical: top ↔ bottom): as a grid window's — the stack as displayed,
        the processing of its maps taken again —, the new window shown as this one: its line cut mirrored with the
        maps, *Each energy* and the 3D view kept.  In q-space the mirror is about q = 0, exactly (qx → −qx or
        qy → −qy): the frame's centre is mirrored too, so that q = 0 stays on its pixel."""
        stack, state = super().mirrored(kind)
        (x0, y0, w, h), unit = self._spatial_rect()
        about_zero = self.q_space and unit != "px"
        cx, cy = (0.0, 0.0) if about_zero else (x0 + w / 2, y0 + h / 2)
        if about_zero:
            stack = dataclasses.replace(stack, **({"x_offset": -stack.x_offset} if kind == "horizontal"
                                                  else {"y_offset": -stack.y_offset}))

        def flipped(point) -> list[float]:
            x, y = (float(v) for v in point)
            return [2 * cx - x, y] if kind == "horizontal" else [x, 2 * cy - y]

        full = self.view_state()
        cut = {key: value for key, value in full["qpi_cut"].items() if key != "dispersion"}  # (its own range)
        cut["start"], cut["end"] = flipped(cut["start"]), flipped(cut["end"])
        state.update(qpi_cut=cut, stack3d=full["stack3d"])
        return stack, state

    def map_dataset(self, index: int | None = None, levels: tuple[float, float] | None = None):
        """The map as an image (Create window under the map, or under a map of the expanded mode): as a grid
        window's; in q-space the image has the axes qx, qy (centred on q = 0)."""
        image, state = super().map_dataset(index, levels)
        if self.q_space:
            (x0, y0, w, h), unit = self._spatial_rect()
            rows, cols = image.channels[0].data.shape
            axes = [Axis(name="qx", unit=unit, values=x0 + (np.arange(cols) + 0.5) * w / cols),
                    Axis(name="qy", unit=unit, values=y0 + (np.arange(rows) + 0.5) * h / rows)]
            image = dataclasses.replace(image, axes=axes, x_size=0.0, y_size=0.0, x_offset=0.0, y_offset=0.0)
        return image, state

    # ================================================================ copying, saving
    def data_text(self, plot, digits: int = 6, header: bool = True) -> tuple[str, str]:
        """The dispersion as shown (rows: the energy from high to low), the spectrum on the cut, or as a grid's."""
        sweep = self.dataset.sweep
        name, unit = self.place_quantity()
        if plot is self.dispersion:
            label, value_unit = self.dispersion_quantity()
            text, shown_unit = matrix_text(self.dispersion.data, value_unit, digits)
            rows, cols = self.dispersion.data.shape
            return text, (f"{rows}×{cols} cut of {label} in {shown_unit or 'relative units'} (rows: {sweep.name} from "
                          f"high to low, columns: {name.lower()} along the cut)")
        if plot is self.spectrum and self._cut_index is not None and self._cut_index < len(self.cut_places):
            columns = [(sweep.name, sweep.unit, self.v), (*self.displayed_quantity(), self.cut_values[self._cut_index])]
            place = format_quantity(float(self.cut_places[self._cut_index]), unit, 4)
            return curve_data(columns, f"spectrum on the cut at {name} = {place}", digits, header)
        return super().data_text(plot, digits, header)

    def export_details(self, plot) -> dict[str, str]:
        details = super().export_details(plot)
        if plot is self.dispersion:
            (x0, y0), (x1, y1) = self.cut()
            _name, unit = self.place_quantity()
            details.pop(self.dataset.sweep.name, None)
            details["Cut"] = (f"from ({format_quantity(x0, unit, 5)}, {format_quantity(y0, unit, 5)}) to "
                              f"({format_quantity(x1, unit, 5)}, {format_quantity(y1, unit, 5)}), "
                              f"{self.spin_width.value()} px wide")
        return details

    # ================================================================ display settings
    def set_colormap(self, name: str) -> None:
        super().set_colormap(name)
        self.dispersion.set_colormap(name)
        self.refresh_3d()

    def set_colours_reversed(self, reverse: bool) -> None:
        super().set_colours_reversed(reverse)
        self.dispersion.set_reversed(self.reversed_colours)
        self.refresh_3d()

    def apply_representation(self, settings) -> None:
        super().apply_representation(settings)
        self._update_cut()

    def set_expanded(self, on: bool, state: dict | None = None) -> None:
        """As a grid window's: the maps at several energies (gate voltages), in real space or q-space, side by side
        to compare them; the line cut's controls, *Line cut* and *3D view* hidden meanwhile (neither is drawn
        there)."""
        super().set_expanded(on, state)
        if self._cut_ready:
            for widget in (self.cut_bar, self.check_cut, self.check_3d):
                widget.setVisible(not on)

    def processed_dataset(self):
        """As a grid window's; with *Each map*, the maps normalised in the new first channel (named so)."""
        dataset, state = super().processed_dataset()
        if self._map_norm == "none":
            return dataset, state
        first = dataset.channels[0]
        channels = [dataclasses.replace(first, name=f"{first.name} ({self._map_note()})"), *dataset.channels[1:]]
        state.update(channel=channels[0].name, map_normalisation="none")  # (already in the data)
        return dataclasses.replace(dataset, channels=channels), state

    def view_state(self) -> dict:
        state = super().view_state()
        state["map_normalisation"] = self._map_norm
        start, end = self.cut()
        state["qpi_cut"] = {"start": list(start), "end": list(end), "width": self.spin_width.value(),
                            "centred": self.check_centred.isChecked(), "symmetric": self.check_symmetric.isChecked(),
                            "middle": self._middle_wanted, "energy": self.energy_normalisation(), "place": self._place_t,
                            "on_cut": self._cut_index is not None, "dispersion": self.dispersion.view_state(),
                            "shown": self.cut_shown()}
        state["stack3d"] = self.stack3d_state()
        return state

    def stack3d_state(self) -> dict:
        """The 3D view: shown or not, and its settings (angles, zoom, maps drawn...)."""
        return {"shown": self.check_3d.isChecked(), **self.panel3d.settings.to_dict()}

    def apply_view_state(self, state: dict) -> None:
        kind = state.get("map_normalisation", "none")
        self.combo_maps.blockSignals(True)  # (shown with the rest by the grid window's state)
        self.set_map_normalisation(kind)
        self.combo_maps.blockSignals(False)
        self._map_norm = list(ENERGY_NORMALISATIONS)[self.combo_maps.currentIndex()]
        super().apply_view_state(state)
        view3d = state.get("stack3d")
        if view3d:
            self.panel3d.set_settings(Stack3DSettings.from_dict(view3d))
            self.set_3d_shown(bool(view3d.get("shown", True)))
        cut = state.get("qpi_cut")
        if not cut:
            return
        if cut.get("shown", True) and not self.cut_shown():  # (the cut drawn again: on first)
            self.set_cut_shown(True)
        for widget, value in ((self.spin_width, int(cut.get("width", DEFAULT_WIDTH))),):
            widget.blockSignals(True)
            widget.setValue(value)
            widget.blockSignals(False)
        for check, key in ((self.check_centred, "centred"), (self.check_symmetric, "symmetric")):
            check.blockSignals(True)
            check.setChecked(bool(cut.get(key, check.isChecked())))
            check.blockSignals(False)
        self._middle_wanted = bool(cut.get("middle", False))
        self._sync_middle()
        energy = cut.get("energy", "none")
        self.combo_energy.blockSignals(True)
        self.combo_energy.setCurrentIndex(list(ENERGY_NORMALISATIONS).index(energy)
                                          if energy in ENERGY_NORMALISATIONS else 0)
        self.combo_energy.blockSignals(False)
        self._place_t = float(np.clip(cut.get("place", 0.5), 0.0, 1.0))
        start, end = cut.get("start"), cut.get("end")
        (x0, y0, w, h), _unit = self._spatial_rect()

        def inside(point) -> bool:
            return x0 <= point[0] <= x0 + w and y0 <= point[1] <= y0 + h

        # (a window made of a part of this one, e.g. a zoom: a line off its map is drawn again where it starts)
        if start and end and (inside(start) or inside(end)):
            self.set_cut(start, end)
        else:
            self.set_cut(*self.default_cut())
        if cut.get("on_cut"):
            self._cut_index = self._place_index()
            self._show_lines()
            self._update_spectrum()
        self.dispersion.apply_view_state(cut.get("dispersion", {}))
        if not cut.get("shown", True):
            self.set_cut_shown(False)


class DispersionWindow(LineWindow):
    """A line cut of a QPI window (Open cut): the signal against the place along the line (q, or the distance)
    and the energy — a line spectroscopy window whose map fills its room (a few energies over many places)."""

    square_points = False
    lockin_offered = False  # (a cut of a QPI stack)
    x_offset_supported = False  # (its energies: those of the stack, corrected in the grid's window if need be)

    def __init__(self, dataset: GridData, parent=None, reverse: bool = False):
        super().__init__(dataset, parent, reverse)
        if dataset.line_axis is not None and dataset.line_axis.name == "q":
            self.profile.zero_marker_x = True  # (the profile against q: q = 0 matters)
            self.map.set_scale_bar(None)
