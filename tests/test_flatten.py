# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the Flatten filter (Simple Flatten, Flatten plus) and its window."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Channel, ImageData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.image_tools import FlattenDialog  # noqa: E402
from yispm.processing import (BROWSER_FLATTEN, apply_history, flatten_lines, flatten_plus,  # noqa: E402
                                    flatten_plus_substrate,
                                    flatten_simple, history_key, image_step_text, is_image_step)


def striped_island(seed: int = 0, noise: float = 0.0) -> np.ndarray:
    """Scan lines with random offsets and an island 10 high in the middle (row 0 at the top)."""
    rng = np.random.default_rng(seed)
    z = np.repeat(rng.normal(scale=2.0, size=(50, 1)), 80, axis=1) + rng.normal(scale=noise, size=(50, 80))
    z[20:30, 30:45] += 10.0
    return z


def image(z: np.ndarray, name: str = "striped") -> ImageData:
    rows, cols = z.shape
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=cols * 1e-10,
                     y_size=rows * 1e-10, channels=[Channel(name="Z", unit="m", data=z * 1e-11)])


class FunctionTests(unittest.TestCase):
    def test_simple_flatten(self):
        rows, cols = np.indices((6, 9), dtype=float)
        offsets = np.arange(6.0)[:, None] * 3
        np.testing.assert_allclose(flatten_simple(offsets + 0 * cols), 0.0, atol=1e-12)      # offset: the average
        tilted = offsets + 0.5 * cols * (rows + 1)                                              # a slope per line
        np.testing.assert_allclose(flatten_simple(tilted, "line"), 0.0, atol=1e-9)
        bowed = offsets + 0.1 * (cols - 4) ** 2
        np.testing.assert_allclose(flatten_simple(bowed, "parabola"), 0.0, atol=1e-9)
        self.assertGreater(np.abs(flatten_simple(bowed, "line")).max(), 0.1)                  # a line is not enough
        columns = np.arange(9.0)[None, :] * 2 + 0 * rows
        np.testing.assert_allclose(flatten_simple(columns, "offset", "columns"), 0.0, atol=1e-12)
        np.testing.assert_allclose(flatten_lines(tilted), flatten_simple(tilted))              # the step "flatten"
        browser = apply_history(bowed, [BROWSER_FLATTEN])                                       # the browser option:
        np.testing.assert_allclose(browser, flatten_simple(bowed, "parabola", "rows"))          # a parabola per line
        holes = tilted.copy()
        holes[2] = np.nan
        holes[3, :4] = np.nan                                                                   # interrupted line
        out = flatten_simple(holes, "line")
        self.assertTrue(np.isnan(out[2]).all())
        np.testing.assert_allclose(out[3, 4:], 0.0, atol=1e-9)

    def test_flatten_plus_leaves_out_the_island(self):
        z = striped_island(noise=0.05)
        simple = flatten_simple(z)
        self.assertLess(simple[25, :28].mean(), -1.0)                          # the island's shadow
        flat, substrate = flatten_plus_substrate(z, "offset", 60)
        np.testing.assert_allclose(flat[:, :28].mean(axis=1), 0.0, atol=0.06)  # every line's background flat
        self.assertAlmostEqual(flat[20:30, 30:45].mean(), 10.0, delta=0.1)     # the island keeps its height
        self.assertFalse(substrate[20:30, 30:45].any())                        # not substrate
        self.assertAlmostEqual(substrate.mean(), 0.6, delta=0.02)
        exact = flatten_plus(striped_island(), "offset", 60)                   # no noise: exactly flat
        np.testing.assert_allclose(exact[:, :28], 0.0, atol=1e-9)
        discarded = flatten_plus(striped_island(), "offset", 100, [[20, 30, 30, 45]])  # the island left out by hand
        np.testing.assert_allclose(discarded[:, :28], 0.0, atol=1e-9)
        with self.assertRaises(ValueError):
            flatten_plus(z, "offset", 60, [[0, 50, 0, 80]])                    # nothing left

    def test_history_steps(self):
        simple = {"step": "flatten_simple", "subtract": "parabola", "direction": "columns"}
        plus = {"step": "flatten_plus", "subtract": "line", "substrate": 45.0, "regions": [[1, 5, 2, 9], [6, 8, 0, 3]]}
        self.assertTrue(is_image_step(simple) and is_image_step(plus) and is_image_step("flatten"))
        self.assertFalse(is_image_step({"step": "flatten_simple", "subtract": "cubic"}))
        self.assertEqual(image_step_text("flatten"), "lines flattened")
        self.assertEqual(image_step_text(simple), "lines flattened (parabola, columns)")
        self.assertEqual(image_step_text(plus), "flatten plus (line, substrate 45 %, 2 regions discarded)")
        hash(history_key(["plane", simple, plus]))
        z = striped_island()
        np.testing.assert_allclose(apply_history(z, [plus]), flatten_plus(z, "line", 45.0, plus["regions"]))


class DialogTests(unittest.TestCase):
    def setUp(self):
        self.z = striped_island(noise=0.05)
        self.dialog = FlattenDialog(self.z, "Default")

    def tearDown(self):
        self.dialog.deleteLater()

    def test_simple_flatten_tab(self):
        d = self.dialog
        self.assertEqual(d.tabs.currentIndex(), d.SIMPLE)
        self.assertEqual([d.tabs.tabText(k) for k in range(d.tabs.count())],  # only these two (user's choice)
                         ["Simple Flatten", "Flatten plus"])
        old = FlattenDialog(self.z, "Default", tab=FlattenDialog.OLD_PLUS)        # remembered by an older version
        self.assertEqual(old.tabs.currentIndex(), FlattenDialog.PLUS)
        old.deleteLater()
        self.assertEqual(d.step(), "flatten")                                  # Offset, Rows
        before = d.simple_filtered._image.copy()
        d.simple_subtract["parabola"].setChecked(True)
        d.radio_columns.setChecked(True)
        self.assertNotEqual(d.simple_filtered._image, before)                 # the preview follows
        self.assertEqual(d.step(), {"step": "flatten_simple", "subtract": "parabola", "direction": "columns"})
        self.assertEqual(d.choices()["subtract"], "parabola")

    def test_flatten_plus_tab(self):
        d = self.dialog
        d.tabs.setCurrentIndex(d.PLUS)                                         # computed when shown
        self.assertIsNotNone(d.substrate_mask)
        self.assertAlmostEqual(d.substrate_mask.mean(), 0.6, delta=0.05)
        d.spin_substrate.setValue(40)
        self.assertEqual(d.slider_substrate.value(), 40)
        d.add_region([20, 30, 30, 45])
        d.add_region([0, 5, 0, 5])
        d._select_region(0)
        d.remove_region()                                                      # the selected one
        self.assertEqual(d.regions, [[0, 5, 0, 5]])
        d.remove_region()                                                      # none selected: the last one
        self.assertEqual(d.regions, [])
        d.add_region([20, 30, 30, 45])
        d.apply_plus()
        self.assertFalse(d.substrate_mask[20:30, 30:45].any())                 # the region is not substrate
        d.radio_substrate.setChecked(True)                                     # the substrate in white
        white = d.plus_actual._image.pixelColor(10, 10)
        self.assertEqual((white.red(), white.green(), white.blue()), (255, 255, 255))
        d.chk_mark.setChecked(True)
        self.assertTrue(d.plus_filtered.show_regions and d.plus_filtered.regions == d.regions)
        self.assertEqual(d.step(), {"step": "flatten_plus", "subtract": "offset", "substrate": 40.0,
                                    "regions": [[20, 30, 30, 45]]})
        self.assertNotIn("substrate", d.choices())                             # not kept: 60 % every time
        again = FlattenDialog(self.z, "Default", tab=FlattenDialog.PLUS)
        self.assertEqual((again.spin_substrate.value(), again.slider_substrate.value()), (60.0, 60))
        again.deleteLater()

    def test_drawing_a_region_on_the_preview(self):
        d = self.dialog
        d.tabs.setCurrentIndex(d.PLUS)
        d.show()
        APP.processEvents()
        preview = d.plus_actual
        frame = preview._frame()
        d.btn_new_region.click()

        def at(row, col):
            return QtCore.QPointF(frame.left() + col / 80 * frame.width(), frame.top() + row / 50 * frame.height())

        from PySide6 import QtGui
        for kind, point, buttons in ((QtCore.QEvent.Type.MouseButtonPress, at(20.2, 30.2), QtCore.Qt.MouseButton.LeftButton),
                                     (QtCore.QEvent.Type.MouseMove, at(29.8, 44.8), QtCore.Qt.MouseButton.LeftButton),
                                     (QtCore.QEvent.Type.MouseButtonRelease, at(29.8, 44.8), QtCore.Qt.MouseButton.NoButton)):
            button = QtCore.Qt.MouseButton.NoButton if kind == QtCore.QEvent.Type.MouseMove else QtCore.Qt.MouseButton.LeftButton
            QtWidgets.QApplication.sendEvent(preview, QtGui.QMouseEvent(kind, point, preview.mapToGlobal(point.toPoint()).toPointF(),
                                                                        button, buttons, QtCore.Qt.KeyboardModifier.NoModifier))
        self.assertEqual(d.regions, [[20, 30, 30, 45]])
        d.hide()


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

    def run_dialog(self, choose) -> None:
        original = main_module.FlattenDialog.exec
        main_module.FlattenDialog.exec = lambda d: (choose(d), QtWidgets.QDialog.DialogCode.Accepted)[-1]
        try:
            self.main.process_actions["flatten"].trigger()
        finally:
            main_module.FlattenDialog.exec = original

    def test_flatten_in_place_and_in_a_new_window(self):
        main = self.main
        source = main.add_data_window(image(striped_island()))
        APP.processEvents()
        action = main.process_actions["flatten"]
        self.assertEqual(main.image_toolbar.widgetForAction(action).toolButtonStyle(),
                         QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)               # an icon button
        self.assertFalse(action.icon().isNull())

        self.run_dialog(lambda d: (d.tabs.setCurrentIndex(d.SIMPLE), d.radio_rows.setChecked(True),
                                   d.simple_subtract["line"].setChecked(True)))     # OK: in this window
        self.assertEqual(source.widget().history, [{"step": "flatten_simple", "subtract": "line", "direction": "rows"}])
        self.assertEqual(main.settings.value("image/flatten_subtract"), "line")     # offered again next time

        def plus_in_new_window(d):
            d.tabs.setCurrentIndex(d.PLUS)
            d.add_region([20, 30, 30, 45])
            d._create()
        before = len(main.data_windows())
        self.run_dialog(plus_in_new_window)
        self.assertEqual(len(main.data_windows()), before + 1)
        new = main.data_windows()[-1].widget()
        self.assertEqual(new.dataset.name, "striped (flattened)")
        self.assertEqual(new.history[-1]["step"], "flatten_plus")
        self.assertEqual(len(source.widget().history), 1)                           # the source is not changed
        self.assertIn("flatten plus (offset, substrate 60 %, 1 region discarded)", new.processing_text())
        json.dumps(new.view_state())                                                # copied / saved with the window

    def test_impossible_flatten_opens_nothing(self):
        main = self.main
        source = main.add_data_window(image(striped_island()))
        warnings, messages = [], []
        original = main_module.QtWidgets.QMessageBox.warning
        main_module.QtWidgets.QMessageBox.warning = lambda *args: warnings.append(args[2])

        def everything_discarded(d):
            d.tabs.setCurrentIndex(d.PLUS)
            d.add_region([0, 50, 0, 80])
            d.apply_plus()
            messages.append(d.plus_message.text())                                  # said in the window
            d._create()
            self.assertFalse(d._plus_timer.isActive())                              # no preview once closed
        try:
            before = len(main.data_windows())
            self.run_dialog(everything_discarded)
        finally:
            main_module.QtWidgets.QMessageBox.warning = original
        self.assertIn("cover the whole image", messages[0])
        self.assertEqual(len(main.data_windows()), before)
        self.assertEqual(source.widget().history, [])
        self.assertIn("cover the whole image", warnings[0])


if __name__ == "__main__":
    unittest.main()
