# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the image Smooth (the standard 3 × 3 filter, at once, in a new window)."""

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
from yispm.processing import apply_history, image_step_text, is_image_step, smooth_3x3  # noqa: E402

ROWS, COLS = 30, 40


def image(z: np.ndarray, name: str = "noisy") -> ImageData:
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=COLS * 1e-10,
                     y_size=ROWS * 1e-10, channels=[Channel(name="Z", unit="m", data=z)])


def noisy() -> np.ndarray:
    rows, cols = np.indices((ROWS, COLS), dtype=float)
    return 1e-10 * (0.05 * cols + np.random.default_rng(1).normal(0, 1, (ROWS, COLS)))


class FunctionTests(unittest.TestCase):
    def test_each_pixel_the_average_of_the_3x3_around_it(self):
        z = np.random.default_rng(0).normal(size=(6, 7))
        out = smooth_3x3(z)
        self.assertAlmostEqual(out[2, 3], z[1:4, 2:5].mean())             # inside: 9 pixels
        self.assertAlmostEqual(out[0, 0], z[:2, :2].mean())                # corner: 4 pixels
        self.assertAlmostEqual(out[0, 3], z[:2, 2:5].mean())               # edge: 6 pixels
        self.assertEqual(out.shape, z.shape)

    def test_planes_kept_noise_reduced(self):
        rows, cols = np.indices((20, 20), dtype=float)
        plane = 2.0 * cols - 0.5 * rows + 3.0
        np.testing.assert_allclose(smooth_3x3(plane)[1:-1, 1:-1], plane[1:-1, 1:-1])  # a plane stays a plane
        z = np.random.default_rng(2).normal(size=(200, 200))
        self.assertLess(np.std(smooth_3x3(z)), 0.4 * np.std(z))            # white noise: σ / 3
        self.assertLess(np.std(smooth_3x3(smooth_3x3(z))), np.std(smooth_3x3(z)))  # again: smoother

    def test_pixels_without_data(self):
        z = np.arange(25, dtype=float).reshape(5, 5)
        z[2, 2] = np.nan
        out = smooth_3x3(z)
        self.assertTrue(np.isnan(out[2, 2]))                               # stays without data
        neighbours = z[1:4, 1:4][np.isfinite(z[1:4, 1:4])]
        self.assertAlmostEqual(out[1, 1], np.nanmean(z[0:3, 0:3]))        # left out of the average
        self.assertEqual(np.isnan(out).sum(), 1)
        self.assertEqual(len(neighbours), 8)

    def test_history_step(self):
        self.assertTrue(is_image_step("smooth"))
        self.assertEqual(image_step_text("smooth"), "smoothed (3 × 3)")
        z = noisy()
        np.testing.assert_allclose(apply_history(z, ["smooth", "smooth"]), smooth_3x3(smooth_3x3(z)))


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

    def test_smooth_button_opens_the_smoothed_image_in_a_new_window(self):
        main = self.main
        first = main.add_data_window(image(noisy()))
        APP.processEvents()
        action = main.process_actions["smooth"]
        self.assertIn(action, main.image_toolbar.actions())
        self.assertEqual(main.image_toolbar.widgetForAction(action).toolButtonStyle(),
                         QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.assertFalse(action.icon().isNull())
        self.assertIn("<b>Smooth</b>", action.toolTip())
        self.assertIn("3 × 3", action.toolTip())
        before = len(main.data_windows())
        main.image_toolbar.widgetForAction(action).click()                # at once, no window to fill in
        APP.processEvents()
        self.assertEqual(len(main.data_windows()), before + 1)
        self.assertEqual(first.widget().history, [])                       # the source is not changed
        new = main.data_windows()[-1].widget()
        self.assertEqual(new.dataset.name, "noisy (smoothed)")
        self.assertEqual(new.history, ["smooth"])
        self.assertIn("smoothed (3 × 3)", new.processing_text())
        np.testing.assert_allclose(new.processed_data(), smooth_3x3(first.widget().processed_data()))
        self.assertEqual(new.colormap_name, first.widget().colormap_name)
        state = json.loads(json.dumps(new.view_state()))                   # copied / saved with the window
        self.assertEqual(state["processing"], ["smooth"])
        action.trigger()                                                   # on the new window: smoothed again
        APP.processEvents()
        again = main.data_windows()[-1].widget()
        self.assertEqual(again.dataset.name, "noisy (smoothed) (smoothed)")
        self.assertEqual(again.history, ["smooth", "smooth"])

    def test_disabled_without_an_image(self):
        self.assertFalse(self.main.process_actions["smooth"].isEnabled())


if __name__ == "__main__":
    unittest.main()
