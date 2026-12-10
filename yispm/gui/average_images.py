# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Image tool bar ▸ Average Image (user's wish): images of the workspace averaged pixel by pixel, to lower the noise.

* :func:`why_not_averaged` - whether an image can be averaged with another one: the same pixels, frame size and unit
  of its values (else the reason)
* :class:`AverageImagesDialog` - the images of the workspace as tiles (as SPM IMAGE Selection): once one is chosen,
  only those that can be averaged with it can be chosen (the others greyed, their tool tip says why); Mean / Median,
  Align (drift), Match offsets, Only the common area; the average previewed with the noise it should have
* :func:`averaged_image` - the average as a new image "… (average of N images)"

The computation is in :mod:`yispm.processing.averaging`.
"""

from __future__ import annotations

import dataclasses

import numpy as np
from PySide6 import QtCore, QtWidgets

from ..core.data import ImageData, plain_image
from ..core.units import format_quantity
from ..processing import averaging
from . import colormaps
from .curve_tools import CurveSelectionDialog
from .image_tools import ImagePreview
from .image_transforms import _note

SIZE_TOLERANCE = 1e-3  # (frame sizes equal to 0.1 %: the same frame)


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= SIZE_TOLERANCE * max(abs(a), abs(b)) or a == b


def _pixels(window) -> tuple[int, int]:
    return tuple(np.shape(window.processed_data()))


def _frame_text(window) -> str:
    ds: ImageData = window.dataset
    rows, cols = _pixels(window)
    if ds.axes:
        return f"{cols}×{rows} px"
    if ds.x_size > 0 and ds.y_size > 0:
        return (f"{cols}×{rows} px, {format_quantity(ds.x_size, ds.xy_unit, 4)} × "
                f"{format_quantity(ds.y_size, ds.xy_unit, 4)}")
    return f"{cols}×{rows} px"


def why_not_averaged(window, reference) -> str:
    """"" when the image of ``window`` can be averaged with that of ``reference`` — the same number of pixels, the same
    frame size (X and Y; images that are not scans: the same axes) and its values in the same unit —, else why not."""
    if window is reference:
        return ""
    if _pixels(window) != _pixels(reference):
        rows, cols = _pixels(window)
        ref_rows, ref_cols = _pixels(reference)
        return f"{cols}×{rows} pixels, not {ref_cols}×{ref_rows}"
    a, b = window.dataset, reference.dataset
    if bool(a.axes) != bool(b.axes):
        return "another kind of image (a scan and an image of other axes)"
    if a.axes:
        for axis, ref in zip(a.axes, b.axes):
            if axis.unit != ref.unit or len(axis.values) != len(ref.values) or not (
                    _close(float(axis.values[0]), float(ref.values[0]))
                    and _close(float(axis.values[-1]), float(ref.values[-1]))):
                return f"other {axis.name or 'axis'} values"
    else:
        if a.xy_unit != b.xy_unit or not (_close(a.x_size, b.x_size) and _close(a.y_size, b.y_size)):
            return (f"frame {format_quantity(a.x_size, a.xy_unit, 4)} × {format_quantity(a.y_size, a.xy_unit, 4)}, "
                    f"not {format_quantity(b.x_size, b.xy_unit, 4)} × {format_quantity(b.y_size, b.xy_unit, 4)}")
    unit, ref_unit = window.displayed_quantity()[1], reference.displayed_quantity()[1]
    if unit != ref_unit:
        return f"values in {unit or 'no unit'}, not in {ref_unit or 'no unit'}"
    return ""


COPIES_TEXT = ("These images are all copies of one scan (the same values):<br>their average is that same image.  "
               "Averaging lowers the noise<br>only for independent scans of the same area (consecutive<br>scans, "
               "forward and backward...): open those and average them.")


def _noise_text(value: float, unit: str) -> str:
    """A noise, or "—" when it cannot be known (copies of one scan only)."""
    return format_quantity(value, unit, 3) if np.isfinite(value) else "—"


def _how(method: str, align: bool, match_offsets: bool, common_only: bool) -> str:
    parts = [averaging.AVERAGE_METHODS[method].lower()]
    if align:
        parts.append("aligned")
    if match_offsets:
        parts.append("offsets matched")
    if common_only:
        parts.append("common area")
    return ", ".join(parts)


def averaged_image(windows: list, method: str = "mean", align: bool = False, match_offsets: bool = False,
                   common_only: bool = False, shifts: list | None = None) -> ImageData:
    """Average Image: the images shown in ``windows`` (their processing applied) averaged pixel by pixel
    (:func:`.averaging.average_images`), as one image "… (average of N images)" in the frame of the first one.
    Raises ValueError for fewer than two images, or one that cannot be averaged with the first (:func:`why_not_averaged`)."""
    if len(windows) < 2:
        raise ValueError("Choose at least two images to average")
    first = windows[0]
    for window in windows[1:]:
        reason = why_not_averaged(window, first)
        if reason:
            raise ValueError(f"“{window.dataset.name}” cannot be averaged with “{first.dataset.name}”: {reason}.")
    result = averaging.average_images([w.processed_data() for w in windows], method, align, match_offsets,
                                      common_only, shifts)
    if result.independent < 2:  # (user's test: duplicates of one scan — nothing to average)
        raise ValueError(COPIES_TEXT.replace("<br>", " "))
    count = len(windows)
    how = _how(method, align, match_offsets, common_only)
    name, unit = first.displayed_quantity()
    processed, _state = first.processed_dataset()
    base = processed.channels[first.combo_channel.currentIndex()]
    channel = dataclasses.replace(base, name=name, unit=unit, data=np.asarray(result.values, dtype=float),
                                  meta=_note(base, f"average of {count} images ({how})"))
    info = {**processed.info, "Average of": "; ".join(w.dataset.name for w in windows), "Averaging": how,
            "Independent images": f"{result.independent} of {count}",
            "Noise of one image": _noise_text(result.scatter, unit),
            "Noise of the average": _noise_text(result.noise, unit)}
    if align:
        info["Drift (dx, dy; px)"] = "; ".join(f"({dx:.2f}, {-dy:.2f})" for dy, dx in result.shifts)
    return dataclasses.replace(plain_image(processed), name=f"{first.dataset.name} (average of {count} images)",
                               channels=[channel], info=info)


class AverageImagesDialog(CurveSelectionDialog):
    """Average Image: the image windows as tiles (click them; the first one chosen is the reference: the frame of the
    result and what the others are aligned on).  Once one is chosen, only the images that can be averaged with it can
    be chosen — the same pixels, frame size and unit (user's wish) —: the others are greyed, their tool tip says why;
    *Select all* chooses every image that can be.  *Average*: Mean or Median; *Align (drift)*, *Match offsets*, *Only
    the area common to all*.  The picture previews the average, with the noise of one image (their scatter around the
    average) and the noise the average should have.  Copies of one scan (duplicated windows: the same values) add
    nothing — their tile's tool tip says so, the text beside the picture warns (user's test: 12 duplicates of one
    scan, "the average does nothing")."""

    PREVIEW = 200
    HINT = ("Click the images to average (at least 2).<br>Only images with the same pixels, frame size and unit as the "
            "first one chosen can be chosen; the others are greyed (their tool tip says why).")

    def __init__(self, windows: list, parent=None, selected: list | None = None, method: str = "mean",
                 align: bool = False, match_offsets: bool = False, common_only: bool = False):
        super().__init__(windows, parent, minimum=2, title="Average Image", action="average", noun="images",
                         hint=self.HINT)
        self._shifts: dict[tuple[int, int], tuple[float, float]] = {}  # (reference, image) → shift, found once
        # (images with the same values as an earlier one: copies of one scan — they add nothing to an average)
        self._copies = averaging.copies_of([w.processed_data() for w in self.windows])
        self.combo_method = QtWidgets.QComboBox()
        for key, text in averaging.AVERAGE_METHODS.items():
            self.combo_method.addItem(text, key)
        self.combo_method.setCurrentIndex(max(0, self.combo_method.findData(method)))
        self.combo_method.setToolTip("Mean: the noise of N images down by √N.  Median: a little noisier, but a spike, "
                                     "a scar or a tip change in one image is left out")
        self.check_align = QtWidgets.QCheckBox("Align on the first image (drift)")
        self.check_align.setChecked(bool(align))
        self.check_align.setToolTip("Thermal drift between consecutive scans: the shift of each image from the first "
                                    "one found by cross-correlation (to a fraction of a pixel) and taken back before "
                                    "averaging; the parts moved in from outside have no data")
        self.check_offsets = QtWidgets.QCheckBox("Match the offsets")
        self.check_offsets.setChecked(bool(match_offsets))
        self.check_offsets.setToolTip("Each image's median difference from the first one subtracted first (the heights "
                                      "of consecutive topographies drift too)")
        self.check_common = QtWidgets.QCheckBox("Only the area common to all images")
        self.check_common.setChecked(bool(common_only))
        self.check_common.setToolTip("The pixels where an image has no data (e.g. moved in by the alignment) are left "
                                     "without data, instead of the average of the other images")
        options = QtWidgets.QGroupBox("Average")
        form = QtWidgets.QFormLayout(options)
        form.addRow("Method:", self.combo_method)
        form.addRow(self.check_align)
        form.addRow(self.check_offsets)
        form.addRow(self.check_common)
        self.preview = ImagePreview(self.PREVIEW)
        self.preview.setToolTip("The average of the images chosen")
        self.label_info = QtWidgets.QLabel()
        self.label_info.setMinimumWidth(240)  # (short lines, not wrapped: a wrapped label leaves the window too short)
        self.label_info.setToolTip("Noise of one image: the scatter of the images around their average (1.4826 × the "
                                   "median absolute deviation).  Noise of the average: that ÷ √N (median: × 1.25).  A "
                                   "scatter much larger than expected: align the images, or match their offsets")
        self.label_info.setAlignment(QtCore.Qt.AlignmentFlag.AlignTop | QtCore.Qt.AlignmentFlag.AlignLeft)
        self.label_info.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(options)
        row.addWidget(self.preview)
        row.addWidget(self.label_info, 1)
        layout = self.layout()
        layout.insertLayout(layout.count() - 1, row)  # (above OK / Cancel)
        self._timer = QtCore.QTimer(self, singleShot=True, interval=200)
        self._timer.timeout.connect(self.update_preview)
        self.combo_method.currentIndexChanged.connect(self._timer.start)
        for check in (self.check_align, self.check_offsets, self.check_common):
            check.toggled.connect(self._timer.start)
        self._ready = True
        for window in selected or []:
            if window in self.windows:
                self.tile(self.windows.index(window)).setSelected(True)
        self._selection_changed()
        self.adjustSize()

    # -- which images ----------------------------------------------------------------------
    def reference(self):
        """The first image chosen (None: none yet)."""
        chosen = self.selected_windows()
        return chosen[0] if chosen else None

    def available(self, reference=None) -> list:
        """The images that can be averaged with ``reference`` (default: the first chosen; none chosen: all)."""
        reference = self.reference() if reference is None else reference
        return [w for w in self.windows if reference is None or not why_not_averaged(w, reference)]

    def _selection_changed(self) -> None:
        super()._selection_changed()
        if not getattr(self, "_ready", False):  # (the tiles chosen at first: after the options are made)
            return
        reference = self.reference()
        for k, window in enumerate(self.windows):
            reason = why_not_averaged(window, reference) if reference is not None else ""
            item = self.tile(k)
            flags = (QtCore.Qt.ItemFlag.NoItemFlags if reason
                     else QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsSelectable)
            if item.flags() != flags:
                item.setFlags(flags)
            title = window.windowTitle()
            original = self._copies[k]
            copy = (f"\nA copy of “{self.windows[original].windowTitle()}” (the same values): it adds nothing to an "
                    "average" if original != k else "")
            item.setToolTip(f"{title}\n{_frame_text(window)}" + (f"\nNot available: {reason}" if reason else "")
                            + copy)
        self._timer.start()

    def select_all(self) -> None:
        """Every image that can be averaged with the first one chosen (none chosen: with the first image)."""
        reference = self.reference() or (self.windows[0] if self.windows else None)
        for window in self.available(reference):
            self.tile(self.windows.index(window)).setSelected(True)

    # -- the options and the preview ------------------------------------------------------
    def options(self) -> dict:
        """method, align, match_offsets, common_only."""
        return {"method": self.combo_method.currentData(), "align": self.check_align.isChecked(),
                "match_offsets": self.check_offsets.isChecked(), "common_only": self.check_common.isChecked()}

    def shifts(self, windows: list) -> list[tuple[float, float]]:
        """The drift of each of ``windows`` from the first one (found once, kept while the window is open)."""
        if not windows:
            return []
        first = self.windows.index(windows[0])
        missing = [w for w in windows[1:] if (first, self.windows.index(w)) not in self._shifts]
        if missing:
            found = averaging.image_shifts([windows[0].processed_data()] + [w.processed_data() for w in missing])
            for window, shift in zip(missing, found[1:]):
                self._shifts[(first, self.windows.index(window))] = shift
        return [(0.0, 0.0)] + [self._shifts[(first, self.windows.index(w))] for w in windows[1:]]

    def update_preview(self) -> None:
        self._timer.stop()
        chosen = self.selected_windows()
        if len(chosen) < 2:
            self.preview.set_data(np.full((2, 2), np.nan), colormaps.lookup_table("Gray"))
            self.label_info.setText("Choose at least two images." if not chosen else
                                    f"1 image chosen ({_frame_text(chosen[0])}).<br>Choose at least one more.")
            return
        options = self.options()
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            shifts = self.shifts(chosen) if options["align"] else None
            result = averaging.average_images([w.processed_data() for w in chosen], options["method"],
                                              options["align"], options["match_offsets"], options["common_only"],
                                              shifts)
        except ValueError as exc:
            self.label_info.setText(str(exc))
            return
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        first = chosen[0]
        self.preview.set_pixel_aspect(first.map_plot().pixel_aspect() if hasattr(first, "map_plot")
                                      and first.map_plot() is not None else 1.0)
        self.preview.set_data(result.values, colormaps.lookup_table(first.colormap_name,
                                                                    reverse=first.reversed_colours))
        unit = first.displayed_quantity()[1]
        count = len(chosen)
        if result.independent < 2:  # (user's test: duplicates of one scan)
            self.label_info.setText(f"<b>{count} images</b>, {_frame_text(first)}<br><br>"
                                    f"<span style='color:#c0392b;'>{COPIES_TEXT}</span>")
            return
        lines = [f"<b>{count} images</b>, {_frame_text(first)}"]
        if result.independent < count:
            copies = count - result.independent
            lines.append(f"<span style='color:#b35900;'>{copies} of them copies of others (the same values):<br>"
                         f"they add nothing — {result.independent} independent images</span>")
        lines += [f"Noise of one image: {_noise_text(result.scatter, unit)}",
                  f"Noise of the average: ≈ {_noise_text(result.noise, unit)}"]
        if options["align"]:
            drift = max(float(np.hypot(*s)) for s in result.shifts)
            lines.append(f"Drift: up to {drift:.2f} px")
        missing = int(np.sum(result.count < len(chosen)))
        if missing:
            share = 100 * missing / result.count.size
            lines.append(f"{share:.2g} % of the pixels not in every image:<br>"
                         + ("left without data" if options["common_only"] else "averaged from fewer images"))
        self.label_info.setText("<br>".join(lines))

    def done(self, result: int) -> None:
        self._timer.stop()
        super().done(result)
