# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tools for curves (Curve tool bar and Process ▸ Curves).

* :class:`CurveDerivativeDialog` - "Curve derivative settings": the interval of
  the derivative (Auto, % of the points, number of points)
* :class:`CurveSelectionDialog`  - choose curve windows (thumbnails), in the order clicked
* :func:`merge_curves`           - the curves of several windows in one dataset
  ("Merged Curves")
* zoom, measure two points, measure (:class:`CurvePointer`: the data point under the mouse), 1D Fourier
  transform, recalibrate
* :class:`RedimensionDialog`, :func:`average_line`, :class:`ExtractLineDialog` /
  :func:`extracted_line`, :func:`curves_to_image`
* :class:`SubtractCurveDialog` / :func:`subtract_curves` - a curve minus a reference curve (of any window of curves):
  the on-site minus the off-site Δf(Z) — the short-range, site-specific part —, the forward minus the backward sweep —
  the hysteresis —, a spectrum minus the substrate's...; in a new window
* :class:`GraphAlignDialog` - the curves of a graph shifted along X onto a reference curve, in a new window
* :class:`FindPeaksDialog` - the most prominent peaks (or dips) of a curve: position, height, area, width, prominence
* :class:`StatisticsDialog` - the statistical quantities of a curve over a range of X, and its statistical functions
  (distributions, ACF, HHCF, PSDF)
  (Graph level is a curve processing step: :func:`~yispm.processing.graphs.level_curves`)
"""

from __future__ import annotations

import dataclasses
import math
import re
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import Axis, Channel, ImageData, SpectrumData
from ..core.units import BASE_UNITS, format_quantity, parse_unit, prefixed_unit
from ..processing import (FFT_COMPONENTS, FFT_DETRENDS, FFT_WINDOWS, MAX_POINTS, average_curves, component_unit,
                          fourier_amplitude, fourier_peak, fourier_transform, integral_between, nanmean,
                          spread, stacked_curves,
                          profile_info, stack_curves)
from ..processing.graphs import (PEAK_BACKGROUNDS, PEAK_ORDERS, PSDF_WINDOWS, STATISTICAL_FUNCTIONS, Alignment,
                                 GraphPeak, align_curves, curve_statistics, graph_peaks, statistical_function,
                                 widest_curve)
from . import clipboard
from . import graph_colours
from .colour_bar import NEUTRAL_CONTRAST, contrast_colour  # noqa: F401 (NEUTRAL_CONTRAST: also used from here)
from .data_windows import pixel_span, set_axis_label, style_plot
from .representation import ColourButton
from .tool_help import HELP_TIP, show_tool_help

MERGED_NAME = "Merged Curves"
_DIRECTION = re.compile(r" \((forward|backward|average)\)$")


class CurveDerivativeDialog(QtWidgets.QDialog):
    """Interval width of the curve derivative (Curve derivative settings)."""

    def __init__(self, interval: str = "auto", percent: float = 7.0, points: int = 50, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Curve derivative settings")
        box = QtWidgets.QGroupBox("Interval Width")
        grid = QtWidgets.QGridLayout(box)
        self.radio_auto = QtWidgets.QRadioButton("Auto")
        self.radio_percent = QtWidgets.QRadioButton("%")
        self.radio_points = QtWidgets.QRadioButton("Points")
        self.spin_percent = QtWidgets.QDoubleSpinBox()
        self.spin_percent.setRange(0.1, 100.0)
        self.spin_percent.setDecimals(1)
        self.spin_percent.setSuffix(" %")
        self.spin_points = QtWidgets.QSpinBox()
        self.spin_points.setRange(3, 1_000_000)
        self.radio_auto.setToolTip("Neighbouring points: the conventional numerical derivative")
        tip = ("At each point, the slope of the straight line fitted to the points of an interval\n"
               "centred on it (fewer at the ends of the curve). A wider interval smooths the noise.")
        for widget in (self.radio_percent, self.spin_percent):
            widget.setToolTip(tip + "\nInterval: this share of the curve's points.")
        for widget in (self.radio_points, self.spin_points):
            widget.setToolTip(tip + "\nInterval: this number of points (an even number gets one more point).")
        grid.addWidget(self.radio_auto, 0, 0)
        grid.addWidget(self.radio_percent, 1, 0)
        grid.addWidget(self.spin_percent, 1, 1)
        grid.addWidget(self.radio_points, 2, 0)
        grid.addWidget(self.spin_points, 2, 1)
        grid.setColumnStretch(0, 1)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(box)
        layout.addWidget(buttons)
        for radio in (self.radio_auto, self.radio_percent, self.radio_points):
            radio.toggled.connect(self._update_enabled)
        self.spin_percent.setValue(percent)
        self.spin_points.setValue(points)
        {"percent": self.radio_percent, "points": self.radio_points}.get(interval, self.radio_auto).setChecked(True)
        self._update_enabled()

    def _update_enabled(self) -> None:
        self.spin_percent.setEnabled(self.radio_percent.isChecked())
        self.spin_points.setEnabled(self.radio_points.isChecked())

    def interval(self) -> str:
        return "percent" if self.radio_percent.isChecked() else "points" if self.radio_points.isChecked() else "auto"

    def step(self) -> dict:
        """The derivative step chosen (for :func:`~yispm.processing.apply_curve_steps`)."""
        interval = self.interval()
        if interval == "percent":
            return {"step": "derivative", "interval": "percent", "value": self.spin_percent.value()}
        if interval == "points":
            return {"step": "derivative", "interval": "points", "value": self.spin_points.value()}
        return {"step": "derivative", "interval": "auto"}


class CurveSmoothDialog(QtWidgets.QDialog):
    """Curve smooth settings (user's wish): how the curves are smoothed — a moving average of N points, a Gaussian of
    σ points, or Savitzky–Golay (a polynomial of an order fitted over a window of points: peaks keep their heights and
    widths better) — with a preview on a curve of the window (grey as it is, blue smoothed)."""

    PREVIEW_COLOURS = ((150, 150, 150), (30, 90, 200))

    def __init__(self, step: dict | None = None, curve: tuple[np.ndarray, np.ndarray] | None = None, parent=None):
        super().__init__(parent)
        from ..processing.spectra import (SAVGOL_ORDER_RANGE, SMOOTH_KERNELS, SMOOTH_POINTS_RANGE,
                                          SMOOTH_SIGMA_RANGE)

        self.setWindowTitle("Curve smooth settings")
        step = dict(step or {})
        box = QtWidgets.QGroupBox("Method")
        grid = QtWidgets.QGridLayout(box)
        self.radios = {key: QtWidgets.QRadioButton(text) for key, text in SMOOTH_KERNELS.items()}
        self.spin_average = QtWidgets.QSpinBox()
        self.spin_sigma = QtWidgets.QDoubleSpinBox()
        self.spin_window = QtWidgets.QSpinBox()
        self.spin_order = QtWidgets.QSpinBox()
        for spin in (self.spin_average, self.spin_window):
            spin.setRange(*SMOOTH_POINTS_RANGE)
            spin.setSingleStep(2)  # (odd numbers)
            spin.setSuffix(" points")
        self.spin_sigma.setRange(*SMOOTH_SIGMA_RANGE)
        self.spin_sigma.setDecimals(1)
        self.spin_sigma.setSingleStep(0.5)
        self.spin_sigma.setSuffix(" points")
        self.spin_order.setRange(*SAVGOL_ORDER_RANGE)
        self.radios["average"].setToolTip("Each point replaced by the average of the points centred on it")
        self.radios["gaussian"].setToolTip("Each point replaced by the average of its neighbours weighted by a "
                                           "Gaussian of width σ (out to 3 σ)")
        self.radios["savgol"].setToolTip("Each point replaced by the value of the polynomial fitted by least squares "
                                         "to the window centred on it: the noise smoothed, peaks kept sharper")
        grid.addWidget(self.radios["average"], 0, 0)
        grid.addWidget(QtWidgets.QLabel("Points:"), 0, 1)
        grid.addWidget(self.spin_average, 0, 2)
        grid.addWidget(self.radios["gaussian"], 1, 0)
        grid.addWidget(QtWidgets.QLabel("σ:"), 1, 1)
        grid.addWidget(self.spin_sigma, 1, 2)
        grid.addWidget(self.radios["savgol"], 2, 0)
        grid.addWidget(QtWidgets.QLabel("Window:"), 2, 1)
        grid.addWidget(self.spin_window, 2, 2)
        grid.addWidget(QtWidgets.QLabel("Order:"), 3, 1)
        grid.addWidget(self.spin_order, 3, 2)
        grid.setColumnStretch(0, 1)
        self.curve = curve
        self.preview = pg.PlotWidget()
        self.preview.setMinimumSize(320, 200)
        self.preview.setBackground("w")
        style_plot(self.preview.getPlotItem())
        self.preview.setMouseEnabled(False, False)
        self.label_problem = QtWidgets.QLabel("")
        self.label_problem.setStyleSheet("color: #b03030;")
        self.label_problem.setWordWrap(True)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.btn_ok = buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(box)
        if curve is not None:
            layout.addWidget(self.preview, 1)
        else:
            self.preview.hide()
        layout.addWidget(self.label_problem)
        layout.addWidget(buttons)
        self.spin_average.setValue(int(step.get("points", 5)) if step.get("kernel") == "average" else 5)
        self.spin_sigma.setValue(float(step.get("sigma", 2.0)))
        self.spin_window.setValue(int(step.get("points", 11)) if step.get("kernel") == "savgol" else 11)
        self.spin_order.setValue(int(step.get("order", 3)))
        self.radios.get(step.get("kernel"), self.radios["savgol"]).setChecked(True)
        for radio in self.radios.values():
            radio.toggled.connect(self._update)
        for spin in (self.spin_average, self.spin_sigma, self.spin_window, self.spin_order):
            spin.valueChanged.connect(self._update)
        self._update()

    def kernel(self) -> str:
        return next(key for key, radio in self.radios.items() if radio.isChecked())

    def step(self) -> dict:
        """The smooth step chosen (for :func:`~yispm.processing.apply_curve_steps`; even numbers of points: one
        more)."""
        kernel = self.kernel()
        if kernel == "average":
            return {"step": "smooth", "kernel": "average", "points": self.spin_average.value() | 1}
        if kernel == "gaussian":
            return {"step": "smooth", "kernel": "gaussian", "sigma": round(self.spin_sigma.value(), 3)}
        return {"step": "smooth", "kernel": "savgol", "points": self.spin_window.value() | 1,
                "order": self.spin_order.value()}

    def _update(self, *_args) -> None:
        from ..processing.spectra import smoothed

        kernel = self.kernel()
        self.spin_average.setEnabled(kernel == "average")
        self.spin_sigma.setEnabled(kernel == "gaussian")
        self.spin_window.setEnabled(kernel == "savgol")
        self.spin_order.setEnabled(kernel == "savgol")
        problem = ""
        if kernel == "savgol" and self.spin_order.value() >= (self.spin_window.value() | 1):
            problem = "The polynomial order must be below the number of points of the window"
        self.preview.clear()
        if self.curve is not None and not problem:
            x, y = self.curve
            try:
                smooth = smoothed(y, self.step())
            except ValueError as exc:
                problem = str(exc)
            else:
                for values, colour, width in ((y, self.PREVIEW_COLOURS[0], 1.0), (smooth, self.PREVIEW_COLOURS[1], 1.6)):
                    self.preview.plot(x, values, pen=pg.mkPen(colour, width=width), connect="finite")
        self.label_problem.setText(problem)
        self.btn_ok.setEnabled(not problem)


class _TileDelegate(QtWidgets.QStyledItemDelegate):
    """A tile: the thumbnail on top, the window name centred below it (wrapped), and the black line on its right and
    bottom sides — except where the table's own border already is (the last column, the last row reaching the
    bottom): a table's grid adds its line beside that border, two pixels wide on those sides only (user's report)."""

    def initStyleOption(self, option, index):  # noqa: N802 (Qt name)
        super().initStyleOption(option, index)
        option.decorationPosition = QtWidgets.QStyleOptionViewItem.Position.Top
        option.decorationAlignment = QtCore.Qt.AlignmentFlag.AlignHCenter
        option.displayAlignment = QtCore.Qt.AlignmentFlag.AlignHCenter | QtCore.Qt.AlignmentFlag.AlignTop
        option.features |= QtWidgets.QStyleOptionViewItem.ViewItemFeature.WrapText

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        view = option.widget
        if view is None:
            return
        rect, inside = option.rect, view.viewport().rect()
        model = index.model()
        painter.save()
        painter.setPen(QtGui.QPen(QtGui.QColor("black"), 0))  # (cosmetic: one screen pixel)
        if index.column() < model.columnCount() - 1 or rect.right() < inside.right():
            painter.drawLine(rect.topRight(), rect.bottomRight())
        if index.row() < model.rowCount() - 1 or rect.bottom() < inside.bottom():
            painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        painter.restore()


class WindowTiles(QtWidgets.QTableWidget):
    """Windows as tiles — a thumbnail of each one's graph (an image: its map) above its name — in a table with solid
    black lines between them (empty tiles fill the last row), so that each one is quick to find and click: Merge
    curves, Curve to image, the reference of Subtract curve (user's wish)."""

    THUMBNAIL = QtCore.QSize(150, 110)
    ROLE_WINDOW = QtCore.Qt.ItemDataRole.UserRole + 1
    ROLE_TEXT = QtCore.Qt.ItemDataRole.UserRole + 2

    def __init__(self, windows: list, columns: int = 5, single: bool = False, names: list[str] | None = None,
                 parent=None):
        """``single``: one window at a time (a click chooses another); ``names``: the texts below the thumbnails
        (default: the windows' titles)."""
        self.windows = list(windows)
        self.columns = columns
        self.tile_size = QtCore.QSize(self.THUMBNAIL.width() + 24, self.THUMBNAIL.height() + 58)
        rows = max(2, -(-len(self.windows) // columns))
        super().__init__(rows, columns, parent)
        self.setItemDelegate(_TileDelegate(self))
        self.horizontalHeader().hide()
        self.verticalHeader().hide()
        self.horizontalHeader().setDefaultSectionSize(self.tile_size.width())
        self.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.verticalHeader().setDefaultSectionSize(self.tile_size.height())
        self.setIconSize(self.THUMBNAIL)
        self.setWordWrap(True)
        self.setShowGrid(False)  # (the lines between the tiles: drawn by _TileDelegate, one pixel everywhere)
        self.setStyleSheet("QTableWidget { border: 1px solid black; }")
        self.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection if single
                              else QtWidgets.QAbstractItemView.SelectionMode.MultiSelection)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)  # no focus frame inside the tiles
        for k in range(rows * columns):
            if k < len(self.windows):
                title_text = names[k] if names is not None else self.windows[k].windowTitle()
                # "​" after "_": long file names wrap there instead of being cut
                item = QtWidgets.QTableWidgetItem(QtGui.QIcon(self.picture(self.windows[k])),
                                                  title_text.replace("_", "_​"))
                item.setToolTip(title_text)
                item.setData(self.ROLE_WINDOW, k)
                item.setData(self.ROLE_TEXT, item.text())
                item.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsSelectable)
            else:  # an empty tile
                item = QtWidgets.QTableWidgetItem()
                item.setFlags(QtCore.Qt.ItemFlag.NoItemFlags)
            self.setItem(k // columns, k % columns, item)
        frame = 2 * self.frameWidth()
        scroll = self.style().pixelMetric(QtWidgets.QStyle.PixelMetric.PM_ScrollBarExtent) if rows > 2 else 0
        self.setMinimumSize(columns * self.tile_size.width() + frame + scroll, 2 * self.tile_size.height() + frame)
        self.setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollMode.ScrollPerPixel)

    def tile(self, k: int) -> QtWidgets.QTableWidgetItem:
        """The tile of window ``k``."""
        return self.item(k // self.columns, k % self.columns)

    def chosen(self) -> list[int]:
        """The windows whose tiles are selected (in the tiles' order)."""
        return [k for k in range(len(self.windows)) if self.tile(k).isSelected()]

    @classmethod
    def picture(cls, window) -> QtGui.QPixmap:
        """A small picture of the window's graph (an image: its map) as displayed."""
        map_image = getattr(window.plot, "map_image", None)
        picture = QtGui.QPixmap.fromImage(map_image()) if map_image is not None else window.plot.grab()
        if picture.isNull() or picture.width() < 2:
            picture = QtGui.QPixmap(cls.THUMBNAIL)
            picture.fill(QtGui.QColor("white"))
        return picture.scaled(cls.THUMBNAIL, QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                              QtCore.Qt.TransformationMode.SmoothTransformation)


class CurveSelectionDialog(QtWidgets.QDialog):
    """Choose curve windows (thumbnail + name: :class:`WindowTiles`).

    The windows are taken in the order they were clicked (numbered on the tiles): merged curves follow it, and so do
    the rows of Curve to image.
    """

    THUMBNAIL = WindowTiles.THUMBNAIL
    COLUMNS = 5
    ROLE_WINDOW = WindowTiles.ROLE_WINDOW
    ROLE_TEXT = WindowTiles.ROLE_TEXT

    def __init__(self, windows: list, parent=None, minimum: int = 2, title: str = "Merge curves",
                 action: str = "merge", noun: str = "curves", selected: list | None = None, hint: str = "",
                 single: bool = False):
        """``noun``: what the windows show ("curves", "images", in the hint); ``selected``: windows
        chosen at first (e.g. the active image of Multiple zoom); ``hint``: the line above the tiles
        (default: click in the order wanted); ``single``: one window only (a click chooses another)."""
        super().__init__(parent)
        self.setWindowTitle(title)
        self.windows = list(windows)
        self.minimum = minimum
        self.list = WindowTiles(self.windows, self.COLUMNS, single)
        hint = QtWidgets.QLabel(hint or f"Click the {noun} to {action} (at least {minimum}), in the order wanted "
                                        "(numbered on the tiles); click again to leave one out.")
        hint.setStyleSheet("color: #555;")
        self._order: list[int] = []  # the chosen windows, in the order clicked
        self.buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                                  | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        if not single:
            select_all = self.buttons.addButton("Select all", QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
            select_all.clicked.connect(self.select_all)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.list.itemSelectionChanged.connect(self._selection_changed)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addWidget(self.list, 1)
        layout.addWidget(self.buttons)
        self.adjustSize()  # two rows of tiles, no empty strip below them
        for window in selected or []:
            if window in self.windows:
                self.tile(self.windows.index(window)).setSelected(True)
        self._update_ok()

    def tile(self, k: int) -> QtWidgets.QTableWidgetItem:
        """The tile of window ``k``."""
        return self.list.tile(k)

    def select_all(self) -> None:
        for k in range(len(self.windows)):
            self.tile(k).setSelected(True)

    def _thumbnail(self, window) -> QtGui.QPixmap:
        return WindowTiles.picture(window)

    def _selection_changed(self) -> None:
        """Keep the click order (tiles chosen together, e.g. Select all, in tile order) and number the tiles."""
        selected = [k for k in range(len(self.windows)) if self.tile(k).isSelected()]
        self._order = [k for k in self._order if k in selected] + [k for k in selected if k not in self._order]
        for k in range(len(self.windows)):
            item = self.tile(k)
            text = item.data(self.ROLE_TEXT)
            item.setText(f"{self._order.index(k) + 1}. {text}" if k in self._order else text)
        self._update_ok()

    def _update_ok(self) -> None:
        self.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setEnabled(
            len(self.selected_windows()) >= self.minimum)

    def selected_windows(self) -> list:
        """The chosen windows, in the order they were clicked."""
        return [self.windows[k] for k in self._order]


def merge_curves(windows: list, name: str = MERGED_NAME) -> SpectrumData:
    """The curves plotted in spectrum ``windows`` (as plotted: processed, normalised; and their
    average when shown) as one dataset, each curve with its own x values."""
    channels: list[Channel] = []
    sources = []
    for window in windows:
        dataset = window.dataset
        sources.append(dataset.name)
        processing = window.processing_text() or "none"
        for channel in window.shown_channels():
            x, y, label, unit = window.curve(channel)
            channels.append(Channel(name=f"{dataset.name}: {label}", unit=unit, data=np.array(y, dtype=float),
                                    x=np.array(x, dtype=float),
                                    meta={"Signal": window.signal_name(channel), "Source file": str(dataset.source_path),
                                          "Processing": processing},
                                    position=channel.position if channel.position is not None else dataset.position))
        average = window.average_curve() if window.show_average else None
        if average is not None:
            x, y, unit = average
            channels.append(Channel(name=f"{dataset.name}: average", unit=unit, data=np.array(y, dtype=float),
                                    x=np.array(x, dtype=float),
                                    meta={"Signal": window.signal_name(window.shown_channels()[0]),
                                          "Source file": str(dataset.source_path), "Processing": processing}))
    if not channels:
        raise ValueError("The chosen windows show no curve")
    first = windows[0].dataset
    return SpectrumData(name=name, source_path=first.source_path, source_format="Merged curves",
                        channels=channels, x=Axis(name=first.x.name, unit=first.x.unit, values=channels[0].x.copy()),
                        info={"Merged curves": len(channels), "From": "; ".join(sources)},
                        metadata={"Merged from": sources})


def places_of(window) -> dict:
    """Where the curves of ``window`` were measured, for a dataset made of them (Localize acquisition): the
    ``position`` and ``frame_position`` of its dataset (none for a grid's or a line's)."""
    dataset = window.dataset
    return {"position": getattr(dataset, "position", None), "frame_position": getattr(dataset, "frame_position", None)}


def curve_position(window, index: int) -> tuple[float, float] | None:
    """The own place of curve ``index`` as plotted in a window of curves (its channel's: e.g. a point of a grid);
    None for the average, or a curve measured where the whole dataset was."""
    shown = window.shown_channels() if hasattr(window, "shown_channels") else []
    return shown[index].position if index < len(shown) else None


# ----------------------------------------------------------------------- zoom
def zoomed_curves(window, plot, x_range: tuple[float, float]) -> SpectrumData:
    """The curves of ``plot`` (as plotted) between the x values of ``x_range``, as a new dataset
    (Zoom: the area drawn with the mouse opens in a new window)."""
    low, high = sorted(float(v) for v in x_range)
    x_name, x_unit = window.x_quantity(plot)
    channels = []
    own_places = plot is getattr(window, "plot", None)  # (a window of curves: its curves are its channels)
    for index, (label, x, y, unit) in enumerate(window.plotted_curves(plot)):
        keep = np.isfinite(x) & (x >= low) & (x <= high)
        if keep.any():
            channels.append(Channel(name=label, unit=unit, data=y[keep].copy(), x=x[keep].copy(),
                                    meta={"Signal": _DIRECTION.sub("", label), "Zoomed from": window.dataset.name},
                                    position=curve_position(window, index) if own_places else None))
    if not channels:
        raise ValueError("No point of the curves lies in the chosen area")
    dataset = window.dataset
    return SpectrumData(name=f"{dataset.name} (zoom)", source_path=dataset.source_path, source_format="Zoomed curves",
                        channels=channels, x=Axis(name=x_name, unit=x_unit, values=channels[0].x.copy()),
                        info={"Zoomed from": dataset.name,
                              x_name: f"{format_quantity(low, x_unit, 5)} … {format_quantity(high, x_unit, 5)}"},
                        **places_of(window))


# --------------------------------------------------------- measure two points
MEASURE_COLOUR = (0, 90, 230)  # the points measured (Measure two points, Measure), when no curve gives one
def curve_colours(plot: pg.PlotWidget) -> list[QtGui.QColor]:
    """The colour of each curve drawn in ``plot``, in the order of :meth:`~.DataWindow.plotted_curves` (its line;
    curves drawn as circles only: their fill)."""
    colours = []
    for item in plot.getPlotItem().listDataItems():
        if not (item.isVisible() and item.xData is not None and len(item.xData)):
            continue
        pen = pg.mkPen(item.opts.get("pen"))
        if pen.style() != QtCore.Qt.PenStyle.NoPen:
            colours.append(pen.color())
        elif item.opts.get("symbolBrush") is not None:
            colours.append(pg.mkBrush(item.opts["symbolBrush"]).color())
        else:
            colours.append(QtGui.QColor(0, 0, 0))
    return colours


def measure_colour(plot: pg.PlotWidget, index: int = 0) -> QtGui.QColor:
    """The colour of the crosses on curve ``index`` of ``plot``: :func:`contrast_colour` of its own."""
    colours = curve_colours(plot)
    return contrast_colour(colours[index]) if index < len(colours) else QtGui.QColor(*MEASURE_COLOUR)


def measurement_text(points: list[tuple[float, float]], area: float, x_unit: str, y_unit: str,
                     curve: str = "") -> str:
    """Read-out of Measure two points, e.g. "ΔX = 1.213 V, ΔY = 1.694 pA     Area: 0.414 V·pA"."""
    (x1, y1), (x2, y2) = points
    dx, dy = x2 - x1, y2 - y1
    finite = [abs(v) for v in (y1, y2) if np.isfinite(v)]
    y_factor, y_shown = prefixed_unit(max(finite) if finite else 0.0, y_unit)
    x_factor, x_shown = prefixed_unit(abs(dx), x_unit)  # the unit of ΔX ("0.414 V·pA")
    area_unit = "·".join(u for u in (x_shown, y_shown) if u)
    text = (f"ΔX = {format_quantity(dx, x_unit, 4)}, ΔY = {format_quantity(dy, y_unit, 4)}"
            f"     Area: {area / (x_factor * y_factor):.4g} {area_unit}".rstrip())
    return text + (f"     on {curve}" if curve else "")


class CurveMeasurement(QtCore.QObject):
    """Measure two points: two numbered lines to drag along the graph; the points they
    cut on the first curve are marked (crosses in a colour standing out on that curve:
    :func:`contrast_colour`), and the window's read-out line gives their distances in x and y,
    and the area under the curve between them.  Each move is announced (the window's
    ``measurement_moved``): a profile's line shows where the two lines are on its image."""

    PEN = pg.mkPen((0, 0, 0), width=1)
    HOVER_PEN = pg.mkPen((255, 120, 0), width=2)

    def __init__(self, window, plot):
        super().__init__(window)
        self.window, self.plot = window, plot
        box = plot.getPlotItem().vb
        (x0, x1), _ = box.viewRange()
        self._updating = False
        self.lines = []
        for k, fraction in enumerate((1 / 3, 2 / 3), start=1):
            line = pg.InfiniteLine(x0 + fraction * (x1 - x0), angle=90, movable=True, pen=self.PEN,
                                   hoverPen=self.HOVER_PEN, label=str(k),
                                   labelOpts={"position": 0.95, "color": (0, 0, 0), "fill": (255, 255, 255, 230),
                                              "border": (0, 0, 0)})
            line.setToolTip(f"Point {k}: drag it along the graph")
            box.addItem(line, ignoreBounds=True)  # (not a curve of the graph; stays when it is drawn again)
            graph_colours.ink(line, plot)  # (black on light graphs, light on dark ones)
            line.sigPositionChanged.connect(self.update)
            self.lines.append(line)
        self.points = pg.ScatterPlotItem(size=12, symbol="+", pen=pg.mkPen(MEASURE_COLOUR, width=2))
        box.addItem(self.points, ignoreBounds=True)
        window.measurement = self
        self.update()

    def _log(self) -> tuple[bool, bool]:
        ctrl = self.plot.getPlotItem().ctrl
        return ctrl.logXCheck.isChecked(), ctrl.logYCheck.isChecked()

    def positions(self) -> list[float]:
        """x of the two lines, in data units."""
        log_x, _ = self._log()
        return [10 ** line.value() if log_x else line.value() for line in self.lines]

    def update(self, *_args) -> None:
        if self._updating:
            return
        self._measure()
        self.window.measurement_moved.emit()

    def _measure(self) -> None:
        curves = self.window.plotted_curves(self.plot)
        if not curves:
            self.points.setData([], [])
            self.window.readout.setText("Measure two points: no curve in the graph")
            return
        name, x, y, unit = curves[0]
        ok = np.isfinite(x) & np.isfinite(y)
        xs, ys = x[ok], y[ok]
        if xs.size < 2:
            self.window.readout.setText("Measure two points: the curve has too few points")
            return
        order = np.argsort(xs)
        xs, ys = xs[order], ys[order]
        log_x, log_y = self._log()
        self._updating = True
        try:
            low, high = (np.log10(xs[xs > 0][[0, -1]]) if log_x and np.any(xs > 0) else (xs[0], xs[-1]))
            for line in self.lines:
                line.setBounds((float(low), float(high)))
        finally:
            self._updating = False
        p1, p2 = self.positions()
        y1, y2 = float(np.interp(p1, xs, ys)), float(np.interp(p2, xs, ys))
        shown_y = [np.log10(v) if log_y and v > 0 else v for v in (y1, y2)]
        self.points.setPen(pg.mkPen(measure_colour(self.plot), width=2))  # (the curve may have changed colour)
        self.points.setData([line.value() for line in self.lines], shown_y)
        x_unit = self.window.x_quantity(self.plot)[1]
        self.window.readout.setText(measurement_text([(p1, y1), (p2, y2)], integral_between(xs, ys, p1, p2),
                                                     x_unit, unit, name if len(curves) > 1 else ""))

    def remove(self) -> None:
        """Stop measuring: the lines and marks go, the read-out line is free again."""
        box = self.plot.getPlotItem().vb
        for item in (*self.lines, self.points):
            if item.scene() is not None:
                box.removeItem(item)
        if self.window.measurement is self:
            self.window.measurement = None
        self.window.readout.setText(" ")
        self.window.measurement_moved.emit()


# ------------------------------------------------------- measure (a data point)
def point_text(x: float, y: float, x_quantity: tuple[str, str], y_quantity: tuple[str, str], index: int,
               count: int) -> str:
    """Read-out of Measure, e.g. "Measure: Bias = 512 mV   LI Demod 1 X = 3.45 pA   (point 37 of 201)"."""
    return (f"Measure: {x_quantity[0]} = {format_quantity(x, x_quantity[1], 5)}   "
            f"{y_quantity[0]} = {format_quantity(y, y_quantity[1], 5)}   (point {index + 1} of {count})")


class CurvePointer(QtCore.QObject):
    """Measure: over any graph of curves of the window, the data point nearest to the mouse (on the screen) is
    marked — a cross, its values beside it, dashed lines to the axes, in a colour standing out on that curve
    (:func:`contrast_colour`) — and the window's read-out line gives its x and y.  A click fixes the point (the
    mouse no longer moves it; it keeps its place when the curves are drawn again), another click follows the
    mouse again."""

    PEN = pg.mkPen(MEASURE_COLOUR, width=2)
    GUIDE_PEN = pg.mkPen((*MEASURE_COLOUR, 140), width=1, style=QtCore.Qt.PenStyle.DashLine)

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.plot = None  # the graph of the point marked (its curves drawn again: the point follows)
        self.fixed = False
        self._mouse: QtCore.QPointF | None = None  # where the mouse was over that graph (its view coordinates)
        self._point: tuple[int, int] | None = None  # (curve, point) marked, in the order of plotted_curves
        self._at: tuple[float, float] | None = None  # where it is drawn (view coordinates)
        self._items: dict = {}  # graph -> (cross, values, guides)
        self._connections: list = []
        for plot in window.curve_plots():
            box = plot.getPlotItem().vb
            cross = pg.ScatterPlotItem(size=14, symbol="+", pen=self.PEN)
            values = pg.TextItem(color=MEASURE_COLOUR, fill=pg.mkBrush(255, 255, 255, 225),
                                 border=pg.mkPen(MEASURE_COLOUR))
            # (a curve from the axes to the point: infinite lines lose their length with axes in metres)
            guides = pg.PlotCurveItem(pen=self.GUIDE_PEN)
            for item in (guides, cross, values):
                item.setZValue(30)
                item.hide()
                box.addItem(item, ignoreBounds=True)  # (not a curve of the graph; stays when it is drawn again)
            self._items[plot] = (cross, values, guides)
            scene = plot.scene()
            for signal, slot in ((scene.sigMouseMoved, lambda position, p=plot: self._moved(p, position)),
                                 (scene.sigMouseClicked, lambda event, p=plot: self._clicked(p, event)),
                                 (box.sigRangeChanged, lambda *_args, p=plot: self._place(p))):
                signal.connect(slot)
                self._connections.append((signal, slot))
            plot.viewport().setCursor(QtCore.Qt.CursorShape.CrossCursor)
        window.measurement = self
        window.readout.setText("Measure: move the mouse over a graph — its nearest data point is shown "
                               "(a click fixes it)")

    @staticmethod
    def _log(plot) -> tuple[bool, bool]:
        ctrl = plot.getPlotItem().ctrl
        return ctrl.logXCheck.isChecked(), ctrl.logYCheck.isChecked()

    @staticmethod
    def _on_axis(values, log: bool) -> np.ndarray:
        """Data values as placed in the graph (log10 on a logarithmic axis; none for values ≤ 0 there)."""
        values = np.asarray(values, dtype=float)
        if not log:
            return values
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.where(values > 0, np.log10(values), np.nan)

    def _moved(self, plot, scene_position) -> None:
        if self.fixed:
            return
        box = plot.getPlotItem().vb
        if not box.sceneBoundingRect().contains(scene_position):
            return
        self.plot, self._mouse = plot, box.mapSceneToView(scene_position)
        self.update()

    def _clicked(self, plot, event) -> None:
        if event.button() != QtCore.Qt.MouseButton.LeftButton \
                or not plot.getPlotItem().vb.sceneBoundingRect().contains(event.scenePos()):
            return
        if self.fixed:
            self.fixed = False
            self._moved(plot, event.scenePos())
        elif self.plot is plot and self._point is not None:
            self.fixed = True
            self.update()

    def nearest(self, plot, curves: list, point: QtCore.QPointF) -> tuple[int, int] | None:
        """(curve, point) of ``curves`` (as :meth:`~.DataWindow.plotted_curves`) nearest on the screen to ``point``
        (view coordinates of ``plot``); None without data."""
        box = plot.getPlotItem().vb
        log_x, log_y = self._log(plot)
        width, height = (abs(v) or 1.0 for v in box.viewPixelSize())  # axis units per screen pixel
        best, distance = None, np.inf
        for k, (_name, x, y, _unit) in enumerate(curves):
            with np.errstate(invalid="ignore"):
                d = (((self._on_axis(x, log_x) - point.x()) / width) ** 2
                     + ((self._on_axis(y, log_y) - point.y()) / height) ** 2)
            if np.isfinite(d).any():
                i = int(np.nanargmin(d))
                if d[i] < distance:
                    best, distance = (k, i), float(d[i])
        return best

    def update(self, *_args) -> None:
        """Mark the point again: the one nearest to the mouse or, fixed, the same point of the curves (drawn again)."""
        if self.plot is None:
            return
        try:
            curves = self.window.plotted_curves(self.plot)
        except RuntimeError:  # (the window was closed)
            return
        if self.fixed and (self._point is None or self._point[0] >= len(curves)
                           or self._point[1] >= len(curves[self._point[0]][1])):
            self.fixed = False  # (the curve is gone)
        if not self.fixed and self._mouse is not None:
            self._point = self.nearest(self.plot, curves, self._mouse)
        self._show(curves)

    def _show(self, curves: list) -> None:
        for plot, items in self._items.items():
            for item in items:
                item.setVisible(False)
        self._at = None
        if self._point is None:
            self.window.readout.setText("Measure: no data point in this graph")
            return
        cross, values, guides = self._items[self.plot]
        k, i = self._point
        name, x, y, unit = curves[k]
        log_x, log_y = self._log(self.plot)
        shown_x, shown_y = float(self._on_axis(x[i], log_x)), float(self._on_axis(y[i], log_y))
        if not (np.isfinite(shown_x) and np.isfinite(shown_y)):
            self.window.readout.setText("Measure: no data point in this graph")
            return
        x_quantity = self.window.x_quantity(self.plot)
        self._at = (shown_x, shown_y)
        colour = measure_colour(self.plot, k)  # standing out on the curve measured
        guide = QtGui.QColor(colour)
        guide.setAlpha(150)
        cross.setPen(pg.mkPen(colour, width=2))
        guides.setPen(pg.mkPen(guide, width=1, style=QtCore.Qt.PenStyle.DashLine))
        values.setColor(colour)
        values.border = pg.mkPen(colour)
        cross.setData([shown_x], [shown_y])
        values.setText(f"{format_quantity(x[i], x_quantity[1], 4)}, {format_quantity(y[i], unit, 4)}")
        values.setPos(shown_x, shown_y)
        self._place(self.plot)
        for item in (cross, values, guides):
            item.setVisible(True)
        text = point_text(float(x[i]), float(y[i]), x_quantity, (name, unit), i, len(x))
        if self.fixed:
            text += "   — fixed (click the graph to follow the mouse again)"
        self.window.readout.setText(text)

    def _place(self, plot) -> None:
        """The dashed lines from the left and bottom edges of ``plot``'s view to the point, and its values beside
        it inside the graph (again when the view moves)."""
        if plot is not self.plot or self._at is None:
            return
        _cross, values, guides = self._items[plot]
        (x0, x1), (y0, y1) = plot.getPlotItem().vb.viewRange()
        x, y = self._at
        guides.setData([x0, x, x], [y, y, y0])
        values.setAnchor((1.08 if x > (x0 + x1) / 2 else -0.08, -0.15 if y > (y0 + y1) / 2 else 1.15))

    def remove(self) -> None:
        """Stop measuring: the marks go, the read-out line is free again."""
        for signal, slot in self._connections:
            try:
                signal.disconnect(slot)
            except (RuntimeError, TypeError):  # (the graph was closed)
                pass
        self._connections = []
        for plot, items in self._items.items():
            try:
                box = plot.getPlotItem().vb
                for item in items:
                    if item.scene() is not None:
                        box.removeItem(item)
                plot.viewport().unsetCursor()
            except RuntimeError:
                pass
        self._items = {}
        if self.window.measurement is self:
            self.window.measurement = None
        self.window.readout.setText(" ")


# --------------------------------------------------------------- recalibration
@dataclasses.dataclass
class AxisRecalibration:
    """New values of one axis: numbers shown in ``source_unit`` × ``factor`` + ``offset``, in ``unit``.

    Example: source in pA, factor 2, offset 1, unit "pA": 3 pA -> 7 pA.  The values are kept in
    SI (the unit's prefix is applied); a unit without SI prefix (e.g. "a.u.") is used as typed.
    """

    factor: float = 1.0
    offset: float = 0.0
    source_unit: str = ""
    unit: str = ""

    def apply(self, values: np.ndarray) -> tuple[np.ndarray, str]:
        """``(new values in SI, their unit)`` of ``values`` (in SI)."""
        source_scale, _ = parse_unit(self.source_unit)
        numbers = np.asarray(values, dtype=float) / source_scale * self.factor + self.offset
        scale, unit = parse_unit(self.unit)
        return numbers * scale, unit

    def is_identity(self) -> bool:
        """True if the values do not change (e.g. × 1000 from V to mV)."""
        (source_scale, source_base), (scale, base) = parse_unit(self.source_unit), parse_unit(self.unit)
        return (self.offset == 0 and source_base == base
                and math.isclose(self.factor * scale, source_scale, rel_tol=1e-12))

    def display_unit(self) -> str:
        """The unit chosen to show the new values in, when it is not the source's (e.g. "nm" for heights shown in
        pm: the values may stay the same, they are written in nm); "" otherwise."""
        unit = self.unit.strip()
        return unit if unit and unit != self.source_unit and parse_unit(unit)[1] in BASE_UNITS else ""

    def note(self, axis: str) -> str:
        """What the recalibration did, for the processing notes: "Z × 2 + 0 (pm → nm)", "Z in nm" (only another
        unit), "" (nothing)."""
        if not self.is_identity():
            return f"{axis} {self.text()}"
        return f"{axis} in {self.unit}" if self.display_unit() else ""

    def text(self) -> str:
        """E.g. "× 2 + 0.5 (V → mV)"."""
        units = f" ({self.source_unit} → {self.unit})" if self.source_unit != self.unit else \
            (f" ({self.unit})" if self.unit else "")
        return f"× {self.factor:.6g} {'+' if self.offset >= 0 else '−'} {abs(self.offset):.6g}{units}"


def curves_range(curves: list[tuple[str, np.ndarray, np.ndarray, str]], index: int) -> tuple[float, float]:
    """Lowest and highest x (``index`` 1) or y (``index`` 2) of curves (name, x, y, unit)."""
    values = np.concatenate([np.asarray(curve[index], dtype=float).ravel() for curve in curves]) if curves \
        else np.array([])
    values = values[np.isfinite(values)]
    return (float(values.min()), float(values.max())) if values.size else (0.0, 0.0)


def units_differ(units) -> bool:
    """True if ``units`` are not all the same quantity (e.g. "A" and "V"; "pA" and "A" are the same)."""
    return len({parse_unit(unit)[1] for unit in units}) > 1


def recalibrated_curves(dataset_name: str, source_path, curves: list[tuple[str, np.ndarray, np.ndarray, str]],
                        x_quantity: tuple[str, str], x_cal: AxisRecalibration,
                        y_cal: AxisRecalibration) -> SpectrumData:
    """The curves (name, x, y, unit) recalibrated, as a new dataset ("… (recalibrated)")."""
    if not curves:
        raise ValueError("The graph shows no curve")
    channels = []
    x_unit = x_quantity[1]
    for name, x, y, _unit in curves:
        new_x, x_unit = x_cal.apply(x)
        new_y, y_unit = y_cal.apply(y)
        channels.append(Channel(name=name, unit=y_unit, data=new_y, x=new_x,
                                meta={"Signal": _DIRECTION.sub("", name), "Recalibrated from": dataset_name,
                                      "Recalibration X": x_cal.text(), "Recalibration Y": y_cal.text()}))
    return SpectrumData(name=f"{dataset_name} (recalibrated)", source_path=source_path,
                        source_format="Recalibrated curves", channels=channels,
                        x=Axis(name=x_quantity[0], unit=x_unit, values=channels[0].x.copy()),
                        info={"Recalibrated from": dataset_name, f"{x_quantity[0]} (X)": x_cal.text(),
                              "Values (Y)": y_cal.text()})


def _unit_choices(unit: str) -> list[str]:
    """Units offered for the destination: the prefixed forms of an SI unit, else the unit itself."""
    _scale, base = parse_unit(unit)
    if base in BASE_UNITS:
        return [f"{prefix}{base}" for prefix in ("f", "p", "n", "µ", "m", "")] + ([f"k{base}"] if base != "m" else [])
    return [unit] if unit else [""]


class RecalibrationPage(QtWidgets.QWidget):
    """One axis of the Recalibrate window: SOURCE × Factor + Offset = DESTINATION; for curves and
    images (:mod:`.image_transforms`)."""

    changed = QtCore.Signal()  # new numbers (factor, offset, destination)

    def __init__(self, name: str, unit: str, low: float, high: float, labels: tuple[str, str]):
        super().__init__()
        scale, self.source_unit = prefixed_unit(max(abs(low), abs(high)), unit)
        self.low, self.high = low / scale, high / scale  # the numbers shown, in source_unit
        self.factor, self.offset = 1.0, 0.0
        self._unit = self.source_unit
        self._busy = False
        high_label, low_label = labels
        grid = QtWidgets.QGridLayout(self)
        source = QtWidgets.QGroupBox("Source")
        source_grid = QtWidgets.QGridLayout(source)
        self._source_labels = []
        for row, text in enumerate(("Amplitude", high_label, low_label)):
            source_grid.addWidget(QtWidgets.QLabel(text), 2 * row, 0)
            shown = QtWidgets.QLabel()
            shown.setIndent(16)
            source_grid.addWidget(shown, 2 * row + 1, 0)
            self._source_labels.append(shown)
        self._show_source()
        grid.addWidget(source, 0, 0, 2, 1)
        validator = QtGui.QDoubleValidator(self)
        validator.setNotation(QtGui.QDoubleValidator.Notation.ScientificNotation)
        self.edit_factor, self.edit_offset = QtWidgets.QLineEdit(), QtWidgets.QLineEdit()
        self.edit_amplitude, self.edit_high, self.edit_low = (QtWidgets.QLineEdit() for _ in range(3))
        for edit in (self.edit_factor, self.edit_offset, self.edit_amplitude, self.edit_high, self.edit_low):
            edit.setValidator(validator)
        big = QtGui.QFont()
        big.setPointSize(14)
        big.setBold(True)
        for row, (sign, label, edit) in enumerate((("×", "Factor", self.edit_factor), ("+", "Offset", self.edit_offset))):
            symbol = QtWidgets.QLabel(sign)
            symbol.setFont(big)
            equals = QtWidgets.QLabel("=")
            equals.setFont(big)
            box = QtWidgets.QVBoxLayout()
            box.addWidget(QtWidgets.QLabel(label))
            box.addWidget(edit)
            grid.addWidget(symbol, row, 1)
            grid.addLayout(box, row, 2)
            grid.addWidget(equals, row, 3)
        destination = QtWidgets.QGroupBox("Destination")
        destination_grid = QtWidgets.QGridLayout(destination)
        self.combo_unit = QtWidgets.QComboBox()
        self.combo_unit.setEditable(True)  # any unit can be typed (e.g. "a.u.")
        self.combo_unit.addItems(_unit_choices(unit))
        self.combo_unit.setCurrentText(self.source_unit)
        self.combo_unit.setToolTip("Unit of the new values; another prefix of the same unit converts the numbers")
        destination_grid.addWidget(QtWidgets.QLabel("Amplitude"), 0, 0, 1, 2)
        destination_grid.addWidget(self.edit_amplitude, 1, 0)
        destination_grid.addWidget(self.combo_unit, 1, 1)
        destination_grid.addWidget(QtWidgets.QLabel(high_label), 2, 0)
        destination_grid.addWidget(self.edit_high, 2, 1)
        destination_grid.addWidget(QtWidgets.QLabel(low_label), 3, 0)
        destination_grid.addWidget(self.edit_low, 3, 1)
        grid.addWidget(destination, 0, 4, 2, 1)
        self.setToolTip(f"{name}: new value = value × Factor + Offset")
        self.edit_factor.editingFinished.connect(self._from_factor)
        self.edit_offset.editingFinished.connect(self._from_factor)
        self.edit_amplitude.editingFinished.connect(self._from_amplitude)
        self.edit_high.editingFinished.connect(self._from_ends)
        self.edit_low.editingFinished.connect(self._from_ends)
        self.combo_unit.currentTextChanged.connect(self._unit_changed)
        self._show()

    @staticmethod
    def _number(edit: QtWidgets.QLineEdit, default: float) -> float:
        try:
            value = float(edit.text().replace(",", "."))
        except ValueError:
            return default
        return value if math.isfinite(value) else default

    def _show_source(self) -> None:
        for label, value in zip(self._source_labels, (self.high - self.low, self.high, self.low)):
            label.setText(f"{value:.6g} {self.source_unit}".strip())

    def set_source(self, low: float, high: float) -> None:
        """Other source values (same unit: SI values, shown in the page's source unit), e.g. the Z values relative
        to their minimum; the factor and offset stay."""
        scale, _unit = parse_unit(self.source_unit)
        self.low, self.high = low / (scale or 1.0), high / (scale or 1.0)
        self._show_source()
        self._show()

    def _show(self) -> None:
        self._busy = True
        for edit, value in ((self.edit_factor, self.factor), (self.edit_offset, self.offset),
                            (self.edit_amplitude, abs(self.factor) * (self.high - self.low)),
                            (self.edit_high, self.high * self.factor + self.offset),
                            (self.edit_low, self.low * self.factor + self.offset)):
            edit.setText(f"{value:.6g}")
        self._busy = False
        self.changed.emit()

    def _from_factor(self) -> None:
        if not self._busy:
            self.factor = self._number(self.edit_factor, self.factor)
            self.offset = self._number(self.edit_offset, self.offset)
            self._show()

    def _from_amplitude(self) -> None:
        if self._busy or self.high == self.low:
            return
        amplitude = self._number(self.edit_amplitude, abs(self.factor) * (self.high - self.low))
        self.factor = math.copysign(amplitude / (self.high - self.low), self.factor or 1.0)
        self._show()

    def _from_ends(self) -> None:
        if self._busy or self.high == self.low:
            return
        high = self._number(self.edit_high, self.high * self.factor + self.offset)
        low = self._number(self.edit_low, self.low * self.factor + self.offset)
        self.factor = (high - low) / (self.high - self.low)
        self.offset = high - self.factor * self.high
        self._show()

    def _unit_changed(self, unit: str) -> None:
        old_scale, old_base = parse_unit(self._unit)
        new_scale, new_base = parse_unit(unit)
        if old_base == new_base and old_base in BASE_UNITS and new_scale:  # same quantity: convert the numbers
            ratio = old_scale / new_scale
            self.factor *= ratio
            self.offset *= ratio
        self._unit = unit
        self._show()

    def recalibration(self) -> AxisRecalibration:
        self._from_factor()
        return AxisRecalibration(factor=self.factor, offset=self.offset, source_unit=self.source_unit,
                                 unit=self.combo_unit.currentText().strip())


class RecalibrateDialog(QtWidgets.QDialog):
    """Recalibrate: new X and Y values = value × Factor + Offset, for curves."""

    def __init__(self, x_axis: tuple[str, str, float, float], y_axis: tuple[str, str, float, float],
                 parent=None, title: str = "Recalibrate"):
        super().__init__(parent)
        self.setWindowTitle(title)
        tabs = QtWidgets.QTabWidget()
        self.page_x = RecalibrationPage(x_axis[0], x_axis[1], x_axis[2], x_axis[3], ("Right", "Left"))
        self.page_y = RecalibrationPage(y_axis[0], y_axis[1], y_axis[2], y_axis[3], ("Top", "Bottom"))
        tabs.addTab(self.page_x, f"X Axis ({x_axis[0]})" if x_axis[0] else "X Axis")
        tabs.addTab(self.page_y, f"Y Axis ({y_axis[0]})" if y_axis[0] else "Y Axis")
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel
                                             | QtWidgets.QDialogButtonBox.StandardButton.Help)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.helpRequested.connect(lambda: QtWidgets.QMessageBox.information(
            self, title, "New value = value × Factor + Offset, for the X axis and for the Y axis.\n\n"
                         "Type the Factor and the Offset, or the new Amplitude or the new ends "
                         "(Right / Left, Top / Bottom): the other numbers follow.  The Destination unit "
                         "may be another prefix (the numbers are converted) or any unit.\n\n"
                         "OK opens the recalibrated curves in a new window; the curves shown are not changed."))
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(tabs)
        layout.addWidget(buttons)

    def recalibrations(self) -> tuple[AxisRecalibration, AxisRecalibration]:
        return self.page_x.recalibration(), self.page_y.recalibration()


# ---------------------------------------------------------- Fourier transform
FOURIER_KEY = "curves/fourier"  # (the settings of the 1D Fourier transform, kept)


def fourier_dataset(window, curve: tuple[str, np.ndarray, np.ndarray, str] | list, x_quantity: tuple[str, str],
                    settings: dict | None = None, components: tuple[str, ...] = ("amplitude",)) -> SpectrumData:
    """The Fourier transform of ``curve`` = (name, x, y, unit) — or of each of a list of curves — as a dataset: the
    ``components`` (:data:`.spectra.FFT_COMPONENTS`) against k, with the ``settings`` (window, alpha, detrend,
    padding: :func:`.spectra.fourier_transform`)."""
    curves = curve if isinstance(curve, list) else [curve]
    settings = settings or {}
    x_name, x_unit = x_quantity
    k_unit = f"rad/{x_unit}" if x_unit else "rad"
    channels, first_k = [], None
    for name, x, y, unit in curves:
        transform = fourier_transform(x, y, settings.get("window", "none"), settings.get("detrend", "none"),
                                      settings.get("padding", 1), settings.get("alpha", 0.5))
        if first_k is None:
            first_k = transform.k
        own_k = None if len(transform.k) == len(first_k) and np.allclose(transform.k, first_k) else transform.k
        label = _DIRECTION.sub("", name)
        for component in components:
            channels.append(Channel(name=f"{FFT_COMPONENTS[component]} of {label}",
                                    unit=component_unit(component, unit, x_unit),
                                    data=transform.component(component), x=own_k))
    dataset = window.dataset
    info = {"Fourier transform of": f"{dataset.name}: " + "; ".join(c[0] for c in curves), "Against": x_name,
            "Points": len(first_k), "k step": f"{first_k[1] - first_k[0]:.6g} {k_unit}" if len(first_k) > 1 else ""}
    if settings.get("window", "none") != "none":
        info["Window"] = FFT_WINDOWS[settings["window"]] + (f" (α = {settings.get('alpha', 0.5):g})"
                                                             if settings["window"] == "tukey" else "")
    if settings.get("detrend", "none") != "none":
        info["Trend removed"] = FFT_DETRENDS[settings["detrend"]]
    if settings.get("padding", 1) > 1:
        info["Zero padding"] = f"× {settings['padding']}"
    return SpectrumData(name=f"{dataset.name} (FFT)", source_path=dataset.source_path,
                        source_format="Fourier transform", channels=channels,
                        x=Axis(name="k", unit=k_unit, values=first_k), info=info)


class FourierDialog(QtWidgets.QDialog):
    """1D Fourier transform of a curve: profile info; the transform with a **window** (none, Hann, Hamming, Tukey,
    Blackman, Blackman–Harris, flat top: the amplitudes corrected for it), the **trend** removed first (the mean, a
    straight line), **zero padding** (a finer k grid) — user's wish —; the component shown (amplitude, phase, real or
    imaginary part, power, power spectral density) on a linear or logarithmic scale; the highest peak (Find
    maximum).  "Create Window" opens the components ticked — of the curve, or of every curve of the graph — as a
    window of curves.  The settings are kept (``store``)."""

    def __init__(self, window, plot, parent=None, store: QtCore.QSettings | None = None):
        super().__init__(parent)
        self.setWindowTitle("1D Fourier transform")
        self.window = window
        self.store = store
        self.curves = window.plotted_curves(plot)
        if not self.curves:
            raise ValueError("The graph shows no curve")
        self.x_quantity = window.x_quantity(plot)
        self.create_window = False
        left = QtWidgets.QVBoxLayout()
        self.combo_curve = QtWidgets.QComboBox()
        for name, *_ in self.curves:
            self.combo_curve.addItem(name)
        if len(self.curves) > 1:
            left.addWidget(QtWidgets.QLabel("Curve:"))
            left.addWidget(self.combo_curve)
        info = QtWidgets.QGroupBox("Profile info")
        grid = QtWidgets.QGridLayout(info)
        self.info_labels, self.info_fields = {}, {}
        for row, key in enumerate(("average", "max_height", "roughness", "slope")):
            self.info_labels[key] = QtWidgets.QLabel()
            field = QtWidgets.QLineEdit()
            field.setReadOnly(True)
            field.setMaximumWidth(110)
            self.info_fields[key] = field
            grid.addWidget(self.info_labels[key], row, 0)
            grid.addWidget(field, row, 1)
        self.info_labels["roughness"].setToolTip("RMS of the curve about its average")
        self.info_labels["slope"].setToolTip("Slope of the straight line fitted to the curve")
        left.addWidget(info)
        # the transform's settings
        options = QtWidgets.QGroupBox("Transform")
        form = QtWidgets.QFormLayout(options)
        self.combo_window = QtWidgets.QComboBox()
        for key, text in FFT_WINDOWS.items():
            self.combo_window.addItem(text, key)
        self.combo_window.setToolTip("The window weighting the curve before the transform: less leakage of a peak into "
                                     "its neighbours (Hann, Blackman–Harris), exact amplitudes (flat top); the "
                                     "amplitudes are corrected for it")
        self.spin_alpha = QtWidgets.QDoubleSpinBox()
        self.spin_alpha.setRange(0.0, 1.0)
        self.spin_alpha.setSingleStep(0.05)
        self.spin_alpha.setDecimals(2)
        self.spin_alpha.setToolTip("Tukey: the fraction of the curve tapered (half at each end; 0 rectangular, 1 Hann)")
        self.combo_detrend = QtWidgets.QComboBox()
        for key, text in FFT_DETRENDS.items():
            self.combo_detrend.addItem(text, key)
        self.combo_detrend.setToolTip("Removed before the transform: the mean (k = 0 then empty) or the straight line "
                                      "fitted (a slope otherwise leaks into the low k)")
        self.combo_padding = QtWidgets.QComboBox()
        for factor in (1, 2, 4, 8, 16):
            self.combo_padding.addItem("None" if factor == 1 else f"× {factor}", factor)
        self.combo_padding.setToolTip("Zeros appended to the curve: a finer k grid between the same peaks (their "
                                      "width unchanged)")
        self.combo_component = QtWidgets.QComboBox()
        for key, text in FFT_COMPONENTS.items():
            self.combo_component.addItem(text, key)
        self.combo_component.setToolTip("Shown: the amplitude (of a sine), the phase at the first point, the real or "
                                        "imaginary part, the power (amplitude²) or the power spectral density (its "
                                        "integral over k: the mean square of the curve)")
        self.chk_log = QtWidgets.QCheckBox("Logarithmic scale")
        self.chk_log.setToolTip("The transform on a logarithmic Y scale (amplitude, power, spectral density)")
        form.addRow("Window:", self.combo_window)
        form.addRow("Tukey α:", self.spin_alpha)
        form.addRow("Trend removed:", self.combo_detrend)
        form.addRow("Zero padding:", self.combo_padding)
        form.addRow("Show:", self.combo_component)
        form.addRow("", self.chk_log)
        self.transform_form = form
        left.addWidget(options)
        # Create Window: the components ticked
        created = QtWidgets.QGroupBox("Create Window")
        column = QtWidgets.QVBoxLayout(created)
        self.component_checks: dict[str, QtWidgets.QCheckBox] = {}
        row = QtWidgets.QGridLayout()
        for index, (key, text) in enumerate(FFT_COMPONENTS.items()):
            check = QtWidgets.QCheckBox(text)
            self.component_checks[key] = check
            row.addWidget(check, index // 2, index % 2)
        column.addLayout(row)
        self.chk_all = QtWidgets.QCheckBox("Every curve of the graph")
        self.chk_all.setToolTip("The transform of every curve plotted (else of the curve chosen)")
        column.addWidget(self.chk_all)
        left.addWidget(created)
        self.chk_maximum = QtWidgets.QCheckBox("Find maximum")
        self.chk_maximum.setToolTip("Mark the highest peak of the transform (k = 0, the average, left out)")
        self.label_maximum = QtWidgets.QLabel()
        self.label_maximum.setWordWrap(True)
        left.addWidget(self.chk_maximum)
        left.addWidget(self.label_maximum)
        left.addStretch(1)
        buttons = QtWidgets.QHBoxLayout()
        ok, cancel, create = (QtWidgets.QPushButton(text) for text in ("OK", "Cancel", "Create Window"))
        create.setToolTip("Open the components ticked as a new window of curves")
        ok.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        create.clicked.connect(self._create)
        for button in (ok, cancel, create):
            buttons.addWidget(button)
        left.addLayout(buttons)
        self.plot = pg.PlotWidget(background="w")
        self.curve_item = self.plot.plot(pen=pg.mkPen((20, 140, 40), width=1.5))
        self.peak_item = pg.ScatterPlotItem(size=12, symbol="t", pen=pg.mkPen((200, 0, 0)), brush=(220, 0, 0))
        self.plot.getPlotItem().vb.addItem(self.peak_item)
        layout = QtWidgets.QHBoxLayout(self)
        layout.addLayout(left)
        layout.addWidget(self.plot, 1)
        self._load_settings()
        self.combo_curve.currentIndexChanged.connect(self.update_transform)
        self.chk_maximum.toggled.connect(self.update_transform)
        for widget in (self.combo_window, self.combo_detrend, self.combo_padding, self.combo_component):
            widget.currentIndexChanged.connect(self.update_transform)
        self.spin_alpha.valueChanged.connect(self.update_transform)
        self.chk_log.toggled.connect(self.update_transform)
        self.resize(900, 560)
        self.update_transform()

    # -- settings
    def settings(self) -> dict:
        """The transform's settings (:func:`.spectra.fourier_transform`)."""
        return {"window": self.combo_window.currentData(), "alpha": self.spin_alpha.value(),
                "detrend": self.combo_detrend.currentData(), "padding": int(self.combo_padding.currentData())}

    def components(self) -> tuple[str, ...]:
        """The components ticked for Create Window (the amplitude when none is)."""
        ticked = tuple(key for key, check in self.component_checks.items() if check.isChecked())
        return ticked or ("amplitude",)

    def _load_settings(self) -> None:
        def value(key, default, kind=str):
            return self.store.value(f"{FOURIER_KEY}/{key}", default, type=kind) if self.store is not None else default

        for combo, key, default in ((self.combo_window, "window", "none"), (self.combo_detrend, "detrend", "none"),
                                    (self.combo_component, "component", "amplitude")):
            combo.setCurrentIndex(max(0, combo.findData(value(key, default))))
        self.combo_padding.setCurrentIndex(max(0, self.combo_padding.findData(int(value("padding", 1, int)))))
        self.spin_alpha.setValue(float(value("alpha", 0.5, float)))
        self.chk_log.setChecked(bool(value("log", False, bool)))
        ticked = value("components", "amplitude").split(",")
        for key, check in self.component_checks.items():
            check.setChecked(key in ticked)
        self.chk_all.setChecked(bool(value("all", False, bool)))

    def _save_settings(self) -> None:
        if self.store is None:
            return
        for key, value in {**self.settings(), "component": self.combo_component.currentData(),
                           "log": self.chk_log.isChecked(), "components": ",".join(self.components()),
                           "all": self.chk_all.isChecked()}.items():
            self.store.setValue(f"{FOURIER_KEY}/{key}", value)

    def done(self, result: int) -> None:
        self._save_settings()
        super().done(result)

    # -- the transform
    def curve(self) -> tuple[str, np.ndarray, np.ndarray, str]:
        return self.curves[max(self.combo_curve.currentIndex(), 0)]

    def update_transform(self, *_args) -> None:
        name, x, y, unit = self.curve()
        x_name, x_unit = self.x_quantity
        info = profile_info(x, y)
        finite = np.abs(y[np.isfinite(y)])
        factor, shown = prefixed_unit(float(finite.max()) if finite.size else 0.0, unit)
        slope_unit = f"{shown}/{x_unit}" if x_unit else shown
        for key, text, value, scale in (("average", "Average", info["average"], factor),
                                        ("max_height", "Max height", info["max_height"], factor),
                                        ("roughness", "Roughness", info["roughness"], factor),
                                        ("slope", "Average slope", info["slope"], factor)):
            label_unit = slope_unit if key == "slope" else shown
            self.info_labels[key].setText(f"{text} ({label_unit}):" if label_unit else f"{text}:")
            self.info_fields[key].setText(f"{value / scale:.6g}")
        settings = self.settings()
        self.transform_form.setRowVisible(self.spin_alpha, settings["window"] == "tukey")
        result = fourier_transform(x, y, settings["window"], settings["detrend"], settings["padding"],
                                   settings["alpha"])
        component = self.combo_component.currentData()
        values = result.component(component)
        k = result.k
        self.transform = (k, np.abs(result.spectrum))
        positive = component in ("amplitude", "power", "psd")
        log = self.chk_log.isChecked() and positive
        self.plot.setLogMode(False, log)
        shown_values = np.where(values > 0, values, np.nan) if log else values
        self.curve_item.setData(k, shown_values)
        k_unit = f"rad/{x_unit}" if x_unit else "rad"
        set_axis_label(self.plot.getAxis("bottom"), "k", k_unit)
        set_axis_label(self.plot.getAxis("left"), FFT_COMPONENTS[component] if component != "amplitude"
                       else "Amplitude", component_unit(component, unit, x_unit))
        amplitude = np.abs(result.spectrum)
        peak = fourier_peak(k, amplitude) if self.chk_maximum.isChecked() else None
        if peak:
            index = int(np.argmin(np.abs(k - peak[0])))
            marked = values[index] if not log else (np.log10(values[index]) if values[index] > 0 else np.nan)
            self.peak_item.setData([peak[0]], [marked])
            period = 2 * np.pi / peak[0] if peak[0] > 0 else np.inf
            self.label_maximum.setText(f"k = {peak[0]:.6g} {k_unit}\nperiod = {format_quantity(period, x_unit, 5)}"
                                       f"\namplitude = {format_quantity(peak[1], unit, 5)}"
                                       f"\nphase = {np.angle(result.spectrum[index]):.4g} rad")
        else:
            self.peak_item.setData([], [])
            self.label_maximum.clear()

    def _create(self) -> None:
        self.create_window = True
        self.accept()

    def dataset(self) -> SpectrumData:
        """The transform of the chosen curve (or of every curve of the graph), for "Create Window"."""
        curves = list(self.curves) if self.chk_all.isChecked() else self.curve()
        return fourier_dataset(self.window, curves, self.x_quantity, self.settings(), self.components())


# ----------------------------------------------------------------- redimension
class RedimensionDialog(QtWidgets.QDialog):
    """Redimension: the new number of points of the curves (evenly spaced over the
    same x range, values interpolated linearly)."""

    def __init__(self, current: list[int], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Redimension")
        low, high = min(current), max(current)
        self.edit_current = QtWidgets.QLineEdit(str(low) if low == high else f"{low} … {high}")
        self.edit_current.setReadOnly(True)
        self.edit_current.setEnabled(False)  # shown in grey
        self.spin_points = QtWidgets.QSpinBox()
        self.spin_points.setRange(2, MAX_POINTS)
        self.spin_points.setValue(high)
        self.spin_points.setToolTip("Evenly spaced points over the same x range; the values are interpolated "
                                    "linearly (fewer points: coarser curves, more points: finer steps)")
        form = QtWidgets.QFormLayout()
        form.addRow("Current number of points:", self.edit_current)
        form.addRow("New number of points:", self.spin_points)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)
        self.spin_points.setFocus()
        self.spin_points.selectAll()

    def points(self) -> int:
        return self.spin_points.value()

    def step(self) -> dict:
        """The curve processing step (see :func:`~yispm.processing.process_curves`)."""
        return {"step": "redimension", "points": self.points()}


# --------------------------------------------- average line, extract line, curve to image
def _split_direction(label: str) -> tuple[str, str]:
    """("LI Demod 1 X", "forward") from "LI Demod 1 X (forward)"; (label, "") without a direction."""
    match = _DIRECTION.search(label)
    return (label[:match.start()], match.group(1)) if match else (label, "")


def _one_unit(curves: list, tool: str) -> str:
    """The unit of curves (name, x, y, unit) or of (x, y, name, unit); ValueError if they differ."""
    units = [curve[3] for curve in curves]
    if units_differ(units):
        raise ValueError(f"The curves have different units ({', '.join(sorted({u or 'no unit' for u in units}))}).\n"
                         f"Show only curves of one unit (tick the channels), then use {tool} again.")
    return units[0]


def _common_signal(window, channels) -> str:
    """The signal of the plotted channels (e.g. "LI Demod 1 X"), "Signal" if they differ."""
    signals = {window.signal_name(channel) for channel in channels}
    return signals.pop() if len(signals) == 1 else "Signal"


def subtract_curves(curve: tuple[str, np.ndarray, np.ndarray], reference: tuple[str, np.ndarray, np.ndarray],
                    x_quantity: tuple[str, str], y_quantity: tuple[str, str], source=None) -> SpectrumData:
    """Subtract curve: ``curve`` minus ``reference`` (each (name, x, y), against the same X ``x_quantity``, in the unit
    of ``y_quantity``), the reference interpolated at the curve's X where both are (outside: left out) — the difference
    shown first, the curve and the reference (at the same X) with it; ``source``: the dataset of the curve (its name and
    place).  ValueError when they have fewer than 2 X in common."""
    name, x, y = curve[0], np.asarray(curve[1], dtype=float), np.asarray(curve[2], dtype=float)
    ref_name, rx, ry = reference[0], np.asarray(reference[1], dtype=float), np.asarray(reference[2], dtype=float)
    keep = np.isfinite(rx) & np.isfinite(ry)
    order = np.argsort(rx[keep], kind="stable")
    rx, ry = rx[keep][order], ry[keep][order]
    if rx.size >= 2:
        inside = np.isfinite(x) & np.isfinite(y) & (x >= rx[0]) & (x <= rx[-1])
    else:
        inside = np.zeros(x.shape, dtype=bool)
    if inside.sum() < 2:
        raise ValueError(f"“{name}” and “{ref_name}” have no {x_quantity[0]} in common: nothing to subtract")
    xs = x[inside]
    ref_at = np.interp(xs, rx, ry)
    signal, unit = y_quantity
    label = f"{name} − {ref_name}"
    channels = [Channel(name=label, unit=unit, data=y[inside] - ref_at, meta={"Signal": f"Δ{signal}" if signal else ""}),
                Channel(name=name, unit=unit, data=y[inside].copy(), meta={"Signal": signal}),
                Channel(name=f"{ref_name} (reference)", unit=unit, data=ref_at, meta={"Signal": signal})]
    base = getattr(source, "name", "") or name
    info = {"Curve": name, "Reference subtracted": ref_name,
            "Interpolation": "the reference at the curve's X (linear)" + (
                "" if inside.all() else "; the X outside the reference left out")}
    return SpectrumData(name=f"{base} (minus {ref_name})", source_path=getattr(source, "source_path", None)
                        or Path(base), source_format="Subtract curve", channels=channels,
                        x=Axis(name=x_quantity[0], unit=x_quantity[1], values=xs.copy()), info=info,
                        position=getattr(source, "position", None))


class SubtractCurveDialog(QtWidgets.QDialog):
    """Curve tool bar ▸ Subtract curve: choose the curve (of the active window) and the reference — on the graphs of the
    windows of curves against the same X, tiles as in Merge curves (user's wish; this window first), then its curve in
    the window clicked —, the result previewed (the curve, the reference and their difference).  The reference proposed
    is the curve's other sweep direction when it has one (forward − backward), else the next curve; :meth:`result` the
    new dataset (:func:`subtract_curves`)."""

    COLUMNS = 3
    COLOURS = {"curve": (0, 90, 200), "reference": (130, 130, 130), "difference": (200, 0, 0)}

    def __init__(self, window, windows: list, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Subtract curve")
        self.window = window
        self.x_quantity = window.x_quantity(window.plot)
        self.mine = window.plotted_curves(window.plot)
        # every curve that can be the reference: (label, (name, x, y)), and the tile of its window
        self.references: list[tuple[str, tuple]] = [(f"this window: {name}", (name, x, y))
                                                    for name, x, y, _unit in self.mine]
        self.reference_windows = [window]
        self._tile_of = [0] * len(self.mine)
        for other in windows:
            if other is window:
                continue
            try:
                if other.x_quantity(other.plot)[1] != self.x_quantity[1]:
                    continue
                curves = other.plotted_curves(other.plot)
            except RuntimeError:  # (closed)
                continue
            if not curves:
                continue
            self.reference_windows.append(other)
            self.references += [(f"{other.dataset.name}: {name}", (f"{other.dataset.name}: {name}", x, y))
                                for name, x, y, _unit in curves]  # (named with its window: two windows, one name)
            self._tile_of += [len(self.reference_windows) - 1] * len(curves)
        self.combo_curve = QtWidgets.QComboBox()
        for name, *_rest in self.mine:
            self.combo_curve.addItem(name)
        self.combo_curve.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo_curve.setMinimumContentsLength(30)
        self.combo_curve.setToolTip("The curve the reference is subtracted from (a curve plotted in the active window)")
        names = [f"{w.windowTitle()} (this window)" if w is window else w.windowTitle()
                 for w in self.reference_windows]
        self.tiles = WindowTiles(self.reference_windows, self.COLUMNS, single=True, names=names)
        self.tiles.setToolTip("Click the graph of the reference: this window (e.g. its backward sweep) or another "
                              "window of curves against the same X (e.g. the off-site Δf(Z), the substrate's spectrum)")
        self.combo_reference = QtWidgets.QComboBox()  # (the reference's curve, in the window clicked)
        self.combo_reference.setToolTip("The curve subtracted, of the graph clicked — interpolated at the curve's X")
        self.preview = pg.PlotWidget(background="w")
        self.preview.setMinimumSize(380, 300)
        self.preview.setMenuEnabled(False)
        self.preview.getPlotItem().addLegend(offset=(-8, 8), labelTextColor="k")
        for side in ("left", "bottom"):
            axis = self.preview.getPlotItem().getAxis(side)
            axis.setPen(pg.mkPen("k"))
            axis.setTextPen(pg.mkPen("k"))
        self.preview.setLabel("bottom", self.x_quantity[0], units=self.x_quantity[1])
        self.label_problem = QtWidgets.QLabel()
        self.label_problem.setWordWrap(True)
        self.label_problem.setStyleSheet("color: #b00000;")
        self.label_problem.hide()
        hint = QtWidgets.QLabel("The result opens in a new window: the difference, with the curve and the reference "
                                "(not shown) — e.g. on-site − off-site Δf(Z): the short-range part; forward − backward: "
                                "the hysteresis.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #555;")
        self.buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                                  | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setText("Subtract")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        top = QtWidgets.QFormLayout()
        top.addRow("Curve:", self.combo_curve)
        choose = QtWidgets.QVBoxLayout()
        choose.addWidget(QtWidgets.QLabel("minus — click the graph of the reference:"))
        self.tiles.setFixedHeight(self.tiles.minimumHeight())  # (two rows of tiles; more: scrolled)
        choose.addWidget(self.tiles)
        curve_row = QtWidgets.QFormLayout()
        curve_row.addRow("Its curve:", self.combo_reference)
        choose.addLayout(curve_row)
        choose.addStretch(1)
        shown = QtWidgets.QVBoxLayout()
        shown.addWidget(QtWidgets.QLabel("Preview:"))
        shown.addWidget(self.preview, 1)
        shown.addWidget(self.label_problem)
        middle = QtWidgets.QHBoxLayout()
        middle.addLayout(choose, 0)
        middle.addLayout(shown, 1)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(top)
        layout.addLayout(middle, 1)
        layout.addWidget(hint)
        layout.addWidget(self.buttons)
        self.combo_curve.currentIndexChanged.connect(self._propose)
        self.tiles.itemSelectionChanged.connect(self._window_chosen)
        self.combo_reference.currentIndexChanged.connect(lambda *_: self._show_preview())
        self._propose()

    def reference_index(self) -> int:
        """The reference chosen: its place in :attr:`references`."""
        index = self.combo_reference.currentData()
        return int(index) if index is not None else 0

    def _propose(self, *_args) -> None:
        """The reference proposed for the curve chosen: its other sweep direction, else the next curve."""
        from ..processing.kpfm import direction_pairs

        k = self.combo_curve.currentIndex()
        names = [name for name, *_rest in self.mine]
        partner = next((j if i == k else i for i, j in direction_pairs(names) if k in (i, j)), None)
        if partner is None:
            partner = (k + 1) % len(self.references) if len(self.references) > 1 else 0
        self.choose_reference(partner)

    def choose_reference(self, index: int) -> None:
        """Reference ``index`` of :attr:`references`: its window's tile chosen, it in the list of that window's curves."""
        if not self.references:
            return
        index = min(max(index, 0), len(self.references) - 1)
        tile = self._tile_of[index]
        self.tiles.blockSignals(True)
        self.tiles.clearSelection()
        self.tiles.tile(tile).setSelected(True)
        self.tiles.blockSignals(False)
        self._list_curves(tile, index)

    def _window_chosen(self) -> None:
        """A graph clicked: its curves to choose from — the first that is not the curve itself."""
        chosen = self.tiles.chosen()
        if not chosen:  # (clicked again: the reference stays)
            self.choose_reference(self.reference_index())
            return
        before = self._tile_of[self.reference_index()]
        tile = next((k for k in chosen if k != before), chosen[0])  # (the tile just chosen: one at a time)
        indices = [k for k, t in enumerate(self._tile_of) if t == tile]
        curve = self.combo_curve.currentIndex()
        self.choose_reference(next((k for k in indices if not (tile == 0 and k == curve)), indices[0]))

    def _list_curves(self, tile: int, index: int) -> None:
        self.combo_reference.blockSignals(True)
        self.combo_reference.clear()
        for k, (label, (name, _x, _y)) in enumerate(self.references):
            if self._tile_of[k] == tile:
                self.combo_reference.addItem(name.split(": ", 1)[1] if tile and ": " in name else name, k)
        self.combo_reference.setCurrentIndex(max(0, self.combo_reference.findData(index)))
        self.combo_reference.setEnabled(self.combo_reference.count() > 1)
        self.combo_reference.blockSignals(False)
        self._show_preview()

    def _show_preview(self) -> None:
        """The curve, the reference and their difference (:func:`subtract_curves`) — or why they cannot be."""
        item = self.preview.getPlotItem()
        item.clear()
        if item.legend is not None:
            item.legend.clear()
        ok = self.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
        try:
            result = self.result()
        except ValueError as exc:
            self.label_problem.setText(str(exc))
            self.label_problem.show()
            ok.setEnabled(False)
            return
        self.label_problem.hide()
        ok.setEnabled(True)
        x = result.x.values
        difference, curve, reference = (channel.data for channel in result.channels)
        for key, values, name, style in (("curve", curve, "Curve", QtCore.Qt.PenStyle.SolidLine),
                                         ("reference", reference, "Reference", QtCore.Qt.PenStyle.DashLine),
                                         ("difference", difference, "Difference", QtCore.Qt.PenStyle.SolidLine)):
            pen = pg.mkPen(self.COLOURS[key], width=1.6, style=style)
            item.plot(x, values, pen=pen, name=name)
        self.preview.setLabel("left", result.channels[1].meta.get("Signal") or "Signal", units=result.channels[0].unit)
        item.enableAutoRange()

    def result(self) -> SpectrumData:
        """The curve chosen minus the reference chosen (ValueError when they cannot be subtracted)."""
        name, x, y, unit = self.mine[self.combo_curve.currentIndex()]
        _label, reference = self.references[self.reference_index()]
        if reference[0] == name and reference[1] is x:
            raise ValueError("The curve minus itself: choose another reference")
        axis = self.window.plot.getPlotItem().getAxis("left")
        signal = getattr(axis, "title_parts", None) or (axis.labelText or "Signal", unit)
        return subtract_curves((name, x, y), reference, self.x_quantity, (signal[0], unit), self.window.dataset)


def average_line(window) -> SpectrumData:
    """The average of the curves plotted in a window of curves (as plotted: processed, normalised),
    alone in a new dataset ("… (average line)").  Curves on other x values are
    interpolated on those of the first one."""
    shown = window.shown_channels()
    curves = [window.curve(channel) for channel in shown]
    if len(curves) < 2:
        raise ValueError("Average line needs at least two curves plotted (tick the channels).")
    unit = _one_unit(curves, "Average line")
    x, stack = stacked_curves([(x, y) for x, y, _, _ in curves])
    y = nanmean(stack, axis=0)
    signal = _common_signal(window, shown)
    names = [name for _, _, name, _ in curves]
    dataset = window.dataset
    x_name, x_unit = window.x_quantity(window.plot)
    meta = {"Signal": signal, "Average of": "; ".join(names), "Processing": window.processing_text() or "none"}
    channels = [Channel(name=signal, unit=unit, data=y, direction="average", x=x.copy(), meta=meta),
                *_spread_channels(stack, unit, meta, x)]
    return SpectrumData(name=f"{dataset.name} (average line)", source_path=dataset.source_path,
                        source_format="Average line", channels=channels,
                        x=Axis(name=x_name, unit=x_unit, values=x.copy()),
                        info={"Average line from": dataset.name, "Curves averaged": len(curves),
                              "Curves": "; ".join(names), **SPREAD_INFO}, **places_of(window))


# The spread of an average (user's wish): its standard deviation and standard error, the error bars of the average
SPREAD_INFO = {"Error bars": "± 1 standard deviation of the curves averaged (their scatter); the standard error "
                             "(the uncertainty of the mean) is also in the window"}


def _spread_channels(stack: np.ndarray, unit: str, meta: dict, x: np.ndarray | None = None) -> list[Channel]:
    """The standard deviation and the standard error of the curves stacked (one row each), as two channels."""
    standard, error, count = spread(stack, axis=0)
    own_x = None if x is None else x.copy()
    return [Channel(name="Standard deviation", unit=unit, data=standard, x=own_x,
                    meta={**meta, "Spread": "sample standard deviation s = √(Σ(y − ȳ)²/(n − 1)) at each point"}),
            Channel(name="Standard error", unit=unit, data=error, x=None if x is None else x.copy(),
                    meta={**meta, "Spread": "standard error of the mean s/√n at each point (n: the curves there)"})]


def average_spectrum(window) -> SpectrumData:
    """The average of every spectrum of a grid or line spectroscopy window, as displayed (channel, sweep
    direction, curve processing, normalisation), alone in a new dataset ("… (average spectrum)").  Points
    without data (spectra stopped early...) are left out of the average."""
    spectra, label, unit = window.displayed_spectra()
    measured = int(np.isfinite(spectra).any(axis=1).sum())
    if measured == 0:
        raise ValueError("No spectrum to average: the displayed signal has no data.")
    mean = nanmean(spectra, axis=0)
    dataset = window.dataset
    sweep = dataset.sweep
    meta = {"Signal": label, "Average of": f"{measured} spectra of {dataset.name}",
            "Processing": window.processing_text() or "none",
            **window.x_offset_meta()}  # (against the corrected bias: not shifted again)
    channels = [Channel(name=label, unit=unit, data=mean, meta=meta), *_spread_channels(spectra, unit, meta)]
    return SpectrumData(name=f"{dataset.name} (average spectrum)", source_path=dataset.source_path,
                        source_format="Average spectrum", channels=channels,
                        x=Axis(name=sweep.name, unit=sweep.unit, values=np.array(window.v, dtype=float)),
                        info={"Average spectrum from": dataset.name, "Spectra averaged": measured,
                              "Spectra": len(spectra), "Signal": label, **SPREAD_INFO})


def _plotted_signals(window) -> list[str]:
    """The signal of each curve of ``window.plotted_curves(window.plot)`` (the average last)."""
    shown = window.shown_channels()
    signals = [window.signal_name(channel) for channel in shown]
    if len(window.plotted_curves(window.plot)) > len(shown):  # the average is shown
        signals.append(_common_signal(window, shown))
    return signals


def extracted_line(window, index: int) -> SpectrumData:
    """Curve ``index`` of a window of curves (in drawing order, as plotted; the average, when shown,
    is the last one) alone in a new dataset ("… (line k)")."""
    curves = window.plotted_curves(window.plot)
    label, x, y, unit = curves[index]
    name, direction = _split_direction(label)
    signal = _plotted_signals(window)[index]
    dataset = window.dataset
    x_name, x_unit = window.x_quantity(window.plot)
    channel = Channel(name=name, unit=unit, data=np.array(y, dtype=float), direction=direction,
                      x=np.array(x, dtype=float),
                      meta={"Signal": signal, "Extracted from": dataset.name, "Line": index,
                            "Processing": window.processing_text() or "none"},
                      position=curve_position(window, index))
    return SpectrumData(name=f"{dataset.name} (line {index})", source_path=dataset.source_path,
                        source_format="Extracted line", channels=[channel],
                        x=Axis(name=x_name, unit=x_unit, values=channel.x.copy()),
                        info={"Extracted from": dataset.name, "Line": f"{index}: {label}"}, **places_of(window))


def curves_to_image(window) -> ImageData:
    """The curves plotted in a window of curves as the rows of an image (Curve to Image):
    the first curve is the bottom row (Line 0) and the next ones go above it, in the order they
    are plotted — for merged curves, the order of the merge.  The average is left out.

    Columns: the x values (rising; curves on different x values are interpolated on a common
    evenly spaced grid, see :func:`~yispm.processing.stack_curves`).
    """
    shown = window.shown_channels()
    curves = [window.curve(channel) for channel in shown]
    if len(curves) < 2:
        raise ValueError("Curve to image needs at least two curves plotted (tick the channels).")
    unit = _one_unit(curves, "Curve to image")
    x, rows, interpolated = stack_curves([(x, y) for x, y, _, _ in curves])
    signal = _common_signal(window, shown)
    dataset = window.dataset
    x_name, x_unit = window.x_quantity(window.plot)
    lines = np.arange(len(curves), dtype=float)
    names = [name for _, _, name, _ in curves]
    _x0, width = pixel_span(x)
    info = {"Curves to image from": dataset.name, "Lines (bottom to top)": "; ".join(
        f"{k}: {name}" for k, name in enumerate(names)),
        x_name: f"{format_quantity(x[0], x_unit, 5)} … {format_quantity(x[-1], x_unit, 5)} ({len(x)} points)"}
    if interpolated:
        info["Interpolated"] = "the curves have different x values: interpolated on evenly spaced points"
    channel = Channel(name=signal, unit=unit, data=np.ascontiguousarray(rows[::-1]),  # row 0 = top = last curve
                      meta={"Processing": window.processing_text() or "none", "Rows": "Line 0 = bottom row"})
    return ImageData(name=f"{dataset.name} (curves to image)", source_path=dataset.source_path,
                     source_format="Curves to image", channels=[channel], x_size=width, y_size=float(len(curves)),
                     xy_unit=x_unit, axes=[Axis(name=x_name, unit=x_unit, values=x),
                                           Axis(name="Line", unit="", values=lines)], info=info)


def curve_pens(plot: pg.PlotWidget, count: int) -> list[QtGui.QPen]:
    """The pens the first ``count`` curves of ``plot`` are drawn with (drawing order)."""
    pens = []
    items = plot.getPlotItem().listDataItems()
    for k in range(count):
        pen = None
        if k < len(items):
            opts = items[k].opts
            if opts.get("pen") is not None:
                pen = QtGui.QPen(pg.mkPen(opts["pen"]))
            elif opts.get("symbolBrush") is not None:  # drawn as circles or bars
                pen = QtGui.QPen(pg.mkBrush(opts["symbolBrush"]).color(), 1.5)
        pens.append(pen if pen is not None and pen.style() != QtCore.Qt.PenStyle.NoPen else pg.mkPen("k", width=1.5))
    return pens


def _swatch_icon(colour: QtGui.QColor) -> QtGui.QIcon:
    pixmap = QtGui.QPixmap(14, 14)
    pixmap.fill(colour)
    return QtGui.QIcon(pixmap)


class ExtractLineDialog(QtWidgets.QDialog):
    """Extract Line From Curve: one line of the graph (chosen in the list; its colour can
    be changed) or all its lines, each in a new window of curves.  The preview shows what is
    extracted.  Extract can be clicked several times; Exit closes the window."""

    PREVIEW = QtCore.QSize(230, 190)
    OTHER_PEN = pg.mkPen((200, 200, 200), width=1)

    def __init__(self, window, extract, parent=None):
        """``extract(lines)`` opens the new windows; ``lines``: [(curve index, its pen), ...]."""
        curves = window.plotted_curves(window.plot)
        if not curves:
            raise ValueError("The window shows no curve (tick the channels).")
        super().__init__(parent)
        self.setWindowTitle("Extract Line From Curve")
        self.source = window
        self._extract = extract
        self.curves = curves
        self.pens = curve_pens(window.plot, len(self.curves))

        self.preview = pg.PlotWidget(background="w")
        self.preview.setFixedSize(self.PREVIEW)
        self.preview.hideButtons()
        self.preview.setMouseEnabled(False, False)
        self.preview.setMenuEnabled(False)
        font = QtGui.QFont()
        font.setPixelSize(9)
        for side in ("bottom", "left"):
            axis = self.preview.getAxis(side)
            axis.setTickFont(font)
            axis.setPen("k")
            axis.setTextPen("k")
        x_name, x_unit = window.x_quantity(window.plot)
        set_axis_label(self.preview.getAxis("bottom"), x_name, x_unit)
        left = window.plot.getAxis("left")
        set_axis_label(self.preview.getAxis("left"), left.labelText or "", left.labelUnits or "")
        self._items = [self.preview.plot(x, y, connect="finite") for _, x, y, _ in self.curves]

        box = QtWidgets.QGroupBox("Extract line...")
        self.radio_one = QtWidgets.QRadioButton("One Line")
        self.radio_all = QtWidgets.QRadioButton("All Lines")
        self.radio_all.setToolTip("Every line of the graph, each in its own new window")
        self.combo_line = QtWidgets.QComboBox()
        for k, (label, *_rest) in enumerate(self.curves):
            self.combo_line.addItem(_swatch_icon(self.pens[k].color()), f"Line {k}: {label}")
        self.combo_line.setToolTip("The line to extract (Line 0 is the first one drawn)")
        colour = self.pens[0].color()
        self.btn_colour = ColourButton((colour.red(), colour.green(), colour.blue()), "Colour of the extracted line")
        self.btn_colour.setToolTip("Colour of the extracted line (click to change it)")
        grid = QtWidgets.QGridLayout(box)
        grid.addWidget(self.radio_one, 0, 0)
        grid.addWidget(self.combo_line, 0, 1)
        grid.addWidget(self.btn_colour, 0, 2)
        grid.addWidget(self.radio_all, 1, 0)
        grid.setColumnStretch(1, 1)
        self.btn_extract = QtWidgets.QPushButton("Extract")
        self.btn_extract.setDefault(True)
        self.btn_extract.setToolTip("Open the line(s) in new windows; this window stays open for more")
        self.btn_exit = QtWidgets.QPushButton("Exit")
        buttons = QtWidgets.QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.btn_extract)
        buttons.addWidget(self.btn_exit)
        right = QtWidgets.QVBoxLayout()
        right.addWidget(box)
        right.addStretch(1)
        right.addLayout(buttons)
        layout = QtWidgets.QHBoxLayout(self)
        layout.addWidget(self.preview)
        layout.addLayout(right, 1)

        self.radio_one.setChecked(True)
        self.radio_one.toggled.connect(self._update)
        self.combo_line.currentIndexChanged.connect(self._line_changed)
        self.btn_colour.colour_changed.connect(lambda _colour: self._update())
        self.btn_extract.clicked.connect(self.extract)
        self.btn_exit.clicked.connect(self.reject)
        self._update()

    def _line_changed(self, index: int) -> None:
        if index < 0:  # no line chosen (empty list): keep the first one
            self.combo_line.setCurrentIndex(0)
            return
        colour = self.pens[index].color()
        self.btn_colour.set_colour((colour.red(), colour.green(), colour.blue()))
        self._update()

    def _update(self, *_args) -> None:
        one = self.radio_one.isChecked()
        self.combo_line.setEnabled(one)
        self.btn_colour.setEnabled(one)
        chosen = max(self.combo_line.currentIndex(), 0)
        highlight = self.lines()[0][1] if one else None
        if highlight is not None:
            highlight.setWidthF(max(2.0, highlight.widthF()))
        for k, item in enumerate(self._items):
            if not one:
                item.setPen(self.pens[k])
            elif k == chosen:
                item.setPen(highlight)
            else:
                item.setPen(self.OTHER_PEN)
        if one:  # the chosen line on top of the others
            for k, item in enumerate(self._items):
                item.setZValue(1 if k == chosen else 0)

    def lines(self) -> list[tuple[int, QtGui.QPen]]:
        """[(curve index, pen)] to extract: the chosen line in the swatch colour, or every line."""
        if self.radio_all.isChecked():
            return [(k, QtGui.QPen(pen)) for k, pen in enumerate(self.pens)]
        index = max(self.combo_line.currentIndex(), 0)
        pen = QtGui.QPen(self.pens[index])
        pen.setColor(QtGui.QColor(*self.btn_colour.colour))
        return [(index, pen)]

    def extract(self) -> None:
        self._extract(self.lines())


# ------------------------------------------------------- graph align, find peaks
GRAPH_ALIGN_HELP = """
<h3>Graph align</h3>
<p><b>What it does</b><br>
Shifts the curves of the graph along X so that each lies best on a reference curve: the shift that makes the mean
squared difference between the two over their overlap smallest.  The aligned curves open in a new window; the graph
itself is not changed.</p>
<p><b>How to use it</b></p>
<ol>
<li><i>Reference</i>: the curve the others are laid onto — the one with the widest X range is proposed, so that the
others overlap it.</li>
<li><i>Minimum overlap</i>: the part of the shorter curve that must overlap the reference at every shift tried; a
small overlap can match by chance, so raise it if a curve jumps far away.</li>
<li><i>Ignore offsets in Y</i>: the curves are matched by their shapes only — a constant difference in Y (a drift of
the setpoint, of the offset) does not count.</li>
<li>Watch the preview and the shifts in the table, then <i>Create window</i>.  <i>Copy shifts</i> copies the
table.</li>
</ol>
<p><b>Good for</b><br>
Repeated sweeps or profiles that slipped along X: line profiles across one feature from images that drifted, force
or Δf(Z) curves whose Z origin moved, spectra whose bias offset changed — before averaging them.</p>
"""

FIND_PEAKS_HELP = """
<h3>Find peaks</h3>
<p><b>What it does</b><br>
Finds the peaks (or dips) of a curve that stand out most and measures each one: its position, height, area, width
(full width at half its height) and prominence, listed in a table and marked on the graph.</p>
<p><b>How to use it</b></p>
<ol>
<li>Choose the <i>Curve</i> (when the graph has several), <i>Peaks</i> or <i>Dips</i>, and the <i>Number of
peaks</i>: the most prominent ones are kept.</li>
<li><i>Background</i>: <i>Zero</i> measures the peaks from y = 0 (e.g. a dI/dV spectrum that goes to zero in a gap);
<i>Straight line between the feet</i> from the line through the lowest points on either side of each peak (a peak on
a sloping or raised background).</li>
<li><i>Order</i>: the table by prominence (the most prominent first) or along X.  <i>Copy table</i> copies it.</li>
</ol>
<p><b>Good for</b><br>
Quick positions and sizes of the peaks of spectra (coherence peaks, resonances, phonon or Kondo features), of profiles
(atomic rows, a period) and of histograms (the levels of terraces).  For fits of peak shapes, baselines and
integrals use Advanced process ▸ Peaks/dips and baseline.</p>
"""


def _curves_of(window, plot) -> list[tuple[str, np.ndarray, np.ndarray, str]]:
    """The curves drawn in ``plot`` of ``window`` (a window of curves: without the average shown)."""
    try:
        curves = window.plotted_curves(plot, with_average=False)
    except TypeError:  # (other windows: their graphs have no average)
        curves = window.plotted_curves(plot)
    return [curve for curve in curves if np.isfinite(curve[1]).sum() >= 2]


def _preview_plot() -> pg.PlotWidget:
    plot = pg.PlotWidget(background="w")
    style_plot(plot)
    plot.setMinimumSize(420, 300)
    return plot


def _column_unit(values, unit: str) -> tuple[float, str]:
    """(factor, prefixed unit) for a column of numbers in ``unit`` (by its largest value)."""
    finite = [abs(v) for v in values if math.isfinite(v) and v != 0]
    return prefixed_unit(max(finite), unit) if finite else (1.0, unit)


class GraphAlignDialog(QtWidgets.QDialog):
    """Graph align: the curves of a graph shifted along X onto a reference curve (the widest proposed), each by the
    shift that makes their mean squared difference over the overlap smallest (:func:`.graphs.align_curves`; *Minimum
    overlap* of the shorter curve, *Ignore offsets in Y*: the variance of the difference instead).  The preview shows
    the curves aligned, the table their shifts; *Create window* opens them in a new window (:meth:`dataset`), *Copy
    shifts* copies the table; *Help*: :data:`GRAPH_ALIGN_HELP`."""

    def __init__(self, window, plot, parent=None, store: QtCore.QSettings | None = None):
        curves = _curves_of(window, plot)
        if len(curves) < 2:
            raise ValueError("Graph align needs at least two curves plotted (tick the channels).")
        self.unit = _one_unit(curves, "Graph align")
        super().__init__(parent)
        self.setWindowTitle("Graph align")
        self.window, self.source_plot, self.curves, self.store = window, plot, curves, store
        self.x_quantity = window.x_quantity(plot)
        self.pens = curve_pens(plot, len(curves))
        self.alignment = None
        widest = widest_curve([(x, y) for _name, x, y, _unit in curves])
        self.combo_reference = QtWidgets.QComboBox()
        for k, (name, *_rest) in enumerate(curves):
            self.combo_reference.addItem(_swatch_icon(self.pens[k].color()),
                                         f"{name} (widest)" if k == widest else name)
        self.combo_reference.setCurrentIndex(widest)
        self.combo_reference.setToolTip("The curve the others are laid onto (the one with the widest X range is "
                                        "proposed)")
        self.combo_reference.setSizeAdjustPolicy(
            QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo_reference.setMinimumContentsLength(24)
        self.spin_overlap = QtWidgets.QSpinBox()
        self.spin_overlap.setRange(5, 100)
        self.spin_overlap.setSuffix(" %")
        self.spin_overlap.setValue(store.value("graph_align/overlap", 30, type=int) if store else 30)
        self.spin_overlap.setToolTip("The part of the shorter curve that must overlap the reference at every shift "
                                     "tried (a small overlap can match by chance)")
        self.chk_offsets = QtWidgets.QCheckBox("Ignore offsets in Y (match the shapes only)")
        self.chk_offsets.setChecked(store.value("graph_align/offsets", False, type=bool) if store else False)
        self.chk_offsets.setToolTip("A constant difference in Y between a curve and the reference does not count: "
                                    "the variance of their difference is made smallest")
        self.label_error = QtWidgets.QLabel()
        self.label_error.setWordWrap(True)
        self.label_error.setStyleSheet("color: #b00020;")
        self.table = QtWidgets.QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Curve", "Shift", "Overlap"])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.plot = _preview_plot()
        set_axis_label(self.plot.getAxis("bottom"), *self.x_quantity)
        set_axis_label(self.plot.getAxis("left"), plot.getAxis("left").labelText or "", self.unit)
        self._items = [self.plot.plot(pen=self.pens[k], connect="finite") for k in range(len(curves))]
        self.btn_copy = QtWidgets.QPushButton("Copy shifts")
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel
                                             | QtWidgets.QDialogButtonBox.StandardButton.Help)
        self.btn_ok = buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
        self.btn_ok.setText("Create window")
        self.btn_ok.setToolTip("Open the aligned curves in a new window (this graph is not changed)")
        buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Help).setToolTip(HELP_TIP)
        form = QtWidgets.QFormLayout()
        form.addRow("Reference:", self.combo_reference)
        form.addRow("Minimum overlap:", self.spin_overlap)
        form.addRow(self.chk_offsets)
        left = QtWidgets.QVBoxLayout()
        left.addLayout(form)
        left.addWidget(self.label_error)
        left.addWidget(self.table, 1)
        right = QtWidgets.QVBoxLayout()
        right.addWidget(self.plot, 1)
        actions = QtWidgets.QHBoxLayout()
        actions.addWidget(self.btn_copy)
        actions.addStretch(1)
        actions.addWidget(buttons)
        right.addLayout(actions)
        layout = QtWidgets.QHBoxLayout(self)
        layout.addLayout(left)
        layout.addLayout(right, 1)
        self.combo_reference.currentIndexChanged.connect(self.compute)
        self.spin_overlap.valueChanged.connect(self.compute)
        self.chk_offsets.toggled.connect(self.compute)
        self.btn_copy.clicked.connect(self.copy)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.helpRequested.connect(lambda: show_tool_help(self, "Graph align", GRAPH_ALIGN_HELP))
        self.resize(960, 460)
        self.compute()

    def compute(self, *_args) -> Alignment | None:
        try:
            self.alignment = align_curves([(x, y) for _name, x, y, _unit in self.curves],
                                          self.combo_reference.currentIndex(), self.spin_overlap.value() / 100,
                                          self.chk_offsets.isChecked())
        except ValueError as exc:
            self.alignment = None
            self.label_error.setText(str(exc))
            self.label_error.show()
        else:
            self.label_error.hide()
        shifts = [s.shift for s in self.alignment.shifts] if self.alignment else [0.0] * len(self.curves)
        for item, (_name, x, y, _unit), shift in zip(self._items, self.curves, shifts):
            item.setData(x + shift, y)
        factor, shown = _column_unit(shifts, self.x_quantity[1])
        self.table.setHorizontalHeaderItem(1, QtWidgets.QTableWidgetItem(f"Shift ({shown})" if shown else "Shift"))
        self.table.setRowCount(len(self.curves) if self.alignment else 0)
        if self.alignment:
            for k, ((name, *_rest), s) in enumerate(zip(self.curves, self.alignment.shifts)):
                reference = k == self.alignment.reference
                for j, text in enumerate((name, "reference" if reference else f"{s.shift / factor:.5g}",
                                          "" if reference else f"{100 * s.overlap:.0f} %")):
                    self.table.setItem(k, j, QtWidgets.QTableWidgetItem(text))
            self.table.resizeColumnsToContents()
        self.btn_ok.setEnabled(self.alignment is not None)
        self.btn_copy.setEnabled(self.alignment is not None)
        return self.alignment

    def text(self) -> str:
        """The shifts, tab-separated (Copy shifts), in SI units."""
        if self.alignment is None:
            return ""
        unit = self.x_quantity[1]
        reference = self.curves[self.alignment.reference][0]
        lines = [f"Graph align of\t{self.window.dataset.name}", f"Reference\t{reference}",
                 f"Curve\tShift ({unit})\tOverlap (%)\tRMS difference ({self.unit})"]
        for (name, *_rest), s in zip(self.curves, self.alignment.shifts):
            lines.append(f"{name}\t{s.shift:.8g}\t{100 * s.overlap:.1f}\t{s.rms:.6g}")
        return "\n".join(lines) + "\n"

    def copy(self) -> str:
        text = self.text()
        clipboard.copy_text(text)
        return text

    def done(self, result: int) -> None:
        if result == QtWidgets.QDialog.DialogCode.Accepted and self.store is not None:
            self.store.setValue("graph_align/overlap", self.spin_overlap.value())
            self.store.setValue("graph_align/offsets", self.chk_offsets.isChecked())
        super().done(result)

    def dataset(self) -> SpectrumData:
        """The aligned curves as a new dataset ("… (aligned)"), each with its own X (its X + its shift)."""
        if self.alignment is None:
            raise ValueError("The curves could not be aligned")
        window = self.window
        dataset = window.dataset
        x_name, x_unit = self.x_quantity
        reference = self.curves[self.alignment.reference][0]
        own_places = self.source_plot is getattr(window, "plot", None)
        channels = []
        for k, ((name, x, y, unit), s) in enumerate(zip(self.curves, self.alignment.shifts)):
            channels.append(Channel(name=name, unit=unit, data=np.array(y, dtype=float),
                                    x=np.array(x, dtype=float) + s.shift,
                                    meta={"Signal": _DIRECTION.sub("", name), "Aligned on": reference,
                                          "Shift": format_quantity(s.shift, x_unit, 6)},
                                    position=curve_position(window, k) if own_places else None))
        info = {"Aligned from": dataset.name, "Reference": reference,
                "Shifts": "; ".join(f"{name}: {format_quantity(s.shift, x_unit, 5)}"
                                    for (name, *_rest), s in zip(self.curves, self.alignment.shifts)),
                "Minimum overlap": f"{self.spin_overlap.value()} %",
                "Offsets in Y": "ignored" if self.chk_offsets.isChecked() else "counted"}
        return SpectrumData(name=f"{dataset.name} (aligned)", source_path=dataset.source_path,
                            source_format="Graph align", channels=channels,
                            x=Axis(name=x_name, unit=x_unit, values=channels[0].x.copy()), info=info,
                            **places_of(window))


class FindPeaksDialog(QtWidgets.QDialog):
    """Find peaks: the most prominent peaks (or dips) of a curve of the graph (:func:`.graphs.graph_peaks`): position,
    height, area, width (FWHM) and prominence over a background of zero or the straight line between the feet of each
    peak, in the order chosen; marked and numbered on the preview (the background under each peak dashed).  *Copy
    table* copies the table; *Help*: :data:`FIND_PEAKS_HELP`.  The settings are remembered."""

    MARK = (215, 30, 30)

    def __init__(self, window, plot, parent=None, store: QtCore.QSettings | None = None):
        curves = _curves_of(window, plot)
        if not curves:
            raise ValueError("The graph shows no curve")
        super().__init__(parent)
        self.setWindowTitle("Find peaks")
        self.window, self.curves, self.store = window, curves, store
        self.x_quantity = window.x_quantity(plot)
        self.pens = curve_pens(plot, len(curves))
        self.peaks: list[GraphPeak] = []
        get = (lambda key, default, kind: store.value(f"find_peaks/{key}", default, type=kind)) if store else \
            (lambda key, default, kind: default)
        self.combo_curve = QtWidgets.QComboBox()
        for k, (name, *_rest) in enumerate(curves):
            self.combo_curve.addItem(_swatch_icon(self.pens[k].color()), name)
        self.combo_curve.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo_curve.setMinimumContentsLength(24)
        self.combo_kind = QtWidgets.QComboBox()
        self.combo_kind.addItem("Peaks (maxima)", "peaks")
        self.combo_kind.addItem("Dips (minima)", "dips")
        self.combo_kind.addItem("Level crossings", "crossings")  # (the iso-points of a curve: user's wish)
        kind = get("kind", "dips" if get("dips", False, bool) else "peaks", str)
        self.combo_kind.setCurrentIndex(max(0, self.combo_kind.findData(kind)))
        self.combo_kind.setToolTip("Peaks or dips, or where the curve crosses a level (rising or falling)")
        self.edit_level = QtWidgets.QLineEdit()
        self.edit_level.setToolTip("The level crossed (in the unit shown beside; empty: the middle of the curve's "
                                   "range)")
        self.edit_level.setPlaceholderText("middle of the range")
        self.label_level = QtWidgets.QLabel("Level:")
        self.crossings: list[tuple[float, int, float]] = []
        self.spin_count = QtWidgets.QSpinBox()
        self.spin_count.setRange(1, 500)
        self.spin_count.setValue(get("count", 5, int))
        self.spin_count.setToolTip("How many peaks are kept: the most prominent ones")
        self.combo_order = QtWidgets.QComboBox()
        for key, text in PEAK_ORDERS.items():
            self.combo_order.addItem(text, key)
        self.combo_order.setCurrentIndex(max(0, self.combo_order.findData(get("order", "prominence", str))))
        self.combo_background = QtWidgets.QComboBox()
        for key, text in PEAK_BACKGROUNDS.items():
            self.combo_background.addItem(text, key)
        self.combo_background.setCurrentIndex(max(0, self.combo_background.findData(get("background", "zero", str))))
        self.combo_background.setToolTip("What the height and the area are measured from: y = 0, or the straight "
                                         "line through the lowest points on either side of each peak (its feet)")
        self.label_found = QtWidgets.QLabel()
        self.label_found.setWordWrap(True)
        self.table = QtWidgets.QTableWidget(0, 6)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setMinimumWidth(560)
        self.plot = _preview_plot()
        set_axis_label(self.plot.getAxis("bottom"), *self.x_quantity)
        self.y_name = plot.getAxis("left").labelText or "Signal"
        self.curve_item = self.plot.plot(connect="finite")
        self.marks = pg.ScatterPlotItem(size=11, symbol="t", pen=pg.mkPen(self.MARK), brush=pg.mkBrush(*self.MARK))
        self.plot.addItem(self.marks)
        self._extras: list = []  # the numbers and the backgrounds drawn
        self.btn_copy = QtWidgets.QPushButton("Copy table")
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close
                                             | QtWidgets.QDialogButtonBox.StandardButton.Help)
        buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Help).setToolTip(HELP_TIP)
        form = QtWidgets.QFormLayout()
        if len(curves) > 1:
            form.addRow("Curve:", self.combo_curve)
        form.addRow("Look for:", self.combo_kind)
        form.addRow(self.label_level, self.edit_level)
        form.addRow("Number of peaks:", self.spin_count)
        form.addRow("Background:", self.combo_background)
        form.addRow("Order:", self.combo_order)
        self.form = form
        left = QtWidgets.QVBoxLayout()
        left.addLayout(form)
        left.addWidget(self.label_found)
        left.addWidget(self.table, 1)
        right = QtWidgets.QVBoxLayout()
        right.addWidget(self.plot, 1)
        actions = QtWidgets.QHBoxLayout()
        actions.addWidget(self.btn_copy)
        actions.addStretch(1)
        actions.addWidget(buttons)
        right.addLayout(actions)
        layout = QtWidgets.QHBoxLayout(self)
        layout.addLayout(left)
        layout.addLayout(right, 1)
        for combo in (self.combo_curve, self.combo_kind, self.combo_order, self.combo_background):
            combo.currentIndexChanged.connect(self.compute)
        self.spin_count.valueChanged.connect(self.compute)
        self.edit_level.editingFinished.connect(self.compute)
        self.btn_copy.clicked.connect(self.copy)
        buttons.rejected.connect(self.reject)
        buttons.helpRequested.connect(lambda: show_tool_help(self, "Find peaks", FIND_PEAKS_HELP))
        self.resize(1080, 480)
        self.compute()

    def curve(self) -> tuple[str, np.ndarray, np.ndarray, str]:
        return self.curves[max(self.combo_curve.currentIndex(), 0)]

    def dips(self) -> bool:
        return self.combo_kind.currentData() == "dips"

    def is_crossings(self) -> bool:
        return self.combo_kind.currentData() == "crossings"

    def _level_factor(self, y: np.ndarray, unit: str) -> tuple[float, str]:
        finite = np.abs(y[np.isfinite(y)])
        return prefixed_unit(float(finite.max()) if finite.size else 1.0, unit) if unit else (1.0, "")

    def level(self) -> float:
        """The level of the crossings (SI): as typed (in the unit shown), else the middle of the curve's range."""
        _name, _x, y, unit = self.curve()
        factor, _shown = self._level_factor(y, unit)
        try:
            return float(self.edit_level.text().replace(",", ".")) * factor
        except ValueError:
            finite = y[np.isfinite(y)]
            return 0.5 * float(finite.min() + finite.max()) if finite.size else 0.0

    def compute(self, *_args) -> list[GraphPeak]:
        k = max(self.combo_curve.currentIndex(), 0)
        _name, x, y, unit = self.curves[k]
        set_axis_label(self.plot.getAxis("left"), self.y_name, unit)
        self.curve_item.setData(x, y)
        self.curve_item.setPen(self.pens[k])
        crossings = self.is_crossings()
        for widget in (self.spin_count, self.combo_background, self.combo_order):
            self.form.setRowVisible(widget, not crossings)
        self.form.setRowVisible(self.edit_level, crossings)
        if crossings:
            self.compute_crossings(x, y, unit)
            return self.peaks
        self.peaks = graph_peaks(x, y, self.spin_count.value(), self.combo_order.currentData(),
                                 self.combo_background.currentData(), self.dips())
        for item in self._extras:
            self.plot.removeItem(item)
        self._extras = []
        self.marks.setSymbol("t1" if self.dips() else "t")
        self.marks.setData([p.position for p in self.peaks], [p.value for p in self.peaks])
        for number, peak in enumerate(self.peaks, start=1):
            label = pg.TextItem(str(number), color=self.MARK, anchor=(0.5, -0.3) if self.dips() else (0.5, 1.3))
            label.setPos(peak.position, peak.value)
            self.plot.addItem(label)
            self._extras.append(label)
            if peak.background == "feet":
                line = self.plot.plot(list(peak.feet), list(peak.foot_values),
                                      pen=pg.mkPen((120, 120, 120), width=1, style=QtCore.Qt.PenStyle.DashLine))
                self._extras.append(line)
        finite = y[np.isfinite(y)]
        if finite.size:  # room above the peaks (below the dips) for their numbers
            low, high = float(finite.min()), float(finite.max())
            room = 0.12 * ((high - low) or abs(high) or 1.0)
            self.plot.setYRange(low - (room if self.dips() else 0.0), high + (0.0 if self.dips() else room),
                                padding=0.02)
        what = "dips" if self.dips() else "peaks"
        self.label_found.setText(f"{len(self.peaks)} {what} found" if self.peaks else
                                 f"No {what[:-1]} found on this curve")
        self._fill_table(unit)
        self.btn_copy.setEnabled(bool(self.peaks))
        return self.peaks

    def compute_crossings(self, x: np.ndarray, y: np.ndarray, unit: str) -> list[tuple[float, int, float]]:
        """Level crossings: where the curve crosses the level (:func:`.contours.level_crossings`), marked on the preview
        (the level dashed), listed with their direction and slope."""
        from ..processing.contours import level_crossings

        _factor, shown = self._level_factor(y, unit)
        self.label_level.setText(f"Level ({shown}):" if shown else "Level:")
        level = self.level()
        self.crossings = level_crossings(x, y, level)
        self.peaks = []
        for item in self._extras:
            self.plot.removeItem(item)
        self._extras = []
        self.marks.setSymbol("o")
        self.marks.setData([c[0] for c in self.crossings], [level] * len(self.crossings))
        line = pg.InfiniteLine(pos=level, angle=0, pen=pg.mkPen((120, 120, 120), width=1,
                                                               style=QtCore.Qt.PenStyle.DashLine))
        self.plot.addItem(line)
        self._extras.append(line)
        for number, (position, _direction, _slope) in enumerate(self.crossings, start=1):
            label = pg.TextItem(str(number), color=self.MARK, anchor=(0.5, 1.3))
            label.setPos(position, level)
            self.plot.addItem(label)
            self._extras.append(label)
        rising = sum(1 for c in self.crossings if c[1] > 0)
        level_text = format_quantity(level, unit, 5) if unit else f"{level:.5g}"
        self.label_found.setText(f"{len(self.crossings)} crossings of {level_text} ({rising} rising, "
                                 f"{len(self.crossings) - rising} falling)" if self.crossings else
                                 f"The curve does not cross {level_text}")
        fx, sx = _column_unit([c[0] for c in self.crossings], self.x_quantity[1])
        slope_unit = "/".join(u for u in (unit, self.x_quantity[1]) if u) if unit else ""
        fs, ss = _column_unit([c[2] for c in self.crossings if math.isfinite(c[2])], slope_unit)
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["#", f"Position ({sx})" if sx else "Position", "Direction",
                                              f"Slope ({ss})" if ss else "Slope"])
        self.table.setRowCount(len(self.crossings))
        for row, (position, direction, slope) in enumerate(self.crossings):
            values = [str(row + 1), f"{position / fx:.6g}", "rising" if direction > 0 else "falling",
                      f"{slope / fs:.5g}" if math.isfinite(slope) else "—"]
            for column, text in enumerate(values):
                item = QtWidgets.QTableWidgetItem(text)
                item.setTextAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(row, column, item)
        self.table.resizeColumnsToContents()
        self.btn_copy.setEnabled(bool(self.crossings))
        return self.crossings

    def _fill_table(self, unit: str) -> None:
        self.table.setColumnCount(6)
        peaks = self.peaks
        fx, sx = _column_unit([p.position for p in peaks] + [p.width for p in peaks], self.x_quantity[1])
        fy, sy = _column_unit([p.height for p in peaks] + [p.prominence for p in peaks], unit)
        fa, sa = _column_unit([p.area / fx for p in peaks], unit)  # (X in the position's unit, Y prefixed apart)
        area_unit = "·".join(u for u in (sa, sx) if u)
        heading = "Depth" if self.dips() else "Height"
        self.table.setHorizontalHeaderLabels(["#", f"Position ({sx})" if sx else "Position",
                                              f"{heading} ({sy})" if sy else heading,
                                              f"Area ({area_unit})" if area_unit else "Area",
                                              f"Width, FWHM ({sx})" if sx else "Width, FWHM",
                                              f"Prominence ({sy})" if sy else "Prominence"])
        self.table.setRowCount(len(peaks))
        for row, peak in enumerate(peaks):
            values = [str(row + 1), f"{peak.position / fx:.6g}", f"{peak.height / fy:.5g}",
                      f"{peak.area / (fx * fa):.5g}", f"{peak.width / fx:.4g}" if math.isfinite(peak.width) else "—",
                      f"{peak.prominence / fy:.5g}"]
            for column, text in enumerate(values):
                item = QtWidgets.QTableWidgetItem(text)
                item.setTextAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(row, column, item)
        self.table.resizeColumnsToContents()

    def text(self) -> str:
        """The table, tab-separated (Copy table), in SI units."""
        name, _x, _y, unit = self.curve()
        x_unit = self.x_quantity[1]
        if self.is_crossings():
            slope_unit = "/".join(u for u in (unit, x_unit) if u)
            lines = [f"Level crossings of\t{self.window.dataset.name}: {name}", f"Level ({unit})\t{self.level():.8g}",
                     f"#\tPosition ({x_unit})\tDirection\tSlope ({slope_unit})"]
            for number, (position, direction, slope) in enumerate(self.crossings, start=1):
                lines.append(f"{number}\t{position:.8g}\t{'rising' if direction > 0 else 'falling'}\t{slope:.6g}")
            return "\n".join(lines) + "\n"
        area_unit = "·".join(u for u in (unit, x_unit) if u)
        heading = "Depth" if self.dips() else "Height"
        lines = [f"Find peaks of\t{self.window.dataset.name}: {name}",
                 f"Look for\t{self.combo_kind.currentText()}", f"Background\t{self.combo_background.currentText()}",
                 f"#\tPosition ({x_unit})\t{heading} ({unit})\tArea ({area_unit})\tWidth, FWHM ({x_unit})\t"
                 f"Prominence ({unit})\tValue ({unit})"]
        for number, p in enumerate(self.peaks, start=1):
            lines.append(f"{number}\t{p.position:.8g}\t{p.height:.6g}\t{p.area:.6g}\t{p.width:.6g}\t"
                         f"{p.prominence:.6g}\t{p.value:.6g}")
        return "\n".join(lines) + "\n"

    def copy(self) -> str:
        text = self.text()
        clipboard.copy_text(text)
        return text

    def done(self, result: int) -> None:
        if self.store is not None:
            for key, value in (("count", self.spin_count.value()), ("order", self.combo_order.currentData()),
                               ("background", self.combo_background.currentData()), ("dips", self.dips()),
                               ("kind", self.combo_kind.currentData())):
                self.store.setValue(f"find_peaks/{key}", value)
        super().done(result)


# ------------------------------------------------------------------- statistics
STATISTICS_HELP = """
<h3>Statistics</h3>
<p><b>What it does</b><br>
The statistical quantities of a curve — of its values (minimum, maximum, mean, median, Ra, Rq, skewness, kurtosis) and
of the curve as a function (its lengths, variation, areas, mean and RMS value) — over the whole curve or a range of X;
and its statistical functions: the height and slope distributions with their cumulative forms, the autocorrelation
(ACF), the height–height correlation (HHCF) and the power spectral density (PSDF).</p>
<p><b>How to use it</b></p>
<ol>
<li><i>Quantities</i>: choose the curve; drag the shaded band on the graph (or type <i>From</i> / <i>To</i>) to take a
range of X, <i>Whole curve</i> to take all of it.  <i>Copy</i> copies the numbers.</li>
<li><i>Functions</i>: choose the function.  The curve is first resampled on evenly spaced points (<i>Oversampling</i> ×
as many as it has); <i>Intervals</i> sets the histogram's (0: automatic), <i>Window</i> the PSDF's.  <i>Create
window</i> opens the function as a curve.</li>
</ol>
<p><b>Good for</b><br>
The roughness of a profile (Ra, Rq, skewness, kurtosis), the mean or the integral of a spectrum over a bias range, the
correlation length and period of a profile (ACF, HHCF), its dominant wavelengths (PSDF).</p>
"""


def _power_unit(x_unit: str, y_unit: str, powers: tuple[int, int]) -> str:
    """The unit x_unit^a · y_unit^b for ``powers`` (a, b), e.g. (−1, 1) → "nA/V", (1, 2) → "A²·V"."""
    exponents = {1: "", 2: "²", 3: "³"}

    def part(unit: str, power: int) -> str:
        return unit + exponents.get(abs(power), f"^{abs(power)}")

    pairs = ((y_unit, powers[1]), (x_unit, powers[0]))
    up = [part(u, p) for u, p in pairs if p > 0 and u]
    down = [part(u, p) for u, p in pairs if p < 0 and u]
    top = "·".join(up)
    bottom = "·".join(down)
    if not bottom:
        return top
    return f"{top or '1'}/{bottom if len(down) == 1 else '(' + bottom + ')'}"


class StatisticsDialog(QtWidgets.QDialog):
    """Statistics of a curve of the graph (:func:`.graphs.curve_statistics`, :func:`.graphs.statistical_function`):
    the *Quantities* tab — its values and integrals over a range of X (the band dragged on the graph, or typed); the
    *Functions* tab — a statistical function of it (distributions, ACF, HHCF, PSDF), *Create window* opening it as a
    curve.  *Help*: :data:`STATISTICS_HELP`; the settings are remembered."""

    open_dataset = QtCore.Signal(object, dict)

    VALUES = (("minimum", "Minimum", "y"), ("maximum", "Maximum", "y"), ("mean", "Mean", "y"),
              ("median", "Median", "y"), ("ra", "Ra (mean deviation)", "y"), ("rq", "Rq (RMS deviation)", "y"),
              ("skewness", "Skewness", ""), ("kurtosis", "Excess kurtosis", ""))
    INTEGRALS = (("projected", "Projected length", "x"), ("developed", "Developed length", "x"),
                 ("variation", "Variation", "y"), ("area", "Area under the curve", "xy"),
                 ("positive", "Positive area", "xy"), ("negative", "Negative area", "xy"),
                 ("integral_mean", "Mean value (integral)", "y"), ("integral_rms", "RMS value (integral)", "y"))

    def __init__(self, window, plot, parent=None, store: QtCore.QSettings | None = None):
        curves = _curves_of(window, plot)
        if not curves:
            raise ValueError("The graph shows no curve")
        super().__init__(parent)
        self.setWindowTitle("Statistics")
        self.window, self.curves, self.store = window, curves, store
        self.x_quantity = window.x_quantity(plot)
        self.y_name = plot.getAxis("left").labelText or "Signal"
        self.pens = curve_pens(plot, len(curves))
        self.function = None
        get = (lambda key, default, kind: store.value(f"statistics/{key}", default, type=kind)) if store else \
            (lambda key, default, kind: default)
        self.combo_curve = QtWidgets.QComboBox()
        for k, (name, *_rest) in enumerate(curves):
            self.combo_curve.addItem(_swatch_icon(self.pens[k].color()), name)
        self.combo_curve.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo_curve.setMinimumContentsLength(24)
        # ---- Quantities: the range, the numbers, the curve with its band
        self.edit_from, self.edit_to = QtWidgets.QLineEdit(), QtWidgets.QLineEdit()
        for edit, tip in ((self.edit_from, "The range starts at this X (empty: at the first point)"),
                          (self.edit_to, "The range ends at this X (empty: at the last point)")):
            edit.setToolTip(tip)
            edit.setMaximumWidth(110)
        self.btn_whole = QtWidgets.QPushButton("Whole curve")
        self.btn_whole.setToolTip("The range: the whole curve")
        range_row = QtWidgets.QHBoxLayout()
        unit = f" ({self.x_quantity[1]})" if self.x_quantity[1] else ""
        range_row.addWidget(QtWidgets.QLabel(f"From{unit}:"))
        range_row.addWidget(self.edit_from)
        range_row.addWidget(QtWidgets.QLabel("To:"))
        range_row.addWidget(self.edit_to)
        range_row.addWidget(self.btn_whole)
        range_row.addStretch(1)
        self.fields: dict[str, QtWidgets.QLineEdit] = {}
        results = QtWidgets.QHBoxLayout()
        for title, rows in (("Values", (("points", "Number of points", ""), *self.VALUES)), ("Integrals", self.INTEGRALS)):
            box = QtWidgets.QGroupBox(title)
            form = QtWidgets.QFormLayout(box)
            for key, text, _kind in rows:
                field = QtWidgets.QLineEdit()
                field.setReadOnly(True)
                field.setMinimumWidth(120)
                form.addRow(f"{text}:", field)
                self.fields[key] = field
            results.addWidget(box)
        self.fields["developed"].setToolTip("Σ √(Δx² + Δy²): only when X and Y have the same unit")
        self.btn_copy = QtWidgets.QPushButton("Copy")
        self.btn_copy.setToolTip("Copy the quantities (SI units, tab-separated)")
        quantities_left = QtWidgets.QVBoxLayout()
        quantities_left.addLayout(range_row)
        quantities_left.addLayout(results)
        copy_row = QtWidgets.QHBoxLayout()
        copy_row.addWidget(self.btn_copy)
        copy_row.addStretch(1)
        quantities_left.addLayout(copy_row)
        quantities_left.addStretch(1)
        self.curve_plot = _preview_plot()
        set_axis_label(self.curve_plot.getAxis("bottom"), *self.x_quantity)
        self.curve_item = self.curve_plot.plot(connect="finite")
        self.band = pg.LinearRegionItem(brush=pg.mkBrush(70, 130, 220, 40), pen=pg.mkPen((70, 130, 220), width=1.5))
        self.band.setZValue(-10)
        self.curve_plot.addItem(self.band, ignoreBounds=True)
        quantities = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(quantities)
        row.addLayout(quantities_left)
        row.addWidget(self.curve_plot, 1)
        # ---- Functions
        self.combo_function = QtWidgets.QComboBox()
        for key, text in STATISTICAL_FUNCTIONS.items():
            self.combo_function.addItem(text, key)
        self.combo_function.setCurrentIndex(max(0, self.combo_function.findData(get("function", "height", str))))
        self.spin_oversample = QtWidgets.QDoubleSpinBox()
        self.spin_oversample.setRange(1.0, 16.0)
        self.spin_oversample.setDecimals(1)
        self.spin_oversample.setSingleStep(1.0)
        self.spin_oversample.setValue(get("oversample", 4.0, float))
        self.spin_oversample.setToolTip("The curve is resampled on evenly spaced points: this many × as many as it has "
                                        "(linear interpolation)")
        self.spin_bins = QtWidgets.QSpinBox()
        self.spin_bins.setRange(0, 100000)
        self.spin_bins.setSpecialValueText("automatic")
        self.spin_bins.setValue(get("bins", 0, int))
        self.spin_bins.setToolTip("Intervals of the distributions (automatic: √(points) + 1, at least 10)")
        self.combo_window = QtWidgets.QComboBox()
        for key, text in PSDF_WINDOWS.items():
            self.combo_window.addItem(text, key)
        self.combo_window.setCurrentIndex(max(0, self.combo_window.findData(get("window", "hann", str))))
        self.combo_window.setToolTip("The window the curve is multiplied by before its transform (PSDF): less leakage "
                                     "of strong components into the others")
        self.btn_create = QtWidgets.QPushButton("Create window")
        self.btn_create.setToolTip("Open the function as a curve in a new window")
        function_form = QtWidgets.QFormLayout()
        function_form.addRow("Function:", self.combo_function)
        function_form.addRow("Oversampling:", self.spin_oversample)
        function_form.addRow("Intervals:", self.spin_bins)
        function_form.addRow("Window (PSDF):", self.combo_window)
        self.label_function = QtWidgets.QLabel()
        self.label_function.setWordWrap(True)
        self.label_function.setStyleSheet("color: #555;")
        functions_left = QtWidgets.QVBoxLayout()
        functions_left.addLayout(function_form)
        functions_left.addWidget(self.label_function)
        functions_left.addStretch(1)
        functions_left.addWidget(self.btn_create)
        self.function_plot = _preview_plot()
        self.function_item = self.function_plot.plot(pen=pg.mkPen((20, 140, 40), width=1.6), connect="finite")
        functions = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(functions)
        row.addLayout(functions_left)
        row.addWidget(self.function_plot, 1)
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.addTab(quantities, "Quantities")
        self.tabs.addTab(functions, "Functions")
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close
                                             | QtWidgets.QDialogButtonBox.StandardButton.Help)
        self.btn_help = buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Help)
        self.btn_help.setToolTip(HELP_TIP)
        top = QtWidgets.QFormLayout()
        if len(curves) > 1:
            top.addRow("Curve:", self.combo_curve)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.tabs, 1)
        layout.addWidget(buttons)
        self.combo_curve.currentIndexChanged.connect(self._curve_changed)
        self.band.sigRegionChangeFinished.connect(self._band_moved)
        for edit in (self.edit_from, self.edit_to):
            edit.editingFinished.connect(self._typed)
        self.btn_whole.clicked.connect(self.whole_curve)
        self.btn_copy.clicked.connect(self.copy)
        self.combo_function.currentIndexChanged.connect(self.update_function)
        self.spin_oversample.valueChanged.connect(self.update_function)
        self.spin_bins.valueChanged.connect(self.update_function)
        self.combo_window.currentIndexChanged.connect(self.update_function)
        self.btn_create.clicked.connect(self.create_window)
        buttons.rejected.connect(self.reject)
        self.btn_help.clicked.connect(lambda: show_tool_help(self, "Statistics", STATISTICS_HELP))
        self.resize(1080, 560)
        self._curve_changed()

    def curve(self) -> tuple[str, np.ndarray, np.ndarray, str]:
        return self.curves[max(self.combo_curve.currentIndex(), 0)]

    def _x_span(self) -> tuple[float, float]:
        x = self.curve()[1]
        x = x[np.isfinite(x)]
        return (float(x.min()), float(x.max())) if x.size else (0.0, 1.0)

    def _curve_changed(self, *_args) -> None:
        k = max(self.combo_curve.currentIndex(), 0)
        _name, x, y, unit = self.curves[k]
        self.curve_item.setData(x, y)
        self.curve_item.setPen(self.pens[k])
        set_axis_label(self.curve_plot.getAxis("left"), self.y_name, unit)
        self.whole_curve()
        self.update_function()

    def whole_curve(self) -> None:
        low, high = self._x_span()
        self.band.blockSignals(True)
        self.band.setRegion((low, high))
        self.band.blockSignals(False)
        self.edit_from.clear()
        self.edit_to.clear()
        self.update_quantities()

    def x_range(self) -> tuple[float, float] | None:
        """The range of X (None: the whole curve)."""
        low, high = self._x_span()
        try:
            start = float(self.edit_from.text().replace(",", ".")) if self.edit_from.text().strip() else low
            end = float(self.edit_to.text().replace(",", ".")) if self.edit_to.text().strip() else high
        except ValueError:
            return None
        start, end = sorted((start, end))
        return None if (start, end) == (low, high) else (start, end)

    def _band_moved(self) -> None:
        start, end = sorted(self.band.getRegion())
        low, high = self._x_span()
        whole = start <= low and end >= high
        self.edit_from.setText("" if whole else f"{max(start, low):.6g}")
        self.edit_to.setText("" if whole else f"{min(end, high):.6g}")
        self.update_quantities()

    def _typed(self) -> None:
        span = self.x_range() or self._x_span()
        self.band.blockSignals(True)
        self.band.setRegion(span)
        self.band.blockSignals(False)
        self.update_quantities()

    def statistics(self) -> dict[str, float]:
        _name, x, y, unit = self.curve()
        same = bool(unit) and parse_unit(unit)[1] == parse_unit(self.x_quantity[1])[1]
        return curve_statistics(x, y, self.x_range(), same_units=same)

    def _text(self, value: float, kind: str, unit: str) -> str:
        if not math.isfinite(value):
            return "—"
        x_unit = self.x_quantity[1]
        if kind == "y":
            return format_quantity(value, unit, 6)
        if kind == "x":
            return format_quantity(value, x_unit, 6)
        if kind == "xy":
            return f"{value:.6g} {_power_unit(x_unit, unit, (1, 1)) if unit != x_unit else unit + '²'}".strip()
        return f"{value:.5g}"

    def update_quantities(self) -> dict[str, float]:
        stats = self.statistics()
        unit = self.curve()[3]
        self.fields["points"].setText(str(stats["points"]))
        for key, _text, kind in (*self.VALUES, *self.INTEGRALS):
            self.fields[key].setText(self._text(stats[key], kind, unit))
            self.fields[key].setCursorPosition(0)
        self.btn_copy.setEnabled(stats["points"] > 0)
        return stats

    def text(self) -> str:
        """The quantities, tab-separated, in SI units (Copy)."""
        name, _x, _y, unit = self.curve()
        stats = self.statistics()
        x_unit = self.x_quantity[1]
        span = self.x_range()
        lines = [f"Statistics of\t{self.window.dataset.name}: {name}",
                 "Range\t" + (f"{span[0]:.8g} … {span[1]:.8g} {x_unit}".strip() if span else "whole curve"),
                 f"Number of points\t{stats['points']}"]
        units = {"y": unit, "x": x_unit, "xy": _power_unit(x_unit, unit, (1, 1)) if unit != x_unit else unit + "²",
                 "": ""}
        for key, text, kind in (*self.VALUES, *self.INTEGRALS):
            lines.append(f"{text}\t{stats[key]:.8g}\t{units[kind]}".rstrip())
        return "\n".join(lines) + "\n"

    def copy(self) -> str:
        text = self.text()
        clipboard.copy_text(text)
        return text

    def update_function(self, *_args):
        kind = self.combo_function.currentData()
        self.spin_bins.setEnabled(kind in ("height", "height_cumulative", "slope", "slope_cumulative"))
        self.combo_window.setEnabled(kind == "psdf")
        _name, x, y, unit = self.curve()
        try:
            self.function = statistical_function(x, y, kind, self.spin_oversample.value(), self.spin_bins.value(),
                                                 self.combo_window.currentData())
        except ValueError as exc:
            self.function = None
            self.function_item.setData([], [])
            self.label_function.setText(str(exc))
            self.btn_create.setEnabled(False)
            return None
        f = self.function
        x_unit = self.x_quantity[1]
        self.function_item.setData(f.x, f.y)
        set_axis_label(self.function_plot.getAxis("bottom"), f.x_name, _power_unit(x_unit, unit, f.x_units))
        set_axis_label(self.function_plot.getAxis("left"), f.y_name, _power_unit(x_unit, unit, f.y_units))
        self.label_function.setText(f"{STATISTICAL_FUNCTIONS[kind]} of {len(f.x)} points "
                                    f"(the curve resampled on {self.spin_oversample.value():g} × its points)")
        self.btn_create.setEnabled(True)
        return f

    def function_dataset(self) -> SpectrumData:
        """The function shown, as a dataset (Create window)."""
        f = self.function
        if f is None:
            raise ValueError("No function to show")
        name, _x, _y, unit = self.curve()
        x_unit = self.x_quantity[1]
        title = STATISTICAL_FUNCTIONS[f.kind]
        dataset = self.window.dataset
        return SpectrumData(name=f"{dataset.name} ({title.split(' (')[0].lower()})", source_path=dataset.source_path,
                            source_format="Statistics", x=Axis(name=f.x_name, unit=_power_unit(x_unit, unit, f.x_units),
                                                               values=np.array(f.x, dtype=float)),
                            channels=[Channel(name=f"{f.y_name} of {name}", unit=_power_unit(x_unit, unit, f.y_units),
                                              data=np.array(f.y, dtype=float), meta={"Signal": title})],
                            info={"Statistics of": f"{dataset.name}: {name}", "Function": title,
                                  "Oversampling": f"{self.spin_oversample.value():g}"})

    def create_window(self) -> None:
        try:
            dataset = self.function_dataset()
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, "Statistics", str(exc))
            return
        self.open_dataset.emit(dataset, {"shown": [True]})

    def done(self, result: int) -> None:
        if self.store is not None:
            for key, value in (("function", self.combo_function.currentData()),
                               ("oversample", self.spin_oversample.value()), ("bins", self.spin_bins.value()),
                               ("window", self.combo_window.currentData())):
                self.store.setValue(f"statistics/{key}", value)
        super().done(result)
