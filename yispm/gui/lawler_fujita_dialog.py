# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Advanced process ▸ Lawler–Fujita correction: the distortions of an atomically resolved image (topography, dI/dV,
current...) removed from its lattice (:mod:`yispm.processing.lawler_fujita`), in a window of its own beside the image
window it was opened from (which is not changed; the window keeps a copy of the image).

* **Reference**: the channel whose lattice gives the correction (the topography at first, when the file has one), as
  shown in its window (its processing) or as measured.
* **Bragg peaks**: the two strongest of different directions, found in the Fourier transform of the reference and set
  to the lattice's mean wave vector; a click on *FFT before* chooses another (the peak *Click chooses*); **σ**: the
  width over which the lattice phase is averaged (2 lattice periods at first).
* **Lattice after correction**: as measured (only the slow distortions removed) or an ideal square / hexagonal
  lattice of the constant *a* and *orientation* chosen (the calibration and the angle of the scan axes corrected too).
* The pictures: the image and the corrected image (the colour scale of the image window: from the lowest to the
  highest value, heights in relative Z), their Fourier transforms (the Bragg peaks measured — circles — and
  after correction — crosses), and the **displacement field** — |u| with arrows (where the lattice is displaced),
  ux, uy, the lattice phases φ₁, φ₂, the strains ε_xx, ε_yy, ε_xy and the rotation of the distortion.  Each has
  **Create window** in its corner, shown while the mouse is over it (user's wish: no button always shown): the image
  as shown, the corrected image (every channel of the file corrected alike — the corrected topography and dI/dV maps
  are ready for QPI data analysis), the two transforms (qx, qy), the displacement field (every quantity a channel).
* **Other image windows**: the windows ticked corrected too — with this displacement field (the same scan: e.g. its
  other channels saved in other files), or each from its own reference onto the same lattice (maps measured one after
  the other; aligned on this image first).
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Callable

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import Axis, Channel, ImageData
from ..core.units import format_quantity
from ..processing import drift
from ..processing import lawler_fujita as lf
from ..processing.drift import measured_area
from ..processing.qpi import topography_channel
from .colormaps import colormap_state
from .data_windows import ImagePlot, add_map_create_window_button, open_plot_map, relative_z_offset

PEAK_PENS = (pg.mkPen((0, 220, 255), width=2), pg.mkPen((255, 80, 200), width=2), pg.mkPen((255, 210, 0), width=2))
IDEAL_PEN = pg.mkPen((60, 230, 60), width=2)
ARROW_PEN = pg.mkPen((255, 255, 255), width=1.5)
ARROWS = 16  # arrows across the larger side of the displacement field
SETTINGS_WIDTH = (330, 640)  # the settings column: as wide as its contents within these (px; longer names wrap)
GOOD, BAD = "#1d7a1d", "#c0262d"  # the lattice check: one lattice, or not
# The quantities of the displacement field: key -> (name, unit kind: "length", "rad" or "")
FIELD_QUANTITIES: dict[str, tuple[str, str]] = {
    "magnitude": ("|u|", "length"), "ux": ("ux", "length"), "uy": ("uy", "length"),
    "phase1": ("φ₁ (lattice phase, peak 1)", "rad"), "phase2": ("φ₂ (lattice phase, peak 2)", "rad"),
    "phase3": ("φ₃ (lattice phase, peak 3)", "rad"),
    "exx": ("ε_xx (strain)", ""), "eyy": ("ε_yy (strain)", ""), "exy": ("ε_xy (shear strain)", ""),
    "rotation": ("rotation ω", "rad")}


class _Panel(QtWidgets.QWidget):
    """A picture of the window: its title and the map, with *Create window* (``create()``) in its corner beside its
    "A" button, shown only while the mouse is over it (user's wish).  ``robust``: the colour scale without the 0.5 %
    most extreme values (the transforms: q = 0; the displacement field: its edges), else from the lowest to the highest
    value, as image windows."""

    def __init__(self, title: str, create: Callable[[], object], tooltip: str, robust: bool = True):
        super().__init__()
        self.title = QtWidgets.QLabel(f"<b>{title}</b>")
        self.plot = ImagePlot()
        self.plot.robust = robust
        self.plot.setMinimumSize(220, 200)
        add_map_create_window_button(self.plot, create, tooltip)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)
        self.header = QtWidgets.QHBoxLayout()
        self.header.addWidget(self.title)
        self.header.addStretch(1)
        layout.addLayout(self.header)
        layout.addWidget(self.plot, 1)


class LawlerFujitaDialog(QtWidgets.QDialog):
    """The Lawler–Fujita correction of an image window (see the module's description)."""

    open_dataset = QtCore.Signal(object, dict)  # a window to open: (dataset, its display settings)
    status = QtCore.Signal(str)

    def __init__(self, window, others: Callable[[], list] | None = None, parent=None):
        """``window``: the image window; ``others()``: the other image windows of the workspace."""
        super().__init__(parent)
        self.window = window
        self._others = others or (lambda: [])
        ds: ImageData = window.dataset
        self.dataset = ds
        self.setWindowTitle(f"Lawler–Fujita correction — {ds.name}")
        rows, cols = ds.shape
        self.shape = (rows, cols)
        physical = ds.x_size > 0 and ds.y_size > 0 and not ds.axes and ds.xy_unit == "m"
        self.unit = "nm" if physical else "px"
        self.factor = 1e-9 if physical else 1.0  # metres per unit (nm), for the windows made
        self.step = (ds.y_size / rows / 1e-9, ds.x_size / cols / 1e-9) if physical else (1.0, 1.0)
        self.history = [dict(s) if isinstance(s, dict) else s for s in getattr(window, "history", [])]
        self.processed = [np.array(window.processed_data(k), dtype=float) for k in range(len(ds.channels))]
        self.result: lf.LFResult | None = None
        self.peaks: list[tuple[float, float]] = []

        # ---- settings
        self.combo_reference = QtWidgets.QComboBox()
        self.combo_reference.addItems(ds.channel_labels())
        topography = topography_channel(ds)
        reference = ds.channels.index(topography) if topography is not None else window.combo_channel.currentIndex()
        self.combo_reference.setCurrentIndex(reference)
        self.combo_reference.setToolTip("The channel whose atomic lattice gives the correction (the topography is "
                                        "best); every channel is corrected alike")
        self.check_processed = QtWidgets.QCheckBox("As shown (with the window's processing)")
        self.check_processed.setChecked(True)
        self.check_processed.setToolTip("The reference with the processing of its window (plane, flatten...); off: "
                                        "as measured.  The corrected windows keep that processing either way.")
        self.label_peaks = QtWidgets.QLabel()
        self.label_peaks.setWordWrap(True)
        self.label_peaks.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.label_check = QtWidgets.QLabel()  # (the lattice check: one lattice or not)
        self.label_check.setWordWrap(True)
        self.radio_peak = (QtWidgets.QRadioButton("1"), QtWidgets.QRadioButton("2"), QtWidgets.QRadioButton("3"))
        self.radio_peak[0].setChecked(True)
        self.check_three = QtWidgets.QCheckBox("3 Bragg peaks (hexagonal lattice)")
        self.check_three.setToolTip("A hexagonal lattice: its three Bragg directions used together (the displacement "
                                    "by least squares: its symmetry whole) — the third found at Q₁ ∓ Q₂, or clicked "
                                    "(peak 3)")
        self.btn_find = QtWidgets.QPushButton("Find peaks")
        self.btn_find.setToolTip("The two strongest Bragg peaks of different directions, again")
        self.spin_sigma = self._spin(0.0, 1e4, 3, f" {self.unit}", "Width of the Gaussian over which the lattice phase "
                                     "is averaged: shorter follows faster distortions, longer is less noisy")
        self.label_sigma = QtWidgets.QLabel()
        self.combo_lattice = QtWidgets.QComboBox()
        for key, name in lf.LATTICES.items():
            self.combo_lattice.addItem(name, key)
        self.combo_lattice.setToolTip("The lattice after correction: as measured (only the slow distortions "
                                      "removed), or an ideal lattice of the constant and orientation chosen (the "
                                      "scanner's calibration and the angle of its axes corrected too)")
        self.spin_constant = self._spin(0.0, 1e6, 4, f" {self.unit}", "The constant a of the ideal lattice (square: "
                                        "2π/|Q|; hexagonal: 4π/(√3|Q|))")
        self.spin_angle = self._spin(-180.0, 180.0, 2, "°", "The direction of a Bragg peak of the ideal lattice, "
                                     "counter-clockwise from qx")
        self.btn_measured = QtWidgets.QPushButton("From the image")
        self.btn_measured.setToolTip("The constant and orientation of the lattice measured")
        self.label_result = QtWidgets.QLabel()
        self.label_result.setWordWrap(True)
        self.label_result.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.check_crop = QtWidgets.QCheckBox("Cut to the area with data")
        self.check_crop.setToolTip("The corrected windows cut to the rectangle where every pixel has data (off: the "
                                   "frame of the image kept — better for maps of a QPI stack)")

        self.list_others = QtWidgets.QListWidget()
        self.list_others.setToolTip("Image windows of the same number of pixels: tick those to correct too")
        self.list_others.setMaximumHeight(110)
        self.radio_same = QtWidgets.QRadioButton("This displacement field (the same scan)")
        self.radio_same.setToolTip("The same correction: images of the same scan (e.g. its other channels saved in "
                                   "other files)")
        self.radio_own = QtWidgets.QRadioButton("Each its own, onto this lattice")
        self.radio_own.setToolTip("Each window corrected from its own reference (the channel of the same name, else its "
                                  "topography) with these Bragg peaks, onto the same lattice: maps measured one after "
                                  "the other")
        self.radio_same.setChecked(True)
        # (two exclusive pairs among the radio buttons of the settings: each its own group)
        self._peak_group, self._mode_group = QtWidgets.QButtonGroup(self), QtWidgets.QButtonGroup(self)
        for group, buttons in ((self._peak_group, self.radio_peak), (self._mode_group, (self.radio_same,
                                                                                         self.radio_own))):
            for button in buttons:
                group.addButton(button)
        self.check_align = QtWidgets.QCheckBox("Aligned on this image first")
        self.check_align.setChecked(True)
        self.check_align.setToolTip("Each window's shift from this image (cross-correlation, then the lattice phases) "
                                    "taken off first")
        self.btn_others = QtWidgets.QPushButton("Correct the windows ticked")
        self.btn_refresh = QtWidgets.QToolButton()
        self.btn_refresh.setText("↻")
        self.btn_refresh.setToolTip("The image windows of the workspace again")

        settings = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(settings)
        form.setContentsMargins(4, 4, 4, 4)
        self.label_title = QtWidgets.QLabel(f"<b>{ds.name}</b>")  # (wrapped when too long: _fit_settings_width)
        form.addRow(self.label_title)
        form.addRow("Reference:", self.combo_reference)
        form.addRow(self.check_processed)
        peaks_row = QtWidgets.QHBoxLayout()
        peaks_row.addWidget(QtWidgets.QLabel("Click on FFT before chooses peak"))
        for radio in self.radio_peak:
            peaks_row.addWidget(radio)
        peaks_row.addStretch(1)
        form.addRow(QtWidgets.QLabel("<b>Bragg peaks</b>"), self.btn_find)
        form.addRow(self.label_peaks)
        form.addRow(self.label_check)
        form.addRow(self.check_three)
        form.addRow(peaks_row)
        sigma_row = QtWidgets.QHBoxLayout()
        sigma_row.addWidget(self.spin_sigma)
        sigma_row.addWidget(self.label_sigma, 1)
        form.addRow("σ:", sigma_row)
        form.addRow(QtWidgets.QLabel("<b>Lattice after correction</b>"))
        form.addRow(self.combo_lattice)
        form.addRow("Constant a:", self.spin_constant)
        angle_row = QtWidgets.QHBoxLayout()
        angle_row.addWidget(self.spin_angle, 1)
        angle_row.addWidget(self.btn_measured)
        form.addRow("Orientation:", angle_row)
        form.addRow(self.label_result)
        form.addRow(self.check_crop)
        others_title = QtWidgets.QHBoxLayout()
        others_title.addWidget(QtWidgets.QLabel("<b>Other image windows</b>"))
        others_title.addStretch(1)
        others_title.addWidget(self.btn_refresh)
        form.addRow(others_title)
        form.addRow(self.list_others)
        form.addRow(self.radio_same)
        form.addRow(self.radio_own)
        form.addRow(self.check_align)
        form.addRow(self.btn_others)
        scroll = self.settings_scroll = QtWidgets.QScrollArea()
        scroll.setWidget(settings)
        scroll.setWidgetResizable(True)  # (its width: _fit_settings_width)

        # ---- the pictures (each one's Create window: in its corner, with the mouse over it — user's wish: no button
        # always shown)
        self.panel_image = _Panel("Image", self.create_image,
                                  "The image as shown (the reference) in an image window of its own: its colours, "
                                  "contrast and zoom", robust=False)  # (the colour scale of the image window)
        self.panel_corrected = _Panel("Corrected image", self.create_corrected,
                                      "The image with every channel corrected alike, in a new window (the corrected "
                                      "topography and dI/dV maps: ready for QPI data analysis)", robust=False)
        self.panel_before = _Panel("FFT before (click: a Bragg peak)", lambda: self.create_transform(False),
                                   "The Fourier transform of the image in a new window (qx, qy)")
        self.panel_after = _Panel("FFT after", lambda: self.create_transform(True),
                                  "The Fourier transform of the corrected image in a new window (qx, qy)")
        self.panel_field = _Panel("Displacement field", self.create_field,
                                  "The displacement field, the lattice phases, the strains and the rotation in a new "
                                  "window (one channel each, the one shown first)")
        self.combo_field = QtWidgets.QComboBox()
        for key in self.field_quantities():
            self.combo_field.addItem(FIELD_QUANTITIES[key][0], key)
        self.combo_field.setToolTip("|u| (with arrows: where the lattice is displaced), its components, the lattice "
                                    "phases, the strains ε = ∂u/∂r and the rotation of the distortion")
        self.panel_field.header.addWidget(self.combo_field)
        for panel in (self.panel_image, self.panel_corrected, self.panel_before, self.panel_after, self.panel_field):
            panel.plot.set_colormap(window.colormap_name, window.reversed_colours)
        self.marks_before = [pg.ScatterPlotItem(size=16, symbol="o", pen=pen, brush=None) for pen in PEAK_PENS]
        self.marks_ideal = pg.ScatterPlotItem(size=14, symbol="+", pen=IDEAL_PEN)
        self.marks_after = [pg.ScatterPlotItem(size=16, symbol="o", pen=pen, brush=None) for pen in PEAK_PENS]
        for mark in self.marks_before:  # (marks: never in the framing of the pictures)
            self.panel_before.plot.plot.vb.addItem(mark, ignoreBounds=True)
        for item in (*self.marks_after, self.marks_ideal):
            self.panel_after.plot.plot.vb.addItem(item, ignoreBounds=True)
        self.arrows = pg.PlotCurveItem(pen=ARROW_PEN, connect="pairs")
        self.arrows.setZValue(10)
        self.panel_field.plot.plot.vb.addItem(self.arrows, ignoreBounds=True)
        grid = QtWidgets.QGridLayout()
        grid.setSpacing(4)
        grid.addWidget(self.panel_image, 0, 0)
        grid.addWidget(self.panel_corrected, 0, 1)
        grid.addWidget(self.panel_before, 1, 0)
        grid.addWidget(self.panel_after, 1, 1)
        grid.addWidget(self.panel_field, 0, 2, 2, 1)
        for column in range(3):
            grid.setColumnStretch(column, 1)
        pictures = QtWidgets.QWidget()
        pictures.setLayout(grid)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(scroll)
        layout.addWidget(pictures, 1)

        self._timer = QtCore.QTimer(self, singleShot=True, interval=200)
        self._timer.timeout.connect(self.update_correction)
        self.combo_reference.currentIndexChanged.connect(self.find_peaks)
        self.check_processed.toggled.connect(self.find_peaks)
        self.btn_find.clicked.connect(self.find_peaks)
        self.check_three.toggled.connect(self._three_toggled)
        self.spin_sigma.valueChanged.connect(lambda *_args: self._timer.start())
        self.combo_lattice.currentIndexChanged.connect(self._lattice_changed)
        for spin in (self.spin_constant, self.spin_angle):
            spin.valueChanged.connect(lambda *_args: self._timer.start())
        self.btn_measured.clicked.connect(self._measured_lattice)
        self.combo_field.currentIndexChanged.connect(self._show_field)
        self.panel_before.plot.clicked.connect(self._transform_clicked)
        self.btn_others.clicked.connect(self.correct_others)
        self.btn_refresh.clicked.connect(self.refresh_others)
        self.radio_own.toggled.connect(lambda on: self.check_align.setEnabled(on))
        self.check_align.setEnabled(False)
        self.refresh_others()
        self._lattice_changed()
        self.find_peaks()
        self.resize(1440, 820)

    @staticmethod
    def _spin(low: float, high: float, decimals: int, suffix: str, tooltip: str) -> QtWidgets.QDoubleSpinBox:
        spin = QtWidgets.QDoubleSpinBox()
        spin.setRange(low, high)
        spin.setDecimals(decimals)
        spin.setSuffix(suffix)
        spin.setToolTip(tooltip)
        return spin

    # ------------------------------------------------------------------ the reference
    def reference_index(self) -> int:
        return self.combo_reference.currentIndex()

    def reference(self) -> np.ndarray:
        """The reference image (as shown, or as measured)."""
        index = self.reference_index()
        if self.check_processed.isChecked():
            return self.processed[index]
        return np.asarray(self.dataset.channels[index].data, dtype=float)

    def as_window_shows(self, values: np.ndarray) -> np.ndarray:
        """The image or the corrected image as the image window shows the reference channel: relative to its lowest
        value (or centre, highest) when that channel is shown with relative Z (heights)."""
        return values - relative_z_offset(values) if self.window.relative_z(self.reference_index()) else values

    def used_peaks(self) -> list[tuple[float, float]]:
        """The Bragg peaks the correction uses: two, or three with *3 Bragg peaks* (a hexagonal lattice)."""
        three = self.check_three.isChecked() and len(self.peaks) >= 3
        return [tuple(p) for p in self.peaks[:3 if three else 2]]

    def settings(self) -> lf.LFSettings:
        lattice = self.combo_lattice.currentData()
        ideal = lattice in lf.STEP_DEGREES
        peaks = self.used_peaks()
        return lf.LFSettings(peaks=tuple(peaks) if len(peaks) >= 2 else None,
                             sigma=self.spin_sigma.value() / self.step[1], lattice=lattice,
                             constant=self.spin_constant.value() if ideal else 0.0,
                             angle=self.spin_angle.value() if ideal else None)

    # ------------------------------------------------------------------ the peaks
    def find_peaks(self, *_args) -> None:
        """The Bragg peaks of the reference — the third too for a hexagonal lattice (*3 Bragg peaks* then on) —, σ
        (2 lattice periods) and the measured lattice."""
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            self.peaks = drift.lattice_peaks(self.reference(), self.step)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.check_three.blockSignals(True)
        self.check_three.setChecked(len(self.peaks) >= 3 and self.combo_lattice.currentData() != "square")
        self.check_three.blockSignals(False)
        self._peaks_changed(sigma=True)

    def _peaks_changed(self, sigma: bool = False) -> None:
        if sigma and len(self.peaks) >= 2:
            period = drift.lattice_period(self.used_peaks(), self.shape) * self.step[1]
            self.spin_sigma.blockSignals(True)
            self.spin_sigma.setValue(drift.LATTICE_PERIODS * period)
            self.spin_sigma.blockSignals(False)
        hexagonal = len(self.peaks) >= 2 and drift.lattice_kind(self.peaks[:2], self.shape, self.step) == "hexagonal"
        self.check_three.setEnabled(hexagonal and self.combo_lattice.currentData() != "square")
        self.radio_peak[2].setEnabled(self.check_three.isChecked())
        self._measured_lattice(update=False)
        self._show_before()
        self._timer.start()

    def _three_toggled(self, on: bool) -> None:
        """*3 Bragg peaks*: the third peak of the hexagonal lattice found (at Q₁ ∓ Q₂) when there is none yet."""
        if on and len(self.peaks) < 3:
            third = drift.third_peak(self.reference(), self.peaks[:2], self.step) if len(self.peaks) >= 2 else None
            if third is None:
                self.check_three.blockSignals(True)
                self.check_three.setChecked(False)
                self.check_three.blockSignals(False)
                self.status.emit("Lawler–Fujita: no third Bragg peak at Q₁ ∓ Q₂ — click it on FFT before (peak 3)")
            else:
                self.peaks = [*self.peaks[:2], third]
        self._peaks_changed(sigma=True)

    def _measured_lattice(self, *_args, update: bool = True) -> None:
        """The constant and orientation of the lattice measured, in their fields."""
        if len(self.peaks) < 2:
            return
        lattice = self.combo_lattice.currentData()
        kind = lattice if lattice in lf.STEP_DEGREES else "square"
        peaks = self.used_peaks()
        for spin, value in ((self.spin_constant, lf.lattice_constant(peaks, self.shape, self.step, kind)),
                            (self.spin_angle, lf.peak_angle(peaks[0], self.shape, self.step))):
            spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(False)
        if update:
            self._timer.start()

    def _lattice_changed(self, *_args) -> None:
        lattice = self.combo_lattice.currentData()
        for widget in (self.spin_constant, self.spin_angle, self.btn_measured):
            widget.setEnabled(lattice in lf.STEP_DEGREES)
        hexagonal = len(self.peaks) >= 2 and drift.lattice_kind(self.peaks[:2], self.shape, self.step) == "hexagonal"
        self.check_three.setEnabled(hexagonal and lattice != "square")
        if lattice == "square":  # (two peaks: a square lattice's)
            self.check_three.setChecked(False)
        elif lattice == "hexagonal" and self.check_three.isEnabled():
            self.check_three.setChecked(True)
        if self.peaks:
            self._peaks_changed()
        self._measured_lattice()

    def _transform_clicked(self, row: int, col: int) -> None:
        """A click on FFT before: the Bragg peak there — the strongest within a few pixels, when it stands out (its
        centre, set to the lattice's mean wave vector) — as the peak chosen (*1*, *2*, *3*); with three peaks, the
        third found again from the first two when one of them is chosen."""
        reference = self.reference()
        peak = drift.peak_at(reference, row, col)
        if peak is None:
            self.status.emit("Lawler–Fujita: no Bragg peak there — click on a bright spot of FFT before")
            self.label_check.setText(f"<span style='color:{BAD}'>No Bragg peak where you clicked: click on a bright spot "
                                     "of FFT before</span>")
            return
        which = next(k for k, radio in enumerate(self.radio_peak) if radio.isChecked())
        peaks = list(self.peaks) + [peak] * max(0, which + 1 - len(self.peaks))
        peaks[which] = peak
        self.peaks = peaks[:3]
        three = self.check_three.isChecked()
        if three and which < 2 and len(self.peaks) >= 2:
            third = drift.third_peak(reference, self.peaks[:2], self.step)
            self.peaks = [*self.peaks[:2], third] if third is not None else self.peaks[:2]
        following = {0: 1, 1: 2 if three else 0, 2: 0}[which]
        self.radio_peak[following].setChecked(True)  # (the next click: the next peak)
        self._peaks_changed(sigma=which >= 1)

    def _q_points(self, peaks) -> tuple[list[float], list[float]]:
        """The physical places of peaks and of their mirror images (−Q) on the transforms."""
        xs, ys = [], []
        for peak in peaks:
            q = lf.physical_vector(peak, self.shape, self.step)
            xs += [float(q[0]), -float(q[0])]
            ys += [float(q[1]), -float(q[1])]
        return xs, ys

    def _transform_rect(self) -> tuple[float, float, float, float]:
        qx, qy = lf.transform_axes(self.shape, self.step)
        dqx = qx[1] - qx[0] if len(qx) > 1 else 1.0
        dqy = qy[1] - qy[0] if len(qy) > 1 else 1.0
        return qx[0] - dqx / 2, qy[0] - dqy / 2, dqx * len(qx), dqy * len(qy)

    def _image_rect(self) -> tuple[float, float, float, float]:
        rows, cols = self.shape
        return 0.0, 0.0, cols * self.step[1] * self.factor, rows * self.step[0] * self.factor

    def _length_unit(self) -> str:
        return "m" if self.unit == "nm" else "px"

    def _show_before(self) -> None:
        reference = self.reference()
        channel = self.dataset.channels[self.reference_index()]
        unit = self._length_unit()
        self.panel_image.plot.set_image(self.as_window_shows(reference), self._image_rect())
        self.panel_image.plot.set_labels(("X", unit), ("Y", unit), (channel.label, channel.unit))
        q_unit = f"1/{self.unit}"
        self.panel_before.plot.set_image(lf.transform_picture(reference), self._transform_rect())
        self.panel_before.plot.set_labels(("qx", q_unit), ("qy", q_unit), ("log₁₀|F|", ""))
        peaks = self.used_peaks()
        for k, mark in enumerate(self.marks_before):
            mark.setData(*self._q_points(peaks[k:k + 1]))
        texts = []
        for k, peak in enumerate(peaks):
            q = lf.physical_vector(peak, self.shape, self.step)
            length = float(np.hypot(*q))
            period = f"{2 * math.pi / length:.4g} {self.unit}" if length > 0 else "—"  # (q = 0: no period)
            texts.append(f"{k + 1}: q = ({q[0]:.3g}, {q[1]:.3g}) 1/{self.unit}, |q| = {length:.4g}, period "
                         f"{period}, at {lf.peak_angle(peak, self.shape, self.step):.1f}°")
        self.label_peaks.setText("<br>".join(texts) if texts else "No lattice found: click two Bragg peaks on the "
                                                                  "FFT before")
        self.label_check.setText(self.lattice_check())

    def lattice_check(self) -> str:
        """Whether the peaks used are of one lattice — of the kind chosen for after the correction —, as a line of
        the window: the angles between them and how much their lengths differ."""
        peaks = self.used_peaks()
        if len(peaks) < 2:
            return ""
        vectors = [lf.physical_vector(p, self.shape, self.step) for p in peaks]
        lengths = [float(np.hypot(*v)) for v in vectors]
        spread = (max(lengths) - min(lengths)) / float(np.mean(lengths))
        angles = []
        for i in range(len(vectors)):
            for j in range(i + 1, len(vectors)):
                d = abs(math.degrees(math.atan2(vectors[i][1], vectors[i][0])
                                     - math.atan2(vectors[j][1], vectors[j][0]))) % 180.0
                angles.append(min(d, 180.0 - d))
        found = drift.lattice_kind(peaks, self.shape, self.step)
        wanted = self.combo_lattice.currentData()
        facts = f"{' / '.join(f'{a:.1f}°' for a in angles)} apart, lengths within {spread:.1%}"
        if found is None:
            return (f"<span style='color:{BAD}'>⚠ Not the Bragg peaks of one lattice ({facts}): choose them again "
                    "(click FFT before)</span>")
        if wanted in lf.STEP_DEGREES and wanted != found:
            return (f"<span style='color:{BAD}'>⚠ A {found} lattice ({facts}), not {wanted}: choose the lattice after "
                    "correction again</span>")
        three = " — its 3 directions used" if len(peaks) == 3 else ""
        return f"<span style='color:{GOOD}'>✓ A {found} lattice: {facts}{three}</span>"

    # ------------------------------------------------------------------ the correction
    def update_correction(self) -> None:
        """The correction again (the settings changed), and its pictures."""
        if len(self.peaks) >= 2:
            period = drift.lattice_period(self.used_peaks(), self.shape) * self.step[1]
            self.label_sigma.setText(f"(= {self.spin_sigma.value() / period:.2g} lattice periods)" if period else "")
        try:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
            try:
                self.result = lf.lawler_fujita(self.reference(), self.settings(), self.step)
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
        except ValueError as exc:
            self.result = None
            for panel in (self.panel_corrected, self.panel_after, self.panel_field):
                panel.plot.image.clear()
            self.label_result.setText(str(exc))
            self._enable_outputs()
            return
        result = self.result
        channel = self.dataset.channels[self.reference_index()]
        unit = self._length_unit()
        self.panel_corrected.plot.set_image(self.as_window_shows(result.corrected), self._image_rect())
        self.panel_corrected.plot.set_labels(("X", unit), ("Y", unit), (channel.label, channel.unit))
        q_unit = f"1/{self.unit}"
        self.panel_after.plot.set_image(lf.transform_picture(result.corrected), self._transform_rect())
        self.panel_after.plot.set_labels(("qx", q_unit), ("qy", q_unit), ("log₁₀|F|", ""))
        for k, mark in enumerate(self.marks_after):
            mark.setData(*self._q_points(result.peaks[k:k + 1]))
        self.marks_ideal.setData(*self._q_points(result.ideal))
        self._fill_field_quantities()
        self._show_field()
        ux, uy = result.displacement(self.step)
        size = np.hypot(ux, uy)
        strain = lf.strain_maps(result.ux, result.uy, self.step)
        text = (f"|u| up to {np.nanmax(size):.3g} {self.unit} (rms {math.sqrt(np.nanmean(size ** 2)):.3g}); "
                f"mean strain ε_xx {np.nanmean(strain['exx']):+.2%}, ε_yy {np.nanmean(strain['eyy']):+.2%}, "
                f"rotation {math.degrees(np.nanmean(strain['rotation'])):+.2f}°")
        if self.settings().lattice in lf.STEP_DEGREES:
            a = lf.lattice_constant(result.ideal, self.shape, self.step, self.settings().lattice)
            text += f"; after: a = {a:.4g} {self.unit} at {lf.peak_angle(result.ideal[0], self.shape, self.step):.1f}°"
        self.label_result.setText(text)
        self._enable_outputs()

    def _enable_outputs(self) -> None:
        self.btn_others.setEnabled(self.result is not None)

    def field_quantities(self) -> list[str]:
        """The quantities of the displacement field of the correction (:data:`FIELD_QUANTITIES`): a phase per peak."""
        phases = len(self.result.phases) if self.result is not None else 2
        return [key for key in FIELD_QUANTITIES if not key.startswith("phase") or int(key[-1]) <= phases]

    def _fill_field_quantities(self) -> None:
        """The quantities in their list (φ₃ with three peaks), the one shown kept."""
        keys = self.field_quantities()
        if [self.combo_field.itemData(k) for k in range(self.combo_field.count())] == keys:
            return
        shown = self.combo_field.currentData()
        self.combo_field.blockSignals(True)
        self.combo_field.clear()
        for key in keys:
            self.combo_field.addItem(FIELD_QUANTITIES[key][0], key)
        self.combo_field.setCurrentIndex(max(0, self.combo_field.findData(shown)))
        self.combo_field.blockSignals(False)

    def field_values(self, key: str) -> tuple[np.ndarray, str]:
        """A quantity of the displacement field (:data:`FIELD_QUANTITIES`), and its unit (lengths in m when the image
        has a size)."""
        result = self.result
        ux, uy = result.displacement(self.step)
        kind = FIELD_QUANTITIES[key][1]
        if key in ("magnitude", "ux", "uy"):
            values = {"magnitude": np.hypot(ux, uy), "ux": ux, "uy": uy}[key] * self.factor
        elif key.startswith("phase"):
            values = result.phases[int(key[-1]) - 1]
        else:
            values = lf.strain_maps(result.ux, result.uy, self.step)[key]
        return values, (self._length_unit() if kind == "length" else kind)

    def _show_field(self, *_args) -> None:
        if self.result is None:
            return
        key = self.combo_field.currentData()
        values, unit = self.field_values(key)
        plot = self.panel_field.plot
        plot.set_image(values, self._image_rect())
        length = self._length_unit()
        plot.set_labels(("X", length), ("Y", length), (FIELD_QUANTITIES[key][0], unit))
        if key != "magnitude":
            self.arrows.setData([], [])
            self.panel_field.title.setText("<b>Displacement field</b>")
            return
        rows, cols = self.shape
        every = max(1, max(rows, cols) // ARROWS)
        r, c = np.meshgrid(np.arange(every // 2, rows, every), np.arange(every // 2, cols, every), indexing="ij")
        ux, uy = self.result.displacement(self.step)
        x0, y0, w, h = self._image_rect()
        px, py = w / cols, h / rows
        x = (c + 0.5) * px
        y = h - (r + 0.5) * py
        dx, dy = ux[r, c] * self.factor, uy[r, c] * self.factor
        largest = float(np.nanmax(np.hypot(dx, dy))) or 1.0
        scale = 0.8 * every * min(px, py) / largest  # (the longest arrow: 0.8 of the space between two)
        xs = np.column_stack([x.ravel(), (x + dx * scale).ravel()]).ravel()
        ys = np.column_stack([y.ravel(), (y + dy * scale).ravel()]).ravel()
        ok = np.isfinite(xs) & np.isfinite(ys)
        self.arrows.setData(np.where(ok, xs, x0), np.where(ok, ys, y0))
        self.panel_field.title.setText(f"<b>Displacement field</b> (arrows ×{scale:.3g})")

    # ------------------------------------------------------------------ new windows
    def text(self) -> str:
        return lf.settings_text(self.settings(), self.result, self.step, self.unit)

    def _state(self, channel: int = 0, processing: bool = False) -> dict:
        state = {"channel": channel, "colormap": self.window.colormap_name,
                 "palette": colormap_state(self.window.colormap_name), "reverse": self.window.reversed_colours}
        if processing:
            state["processing"] = [dict(s) if isinstance(s, dict) else s for s in self.history]
        return state

    def corrected_image(self, window, result: lf.LFResult, note: str) -> ImageData:
        """The image of ``window`` with every channel corrected by ``result`` (as measured: the window's processing
        applies again on top), cut to the area with data when asked."""
        ds = window.dataset
        channels = [dataclasses.replace(c, data=result.apply(c.data)) for c in ds.channels]
        image = dataclasses.replace(ds, name=f"{ds.name} (Lawler–Fujita)", channels=channels,
                                    info={**ds.info, "Lawler–Fujita correction": note,
                                          "Lawler–Fujita: largest displacement": f"{result.largest * self.step[1]:.3g} "
                                                                                f"{self.unit}"})
        if self.check_crop.isChecked():
            valid = np.all([np.isfinite(c.data) for c in channels], axis=0)
            area = measured_area(valid)
            if area != [0, valid.shape[0], 0, valid.shape[1]]:
                image = lf.crop_image(image, area)
        return image

    def create_image(self) -> ImageData | None:
        """Create window (on the Image): the reference as shown — its values, frame, colours, contrast and zoom."""
        ds = self.dataset
        label = ds.channels[self.reference_index()].label
        how = "with its window's processing" if self.check_processed.isChecked() else "as measured"
        return open_plot_map(self, self.panel_image.plot, f"{ds.name} (Lawler–Fujita reference: {label})",
                             self.open_dataset.emit, source_path=ds.source_path, metadata=ds.metadata,
                             info={"Map of": f"{ds.name}: {label}, {how}"})

    def create_corrected(self) -> ImageData | None:
        """Create window: the image with every channel corrected, shown as its window (channel, colours,
        processing)."""
        if self.result is None:
            return None
        image = self.corrected_image(self.window, self.result, self.text())
        self.open_dataset.emit(image, self._state(self.window.combo_channel.currentIndex(), processing=True))
        self.status.emit(f"Lawler–Fujita: every channel of {self.dataset.name} corrected in “{image.name}”")
        return image

    def create_transform(self, after: bool) -> ImageData | None:
        """Create window: the Fourier transform before or after correction (log₁₀|F| and |F|; qx, qy)."""
        if after and self.result is None:
            return None
        image = self.result.corrected if after else self.reference()
        channel = self.dataset.channels[self.reference_index()]
        picture = lf.transform_picture(image)
        modulus = drift.transform_modulus(image)
        qx, qy = lf.transform_axes(self.shape, self.step)
        q_unit = f"1/{self.unit}"
        when = "after" if after else "before"
        name = f"{self.dataset.name} (FFT {when} Lawler–Fujita)"
        dataset = ImageData(name=name, source_path=self.dataset.source_path, source_format="Fourier transform",
                            channels=[Channel(name=f"log₁₀|F| of {channel.label}", unit="", data=picture),
                                      Channel(name=f"|F| of {channel.label}", unit=channel.unit, data=modulus)],
                            metadata=self.dataset.metadata,
                            info={"Fourier transform of": f"{self.dataset.name}: {channel.label}",
                                  "Lawler–Fujita": f"{when} the correction" + (f" ({self.text()})" if after else ""),
                                  "q": f"2π/λ in 1/{self.unit} (plane subtracted, Hann window)"},
                            x_size=0.0, y_size=0.0, axes=[Axis(name="qx", unit=q_unit, values=qx),
                                                          Axis(name="qy", unit=q_unit, values=qy)])
        self.open_dataset.emit(dataset, self._state(0))
        return dataset

    def create_field(self) -> ImageData | None:
        """Create window: the displacement field, the phases, the strains and the rotation (one channel each, the
        one shown first)."""
        if self.result is None:
            return None
        channels = []
        for key in self.field_quantities():
            values, unit = self.field_values(key)
            channels.append(Channel(name=FIELD_QUANTITIES[key][0], unit=unit, data=np.asarray(values, dtype=float)))
        ds = self.dataset
        dataset = dataclasses.replace(ds, name=f"{ds.name} (Lawler–Fujita displacement field)", channels=channels,
                                      info={"Displacement field of": ds.name, "Lawler–Fujita correction": self.text(),
                                            "u": "T(r) = T_ideal(r + u(r)): the lattice measured at r is the ideal "
                                                 "one at r + u(r); y upwards"})
        self.open_dataset.emit(dataset, self._state(self.combo_field.currentIndex()))
        return dataset

    # ------------------------------------------------------------------ other windows
    def refresh_others(self) -> None:
        """The other image windows of the same number of pixels, in the list (those ticked kept)."""
        ticked = {id(w) for w in self.ticked_windows()}
        self.list_others.clear()
        for window in self._others():
            try:
                if window is self.window or window.dataset.shape != self.shape:
                    continue
                item = QtWidgets.QListWidgetItem(window.dataset.name)
            except RuntimeError:  # (closed)
                continue
            item.setFlags(item.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(QtCore.Qt.CheckState.Checked if id(window) in ticked else QtCore.Qt.CheckState.Unchecked)
            item.setData(QtCore.Qt.ItemDataRole.UserRole, window)
            self.list_others.addItem(item)
        self._fit_settings_width()

    def _fit_settings_width(self) -> None:
        """The settings column as wide as its contents — the name of the image and of the other windows whole —
        within :data:`SETTINGS_WIDTH`, its vertical scroll bar's room kept; a name of the image longer than that
        wraps (only then: a wrapped label keeps the height of its narrowest form)."""
        scroll, names = self.settings_scroll, self.list_others
        margins = scroll.widget().layout().contentsMargins()
        self.label_title.setWordWrap(True)  # (the width of the other contents first)
        bold = QtGui.QFont(self.label_title.font())
        bold.setBold(True)
        title = QtGui.QFontMetrics(bold).horizontalAdvance(self.dataset.name) + 2 * self.label_title.margin() + 4
        listed = max(names.sizeHintForColumn(0), 0) + 2 * names.frameWidth()
        if names.count() * max(names.sizeHintForRow(0), 0) > names.maximumHeight() - 2 * names.frameWidth():
            listed += names.verticalScrollBar().sizeHint().width()  # (the list scrolls)
        content = max(scroll.widget().minimumSizeHint().width(),
                      max(title, listed) + margins.left() + margins.right())
        width = content + 2 * scroll.frameWidth() + scroll.verticalScrollBar().sizeHint().width()
        self.label_title.setWordWrap(width > SETTINGS_WIDTH[1])
        scroll.setFixedWidth(int(min(max(width, SETTINGS_WIDTH[0]), SETTINGS_WIDTH[1])))

    def ticked_windows(self) -> list:
        return [self.list_others.item(k).data(QtCore.Qt.ItemDataRole.UserRole) for k in range(self.list_others.count())
                if self.list_others.item(k).checkState() == QtCore.Qt.CheckState.Checked]

    def correction_of(self, window) -> lf.LFResult:
        """The correction of another window: this one's, or its own onto this lattice (its reference: the channel of
        this reference's label, else its topography, else its first channel; aligned on this image first)."""
        if self.radio_same.isChecked():
            return self.result
        ds = window.dataset
        label = self.dataset.channels[self.reference_index()].label
        index = next((k for k, c in enumerate(ds.channels) if c.label == label), None)
        if index is None:
            topography = topography_channel(ds)
            index = ds.channels.index(topography) if topography is not None else 0
        reference = (np.asarray(window.processed_data(index), dtype=float) if self.check_processed.isChecked()
                     else np.asarray(ds.channels[index].data, dtype=float))
        shift = (0.0, 0.0)
        if self.check_align.isChecked():
            qs = [drift.wave_vector(p, self.shape) for p in self.result.peaks]
            shift = drift.image_shift(self.reference(), reference, drift.lattice_period(self.result.peaks, self.shape),
                                      qs=qs)
        return lf.lawler_fujita(reference, self.settings(), self.step, means=self.result.means, shift=shift,
                                ideal=self.result.ideal)

    def correct_others(self) -> list[ImageData]:
        """The windows ticked corrected (see :meth:`correction_of`), each in a new window."""
        if self.result is None:
            return []
        made = []
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            for window in self.ticked_windows():
                try:
                    result = self.correction_of(window)
                    mode = ("with the displacement field of " + self.dataset.name if self.radio_same.isChecked()
                            else f"onto the lattice of {self.dataset.name}"
                                 + (f", shifted by ({result.shift[0]:.2f}, {result.shift[1]:.2f}) px"
                                    if result.shift != (0.0, 0.0) else ""))
                    image = self.corrected_image(window, result, f"{self.text()}; {mode}")
                except (RuntimeError, ValueError) as exc:  # (a window closed; no lattice)
                    self.status.emit(f"Lawler–Fujita: {exc}")
                    continue
                state = {"channel": window.combo_channel.currentIndex(), "colormap": window.colormap_name,
                         "palette": colormap_state(window.colormap_name), "reverse": window.reversed_colours,
                         "processing": [dict(s) if isinstance(s, dict) else s for s in window.history]}
                self.open_dataset.emit(image, state)
                made.append(image)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.status.emit(f"Lawler–Fujita: {len(made)} window(s) corrected")
        return made
