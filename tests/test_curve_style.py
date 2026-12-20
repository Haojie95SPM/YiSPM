# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Curve drawn settings (the look of graphs of curves)."""

from __future__ import annotations

import dataclasses
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
import pyqtgraph as pg  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Axis, Channel, SpectrumData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.colour_bar import end_label_room  # noqa: E402
from yispm.gui.curve_style import (RUG_SYMBOL, SIDES, Annotation, AxisStyle, CurveDrawSettingsDialog,  # noqa: E402
                                    CurveStyle, curves_extent,
                                    GridStyle, LegendStyle, LineStyle, PanelLabel, ScaleStyle, apply_style,
                                    axis_shown_units, axis_titles, axis_units, box_size_cm, chosen_annotation,
                                    curve_names, curve_units, default_style, graph_size_cm, number_strings, read_style,
                                    save_default, value_segments, view_ranges, write_style)
from yispm.gui.data_windows import create_data_window, style_plot  # noqa: E402
from yispm.io import load_file  # noqa: E402

from . import synthetic_files as sf  # noqa: E402


class StyleTests(unittest.TestCase):
    def test_saved_and_read_again(self):
        style = CurveStyle(background=(10, 20, 30), mode="circles", zero_markers={"x": False, "y": True},
                           margin=15, text_size=12,
                           lines={1: LineStyle(colour=(1, 2, 3), style="dash", width=2.5, show=False)})
        style.axes["top"] = AxisStyle(show_axis=True, ticks_in=True, notation="scientific", precision=2, angle=90)
        style.scale["y"] = ScaleStyle(mode="user", minimum=-1.0, maximum=2.0, increment=0.5, log=False)
        self.assertEqual(CurveStyle.from_dict(style.to_dict()), style)
        self.assertEqual(CurveStyle.from_dict({}), CurveStyle())
        self.assertEqual(CurveStyle().zero_markers, {"x": True, "y": False})  # x = 0 marked by default
        self.assertEqual(CurveStyle.from_dict({"zero_marker": True}).zero_markers, {"x": True, "y": True})

    def test_number_notations(self):
        self.assertEqual(number_strings([1500.0, -2.0], 1.0, 500.0, "decimal", 1), ["1500.0", "-2.0"])
        self.assertEqual(number_strings([1500.0, 0.0], 1.0, 500.0, "scientific", None), ["1.5e3", "0"])
        self.assertEqual(number_strings([1500.0], 1.0, 500.0, "scientific", 2), ["1.50e3"])
        self.assertEqual(number_strings([0.12345], 1.0, 0.01, "auto", 3), ["0.123"])
        self.assertEqual(number_strings([2e-9], 1e9, 1e-9, "decimal", None), ["2"])  # SI prefix scale


class _Windows(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.windows = []

    def tearDown(self):
        for window in self.windows:
            window.close()
            window.deleteLater()
        self.tmp.cleanup()

    def window(self, dataset=None):
        # Current = V nA (forward), 2V nA (backward); V = -1 ... 1 V (5 points) — the curves shown
        synthetic = dataset is None
        dataset = dataset or load_file(sf.write_nanonis_dat(self.dir / "spec.dat"))[0]
        window = create_data_window(dataset)
        if synthetic:
            sf.show_current(window)
        window.resize(640, 480)
        window.show()
        APP.processEvents()
        self.windows.append(window)
        return window


class ApplyTests(_Windows):
    def test_defaults_no_grid_and_a_zero_line_on_x(self):
        from yispm.io.createc import read_vert_line

        w = self.window()
        item = w.plot.getPlotItem()
        self.assertFalse(item.ctrl.xGridCheck.isChecked())        # no grid at first
        self.assertFalse(item.ctrl.yGridCheck.isChecked())
        x_marker, y_marker = w.plot._zero_markers
        self.assertTrue(x_marker.isVisible() and x_marker.scene() is w.plot.scene())
        self.assertEqual((x_marker.angle, x_marker.value()), (90, 0))  # vertical dashed line at x = 0
        self.assertEqual(x_marker.pen.style(), QtCore.Qt.PenStyle.DashLine)
        self.assertFalse(y_marker.isVisible())
        w.channel_list.item(2).setCheckState(QtCore.Qt.CheckState.Checked)  # drawn again: still there
        self.assertTrue(x_marker.scene() is w.plot.scene() and x_marker.isVisible())
        self.assertIsNone(getattr(w.plot, "curve_style", None))  # (no drawn settings were set)
        path, _ = sf.write_nanonis_3ds(self.dir / "grid.3ds")
        grid = self.window(load_file(path)[0])
        self.assertFalse(grid.spectrum.getPlotItem().ctrl.xGridCheck.isChecked())
        self.assertTrue(grid.spectrum._zero_markers[0].isVisible())
        line = self.window(read_vert_line(sf.write_createc_line(self.dir, n=5)))
        self.assertTrue(line.spectrum._zero_markers[0].isVisible())
        self.assertFalse(line.profile._zero_markers[0].isVisible())  # x = distance: no marker at its start

    def test_colours_axes_and_scales(self):
        w = self.window()
        plot = w.plot
        item = plot.getPlotItem()
        style = CurveStyle(background=(250, 250, 200), frame=(200, 0, 0), titles=(0, 0, 200), scales=(0, 120, 0),
                           zero_markers={"x": True, "y": True}, margin=12, text_size=11)
        style.axes["top"].show_axis = True
        style.axes["bottom"] = AxisStyle(ticks_in=True, notation="decimal", precision=2, angle=90)
        style.scale["x"] = ScaleStyle(mode="user", minimum=-0.5, maximum=0.5, increment=0.25)
        style.scale["y"] = ScaleStyle(mode="maxmin")
        apply_style(plot, style)
        APP.processEvents()
        self.assertEqual(plot.backgroundBrush().color(), QtGui.QColor(250, 250, 200))
        bottom = item.getAxis("bottom")
        self.assertEqual(bottom.pen().color(), QtGui.QColor(200, 0, 0))     # frame
        self.assertEqual(bottom.textPen().color(), QtGui.QColor(0, 120, 0))  # scales
        self.assertEqual(bottom.labelStyle["color"], "#0000c8")              # axis titles
        self.assertEqual(bottom.style["tickFont"].pointSize(), 11)
        self.assertLess(bottom.style["tickLength"], 0)                       # ticks inside
        self.assertEqual(bottom.tickStrings([0.25], 1.0, 0.25), ["0.25"])   # 2 decimals
        self.assertIn("drawPicture", bottom.__dict__)                        # numbers turned by 90°
        self.assertTrue(item.getAxis("top").isVisible())
        np.testing.assert_allclose(item.vb.viewRange()[0], (-0.5, 0.5))     # user range
        self.assertEqual(bottom._tickSpacing[0][0], 0.25)
        low, high = item.vb.viewRange()[1]
        self.assertAlmostEqual(low / 1e-9, -2.0, places=6)                   # max-min: the data exactly (±2 nA)
        self.assertAlmostEqual(high / 1e-9, 2.0, places=6)
        self.assertTrue(all(m.isVisible() for m in plot._zero_markers))
        room = end_label_room(item)                                          # (the half end numbers)
        self.assertEqual(item.layout.getContentsMargins(), tuple(12.0 + extra for extra in room))
        w.channel_list.item(2).setCheckState(QtCore.Qt.CheckState.Checked)  # drawn again: the settings stay
        self.assertEqual(item.getAxis("bottom").pen().color(), QtGui.QColor(200, 0, 0))
        self.assertTrue(plot._zero_markers[0].scene() is plot.scene())

    def test_lines_circles_bars_and_log(self):
        w = self.window()
        plot = w.plot
        style = CurveStyle(mode="circles", lines={0: LineStyle(colour=(0, 0, 255), width=3.0),
                                                  1: LineStyle(show=False)})
        apply_style(plot, style)
        first, second = plot.getPlotItem().listDataItems()
        self.assertEqual(first.opts["symbol"], "o")
        self.assertEqual(QtGui.QColor(first.opts["symbolBrush"].color() if hasattr(first.opts["symbolBrush"], "color")
                                      else pg.mkBrush(first.opts["symbolBrush"]).color()), QtGui.QColor(0, 0, 255))
        self.assertFalse(second.isVisible())                    # Line 1 hidden
        names = curve_names(plot)
        self.assertEqual(names[0][0], "Current (forward)")       # the window's own colours are kept for "default"
        style.mode = "lines"
        apply_style(plot, style)
        self.assertEqual(first.opts["pen"].widthF(), 3.0)
        self.assertEqual(first.opts["pen"].color(), QtGui.QColor(0, 0, 255))
        style.mode = "bars"
        style.lines = {}
        apply_style(plot, style)
        self.assertEqual(len(plot._style_bars), 2)               # one bar graph per curve
        style.mode = "lines"
        style.scale["y"] = ScaleStyle(log=True)
        apply_style(plot, style)
        self.assertTrue(plot.getPlotItem().ctrl.logYCheck.isChecked())
        apply_style(plot, CurveStyle())                          # back to the default look
        self.assertFalse(plot.getPlotItem().ctrl.logYCheck.isChecked())
        self.assertEqual(first.opts["pen"].color(), first._window_pen.color())

    def test_settings_go_with_the_window(self):
        w = self.window()
        apply_style(w.plot, CurveStyle(mode="lines_circles", background=(240, 240, 255)))
        state = w.view_state()
        other = self.window(w.dataset)
        other.apply_view_state(state)
        self.assertEqual(other.plot.curve_style.mode, "lines_circles")
        self.assertEqual(other.plot.backgroundBrush().color(), QtGui.QColor(240, 240, 255))
        self.assertNotIn("curve_styles", self.window(w.dataset).view_state())  # default look: nothing saved

    def test_grid_and_line_windows(self):
        from yispm.io.createc import read_vert_line

        path, _ = sf.write_nanonis_3ds(self.dir / "grid.3ds")
        grid = self.window(load_file(path)[0])
        apply_style(grid.spectrum, CurveStyle(mode="circles"))
        grid._on_map_clicked(0, 0)  # another spectrum: still circles
        self.assertEqual(grid.curve.opts["symbol"], "o")
        line = self.window(read_vert_line(sf.write_createc_line(self.dir, n=5)))
        self.assertEqual(len(line.curve_plots()), 3)  # spectrum, profile, waterfall
        apply_style(line.profile, CurveStyle(mode="lines"))
        line.select(i_pos=1)
        self.assertEqual(line.profile_curve.opts["symbol"], "o")  # the profile keeps its own points


def draw_specs(axis):
    """What ``axis`` draws: (axis line, ticks, numbers)."""
    picture = QtGui.QImage(10, 10, QtGui.QImage.Format.Format_ARGB32)
    painter = QtGui.QPainter(picture)
    try:
        return axis.generateDrawSpecs(painter)
    finally:
        painter.end()


class AxisTests(_Windows):
    """The axes of graphs of curves end on a tick, drawn on the frame."""

    def graph(self, x, y) -> pg.PlotWidget:
        plot = pg.PlotWidget(background="w")
        style_plot(plot)
        plot.plot(x, y)
        plot.resize(500, 400)
        plot.show()
        APP.processEvents()
        self.windows.append(plot)
        return plot

    def test_automatic_range_ends_on_ticks(self):
        item = self.graph([0.0, 1.0, 2.0], [0.13, 0.5, 0.87]).getPlotItem()
        (x0, x1), (y0, y1) = item.vb.viewRange()
        self.assertEqual((x0, x1), (0.0, 2.0))                               # X: the first to the last point
        np.testing.assert_allclose((y0, y1), (0.0, 1.0), atol=1e-12)         # Y: round values around the curve
        for side in ("bottom", "left"):
            axis = item.getAxis(side)
            values = axis.tickValues(*axis.range, 400)[0][1]
            self.assertAlmostEqual(values[0], axis.range[0])                  # a tick at each end
            self.assertAlmostEqual(values[-1], axis.range[1])
        left = item.getAxis("left")
        self.assertEqual(left.tickStrings([0.0, 1.0], 1.0, 0.2), ["0", "1.0"])  # (written as the other ticks)
        item.vb.setYRange(0.13, 0.77, padding=0)                              # a zoom: its ends numbered
        values = left.tickValues(0.13, 0.77, 400)[0][1]
        self.assertEqual((values[0], values[-1]), (0.13, 0.77))
        strings = left.tickStrings(values, 1.0, 0.1)
        self.assertEqual((strings[0], strings[-1]), ("0.13", "0.77"))

    def test_window_of_curves(self):
        w = self.window()                                                      # Current: ±1 nA forward, ±2 nA back
        (x0, x1), (y0, y1) = w.plot.getPlotItem().vb.viewRange()
        self.assertEqual((x0, x1), (-1.0, 1.0))
        np.testing.assert_allclose((y0 / 1e-9, y1 / 1e-9), (-2.0, 2.0))

    def test_axis_lines_on_the_frame(self):
        """pyqtgraph draws the axis lines one pixel outside the plot: the ticks at their ends were inside the frame."""
        item = self.graph([0.0, 1.0, 2.0], [0.0, 0.5, 1.0]).getPlotItem()
        for side, edge in (("bottom", "topLeft"), ("left", "topRight"), ("top", "bottomLeft"), ("right", "topLeft")):
            with self.subTest(side=side):
                axis = item.getAxis(side)
                axis_spec, ticks, _texts = draw_specs(axis)
                bounds = axis.mapRectFromParent(axis.geometry())
                self.assertEqual(QtCore.QPointF(axis_spec[1]), getattr(bounds, edge)())
        bottom = item.getAxis("bottom")
        axis_spec, ticks, _texts = draw_specs(bottom)
        self.assertEqual(ticks[0][1].x(), axis_spec[1].x())                   # the first tick at the line's start
        self.assertEqual(ticks[-1][1].x(), axis_spec[2].x())                  # the last one at its end

    def test_minor_ticks_ticks_in_and_out_and_grid_lines(self):
        plot = self.graph([0.0, 1.0, 2.0], [0.0, 0.5, 1.0])
        style = CurveStyle(grid_lines=GridStyle(x=True, minor=True, style="dash", width=1.5, opacity=0.5))
        style.axes["bottom"] = AxisStyle(minor_ticks=4, ticks_both=True, tick_length=6)
        apply_style(plot, style)
        bottom = plot.getPlotItem().getAxis("bottom")
        major, minor = bottom.tickValues(*bottom.range, 400)
        self.assertAlmostEqual(minor[0], major[0] / 5)                        # 4 between two numbered ticks
        axis_spec, ticks, _texts = draw_specs(bottom)
        line_y = axis_spec[1].y()
        short = [(start, end) for _pen, start, end in ticks if abs(end.y() - start.y()) <= 12.01]
        self.assertTrue(short and all(start.y() < line_y < end.y() for start, end in short))  # in and out
        grid = [pen for pen, start, end in ticks if abs(end.y() - start.y()) > 50]
        self.assertGreater(len(grid), len(major[1]))                          # also at the minor ticks
        self.assertEqual(grid[0].style(), QtCore.Qt.PenStyle.DashLine)
        self.assertAlmostEqual(grid[0].color().alphaF(), 0.5, places=2)
        self.assertEqual(len(short), len(major[1]) + len(minor[1]))           # the ticks stay with the grid

    def test_grid_lines_keep_the_numbers_at_the_ends(self):
        """With the grid on (the graph's grid button), the numbers at the ends of the axes (-4.4 … 0.6, -15 … 0) are
        still drawn whole: each lies inside the area its axis paints (Qt repaints only that area, so a number sticking
        out of it was partly erased) — as without the grid."""
        plot = self.graph([-4.4, -2.0, 0.6], [-15.0, -5.0, 0.0])
        item = plot.getPlotItem()
        for shown in (False, True):
            plot.showGrid(x=shown, y=shown)
            APP.processEvents()
            for side in ("bottom", "left"):
                axis = item.getAxis(side)
                _axis_spec, _ticks, texts = draw_specs(axis)
                self.assertGreaterEqual(len(texts), 2, (side, shown))         # (the two ends at least)
                area = axis.boundingRect()
                for rect, _flags, text in texts:
                    self.assertTrue(area.contains(rect), (side, shown, text))
        bottom = item.getAxis("bottom")
        view = item.vb.mapRectToItem(bottom, item.vb.boundingRect())
        self.assertTrue(bottom.boundingRect().contains(view.adjusted(1, 1, -1, -1)))  # (the grid lines too)

    def test_ticks_at_custom_positions_or_from_a_first_tick(self):
        """Scale ▸ Ticks: Custom positions — numbered ticks only there (not the ends), written as typed; First tick +
        step — the first one, then every step (none before it); whatever the range; minor ticks between them, grid
        lines on them; Automatic: as before; kept with the settings."""
        plot = self.graph([-1.0, 0.0, 1.0], [0.0, 0.5, 1.0])
        bottom, left = plot.getPlotItem().getAxis("bottom"), plot.getPlotItem().getAxis("left")
        style = CurveStyle(grid_lines=GridStyle(x=True))
        style.scale["x"] = ScaleStyle(ticks="list", tick_values=[0.25, -0.3, -0.1, 7.0])  # (7: out of the range)
        style.scale["y"] = ScaleStyle(mode="user", minimum=0.0, maximum=1.0, ticks="start", tick_start=0.15,
                                      tick_step=0.2)
        style.axes["left"] = AxisStyle(minor_ticks=1)
        apply_style(plot, style)
        APP.processEvents()
        levels = bottom.tickValues(*bottom.range, 400)
        self.assertEqual(levels[0][1], [-0.3, -0.1, 0.25])                    # only them, in order: not the ends
        self.assertEqual(bottom.tickStrings(levels[0][1], 1.0, levels[0][0]), ["-0.3", "-0.1", "0.25"])
        self.assertEqual(bottom.tickStrings([0.1 + 3 * 0.2], 1000.0, 0.1), ["700"])  # (no float noise)
        major, minor = left.tickValues(0.0, 1.0, 400)
        np.testing.assert_allclose(major[1], [0.15, 0.35, 0.55, 0.75, 0.95])  # from the first one, every step
        np.testing.assert_allclose(minor[1], [0.25, 0.45, 0.65, 0.85])        # (1 between two)
        self.assertEqual(left.tickStrings(major[1], 1.0, major[0]), ["0.15", "0.35", "0.55", "0.75", "0.95"])
        _axis_spec, ticks, _texts = draw_specs(bottom)
        grid = [start.x() for _pen, start, end in ticks if abs(end.y() - start.y()) > 50]
        self.assertEqual(len(grid), 3)                                        # grid lines on the ticks chosen
        style.scale["y"] = ScaleStyle(ticks="start", tick_start=0.5, tick_step=0.25)  # Auto range: none before 0.5
        apply_style(plot, style)
        np.testing.assert_allclose(left.tickValues(*left.range, 400)[0][1], [0.5, 0.75, 1.0])
        self.assertEqual(CurveStyle.from_dict(style.to_dict()), style)       # (sessions, files)
        apply_style(plot, CurveStyle())                                       # Automatic: as before
        values = bottom.tickValues(*bottom.range, 400)[0][1]
        self.assertEqual([values[0], values[-1]], list(bottom.range))        # (the ends numbered again)

    def test_dialog_ticks_typed_in_the_units_shown(self):
        """The first tick, the step and the positions typed in the unit the axis shows (mV), with decimal commas
        separated by ;; Increment off with chosen ticks; Log10: automatic only."""
        w = self.window()
        dialog = CurveDrawSettingsDialog(CurveStyle(), curve_names(w.plot), view_ranges(w.plot),
                                         units={"x": "V", "y": "A"}, shown_units={"x": "mV", "y": "nA"})
        try:
            dialog.radio_scale["user"].setChecked(True)
            dialog.combo_ticks.setCurrentIndex(dialog.combo_ticks.findData("list"))
            self.assertFalse(dialog.edit_increment.isEnabled())
            self.assertTrue(dialog.edit_tick_values.isEnabled() and not dialog.edit_tick_start.isEnabled())
            self.assertEqual(dialog.label_tick_values.text(), "Positions (mV)")
            dialog.edit_tick_values.setText("-300, -150 0 150, 300")
            self.assertEqual(dialog.settings().scale["x"].tick_values, [-0.3, -0.15, 0.0, 0.15, 0.3])
            dialog.edit_tick_values.setText("0,5; 1,5")                       # decimal commas
            self.assertEqual(dialog.settings().scale["x"].tick_values, [0.0005, 0.0015])
            dialog.combo_ticks.setCurrentIndex(dialog.combo_ticks.findData("start"))
            dialog.edit_tick_start.setText("50")
            dialog.edit_tick_step.setText("100")
            scale = dialog.settings().scale["x"]
            self.assertEqual((scale.ticks, scale.tick_start, scale.tick_step), ("start", 0.05, 0.1))
            dialog.set_style(dialog.settings())                               # shown again in mV
            self.assertEqual((dialog.edit_tick_start.text(), dialog.edit_tick_step.text()), ("50", "100"))
            dialog.radio_type["log"].setChecked(True)
            self.assertFalse(dialog.combo_ticks.isEnabled())
        finally:
            dialog.deleteLater()


class FeatureTests(_Windows):
    """Curve drawn settings for figures: symbols, fills, offsets, titles, legend, label, size, saved settings."""

    def test_channel_list_marks_the_plotted_channels_in_their_colours(self):
        """The list of channels marks the ticked (plotted) channels, each in the colour its curve is drawn in — also
        after Curve drawn settings change it —, not the row clicked last (no selection of its own)."""
        from yispm.gui.data_windows import CURVE_COLOUR_ROLE

        w = self.window()                                   # Current (forward), Current (backward) ticked, LI not
        plot, rows = w.plot, w.channel_list

        def colours() -> list:
            return [rows.item(k).data(CURVE_COLOUR_ROLE) for k in range(rows.count())]

        def drawn() -> list:
            return [pg.mkPen(item.opts["pen"]).color() for item in plot.getPlotItem().listDataItems()]

        self.assertEqual(rows.selectionMode(), QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self.assertEqual(colours(), [*drawn(), None])
        rows.item(2).setCheckState(QtCore.Qt.CheckState.Checked)            # a third curve
        self.assertEqual(colours(), drawn())
        self.assertEqual(len(set(c.name() for c in colours())), 3)
        apply_style(plot, CurveStyle(lines={0: LineStyle(colour=(0, 150, 0))}))  # (the dialog: OK, or live)
        self.assertEqual(colours()[0], QtGui.QColor(0, 150, 0))
        self.assertEqual(colours()[1:], drawn()[1:])
        rows.item(0).setCheckState(QtCore.Qt.CheckState.Unchecked)          # the curves drawn again
        self.assertEqual(colours(), [None, QtGui.QColor(0, 150, 0), drawn()[1]])  # (the first curve drawn: green)

    def test_plotted_channel_painted_shaded_with_its_colour(self):
        """A ticked row: shaded, a bar in its curve's colour at its left; an unticked row plain, even selected."""
        from yispm.gui.data_windows import CURVE_COLOUR_ROLE, PlottedChannelsDelegate

        model = QtGui.QStandardItemModel()
        for state in (QtCore.Qt.CheckState.Checked, QtCore.Qt.CheckState.Unchecked):
            item = QtGui.QStandardItem("")
            item.setCheckable(True)
            item.setCheckState(state)
            item.setData(QtGui.QColor(200, 0, 0), CURVE_COLOUR_ROLE)
            model.appendRow(item)
        view = QtWidgets.QListView()
        view.setModel(model)
        delegate = PlottedChannelsDelegate(view)
        images = []
        for row in range(2):
            image = QtGui.QImage(200, 24, QtGui.QImage.Format.Format_ARGB32)
            image.fill(QtGui.QColor("white"))
            option = QtWidgets.QStyleOptionViewItem()
            option.initFrom(view)
            option.rect = QtCore.QRect(0, 0, 200, 24)
            option.state |= QtWidgets.QStyle.StateFlag.State_Selected      # (the row clicked last)
            painter = QtGui.QPainter(image)
            delegate.paint(painter, option, model.index(row, 0))
            painter.end()
            images.append(image)
        ticked, plain = images
        self.assertEqual(ticked.pixelColor(2, 12), QtGui.QColor(200, 0, 0))          # the bar
        self.assertLess(ticked.pixelColor(150, 12).lightness(), 255)                 # shaded
        self.assertNotEqual(plain.pixelColor(2, 12), QtGui.QColor(200, 0, 0))        # no bar
        self.assertEqual(plain.pixelColor(150, 12), QtGui.QColor("white"))           # nor shading, nor selection
        view.deleteLater()

    def test_symbols_opacity_fill_offsets_and_waterfall(self):
        w = self.window()
        plot = w.plot
        style = CurveStyle(stack_y=1e-9, lines={
            0: LineStyle(symbol="s", symbol_size=8, hollow=True, opacity=0.5, fill=True, x_offset=0.25),
            1: LineStyle(name="back <i>sweep</i>")})
        apply_style(plot, style)
        first, second = plot.getPlotItem().listDataItems()
        self.assertEqual((first.opts["symbol"], first.opts["symbolSize"]), ("s", 8))
        self.assertEqual(pg.mkBrush(first.opts["symbolBrush"]).style(), QtCore.Qt.BrushStyle.NoBrush)  # hollow
        self.assertAlmostEqual(first.opts["pen"].color().alphaF(), 0.5, places=2)
        self.assertEqual(first.opts["fillLevel"], 0.0)
        self.assertAlmostEqual(pg.mkBrush(first.opts["fillBrush"]).color().alphaF(), 0.25, places=2)
        self.assertEqual((first.pos().x(), first.pos().y()), (0.25, 0.0))
        self.assertEqual((second.pos().x(), second.pos().y()), (0.0, 1e-9))  # the next curve one step up
        names = [label.text for _sample, label in plot.getPlotItem().legend.items]
        self.assertEqual(names, ["Current (forward)", "back <i>sweep</i>"])
        x0, x1 = plot.getPlotItem().vb.viewRange()[0]
        self.assertEqual((x0, x1), (-1.0, 1.25))                              # the offset curve included
        w.channel_list.item(2).setCheckState(QtCore.Qt.CheckState.Checked)   # drawn again: the settings stay
        first = plot.getPlotItem().listDataItems()[0]
        self.assertEqual((first.opts["symbol"], first.pos().x()), ("s", 0.25))
        apply_style(plot, CurveStyle())                                       # back to the window's look
        self.assertEqual(plot.getPlotItem().listDataItems()[0].pos().x(), 0.0)

    def test_curves_coloured_by_a_palette(self):
        """One colour per curve from a palette of the palette folder, or each point coloured by its value (user's
        wish).  The curves: V nA and 2V nA, V = -1 ... 1 V (5 points)."""
        from yispm.gui import colormaps

        w = self.window()
        plot = w.plot
        table = colormaps.lookup_table("viridis", 256)
        level_of = {tuple(int(c) for c in table[int((level + 0.5) / 64 * 255)]): level for level in range(64)}
        own = [item.opts["pen"].color() for item in plot.getPlotItem().listDataItems()]

        def pairs():
            return [item for item in plot._style_extras
                    if isinstance(item, pg.PlotCurveItem) and item.opts.get("connect") == "pairs"]

        def rgb(item):
            return tuple(QtGui.QColor(item.opts["pen"].color()).getRgb()[:3])

        def levels(segments):  # (the colour level of each segment, by the value of its middle)
            ordered = sorted(segments, key=lambda s: float(np.mean(s.getData()[1])))
            return [level_of[rgb(s)] for s in ordered]

        apply_style(plot, CurveStyle(colour_by="curve", colour_map="viridis"))
        first, second = plot.getPlotItem().listDataItems()
        self.assertEqual(rgb(first), tuple(int(c) for c in table[0]))       # the palette's low end
        self.assertEqual(rgb(second), tuple(int(c) for c in table[255]))    # its high end
        self.assertEqual(pairs(), [])
        apply_style(plot, CurveStyle(colour_by="curve", colour_map="viridis", colour_reverse=True))
        first, second = plot.getPlotItem().listDataItems()
        self.assertEqual(rgb(first), tuple(int(c) for c in table[255]))     # reversed
        # each segment by the value of its middle: all the curves -2 ... 2 nA -> backward 8, 24, 40, 56 of 64
        # colours, forward 20, 28, 36, 44 (± 1: the middles fall on the edges of the colours)
        apply_style(plot, CurveStyle(colour_by="value", colour_map="viridis"))
        segments = pairs()
        self.assertEqual(len(segments), 8)
        self.assertTrue(all(len(s.getData()[0]) == 2 for s in segments))  # one segment each here
        for found, wanted in zip(levels(segments), (8, 20, 24, 28, 36, 40, 44, 56)):
            self.assertLessEqual(abs(found - wanted), 1)
        apply_style(plot, CurveStyle(colour_by="value", colour_map="viridis", colour_range="each"))
        for found, wanted in zip(levels(pairs()), (8, 8, 24, 24, 40, 40, 56, 56)):  # each curve its own range
            self.assertLessEqual(abs(found - wanted), 1)
        # away from the edges: exactly
        pen = QtGui.QPen(QtGui.QColor("black"))
        drawn = value_segments(np.array([0.0, 1.0, 2.0, 3.0]), np.array([0.0, 0.2, 0.6, 1.0]), table, 0.0, 1.0, pen)
        self.assertEqual(levels(drawn), [6, 25, 51])                        # middles 0.1, 0.4, 0.8
        self.assertEqual(value_segments(np.array([0.0, 1.0]), np.array([np.nan, 1.0]), table, 0.0, 1.0, pen), [])
        apply_style(plot, CurveStyle())                                     # off: the curves' own colours
        self.assertEqual([item.opts["pen"].color() for item in plot.getPlotItem().listDataItems()], own)
        self.assertEqual(pairs(), [])
        style = CurveStyle(colour_by="value", colour_map="viridis", colour_reverse=True, colour_range="each")
        self.assertEqual(CurveStyle.from_dict(style.to_dict()), style)     # kept with the window's settings
        self.assertEqual(CurveStyle.from_dict({"colour_by": "nonsense"}).colour_by, "")
        # the dialog
        dialog = CurveDrawSettingsDialog(style, curve_names(plot), {"x": (-1.0, 1.0), "y": (-2.0, 2.0)})
        self.assertEqual(dialog.settings(), style)
        self.assertEqual(dialog.combo_curve_palette.count(), len(colormaps.colormap_names()))
        self.assertTrue(dialog.combo_colour_range.isEnabled())
        dialog.combo_colour_by.setCurrentIndex(dialog.combo_colour_by.findData("curve"))
        self.assertFalse(dialog.combo_colour_range.isEnabled())             # (only for values)
        self.assertEqual(dialog.settings().colour_by, "curve")
        dialog.combo_colour_by.setCurrentIndex(dialog.combo_colour_by.findData(""))
        self.assertFalse(dialog.combo_curve_palette.isEnabled())
        self.assertEqual(dialog.settings().colour_by, "")
        dialog.deleteLater()

    def test_palette_colours_in_the_legend_list_and_the_channel_list(self):
        """Curves coloured by a palette: the window's list of channels and the legend's list of Curve drawn settings
        in the colours drawn (user's wish), back to their own with Off."""
        from yispm.gui import colormaps
        from yispm.gui.data_windows import CURVE_COLOUR_ROLE

        w = self.window()
        plot, rows = w.plot, w.channel_list
        table = colormaps.lookup_table("inferno", 256)
        ends = [QtGui.QColor(*(int(c) for c in table[k])) for k in (0, 255)]

        def drawn() -> list:
            return [pg.mkPen(item.opts["pen"]).color() for item in plot.getPlotItem().listDataItems()]

        def listed(dialog) -> list:
            return [dialog.list_legend_order.item(row).icon().pixmap(14, 14).toImage().pixelColor(7, 7)
                    for row in range(dialog.list_legend_order.count())]

        own = drawn()
        style = CurveStyle(colour_by="curve", colour_map="inferno")
        apply_style(plot, style)
        self.assertEqual(drawn(), ends)
        self.assertEqual([rows.item(k).data(CURVE_COLOUR_ROLE) for k in range(2)], ends)    # the channel list
        dialog = CurveDrawSettingsDialog(style, curve_names(plot), {"x": (-1.0, 1.0), "y": (-2.0, 2.0)})
        self.assertEqual(listed(dialog), ends)                                             # the legend's list
        self.assertFalse(dialog.swatch_line.isEnabled())                                   # (the palette's colours)
        dialog.chk_palette_reverse.setChecked(True)
        self.assertEqual(listed(dialog), ends[::-1])                                       # follows the choice
        dialog.combo_colour_by.setCurrentIndex(dialog.combo_colour_by.findData(""))
        self.assertEqual([c.rgb() for c in listed(dialog)], [c.rgb() for c in own])
        self.assertTrue(dialog.swatch_line.isEnabled())
        dialog.deleteLater()
        apply_style(plot, CurveStyle())
        self.assertEqual([rows.item(k).data(CURVE_COLOUR_ROLE) for k in range(2)], own)

    def test_part_of_the_palette(self):
        """Curves coloured by a palette: only a part of it used (user's wish) — 20 … 80 %: a fifth of its colours cut
        off at each end —, reversed after; kept with the window's settings; shown in the dialog with its strip."""
        from yispm.gui import colormaps
        from yispm.gui.curve_style import palette_cut, palette_part

        table = colormaps.lookup_table("viridis", 256)
        cut = palette_cut(table, 20.0, 80.0)
        self.assertEqual(cut.shape, table.shape)
        np.testing.assert_allclose(cut[0], table[51], atol=1)                # 20 % of the way
        np.testing.assert_allclose(cut[-1], table[204], atol=1)              # 80 %
        np.testing.assert_array_equal(palette_cut(table, 20.0, 80.0, reverse=True), cut[::-1])
        np.testing.assert_array_equal(palette_cut(table), table)             # the whole palette: as it is
        self.assertEqual(palette_part(80, 20), (20.0, 80.0))                 # (the low end first)
        self.assertEqual(palette_part(50, 50.5), (0.0, 100.0))               # (too narrow: the whole palette)
        self.assertEqual(palette_part(-5, 140), (0.0, 100.0))
        w = self.window()
        plot = w.plot

        def rgb(item):
            return tuple(QtGui.QColor(item.opts["pen"].color()).getRgb()[:3])

        style = CurveStyle(colour_by="curve", colour_map="viridis", colour_low=20.0, colour_high=80.0)
        apply_style(plot, style)
        first, second = plot.getPlotItem().listDataItems()
        self.assertEqual(rgb(first), tuple(int(c) for c in cut[0]))
        self.assertEqual(rgb(second), tuple(int(c) for c in cut[255]))
        self.assertEqual(CurveStyle.from_dict(style.to_dict()), style)       # kept with the window's settings
        self.assertEqual((CurveStyle.from_dict({}).colour_low, CurveStyle.from_dict({}).colour_high), (0.0, 100.0))
        dialog = CurveDrawSettingsDialog(style, curve_names(plot), {"x": (-1.0, 1.0), "y": (-2.0, 2.0)})
        try:
            self.assertEqual((dialog.spin_palette_low.value(), dialog.spin_palette_high.value()), (20.0, 80.0))
            self.assertEqual(dialog.settings(), style)
            strip = dialog.label_palette_used.pixmap().toImage()
            self.assertEqual(tuple(strip.pixelColor(0, 5).getRgb()[:3]), tuple(int(c) for c in cut[0]))
            dialog.spin_palette_low.setValue(0.0)
            dialog.spin_palette_high.setValue(50.0)
            self.assertEqual((dialog.settings().colour_low, dialog.settings().colour_high), (0.0, 50.0))
            half = palette_cut(table, 0.0, 50.0)
            listed = dialog.list_legend_order.item(1).icon().pixmap(14, 14).toImage().pixelColor(7, 7)
            self.assertEqual(tuple(listed.getRgb()[:3]), tuple(int(c) for c in half[255]))  # the legend's list
            dialog.combo_colour_by.setCurrentIndex(dialog.combo_colour_by.findData(""))
            self.assertFalse(dialog.spin_palette_low.isEnabled())                          # (no palette: greyed)
        finally:
            dialog.deleteLater()

    def test_units_written_in_titles(self):
        """Arbitrary units written "a. u." in the titles and the Unit box (user's wish); the data keep "a.u."."""
        from yispm.core.units import written_unit
        from yispm.gui.colour_bar import title_text

        self.assertEqual(written_unit("a.u."), "a. u.")
        self.assertEqual(written_unit("nS"), "nS")
        self.assertEqual(title_text("dI/dV", "a.u."), "dI/dV (a. u.)")
        self.assertEqual(title_text("Count", ""), "Count")

    def test_titles_fonts_widths_and_reversed_axes(self):
        w = self.window()
        item = w.plot.getPlotItem()
        style = CurveStyle(font="Arial", title_size=14, bold_titles=True)
        style.axes["bottom"] = AxisStyle(title="Sample bias <i>V</i>", line_width=2.0, tick_width=1.5)
        style.scale["x"] = ScaleStyle(reverse=True)
        apply_style(w.plot, style)
        bottom = item.getAxis("bottom")
        self.assertEqual((bottom.labelText, bottom.labelUnits), ("Sample bias <i>V</i>", "V"))  # its unit kept
        self.assertEqual((bottom.labelStyle["font-family"], bottom.labelStyle["font-size"],
                          bottom.labelStyle["font-weight"]), ("Arial", "14pt", "bold"))
        self.assertEqual(bottom.style["tickFont"].family(), "Arial")
        self.assertEqual((bottom.pen().widthF(), bottom.tickPen().widthF()), (2.0, 1.5))
        self.assertTrue(item.vb.state["xInverted"])
        w.channel_list.item(2).setCheckState(QtCore.Qt.CheckState.Checked)  # the window writes its title again
        self.assertEqual(bottom.labelText, "Sample bias <i>V</i>")
        apply_style(w.plot, CurveStyle())
        self.assertEqual(bottom.labelText, "Bias calc")                        # the window's own again
        self.assertFalse(item.vb.state["xInverted"])

    def test_legend_and_panel_label(self):
        w = self.window()
        plot = w.plot
        item = plot.getPlotItem()
        style = CurveStyle(legend=LegendStyle(show=True, position="bottom left", size=12, frame=True, columns=2),
                           label=PanelLabel(text="(a)", position="top right", size=14))
        apply_style(plot, style)
        APP.processEvents()
        legend = item.legend
        self.assertTrue(legend.isVisible())
        self.assertNotEqual(legend.pen().style(), QtCore.Qt.PenStyle.NoPen)  # framed
        self.assertEqual(legend.columnCount, 2)
        view = item.vb.sceneBoundingRect()
        box = legend.sceneBoundingRect()
        self.assertLess(box.left() - view.left(), view.width() / 2)           # bottom left
        self.assertGreater(box.top() - view.top(), view.height() / 2)
        label = plot._panel_label
        self.assertEqual(label.toPlainText(), "(a)")
        self.assertTrue(label.font().bold() and label.font().pointSize() == 14)
        self.assertIs(label.parentItem(), item.vb)                            # inside the curves' area...
        at = label.mapRectToScene(label.boundingRect())
        self.assertGreater(at.left() - view.left(), view.width() / 2)        # ...at its top right
        self.assertLess(at.top() - view.top(), view.height() / 4)
        apply_style(plot, CurveStyle(legend=LegendStyle(show=False), label=PanelLabel(text="(b)",
                                                                                     position="outside top left")))
        self.assertFalse(legend.isVisible())
        self.assertIs(plot._panel_label.parentItem(), item)                  # outside: above the graph
        apply_style(plot, CurveStyle())
        self.assertIsNone(plot._panel_label)

    def test_size_of_the_graph(self):
        w = self.window()
        apply_style(w.plot, CurveStyle(size_cm=(8.5, 6.0)))
        for _ in range(10):
            APP.processEvents()
        width, height = graph_size_cm(w.plot)
        self.assertAlmostEqual(width, 8.5, delta=0.05)
        self.assertAlmostEqual(height, 6.0, delta=0.05)

    def test_size_of_the_plot_box(self):
        """Size of: Plot box only — the box inside the axes gets the size, the axes, numbers and titles around it
        (larger fonts: more room around the same box); kept in the settings."""
        w = self.window()
        for text_size, title_size in ((9, 10), (16, 20)):
            with self.subTest(text_size=text_size):
                apply_style(w.plot, CurveStyle(size_cm=(7.0, 5.0), size_part="box", text_size=text_size,
                                               title_size=title_size))
                for _ in range(20):
                    APP.processEvents()
                width, height = box_size_cm(w.plot)
                self.assertAlmostEqual(width, 7.0, delta=0.05)
                self.assertAlmostEqual(height, 5.0, delta=0.05)
                whole = graph_size_cm(w.plot)
                self.assertGreater(whole[0], 7.5)                             # (the axes around it)
                self.assertGreater(whole[1], 5.5)
        self.assertEqual(CurveStyle.from_dict(w.plot.curve_style.to_dict()).size_part, "box")

    def test_dialog_size_of_the_graph_or_its_box(self):
        w = self.window()
        dialog = CurveDrawSettingsDialog(CurveStyle(), curve_names(w.plot), graph_size=(10.0, 7.5),
                                         box_size=(8.0, 6.0))
        self.assertTrue(dialog.radio_size_part["graph"].isChecked())
        self.assertEqual(dialog.label_size_now.text(), "now 10.0 × 7.5 cm")
        dialog.radio_size_part["box"].setChecked(True)                        # not set: its size now shown
        self.assertEqual(dialog.label_size_now.text(), "now 8.0 × 6.0 cm")
        self.assertEqual((dialog.spin_width_cm.value(), dialog.spin_height_cm.value()), (8.0, 6.0))
        dialog.chk_size.setChecked(True)
        dialog.spin_width_cm.setValue(7.0)
        result = dialog.settings()
        self.assertEqual((result.size_cm, result.size_part), ((7.0, 6.0), "box"))
        dialog.set_style(CurveStyle())                                        # Default: the whole graph, not set
        self.assertTrue(dialog.radio_size_part["graph"].isChecked())
        self.assertEqual(dialog.spin_width_cm.value(), 10.0)
        dialog.deleteLater()

    def test_saved_settings_default_and_journal_style(self):
        style = CurveStyle(font="Arial", label=PanelLabel(text="(c)"), lines={0: LineStyle(symbol="d")})
        path = write_style(self.dir / "figure.yistyle", style)
        self.assertEqual(read_style(path), style)
        (self.dir / "other.yistyle").write_text("{}", encoding="utf-8")
        with self.assertRaises(ValueError):
            read_style(self.dir / "other.yistyle")
        save_default(style)                                                   # Set as default for new graphs
        try:
            self.assertEqual(self.window().plot.curve_style, style)
        finally:
            save_default(None)
        self.assertIsNone(getattr(self.window().plot, "curve_style", None))  # the program's look again
        journal = CurveStyle()
        journal.journal()
        self.assertEqual(journal.font, "Arial")
        self.assertTrue(all(journal.axes[side].show_axis and journal.axes[side].ticks_in for side in SIDES))
        self.assertEqual([journal.axes[side].show_values for side in SIDES], [True, True, False, False])
        self.assertEqual(journal.axes["bottom"].minor_ticks, 1)
        self.assertEqual(CurveStyle.from_dict({"axes": {"bottom": {"ticks_in": True, "a later setting": 1}}})
                         .axes["bottom"].ticks_in, True)                      # (settings of another version)


class _Drag:
    """A left-button mouse drag for pyqtgraph items: from ``start`` to ``now`` (item and scene positions)."""

    def __init__(self, start, now, first=True, last=True, scene=(None, None)):
        self._start, self._now, self._first, self._last, self._scene = start, now, first, last, scene
        self.accepted = None

    def button(self):
        return QtCore.Qt.MouseButton.LeftButton

    def isStart(self):  # noqa: N802 (pyqtgraph name)
        return self._first

    def isFinish(self):  # noqa: N802 (pyqtgraph name)
        return self._last

    def buttonDownPos(self):  # noqa: N802 (pyqtgraph name)
        return self._start

    def pos(self):
        return self._now

    def buttonDownScenePos(self):  # noqa: N802 (pyqtgraph name)
        return self._scene[0]

    def scenePos(self):  # noqa: N802 (pyqtgraph name)
        return self._scene[1]

    def accept(self):
        self.accepted = True

    def ignore(self):
        self.accepted = False


class GraphFeatureTests(_Windows):
    """Error bars, spline and steps, symbols on every n-th point, the second Y axis, texts and arrows."""

    def extras(self, plot, kind):
        return [extra for extra in plot._style_extras if type(extra) is kind]

    def test_spline_steps_and_symbols_on_every_nth_point(self):
        w = self.window()                                                     # 5 points, V = -1 ... 1
        plot = w.plot
        apply_style(plot, CurveStyle(lines={0: LineStyle(connect="spline", symbol="o", symbol_every=2),
                                            1: LineStyle(connect="steps")}))
        first, second = plot.getPlotItem().listDataItems()
        spline, steps = self.extras(plot, pg.PlotCurveItem)
        x, y = spline.getData()
        self.assertEqual(len(x), 4 * 8 + 1)                                   # smooth: 8 points per interval
        fx, fy = first.getData()
        np.testing.assert_allclose(np.interp(fx, x, y), fy, atol=1e-21)       # through the measured points
        self.assertFalse(first.curve.isVisible())                             # (the spline is drawn instead)
        self.assertEqual(first.opts["pen"].color(), spline.opts["pen"].color())  # (its legend: as drawn)
        first.updateItems()                                                   # (pyqtgraph shows it again...)
        self.assertFalse(first.curve.isVisible())                             # ...still hidden
        self.assertEqual(steps.opts["stepMode"], "center")
        self.assertEqual(len(steps.getData()[0]), 6)                          # the edges of 5 steps
        scatter, = self.extras(plot, pg.ScatterPlotItem)
        np.testing.assert_allclose(scatter.getData()[0], [-1.0, 0.0, 1.0])  # every 2nd point
        self.assertEqual(first.opts["symbol"], "o")
        self.assertFalse(first.scatter.isVisible())
        first.setVisible(False)                                               # (a click on its legend)
        self.assertFalse(spline.isVisible() or scatter.isVisible())
        first.setVisible(True)
        self.assertTrue(spline.isVisible() and scatter.isVisible())
        w.channel_list.item(2).setCheckState(QtCore.Qt.CheckState.Checked)  # drawn again: made again, once
        self.assertEqual(len(self.extras(plot, pg.PlotCurveItem)), 2)
        apply_style(plot, CurveStyle())
        self.assertEqual(plot._style_extras, [])
        first = plot.getPlotItem().listDataItems()[0]
        self.assertTrue(first.curve.isVisible())

    def test_error_bars(self):
        w = self.window()
        plot = w.plot
        apply_style(plot, CurveStyle(lines={0: LineStyle(errors="constant", error_value=0.1e-9, error_cap=0.5),
                                            1: LineStyle(errors="percent", error_value=10.0)}))
        constant, percent = self.extras(plot, pg.ErrorBarItem)
        np.testing.assert_allclose(constant.opts["top"], np.full(5, 0.1e-9))
        self.assertAlmostEqual(constant.opts["beam"], 0.25)                   # half the spacing of the points
        _x, y = plot.getPlotItem().listDataItems()[1].getData()
        np.testing.assert_allclose(percent.opts["bottom"][np.abs(y) > 0], np.abs(y[np.abs(y) > 0]) / 10)
        apply_style(plot, CurveStyle(lines={0: LineStyle(errors="curve", error_curve=1, symbol_every=2)}))
        from_curve, = self.extras(plot, pg.ErrorBarItem)
        np.testing.assert_allclose(from_curve.opts["top"], np.abs(y[::2]))   # the other curve's values

    def test_second_y_axis(self):
        w = self.window()                                                     # forward ±1 nA, backward ±2 nA
        plot = w.plot
        item = plot.getPlotItem()
        right = item.getAxis("right")
        apply_style(plot, CurveStyle(lines={1: LineStyle(axis="right")}))
        APP.processEvents()
        self.assertIsNotNone(plot._y2)
        self.assertTrue(right.isVisible() and right.style["showValues"])
        self.assertEqual(right.labelUnits, "A")                              # the curve's own quantity
        backward = item.listDataItems()[1]

        def place(value):  # where a value of the backward curve is: on the view, and on the right axis
            (y0, y1), (r0, r1) = item.vb.viewRange()[1], right.range
            drawn = backward.mapToParent(QtCore.QPointF(1.0, value)).y()
            return (drawn - y0) / (y1 - y0), (value - r0) / (r1 - r0)

        for value in (2e-9, -1e-9):
            on_view, on_axis = place(value)
            self.assertAlmostEqual(on_view, on_axis)
        r0, r1 = right.range
        self.assertAlmostEqual(r0 / 1e-9, -2.0)                              # its range: round values around it
        self.assertAlmostEqual(r1 / 1e-9, 2.0)
        item.vb.setYRange(0.0, 0.5e-9, padding=0)                            # a zoom: the right axis follows
        on_view, on_axis = place(1e-9)
        self.assertAlmostEqual(on_view, on_axis)
        style = CurveStyle(lines={1: LineStyle(axis="right")})
        style.journal()                                                       # (numbers on the left axis only...)
        style.scale["y2"] = ScaleStyle(mode="user", minimum=-4e-9, maximum=4e-9)
        apply_style(plot, style)
        np.testing.assert_allclose(np.array(right.range) / 1e-9, (-4.0, 4.0))
        self.assertTrue(right.style["showValues"])                           # ...but a second axis has its own
        apply_style(plot, CurveStyle())                                       # one axis again
        self.assertIsNone(plot._y2)
        self.assertIs(right.linkedView(), item.vb)
        self.assertTrue(backward.transform().isIdentity())
        self.assertFalse(right.isVisible())

    def test_texts_and_arrows_on_the_graph(self):
        from yispm.gui.curve_style import Annotation, _remove_annotation

        w = self.window()
        plot = w.plot
        view = plot.getPlotItem().vb
        style = CurveStyle(annotations=[Annotation("text", text="tip <i>A</i>", x=0.0, y=1e-9, size=12, bold=True),
                                        Annotation("arrow", x=-0.5, y=0.0, x2=0.5, y2=1e-9, colour=(200, 0, 0))])
        self.assertEqual(CurveStyle.from_dict(style.to_dict()), style)       # saved with the window
        apply_style(plot, style)
        APP.processEvents()
        text, arrow = plot._annotations
        self.assertEqual((text.pos().x(), text.pos().y()), (0.0, 1e-9))
        self.assertTrue(text.textItem.font().bold())
        self.assertIs(arrow.getViewBox(), view)
        head, moved = QtCore.QPointF(0.5, 1e-9), QtCore.QPointF(0.75, 0.5e-9)
        drag = _Drag(head, moved)
        arrow.mouseDragEvent(drag)                                           # its head dragged
        self.assertTrue(drag.accepted)
        spec = plot.curve_style.annotations[1]
        self.assertEqual((spec.x, spec.y), (-0.5, 0.0))
        self.assertAlmostEqual(spec.x2, 0.75)
        self.assertAlmostEqual(spec.y2 / 1e-9, 0.5)
        miss = _Drag(QtCore.QPointF(-0.9, -1.5e-9), QtCore.QPointF(0.0, 0.0))
        arrow.mouseDragEvent(miss)                                           # not on the arrow: the graph's drag
        self.assertFalse(miss.accepted)
        scene = (view.mapViewToScene(QtCore.QPointF(0.0, 1e-9)), view.mapViewToScene(QtCore.QPointF(0.25, 0.5e-9)))
        text.mouseDragEvent(_Drag(None, None, scene=scene))                  # the text dragged
        spec = plot.curve_style.annotations[0]
        self.assertAlmostEqual(spec.x, 0.25)
        self.assertAlmostEqual(spec.y / 1e-9, 0.5)
        w.channel_list.item(2).setCheckState(QtCore.Qt.CheckState.Checked)  # drawn again: they stay
        self.assertEqual(len(plot._annotations), 2)
        self.assertAlmostEqual(plot._annotations[0].pos().x(), 0.25)
        _remove_annotation(plot, 0)                                          # right click ▸ Remove
        self.assertEqual([a.kind for a in plot.curve_style.annotations], ["arrow"])
        self.assertEqual(len(plot._annotations), 1)
        self.assertIsNone(text.scene())

    def test_text_or_arrow_clicked_then_delete(self):
        """A click on a text or an arrow on the graph chooses it — a dashed frame, left out of copies — and Delete (or
        Backspace) removes it: the mouse's and the keyboard's events, as the user's.  A click beside a slanted arrow,
        inside the box it spans, is the graph's: nothing is chosen, nothing goes."""
        from PySide6.QtTest import QTest

        from yispm.gui import clipboard

        w = self.window()                                                     # V = -1 … 1 V, -2 … 2 nA
        plot = w.plot
        view = plot.getPlotItem().vb

        def at(x: float, y: float) -> QtCore.QPointF:
            return view.mapViewToScene(QtCore.QPointF(x, y))

        def click(scene: QtCore.QPointF) -> None:
            point = QtCore.QPointF(plot.mapFromScene(scene))
            left, none = QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.MouseButton.NoButton
            for kind in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonRelease):
                QtWidgets.QApplication.sendEvent(plot.viewport(), QtGui.QMouseEvent(
                    kind, point, plot.viewport().mapToGlobal(point.toPoint()).toPointF(), left,
                    left if kind == QtCore.QEvent.Type.MouseButtonPress else none, QtCore.Qt.KeyboardModifier.NoModifier))
                QtCore.QThread.msleep(30)
                APP.processEvents()

        def key(code) -> None:
            QTest.keyClick(plot, code)
            APP.processEvents()                                              # (removed after the key's event)

        apply_style(plot, CurveStyle(annotations=[Annotation("text", text="tip", x=-0.9, y=1.8e-9, size=14),
                                                  Annotation("arrow", x=-0.5, y=-1.5e-9, x2=0.5, y2=1.5e-9),
                                                  Annotation("text", text="other", x=0.2, y=-1.0e-9)]))
        APP.processEvents()
        text, arrow, other = plot._annotations
        self.assertIsNone(chosen_annotation(plot))
        click(text.mapToScene(text.boundingRect().center()))
        self.assertIs(chosen_annotation(plot), plot.curve_style.annotations[0])
        self.assertTrue(text._frame.isVisible())
        self.assertEqual(text._frame.pen().style(), QtCore.Qt.PenStyle.DashLine)
        with clipboard.export_look(plot):
            self.assertFalse(text._frame.isVisible())                       # not in copies
        self.assertTrue(text._frame.isVisible())
        w.channel_list.item(2).setCheckState(QtCore.Qt.CheckState.Checked)  # drawn again: still chosen
        APP.processEvents()
        text, arrow, other = plot._annotations
        self.assertTrue(text.is_chosen() and text._frame.isVisible())
        click(at(0.4, -1.4e-9))                                              # beside the arrow, in its box
        self.assertIsNone(chosen_annotation(plot))
        self.assertFalse(text._frame.isVisible())
        key(QtCore.Qt.Key.Key_Delete)                                        # nothing chosen: nothing goes
        self.assertEqual(len(plot.curve_style.annotations), 3)
        click(at(0.0, 0.0))                                                  # on the arrow's line
        self.assertTrue(arrow.is_chosen() and arrow._frame.isVisible())
        ends = QtCore.QRectF(QtCore.QPointF(-0.5, -1.5e-9), QtCore.QPointF(0.5, 1.5e-9)).normalized()
        self.assertTrue(arrow._frame.rect().contains(ends))                 # the frame around the whole arrow
        key(QtCore.Qt.Key.Key_Delete)
        self.assertEqual([a.text for a in plot.curve_style.annotations], ["tip", "other"])
        self.assertIsNone(arrow.scene())
        text, other = plot._annotations
        click(other.mapToScene(other.boundingRect().center()))
        key(QtCore.Qt.Key.Key_Backspace)
        self.assertEqual([a.text for a in plot.curve_style.annotations], ["tip"])
        self.assertEqual([item.spec.text for item in plot._annotations], ["tip"])  # (made again)
        self.assertIsNone(other.scene())

    def test_axis_title_renamed_and_restored(self):
        w = self.window()
        bottom = w.plot.getPlotItem().getAxis("bottom")
        dialog = CurveDrawSettingsDialog(CurveStyle(), curve_names(w.plot), titles={"bottom": "Bias calc",
                                                                                   "left": "Current"})
        self.assertEqual(dialog.edit_title.text(), "Bias calc")              # the window's title, to edit
        self.assertEqual(dialog.settings().axes["bottom"].title, "")         # (unchanged: the window's)
        dialog.edit_title.setText("Sample bias")
        style = dialog.settings()
        self.assertEqual(style.axes["bottom"].title, "Sample bias")
        apply_style(w.plot, style)
        self.assertEqual((bottom.labelText, bottom.labelUnits), ("Sample bias", "V"))
        dialog.btn_restore_title.click()
        self.assertEqual(dialog.edit_title.text(), "Bias calc")
        style = dialog.settings()
        self.assertEqual(style.axes["bottom"].title, "")
        apply_style(w.plot, style)
        self.assertEqual(bottom.labelText, "Bias calc")
        dialog.list_sides.setCurrentRow(2)                                   # Top: no title of its own
        self.assertEqual(dialog.edit_title.text(), "")
        self.assertFalse(dialog.btn_restore_title.isEnabled())
        dialog.deleteLater()

    def test_dialog_curves_second_axis_and_annotations(self):
        w = self.window()
        dialog = CurveDrawSettingsDialog(CurveStyle(), curve_names(w.plot), {"x": (-1.0, 1.0), "y": (-2e-9, 2e-9)},
                                         units={"x": "V", "y": "A"}, curve_units=curve_units(w.plot))
        self.assertEqual(dialog.curve_units, ["A", "A"])
        dialog.combo_connect.setCurrentIndex(dialog.combo_connect.findData("spline"))
        dialog.combo_axis.setCurrentIndex(dialog.combo_axis.findData("right"))
        dialog.spin_every.setValue(3)
        self.assertFalse(dialog.edit_error_value.isEnabled())                # no error bars yet
        dialog.combo_errors.setCurrentIndex(dialog.combo_errors.findData("constant"))
        self.assertTrue(dialog.edit_error_value.isEnabled())
        self.assertFalse(dialog.combo_error_curve.isEnabled())
        dialog.edit_error_value.setText("2 pA")
        dialog.edit_error_value.editingFinished.emit()
        dialog.spin_error_cap.setValue(30)
        dialog.combo_line.setCurrentIndex(1)                                 # another curve: its own settings
        self.assertEqual(dialog.combo_connect.currentData(), "straight")
        dialog.combo_line.setCurrentIndex(0)
        self.assertEqual((dialog.combo_connect.currentData(), dialog.combo_axis.currentData(),
                          dialog.spin_every.value(), dialog.edit_error_value.text()), ("spline", "right", 3, "2 pA"))
        dialog.list_sides.setCurrentRow(3)                                   # Right: the second axis's scale
        dialog.radio_scale["user"].setChecked(True)
        dialog.edit_min.setText("-5e-12")
        dialog.edit_max.setText("5e-12")
        self.assertFalse(dialog.chk_reverse.isEnabled())
        dialog.btn_add_text.click()
        dialog.edit_annotation_text.setText("STM tip")
        dialog.edit_ann_x.setText("0.5 V")
        dialog.edit_ann_x.editingFinished.emit()
        self.assertFalse(dialog.edit_ann_x2.isEnabled())                     # (an arrow's head)
        dialog.btn_add_arrow.click()
        self.assertEqual(dialog.list_annotations.count(), 2)
        self.assertTrue(dialog.edit_ann_x2.isEnabled())
        result = dialog.settings()
        line = result.lines[0]
        self.assertEqual((line.connect, line.axis, line.symbol_every, line.errors), ("spline", "right", 3,
                                                                                    "constant"))
        self.assertAlmostEqual(line.error_value, 2e-12)
        self.assertAlmostEqual(line.error_cap, 0.3)
        self.assertEqual((result.scale["y2"].mode, result.scale["y2"].maximum), ("user", 5e-12))
        self.assertEqual(result.scale["y"].mode, "auto")                     # the left axis untouched
        text, arrow = result.annotations
        self.assertEqual((text.kind, text.text, text.x), ("text", "STM tip", 0.5))
        self.assertEqual(arrow.kind, "arrow")
        self.assertTrue(-1.0 < arrow.x < arrow.x2 < 1.0)                     # in the range shown
        dialog.list_annotations.setCurrentRow(0)
        dialog.btn_remove_annotation.click()
        self.assertEqual([a.kind for a in dialog.settings().annotations], ["arrow"])
        dialog.btn_default.click()                                           # the default look: the texts stay
        self.assertEqual(len(dialog.settings().annotations), 1)
        self.assertEqual(dialog.settings().lines, {})
        dialog.deleteLater()


class DialogTests(_Windows):
    @staticmethod
    def title_off_centre(plot, side: str) -> float:
        """How far (pixels) the title of the axis ``side`` is from the middle of the graph's area, along the axis."""
        item = plot.getPlotItem()
        axis = item.getAxis(side)
        title = axis.label.mapRectToScene(axis.label.boundingRect()).center()
        area = item.vb.sceneBoundingRect().center()
        return abs(title.x() - area.x()) if side in ("bottom", "top") else abs(title.y() - area.y())

    def test_titles_centred_and_letters_bold_italic(self):
        """The titles of the axes stay at the middle of the axes (also renamed longer, larger, bold), and letters of a
        title can be bold, italic, lowered or raised (B, I, X₂, X²)."""
        w = self.window()
        APP.processEvents()
        style = CurveStyle(text_size=11, bold_titles=True)
        apply_style(w.plot, style)                                          # the look first (the fonts)...
        APP.processEvents()
        style.axes["bottom"] = AxisStyle(title="Bias voltage applied to the sample")  # ...then only renamed:
        style.axes["left"] = AxisStyle(title="dI/dV, the differential conductance")  # (no resize of the axes)
        apply_style(w.plot, style)
        APP.processEvents()
        for side in ("bottom", "left"):  # (pyqtgraph alone: ~200 px off, where the shorter titles were centred)
            self.assertLess(self.title_off_centre(w.plot, side), 2.0, side)
        dialog = CurveDrawSettingsDialog(style, curve_names(w.plot), units={"x": "V", "y": "A"},
                                         apply=lambda s: apply_style(w.plot, s))
        try:
            dialog.list_sides.setCurrentRow(SIDES.index("left"))
            dialog.edit_title.setText("dI/dV")
            self.assertEqual([b.text() for b in dialog.btn_title_tag.values()], ["B", "I", "U", "X₂", "X²", "Ω", "$x$"])
            dialog.edit_title.setSelection(0, 2)                               # "dI"
            dialog.btn_title_tag["i"].click()
            dialog.edit_title.setSelection(len("<i>dI</i>/"), 2)                # "dV"
            dialog.btn_title_tag["i"].click()
            self.assertEqual(dialog.edit_title.text(), "<i>dI</i>/<i>dV</i>")
            dialog.edit_title.setCursorPosition(len(dialog.edit_title.text()))
            dialog.btn_title_tag["b"].click()                                  # nothing chosen: typed next
            dialog.edit_title.insert(" (a.u.)")
            self.assertEqual(dialog.edit_title.text(), "<i>dI</i>/<i>dV</i><b> (a.u.)</b>")
            result = dialog.settings()
            self.assertEqual(result.axes["left"].title, "<i>dI</i>/<i>dV</i><b> (a.u.)</b>")
            apply_style(w.plot, result)
            APP.processEvents()
            label = w.plot.getPlotItem().getAxis("left").label
            self.assertIn("<i>dI</i>", w.plot.getPlotItem().getAxis("left").labelString())
            self.assertTrue(label.toPlainText().startswith("dI/dV (a.u.)"))  # (the tags: formatting, not text)
            self.assertLess(self.title_off_centre(w.plot, "left"), 2.0)
        finally:
            dialog.deleteLater()

    def test_legend_names_edited_in_place_with_bold_italic_underline_scripts_and_symbols(self):
        """The legend's names: in Grid, legend & label ▸ Legend (not the Curves tab), edited in place in its list on a
        double click (show_legend: from a double click on the legend of the graph), beside B, I, U, X₂, X² for the
        letters chosen (or what is typed next) and Ω, Greek letters and symbols; the graph follows what is typed,
        Enter keeps the name (the window stays open), Esc puts it back; written as HTML tags, drawn formatted in the
        legend; the same row under the text of Texts & arrows."""
        from PySide6.QtTest import QTest

        w = self.window()
        dialog = CurveDrawSettingsDialog(CurveStyle(legend=LegendStyle(show=True)), curve_names(w.plot),
                                         units={"x": "V", "y": "A"}, apply=lambda s: apply_style(w.plot, s))
        dialog.show()
        APP.processEvents()
        names = dialog.legend_names
        legend_text = lambda: w.plot.getPlotItem().legend.items[0][1].item.toPlainText()  # noqa: E731

        def wait_until(done) -> bool:
            for _ in range(100):
                if done():
                    return True
                APP.processEvents()
                QtCore.QThread.msleep(10)
            return done()

        try:
            self.assertFalse(hasattr(dialog, "edit_name"))                    # (no longer in the Curves tab)
            dialog.show_legend(0)
            self.assertTrue(wait_until(lambda: names.edit is not None))
            self.assertIs(dialog._tabs.currentWidget(), dialog._grid_page)
            edit = names.edit
            self.assertEqual(edit.text(), dialog.curves[0][0])                 # the window's name, all chosen
            self.assertEqual(edit.selectedText(), edit.text())
            self.assertEqual([b.text() for b in names.buttons.values()], ["B", "I", "U", "X₂", "X²", "Ω", "$x$"])
            edit.setText("Vg = 0")
            edit.setSelection(1, 1)                                            # "g"
            names.buttons["sub"].click()
            edit.setSelection(0, 1)                                            # "V"
            names.buttons["i"].click()
            self.assertEqual(edit.text(), "<i>V</i><sub>g</sub> = 0")
            edit.setCursorPosition(len(edit.text()))
            names.buttons["u"].click()                                         # nothing chosen: typed next
            edit.insert(" V")
            self.assertEqual(edit.text(), "<i>V</i><sub>g</sub> = 0<u> V</u>")
            edit.setCursorPosition(0)
            table = names.buttons["symbols"].menu().actions()[0].defaultWidget()
            cells = {cell.text(): cell for cell in table.findChildren(QtWidgets.QToolButton)}
            self.assertTrue({"Δ", "μ", "µ", "°", "±", "Å", "ħ"} <= set(cells))
            self.assertNotEqual(cells["μ"].toolTip(), cells["µ"].toolTip())    # Greek mu, micro sign
            cells["Δ"].click()
            self.assertEqual(edit.text(), "Δ<i>V</i><sub>g</sub> = 0<u> V</u>")
            self.assertTrue(wait_until(lambda: legend_text() == "ΔVg = 0 V"))  # the graph follows (the tags: format)
            QTest.keyClick(edit, QtCore.Qt.Key.Key_Return)                     # kept, the editor closed
            self.assertTrue(wait_until(lambda: names.edit is None))
            self.assertTrue(dialog.isVisible())                                # (not the window's OK)
            self.assertEqual(dialog.list_legend_order.currentItem().text(), "ΔVg = 0 V  (Line 0)")
            self.assertTrue(dialog.edit_curve_name(1))                         # Esc: the name before
            self.assertTrue(wait_until(lambda: names.edit is not None))
            names.edit.setText("not this")
            QTest.keyClick(names.edit, QtCore.Qt.Key.Key_Escape)
            self.assertTrue(wait_until(lambda: names.edit is None))
            # a long name: its row wider than the list — the editor within the list's width, X² and Ω in sight
            kept = dialog.settings().lines[0].name
            dialog.set_curve_name(0, "PS_TaSSe_240206_340mK_00553.dat (duplicate): LI Demod 1 X (normalised) " * 3)
            dialog.list_legend_order.setCurrentRow(0)
            self.assertTrue(dialog.edit_curve_name(0))
            self.assertTrue(wait_until(lambda: names.edit is not None))
            viewport = dialog.list_legend_order.viewport()
            self.assertLessEqual(names.editor.geometry().right(), viewport.width())
            symbols = names.buttons["symbols"]
            self.assertTrue(symbols.isVisible())
            self.assertLessEqual(symbols.mapTo(names.editor, QtCore.QPoint(symbols.width(), 0)).x(),
                                 names.editor.width())
            QTest.keyClick(names.edit, QtCore.Qt.Key.Key_Escape)
            self.assertTrue(wait_until(lambda: names.edit is None))
            dialog.set_curve_name(0, kept)                                     # (its name again, for what follows)
            self.assertTrue(dialog.isVisible())                                # (not the window's Cancel)
            result = dialog.settings()
            self.assertEqual(result.lines[0].name, "Δ<i>V</i><sub>g</sub> = 0<u> V</u>")
            self.assertNotIn(1, result.lines)                                  # (the window's name)
            apply_style(w.plot, result)
            APP.processEvents()
            label = w.plot.getPlotItem().legend.items[0][1]
            looks = {fragment.text(): (fragment.charFormat().fontItalic(), fragment.charFormat().fontUnderline(),
                                       fragment.charFormat().verticalAlignment())
                     for fragment in self._fragments(label.item.document().begin())}
            self.assertTrue(looks["V"][0])
            self.assertEqual(looks["g"][2], QtGui.QTextCharFormat.VerticalAlignment.AlignSubScript)
            self.assertTrue(looks[" V"][1])
            self.assertEqual([b.text() for b in dialog.btn_annotation_tag.values()], ["B", "I", "U", "X₂", "X²", "Ω", "$x$"])
        finally:
            dialog.reject()
            dialog.deleteLater()

    def test_legend_text_size_and_colour_change_alone(self):
        """The user's case: the legend's text size changed (nothing else): its names written in it at once — pyqtgraph
        kept a new size (and colour) for the next name it was given; the legend as large as its names."""
        w = self.window()
        plot = w.plot
        legend_look = lambda: [(fragment.charFormat().font().pointSizeF(),  # noqa: E731
                                fragment.charFormat().foreground().color().name())
                               for _sample, label in plot.getPlotItem().legend.items
                               for fragment in self._fragments(label.item.document().begin())]
        apply_style(plot, CurveStyle(legend=LegendStyle(show=True, size=8)))
        APP.processEvents()
        self.assertTrue(legend_look() and all(size == 8 for size, _colour in legend_look()))
        small = plot.getPlotItem().legend.boundingRect()
        apply_style(plot, CurveStyle(legend=LegendStyle(show=True, size=16), scales=(200, 0, 0)))
        APP.processEvents()
        self.assertTrue(all(look == (16, "#c80000") for look in legend_look()), legend_look())
        large = plot.getPlotItem().legend.boundingRect()
        self.assertGreater(large.height(), small.height() + 15)              # (rows of the larger names)
        self.assertGreater(large.width(), small.width() + 15)

    def test_legend_fits_its_names_stays_in_its_corner_and_where_dragged(self):
        """The user's case: renamed shorter, the legend kept the width of the longest names it had (its names on its
        left), so in a graph made smaller they went out of it, past the left axis; now as wide as its names, in its
        corner whatever the size — and, dragged with the mouse, where it was put until another place is chosen."""
        w = self.window()
        plot, item = w.plot, w.plot.getPlotItem()
        apply_style(plot, CurveStyle(legend=LegendStyle(show=True), lines={
            0: LineStyle(name="A very long name for the first curve of this graph"),
            1: LineStyle(name="And a second one, just about as long as the first")}))
        APP.processEvents()
        legend = item.legend
        wide = legend.boundingRect().width()
        short = CurveStyle(legend=LegendStyle(show=True), lines={0: LineStyle(name="a"), 1: LineStyle(name="b")},
                           size_cm=(6.0, 4.5))
        apply_style(plot, short)
        for _ in range(20):
            APP.processEvents()
        self.assertLess(legend.boundingRect().width(), wide / 3)
        box, place = item.vb.sceneBoundingRect(), legend.sceneBoundingRect()
        self.assertTrue(box.contains(place), (box, place))
        self.assertAlmostEqual(box.right() - place.right(), 10.0, delta=1.5)  # top right, 10 px in
        self.assertAlmostEqual(place.top() - box.top(), 10.0, delta=1.5)

        class Drag:  # (the mouse dragging the legend 60 px left, 30 px down)
            def button(self):
                return QtCore.Qt.MouseButton.LeftButton

            def accept(self):
                pass

            def pos(self):
                return QtCore.QPointF(0.0, 30.0)

            def lastPos(self):  # noqa: N802 (pyqtgraph)
                return QtCore.QPointF(60.0, 0.0)

            def isFinish(self):  # noqa: N802 (pyqtgraph)
                return True

        before = legend.pos()
        legend.mouseDragEvent(Drag())
        dragged = legend.pos()
        self.assertAlmostEqual(dragged.x() - before.x(), -60.0, delta=1.0)
        apply_style(plot, dataclasses.replace(short, grid_lines=GridStyle(x=True)))  # drawn again: where it was put
        APP.processEvents()
        self.assertAlmostEqual(legend.pos().x(), dragged.x(), delta=1.0)
        self.assertAlmostEqual(legend.pos().y(), dragged.y(), delta=1.0)
        apply_style(plot, dataclasses.replace(short, legend=LegendStyle(show=True, position="bottom left")))
        APP.processEvents()
        box, place = item.vb.sceneBoundingRect(), legend.sceneBoundingRect()
        self.assertAlmostEqual(place.left() - box.left(), 10.0, delta=1.5)    # another place: there
        self.assertAlmostEqual(box.bottom() - place.bottom(), 10.0, delta=1.5)

    @staticmethod
    def _fragments(block: QtGui.QTextBlock):
        """The text fragments of ``block`` (pieces of one format)."""
        it = block.begin()
        while not it.atEnd():
            fragment = it.fragment()
            if fragment.isValid():
                yield fragment
            it += 1

    def test_legend_order_of_its_own(self):
        """The legend's entries in an order of their own (Up, Down, Reverse, Sort A→Z, As drawn), the curves drawn in
        the same order as before; kept when the window draws them again, and with the settings."""
        from yispm.core.data import Axis, Channel, SpectrumData
        x = np.linspace(-0.3, 0.3, 31)
        names = ["Vg = 0", "Vg = +40 V", "Vg = -40 V"]
        dataset = SpectrumData(name="cuts", source_path=Path("cuts"), source_format="test",
                               x=Axis(name="Bias", unit="V", values=x),
                               channels=[Channel(name=name, unit="S", data=(k + 1) * 1e-9 + 0 * x)
                                         for k, name in enumerate(names)])
        w = self.window(dataset)
        w.apply_view_state({"shown": [True, True, True]})
        APP.processEvents()
        item = w.plot.getPlotItem()

        def legend_names():
            return [label.text.split(" [")[0] for _sample, label in item.legend.items]
        drawn = [d.name() for d in item.listDataItems()]
        self.assertEqual(legend_names(), drawn)                              # as drawn at first
        dialog = CurveDrawSettingsDialog(CurveStyle(), curve_names(w.plot), units={"x": "V", "y": "S"})
        try:
            listing = dialog.list_legend_order
            self.assertEqual(listing.count(), 3)
            dialog.btn_legend_order["reverse"].click()
            self.assertEqual(dialog.settings().legend.order, [2, 1, 0])
            listing.setCurrentRow(2)                                         # (the first curve, now last)
            dialog.btn_legend_order["up"].click()
            self.assertEqual(dialog.legend_order(), [2, 0, 1])
            self.assertEqual(listing.currentRow(), 1)                         # (it stays chosen)
            dialog.btn_legend_order["sort"].click()                           # A→Z: "Vg = +40 V", "-40 V", "0"
            self.assertEqual([names[k] for k in dialog.legend_order()], sorted(names, key=str.lower))
            dialog.btn_legend_order["drawn"].click()
            self.assertIsNone(dialog.legend_order())                          # (as drawn: no order of its own)
            dialog.btn_legend_order["reverse"].click()
            style = dialog.settings()
        finally:
            dialog.deleteLater()
        apply_style(w.plot, style)
        self.assertEqual(legend_names(), drawn[::-1])                        # the legend upside down...
        self.assertEqual([d.name() for d in item.listDataItems()], drawn)    # ...the curves drawn as before
        w.update_plot()                                                      # drawn again by the window: kept
        self.assertEqual(legend_names(), drawn[::-1])
        self.assertEqual(CurveStyle.from_dict(style.to_dict()).legend.order, [2, 1, 0])  # (saved with the window)
        style.legend.order = [5, 1]                                          # (other curves: the ones it has)
        apply_style(w.plot, style)
        self.assertEqual(legend_names(), [drawn[1], drawn[0], drawn[2]])

    def test_numbers_in_the_units_the_graph_shows(self):
        """The scale, the offsets and the waterfall's shifts written and typed in the units of the graph's axes (nA,
        mV...), not in SI: a number alone is in them, another unit can be typed."""
        from yispm.gui.curve_style import axis_shown_units, axis_units, view_ranges
        from yispm.core.data import Axis, Channel, SpectrumData
        x = np.linspace(-0.3, 0.3, 61)                                       # -300 … 300 mV
        dataset = SpectrumData(name="cut", source_path=Path("cut"), source_format="test",
                               x=Axis(name="Bias", unit="V", values=x),
                               channels=[Channel(name="Lock-in X", unit="S", data=2e-9 + 4e-9 * x ** 2)])  # nS
        w = self.window(dataset)
        APP.processEvents()
        shown = axis_shown_units(w.plot)
        self.assertEqual((shown["x"], shown["y"]), ("mV", "nS"))             # as the axes write them
        dialog = CurveDrawSettingsDialog(CurveStyle(), curve_names(w.plot), view_ranges(w.plot),
                                         units=axis_units(w.plot), shown_units=shown)
        try:
            dialog.list_sides.setCurrentRow(SIDES.index("left"))
            self.assertEqual((dialog.label_min.text(), dialog.label_max.text()), ("Bottom (nS)", "Top (nS)"))
            low, high = view_ranges(w.plot)["y"]
            self.assertAlmostEqual(float(dialog.edit_min.text()), low * 1e9, places=3)  # (not 2e-09)
            dialog.radio_scale["user"].setChecked(True)
            dialog.edit_min.setText("-2")
            dialog.edit_max.setText("6")
            dialog.edit_increment.setText("2")
            scale = dialog.settings().scale["y"]
            self.assertEqual((scale.minimum, scale.maximum), (-2e-9, 6e-9))   # -2 … 6 nS
            self.assertAlmostEqual(scale.increment, 2e-9)
            dialog.combo_axis_unit.setCurrentText("pS")                      # numbers in pS: the same values
            self.assertEqual((dialog.label_min.text(), dialog.edit_min.text(), dialog.edit_max.text()),
                             ("Bottom (pS)", "-2000", "6000"))
            self.assertEqual(dialog.settings().scale["y"].maximum, 6e-9)
            dialog.list_sides.setCurrentRow(SIDES.index("bottom"))
            self.assertEqual(dialog.label_min.text(), "Left (mV)")
            self.assertAlmostEqual(float(dialog.edit_min.text()), -300, places=3)
            # the offsets of a curve and the waterfall's shifts: a number alone in the axis's unit shown
            self.assertEqual((dialog.edit_x_offset.placeholderText(), dialog.edit_y_offset.placeholderText()),
                             ("0 mV", "0 nS"))
            dialog.edit_x_offset.setText("50")
            dialog.edit_y_offset.setText("0.5")
            dialog.edit_y_offset.editingFinished.emit()
            dialog.edit_stack_y.setText("200 pS")                            # (another unit typed: understood)
            result = dialog.settings()
            self.assertAlmostEqual(result.lines[0].x_offset, 0.05)           # 50 mV
            self.assertAlmostEqual(result.lines[0].y_offset, 0.5e-9)         # 0.5 nS
            self.assertAlmostEqual(result.stack_y, 2e-10)
            dialog.set_style(result)                                         # shown again: in the graph's units
            self.assertEqual((dialog.edit_x_offset.text(), dialog.edit_y_offset.text(), dialog.edit_stack_y.text()),
                             ("50 mV", "0.5 nS", "0.2 nS"))
        finally:
            dialog.deleteLater()

    def test_dialog_sets_the_new_settings(self):
        w = self.window()
        dialog = CurveDrawSettingsDialog(CurveStyle(), curve_names(w.plot), units={"x": "V", "y": "A"},
                                         graph_size=(10.0, 7.5))
        dialog.combo_symbol.setCurrentIndex(dialog.combo_symbol.findData("d"))
        dialog.chk_hollow.setChecked(True)
        dialog.spin_opacity.setValue(50)
        dialog.edit_y_offset.setText("0.5 nA")
        dialog.edit_y_offset.editingFinished.emit()
        dialog.set_curve_name(0, "forward")                                   # (the legend's list: edited in place)
        dialog.chk_all_lines.setChecked(True)
        dialog.spin_width.setValue(2.5)                                       # every curve (but its name, colour)
        dialog.edit_stack_y.setText("1 nA")
        dialog.edit_title.setText("Bias")
        dialog.spin_minor.setValue(3)
        dialog.radio_ticks["both"].setChecked(True)
        dialog.chk_reverse.setChecked(True)
        dialog.chk_grid_x.setChecked(True)
        dialog.combo_grid_style.setCurrentIndex(dialog.combo_grid_style.findData("dash"))
        dialog.combo_legend.setCurrentIndex(2)                               # hidden
        dialog.edit_label.setText("(b)")
        dialog.chk_font.setChecked(True)
        dialog.combo_font.setCurrentFont(QtGui.QFont("Arial"))
        dialog.spin_title_size.setValue(15)
        dialog.chk_size.setChecked(True)
        dialog.spin_width_cm.setValue(9.0)
        result = dialog.settings()
        first, second = result.lines[0], result.lines[1]
        self.assertEqual((first.symbol, first.hollow, first.opacity, first.name), ("d", True, 0.5, "forward"))
        self.assertAlmostEqual(first.y_offset, 0.5e-9)
        self.assertEqual((first.width, second.width, second.symbol, second.name), (2.5, 2.5, "d", ""))
        self.assertAlmostEqual(result.stack_y, 1e-9)
        bottom = result.axes["bottom"]
        self.assertEqual((bottom.title, bottom.minor_ticks, bottom.ticks_both), ("Bias", 3, True))
        self.assertTrue(result.scale["x"].reverse)
        self.assertEqual((result.grid_lines.x, result.grid_lines.style), (True, "dash"))
        self.assertIs(result.legend.show, False)
        self.assertEqual(result.label.text, "(b)")
        self.assertEqual((result.font, result.title_size), (dialog.combo_font.currentFont().family(), 15))
        self.assertTrue(result.font)                                          # (Arial, or what the system has)
        self.assertEqual(result.size_cm, (9.0, 7.5))                         # (the graph's height now)
        dialog.btn_journal.click()
        journal = dialog.settings()
        self.assertTrue(all(journal.axes[side].ticks_in for side in SIDES))
        self.assertEqual(journal.lines[0].symbol, "d")                        # the curves as they were
        dialog.deleteLater()

    def test_main_window_shows_the_grid_turned_on_with_the_button(self):
        main = main_module.MainWindow()
        main.show()
        APP.processEvents()
        try:
            window = main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / "a.dat"))[0])
            APP.processEvents()
            window.widget().plot.showGrid(x=True, y=True)                     # the graph's grid button
            seen = {}

            def look(dialog):
                seen["grid"] = (dialog.chk_grid_x.isChecked(), dialog.chk_grid_y.isChecked())
                seen["units"] = dialog.units
                seen["titles"] = dialog.titles
                seen["title"] = dialog.edit_title.text()
                return QtWidgets.QDialog.DialogCode.Rejected

            original = main_module.CurveDrawSettingsDialog.exec
            main_module.CurveDrawSettingsDialog.exec = look
            try:
                main.mdi.setActiveSubWindow(window)
                main.curve_drawing_dialog()
            finally:
                main_module.CurveDrawSettingsDialog.exec = original
            self.assertEqual(seen["grid"], (True, True))
            self.assertEqual(seen["units"], {"x": "V", "y": "A", "y2": ""})  # (y2: no second axis)
            left = window.widget().plot.getPlotItem().getAxis("left").labelText
            self.assertEqual((seen["titles"]["bottom"], seen["titles"]["left"]), ("Bias calc", left))
            self.assertEqual(seen["title"], "Bias calc")                       # the window's title, to rename
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()


class KeptUnitTests(_Windows):
    """The prefix of an axis's numbers (user's wish): chosen as the graph opens, kept whatever range is chosen —
    0.8 mV stays 0.8 mV, not 800 µV; Curve drawn settings ▸ Unit has no automatic prefix."""

    def bias_window(self):
        bias = np.linspace(-0.05, 0.05, 201)
        return self.window(SpectrumData(name="s", source_path=Path("s.dat"), source_format="test",
                                        x=Axis(name="Bias", unit="V", values=bias),
                                        channels=[Channel(name="Current", unit="A", data=bias * 1e-9)]))

    def dialog(self, w) -> CurveDrawSettingsDialog:
        dialog = CurveDrawSettingsDialog(getattr(w.plot, "curve_style", None) or default_style(w.plot),
                                         curve_names(w.plot), units=axis_units(w.plot),
                                         shown_units=axis_shown_units(w.plot))
        self.addCleanup(dialog.deleteLater)
        dialog.list_sides.setCurrentRow(SIDES.index("bottom"))
        return dialog

    def test_the_prefix_kept_when_the_range_is_set_by_hand(self):
        w = self.bias_window()
        item = w.plot.getPlotItem()
        self.assertEqual(axis_shown_units(w.plot)["x"], "mV")                 # ±50 mV as it opens
        item.setXRange(-0.0008, 0.0008, padding=0)                           # zoomed to ±0.8 mV
        APP.processEvents()
        self.assertEqual(axis_shown_units(w.plot)["x"], "mV")                 # (not µV)
        item.setXRange(-2.0, 2.0, padding=0)
        APP.processEvents()
        self.assertEqual(axis_shown_units(w.plot)["x"], "mV")                 # (2000 mV: as chosen)
        item.enableAutoRange(axis="x", enable=True)                          # fitted to the data again
        APP.processEvents()
        self.assertEqual(axis_shown_units(w.plot)["x"], "mV")

    def test_the_unit_box_shows_the_unit_of_the_axis_and_keeps_it(self):
        w = self.bias_window()
        item = w.plot.getPlotItem()
        dialog = self.dialog(w)
        combo = dialog.combo_axis_unit
        self.assertEqual([combo.itemText(k) for k in range(combo.count())],
                         ["fV", "pV", "nV", "µV", "mV", "V", "kV"])              # (no "Automatic")
        self.assertEqual((combo.currentText(), dialog.label_min.text()), ("mV", "Left (mV)"))
        dialog.radio_scale["user"].setChecked(True)
        dialog.edit_min.setText("-0.8")
        dialog.edit_max.setText("0.8")
        style = dialog.settings()
        self.assertEqual((style.axes["bottom"].unit, style.scale["x"].minimum, style.scale["x"].maximum),
                         ("", -0.0008, 0.0008))                                # (left as shown: as it is)
        apply_style(w.plot, style)
        APP.processEvents()
        self.assertEqual(axis_shown_units(w.plot)["x"], "mV")
        self.assertEqual(tuple(item.getAxis("bottom").range), (-0.0008, 0.0008))
        self.assertEqual(dialog._unit_index("uV", ["nV", "µV", "mV", "V"]), 1)  # (µ typed u: the same)
        dialog.combo_axis_unit.setCurrentText("µV")                         # another one chosen: kept
        self.assertEqual(dialog.settings().axes["bottom"].unit, "µV")
        dialog.combo_axis_unit.setCurrentText("mV")                          # (chosen after: kept too)
        self.assertEqual(dialog.settings().axes["bottom"].unit, "mV")

    def test_set_as_default_leaves_the_unit_to_each_graph(self):
        from yispm.gui.curve_style import saved_default

        w = self.bias_window()
        self.addCleanup(save_default, None)                                  # (new graphs of other tests: as before)
        dialog = self.dialog(w)
        dialog.combo_axis_unit.setCurrentText("µV")
        self.assertEqual(dialog.settings().axes["bottom"].unit, "µV")
        dialog._set_default()
        self.assertTrue(all(axis.unit == "" for axis in saved_default().axes.values()))  # (each new graph its own)


class DialogBasicsTests(_Windows):
    def test_dialog_shows_and_returns_the_settings(self):
        w = self.window()
        style = CurveStyle(zero_markers={"x": True, "y": True}, text_size=12)
        style.scale["x"] = ScaleStyle(mode="user", minimum=-0.8, maximum=0.8, increment=0.4)
        dialog = CurveDrawSettingsDialog(style, curve_names(w.plot), {"x": (-1.0, 1.0), "y": (-2.0, 2.0)})
        tabs = dialog.findChild(QtWidgets.QTabWidget)
        self.assertEqual([tabs.tabText(k) for k in range(tabs.count())],
                         ["Colour && general settings", "Curves", "Scale && axis settings", "Grid, legend && label",
                          "Texts && arrows", "Fonts, size && saved settings"])
        self.assertEqual(dialog.settings(), style)
        self.assertEqual(dialog.combo_line.count(), 2)
        self.assertEqual(dialog.edit_min.text(), "-0.8")
        self.assertTrue(dialog.edit_min.isEnabled())
        dialog.radio_mode["bars"].setChecked(True)
        dialog.combo_line.setCurrentIndex(1)
        dialog.spin_width.setValue(4.0)
        dialog.list_sides.setCurrentRow(1)                 # Left axis: the y scale
        self.assertEqual(dialog.label_min.text(), "Bottom")
        self.assertEqual(dialog.edit_min.text(), "-2")     # current range shown for a new user scale
        self.assertFalse(dialog.edit_min.isEnabled())       # (only for "User")
        dialog.radio_type["log"].setChecked(True)
        dialog.radio_angle[270].setChecked(True)
        self.assertTrue(dialog.chk_zero.isChecked())       # zero marker of the y axis
        dialog.chk_zero.setChecked(False)
        dialog.list_sides.setCurrentRow(0)                 # back to Bottom: Left was stored
        self.assertTrue(dialog.chk_zero.isChecked())       # the x axis keeps its own marker
        result = dialog.settings()
        self.assertEqual(result.zero_markers, {"x": True, "y": False})
        self.assertEqual(result.mode, "bars")
        self.assertEqual(result.lines[1].width, 4.0)
        self.assertTrue(result.scale["y"].log)
        self.assertEqual(result.axes["left"].angle, 270)
        self.assertEqual(result.scale["x"].minimum, -0.8)
        dialog.btn_default.click()
        self.assertEqual(dialog.settings(), CurveStyle())
        dialog.swatches["background"].set_colour((1, 1, 1))
        dialog._colour_preset("print")
        self.assertEqual(dialog.settings().background, (255, 255, 255))
        dialog.deleteLater()

    def test_unit_written_for_a_unit_that_is_not_si(self):
        """Normalised curves (a.u.): the Unit box (greyed: a.u. has no prefixes) gives the unit written after the
        title — the window's (Automatic), none, or one typed; the title renamed keeps it; X (V): its prefixes."""
        bias = np.linspace(-0.3, 0.3, 61)
        plot = self.window(SpectrumData(
            name="n", source_path=Path("n"), source_format="test", x=Axis(name="Bias", unit="V", values=bias),
            channels=[Channel(name="Lock-in X (normalised)", unit="a.u.", data=bias ** 2)])).plot
        left = plot.getPlotItem().getAxis("left")
        self.assertEqual(left.labelText, "Lock-in X (normalised) (a. u.)")
        dialog = CurveDrawSettingsDialog(default_style(plot), curve_names(plot), view_ranges(plot),
                                         units=axis_units(plot), titles=axis_titles(plot),
                                         shown_units=axis_shown_units(plot))
        combo = dialog.combo_axis_unit
        dialog.show_axis("left")
        self.assertTrue(combo.isEnabled() and combo.isEditable())
        self.assertEqual([combo.itemText(k) for k in range(combo.count())], ["Automatic (a. u.)", "No unit"])
        self.assertEqual(dialog.label_min.text(), "Bottom (a. u.)")
        self.assertEqual(dialog.settings(), default_style(plot))                    # untouched: nothing changed
        dialog.edit_title.setText("dI/dV")
        apply_style(plot, dialog.settings())
        self.assertEqual(left.labelText, "dI/dV (a. u.)")                           # renamed: its unit kept
        combo.setEditText("arb. units")
        self.assertEqual(dialog.label_min.text(), "Bottom (arb. units)")
        apply_style(plot, dialog.settings())
        self.assertEqual(left.labelText, "dI/dV (arb. units)")
        combo.setCurrentIndex(1)                                                    # No unit
        apply_style(plot, dialog.settings())
        self.assertEqual(left.labelText, "dI/dV")
        self.assertEqual(plot.curve_style.axes["left"].unit_text, "")
        dialog.show_axis("bottom")                                                  # V: its prefixes, as before
        self.assertFalse(combo.isEditable())
        self.assertIn("mV", [combo.itemText(k) for k in range(combo.count())])
        dialog.show_axis("left")
        self.assertEqual(combo.currentText(), "No unit")                            # (kept)
        combo.setEditText("counts")
        dialog.edit_title.setText(dialog.titles["left"])                           # the window's own title
        apply_style(plot, dialog.settings())
        self.assertEqual(left.labelText, "Lock-in X (normalised) (counts)")
        combo.setCurrentIndex(0)                                                    # Automatic: the window's again
        apply_style(plot, dialog.settings())
        self.assertEqual(left.labelText, "Lock-in X (normalised) (a. u.)")
        dialog.deleteLater()

    def test_every_change_shown_at_once_without_apply(self):
        """No Apply: each change is on the graph a moment later (one redraw after a run of changes); Cancel puts the
        look before back — the grid turned on with the graph's button too —; OK right after a change keeps it."""
        main = main_module.MainWindow()
        main.resize(1100, 700)
        main.show()
        APP.processEvents()

        def wait_until(done) -> bool:
            for _ in range(100):
                if done():
                    return True
                APP.processEvents()
                QtCore.QThread.msleep(10)
            return done()

        try:
            window = main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / "a.dat"))[0])
            APP.processEvents()
            plot = window.widget().plot
            plot.showGrid(x=True, y=True)                                     # the graph's grid button
            main.mdi.setActiveSubWindow(window)
            seen = {}
            original = main_module.CurveDrawSettingsDialog.exec

            def change_then(answer):
                def run(dialog):
                    texts = [b.text() for b in dialog.findChildren(QtWidgets.QPushButton)]
                    seen["buttons"] = [t for t in ("OK", "Cancel", "Apply", "OK to all", "Default") if t in texts]
                    calls = []
                    real = dialog._apply
                    dialog._apply = lambda style: (calls.append(style), real(style))
                    for size in (11, 12, 13, 14):                              # a spin box held down: one redraw
                        dialog.spin_text.setValue(size)
                    dialog.chk_bold_titles.setChecked(True)
                    seen["live"] = wait_until(lambda: getattr(getattr(plot, "curve_style", None), "bold_titles", False))
                    seen["text_size"] = plot.curve_style.text_size
                    seen["redraws"] = len(calls)
                    dialog.edit_label.setText("(a)")                           # typed, then OK / Cancel at once
                    rejected = answer == QtWidgets.QDialog.DialogCode.Rejected
                    (dialog.btn_cancel if rejected else dialog.btn_ok).click()
                    return answer
                return run

            main_module.CurveDrawSettingsDialog.exec = change_then(QtWidgets.QDialog.DialogCode.Rejected)
            try:
                main.curve_drawing_dialog()
            finally:
                main_module.CurveDrawSettingsDialog.exec = original
            self.assertEqual(seen["buttons"], ["OK", "Cancel", "OK to all", "Default"])
            self.assertTrue(seen["live"])
            self.assertEqual((seen["text_size"], seen["redraws"]), (14, 1))
            self.assertIsNone(plot.curve_style)                               # Cancel: the look before
            self.assertTrue(plot.getPlotItem().ctrl.xGridCheck.isChecked())   # (its grid as it was)
            for _ in range(30):                                               # (nothing shown after Cancel)
                APP.processEvents()
                QtCore.QThread.msleep(10)
            self.assertIsNone(plot.curve_style)
            main_module.CurveDrawSettingsDialog.exec = change_then(QtWidgets.QDialog.DialogCode.Accepted)
            try:
                main.curve_drawing_dialog()
            finally:
                main_module.CurveDrawSettingsDialog.exec = original
            self.assertEqual((plot.curve_style.text_size, plot.curve_style.label.text), (14, "(a)"))
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()

    def test_double_click_on_the_legend_edits_that_name(self):
        """A double click on an entry of the legend of a graph — the mouse's events, as the user's: pyqtgraph's legend
        keeps double clicks for itself, so the scene's click signal never had it —: Curve drawn settings at the
        legend, that curve's name edited in place; typed and OK: the graph's legend writes it.  On the entry's line:
        the curve stays shown (its first click hid it)."""
        from PySide6.QtTest import QTest

        def send(plot, kind, scene, button) -> None:
            point = plot.mapFromScene(scene)
            QtWidgets.QApplication.sendEvent(plot.viewport(), QtGui.QMouseEvent(
                kind, QtCore.QPointF(point), plot.viewport().mapToGlobal(point).toPointF(),
                button if kind != QtCore.QEvent.Type.MouseMove else QtCore.Qt.MouseButton.NoButton,
                button if kind != QtCore.QEvent.Type.MouseButtonRelease else QtCore.Qt.MouseButton.NoButton,
                QtCore.Qt.KeyboardModifier.NoModifier))
            QtCore.QThread.msleep(30)
            APP.processEvents()

        def double_click(plot, scene) -> None:
            left = QtCore.Qt.MouseButton.LeftButton
            send(plot, QtCore.QEvent.Type.MouseMove, scene, left)
            for kind in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonRelease,
                         QtCore.QEvent.Type.MouseButtonDblClick, QtCore.QEvent.Type.MouseButtonRelease):
                send(plot, kind, scene, left)

        main = main_module.MainWindow()
        main.resize(1100, 700)
        main.show()
        APP.processEvents()

        def wait_until(done) -> bool:
            for _ in range(100):
                if done():
                    return True
                APP.processEvents()
                QtCore.QThread.msleep(10)
            return done()

        try:
            window = main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / "a.dat"))[0])
            APP.processEvents()
            plot = window.widget().plot
            apply_style(plot, CurveStyle(legend=LegendStyle(show=True)))
            APP.processEvents()
            item = plot.getPlotItem()
            sample, label = item.legend.items[-1]
            curve = next(k for k, data_item in enumerate(item.listDataItems()) if data_item is sample.item)
            seen = {}
            original = main_module.CurveDrawSettingsDialog.exec

            def run(dialog):
                dialog.show()
                seen["editing"] = wait_until(lambda: dialog.legend_names.edit is not None)
                seen["tab"] = dialog._tabs.currentWidget() is dialog._grid_page
                seen["curve"] = dialog.legend_names._curve
                seen["shown"] = sample.item.isVisible()
                if seen["editing"]:
                    dialog.legend_names.edit.setText("V<sub>g</sub> = 40 V")
                    QTest.keyClick(dialog.legend_names.edit, QtCore.Qt.Key.Key_Return)
                dialog.btn_ok.click()
                return QtWidgets.QDialog.DialogCode.Accepted

            main_module.CurveDrawSettingsDialog.exec = run
            try:
                double_click(plot, label.sceneBoundingRect().center())        # on its name
                self.assertTrue(wait_until(lambda: "editing" in seen))
                self.assertEqual((seen["editing"], seen["tab"], seen["curve"]), (True, True, curve))
                self.assertEqual(plot.curve_style.lines[curve].name, "V<sub>g</sub> = 40 V")
                self.assertEqual(label.item.toPlainText(), "Vg = 40 V")
                seen.clear()
                double_click(plot, sample.sceneBoundingRect().center())       # on its line
                self.assertTrue(wait_until(lambda: "editing" in seen))
                self.assertTrue(seen["shown"])                                # (not hidden by the first click)
                self.assertTrue(sample.item.isVisible())
            finally:
                main_module.CurveDrawSettingsDialog.exec = original
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()

    def test_delete_key_in_the_main_window(self):
        """In the program: a text clicked on a curve window's graph, then the Delete key (the main window's key too,
        for profiles and localizations): the text goes.  The main window's Delete (:meth:`delete_on_map`) also takes
        the text or arrow chosen; with none chosen, nothing."""
        from PySide6.QtTest import QTest

        main = main_module.MainWindow()
        main.resize(1100, 700)
        main.show()
        APP.processEvents()
        try:
            window = main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / "a.dat"))[0])
            APP.processEvents()
            plot = window.widget().plot
            (_x0, _x1), (y0, y1) = plot.getPlotItem().vb.viewRange()
            y = y0 + 0.7 * (y1 - y0)                                                    # (in the plot box)
            apply_style(plot, CurveStyle(annotations=[Annotation("text", text="tip", x=-0.5, y=y, size=14),
                                                      Annotation("arrow", x=0.0, y=y, x2=0.5, y2=y)]))
            APP.processEvents()
            main.activateWindow()                                                       # (the user's program)
            QTest.qWaitForWindowActive(main, 2000)
            text, arrow = plot._annotations
            point = QtCore.QPointF(plot.mapFromScene(text.mapToScene(text.boundingRect().center())))
            left = QtCore.Qt.MouseButton.LeftButton
            for kind, held in ((QtCore.QEvent.Type.MouseButtonPress, left),
                               (QtCore.QEvent.Type.MouseButtonRelease, QtCore.Qt.MouseButton.NoButton)):
                QtWidgets.QApplication.sendEvent(plot.viewport(), QtGui.QMouseEvent(
                    kind, point, plot.viewport().mapToGlobal(point.toPoint()).toPointF(), left, held,
                    QtCore.Qt.KeyboardModifier.NoModifier))
                QtCore.QThread.msleep(30)
                APP.processEvents()
            self.assertTrue(text.is_chosen() and text._frame.isVisible())
            QTest.keyClick(APP.focusWidget() or plot, QtCore.Qt.Key.Key_Delete)
            APP.processEvents()
            self.assertEqual([a.kind for a in plot.curve_style.annotations], ["arrow"])
            self.assertFalse(main.delete_on_map())                                     # none chosen: nothing
            plot._annotations[0].choose()
            self.assertTrue(main.delete_on_map())
            self.assertEqual((plot.curve_style.annotations, plot._annotations), ([], []))
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()

    def test_main_window_button_and_ok_to_all(self):
        main = main_module.MainWindow()
        main.resize(1100, 700)
        main.show()
        APP.processEvents()
        try:
            for name in ("a.dat", "b.dat"):
                main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / name))[0])
            APP.processEvents()
            button = main.curve_drawing_button                                 # (its list: copy, paste)
            self.assertIs(button.defaultAction(), main.act_curve_drawing)
            self.assertIn(button, [main.curve_toolbar.widgetForAction(a) for a in main.curve_toolbar.actions()])
            self.assertEqual(button.menu().actions()[1:], [main.act_copy_curve_style, main.act_paste_curve_style])
            self.assertFalse(main.act_curve_drawing.icon().isNull())
            self.assertTrue(main.act_curve_drawing.isEnabled())

            def ok_to_all(dialog):  # instead of the user
                dialog.radio_mode["circles"].setChecked(True)
                dialog.to_all = True
                return QtWidgets.QDialog.DialogCode.Accepted

            original = main_module.CurveDrawSettingsDialog.exec
            main_module.CurveDrawSettingsDialog.exec = ok_to_all
            try:
                main.curve_drawing_dialog()
            finally:
                main_module.CurveDrawSettingsDialog.exec = original
            for window in main.spectrum_windows():
                self.assertEqual(window.plot.curve_style.mode, "circles")
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()

    def test_copy_and_paste_drawn_settings(self):
        """Copy Drawn Settings on a graph, Paste Drawn Settings on another: the whole look — colours, fonts, titles,
        legend names and order, texts — given to it, its curves its own."""
        main = main_module.MainWindow()
        main.resize(1100, 700)
        main.show()
        APP.processEvents()
        try:
            first = main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / "a.dat"))[0])
            second = main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / "b.dat"))[0])
            APP.processEvents()
            self.assertFalse(main.act_paste_curve_style.isEnabled())           # nothing copied yet
            style = CurveStyle(text_size=13, bold_titles=True, font="Arial")
            style.axes["left"] = AxisStyle(title="d<i>I</i>/d<i>V</i>")
            style.axes["bottom"] = AxisStyle(title="Bias voltage")
            style.lines = {0: LineStyle(colour=(200, 0, 0), name="Vg = 0")}
            style.legend = LegendStyle(show=True, order=[0])
            style.annotations = [Annotation(kind="text", text="(a)", x=0.0, y=0.0)]
            apply_style(first.widget().plot, style)
            first.widget().plot.showGrid(x=True, y=True)                     # (the grid button: copied too)
            main.mdi.setActiveSubWindow(first)
            APP.processEvents()
            copied = main.copy_curve_style().style
            self.assertEqual((copied.text_size, copied.axes["left"].title, copied.grid_lines.x),
                             (13, "d<i>I</i>/d<i>V</i>", True))
            main.mdi.setActiveSubWindow(second)
            APP.processEvents()
            self.assertTrue(main.act_paste_curve_style.isEnabled())
            before = [d.getData()[1].copy() for d in second.widget().plot.getPlotItem().listDataItems()]
            self.assertTrue(main.paste_curve_style())
            plot = second.widget().plot
            pasted = plot.curve_style
            self.assertEqual((pasted.text_size, pasted.bold_titles, pasted.font), (13, True, "Arial"))
            self.assertEqual(plot.getPlotItem().getAxis("bottom").labelText, "Bias voltage")
            self.assertEqual(pasted.lines[0].name, "Vg = 0")
            self.assertEqual([a.text for a in pasted.annotations], ["(a)"])
            self.assertTrue(plot.getPlotItem().ctrl.xGridCheck.isChecked())
            after = [d.getData()[1] for d in plot.getPlotItem().listDataItems()]
            for old, new in zip(before, after):                              # its own curves
                np.testing.assert_array_equal(old, new)
            pasted.text_size = 20                                            # (a copy: the one copied unchanged)
            self.assertEqual(main._copied_curve_style.style.text_size, 13)
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()

    def test_paste_on_curves_of_another_unit(self):
        """The user's case: dI/dV in S (Y range 0 … 6 nS typed, Y offsets in nS) pasted on the same curves normalised
        (a.u., about -1 … 0): the Y range, its unit and the Y offsets stay the graph's own (it showed the copied
        0 … 6e-09: the curves outside), the X ones (V on both) are pasted; the title keeps its unit (a.u.); a text
        keeps its place in the graph along Y."""
        bias = np.linspace(-0.3, 0.3, 61)

        def curves(unit: str, values: np.ndarray) -> SpectrumData:
            return SpectrumData(name=unit, source_path=Path(unit), source_format="test",
                                x=Axis(name="Bias", unit="V", values=bias),
                                channels=[Channel(name=f"Lock-in X {k}", unit=unit, data=values + k) for k in range(3)])

        main = main_module.MainWindow()
        main.resize(1100, 700)
        main.show()
        APP.processEvents()
        try:
            first = main.add_data_window(curves("S", (2 + 10 * bias ** 2) * 1e-9))
            second = main.add_data_window(curves("a.u.", -1 + 10 * bias ** 2))
            APP.processEvents()
            style = CurveStyle()
            style.axes["left"] = AxisStyle(title="dI/dV", unit="nS")
            style.scale["x"] = ScaleStyle(mode="user", minimum=-0.3, maximum=0.3, increment=0.15)
            style.scale["y"] = ScaleStyle(mode="user", minimum=0.0, maximum=6e-9, increment=2e-9)
            style.lines = {k: LineStyle(colour=(255, 0, 0), y_offset=1e-9, x_offset=0.01) for k in range(3)}
            style.annotations = [Annotation(kind="text", text="(b)", x=-0.25, y=5.4e-9)]  # 90 % up
            apply_style(first.widget().plot, style)
            main.mdi.setActiveSubWindow(first)
            APP.processEvents()
            main.copy_curve_style()
            main.mdi.setActiveSubWindow(second)
            APP.processEvents()
            plot = second.widget().plot
            self.assertTrue(main.paste_curve_style())
            APP.processEvents()
            pasted = plot.curve_style
            self.assertEqual(pasted.scale["y"], CurveStyle().scale["y"])       # its own (automatic)
            self.assertEqual(pasted.scale["x"], style.scale["x"])               # V on both: pasted
            self.assertEqual(pasted.axes["left"].unit, "")
            self.assertEqual([(line.x_offset, line.y_offset) for line in pasted.lines.values()], [(0.01, 0.0)] * 3)
            self.assertEqual(pasted.lines[0].colour, (255, 0, 0))
            (_x0, _x1), (y0, y1) = plot.getPlotItem().vb.viewRange()
            self.assertLessEqual(y0, -1.0)                                      # the curve shown, -1 … -0.1
            self.assertGreaterEqual(y1, -0.1)
            self.assertLess(y1, 1.0)
            self.assertEqual(plot.getPlotItem().getAxis("left").labelText, "dI/dV (a. u.)")
            text = pasted.annotations[0]
            self.assertAlmostEqual(text.x, -0.25)
            self.assertAlmostEqual(text.y, y0 + 0.9 * (y1 - y0))               # 90 % up in this graph too
            self.assertIn("Y: another unit", main.statusBar().currentMessage())
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()


class CurvePlotTypeTests(_Windows):
    """Each curve's own plot type (bars, horizontal bars, a rug), its values written, the width of the bars, an axis
    numbered without sign — what a data book's histograms are drawn with."""

    def test_saved_and_read_again(self):
        style = CurveStyle(bar_width=1.0, lines={0: LineStyle(mode="hbars", labels=True), 1: LineStyle(mode="rug")})
        style.axes["bottom"].unsigned = True
        self.assertEqual(CurveStyle.from_dict(style.to_dict()), style)
        self.assertEqual(CurveStyle.from_dict({"bar_width": 7}).bar_width, 1.0)       # (a fraction: at most 1)
        old = CurveStyle.from_dict({"lines": {"0": {"colour": [1, 2, 3]}}})            # (saved by an earlier version)
        self.assertEqual((old.lines[0].mode, old.lines[0].labels, old.bar_width), ("", False, 0.8))
        self.assertEqual(CurveStyle(mode="circles").mode_of(LineStyle()), "circles")   # (as the graph)
        self.assertEqual(CurveStyle(mode="circles").mode_of(LineStyle(mode="bars")), "bars")

    def test_bars_rug_and_values_of_one_curve_each(self):
        w = self.window()                                                     # 5 points, V = -1 ... 1 (0.5 apart)
        plot = w.plot
        apply_style(plot, CurveStyle(bar_width=1.0, lines={0: LineStyle(mode="bars", labels=True),
                                                           1: LineStyle(mode="rug")}))
        APP.processEvents()
        first, second = plot.getPlotItem().listDataItems()
        (bars,) = plot._style_bars
        self.assertIsInstance(bars, pg.BarGraphItem)
        self.assertAlmostEqual(bars.opts["width"], 0.5)                      # touching: the spacing of the points
        self.assertIsNotNone(bars.opts["pen"])                               # (touching bars: an edge apart)
        labels = [e for e in plot._style_extras if isinstance(e, pg.TextItem)]
        _x, y = first.getData()
        self.assertEqual(sorted(t.toPlainText() for t in labels), sorted(f"{v:.4g}" for v in y))
        self.assertEqual(first.opts["symbol"], "s")                          # its legend's sample: a square...
        self.assertFalse(first.scatter.isVisible() or first.curve.isVisible())  # ...its own line and symbols hidden
        low, high = curves_extent(plot.getPlotItem(), 0)
        self.assertAlmostEqual(low, -1.25)                                   # the bars whole: half a bar beyond
        self.assertAlmostEqual(high, 1.25)
        self.assertIs(second.opts["symbol"], RUG_SYMBOL)                    # a tick up from each point
        self.assertEqual(pg.mkPen(second.opts["pen"]).style(), QtCore.Qt.PenStyle.NoPen)  # (no line)
        first.setVisible(False)                                              # (a click on its legend)
        self.assertFalse(bars.isVisible() or any(t.isVisible() for t in labels))
        first.setVisible(True)
        apply_style(plot, CurveStyle())                                      # back to lines: nothing left over
        self.assertEqual(plot._style_bars, [])
        self.assertTrue(first.curve.isVisible())
        self.assertNotEqual(second.opts["symbol"], RUG_SYMBOL)

    def test_horizontal_bars_and_numbers_without_sign(self):
        w = self.window()
        plot = w.plot
        style = CurveStyle(lines={0: LineStyle(mode="hbars")})
        style.axes["bottom"].unsigned = True
        apply_style(plot, style)
        (bars,) = plot._style_bars
        x, y = plot.getPlotItem().listDataItems()[0].getData()
        rect = bars.boundingRect()                                           # along X from 0 to each value
        self.assertLessEqual(rect.left(), min(x.min(), 0.0) + 1e-12)
        self.assertGreaterEqual(rect.right(), max(x.max(), 0.0) - 1e-12)
        axis = plot.getPlotItem().getAxis("bottom")
        self.assertEqual(axis.tickStrings([-2.0, 0.0, 2.0], 1.0, 2.0), ["2", "0", "2"])
        apply_style(plot, CurveStyle())
        self.assertIn("-2", axis.tickStrings([-2.0, 0.0, 2.0], 1.0, 2.0)[0])

    def test_second_axis_numbered_in_the_unit_of_its_curves(self):
        x = np.linspace(-1.0, 1.0, 5)
        dataset = SpectrumData(name="three", source_path=Path("three.dat"), source_format="test",
                               x=Axis(name="Bias", unit="V", values=x),
                               channels=[Channel(name=n, unit="S", data=x * k * 1e-9) for k, n in
                                         enumerate(("A", "B", "C"), start=1)])
        w = self.window(dataset)
        w.apply_view_state({"shown": [True, True, True]})
        apply_style(w.plot, CurveStyle(lines={1: LineStyle(axis="right"), 2: LineStyle(axis="right")}))
        right = w.plot.getPlotItem().getAxis("right")
        self.assertEqual((right.labelText, right.labelUnits), ("Second axis", "S"))   # (nS: not raw numbers)

    def test_dialog_sets_each_curves_plot_type(self):
        w = self.window()
        dialog = CurveDrawSettingsDialog(CurveStyle(), curve_names(w.plot), {"x": (-1.0, 1.0), "y": (-2.0, 2.0)})
        self.assertEqual(dialog.combo_curve_mode.itemData(0), "")            # As the graph
        dialog.combo_line.setCurrentIndex(1)
        dialog.combo_curve_mode.setCurrentIndex(dialog.combo_curve_mode.findData("rug"))
        dialog.chk_labels.setChecked(True)
        dialog.spin_bar_width.setValue(100)
        dialog.list_sides.setCurrentRow(0)                                    # Bottom
        dialog.chk_unsigned.setChecked(True)
        dialog.list_sides.setCurrentRow(1)
        result = dialog.settings()
        self.assertEqual((result.lines[1].mode, result.lines[1].labels), ("rug", True))
        self.assertNotIn(0, result.lines)
        self.assertEqual(result.bar_width, 1.0)
        self.assertTrue(result.axes["bottom"].unsigned)
        self.assertFalse(result.axes["left"].unsigned)
        dialog.set_style(result)
        dialog.combo_line.setCurrentIndex(1)
        self.assertEqual(dialog.combo_curve_mode.currentData(), "rug")
        dialog.deleteLater()


if __name__ == "__main__":
    unittest.main()
