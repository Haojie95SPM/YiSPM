# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Equalize: the default equalize and a range of heights chosen on the height distribution chart."""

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
from yispm.gui.image_tools import EqualizeDialog, HeightHistogram  # noqa: E402
from yispm.processing import (DEFAULT_EQUALIZE, apply_history, default_equalize,  # noqa: E402
                                    default_equalize_range, equalize_range, image_step_text, is_image_step,
                                    subtract_plane)


def terraces() -> np.ndarray:
    """Two terraces (0 and 1e-10 m) with a little noise: two peaks in the height distribution."""
    rng = np.random.default_rng(3)
    z = np.where(np.arange(60)[None, :] < 30, 0.0, 1e-10) + rng.normal(scale=1e-11, size=(40, 60))
    return np.repeat(z, 1, axis=0)


def image(z: np.ndarray, name: str = "terraces") -> ImageData:
    rows, cols = z.shape
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=cols * 1e-10,
                     y_size=rows * 1e-10, channels=[Channel(name="Z", unit="m", data=z)])


def click(widget: QtWidgets.QWidget, x: float, button=QtCore.Qt.MouseButton.LeftButton, drag_to: float | None = None):
    y = widget.height() / 2
    point = QtCore.QPointF(x, y)
    events = [(QtCore.QEvent.Type.MouseButtonPress, point, button, button)]
    if drag_to is not None:
        point = QtCore.QPointF(drag_to, y)
        events.append((QtCore.QEvent.Type.MouseMove, point, QtCore.Qt.MouseButton.NoButton, button))
    events.append((QtCore.QEvent.Type.MouseButtonRelease, point, button, QtCore.Qt.MouseButton.NoButton))
    for kind, position, which, buttons in events:
        QtWidgets.QApplication.sendEvent(widget, QtGui.QMouseEvent(kind, position, widget.mapToGlobal(position.toPoint()).toPointF(),
                                                                   which, buttons, QtCore.Qt.KeyboardModifier.NoModifier))


class FunctionTests(unittest.TestCase):
    def test_equalize_range(self):
        z = np.array([[0.0, 1.0, 2.0], [3.0, np.nan, 5.0]])
        np.testing.assert_array_equal(equalize_range(z, 1.0, 3.0), [[1.0, 1.0, 2.0], [3.0, np.nan, 3.0]])
        np.testing.assert_array_equal(equalize_range(z, 3.0, 1.0), equalize_range(z, 1.0, 3.0))  # either order
        step = {"step": "equalize_range", "low": 2e-11, "high": 1.2e-10, "unit": "m"}
        self.assertTrue(is_image_step(step))
        self.assertFalse(is_image_step({"step": "equalize_range", "low": "x", "high": 1.0}))
        self.assertEqual(image_step_text(step), "equalized (range 20 pm … 120 pm)")
        self.assertEqual(image_step_text("equalize"), "histogram equalized")  # the default of earlier versions
        np.testing.assert_array_equal(apply_history(z, ["plane", step]), equalize_range(apply_history(z, ["plane"]),
                                                                                         2e-11, 1.2e-10))

    def test_default_equalize_clips_to_the_mean_plus_minus_2_25_sigma(self):
        """The default: heights beyond mean ± 2.25 standard deviations clipped, units kept."""
        z = np.random.default_rng(7).normal(5e-10, 1e-10, size=(200, 200))
        low, high = default_equalize_range(z)
        self.assertAlmostEqual(low, z.mean() - 2.25 * z.std(), delta=1e-22)
        self.assertAlmostEqual(high, z.mean() + 2.25 * z.std(), delta=1e-22)
        out = default_equalize(z)
        np.testing.assert_array_equal(out, np.clip(z, low, high))
        for share in (np.mean(out == low), np.mean(out == high)):           # about 1.2 % at each end
            self.assertAlmostEqual(share, 0.0122, delta=0.003)
        skewed = np.array([[0.0] * 99 + [100.0]])                             # mean − 2.25 σ below the lowest
        self.assertEqual(default_equalize_range(skewed)[0], 0.0)
        self.assertLess(default_equalize_range(skewed)[1], 100.0)
        self.assertEqual(default_equalize_range(np.full((2, 2), np.nan)), (0.0, 1.0))
        holes = z.copy()
        holes[0, :5] = np.nan                                                 # without data: ignored, kept
        self.assertTrue(np.isnan(default_equalize(holes)[0, :5]).all())
        self.assertTrue(np.isfinite(default_equalize_range(holes)).all())

    def test_default_equalize_step(self):
        z = terraces() + np.linspace(0, 1e-10, 60)[None, :]
        self.assertTrue(is_image_step(DEFAULT_EQUALIZE))
        self.assertFalse(is_image_step({"step": "equalize_range", "sigma": -1}))
        self.assertFalse(is_image_step({"step": "equalize_range", "sigma": "x"}))
        self.assertEqual(image_step_text(DEFAULT_EQUALIZE), "equalized (default: mean ± 2.25 σ)")
        np.testing.assert_array_equal(apply_history(z, ["plane", DEFAULT_EQUALIZE]),
                                      default_equalize(subtract_plane(z)))  # the range from the image it gets


class ChartTests(unittest.TestCase):
    def setUp(self):
        self.z = terraces()
        self.chart = HeightHistogram(self.z)
        self.chart.resize(400, 220)
        self.chart.show()
        APP.processEvents()

    def tearDown(self):
        self.chart.close()
        self.chart.deleteLater()

    def test_left_and_right_buttons_move_the_lines(self):
        chart = self.chart
        self.assertEqual(int(chart.counts.sum()), self.z.size)
        self.assertEqual((chart.start, chart.end), (chart.minimum, chart.maximum))
        self.assertFalse(chart.active)                                      # the default equalize
        ranges = []
        chart.range_changed.connect(lambda a, b: ranges.append((a, b)))
        middle = chart.x_of((chart.minimum + chart.maximum) / 2)
        click(chart, middle)                                                 # left: the start (left line)
        self.assertTrue(chart.active)
        self.assertAlmostEqual(chart.start, (chart.minimum + chart.maximum) / 2, delta=(chart.maximum - chart.minimum) / 200)
        self.assertEqual(chart.end, chart.maximum)
        click(chart, chart.x_of(chart.maximum) - 40, QtCore.Qt.MouseButton.RightButton)  # right: the end
        self.assertLess(chart.end, chart.maximum)
        self.assertGreater(chart.end, chart.start)
        before = chart.start
        click(chart, middle, drag_to=middle - 60)                            # dragging moves it along
        self.assertLess(chart.start, before)
        self.assertEqual(ranges[-1], (chart.start, chart.end))
        self.assertAlmostEqual(chart.value_at(chart.x_of(1e-11)), 1e-11, delta=1e-20)
        click(chart, -50)                                                    # outside: held at the end
        self.assertEqual(chart.start, chart.minimum)


class DialogTests(unittest.TestCase):
    def setUp(self):
        self.z = terraces()
        self.dialog = EqualizeDialog(self.z, "Default", unit="m", offset=float(np.nanmin(self.z)))
        self.dialog.resize(480, 560)
        self.dialog.show()
        APP.processEvents()

    def tearDown(self):
        self.dialog.close()
        self.dialog.deleteLater()

    def test_default_then_a_range(self):
        d = self.dialog
        self.assertEqual(d.step(), DEFAULT_EQUALIZE)                         # opens with the default equalize
        self.assertIsNone(d.range())
        chart = d.chart
        default = default_equalize_range(self.z)
        self.assertEqual((chart.start, chart.end), default)                  # the lines at mean ± 2.25 σ
        self.assertFalse(chart.active)
        self.assertIn("Default equalize", d.range_label.text())
        self.assertIn("2.25 standard deviations", d.range_label.text())
        default_picture = d.equalized._image.copy()
        click(chart, chart.x_of(0.5e-10))                                    # start between the terraces
        self.assertEqual(chart.end, default[1])                              # the other line stays
        click(chart, chart.x_of(1.1e-10), QtCore.Qt.MouseButton.RightButton)
        low, high = d.range()
        self.assertAlmostEqual(low, 0.5e-10, delta=(chart.maximum - chart.minimum) / 100)
        self.assertNotEqual(d.equalized._image, default_picture)            # the preview follows
        self.assertIn("Range of heights", d.range_label.text())
        self.assertIn("pm", d.range_label.text())                            # heights relative to the minimum
        step = d.step()
        self.assertEqual((step["step"], step["unit"]), ("equalize_range", "m"))
        np.testing.assert_array_equal(np.clip(self.z, step["low"], step["high"]),
                                      equalize_range(self.z, step["low"], step["high"]))
        d.btn_default.click()                                                # Default equalize: back
        self.assertEqual(d.step(), DEFAULT_EQUALIZE)
        self.assertEqual((chart.start, chart.end), default)
        self.assertFalse(chart.active)
        self.assertEqual(d.equalized._image, default_picture)
        self.assertFalse(d.create_window)
        d.btn_create.click()
        self.assertTrue(d.create_window)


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
        original = main_module.EqualizeDialog.exec
        main_module.EqualizeDialog.exec = lambda d: (choose(d), QtWidgets.QDialog.DialogCode.Accepted)[-1]
        try:
            self.main.process_actions["equalize"].trigger()
        finally:
            main_module.EqualizeDialog.exec = original

    def test_default_in_place_and_range_in_a_new_window(self):
        main = self.main
        source = main.add_data_window(image(terraces()))
        APP.processEvents()
        self.assertIn(main.process_actions["equalize"], main.image_toolbar.actions())
        self.run_dialog(lambda d: None)                                      # OK with the default equalize
        self.assertEqual(source.widget().history, [DEFAULT_EQUALIZE])
        np.testing.assert_allclose(source.widget().processed_data(), default_equalize(terraces()))
        self.assertEqual(source.widget().displayed_quantity(), ("Z", "m"))   # still heights
        self.assertIn("equalized (default: mean ± 2.25 σ)", source.widget().processing_text())
        source.widget().undo_step()

        def range_in_new_window(d):
            d.chart.set_range(0.5e-10, 1.1e-10)
            d._create()
        before = len(main.data_windows())
        self.run_dialog(range_in_new_window)
        self.assertEqual(len(main.data_windows()), before + 1)
        new = main.data_windows()[-1].widget()
        self.assertEqual(new.dataset.name, "terraces (equalized)")
        self.assertEqual(new.history, [{"step": "equalize_range", "low": 0.5e-10, "high": 1.1e-10, "unit": "m"}])
        self.assertAlmostEqual(float(np.nanmin(new.processed_data())), 0.5e-10)
        self.assertEqual(source.widget().history, [])                        # the source is not changed
        self.assertEqual(new.displayed_quantity(), ("Z", "m"))               # still heights
        json.dumps(new.view_state())


if __name__ == "__main__":
    unittest.main()
