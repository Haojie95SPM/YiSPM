# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the graphs' and maps' colours (View ▸ Theme ▸ Graph Colours, :mod:`yispm.gui.graph_colours`): dark with
the dark theme where the program colours them (Auto), the colours chosen kept, the program's black marks following,
copies in the light colours, the settings and their window.  (The test platform has no dark scheme: the theme's
change is :func:`graph_colours.refresh` with ``dark``, as :class:`.theme.ThemeAdapter` calls it.)"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
import pyqtgraph as pg  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Axis, Channel, ImageData, SpectrumData  # noqa: E402
from yispm.gui import clipboard, graph_colours  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.curve_style import CurveStyle, apply_style, shown_colour  # noqa: E402
from yispm.gui.data_windows import ImagePlot, style_plot  # noqa: E402
from yispm.gui.graph_colours import DARK, LIGHT, GraphColours, GraphColoursDialog, Settings  # noqa: E402
from yispm.gui.image_style import LIGHT_ON_DARK, ImageDrawStyle  # noqa: E402

NM = 1e-9


def rgb(colour) -> tuple[int, int, int]:
    return pg.mkColor(colour).getRgb()[:3]


def dispose(widget) -> None:
    """A window of a test gone at once (deleteLater alone waits for an event loop: it stayed open for the next
    tests)."""
    widget.hide()
    widget.deleteLater()
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


def spectrum(name: str = "spec") -> SpectrumData:
    bias = np.linspace(-1, 1, 21)
    return SpectrumData(name=name, source_path=Path(name), source_format="test",
                        x=Axis(name="Bias", unit="V", values=bias),
                        channels=[Channel(name="Current", unit="A", data=bias * 1e-9, direction="forward"),
                                  Channel(name="Current", unit="A", data=bias * 2e-9, direction="backward")])


def image(name: str = "scan") -> ImageData:
    z = np.add.outer(np.arange(20.0), np.arange(30.0)) * 1e-11
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=30 * NM, y_size=20 * NM,
                     channels=[Channel(name="Z", unit="m", data=z)])


class GraphColoursTests(unittest.TestCase):
    def setUp(self):
        graph_colours.set_settings(Settings())
        graph_colours.refresh(False)

    def tearDown(self):
        graph_colours.set_settings(Settings())
        graph_colours.refresh(False)                                         # (the light theme again)

    def graph(self) -> pg.PlotWidget:
        plot = pg.PlotWidget(background="w")
        style_plot(plot)
        plot.plot([0, 1, 2], [1, 0, 1], pen=pg.mkPen((200, 0, 0)), name="data")
        plot.getPlotItem().addLegend()
        plot.setTitle("A graph")
        plot.setLabel("bottom", "Bias", units="V")
        plot.resize(300, 200)
        plot.show()
        APP.processEvents()
        self.addCleanup(dispose, plot)
        return plot

    def test_the_colours_in_use(self):
        self.assertEqual(graph_colours.current(), LIGHT)                     # as always
        graph_colours.refresh(True)                                          # the dark theme
        self.assertEqual(graph_colours.current(), DARK)
        self.assertEqual(graph_colours.for_copies(), LIGHT)                  # copies: light at first
        graph_colours.set_settings(Settings(follow_theme=False))             # graphs light with every theme
        self.assertEqual(graph_colours.current(), LIGHT)
        graph_colours.set_settings(Settings(light_copies=False))             # copies as shown
        self.assertEqual(graph_colours.for_copies(), DARK)

    def test_a_graph_follows_the_theme(self):
        plot = self.graph()
        axis, item = plot.getPlotItem().getAxis("bottom"), plot.getPlotItem()
        self.assertIn(plot, graph_colours._views)                            # taken in as it was shown
        self.assertEqual(rgb(plot.backgroundBrush().color()), (255, 255, 255))
        self.assertEqual(rgb(axis.pen().color()), (0, 0, 0))
        graph_colours.refresh(True)
        self.assertEqual(rgb(plot.backgroundBrush().color()), DARK.background)
        self.assertEqual(rgb(axis.pen().color()), DARK.lines)                # lines and ticks
        self.assertEqual(rgb(axis.textPen().color()), DARK.numbers)          # numbers
        self.assertEqual(rgb(axis.labelStyle["color"]), DARK.titles)         # its title
        self.assertEqual(rgb(item.titleLabel.opts["color"]), DARK.titles)    # the graph's title
        self.assertEqual(rgb(item.legend.opts["labelTextColor"]), DARK.titles)  # the legend's names
        curve = item.listDataItems()[0]
        self.assertEqual(rgb(curve.opts["pen"].color()), (200, 0, 0))        # the data: their own colours
        graph_colours.refresh(False)                                         # back
        self.assertEqual(rgb(plot.backgroundBrush().color()), (255, 255, 255))
        self.assertEqual(rgb(axis.pen().color()), (0, 0, 0))
        self.assertEqual(rgb(axis.labelStyle["color"]), (0, 0, 0))

    def test_colours_given_on_purpose_stay(self):
        plot = self.graph()
        axis = plot.getPlotItem().getAxis("left")
        axis.setPen(pg.mkPen((0, 120, 0)))                                   # (e.g. an axis in a curve's colour)
        plot.setTitle("Purple", color=(130, 0, 170))
        graph_colours.refresh(True)
        self.assertEqual(rgb(axis.pen().color()), (0, 120, 0))
        self.assertEqual(rgb(plot.getPlotItem().titleLabel.opts["color"]), (130, 0, 170))

    def test_the_programs_black_marks(self):
        plot = self.graph()
        mean = graph_colours.ink(plot.plot([0, 1], [0, 1], pen=pg.mkPen((0, 0, 0), width=2.5)), plot)
        line = graph_colours.ink(pg.InfiniteLine(0.5, angle=90, pen=pg.mkPen((0, 0, 0), style=QtCore.Qt.PenStyle.DashLine)),
                                 plot)
        plot.addItem(line)
        graph_colours.refresh(True)
        pen = mean.opts["pen"]
        self.assertEqual((rgb(pen.color()), pen.widthF()), (DARK.lines, 2.5))  # its colour only
        self.assertEqual((rgb(line.pen.color()), line.pen.style()), (DARK.lines, QtCore.Qt.PenStyle.DashLine))
        late = graph_colours.ink(plot.plot([0, 1], [1, 0], pen=pg.mkPen((0, 0, 0))), plot)  # drawn in the dark
        self.assertEqual(rgb(late.opts["pen"].color()), DARK.lines)

    def test_a_graph_with_its_own_settings(self):
        plot = self.graph()
        style = CurveStyle()
        self.assertIsNone(style.background)                                   # Auto at first
        style.frame = (200, 0, 0)                                              # chosen
        apply_style(plot, style, resize=False)
        axis = plot.getPlotItem().getAxis("bottom")
        graph_colours.refresh(True)
        self.assertEqual(rgb(plot.backgroundBrush().color()), DARK.background)  # Auto: the dark colours
        self.assertEqual(rgb(axis.textPen().color()), DARK.numbers)
        self.assertEqual(rgb(axis.pen().color()), (200, 0, 0))                # its own: kept
        self.assertEqual(shown_colour(plot, plot.curve_style, "titles"), DARK.titles)
        style.background = (255, 255, 255)                                    # white chosen: white also when dark
        apply_style(plot, style, resize=False)
        self.assertEqual(rgb(plot.backgroundBrush().color()), (255, 255, 255))
        style.default_colours()                                               # Default colours: Auto again
        self.assertEqual((style.background, style.frame, style.titles, style.grid, style.scales), (None,) * 5)

    def test_settings_saved_before_auto(self):
        """Settings saved before Auto (black on white, the program's colours then) are read as Auto; those with
        colours of their own keep them; new ones keep Auto and what was chosen."""
        old = CurveStyle.from_dict({"background": [255, 255, 255], "frame": [0, 0, 0], "titles": [0, 0, 0],
                                    "grid": [0, 0, 0], "scales": [0, 0, 0],
                                    "annotations": [{"kind": "text", "text": "a", "colour": [0, 0, 0]}]})
        self.assertEqual((old.background, old.frame, old.scales), (None, None, None))
        self.assertIsNone(old.annotations[0].colour)
        own = CurveStyle.from_dict({"background": [10, 10, 10], "frame": [0, 0, 0], "titles": [0, 0, 0],
                                    "grid": [0, 0, 0], "scales": [0, 0, 0]})
        self.assertEqual((own.background, own.frame), ((10, 10, 10), (0, 0, 0)))
        printed = CurveStyle()
        printed.print_colours()                                               # chosen black on white: kept
        again = CurveStyle.from_dict(printed.to_dict())
        self.assertEqual((again.background, again.frame), ((255, 255, 255), (0, 0, 0)))
        self.assertEqual(CurveStyle.from_dict(CurveStyle().to_dict()).background, None)

    def test_a_map_follows_the_theme(self):
        plot = ImagePlot()
        plot.set_labels(("X", "m"), ("Y", "m"), ("Z", "m"))
        plot.set_image(image().channels[0].data, (0.0, 0.0, 30 * NM, 20 * NM))
        plot.resize(400, 300)
        plot.show()
        APP.processEvents()
        self.addCleanup(dispose, plot)
        axis, bar = plot.plot.getAxis("bottom"), plot.colorbar.axis
        graph_colours.refresh(True)
        self.assertEqual(rgb(plot.backgroundBrush().color()), DARK.background)
        self.assertEqual((rgb(axis.pen().color()), rgb(axis.textPen().color())), (DARK.lines, DARK.numbers))
        self.assertEqual(rgb(axis.labelStyle["color"]), DARK.titles)
        self.assertEqual(rgb(bar.textPen().color()), DARK.numbers)           # the colour bar's too
        plot.set_draw_style(ImageDrawStyle(background=(250, 250, 250), number_colour=(0, 0, 200)))
        self.assertEqual(rgb(plot.backgroundBrush().color()), (250, 250, 250))  # its own background: kept
        self.assertEqual(rgb(axis.pen().color()), (0, 0, 0))                 # Auto on it: contrasting (black)
        self.assertEqual(rgb(axis.textPen().color()), (0, 0, 200))           # its own: kept
        plot.set_draw_style(ImageDrawStyle(background=(20, 20, 20)))
        self.assertEqual(rgb(axis.pen().color()), LIGHT_ON_DARK)
        graph_colours.refresh(False)
        plot.set_draw_style(ImageDrawStyle())
        self.assertEqual(rgb(plot.backgroundBrush().color()), (255, 255, 255))
        self.assertEqual(rgb(axis.pen().color()), (0, 0, 0))

    def test_copies_in_the_light_colours(self):
        plot = self.graph()
        graph_colours.refresh(True)
        picture = clipboard.render_view(plot, 1.0)
        self.assertEqual(rgb(picture.pixelColor(2, 2)), (255, 255, 255))     # copied light
        self.assertEqual(rgb(plot.backgroundBrush().color()), DARK.background)  # shown dark again
        self.assertEqual(rgb(plot.getPlotItem().getAxis("bottom").pen().color()), DARK.lines)
        graph_colours.set_settings(Settings(light_copies=False))             # copies as shown
        picture = clipboard.render_view(plot, 1.0)
        self.assertEqual(rgb(picture.pixelColor(2, 2)), DARK.background)

    def test_a_graph_made_in_the_dark(self):
        graph_colours.refresh(True)
        plot = self.graph()                                                   # (made with background="w")
        self.assertEqual(rgb(plot.backgroundBrush().color()), DARK.background)
        self.assertEqual(rgb(plot.getPlotItem().getAxis("left").pen().color()), DARK.lines)

    def test_a_graph_closed_by_pyqtgraph(self):
        """pyqtgraph's close leaves the widget without its plot: a change of theme leaves it out (it once stopped the
        theme and every main window made after it)."""
        plot = self.graph()
        other = self.graph()
        plot.close()                                                          # (plotItem None)
        graph_colours.refresh(True)                                           # no error
        self.assertNotIn(plot, graph_colours._views)
        self.assertEqual(rgb(other.backgroundBrush().color()), DARK.background)  # the others follow

    def test_settings_kept(self):
        store = QtCore.QSettings()
        self.addCleanup(store.remove, graph_colours.SETTINGS_KEY)
        chosen = Settings(dark=GraphColours(background=(1, 2, 3)), follow_theme=False, light_copies=False)
        graph_colours.save(store, chosen)
        self.assertEqual(graph_colours.load(store), chosen)
        store.setValue(graph_colours.SETTINGS_KEY, "not json")
        self.assertEqual(graph_colours.load(store), Settings())              # (unreadable: the program's)

    def test_dialog(self):
        dialog = GraphColoursDialog(Settings())
        self.addCleanup(dispose, dialog)
        seen = []
        dialog.changed.connect(seen.append)
        self.assertTrue(dialog.check_follow.isChecked() and dialog.check_copies.isChecked())
        dialog.buttons_of["dark"]["background"].set_colour((10, 20, 30))
        dialog.buttons_of["dark"]["background"].changed.emit()
        dialog.check_copies.setChecked(False)
        chosen = dialog.chosen()
        self.assertEqual((chosen.dark.background, chosen.light_copies), ((10, 20, 30), False))
        self.assertEqual(seen[-1], chosen)                                    # each change announced (live)
        dialog.set_default()
        self.assertEqual((dialog.chosen().dark, dialog.chosen().light), (DARK, LIGHT))


class MainWindowTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1200, 800)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        graph_colours.set_settings(Settings())
        graph_colours.refresh(False)
        self.main.settings.remove(graph_colours.SETTINGS_KEY)
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()

    def test_windows_follow_the_theme(self):
        main = self.main
        curves = main.add_data_window(spectrum()).widget()
        scan = main.add_data_window(image()).widget()
        curves.set_show_average(True)
        APP.processEvents()
        average = curves.plot.getPlotItem().listDataItems()[-1]
        self.assertEqual(rgb(average.opts["pen"].color()), (0, 0, 0))         # the mean: black on white
        graph_colours.refresh(True)
        self.assertEqual(rgb(curves.plot.backgroundBrush().color()), DARK.background)
        self.assertEqual(rgb(scan.plot.backgroundBrush().color()), DARK.background)
        self.assertEqual(rgb(average.opts["pen"].color()), DARK.lines)       # light on the dark graph
        curves.update_plot()                                                  # drawn again in the dark
        average = curves.plot.getPlotItem().listDataItems()[-1]
        self.assertEqual(rgb(average.opts["pen"].color()), DARK.lines)

    def test_view_theme_graph_colours(self):
        main = self.main
        action = main.act_graph_colours
        self.assertEqual(action.text(), "Graph Colours...")

        def answer(dialog):
            dialog.check_follow.setChecked(False)
            return QtWidgets.QDialog.DialogCode.Accepted
        original = GraphColoursDialog.exec
        GraphColoursDialog.exec = answer
        try:
            self.assertTrue(main.graph_colours_dialog())
        finally:
            GraphColoursDialog.exec = original
        self.assertFalse(graph_colours.settings().follow_theme)
        self.assertFalse(graph_colours.load(main.settings).follow_theme)     # kept for the next start

        def cancel(dialog):
            dialog.check_copies.setChecked(False)                            # (shown at once: changed)
            self.assertFalse(graph_colours.settings().light_copies)
            return QtWidgets.QDialog.DialogCode.Rejected
        GraphColoursDialog.exec = cancel
        try:
            self.assertFalse(main.graph_colours_dialog())
        finally:
            GraphColoursDialog.exec = original
        self.assertTrue(graph_colours.settings().light_copies)               # Cancel: as before


if __name__ == "__main__":
    unittest.main()
