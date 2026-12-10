# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Image tool bar ▸ Redimension, Merge, Mirror, Rotate (with Symmetrize, user's wish) and Recalibrate.

Each one takes the image **as displayed** (its processing applied, every channel) and opens the result in a
new window "… (redimension)", "… (horizontal mirror)"..., the window itself unchanged; the channels of the
result note what was done (its processing bar: *Processed before: global plane subtracted → rotated by 90°*).

* :func:`derived_image` - the image's channels passed through an array function, in a new dataset
* :func:`redimensioned_image`, :func:`mirrored_image`, :func:`rotated_image`, :func:`symmetrized_image`,
  :func:`merged_image`, :func:`recalibrated_image` - the datasets of the tools
* :class:`RedimensionImageDialog`, :class:`MergeDialog`, :class:`RotateDialog`, :class:`SymmetrizeDialog`,
  :class:`ImageRecalibrateDialog` - their windows

The computations are in :mod:`yispm.processing.geometry`.
"""

from __future__ import annotations

import dataclasses

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import Axis, Channel, ImageData, plain_image
from ..core.units import parse_unit
from ..processing import geometry
from ..processing.geometry import MERGE_OPERATIONS
from ..processing.qpi import SYMMETRIES
from . import colormaps
from .curve_tools import AxisRecalibration, RecalibrationPage
from .image_tools import ImagePreview

MERGE_DEFAULT = 3   # images in the Merge window at first
MERGE_MAX = 12      # the most images it takes
ROTATIONS = {"rotate_90": (90.0, "Rotate +90° (counter-clockwise)"), "rotate_-90": (-90.0, "Rotate −90° (clockwise)"),
             "rotate_180": (180.0, "Rotate 180°")}


def _note(channel: Channel, note: str) -> dict:
    meta = dict(channel.meta)
    meta["Processing"] = " → ".join(t for t in (meta.get("Processing", ""), note) if t)
    return meta


def derived_image(window, transform, suffix: str, note: str, **changes) -> ImageData:
    """A new image "… (``suffix``)": every channel of ``window`` as displayed (processing applied) passed
    through ``transform`` (2D array → 2D array), ``note`` added to its processing, the dataset's fields
    ``changes`` (frame...) replaced."""
    processed, _state = window.processed_dataset()
    channels = [dataclasses.replace(c, data=np.asarray(transform(np.asarray(c.data, dtype=float)), dtype=float),
                                    meta=_note(c, note)) for c in processed.channels]
    return dataclasses.replace(processed, name=f"{window.dataset.name} ({suffix})", channels=channels, **changes)


# ------------------------------------------------------------------ redimension
def redimensioned_image(window, rows: int, cols: int) -> ImageData:
    """Redimension: the image on ``rows`` × ``cols`` pixels over the same frame (interpolated when enlarged,
    averaged when reduced)."""
    ds: ImageData = window.dataset
    nrows, ncols = ds.shape
    changes = {}
    if ds.axes:
        x_axis, y_axis = ds.axes
        changes["axes"] = [dataclasses.replace(x_axis, values=geometry.resampled_values(x_axis.values, cols)),
                           dataclasses.replace(y_axis, values=geometry.resampled_values(y_axis.values, rows))]
    return derived_image(window, lambda z: geometry.redimension(z, rows, cols), "redimension",
                         f"redimension {ncols}×{nrows} → {cols}×{rows} px", **changes)


class RedimensionImageDialog(QtWidgets.QDialog):
    """Redimension: the new number of rows and columns; *Keep aspect ratio* by number of points (the
    same rows / columns ratio), by image amplitude (square pixels: the ratio of the frame's height and width) or
    not."""

    def __init__(self, rows: int, cols: int, x_size: float = 0.0, y_size: float = 0.0, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Redimension")
        self.rows, self.cols = rows, cols
        self.sizes = (x_size, y_size)
        self._busy = False
        form = QtWidgets.QFormLayout()
        for text, value in (("Actual rows number:", rows), ("Actual columns number:", cols)):
            shown = QtWidgets.QLineEdit(str(value))
            shown.setReadOnly(True)
            shown.setEnabled(False)
            form.addRow(text, shown)
        self.spin_rows, self.spin_cols = QtWidgets.QSpinBox(), QtWidgets.QSpinBox()
        for spin, value in ((self.spin_rows, rows), (self.spin_cols, cols)):
            spin.setRange(1, 16384)
            spin.setValue(value)
        form.addRow("New rows number:", self.spin_rows)
        form.addRow("New columns number:", self.spin_cols)
        box = QtWidgets.QGroupBox("Keep aspect ratio")
        box_layout = QtWidgets.QVBoxLayout(box)
        self.radios = {}
        for key, text, tip in (("points", "By number of points", "The same ratio of rows to columns"),
                               ("amplitude", "By image amplitude", "Square pixels: rows / columns = height / width "
                                                                   "of the frame"),
                               ("disabled", "Disabled", "Any number of rows and columns")):
            radio = QtWidgets.QRadioButton(text)
            radio.setToolTip(tip)
            box_layout.addWidget(radio)
            self.radios[key] = radio
        self.radios["amplitude"].setEnabled(x_size > 0 and y_size > 0)
        self.radios["points"].setChecked(True)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(box)
        layout.addWidget(buttons)
        self.spin_rows.valueChanged.connect(lambda *_: self._follow("rows"))
        self.spin_cols.valueChanged.connect(lambda *_: self._follow("cols"))
        for radio in self.radios.values():
            radio.toggled.connect(lambda checked: checked and self._follow("rows"))

    def keep(self) -> str:
        return next(key for key, radio in self.radios.items() if radio.isChecked())

    def ratio(self) -> float | None:
        """Columns per row to keep: as now (by number of points), the frame's width / height (by image amplitude:
        square pixels), or None (Disabled)."""
        keep = self.keep()
        if keep == "points":
            return self.cols / self.rows
        if keep == "amplitude":
            x_size, y_size = self.sizes
            return x_size / y_size
        return None

    def _follow(self, changed: str) -> None:
        ratio = self.ratio()
        if self._busy or ratio is None:
            return
        self._busy = True
        if changed == "rows":
            self.spin_cols.setValue(max(1, round(self.spin_rows.value() * ratio)))
        else:
            self.spin_rows.setValue(max(1, round(self.spin_cols.value() / ratio)))
        self._busy = False

    def new_size(self) -> tuple[int, int]:
        """(rows, columns) chosen."""
        return self.spin_rows.value(), self.spin_cols.value()


# ---------------------------------------------------------------- mirror, rotate
def mirrored_image(window, kind: str = "horizontal") -> ImageData:
    """Horizontal mirror (left ↔ right) or vertical mirror (top ↔ bottom) of the image, the frame kept."""
    text = {"horizontal": "horizontal mirror (left ↔ right)", "vertical": "vertical mirror (top ↔ bottom)"}[kind]
    return derived_image(window, lambda z: geometry.mirror(z, kind), f"{kind} mirror", text)


def rotated_image(window, degrees: float, expand: bool = True, fill: str = "none") -> ImageData:
    """The image turned by ``degrees`` (counter-clockwise; negative: clockwise) about its centre.  Multiples of
    90° are exact; other angles are interpolated, the pixels keep their size and the corners without data are
    empty, or filled (``fill``, user's wish: :data:`.geometry.CORNER_FILLS`) — ``expand``: the whole turned image
    (more pixels), else the image's size (corners cut).  Raises ValueError for an image with its own axes (e.g. Bias
    against Line) turned otherwise than by 180°."""
    ds: ImageData = window.dataset
    turns = geometry.quarter_turns(degrees)
    if ds.axes and turns not in (0, 2):
        raise ValueError("This image has its own axes (e.g. Bias against Line): it turns by 180° only "
                         "(X and Y are different quantities)")
    rows, cols = ds.shape
    has_size = ds.x_size > 0 and ds.y_size > 0
    pixel = (ds.y_size / rows, ds.x_size / cols) if has_size else (1.0, 1.0)
    exact = turns is not None and (expand or turns % 2 == 0 or rows == cols)
    new_rows, new_cols = geometry.rotated_shape((rows, cols), degrees, pixel, expand)
    changes = {"origin": (0.0, 0.0), "angle": (ds.angle - degrees + 180.0) % 360.0 - 180.0}
    if has_size:
        if exact and turns % 2:  # a quarter turn: the pixels turn too
            changes.update(x_size=ds.y_size, y_size=ds.x_size)
        else:
            changes.update(x_size=new_cols * pixel[1], y_size=new_rows * pixel[0])
    direction = "counter-clockwise" if degrees > 0 else "clockwise"
    angle = f"{abs(degrees):g}°"
    note = f"rotated by {angle} ({direction})" if degrees % 180 else f"rotated by {angle}"
    if turns is None:
        note += ", whole image" if expand else ", corners cut"
    if fill != "none" and not exact:
        note += f", empty corners filled: {geometry.CORNER_FILLS[fill].lower()}"
    suffix = f"rotated {'+' if degrees > 0 and degrees % 180 else ''}{degrees:g}°"
    return derived_image(window, lambda z: geometry.rotate(z, degrees, pixel, expand, fill), suffix, note, **changes)


class RotateDialog(QtWidgets.QDialog):
    """Rotate by an angle: the direction (counter-clockwise / clockwise), the angle, what is kept (the whole
    turned image, or the image's size) and whether the empty corners are filled, and how (user's wish); a preview of
    the result."""

    def __init__(self, data: np.ndarray, pixel: tuple[float, float], colormap: str, reverse: bool = False,
                 parent=None, degrees: float = 45.0, expand: bool = True, fill: str = "none"):
        super().__init__(parent)
        self.setWindowTitle("Rotate image")
        step = max(1, int(np.ceil(max(data.shape) / 200)))  # (a small copy for the preview)
        self.data = np.asarray(data, dtype=float)[::step, ::step]
        self.pixel = (pixel[0] * step, pixel[1] * step)
        self.lut = colormaps.lookup_table(colormap, reverse=reverse)
        self.radio_ccw = QtWidgets.QRadioButton("Counter-clockwise")
        self.radio_cw = QtWidgets.QRadioButton("Clockwise")
        (self.radio_ccw if degrees >= 0 else self.radio_cw).setChecked(True)
        direction = QtWidgets.QGroupBox("Direction")
        direction_layout = QtWidgets.QVBoxLayout(direction)
        direction_layout.addWidget(self.radio_ccw)
        direction_layout.addWidget(self.radio_cw)
        self.spin_angle = QtWidgets.QDoubleSpinBox()
        self.spin_angle.setRange(0.0, 360.0)
        self.spin_angle.setDecimals(2)
        self.spin_angle.setSuffix(" °")
        self.spin_angle.setValue(abs(degrees))
        result = QtWidgets.QGroupBox("Result")
        result_layout = QtWidgets.QVBoxLayout(result)
        self.radio_expand = QtWidgets.QRadioButton("Whole turned image (more pixels, empty corners)")
        self.radio_crop = QtWidgets.QRadioButton("Same size as the image (corners cut)")
        (self.radio_expand if expand else self.radio_crop).setChecked(True)
        result_layout.addWidget(self.radio_expand)
        result_layout.addWidget(self.radio_crop)
        # the empty corners (user's wish): left without data, or filled — the user chooses
        corners = QtWidgets.QGroupBox("Empty corners")
        corners_layout = QtWidgets.QVBoxLayout(corners)
        self.chk_fill = QtWidgets.QCheckBox("Fill the corners with data")
        self.chk_fill.setToolTip("Ticked: the corners the turned image does not cover are filled as chosen below; "
                                 "unticked: they have no data (shown empty)")
        self.combo_fill = QtWidgets.QComboBox()
        for key, text in geometry.CORNER_FILLS.items():
            if key != "none":
                self.combo_fill.addItem(text, key)
        self.combo_fill.setToolTip("Nearest edge value: each corner pixel takes the value of the image's edge nearest "
                                   "to it; Mirrored: the image mirrored at its edges; Periodic: the image repeated; "
                                   "Mean value: the image's mean")
        fill = fill if fill in geometry.CORNER_FILLS else "none"
        self.chk_fill.setChecked(fill != "none")
        self.combo_fill.setCurrentIndex(max(0, self.combo_fill.findData(fill if fill != "none" else "mirror")))
        corners_layout.addWidget(self.chk_fill)
        corners_layout.addWidget(self.combo_fill)
        result_layout.addWidget(corners)
        self.preview = ImagePreview(220)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        controls = QtWidgets.QVBoxLayout()
        controls.addWidget(direction)
        angle_row = QtWidgets.QHBoxLayout()
        angle_row.addWidget(QtWidgets.QLabel("Angle:"))
        angle_row.addWidget(self.spin_angle, 1)
        controls.addLayout(angle_row)
        controls.addWidget(result)
        controls.addStretch(1)
        top = QtWidgets.QHBoxLayout()
        top.addLayout(controls)
        top.addWidget(self.preview)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(buttons)
        for widget in (self.radio_ccw, self.radio_expand, self.chk_fill):
            widget.toggled.connect(self._update)
        self.spin_angle.valueChanged.connect(self._update)
        self.combo_fill.currentIndexChanged.connect(self._update)
        self._update()

    def degrees(self) -> float:
        """The angle chosen: positive counter-clockwise."""
        return self.spin_angle.value() * (1 if self.radio_ccw.isChecked() else -1)

    def expand(self) -> bool:
        return self.radio_expand.isChecked()

    def fill(self) -> str:
        """How the empty corners are filled ("none": left without data; :data:`.geometry.CORNER_FILLS`)."""
        return self.combo_fill.currentData() if self.chk_fill.isChecked() else "none"

    def _update(self, *_args) -> None:
        degrees, expand = self.degrees(), self.expand()
        turns = geometry.quarter_turns(degrees)
        rows, cols = self.data.shape
        exact = turns is not None and (expand or turns % 2 == 0 or rows == cols)  # (as rotated_image)
        self.chk_fill.setEnabled(not exact)  # (a quarter turn of the whole image: no empty corner)
        self.combo_fill.setEnabled(not exact and self.chk_fill.isChecked())
        turned = geometry.rotate(self.data, degrees, self.pixel, expand, self.fill())
        dy, dx = self.pixel
        self.preview.set_pixel_aspect(dy / dx if exact and turns % 2 else dx / dy)  # (a quarter turn: pixels too)
        self.preview.set_data(turned, self.lut)


# ------------------------------------------------------------------- symmetrize
def pixel_of(ds: ImageData) -> tuple[float, float]:
    """The size of a pixel (along Y, along X): of the frame, else of the axes' steps, else 1 (pixels)."""
    rows, cols = ds.shape
    if ds.axes:
        x_axis, y_axis = ds.axes
        steps = [abs(float(v[-1] - v[0])) / (len(v) - 1) if len(v) > 1 else 1.0 for v in (y_axis.values,
                                                                                            x_axis.values)]
        return steps[0] or 1.0, steps[1] or 1.0
    if ds.x_size > 0 and ds.y_size > 0:
        return ds.y_size / rows, ds.x_size / cols
    return 1.0, 1.0


def origin_pixel(ds: ImageData) -> tuple[float, float] | None:
    """(row, column) of the point (0, 0) of the image's axes (or frame), fractional — row 0 at the top — when it is
    strictly inside the image (e.g. k = 0 of a Fourier transform made into an image); None otherwise (a scan whose
    frame starts at 0: its corner)."""
    rows, cols = ds.shape
    if ds.axes:
        x_axis, y_axis = ds.axes
        x, y = np.asarray(x_axis.values, dtype=float), np.asarray(y_axis.values, dtype=float)
        if len(x) < 2 or len(y) < 2:
            return None
        col = float(np.interp(0.0, x, np.arange(cols))) if x[0] < 0 < x[-1] else None
        up = float(np.interp(0.0, y, np.arange(rows))) if y[0] < 0 < y[-1] else None
        return None if col is None or up is None else (rows - 1 - up, col)
    if not (ds.x_size > 0 and ds.y_size > 0):
        return None
    x0, y0 = (float(v) for v in ds.origin)
    if not (x0 < 0 < x0 + ds.x_size and y0 < 0 < y0 + ds.y_size):
        return None
    col = (0.0 - x0) / ds.x_size * cols - 0.5
    return rows - 1 - ((0.0 - y0) / ds.y_size * rows - 0.5), col


def symmetrized_image(window, kind: str, mirror_angle: float = 0.0, about_origin: bool = False) -> ImageData:
    """Symmetrize (user's wish): every channel of the image shown averaged over the operations of the symmetry ``kind``
    (:data:`.qpi.SYMMETRIES`) about the middle of the image, or — ``about_origin`` — about the point (0, 0) of its axes
    (:func:`origin_pixel`; e.g. a Fourier transform: about k = 0), in a new window."""
    ds: ImageData = window.dataset
    centre = origin_pixel(ds) if about_origin else None
    if about_origin and centre is None:
        raise ValueError("The point (0, 0) of this image's axes is not inside it: symmetrize about its middle")
    pixel = pixel_of(ds)
    name, _turns, mirrors = SYMMETRIES[kind]
    note = f"symmetrized: {name}" + (f", mirror line at {mirror_angle:g}°" if mirrors else "") + \
        (", about (0, 0)" if about_origin else ", about the middle")
    return derived_image(window, lambda z: geometry.symmetrize(z, kind, pixel, centre, mirror_angle),
                         f"symmetrized {name.split(' ')[0]}", note)


class SymmetrizeDialog(QtWidgets.QDialog):
    """Symmetrize (user's wish): the symmetry (C2, C3, C4, C6 rotations, with mirrors, or a mirror alone), the angle of
    the mirror line, the centre (the middle of the image, or the point (0, 0) of its axes when it is inside — e.g.
    k = 0 of a transform made into an image); a preview of the result."""

    def __init__(self, data: np.ndarray, pixel: tuple[float, float], colormap: str, reverse: bool = False,
                 origin: tuple[float, float] | None = None, parent=None, kind: str = "c6",
                 mirror_angle: float = 0.0):
        super().__init__(parent)
        self.setWindowTitle("Symmetrize")
        step = max(1, int(np.ceil(max(data.shape) / 200)))  # (a small copy for the preview)
        self.data = np.asarray(data, dtype=float)[::step, ::step]
        self.pixel = (pixel[0] * step, pixel[1] * step)
        self.origin = None if origin is None else (origin[0] / step, origin[1] / step)
        self.lut = colormaps.lookup_table(colormap, reverse=reverse)
        self.combo_kind = QtWidgets.QComboBox()
        for key, (text, _turns, _mirrors) in SYMMETRIES.items():
            if key != "none":
                self.combo_kind.addItem(text, key)
        self.combo_kind.setCurrentIndex(max(0, self.combo_kind.findData(kind)))
        self.combo_kind.setToolTip("The image averaged over these operations: N rotations of 360°/N about the centre "
                                   "(with mirrors: each also after the mirror)")
        self.spin_mirror = QtWidgets.QDoubleSpinBox()
        self.spin_mirror.setRange(-180.0, 180.0)
        self.spin_mirror.setDecimals(1)
        self.spin_mirror.setSuffix(" °")
        self.spin_mirror.setValue(mirror_angle)
        self.spin_mirror.setToolTip("The angle of the mirror line from X (counter-clockwise)")
        self.radio_middle = QtWidgets.QRadioButton("The middle of the image")
        self.radio_origin = QtWidgets.QRadioButton("The point (0, 0) of its axes")
        self.radio_origin.setToolTip("E.g. k = 0 of a Fourier transform made into an image (2D FFT ▸ Create Window)")
        self.radio_origin.setEnabled(origin is not None)
        (self.radio_origin if origin is not None else self.radio_middle).setChecked(True)
        form = QtWidgets.QFormLayout()
        form.addRow("Symmetry:", self.combo_kind)
        form.addRow("Mirror line:", self.spin_mirror)
        centre = QtWidgets.QGroupBox("Centre")
        centre_layout = QtWidgets.QVBoxLayout(centre)
        centre_layout.addWidget(self.radio_middle)
        centre_layout.addWidget(self.radio_origin)
        self.preview = ImagePreview(220)
        dy, dx = self.pixel
        self.preview.set_pixel_aspect(dx / dy)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        controls = QtWidgets.QVBoxLayout()
        controls.addLayout(form)
        controls.addWidget(centre)
        note = QtWidgets.QLabel("Every point becomes the average of the points the operations take it to: a lattice "
                                "or a Fourier transform made perfectly symmetric (noise and distortion averaged).")
        note.setWordWrap(True)
        note.setStyleSheet("color: #777;")
        note.setMaximumWidth(260)
        controls.addWidget(note)
        controls.addStretch(1)
        top = QtWidgets.QHBoxLayout()
        top.addLayout(controls)
        top.addWidget(self.preview)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(buttons)
        self.combo_kind.currentIndexChanged.connect(self._update)
        self.spin_mirror.valueChanged.connect(self._update)
        self.radio_origin.toggled.connect(self._update)
        self._update()

    def kind(self) -> str:
        return self.combo_kind.currentData()

    def mirror_angle(self) -> float:
        return self.spin_mirror.value()

    def about_origin(self) -> bool:
        return self.radio_origin.isEnabled() and self.radio_origin.isChecked()

    def _update(self, *_args) -> None:
        self.spin_mirror.setEnabled(SYMMETRIES[self.kind()][2])
        centre = self.origin if self.about_origin() else None
        self.preview.set_data(geometry.symmetrize(self.data, self.kind(), self.pixel, centre, self.mirror_angle()),
                              self.lut)


# ------------------------------------------------------------------------ merge
def merged_image(windows: list, factors: list[float], operation: str = "add") -> ImageData:
    """Merge: factor₁·image₁ (+, × or ÷) factor₂·image₂ ... of the images shown in ``windows`` (their processing
    applied), in the frame of the first one; images of other sizes are first redimensioned to its pixels."""
    if len(windows) < 2:
        raise ValueError("Choose at least two images to merge")
    first = windows[0]
    shape = first.processed_data().shape
    images = []
    for window in windows:
        z = np.asarray(window.processed_data(), dtype=float)
        images.append(z if z.shape == shape else geometry.redimension(z, *shape))
    values = geometry.merge(images, factors, operation)
    quantities = [window.displayed_quantity() for window in windows]
    unit = geometry.merged_unit([u for _, u in quantities], operation)
    symbol = MERGE_OPERATIONS[operation][1]
    formula = f" {symbol} ".join(f"{f:g}·[{w.dataset.name}]" for w, f in zip(windows, factors))
    names = {n for n, _ in quantities}
    name = names.pop() if operation == "add" and len(names) == 1 else "Merged"
    processed, _state = first.processed_dataset()
    base = processed.channels[first.combo_channel.currentIndex()]
    channel = dataclasses.replace(base, name=name, unit=unit, data=values, direction="",
                                  meta=_note(base, f"merge: {formula}"))
    # one image, also when the first one is a movie
    return dataclasses.replace(plain_image(processed), name=f"{first.dataset.name} (merged)", channels=[channel],
                               info={**processed.info, "Merged": formula})


class MergeDialog(QtWidgets.QDialog):
    """Merge: *Image k Factor* for each image, the *Operation* (Addition, Multiplication, Division,
    from left to right), the images (#1, #2, ...; *Choose image*) and the MERGED image (*Apply*;
    *Create window* under it opens it in a new window, the Merge window staying open for another merge).
    *Number of images* sets how many (3 at first, up to :data:`MERGE_MAX`): the pictures fill two rows column
    by column (more rows only beside a taller list of factors, or on a narrow screen), so that more images
    widen the window to the right — every picture seen.  OK opens the merged image in a new window (none
    again when Create window just opened that merge)."""

    THUMBNAIL = 130
    open_dataset = QtCore.Signal(object, object)  # Create window: (the merged image, the window of #1)

    def __init__(self, windows: list, active=None, parent=None, count: int = MERGE_DEFAULT):
        super().__init__(parent)
        self.setWindowTitle("Merge")
        self.windows = list(windows)  # the image windows that can be chosen
        self.chosen: list = [None] * MERGE_MAX
        self.result: np.ndarray | None = None
        self.created: tuple | None = None  # the merge Create window opened last (images, factors, operation)
        self.spin_count = QtWidgets.QSpinBox()
        self.spin_count.setRange(2, MERGE_MAX)
        self.spin_count.setToolTip(f"How many images to merge, up to {MERGE_MAX}")
        factors = QtWidgets.QFormLayout()
        self.factor_form = factors
        self.factor_edits: list[QtWidgets.QLineEdit] = []
        validator = QtGui.QDoubleValidator(self)
        validator.setNotation(QtGui.QDoubleValidator.Notation.ScientificNotation)
        for k in range(MERGE_MAX):
            edit = QtWidgets.QLineEdit("1")
            edit.setValidator(validator)
            edit.setMaximumWidth(80)
            edit.editingFinished.connect(self.apply)
            factors.addRow(f"Image {k + 1} Factor:", edit)
            self.factor_edits.append(edit)
        operation = QtWidgets.QGroupBox("Operation:")
        operation_layout = QtWidgets.QVBoxLayout(operation)
        self.operation_radios = {}
        for key, (text, _symbol) in MERGE_OPERATIONS.items():
            radio = QtWidgets.QRadioButton(text)
            operation_layout.addWidget(radio)
            self.operation_radios[key] = radio
        self.operation_radios["add"].setChecked(True)
        self.btn_apply = QtWidgets.QPushButton("Apply")
        self.btn_apply.setToolTip("Show the merged image")
        self.btn_apply.clicked.connect(self.apply)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setToolTip(
            "Open the merged image in a new window and close the Merge window")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.note = QtWidgets.QLabel()
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color: #805000;")
        self.note.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        # the settings, packed at the top (Apply, OK and Cancel right under the operation), the notes under them
        self.controls = QtWidgets.QWidget()
        controls = QtWidgets.QVBoxLayout(self.controls)
        controls.setContentsMargins(0, 0, 0, 0)
        count_row = QtWidgets.QHBoxLayout()
        count_row.addWidget(QtWidgets.QLabel("Number of images:"))
        count_row.addWidget(self.spin_count)
        count_row.addStretch(1)
        controls.addLayout(count_row)
        controls.addLayout(factors)
        controls.addWidget(operation)
        controls.addWidget(self.btn_apply)
        controls.addWidget(buttons)
        left = QtWidgets.QVBoxLayout()
        left.addWidget(self.controls)
        left.addWidget(self.note)
        left.addStretch(1)
        # the images, column after column, the MERGED image after the last one (see _place_pictures)
        self.slots = []
        self.pictures = QtWidgets.QGridLayout()
        scroll_widget = QtWidgets.QWidget()
        scroll_widget.setLayout(self.pictures)
        self.pictures_widget = scroll_widget
        width = self.THUMBNAIL + 40
        for k in range(MERGE_MAX):
            slot = QtWidgets.QWidget(scroll_widget)
            slot.setFixedWidth(width)
            column = QtWidgets.QVBoxLayout(slot)
            column.setContentsMargins(0, 0, 0, 0)
            name = QtWidgets.QLabel(f"#{k + 1}:")
            name.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
            name.setFixedHeight(name.fontMetrics().height() + 8)  # one line (the whole name: its tool tip)
            name.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
            picture = QtWidgets.QLabel()
            picture.setFixedSize(self.THUMBNAIL, self.THUMBNAIL)
            picture.setFrameShape(QtWidgets.QFrame.Shape.Panel)
            picture.setFrameShadow(QtWidgets.QFrame.Shadow.Sunken)
            picture.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            choose = QtWidgets.QPushButton("Choose image")
            choose.clicked.connect(lambda *_args, index=k: self._choose_menu(index))
            column.addWidget(name)
            column.addWidget(picture, 0, QtCore.Qt.AlignmentFlag.AlignHCenter)
            column.addWidget(choose)
            self.slots.append((slot, name, picture))
        self.merged_box = QtWidgets.QGroupBox("MERGED image:", scroll_widget)
        self.merged_box.setFixedWidth(width)
        merged_layout = QtWidgets.QVBoxLayout(self.merged_box)
        self.merged_preview = ImagePreview(self.THUMBNAIL)
        self.btn_create = QtWidgets.QPushButton("Create window")
        self.btn_create.setToolTip("Open the merged image in a new window (the Merge window stays open for "
                                   "another merge)")
        self.btn_create.clicked.connect(self.create_window)
        merged_layout.addWidget(self.merged_preview, 0, QtCore.Qt.AlignmentFlag.AlignHCenter)
        merged_layout.addWidget(self.btn_create)
        # (a larger window: the pictures stay together at the top left)
        self.pictures.setRowStretch(MERGE_MAX + 1, 1)
        self.pictures.setColumnStretch(MERGE_MAX + 1, 1)
        self.scroll = QtWidgets.QScrollArea()  # (scroll bars only when the screen is too small for the pictures)
        self.scroll.setWidget(scroll_widget)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.top = QtWidgets.QHBoxLayout()
        self.top.addLayout(left)
        self.top.addWidget(self.scroll, 1)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(self.top, 1)
        self.spin_count.valueChanged.connect(self._count_changed)
        for radio in self.operation_radios.values():
            radio.toggled.connect(lambda checked: checked and self.apply())
        # #1: the active image, #2: the next one (the others are chosen)
        others = [w for w in self.windows if w is not active]
        for k, window in enumerate(([active] if active is not None else []) + others[:1]):
            self.choose(k, window)
        self.spin_count.setValue(max(2, min(MERGE_MAX, int(count))))
        self._count_changed()

    # -- the images --------------------------------------------------------------
    def count(self) -> int:
        return self.spin_count.value()

    def _count_changed(self, *_args) -> None:
        n = self.count()
        for k in range(MERGE_MAX):
            self.factor_form.setRowVisible(k, k < n)
        self.factor_form.invalidate()
        self._place_pictures()
        self.apply()
        self._fit()

    def _room(self) -> QtCore.QSize:
        """The room the screen leaves for the pictures: its free area less the settings and the window's frame."""
        widget = self if self.isVisible() or self.parentWidget() is None else self.parentWidget()
        screen = widget.screen() or QtGui.QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        margins = self.layout().contentsMargins()
        width = (area.width() - margins.left() - margins.right() - max(0, self.top.spacing())
                 - self.controls.sizeHint().width() - 24)
        return QtCore.QSize(width, area.height() - margins.top() - margins.bottom() - 48)  # (- the title bar)

    def rows(self) -> int:
        """Rows of pictures: two — more beside a taller list of factors (many images), or when the screen is too
        narrow for the columns."""
        places = self.count() + 1  # (the images and the MERGED one)
        height = max(self.slots[0][0].sizeHint().height(), self.merged_box.sizeHint().height())
        spacing = max(0, self.pictures.verticalSpacing())
        rows = max(2, round((self.controls.sizeHint().height() + spacing) / (height + spacing)))
        width, spacing = self.merged_box.minimumWidth(), max(0, self.pictures.horizontalSpacing())
        margins = self.pictures.contentsMargins()
        room = self._room().width() - margins.left() - margins.right()
        while rows < places and -(-places // rows) * (width + spacing) - spacing > room:
            rows += 1
        return min(rows, places)

    def _place_pictures(self) -> None:
        """The pictures column after column (#1 over #2, #3 over #4...), the MERGED one after the last image:
        more images, more columns on the right — the pictures already chosen keep their places."""
        n, rows = self.count(), self.rows()
        for k, (slot, _name, _picture) in enumerate(self.slots):
            self.pictures.removeWidget(slot)
            slot.setVisible(k < n)
            if k < n:
                self.pictures.addWidget(slot, k % rows, k // rows)
        self.pictures.removeWidget(self.merged_box)
        self.pictures.addWidget(self.merged_box, n % rows, n // rows)

    def _fit(self) -> None:
        """The window's size: every picture seen without a scroll bar (at most the screen's), the window moved
        back onto the screen when it grew past its edge."""
        self.pictures.invalidate()
        grid, room = self.pictures_widget.sizeHint(), self._room()
        self.scroll.setMinimumSize(min(grid.width(), room.width()), min(grid.height(), room.height()))
        self.layout().activate()
        self.resize(self.sizeHint())
        if self.isVisible():
            area = self.screen().availableGeometry()
            frame = self.frameGeometry()
            x = max(area.left(), min(frame.left(), area.right() - frame.width()))
            y = max(area.top(), min(frame.top(), area.bottom() - frame.height()))
            if (x, y) != (frame.left(), frame.top()):
                self.move(x, y)

    def choose(self, index: int, window) -> None:
        """Image #``index + 1``: ``window`` (None: none)."""
        self.chosen[index] = window
        _slot, name, picture = self.slots[index]
        if window is None:
            name.setText(f"#{index + 1}:")
            picture.clear()
        else:
            name.setText(f"#{index + 1}: {window.dataset.name}")
            name.setToolTip(window.windowTitle())
            pixmap = QtGui.QPixmap.fromImage(window.plot.map_image(min_size=self.THUMBNAIL))
            picture.setPixmap(pixmap.scaled(self.THUMBNAIL - 4, self.THUMBNAIL - 4,
                                            QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                                            QtCore.Qt.TransformationMode.SmoothTransformation))
        self.apply()

    def _choose_menu(self, index: int) -> None:
        menu = QtWidgets.QMenu(self)
        for window in self.windows:
            menu.addAction(window.windowTitle(), lambda *_args, w=window: self.choose(index, w))
        menu.addSeparator()
        menu.addAction("(none)", lambda *_args: self.choose(index, None))
        button = self.slots[index][0].findChild(QtWidgets.QPushButton)
        menu.exec(button.mapToGlobal(QtCore.QPoint(0, button.height())))
        menu.deleteLater()

    def operation(self) -> str:
        return next(key for key, radio in self.operation_radios.items() if radio.isChecked())

    def selection(self) -> tuple[list, list[float]]:
        """The images chosen (in order, empty places left out) and their factors."""
        windows, factors = [], []
        for k in range(self.count()):
            if self.chosen[k] is not None:
                windows.append(self.chosen[k])
                try:
                    factors.append(float(self.factor_edits[k].text().replace(",", ".")))
                except ValueError:
                    factors.append(1.0)
        return windows, factors

    # -- the merged image --------------------------------------------------------
    def apply(self) -> np.ndarray | None:
        """Apply: the merged image in the MERGED picture (and the notes: other sizes, other units)."""
        windows, factors = self.selection()
        notes = []
        self.result = None
        self.btn_create.setEnabled(False)
        if len(windows) < 2:
            self.merged_preview.set_data(np.full((2, 2), np.nan), colormaps.lookup_table())
            self.note.setText("Choose at least two images")
            return None
        try:
            shape = windows[0].processed_data().shape
            if any(w.processed_data().shape != shape for w in windows[1:]):
                notes.append(f"Images of other sizes are redimensioned to the {shape[1]}×{shape[0]} pixels of #1.")
            units = {parse_unit(w.displayed_quantity()[1])[1] for w in windows}
            if self.operation() == "add" and len(units) > 1:
                notes.append("The images have different units (" + ", ".join(sorted(u or "no unit" for u in units))
                             + "): the sum takes the unit of #1.")
            self.result = merged_image(windows, factors, self.operation()).channels[0].data
        except (RuntimeError, ValueError) as exc:  # (a window closed meanwhile...)
            self.note.setText(str(exc))
            return None
        first = windows[0]
        self.merged_preview.set_pixel_aspect(first.plot.pixel_aspect())  # (in the frame of the first image)
        self.merged_preview.set_data(self.result, colormaps.lookup_table(first.colormap_name,
                                                                        reverse=first.reversed_colours))
        self.note.setText("  ".join(notes))
        self.btn_create.setEnabled(True)
        return self.result

    def _merge(self) -> tuple:
        """What is merged now: the images, their factors and the operation."""
        windows, factors = self.selection()
        return tuple(windows), tuple(factors), self.operation()

    def create_window(self) -> ImageData | None:
        """Create window: the merged image in a new window (:attr:`open_dataset`); the Merge window stays open for
        another merge."""
        if self.apply() is None:
            return None
        try:
            dataset = self.dataset()
        except (RuntimeError, ValueError) as exc:
            self.note.setText(str(exc))
            return None
        self.created = self._merge()
        self.open_dataset.emit(dataset, self.selection()[0][0])
        return dataset

    def already_created(self) -> bool:
        """Whether Create window opened just this merge (OK then opens no second window of it)."""
        return self.created is not None and self.created == self._merge()

    def accept(self) -> None:
        if len(self.selection()[0]) < 2:
            self.note.setText("Choose at least two images (Choose image)")
            return
        super().accept()

    def dataset(self) -> ImageData:
        """The merged image, for a new window."""
        windows, factors = self.selection()
        return merged_image(windows, factors, self.operation())


# ------------------------------------------------------------------- recalibrate
def recalibrated_image(window, x_cal: AxisRecalibration, y_cal: AxisRecalibration, z_cal: AxisRecalibration,
                       relative: bool = False, z_base: str | None = None) -> ImageData:
    """Recalibrate: new X, Y and Z = value × factor + offset (other units possible).

    X and Y: the frame's edges as shown (Left / Right, Bottom / Top) — a scan stays a scan when X and Y keep one
    unit (an offset moves its origin), else it becomes an image with its own axes; a negative factor mirrors the
    image.  Z: the channels in the unit of the one shown (``z_base``; the other channels are not changed),
    ``relative``: their values relative to their minimum / centre / maximum as shown with relative Z."""
    ds: ImageData = window.dataset
    processed, _state = window.processed_dataset()
    rows, cols = ds.shape
    x0, y0, width, height = window.plot.extent
    changes: dict = {}
    notes = []
    flips = []
    if not (x_cal.is_identity() and y_cal.is_identity()):
        (left, right), x_unit = x_cal.apply(np.array([x0, x0 + width]))
        (bottom, top), y_unit = y_cal.apply(np.array([y0, y0 + height]))
        if right < left:
            flips.append("horizontal")
        if top < bottom:
            flips.append("vertical")
        left, right = sorted((float(left), float(right)))
        bottom, top = sorted((float(bottom), float(top)))
        if not ds.axes and x_unit == y_unit and x_unit not in ("", "px") and right > left and top > bottom:
            changes.update(x_size=right - left, y_size=top - bottom, xy_unit=x_unit, origin=(left, bottom))
        else:
            names = (ds.axes[0].name, ds.axes[1].name) if ds.axes else ("X", "Y")
            changes.update(axes=[Axis(name=names[0], unit=x_unit,
                                      values=left + (np.arange(cols) + 0.5) * (right - left) / cols),
                                 Axis(name=names[1], unit=y_unit,
                                      values=bottom + (np.arange(rows) + 0.5) * (top - bottom) / rows)],
                           x_size=0.0, y_size=0.0, origin=(0.0, 0.0))
        for axis, cal in (("X", x_cal), ("Y", y_cal)):
            if not cal.is_identity():
                notes.append(f"{axis} {cal.text()}")
    if z_cal.note("Z"):  # (also only another unit: the colour bar's numbers in it, see the main window)
        notes.append(z_cal.note("Z") + (" (relative values)" if relative and not z_cal.is_identity() else ""))
    shown = window.combo_channel.currentIndex()
    z_base = z_base if z_base is not None else parse_unit(processed.channels[shown].unit)[1]
    note = "recalibrated: " + "; ".join(notes) if notes else "recalibrated (no change)"
    channels = []
    for k, channel in enumerate(processed.channels):
        data = np.asarray(channel.data, dtype=float)
        unit = channel.unit
        if not z_cal.is_identity() and parse_unit(channel.unit)[1] == z_base:
            offset = window.z_offset(k) if relative else 0.0
            data, unit = z_cal.apply(data - offset)
        for kind in flips:
            data = geometry.mirror(data, kind)
        channels.append(dataclasses.replace(channel, data=data, unit=unit, meta=_note(channel, note)))
    return dataclasses.replace(processed, name=f"{ds.name} (recalibrated)", channels=channels, **changes)


def z_range(window, relative: bool = False) -> tuple[float, float]:
    """Lowest and highest value of the channel shown (``relative``: minus the relative Z offset)."""
    values = np.asarray(window.processed_data(), dtype=float)
    values = values[np.isfinite(values)]
    if not values.size:
        return 0.0, 0.0
    offset = window.z_offset() if relative else 0.0
    return float(values.min()) - offset, float(values.max()) - offset


class ImageRecalibrateDialog(QtWidgets.QDialog):
    """Recalibrate: the X Axis, Y Axis and Z Axis tabs, each SOURCE × Factor + Offset = DESTINATION
    (type the factor and offset, the new amplitude and unit, or the new ends).  *Square Pixels* (X, Y): the Y
    amplitude follows X so that the pixels stay square.  *Z value*: Relative (the values as shown with relative
    Z) or Absolute (as measured).  ``window``: an image window, or a line spectroscopy window (its map's axes)."""

    def __init__(self, window, parent=None, title: str = "Recalibrate"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.window = window
        plot = window.map_plot()
        self.shape = plot.data.shape
        x0, y0, width, height = plot.extent
        (x_name, x_unit), (y_name, y_unit) = plot.labels["x"], plot.labels["y"]  # (an image: "X", "Y" or its axes)
        z_name, z_unit = window.displayed_quantity()
        self.relative_default = window.relative_z()
        z_low, z_high = z_range(window, self.relative_default)
        self.page_x = RecalibrationPage(x_name, x_unit, x0, x0 + width, ("Right", "Left"))
        self.page_y = RecalibrationPage(y_name, y_unit, y0, y0 + height, ("Top", "Bottom"))
        self.page_z = RecalibrationPage(z_name, z_unit, z_low, z_high, ("Maximum", "Minimum"))
        self.square = []
        self._squaring = False
        tabs = QtWidgets.QTabWidget()
        same_units = parse_unit(x_unit)[1] == parse_unit(y_unit)[1]
        for page, label in ((self.page_x, "X Axis"), (self.page_y, "Y Axis")):
            holder = QtWidgets.QWidget()
            column = QtWidgets.QVBoxLayout(holder)
            column.addWidget(page)
            square = QtWidgets.QCheckBox("Square Pixels")
            square.setToolTip("Keep the pixels square: the Y amplitude follows the X amplitude (and its unit)")
            square.setEnabled(same_units)
            column.addWidget(square, 0, QtCore.Qt.AlignmentFlag.AlignHCenter)
            self.square.append(square)
            tabs.addTab(holder, label)
        holder = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(holder)
        column.addWidget(self.page_z)
        z_row = QtWidgets.QHBoxLayout()
        z_row.addStretch(1)
        z_row.addWidget(QtWidgets.QLabel("Z value:"))
        self.combo_z = QtWidgets.QComboBox()
        self.combo_z.addItems(["Relative", "Absolute"])
        self.combo_z.setCurrentIndex(0 if self.relative_default else 1)
        self.combo_z.setToolTip("Relative: the values as shown (relative Z: minimum / centre / maximum = 0, "
                                "File ▸ Settings); Absolute: the values as measured")
        z_row.addWidget(self.combo_z)
        z_row.addStretch(1)
        column.addLayout(z_row)
        tabs.addTab(holder, "Z Axis")
        self.tabs = tabs
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel
                                             | QtWidgets.QDialogButtonBox.StandardButton.Help)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.helpRequested.connect(lambda: QtWidgets.QMessageBox.information(
            self, title, "New value = value × Factor + Offset, for X, Y and Z.\n\nType the Factor and the Offset, "
                         "or the new Amplitude (and its unit) or the new ends: the other numbers follow.  X and Y: "
                         "the edges of the image (Left / Right, Bottom / Top); an Offset moves them.  Square Pixels "
                         "keeps the Y amplitude in step with X.  Z: the channels in the unit of the one shown.\n\n"
                         "OK opens the recalibrated image in a new window; the image shown is not changed."))
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(tabs)
        layout.addWidget(buttons)
        for square in self.square:
            square.toggled.connect(self._square_toggled)
        self.page_x.changed.connect(self._keep_square)
        self.combo_z.currentIndexChanged.connect(self._z_mode_changed)

    def relative(self) -> bool:
        return self.combo_z.currentIndex() == 0

    def _z_mode_changed(self, *_args) -> None:
        self.page_z.set_source(*z_range(self.window, self.relative()))

    def _square_toggled(self, on: bool) -> None:
        for square in self.square:  # (the same box on the X and Y tabs)
            square.blockSignals(True)
            square.setChecked(on)
            square.blockSignals(False)
        self.page_y.setEnabled(not on)
        self._keep_square()

    def _keep_square(self) -> None:
        """Square Pixels: the Y amplitude such that a pixel is as high as it is wide."""
        if not self.square[0].isChecked() or self._squaring:
            return
        self._squaring = True  # (reading the X page shows its numbers again: changed)
        try:
            x0, _y0, width, _height = self.window.map_plot().extent
            (left, right), _unit = self.page_x.recalibration().apply(np.array([x0, x0 + width]))
            rows, cols = self.shape
            height = abs(right - left) / cols * rows
            unit = self.page_x.combo_unit.currentText()
            self.page_y.combo_unit.setCurrentText(unit)
            scale, _base = parse_unit(unit)
            self.page_y.edit_amplitude.setText(f"{height / (scale or 1.0):.6g}")
            self.page_y._from_amplitude()
        finally:
            self._squaring = False

    def recalibrations(self) -> tuple[AxisRecalibration, AxisRecalibration, AxisRecalibration, bool]:
        """(X, Y, Z recalibrations, Z relative)."""
        return self.page_x.recalibration(), self.page_y.recalibration(), self.page_z.recalibration(), self.relative()
