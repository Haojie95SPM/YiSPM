# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The Power Spectral Density window (2D FFT filter ▸ Power Spectral Density).

The PSD of the transform against |k| on logarithmic scales (log10 of both), with its numbers (points, the
ranges of log k and log PSD) and a straight line fitted (least squares) between two values of log k: its
slope is the exponent of a power law PSD ∝ k^slope (a self-affine surface: slope = −2 − 2H for the 2D PSD,
−1 − 2H for the PSD of lines, H its Hurst exponent).  *Linear scales* shows k and the PSD themselves;
*Create PSD window* opens the curve as a curve window (on the scales shown, the fit in its information);
*Comments* and *Full Info* show the comments and the information of the image.
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import SpectrumData
from ..core.units import format_quantity
from .curve_style import CurveStyle

CURVE_COLOUR = QtGui.QColor(0, 128, 0)
FIT_COLOUR = QtGui.QColor(230, 0, 0)
FIELD_WIDTH = 78


def _field(editable: bool = False) -> QtWidgets.QLineEdit:
    edit = QtWidgets.QLineEdit()
    edit.setFixedWidth(FIELD_WIDTH)
    edit.setReadOnly(not editable)
    if not editable:  # (grey: a result)
        edit.setStyleSheet("QLineEdit { background: palette(window); }")
    return edit


def _number(value: float, digits: int) -> str:
    return f"{value:.{digits}g}" if math.isfinite(value) else "—"


def _info_value(value) -> str:
    if isinstance(value, tuple) and len(value) == 2 and isinstance(value[0], (int, float)):
        return format_quantity(float(value[0]), str(value[1]))
    return str(value)


class PSDWindow(QtWidgets.QDialog):
    """The PSD of a transform (see the module's description)."""

    open_dataset = QtCore.Signal(object, dict)   # Create PSD window: (dataset, its display settings)

    def __init__(self, psd: SpectrumData, image_info: dict | None = None, parent=None):
        super().__init__(parent)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.WindowType.WindowMinMaxButtonsHint)
        self.setWindowTitle(f"Power Spectral Density — {psd.info.get('Power spectral density of', psd.name)}")
        self.psd = psd
        self.image_info = dict(image_info or {})
        k = np.asarray(psd.x.values, dtype=float)
        values = np.asarray(psd.channels[0].data, dtype=float)
        keep = np.isfinite(k) & np.isfinite(values) & (k > 0) & (values > 0)  # (log scales: k = 0 left out)
        self.k, self.values = k[keep], values[keep]
        self.log_k, self.log_values = np.log10(self.k), np.log10(self.values)
        self.k_unit, self.unit = psd.x.unit, psd.channels[0].unit
        self.logarithmic = True
        self.fit_range = ((float(self.log_k[0]), float(self.log_k[-1])) if self.k.size else (math.nan, math.nan))
        self.slope = self.intercept = math.nan
        self._fit_texts = ("", "")  # the limits as written in the fields (unchanged: the exact values)

        # -- numbers ---------------------------------------------------------------------
        self.labels: dict[str, QtWidgets.QLabel] = {}
        self.fields: dict[str, QtWidgets.QLineEdit] = {}
        numbers = QtWidgets.QGridLayout()
        for row, key in enumerate(("points", "x_max", "x_min", "y_max", "y_min")):
            self.labels[key], self.fields[key] = QtWidgets.QLabel(), _field()
            numbers.addWidget(self.labels[key], row, 0)
            numbers.addWidget(self.fields[key], row, 1)
        self.btn_comments = QtWidgets.QPushButton("Comments")
        self.btn_comments.setToolTip("The comments of the image")
        self.btn_info = QtWidgets.QPushButton("Full Info")
        self.btn_info.setToolTip("All the information of the image and of this PSD")
        info_buttons = QtWidgets.QHBoxLayout()
        info_buttons.addWidget(self.btn_comments)
        info_buttons.addWidget(self.btn_info)

        # -- linear fit ------------------------------------------------------------------
        group = QtWidgets.QGroupBox("Linear fit")
        fit = QtWidgets.QGridLayout(group)
        self.field_slope = _field()
        self.field_slope.setToolTip("Slope of the straight line fitted to log PSD against log k: the exponent of "
                                    "PSD ∝ k^slope (self-affine surface: −2 − 2H for the 2D PSD, H the Hurst exponent)")
        self.edit_min, self.edit_max = _field(editable=True), _field(editable=True)
        validator = QtGui.QDoubleValidator(self)
        validator.setLocale(QtCore.QLocale.c())
        for edit in (self.edit_min, self.edit_max):
            edit.setValidator(validator)
            edit.returnPressed.connect(self.fit_between_limits)
        self.label_min, self.label_max = QtWidgets.QLabel(), QtWidgets.QLabel()
        fit.addWidget(QtWidgets.QLabel("Slope:"), 0, 0)
        fit.addWidget(self.field_slope, 0, 1)
        fit.addWidget(self.label_min, 1, 0)
        fit.addWidget(self.edit_min, 1, 1)
        fit.addWidget(self.label_max, 2, 0)
        fit.addWidget(self.edit_max, 2, 1)
        self.btn_fit = QtWidgets.QPushButton("Linear fit between limits")
        self.btn_fit.setToolTip("Fit the straight line to the points between Min and Max (log k)")
        fit.addWidget(self.btn_fit, 3, 0, 1, 2)

        self.btn_scales = QtWidgets.QPushButton("Linear scales")
        self.btn_scales.setToolTip("Show k and the PSD on linear scales / logarithmic scales")
        self.btn_create = QtWidgets.QPushButton("Create PSD window")
        self.btn_create.setToolTip("Open the PSD as a curve window (on the scales shown)")
        self.btn_close = QtWidgets.QPushButton("Close window")
        left = QtWidgets.QVBoxLayout()
        left.addLayout(numbers)
        left.addSpacing(10)
        left.addLayout(info_buttons)
        left.addSpacing(8)
        left.addWidget(group)
        left.addSpacing(8)
        for button in (self.btn_scales, self.btn_create, self.btn_close):
            left.addWidget(button)
        left.addStretch(1)

        # -- the graph -------------------------------------------------------------------
        self.plot = pg.PlotWidget(background="w")
        item = self.plot.getPlotItem()
        item.hideButtons()
        item.setMenuEnabled(False)
        self.plot.setMouseEnabled(x=False, y=False)
        for name in ("left", "bottom"):
            axis = item.getAxis(name)
            axis.setPen(pg.mkPen(QtGui.QColor(0, 0, 0)))
            axis.setTextPen(pg.mkPen(QtGui.QColor(0, 0, 0)))
        self.curve = item.plot(pen=pg.mkPen(CURVE_COLOUR, width=1.2))
        self.fit_line = item.plot(pen=pg.mkPen(FIT_COLOUR, width=1.2))
        zero_pen = pg.mkPen(QtGui.QColor(0, 0, 0), width=1, style=QtCore.Qt.PenStyle.DashLine)
        item.addItem(pg.InfiniteLine(0.0, angle=0, movable=False, pen=zero_pen), ignoreBounds=True)
        frame = QtWidgets.QFrame()
        frame.setFrameShape(QtWidgets.QFrame.Shape.Panel)
        frame.setFrameShadow(QtWidgets.QFrame.Shadow.Sunken)
        inside = QtWidgets.QVBoxLayout(frame)
        inside.setContentsMargins(1, 1, 1, 1)
        inside.addWidget(self.plot)

        layout = QtWidgets.QHBoxLayout(self)
        layout.addLayout(left)
        layout.addWidget(frame, 1)

        self.btn_comments.clicked.connect(self.show_comments)
        self.btn_info.clicked.connect(self.show_full_info)
        self.btn_fit.clicked.connect(self.fit_between_limits)
        self.btn_scales.clicked.connect(lambda: self.set_logarithmic(not self.logarithmic))
        self.btn_create.clicked.connect(self.create_window)
        self.btn_close.clicked.connect(self.close)
        self.fit(*self.fit_range)
        self._update()
        self.resize(640, 470)

    # ----------------------------------------------------------------------- fit
    def fit(self, low: float, high: float) -> float:
        """The straight line fitted to log PSD against log k between ``low`` and ``high`` (log k): its slope."""
        low, high = sorted((float(low), float(high)))
        inside = (self.log_k >= low) & (self.log_k <= high)
        self.fit_range = (low, high)
        if inside.sum() >= 2:
            self.slope, self.intercept = (float(v) for v in np.polyfit(self.log_k[inside], self.log_values[inside], 1))
        else:
            self.slope = self.intercept = math.nan
        self._fit_texts = (_number(low, 4), _number(high, 4))
        self.edit_min.setText(self._fit_texts[0])
        self.edit_max.setText(self._fit_texts[1])
        self.field_slope.setText(_number(self.slope, 4))
        self._draw_fit()
        return self.slope

    def fit_between_limits(self) -> float:
        """Linear fit between limits: the values written in Min and Max (unchanged ones: their exact values)."""
        limits = []
        for edit, text, exact in zip((self.edit_min, self.edit_max), self._fit_texts, self.fit_range):
            if edit.text().strip() == text:
                limits.append(exact)
                continue
            try:
                limits.append(float(edit.text().replace(",", ".")))
            except ValueError:
                limits.append(exact)
        return self.fit(*limits)

    def _draw_fit(self) -> None:
        if not math.isfinite(self.slope):
            self.fit_line.setData([], [])
            return
        low, high = self.fit_range
        if self.logarithmic:
            x = np.array([low, high])
            self.fit_line.setData(x, self.intercept + self.slope * x)
        else:
            x = np.logspace(low, high, 200)
            self.fit_line.setData(x, 10 ** (self.intercept + self.slope * np.log10(x)))

    # -------------------------------------------------------------------- scales
    def set_logarithmic(self, logarithmic: bool) -> None:
        self.logarithmic = bool(logarithmic)
        self._update()

    def _update(self) -> None:
        log = self.logarithmic
        k_unit = f"log(1/{self.k_unit[2:]})" if log and self.k_unit.startswith("1/") else (
            f"log({self.k_unit})" if log else self.k_unit)
        unit = f"log({self.unit})" if log else self.unit
        x, y = (self.log_k, self.log_values) if log else (self.k, self.values)
        self.labels["points"].setText("Points:")
        self.fields["points"].setText(str(len(x)))
        digits = 3 if log else 4
        for key, label, values, text_unit in (("x_max", "X-Max", x, k_unit), ("x_min", "X-Min", x, k_unit),
                                              ("y_max", "Y-Max", y, unit), ("y_min", "Y-Min", y, unit)):
            self.labels[key].setText(f"{label} [{text_unit}]:")
            value = (float(values.max()) if key.endswith("max") else float(values.min())) if values.size else math.nan
            self.fields[key].setText(_number(value, digits))
        fit_unit = f"log(1/{self.k_unit[2:]})" if self.k_unit.startswith("1/") else f"log({self.k_unit})"
        self.label_min.setText(f"Min [{fit_unit}]:")
        self.label_max.setText(f"Max [{fit_unit}]:")
        self.curve.setData(x, y)
        item = self.plot.getPlotItem()
        item.setLabel("bottom", f"k [{k_unit}]")
        item.setLabel("left", f"PSD [{unit}]")
        self.btn_scales.setText("Logarithmic scales" if not log else "Linear scales")
        self._draw_fit()
        item.enableAutoRange()

    # ---------------------------------------------------------------- windows
    def fit_text(self) -> str:
        low, high = self.fit_range
        return (f"slope {_number(self.slope, 4)} of log PSD against log k, for log k from {_number(low, 4)} to "
                f"{_number(high, 4)} (k in {self.k_unit})")

    def create_window(self) -> None:
        """Create PSD window: the curve as a curve window, on the scales shown, with the fit in its information."""
        dataset = dataclasses.replace(self.psd, info={**self.psd.info, "Linear fit": self.fit_text()})
        style = CurveStyle()
        style.zero_markers = {"x": False, "y": False}
        style.scale["x"].log = style.scale["y"].log = self.logarithmic
        self.open_dataset.emit(dataset, {"shown": [True], "curve_styles": {"0": style.to_dict()}})

    def comments(self) -> str:
        return str(self.image_info.get("Comment", "")).strip()

    def show_comments(self) -> None:
        QtWidgets.QMessageBox.information(self, "Comments", self.comments() or "The image has no comments.")

    def full_info(self) -> str:
        lines = [f"{key}: {_info_value(value)}" for key, value in self.psd.info.items()]
        lines += [f"Linear fit: {self.fit_text()}", f"Points: {len(self.k)}", ""]
        lines += [f"{key}: {_info_value(value)}" for key, value in self.image_info.items()]
        return "\n".join(lines).strip()

    def show_full_info(self) -> None:
        dialog = QtWidgets.QDialog(self)
        dialog.setWindowTitle("Full Info")
        text = QtWidgets.QPlainTextEdit(self.full_info())
        text.setReadOnly(True)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject)
        layout = QtWidgets.QVBoxLayout(dialog)
        layout.addWidget(text)
        layout.addWidget(buttons)
        dialog.resize(460, 380)
        dialog.exec()
        dialog.deleteLater()
