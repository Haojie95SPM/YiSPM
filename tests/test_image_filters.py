# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Gaussian smooth and Matrix convolution (image tools)."""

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
from yispm.gui.image_tools import GaussianSmoothDialog, MatrixConvolutionDialog  # noqa: E402
from yispm.processing import (CONVOLUTION, CONVOLUTION_MATRICES, GAUSSIAN_SMOOTH, apply_history,  # noqa: E402
                                    convolve_matrix, gaussian_smooth, history_key, image_step_text, is_image_step)

ROWS, COLS = 30, 40


def ramp() -> np.ndarray:
    """Rises to the right (2 per pixel) and upwards (3 per pixel); row 0 is the top."""
    rows, cols = np.indices((ROWS, COLS), dtype=float)
    return 2.0 * cols + 3.0 * (ROWS - 1 - rows)


def noisy() -> np.ndarray:
    return np.random.default_rng(4).normal(size=(ROWS, COLS))


def image(z: np.ndarray, name: str = "lattice") -> ImageData:
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=COLS * 1e-10,
                     y_size=ROWS * 1e-10, channels=[Channel(name="Z", unit="m", data=z)])


class GaussianTests(unittest.TestCase):
    def test_weights_and_edges(self):
        z = noisy()
        np.testing.assert_array_equal(gaussian_smooth(z, 0, 0), z)              # no decay: unchanged
        np.testing.assert_allclose(gaussian_smooth(np.full((9, 9), 5.0), 2, 2), 5.0)  # edges: an average
        out = gaussian_smooth(z, 1, 1)
        w = np.exp(-np.arange(-3, 4) ** 2)                                    # 1/e at 1 pixel, kept to 3
        expected = (w[:, None] * w[None, :] * z[7:14, 7:14]).sum() / (w.sum() ** 2)
        self.assertAlmostEqual(out[10, 10], expected)
        big = np.random.default_rng(1).normal(size=(200, 200))
        self.assertLess(np.std(gaussian_smooth(big, 2, 2)), np.std(gaussian_smooth(big, 1, 1)))

    def test_directions_and_missing_data(self):
        stripes = np.tile(np.sin(np.arange(COLS)), (ROWS, 1))                 # varies along x only
        np.testing.assert_allclose(gaussian_smooth(stripes, 0, 3), stripes)    # Y: across the lines: unchanged
        self.assertLess(np.ptp(gaussian_smooth(stripes, 3, 0)[:, 5:-5]), 0.5 * np.ptp(stripes))
        z = noisy()
        z[5, 7] = np.nan
        out = gaussian_smooth(z, 1, 1)
        self.assertTrue(np.isnan(out[5, 7]))                                  # stays without data
        self.assertEqual(int(np.isnan(out).sum()), 1)                         # and no other pixel loses its data


class ConvolutionTests(unittest.TestCase):
    def test_convolution_matrices(self):
        self.assertEqual(list(CONVOLUTION_MATRICES)[4], "Laplacian")
        self.assertEqual(CONVOLUTION_MATRICES["Laplacian"][2], [1, -4, -12, -4, 1])
        self.assertAlmostEqual(np.sum(CONVOLUTION_MATRICES["Smooth_3x3_normalized"]), 1.0)
        self.assertAlmostEqual(np.sum(CONVOLUTION_MATRICES["Smooth_5x5_normalized"]), 1.0)
        self.assertEqual(np.sum(CONVOLUTION_MATRICES["Laplacian"]), 0)

    def test_derivatives_as_named(self):
        """Derivative_x gives dZ/dX, Derivative_y dZ/dY (upwards), Derivative_xy their sum."""
        z = ramp()
        inside = (slice(2, -2), slice(2, -2))
        results = {name: convolve_matrix(z, matrix)[inside] for name, matrix in CONVOLUTION_MATRICES.items()}
        np.testing.assert_allclose(results["Derivative_x (dZ/dX)"], 3 * 2 * 2.0)      # 3 rows × (right − left)
        np.testing.assert_allclose(results["Derivative_y (dZ/dY)"], 3 * 2 * 3.0)      # 3 columns × (up − down)
        np.testing.assert_allclose(results["Derivative_xy (dZ/dX+dZ/dY)"], 2 * 2 * (2.0 + 3.0) + 2 * (2.0 + 3.0))
        np.testing.assert_allclose(results["Identity"], z[inside])
        np.testing.assert_allclose(results["Laplacian"], 0.0, atol=1e-9)              # a plane has no curvature
        np.testing.assert_allclose(results["Smooth_3x3_normalized"], z[inside])
        np.testing.assert_allclose(results["Smooth_3x3"], 9 * z[inside])

    def test_edges_zero_coefficients_and_missing_data(self):
        z = noisy()
        out = convolve_matrix(z, CONVOLUTION_MATRICES["Identity"])
        np.testing.assert_array_equal(out, z)
        constant = np.full((6, 6), 4.0)
        np.testing.assert_allclose(convolve_matrix(constant, CONVOLUTION_MATRICES["Smooth_5x5_normalized"]), 4.0)
        z[10, 10] = np.nan
        out = convolve_matrix(z, CONVOLUTION_MATRICES["Derivative_x (dZ/dX)"])
        self.assertTrue(np.isnan(out[10, 10]))                                # stays without data
        self.assertTrue(np.isfinite(out[8, 10]))                              # two rows up: coefficient 0 there
        self.assertTrue(np.isnan(out[10, 11]))                                # its neighbour on the right uses it
        np.testing.assert_allclose(convolve_matrix(z, [[0, 0, 0], [0, 2, 0], [0, 0, 0]])[0, 0], 2 * z[0, 0])  # 3 × 3

    def test_history_steps(self):
        gauss = {"step": GAUSSIAN_SMOOTH, "x": 1.0, "y": 2.5}
        conv = {"step": CONVOLUTION, "name": "Laplacian", "matrix": CONVOLUTION_MATRICES["Laplacian"]}
        self.assertTrue(is_image_step(gauss) and is_image_step(conv))
        self.assertFalse(is_image_step({"step": GAUSSIAN_SMOOTH, "x": -1, "y": 1}))
        self.assertFalse(is_image_step({"step": CONVOLUTION, "matrix": [[1, 2], [3, 4]]}))
        self.assertEqual(image_step_text(gauss), "Gaussian smooth (decay distance X 1, Y 2.5 points)")
        self.assertEqual(image_step_text(conv), "matrix convolution (Laplacian)")
        hash(history_key([gauss, conv]))                                       # (caches)
        z = noisy()
        np.testing.assert_allclose(apply_history(z, [gauss, conv]),
                                   convolve_matrix(gaussian_smooth(z, 1.0, 2.5), CONVOLUTION_MATRICES["Laplacian"]))


class DialogTests(unittest.TestCase):
    def setUp(self):
        self.store = QtCore.QSettings(os.path.join(SETTINGS_DIR, "dialogs.ini"), QtCore.QSettings.Format.IniFormat)
        self.store.clear()

    def test_gaussian_dialog(self):
        z = noisy()
        dialog = GaussianSmoothDialog(z, "Default", x=2, y=0.5)
        self.assertEqual(dialog.step(), {"step": GAUSSIAN_SMOOTH, "x": 2.0, "y": 0.5})
        dialog.spin_x.setValue(0.0)
        dialog.update_filtered()                                               # (the timer, at once)
        self.assertEqual(dialog.step()["x"], 0.0)
        self.assertFalse(dialog.filtered._image.isNull())
        dialog.btn_create.click()
        self.assertTrue(dialog.create_window)
        dialog.deleteLater()

    def test_matrix_dialog(self):
        dialog = MatrixConvolutionDialog(noisy(), "Default", store=self.store)
        self.assertEqual(dialog.current_name(), "Laplacian")                   # at first, as the user wants
        self.assertEqual(dialog.fields[2][2].text(), "-12")
        self.assertFalse(dialog.btn_save.isEnabled() or dialog.btn_remove.isEnabled())
        dialog.select("Smooth_3x3_normalized")
        self.assertEqual(dialog.fields[1][1].text(), "0.111")
        np.testing.assert_allclose(dialog.matrix[1:4, 1:4], 1 / 9)            # exact, not the text
        dialog.fields[0][0].setText("3")
        dialog.fields[0][0].textEdited.emit("3")                               # typed: a matrix of the user
        self.assertEqual(dialog.current_name(), dialog.USER_DEFINED)
        self.assertTrue(dialog.btn_save.isEnabled())
        self.assertEqual(dialog.matrix[0, 0], 3.0)
        self.assertAlmostEqual(dialog.matrix[1, 1], 1 / 9)
        self.assertTrue(dialog.save("Mine"))
        self.assertEqual(dialog.current_name(), "Mine")
        self.assertNotIn(dialog.USER_DEFINED, dialog.names())
        self.assertTrue(dialog.btn_remove.isEnabled())
        self.assertEqual(dialog.step()["name"], "Mine")
        dialog.deleteLater()
        again = MatrixConvolutionDialog(noisy(), "Default", store=self.store)     # kept for the next times
        self.assertIn("Mine", again.names())
        self.assertEqual(again.current_name(), "Laplacian")
        again.select("Mine")
        self.assertEqual(again.matrix[0, 0], 3.0)
        again.remove()
        self.assertNotIn("Mine", again.names())
        self.assertEqual(json.loads(self.store.value(again.SETTINGS_KEY)), {})
        again.deleteLater()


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

    def run_dialog(self, cls, choose):
        original = cls.exec
        cls.exec = lambda d: (choose(d), QtWidgets.QDialog.DialogCode.Accepted)[-1]
        try:
            yield
        finally:
            cls.exec = original

    def test_buttons_and_results(self):
        main = self.main
        source = main.add_data_window(image(noisy()))
        APP.processEvents()
        for key in ("gaussian_smooth", "matrix_convolution"):
            action = main.process_actions[key]
            self.assertIn(action, main.image_toolbar.actions())
            self.assertEqual(main.image_toolbar.widgetForAction(action).toolButtonStyle(),
                             QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)
            self.assertFalse(action.icon().isNull())
        widget = source.widget()

        def apply(dialog):                                                     # Apply: on the window
            dialog.spin_x.setValue(1.5)
        for _ in self.run_dialog(main_module.GaussianSmoothDialog, apply):
            main.process_actions["gaussian_smooth"].trigger()
        self.assertEqual(widget.history, [{"step": GAUSSIAN_SMOOTH, "x": 1.5, "y": 1.0}])
        self.assertIn("Gaussian smooth", widget.processing_text())
        self.assertEqual(main.settings.value("image/gaussian_x", type=float), 1.5)  # remembered

        before = len(main.data_windows())
        for _ in self.run_dialog(main_module.MatrixConvolutionDialog, lambda d: None):   # OK: the Laplacian
            main.process_actions["matrix_convolution"].trigger()
        APP.processEvents()
        self.assertEqual(len(main.data_windows()), before + 1)                # a new window
        new = main.data_windows()[-1].widget()
        self.assertEqual(new.dataset.name, "lattice (Laplacian)")
        self.assertEqual(new.history[-1]["step"], CONVOLUTION)
        self.assertEqual(new.displayed_quantity()[0], "Z (Laplacian)")
        self.assertEqual(widget.history, [{"step": GAUSSIAN_SMOOTH, "x": 1.5, "y": 1.0}])  # the source unchanged
        state = json.loads(json.dumps(new.view_state()))                       # copied / saved with the window
        self.assertEqual(state["processing"][-1]["matrix"][2], [1, -4, -12, -4, 1])


if __name__ == "__main__":
    unittest.main()
