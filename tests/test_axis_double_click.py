# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of a double click on an axis of a plot (its line, numbers or title): Image drawn settings for a map, Curve
drawn settings on the Scale & axis tab, at that axis, for a graph of curves; on a curve: Curve drawn settings on the
Curves tab at that curve — and of the size image windows open at."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Channel, ImageData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.curve_style import CURVE_PICK_PIXELS, SIDES, CurveDrawSettingsDialog, curve_at  # noqa: E402
from yispm.gui.data_windows import ImageWindow, axis_at  # noqa: E402
from yispm.gui.image_style import ImageDrawSettingsDialog  # noqa: E402
from yispm.io import load_file  # noqa: E402

from . import synthetic_files as sf  # noqa: E402

NM = 1e-9
Type = QtCore.QEvent.Type
LEFT, NO_BUTTON = QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.MouseButton.NoButton


def image(name: str = "scan") -> ImageData:
    z = np.tile(np.linspace(0.0, 3 * NM, 40), (40, 1))
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=300 * NM, y_size=300 * NM,
                     channels=[Channel(name="Z", unit="m", data=z)])


def click(plot, scene: QtCore.QPointF, double: bool = True) -> None:
    """A click at a point of the scene of ``plot`` — or a double click as the system sends it: press, release, double
    click, release; then what the click left to do (the dialog opens after it)."""
    viewport = plot.viewport()
    point = QtCore.QPointF(plot.mapFromScene(scene))
    screen = viewport.mapToGlobal(point.toPoint()).toPointF()
    kinds = [Type.MouseButtonPress, Type.MouseButtonRelease]
    if double:
        kinds += [Type.MouseButtonDblClick, Type.MouseButtonRelease]
    for kind in kinds:
        held = NO_BUTTON if kind == Type.MouseButtonRelease else LEFT
        QtWidgets.QApplication.sendEvent(viewport, QtGui.QMouseEvent(kind, point, screen, LEFT, held,
                                                                     QtCore.Qt.KeyboardModifier.NoModifier))
    for _ in range(3):
        APP.processEvents()


class AxisDoubleClickTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.main = main_module.MainWindow()
        self.main.resize(1500, 1000)
        self.main.show()
        APP.processEvents()
        self.opened = []  # (the dialog, what it showed) instead of the user's eyes
        self.curve_tabs = []  # (Curve drawn settings: on the Curves tab?, the curve chosen there)
        self._exec = ImageDrawSettingsDialog.exec, CurveDrawSettingsDialog.exec

        def image_dialog(dialog):
            self.opened.append(("image", dialog.tabs.currentIndex(), dialog.focusWidget()
                                and next((d for d, e in dialog.edit_title.items() if e is dialog.focusWidget()), None)))
            return QtWidgets.QDialog.DialogCode.Rejected

        def curve_dialog(dialog):
            self.curve_tabs.append((dialog._tabs.currentWidget() is dialog._curves_page,
                                    dialog.combo_line.currentIndex()))
            self.opened.append(("curve", dialog._tabs.currentWidget() is dialog._axis_page,
                                SIDES[dialog.list_sides.currentRow()], dialog._side,
                                self.main.active_curve_graph()))
            return QtWidgets.QDialog.DialogCode.Rejected

        ImageDrawSettingsDialog.exec = image_dialog
        CurveDrawSettingsDialog.exec = curve_dialog

    def tearDown(self):
        ImageDrawSettingsDialog.exec, CurveDrawSettingsDialog.exec = self._exec
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
        self.tmp.cleanup()

    def test_image_axes_and_titles(self):
        window = self.main.add_data_window(image()).widget()
        APP.processEvents()
        plot = window.plot
        bottom, left = plot.plot.getAxis("bottom"), plot.plot.getAxis("left")
        title = bottom.label.sceneBoundingRect().center()                     # the title "X (nm)"
        self.assertEqual(axis_at(plot, title), "bottom")
        click(plot, title)
        self.assertEqual(self.opened, [("image", 1, "bottom")])              # Titles tab, at the title of X
        click(plot, left.sceneBoundingRect().center())                        # the numbers of Y
        self.assertEqual(self.opened[-1], ("image", 1, "left"))
        click(plot, left.label.sceneBoundingRect().center())                  # the title of Y
        self.assertEqual(self.opened[-1], ("image", 1, "left"))
        self.assertEqual(len(self.opened), 3)
        click(plot, title, double=False)                                      # a single click: nothing
        click(plot, plot.plot.vb.sceneBoundingRect().center())                # the map itself: nothing
        self.assertEqual(len(self.opened), 3)
        bar = plot.colorbar.sceneBoundingRect().center()                       # the colour bar: its Z scale control
        self.assertIsNone(axis_at(plot, bar))
        click(plot, plot.plot.getAxis("top").sceneBoundingRect().center())   # the line framing the map on top
        self.assertEqual(self.opened[-1], ("image", 1, "top"))
        plot.plot.getAxis("top").hide()
        self.assertIsNone(axis_at(plot, plot.plot.getAxis("top").sceneBoundingRect().center()))  # (not shown)

    def test_curve_axes_open_the_scale_tab_at_that_axis(self):
        window = self.main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / "a.dat"))[0]).widget()
        APP.processEvents()
        plot = window.plot
        item = plot.getPlotItem()
        click(plot, item.getAxis("left").label.sceneBoundingRect().center())  # the title of the left axis
        self.assertEqual(self.opened, [("curve", True, "left", "left", plot)])
        click(plot, item.getAxis("bottom").sceneBoundingRect().center())     # the numbers of the bottom axis
        self.assertEqual(self.opened[-1], ("curve", True, "bottom", "bottom", plot))
        box = item.vb.sceneBoundingRect().adjusted(12, 12, -12, -12)
        empty = next(p for p in (box.topLeft(), box.topRight(), box.bottomLeft(), box.bottomRight())
                     if curve_at(plot, p) is None)                            # (a corner without a curve)
        click(plot, empty)                                                    # the graph beside the curves: nothing
        self.assertEqual(len(self.opened), 2)

    def test_a_curve_opens_the_curves_tab_at_that_curve(self):
        """User's wish: a double click on a curve — on its line, or a few pixels beside it — opens Curve drawn settings
        on the Curves tab, that curve chosen; far from the curves, or a single click: nothing."""
        window = self.main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / "a.dat"))[0]).widget()
        APP.processEvents()
        plot = window.plot
        data_items = plot.getPlotItem().listDataItems()
        self.assertGreaterEqual(len(data_items), 1)

        def on_curve(k: int, shift: float = 0.0) -> QtCore.QPointF:
            curve = data_items[k].curve
            x, y = curve.getData()
            i = len(x) * 3 // 4
            return curve.mapToScene(QtCore.QPointF(float(x[i]), float(y[i]))) + QtCore.QPointF(0, shift)

        for k in range(len(data_items)):
            self.assertEqual(curve_at(plot, on_curve(k)), k)
            click(plot, on_curve(k))
            self.assertEqual(self.curve_tabs[-1], (True, k))
        self.assertEqual(curve_at(plot, on_curve(0, CURVE_PICK_PIXELS - 2)), 0)    # (a few pixels beside it)
        count = len(self.curve_tabs)
        click(plot, on_curve(0), double=False)                                # a single click: nothing
        self.assertEqual(len(self.curve_tabs), count)
        data_items[0].setVisible(False)                                       # a curve hidden: not there
        self.assertNotEqual(curve_at(plot, on_curve(0)), 0)

    def test_grid_map_and_spectrum(self):
        """A window with a map and a graph: the plot double-clicked is the one set (and made the active one)."""
        path, _ = sf.write_nanonis_3ds(self.dir / "grid.3ds")
        window = self.main.add_data_window(load_file(path)[0]).widget()
        APP.processEvents()
        graph = window.curve_plots()[0]
        click(graph, graph.getPlotItem().getAxis("bottom").sceneBoundingRect().center())
        self.assertEqual(self.opened[-1], ("curve", True, "bottom", "bottom", graph))
        self.assertIs(window.active_plot(), graph)
        plot = window.map_plot()
        click(plot, plot.plot.getAxis("left").sceneBoundingRect().center())
        self.assertEqual(self.opened[-1], ("image", 1, "left"))
        self.assertIs(window.active_plot(), plot)

    def test_dialogs_opened_from_the_menus_as_before(self):
        self.main.add_data_window(image())
        APP.processEvents()
        self.main.act_image_drawing.trigger()                                  # (no axis: the first tab, as before)
        self.assertEqual(self.opened, [("image", 0, None)])
        self.main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / "a.dat"))[0])
        APP.processEvents()
        self.main.act_curve_drawing.trigger()
        self.assertFalse(self.opened[-1][1])                                   # not sent to the axis tab


class ImageWindowSizeTests(unittest.TestCase):
    def test_image_window_opens_at_the_users_size(self):
        main = main_module.MainWindow()
        main.resize(1500, 1000)
        main.show()
        APP.processEvents()
        try:
            window = main.add_data_window(image())
            APP.processEvents()
            self.assertEqual(ImageWindow.preferred_size, (605, 632))
            self.assertEqual(window.size().toTuple(), (605, 632))             # (the workspace is larger)
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()


if __name__ == "__main__":
    unittest.main()
