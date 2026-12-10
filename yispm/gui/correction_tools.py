# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Windows of the image corrections: Remove Scars, Nonlinear filters and the Mask editor.

* :class:`RemoveScarsDialog` - the scars marked (white) on the image and the image without them; threshold,
  length, width and kind of the scars; OK (the image) or Create window (a new one)
* :class:`NonlinearFilterDialog` - median, conservative denoise, minimum, maximum and Kuwahara filters over a window
  of 3 … 21 pixels, with previews; Apply or Create Window
* :class:`MaskEditorDialog` - the mask of an image (shown in red): marked by heights (above / below / between levels,
  Otsu's level), outliers or shapes drawn with the mouse, added to / taken from / intersected with the mask; grown,
  shrunk, holes filled, small parts removed, inverted, cleared; Undo
* :class:`MaskPreview`, :class:`LabelPreview` - pictures of an image with its mask, or with labelled regions

The computations are in :mod:`yispm.processing.defects`, :mod:`~yispm.processing.filters` and
:mod:`~yispm.processing.masks`.
"""

from __future__ import annotations

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.units import prefixed_unit
from ..processing import defects, filters, masks
from ..processing.analysis import region_perimeters
from .colormaps import lookup_table
from .image_tools import ImagePreview
from .spin_field import spin_field
from .tool_help import HELP_TIP, show_tool_help

SCARS_HELP = """
<h3>Remove Scars</h3>
<p><b>What it does</b><br>
Finds scars — short stretches of one to a few scan lines that jump up (bright) or down (dark) from the lines above
and below them, e.g. when the tip changes or picks something up for a moment — and replaces them by the values
interpolated between the lines above and below.</p>
<p><b>How to use it</b></p>
<ol>
<li>The left picture shows the scars found in white, the right one the image without them: compare the two while
changing the settings.</li>
<li><i>Threshold</i>: how far a scar must stand out, in units of the typical difference between neighbouring lines —
lower finds more scars (and may take real features), higher fewer.</li>
<li><i>Minimum length</i>: the shortest scar along a line; <i>Maximum width</i>: the widest, in lines.
<i>Scars</i>: bright and dark, bright only or dark only.</li>
<li>OK removes them from the image (Undo: Ctrl+Z), <i>Create window</i> opens the result in a new window.</li>
</ol>
<p><b>Good for</b><br>
Images with occasional streaks along the scan lines from tip changes or contamination.  Features that are narrow and
run along the scan lines can be taken for scars: check the white marks before OK.  Whole scan lines offset in height
are corrected by Flatten; a few bad lines chosen by hand, by Remove Lines.</p>
"""

MASK_HELP = """
<h3>Mask Editor</h3>
<p><b>What it does</b><br>
Makes the mask of an image: the pixels (red on the picture) that other tools leave out or work on.  OK gives the
mask to the image; then Mask ▸ <i>Interpolate Masked Data</i> fills the masked pixels in from around them,
<i>Plane</i> / <i>Fit 2nd Outside the Mask</i> level the image by the pixels outside it, and Grain Analysis can take
its parts as grains.</p>
<p><b>How to use it</b></p>
<ol>
<li><i>Pixels</i>: the values above, below or between levels (<i>Otsu</i> proposes a level), the <i>Outliers</i>
(pixels far from the median of their neighbours: spikes, bad pixels), or rectangles / ellipses drawn with the mouse
on the picture (as many as you like); then <i>Mark</i>.</li>
<li><i>Combine</i>: what the new pixels do to the mask already there — replace it, add to it, remove from it or keep
only the common part — so a mask can be built in several steps.</li>
<li><i>Change</i>: <i>Grow</i> / <i>Shrink</i> it by pixels (e.g. grow it over the rims of particles), <i>Remove
smaller than</i> (specks), <i>Fill holes</i>, <i>Invert</i>, <i>Clear</i>; <i>Undo</i> goes back one change.</li>
<li>The line below tells how much of the image is masked; OK gives the mask to the image.</li>
</ol>
<p><b>Good for</b><br>
Levelling an image with adsorbates, particles or high islands: mask them, then fit the plane outside the mask, so
that they do not tilt the background.  Repairing spikes and bad patches (mask the outliers, then interpolate the
masked data).  Choosing the grains of Grain Analysis by hand.</p>
"""

MASK_COLOUR = np.array([255.0, 30.0, 30.0])  # the mask's pixels tinted red
#: the colours of labelled regions (grains, terraces), in turn
REGION_COLOURS = np.array([(40, 110, 255), (255, 140, 0), (30, 180, 60), (200, 40, 200), (0, 190, 200),
                           (230, 40, 40), (150, 100, 40), (120, 120, 255), (90, 200, 120), (255, 90, 160)], float)


def _rgb(z: np.ndarray, lut: np.ndarray, levels: tuple[float, float] | None = None) -> np.ndarray:
    """The image in the colours ``lut`` (float RGB, pixels without data light grey)."""
    z = np.asarray(z, dtype=float)
    finite = z[np.isfinite(z)]
    lo, hi = levels if levels is not None else ((float(finite.min()), float(finite.max())) if finite.size
                                                else (0.0, 1.0))
    scaled = np.clip((z - lo) / ((hi - lo) or 1.0), 0.0, 1.0)
    rgb = lut[(np.nan_to_num(scaled) * (len(lut) - 1)).astype(np.intp)][..., :3].astype(float)
    rgb[~np.isfinite(z)] = 225.0
    return rgb


class _RgbPreview(ImagePreview):
    def set_rgb(self, rgb: np.ndarray) -> None:
        rgb = np.ascontiguousarray(np.clip(rgb, 0, 255).astype(np.uint8))
        rows, cols = rgb.shape[:2]
        self._shape = (rows, cols)
        pixels = rgb.tobytes()
        self._image = QtGui.QImage(pixels, cols, rows, 3 * cols, QtGui.QImage.Format.Format_RGB888).copy()
        self.update()


class MaskPreview(_RgbPreview):
    """An image with its mask in red.  With :meth:`start_shape`, rectangles (or ellipses) drawn with the left mouse
    button are given by :attr:`shape_drawn` ([row0, row1, col0, col1], ends excluded), one after the other until
    :meth:`stop_shape`."""

    shape_drawn = QtCore.Signal(list)

    def __init__(self, size: int = 360, parent=None):
        super().__init__(size, parent)
        self.ellipse = False
        self._keep_drawing = False
        self.region_drawn.connect(self._drawn)

    def show_mask(self, z: np.ndarray, lut: np.ndarray, mask: np.ndarray | None, levels=None) -> None:
        rgb = _rgb(z, lut, levels)
        if mask is not None and mask.shape == rgb.shape[:2]:
            rgb[mask] = 0.45 * rgb[mask] + 0.55 * MASK_COLOUR
        self.set_rgb(rgb)

    def start_shape(self, ellipse: bool) -> None:
        self.ellipse, self._keep_drawing = ellipse, True
        self.start_drawing()

    def stop_shape(self) -> None:
        self._keep_drawing = False
        self._drawing = False
        self.unsetCursor()

    def _drawn(self, region: list) -> None:
        self.shape_drawn.emit(list(region))
        if self._keep_drawing:
            self.start_drawing()

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt name)
        if self._current is None or not self.ellipse:
            super().paintEvent(event)
            return
        current, self._current = self._current, None  # the outline of an ellipse while drawing, not its box
        super().paintEvent(event)
        self._current = current
        painter = QtGui.QPainter(self)
        painter.setPen(QtGui.QPen(QtGui.QColor(0, 200, 0), 1.4, QtCore.Qt.PenStyle.DashLine))
        painter.drawEllipse(self._rect(current))


class LabelPreview(_RgbPreview):
    """An image with labelled regions (1…n) tinted in turn by :data:`REGION_COLOURS`, their edges in yellow; a click
    gives the label under the mouse (:attr:`label_clicked`, 0 outside)."""

    label_clicked = QtCore.Signal(int)

    def __init__(self, size: int = 300, parent=None):
        super().__init__(size, parent)
        self.labels: np.ndarray | None = None

    def show_labels(self, z: np.ndarray, lut: np.ndarray, labels: np.ndarray | None, levels=None,
                    edges: bool = True, highlight: int = 0) -> None:
        rgb = _rgb(z, lut, levels)
        self.labels = None if labels is None else np.asarray(labels)
        if self.labels is not None and self.labels.shape == rgb.shape[:2]:
            inside = self.labels > 0
            colours = REGION_COLOURS[(self.labels[inside] - 1) % len(REGION_COLOURS)]
            rgb[inside] = 0.4 * rgb[inside] + 0.6 * colours
            if edges:
                rgb[region_perimeters(self.labels)] = (255, 230, 0)
            if highlight:
                rgb[self.labels == highlight] = (255, 255, 255)
        self.set_rgb(rgb)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self.labels is None or event.button() != QtCore.Qt.MouseButton.LeftButton:
            return
        row, col = (int(np.floor(v)) for v in self._pixel(event.position()))
        if 0 <= row < self.labels.shape[0] and 0 <= col < self.labels.shape[1]:
            self.label_clicked.emit(int(self.labels[row, col]))

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        pass

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        pass


def _previews(*pairs: tuple[str, QtWidgets.QWidget]) -> QtWidgets.QGridLayout:
    grid = QtWidgets.QGridLayout()
    for column, (title, preview) in enumerate(pairs):
        label = QtWidgets.QLabel(title)
        label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        grid.addWidget(label, 0, column)
        grid.addWidget(preview, 1, column, QtCore.Qt.AlignmentFlag.AlignHCenter)
    return grid


# ======================================================================= remove scars
class RemoveScarsDialog(QtWidgets.QDialog):
    """Remove Scars: stretches of one to *Maximum width* scan lines that stand out from the lines above and below
    them — by more than *Threshold* × the typical difference between neighbouring lines, over at least *Minimum
    length* pixels — marked in white on the left picture and replaced by the values interpolated across them on the
    right one.  *Bright and dark*, *Bright* or *Dark* scars.  OK removes them from the image (Undo: Ctrl+Z),
    *Create window* opens the result in a new window; *Help*: :data:`SCARS_HELP`."""

    def __init__(self, data: np.ndarray, colormap: str, reverse: bool = False, parent=None, threshold: float = 3.0,
                 min_length: int = 16, max_width: int = 4, kind: str = "both"):
        super().__init__(parent)
        self.setWindowTitle("Remove Scars")
        self.data = np.asarray(data, dtype=float)
        self.lut = lookup_table(colormap, reverse=reverse)
        self.create_window = False
        self.marked, self.removed = _RgbPreview(280), ImagePreview(280)
        self.spin_threshold = QtWidgets.QDoubleSpinBox()
        self.spin_threshold.setRange(0.5, 50.0)
        self.spin_threshold.setSingleStep(0.5)
        self.spin_threshold.setDecimals(1)
        self.spin_threshold.setValue(float(threshold))
        self.spin_threshold.setToolTip("How far a scar stands out from the lines above and below it, in units of the "
                                       "typical difference between neighbouring lines (lower: more scars)")
        self.spin_length = QtWidgets.QSpinBox()
        self.spin_length.setRange(1, 100000)
        self.spin_length.setSuffix(" px")
        self.spin_length.setValue(int(min_length))
        self.spin_length.setToolTip("A scar runs along a scan line over at least this many pixels")
        self.spin_width = QtWidgets.QSpinBox()
        self.spin_width.setRange(1, 20)
        self.spin_width.setSuffix(" lines")
        self.spin_width.setValue(int(max_width))
        self.spin_width.setToolTip("A scar is at most this many scan lines wide")
        self.combo_kind = QtWidgets.QComboBox()
        for key, text in defects.SCAR_KINDS.items():
            self.combo_kind.addItem(text.capitalize(), key)
        self.combo_kind.setCurrentIndex(max(0, self.combo_kind.findData(kind)))
        self.label_count = QtWidgets.QLabel()
        form = QtWidgets.QFormLayout()
        form.addRow("Threshold (× line noise):", self.spin_threshold)
        form.addRow("Minimum length:", self.spin_length)
        form.addRow("Maximum width:", self.spin_width)
        form.addRow("Scars:", self.combo_kind)
        form.addRow(self.label_count)
        self.btn_create = QtWidgets.QPushButton("Create window")
        self.btn_create.setToolTip("Open the image without its scars in a new window (this window is not changed)")
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel
                                             | QtWidgets.QDialogButtonBox.StandardButton.Help)
        buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setToolTip(
            "Remove the scars from the image of the window (Undo: Ctrl+Z)")
        self.btn_help = buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Help)
        self.btn_help.setToolTip(HELP_TIP)
        bottom = QtWidgets.QHBoxLayout()
        bottom.addWidget(self.btn_create)
        bottom.addStretch(1)
        bottom.addWidget(buttons)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(_previews(("Scars found (white)", self.marked), ("Without scars", self.removed)))
        layout.addLayout(form)
        layout.addLayout(bottom)
        self._timer = QtCore.QTimer(self, singleShot=True, interval=150)
        self._timer.timeout.connect(self.update_previews)
        for spin in (self.spin_threshold, self.spin_length, self.spin_width):
            spin.valueChanged.connect(self._timer.start)
        self.combo_kind.currentIndexChanged.connect(self._timer.start)
        self.btn_create.clicked.connect(self._create)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.helpRequested.connect(self.show_help)
        self.update_previews()

    def show_help(self) -> QtWidgets.QDialog:
        return show_tool_help(self, "Remove Scars", SCARS_HELP)

    def settings(self) -> tuple[float, int, int, str]:
        return (float(self.spin_threshold.value()), int(self.spin_length.value()), int(self.spin_width.value()),
                self.combo_kind.currentData())

    def update_previews(self) -> None:
        self._timer.stop()
        mask = defects.mark_scars(self.data, *self.settings())
        rgb = _rgb(self.data, self.lut)
        rgb[mask] = 255.0
        self.marked.set_rgb(rgb)
        self.removed.set_data(defects.interpolate_columns(self.data, mask), self.lut)
        self.label_count.setText(f"{int(mask.sum())} pixels in scars ({100 * mask.mean():.2g} % of the image)")

    def done(self, result: int) -> None:
        self._timer.stop()
        super().done(result)

    def _create(self) -> None:
        self.create_window = True
        self.accept()

    def step(self) -> dict:
        threshold, length, width, kind = self.settings()
        return {"step": defects.REMOVE_SCARS, "threshold": threshold, "min_length": length, "max_width": width,
                "kind": kind}


# ==================================================================== nonlinear filters
_FILTER_TIPS = {
    "median": "Each pixel: the median of the window — spikes and salt-and-pepper noise gone, edges kept sharp",
    "conservative": "Each pixel clipped to the lowest … highest value of its neighbours: only the pixels that "
                    "stand out alone change",
    "minimum": "Each pixel: the lowest value of the window (the heights eroded)",
    "maximum": "Each pixel: the highest value of the window (the heights dilated)",
    "kuwahara": "Each pixel: the mean of whichever corner square of the window varies least — noise smoothed, "
                "edges kept",
}


class NonlinearFilterDialog(QtWidgets.QDialog):
    """Nonlinear filters: the image as it is (*Raw data*) and filtered (*Filtered data*) by the *Filter* chosen over
    a *Window* of n × n pixels.  *Apply* filters the image of the window (Undo: Ctrl+Z), *Create Window* opens the
    result in a new window, *Exit* closes without change."""

    def __init__(self, data: np.ndarray, colormap: str, reverse: bool = False, parent=None, kind: str = "median",
                 size: int = 3):
        super().__init__(parent)
        self.setWindowTitle("Nonlinear Filters")
        self.data = np.asarray(data, dtype=float)
        self.lut = lookup_table(colormap, reverse=reverse)
        self.create_window = False
        self.raw, self.filtered = ImagePreview(260), ImagePreview(260)
        self.combo_filter = QtWidgets.QComboBox()
        for key, text in filters.RANK_FILTERS.items():
            self.combo_filter.addItem(text, key)
            self.combo_filter.setItemData(self.combo_filter.count() - 1, _FILTER_TIPS[key],
                                          QtCore.Qt.ItemDataRole.ToolTipRole)
        self.combo_filter.setCurrentIndex(max(0, self.combo_filter.findData(kind)))
        self.combo_size = QtWidgets.QComboBox()
        for n in filters.RANK_SIZES:
            self.combo_size.addItem(f"{n} × {n} px", n)
        self.combo_size.setCurrentIndex(max(0, self.combo_size.findData(int(size))))
        self.combo_size.setToolTip("The window around each pixel (Kuwahara: its four corner squares)")
        self.btn_apply = QtWidgets.QPushButton("Apply")
        self.btn_apply.setToolTip("Filter the image of the window (Undo: Ctrl+Z)")
        self.btn_apply.setDefault(True)
        self.btn_create = QtWidgets.QPushButton("Create Window")
        self.btn_create.setToolTip("Open the filtered image in a new window (this window is not changed)")
        self.btn_exit = QtWidgets.QPushButton("Exit")
        fields = QtWidgets.QFormLayout()
        fields.addRow("Filter:", self.combo_filter)
        fields.addRow("Window:", self.combo_size)
        buttons = QtWidgets.QVBoxLayout()
        for button in (self.btn_apply, self.btn_create, self.btn_exit):
            button.setMinimumWidth(110)
            buttons.addWidget(button)
        grid = QtWidgets.QGridLayout(self)
        grid.setHorizontalSpacing(24)
        grid.addLayout(_previews(("Raw data", self.raw), ("Filtered data", self.filtered)), 0, 0, 1, 2)
        grid.addLayout(fields, 1, 0, QtCore.Qt.AlignmentFlag.AlignTop)
        grid.addLayout(buttons, 1, 1, QtCore.Qt.AlignmentFlag.AlignRight)
        self.combo_filter.currentIndexChanged.connect(self.update_filtered)
        self.combo_size.currentIndexChanged.connect(self.update_filtered)
        self.btn_apply.clicked.connect(self.accept)
        self.btn_create.clicked.connect(self._create)
        self.btn_exit.clicked.connect(self.reject)
        self.raw.set_data(self.data, self.lut)
        self.update_filtered()

    def update_filtered(self, *_args) -> None:
        self.combo_filter.setToolTip(_FILTER_TIPS[self.combo_filter.currentData()])
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            out = filters.rank_filter(self.data, self.combo_filter.currentData(), self.combo_size.currentData())
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.filtered.set_data(out, self.lut)

    def _create(self) -> None:
        self.create_window = True
        self.accept()

    def step(self) -> dict:
        return {"step": filters.RANK_FILTER, "filter": self.combo_filter.currentData(),
                "size": int(self.combo_size.currentData())}


# ========================================================================== mask editor
class MaskEditorDialog(QtWidgets.QDialog):
    """The mask of an image (red on the picture).

    *Mark*: the pixels **above**, **below** or **between** levels (*Otsu*: the level that best splits the heights in
    two), the **outliers** (farther than *k* × the typical deviation from the median of their neighbours), or shapes
    drawn with the mouse (**rectangles**, **ellipses**: draw as many as wanted) — each put together with the mask as
    *Combine* says: replace it, add to it, remove from it or keep the common part.  *Change*: grow or shrink it by
    pixels, fill its holes, remove its parts smaller than n pixels, invert, clear.  *Undo* goes back one change.  OK
    gives the mask to the image's window (Process ▸ Mask: interpolate the masked data, level the image outside the
    mask, the grain analysis...).  *Help*: :data:`MASK_HELP`."""

    METHODS = {"above": "Values above the level", "below": "Values below the level",
               "between": "Values between the levels", "outliers": "Outliers", "rectangle": "Draw rectangles",
               "ellipse": "Draw ellipses"}

    def __init__(self, data: np.ndarray, colormap: str, reverse: bool = False, unit: str = "",
                 mask: np.ndarray | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Mask Editor")
        self.data = np.asarray(data, dtype=float)
        self.lut = lookup_table(colormap, reverse=reverse)
        self.mask: np.ndarray | None = None if mask is None or np.shape(mask) != self.data.shape else \
            np.asarray(mask, dtype=bool).copy()
        self._undo: list[np.ndarray | None] = []
        finite = self.data[np.isfinite(self.data)]
        low, high = (float(finite.min()), float(finite.max())) if finite.size else (0.0, 1.0)
        self.factor, self.unit = prefixed_unit(max(abs(low), abs(high)) or 1.0, unit)
        self.preview = MaskPreview(380)
        self.combo_method = QtWidgets.QComboBox()
        for key, text in self.METHODS.items():
            self.combo_method.addItem(text, key)
        self.spin_low, self.spin_high = self._level_spin(), self._level_spin()
        self.spin_low.setValue((low + 0.5 * (high - low)) / self.factor)
        self.spin_high.setValue(high / self.factor)
        self.btn_otsu = QtWidgets.QPushButton("Otsu")
        self.btn_otsu.setToolTip("The level that best splits the values in two groups (Otsu's method)")
        self.spin_sigma = QtWidgets.QDoubleSpinBox()
        self.spin_sigma.setRange(1.0, 50.0)
        self.spin_sigma.setValue(4.0)
        self.spin_sigma.setToolTip("Outliers: farther than this many times the typical deviation from the median of "
                                   "the 5 × 5 pixels around them")
        self.combo_combine = QtWidgets.QComboBox()
        for key, text in masks.COMBINE_MODES.items():
            self.combo_combine.addItem(text, key)
        self.btn_mark = QtWidgets.QPushButton("Mark")
        self.btn_mark.setToolTip("Mark the pixels chosen (the shapes: draw them on the picture)")
        mark = QtWidgets.QGroupBox("Mark")
        mark_form = QtWidgets.QFormLayout(mark)
        mark_form.addRow("Pixels:", self.combo_method)
        low_row = QtWidgets.QHBoxLayout()
        low_row.addWidget(self.spin_low, 1)
        low_row.addWidget(self.btn_otsu)
        self.label_low = QtWidgets.QLabel(f"Level ({self.unit}):" if self.unit else "Level:")
        self.label_high = QtWidgets.QLabel(f"Upper level ({self.unit}):" if self.unit else "Upper level:")
        mark_form.addRow(self.label_low, low_row)
        mark_form.addRow(self.label_high, self.spin_high)
        mark_form.addRow("Outliers (× deviation):", self.spin_sigma)
        mark_form.addRow("Combine:", self.combo_combine)
        mark_form.addRow(self.btn_mark)

        change = QtWidgets.QGroupBox("Change")
        change_grid = QtWidgets.QGridLayout(change)
        self.spin_pixels = QtWidgets.QSpinBox()
        self.spin_pixels.setRange(1, 100)
        self.spin_pixels.setSuffix(" px")
        self.spin_small = QtWidgets.QSpinBox()
        self.spin_small.setRange(2, 1000000)
        self.spin_small.setValue(10)
        self.spin_small.setSuffix(" px")
        self.btn_grow, self.btn_shrink = QtWidgets.QPushButton("Grow"), QtWidgets.QPushButton("Shrink")
        self.btn_fill = QtWidgets.QPushButton("Fill holes")
        self.btn_small = QtWidgets.QPushButton("Remove smaller than")
        self.btn_invert, self.btn_clear = QtWidgets.QPushButton("Invert"), QtWidgets.QPushButton("Clear")
        self.btn_undo = QtWidgets.QPushButton("Undo")
        change_grid.addWidget(self.btn_grow, 0, 0)
        change_grid.addWidget(self.btn_shrink, 0, 1)
        change_grid.addWidget(spin_field(self.spin_pixels, "100 px"), 0, 2)
        change_grid.addWidget(self.btn_small, 1, 0, 1, 2)
        change_grid.addWidget(spin_field(self.spin_small, "1000000 px"), 1, 2)
        change_grid.addWidget(self.btn_fill, 2, 0)
        change_grid.addWidget(self.btn_invert, 2, 1)
        change_grid.addWidget(self.btn_clear, 2, 2)
        change_grid.addWidget(self.btn_undo, 3, 0)
        self.label_info = QtWidgets.QLabel()
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel
                                             | QtWidgets.QDialogButtonBox.StandardButton.Help)
        buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setToolTip("Give the mask to the image's window")
        self.btn_help = buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Help)
        self.btn_help.setToolTip(HELP_TIP)
        left = QtWidgets.QVBoxLayout()
        left.addWidget(mark)
        left.addWidget(change)
        left.addWidget(self.label_info)
        left.addStretch(1)
        top = QtWidgets.QHBoxLayout()
        top.addLayout(left)
        top.addWidget(self.preview, 1, QtCore.Qt.AlignmentFlag.AlignTop)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(buttons)

        self.combo_method.currentIndexChanged.connect(self._method_changed)
        self.btn_otsu.clicked.connect(self._otsu)
        self.btn_mark.clicked.connect(self.mark)
        self.preview.shape_drawn.connect(self.add_shape)
        self.btn_grow.clicked.connect(lambda: self._change(masks.grow(self._current(), self.spin_pixels.value())))
        self.btn_shrink.clicked.connect(lambda: self._change(masks.shrink(self._current(), self.spin_pixels.value())))
        self.btn_fill.clicked.connect(lambda: self._change(masks.fill_holes(self._current())))
        self.btn_small.clicked.connect(lambda: self._change(masks.remove_small(self._current(),
                                                                                 self.spin_small.value())))
        self.btn_invert.clicked.connect(lambda: self._change(~self._current()))
        self.btn_clear.clicked.connect(lambda: self._change(None))
        self.btn_undo.clicked.connect(self.undo)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.helpRequested.connect(self.show_help)
        self._method_changed()
        self._show()

    def show_help(self) -> QtWidgets.QDialog:
        return show_tool_help(self, "Mask Editor", MASK_HELP)

    def _level_spin(self) -> QtWidgets.QDoubleSpinBox:
        spin = QtWidgets.QDoubleSpinBox()
        spin.setDecimals(5)
        spin.setRange(-1e12, 1e12)
        return spin

    def _current(self) -> np.ndarray:
        return self.mask if self.mask is not None else np.zeros(self.data.shape, dtype=bool)

    def method(self) -> str:
        return self.combo_method.currentData()

    def _method_changed(self, *_args) -> None:
        method = self.method()
        levels = method in ("above", "below", "between")
        for widget in (self.spin_low, self.btn_otsu, self.label_low):
            widget.setEnabled(levels)
        self.spin_high.setEnabled(method == "between")
        self.label_high.setEnabled(method == "between")
        self.spin_sigma.setEnabled(method == "outliers")
        self.label_low.setText(("Lower level" if method == "between" else "Level")
                               + (f" ({self.unit}):" if self.unit else ":"))
        drawing = method in ("rectangle", "ellipse")
        self.btn_mark.setEnabled(not drawing)
        if drawing:
            self.preview.start_shape(method == "ellipse")
        else:
            self.preview.stop_shape()

    def _otsu(self) -> None:
        level = masks.otsu_threshold(self.data)
        self.spin_low.setValue(level / self.factor)
        if self.method() not in ("above", "below"):
            self.combo_method.setCurrentIndex(self.combo_method.findData("above"))

    def new_pixels(self) -> np.ndarray:
        """The pixels chosen by the marking method (levels or outliers)."""
        method = self.method()
        low, high = self.spin_low.value() * self.factor, self.spin_high.value() * self.factor
        if method == "above":
            return masks.threshold_mask(self.data, low=low)
        if method == "below":
            return masks.threshold_mask(self.data, high=low)
        if method == "between":
            return masks.threshold_mask(self.data, *sorted((low, high)))
        return masks.outlier_mask(self.data, self.spin_sigma.value())

    def mark(self) -> None:
        self._change(masks.combine(self.mask, self.new_pixels(), self.combo_combine.currentData()))

    def add_shape(self, region: list) -> None:
        """A rectangle or ellipse drawn on the picture, put together with the mask (Replace: added, so that several
        shapes can be drawn)."""
        shape = masks.shape_mask(self.data.shape, region, "ellipse" if self.method() == "ellipse" else "rectangle")
        mode = self.combo_combine.currentData()
        self._change(masks.combine(self.mask, shape, "add" if mode == "replace" else mode))

    def _change(self, new: np.ndarray | None) -> None:
        self._undo.append(None if self.mask is None else self.mask.copy())
        self.mask = None if new is None or not np.any(new) else np.asarray(new, dtype=bool)
        self._show()

    def undo(self) -> None:
        if self._undo:
            self.mask = self._undo.pop()
            self._show()

    def _show(self) -> None:
        self.preview.show_mask(self.data, self.lut, self.mask)
        count = 0 if self.mask is None else int(self.mask.sum())
        self.label_info.setText(f"Masked: {count} pixels ({100 * count / max(self.data.size, 1):.3g} % of the image)")
        self.btn_undo.setEnabled(bool(self._undo))
