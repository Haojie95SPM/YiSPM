# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Global plane / Local plane (areas drawn with the mouse)."""

from __future__ import annotations

import json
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
from yispm.gui.data_windows import ImageWindow  # noqa: E402
from yispm.gui.image_tools import AreaSelection  # noqa: E402
from yispm.processing import (LOCAL_FIT2, apply_history, history_key, image_step_text,  # noqa: E402
                                    is_image_step, local_fit, local_plane, subtract_fit2, subtract_plane)

ROWS, COLS = 40, 60


def terraces() -> np.ndarray:
    """Two terraces (a step of 5 at column 30) on a tilted sample; row 0 is the top."""
    rows, cols = np.indices((ROWS, COLS), dtype=float)
    return 0.1 * cols + 0.05 * rows + np.where(cols >= 30, 5.0, 0.0)


def bow() -> np.ndarray:
    """A 2nd-order surface, as the bow of a large scan (pendulum-like motion of the scanner)."""
    rows, cols = np.indices((ROWS, COLS), dtype=float)
    return 0.004 * (cols - 25) ** 2 + 0.003 * (rows - 15) ** 2 - 0.001 * cols * rows + 0.1 * cols + 2.0


def image(z: np.ndarray, name: str = "terraces") -> ImageData:
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=COLS * 1e-10,
                     y_size=ROWS * 1e-10, channels=[Channel(name="Z", unit="m", data=z)])


def local_step(*regions) -> dict:
    return {"step": "local_plane", "regions": [list(r) for r in regions]}


class FunctionTests(unittest.TestCase):
    def test_local_plane_levels_terraces_that_the_global_plane_cannot(self):
        z = terraces()
        globally = subtract_plane(z)
        self.assertGreater(np.std(globally[:, :30]), 0.1)                 # the step tilts the global fit
        leveled = local_plane(z, [[5, 20, 2, 25], [25, 38, 5, 20]])       # two areas on the left terrace
        np.testing.assert_allclose(leveled[:, :30], 0.0, atol=1e-9)       # the left terrace is flat at 0
        np.testing.assert_allclose(leveled[:, 30:], 5.0, atol=1e-9)       # the right one flat, 5 above

    def test_areas_of_one_line_give_no_slope_across_it(self):
        z = terraces()[:, :30]
        leveled = local_plane(z, [[10, 11, 0, 30]])                        # one row: the x slope only
        np.testing.assert_allclose(leveled[10], 0.0, atol=1e-9)
        np.testing.assert_allclose(leveled[:, 0], 0.05 * (np.arange(ROWS) - 10), atol=1e-9)  # y tilt left

    def test_errors_and_missing_data(self):
        z = terraces()
        with self.assertRaises(ValueError):
            local_plane(z, [[0, 1, 0, 2]])                                 # 2 pixels: no plane
        holes = z.copy()
        holes[:, :10] = np.nan
        with self.assertRaises(ValueError):
            local_plane(holes, [[0, 40, 0, 10]])                           # only pixels without data
        leveled = local_plane(holes, [[0, 40, 0, 20]])                     # the pixels with data are used
        self.assertTrue(np.isnan(leveled[:, :10]).all())
        np.testing.assert_allclose(leveled[:, 10:30], 0.0, atol=1e-9)

    def test_history_step(self):
        step = local_step((5, 20, 2, 25), (25, 38, 5, 20))
        self.assertTrue(is_image_step(step))
        self.assertFalse(is_image_step({"step": "local_plane", "regions": []}))
        self.assertEqual(image_step_text(step), "local plane subtracted (2 areas)")
        self.assertEqual(image_step_text("plane"), "global plane subtracted")
        hash(history_key(["plane", step]))                                 # usable as a cache key
        np.testing.assert_allclose(apply_history(terraces(), [step]), local_plane(terraces(), step["regions"]))

    def test_fit_2nd_removes_the_bow_that_a_plane_leaves(self):
        np.testing.assert_allclose(subtract_fit2(bow()), 0.0, atol=1e-9)    # Fit 2nd (global)
        self.assertGreater(np.ptp(subtract_plane(bow())), 1.0)             # a plane leaves the bow
        np.testing.assert_allclose(subtract_fit2(terraces()[:, :30]), 0.0, atol=1e-9)  # a plane is a 2nd-order surface too
        one_line = subtract_fit2(bow()[10:11])                              # one line: no terms across it
        np.testing.assert_allclose(one_line, 0.0, atol=1e-9)

    def test_fit_2nd_local_levels_one_terrace_of_a_bowed_sample(self):
        z = terraces() + bow()
        self.assertGreater(np.std(subtract_fit2(z)[:, :30]), 0.1)          # the step spoils a global fit
        leveled = local_fit(z, [[0, 40, 0, 28]], 2)                        # an area on the left terrace
        np.testing.assert_allclose(leveled[:, :30], 0.0, atol=1e-8)        # flat at 0 ...
        np.testing.assert_allclose(leveled[:, 30:], 5.0, atol=1e-8)        # ... the other terrace 5 above
        with self.assertRaisesRegex(ValueError, "fewer than 6 pixels"):
            local_fit(z, [[0, 1, 0, 5]], 2)                                # 5 pixels: no 2nd-order surface
        step = {"step": LOCAL_FIT2, "regions": [[0, 40, 0, 28]]}
        self.assertTrue(is_image_step(step) and is_image_step("fit2"))
        self.assertFalse(is_image_step({"step": LOCAL_FIT2, "regions": []}))
        self.assertEqual(image_step_text(step), "local 2nd-order fit subtracted (1 area)")
        self.assertEqual(image_step_text("fit2"), "global 2nd-order fit subtracted")
        np.testing.assert_allclose(apply_history(z, [step]), leveled)


class _ImageWindowCase(unittest.TestCase):
    def setUp(self):
        self.window = ImageWindow(image(terraces()))
        self.window.resize(640, 520)
        self.window.show()
        APP.processEvents()
        self.plot = self.window.plot

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()

    def viewport_point(self, x: float, y: float) -> QtCore.QPointF:
        """The viewport position of axis coordinates (x, y)."""
        scene = self.plot.plot.vb.mapViewToScene(QtCore.QPointF(x, y))
        return QtCore.QPointF(self.plot.mapFromScene(scene))

    def mouse(self, kind, point: QtCore.QPointF, button=QtCore.Qt.MouseButton.LeftButton) -> None:
        buttons = QtCore.Qt.MouseButton.NoButton if kind == QtCore.QEvent.Type.MouseButtonRelease else button
        event = QtGui.QMouseEvent(kind, point, self.plot.viewport().mapToGlobal(point.toPoint()).toPointF(),
                                  button if kind != QtCore.QEvent.Type.MouseMove else QtCore.Qt.MouseButton.NoButton,
                                  buttons, QtCore.Qt.KeyboardModifier.NoModifier)
        QtWidgets.QApplication.sendEvent(self.plot.viewport(), event)

    def drag(self, start: tuple[float, float], end: tuple[float, float]) -> None:
        self.mouse(QtCore.QEvent.Type.MouseButtonPress, self.viewport_point(*start))
        self.mouse(QtCore.QEvent.Type.MouseMove, self.viewport_point(*end))
        self.mouse(QtCore.QEvent.Type.MouseButtonRelease, self.viewport_point(*end))

    def pixel(self, col: float, row_from_top: float) -> tuple[float, float]:
        """Axis coordinates (m) of a position given in pixels (row 0 at the top)."""
        return col * 1e-10, (ROWS - row_from_top) * 1e-10


class PlotTests(_ImageWindowCase):
    def test_pixel_region_and_back(self):
        rect = QtCore.QRectF(QtCore.QPointF(*self.pixel(2.5, 5.5)), QtCore.QPointF(*self.pixel(24.5, 19.5)))
        region = self.plot.pixel_region(rect)
        self.assertEqual(region, [5, 20, 2, 25])                           # rows from the top, ends excluded
        snapped = self.plot.region_rect(region)
        self.assertEqual(self.plot.pixel_region(snapped.adjusted(1e-13, 1e-13, -1e-13, -1e-13)), region)
        self.assertIsNone(self.plot.pixel_region(QtCore.QRectF(-5e-9, -5e-9, 1e-10, 1e-10)))  # outside

    def test_drawing_areas_with_the_mouse(self):
        selection = AreaSelection(self.plot)
        finished = []
        selection.finished.connect(finished.append)
        before = self.plot.plot.vb.viewRange()
        self.drag(self.pixel(2.2, 5.2), self.pixel(24.8, 19.8))
        self.drag(self.pixel(5.2, 25.2), self.pixel(19.8, 37.8))
        self.drag(self.pixel(40.2, 2.2), self.pixel(50.8, 8.8))
        self.assertEqual(self.plot.plot.vb.viewRange(), before)            # the image did not move
        self.assertEqual(len(selection.regions), 3)
        self.assertEqual(len(selection._items), 3)                         # the green rectangles
        selection.remove_last()                                            # Backspace
        self.assertEqual(selection.regions, [[5, 20, 2, 25], [25, 38, 5, 20]])
        self.mouse(QtCore.QEvent.Type.MouseButtonPress, self.viewport_point(*self.pixel(10, 10)),
                   QtCore.Qt.MouseButton.RightButton)                      # right-click applies
        self.assertEqual(finished, [[[5, 20, 2, 25], [25, 38, 5, 20]]])
        self.assertFalse(any(isinstance(item, QtWidgets.QGraphicsRectItem)          # the rectangles are gone
                             for item in self.plot.plot.vb.addedItems))
        self.drag(self.pixel(2, 2), self.pixel(9, 9))                      # finished: the mouse is the image's again
        self.assertEqual(len(selection.regions), 2)

    def test_the_area_is_shown_while_it_is_drawn(self):
        """Bug: nothing was repainted while dragging — Qt added the pen width (in metres!) to the area
        to repaint, which overflowed in screen pixels; the rectangle appeared only at the end."""
        selection = AreaSelection(self.plot)
        repainted = []

        class Paints(QtCore.QObject):
            def eventFilter(self, _obj, event):
                if event.type() == QtCore.QEvent.Type.Paint:
                    repainted.append(event.region().boundingRect())
                return False

        counter = Paints()
        self.plot.viewport().installEventFilter(counter)
        self.mouse(QtCore.QEvent.Type.MouseButtonPress, self.viewport_point(*self.pixel(5, 5)))
        for col, row in ((12, 10), (25, 20)):
            repainted.clear()
            end = self.viewport_point(*self.pixel(col, row))
            self.mouse(QtCore.QEvent.Type.MouseMove, end)
            for _ in range(5):
                APP.processEvents()
            drawn = self.plot.mapFromScene(selection._drawing.sceneBoundingRect()).boundingRect()
            self.assertLess(drawn.width(), 1000)                           # a screen-sized area, not metres
            self.assertTrue(any(region.intersects(drawn) for region in repainted), (col, row))
            self.assertTrue(self.plot.viewport().rect().contains(drawn.center()))
        self.plot.viewport().removeEventFilter(counter)
        selection.cancel()

    def test_right_click_without_areas_and_cancel(self):
        selection = AreaSelection(self.plot)
        hints, cancelled = [], []
        selection.hint.connect(hints.append)
        selection.cancelled.connect(lambda: cancelled.append(True))
        self.mouse(QtCore.QEvent.Type.MouseButtonPress, self.viewport_point(*self.pixel(10, 10)),
                   QtCore.Qt.MouseButton.RightButton)
        self.assertIn("first draw an area", hints[-1])
        self.drag(self.pixel(2.2, 2.2), self.pixel(9.8, 9.8))
        selection.cancel()                                                 # Esc
        self.assertEqual(cancelled, [True])
        self.assertEqual(selection._items, [])


class MainWindowTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1200, 800)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()

    def test_global_plane_and_local_plane_in_new_windows(self):
        main = self.main
        first = main.add_data_window(image(terraces()))
        APP.processEvents()
        self.assertIs(main.plane_button.defaultAction(), main.process_actions["plane"])  # Global at start
        self.assertFalse(main.plane_button.defaultAction().icon().isNull())
        before = len(main.data_windows())
        main.plane_button.click()                                          # Global plane: at once, in a new window
        self.assertEqual(len(main.data_windows()), before + 1)
        self.assertEqual(first.widget().history, [])                       # the first window is not changed
        source = main.data_windows()[-1]
        self.assertIs(main.mdi.currentSubWindow(), source)
        self.assertEqual(source.widget().history, ["plane"])
        self.assertEqual(source.widget().dataset.name, "terraces (global plane)")

        main.plane_button.menu().actions()[1].trigger()                    # Local plane from the list
        self.assertIs(main.plane_button.defaultAction(), main.process_actions["plane"])  # Global always first
        self.assertTrue(main.process_actions["local_plane"].isChecked())
        widget, selection = main._local_plane
        self.assertIs(widget, source.widget())
        selection.regions = [[5, 20, 2, 25], [25, 38, 5, 20]]              # (drawn: see PlotTests)
        before = len(main.data_windows())
        selection.finish()                                                 # right-click
        APP.processEvents()
        self.assertIsNone(main._local_plane)
        self.assertFalse(main.process_actions["local_plane"].isChecked())
        windows = main.data_windows()
        self.assertEqual(len(windows), before + 1)
        new = windows[-1].widget()
        self.assertEqual(new.dataset.name, "terraces (global plane) (local plane)")
        self.assertEqual(new.history, ["plane", local_step((5, 20, 2, 25), (25, 38, 5, 20))])
        self.assertEqual(source.widget().history, ["plane"])               # the source is not changed
        np.testing.assert_allclose(new.processed_data()[:, :30], 0.0, atol=1e-9)
        self.assertIn("local plane subtracted (2 areas)", new.processing_text())
        state = json.loads(json.dumps(new.view_state()))                   # copied / saved with the window
        self.assertEqual(state["processing"][-1]["regions"], [[5, 20, 2, 25], [25, 38, 5, 20]])

    def test_local_plane_cancelled_and_refused(self):
        main = self.main
        first = main.add_data_window(image(terraces(), "a"))
        main.process_actions["local_plane"].trigger()
        self.assertIsNotNone(main._local_plane)
        main.process_actions["local_plane"].trigger()                      # again: cancelled
        self.assertIsNone(main._local_plane)
        main.process_actions["local_plane"].trigger()
        main.add_data_window(image(terraces(), "b"))                       # another window: cancelled
        APP.processEvents()
        self.assertIsNone(main._local_plane)
        self.assertFalse(main.process_actions["local_plane"].isChecked())

        main.mdi.setActiveSubWindow(first)
        main.process_actions["local_plane"].trigger()
        messages = []
        original = main_module.QtWidgets.QMessageBox.information
        main_module.QtWidgets.QMessageBox.information = lambda *args: messages.append(args[2])
        try:
            before = len(main.data_windows())
            main._local_plane[1].regions = [[0, 1, 0, 2]]                  # 2 pixels: no plane
            main._local_plane[1].finish()
        finally:
            main_module.QtWidgets.QMessageBox.information = original
        self.assertEqual(len(main.data_windows()), before)
        self.assertIn("fewer than 3 pixels", messages[0])

    def test_global_plane_and_fit_2nd_global_are_different_fits(self):
        """Global plane fits a + b·x + c·y; Fit 2nd (global) also d·x² + e·x·y + f·y²: on a bowed image the
        plane leaves the bow, Fit 2nd removes it (on a flat or tilted image both give the same)."""
        main = self.main
        source = main.add_data_window(image(bow(), "bowed"))
        APP.processEvents()
        results = {}
        for key in ("plane", "fit2"):                                      # as clicked in the drop-down list
            main.mdi.setActiveSubWindow(source)
            main.process_actions[key].trigger()
            APP.processEvents()
            results[key] = main.data_windows()[-1].widget()
        self.assertEqual((results["plane"].history, results["fit2"].history), (["plane"], ["fit2"]))
        self.assertGreater(np.ptp(results["plane"].processed_data()), 1.0)  # the bow is still there
        np.testing.assert_allclose(results["fit2"].processed_data(), 0.0, atol=1e-9)  # removed

    def test_fit_2nd_global_and_local_in_new_windows(self):
        main = self.main
        main.add_data_window(image(terraces() + bow(), "bowed"))
        APP.processEvents()
        choices = main.plane_button.menu().actions()
        self.assertEqual([a.iconText() for a in choices],
                         ["Global plane", "Local plane", "Fit 2nd (global)", "Fit 2nd (local)",
                          "Polynomial fit (global)", "Polynomial fit (local)"])
        self.assertTrue(all(not a.icon().isNull() for a in choices))
        choices[2].trigger()                                               # Fit 2nd (global): at once, a new window
        self.assertIs(main.plane_button.defaultAction(), main.process_actions["plane"])  # (the order never changes)
        source = main.data_windows()[-1].widget()
        self.assertEqual(source.history, ["fit2"])
        self.assertEqual(source.dataset.name, "bowed (fit 2nd global)")
        self.assertIn("global 2nd-order fit subtracted", source.processing_text())
        main.process_actions["local_plane"].trigger()                      # drawing areas for Local plane...
        choices[3].trigger()                                               # ...Fit 2nd (local) takes over
        self.assertTrue(main.process_actions["local_fit2"].isChecked())
        self.assertFalse(main.process_actions["local_plane"].isChecked())
        widget, selection = main._local_plane
        self.assertIs(widget, source)
        selection.regions = [[0, 40, 0, 28]]
        selection.finish()                                                 # right-click
        APP.processEvents()
        self.assertIsNone(main._local_plane)
        new = main.data_windows()[-1].widget()
        self.assertEqual(new.dataset.name, "bowed (fit 2nd global) (fit 2nd local)")
        self.assertEqual(new.history, ["fit2", {"step": LOCAL_FIT2, "regions": [[0, 40, 0, 28]]}])
        np.testing.assert_allclose(new.processed_data()[:, :30], 0.0, atol=1e-7)
        self.assertIn("local 2nd-order fit subtracted (1 area)", new.processing_text())
        main.process_actions["local_fit2"].trigger()                       # again twice: started, then cancelled
        main.process_actions["local_fit2"].trigger()
        self.assertIsNone(main._local_plane)


if __name__ == "__main__":
    unittest.main()
