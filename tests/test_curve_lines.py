# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Redimension, Average line, Extract line and Curve to image (windows of curves), and of Average
spectrum (grid and line spectroscopy)."""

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

from yispm.core import serialize  # noqa: E402
from yispm.core.data import Axis, Channel, ImageData, SpectrumData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.curve_style import line_style_from_pen  # noqa: E402
from yispm.gui.curve_tools import (CurveSelectionDialog, ExtractLineDialog, RedimensionDialog,  # noqa: E402
                                         average_line, curves_to_image, extracted_line, merge_curves)
from yispm.gui.data_windows import ImageWindow, SpectrumWindow, create_data_window  # noqa: E402
from yispm.io import load_file  # noqa: E402
from yispm.processing import (apply_curve_steps, curve_steps_x, process_curves, redimension,  # noqa: E402
                                    stack_curves)

from . import synthetic_files as sf  # noqa: E402


def curves_dataset(name: str = "set.dat", n: int = 3, points: int = 6) -> SpectrumData:
    """``n`` curves k·x + k (A) against Bias -1 ... 1 V."""
    x = np.linspace(-1.0, 1.0, points)
    return SpectrumData(name=name, source_path=Path(name), source_format="test", x=Axis(name="Bias", unit="V", values=x),
                        channels=[Channel(name=f"Curve {k}", unit="A", data=(k * x + k) * 1e-12) for k in range(n)])


class ProcessingTests(unittest.TestCase):
    def test_redimension(self):
        x = np.linspace(-1.0, 1.0, 5)
        new_x, new_y = redimension(x, 2 * x, 9)
        np.testing.assert_allclose(new_x, np.linspace(-1, 1, 9))
        np.testing.assert_allclose(new_y, 2 * new_x)                       # linear: exactly on the line
        back_x, back_y = redimension(x[::-1], (2 * x)[::-1], 3)            # a backward sweep stays backward
        np.testing.assert_allclose(back_x, [1.0, 0.0, -1.0])
        np.testing.assert_allclose(back_y, [2.0, 0.0, -2.0])
        many = np.vstack([x, -x])                                          # several spectra at once
        np.testing.assert_allclose(redimension(x, many, 3)[1], [[-1, 0, 1], [1, 0, -1]])
        with_nan = np.array([0.0, 1.0, np.nan, 3.0, 4.0])
        np.testing.assert_allclose(redimension(np.arange(5.0), with_nan, 5)[1], with_nan)  # a gap stays a gap
        for bad in (1, 0, 2_000_000):
            with self.assertRaises(ValueError):
                redimension(x, x, bad)

    def test_redimension_step(self):
        x = np.linspace(-1.0, 1.0, 5)
        steps = [{"step": "redimension", "points": 3}, {"step": "invert_x"}]
        new_x, new_y, _unit = process_curves(x, x + 2, steps)
        np.testing.assert_allclose(new_x, [1.0, 0.0, -1.0])
        np.testing.assert_allclose(new_y, [1.0, 2.0, 3.0])
        np.testing.assert_allclose(curve_steps_x(x, steps), new_x)          # the shared axis follows
        with self.assertRaises(ValueError):                                 # grids, lines: fixed sweep axis
            apply_curve_steps(x, x, [{"step": "redimension", "points": 3}])

    def test_stack_curves(self):
        x = np.linspace(0.0, 1.0, 5)
        grid, rows, interpolated = stack_curves([(x, x), (x[::-1], (2 * x)[::-1])])  # forward + backward
        self.assertFalse(interpolated)
        np.testing.assert_allclose(grid, x)
        np.testing.assert_allclose(rows, [x, 2 * x])                        # both on rising x
        other = np.linspace(0.5, 1.5, 3)
        grid, rows, interpolated = stack_curves([(x, x), (other, other)])   # different x values
        self.assertTrue(interpolated)
        np.testing.assert_allclose(grid, [0.0, 0.375, 0.75, 1.125, 1.5])
        np.testing.assert_allclose(rows[0, :3], grid[:3])
        np.testing.assert_allclose(rows[1, 2:], grid[2:])
        self.assertTrue(np.isnan(rows[0, 3:]).all() and np.isnan(rows[1, :2]).all())  # not measured there
        uneven = np.array([0.0, 0.1, 0.5, 1.0])
        grid, rows, interpolated = stack_curves([(uneven, uneven), (uneven, -uneven)])
        self.assertTrue(interpolated)                                       # pixels need even steps
        np.testing.assert_allclose(np.diff(grid), np.diff(grid)[0])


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

    def window(self, dataset=None, shown=None):
        dataset = dataset or curves_dataset()
        window = create_data_window(dataset)
        if shown is not None:
            window.apply_view_state({"shown": shown})
        window.resize(640, 480)
        window.show()
        APP.processEvents()
        self.windows.append(window)
        return window


class WindowTests(_Windows):
    def test_redimension_in_a_window_of_curves(self):
        w = self.window(load_file(sf.write_nanonis_dat(self.dir / "spec.dat"))[0])  # 5 points
        w.apply_curve_step({"step": "redimension", "points": 9})
        for _label, x, y, _unit in w.plotted_curves(w.plot):
            self.assertEqual((len(x), len(y)), (9, 9))
        np.testing.assert_allclose(w.x_values(), np.linspace(-1, 1, 9))
        self.assertIn("redimensioned (9 points)", w.processing_text())
        text, _ = w.data_text(w.plot, header=False)
        self.assertEqual(len(text.strip().splitlines()), 9)                 # one row per new point
        w.norm.apply_state({"normalisation": w.norm.combo.findData("iv")})  # the current is redimensioned too
        self.assertEqual(w.normalisation(), "iv")
        self.assertTrue(all(len(x) == len(y) == 9 for _, x, y, _ in w.plotted_curves(w.plot)))
        w.norm.apply_state({"normalisation": 0})
        dataset, state = w.processed_dataset()                              # saved as plotted
        self.assertEqual(len(dataset.channels[0].data), 9)
        self.assertEqual(len(dataset.channels[0].x), 9)
        w.undo_curve_step()
        self.assertEqual(len(w.plotted_curves(w.plot)[0][1]), 5)

    def test_redimension_dialog(self):
        dialog = RedimensionDialog([700])
        self.assertEqual(dialog.edit_current.text(), "700")
        self.assertFalse(dialog.edit_current.isEnabled())
        self.assertEqual(dialog.points(), 700)
        dialog.spin_points.setValue(350)
        self.assertEqual(dialog.step(), {"step": "redimension", "points": 350})
        several = RedimensionDialog([300, 700])
        self.assertEqual(several.edit_current.text(), "300 … 700")
        self.assertEqual(several.points(), 700)
        dialog.deleteLater()
        several.deleteLater()

    def test_average_line(self):
        w = self.window(shown=[True, True, True])
        data = average_line(w)
        self.assertEqual(data.name, "set.dat (average line)")
        x = np.linspace(-1.0, 1.0, 6)
        np.testing.assert_allclose(data.channels[0].data, (x + 1) * 1e-12)   # mean of 0, 1, 2 × (x + 1)
        self.assertEqual(data.channels[0].label, "Signal (average)")
        self.assertEqual(data.info["Curves averaged"], 3)
        with self.assertRaises(ValueError):
            average_line(self.window(shown=[True, False, False]))           # one curve only

    def test_extract_line(self):
        w = self.window(shown=[False, True, True])
        w.set_show_average(True)
        data = extracted_line(w, 1)
        self.assertEqual(data.name, "set.dat (line 1)")
        np.testing.assert_allclose(data.channels[0].data, (2 * w.dataset.x.values + 2) * 1e-12)
        self.assertEqual(data.channels[0].meta["Signal"], "Curve 2")
        average = extracted_line(w, 2)                                      # the average is the last line
        np.testing.assert_allclose(average.channels[0].data, (1.5 * w.dataset.x.values + 1.5) * 1e-12)

        opened = []
        dialog = ExtractLineDialog(w, opened.append)
        self.assertEqual(dialog.combo_line.count(), 3)
        self.assertTrue(dialog.combo_line.itemText(0).startswith("Line 0: Curve 1"))
        dialog.combo_line.setCurrentIndex(1)
        colour = dialog.pens[1].color()
        self.assertEqual(dialog.btn_colour.colour, (colour.red(), colour.green(), colour.blue()))
        dialog.btn_colour.set_colour((10, 20, 30))
        dialog.extract()
        dialog.radio_all.setChecked(True)
        self.assertFalse(dialog.combo_line.isEnabled())
        dialog.extract()                                                    # stays open: extract again
        (one,), every = opened
        self.assertEqual(one[0], 1)
        self.assertEqual(one[1].color(), QtGui.QColor(10, 20, 30))
        self.assertEqual([k for k, _pen in every], [0, 1, 2])
        self.assertEqual(line_style_from_pen(one[1]).colour, (10, 20, 30))
        dialog.deleteLater()

    def test_curve_to_image(self):
        w = self.window(shown=[True, True, True])
        w.set_show_average(True)                                            # not a row of the image
        image = curves_to_image(w)
        self.assertIsInstance(image, ImageData)
        self.assertEqual(image.shape, (3, 6))
        data = image.channels[0].data
        x = w.dataset.x.values
        np.testing.assert_allclose(data[-1], 0 * x)                         # bottom row: the first curve
        np.testing.assert_allclose(data[0], (2 * x + 2) * 1e-12)            # top row: the last one
        x_axis, y_axis = image.axes
        self.assertEqual((x_axis.name, x_axis.unit, y_axis.name), ("Bias", "V", "Line"))
        np.testing.assert_allclose(y_axis.values, [0, 1, 2])
        mixed = curves_dataset()
        mixed.channels[2].unit = "V"
        with self.assertRaises(ValueError) as error:
            curves_to_image(self.window(mixed, shown=[True, True, True]))
        self.assertIn("different units (A, V)", str(error.exception))
        restored, _extra = serialize.from_bytes(serialize.to_bytes(image))  # saved with its axes
        np.testing.assert_allclose(restored.axes[0].values, x_axis.values)
        self.assertEqual(restored.axes[1].name, "Line")

    def test_image_window_of_curves(self):
        w = self.window(shown=[True, True, True])
        view = create_data_window(curves_to_image(w))
        self.windows.append(view)
        view.resize(640, 480)
        view.show()
        APP.processEvents()
        self.assertIsInstance(view, ImageWindow)
        self.assertFalse(view.plot.plot.vb.state["aspectLocked"])           # V against Line
        x0, y0, width, height = view.plot.extent
        self.assertAlmostEqual(x0, -1.2)                                    # pixel centres at the Bias values
        self.assertAlmostEqual(width, 2.4)
        self.assertAlmostEqual(y0, -0.5)
        self.assertEqual(view.plot.labels["x"], ("Bias", "V"))
        self.assertEqual(view.plot.labels["y"], ("Line", ""))
        self.assertIn("Line 0 … 2", view.windowTitle())
        view._on_hover((0.2, 0.1, 2, 3, 1.0))                               # bottom row, 4th column
        self.assertIn("Line = 0", view.readout.text())
        self.assertIn("Bias = 200 mV", view.readout.text())
        view.apply_step("plane")                                            # image processing works on it
        self.assertEqual(view.processed_data().shape, (3, 6))


class SelectionOrderTests(_Windows):
    def test_merged_in_the_order_clicked_and_imaged_in_that_order(self):
        first = self.window(curves_dataset("a.dat", n=1), shown=[True])
        second = self.window(curves_dataset("b.dat", n=2), shown=[False, True])
        dialog = CurveSelectionDialog([first, second])
        dialog.tile(1).setSelected(True)                                    # b first, then a
        dialog.tile(0).setSelected(True)
        self.assertEqual(dialog.selected_windows(), [second, first])
        self.assertTrue(dialog.tile(1).text().startswith("1. "))
        self.assertTrue(dialog.tile(0).text().startswith("2. "))
        dialog.tile(1).setSelected(False)                                   # left out: a is now the first
        self.assertEqual(dialog.selected_windows(), [first])
        self.assertTrue(dialog.tile(0).text().startswith("1. "))
        dialog.tile(1).setSelected(True)
        merged = merge_curves(dialog.selected_windows())
        self.assertEqual([c.name for c in merged.channels], ["a.dat: Curve 0", "b.dat: Curve 1"])
        dialog.deleteLater()
        image = curves_to_image(self.window(merged, shown=[True, True]))
        x = merged.x.values
        np.testing.assert_allclose(image.channels[0].data[-1], 0 * x)       # Line 0 (bottom): a.dat
        np.testing.assert_allclose(image.channels[0].data[0], (x + 1) * 1e-12)


class MainWindowTests(_Windows):
    def setUp(self):
        super().setUp()
        self.main = main_module.MainWindow()
        self.main.resize(1200, 760)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        super().tearDown()

    def test_actions_and_new_windows(self):
        main = self.main
        source = main.add_data_window(curves_dataset())
        source.widget().apply_view_state({"shown": [True, True, True]})
        main._update_curve_actions()
        for action in (main.act_redimension, main.act_average_line, main.act_extract_line, main.act_curve_to_image):
            self.assertTrue(action.isEnabled(), action.text())
            self.assertIn(action, main.curve_toolbar.actions())
            self.assertFalse(action.icon().isNull())

        original = main_module.RedimensionDialog.exec
        main_module.RedimensionDialog.exec = lambda d: (d.spin_points.setValue(11),
                                                        QtWidgets.QDialog.DialogCode.Accepted)[-1]
        try:
            main.redimension_dialog()
        finally:
            main_module.RedimensionDialog.exec = original
        self.assertEqual(source.widget().curve_steps, [{"step": "redimension", "points": 11}])
        source.widget().undo_curve_step()

        average = main.open_average_line()
        self.assertEqual(average.widget().dataset.name, "set.dat (average line)")
        self.assertEqual(average.widget().plot.curve_style.lines[0].colour, (0, 0, 0))  # black, as Show average

        main.mdi.setActiveSubWindow(source)
        pen = QtGui.QPen(QtGui.QColor(10, 120, 30), 2.0, QtCore.Qt.PenStyle.DashLine)
        extracted = main.open_extracted_lines(source.widget(), [(2, pen)])
        self.assertEqual(extracted[0].widget().dataset.name, "set.dat (line 2)")
        line = extracted[0].widget().plot.curve_style.lines[0]
        self.assertEqual((line.colour, line.style, line.width), ((10, 120, 30), "dash", 2.0))

        main.mdi.setActiveSubWindow(source)
        image = main.open_curve_to_image()
        self.assertIsInstance(image.widget(), ImageWindow)
        self.assertEqual(main.active_data_window().dataset.name, "set.dat (curves to image)")
        main._update_tool_context()
        self.assertTrue(main.image_toolbar.isVisible())                    # image tools for the new image

        grid_like = main.add_data_window(load_file(sf.write_nanonis_3ds(self.dir / "grid.3ds")[0])[0])
        main._update_curve_actions()                                        # grids: their map is the image
        for action in (main.act_redimension, main.act_average_line, main.act_extract_line, main.act_curve_to_image):
            self.assertFalse(action.isEnabled(), action.text())
        self.assertIsNotNone(grid_like)

    def test_average_spectrum_of_a_grid_and_a_line(self):
        """Average spectrum (grid and line spectroscopy, user's wish): the mean of every spectrum, as displayed."""
        main = self.main
        main.add_data_window(curves_dataset())
        main._update_curve_actions()
        self.assertFalse(main.act_average_spectrum.isEnabled())             # a window of curves: no
        for toolbar in (main.image_toolbar, main.curve_toolbar):            # whichever part of the window is clicked
            self.assertIn(main.act_average_spectrum, toolbar.actions())
        self.assertFalse(main.act_average_spectrum.icon().isNull())

        grid = main.add_data_window(load_file(sf.write_nanonis_3ds(self.dir / "grid.3ds")[0])[0]).widget()
        main._update_curve_actions()
        self.assertTrue(main.act_average_spectrum.isEnabled())
        spectra, label, unit = grid.displayed_spectra()
        self.assertEqual(spectra.shape, (grid.dataset.shape[0] * grid.dataset.shape[1], len(grid.v)))
        average = main.open_average_spectrum().widget()
        self.assertIsInstance(average, SpectrumWindow)
        self.assertEqual(average.dataset.name, f"{grid.dataset.name} (average spectrum)")
        channel = average.dataset.channels[0]
        self.assertEqual((channel.name, channel.unit), (label, unit))
        measured = np.isfinite(spectra).any(axis=1)
        self.assertTrue(0 < measured.sum() < len(spectra))                   # this grid has points without data...
        np.testing.assert_allclose(channel.data, np.mean(spectra[measured], axis=0))  # ...left out of the average
        np.testing.assert_allclose(average.dataset.x.values, grid.v)
        self.assertEqual(average.dataset.info["Spectra averaged"], measured.sum())
        self.assertEqual(average.plot.curve_style.lines[0].colour, (0, 0, 0))  # black, as Average line

        main.mdi.setActiveSubWindow(grid.parentWidget())
        grid.apply_curve_step({"step": "invert_y"})                         # as displayed: with the processing
        inverted = main.open_average_spectrum().widget().dataset.channels[0].data
        np.testing.assert_allclose(inverted, -channel.data)

        from yispm.io.createc import read_vert_line
        line = main.add_data_window(read_vert_line(sf.write_createc_line(self.dir, n=5))).widget()
        main._update_curve_actions()
        self.assertTrue(main.act_average_spectrum.isEnabled())
        average = main.open_average_spectrum().widget()
        np.testing.assert_allclose(average.dataset.channels[0].data, np.mean(line.data, axis=0))
        self.assertEqual(average.dataset.info["Spectra averaged"], 5)


if __name__ == "__main__":
    unittest.main()
