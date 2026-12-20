# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Windows that display loaded datasets inside the main workspace.

* :class:`ImageWindow`    - 2D images (channel selector, colour map, colour bar)
* :class:`SpectrumWindow` - curves (choose the channels to plot)
* :class:`GridWindow`     - CITS / grid spectroscopy / movies: a map at the
  selected sweep value plus the spectrum at the clicked point; forward,
  backward or averaged sweeps
* :class:`.line_window.LineWindow` - line spectroscopy: signal(position, sweep)
  map with linecuts and a waterfall plot

Use :func:`create_data_window` to get the right window for a dataset.  New
viewers (e.g. for a new data kind) only need to be added to that function.
Plotting uses pyqtgraph, configured for row-major images in ``app.py``.

Edit ▸ Copy...: each window registers its plots (:meth:`DataWindow.register_plots`);
the copy commands act on the plot clicked last (:meth:`DataWindow.active_plot`),
and :meth:`DataWindow.data_text` gives the numbers of a plot for "Copy Data Matrix".
"""

from __future__ import annotations

import contextlib
import dataclasses
import math
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import Axis, Channel, GridData, ImageData, MovieData, SPMData, SpectrumData
from ..core.databook import ERRORS_META, panel_layout
from ..core.units import format_quantity, parse_quantity, parse_unit, prefixed_unit
from ..processing.grid import (MIRROR_NOTES, crop_grid, mirror_grid, mirrored_step, point_on_image, point_position,
                               recalibrate_grid_frame, redimension_grid, region_corners, region_points, rotate_grid)
from ..processing.lockin import Calibration, find_calibration, mean_spectra, setpoint_check, setpoint_from_curves
from ..processing.spectra import spread_spectra
from ..processing.masks import pack_mask, unpack_mask
from ..processing.profile import ProfileOptions, polyline_profile, profile_points
from ..processing import (CONDUCTANCE_QUANTUM, CONVOLUTION, DERIVATIVE_ADVANCED, NEEDS_CURRENT, NEEDS_POINT,
                          NORMALISATIONS, X_STEPS, tunnelling_resistance, apply_curve_steps, apply_history, average_curves, bias_offset, choose_current_offset,
                          cubic_upsample, current_channel_name,
                          didv_channel_names, curve_step_text, curve_steps_name, curve_steps_x, data_levels, history_key, image_step_name,
                          image_step_text, is_image_step, nanmean, normalise, normalised_name, process_curves,
                          reference_x, robust_levels, steps_from_options)
from . import graph_colours, portable, representation, surface3d
from .scale_bar import ScaleBarItem, ScaleBarSettings, new_scale_bar, paint_scale_bar
from .clipboard import curve_data, drawn_rect, matrix_text, other_items, picture_parts, view_vector
from .lattice import LatticeLayers
from .colour_bar import (COLOUR_BAR_WIDTH, ColourBarStyle, ContrastBar, CurveAxis, EndValuesAxis, end_label_room,
                         round_range, set_axis_label, style_axis)
from .colormaps import DEFAULT_COLORMAP, colormap_state, get_colormap, lookup_table, restore_colormap
from .curve_style import (CurveStyle, apply_style, curve_at, curve_colours, curves_extent, legend_entry_at,
                          legend_place, legend_restorable,
                          removable_legend, restore_legend, restyle_curves, saved_default, set_legend_place,
                          set_legend_shown, set_text_angle, undo_sample_click)
from .icons import grid_pixmap
from .lockin_dialog import LockinDialog, LockinOption, header_number, info_value, remember
from .image_style import (DIRECTION_OF, SIDES, ImageDrawStyle, TextOnImage, contour_pen, contour_segments_of,
                          log_resample, paint_text, size_in_pixels)
from .image_style import font as drawn_font
from .image_style import saved_default as saved_map_look
from .metadata_view import MetadataView

MAP_COPY_MIN_SIZE = 1024  # "Copy" of a map: at least this many pixels on its longest side
# An image made of a grid's map (its Create window) keeps the colour scale of the grid's maps: without their most extreme
# values (a few spikes of a dI/dV map would leave the rest of it in one colour).  The key in its dataset's info.
ROBUST_INFO = "Colour scale"
ROBUST_TEXT = "without the 0.5 % most extreme values (as the maps of grids)"
# An image made of a gate map (its Create window: bias against gate, both in volts) fills its window as the gate map
# does, not drawn in true X/Y proportions.  The key in its dataset's info.
FREE_ASPECT_INFO = "Proportions"
FREE_ASPECT_TEXT = "the map fills its window (its axes are not lengths)"
# Sweep directions offered for channels measured both ways (grid and line windows).
DIRECTIONS = ("Forward", "Backward", "Average")
# The meta key of curves saved with Bias auto offset correction (File ▸ Save As ▸ processed data): their x values
# already corrected, opened again they are neither shifted again nor taken for the current's zero.
X_OFFSET_META = "X-axis offset corrected"
# Header keys of the offset of the current amplifier (the first one found is used; "Module>Name" also in a header
# grouped by module)
CURRENT_OFFSET_KEYS = ("Current>Offset (A)", "Current>Offset")


_SUPERSCRIPTS = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")


def times_ten(value: float, digits: int = 3) -> str:
    """A number in scientific notation as written, e.g. "1.29 × 10⁻⁵" (0 and non-finite values as they are)."""
    if not math.isfinite(value) or value == 0:
        return f"{value:g}"
    exponent = math.floor(math.log10(abs(value)))
    mantissa = value / 10 ** exponent
    if round(abs(mantissa), digits - 1) >= 10:  # (9.999 rounded up)
        mantissa, exponent = mantissa / 10, exponent + 1
    return f"{mantissa:.{digits}g} × 10{str(exponent).translate(_SUPERSCRIPTS)}"


def signed_quantity(value: float, unit: str, digits: int = 4) -> str:
    """A value with its sign always written and its prefix, e.g. "+9.136 µV", "−1.2 mV", "0 V"."""
    text = format_quantity(abs(value), unit, digits)
    return text if value == 0 else ("+" if value > 0 else "−") + text


def style_plot(plot: pg.PlotItem | pg.PlotWidget) -> None:
    """:func:`style_axis` on the four axes of a plot, pyqtgraph's plain axes replaced by :class:`.CurveAxis` (its line
    on the plot's edge: the ticks at its ends on the frame).  A graph of curves (a ``PlotWidget``; maps give their
    ``PlotItem``) also gets its automatic range (:func:`_nice_auto_range`): along X the curves from end to end,
    along Y the curves within round values, so that both axes end on a tick."""
    item = plot.getPlotItem() if hasattr(plot, "getPlotItem") else plot
    plain = {side: item.getAxis(side) for side in ("left", "bottom", "top", "right")
             if type(item.getAxis(side)) is pg.AxisItem}
    if plain:
        shown = {side: axis.isVisible() for side, axis in plain.items()}
        item.setAxisItems({side: CurveAxis(side) for side in plain})
        for side, visible in shown.items():
            item.showAxis(side, visible)
    for side in ("left", "bottom", "top", "right"):
        style_axis(item.getAxis(side))
    if hasattr(plot, "getPlotItem"):
        item.layout.setContentsMargins(*end_label_room(item))
        view = item.getViewBox()
        view.setDefaultPadding(0.0)
        view.updateAutoRange = lambda view=view, item=item: _nice_auto_range(view, item)
        # (the round values depend on the graph's size: again when it changes, e.g. as the window first shows)
        view.sigResized.connect(lambda *_args, view=view: any(view.state["autoRange"]) and view.updateAutoRange())


def _nice_auto_range(view: pg.ViewBox, item: pg.PlotItem) -> None:
    """pyqtgraph's automatic range of a graph of curves (without margins: X from the first to the last point), the
    Y range then widened to the numbered ticks around the curves: 0 … 1 for 0.03 … 0.97.
    (Log scales and a zoom chosen with the mouse are left as they are.)"""
    set_range = pg.ViewBox.setRange.__get__(view)

    def rounded(*args, **kwargs):  # pyqtgraph's one call: the curves' own extent, the Y range widened
        for index, key in enumerate(("xRange", "yRange")):
            if kwargs.get(key) is not None and not view.state["logMode"][index]:
                kwargs[key] = curves_extent(item, index) or kwargs[key]
        y = kwargs.get("yRange")
        if y is not None and not view.state["logMode"][1]:
            kwargs["yRange"] = round_range(item.getAxis("left"), y[0], y[1], max(view.height(), 1.0))
        return set_range(*args, **kwargs)

    view.setRange = rounded
    try:
        pg.ViewBox.updateAutoRange(view)
    finally:
        del view.setRange  # (the class's again)


GRID_ALPHA = 0.2


def grid_shown(plot: pg.PlotWidget) -> bool:
    return plot.getPlotItem().ctrl.xGridCheck.isChecked()


CREATE_WINDOW_TIP = ("A curve window with the curve(s) of this graph as plotted (averaging, smoothing, derivative, "
                     "normalisation...)")


def cut_box(plot: pg.PlotWidget, title: str) -> QtWidgets.QWidget:
    """``plot`` (a cut) under a row of its tools: its ``title`` in bold, then those a window adds (before the row's
    stretch, e.g. a gate window's Smooth and Derivative).  The box is ``plot.cut_box``, its row ``box.header`` and
    its title ``box.title_label``."""
    box = QtWidgets.QWidget()
    inner = QtWidgets.QVBoxLayout(box)
    inner.setContentsMargins(0, 0, 0, 0)
    inner.setSpacing(1)
    header = QtWidgets.QWidget()  # (its tools never widen the graph's pane: a narrow pane hides their end)
    header.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
    row = QtWidgets.QHBoxLayout(header)
    row.setContentsMargins(0, 0, 0, 0)
    label = QtWidgets.QLabel(f"<b>{title}</b>")
    row.addWidget(label)
    row.addSpacing(10)
    row.addStretch(1)
    inner.addWidget(header)
    inner.addWidget(plot, 1)
    box.header, box.title_label = row, label
    plot.cut_box = box
    return box


def add_grid_button(plot: pg.PlotWidget) -> pg.ButtonItem:
    """A "grid lines" button in the lower left corner of a curve graph, right of pyqtgraph's "A"
    (auto range) button; like it, it shows while the mouse is over the graph and is left out
    of copies and saved pictures.  The graph's legend can then be removed with Delete, its *Show legend* button
    (:func:`add_legend_button`, right of this one) bringing it back."""
    item = plot.getPlotItem()
    item.autoBtn.setToolTip("Show the whole curves again (automatic range)")
    button = pg.ButtonItem(pixmap=grid_pixmap(14), width=14, parentItem=item)
    button.setToolTip("Grid lines on / off")
    button.hide()

    def toggle(*_args) -> None:
        shown = not grid_shown(plot)
        plot.showGrid(x=shown, y=shown, alpha=GRID_ALPHA)

    def place(*_args) -> None:
        auto = item.mapRectFromItem(item.autoBtn, item.autoBtn.boundingRect())
        button.setPos(auto.width() + 4, item.size().height() - auto.height())

    original = item.updateButtons

    def update_buttons() -> None:  # PlotItem calls it when the mouse enters or leaves the graph
        original()
        button.setVisible(item.mouseHovering and item._exportOpts is False and not item.buttonsHidden)

    button.clicked.connect(toggle)
    item.updateButtons = update_buttons
    item.geometryChanged.connect(place)
    place()
    plot.grid_button = button
    add_legend_button(plot)
    return button


def add_legend_button(plot: pg.PlotWidget) -> pg.ButtonItem:
    """*Show legend* in the lower left corner of a curve graph, right of its grid lines button (made first: by
    :func:`add_grid_button`).  The graph's legend, chosen with a click (a dashed frame) and removed with Delete (or
    Backspace), comes back with it as it is then — its entries followed the curves drawn meanwhile.  Shown while the
    legend is removed (and would list curves: :func:`.legend_restorable`) and the mouse is over the graph; left out of
    copies and saved pictures.  It is ``plot.legend_button``."""
    item = plot.getPlotItem()
    button = GraphTextButton("Show legend", parentItem=item)
    button.setToolTip("Show the legend again (removed from the graph with the Delete key)")
    button.hide()
    grid = plot.grid_button

    def place(*_args) -> None:
        button.setPos(grid.pos().x() + grid.boundingRect().width() + 6,
                      item.size().height() - button.boundingRect().height())

    original = item.updateButtons

    def update_buttons() -> None:  # PlotItem calls it when the mouse enters, moves over or leaves the graph
        original()
        removable_legend(plot, item.legend)  # (a legend made another way than addLegend)
        # (also on a graph whose "A" button is hidden: the legend removed must be able to come back)
        button.setVisible(item.mouseHovering and item._exportOpts is False and legend_restorable(plot))

    add_legend = item.addLegend

    def add_removable_legend(*args, **kwargs) -> pg.LegendItem:  # (the legend a window or its drawn settings make)
        legend = add_legend(*args, **kwargs)
        removable_legend(plot, legend)
        return legend

    button.clicked.connect(lambda *_args: restore_legend(plot))
    item.updateButtons = update_buttons
    item.addLegend = add_removable_legend
    item.geometryChanged.connect(place)  # (after the grid button's own: placed beside it)
    place()
    removable_legend(plot, item.legend)  # (a legend made before)
    plot.legend_button = button
    return button


class GraphTextButton(pg.ButtonItem):
    """A small button with a text inside a graph, as pyqtgraph's "A" and the grid lines button (a ``ButtonItem``: left
    out of copies and saved pictures), drawn as a rounded box (sharp at any screen scale)."""

    def __init__(self, text: str, parentItem=None):  # noqa: N803 (pyqtgraph's name)
        self.text = text
        self.font = QtGui.QFont()
        self.font.setPointSizeF(8.0)
        metrics = QtGui.QFontMetricsF(self.font)
        self._box = QtCore.QSizeF(math.ceil(metrics.horizontalAdvance(text)) + 10, max(14.0, math.ceil(metrics.height())))
        empty = QtGui.QPixmap(1, 1)
        empty.fill(QtCore.Qt.GlobalColor.transparent)
        super().__init__(pixmap=empty, width=self._box.width(), parentItem=parentItem)

    def paint(self, p, *_args):
        rect = QtCore.QRectF(0.5, 0.5, self._box.width() - 1, self._box.height() - 1)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setPen(QtGui.QPen(QtGui.QColor(90, 90, 90), 1))
        p.setBrush(QtGui.QColor(255, 255, 255, 235))
        p.drawRoundedRect(rect, 3, 3)
        p.setFont(self.font)
        p.setPen(QtGui.QColor(30, 30, 30))
        p.drawText(rect, QtCore.Qt.AlignmentFlag.AlignCenter, self.text)

    def boundingRect(self):
        return QtCore.QRectF(0, 0, self._box.width(), self._box.height())


def add_create_window_button(plot: pg.PlotWidget, create) -> pg.ButtonItem:
    """*Create window* (``create()``: a curve window of the curves plotted) in the lower left corner of a cut's graph,
    right of the grid lines button (:func:`add_grid_button`, made first) — and of *Show legend* while it shows; as
    them, shown while the mouse is over the graph and left out of copies and saved pictures.  It is
    ``plot.create_button``."""
    item = plot.getPlotItem()
    button = GraphTextButton("Create window", parentItem=item)
    button.setToolTip(CREATE_WINDOW_TIP)
    button.hide()
    grid = getattr(plot, "grid_button", None)
    legend = getattr(plot, "legend_button", None)

    def place(*_args) -> None:
        before = legend if legend is not None and legend_restorable(plot) else grid
        x = before.pos().x() + before.boundingRect().width() + 6 if before is not None else 4
        button.setPos(x, item.size().height() - button.boundingRect().height())

    original = item.updateButtons

    def update_buttons() -> None:  # PlotItem calls it when the mouse enters or leaves the graph
        original()
        place()  # (beside Show legend while the legend is removed)
        # (also on a graph whose "A" button is hidden: a tool window's — copies leave every button out)
        button.setVisible(item.mouseHovering and item._exportOpts is False)

    button.clicked.connect(lambda *_args: create())
    item.updateButtons = update_buttons
    item.geometryChanged.connect(place)  # (after the grid button's own: placed beside it)
    place()
    plot.create_button = button
    return button


def add_map_create_window_button(plot: "ImagePlot", create, tip: str) -> pg.ButtonItem:
    """*Create window* (``create()``) in the lower left corner of a map, right of its "A" (show the whole image)
    button; as the graphs' (:func:`add_create_window_button`), shown while the mouse is over the map and left out of
    copies and saved pictures.  It is ``plot.create_button``."""
    item = plot.plot
    button = GraphTextButton("Create window", parentItem=item)
    button.setToolTip(tip)
    button.hide()

    def place(*_args) -> None:
        auto = item.mapRectFromItem(item.autoBtn, item.autoBtn.boundingRect())
        button.setPos(auto.width() + 6, item.size().height() - button.boundingRect().height())

    original = item.updateButtons

    def update_buttons() -> None:  # PlotItem calls it when the mouse enters or leaves the map
        original()
        button.setVisible(item.mouseHovering and item._exportOpts is False)  # (also with its "A" button hidden)

    button.clicked.connect(lambda *_args: create())
    item.updateButtons = update_buttons
    item.geometryChanged.connect(place)
    place()
    plot.create_button = button
    return button


def graph_curves_dataset(plot: pg.PlotWidget, name: str, source_path=None, info: dict | None = None,
                         meta: dict | None = None) -> SpectrumData:
    """Create window of a graph of a tool window (a fit, KPFM, the spectroscopic maps...): the curves drawn in ``plot``
    as plotted, each a channel named after its legend entry (else after the graph's signal), against the graph's X
    axis — a histogram's bars (step mode) at their centres —, in a dataset named ``name``; ``meta``: added to each
    channel's.  ValueError for a graph without a curve.  (A data window's graphs: :meth:`DataWindow.curves_dataset`.)"""
    item = plot.getPlotItem()
    left, bottom = item.getAxis("left"), item.getAxis("bottom")
    y_name, y_unit = getattr(left, "title_parts", None) or (left.labelText or "Signal", left.labelUnits or "")
    x_name, x_unit = getattr(bottom, "title_parts", None) or (bottom.labelText or "x", bottom.labelUnits or "")
    title = str(getattr(item.titleLabel, "text", "") or "").strip()
    channels, first_x, names = [], None, set()
    for data_item in item.listDataItems():
        if not data_item.isVisible():
            continue
        if getattr(data_item, "xData", None) is not None:
            x, y = data_item.xData, data_item.yData
        else:  # (a scatter plot)
            x, y = data_item.getData()
        if x is None or y is None or not len(y):
            continue
        x, y = np.array(x, dtype=float), np.array(y, dtype=float)
        if len(x) == len(y) + 1:  # (a histogram's bars: their edges)
            x = (x[:-1] + x[1:]) / 2
        if len(x) != len(y) or not np.isfinite(y).any():
            continue
        base = str(data_item.name() or "").strip() or (y_name or "Signal")
        label, count = base, 1
        while label in names:  # (each curve its own name: "Signal (2)"...)
            count += 1
            label = f"{base} ({count})"
        names.add(label)
        first_x = x if first_x is None else first_x
        same_x = len(x) == len(first_x) and np.array_equal(x, first_x, equal_nan=True)
        channels.append(Channel(name=label, unit=y_unit or "", data=y, x=None if same_x else x,
                                meta={"Signal": y_name or "Signal", "Graph": title or name, **(meta or {})}))
    if not channels:
        raise ValueError("This graph has no curve to put in a window")
    return SpectrumData(name=name, source_path=Path(source_path) if source_path else Path(name),
                        source_format="Curves of a graph", channels=channels,
                        x=Axis(name=x_name or "x", unit=x_unit or "", values=first_x),
                        info={"Graph": title or "(no title)", **(info or {})})


def open_graph_curves(widget: QtWidgets.QWidget, plot: pg.PlotWidget, name: str, open_dataset, **options):
    """Create window on a graph of a tool window: :func:`graph_curves_dataset` given to ``open_dataset(dataset,
    state)`` (the window's signal to the main window), every curve shown with the graph's drawn settings; a graph
    without a curve: a message.  The dataset, or None."""
    try:
        dataset = graph_curves_dataset(plot, name, **options)
    except ValueError as exc:
        QtWidgets.QMessageBox.information(widget, "Create window", str(exc))
        return None
    state = {"shown": [True] * len(dataset.channels)}
    style = getattr(plot, "curve_style", None)
    if style is not None:
        state["curve_styles"] = {"0": style.to_dict()}
    open_dataset(dataset, state)
    return dataset


def plot_map_dataset(plot: "ImagePlot", name: str, source_path=None, info: dict | None = None,
                     metadata: dict | None = None) -> tuple[ImageData, dict]:
    """Create window of a map of a tool window (GPA, Lawler–Fujita, the spectroscopic maps...): the map as shown (its
    values, first row on top) as an image named ``name`` — a frame when X and Y are lengths in one unit, else its own
    axes (the values at the pixel centres) —, and its window's display: the colours, the contrast, the zoom, the drawn
    settings (the colour scale without spikes when the map has it: :data:`ROBUST_INFO`; filling its window when the map
    does: :data:`FREE_ASPECT_INFO`).  ValueError for an empty map."""
    data = plot.data
    if data is None or not np.size(data):
        raise ValueError("This map is empty")
    data = np.array(data, dtype=float)
    labels = plot.labels
    (x_name, x_unit), (y_name, y_unit), (z_name, z_unit) = labels["x"], labels["y"], labels["z"]
    x0, y0, width, height = (float(v) for v in plot.extent)
    rows, cols = data.shape[:2]
    details = dict(info or {})
    if plot.robust:
        details[ROBUST_INFO] = ROBUST_TEXT
    if not plot.plot.vb.state["aspectLocked"]:
        details[FREE_ASPECT_INFO] = FREE_ASPECT_TEXT
    channel = Channel(name=z_name or "Value", unit=z_unit or "", data=data, meta={"Map of": name})
    common = {"name": name, "source_path": Path(source_path) if source_path else Path(name),
              "source_format": "Map of a window", "channels": [channel], "metadata": dict(metadata or {}),
              "info": details}
    if x_unit and x_unit == y_unit and parse_unit(x_unit)[1] == "m":  # a frame in lengths
        image = ImageData(**common, x_size=abs(width), y_size=abs(height), xy_unit=x_unit,
                          origin=(min(x0, x0 + width), min(y0, y0 + height)))
    else:
        axes = [Axis(name=x_name or "X", unit=x_unit or "", values=x0 + (np.arange(cols) + 0.5) * width / cols),
                Axis(name=y_name or "Y", unit=y_unit or "", values=y0 + (np.arange(rows) + 0.5) * height / rows)]
        image = ImageData(**common, x_size=0.0, y_size=0.0, axes=axes)
    colormap = getattr(plot, "_colormap", DEFAULT_COLORMAP)
    state = {"channel": 0, "colormap": colormap, "palette": colormap_state(colormap), "processing": [],
             "reverse": bool(getattr(plot, "_reverse", False)), "map": plot.view_state()}
    return image, state


def open_plot_map(widget: QtWidgets.QWidget, plot: "ImagePlot", name: str, open_dataset, **options):
    """Create window on a map of a tool window: :func:`plot_map_dataset` given to ``open_dataset(image, state)``; an
    empty map: a message.  The image, or None."""
    try:
        image, state = plot_map_dataset(plot, name, **options)
    except ValueError as exc:
        QtWidgets.QMessageBox.information(widget, "Create window", str(exc))
        return None
    open_dataset(image, state)
    return image


def locked_proportions(dataset) -> bool:
    """An image drawn in its true X/Y proportions: a frame, or its own axes in one unit (e.g. qx, qy); not its own axes
    in different units (e.g. Bias against Line) nor an image marked to fill its window (:data:`FREE_ASPECT_INFO`: a
    gate map, bias against gate both in volts)."""
    if FREE_ASPECT_INFO in (dataset.info or {}):
        return False
    return not (dataset.axes and dataset.axes[0].unit != dataset.axes[1].unit)


def pixel_span(values: np.ndarray) -> tuple[float, float]:
    """(start, length) of an image axis whose pixel centres are ``values`` (ascending)."""
    step = (values[-1] - values[0]) / (len(values) - 1) if len(values) > 1 else 1.0
    step = step or 1.0
    return values[0] - step / 2, values[-1] - values[0] + step


def image_extent(ds: ImageData, shape: tuple[int, int]) -> tuple[float, float, float, float]:
    """(x0, y0, width, height) an image window's map covers (its axis units) for a channel of ``shape`` of ``ds``:
    the pixel centres at its axis values, else its frame (from its origin: Recalibrate ▸ Offset), else pixels."""
    if ds.axes:
        x_axis, y_axis = ds.axes
        (x0, width), (y0, height) = pixel_span(x_axis.values), pixel_span(y_axis.values)
        return x0, y0, width, height
    ny, nx = shape
    if ds.x_size > 0 and ds.y_size > 0:
        x0, y0 = (float(v) for v in ds.origin)
        return x0, y0, ds.x_size, ds.y_size
    return 0.0, 0.0, float(nx), float(ny)


def name_in_text(name: str) -> str:
    """A quantity's name inside a sentence: "Bias" -> "bias"; a name with capitals after its first letter (e.g.
    "E − E_F") as it is."""
    return name if any(ch.isupper() for ch in name[1:]) else name.lower()


def processed_quantity(name: str, unit: str, history: list) -> tuple[str, str]:
    """(name, unit) of a map's values (``name`` in ``unit``) after its image processing ``history``: a derivative is
    a change per pixel, equalized values are ranks, a matrix convolution is named after its matrix."""
    base = name
    for step in history:
        kind = image_step_name(step)
        if kind == "derivative":
            name = f"d{name}/dx (per pixel)"
        elif kind == DERIVATIVE_ADVANCED:
            name = f"d{name}/d{step.get('direction', 'x')} (per pixel)"
        elif kind == "equalize":
            name, unit = f"{base} equalized", ""
        elif kind == CONVOLUTION:  # e.g. "Z (Laplacian)": a sum of the values times the coefficients
            name = f"{name} ({step.get('name') or 'matrix convolution'})"
    return name, unit


def frame_size_text(width: float, height: float, unit: str, columns: int, rows: int) -> str:
    """Size of an image or grid for the title bar: "9.87 nm × 9.87 nm" (pixels if no size)."""
    if width > 0 and height > 0 and unit not in ("", "px"):
        return f"{format_quantity(width, unit, 3)} × {format_quantity(height, unit, 3)}"
    return f"{columns} × {rows} px"


def normalisation_text(key: str, x: float | None = None, quantity: tuple[str, str] = ("", "")) -> str:
    """A normalisation as written in the processing bar, e.g. "each spectrum ÷ its mean".

    ``x``: the sweep value divided by ("left", "right", "point", "value"), ``quantity`` = (name, unit) of the sweep.
    """
    text = next(t for k, t, _ in NORMALISATIONS if k == key).rstrip("…")
    text = text[0].lower() + text[1:] if text.startswith("Each") else text
    if x is None:
        return text
    digits = 6 if key == "value" else 4  # (a typed value as typed: 395.25 mV)
    value = f"{quantity[0]} = {format_quantity(x, quantity[1], digits)}".strip(" =")
    return f"each spectrum ÷ its value at {value}" if key in NEEDS_POINT else f"{text} ({value})"


def normalisation_combo(has_current: bool) -> QtWidgets.QComboBox:
    """The "Normalise" box of spectrum, grid and line windows (items: :data:`NORMALISATIONS`)."""
    combo = QtWidgets.QComboBox()
    for key, text, tip in NORMALISATIONS:
        combo.addItem(text, key)
        if key in NEEDS_CURRENT and not has_current:
            tip += " (not available: no current channel in this file)"
        combo.setItemData(combo.count() - 1, tip, QtCore.Qt.ItemDataRole.ToolTipRole)
        if key in NEEDS_CURRENT and not has_current:
            combo.model().item(combo.count() - 1).setEnabled(False)
    combo.setToolTip("Normalisation of the spectra (point at an item for details)")
    return combo


class Normalisation(QtCore.QObject):
    """The "Normalise" box of the spectrum, grid and line windows (:attr:`combo`).

    Two items divide each spectrum by its value at a sweep value the user gives (:data:`NEEDS_POINT`), asked for when
    the item is chosen (again):

    - "Each spectrum ÷ its value at a chosen point…": over the graphs given to :meth:`attach` the mouse pointer
      becomes a cross and their title says what to do; the next click inside the measured sweep range picks the
      nearest measured sweep value (Esc cancels);
    - "Each spectrum ÷ its value at a typed X value…" (user's wish): a box asks for the value (:meth:`ask_value`), and
      exactly that one is used — between two measured points, the spectra interpolated linearly.

    Both share the value (:attr:`point`).  It is not marked on the graphs (user's wish: a line there was in the way;
    the processing bar says it).  Until a value is given the spectra are shown as measured.
    """

    changed = QtCore.Signal()  # another item, or a new point: normalise again
    COLOUR = (130, 0, 170)
    PICK_TITLE = "Click the graph at the {name} to normalise by  (Esc: cancel)"

    def __init__(self, window: QtWidgets.QWidget, has_current: bool, sweep: np.ndarray,
                 quantity: tuple[str, str]):
        super().__init__(window)
        self.combo = normalisation_combo(has_current)
        values = np.asarray(sweep, dtype=float)
        self.sweep = np.sort(values[np.isfinite(values)])  # the measured sweep values
        self.quantity = quantity  # (name, unit) of the sweep
        self.point: float | None = None  # the sweep value clicked ("point") or typed ("value")
        self.picking = False
        self._plots: list[pg.PlotWidget] = []
        self._titles: dict[pg.PlotWidget, str | None] = {}  # titles of the graphs before picking
        self._hints: set[str] = set()  # titles shown while picking
        self._escape = QtGui.QShortcut(QtGui.QKeySequence(QtCore.Qt.Key.Key_Escape), window)
        self._escape.setContext(QtCore.Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._escape.setEnabled(False)
        self._escape.activated.connect(self.cancel)
        self.combo.currentIndexChanged.connect(self._on_index_changed)
        self.combo.activated.connect(self._on_activated)  # also when the same item is chosen again

    def attach(self, *plots: pg.PlotWidget) -> None:
        """Graphs (x axis = the sweep) where the point is chosen with the mouse."""
        for plot in plots:
            plot.scene().sigMouseClicked.connect(lambda event, p=plot: self._on_click(p, event))
            self._plots.append(plot)

    # -- what to apply ------------------------------------------------------
    def key(self) -> str:
        """Key of the normalisation to apply ("none" while the sweep value is not given yet, or a typed one is outside
        the sweep — e.g. after the bias offset correction moved it)."""
        key = self.combo.currentData()
        return "none" if key in NEEDS_POINT and reference_x(self.sweep, key, self.point) is None else key

    def reference(self) -> float | None:
        """The sweep value divided by ("left", "right", "point", "value"), else None."""
        return reference_x(self.sweep, self.key(), self.point)

    def text(self) -> str:
        """The normalisation for the processing bar, e.g. "each spectrum ÷ its value at Bias = 0.5 V"."""
        return normalisation_text(self.key(), self.reference(), self.quantity)

    # -- display settings -----------------------------------------------------
    def state(self) -> dict:
        return {"normalisation": self.combo.currentIndex(), "normalisation_point": self.point}

    def apply_state(self, state: dict) -> None:
        point = state.get("normalisation_point")
        self.point = float(point) if point is not None else None
        self.combo.blockSignals(True)
        self.combo.setCurrentIndex(state.get("normalisation", 0))
        self.combo.blockSignals(False)
        self.changed.emit()

    # -- typing the value ---------------------------------------------------
    def _display_unit(self) -> tuple[float, str]:
        """(factor, unit) of the values as the graph's axis shows them, e.g. (1e-3, "mV") for a sweep of ±0.5 V."""
        return prefixed_unit(float(np.max(np.abs(self.sweep[[0, -1]]))), self.quantity[1])

    def typed_value(self, text: str) -> float:
        """The sweep value ``text`` gives (SI): a number alone in the axis's unit (:meth:`_display_unit`: "400" is
        400 mV on an axis in mV), or a number with the sweep's unit and an SI prefix ("0.4 V", "400 mV"); NaN when
        not understood."""
        text = text.strip().replace("−", "-").replace(",", ".")  # (a decimal comma, a typographic minus)
        value, unit = parse_quantity(text)
        if not unit:
            return value * self._display_unit()[0]
        return value if unit == self.quantity[1] else math.nan

    def ask_value(self) -> bool:
        """"… at a typed X value…": a box asks for the sweep value (again while it is not understood or outside the
        sweep); False when cancelled."""
        if not self.sweep.size:
            return False
        factor, unit = self._display_unit()
        low, high = (f"{v / factor:.6g}" for v in (self.sweep[0], self.sweep[-1]))
        name = self.quantity[0] or "the sweep value"
        hint = f"(in {unit}, or with its unit; measured: {low} … {high} {unit})" if unit \
            else f"(measured: {low} … {high})"
        label = f"Each spectrum ÷ its value at {name} =\n{hint}"
        text = f"{self.point / factor:.10g}" if self.point is not None else ""  # (10 digits: not 400.00000000000006)
        while True:
            text, ok = QtWidgets.QInputDialog.getText(self.parent(), "Normalise", label, text=text)
            if not ok:
                return False
            value = self.typed_value(text)
            if self.set_value(value):
                return True
            problem = "Not understood: type a number" if not math.isfinite(value) else "Outside the measured sweep"
            label = f"{problem}.\nEach spectrum ÷ its value at {name} =\n{hint}"

    def set_value(self, x: float) -> bool:
        """Divide each spectrum by its value at exactly the sweep value ``x`` ("… at a typed X value…"); False if
        ``x`` is outside the measured sweep."""
        value = reference_x(self.sweep, "value", x)
        if value is None:
            return False
        if self.picking:
            self._stop_picking()
        self.point = value
        if self.combo.currentData() != "value":
            self.combo.blockSignals(True)
            self.combo.setCurrentIndex(self.combo.findData("value"))
            self.combo.blockSignals(False)
        self.changed.emit()
        return True

    # -- choosing the point -------------------------------------------------
    def start_picking(self) -> None:
        if not self.sweep.size or not self._plots:
            return
        if not self.picking:
            self._titles = {plot: plot.getPlotItem().titleLabel.text
                            if plot.getPlotItem().titleLabel.isVisible() else None for plot in self._plots}
        self.picking = True
        self._escape.setEnabled(True)
        for plot in self._plots:
            plot.viewport().setCursor(QtCore.Qt.CursorShape.CrossCursor)
            self._hint(plot, self.PICK_TITLE.format(name=self.quantity[0].lower() or "sweep value"))

    def _hint(self, plot: pg.PlotWidget, text: str) -> None:
        self._hints.add(text)
        plot.setTitle(text, color=self.COLOUR, size=f"{portable.figure_pt(9)}pt")

    def _stop_picking(self) -> None:
        self.picking = False
        self._escape.setEnabled(False)
        for plot, old in self._titles.items():
            plot.viewport().unsetCursor()
            label = plot.getPlotItem().titleLabel
            if label.text in self._hints:  # (the window may have set another title meanwhile)
                label.opts["color"] = None  # pyqtgraph keeps the options of the last title
                plot.setTitle(old)
        self._titles, self._hints = {}, set()

    def cancel(self) -> None:
        """Esc: stop choosing (without a point the normalisation goes back to "None")."""
        if not self.picking:
            return
        self._stop_picking()
        self._none_without_value()

    def _none_without_value(self) -> None:
        """Back to "None" when the item needs a sweep value and none was given (cancelled)."""
        if self.combo.currentData() in NEEDS_POINT and self.key() == "none":
            self.combo.setCurrentIndex(0)

    def choose(self, x: float) -> bool:
        """Choose the measured sweep value nearest to ``x``; False if ``x`` is outside the measured range."""
        if not self.sweep.size:
            return False
        step = (self.sweep[-1] - self.sweep[0]) / max(len(self.sweep) - 1, 1)
        if not self.sweep[0] - step / 2 <= x <= self.sweep[-1] + step / 2:
            return False
        if self.picking:
            self._stop_picking()
        self.point = reference_x(self.sweep, "point", x)
        if self.combo.currentData() != "point":
            self.combo.blockSignals(True)
            self.combo.setCurrentIndex(self.combo.findData("point"))
            self.combo.blockSignals(False)
        self.changed.emit()
        return True

    def _on_click(self, plot: pg.PlotWidget, event) -> None:
        if not self.picking or event.button() != QtCore.Qt.MouseButton.LeftButton:
            return
        box = plot.getPlotItem().vb
        if not box.sceneBoundingRect().contains(event.scenePos()):
            return
        event.accept()
        if not self.choose(box.mapSceneToView(event.scenePos()).x()):
            low, high = (format_quantity(v, self.quantity[1], 4) for v in (self.sweep[0], self.sweep[-1]))
            self._hint(plot, f"Outside the measured range ({low} … {high}): click again  (Esc: cancel)")

    def _on_index_changed(self, index: int) -> None:
        if self.picking and self.combo.itemData(index) != "point":
            self._stop_picking()
        self.changed.emit()

    def _on_activated(self, index: int) -> None:
        key = self.combo.itemData(index)
        if key == "point":
            self.start_picking()
        elif key == "value" and not self.ask_value():
            self._none_without_value()


def relative_z_offset(values: np.ndarray) -> float:
    """What relative Z subtracts from ``values``: their minimum, centre or maximum (File ▸ Settings ▸
    Auto Z-Scale); 0 without values."""
    finite = np.asarray(values, dtype=float)
    finite = finite[np.isfinite(finite)]
    if not finite.size:
        return 0.0
    fit = representation.current().z_fit
    lo, hi = float(finite.min()), float(finite.max())
    return lo if fit == "minimum" else hi if fit == "maximum" else (lo + hi) / 2


def profile_options() -> ProfileOptions:
    """The options of new profiles: File ▸ Settings ▸ Profile (influence radius)."""
    settings = representation.current()
    return ProfileOptions(influence=settings.influence_radius, look_for=settings.look_for, radius=float(settings.radius))


SPLINE_PIXELS = 800  # "Spline" interpolation: maps are resampled to about this many pixels per side
SPLINE_MAX_FACTOR = 8


def spline_factor(shape: tuple[int, ...]) -> int:
    """How many times finer a map is resampled for "Spline" interpolation."""
    return int(min(SPLINE_MAX_FACTOR, max(1, math.ceil(SPLINE_PIXELS / max(max(shape), 1)))))


class _InterpolatedImageItem(pg.ImageItem):
    """An image drawn with bilinear filtering when ``smooth`` is set (Linear and Spline interpolation).

    Drawn smaller than its data (more points than screen pixels, e.g. 2048 points in 460 pixels), the picture is
    first averaged down to the screen's pixels: each pixel shows the mean colour of the points it covers, as the eye
    would see them.  The painter's own scaling (nearest point, or bilinear between 2 × 2 points) skips most points
    instead, and fine periodic data — an atomic lattice — then shows stripes that are not in the data (moiré).
    Vector pictures (PDF, SVG and the metafiles made of it) keep every point."""

    smooth = False
    _shrunk: tuple | None = None  # ((picture's cache key, width, height), the picture averaged down)
    PIXEL_ENGINES = (QtGui.QPaintEngine.Type.Raster, QtGui.QPaintEngine.Type.OpenGL,
                     QtGui.QPaintEngine.Type.OpenGL2)  # (the screen, bitmaps)

    def paint(self, painter, *args):
        if self.image is None:
            return
        if self._renderRequired:
            self.render()
            if self._unrenderable:
                return
        if self.paintMode is not None:
            painter.setCompositionMode(self.paintMode)
        if self.smooth:
            painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform, True)
        shape = self.image.shape[:2] if self.axisOrder == "col-major" else self.image.shape[:2][::-1]
        painter.drawImage(QtCore.QRectF(0, 0, *shape), self._on_screen(painter, *shape))
        if self.border is not None:
            painter.setPen(self.border)
            painter.drawRect(self.boundingRect())

    def _on_screen(self, painter: QtGui.QPainter, width: int, height: int) -> QtGui.QImage:
        """The picture to draw: averaged down to the device pixels it covers when it has more points than them."""
        engine = painter.paintEngine()
        if engine is None or engine.type() not in self.PIXEL_ENGINES:
            return self.qimage
        transform = painter.combinedTransform()  # (one unit: one data point)
        device = painter.device()
        ratio = device.devicePixelRatioF() if device is not None else 1.0
        size = (min(width, max(1, round(width * math.hypot(transform.m11(), transform.m12()) * ratio))),
                min(height, max(1, round(height * math.hypot(transform.m21(), transform.m22()) * ratio))))
        if size == (width, height):
            return self.qimage
        key = (self.qimage.cacheKey(), *size)
        if self._shrunk is None or self._shrunk[0] != key:
            # (Qt's smooth scaling averages the points under each pixel when it shrinks a picture)
            self._shrunk = (key, self.qimage.scaled(*size, QtCore.Qt.AspectRatioMode.IgnoreAspectRatio,
                                                    QtCore.Qt.TransformationMode.SmoothTransformation))
        return self._shrunk[1]


#: The arrow keys and their step on screen: (dx, dy), dx = 1 to the right, dy = 1 upwards.
ARROW_STEPS = {"Left": (-1, 0), "Right": (1, 0), "Down": (0, -1), "Up": (0, 1)}


def add_arrow_keys(widget: QtWidgets.QWidget, move) -> list[QtGui.QShortcut]:
    """The arrow keys on ``widget`` call ``move(dx, dy)`` (:data:`ARROW_STEPS`) — once it has the focus: a click on it
    gives it (and a click elsewhere, e.g. on a bar, takes it).  Held down, they repeat."""
    widget.setFocusPolicy(QtCore.Qt.FocusPolicy.ClickFocus)
    shortcuts = []
    for key, (dx, dy) in ARROW_STEPS.items():
        shortcut = QtGui.QShortcut(QtGui.QKeySequence(key), widget)
        shortcut.setContext(QtCore.Qt.ShortcutContext.WidgetShortcut)
        shortcut.activated.connect(lambda dx=dx, dy=dy: move(dx, dy))
        shortcuts.append(shortcut)
    return shortcuts


class ImagePlot(pg.GraphicsLayoutWidget):
    """An image with physical axes, a colour bar and mouse feedback.

    The axes frame the image exactly (no padding, axis lines on all four
    sides; ticks and numbers only on the bottom and left axes, the top and
    right ones are plain lines).  For an image with locked aspect ratio (true X/Y proportions) the
    plot area is given the image's shape (:meth:`_fit_plot_area`), so the
    axes stay on its edges whatever the window size; the image is centred
    and the colour bar stays next to it.

    The colour scale goes from the lowest to the highest value of the data
    shown (after processing) and numbers both ends; with :attr:`robust` (grid
    and line maps) the 0.5 % most extreme values are left out, so that a
    single spike does not turn the map black.  Dragging the colour bar's
    handles changes the contrast (:meth:`reset_levels` goes back).  The colour
    bar can be hidden, and maps are drawn with the interpolation of File ▸
    Settings (:meth:`set_interpolation`).
    """

    hovered = QtCore.Signal(object)   # (x, y, row, col, value) or None
    clicked = QtCore.Signal(int, int)  # (row, col) in data coordinates
    #: (row, col): a right click on the map that nothing on it took (its menu switched off: a gate window's multiple
    #: cuts add one there)
    right_clicked = QtCore.Signal(int, int)
    robust = False  # colour scale without the most extreme values (see robust_levels)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setBackground(QtGui.QColor(*graph_colours.current().background))  # (the program's: light or dark)
        settings = representation.current()
        # X and Y axes always number their two ends (EndValuesAxis; the top and right ones too when numbered).
        self.plot = self.addPlot(axisItems={side: EndValuesAxis(side) for side in ("bottom", "left", "top", "right")})
        self.plot.setAspectLocked(True)
        self.plot.vb.setDefaultPadding(0.0)  # also for the "A" (auto range) button
        for side in ("top", "right"):  # frame lines (their ticks are removed below)
            self.plot.showAxis(side)
        self.image = _InterpolatedImageItem(axisOrder="row-major")
        self.plot.addItem(self.image)
        self.colorbar = ContrastBar(values=(0, 1), colorMap=get_colormap(DEFAULT_COLORMAP),
                                    interactive=True, width=COLOUR_BAR_WIDTH)
        self.colorbar.setImageItem(self.image, insert_in=self.plot)
        style_plot(self.plot)
        for side in ("top", "right"):  # plain axis lines: no ticks, no numbers
            axis = self.plot.getAxis(side)
            axis.setStyle(showValues=False, tickLength=0)
            axis.setTicks([[]])
        style_axis(self.colorbar.axis)
        self._data: np.ndarray | None = None
        self._rect = (0.0, 0.0, 1.0, 1.0)
        self._axis_rect: tuple[float, float, float, float] | None = None  # the axes' ends inside it (set_axis_ranges)
        self._ranges: tuple | None = None  # the values at the ends of the X and Y axes (set_axis_ranges)
        # Image drawn settings: the look of the axes; on a log10 axis the view's coordinates are log10 of the values
        # (the picture resampled), and the window's own wish of locked proportions waits (set_aspect_locked).
        self._draw_style = ImageDrawStyle()
        self._label_styles = {side: dict(self.plot.getAxis(side).labelStyle) for side in SIDES}
        # (the program's pens of the axis lines and of the numbers: the colours of the settings start from them)
        self._axis_pens = {side: (QtGui.QPen(self.plot.getAxis(side).pen()),
                                  QtGui.QPen(self.plot.getAxis(side).textPen())) for side in SIDES}
        self._text_items: list[TextOnImage] = []  # the texts written on the map (Image drawn settings ▸ Texts)
        self._log = (False, False)
        self._aspect_wanted: tuple[bool, float] = (True, 1.0)
        self._labels = {"x": ("X", ""), "y": ("Y", ""), "z": ("", "")}
        self._flip_rows = True
        self._colormap = DEFAULT_COLORMAP
        self._reverse = False
        self._auto_levels = (0.0, 1.0)  # the data's lowest and highest value (or the levels given)
        self._colorbar_shown = True
        self._interpolation = settings.interpolation
        self.image.smooth = self._interpolation != "none"
        self._base_margins = self.ci.layout.getContentsMargins()
        if not settings.show_scale_bar:
            self.set_colorbar_visible(False)
        self._show_whole_image = True  # until the user zooms or pans
        # The scale bar on the image (Show / Edit scale bar): set by the windows (every image and map).
        self.scale_bar: ScaleBarSettings | None = None
        self._scale_bar_item: ScaleBarItem | None = None
        # Marks drawn on the map in Edit ▸ Copy and Copy Enhanced Metafile (the map alone): paint(plot, painter, rect,
        # scale) — Localize acquisition's crosses, lines and boxes (:meth:`paint_marks`).
        self.mark_painters: list = []
        # Artificial lattices drawn over the map (Process ▸ Lattice, user's wish): kept with the window, drawn on its
        # pictures as the scale bar and the texts are
        self.lattices = LatticeLayers(self)
        # Drawings over the map kept by its window (Advanced process ▸ Miscellaneous ▸ vdW heterostructures edges: the
        # outlines of the materials): paint(plot, painter, rect, scale), drawn on its pictures as the lattices are (on
        # the screen they are items of the view)
        self.overlay_painters: list = []
        self._true_colours: np.ndarray | None = None  # a colour picture shown in its own colours (set_true_colours)
        self._true_item: _InterpolatedImageItem | None = None
        self._arrow_point = None  # the point the arrow keys move (enable_arrow_keys)
        # Called after the Image drawn settings or the titles set the axes (e.g. a gate window's second gate axis on
        # top / right).
        self.after_draw_style: list = []
        # The plot area also changes size inside the widget, e.g. when an axis or the colour bar makes room
        # for wider numbers once they are drawn: then fit it to the image again (after the layout is done).
        self._refit_timer = QtCore.QTimer(self, singleShot=True, interval=0)
        self._refit_timer.timeout.connect(self._refit)
        # Image size (Image drawn settings): the window fitted to it after a change (once, the changes gathered)
        self._window_fit_timer = QtCore.QTimer(self, singleShot=True, interval=0)
        self._window_fit_timer.timeout.connect(lambda: self.fit_window_to_image())
        self.plot.vb.sigResized.connect(lambda *_args: self._refit_timer.start())
        self.plot.vb.sigRangeChangedManually.connect(self._on_user_zoom)
        self.plot.autoBtn.clicked.connect(self.show_whole_image)  # the small "A" button
        self.plot.autoBtn.setToolTip("Show the whole image again (back to its original size)")
        self.scene().sigMouseMoved.connect(self._on_mouse_moved)
        self.scene().sigMouseClicked.connect(self._on_mouse_clicked)

    # ------------------------------------------------------- colour bar
    def colorbar_visible(self) -> bool:
        return self._colorbar_shown

    def set_colorbar_visible(self, visible: bool) -> None:
        """Show or hide the colour scale bar (the map takes its room)."""
        visible = bool(visible)
        if visible == self._colorbar_shown:
            return
        self._colorbar_shown = visible
        layout = self.plot.layout
        if visible:
            layout.addItem(self.colorbar, 2, 5)
            layout.setColumnFixedWidth(4, 5)
            self.colorbar.show()
        else:
            layout.removeItem(self.colorbar)
            self.colorbar.hide()
            layout.setColumnFixedWidth(4, 0)
        layout.activate()
        if self._data is not None:
            self._fit_plot_area()
            if self._show_whole_image:
                self.show_whole_image()
        self._fit_window_later()  # (an Image size: the window gives or takes the colour bar's room)

    def reset_levels(self) -> None:
        """Colour scale from the lowest to the highest value again (after dragging the handles)."""
        self.set_levels(*self._auto_levels)

    def colorbar_style(self) -> ColourBarStyle:
        """The look of the colour bar (Z scale control ▸ Colour Bar)."""
        return dataclasses.replace(self.colorbar.bar_style)

    def set_colorbar_style(self, style: ColourBarStyle) -> None:
        """Numbered ticks, decimals, font size, label and width of the colour bar (the map makes room for it)."""
        self.colorbar.set_style(style)
        self.ci.layout.activate()
        self._refit_timer.start()
        self._fit_window_later()

    # ----------------------------------------------------- interpolation
    def interpolation(self) -> str:
        return self._interpolation

    def set_interpolation(self, mode: str) -> None:
        """"none" (every data point a sharp block), "linear" or "spline" (smooth)."""
        if mode not in ("none", "linear", "spline") or mode == self._interpolation:
            return
        self._interpolation = mode
        self.image.smooth = mode != "none"
        if self._data is not None:
            self._show_array()
        self.image.update()

    def _show_array(self) -> None:
        display = self._data[::-1] if self._flip_rows else self._data  # pyqtgraph draws row 0 at the bottom
        if self._interpolation == "spline":
            display = cubic_upsample(display, spline_factor(display.shape))
        self.image.setImage(np.ascontiguousarray(self._on_log_axes(display)), autoLevels=False)
        self.image.setRect(QtCore.QRectF(*self._in_view(self._rect)))
        self._show_mask()
        self._show_contours()
        self._show_true_colours()

    # -------------------------------------------------------------- contour lines
    def contour_lines(self) -> list[tuple[float, np.ndarray]]:
        """(level, segments: row, column of both ends — row 0 as :attr:`data`) of the contour lines of the map (its
        Image drawn settings' :class:`.image_style.ContourLook`); none when they are not shown or an axis is on a
        log10 scale."""
        look = self._draw_style.contours
        if not look.show or self._data is None or any(self._log):
            return []
        return contour_segments_of(self._data, look)

    def _contour_points(self, segments: np.ndarray, width: float, height: float, left: float = 0.0,
                        top: float = 0.0, up: bool = False) -> tuple[np.ndarray, np.ndarray]:
        """The X and Y of segment ends in a picture of ``width`` × ``height`` from ``left``, ``top`` (``up``: Y up)."""
        rows, cols = self._data.shape
        x = left + (segments[:, [1, 3]].ravel() + 0.5) * width / cols
        row = segments[:, [0, 2]].ravel() + 0.5
        down = row if self._flip_rows else rows - row  # (from the picture's top)
        y = top + (height - down * height / rows if up else down * height / rows)
        return x, y

    def _show_contours(self) -> None:
        """The contour lines on the map (over it, under the marks and texts)."""
        item = getattr(self, "_contour_item", None)
        lines = self.contour_lines() if self._data is not None else []
        if not lines:
            if item is not None:
                item.hide()
            return
        if item is None:
            item = self._contour_item = pg.PlotCurveItem(connect="pairs")
            item.setZValue(6)
            self.plot.vb.addItem(item, ignoreBounds=True)
        segments = np.concatenate([s for _level, s in lines]) if lines else np.zeros((0, 4))
        x0, y0, w, h = self._in_view(self._rect)
        x, y = self._contour_points(segments, w, h, x0, y0, up=True)
        pen = contour_pen(self._draw_style.contours)
        pen.setCosmetic(True)
        item.setPen(pen)
        item.setData(x, y, connect="pairs")
        item.show()

    def paint_contours(self, painter: QtGui.QPainter, rect: QtCore.QRectF, scale: float = 1.0) -> None:
        """The contour lines over the map drawn in ``rect`` (painter units; ``scale``: pixels of the picture per
        pixel of the screen), as on the screen."""
        lines = self.contour_lines()
        if not lines:
            return
        segments = np.concatenate([s for _level, s in lines])
        x, y = self._contour_points(segments, rect.width(), rect.height(), rect.left(), rect.top())
        painter.save()
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setPen(contour_pen(self._draw_style.contours, scale))
        painter.drawLines([QtCore.QLineF(x[k], y[k], x[k + 1], y[k + 1]) for k in range(0, len(x), 2)])
        painter.restore()

    # -------------------------------------------------------------- mask
    MASK_RGBA = (255, 30, 30, 115)  # the mask's pixels: red, the map seen through it

    def set_mask(self, mask: np.ndarray | None) -> None:
        """A mask drawn over the map (its pixels tinted red; row 0 at the top, as :attr:`data`); None: none."""
        self._mask = None if mask is None else np.asarray(mask, dtype=bool)
        self._show_mask()

    def _show_mask(self) -> None:
        mask = getattr(self, "_mask", None)
        item = getattr(self, "_mask_item", None)
        if mask is None or self._data is None or mask.shape != self._data.shape:
            if item is not None:
                item.hide()
            return
        if item is None:
            item = self._mask_item = pg.ImageItem(axisOrder="row-major")
            item.setZValue(5)  # over the map, under the marks and texts
            self.plot.addItem(item)
        display = mask[::-1].astype(float)  # (pyqtgraph draws row 0 at the bottom)
        display = self._on_log_axes(display) > 0.5
        rgba = np.zeros((*display.shape, 4), dtype=np.ubyte)
        rgba[display] = self.MASK_RGBA
        item.setImage(np.ascontiguousarray(rgba), levels=(0, 255))
        item.setRect(QtCore.QRectF(*self._in_view(self._rect)))
        item.show()

    # -------------------------------------------------------------- natural colours
    def set_true_colours(self, rgb: np.ndarray | None) -> None:
        """A colour picture shown in its own colours over the map (rows × cols × 3, 0–255, row 0 at the top as
        :attr:`data`, of the map's shape) — an optical picture: the colour map and the contrast do not change it —;
        None: the map's colours again.  Its pictures (copies, saved images) show it too."""
        self._true_colours = None if rgb is None else \
            np.ascontiguousarray(np.clip(np.nan_to_num(np.asarray(rgb, dtype=float)), 0, 255).astype(np.uint8))
        self._show_true_colours()

    def true_colours_shown(self) -> bool:
        """The map shows a colour picture in its own colours (:meth:`set_true_colours`): of the map's shape, on linear
        axes."""
        rgb = self._true_colours
        return rgb is not None and self._data is not None and rgb.shape[:2] == self._data.shape and not any(self._log)

    def _show_true_colours(self) -> None:
        item = self._true_item
        if not self.true_colours_shown():
            if item is not None:
                item.hide()
            return
        if item is None:
            item = self._true_item = _InterpolatedImageItem(axisOrder="row-major")
            item.setZValue(1)  # (over the map, under the mask, the contour lines and the marks)
            self.plot.vb.addItem(item, ignoreBounds=True)
        rgb = self._true_colours[::-1] if self._flip_rows else self._true_colours  # (pyqtgraph: row 0 at the bottom)
        item.smooth = self._interpolation != "none"
        item.setImage(np.ascontiguousarray(rgb), levels=(0, 255), autoLevels=False)
        item.setRect(QtCore.QRectF(*self._in_view(self._rect)))
        item.show()

    def _on_log_axes(self, display: np.ndarray) -> np.ndarray:
        """``display`` (row 0 at the bottom) with its pixels spread over log10 of the axes on a log10 scale."""
        x0, y0, w, h = self._rect
        smooth = self._interpolation != "none"
        if self._log[0]:
            display = log_resample(display, x0, w, axis=1, smooth=smooth)
        if self._log[1]:
            display = log_resample(display, y0, h, axis=0, smooth=smooth)
        return display

    # ------------------------------------------------- log10 axes (Image drawn settings)
    def log_axes(self) -> tuple[bool, bool]:
        """(X, Y) on a log10 scale."""
        return self._log

    def log_possible(self, direction: str) -> bool:
        """An axis (``direction`` "x" or "y") can be on a log10 scale: its values are all above 0."""
        x0, y0, w, h = self._rect
        start, size = (float(x0), float(w)) if direction == "x" else (float(y0), float(h))
        return bool(self._data is not None and math.isfinite(start) and start > 0 and size > 0)

    def _in_view(self, rect: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
        """``rect`` (axis values) in the view's coordinates: log10 of the values along a log10 axis."""
        x0, y0, w, h = rect
        if self._log[0]:
            x0, w = math.log10(x0), math.log10(x0 + w) - math.log10(x0)
        if self._log[1]:
            y0, h = math.log10(y0), math.log10(y0 + h) - math.log10(y0)
        return x0, y0, w, h

    def _view_range(self, values: tuple[float, float], log: bool) -> tuple[float, float]:
        return tuple(math.log10(v) for v in values) if log and min(values) > 0 else tuple(values)

    def _from_view(self, x: float, y: float) -> tuple[float, float]:
        """A point of the view (its coordinates) as axis values."""
        return (10.0 ** x if self._log[0] else x), (10.0 ** y if self._log[1] else y)

    def to_view(self, x: float, y: float) -> tuple[float, float]:
        """A point in axis values as the view's coordinates (log10 along a log10 axis; a value ≤ 0 there: as it is) —
        where an item is placed to mark it."""
        return (math.log10(x) if self._log[0] and x > 0 else x), (math.log10(y) if self._log[1] and y > 0 else y)

    # ---------------------------------------------------------- framing
    def show_whole_image(self) -> None:
        """Zoom out to exactly the image: its edges on the axes (a line map: its first and last points, see
        :meth:`set_axis_ranges`)."""
        self._show_whole_image = True
        self._fit_plot_area()
        self.plot.vb.setRange(QtCore.QRectF(*self._view_rect()), padding=0)

    def _view_rect(self) -> tuple[float, float, float, float]:
        """``(x0, y0, width, height)`` shown by the whole image: the image, or the ends of the axes inside it (in the
        view's coordinates: on a log10 axis, log10 of the values)."""
        return self._in_view(self._axis_rect or self._rect)

    def _on_user_zoom(self, *_args) -> None:
        self._show_whole_image = False

    def _fit_plot_area(self) -> None:
        """Margins that give the plot area the image's shape (aspect-locked images), or the Image size of the Image
        drawn settings (exactly, centred, when there is room for it; else as large as there is room for)."""
        left, top, right, bottom = self._base_margins
        x0, y0, w, h = self._view_rect()
        extra = (0.0, 0.0)
        layout = self.ci.layout
        locked = bool(self.plot.vb.state["aspectLocked"]) and w > 0 and h > 0
        if locked or self.image_size_px() is not None:
            # (the layout as large as the view: margins that were too large for it clamped it to their minimum, and
            # only a resize of the widget sets its size again — e.g. a widget that shrank in a splitter)
            view = self.viewport().size()
            if abs(self.ci.size().width() - view.width()) > 0.5 or abs(self.ci.size().height() - view.height()) > 0.5:
                self.ci.setGeometry(QtCore.QRectF(0, 0, view.width(), view.height()))
            layout.activate()
            free_w, free_h = self._plot_room()
            if free_w > 0 and free_h > 0:
                box_w, box_h = self._image_box(free_w, free_h)
                extra = ((free_w - box_w) / 2, (free_h - box_h) / 2)
        current = layout.getContentsMargins()
        margins = (left + extra[0], top + extra[1], right + extra[0], bottom + extra[1])
        if max(abs(new - old) for new, old in zip(margins, current)) > 0.25:  # (no endless refitting)
            self.ci.setContentsMargins(*margins)
        layout.activate()

    def _plot_room(self) -> tuple[float, float]:
        """Width and height the plot area has room for: its size now with the margins added to fit the image."""
        left, top, right, bottom = self._base_margins
        current = self.ci.layout.getContentsMargins()
        size = self.plot.vb.size()
        return (size.width() + current[0] + current[2] - left - right,
                size.height() + current[1] + current[3] - top - bottom)

    def _image_box(self, free_w: float, free_h: float) -> tuple[float, float]:
        """Width and height of the image (the plot area) in a room of ``free_w`` × ``free_h`` pixels: the Image size
        (scaled down to the room if larger), and an image that keeps its proportions inside it."""
        wanted = self.image_size_px()
        if wanted is not None:
            scale = min(1.0, free_w / wanted[0], free_h / wanted[1])
            box_w, box_h = wanted[0] * scale, wanted[1] * scale
        else:
            box_w, box_h = free_w, free_h
        aspect = self.fixed_aspect()
        # (an Image size within a pixel of the image's proportions — the rounding of what is typed —: as it is)
        if aspect is not None and (wanted is None or abs(box_w - aspect * box_h) > 1.0):
            if box_w / box_h > aspect:
                box_w = aspect * box_h
            else:
                box_h = box_w / aspect
        return box_w, box_h

    # ------------------------------------------------- Image size (Image drawn settings)
    def image_size_px(self) -> tuple[float, float] | None:
        """The Image size of the Image drawn settings in screen pixels (None: the image fills its room)."""
        return size_in_pixels(self._draw_style.image_size)

    def image_area(self) -> tuple[float, float]:
        """Width and height of the image on screen now, in pixels (the plot area: without axes or colour bar)."""
        size = self.plot.vb.size()
        return size.width(), size.height()

    def fixed_aspect(self) -> float | None:
        """Width ÷ height of the whole image on screen when it keeps its proportions; None when it fills its room."""
        _x0, _y0, w, h = self._view_rect()
        return self._aspect(w, h) if self.plot.vb.state["aspectLocked"] and w > 0 and h > 0 else None

    def fit_window_to_image(self, rounds: int = 8) -> None:
        """The window resized so that the image gets its Image size (the plot area just that room; the panes beside
        it in a splitter keep theirs) — a few rounds, as the layouts follow.  A window kept from shrinking (its
        controls), maximized or full screen: the image keeps its size, centred in more room."""
        wanted = self.image_size_px()
        if wanted is None or self._data is None or rounds <= 0:
            return
        window = self.parentWidget()
        while window is not None and not isinstance(window, QtWidgets.QMdiSubWindow) and window.parentWidget():
            window = window.parentWidget()
        if window is None or window.isMaximized() or window.isFullScreen() or not self.isVisible():
            return
        self._fit_plot_area()
        free_w, free_h = self._plot_room()
        box_w, box_h = self._image_box(*wanted)  # (the image's own proportions, at its size)
        # Whole pixels, rounded up: the room at least the image (fonts of fractional widths — macOS' — leave a room of
        # a fraction of a pixel too small, which rounded to the nearest pixel stayed so: the image then drawn smaller)
        need_w, need_h = math.ceil(box_w - free_w - 0.01), math.ceil(box_h - free_h - 0.01)
        if need_w == 0 and need_h == 0:
            return
        splitters = []  # (each splitter between the map and the window: the map's pane takes the change)
        child, parent = self, self.parentWidget()
        while parent is not None and child is not window:
            if isinstance(parent, QtWidgets.QSplitter) and parent.indexOf(child) >= 0:
                sizes = parent.sizes()
                along = need_w if parent.orientation() == QtCore.Qt.Orientation.Horizontal else need_h
                sizes[parent.indexOf(child)] = max(1, sizes[parent.indexOf(child)] + along)
                splitters.append((parent, sizes))
            child, parent = parent, parent.parentWidget()
        before = window.size()
        window.resize(window.size() + QtCore.QSize(need_w, need_h))
        if window.size() == before and not splitters:
            return  # (it cannot change size: the image centred in the room it has)

        def follow() -> None:
            try:
                for splitter, sizes in splitters:
                    splitter.setSizes(sizes)
                QtCore.QTimer.singleShot(0, lambda: self.fit_window_to_image(rounds - 1))
            except RuntimeError:  # (closed meanwhile)
                pass

        QtCore.QTimer.singleShot(0, follow)  # (once the layouts have taken the window's new size)

    def _fit_window_later(self) -> None:
        """With an Image size: the window fitted to it once the layouts have followed (axes, colour bar changed)."""
        if self.image_size_px() is not None:
            self._window_fit_timer.start()

    def _refit(self) -> None:
        """The plot area fitted to the image again, the whole image shown unless zoomed: the axis lines stay
        on the image's edges."""
        if self._data is None or getattr(self, "closed", False):
            return
        try:
            self._fit_plot_area()
            if self._show_whole_image:
                self.plot.vb.setRange(QtCore.QRectF(*self._view_rect()), padding=0)
        except RuntimeError:  # (the window closed meanwhile: its plot's items already deleted)
            return

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, "_data", None) is not None:  # (also called by pyqtgraph during __init__)
            self._refit()

    @property
    def data(self) -> np.ndarray | None:
        """The displayed 2D array, first row = top of the picture."""
        if self._data is None:
            return None
        return self._data if self._flip_rows else self._data[::-1]

    @property
    def extent(self) -> tuple[float, float, float, float]:
        """``(x0, y0, width, height)`` covered by the map, in axis units."""
        return self._rect

    @property
    def framed_extent(self) -> tuple[float, float, float, float]:
        """``(x0, y0, width, height)`` of the map the axes frame when the whole image is shown, in axis units: its
        extent, or — a line map — from its first to its last points (:meth:`set_axis_ranges`: the outer halves of its
        first and last pixels outside the frame)."""
        return self._axis_rect or self._rect

    @property
    def labels(self) -> dict[str, tuple[str, str]]:
        """``{"x"|"y"|"z": (name, unit)}`` of the axes and the colour scale."""
        return dict(self._labels)

    def map_image(self, min_size: int = MAP_COPY_MIN_SIZE, scale_bar: bool = True, marks: bool = False) -> QtGui.QImage:
        """The map alone (no axes), with the current colours, contrast and interpolation.

        Without interpolation every data point stays a sharp block of pixels;
        Linear and Spline give a smooth picture, as on screen.  The picture
        has the displayed aspect ratio and at least ``min_size`` pixels on its
        longest side.  Points without data are transparent.  ``scale_bar``: with
        the scale bar, when shown, and the texts written on the map painted on it
        (vector copies draw them apart); ``marks``: with the marks of
        :attr:`mark_painters` (Edit ▸ Copy).
        """
        if self.true_colours_shown():  # (a colour picture in its own colours: set_true_colours)
            rows, cols = self._true_colours.shape[:2]
            rgba = np.full((rows, cols, 4), 255, np.uint8)
            rgba[..., :3] = self._true_colours
        else:
            data = self.data
            if self._interpolation == "spline":
                data = cubic_upsample(data, spline_factor(data.shape))
            if any(self._log):  # (as shown: its pixels spread over log10 of the axes)
                data = self._on_log_axes(data[::-1])[::-1]
            rows, cols = data.shape
            lo, hi = self.colorbar.levels()
            lut = lookup_table(self._colormap, reverse=self._reverse)
            with np.errstate(invalid="ignore"):
                scaled = np.clip((data - lo) / ((hi - lo) or 1.0), 0.0, 1.0)
            rgba = np.zeros((rows, cols, 4), np.uint8)
            rgba[..., :3] = lut[(np.nan_to_num(scaled) * (len(lut) - 1)).astype(np.intp)]
            rgba[..., 3] = np.where(np.isfinite(data), 255, 0)
        pixels = np.ascontiguousarray(rgba).tobytes()  # kept alive until the QImage is copied
        image = QtGui.QImage(pixels, cols, rows, 4 * cols, QtGui.QImage.Format.Format_RGBA8888).copy()
        x0, y0, w, h = self._rect
        if self.plot.vb.state["aspectLocked"] and w > 0 and h > 0:
            aspect = self.shown_aspect()  # the proportions displayed (no rounding of the on-screen size)
        else:
            shown = self.mapFromScene(self.image.mapRectToScene(self.image.boundingRect())).boundingRect()
            aspect = shown.width() / shown.height() if shown.height() > 0 else cols / rows
        width, height = float(cols), float(rows)
        if width / height < aspect:
            width = height * aspect
        else:
            height = width / aspect
        factor = max(1.0, min_size / max(width, height))
        smooth = self._interpolation != "none"
        image = image.scaled(round(width * factor), round(height * factor),
                             QtCore.Qt.AspectRatioMode.IgnoreAspectRatio,
                             QtCore.Qt.TransformationMode.SmoothTransformation if smooth
                             else QtCore.Qt.TransformationMode.FastTransformation)
        bar = scale_bar and self._scale_bar_shown()  # copied and saved as it is shown
        texts = scale_bar and bool(self._draw_style.texts)
        contours = scale_bar and self._draw_style.contours.show  # (with axes: the lines drawn by the view)
        lattices = scale_bar and self._lattices_shown()  # (Process ▸ Lattice: saved and copied as shown)
        overlays = scale_bar and bool(self.overlay_painters) and not any(self._log)
        if bar or texts or contours or lattices or overlays or (marks and self.mark_painters):
            image = image.convertToFormat(QtGui.QImage.Format.Format_ARGB32)
            painter = QtGui.QPainter(image)
            painter.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing)
            rect = QtCore.QRectF(0, 0, image.width(), image.height())
            scale = image.width() / max(1.0, self.shown_size().width())  # (as large as on screen, on the picture)
            if contours:
                self.paint_contours(painter, rect, scale)
            if lattices:
                self.paint_lattices(painter, rect, scale)
            if overlays:
                self.paint_overlays(painter, rect, scale)
            if marks:
                self.paint_marks(painter, rect, scale)
            if bar:
                self.paint_scale_bar(painter, rect)
            if texts:
                self.paint_texts(painter, rect, scale)
            painter.end()
        return image

    def paint_marks(self, painter: QtGui.QPainter, rect: QtCore.QRectF, scale: float = 1.0) -> None:
        """The marks of :attr:`mark_painters` over the map drawn in ``rect`` (painter units); ``scale``: pixels of the
        picture per pixel of the screen."""
        for paint in self.mark_painters:
            paint(self, painter, rect, scale)

    def _lattices_shown(self) -> bool:
        """A lattice is on the map (Process ▸ Lattice), on linear axes (on a log10 axis it would mean nothing)."""
        return self.lattices.drawn() and not any(self._log)

    def paint_lattices(self, painter: QtGui.QPainter, rect: QtCore.QRectF, scale: float = 1.0) -> None:
        """The lattices shown (Process ▸ Lattice) over the map drawn in ``rect`` (painter units), without their
        handles; ``scale``: pixels of the picture per pixel of the screen."""
        if self._lattices_shown():
            self.lattices.paint(painter, rect, scale)

    def paint_overlays(self, painter: QtGui.QPainter, rect: QtCore.QRectF, scale: float = 1.0) -> None:
        """The drawings of :attr:`overlay_painters` over the map drawn in ``rect`` (painter units; on linear axes);
        ``scale``: pixels of the picture per pixel of the screen."""
        if not any(self._log):
            for paint in self.overlay_painters:
                paint(self, painter, rect, scale)

    def paint_scale_bar(self, painter: QtGui.QPainter, rect: QtCore.QRectF) -> None:
        """The scale bar, as shown, over the map drawn in ``rect`` (painter units)."""
        if self.scale_bar is not None and not any(self._log):
            paint_scale_bar(painter, rect, self._rect[2], self._labels["x"][1], self.scale_bar)

    def _scale_bar_shown(self) -> bool:
        """The scale bar is on the image: shown, and no axis on a log10 scale (its length would mean nothing)."""
        return self.scale_bar is not None and self.scale_bar.show and not any(self._log)

    def vector_map(self, marks: bool = False) -> tuple[list, tuple[int, int], QtGui.QImage]:
        """Copy Enhanced Metafile of a map: the map alone at its on-screen size, as SVG pieces — the map a picture
        (the colours, contrast and interpolation shown), its scale bar and the texts written on it vector graphics
        over it (a line, ticks, its length as text) —, their size and the same as a bitmap (see
        :func:`.clipboard.copy_vector`); ``marks``: with the marks of :attr:`mark_painters` as vector graphics too."""
        shown = self.shown_size()
        width, height = max(1, round(shown.width())), max(1, round(shown.height()))

        def overlay(painter: QtGui.QPainter, rect: QtCore.QRectF) -> None:
            self.paint_contours(painter, rect)
            self.paint_lattices(painter, rect)  # (vector graphics too)
            self.paint_overlays(painter, rect)
            if marks:
                self.paint_marks(painter, rect)
            self.paint_scale_bar(painter, rect)
            self.paint_texts(painter, rect)

        parts = picture_parts(self.map_image(scale_bar=False), width, height, overlay, dpi=portable.FIGURE_DPI)
        return parts, (width, height), self.map_image(marks=marks)

    @contextlib.contextmanager
    def vector_picture(self):
        """Meanwhile (a vector copy of the plot with its axes: Copy Enhanced Metafile With Scale) the map is drawn as
        the picture of :meth:`map_image` — its interpolation as on screen, at least
        :data:`MAP_COPY_MIN_SIZE` pixels — instead of one picture pixel per data point."""
        if self._data is None:
            yield
            return
        picture = QtGui.QPixmap.fromImage(self.map_image(scale_bar=False))
        item = QtWidgets.QGraphicsPixmapItem(picture)
        x0, y0, w, h = self._in_view(self._rect)
        transform = QtGui.QTransform()
        transform.translate(x0, y0 + h)  # (the picture's first row on top: Y of the view points up)
        transform.scale(w / picture.width(), -h / picture.height())
        item.setTransform(transform)
        item.setZValue(self.image.zValue())
        self.plot.vb.addItem(item, ignoreBounds=True)
        self.image.setVisible(False)
        true_item = self._true_item if self._true_item is not None and self._true_item.isVisible() else None
        if true_item is not None:  # (the picture of map_image has its natural colours)
            true_item.setVisible(False)
        try:
            yield
        finally:
            self.image.setVisible(True)
            if true_item is not None:
                true_item.setVisible(True)
            self.plot.vb.removeItem(item)

    def copy_areas(self) -> tuple[QtCore.QRect, QtCore.QRect | None]:
        """The parts of the viewport that Copy Enhanced Metafile With Scale (the map with its axes, numbers and labels)
        and Copy Scale Bar (the colour bar with its numbers and label; None when it is hidden) copy: each around what
        it draws, both from the same top to the same bottom — pasted side by side with their tops aligned, the bar is
        level with the map."""
        plot = drawn_rect(self, [self.colorbar])
        if not self._colorbar_shown:
            return plot, None
        bar = drawn_rect(self, other_items(self, self.colorbar))
        top, bottom = min(plot.top(), bar.top()), max(plot.bottom(), bar.bottom())
        return (QtCore.QRect(plot.left(), top, plot.width(), bottom - top + 1),
                QtCore.QRect(bar.left(), top, bar.width(), bottom - top + 1))

    def vector_plot(self) -> tuple[list, tuple[int, int], QtGui.QImage]:
        """Copy Enhanced Metafile With Scale of a map: the map with its axes (frame, ticks, numbers, labels) and its
        scale bar as shown, without the colour bar (Copy Scale Bar copies it) — the SVG pieces of the first part of
        :meth:`copy_areas`, their size and the same as a bitmap (see :func:`.clipboard.copy_vector`)."""
        area = self.copy_areas()[0]
        with self.vector_picture():
            return view_vector(self, area, leave_out=[self.colorbar])

    def set_scale_bar(self, settings: ScaleBarSettings | None) -> None:
        """The scale bar on the image (None: none, e.g. a map whose X and Y are not lengths)."""
        self.scale_bar = settings
        if settings is not None and self._scale_bar_item is None:
            self._scale_bar_item = ScaleBarItem(self)
            self.plot.vb.addItem(self._scale_bar_item, ignoreBounds=True)
        if self._scale_bar_item is not None:
            self._scale_bar_item.setVisible(self._scale_bar_shown())
            self._scale_bar_item.prepareGeometryChange()
            self._scale_bar_item.update()

    def shown_size(self) -> QtCore.QSizeF:
        """Size of the map on screen, in pixels (used for the metafile copy)."""
        shown = self.mapFromScene(self.image.mapRectToScene(self.image.boundingRect())).boundingRect()
        return QtCore.QSizeF(max(shown.width(), 1), max(shown.height(), 1))

    def view_state(self) -> dict:
        """Contrast, zoom and colour bar (the colour map is kept by the window's combo box)."""
        (x0, x1), (y0, y1) = self.plot.vb.viewRange()
        state = {"levels": [float(v) for v in self.colorbar.levels()], "range": [[x0, x1], [y0, y1]],
                 "colorbar": self._colorbar_shown}
        if self.scale_bar is not None:
            state["scale_bar"] = self.scale_bar.to_dict()
        lattices = self.lattices.to_state()
        if lattices is not None:  # (Process ▸ Lattice: with the frame they were put on)
            state["lattices"] = lattices
        if self.colorbar.bar_style != ColourBarStyle():
            state["colorbar_style"] = self.colorbar.bar_style.to_dict()
        # (also the program's look when new maps get another one: a duplicate or a session keeps it)
        if self._draw_style != ImageDrawStyle() or saved_map_look() is not None:
            state["draw_style"] = self._draw_style.to_dict()
        return state

    def set_levels(self, lo: float, hi: float) -> None:
        """Colour-scale limits (numbered at the ends of the colour bar, see :meth:`.ContrastBar.set_range`)."""
        self.colorbar.set_range(lo, hi)

    def apply_view_state(self, state: dict) -> None:
        if "scale_bar" in state and self.scale_bar is not None:
            self.set_scale_bar(ScaleBarSettings.from_dict(state["scale_bar"]))
        if "lattices" in state and self._data is not None:  # (only on the frame they were put on)
            self.lattices.set_state(state["lattices"])
        if "colorbar" in state:
            self.set_colorbar_visible(bool(state["colorbar"]))
        if "colorbar_style" in state:
            self.set_colorbar_style(ColourBarStyle.from_dict(state["colorbar_style"]))
        if "draw_style" in state:  # (before the range: on a log10 axis the view's coordinates are logarithms)
            self.set_draw_style(ImageDrawStyle.from_dict(state["draw_style"]))
        if state.get("levels"):
            self.set_levels(*state["levels"])
        if state.get("range"):
            (x0, x1), (y0, y1) = state["range"]
            whole = np.allclose([x0, x1, y0, y1], self._whole_range(), rtol=0, atol=1e-6 * max(self._rect[2:]))
            if whole:
                self.show_whole_image()
            else:
                self._show_whole_image = False
                self.plot.vb.setRange(xRange=(x0, x1), yRange=(y0, y1), padding=0)

    def _whole_range(self) -> list[float]:
        x0, y0, w, h = self._view_rect()
        return [x0, x0 + w, y0, y0 + h]

    def set_image(self, data: np.ndarray, rect: tuple[float, float, float, float],
                  flip_rows: bool = True, keep_levels: bool = False,
                  levels: tuple[float, float] | None = None) -> None:
        """Show ``data`` (row 0 = top if ``flip_rows``) over ``rect`` = (x0, y0, w, h).

        The colour scale goes from the lowest to the highest value of ``data``
        (see :attr:`robust`; or ``levels``, e.g. those of a whole grid), unless ``keep_levels``.
        A new frame (first image, other size) is shown whole; a new map of the
        same frame (e.g. another bias of a grid) keeps the current zoom.
        """
        new_frame = self._data is None or tuple(rect) != tuple(self._rect)
        self._data, self._rect, self._flip_rows = data, rect, flip_rows
        if (self._log[0] and not self.log_possible("x")) or (self._log[1] and not self.log_possible("y")):
            self.set_draw_style(self._draw_style)  # (another frame: log10 axes only where its values are above 0)
        if new_frame and self._scale_bar_item is not None:
            self._scale_bar_item.prepareGeometryChange()  # its area: the image's
        self._show_array()
        x0, y0, w, h = rect
        self.set_axis_ranges((x0, x0 + w), (y0, y0 + h))
        if levels is None:
            levels = robust_levels(data) if self.robust else data_levels(data)
        self._auto_levels = tuple(levels)
        if not keep_levels:
            self.set_levels(*self._auto_levels)
        if new_frame or self._show_whole_image:
            self.show_whole_image()
        if new_frame:
            self._place_texts()

    def set_axis_ranges(self, x: tuple[float, float], y: tuple[float, float]) -> None:
        """Values at the ends of the X and Y axes (default: the image edges; a line map gives its first and last
        position and sweep value instead — the pixel centres —: the whole image is then shown from them, without the
        outer halves of its first and last pixels, so that the axes end on their numbered end ticks)."""
        self._ranges = (tuple(x), tuple(y))
        for side in SIDES:
            values, log = (x, self._log[0]) if DIRECTION_OF[side] == "x" else (y, self._log[1])
            self.plot.getAxis(side).set_data_range(*self._view_range(values, log))
        x0, y0, w, h = self._rect
        inside, edges = [], []
        for (low, high), start, size in ((sorted(x), x0, w), (sorted(y), y0, h)):
            image = sorted((start, start + size))
            span = image[1] - image[0]
            edges.append((image[0], span))
            if high - low > 0 and low >= image[0] - 1e-9 * span and high <= image[1] + 1e-9 * span:
                inside.append((low, high - low))
            else:  # (one point, or ends outside the image: its edges)
                inside.append((image[0], span))
        if np.allclose(inside, edges, rtol=1e-9, atol=0):
            axis_rect = None  # (the image's edges)
        else:
            axis_rect = (inside[0][0], inside[1][0], inside[0][1], inside[1][1])
        if axis_rect != self._axis_rect:
            self._axis_rect = axis_rect
            if self._data is not None and self._show_whole_image:
                self.show_whole_image()

    def set_aspect_locked(self, locked: bool, ratio: float = 1.0) -> None:
        """Locked: the image keeps its proportions on screen at any window size, ``ratio`` = screen pixels per unit
        along X ÷ per unit along Y — 1: the true X/Y proportions (X and Y in one unit), other values e.g. square data
        points for axes in other units (a line map: :meth:`.LineWindow._update_data`).  Not locked: the image is
        stretched over the plot area.  (With a log10 axis the image is stretched; the wish is kept for later.)"""
        self._aspect_wanted = (bool(locked), float(ratio))
        locked = locked and not any(self._log)
        state = self.plot.vb.state["aspectLocked"]
        if (locked and state and math.isclose(float(state), ratio, rel_tol=1e-9)) or (not locked and not state):
            return  # (unchanged: the zoom stays)
        self.plot.setAspectLocked(locked, ratio)
        if self._data is not None:
            self.show_whole_image()

    def shown_aspect(self) -> float:
        """Width ÷ height of the whole image as shown when its proportions are locked (:meth:`set_aspect_locked`)."""
        _x0, _y0, w, h = self._rect
        return self._aspect(w, h)

    def pixel_aspect(self) -> float:
        """Width ÷ height on screen of one data point: 1 when square — e.g. 0.5 for 512 points × 256 lines over a
        square frame —, and 1 when the proportions are not locked (the image stretched over the plot area).  The
        small pictures of the image's tools keep it (:func:`.image_tools.set_pixel_aspect`)."""
        if self._data is None or not self.plot.vb.state["aspectLocked"]:
            return 1.0
        rows, cols = np.shape(self._data)[:2]
        return self.shown_aspect() * rows / cols if rows and cols else 1.0

    def _aspect(self, w: float, h: float) -> float:
        """Width ÷ height on screen of ``w`` × ``h`` (axis units) when the proportions are locked."""
        ratio = self.plot.vb.state["aspectLocked"]
        return w / h * (float(ratio) if ratio else 1.0) if w > 0 and h > 0 else 1.0

    def set_labels(self, x: tuple[str, str], y: tuple[str, str], z: tuple[str, str]) -> None:
        self._labels = {"x": tuple(x), "y": tuple(y), "z": tuple(z)}
        self._show_titles()
        self.colorbar.set_quantity(*z)  # (or the label of its style)
        for callback in getattr(self, "after_draw_style", []):
            callback()

    def _show_titles(self) -> None:
        """The titles of the four axes: the window's (X or Y), or those of the Image drawn settings (their units
        kept), or none (the numbers keep their unit's prefix)."""
        for side in SIDES:
            name, unit = self._labels[DIRECTION_OF[side]]
            look = self._draw_style.axis(side)
            axis = self.plot.getAxis(side)
            axis.show_label = look.show_title
            set_axis_label(axis, name if look.title is None else look.title, unit)
            if not look.show_title:
                axis.showLabel(False)

    # ---------------------------------------------------- Image drawn settings
    def draw_style(self) -> ImageDrawStyle:
        """The look of the axes and the texts written on the map (Image drawn settings)."""
        return self._draw_style.copy()

    def apply_graph_colours(self, colours: "graph_colours.GraphColours") -> None:
        """The program's colours changed (the theme, View ▸ Theme ▸ Graph Colours) or a copy is made in other colours
        (:func:`.graph_colours.apply`): the colours on Auto of the map's background, axes and colour bar in
        ``colours`` — those of its own kept, nothing else changed."""
        self._graph_colours = colours
        style = self._draw_style
        background, line_colour, number_colour, title_colour = style.shown_colours(colours)
        self.setBackground(QtGui.QColor(*background))
        for side in SIDES:
            axis = self.plot.getAxis(side)
            pens = (QtGui.QPen(axis.pen()), QtGui.QPen(axis.tickPen()), QtGui.QPen(axis.textPen()))
            for pen, colour in zip(pens, (line_colour, line_colour, number_colour)):
                pen.setColor(QtGui.QColor(*colour))
            label_style = dict(axis.labelStyle)  # (pyqtgraph writes the pens' colour in it)
            axis.setPen(pens[0])
            axis.setTickPen(pens[1])
            axis.setTextPen(pens[2])
            label_style["color"] = QtGui.QColor(*title_colour).name()
            axis.labelStyle = label_style
            axis._updateLabel()
            axis.picture = None
        self.colorbar.set_axes_look(line_colour, number_colour, title_colour, style.unit_style)

    def set_draw_style(self, style: ImageDrawStyle) -> None:
        """The look of the map: for each of the four axes whether it is shown, its title and numbers, the numbered
        ticks (how many, or a spacing), whether its ends are numbered, the decimals and angle of the numbers, the small
        ticks and the side of the ticks (outside, inside, both, none); log10 scales (only where possible: an axis whose
        values are all above 0); the widths of the axis lines and ticks, the ticks' length; the colours of the lines,
        numbers and titles (and of the colour bar; on Auto: light on a dark background) and of the background around
        and behind the map (user's wish; as copied); the font of the numbers, titles and texts (and of the colour bar),
        the size of the numbers and of the titles, bold or italic titles, how the unit follows the title; the
        texts written on the map; and the Image size (the window fitted to it)."""
        style = style.copy()
        style.x.log = bool(style.x.log and self.log_possible("x"))
        style.y.log = bool(style.y.log and self.log_possible("y"))
        size_before = self._draw_style.image_size
        self._draw_style = style
        item = self.plot
        font = drawn_font(style.font_family, style.font_size)
        title_size = style.title_size if style.title_size > 0 else style.font_size
        # (Auto: the program's colours the map shows — light or dark with the theme —, or contrasting with a background
        # of its own)
        background, line_colour, number_colour, title_colour = style.shown_colours(graph_colours.of(self))
        self.setBackground(QtGui.QColor(*background))
        for side in SIDES:
            item.showAxis(side, style.shown.get(side, True))
            axis, look = item.getAxis(side), style.axis(side)
            line_pen, text_pen = (QtGui.QPen(pen) for pen in self._axis_pens[side])
            if line_colour is not None:
                line_pen.setColor(QtGui.QColor(*line_colour))
            if number_colour is not None:
                text_pen.setColor(QtGui.QColor(*number_colour))
            line_pen.setWidthF(style.line_width)
            line_pen.setCosmetic(True)
            axis.setPen(line_pen)
            ticks = QtGui.QPen(line_pen)
            ticks.setWidthF(style.tick_width)
            axis.setTickPen(ticks)
            axis.setTextPen(text_pen)
            # (< 0: into the image; 0: no ticks — and a plain line, the frame, without numbers either)
            length = int(style.tick_length) * {"in": -1, "none": 0}.get(look.tick_direction, 1)
            axis.setTicks([[]] if look.tick_direction == "none" and not look.show_numbers else None)
            log = getattr(style, DIRECTION_OF[side]).log
            axis.tick_step = look.step if not log else 0.0  # (a spacing takes the place of a number of ticks)
            axis.set_numbers(look.ticks if axis.tick_step <= 0 else 0, look.decimals)
            axis.number_ends = look.number_ends
            axis.minor_ticks = max(0, int(look.minor))
            small = look.minor or log  # (log10: 2 … 9 × the decades, small ticks)
            axis.setStyle(maxTickLevel=1 if small else 0, tickAlpha=255 if small else None, tickLength=length,
                          showValues=look.show_numbers)
            axis.ticks_both = look.tick_direction == "both"
            axis.setTickFont(font)
            set_text_angle(axis, look.angle)
            axis.unit_style = style.unit_style
            label_style = dict(self._label_styles[side])
            if title_size > 0:
                label_style["font-size"] = f"{portable.figure_pt(title_size):g}pt"  # (macOS: .portable)
            if style.font_family:
                label_style["font-family"] = style.font_family
            if style.bold_titles:
                label_style["font-weight"] = "bold"
            if style.italic_titles:
                label_style["font-style"] = "italic"
            if title_colour is not None:
                label_style["color"] = QtGui.QColor(*title_colour).name()
            axis.labelStyle = label_style
        self._show_titles()
        self.colorbar.set_font_family(style.font_family)
        self.colorbar.set_axes_look(line_colour, number_colour, title_colour, style.unit_style)
        log = (style.x.log, style.y.log)
        if log != self._log:
            self._log = log
            for side in SIDES:
                item.getAxis(side).setLogMode(log[0] if DIRECTION_OF[side] == "x" else log[1])
            locked, ratio = self._aspect_wanted
            self.plot.setAspectLocked(locked and not any(log), ratio)
            if self._data is not None:
                self._show_array()
                if self._ranges is not None:
                    self.set_axis_ranges(*self._ranges)
                self.set_scale_bar(self.scale_bar)
                self.show_whole_image()
        for side in SIDES:
            item.getAxis(side).picture = None
            item.getAxis(side).update()
        self._show_texts()
        self._show_contours()
        for callback in getattr(self, "after_draw_style", []):
            callback()
        if style.image_size is not None or size_before is not None:
            self._refit_timer.start()  # (the image at its size, or filling its room again)
        self._fit_window_later()  # (also when the axes take other room: other fonts, numbers...)

    # ------------------------------------------------- texts written on the map
    def _show_texts(self) -> None:
        """The texts of the Image drawn settings on the map, at their places on the image."""
        for text in self._text_items:
            self.plot.vb.removeItem(text)
        self._text_items = []
        for look in self._draw_style.texts:
            text = TextOnImage(look, self._draw_style.font_family)
            text.moved.connect(self._text_moved)
            text.removed.connect(self.remove_text)
            text.edit.connect(lambda item: QtCore.QTimer.singleShot(0, lambda: self.edit_text(item)))
            self.plot.vb.addItem(text, ignoreBounds=True)
            self._text_items.append(text)
        self._place_texts()

    def _place_texts(self) -> None:
        x0, y0, w, h = self._in_view(self._rect)  # (fractions of the image from its left and top edges)
        for text in self._text_items:
            text.setPos(QtCore.QPointF(x0 + text.look.x * w, y0 + (1.0 - text.look.y) * h))

    def _text_moved(self, text: TextOnImage) -> None:
        """A text dragged on the map: its new place kept (with the window)."""
        x0, y0, w, h = self._in_view(self._rect)
        if w and h:
            text.look.x, text.look.y = (text.pos().x() - x0) / w, 1.0 - (text.pos().y() - y0) / h

    def texts(self) -> list[TextOnImage]:
        """The texts written on the map (their items)."""
        return list(self._text_items)

    def remove_text(self, text: TextOnImage) -> None:
        """Delete on a text chosen on the map: it goes."""
        if text not in self._text_items:
            return
        self._text_items.remove(text)
        self._draw_style.texts = [look for look in self._draw_style.texts if look is not text.look]
        self.plot.vb.removeItem(text)

    def remove_chosen_text(self) -> bool:
        """The Delete key of the main window: the text chosen on the map (clicked) goes; False if none is chosen."""
        for text in self._text_items:
            if text.is_chosen():
                self.remove_text(text)
                return True
        return False

    def edit_text(self, text: TextOnImage) -> None:
        """A double click on a text on the map: change it (emptied: it goes)."""
        if text not in self._text_items:
            return
        new, ok = QtWidgets.QInputDialog.getText(self.window(), "Text on the image", "Text:", text=text.look.text)
        if not ok:
            return
        if not new.strip():
            self.remove_text(text)
            return
        text.look.text = new
        text.set_look(text.look, self._draw_style.font_family)

    def paint_texts(self, painter: QtGui.QPainter, rect: QtCore.QRectF, scale: float = 1.0) -> None:
        """The texts written on the map over the map drawn in ``rect`` (painter units; ``scale``: pixels of the picture
        per pixel of the screen), as on the screen."""
        for look in self._draw_style.texts:
            point = QtCore.QPointF(rect.left() + look.x * rect.width(), rect.top() + look.y * rect.height())
            paint_text(painter, point, look, self._draw_style.font_family, scale)

    def set_colormap(self, name: str, reverse: bool | None = None) -> None:
        """Colour map ``name``; ``reverse``: from the high end to the low end (None: unchanged)."""
        self._colormap = name
        if reverse is not None:
            self._reverse = reverse
        self.colorbar.setColorMap(get_colormap(name, self._reverse))

    def set_reversed(self, reverse: bool) -> None:
        self.set_colormap(self._colormap, reverse)

    def pixel_region(self, rect: QtCore.QRectF) -> list[int] | None:
        """[row0, row1, col0, col1] (ends excluded, row 0 = first data row) of the pixels touched by
        ``rect`` (axis units), or None if it misses the image."""
        if self._data is None:
            return None
        rect = rect.normalized()
        x0, y0, w, h = self._rect
        nrows, ncols = self._data.shape
        if not (w and h):
            return None
        col0 = max(0, math.floor((rect.left() - x0) / w * ncols))
        col1 = min(ncols, math.ceil((rect.right() - x0) / w * ncols))
        bottom0 = max(0, math.floor((rect.top() - y0) / h * nrows))      # counted from the bottom
        bottom1 = min(nrows, math.ceil((rect.bottom() - y0) / h * nrows))
        if col1 <= col0 or bottom1 <= bottom0:
            return None
        rows = (nrows - bottom1, nrows - bottom0) if self._flip_rows else (bottom0, bottom1)
        return [int(rows[0]), int(rows[1]), int(col0), int(col1)]

    def region_rect(self, region: list[int]) -> QtCore.QRectF:
        """The rectangle (axis units) covered by the pixels of ``region`` (see :meth:`pixel_region`)."""
        row0, row1, col0, col1 = region
        x0, y0, w, h = self._rect
        nrows, ncols = self._data.shape
        bottom0, bottom1 = (nrows - row1, nrows - row0) if self._flip_rows else (row0, row1)
        return QtCore.QRectF(x0 + col0 * w / ncols, y0 + bottom0 * h / nrows,
                             (col1 - col0) * w / ncols, (bottom1 - bottom0) * h / nrows)

    def pixel_coordinates(self, point: QtCore.QPointF) -> tuple[float, float]:
        """(row, col) of a position in axis units, in pixels: fractional, pixel centres at whole numbers,
        row 0 = the first row of :attr:`data` (the top of the picture)."""
        x0, y0, w, h = self._rect
        nrows, ncols = self._data.shape
        col = (point.x() - x0) / (w or 1.0) * ncols - 0.5
        from_bottom = (point.y() - y0) / (h or 1.0) * nrows - 0.5
        return nrows - 1 - from_bottom, col

    def view_fractions(self) -> tuple[float, float, float, float] | None:
        """The part of the map in view: (left, right, top, bottom) as fractions of its frame — 0 … 1 from its left and
        from its top edge (the first row of :attr:`data`) — e.g. for the 2D FFT window following its zoom (user's
        wish); None without a map."""
        if self._data is None:
            return None
        x0, y0, w, h = self._rect
        if not w or not h:
            return None
        (vx0, vx1), (vy0, vy1) = self.plot.vb.viewRange()
        (ax0, ay0), (ax1, ay1) = self._from_view(vx0, vy0), self._from_view(vx1, vy1)
        left, right = (ax0 - x0) / w, (ax1 - x0) / w
        low, high = (ay0 - y0) / h, (ay1 - y0) / h  # (from the bottom)
        return left, right, 1.0 - high, 1.0 - low

    def axis_position(self, row: float, col: float) -> QtCore.QPointF:
        """The position in axis units of (row, col) in pixels (the inverse of :meth:`pixel_coordinates`)."""
        x0, y0, w, h = self._rect
        nrows, ncols = self._data.shape
        return QtCore.QPointF(x0 + (col + 0.5) * w / ncols, y0 + (nrows - 1 - row + 0.5) * h / nrows)

    def _pixel_at(self, scene_pos) -> tuple[float, float, int, int] | None:
        if self._data is None or not self.plot.vb.sceneBoundingRect().contains(scene_pos):
            return None
        view = self.plot.vb.mapSceneToView(scene_pos)
        x, y = self._from_view(view.x(), view.y())  # (log10 axes: the values)
        x0, y0, w, h = self._rect
        nrows, ncols = self._data.shape
        col = int(math.floor((x - x0) / w * ncols)) if w else -1
        row_from_bottom = int(math.floor((y - y0) / h * nrows)) if h else -1
        row = nrows - 1 - row_from_bottom if self._flip_rows else row_from_bottom
        if 0 <= row < nrows and 0 <= col < ncols:
            return x, y, row, col
        return None

    def _on_mouse_moved(self, scene_pos) -> None:
        hit = self._pixel_at(scene_pos)
        if hit is None:
            self.hovered.emit(None)
        else:
            x, y, row, col = hit
            self.hovered.emit((x, y, row, col, float(self._data[row, col])))

    def _on_mouse_clicked(self, event) -> None:
        if isinstance(getattr(event, "currentItem", None), TextOnImage) and event.isAccepted():
            return  # a text written on the map chosen, not the pixel under it
        if (event.button() == QtCore.Qt.MouseButton.LeftButton and self._colorbar_shown and self._data is not None
                and self.colorbar.sceneBoundingRect().contains(event.scenePos())):
            # a double click on the colour bar (a single click and dragging its arrows: nothing): the Z scale control
            if event.double():
                QtCore.QTimer.singleShot(0, self.open_scale_dialog)
            return
        if getattr(getattr(event, "currentItem", None), "own_clicks", False) and event.isAccepted():
            return  # a click taken by an item on the map for itself (a cut of Multiple line cuts chosen)
        hit = self._pixel_at(event.scenePos())
        if hit is not None and event.button() == QtCore.Qt.MouseButton.LeftButton:
            self.clicked.emit(hit[2], hit[3])
        elif hit is not None and event.button() == QtCore.Qt.MouseButton.RightButton and not event.isAccepted():
            self.right_clicked.emit(hit[2], hit[3])

    def enable_arrow_keys(self, point) -> None:
        """The arrow keys move the point chosen on the map (a grid's point of the spectrum...) one pixel up, down,
        left or right as shown — once the map has the focus (clicked).  ``point()`` gives that point, (row, column)
        as :attr:`clicked` gives them (None: no point); the pixel next to it, within the map, is then clicked
        (:attr:`clicked`), as with the mouse."""
        self._arrow_point = point
        add_arrow_keys(self, self._arrow)

    def _arrow(self, dx: int, dy: int) -> None:
        point = self._arrow_point() if self._arrow_point is not None else None
        if point is None or self._data is None:
            return
        rows, cols = self._data.shape
        _x0, _y0, w, h = self._rect
        d_col = dx if w >= 0 else -dx  # (a frame of negative width: its columns from right to left)
        d_row = dy if h >= 0 else -dy  # rows from the bottom
        if self._flip_rows:  # (row 0 at the top: up is the row before)
            d_row = -d_row
        row, col = int(point[0]), int(point[1])
        new_row, new_col = min(max(row + d_row, 0), rows - 1), min(max(col + d_col, 0), cols - 1)
        if (new_row, new_col) != (row, col):  # (at the edge: stays)
            self.clicked.emit(new_row, new_col)

    def open_scale_dialog(self) -> bool:
        """The Z scale control window: the colour range typed in, or set with its own colour bar, and
        the look of the colour bar (ticks, decimals...); the map follows each change, Cancel puts it back.
        True if accepted."""
        from .image_tools import ZScaleDialog, set_pixel_aspect  # here: image_tools builds on the Qt widgets

        dialog = ZScaleDialog(self.data, self.colorbar.levels(), self._auto_levels, self._colormap, self._reverse,
                              self._labels["z"], apply=self.set_levels, parent=self.window(),
                              style=self.colorbar_style(), apply_style=self.set_colorbar_style)
        set_pixel_aspect(dialog, self.pixel_aspect())
        try:
            return dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted
        finally:
            dialog.deleteLater()


def axis_at(plot: QtWidgets.QGraphicsView, scene_pos) -> str | None:
    """The side ("left", "bottom", "right", "top") of the axis of ``plot`` shown at ``scene_pos`` — its line, ticks,
    numbers or title —, None for none (the colour bar of a map is not one: a double click on it sets the Z scale)."""
    if isinstance(plot, ImagePlot):
        if plot.colorbar.isVisible() and plot.colorbar.sceneBoundingRect().contains(scene_pos):
            return None
        item = plot.plot
    elif hasattr(plot, "getPlotItem"):
        item = plot.getPlotItem()
    else:
        return None
    for side in ("left", "bottom", "right", "top"):
        axis = item.getAxis(side)
        if axis.isVisible() and axis.sceneBoundingRect().contains(scene_pos):
            return side
    return None


class DataWindow(QtWidgets.QWidget):
    """Base class: a tab with the plot and a tab with the file information."""

    open_dataset = QtCore.Signal(object)  # ask the main window to open another dataset
    #: (dataset, display settings): a window to open with them — Create window of a cut, a QPI stack's cuts and
    #: transforms (the main window connects it)
    open_with_state = QtCore.Signal(object, dict)
    #: the plot that the tool bars and Edit ▸ Copy act on changed (a click on another plot, a tab)
    active_plot_changed = QtCore.Signal()
    #: a double click on an axis of a plot (its numbers or title): (the plot, the side "left", "bottom"...); the main
    #: window opens the drawn settings of that plot
    axis_double_clicked = QtCore.Signal(object, str)
    #: a double click on the legend of a graph of curves: (the plot, the curve whose entry it was on — its number in
    #: drawing order, -1: none); the main window opens Curve drawn settings at the legend, that name being edited
    legend_double_clicked = QtCore.Signal(object, int)
    #: a double click on a curve of a graph (its line or its symbols, user's wish): (the plot, the curve — its number in
    #: drawing order); the main window opens Curve drawn settings on the Curves tab at that curve
    curve_double_clicked = QtCore.Signal(object, int)
    #: Measure two points: its lines moved, or it stopped (a profile's line shows where they are on its image)
    measurement_moved = QtCore.Signal()
    #: Data readout turned off by Esc in the window (the main window's Data readout button follows)
    data_readout_ended = QtCore.Signal()
    #: the values shown on the map changed (channel, processing, relative Z, a grid's sweep value...): the profiles
    #: drawn on it follow
    displayed_changed = QtCore.Signal()
    #: (width, height) of the window when it is opened; the main window enlarges
    #: it if the controls need more room (see MainWindow.add_data_window).
    preferred_size = (640, 520)
    #: a workspace smaller than preferred_size: True shrinks the window as a whole (its aspect kept), False only
    #: the side that does not fit
    keep_aspect = False

    def __init__(self, dataset: SPMData, parent=None):
        super().__init__(parent)
        self.dataset = dataset
        self.setWindowTitle(dataset.name)  # subclasses add details with update_title()
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.setTabPosition(QtWidgets.QTabWidget.TabPosition.South)
        self.tabs.setDocumentMode(True)
        self.view = QtWidgets.QWidget()
        self.tabs.addTab(self.view, "Data")
        self.tabs.addTab(MetadataView(dataset), "Info")
        self.readout = QtWidgets.QLabel(" ")
        self.readout.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        # The processing applied to the displayed data, on top of the window (update_processing_label).
        self.processing_label = QtWidgets.QLabel()
        self.processing_label.setWordWrap(True)
        self.processing_label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)
        layout.addWidget(self.processing_label)  # filled by the subclasses (update_processing_label)
        layout.addWidget(self.tabs, 1)
        layout.addWidget(self.readout)
        self._plots: list[QtWidgets.QGraphicsView] = []
        self._clicked_plot: QtWidgets.QGraphicsView | None = None
        self.reversed_colours = False
        self.colormap_name = DEFAULT_COLORMAP  # the palette of the map (set_colormap)
        self.profile_count = 0  # profiles drawn on the map (they are numbered: "Profile 2 from …")
        self.curve_steps: list[dict] = []  # curve processing (derivative...), see apply_curve_steps
        # Measure two points (curve_tools.CurveMeasurement), Measure, Measure data (map_tools.MapMeasurement): owns
        # the read-out line
        self.measurement = None
        self.map_readout = None  # Data readout (map_tools.MapReadout): the cross on the maps' data point under the mouse
        self.tabs.currentChanged.connect(lambda _: self.active_plot_changed.emit())

    # ----------------------------------------------------------- curve processing
    #: True for windows whose spectra take curve processing steps (Curve tool bar ▸ Derivative...)
    supports_curve_steps = False

    def apply_curve_step(self, step: dict) -> None:
        """One more curve processing step (e.g. a derivative) on the spectra of this window.

        Raises ValueError (and keeps the previous steps) if the step is impossible,
        e.g. a derivative interval longer than the curves.
        """
        previous = list(self.curve_steps)
        try:
            self.set_curve_steps([*previous, dict(step)])
        except ValueError:
            self.set_curve_steps(previous)
            raise

    def undo_curve_step(self) -> None:
        if self.curve_steps:
            self.set_curve_steps(self.curve_steps[:-1])

    def set_curve_steps(self, steps: list[dict]) -> None:
        self.curve_steps = [dict(step) for step in steps]
        self._curve_steps_changed()

    def _curve_steps_changed(self) -> None:
        """Redraw after the curve processing changed (subclasses)."""

    def curve_steps_key(self) -> tuple:
        """The curve processing as a hashable value (for caches)."""
        return tuple(tuple(sorted(step.items())) for step in self.curve_steps)

    # ------------------------------------------------------------ lock-in calibration
    #: windows whose dI/dV signal can be re-gauged in siemens (their "Lock-in calibration" option)
    lockin_offered = True
    lockin: LockinOption | None = None
    _lockin_found: tuple | None = None  # (what was asked for, the calibration found or None)
    _lockin_dialog: LockinDialog | None = None

    def _make_lockin(self, kind: str, bias: bool = False, current: bool = False) -> LockinOption | None:
        """The window's "Lock-in calibration" option (:mod:`.lockin_dialog`; ``kind``: "curves" or "map"), None where
        it is not offered; its tick box shows only when the dataset has a dI/dV signal to calibrate."""
        if not self.lockin_offered:
            return None
        self.lockin = LockinOption(self, kind, bias, current)
        self.lockin.set_source(self.dataset.channels, self.dataset.info, self.dataset.metadata)
        self.lockin.changed.connect(self._lockin_changed)
        self.lockin.edit_requested.connect(lambda: self.edit_lockin(before={**self.lockin.state(), "on": False}))
        return self.lockin

    def edit_lockin(self, before: dict | None = None) -> LockinDialog | None:
        """The settings of the lock-in calibration in a window of their own (its tick box ticked, or Process ▸
        Lock-in Calibration): the data follow every change, OK keeps them, Cancel goes back to ``before`` (default:
        the calibration as it is).  None when the window has no dI/dV signal to calibrate."""
        if self.lockin is None or not self.lockin.has_signals():
            return None
        if self._lockin_dialog is not None:  # (already open)
            self._lockin_dialog.raise_()
            self._lockin_dialog.activateWindow()
            return self._lockin_dialog
        self._complete_lockin_setpoint()
        # no parent: the other windows stay usable and above it when clicked (user's wish)
        dialog = LockinDialog(self.lockin, self.dataset.name, self.lockin_calibration, None, before)
        dialog.finished.connect(lambda *_args: self._lockin_closed(dialog))
        self._lockin_dialog = dialog
        dialog.adjustSize()
        corner = self.mapToGlobal(QtCore.QPoint(self.width(), 0))  # beside the data window, on the screen
        screen = (self.screen() or QtWidgets.QApplication.primaryScreen()).availableGeometry()
        dialog.move(max(screen.left(), min(corner.x() + 8, screen.right() - dialog.width())),
                    max(screen.top(), min(corner.y(), screen.bottom() - dialog.height())))
        dialog.show()
        return dialog

    def _lockin_closed(self, dialog: LockinDialog) -> None:
        if self._lockin_dialog is dialog:
            self._lockin_dialog = None
        dialog.deleteLater()

    def _complete_lockin_setpoint(self) -> None:
        """A file without the setpoint: that of the spectra — the bias of their first point (where the feedback left
        the tip) and the current measured there —, looked for once (the settings window says where it comes from)."""
        option = self.lockin
        if option is None or option.setpoint_source or not option.has_signals():
            return
        settings = option.settings()
        bias, current = setpoint_from_curves(self._lockin_data(settings.signal).get("curves") or [])
        found = math.isfinite(bias) and math.isfinite(current)
        option.setpoint_source = "spectra" if found else "none"
        if found and not (math.isfinite(settings.setpoint_bias) and math.isfinite(settings.setpoint_current)):
            settings.setpoint_bias, settings.setpoint_current = bias, current

    def lockin_calibration(self) -> Calibration | None:
        """The calibration in use: None when the option is off or no calibration was found (its settings say why)."""
        panel = self.lockin
        if panel is None or not panel.active():
            return None
        self._complete_lockin_setpoint()
        settings = panel.settings()
        key = (repr(settings), id(self.dataset))
        if self._lockin_found is None or self._lockin_found[0] != key:
            data = self._lockin_data(settings.signal)
            try:
                calibration = find_calibration(settings, panel.units.get(settings.signal, ""), **data)
                panel.show_result(calibration, check=setpoint_check(calibration, settings, **data))
                remember(calibration, self.dataset.name)
            except ValueError as exc:
                calibration = None
                panel.show_result(None, str(exc))
            self._lockin_found = (key, calibration)
        return self._lockin_found[1]

    def _lockin_data(self, signal: str) -> dict:
        """The recorded data the calibration of ``signal`` is found from (subclasses): ``curves``, a list of (bias,
        signal, current or None) — a grid's or a line's averaged —, or a map's ``values``."""
        return {}

    def calibrated(self, name: str, data: np.ndarray, unit: str) -> tuple[np.ndarray, str]:
        """``data`` (in ``unit``) of channel ``name``: in siemens when it is the signal calibrated (recorded in its
        unit: not a copy of it already in S of a dataset saved processed), else as they are."""
        calibration = self.lockin_calibration()
        if calibration is None or name != calibration.signal or unit != calibration.unit:
            return data, unit
        return calibration.apply(data), "S"

    def lockin_text(self, name: str | None = None) -> str:
        """The calibration as written in the processing bar; "" without one (``name``: one of another channel)."""
        calibration = self.lockin_calibration()
        if calibration is None or (name is not None and name != calibration.signal):
            return ""
        return calibration.text()

    def calibrated_unit(self, name: str, unit: str) -> str:
        """The unit of channel ``name`` (recorded in ``unit``) as shown: "S" when it is the signal calibrated."""
        calibration = self.lockin_calibration()
        return "S" if calibration is not None and name == calibration.signal and unit == calibration.unit else unit

    def _apply_lockin_state(self, state: dict) -> None:
        """The calibration of a saved window (before its data are shown again)."""
        if self.lockin is not None:
            self.lockin.apply_state(state.get("lockin"))
            self._lockin_found = None

    def _lockin_changed(self) -> None:
        """Another calibration asked for: show the data again (subclasses)."""

    # ------------------------------------------------------- Bias auto offset correction
    #: windows whose bias axis can be corrected (their "Bias auto offset" tick box): curves, line, gate and grid
    #: spectroscopies
    x_offset_supported = False
    #: the correction as the processing bar writes it, before the shift of the bias (e.g. "… +9.136 µV")
    X_OFFSET_WORDS = "Bias auto offsetted by"
    x_offset_check: QtWidgets.QCheckBox | None = None
    _x_offset_found: tuple[float, str] | None = None  # (the current's zero, why none was), see found_x_offset
    x_offset_current = 0.0  # the offset of the recorded current taken off before its zero (see found_x_offset)

    def _make_x_offset_check(self, text: str) -> QtWidgets.QCheckBox | None:
        """The window's tick box of Bias auto offset correction (off at first), None where the window has none; once
        it is in the window's controls, :meth:`_show_x_offset_option` shows it where it is offered."""
        if not self.x_offset_supported:
            return None
        self.x_offset_check = QtWidgets.QCheckBox(text, self)  # (a parent: never a window of its own)
        self.x_offset_check.toggled.connect(self._x_offset_changed)
        return self.x_offset_check

    def x_offset_offered(self) -> bool:
        """Bias auto offset correction can be offered: data against a voltage, with their current (subclasses)."""
        return False

    def _offset_spectra(self) -> list[tuple[np.ndarray, np.ndarray, np.ndarray | None]]:
        """(bias, current, the dI/dV of the same sweep or None) of each current the bias offset is found from
        (subclasses)."""
        return []

    def _bias_corrected_before(self) -> str:
        """The correction the bias of the data had before this window (e.g. "Bias auto offsetted by +9.136 µV": data
        saved, or made by another window, against the corrected bias), "" for none (subclasses)."""
        return ""

    def found_x_offset(self) -> tuple[float, str]:
        """(the bias where the recorded current goes through zero — the mean of the sweep directions —, why none was
        found: "" when one was); cached for the window's dataset.  The current less the offset the file gives its
        amplifier, when the dI/dV agrees (:func:`.choose_current_offset`: near zero bias the conductance is low, an
        offset of 1 nA moves the zero by several µV); the offset taken: :attr:`x_offset_current`.  Data whose bias was
        corrected already: none (not shifted twice)."""
        if self._x_offset_found is None:
            self.x_offset_current = 0.0
            before = self._bias_corrected_before()
            if before:
                self._x_offset_found = (math.nan, f"the bias is corrected already ({before})")
                return self._x_offset_found
            spectra = self._offset_spectra()
            file_offset = header_number(self.dataset.metadata, *CURRENT_OFFSET_KEYS)
            self.x_offset_current = choose_current_offset(spectra, file_offset) if spectra else 0.0
            try:
                self._x_offset_found = (bias_offset([(x, i) for x, i, _didv in spectra], self.x_offset_current), "")
            except ValueError as exc:
                self._x_offset_found = (math.nan, str(exc))
        return self._x_offset_found

    def x_offset(self) -> float:
        """What is subtracted from the bias of every channel: the bias where the current goes through zero while
        Bias auto offset correction is on, else 0."""
        check = self.x_offset_check
        if check is None or not (check.isChecked() and self.x_offset_offered()):
            return 0.0
        offset = self.found_x_offset()[0]
        return offset if math.isfinite(offset) else 0.0

    def x_offset_text(self) -> str:
        """The correction as written in the processing bar, just the shift of the bias (user's wish), e.g. "Bias auto
        offsetted by +9.136 µV" for a current going through zero at −9.136 µV (the details: the tick box's tool
        tip)."""
        return f"{self.X_OFFSET_WORDS} {signed_quantity(-self.found_x_offset()[0], 'V')}"

    def x_offset_meta(self) -> dict:
        """``{X_OFFSET_META: the correction}`` for curves made of this window against its corrected bias (Create
        window, Average spectrum, Select points…): opened in a window of curves, they are not shifted again; ``{}``
        while the correction is off."""
        return {X_OFFSET_META: self.x_offset_text()} if self.x_offset() else {}

    def bias_plots(self) -> list[pg.PlotWidget]:
        """The graphs of curves against the bias (corrected by Bias auto offset correction; subclasses)."""
        return []

    def _x_offset_tip(self) -> str:
        """What the tick box does: its tool tip (subclasses)."""
        return "Bias auto offset correction: the bias axis shifted so that the current goes through zero at 0 V."

    def _show_x_offset_option(self) -> None:
        """The tick box: shown for data against a voltage with their current, usable when the current crosses zero
        (when it does not, its tool tip says why)."""
        check = self.x_offset_check
        if check is None:
            return
        self._x_offset_found = None
        offered = self.x_offset_offered()
        check.setVisible(offered)
        why = self.found_x_offset()[1] if offered else ""
        check.setEnabled(offered and not why)
        if offered and why and check.isChecked():
            check.setChecked(False)
        why_not = f"Not available here: {why}." if offered and why else ""
        check.setToolTip(f"{self._x_offset_tip()}\n{why_not}".strip())

    def _apply_x_offset_state(self, state: dict) -> None:
        """The correction on or off as a saved window had it (before its data are shown again; off where it cannot
        be)."""
        check = self.x_offset_check
        if check is None:
            return
        check.blockSignals(True)
        check.setChecked(bool(state.get("x_offset")) and check.isEnabled() and self.x_offset_offered())
        check.blockSignals(False)

    def _x_offset_changed(self, *_args) -> None:
        """On or off: the data against the bias as corrected, or as recorded (subclasses)."""

    @staticmethod
    def _show_whole_x(plot: pg.PlotWidget) -> None:
        """A graph's X axis on its curves (their bias moved), unless its Curve drawn settings fix the X range."""
        style = getattr(plot, "curve_style", None)
        if style is None or style.scale["x"].mode == "auto":
            plot.getPlotItem().enableAutoRange(axis="x", enable=True)

    # ------------------------------------------- representation settings
    def apply_representation(self, settings: "representation.RepresentationSettings") -> None:
        """New File ▸ Settings: redraw what depends on them (interpolation...)."""
        for plot in self._plots:
            if isinstance(plot, ImagePlot):
                plot.set_interpolation(settings.interpolation)

    def plot_kind(self, plot: QtWidgets.QGraphicsView | None = None) -> str:
        """"image" for a map (image, grid or line map), "curve" for a graph of curves."""
        plot = self.active_plot() if plot is None else plot
        return "image" if isinstance(plot, ImagePlot) else "curve"

    # -------------------------------------------------------------- title
    def title_details(self) -> str:
        """Shown after the file name in the title bar (e.g. the image size); "" for nothing."""
        return ""

    def update_title(self) -> None:
        details = self.title_details()
        self.setWindowTitle(f"{self.dataset.name} — {details}" if details else self.dataset.name)

    def rename(self, name: str) -> None:
        """Window ▸ Rename Window (user's wish): the window and its data named ``name`` (its title, the windows made
        from it, sessions and saved files; the file it was read from is not touched)."""
        self.dataset = dataclasses.replace(self.dataset, name=str(name))
        self.update_title()
        if hasattr(self, "tabs") and self.tabs.count() > 1:
            self.refresh_info()

    def refresh_info(self) -> None:
        """The Info tab again, for a dataset that changed (e.g. a profile whose line moved)."""
        current = self.tabs.currentIndex()
        old = self.tabs.widget(1)
        self.tabs.removeTab(1)
        old.deleteLater()
        self.tabs.insertTab(1, MetadataView(self.dataset), "Info")
        self.tabs.setCurrentIndex(current)

    # ------------------------------------------------------------ colours
    def set_colours_reversed(self, reverse: bool) -> None:
        """Reverse the colours of the map (Process ▸ Reverse, browser option)."""
        self.reversed_colours = bool(reverse)
        plot = self.map_plot()
        if plot is not None:
            plot.set_reversed(self.reversed_colours)
        self.update_processing_label()

    # ---------------------------------------------------------------- copying
    def register_plots(self, *plots: QtWidgets.QGraphicsView) -> None:
        """Declare the plots of this window (the first one is the main plot).  Graphs of curves get the look saved
        for new graphs, if one was (Curve drawn settings ▸ Set as default for new graphs), maps the look saved for
        new maps (Image drawn settings ▸ Set as default for new maps)."""
        default, map_look = saved_default(), saved_map_look()
        for plot in plots:
            self._plots.append(plot)
            plot.viewport().installEventFilter(self)
            clicked = getattr(plot.scene(), "sigMouseClicked", None)
            if clicked is not None:
                clicked.connect(lambda event, p=plot: self._on_plot_clicked(p, event))
            if isinstance(plot, ImagePlot):
                if map_look is not None:
                    plot.set_draw_style(map_look)
            elif default is not None:
                apply_style(plot, default, resize=False)

    def _on_plot_clicked(self, plot: QtWidgets.QGraphicsView, event) -> None:
        """A double click on an axis of ``plot``: axis_double_clicked; on a curve of a graph (user's wish):
        curve_double_clicked — after the click, as the colour bar's Z scale control on a double click: the dialog does
        not open inside the mouse event.  (On its legend: seen by :meth:`eventFilter` — pyqtgraph's legend keeps
        double clicks.)"""
        if event.button() != QtCore.Qt.MouseButton.LeftButton or not event.double() or event.isAccepted():
            return  # (a text or an arrow double-clicked on the axis: edited instead)
        if legend_entry_at(plot, event.scenePos()) is not None:
            return
        side = axis_at(plot, event.scenePos())
        if side is None:
            curve = curve_at(plot, event.scenePos())
            if curve is not None:
                event.accept()
                self._choose_plot(plot)
                QtCore.QTimer.singleShot(0, self, lambda: self.curve_double_clicked.emit(plot, curve))
            return
        event.accept()
        self._choose_plot(plot)
        QtCore.QTimer.singleShot(0, self, lambda: self.axis_double_clicked.emit(plot, side))

    def _choose_plot(self, plot: QtWidgets.QGraphicsView) -> None:
        """``plot`` the one the tool bars act on (clicked)."""
        if plot is not self._clicked_plot:
            self._clicked_plot = plot
            self.active_plot_changed.emit()

    def eventFilter(self, watched, event) -> bool:
        kind = event.type()
        if kind in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonDblClick):
            for plot in self._plots:
                if watched is not plot.viewport():
                    continue
                self._choose_plot(plot)
                left = event.button() == QtCore.Qt.MouseButton.LeftButton
                if kind == QtCore.QEvent.Type.MouseButtonDblClick and left:
                    # a double click on the legend of a graph of curves: legend_double_clicked — seen here, as
                    # pyqtgraph's legend takes double clicks for itself (the scene's click signal never gets them)
                    scene = plot.mapToScene(event.position().toPoint())
                    curve = legend_entry_at(plot, scene)
                    if curve is not None:
                        undo_sample_click(plot, scene)  # (its first click hid the curve, on its line)
                        QtCore.QTimer.singleShot(0, self, lambda p=plot, k=curve: self.legend_double_clicked.emit(p, k))
        return super().eventFilter(watched, event)

    def map_plot(self) -> "ImagePlot | None":
        """The window's map (image, grid or line map) — for Edit ▸ Copy Scale Bar."""
        return next((p for p in self._plots if isinstance(p, ImagePlot)), None)

    def main_plot_widget(self) -> QtWidgets.QWidget | None:
        """The window's data plot — what View ▸ Grid Workspace ▸ Show only the data plots shows alone (user's wish):
        its map (a grid's, a line's, a QPI stack's — not their spectra, cuts or 3D views), else its first graph."""
        plot = self.map_plot()
        if plot is None and self._plots:
            plot = self._plots[0]
        return plot

    def set_colormap(self, name: str) -> None:
        """The palette of the window's map — chosen with Image tool bar ▸ Palette setting (the windows have
        no colour box of their own); shown again even if unchanged (the palette may have been edited)."""
        self.colormap_name = name
        plot = self.map_plot()
        if plot is not None:
            plot.set_colormap(name)

    def picture_view(self) -> QtWidgets.QWidget | None:
        """A 3D view that Edit ▸ Copy and File ▸ Save As (pictures) take instead of the plot, when it is the one in use
        (it has ``picture()`` and ``picture_at(width, height)``); None: the plot clicked last."""
        return None

    def active_plot(self) -> QtWidgets.QGraphicsView | None:
        """The plot that Edit ▸ Copy acts on: the one clicked last, else the main plot."""
        if self._clicked_plot is not None and self._clicked_plot.isVisible():
            return self._clicked_plot
        return next((p for p in self._plots if p.isVisible()), self._plots[0] if self._plots else None)

    def data_text(self, plot: QtWidgets.QGraphicsView, digits: int = 6, header: bool = True) -> tuple[str, str]:
        """Numbers shown in ``plot`` as tab-separated text, and a short description.

        ``header``: a first line with the column names and units for curves
        (files); Edit ▸ Copy Data Matrix asks for the numbers only.  Maps never
        have a header line.
        """
        raise NotImplementedError

    # ------------------------------------------------------ saving (File ▸ Save As)
    def processing_steps(self) -> list[str]:
        """The processing applied to the displayed data (e.g. ``["plane subtracted"]``).

        **When you add a processing option to a window, list it here and apply
        it in** :meth:`processed_dataset`.
        """
        return []

    def processed_dataset(self) -> tuple[SPMData, dict]:
        """The dataset with this window's processing applied to its data, and the
        display settings that show it (File ▸ Save As ▸ SPM processed data).

        The window's own dataset is never changed.
        """
        return self.dataset, self.view_state()

    def display_notes(self) -> list[str]:
        """Display options that change the look but not the data (e.g. reversed colours)."""
        return ["reversed colours"] if self.reversed_colours else []

    def processing_text(self) -> str:
        """The processing steps in the order applied, e.g. "plane subtracted → plane subtracted"."""
        return " → ".join(self.processing_steps())

    def earlier_processing(self) -> str:
        """Processing the data had before this window got them (e.g. curves of a .wsxm session)."""
        return str(self.dataset.info.get("Processed before", ""))

    def update_processing_label(self) -> None:
        """Show the processing applied, in order, on top of the window (call it after every change).  When the text
        takes more (or fewer) lines, the window grows (or shrinks) by as much: its graphs keep their size
        (:meth:`_keep_graph_size`)."""
        before = self._processing_height()
        steps, notes, earlier = self.processing_steps(), self.display_notes(), self.earlier_processing()
        parts = ([f"<b>Processed before:</b> {earlier}"] if earlier else []) + \
                ([f"<b>Processing:</b> {self.processing_text()}"] if steps else [])
        text = "  ·  ".join(parts) or "No processing: data as read from the file"
        if notes:
            text += "  ·  <b>Display:</b> " + ", ".join(notes)
        self.processing_label.setText(text)
        if steps or notes or earlier:
            self.processing_label.setStyleSheet(
                "QLabel { background: #fff4d6; color: #503000; border: 1px solid #e8c879; padding: 2px 6px; }")
        else:
            self.processing_label.setStyleSheet(
                "QLabel { background: #f2f2f2; color: #555; border: 1px solid #ddd; padding: 2px 6px; }")
        self._keep_graph_size(before)

    def _processing_height(self) -> int:
        """The height the processing bar needs at its present width (its text wrapped)."""
        label = self.processing_label
        width = label.width()
        return label.heightForWidth(width) if width > 0 and label.hasHeightForWidth() else label.sizeHint().height()

    def _keep_graph_size(self, before: int) -> None:
        """The processing bar needs a height other than ``before`` (more steps: more lines): the window grows or
        shrinks by the difference, so that its graphs (and maps) keep their size instead of being squeezed (user's
        wish).  A window that would grow past the bottom of the workspace moves up (not above its top).  Not for a
        window maximized, minimized or not shown yet."""
        frame = self.parentWidget()
        if (not isinstance(frame, QtWidgets.QMdiSubWindow) or not self.isVisible() or frame.isMaximized()
                or frame.isMinimized() or self.processing_label.width() <= 0):
            return
        change = self._processing_height() - before
        if change == 0:
            return
        geometry = frame.geometry()
        height = max(frame.minimumSizeHint().height(), geometry.height() + change)
        top = geometry.top()
        area = frame.mdiArea()
        if area is not None and change > 0 and top + height > area.viewport().height():
            top = max(0, area.viewport().height() - height)
        frame.setGeometry(geometry.left(), top, geometry.width(), height)

    def export_details(self, plot: QtWidgets.QGraphicsView) -> dict[str, str]:
        """What a saved plot shows, for the header of data files (File ▸ Save As)."""
        ds = self.dataset
        details = {"Source file": str(ds.source_path), "Format": ds.source_format}
        if self.processing_steps():
            details["Processing"] = self.processing_text()
        title = getattr(getattr(plot, "plotItem", None), "titleLabel", None)
        if title is not None and title.isVisible() and title.text:
            details["Plot"] = title.text
        return details

    # ---------------------------------------------------- display settings
    def view_state(self) -> dict:
        """Display settings (channel, colours, contrast, zoom...) as JSON-compatible values.

        Copied with the window, so that Edit ▸ Paste (also in another running
        copy of the program) opens an identical window.  Subclasses add their
        settings to this dictionary and restore them in :meth:`apply_view_state`.
        """
        state = {"tab": self.tabs.currentIndex()}
        styles = {str(k): plot.curve_style.to_dict() for k, plot in enumerate(self._plots)
                  if getattr(plot, "curve_style", None) is not None}
        if styles:  # Curve drawn settings of the graphs of curves
            state["curve_styles"] = styles
        places = {str(k): place for k, plot in enumerate(self._plots)
                  if not isinstance(plot, ImagePlot) and (place := legend_place(plot)) is not None}
        if places:  # legends moved by hand (dragged, arrow keys): there again
            state["legend_places"] = places
        if self.lockin is not None and self.lockin.has_signals():
            state["lockin"] = self.lockin.state()
        if self.x_offset_check is not None and self.x_offset_check.isChecked():
            state["x_offset"] = True
        if self.map_readout is not None:
            state["data_readout"] = True
        return state

    def apply_view_state(self, state: dict) -> None:
        self.tabs.setCurrentIndex(state.get("tab", 0))
        for key, data in state.get("curve_styles", {}).items():
            k = int(key)
            if 0 <= k < len(self._plots) and not isinstance(self._plots[k], ImagePlot):
                apply_style(self._plots[k], CurveStyle.from_dict(data))
        places = state.get("legend_places")
        for key, place in (places.items() if isinstance(places, dict) else ()):  # (after the styles: their Place)
            k = int(key) if str(key).isdigit() else -1
            if 0 <= k < len(self._plots) and not isinstance(self._plots[k], ImagePlot) and isinstance(place, dict):
                set_legend_place(self._plots[k], place)
        self.set_data_readout(bool(state.get("data_readout", False)))

    def curve_plots(self) -> list[pg.PlotWidget]:
        """The graphs of curves of this window (Curve drawn settings)."""
        return [plot for plot in self._plots if not isinstance(plot, ImagePlot)]

    def map_plots(self) -> list["ImagePlot"]:
        """The maps of this window (Image drawn settings ▸ OK to all)."""
        return [plot for plot in self._plots if isinstance(plot, ImagePlot)]

    # ------------------------------- Data readout, Measure data (Image tool bar; .map_tools)
    def set_data_readout(self, on: bool) -> None:
        """Image tool bar ▸ Data readout on or off: on every map of the window, a cross on the data point under the
        mouse with its values (:class:`.map_tools.MapReadout`)."""
        from .map_tools import MapReadout  # (here: it builds on the maps of this module)

        if on and self.map_readout is None and self.map_plots():
            MapReadout(self)
        elif not on and self.map_readout is not None:
            self.map_readout.remove()

    def map_sample(self, plot: "ImagePlot", row: int, col: int) -> dict | None:
        """The data point (``row``, ``col``) of the map ``plot`` (row 0: its top row) as shown, for Data readout and
        Measure data: "x", "y" — (name, unit, value) of the map's axes at the point's centre —, "z" — (name, unit,
        value) of the map there —, "pos": where it is drawn (axis values), "extra": more (name, unit, value) (e.g. a
        second gate axis), "index": its indices to show.  None off the map.  The windows whose axes are not the
        map's own (a gate map: its gate voltages) give theirs."""
        data = plot.data
        if data is None:
            return None
        rows, cols = data.shape[:2]
        if not (0 <= row < rows and 0 <= col < cols):
            return None
        point = plot.axis_position(row, col)
        labels = plot.labels
        z_name, z_unit = labels["z"]
        return {"x": (*labels["x"], point.x()), "y": (*labels["y"], point.y()),
                "z": (z_name or "Value", z_unit, float(data[row, col])), "pos": (point.x(), point.y()),
                "extra": [], "index": (int(row), int(col))}

    def measure_slope(self) -> tuple[str, str] | None:
        """Measure data: the slope it gives, as (the axis over, the axis under) — ("y", "x"): ΔY/ΔX —, whatever the
        units (a gate map: ΔBias/ΔGate, a lever arm); None (the default): the distance and its direction when X and
        Y are in one unit (a frame), else ΔY/ΔX."""
        return None

    # --------------------------------------------- profiles (Image tool bar ▸ Profile)
    def own_axes(self) -> list[Axis]:
        """The map's own axes (X, Y; e.g. Bias against Line), with the values of the pixel centres; [] for a frame
        in lengths or pixels."""
        return []

    def profile_signal(self) -> tuple[str, str]:
        """(the signal shown on the map, as named in a profile's Info; the sweep direction of the profile's curve)."""
        return self.displayed_quantity()[0], ""

    def profile_notes(self) -> list[str]:
        """What a profile notes about the map shown, besides its processing (e.g. relative Z, a grid's sweep value)."""
        return []

    def _profile_distance(self, points: list[QtCore.QPointF]) -> str:
        """How the distance along a profile is measured: "x" / "y" (a map with its own axes: a horizontal /
        vertical line of two points, against that axis), "length" (in the unit of X and Y) or "pixels" (X and Y in
        different units)."""
        axes = self.own_axes()
        if not axes:
            return "length"
        if len(points) == 2 and points[0].y() == points[1].y():
            return "x"
        if len(points) == 2 and points[0].x() == points[1].x():
            return "y"
        return "length" if axes[0].unit == axes[1].unit else "pixels"

    def profile_positions(self, points: list[QtCore.QPointF]) -> tuple[np.ndarray, np.ndarray]:
        """X and Y (axis units) of the points of the profile along ``points`` (see :meth:`profile_dataset`)."""
        plot = self.map_plot()
        pixels = [plot.pixel_coordinates(p) for p in points]
        xs, ys = [], []
        for k, (a, b, pa, pb) in enumerate(zip(points, points[1:], pixels, pixels[1:])):
            n = profile_points(pa, pb)
            x, y = np.linspace(a.x(), b.x(), n), np.linspace(a.y(), b.y(), n)
            xs.append(x if k == 0 else x[1:])
            ys.append(y if k == 0 else y[1:])
        return np.concatenate(xs), np.concatenate(ys)

    def profile_dataset(self, points, number: int = 1, options: ProfileOptions | None = None) -> SpectrumData | None:
        """Profile: the values shown on the map (processing and relative Z included) along the line through
        ``points`` (axis units; two points, or more for a line of several segments), interpolated between pixels,
        one point per pixel crossed, as a curve "Profile n from …" against the distance from the first point.  A
        map with its own axes (e.g. Bias against Line, a line spectroscopy) gives a horizontal line against its X
        quantity and a vertical one against its Y quantity.  ``options`` (default: Settings ▸
        Profile): with an influence radius each point takes the maximum / minimum / average of the pixels within the
        radius (the pixels taken are listed in ``metadata["Profile line"]["selected"]``).  None if the line misses
        the map (Multiple profile)."""
        points = [QtCore.QPointF(p) for p in points]
        options = options or profile_options()
        ds = self.dataset
        plot = self.map_plot()
        pixels = [plot.pixel_coordinates(p) for p in points]
        values, chosen, counts = polyline_profile(plot.data, pixels, options)
        if not np.isfinite(values).any():
            return None
        axes = self.own_axes()
        mode = self._profile_distance(points)
        _frame, unit = self.frame()
        if axes:
            unit = axes[0].unit
        if mode in ("x", "y"):  # along one of the map's own quantities
            along = axes[0 if mode == "x" else 1]
            first, last = (points[0].x(), points[1].x()) if mode == "x" else (points[0].y(), points[1].y())
            x = Axis(name=along.name, unit=along.unit, values=np.linspace(first, last, len(values)))
            length = abs(last - first)
        else:
            if mode == "pixels":  # the distance of quantities in other units: in pixels
                unit = "px"
                lengths = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pixels, pixels[1:])]
            else:
                lengths = [math.hypot(b.x() - a.x(), b.y() - a.y()) for a, b in zip(points, points[1:])]
            distances, offset = [], 0.0
            for k, (n, segment) in enumerate(zip(counts, lengths)):
                d = offset + np.linspace(0.0, segment, n)
                distances.append(d if k == 0 else d[1:])
                offset += segment
            x = Axis(name="Distance", unit=unit, values=np.concatenate(distances))
            length = offset
        signal, direction = self.profile_signal()
        name, value_unit = self.displayed_quantity()
        units = (axes[0].unit, axes[1].unit) if axes else (self.frame()[1],) * 2
        where = lambda p: f"({format_quantity(p.x(), units[0], 5)}, {format_quantity(p.y(), units[1], 5)})"  # noqa: E731
        earlier = " → ".join(t for t in (self.earlier_processing(), self.processing_text()) if t)
        earlier = "; ".join(t for t in (earlier, *self.profile_notes()) if t)
        info = {"Profile of": f"{ds.name}: {signal}", "From": where(points[0]), "To": where(points[-1])}
        if len(points) > 2:
            info["Through"] = " → ".join(where(p) for p in points[1:-1])
        info.update({"Length": format_quantity(length, x.unit, 5), "Points": len(values)})
        if not axes and len(points) == 2:
            dx, dy = points[1].x() - points[0].x(), points[1].y() - points[0].y()
            info["Angle"] = f"{math.degrees(math.atan2(dy, dx)):.1f}°"
        line = {"points": [[p.x(), p.y()] for p in points], "unit": units[0], "image": str(ds.source_path)}
        if options.influence:
            info["Influence radius"] = options.text()
            picked = chosen[np.isfinite(chosen).all(axis=1)]
            if len(picked):
                line["selected"] = [[int(r), int(c)] for r, c in np.unique(picked.astype(int), axis=0)]
        if earlier:
            info["Processed before"] = earlier
        return SpectrumData(name=f"Profile {number} from {ds.name}", source_path=ds.source_path,
                            source_format="Profile",
                            channels=[Channel(name=name, unit=value_unit, data=values, direction=direction,
                                              meta={"Signal": name})],
                            x=x, info=info, metadata={"Profile line": line})

    # ------------------------------------------ curves as plotted (zoom, measure)
    def plotted_curves(self, plot: pg.PlotWidget) -> list[tuple[str, np.ndarray, np.ndarray, str]]:
        """``(name, x, y, unit)`` of the curves drawn in ``plot`` (as plotted, in data units)."""
        axis = plot.getPlotItem().getAxis("left")
        name, unit = axis.labelText or "Signal", axis.labelUnits or ""
        curves = []
        for data_item in plot.getPlotItem().listDataItems():
            if data_item.isVisible() and data_item.xData is not None and len(data_item.xData):
                curves.append((data_item.name() or name, np.asarray(data_item.xData, dtype=float),
                               np.asarray(data_item.yData, dtype=float), unit))
        return curves

    def x_quantity(self, plot: pg.PlotWidget) -> tuple[str, str]:
        """(name, unit) of the x axis of ``plot``."""
        axis = plot.getPlotItem().getAxis("bottom")
        return axis.labelText or "x", axis.labelUnits or ""

    # ------------------------------------------ Create window (the cuts' graphs)
    def curves_dataset(self, plot: pg.PlotWidget) -> SpectrumData:
        """Create window: the curves drawn in ``plot`` (a cut, a spectrum) as plotted — their averaging, smoothing,
        derivative, normalisation... —, each a curve of a new dataset named after the graph's title (several cuts: each
        curve after its place, e.g. "Lock-in X at Gate = 2 V").  Raises ValueError for a graph without a curve."""
        item = plot.getPlotItem()
        left, bottom = item.getAxis("left"), item.getAxis("bottom")
        y_name, y_unit = getattr(left, "title_parts", None) or (left.labelText or "Signal", left.labelUnits or "")
        x_name, x_unit = getattr(bottom, "title_parts", None) or self.x_quantity(plot)
        title = str(getattr(item.titleLabel, "text", "") or "").strip()
        ds = self.dataset
        # (curves against the corrected bias: not shifted again in their window)
        corrected = self.x_offset_meta() if any(plot is p for p in self.bias_plots()) else {}
        channels, first_x = [], None
        for data_item in item.listDataItems():
            if not data_item.isVisible() or data_item.xData is None or not len(data_item.xData):
                continue
            x, y = np.array(data_item.xData, dtype=float), np.array(data_item.yData, dtype=float)
            if not np.isfinite(y).any():
                continue
            place = data_item.name()
            first_x = x if first_x is None else first_x
            same_x = len(x) == len(first_x) and np.array_equal(x, first_x, equal_nan=True)
            # (each curve named after its place, its signal the graph's: the Y axis of the curve window titled so)
            channels.append(Channel(name=f"{y_name} at {place}" if place else (y_name or "Signal"), unit=y_unit or "",
                                    data=y, x=None if same_x else x,
                                    meta={"Signal": y_name or "Signal", "Curve of": ds.name,
                                          "Cut": place or title or "the graph", **corrected}))
        if not channels:
            raise ValueError("This graph has no curve to put in a window")
        where = (title[0].lower() + title[1:]) if len(title) > 1 and title[1:2].islower() else title
        info = {"Curves of": ds.name, "Graph": title or "(no title)",
                "Processing": " → ".join(t for t in (self.earlier_processing(), self.processing_text()) if t) or "none"}
        return SpectrumData(name=f"{ds.name} ({where})" if where else f"{ds.name} (curves)", source_path=ds.source_path,
                            source_format="Curves of a graph", channels=channels,
                            x=Axis(name=x_name or "x", unit=x_unit or "", values=first_x), info=info)

    def create_curve_window(self, plot: pg.PlotWidget) -> None:
        """Create window: a curve window with the curves drawn in ``plot`` as plotted (:meth:`curves_dataset`), every
        one shown, with the graph's Curve drawn settings if it has some."""
        try:
            dataset = self.curves_dataset(plot)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, "Create window", str(exc))
            return
        state = {"shown": [True] * len(dataset.channels)}
        style = getattr(plot, "curve_style", None)
        if style is not None:
            state["curve_styles"] = {"0": style.to_dict()}
        self.open_with_state.emit(dataset, state)

    def curves_drawn(self, plot: pg.PlotWidget) -> None:
        """Call after drawing the curves of ``plot`` again: drawn settings and measurement follow."""
        restyle_curves(plot)
        if self.measurement is not None and self.measurement.plot is plot:
            self.measurement.update()

    @staticmethod
    def _plot_range(plot: pg.PlotWidget) -> list:
        (x0, x1), (y0, y1) = plot.getPlotItem().vb.viewRange()
        return [[x0, x1], [y0, y1]]

    @staticmethod
    def _set_plot_range(plot: pg.PlotWidget, value) -> None:
        if value:
            (x0, x1), (y0, y1) = value
            plot.getPlotItem().vb.setRange(xRange=(x0, x1), yRange=(y0, y1), padding=0)

    @staticmethod
    def _combo(items: list[str], tooltip: str = "") -> QtWidgets.QComboBox:
        combo = QtWidgets.QComboBox()
        combo.addItems(items)
        combo.setToolTip(tooltip)
        return combo


class ImageWindow(DataWindow):
    """An image with a processing history.

    ``history`` lists the steps applied (keys of :data:`IMAGE_STEPS`, or steps with settings
    such as Derivative advanced: dicts) in order;
    a step may be applied several times (e.g. two planes).  The steps are
    applied from the Process menu (:meth:`apply_step`, :meth:`undo_step`) or
    come from the options of the data browser, and are listed in the bar on
    top of the window.  They change what is displayed, copied and saved; the
    dataset keeps the data as read from the file.
    """

    preferred_size = (605, 632)  # the map and its colour bar about square, with room for the bars (user's layout)
    #: Replace image (the topography of a grid): the main window offers the other images
    replace_requested = QtCore.Signal()

    def __init__(self, dataset: ImageData, parent=None, plane: bool = False, options: dict | None = None):
        super().__init__(dataset, parent)
        options = {"plane": plane, **(options or {})}
        self.history: list[str | dict] = steps_from_options(options)
        self.mask: np.ndarray | None = None  # Process ▸ Mask (row 0 at the top), drawn in red while mask_shown
        self.mask_shown = True
        self.combo_channel = self._combo(dataset.channel_labels(), "Channel")
        self.colormap_name = representation.current().palette_name()
        bar = QtWidgets.QHBoxLayout()
        self.channel_label = QtWidgets.QLabel("Channel:")
        bar.addWidget(self.channel_label)
        bar.addWidget(self.combo_channel)
        if self._make_lockin("map") is not None:  # (a dI/dV map: its lock-in calibration, off at first)
            bar.addSpacing(12)
            bar.addWidget(self.lockin.check)
        bar.addStretch(1)
        self.btn_replace = QtWidgets.QPushButton("Replace image...")  # (shown for the topography of a grid)
        self.btn_replace.setToolTip("Show another image of the workspace here instead, as the topography of its "
                                    "grid (the point of the spectrum is marked on it)")
        self.btn_replace.setVisible(False)
        self.btn_replace.clicked.connect(self.replace_requested.emit)
        bar.addWidget(self.btn_replace)
        self.plot = ImagePlot()
        self.plot.robust = ROBUST_INFO in dataset.info  # (a grid's map: its colour scale)
        if not locked_proportions(dataset):
            self.plot.set_aspect_locked(False)  # e.g. Bias against Line: no true X/Y proportions
        # The scale bar, shown at first, on every image (user's wish): it measures the X axis in its
        # unit — a length, a reciprocal length (2D FFT), a voltage (curves to image)..., pixels without a size.
        self.plot.set_scale_bar(new_scale_bar())  # (the design kept for new images)
        # 3D view (Image tool bar ▸ 3D): the image drawn as a lit surface; the top view (2D) at first.
        self.view_mode = "2d"
        self.surface_settings = surface3d.default_settings()
        self.surface_texture: tuple[str, np.ndarray] | None = None  # (name, colours) chosen in 3D settings
        self.surface_view = surface3d.Surface3DView(self.surface_source, self.surface_settings)
        # the scale bar of the top view, also in 3D (user's wish): its settings, the width along X and its unit
        self.surface_view.scale_bar = lambda: (self.plot.scale_bar, self.plot.extent[2], self.plot.labels["x"][1])
        # the colour bar of the 3D picture (3D settings ▸ Scene): the window's palette and contrast, with its colours
        self.surface_view.colour_bar = lambda: None if self.surface_texture is not None else self.colour_scale()
        self.view_stack = QtWidgets.QStackedWidget()
        self.view_stack.addWidget(self.plot)
        self.view_stack.addWidget(self.surface_view)
        layout = QtWidgets.QVBoxLayout(self.view)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(bar)
        layout.addWidget(self.view_stack, 1)
        self._processed: dict[tuple, np.ndarray] = {}  # (channel, history, calibration) -> displayed data

        self.combo_channel.currentIndexChanged.connect(self.update_image)
        self.plot.colorbar.sigLevelsChanged.connect(lambda _bar: self._refresh_3d())
        self.plot.hovered.connect(self._on_hover)
        self.register_plots(self.plot)
        self.reversed_colours = bool(options.get("reverse"))
        self.plot.set_colormap(self.colormap_name, self.reversed_colours)
        self.update_title()
        self.update_image()

    # ------------------------------------------------------------- 3D view
    def map_colours(self, data: np.ndarray | None = None) -> np.ndarray:
        """The image's pixels in its colour map and contrast, as rows × cols × 3 colours (0…1)."""
        data = self.displayed_data() if data is None else data
        lut = lookup_table(self.colormap_name, reverse=self.reversed_colours)[..., :3] / 255.0
        lo, hi = self.plot.colorbar.levels()
        with np.errstate(invalid="ignore"):
            scaled = np.clip((data - lo) / ((hi - lo) or 1.0), 0.0, 1.0)
        colours = lut[(np.nan_to_num(scaled) * (len(lut) - 1)).astype(np.intp)]
        colours[~np.isfinite(data)] = 0.88
        return colours

    def colour_scale(self) -> tuple[np.ndarray, float, float, str]:
        """The colour scale of the image: (its palette as a table of colours, low and high levels, unit)."""
        lut = lookup_table(self.colormap_name, reverse=self.reversed_colours)[..., :3]
        low, high = self.plot.colorbar.levels()
        return lut, float(low), float(high), self.displayed_quantity()[1]

    def surface_source(self) -> tuple[np.ndarray, float, float, np.ndarray, tuple[str, str]]:
        """What the 3D view draws: (heights, X size, Y size, colours, (X-Y unit, Z unit))."""
        data = self.displayed_data()
        ds: ImageData = self.dataset
        sizes = (ds.x_size, ds.y_size) if not ds.axes and ds.x_size > 0 and ds.y_size > 0 else (0.0, 0.0)
        colours = self.map_colours(data)
        if self.surface_texture is not None and self.surface_texture[1].shape[:2] == data.shape:
            colours = self.surface_texture[1]
        return data, sizes[0], sizes[1], colours, (ds.xy_unit, self.displayed_quantity()[1])

    def set_view_mode(self, mode: str) -> None:
        """"2d": the top view (the map, with axes and colour bar); "3d": the 3D view."""
        self.view_mode = "3d" if mode == "3d" else "2d"
        self.view_stack.setCurrentWidget(self.surface_view if self.view_mode == "3d" else self.plot)
        if self.view_mode == "3d":
            self.surface_view.set_settings(self.surface_settings)
        self.update_processing_label()
        self.active_plot_changed.emit()

    def set_surface_settings(self, settings: "surface3d.Surface3DSettings",
                             texture: tuple[str, np.ndarray] | None = None) -> None:
        """New 3D settings (3D settings window) and texture (None: the image's own colours)."""
        self.surface_settings = settings
        self.surface_texture = texture
        self.surface_view.set_settings(settings)

    def _refresh_3d(self) -> None:
        if self.view_mode == "3d":
            self.surface_view.refresh()

    def picture_view(self) -> QtWidgets.QWidget | None:
        """The 3D view, when it is shown."""
        return self.surface_view if self.view_mode == "3d" else None

    def main_plot_widget(self) -> QtWidgets.QWidget | None:
        """The image as shown — its map, or its 3D view (Show only the data plots: see :class:`DataWindow`)."""
        return self.view_stack

    def set_colours_reversed(self, reverse: bool) -> None:
        super().set_colours_reversed(reverse)
        self._refresh_3d()

    def set_colormap(self, name: str) -> None:
        super().set_colormap(name)
        self._refresh_3d()

    def title_details(self) -> str:
        """The scan size, e.g. "9.87 nm × 9.87 nm" (images with their own axes: their ranges)."""
        ds: ImageData = self.dataset
        if ds.axes:
            x, y = ds.axes
            return (f"{format_quantity(x.values[0], x.unit, 4)} … {format_quantity(x.values[-1], x.unit, 4)} × "
                    f"{y.name} {format_quantity(y.values[0], y.unit, 4)} … {format_quantity(y.values[-1], y.unit, 4)}")
        rows, cols = ds.shape
        return frame_size_text(ds.x_size, ds.y_size, ds.xy_unit, cols, rows)

    # ------------------------------------------------------------ processing
    def apply_step(self, step: str | dict) -> None:
        """Apply one more processing step (a key of IMAGE_STEPS, or a step with settings such as
        Derivative advanced) to the displayed data.  Raises ValueError (and keeps the previous
        steps) for an impossible step, e.g. a derivative interval longer than the image."""
        if not is_image_step(step):
            raise ValueError(f"Unknown processing step {step!r}")
        previous = list(self.history)
        try:
            self.set_history([*previous, dict(step) if isinstance(step, dict) else step])
        except ValueError:
            self.set_history(previous)
            raise

    def undo_step(self) -> None:
        """Remove the last processing step."""
        if self.history:
            self.set_history(self.history[:-1])

    def set_history(self, steps: list) -> None:
        self.history = [dict(step) if isinstance(step, dict) else step for step in steps if is_image_step(step)]
        self.update_image(keep_levels=False)

    def set_dataset(self, dataset: ImageData, channel: int = 0) -> None:
        """Show another image in this window (Replace image): its channels (``channel`` shown), title and Info;
        no processing."""
        self.dataset = dataset
        self._processed.clear()
        self.history = []
        if self.lockin is not None:  # (its own dI/dV signals, not calibrated; the image shown below)
            self.lockin.blockSignals(True)
            self.lockin.set_source(dataset.channels, dataset.info, dataset.metadata)
            self.lockin.apply_state(None)
            self.lockin.blockSignals(False)
        self.combo_channel.blockSignals(True)
        self.combo_channel.clear()
        self.combo_channel.addItems(dataset.channel_labels())
        self.combo_channel.setCurrentIndex(min(max(int(channel), 0), len(dataset.channels) - 1))
        self.combo_channel.blockSignals(False)
        self.plot.robust = ROBUST_INFO in dataset.info
        self.plot.set_aspect_locked(locked_proportions(dataset))
        self.update_title()
        self.refresh_info()
        self.update_image(keep_levels=False)

    def processed_data(self, index: int | None = None) -> np.ndarray:
        """The displayed channel (or channel ``index``) after the processing history — in siemens first when it is
        the signal of the lock-in calibration."""
        index = self.combo_channel.currentIndex() if index is None else index
        channel = self.dataset.channels[index]
        calibration = self.lockin_calibration()
        scale = (calibration.factor, calibration.offset) \
            if calibration is not None and channel.name == calibration.signal else None
        key = (index, history_key(self.history), scale)
        if key not in self._processed:
            # from the longest beginning of the history already processed (the steps are applied one after the
            # other: e.g. only the step just added), else from the data
            done, start = 0, self.calibrated(channel.name, channel.data, channel.unit)[0]
            for count in range(len(self.history) - 1, 0, -1):
                earlier = self._processed.get((key[0], key[1][:count], scale))
                if earlier is not None:
                    done, start = count, earlier
                    break
            if len(self._processed) > self.cache_size():  # long processing sessions: keep the memory bounded
                self._processed.clear()
            self._processed[key] = apply_history(start, self.history[done:])
        return self._processed[key]

    def cache_size(self) -> int:
        """How many processed channels are kept (:meth:`processed_data`)."""
        return 32

    def colour_levels(self) -> tuple[float, float] | None:
        """The colour range of the image shown; None: from its lowest to its highest value."""
        return None

    def relative_z(self, index: int | None = None) -> bool:
        """Whether the channel is shown with relative Z (File ▸ Settings)."""
        channel = self.dataset.channels[self.combo_channel.currentIndex() if index is None else index]
        steps = list(channel.meta.get("Steps", [])) + [image_step_name(step) for step in self.history]
        return representation.current().relative_z_for(self.displayed_quantity(index)[1], steps)

    def earlier_processing(self) -> str:
        """The processing of the image this one was made from (a zoom), from the channel's notes."""
        return str(self.dataset.channels[self.combo_channel.currentIndex()].meta.get("Processing", ""))

    def frame(self) -> tuple[QtCore.QRectF, str]:
        """Where the image is drawn (axis units) and the unit of its axes ("px" without a size)."""
        ds: ImageData = self.dataset
        if ds.axes:
            return QtCore.QRectF(*self.plot._rect), f"{ds.axes[0].unit}|{ds.axes[1].unit}"
        return QtCore.QRectF(*self.plot._rect), ds.xy_unit if ds.x_size > 0 and ds.y_size > 0 else "px"

    def zoom_dataset(self, region: list[int]) -> ImageData:
        """Zoom: the part ``region`` = [row0, row1, col0, col1] (ends excluded, row 0 at the top)
        of every channel as displayed — its processing applied — as a new image "… (zoom)", its frame that
        part of this one (sizes and centre).  Its channels note the processing they had and the zoom."""
        row0, row1, col0, col1 = (int(v) for v in region)
        ds: ImageData = self.dataset
        nrows, ncols = ds.shape
        processed, _state = self.processed_dataset()
        zoom = f"zoom {col1 - col0}×{row1 - row0} px at column {col0}, row {row0}"
        channels = []
        for channel in processed.channels:
            meta = dict(channel.meta)
            meta["Processing"] = " → ".join(t for t in (meta.get("Processing", ""), zoom) if t)
            channels.append(dataclasses.replace(channel, data=np.array(channel.data[row0:row1, col0:col1], dtype=float),
                                                meta=meta))
        changes: dict = {"name": f"{ds.name} (zoom)", "channels": channels}
        if ds.axes:  # pixel-centre values: columns left to right, rows bottom to top
            x_axis, y_axis = ds.axes
            changes["axes"] = [dataclasses.replace(x_axis, values=np.array(x_axis.values[col0:col1])),
                               dataclasses.replace(y_axis, values=np.array(y_axis.values[nrows - row1:nrows - row0]))]
        if ds.x_size > 0 and ds.y_size > 0:
            dx = ((col0 + col1) / 2 - ncols / 2) / ncols * ds.x_size    # the centre moves (the frame may be
            dy = (nrows / 2 - (row0 + row1) / 2) / nrows * ds.y_size    # rotated by the scan angle)
            angle = math.radians(ds.angle)
            changes.update(origin=(0.0, 0.0),  # (a zoom's axes start at 0, as before a recalibration's offset)
                           x_size=ds.x_size * (col1 - col0) / ncols, y_size=ds.y_size * (row1 - row0) / nrows,
                           x_offset=ds.x_offset + dx * math.cos(angle) - dy * math.sin(angle),
                           y_offset=ds.y_offset + dx * math.sin(angle) + dy * math.cos(angle))
        return dataclasses.replace(processed, **changes)

    def own_axes(self) -> list[Axis]:
        return list(self.dataset.axes or [])

    def profile_signal(self) -> tuple[str, str]:
        channel = self.dataset.channels[self.combo_channel.currentIndex()]
        return channel.label, channel.direction

    def profile_notes(self) -> list[str]:
        if not self.relative_z():
            return []
        fit = {"minimum": "minimum", "maximum": "maximum", "center": "centre"}[representation.current().z_fit]
        return [f"relative Z ({fit} = 0)"]

    def z_offset(self, index: int | None = None) -> float:
        """What is subtracted from the processed data for relative Z (0 for absolute values):
        their minimum, centre or maximum ("Auto Z-Scale")."""
        return relative_z_offset(self.processed_data(index)) if self.relative_z(index) else 0.0

    def displayed_data(self, index: int | None = None) -> np.ndarray:
        """The values shown (and copied): the processed data, relative to their minimum/centre/maximum
        when the image is shown with relative Z."""
        data = self.processed_data(index)
        offset = self.z_offset(index)
        return data - offset if offset else data

    def displayed_quantity(self, index: int | None = None) -> tuple[str, str]:
        """(name, unit) of the displayed values: a derivative is a change per pixel, equalized data are ranks."""
        channel = self.dataset.channels[self.combo_channel.currentIndex() if index is None else index]
        return processed_quantity(channel.name, self.calibrated_unit(channel.name, channel.unit), self.history)

    def processing_steps(self) -> list[str]:
        calibration = self.lockin_text(self.dataset.channels[self.combo_channel.currentIndex()].name)
        return ([calibration] if calibration else []) + [image_step_text(step) for step in self.history]

    def display_notes(self) -> list[str]:
        notes = super().display_notes()
        if self.relative_z():
            fit = {"minimum": "minimum", "maximum": "maximum", "center": "centre"}[representation.current().z_fit]
            notes.append(f"relative Z ({fit} = 0)")
        if getattr(self, "view_mode", "2d") == "3d":
            notes.append("3D view")
        return notes

    def apply_representation(self, settings) -> None:
        super().apply_representation(settings)
        self.update_image()  # relative Z

    def processed_dataset(self) -> tuple[SPMData, dict]:
        """Every channel with the processing history applied — the signal of the lock-in calibration in siemens —
        (measured values, never relative Z)."""
        dataset, state = super().processed_dataset()
        if not self.history and self.lockin_calibration() is None:
            return dataset, state
        channels = []
        steps = [image_step_name(step) for step in self.history]
        texts = [image_step_text(step) for step in self.history]
        for k, c in enumerate(dataset.channels):
            name, unit = self.displayed_quantity(k)
            processing = " → ".join(t for t in (c.meta.get("Processing", ""), self.lockin_text(c.name), *texts) if t)
            channels.append(dataclasses.replace(c, name=name, unit=unit, data=self.processed_data(k),
                                                meta={**c.meta, "Processing": processing,
                                                      "Steps": list(c.meta.get("Steps", [])) + steps}))
        state["processing"] = []  # already applied to the data
        state.pop("lockin", None)
        return dataclasses.replace(dataset, channels=channels), state

    # --------------------------------------------------------------- copying
    def data_text(self, plot, digits: int = 6, header: bool = True) -> tuple[str, str]:
        channel = self.dataset.channels[self.combo_channel.currentIndex()]
        data = self.displayed_data()
        text, unit = matrix_text(data, self.displayed_quantity()[1], digits)
        rows, cols = data.shape
        processed = f", {self.processing_text()}" if self.history else ""
        relative = ", relative Z" if self.relative_z() else ""
        return text, f"{rows}×{cols} matrix of {channel.label}{processed}{relative} in {unit or 'relative units'}"

    def export_details(self, plot) -> dict[str, str]:
        details = super().export_details(plot)
        details["Channel"] = self.dataset.channels[self.combo_channel.currentIndex()].label
        if self.relative_z():
            fit = {"minimum": "minimum", "maximum": "maximum", "center": "centre"}[representation.current().z_fit]
            details["Z values"] = f"relative ({fit} = 0; Settings ▸ Relative Z)"
        return details

    # ---------------------------------------------------- display settings
    def view_state(self) -> dict:
        state = super().view_state()
        state.update(channel=self.combo_channel.currentIndex(), colormap=self.colormap_name,
                     palette=colormap_state(self.colormap_name),
                     processing=[dict(s) if isinstance(s, dict) else s for s in self.history],
                     reverse=self.reversed_colours, map=self.plot.view_state(),
                     view_mode=self.view_mode, surface3d=self.surface_settings.to_dict())
        if getattr(self, "mask", None) is not None:
            state["mask"] = {"bits": pack_mask(self.mask), "shape": list(self.mask.shape), "shown": self.mask_shown}
        return state

    def apply_view_state(self, state: dict) -> None:
        self._apply_lockin_state(state)
        self.combo_channel.setCurrentIndex(state.get("channel", 0))
        if "processing" in state:
            self.set_history(list(state["processing"]))
        else:  # saved by a version with on/off options ({"plane": True, ...}): the steps they meant then
            self.set_history([step for step in ("plane", "flatten", "derivative", "equalize") if state.get(step)])
        self.set_colormap(restore_colormap(state.get("colormap", DEFAULT_COLORMAP), state.get("palette")))
        self.set_colours_reversed(bool(state.get("reverse", False)))
        self.plot.apply_view_state(state.get("map", {}))  # last: the options above reset the contrast
        super().apply_view_state(state)
        if "surface3d" in state:
            self.surface_settings = surface3d.Surface3DSettings.from_dict(state["surface3d"])
        self.set_view_mode(state.get("view_mode", "2d"))
        saved = state.get("mask")
        if isinstance(saved, dict):
            try:
                self.set_mask(unpack_mask(saved["bits"], saved["shape"]), bool(saved.get("shown", True)))
            except (KeyError, TypeError, ValueError):
                pass  # (a mask of another image: none)

    # ---------------------------------------------------------------- lock-in calibration
    def _lockin_data(self, signal: str) -> dict:
        """The map's values as recorded (both directions): the setpoint method takes their mean."""
        arrays = [np.asarray(c.data, dtype=float).ravel() for c in self.dataset.channels if c.name == signal]
        return {"values": np.concatenate(arrays) if arrays else np.zeros(0)}

    def _lockin_changed(self) -> None:
        self.update_image(keep_levels=False)  # (other values: their own colour range)

    # ---------------------------------------------------------------- updates
    # ---------------------------------------------------------------- mask
    def set_mask(self, mask: np.ndarray | None, shown: bool = True) -> None:
        """The image's mask (Process ▸ Mask; row 0 at the top), drawn over the map in red while ``shown``; None:
        no mask.  A mask of another size than the image is refused (ValueError)."""
        if mask is not None:
            mask = np.asarray(mask, dtype=bool)
            if mask.shape != self.dataset.channels[self.combo_channel.currentIndex()].data.shape:
                raise ValueError("The mask has another size than the image")
            if not mask.any():
                mask = None
        self.mask = mask
        self.mask_shown = bool(shown)
        self.plot.set_mask(mask if self.mask_shown else None)

    def update_image(self, *_args, keep_levels: bool = False) -> None:
        ds: ImageData = self.dataset
        channel = ds.channels[self.combo_channel.currentIndex()]
        ny, nx = channel.data.shape
        if getattr(self, "mask", None) is not None and self.mask.shape != (ny, nx):
            self.set_mask(None)  # (another channel of another size)
        if ds.axes:  # pixel centres at the axis values (e.g. curves to image: Bias, Line)
            x_axis, y_axis = ds.axes
            self.plot.set_image(self.displayed_data(), image_extent(ds, (ny, nx)), keep_levels=keep_levels,
                                levels=self.colour_levels())
            self.plot.set_axis_ranges((x_axis.values[0], x_axis.values[-1]), (y_axis.values[0], y_axis.values[-1]))
            self.plot.set_labels((x_axis.name, x_axis.unit), (y_axis.name, y_axis.unit), self.displayed_quantity())
            self.update_processing_label()
            self._refresh_3d()
            self.displayed_changed.emit()
            return
        has_size = ds.x_size > 0 and ds.y_size > 0
        unit = ds.xy_unit if has_size else "px"
        self.plot.set_image(self.displayed_data(), image_extent(ds, (ny, nx)),  # (Recalibrate ▸ Offset: its origin)
                            keep_levels=keep_levels, levels=self.colour_levels())
        self.plot.set_labels(("X", unit), ("Y", unit), self.displayed_quantity())
        self.update_processing_label()
        self._refresh_3d()
        self.displayed_changed.emit()

    def _on_hover(self, hit) -> None:
        if self.measurement is not None:  # the read-out line shows the measurement (Measure data)
            return
        if hit is None:
            self.readout.setText(" ")
            return
        x, y, row, col, value = hit
        ds: ImageData = self.dataset
        name, value_unit = self.displayed_quantity()
        if ds.axes:  # the axis values of the pixel (row 0 is the top: the last y value)
            x_axis, y_axis = ds.axes
            self.readout.setText(
                f"{x_axis.name} = {format_quantity(x_axis.values[col], x_axis.unit)}   "
                f"{y_axis.name} = {format_quantity(y_axis.values[len(y_axis.values) - 1 - row], y_axis.unit)}   "
                f"[{row}, {col}]   {name} = {format_quantity(value, value_unit)}")
            return
        unit = ds.xy_unit if ds.x_size > 0 else "px"
        self.readout.setText(f"x = {format_quantity(x, unit)}   y = {format_quantity(y, unit)}   "
                             f"[{row}, {col}]   {name} = {format_quantity(value, value_unit)}")


def first_shown_channel(channels: list[Channel]) -> str:
    """The name of the curves a window of curves shows when it opens (forward and backward): the dI/dV signal when
    there is one with data (a lock-in output, a channel called dI/dV: :func:`.didv_channel_names`), else the first
    channel with data (not flat)."""
    def measured(channel: Channel) -> bool:
        return bool(np.isfinite(channel.data).any()) and np.nanmax(channel.data) > np.nanmin(channel.data)
    for name in didv_channel_names(channels):
        if any(c.name == name and measured(c) for c in channels):
            return name
    return next((c.name for c in channels if measured(c)), channels[0].name if channels else "")


CURVE_COLOUR_ROLE = QtCore.Qt.ItemDataRole.UserRole + 41  # a row of a list of channels: its curve's colour (QColor)


class PlottedChannelsDelegate(QtWidgets.QStyledItemDelegate):
    """A list of channels whose ticked rows are plotted: each ticked row shaded, with a bar at its left in the colour
    its curve is drawn in (:data:`CURVE_COLOUR_ROLE`: Curve drawn settings included).  The list's own selection — the
    row clicked last, ticked or not — is not shown: it said nothing about what is plotted."""

    def paint(self, painter, option, index):
        plain = QtWidgets.QStyleOptionViewItem(option)
        plain.state &= ~QtWidgets.QStyle.StateFlag.State_Selected
        state = index.data(QtCore.Qt.ItemDataRole.CheckStateRole)
        ticked = state is not None and QtCore.Qt.CheckState(state) == QtCore.Qt.CheckState.Checked
        rect = QtCore.QRectF(option.rect)
        if ticked:
            shade = QtGui.QColor(option.palette.color(QtGui.QPalette.ColorRole.Text))
            shade.setAlphaF(0.07)  # (as the style's own shading: light on a dark theme too)
            painter.save()
            painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.setBrush(shade)
            painter.drawRoundedRect(rect.adjusted(1, 2, -2, -2), 3, 3)
            painter.restore()
        super().paint(painter, plain, index)
        colour = index.data(CURVE_COLOUR_ROLE)
        if ticked and isinstance(colour, QtGui.QColor):
            painter.save()
            painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.setBrush(colour)
            painter.drawRoundedRect(QtCore.QRectF(rect.left() + 1, rect.top() + 5, 3, max(rect.height() - 10, 4)),
                                    1.5, 1.5)
            painter.restore()


class SpectrumWindow(DataWindow):
    """Curves: tick the channels to plot (at first the dI/dV signal, else the first one: :func:`first_shown_channel`); the curve processing (derivative...) and "Normalise"
    apply to every plotted curve; "Show average" adds the mean of the plotted curves."""

    supports_curve_steps = True
    AVERAGE_PEN = pg.mkPen((0, 0, 0), width=2.5)
    LEGEND_MAX = 16  # more curves (e.g. the lines of an image): no legend, it would cover the graph
    preferred_size = (850, 540)  # the graph wide enough beside the channels (user's wish)
    PANEL_WIDTHS = (150, 240)  # the side panel: as wide as the channel names, within these widths (pixels)

    def __init__(self, dataset: SpectrumData, parent=None):
        super().__init__(dataset, parent)
        self.show_average = False
        shown = first_shown_channel(dataset.channels)  # (forward and backward)
        self.current_name = current_channel_name(dataset.channels)  # for (dI/dV) ÷ (I/V)
        self.channel_list = QtWidgets.QListWidget()
        for channel in dataset.channels:
            item = QtWidgets.QListWidgetItem(f"{channel.label} [{channel.unit}]")
            item.setFlags(item.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(QtCore.Qt.CheckState.Checked if channel.name == shown
                               else QtCore.Qt.CheckState.Unchecked)
            self.channel_list.addItem(item)
        # The plotted (ticked) channels marked, each in its curve's colour — not the row clicked last
        self.channel_list.setItemDelegate(PlottedChannelsDelegate(self.channel_list))
        self.channel_list.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self.norm = Normalisation(self, self.current_name is not None, dataset.x.values,
                                  (dataset.x.name, dataset.x.unit))
        self.combo_norm = self.norm.combo
        # The box no wider than the panel (its longest item would widen the panel and squeeze the graph); its list
        # opens wide enough for the whole texts.
        self.combo_norm.setSizeAdjustPolicy(
            QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo_norm.setMinimumContentsLength(8)
        self.combo_norm.view().setMinimumWidth(self.combo_norm.view().sizeHintForColumn(0) + 24)
        self.plot = pg.PlotWidget(background="w")  # no grid at first (grid button in the graph)
        self.plot.after_restyle = [self._show_channel_colours]  # (drawn again, or new Curve drawn settings)
        style_plot(self.plot)
        add_grid_button(self.plot)
        self.legend = self.plot.addLegend(offset=(-10, 10))
        self.norm.attach(self.plot)
        self._make_lockin("curves", bias=dataset.x.unit == "V", current=self.current_name is not None)
        # Bias auto offset correction (curves against a voltage with their current; off at first), before the
        # lock-in calibration as in the curve tool bar
        self._make_x_offset_check("Bias auto offset")
        left = QtWidgets.QWidget()
        left_layout = QtWidgets.QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(QtWidgets.QLabel("Normalise:"))
        left_layout.addWidget(self.combo_norm)
        left_layout.addWidget(self.x_offset_check)
        self._show_x_offset_option()
        if self.lockin is not None:  # (dI/dV curves: their lock-in calibration, off at first)
            left_layout.addWidget(self.lockin.check)
        # The tunnelling resistance at the setpoint (curves against a voltage with a known setpoint; off at first):
        # ticked, its values below the tick box; unticked, hidden (a read-out: the data are not changed)
        self.resistance_check = QtWidgets.QCheckBox("Tunnelling resistance")
        self.resistance_label = QtWidgets.QLabel()
        self.resistance_label.setWordWrap(True)
        self.resistance_label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.resistance_label.setContentsMargins(20, 0, 0, 2)  # (under the tick box's text)
        self.resistance_check.toggled.connect(self._show_resistance)
        left_layout.addWidget(self.resistance_check)
        left_layout.addWidget(self.resistance_label)
        self._show_resistance_option()
        left_layout.addWidget(self.channel_list, 1)
        self.channel_list.setMinimumWidth(60)  # (its own wish, 256 pixels, would not let the panel be narrower)
        names = max((self.channel_list.fontMetrics().horizontalAdvance(self.channel_list.item(k).text())
                     for k in range(self.channel_list.count())), default=0)
        self.panel_width = min(max(names + 48, self.PANEL_WIDTHS[0]), self.PANEL_WIDTHS[1])  # (+ the tick box)
        split = QtWidgets.QSplitter()
        split.addWidget(left)
        split.addWidget(self.plot)
        split.setStretchFactor(1, 1)  # (a larger window: the graph grows, the panel keeps its width)
        split.setSizes([self.panel_width, self.preferred_size[0] - self.panel_width])
        self.splitter = split
        layout = QtWidgets.QVBoxLayout(self.view)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(split)
        self.channel_list.itemChanged.connect(self.update_plot)
        self.norm.changed.connect(self.update_plot)
        self.plot.scene().sigMouseMoved.connect(self._on_hover)
        self.register_plots(self.plot)
        self.update_plot()

    def replace_dataset(self, dataset: SpectrumData) -> None:
        """New curves for the same channels (a profile whose line was edited): plotted at once with the window's
        settings (curve processing, normalisation, drawn settings), the graph showing them whole."""
        if len(dataset.channels) != len(self.dataset.channels):
            raise ValueError("The new curves do not match the window's channels")
        self.dataset = dataset
        self._show_x_offset_option()  # (the zero of the new current)
        self._show_resistance_option()
        self._update_norm_sweep()
        self.update_plot()
        self.plot.getPlotItem().vb.enableAutoRange()
        self.refresh_info()

    # -- side panel ----------------------------------------------------------
    def side_panel_shown(self) -> bool:
        return self.splitter.sizes()[0] > 0

    def set_side_panel(self, shown: bool) -> None:
        """Show the Normalise box and the list of channels left of the graph, or fold them away (profiles: the
        graph alone; the folded panel can be dragged out from the window's left edge)."""
        total = max(sum(self.splitter.sizes()), self.width(), 2)
        self.splitter.setSizes([self.panel_width, max(total - self.panel_width, 1)] if shown else [0, total])

    # -- curves as plotted -------------------------------------------------
    def normalisation(self) -> str:
        """Key of the normalisation applied (see :data:`NORMALISATIONS`)."""
        return self.norm.key()

    def shown_channels(self) -> list[Channel]:
        return [c for k, c in enumerate(self.dataset.channels)
                if self.channel_list.item(k).checkState() == QtCore.Qt.CheckState.Checked]

    def signal_name(self, channel: Channel) -> str:
        """Name of a channel's plotted signal without direction, e.g. "d(Current)/d(Bias) (normalised)"
        (merged curves keep the name of the signal they came from)."""
        name = curve_steps_name(channel.meta.get("Signal", channel.name), self.curve_steps, self.dataset.x.name)
        return normalised_name(name, self.normalisation())

    def curve(self, channel: Channel) -> tuple[np.ndarray, np.ndarray, str, str]:
        """``(x, y, name, unit)`` of a channel as plotted: its x values less the bias offset (Bias auto offset
        correction), in siemens when it is the signal of the lock-in calibration, after the curve processing and the
        normalisation."""
        ds: SpectrumData = self.dataset
        x_measured = channel.x if channel.x is not None else ds.x.values
        offset = self.x_offset()
        if offset and X_OFFSET_META not in channel.meta:  # (curves saved corrected: already)
            x_measured = np.asarray(x_measured, dtype=float) - offset
        y, unit = self.calibrated(channel.name, channel.data, channel.unit)
        x, name = x_measured, channel.label
        if self.curve_steps:
            x, y, unit = process_curves(x, y, self.curve_steps, unit, ds.x.unit)
            name = curve_steps_name(name, self.curve_steps, ds.x.name)
        method = self.normalisation()
        if method == "none":
            return x, y, name, unit
        current = None
        if method in NEEDS_CURRENT:  # the current of the same sweep direction
            source = next((c for c in ds.channels if c.name == self.current_name and c.direction == channel.direction),
                          None) or next((c for c in ds.channels if c.name == self.current_name), None)
            current = source.data if source is not None and len(source.data) == len(channel.data) \
                else np.full(len(channel.data), np.nan)
            x_steps = [step for step in self.curve_steps if step.get("step") in X_STEPS]
            if x_steps:  # on the same points as the curve (Redimension)
                current = process_curves(x_measured, current, x_steps)[1]
        # A derived current is already dI/dV: divide it by I/V like a lock-in signal.
        is_current = channel.name == self.current_name and not self.curve_steps
        y, unit = normalise(y, x, method, current, signal_is_current=is_current,
                            unit=unit, x_unit=ds.x.unit, at=self.norm.point)
        return x, y, normalised_name(name, method), unit

    def curve_errors(self, channel: Channel, y: np.ndarray, unit: str) -> np.ndarray | None:
        """The ± errors that come with ``channel`` (a data book's Y error column: :data:`.databook.ERRORS_META`) for
        its curve as plotted (``y`` in ``unit``) — while it is shown as it was measured (no curve processing, no
        normalisation, its own unit); else None (no error bars from them)."""
        errors = channel.meta.get(ERRORS_META)
        if not isinstance(errors, np.ndarray) or self.curve_steps or self.normalisation() != "none" \
                or unit != channel.unit or len(errors) != len(y):
            return None
        return errors

    # -- average -----------------------------------------------------------
    def average_curve(self) -> tuple[np.ndarray, np.ndarray, str] | None:
        """``(x, mean, unit)`` of the plotted curves, or None (fewer than 2 curves, or different units)."""
        curves = [self.curve(channel) for channel in self.shown_channels()]
        if len(curves) < 2 or len({unit for *_, unit in curves}) != 1:
            return None
        x, y = average_curves([(x, y) for x, y, _, _ in curves])
        return x, y, curves[0][3]

    def can_average(self) -> bool:
        """Show average is possible: at least 2 plotted curves in the same unit."""
        shown = self.shown_channels()
        return len(shown) >= 2 and len({self.curve(c)[3] for c in shown}) == 1

    def set_show_average(self, show: bool) -> None:
        """Show / hide the mean of the plotted curves (a thick black curve)."""
        self.show_average = bool(show)
        self.update_plot()

    def x_values(self, x: np.ndarray | None = None) -> np.ndarray:
        """Sweep values as plotted (less the bias offset of Bias auto offset correction, after "Invert the curve
        (X-axis)" and Redimension); default: the dataset's axis."""
        x = self.dataset.x.values if x is None else x
        offset = self.x_offset()
        return curve_steps_x(np.asarray(x, dtype=float) - offset if offset else x, self.curve_steps)

    def _update_norm_sweep(self) -> None:
        values = self.x_values()
        self.norm.sweep = np.sort(values[np.isfinite(values)])  # the normalisation point is chosen on the plot

    def _curve_steps_changed(self) -> None:
        self._update_norm_sweep()
        self.update_plot()

    # -- copying, saving --------------------------------------------------
    def data_text(self, plot, digits: int = 6, header: bool = True) -> tuple[str, str]:
        """The ticked curves as plotted: x column(s) and one column per curve (and their average)."""
        ds: SpectrumData = self.dataset
        shown = self.shown_channels()
        shared_x = self.x_values()
        columns = [(ds.x.name, ds.x.unit, shared_x)]
        for channel in shown:
            x, y, name, unit = self.curve(channel)
            if channel.x is not None:  # curve with its own x values (e.g. .cur curves)
                columns.append((f"{ds.x.name} [{channel.label}]", ds.x.unit, x))
            columns.append((name, unit, y))
        average = self.average_curve() if self.show_average else None
        if average is not None:
            x, y, unit = average
            if len(x) != len(shared_x) or not np.allclose(x, shared_x, equal_nan=True):
                columns.append((f"{ds.x.name} [Average]", ds.x.unit, x))
            columns.append((f"Average of {len(shown)} curves", unit, y))
        return curve_data(columns, f"{len(shown)} curve(s) against {ds.x.name}"
                          + (" and their average" if average is not None else ""), digits, header)

    def processing_steps(self) -> list[str]:
        calibration = self.lockin_calibration()
        steps = [self.x_offset_text()] if self.x_offset() and any(
            X_OFFSET_META not in c.meta for c in self.shown_channels()) else []  # (first: on the bias as measured)
        if calibration is not None and any(c.name == calibration.signal for c in self.shown_channels()):
            steps.append(calibration.text())
        steps += [curve_step_text(step) for step in self.curve_steps]
        return steps + ([] if self.normalisation() == "none" else [self.norm.text()])

    def display_notes(self) -> list[str]:
        notes = super().display_notes()
        if self.show_average and self.average_curve() is not None:
            notes.append(f"average of the {len(self.shown_channels())} curves")
        return notes

    def processed_dataset(self) -> tuple[SPMData, dict]:
        """With processing (or the average shown): the curves as plotted as new first channels
        (shown when opened again)."""
        dataset, state = super().processed_dataset()
        average = self.average_curve() if self.show_average else None
        if not self.processing_steps() and average is None:
            return dataset, state
        new = []
        shifted = self.x_offset() != 0.0
        own_x = shifted or any(step.get("step") in X_STEPS for step in self.curve_steps)  # (other x values)
        for channel in self.shown_channels():
            x, y, _, unit = self.curve(channel)
            meta = {**channel.meta, "Processing": self.processing_text()}
            meta.pop(ERRORS_META, None)  # (the errors of the values measured: not of the processed ones)
            if shifted:  # (opened again: not shifted twice, nor taken for the zero of the current)
                meta.setdefault(X_OFFSET_META, self.x_offset_text())
            new.append(dataclasses.replace(channel, name=self.signal_name(channel), unit=unit, data=y,
                                           x=None if channel.x is None and not own_x else x, meta=meta))
        if average is not None:
            x, y, unit = average
            x_shared = len(x) == len(dataset.x.values) and np.allclose(x, dataset.x.values, equal_nan=True)
            new.append(Channel(name=f"Average of {len(self.shown_channels())} curves", unit=unit, data=y,
                               x=None if x_shared else x, meta={"Processing": self.processing_text() or "none"}))
        state.update(shown=[True] * len(new) + [False] * len(dataset.channels), normalisation=0,
                     curve_steps=[], show_average=False)
        state.pop("lockin", None)  # (the curves shown: already in siemens)
        state.pop("x_offset", None)  # (and against the corrected bias)
        return dataclasses.replace(dataset, channels=[*new, *dataset.channels]), state

    # -- display settings ----------------------------------------------------
    def view_state(self) -> dict:
        state = super().view_state()
        state.update(shown=[self.channel_list.item(k).checkState() == QtCore.Qt.CheckState.Checked
                            for k in range(self.channel_list.count())],
                     range=self._plot_range(self.plot), curve_steps=[dict(s) for s in self.curve_steps],
                     show_average=self.show_average, side_panel=self.side_panel_shown(), **self.norm.state())
        if self.resistance_check.isChecked():
            state["resistance"] = True
        return state

    def apply_view_state(self, state: dict) -> None:
        self._apply_lockin_state(state)
        self._apply_x_offset_state(state)  # (drawn below, with the rest)
        self.resistance_check.blockSignals(True)
        self.resistance_check.setChecked(bool(state.get("resistance")) and self.resistance_offered())
        self.resistance_check.blockSignals(False)
        self._show_resistance()
        self._show_channel_units()
        shown = state.get("shown")
        if shown and len(shown) == self.channel_list.count():
            self.channel_list.blockSignals(True)
            for k, checked in enumerate(shown):
                self.channel_list.item(k).setCheckState(
                    QtCore.Qt.CheckState.Checked if checked else QtCore.Qt.CheckState.Unchecked)
            self.channel_list.blockSignals(False)
        self.curve_steps = [dict(step) for step in state.get("curve_steps", [])]
        self._update_norm_sweep()
        self.show_average = bool(state.get("show_average", False))
        self.norm.apply_state(state)  # draws the curves again
        if "side_panel" in state:
            self.set_side_panel(bool(state["side_panel"]))
        self._set_plot_range(self.plot, state.get("range"))
        super().apply_view_state(state)

    # -- Bias auto offset correction ------------------------------------------
    x_offset_supported = True

    def x_offset_offered(self) -> bool:
        """Bias auto offset correction can be offered: curves against a voltage, with their current recorded."""
        return self.dataset.x.unit == "V" and self.current_name is not None

    def _bias_corrected_before(self) -> str:
        """Currents all against a bias corrected already (curves saved corrected, or made of a line or a grid whose
        bias was): that correction."""
        currents = [c for c in self.dataset.channels if c.name == self.current_name]
        if currents and all(X_OFFSET_META in c.meta for c in currents):
            return str(currents[0].meta[X_OFFSET_META])
        return ""

    def bias_plots(self) -> list[pg.PlotWidget]:
        return [self.plot]

    def _x_offset_tip(self) -> str:
        return ("Bias auto offset correction: the bias axis shifted so that the current goes through zero at 0 V — "
                "the bias where the recorded current crosses zero (forward and backward: their mean) is subtracted "
                "from the x values of every channel; the other tools then use the corrected bias.")

    def _offset_spectra(self) -> list[tuple[np.ndarray, np.ndarray, np.ndarray | None]]:
        """(x, current, the dI/dV of the same sweep or None) of each current as recorded (forward, backward…), not of
        curves saved corrected."""
        ds: SpectrumData = self.dataset
        names = didv_channel_names(ds.channels)
        signals = [c for c in ds.channels if names and c.name == names[0] and X_OFFSET_META not in c.meta]
        spectra = []
        for channel in ds.channels:
            if channel.name != self.current_name or X_OFFSET_META in channel.meta:
                continue
            didv = next((s.data for s in signals if s.direction == channel.direction
                         and len(s.data) == len(channel.data)
                         and (s.x is None if channel.x is None else s.x is not None and np.array_equal(s.x, channel.x))),
                        None)
            spectra.append((channel.x if channel.x is not None else ds.x.values, channel.data, didv))
        return spectra

    def _x_offset_changed(self, *_args) -> None:
        """On or off: the curves against the bias as corrected (or as recorded), shown whole."""
        self._update_norm_sweep()
        self.update_plot()
        self.plot.getPlotItem().vb.enableAutoRange()
        self._show_resistance()  # (of the corrected setpoint)

    # -- tunnelling resistance at the setpoint ----------------------------------
    def setpoint(self) -> tuple[float, float, str]:
        """(bias in V, current in A, where they come from: "file", "spectra" — the first point of the sweep, where
        the feedback left the tip, for a file that does not give them —, "" — not known) of the setpoint."""
        ds: SpectrumData = self.dataset
        bias, current = info_value(ds.info, "Bias", "V"), info_value(ds.info, "Set point", "A")
        if math.isfinite(bias) and math.isfinite(current) and bias and current:
            return bias, current, "file"
        if ds.x.unit != "V":
            return math.nan, math.nan, ""
        currents = sorted((c for c in ds.channels if c.name == self.current_name and X_OFFSET_META not in c.meta),
                          key=lambda c: c.direction == "backward")  # (the forward sweep starts at the setpoint)
        bias, current = setpoint_from_curves(
            [(c.x if c.x is not None else ds.x.values, None, c.data) for c in currents])
        return (bias, current, "spectra") if math.isfinite(bias) and math.isfinite(current) else \
            (math.nan, math.nan, "")

    def resistance(self) -> tuple[float, float]:
        """(R in Ω, G in S) of the junction at the setpoint (:func:`.tunnelling_resistance`): with Bias auto offset
        correction on, of the bias and current less their offsets.  Raises ValueError without a setpoint."""
        bias, current, _source = self.setpoint()
        shifted = self.x_offset() != 0.0
        return tunnelling_resistance(bias, current, self.x_offset() if shifted else 0.0,
                                     self.x_offset_current if shifted else 0.0)

    def resistance_offered(self) -> bool:
        """The tunnelling resistance can be shown: curves against a voltage, with a known setpoint."""
        if self.dataset.x.unit != "V":
            return False
        try:
            self.resistance()
        except ValueError:
            return False
        return True

    def _show_resistance_option(self) -> None:
        """The tick box shown where the resistance can be found (off where it cannot)."""
        offered = self.resistance_offered()
        self.resistance_check.setVisible(offered)
        if not offered and self.resistance_check.isChecked():
            self.resistance_check.setChecked(False)
        self.resistance_check.setToolTip(
            "The tunnelling resistance at the setpoint — the bias and current the feedback loop held before it was "
            "opened for the spectrum: R = |V / I|, and the conductance G = 1 / R, also in units of the conductance "
            "quantum G₀ = 2e²/h = 77.48 µS.\nTicked: shown below; unticked: hidden (the data are not changed).")
        self._show_resistance()

    def _show_resistance(self, *_args) -> None:
        """The values below the tick box while it is ticked: R, G (and G / G₀), the setpoint they are of."""
        shown = self.resistance_check.isChecked() and self.resistance_offered()
        self.resistance_label.setVisible(shown)
        if not shown:
            return
        resistance, conductance = self.resistance()
        bias, current, source = self.setpoint()
        ratio = conductance / CONDUCTANCE_QUANTUM
        quantum = f"{ratio:.4g} G₀" if ratio >= 0.01 else f"{times_ten(ratio)} G₀"
        where = "Setpoint" if source == "file" else "Setpoint (first point)"
        corrected = self.x_offset() != 0.0

        def q(value: float, unit: str) -> str:  # (a number and its unit never on two lines)
            return format_quantity(value, unit, 4).replace(" ", "&nbsp;")

        self.resistance_label.setText(
            f"<b>R = {q(resistance, 'Ω')}</b><br>G = {q(conductance, 'S')} ({quantum.replace(' ', '&nbsp;')})"
            f"<br><span style='color:#555'>{where}: {q(bias, 'V')}, {q(abs(current), 'A')}"
            f"{'<br>(offsets taken off)' if corrected else ''}</span>")
        origin = ("given by the file" if source == "file" else
                  "the file gives none: the first point of the sweep, where the feedback left the tip")
        note = ("\nThe Bias auto offset is on: of the bias less its offset (and the current less the amplifier's "
                "offset), as the junction had them." if corrected else "")
        self.resistance_label.setToolTip(f"R = |V / I| at the setpoint ({origin}); G = 1 / R; G₀ = 2e²/h = 77.48 µS."
                                         + note)

    # -- lock-in calibration ---------------------------------------------------
    def _lockin_data(self, signal: str) -> dict:
        """The curves of the signal (each direction) with the current of the same direction, as recorded — against
        the bias only."""
        ds: SpectrumData = self.dataset
        if ds.x.unit != "V":
            return {}
        curves = []
        currents = [c for c in ds.channels if c.name == self.current_name]
        for channel in ds.channels:
            if channel.name != signal:
                continue
            current = next((c for c in currents if c.direction == channel.direction), currents[0] if currents else None)
            x = channel.x if channel.x is not None else ds.x.values
            usable = current is not None and len(current.data) == len(channel.data) and (
                current.x is None if channel.x is None else current.x is not None and np.array_equal(current.x, x))
            curves.append((x, channel.data, current.data if usable else None))
        return {"curves": curves}

    def _show_channel_units(self) -> None:
        """The units in the list of channels: "S" for the signal calibrated."""
        self.channel_list.blockSignals(True)
        for k, channel in enumerate(self.dataset.channels):
            self.channel_list.item(k).setText(f"{channel.label} [{self.calibrated_unit(channel.name, channel.unit)}]")
        self.channel_list.blockSignals(False)

    def _show_channel_colours(self) -> None:
        """Each ticked channel's row: the colour its curve is drawn in (:class:`PlottedChannelsDelegate`), after the
        curves were drawn again or given other Curve drawn settings."""
        drawn = {}
        for data_item, colour in zip(self.plot.getPlotItem().listDataItems(), curve_colours(self.plot)):
            row = getattr(data_item, "channel_row", None)
            if row is not None:
                drawn[row] = colour
        self.channel_list.blockSignals(True)  # (itemChanged: the curves drawn again)
        for k in range(self.channel_list.count()):
            item = self.channel_list.item(k)
            ticked = item.checkState() == QtCore.Qt.CheckState.Checked
            item.setData(CURVE_COLOUR_ROLE, drawn.get(k) if ticked else None)
        self.channel_list.blockSignals(False)

    def _lockin_changed(self) -> None:
        self._show_channel_units()
        self.update_plot()
        self.plot.getPlotItem().vb.enableAutoRange()  # (other values: the graph shows them whole)

    def update_plot(self) -> None:
        ds: SpectrumData = self.dataset
        self.plot.clear()
        self.legend.clear()
        names, units = set(), set()
        for k, channel in enumerate(ds.channels):
            if self.channel_list.item(k).checkState() != QtCore.Qt.CheckState.Checked:
                continue
            style = QtCore.Qt.PenStyle.DashLine if channel.direction == "backward" else QtCore.Qt.PenStyle.SolidLine
            pen = pg.mkPen(pg.intColor(k, hues=9, values=1, maxValue=200), width=1.5, style=style)
            x, y, label, unit = self.curve(channel)
            item = self.plot.plot(x, y, pen=pen, name=label, connect="finite")
            item.signal = (self.signal_name(channel), unit)  # (Curve drawn settings: the second Y axis's title)
            item.data_errors = self.curve_errors(channel, y, unit)  # (± its own errors: Curve drawn settings)
            item.channel_row = k  # (its row in the list of channels: marked in its colour)
            names.add(self.signal_name(channel))
            units.add(unit)
        average = self.average_curve() if self.show_average else None
        if average is not None:
            item = self.plot.plot(average[0], average[1], pen=self.AVERAGE_PEN, name="Average", connect="finite")
            graph_colours.ink(item, self.plot)  # (black on the light colours: the lines' colour, light on dark ones)
            item.signal = (names.copy().pop() if len(names) == 1 else "Average", average[2])
        # (removed from the graph with Delete: still hidden, its Show legend button brings it back)
        set_legend_shown(self.legend, len(self.plot.getPlotItem().listDataItems()) <= self.LEGEND_MAX)
        set_axis_label(self.plot.getAxis("bottom"), ds.x.name, ds.x.unit)
        name = names.pop() if len(names) == 1 else "Signal"
        if len(units) == 1:
            set_axis_label(self.plot.getAxis("left"), name, units.pop())
        else:
            set_axis_label(self.plot.getAxis("left"), "Signal (mixed units)" if units else "", "")
        self.curves_drawn(self.plot)  # Curve drawn settings, measurement
        self.update_processing_label()

    def plotted_curves(self, plot, with_average: bool = True) -> list[tuple[str, np.ndarray, np.ndarray, str]]:
        """The ticked curves as plotted and, if shown and ``with_average``, their average (last)."""
        curves = [(label, x, y, unit) for x, y, label, unit in (self.curve(c) for c in self.shown_channels())]
        average = self.average_curve() if self.show_average and with_average else None
        if average is not None:
            curves.append(("Average", average[0], average[1], average[2]))
        return curves

    def x_quantity(self, plot) -> tuple[str, str]:
        return self.dataset.x.name, self.dataset.x.unit

    def _on_hover(self, scene_pos) -> None:
        if self.measurement is not None:  # the read-out line shows the measurement
            return
        if not self.plot.plotItem.vb.sceneBoundingRect().contains(scene_pos):
            return
        point = self.plot.plotItem.vb.mapSceneToView(scene_pos)
        self.readout.setText(f"{self.dataset.x.name} = {format_quantity(point.x(), self.dataset.x.unit)}"
                             f"   y = {point.y():.4g}")


class SweepOffset:
    """Bias auto offset correction of the windows of spectra on one sweep — line, gate and grid spectroscopies (mixed
    in before :class:`DataWindow`).  One bias offset for every spectrum (an offset of the instrument's bias: the same for
    all of them): the median of the zeros of the currents of each sweep direction (:func:`.median_zero`: not moved by
    a few spectra far off), forward and backward: their mean.  The window's sweep as shown (:attr:`v`, ascending) is
    the recorded one less that offset — the map, the cuts, the normalisations, Measure, the fits and the curves made of
    the window then use it."""

    x_offset_supported = True
    X_OFFSET_SHOWN = "the map and the graphs"  # what then shows the corrected bias (the tool tip)

    def x_offset_offered(self) -> bool:
        """The correction can be offered: spectra against a voltage, with their current recorded."""
        return self.x_offset_check is not None and self.dataset.sweep.unit == "V" and self.current_name is not None

    def _offset_spectra(self) -> list[tuple[np.ndarray, np.ndarray, np.ndarray | None]]:
        """(sweep as recorded, the currents — spectra × sweep —, the dI/dV of the same direction or None) of each sweep
        direction (:func:`.bias_offset`: the median of the currents' zeros)."""
        ds: GridData = self.dataset
        sweep = np.asarray(ds.sweep.values, dtype=float)
        names = didv_channel_names(ds.channels)
        signals = [c for c in ds.channels if names and c.name == names[0]]
        spectra = []
        for channel in ds.channels:
            if channel.name != self.current_name:
                continue
            didv = next((s for s in signals if s.direction == channel.direction and s.data.shape == channel.data.shape),
                        None)
            spectra.append((sweep, spread_spectra(channel.data),
                            spread_spectra(didv.data) if didv is not None else None))
        return spectra

    def _bias_corrected_before(self) -> str:
        """A line or grid saved, or made by another window (Zoom, Redimension…), against the corrected bias."""
        return str(self.dataset.info.get(X_OFFSET_META, ""))

    def _x_offset_tip(self) -> str:
        return ("Bias auto offset correction: the sweep shifted so that the current goes through zero at 0 V — the "
                "median of the biases where the currents of the spectra cross zero (forward and backward: their "
                "mean) is subtracted from the bias of every spectrum and channel; "
                f"{self.X_OFFSET_SHOWN}, the normalisations and the other tools then use the corrected bias.")

    def _with_corrected_sweep(self, dataset: GridData, state: dict) -> tuple[GridData, dict]:
        """``dataset`` (the window's, its sweep in the file's order) against the corrected bias while the correction is
        on — its sweep less the offset, the correction noted in its info (opened again: not shifted twice) — and its
        display ``state`` without the correction; both as they are when it is off."""
        offset = self.x_offset()
        if not offset:
            return dataset, state
        state.pop("x_offset", None)
        sweep = dataclasses.replace(dataset.sweep, values=np.asarray(dataset.sweep.values, dtype=float) - offset)
        return dataclasses.replace(dataset, sweep=sweep, info={**dataset.info, X_OFFSET_META: self.x_offset_text()}), \
            state


class GridWindow(SweepOffset, DataWindow):
    """Map at one sweep value + spectrum at the clicked point (lines use :class:`.LineWindow`); with the map clicked,
    the arrow keys move that point one grid point at a time.

    The sweep runs from its lowest to its highest value: slider from left to
    right, and the red line of the spectrum cannot leave the measured range.
    Channels measured in both sweep directions (``load_file`` splits sweeps
    that go back and forth) are shown forward, backward or as the average of
    both ("Sweep" box).
    """

    preferred_size = (920, 580)  # map and spectrum side by side, the whole control bar
    supports_curve_steps = True
    robust_maps = True  # the colour scale of the maps without their 0.5 % most extreme values (see map_levels)
    #: the expanded mode offers the spectrum of the point marked as one of its pictures (*dI/dV curve*) and the
    #: *Curve selector* (user's wish: grids only — a QPI or gate imaging window shows its maps alone there)
    expanded_spectrum = True
    #: the expanded mode marks the point chosen on its maps (a cross, moved by a click; a gate imaging window: none,
    #: user's wish)
    expanded_marker = True
    #: the Topography button: the main window opens the topography and links it (:meth:`link_topography`)
    topography_requested = QtCore.Signal()
    SELECTION_PEN = pg.mkPen((60, 230, 60), width=2)  # Select points: green crosses
    SELECTION_AREA_COLOUR = QtGui.QColor(0, 150, 255)  # Select areas: blue rectangles
    # The points / areas of the curves windows open stay drawn: those of the one used last green, the others blue.
    ACTIVE_SELECTION_COLOUR = QtGui.QColor(60, 230, 60)
    SELECTION_COLOUR = QtGui.QColor(0, 150, 255)

    def __init__(self, dataset: GridData, parent=None, reverse: bool = False):
        super().__init__(dataset, parent)
        ny, nx, n = dataset.shape
        self.selected = (ny // 2, nx // 2)
        self.history: list[str | dict] = []  # image processing of every map (Smooth, Flatten, Equalize...), in order
        self._maps: dict[tuple, np.ndarray] = {}  # (sweep index, history) -> the map with that processing
        self._undo_kinds: list[str] = []  # "map" / "curve": the order of the processing steps (Undo)
        # Select points / Select areas: (points, areas) of each curves window open (its key, see MainWindow), drawn
        # on the maps and the topography; those of the one used last (active_selection) in green.
        self.selections: dict = {}
        self.active_selection = None
        self._selection_items: list = []
        self.topography_window = None  # the image window of its topography: the point of the spectrum marked
        self._topography_marker: pg.ScatterPlotItem | None = None
        self._topography_items: list = []  # (the selections drawn on it)
        self.expanded = None  # the expanded mode (maps at several sweep values), made when first asked for
        self.normal_geometry: QtCore.QRect | None = None  # (the window's place before the expanded mode)
        self._split_sizes: list[int] | None = None  # (the map's and the spectrum's widths when the spectrum was lent)
        sweep = np.asarray(dataset.sweep.values, dtype=float)
        self.order = np.argsort(np.where(np.isfinite(sweep), sweep, np.inf), kind="stable")
        self.v_measured = sweep[self.order]  # ascending, as recorded
        self.v = self.v_measured.copy()  # as shown: less the bias offset of Bias auto offset correction (_set_sweep)
        self._cubes: dict[tuple[str, str], np.ndarray] = {}  # (name, direction) -> data, sweep ascending
        self._normalised: tuple[tuple, np.ndarray, str] | None = None  # (key, data, unit): last normalisation
        self.current_name = current_channel_name(dataset.channels)  # for (dI/dV) ÷ (I/V)
        self.combo_channel = self._combo(list(dict.fromkeys(c.name for c in dataset.channels)), "Channel")
        self.combo_direction = self._combo(list(DIRECTIONS), "Sweep direction (Average = mean of both)")
        self.norm = Normalisation(self, self.current_name is not None, self.v,
                                  (dataset.sweep.name, dataset.sweep.unit))
        self.combo_norm = self.norm.combo
        self.colormap_name = representation.current().palette_name()
        self._movie_levels: tuple | None = None  # (cube, the min/max of its maps, their processing)
        self.slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.slider.setRange(0, max(n - 1, 0))
        self.slider.setValue(n // 2)
        self.slider.setToolTip(f"{dataset.sweep.name} of the map, from the lowest (left) to the highest (right)")
        self.slider.setMinimumWidth(160)  # never squeezed out by the other controls
        self.sweep_label = QtWidgets.QLabel()
        self.sweep_label.setMinimumWidth(80)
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
        if self._make_lockin("curves", bias=dataset.sweep.unit == "V", current=self.current_name is not None):
            bar.addWidget(self.lockin.check)  # (dI/dV spectra: their lock-in calibration, off at first)
        bar.addStretch(1)
        self.btn_topography = QtWidgets.QPushButton("Topography")
        self.btn_topography.setToolTip("Open the topography recorded with this grid (the point of the spectrum "
                                       "is marked on it)")
        self.btn_topography.clicked.connect(self.topography_requested.emit)
        self.btn_topography.setVisible(dataset.topography is not None)
        bar.addWidget(self.btn_topography)
        self.sweep_bar = QtWidgets.QWidget()  # (hidden in the expanded mode: each map has its own value there)
        bar2 = QtWidgets.QHBoxLayout(self.sweep_bar)
        bar2.setContentsMargins(0, 0, 0, 0)
        bar2.addWidget(QtWidgets.QLabel(f"{dataset.sweep.name}:"))
        bar2.addWidget(self.slider, 1)
        bar2.addWidget(self.sweep_label)

        self.map = ImagePlot()
        self.map.robust = self.robust_maps  # a single spike must not hide the map
        self.map.set_scale_bar(new_scale_bar())  # (as on images: in the unit of its X axis)
        self.reversed_colours = reverse
        self.map.set_colormap(self.colormap_name, reverse)
        self.spectrum = pg.PlotWidget(background="w")  # no grid at first (grid button in the graph)
        style_plot(self.spectrum)
        add_grid_button(self.spectrum)
        self.curve = self.spectrum.plot(pen=pg.mkPen((30, 90, 200), width=1.5), connect="finite")
        finite = self.v[np.isfinite(self.v)]
        self.sweep_line = pg.InfiniteLine(angle=90, movable=True, pen=pg.mkPen((220, 40, 40), width=2),
                                          hoverPen=pg.mkPen((255, 120, 0), width=3),
                                          bounds=(float(finite.min()), float(finite.max())) if finite.size else None)
        self.sweep_line.setToolTip(f"Drag to change the map (between the lowest and the highest "
                                   f"{name_in_text(dataset.sweep.name)})")
        self.spectrum.addItem(self.sweep_line)
        self.norm.attach(self.spectrum)
        self.marker = pg.ScatterPlotItem(size=14, symbol="+", pen=pg.mkPen((0, 200, 255), width=2))
        self.map.plot.addItem(self.marker)

        self.split = QtWidgets.QSplitter()
        self.split.addWidget(self.map)
        add_create_window_button(self.spectrum, lambda: self.create_curve_window(self.spectrum))  # (in its corner)
        # the map's: in its corner, beside its "A" button (user's wish) — the map shown as an image window
        add_map_create_window_button(self.map, lambda: self.open_map_window(),
                                     f"The map shown (at this {name_in_text(dataset.sweep.name)}) in an image window "
                                     "of its own, as shown: its processing, colours and contrast")
        self.split.addWidget(self.spectrum)
        self.stack = QtWidgets.QStackedWidget()  # the map and the spectrum, or the expanded mode
        self.stack.addWidget(self.split)
        layout = QtWidgets.QVBoxLayout(self.view)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(bar)
        layout.addWidget(self.sweep_bar)
        layout.addWidget(self.stack, 1)
        self._show_x_offset_option()

        self.combo_channel.currentIndexChanged.connect(self._on_channel_changed)
        self.combo_direction.currentIndexChanged.connect(self._on_channel_changed)
        self.norm.changed.connect(self._on_channel_changed)
        self.slider.valueChanged.connect(self._on_sweep_changed)
        self.sweep_line.sigPositionChanged.connect(self._on_sweep_line_moved)
        self.map.clicked.connect(self._on_map_clicked)
        self.map.enable_arrow_keys(lambda: self.selected)  # (the map clicked: the arrow keys move the point, 1 pixel)
        self.map.hovered.connect(self._on_hover)
        self.register_plots(self.map, self.spectrum)
        self.update_title()
        self._on_channel_changed()

    def title_details(self) -> str:
        """The size of the mapped area, e.g. "33.7 nm × 33.7 nm"."""
        ds: GridData = self.dataset
        rows, cols, _ = ds.shape
        return frame_size_text(ds.x_size, ds.y_size, ds.xy_unit, cols, rows)

    # -- the displayed signal --------------------------------------------
    def _channel(self, name: str, direction: str) -> Channel | None:
        return next((c for c in self.dataset.channels if c.name == name and c.direction == direction), None)

    def has_both_directions(self) -> bool:
        name = self.combo_channel.currentText()
        return self._channel(name, "forward") is not None and self._channel(name, "backward") is not None

    def direction(self) -> str:
        """"forward", "backward", "average", or "" when the channel has a single direction."""
        return self.combo_direction.currentText().lower() if self.has_both_directions() else ""

    def normalisation(self) -> str:
        """Key of the normalisation applied (see :data:`NORMALISATIONS`)."""
        return self.norm.key()

    def _raw(self, name: str, direction: str) -> np.ndarray:
        """A channel as measured — in siemens when it is the signal of the lock-in calibration —, (rows, columns,
        sweep ascending), in ``direction`` ("forward", "backward", "average", or "" for its only direction); cached."""
        key = (name, direction)
        if key not in self._cubes:
            if direction == "average":
                data = nanmean(np.stack([self._channel(name, d).data for d in ("forward", "backward")]), axis=0)
            elif direction:
                data = self._channel(name, direction).data
            else:
                data = next(c for c in self.dataset.channels if c.name == name).data
            unit = next(c.unit for c in self.dataset.channels if c.name == name)
            self._cubes[key] = self.calibrated(name, _reorder_last_axis(data, self.order), unit)[0]
        return self._cubes[key]

    def cube(self) -> np.ndarray:
        """Displayed signal, (rows, columns, sweep) with the sweep ascending (cached):
        after the curve processing (derivative...) and the normalisation."""
        name, direction, method = self.combo_channel.currentText(), self.direction(), self.normalisation()
        raw = self._raw(name, direction)
        if method == "none" and not self.curve_steps:
            return raw
        key = (name, direction, method, self.norm.point if method in NEEDS_POINT else None, self.curve_steps_key())
        if self._normalised is None or self._normalised[0] != key:
            sweep_unit = self.dataset.sweep.unit
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)  # large grids: ~1 s
            try:
                values, unit = apply_curve_steps(raw, self.v, self.curve_steps, self._signal_unit(), sweep_unit)
                if method != "none":
                    current = None
                    if method in NEEDS_CURRENT and self.current_name is not None:
                        current = self._raw(self.current_name, self._current_direction(direction))
                    is_current = name == self.current_name and not self.curve_steps  # derived: already dI/dV
                    values, unit = normalise(values, self.v, method, current, signal_is_current=is_current,
                                             unit=unit, x_unit=sweep_unit, at=self.norm.point)
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
            self._normalised = (key, values, unit)
        return self._normalised[1]

    def _curve_steps_changed(self) -> None:
        self._on_channel_changed()

    def _current_direction(self, direction: str) -> str:
        """Direction of the current used with a signal shown in ``direction``."""
        both = all(self._channel(self.current_name, d) is not None for d in ("forward", "backward"))
        return (direction or "forward") if both else ""

    def unit(self) -> str:
        """Unit of the displayed values ("a.u." when normalised, ...)."""
        if self.normalisation() == "none" and not self.curve_steps:
            return self._signal_unit()
        self.cube()
        return self._normalised[2]

    def _signal_unit(self) -> str:
        """The unit of the channel shown, before its processing: "S" when it is the signal calibrated."""
        return self.calibrated_unit(self.channel.name, self.channel.unit)

    @property
    def channel(self) -> Channel:
        """The channel shown (for the average: the forward one, for its name and unit)."""
        name, direction = self.combo_channel.currentText(), self.direction()
        return self._channel(name, "forward" if direction == "average" else direction) \
            or next(c for c in self.dataset.channels if c.name == name)

    def label(self) -> str:
        """Name of the displayed signal, e.g. "Current (average)", "LI Demod 1 X (normalised)"."""
        direction = self.direction()
        name = f"{self.channel.name} ({direction})" if direction else self.channel.name
        name = curve_steps_name(name, self.curve_steps, self.dataset.sweep.name)
        return normalised_name(name, self.normalisation())

    def displayed_spectra(self) -> tuple[np.ndarray, str, str]:
        """Every spectrum of the grid as displayed (Average spectrum): (spectra × sweep ascending, name, unit)."""
        cube = self.cube()
        return cube.reshape(-1, cube.shape[-1]), self.label(), self.unit()

    # -- image processing of the maps (Smooth, Flatten, Equalize) ----------
    def processed_map(self, index: int | None = None) -> np.ndarray:
        """The map at sweep index ``index`` (default: the one shown) as displayed: the signal shown with the image
        processing of the maps (:attr:`history`) — the spectra are not changed by it."""
        index = self.slider.value() if index is None else int(index)
        layer = self.cube()[:, :, index]
        if not self.history:
            return layer
        key = (index, history_key(self.history))
        if key not in self._maps:
            if len(self._maps) > 512:  # (memory bounded)
                self._maps.clear()
            self._maps[key] = apply_history(layer, self.history)
        return self._maps[key]

    def processed_data(self) -> np.ndarray:
        """The map shown with its processing (as an image window's: the Flatten and Equalize windows)."""
        return self.processed_map()

    def displayed_quantity(self) -> tuple[str, str]:
        """(name, unit) of the maps' values: the signal shown, named after the processing of the maps as an image's
        (a derivative: a change per pixel; equalized: ranks)."""
        return processed_quantity(self.label(), self.unit(), self.history)

    @staticmethod
    def z_offset() -> float:
        return 0.0  # (maps of a grid: absolute values)

    def apply_step(self, step: str | dict) -> None:
        """One more image processing step on every map (Smooth, Flatten, Equalize, Derivative, Nonlinear
        filters...); the spectra are not changed by it.  Raises ValueError (and keeps the previous steps) for an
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
        self._maps.clear()
        self._update_layer(keep_levels=False)
        self.update_processing_label()
        self._refresh_expanded()

    def apply_curve_step(self, step: dict) -> None:
        super().apply_curve_step(step)
        self._undo_kinds.append("curve")

    def undo_last(self) -> bool:
        """Undo the last processing step, of the maps or of the spectra (in the order applied); False: none."""
        kind = self._undo_kinds.pop() if self._undo_kinds else ("map" if self.history else "curve")
        if kind == "map" and self.history:
            self.set_history(self.history[:-1])
            return True
        if self.curve_steps:
            self.undo_curve_step()
            return True
        return False

    # -- copying, saving --------------------------------------------------
    def data_text(self, plot, digits: int = 6, header: bool = True) -> tuple[str, str]:
        """The map at the selected sweep value, or the spectrum at the selected point."""
        sweep = self.dataset.sweep
        if plot is self.spectrum:
            row, col = self.selected
            columns = [(sweep.name, sweep.unit, self.v), (self.label(), self.unit(), self.cube()[row, col, :])]
            return curve_data(columns, f"spectrum at point [{row}, {col}]", digits, header)
        layer = self.processed_map()
        name, unit = self.displayed_quantity()
        text, unit = matrix_text(layer, unit, digits)
        at = format_quantity(float(self.v[self.slider.value()]), sweep.unit)
        return text, f"{layer.shape[0]}×{layer.shape[1]} map of {name} at {at}, in {unit or 'relative units'}"

    def export_details(self, plot) -> dict[str, str]:
        details = super().export_details(plot)
        details["Channel"] = self.label()
        if plot is self.spectrum:
            details["Point"] = f"[{self.selected[0]}, {self.selected[1]}] (row, column)"
        else:
            sweep = self.dataset.sweep
            details[sweep.name] = format_quantity(float(self.v[self.slider.value()]), sweep.unit, 6)
        return details

    def _signal_steps(self) -> list[str]:
        """The processing of the signal (the spectra and the maps): first the bias corrected (on the bias as
        recorded)."""
        steps = [self.x_offset_text()] if self.x_offset() else []
        steps += [text for text in (self.lockin_text(self.channel.name),) if text]
        steps += ["average of the forward and backward sweeps"] if self.direction() == "average" else []
        steps += [curve_step_text(step) for step in self.curve_steps]
        if self.normalisation() != "none":
            steps.append(self.norm.text())
        return steps

    def processing_steps(self) -> list[str]:
        return self._signal_steps() + [f"maps {image_step_text(step)}" for step in self.history]

    def processed_dataset(self) -> tuple[SPMData, dict]:
        """With "Average", curve processing or a normalisation: the displayed signal as a new first channel (the
        processing of the maps stays a display setting).  With Bias auto offset correction: every channel against
        the corrected bias (the grid's sweep less the offset)."""
        dataset, state = super().processed_dataset()
        dataset, state = self._with_corrected_sweep(dataset, state)
        steps = self._signal_steps()
        if len(steps) <= (1 if self.x_offset() else 0):  # (none, or the bias corrected only: the channels as they are)
            return dataset, state
        name = self.channel.name + (" (fwd/bwd average)" if self.direction() == "average" else "")
        name = normalised_name(curve_steps_name(name, self.curve_steps, dataset.sweep.name), self.normalisation())
        if any(c.name == name for c in dataset.channels):  # (e.g. only calibrated: another name than the file's)
            name += " (processed)"
        values = np.empty_like(self.cube())
        values[..., self.order] = self.cube()  # back to the sweep order of the dataset
        channel = Channel(name=name, unit=self.unit(), data=values, meta={"Processing": " → ".join(steps)})
        state.update(channel=name, direction=DIRECTIONS[0], normalisation=0, curve_steps=[])
        state.pop("lockin", None)  # (the signal shown: already in siemens)
        return dataclasses.replace(dataset, channels=[channel, *dataset.channels]), state

    # -- new grids made of this one (Redimension, Recalibrate) -------------------
    DERIVED_STATE = ("tab", "curve_styles", "legend_places", "channel", "direction", "normalisation",
                     "normalisation_point", "colormap", "palette", "reverse", "curve_steps", "sweep_index",
                     "map_processing")

    def _derived(self, note: str) -> tuple[GridData, dict]:
        """This grid as displayed, for a new window made of it: the file's channels and — processed (the lock-in
        calibration, the curve processing, a normalisation...) — the signal shown first (:meth:`processed_dataset`),
        ``note`` added to the processing of every channel; and the new window's display (the same signal, colours,
        sweep value and processing of the maps)."""
        processed, state = self.processed_dataset()
        channels = [dataclasses.replace(c, meta={**c.meta, "Processing": " → ".join(
            t for t in (c.meta.get("Processing", ""), note) if t)}) for c in processed.channels]
        return dataclasses.replace(processed, channels=channels), \
            {key: state[key] for key in self.DERIVED_STATE if key in state}

    def redimensioned(self, rows: int, cols: int) -> tuple[GridData, dict]:
        """Redimension: the grid on ``rows`` × ``cols`` points over the same frame, as displayed (the signal shown
        with its processing, the lock-in calibration too), as a new grid "… (redimension)", and its display."""
        ny, nx, _n = self.dataset.shape
        grid, state = self._derived(f"redimension {nx}×{ny} → {cols}×{rows} points")
        return redimension_grid(grid, rows, cols), state

    def mirrored(self, kind: str) -> tuple[GridData, dict]:
        """Horizontal mirror (left ↔ right) or vertical mirror (top ↔ bottom): this grid as displayed (the signal
        shown with its processing, the lock-in calibration too) as a new grid "… (horizontal mirror)" — its spectra,
        tip positions and topography in the mirrored places, the frame kept —, and its display: the processing of
        the maps taken again on the mirrored maps (the areas of its steps mirrored with them)."""
        grid, state = self._derived(MIRROR_NOTES[kind])
        shape = self.dataset.shape[:2]
        state["map_processing"] = [mirrored_step(step, kind, shape) for step in state.get("map_processing", [])]
        return mirror_grid(grid, kind), state

    def rotated(self, degrees: float, expand: bool = True, fill: str = "none") -> tuple[GridData, dict]:
        """Rotate (user's wish: the image tools of a grid): this grid as displayed turned by ``degrees``
        (counter-clockwise) as a new grid "… (rotated …°)" — every map, the tip positions and the topography turned
        (:func:`.processing.grid.rotate_grid`) —, and its display: the processing of the maps taken again on the turned
        maps (the steps holding areas drawn on the map — Flatten plus — left out: their areas are not turned)."""
        grid, state = self._derived(f"rotated by {degrees:g}°")
        state["map_processing"] = [step for step in state.get("map_processing", [])
                                   if not (isinstance(step, dict) and isinstance(step.get("regions"), list))]
        state.pop("selected", None)  # (the points chosen: other places now)
        return rotate_grid(grid, degrees, expand, fill), state

    def recalibrated(self, x_cal, y_cal, z_cal) -> tuple[GridData, dict]:
        """Recalibrate (``*_cal``: :class:`~.curve_tools.AxisRecalibration` of the map's X, Y and Z): the frame's
        width and height × their factor (another unit possible; a negative factor mirrors the grid; X and Y keep one
        unit; the map starts at 0: no offset) and the signal shown — as displayed, e.g. in siemens — × factor +
        offset (another unit possible, e.g. pS → nS), as a new grid "… (recalibrated)", and its display."""
        notes = [f"{axis} {cal.text()}" for axis, cal in (("X", x_cal), ("Y", y_cal)) if not cal.is_identity()]
        notes += [z_cal.note("Z")] if z_cal.note("Z") else []
        grid, state = self._derived("recalibrated: " + "; ".join(notes) if notes else "recalibrated (no change)")
        changes: dict = {"name": f"{self.dataset.name} (recalibrated)"}
        if not (x_cal.is_identity() and y_cal.is_identity()):
            (x0, y0, width, height), _unit = self._spatial_rect()
            (left, right), x_unit = x_cal.apply(np.array([x0, x0 + width]))
            (bottom, top), y_unit = y_cal.apply(np.array([y0, y0 + height]))
            if parse_unit(x_unit)[1] != parse_unit(y_unit)[1]:
                raise ValueError(f"The X and Y of a grid keep one unit ({x_unit or 'none'} and {y_unit or 'none'} "
                                 "chosen)")
            sized = grid.x_size > 0 and grid.y_size > 0
            grid = recalibrate_grid_frame(dataclasses.replace(grid, x_size=grid.x_size if sized else width,
                                                              y_size=grid.y_size if sized else height),
                                          (right - left) / width, (top - bottom) / height, x_unit)
        if not z_cal.is_identity():  # the signal shown
            shown = state.get("channel", self.channel.name)
            changes["channels"] = [dataclasses.replace(c, **dict(zip(("data", "unit"), z_cal.apply(c.data))))
                                   if c.name == shown else c for c in grid.channels]
        return dataclasses.replace(grid, **changes), state

    @staticmethod
    def relative_z(index: int | None = None) -> bool:
        return False  # (maps of a grid: absolute values)

    # -- display settings --------------------------------------------------
    def view_state(self) -> dict:
        state = super().view_state()
        state.update(channel=self.combo_channel.currentText(), direction=self.combo_direction.currentText(),
                     colormap=self.colormap_name, palette=colormap_state(self.colormap_name),
                     reverse=self.reversed_colours, sweep_index=self.slider.value(), selected=list(self.selected),
                     map=self.map.view_state(), spectrum_range=self._plot_range(self.spectrum),
                     curve_steps=[dict(s) for s in self.curve_steps], **self.norm.state(),
                     map_processing=[dict(s) if isinstance(s, dict) else s for s in self.history])
        if self.expanded is not None:
            state["expanded"] = {"on": self.is_expanded(), **self.expanded.state()}
        return state

    def apply_view_state(self, state: dict) -> None:
        self._apply_lockin_state(state)
        if self.x_offset_check is not None:  # (the bias corrected or not, before the signal is shown again)
            self._apply_x_offset_state(state)
            self._set_sweep()
        self._cubes.clear()  # (the signal again, calibrated or not)
        self._normalised = None
        channel = state.get("channel", 0)
        if isinstance(channel, int):  # older versions: index in the list of channel labels
            channels = self.dataset.channels
            if 0 <= channel < len(channels):
                self.combo_channel.setCurrentText(channels[channel].name)
                if channels[channel].direction:
                    self.combo_direction.setCurrentText(channels[channel].direction.capitalize())
        else:
            self.combo_channel.setCurrentText(channel)
            self.combo_direction.setCurrentText(state.get("direction", DIRECTIONS[0]))
        self.curve_steps = [dict(step) for step in state.get("curve_steps", [])]
        self.norm.apply_state(state)  # shows the signal again (with the curve processing)
        self.slider.setValue(state.get("sweep_index", self.slider.value()))
        if state.get("selected"):
            ny, nx, _ = self.dataset.shape  # (a zoom: the point kept within the grid)
            row, col = state["selected"]
            self._on_map_clicked(min(max(int(row), 0), ny - 1), min(max(int(col), 0), nx - 1))
        self.set_colormap(restore_colormap(state.get("colormap", DEFAULT_COLORMAP), state.get("palette")))
        self.set_colours_reversed(bool(state.get("reverse", False)))
        self.set_history(list(state.get("map_processing", [])))
        self.map.apply_view_state(state.get("map", {}))
        self._set_plot_range(self.spectrum, state.get("spectrum_range"))
        expanded = state.get("expanded")
        if expanded:
            self.set_expanded(bool(expanded.get("on")), expanded)
        super().apply_view_state(state)

    # -- lock-in calibration ------------------------------------------------
    def _lockin_data(self, signal: str) -> dict:
        """The average spectrum of the signal over the grid (each direction) with the current's of the same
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
        self._cubes.clear()
        self._normalised = None
        self._on_channel_changed()

    # -- Bias auto offset correction (SweepOffset) ---------------------------
    def bias_plots(self) -> list[pg.PlotWidget]:
        return [self.spectrum]

    def _set_sweep(self) -> None:
        """The sweep as shown (:attr:`v`): as recorded, less the bias offset while Bias auto offset correction is
        on; the red line of the spectrum within it, the normalisation on it, the signal processed again (the I/V
        normalisations, a point chosen: of the bias)."""
        self.v = self.v_measured - self.x_offset()
        finite = self.v[np.isfinite(self.v)]
        if finite.size:
            self.sweep_line.blockSignals(True)  # (placed again with the map shown)
            self.sweep_line.setBounds((float(finite.min()), float(finite.max())))
            self.sweep_line.blockSignals(False)
        self.norm.sweep = np.sort(finite)
        self._normalised = None
        self._maps.clear()

    def _x_offset_changed(self, *_args) -> None:
        """On or off: the spectrum and the maps' sweep values against the bias as corrected (or as recorded), the
        spectrum shown whole."""
        self._set_sweep()
        self._on_channel_changed()
        self._show_whole_x(self.spectrum)

    # -- helpers ---------------------------------------------------------
    def _spatial_rect(self) -> tuple[tuple[float, float, float, float], str]:
        ds: GridData = self.dataset
        ny, nx, _ = ds.shape
        if ds.x_size > 0 and ds.y_size > 0:
            return (0.0, 0.0, ds.x_size, ds.y_size), ds.xy_unit
        return (0.0, 0.0, float(nx), float(ny)), "px"

    # -- updates ---------------------------------------------------------
    def _on_channel_changed(self) -> None:
        self.combo_direction.setEnabled(self.has_both_directions())
        self._maps.clear()  # (another signal: other maps)
        sweep = self.dataset.sweep
        set_axis_label(self.spectrum.getAxis("bottom"), sweep.name, sweep.unit)
        set_axis_label(self.spectrum.getAxis("left"), self.label(), self.unit())
        self._update_spectrum()
        self._on_sweep_changed(self.slider.value(), keep_levels=False)
        self.update_processing_label()
        self._refresh_expanded()

    def movie_palette(self) -> bool:
        """Colour scale of the whole grid (all sweep values), File ▸ Settings ▸ Palette range."""
        return representation.current().movie_palette == "movie"

    def map_levels(self, values: np.ndarray) -> tuple[float, float]:
        """The colour range of maps: without their 0.5 % most extreme values (:attr:`robust_maps`), else from their
        lowest to their highest value (as images)."""
        return robust_levels(values) if self.robust_maps else data_levels(values)

    def _cube_levels(self) -> tuple[float, float]:
        """Colour range of the maps as displayed at every sweep value (:meth:`map_levels`; cached)."""
        cube = self.cube()
        key = history_key(self.history)
        if self._movie_levels is None or self._movie_levels[0] is not cube or self._movie_levels[2] != key:
            values = cube if not self.history else np.stack([self.processed_map(k) for k in range(cube.shape[2])],
                                                            axis=2)
            self._movie_levels = (cube, self.map_levels(values), key)
        return self._movie_levels[1]

    def _update_layer(self, keep_levels: bool) -> None:
        rect, unit = self._spatial_rect()
        levels = self._cube_levels() if self.movie_palette() else None
        self.map.set_image(self.processed_map(), rect, keep_levels=keep_levels, levels=levels)
        self.map.set_labels(("X", unit), ("Y", unit), self.displayed_quantity())
        self.displayed_changed.emit()  # (the profiles drawn on the map: at the sweep value shown)

    def profile_notes(self) -> list[str]:
        """The sweep value of the map shown (its profiles follow the slider)."""
        sweep = self.dataset.sweep
        return [f"map at {sweep.name} = {format_quantity(float(self.v[self.slider.value()]), sweep.unit)}"] \
            if len(self.v) else []

    def sweep_value_text(self, index: int) -> str:
        """The sweep value of the map at sweep index ``index``, as written beside the slider and under each map of
        the expanded mode (e.g. "-258.4 µV")."""
        return format_quantity(float(self.v[index]) if len(self.v) else 0.0, self.dataset.sweep.unit)

    def _on_sweep_changed(self, index: int, keep_levels: bool | None = None) -> None:
        """Show the map at sweep index ``index``.  With the movie palette the colour scale
        (and the contrast chosen with the handles) stays the same for every sweep value."""
        value = float(self.v[index]) if len(self.v) else 0.0
        self.sweep_label.setText(self.sweep_value_text(index))
        self.sweep_line.blockSignals(True)
        self.sweep_line.setValue(value)
        self.sweep_line.blockSignals(False)
        self._update_layer(keep_levels=self.movie_palette() if keep_levels is None else keep_levels)

    def apply_representation(self, settings) -> None:
        super().apply_representation(settings)
        self._update_layer(keep_levels=False)  # palette range
        self._refresh_expanded()

    def _on_sweep_line_moved(self) -> None:
        index = int(np.nanargmin(np.abs(self.v - self.sweep_line.value())))
        if index != self.slider.value():
            self.slider.setValue(index)

    def _on_map_clicked(self, row: int, col: int) -> None:
        self.selected = (row, col)
        self._update_spectrum()

    def _point_xy(self, row: int, col: int) -> tuple[float, float]:
        """The centre of grid point (``row``, ``col``) on the map, in its axis units."""
        ny, nx, _ = self.dataset.shape
        rect, _ = self._spatial_rect()
        return rect[0] + (col + 0.5) * rect[2] / nx, rect[1] + (ny - row - 0.5) * rect[3] / ny

    def _update_spectrum(self) -> None:
        row, col = self.selected
        self.curve.setData(self.v, self.cube()[row, col, :])
        self.marker.setData(*([v] for v in self._point_xy(row, col)))
        self.spectrum.setTitle(f"Spectrum at point [{row}, {col}]", size=f"{portable.figure_pt(9)}pt")
        self.curves_drawn(self.spectrum)  # Curve drawn settings, measurement
        self._update_topography_marker()
        if self.expanded is not None:
            self.expanded.refresh_overlays()

    def set_colormap(self, name: str) -> None:
        super().set_colormap(name)
        self._refresh_expanded()

    def set_colours_reversed(self, reverse: bool) -> None:
        super().set_colours_reversed(reverse)
        self._refresh_expanded()

    # -- zoom, selections, the map as an image -----------------------------
    def frame(self) -> tuple[QtCore.QRectF, str]:
        """Where the map is drawn (axis units) and the unit of its axes (Zoom)."""
        rect, unit = self._spatial_rect()
        return QtCore.QRectF(*rect), unit

    def zoom_dataset(self, region: list[int]) -> GridData:
        """Zoom: the spectra of the area ``region`` ([row0, row1, col0, col1], row 0 at the top) as a new grid."""
        return crop_grid(self.dataset, region)

    def points_dataset(self, points: list[tuple[int, int]], areas: bool = False) -> SpectrumData:
        """The spectra at the grid points ``points`` [(row, column)] as displayed (signal, sweep direction, curve
        processing, normalisation), each one a curve of a new dataset: "Curve from …" (Select points) or "All
        curves from …" (``areas``: Select areas).  Points without data are left out."""
        ds: GridData = self.dataset
        cube, label, unit = self.cube(), self.label(), self.unit()
        channels = [Channel(name=f"[{row}, {col}]", unit=unit, data=np.array(cube[row, col, :], dtype=float),
                            meta={"Signal": label, "Grid point": f"[{row}, {col}] (row, column)",
                                  **self.x_offset_meta()},  # (against the corrected bias: not shifted again)
                            position=point_position(ds, row, col))
                    for row, col in points if np.isfinite(cube[row, col, :]).any()]
        if not channels:
            raise ValueError("The points chosen have no data")
        info = {"Curves from": ds.name, "Signal": label, "Points": len(channels),
                "Processing": self.processing_text() or "none"}
        return SpectrumData(name=f"{'All curves' if areas else 'Curve'} from {ds.name}", source_path=ds.source_path,
                            source_format="Grid spectroscopy", channels=channels,
                            x=Axis(name=ds.sweep.name, unit=ds.sweep.unit, values=np.array(self.v, dtype=float)),
                            info=info)

    def areas_dataset(self, regions: list[list[int]]) -> SpectrumData:
        """Select areas: every spectrum inside the areas ``regions`` (each point once), as :meth:`points_dataset`."""
        return self.points_dataset(region_points(regions, self.dataset.shape), areas=True)

    def open_map_window(self, index: int | None = None, levels: tuple[float, float] | None = None) -> ImageData:
        """Create window (in the map's corner, beside its "A" button; under each map of the expanded mode): the map
        shown — or the map at sweep index ``index``, in the colour range ``levels`` — in an image window of its own,
        as shown (:meth:`map_dataset`)."""
        image, state = self.map_dataset(index, levels)
        self.open_with_state.emit(image, state)
        return image

    def map_dataset(self, index: int | None = None,
                    levels: tuple[float, float] | None = None) -> tuple[ImageData, dict]:
        """The map as an image (Create window of the map): the map shown (the signal at the sweep value shown) as an
        image, and its window's display:
        the processing of the maps (undoable there), the colours and contrast, the zoom — the same picture.  The
        image keeps the colour scale of the grid's maps (without their most extreme values: :data:`ROBUST_INFO`;
        maps without :attr:`robust_maps`: from the lowest to the highest value, as images).  ``index``: the map at
        that sweep index instead (a map of the expanded mode), shown whole in the colour range ``levels`` (its
        own, as the expanded mode draws it)."""
        ds: GridData = self.dataset
        index = self.slider.value() if index is None else int(index)
        value, sweep = float(self.v[index]), ds.sweep
        label = self.label()
        at = format_quantity(value, sweep.unit)
        processing = self.processing_text()
        meta = {"Map of": ds.name, sweep.name: at}
        if self._signal_steps():
            meta["Processing"] = " → ".join(self._signal_steps())
        channel = Channel(name=label, unit=self.unit(), data=np.array(self.cube()[:, :, index], dtype=float), meta=meta)
        sized = ds.x_size > 0 and ds.y_size > 0
        image = ImageData(name=f"{ds.name} ({label} at {at})", source_path=ds.source_path,
                          source_format=ds.source_format, channels=[channel], metadata=ds.metadata,
                          info={**ds.info, "Map of": ds.name, sweep.name: (value, sweep.unit),
                                **({"Processing": processing} if processing else {}),
                                **({ROBUST_INFO: ROBUST_TEXT} if self.robust_maps else {})},
                          x_size=ds.x_size if sized else 0.0, y_size=ds.y_size if sized else 0.0,
                          x_offset=ds.x_offset, y_offset=ds.y_offset, angle=ds.angle, xy_unit=ds.xy_unit)
        view = self.map.view_state()
        if levels is not None:  # (a map of the expanded mode: its own colour range, the whole map)
            view = {**{key: value for key, value in view.items() if key != "range"},
                    "levels": [float(v) for v in levels]}
        state = {"channel": 0, "colormap": self.colormap_name, "palette": colormap_state(self.colormap_name),
                 "processing": [dict(s) if isinstance(s, dict) else s for s in self.history],
                 "reverse": self.reversed_colours, "map": view}
        return image, state

    # -- the points / areas of Select points, Select areas ---------------------
    def add_selection(self, key, points=(), regions=()) -> None:
        """The points [(row, column)] or areas ([row0, row1, col0, col1]) whose curves window is ``key``: drawn on
        the map, the maps of the expanded mode and the topography window while that window is open (see
        :meth:`remove_selection`); the active selection (green) until another one is."""
        self.selections[key] = ([(int(r), int(c)) for r, c in points], [[int(v) for v in region] for region in regions])
        self.active_selection = key
        self._draw_selections()

    def remove_selection(self, key) -> None:
        """The curves window ``key`` closed: its points / areas leave the maps."""
        if self.selections.pop(key, None) is not None:
            if self.active_selection == key:
                self.active_selection = None
            self._draw_selections()

    def set_active_selection(self, key) -> bool:
        """The points / areas of the curves window ``key`` in green (it was activated), the others blue; False if
        it shows no selection of this grid."""
        if key not in self.selections:
            return False
        if key != self.active_selection:
            self.active_selection = key
            self._draw_selections()
        return True

    @property
    def selection_points(self) -> list[tuple[int, int]]:
        """Every point drawn (Select points), of every curves window open."""
        return [point for points, _regions in self.selections.values() for point in points]

    @property
    def selection_regions(self) -> list[list[int]]:
        """Every area drawn (Select areas), of every curves window open."""
        return [region for _points, regions in self.selections.values() for region in regions]

    def selection_marks(self) -> list[tuple[list, list, bool]]:
        """(points, areas, active) of each selection drawn; the active one last (drawn on top)."""
        marks = [(points, regions, key == self.active_selection) for key, (points, regions) in self.selections.items()]
        return sorted(marks, key=lambda mark: mark[2])

    def selection_colour(self, active: bool) -> QtGui.QColor:
        return self.ACTIVE_SELECTION_COLOUR if active else self.SELECTION_COLOUR

    def _draw_selections(self) -> None:
        """The selections on the map (crosses, rectangles), the maps of the expanded mode and the topography."""
        from .image_tools import _AreaRect  # here: image_tools builds on the Qt widgets, not on this module

        box = self.map.plot.vb
        for item in self._selection_items:
            box.removeItem(item)
        self._selection_items = []
        for points, regions, active in self.selection_marks():
            colour, z = self.selection_colour(active), 19 if active else 18
            if points:
                crosses = pg.ScatterPlotItem(size=12, symbol="+", pen=pg.mkPen(colour, width=2))
                crosses.setData(*zip(*(self._point_xy(r, c) for r, c in points)))
                crosses.setZValue(z)
                box.addItem(crosses, ignoreBounds=True)
                self._selection_items.append(crosses)
            for region in regions:
                item = _AreaRect(self.map.region_rect(region))
                pen = QtGui.QPen(colour, 2.0)
                pen.setCosmetic(True)
                item.setPen(pen)
                item.setZValue(z)
                box.addItem(item, ignoreBounds=True)
                self._selection_items.append(item)
        self._draw_topography_selections()
        if self.expanded is not None:
            self.expanded.refresh_overlays()

    # -- its topography ------------------------------------------------------
    def link_topography(self, window: "ImageWindow") -> None:
        """``window`` shows this grid's topography: the point of the spectrum shown is marked on it (a cyan +, as on
        the map) and follows the clicks on the map; its Replace image button is shown."""
        self.topography_window = window
        self._topography_marker = pg.ScatterPlotItem(size=14, symbol="+", pen=pg.mkPen((0, 200, 255), width=2))
        self._topography_marker.setZValue(18)
        window.plot.plot.addItem(self._topography_marker)
        window.btn_replace.setVisible(True)
        window.destroyed.connect(self._topography_closed)
        self._update_topography_marker()
        self._draw_topography_selections()

    def _topography_closed(self, *_args) -> None:
        self.topography_window, self._topography_marker, self._topography_items = None, None, []

    def _draw_topography_selections(self) -> None:
        """The selections (points, areas: as on the map, the active one green) on the linked topography window, where
        they are on its image (an area of a turned frame: turned)."""
        window = self.topography_window
        if window is None:
            return
        try:
            box = window.plot.plot.vb
            for item in self._topography_items:
                box.removeItem(item)
            self._topography_items = []
            x0, y0, w, h = window.plot.extent
            image = window.dataset
            for points, regions, active in self.selection_marks():
                colour, z = self.selection_colour(active), 19 if active else 18
                places = [point_on_image(self.dataset, r, c, image) for r, c in points]
                places = [(x0 + fx * w, y0 + fy * h) for fx, fy in places if 0.0 <= fx <= 1.0 and 0.0 <= fy <= 1.0]
                if places:
                    crosses = pg.ScatterPlotItem(size=12, symbol="+", pen=pg.mkPen(colour, width=2))
                    crosses.setData(*zip(*places))
                    crosses.setZValue(z)
                    box.addItem(crosses, ignoreBounds=True)
                    self._topography_items.append(crosses)
                for region in regions:
                    corners = region_corners(self.dataset, region, image)
                    item = QtWidgets.QGraphicsPolygonItem(
                        QtGui.QPolygonF([QtCore.QPointF(x0 + fx * w, y0 + fy * h) for fx, fy in corners]))
                    pen = QtGui.QPen(colour, 2.0)
                    pen.setCosmetic(True)
                    item.setPen(pen)
                    item.setZValue(z)
                    box.addItem(item, ignoreBounds=True)
                    self._topography_items.append(item)
        except RuntimeError:  # (the window was closed)
            self._topography_closed()

    def topography_point(self) -> tuple[float, float] | None:
        """Where the point of the spectrum shown is on the linked topography window (its axis units), None: no
        window or off its image."""
        window = self.topography_window
        if window is None:
            return None
        try:
            x0, y0, w, h = window.plot.extent
            fx, fy = point_on_image(self.dataset, *self.selected, window.dataset)
        except RuntimeError:  # (the window was closed)
            self._topography_closed()
            return None
        return (x0 + fx * w, y0 + fy * h) if 0.0 <= fx <= 1.0 and 0.0 <= fy <= 1.0 else None

    def _update_topography_marker(self) -> None:
        point = self.topography_point()
        if self._topography_marker is not None:
            try:
                self._topography_marker.setData(*([[v] for v in point] if point is not None else ([], [])))
            except RuntimeError:  # (the window was closed)
                self._topography_closed()

    def set_topography(self, image: ImageData | None) -> None:
        """Another image as the grid's topography (Replace image): the Topography button and the expanded mode
        show it; the marker follows on the linked window."""
        self.dataset = dataclasses.replace(self.dataset, topography=image)
        self.btn_topography.setVisible(image is not None)
        self._update_topography_marker()
        self._draw_topography_selections()
        self._refresh_expanded()

    # -- expanded mode -------------------------------------------------------
    def is_expanded(self) -> bool:
        return self.expanded is not None and self.stack.currentWidget() is self.expanded

    def main_plot_widget(self) -> QtWidgets.QWidget | None:
        """The map — in the expanded mode, the maps side by side (Show only the data plots: see :class:`DataWindow`)."""
        return self.stack if self.is_expanded() else self.map

    def set_expanded(self, on: bool, state: dict | None = None) -> None:
        """The expanded mode: the maps at several sweep values side by side — their number, each one's
        sweep value, the topography — instead of the map and the spectrum (a grid's spectrum, of the point marked,
        as one of the pictures when asked for: :attr:`expanded_spectrum`); ``state``: its settings (view_state)."""
        if on and self.expanded is None:
            from .grid_tools import ExpandedGridView  # here: the expanded view builds on this module

            self.expanded = ExpandedGridView(self)
            self.stack.addWidget(self.expanded)
        if self.expanded is not None and state:
            self.expanded.apply_state(state)
        self.stack.setCurrentWidget(self.expanded if on else self.split)
        self._place_spectrum(on)
        self.sweep_bar.setVisible(not on)
        if on:
            self.expanded.refresh()
        self.update_processing_label()
        self.active_plot_changed.emit()

    def _place_spectrum(self, expanded: bool) -> None:
        """The spectrum (with its tools: Create window, the curve tools, copies) in the expanded mode's *dI/dV curve*
        picture when it is ticked, or back beside the map, at the sizes it had (:attr:`expanded_spectrum` windows
        only).  Its red line (the sweep value of the map alone) hidden in the expanded mode: each map has its own
        value there."""
        if not self.expanded_spectrum or self.expanded is None:
            return
        if expanded:
            self.expanded.place_curve()
        else:
            self.spectrum_home()
        self.sweep_line.setVisible(not expanded)

    def lend_spectrum(self) -> pg.PlotWidget:
        """The spectrum taken from beside the map (the sizes of both kept) for the expanded mode's dI/dV curve."""
        if self.split.indexOf(self.spectrum) >= 0:
            self._split_sizes = self.split.sizes()
        return self.spectrum

    def spectrum_home(self) -> None:
        """The spectrum back beside the map, at the sizes it had (from the expanded mode's dI/dV curve picture)."""
        if self.split.indexOf(self.spectrum) < 0:
            self.split.insertWidget(1, self.spectrum)
            if self._split_sizes and len(self._split_sizes) == self.split.count():
                self.split.setSizes(self._split_sizes)

    def _refresh_expanded(self) -> None:
        if self.is_expanded():
            self.expanded.refresh()

    def display_notes(self) -> list[str]:
        return super().display_notes() + (["expanded mode"] if self.is_expanded() else [])

    def _on_hover(self, hit) -> None:
        if self.measurement is not None:  # the read-out line shows the measurement
            return
        if hit is None:
            self.readout.setText(" ")
            return
        _, _, row, col, value = hit
        name, unit = self.displayed_quantity()  # (the map's value: e.g. its derivative)
        self.readout.setText(f"[{row}, {col}]   {name} = {format_quantity(value, unit)}   (click to show the spectrum)")


def _reorder_last_axis(data: np.ndarray, order: np.ndarray) -> np.ndarray:
    """``data[..., order]``, without copying when the order is unchanged or reversed."""
    if np.array_equal(order, np.arange(len(order))):
        return data
    if np.array_equal(order, np.arange(len(order))[::-1]):
        return data[..., ::-1]
    return data[..., order]


def create_data_window(dataset: SPMData, options: dict[str, bool] | None = None) -> DataWindow:
    """Return the viewer matching the dataset type.

    ``options``: processing selected in the data browser (``{"plane": True,
    "flatten": ..., "derivative": ..., "equalize": ..., "reverse": ...}``),
    applied to images when they are opened; grid and line maps take "reverse".
    """
    options = options or {}
    reverse = bool(options.get("reverse"))
    if isinstance(dataset, GridData):
        from ..processing.qpi import is_qpi_cut, is_qpi_stack
        if dataset.is_line:
            from ..processing.gate import is_gate_map
            if is_gate_map(dataset):  # spectra against gate voltage (Advanced process ▸ Gate dependent STS)
                from .gate_window import GateWindow  # imported here: gate_window builds on this module
                return GateWindow(dataset, reverse=reverse)
            if is_qpi_cut(dataset):  # a line cut of a QPI stack (Advanced process ▸ QPI data analysis)
                from .qpi_window import DispersionWindow  # imported here: qpi_window builds on this module
                return DispersionWindow(dataset, reverse=reverse)
            from .line_window import LineWindow  # imported here: line_window builds on this module
            return LineWindow(dataset, reverse=reverse)
        from ..processing.gate_imaging import is_gate_stack
        from .stack3d import STACK3D_FORMAT
        if dataset.source_format == STACK3D_FORMAT or STACK3D_FORMAT in (dataset.metadata or {}):
            from .stack3d_window import Stack3DWindow  # the 3D view of a QPI / gate imaging window, on its own
            return Stack3DWindow(dataset)
        if is_gate_stack(dataset):  # images against the gate voltage, or their Fourier transform (Gate imaging)
            from .gate_imaging_window import GateImagingWindow  # imported here: it builds on this module
            return GateImagingWindow(dataset, reverse=reverse)
        if is_qpi_stack(dataset):  # dI/dV maps against the energy, or their Fourier transform
            from .qpi_window import QPIWindow  # imported here: qpi_window builds on this module
            return QPIWindow(dataset, reverse=reverse)
        return GridWindow(dataset, reverse=reverse)
    if isinstance(dataset, MovieData):
        from .movie import MovieWindow  # imported here: the movie window builds on this module
        return MovieWindow(dataset, options=options)
    if isinstance(dataset, ImageData):
        from ..processing.heterostructure import is_heterostructure
        if is_heterostructure(dataset):  # an optical picture with outlines (vdW heterostructures edges)
            from .heterostructure_window import HeterostructureWindow  # imported here: it builds on this module
            return HeterostructureWindow(dataset, options=options)
        return ImageWindow(dataset, options=options)
    if isinstance(dataset, SpectrumData):
        if panel_layout(dataset) is not None:  # curves in panels (a data book's multi-panel plots)
            from .panels_window import PanelsWindow  # imported here: it builds on this module
            return PanelsWindow(dataset)
        return SpectrumWindow(dataset)
    raise TypeError(f"No viewer for {type(dataset).__name__}")
