# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the image Derivative (conventional) and Derivative advanced (interval, model, direction)."""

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
from yispm.gui.data_windows import ImageWindow  # noqa: E402
from yispm.gui.image_tools import DerivativeAdvancedDialog  # noqa: E402
from yispm.processing import (DERIVATIVE_MODELS, apply_history, derivative_advanced, derivative_x,  # noqa: E402
                                    image_step_text, is_image_step)

MODELS = list(DERIVATIVE_MODELS)


def step(**settings) -> dict:
    return {"step": "derivative_advanced", "interval": "auto", "value": 0, "model": "linear", "direction": "x",
            **settings}


def topography(z: np.ndarray, name: str = "topo") -> ImageData:
    rows, cols = z.shape
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=cols * 1e-10,
                     y_size=rows * 1e-10, channels=[Channel(name="Z", unit="m", data=z)])


class FunctionTests(unittest.TestCase):
    def setUp(self):
        rows, cols = np.indices((20, 30), dtype=float)
        self.rows, self.cols = rows, cols
        self.ramp = 3.0 * cols + 2.0 * rows                   # row 0 is the top of the image

    def test_auto_linear_is_the_conventional_derivative(self):
        rng = np.random.default_rng(1)
        z = rng.normal(size=(12, 17))
        np.testing.assert_allclose(derivative_advanced(z), derivative_x(z))

    def test_every_model_is_exact_on_a_plane(self):
        for model in MODELS:
            for interval, value in (("auto", 0), ("points", 7), ("percent", 30)):
                with self.subTest(model=model, interval=interval):
                    dx = derivative_advanced(self.ramp, interval, value, model, "x")
                    dy = derivative_advanced(self.ramp, interval, value, model, "y")
                    inner = (slice(None), slice(6, -6)) if model == "gaussian" else (slice(None), slice(None))
                    np.testing.assert_allclose(dx[inner], 3.0, atol=1e-9)        # left to right
                    inner_y = (slice(6, -6), slice(None)) if model == "gaussian" else (slice(None), slice(None))
                    np.testing.assert_allclose(dy[inner_y], -2.0, atol=1e-9)     # bottom to top: rows go down

    def test_cubic_fit_is_exact_on_a_cubic(self):
        z = np.tile((self.cols[0] / 10) ** 3, (4, 1))
        exact = 3 * (self.cols[0] / 10) ** 2 / 10
        np.testing.assert_allclose(derivative_advanced(z, "points", 9, "polynomial")[0], exact, atol=1e-9)
        linear = derivative_advanced(z, "points", 9, "linear")[0]
        self.assertGreater(np.abs(linear[5:-5] - exact[5:-5]).max(), 1e-3)  # the straight line is biased there

    def test_a_wider_interval_smooths_the_noise(self):
        rng = np.random.default_rng(2)
        noisy = self.ramp + rng.normal(scale=1.0, size=self.ramp.shape)
        plain = np.std(derivative_x(noisy)[:, 8:-8])
        for model in MODELS:
            with self.subTest(model=model):
                smooth = np.std(derivative_advanced(noisy, "points", 11, model)[:, 8:-8])
                self.assertLess(smooth, plain * 0.8)

    def test_missing_data_and_errors(self):
        z = self.ramp.copy()
        z[5, 10] = np.nan
        out = derivative_advanced(z, "points", 5, "linear")
        self.assertTrue(np.isnan(out[5, 10]))                                # stays without data
        self.assertAlmostEqual(out[5, 11], 3.0)                              # left out of its neighbours' fit
        unscanned = self.ramp.copy()
        unscanned[15:] = np.nan                                              # an interrupted image
        for model in MODELS:
            out = derivative_advanced(unscanned, "points", 5, model)
            self.assertTrue(np.isnan(out[15:]).all())
            self.assertTrue(np.isfinite(out[:15]).all(), model)
        with self.assertRaises(ValueError):
            derivative_advanced(self.ramp, "points", 31)                     # 31 > 30 pixels
        with self.assertRaises(ValueError):
            derivative_advanced(self.ramp, model="spline")

    def test_history_steps(self):
        advanced = step(model="polynomial", interval="points", value=7)
        self.assertTrue(is_image_step(advanced) and is_image_step("plane"))
        self.assertFalse(is_image_step(step(model="spline")) or is_image_step("blur"))
        self.assertEqual(image_step_text(advanced),
                         "derivative advanced along x (cubic fit (Savitzky–Golay), interval 7 points)")
        self.assertEqual(image_step_text(step(interval="percent", value=7.5, direction="y")),
                         "derivative advanced along y (linear fit, interval 7.5 % of the image)")
        np.testing.assert_allclose(apply_history(self.ramp, ["plane", advanced]),
                                   derivative_advanced(apply_history(self.ramp, ["plane"]), "points", 7, "polynomial"))


class WindowTests(unittest.TestCase):
    def setUp(self):
        rows, cols = np.indices((24, 32), dtype=float)
        self.z = (3.0 * cols + 2.0 * rows) * 1e-11
        self.window = ImageWindow(topography(self.z))
        self.window.resize(500, 400)
        self.window.show()
        APP.processEvents()

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()

    def test_window_history_with_settings(self):
        w = self.window
        w.apply_step("plane")
        w.apply_step(step(direction="y", interval="points", value=5, model="gaussian"))
        self.assertEqual(w.processing_text(), "global plane subtracted → derivative advanced along y "
                                              "(gaussian smoothed, interval 5 points)")
        self.assertEqual(w.displayed_quantity()[0], "dZ/dy (per pixel)")
        self.assertFalse(w.relative_z())                                     # a derivative: absolute values
        state = json.loads(json.dumps(w.view_state()))                       # copy / paste, sessions
        other = ImageWindow(topography(self.z, "copy"))
        other.apply_view_state(state)
        self.assertEqual(other.history, w.history)
        np.testing.assert_allclose(other.processed_data(), w.processed_data())
        other.deleteLater()
        with self.assertRaises(ValueError):                                  # 40 points > 32 pixels
            w.apply_step(step(interval="points", value=40))
        self.assertEqual(len(w.history), 2)                                  # the previous steps are kept
        w.undo_step()
        self.assertEqual(w.history, ["plane"])

    def test_dialog(self):
        dialog = DerivativeAdvancedDialog()
        self.assertTrue(dialog.radio_auto.isChecked())
        self.assertFalse(dialog.spin_points.isEnabled())
        self.assertEqual((dialog.spin_percent.value(), dialog.spin_points.value()), (7.0, 36))
        self.assertEqual(dialog.step(), step())
        dialog.radio_points.setChecked(True)
        dialog.model_radios["polynomial"].setChecked(True)
        dialog.direction_radios["y"].setChecked(True)
        self.assertTrue(dialog.spin_points.isEnabled())
        self.assertIn("cubic", dialog.model_help.text())
        self.assertEqual(dialog.step(), step(interval="points", value=36, model="polynomial", direction="y"))
        restored = DerivativeAdvancedDialog("percent", 12.5, 9, "difference", "y")
        self.assertEqual(restored.step(), step(interval="percent", value=12.5, model="difference", direction="y"))
        dialog.deleteLater()
        restored.deleteLater()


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

    def test_tool_bar_and_dialog(self):
        main = self.main
        rows, cols = np.indices((24, 32), dtype=float)
        window = main.add_data_window(topography(3.0 * cols * 1e-11))
        APP.processEvents()
        button = main.derivative_button                                       # one button with a drop-down list
        self.assertIn(button, [main.image_toolbar.widgetForAction(a) for a in main.image_toolbar.actions()])
        self.assertEqual(button.menu().actions(), [main.process_actions["derivative"],
                                                   main.process_actions["derivative_advanced"]])
        self.assertIs(button.defaultAction(), main.process_actions["derivative"])  # the simple one at start
        self.assertEqual(button.toolButtonStyle(), QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)
        for key in ("derivative", "derivative_advanced"):
            action = main.process_actions[key]
            self.assertFalse(action.icon().isNull())
            self.assertTrue(action.isEnabled())
        self.assertEqual(main.process_actions["derivative_advanced"].iconText(), "Derivative advanced")

        main.process_actions["derivative"].trigger()                          # conventional
        self.assertEqual(window.widget().history, ["derivative"])
        original = main_module.DerivativeAdvancedDialog.exec
        main_module.DerivativeAdvancedDialog.exec = lambda d: (d.radio_points.setChecked(True),
                                                               d.spin_points.setValue(9),
                                                               d.model_radios["difference"].setChecked(True),
                                                               QtWidgets.QDialog.DialogCode.Accepted)[-1]
        try:
            main.process_actions["derivative_advanced"].trigger()
        finally:
            main_module.DerivativeAdvancedDialog.exec = original
        self.assertEqual(window.widget().history[-1], step(interval="points", value=9, model="difference"))
        self.assertEqual(main.settings.value("image/derivative_model"), "difference")  # remembered

        warnings = []
        original_warning = main_module.QtWidgets.QMessageBox.warning
        main_module.DerivativeAdvancedDialog.exec = lambda d: (d.radio_points.setChecked(True),
                                                               d.spin_points.setValue(99),
                                                               QtWidgets.QDialog.DialogCode.Accepted)[-1]
        main_module.QtWidgets.QMessageBox.warning = lambda *args: warnings.append(args[2])
        try:
            main.derivative_advanced_dialog()
        finally:
            main_module.DerivativeAdvancedDialog.exec = original
            main_module.QtWidgets.QMessageBox.warning = original_warning
        self.assertEqual(len(window.widget().history), 2)                    # refused, nothing added
        self.assertIn("longer than the image", warnings[0])


if __name__ == "__main__":
    unittest.main()
