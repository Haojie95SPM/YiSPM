# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the Create window of any plot (user's wish): the curves of a graph as plotted and a map as shown, in a
window of their own (:func:`~yispm.gui.data_windows.graph_curves_dataset`, :func:`~.plot_map_dataset`), and the
buttons, shown with the mouse over the plot only — also on a graph whose "A" button is hidden (a tool window's)."""

from __future__ import annotations

import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
import pyqtgraph as pg  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import ImageData, SpectrumData  # noqa: E402
from yispm.gui import clipboard  # noqa: E402
from yispm.gui.data_windows import (FREE_ASPECT_INFO, ROBUST_INFO, ImagePlot, ImageWindow,  # noqa: E402
                                    add_create_window_button, add_map_create_window_button, graph_curves_dataset,
                                    locked_proportions, open_graph_curves, open_plot_map, plot_map_dataset,
                                    set_axis_label)


def graph() -> pg.PlotWidget:
    plot = pg.PlotWidget()
    x = np.linspace(-1.0, 1.0, 11)
    plot.plot(x, x ** 2, name="data")
    plot.plot(x, 0.9 * x ** 2, name="fit")
    plot.plot(x, -x)                                     # (no name: the graph's signal)
    plot.plot(x[::2], x[::2])                            # (other x values, the same signal: numbered)
    set_axis_label(plot.getAxis("bottom"), "Bias", "V")
    set_axis_label(plot.getAxis("left"), "dI/dV", "S")
    plot.setTitle("A fit")
    return plot


class HelperTests(unittest.TestCase):
    def setUp(self):
        self.widgets = []

    def tearDown(self):
        for widget in self.widgets:  # (deleted now, not later by the garbage collector: the next tests' windows)
            widget.close()
            widget.deleteLater()
        APP.processEvents()
        APP.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)

    def keep(self, widget):
        self.widgets.append(widget)
        return widget

    def test_curves_of_a_graph(self):
        plot = self.keep(graph())
        plot.plot(np.linspace(0, 1, 6), np.arange(5.0), stepMode="center")  # a histogram: bars at their centres
        dataset = graph_curves_dataset(plot, "file.dat (fit)", info={"Fit": "x²"})
        self.assertIsInstance(dataset, SpectrumData)
        self.assertEqual([c.name for c in dataset.channels], ["data", "fit", "dI/dV", "dI/dV (2)", "dI/dV (3)"])
        self.assertEqual((dataset.x.name, dataset.x.unit, dataset.channels[0].unit), ("Bias", "V", "S"))
        np.testing.assert_allclose(dataset.channels[1].data, 0.9 * dataset.x.values ** 2)
        np.testing.assert_allclose(dataset.channels[3].x, np.linspace(-1.0, 1.0, 11)[::2])  # its own x values
        np.testing.assert_allclose(dataset.channels[4].x, [0.1, 0.3, 0.5, 0.7, 0.9])
        self.assertEqual((dataset.info["Graph"], dataset.info["Fit"]), ("A fit", "x²"))
        opened = []
        self.assertIsNotNone(open_graph_curves(None, plot, "x", lambda ds, state: opened.append((ds, state))))
        self.assertEqual(opened[0][1]["shown"], [True] * 5)
        with self.assertRaises(ValueError):
            graph_curves_dataset(self.keep(pg.PlotWidget()), "empty")

    def test_map_as_an_image(self):
        frame = self.keep(ImagePlot())
        frame.robust = True
        frame.set_image(np.arange(12.0).reshape(3, 4), (1e-9, 0.0, 4e-9, 3e-9))
        frame.set_labels(("X", "m"), ("Y", "m"), ("Z", "m"))
        image, state = plot_map_dataset(frame, "topo.sxm (map)")
        self.assertIsInstance(image, ImageData)
        self.assertEqual((image.x_size, image.y_size, image.xy_unit, image.origin), (4e-9, 3e-9, "m", (1e-9, 0.0)))
        self.assertIn(ROBUST_INFO, image.info)
        self.assertTrue(locked_proportions(image))
        self.assertEqual(state["map"]["levels"], [float(v) for v in frame.colorbar.levels()])
        window = self.keep(ImageWindow(image))
        window.apply_view_state(state)
        np.testing.assert_allclose(window.processed_data(), frame.data)   # the same picture, first row on top
        q_space = self.keep(ImagePlot())
        q_space.set_image(np.ones((4, 4)), (-1.0, -1.0, 2.0, 2.0))
        q_space.set_labels(("qx", "1/nm"), ("qy", "1/nm"), ("|F|", ""))
        image, _state = plot_map_dataset(q_space, "fft")
        self.assertEqual([(a.name, a.unit) for a in image.axes], [("qx", "1/nm"), ("qy", "1/nm")])
        np.testing.assert_allclose(image.axes[0].values, [-0.75, -0.25, 0.25, 0.75])  # the pixel centres
        free = self.keep(ImagePlot())
        free.set_aspect_locked(False)
        free.set_image(np.ones((3, 5)), (0.0, 0.0, 1.0, 1.0))
        free.set_labels(("Bias", "V"), ("Gate", "V"), ("dI/dV", "S"))
        image, _state = plot_map_dataset(free, "gate")
        self.assertIn(FREE_ASPECT_INFO, image.info)                       # it fills its window, as there
        opened = []
        open_plot_map(None, free, "gate", lambda image, state: opened.append(image))
        self.assertEqual(len(opened), 1)
        with self.assertRaises(ValueError):
            plot_map_dataset(self.keep(ImagePlot()), "empty")

    def test_buttons_shown_with_the_mouse_over_the_plot_only(self):
        """Also on a graph whose "A" button is hidden (a tool window's), never in copies."""
        plot = self.keep(graph())
        plot.getPlotItem().hideButtons()
        clicked = []
        button = add_create_window_button(plot, lambda: clicked.append(True))
        item = plot.getPlotItem()
        self.assertFalse(button.isVisible())
        item.mouseHovering = True
        item.updateButtons()
        self.assertTrue(button.isVisible())
        with clipboard.export_look(plot):
            self.assertFalse(button.isVisible())                          # not in copies
        item.mouseHovering = False
        item.updateButtons()
        self.assertFalse(button.isVisible())
        button.clicked.emit(button)
        self.assertEqual(clicked, [True])
        image = self.keep(ImagePlot())
        image.set_image(np.ones((3, 3)), (0.0, 0.0, 1.0, 1.0))
        map_button = add_map_create_window_button(image, lambda: None, "the map")
        image.plot.hideButtons()
        image.plot.mouseHovering = True
        image.plot.updateButtons()
        self.assertTrue(map_button.isVisible())


if __name__ == "__main__":
    unittest.main()
