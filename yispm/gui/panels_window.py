# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""A window of curves in panels (Data book tool bar ▸ Multi-panel plots and Multi-Panel Histogram, user's wish): the
curves of one dataset drawn in rows × columns of graphs — the layout in the dataset's info, each curve's panel in its
meta (:func:`..core.databook.with_panels`), so that its files and sessions open in panels again.

* A window of curves (:class:`.data_windows.SpectrumWindow`) whose graph is a grid of panels: the list of curves, the
  curve tools (derivative, smoothing…), the normalisation act on every curve; each panel is a graph of its own — a
  click chooses it, and Curve drawn settings, Measure, Create window… act on that one (its look kept with the window).
* *Stacked* panels (Stack, a histogram per column): one column of panels without gaps, their X axes moving together,
  the X numbers and title on the lowest one only.
* Edit ▸ Copy and File ▸ Save As take the panels together, as laid out on screen (:class:`PanelFigure`): pictures,
  and vector graphics (SVG, PDF, Enhanced Metafile) put together from each panel's.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import SpectrumData
from ..core.databook import panel_layout, panel_of
from ..core.units import format_quantity
from . import clipboard, portable
from .colour_bar import set_axis_label
from .curve_style import curve_colours, set_legend_shown
from .data_windows import CURVE_COLOUR_ROLE, SpectrumWindow, add_grid_button, style_plot

PANEL_GAP = 6            # pixels between two panels (stacked ones: none)
PANEL_SIZE = (330, 230)  # pixels: a panel's share of the window as it opens
MIN_PANEL = (120, 80)    # pixels: a panel at least


class PanelFigure(QtWidgets.QWidget):
    """The panels laid out together — what Edit ▸ Copy and File ▸ Save As take of a window of panels (its
    :meth:`picture`, :meth:`picture_at`, :meth:`vector_parts`)."""

    picture_name = "panels"     # (the messages: "Copied the panels")
    transparent_pictures = True

    def __init__(self, rows: int, columns: int, stacked: bool, parent=None):
        super().__init__(parent)
        self.grid = QtWidgets.QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(0 if stacked else PANEL_GAP)
        self.rows, self.columns = rows, columns
        for row in range(rows):  # (every panel as large as the others)
            self.grid.setRowStretch(row, 1)
        for column in range(columns):
            self.grid.setColumnStretch(column, 1)
        self.panels: list[pg.PlotWidget] = []

    def add_panel(self, plot: pg.PlotWidget) -> None:
        k = len(self.panels)
        self.panels.append(plot)
        plot.setMinimumSize(*MIN_PANEL)
        plot.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Ignored)
        self.grid.addWidget(plot, k // self.columns, k % self.columns)

    def _places(self) -> list[tuple[pg.PlotWidget, QtCore.QPoint]]:
        """Each panel shown and the top left corner of its graph in the figure."""
        return [(plot, plot.mapTo(self, plot.viewport().pos())) for plot in self.panels if plot.isVisible()]

    def figure_size(self) -> QtCore.QSize:
        """The panels together (their graphs' corners), in pixels."""
        right = bottom = 0
        for plot, corner in self._places():
            right = max(right, corner.x() + plot.viewport().width())
            bottom = max(bottom, corner.y() + plot.viewport().height())
        return QtCore.QSize(max(right, 1), max(bottom, 1))

    def picture_at(self, width: int, height: int, transparent: bool = False) -> QtGui.QImage:
        """The panels as on screen, ``width`` × ``height`` pixels (their fonts and lines scaled with them)."""
        size = self.figure_size()
        scale = min(width / size.width(), height / size.height())
        image = QtGui.QImage(max(1, round(width)), max(1, round(height)), QtGui.QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(QtCore.Qt.GlobalColor.transparent if transparent else QtGui.QColor("white"))
        painter = QtGui.QPainter(image)
        for plot, corner in self._places():
            part = clipboard.render_view(plot, scale, transparent=transparent)
            painter.drawImage(QtCore.QPointF(corner.x() * scale, corner.y() * scale), part)
        painter.end()
        return image

    def picture(self) -> QtGui.QImage:
        """The panels at :data:`.clipboard.BITMAP_SCALE` times the screen's resolution (Edit ▸ Copy)."""
        size = self.figure_size()
        return self.picture_at(round(size.width() * clipboard.BITMAP_SCALE),
                               round(size.height() * clipboard.BITMAP_SCALE))

    def vector_parts(self) -> tuple[list[tuple[bytes, QtCore.QRectF | None]], tuple[int, int]]:
        """The SVG pieces of every panel (:func:`.clipboard.vector_parts`) moved to their place in the figure, and the
        figure's size — for SVG, PDF and Enhanced Metafile pictures of the panels together."""
        size = self.figure_size()
        parts = []
        for plot, corner in self._places():
            for svg, clip in clipboard.vector_parts(plot):
                parts.append((moved_svg(svg, corner.x(), corner.y(), size.width(), size.height()),
                              None if clip is None else QtCore.QRectF(clip).translated(corner.x(), corner.y())))
        return parts, (size.width(), size.height())

    def render_figure(self, painter: QtGui.QPainter) -> None:
        """The panels drawn with ``painter`` at their places, 1 unit a pixel (a PDF page: vector graphics)."""
        for plot, corner in self._places():
            painter.save()
            painter.translate(corner.x(), corner.y())
            with clipboard.export_look(plot):
                target = QtCore.QRectF(0, 0, plot.viewport().width(), plot.viewport().height())
                plot.render(painter, target, plot.viewport().rect())
            painter.restore()


def moved_svg(svg: bytes, dx: float, dy: float, width: float, height: float) -> bytes:
    """A panel's SVG piece as a piece of the figure: its drawing moved by (``dx``, ``dy``) on a ``width`` × ``height``
    page (in pixels)."""
    ET.register_namespace("", clipboard.SVG_NS)
    ET.register_namespace("xlink", clipboard.XLINK_NS)
    root = ET.fromstring(svg)
    moved = ET.Element(root.tag, dict(root.attrib))
    dpi = portable.FIGURE_DPI
    moved.set("width", f"{width / dpi * 25.4:.3f}mm")
    moved.set("height", f"{height / dpi * 25.4:.3f}mm")
    moved.set("viewBox", f"0 0 {width:g} {height:g}")
    group = ET.SubElement(moved, f"{{{clipboard.SVG_NS}}}g", {"transform": f"translate({dx:g},{dy:g})"})
    for child in list(root):
        if child.tag in (f"{{{clipboard.SVG_NS}}}title", f"{{{clipboard.SVG_NS}}}desc"):
            moved.insert(0, child)
        else:
            group.append(child)
    return ET.tostring(moved, encoding="utf-8", xml_declaration=True)


def share_width(axes: list[pg.AxisItem]) -> None:
    """``axes`` (the left axes of stacked panels) all as wide as the widest needs, as their numbers change: their
    graphs then start at the same place, and linked X axes show the same range (pyqtgraph links views by their
    place on the screen)."""
    group = list(axes)

    def updated(axis: pg.AxisItem) -> None:
        type(axis)._updateWidth(axis)  # (its own width, for its numbers and title)
        axis._own_width = axis.minimumWidth()
        width = max(getattr(other, "_own_width", 0) for other in group)
        for other in group:
            if other.minimumWidth() != width or other.maximumWidth() != width:
                other.setMaximumWidth(width)
                other.setMinimumWidth(width)
                other.picture = None

    for axis in group:
        axis._updateWidth = lambda axis=axis: updated(axis)
    for axis in group:
        updated(axis)


class PanelsWindow(SpectrumWindow):
    """Curves in panels (see the module)."""

    def __init__(self, dataset: SpectrumData, parent=None):
        self.layout_rows, self.layout_columns, self.stacked = panel_layout(dataset) or (1, 1, False)
        self.panels: list[pg.PlotWidget] = []
        super().__init__(dataset, parent)  # (its graph: the first panel; drawn there alone until the others exist)
        self.figure = PanelFigure(self.layout_rows, self.layout_columns, self.stacked)
        self.splitter.replaceWidget(1, self.figure)
        self.plot.legend = self.legend
        self.figure.add_panel(self.plot)
        others = []
        for _k in range(self.layout_rows * self.layout_columns - 1):
            plot = pg.PlotWidget(background="w")
            style_plot(plot)
            add_grid_button(plot)
            plot.legend = plot.addLegend(offset=(-10, 10))
            plot.after_restyle = [self._show_channel_colours]
            plot.scene().sigMouseMoved.connect(lambda position, p=plot: self._panel_hover(p, position))
            if self.stacked:
                plot.setXLink(self.plot)
            self.figure.add_panel(plot)
            others.append(plot)
        self.plot.show()
        self.panels = [self.plot, *others]
        if self.stacked:  # (their X axes linked: the prefix of their numbers follows the data, see CurveAxis.shared)
            for plot in self.panels:
                plot.getAxis("bottom").shared = True
            share_width([plot.getAxis("left") for plot in self.panels])
        for plot in self.panels:  # (after every drawing and new drawn settings: stacked, the X axis on the lowest only)
            plot.after_restyle = [*getattr(plot, "after_restyle", ()), lambda p=plot: self._shared_axis(p)]
        self.register_plots(*others)
        width = self.panel_width + self.layout_columns * PANEL_SIZE[0]
        self.preferred_size = (min(max(width, 850), 1400), min(max(self.layout_rows * PANEL_SIZE[1] + 60, 540), 960))
        self.splitter.setSizes([self.panel_width, self.preferred_size[0] - self.panel_width])
        self.update_plot()

    # -- drawing --------------------------------------------------------------
    def panel_of(self, k: int) -> int:
        """The panel (from 0) of curve ``k``."""
        return panel_of(self.dataset.channels[k], len(self.panels) or 1)

    def update_plot(self) -> None:
        ds: SpectrumData = self.dataset
        panels = self.panels or [self.plot]
        for plot in panels:
            plot.clear()
            plot.legend.clear() if hasattr(plot, "legend") else self.legend.clear()
        names = [set() for _ in panels]
        units = [set() for _ in panels]
        for k, channel in enumerate(ds.channels):
            if self.channel_list.item(k).checkState() != QtCore.Qt.CheckState.Checked:
                continue
            panel = self.panel_of(k) if self.panels else 0
            style = QtCore.Qt.PenStyle.DashLine if channel.direction == "backward" else QtCore.Qt.PenStyle.SolidLine
            pen = pg.mkPen(pg.intColor(k, hues=9, values=1, maxValue=200), width=1.5, style=style)
            x, y, label, unit = self.curve(channel)
            item = panels[panel].plot(x, y, pen=pen, name=label, connect="finite")
            item.signal = (self.signal_name(channel), unit)
            item.data_errors = self.curve_errors(channel, y, unit)
            item.channel_row = k
            names[panel].add(self.signal_name(channel))
            units[panel].add(unit)
        for index, plot in enumerate(panels):
            legend = getattr(plot, "legend", self.legend)
            set_legend_shown(legend, 0 < len(plot.getPlotItem().listDataItems()) <= self.LEGEND_MAX)
            set_axis_label(plot.getAxis("bottom"), ds.x.name, ds.x.unit)
            name = names[index].pop() if len(names[index]) == 1 else "Signal"
            if len(units[index]) == 1:
                set_axis_label(plot.getAxis("left"), name, units[index].pop())
            else:
                set_axis_label(plot.getAxis("left"), "Signal (mixed units)" if units[index] else "", "")
            self.curves_drawn(plot)
        self.update_processing_label()

    def _shared_axis(self, plot: pg.PlotWidget) -> None:
        """Stacked panels: the X numbers and title of a panel above the lowest one hidden (they share its axis)."""
        if self.stacked and plot in self.panels[:-1]:
            axis = plot.getAxis("bottom")
            axis.setStyle(showValues=False)
            axis.showLabel(False)

    def can_average(self) -> bool:
        return False  # (the curves of several panels: no mean of them in one)

    def _show_channel_colours(self) -> None:
        """Each ticked curve's row in the colour of its curve, whichever panel draws it."""
        drawn = {}
        for plot in self.panels or [self.plot]:
            for data_item, colour in zip(plot.getPlotItem().listDataItems(), curve_colours(plot)):
                row = getattr(data_item, "channel_row", None)
                if row is not None:
                    drawn[row] = colour
        self.channel_list.blockSignals(True)
        for k in range(self.channel_list.count()):
            item = self.channel_list.item(k)
            ticked = item.checkState() == QtCore.Qt.CheckState.Checked
            item.setData(CURVE_COLOUR_ROLE, drawn.get(k) if ticked else None)
        self.channel_list.blockSignals(False)

    def plotted_curves(self, plot, with_average: bool = True) -> list[tuple[str, np.ndarray, np.ndarray, str]]:
        """The ticked curves of the panel ``plot`` as plotted (Measure, fits…); of every panel for another plot."""
        if plot not in self.panels:
            return super().plotted_curves(plot, with_average)
        index = self.panels.index(plot)
        shown = {id(channel) for channel in self.shown_channels()}
        return [(label, x, y, unit) for k, channel in enumerate(self.dataset.channels)
                if id(channel) in shown and self.panel_of(k) == index
                for x, y, label, unit in [self.curve(channel)]]

    # -- read-out ---------------------------------------------------------------
    def _on_hover(self, scene_pos) -> None:
        self._panel_hover(self.plot, scene_pos)

    def _panel_hover(self, plot: pg.PlotWidget, scene_pos) -> None:
        if self.measurement is not None:  # the read-out line shows the measurement
            return
        view = plot.getPlotItem().vb
        if not view.sceneBoundingRect().contains(scene_pos):
            return
        point = view.mapSceneToView(scene_pos)
        number = f"Panel {self.panels.index(plot) + 1}: " if plot in self.panels and len(self.panels) > 1 else ""
        self.readout.setText(f"{number}{self.dataset.x.name} = {format_quantity(point.x(), self.dataset.x.unit)}"
                             f"   y = {point.y():.4g}")

    # -- copies and saved pictures: the panels together ------------------------
    def picture_view(self) -> PanelFigure:
        return self.figure

    def main_plot_widget(self) -> QtWidgets.QWidget:
        return self.figure

    # -- display settings ---------------------------------------------------------
    def view_state(self) -> dict:
        state = super().view_state()
        state["panel_ranges"] = [self._plot_range(plot) for plot in self.panels[1:]]
        return state

    def apply_view_state(self, state: dict) -> None:
        super().apply_view_state(state)
        ranges = state.get("panel_ranges")
        if isinstance(ranges, list):
            for plot, value in zip(self.panels[1:], ranges):
                self._set_plot_range(plot, value)
