# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""QPI window ▸ Drift correction...: the maps of a stack aligned on one another and their distortions corrected
(:func:`~yispm.processing.drift.correct_stack`), chosen by the user.

* **Reference**: the images whose features and lattice are followed — the topography recorded with each map (kept in
  the stack as a channel, e.g. "Z"; the best: its contrast does not change with the energy), the dI/dV maps
  themselves, or the stack's topography (one image: one correction for every map, e.g. a grid spectroscopy).
* **Align the maps**: each map moved back by its shift from the map shown in the window (cross-correlation of the
  references averaged over the lattice period, then refined by the phases of the lattice).
* **Lawler–Fujita correction**: the distortions within each map, from its atomic lattice — the two **Bragg peaks**
  found in the Fourier transform of the reference (marked 1 and 2; click the transform to choose another peak: the
  number chosen beside it), averaged over **σ** (a few lattice periods: shorter follows faster distortions, longer is
  less noisy).
* **One correction for every map** (from the map shown; maps measured together, e.g. a grid spectroscopy), **Cut to
  the area measured in every map**.

The previews show the reference of the map shown, its transform with the peaks, and the reference corrected.  OK
(*Correct*) opens the corrected stack in a new QPI window.
"""

from __future__ import annotations

import math

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..processing import drift, geometry
from ..processing.drift import DriftSettings
from ..processing.grid import same_frame
from ..processing.qpi import STACK_FORMAT, is_topography, topography_channel
from .colormaps import lookup_table
from .portable import figure_pt  # (texts of figures as large on macOS as elsewhere)

PEAK_COLOURS = (QtGui.QColor(0, 220, 255), QtGui.QColor(255, 80, 200), QtGui.QColor(255, 210, 0))  # (3: hexagonal)
TOPOGRAPHY = "topography"  # the reference: the stack's topography (one image)


class DriftCorrectionDialog(QtWidgets.QDialog):
    """The drift correction of the stack of a QPI window (see the module's description)."""

    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Drift correction")
        self.window = window
        ds = window.dataset
        self.rows, self.cols, self.count = ds.shape
        self.index = int(window.order[window.slider.value()]) if len(window.order) else 0  # (the map shown)
        self.peaks: list[tuple[float, float]] = []
        self._transform_rect = QtCore.QRectF()
        pixel, unit = (ds.x_size / self.cols, ds.xy_unit) if ds.x_size > 0 and ds.xy_unit == "m" else (1.0, "px")
        self.pixel, self.unit = (pixel / 1e-9, "nm") if unit == "m" else (1.0, "px")
        # the frame (width, height) the maps cover: the pictures in its proportions, never squared by force
        self.frame = (ds.x_size, ds.y_size) if ds.x_size > 0 and ds.y_size > 0 \
            else (float(self.cols), float(self.rows))

        self.combo_reference = QtWidgets.QComboBox()
        names = list(dict.fromkeys(c.name for c in ds.channels))
        for name in names:
            self.combo_reference.addItem(f"{name} of each map", name)
        if self.topography() is not None:
            self.combo_reference.addItem("Topography of the stack (one image for every map)", TOPOGRAPHY)
        self.combo_reference.setToolTip("The images whose features and atomic lattice are followed: the topography "
                                        "recorded with each map is the best (its contrast does not change with the "
                                        "energy)")
        topography = [n for n in names if is_topography(n)]
        from_grid = "Grid" in (ds.metadata or {}).get(STACK_FORMAT, {})
        default = TOPOGRAPHY if from_grid and self.topography() is not None else (topography[0] if topography
                                                                                  else names[0])
        self.combo_reference.setCurrentIndex(max(0, self.combo_reference.findData(default)))
        self.check_align = QtWidgets.QCheckBox("Align the maps (the shift of each map from the map shown, by "
                                               "cross-correlation)")
        self.check_align.setChecked(True)
        self.check_lf = QtWidgets.QCheckBox("Lawler–Fujita correction of the distortions within each map, from its "
                                            "atomic lattice")
        self.check_lf.setChecked(True)
        self.check_single = QtWidgets.QCheckBox("One correction for every map (from the map shown: maps measured "
                                                "together, e.g. a grid spectroscopy)")
        self.check_single.setChecked(from_grid)
        self.check_crop = QtWidgets.QCheckBox("Cut to the area measured in every map")
        self.check_crop.setChecked(True)
        self.label_peaks = QtWidgets.QLabel()
        self.btn_find = QtWidgets.QPushButton("Find peaks")
        self.btn_find.setToolTip("The two strongest Bragg peaks of different directions, again")
        self.radio_peak = (QtWidgets.QRadioButton("1"), QtWidgets.QRadioButton("2"))
        self.radio_peak[0].setChecked(True)
        for radio in self.radio_peak:
            radio.setToolTip("The peak a click on the Fourier transform chooses")
        self.spin_sigma = QtWidgets.QDoubleSpinBox()
        self.spin_sigma.setRange(0.0, 1e4)
        self.spin_sigma.setDecimals(3 if self.unit == "nm" else 1)
        self.spin_sigma.setSuffix(f" {self.unit}")
        self.spin_sigma.setToolTip("Width of the Gaussian over which the lattice phase is averaged: shorter follows "
                                   "faster distortions, longer is less noisy (a few lattice periods)")
        self.label_sigma = QtWidgets.QLabel()
        peaks_row = QtWidgets.QHBoxLayout()
        peaks_row.addWidget(self.label_peaks, 1)
        peaks_row.addWidget(QtWidgets.QLabel("Click chooses peak"))
        for radio in self.radio_peak:
            peaks_row.addWidget(radio)
        peaks_row.addWidget(self.btn_find)
        sigma_row = QtWidgets.QHBoxLayout()
        sigma_row.addWidget(self.spin_sigma)
        sigma_row.addWidget(self.label_sigma, 1)

        self.graphics = pg.GraphicsLayoutWidget()
        self.graphics.setBackground("w")
        self.graphics.setMinimumHeight(250)
        self.boxes, self.images = [], []
        for column, title in enumerate(("Reference (the map shown)", "Its Fourier transform", "Corrected")):
            box = self.graphics.addViewBox(row=0, col=column, lockAspect=True, enableMouse=False, enableMenu=False)
            box.setDefaultPadding(0.0)
            image = pg.ImageItem(axisOrder="row-major")
            box.addItem(image)
            self.graphics.addLabel(title, row=1, col=column, size=f"{figure_pt(8)}pt")
            self.boxes.append(box)
            self.images.append(image)
        self.peak_marks = []
        for k, colour in enumerate(PEAK_COLOURS):
            mark = pg.ScatterPlotItem(size=16, symbol="o", pen=pg.mkPen(colour, width=2), brush=None)
            text = pg.TextItem(str(k + 1), color=colour, anchor=(-0.3, 1.1))
            self.boxes[1].addItem(mark)
            self.boxes[1].addItem(text)
            self.peak_marks.append((mark, text))
        self.graphics.scene().sigMouseClicked.connect(self._transform_clicked)
        self.label_found = QtWidgets.QLabel()
        self.label_found.setWordWrap(True)

        form = QtWidgets.QFormLayout()
        form.addRow("Reference:", self.combo_reference)
        form.addRow(self.check_align)
        form.addRow(self.check_lf)
        form.addRow("Bragg peaks:", peaks_row)
        form.addRow("σ:", sigma_row)
        form.addRow(self.check_single)
        form.addRow(self.check_crop)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setText("Correct")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.graphics, 1)
        layout.addWidget(self.label_found)
        layout.addWidget(buttons)

        self._timer = QtCore.QTimer(self, singleShot=True, interval=150)
        self._timer.timeout.connect(self.preview)
        self.combo_reference.currentIndexChanged.connect(self._reference_changed)
        for check in (self.check_align, self.check_lf, self.check_single, self.check_crop):
            check.toggled.connect(self._options_changed)
        self.btn_find.clicked.connect(self.find_peaks)
        self.spin_sigma.valueChanged.connect(lambda *_args: self._timer.start())
        self._reference_changed()
        self.resize(820, 640)

    # ------------------------------------------------------------------ the reference
    def topography(self) -> np.ndarray | None:
        """The stack's topography on the maps' pixels, when it covers their area (else None)."""
        topo = self.window.dataset.topography
        if topo is None or not topo.channels or not same_frame(self.window.dataset, topo):
            return None
        channel = topography_channel(topo) or topo.channels[0]
        data = np.asarray(channel.data, dtype=float)
        return data if data.shape == (self.rows, self.cols) else geometry.redimension(data, self.rows, self.cols)

    def reference(self) -> np.ndarray:
        """The reference images: rows × columns × maps, or one image (the stack's topography)."""
        choice = self.combo_reference.currentData()
        if choice == TOPOGRAPHY:
            return self.topography()
        channel = next(c for c in self.window.dataset.channels if c.name == choice)
        return np.asarray(channel.data, dtype=float)

    def reference_image(self) -> np.ndarray:
        """The reference of the map shown."""
        reference = self.reference()
        return reference if reference.ndim == 2 else reference[:, :, self.index]

    def _reference_changed(self, *_args) -> None:
        single = self.combo_reference.currentData() == TOPOGRAPHY
        if single:
            self.check_single.setChecked(True)
        self.check_single.setEnabled(not single)
        self.find_peaks()

    def _options_changed(self, *_args) -> None:
        lattice = self.check_lf.isChecked()
        for widget in (self.btn_find, self.spin_sigma, *self.radio_peak):
            widget.setEnabled(lattice)
        self.check_align.setEnabled(not self.check_single.isChecked())
        self._timer.start()

    # ------------------------------------------------------------------ the peaks
    def find_peaks(self) -> None:
        """The Bragg peaks of the reference of the map shown, and σ from their period."""
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            self.peaks = drift.lattice_peaks(self.reference_image(), (self.pixel, self.pixel))
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        period = drift.lattice_period(self.peaks, (self.rows, self.cols)) if len(self.peaks) == 2 else 0.0
        self.spin_sigma.blockSignals(True)
        self.spin_sigma.setValue(max(2.0, drift.LATTICE_PERIODS * period) * self.pixel if period else 0.0)
        self.spin_sigma.blockSignals(False)
        self._show_transform()
        self._options_changed()

    def _show_transform(self) -> None:
        modulus = drift.transform_modulus(self.reference_image())
        values = np.log10(1.0 + modulus / (float(np.percentile(modulus, 99.5)) or 1.0) * 100.0)
        rows, cols = values.shape
        self._transform_rect = QtCore.QRectF(-(cols // 2) - 0.5, -(rows // 2) - 0.5, cols, rows)
        self.images[1].setImage(values[::-1], autoLevels=True, lut=lookup_table(self.window.colormap_name))
        self.images[1].setRect(QtCore.QRectF(self._transform_rect.left(), -self._transform_rect.bottom(), cols, rows))
        width, height = self.frame
        self.boxes[1].setAspectLocked(True, height / width)  # (its true k proportions: a point 1/W × 1/H)
        self.boxes[1].autoRange(padding=0)
        self._show_peaks()

    def _show_peaks(self) -> None:
        for k, (mark, text) in enumerate(self.peak_marks):
            if k < len(self.peaks):
                kx, ky = self.peaks[k]
                mark.setData([kx], [-ky])  # (the transform drawn with ky upwards)
                text.setPos(kx, -ky)
                text.setVisible(True)
            else:
                mark.setData([], [])
                text.setVisible(False)
        if len(self.peaks) >= 2:
            unit = f"1/{self.unit}"
            parts = []
            for k, peak in enumerate(self.peaks[:3]):
                q = drift.wave_vector(peak, (self.rows, self.cols)) / self.pixel
                parts.append(f"{k + 1}: q = ({q[0]:.3g}, {-q[1]:.3g}) {unit}, period "
                             f"{2 * math.pi / float(np.hypot(*q)):.3g} {self.unit}")
            if len(self.peaks) >= 3:
                parts.append("(hexagonal: its 3 directions)")
            self.label_peaks.setText("   ".join(parts))
        else:
            self.label_peaks.setText("no lattice found: click two Bragg peaks on the transform")
        period = drift.lattice_period(self.peaks[:3], (self.rows, self.cols)) * self.pixel if len(self.peaks) >= 2 else 0
        self.label_sigma.setText(f"(= {self.spin_sigma.value() / period:.2g} lattice periods)" if period else "")

    def _transform_clicked(self, event) -> None:
        """A click on the transform: the Bragg peak there (the strongest within a few pixels, when it stands out) as
        the peak chosen; a hexagonal lattice's third peak found again from the two."""
        if event.button() != QtCore.Qt.MouseButton.LeftButton or not self.check_lf.isChecked():
            return
        box = self.boxes[1]
        if not box.sceneBoundingRect().contains(event.scenePos()):
            return
        point = box.mapSceneToView(event.scenePos())
        kx, ky = point.x(), -point.y()
        peak = drift.peak_at(self.reference_image(), ky + self.rows // 2, kx + self.cols // 2)
        if peak is None:
            self.label_found.setText("No Bragg peak where you clicked: click on a bright spot of the transform")
            return
        which = 0 if self.radio_peak[0].isChecked() else 1
        peaks = list(self.peaks[:2]) + [peak] * max(0, which + 1 - len(self.peaks[:2]))
        peaks[which] = peak
        third = drift.third_peak(self.reference_image(), peaks, (self.pixel, self.pixel)) if len(peaks) >= 2 else None
        self.peaks = peaks[:2] + ([third] if third is not None else [])
        if which == 0:
            self.radio_peak[1].setChecked(True)  # (the next click: the other peak)
        self._show_peaks()
        self._timer.start()

    # ------------------------------------------------------------------ the result
    def settings(self) -> DriftSettings:
        single = self.check_single.isChecked() or self.combo_reference.currentData() == TOPOGRAPHY
        return DriftSettings(align=self.check_align.isChecked() and not single, lawler_fujita=self.check_lf.isChecked(),
                             peaks=tuple(tuple(p) for p in self.peaks[:3]) if len(self.peaks) >= 2 else None,
                             sigma=self.spin_sigma.value() / self.pixel, single=single, crop=self.check_crop.isChecked())

    def preview(self) -> None:
        """The reference of the map shown, and corrected (Lawler–Fujita: its distortions; the map shown is the one
        the others are aligned on)."""
        image = self.reference_image()
        self._show(0, image)
        self._show_peaks()
        settings = self.settings()
        if not settings.lawler_fujita:
            self._show(2, image)
            self.label_found.setText("Lawler–Fujita correction off: the maps are only aligned")
            return
        if len(self.peaks) < 2:
            self.images[2].clear()
            self.label_found.setText("Choose two Bragg peaks (click them on the transform)")
            return
        try:
            corrected, ux, uy = drift.lattice_corrected(image, self.peaks[:3], settings.sigma)
        except ValueError as exc:
            self.images[2].clear()
            self.label_found.setText(str(exc))
            return
        self._show(2, corrected)
        largest = float(np.nanmax(np.hypot(ux, uy))) * self.pixel
        self.label_found.setText(f"The map shown: its lattice displaced by up to {largest:.3g} {self.unit} "
                                 "(corrected on the right)")

    def _show(self, index: int, image: np.ndarray) -> None:
        values = np.asarray(image, dtype=float)
        finite = values[np.isfinite(values)]
        levels = (float(np.percentile(finite, 0.5)), float(np.percentile(finite, 99.5))) if finite.size else (0, 1)
        self.images[index].setImage(values[::-1], levels=levels, lut=lookup_table(self.window.colormap_name))
        rows, cols = values.shape
        self.images[index].setRect(QtCore.QRectF(0, 0, cols, rows))
        width, height = self.frame
        self.boxes[index].setAspectLocked(True, width / cols / (height / rows))  # (the frame's proportions)
        self.boxes[index].autoRange(padding=0)

    def accept(self) -> None:
        settings = self.settings()
        if settings.lawler_fujita and settings.peaks is None:
            QtWidgets.QMessageBox.information(self, "Drift correction", "Choose two Bragg peaks first (click them on "
                                                                        "the Fourier transform)")
            return
        super().accept()
