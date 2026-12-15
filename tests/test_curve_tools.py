# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the curve tools: Derivative, Curve derivative settings, Merge curves, Show average."""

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

from yispm.core.data import Axis, Channel, SpectrumData  # noqa: E402
from yispm.gui.curve_tools import (CurveDerivativeDialog, CurveSelectionDialog, SubtractCurveDialog,  # noqa: E402
                                   merge_curves, subtract_curves)
from yispm.gui.data_windows import SpectrumWindow, create_data_window  # noqa: E402
from yispm.io import load_file  # noqa: E402
from yispm.processing import (apply_curve_steps, average_curves, curve_step_text, curve_steps_name,  # noqa: E402
                                    interval_derivative, interval_points, process_curves, smooth_average,
                                    smooth_gaussian)

from . import synthetic_files as sf  # noqa: E402

DERIVATIVE = {"step": "derivative", "interval": "auto"}


class DerivativeFunctionTests(unittest.TestCase):
    def test_interval_points(self):
        self.assertEqual(interval_points(100, "auto"), 3)
        self.assertEqual(interval_points(100, "points", 50), 51)   # odd: centred on each point
        self.assertEqual(interval_points(200, "percent", 7), 15)   # 14 -> 15
        self.assertEqual(interval_points(10, "percent", 1), 3)     # at least 3 points

    def test_slope_of_the_fitted_line(self):
        x = np.linspace(-1, 1, 41)
        y = 3 * x ** 2 + 2 * x + 1
        slope = interval_derivative(y, x, 9)
        np.testing.assert_allclose(slope[4:-4], 6 * x[4:-4] + 2, atol=1e-10)  # exact inside (symmetric window)
        self.assertTrue(np.isfinite(slope).all())                           # also at the ends (shorter fits)
        rng = np.random.default_rng(0)
        noisy = 2 * x + rng.normal(0, 0.05, x.size)
        self.assertLess(np.std(interval_derivative(noisy, x, 21)[10:-10] - 2),
                        np.std(interval_derivative(noisy, x, 3)[10:-10] - 2))  # a wider interval smooths
        grid = interval_derivative(np.broadcast_to(2 * x, (3, 2, x.size)), x, 5)  # many spectra at once
        np.testing.assert_allclose(grid, 2.0)
        holes = 2 * x
        holes[[5, 20]] = np.nan
        np.testing.assert_allclose(interval_derivative(holes, x, 5), 2.0)  # NaN left out of the fits
        with self.assertRaises(ValueError):
            interval_derivative(y, x, 43)  # longer than the curve

    def test_steps_units_names_and_texts(self):
        x = np.linspace(-1, 1, 11)
        current = 1e-9 * x ** 2
        first, unit = apply_curve_steps(current, x, [DERIVATIVE], "A", "V")
        self.assertEqual(unit, "S")
        np.testing.assert_allclose(first, np.gradient(current, x))
        second, unit = apply_curve_steps(current, x, [DERIVATIVE, DERIVATIVE], "A", "V")
        self.assertEqual(unit, "S/V")
        np.testing.assert_allclose(second[2:-2], 2e-9, rtol=1e-6)
        self.assertEqual(curve_steps_name("Current", [DERIVATIVE], "Bias"), "d(Current)/d(Bias)")
        self.assertEqual(curve_step_text(DERIVATIVE), "derivative")
        self.assertEqual(curve_step_text({"step": "derivative", "interval": "points", "value": 51}),
                         "derivative (interval 51 points)")
        self.assertEqual(curve_step_text({"step": "derivative", "interval": "percent", "value": 7.0}),
                         "derivative (interval 7 % of the points)")

    def test_invert_and_smooth(self):
        np.testing.assert_allclose(smooth_average(np.array([0, 0, 3.0, 0, 0])), [0, 1, 1, 1, 0])  # 1-1-1
        np.testing.assert_allclose(smooth_average(np.array([2.0, 4.0, 0.0])), [3, 2, 2])  # the ends: 2 points
        np.testing.assert_allclose(smooth_average(np.full((2, 6), 3.0)), 3.0)
        holes = smooth_average(np.array([1.0, np.nan, 3.0, 6.0]))
        self.assertTrue(np.isnan(holes[1]))                                     # NaN stays NaN...
        np.testing.assert_allclose(holes[[0, 2, 3]], [1.0, 4.5, 4.5])           # ...and is left out
        np.testing.assert_allclose(process_curves(np.arange(5.0), np.array([0, 0, 3.0, 0, 0]),
                                                  [{"step": "smooth", "points": 3, "kernel": "average"}])[1],
                                   [0, 1, 1, 1, 0])
        # Windows saved before (no "kernel"): the Gaussian Smooth
        np.testing.assert_allclose(process_curves(np.arange(5.0), np.array([0, 0, 4.0, 0, 0]),
                                                  [{"step": "smooth", "points": 3}])[1], [0, 1, 2, 1, 0])
        np.testing.assert_allclose(smooth_gaussian(np.array([0, 0, 4.0, 0, 0])), [0, 1, 2, 1, 0])  # 1-2-1
        np.testing.assert_allclose(smooth_gaussian(np.full((2, 6), 3.0)), 3.0)  # also at the ends
        holes = smooth_gaussian(np.array([1.0, np.nan, 3.0, 3.0]))
        self.assertTrue(np.isnan(holes[1]))                                     # NaN stays NaN...
        np.testing.assert_allclose(holes[[0, 2, 3]], [1.0, 3.0, 3.0])           # ...and is left out
        x = np.array([-1.0, 0.0, 2.0])
        y = np.array([1.0, 2.0, 5.0])
        new_x, new_y, unit = process_curves(x, y, [{"step": "invert_y"}, {"step": "invert_x"}], "A", "V")
        np.testing.assert_allclose(new_x, [1.0, 0.0, -2.0])
        np.testing.assert_allclose(new_y, [-1.0, -2.0, -5.0])
        self.assertEqual(unit, "A")
        _, slope, _ = process_curves(x, y, [{"step": "invert_x"}, DERIVATIVE], "A", "V")
        np.testing.assert_allclose(slope, -np.gradient(y, x))  # d/dx of the mirrored curve
        with self.assertRaises(ValueError):
            apply_curve_steps(y, x, [{"step": "invert_x"}])     # grids and lines keep their sweep axis
        self.assertEqual(curve_step_text({"step": "smooth", "points": 3, "kernel": "average"}),
                         "smoothed (average of 3 points)")
        self.assertEqual(curve_step_text({"step": "smooth", "points": 3}), "smoothed (Gaussian, 3 points)")
        self.assertEqual(curve_step_text({"step": "invert_y"}), "curve inverted (Y-axis)")

    def test_average_of_curves_on_other_points(self):
        x = np.linspace(0, 1, 11)
        x2 = np.linspace(0.5, 1.5, 21)
        mean_x, mean = average_curves([(x, x), (x, 3 * x), (x2, 2 * x2)])
        np.testing.assert_array_equal(mean_x, x)
        np.testing.assert_allclose(mean[x < 0.5], 2 * x[x < 0.5])  # the third curve starts at 0.5
        np.testing.assert_allclose(mean[x >= 0.5], 2 * x[x >= 0.5])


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

    def window(self, dataset):
        window = create_data_window(dataset)
        if isinstance(window, SpectrumWindow):  # (the synthetic spectrum: its current, not its dI/dV)
            sf.show_current(window)
        window.resize(640, 480)
        window.show()
        APP.processEvents()
        self.windows.append(window)
        return window

    def spectrum(self, name="spec.dat"):
        # Current = V nA (forward), 2V nA (backward), LI Demod 1 X = |V| pA; V = -1 ... 1 V (5 points)
        return load_file(sf.write_nanonis_dat(self.dir / name))[0]


class SpectrumWindowTests(_Windows):
    def test_derivative_steps(self):
        w = self.window(self.spectrum())
        current = w.dataset.channel("Current", "forward")
        w.apply_curve_step(DERIVATIVE)
        x, y, name, unit = w.curve(current)
        np.testing.assert_allclose(y, 1e-9)  # d(V nA)/dV = 1 nS
        self.assertEqual((name, unit), ("d(Current (forward))/d(Bias calc)", "S"))
        self.assertIn("derivative", w.processing_label.text())
        self.assertEqual(w.plot.getAxis("left").labelText, "d(Current)/d(Bias calc)")
        with self.assertRaises(ValueError):  # 51 points on 5-point curves
            w.apply_curve_step({"step": "derivative", "interval": "points", "value": 51})
        self.assertEqual(w.curve_steps, [DERIVATIVE])  # the impossible step was not kept
        state = w.view_state()
        other = self.window(w.dataset)
        other.apply_view_state(state)
        np.testing.assert_allclose(other.curve(current)[1], 1e-9)
        saved, saved_state = w.processed_dataset()
        self.assertEqual(saved.channels[0].name, "d(Current)/d(Bias calc)")
        self.assertEqual(saved_state["curve_steps"], [])  # already applied to the saved data
        w.combo_norm.setCurrentIndex(w.combo_norm.findData("iv"))  # derived current = dI/dV, ÷ (I/V)
        y = w.curve(current)[1]
        np.testing.assert_allclose(y[np.isfinite(y)], 1.0)  # ohmic
        w.undo_curve_step()
        self.assertEqual(w.curve_steps, [])

    def test_invert_and_smooth_in_a_window(self):
        w = self.window(self.spectrum())
        current = w.dataset.channel("Current", "forward")
        x0, y0 = w.curve(current)[:2]
        w.apply_curve_step({"step": "invert_x"})
        w.apply_curve_step({"step": "invert_y"})
        x, y, name, unit = w.curve(current)
        np.testing.assert_allclose(x, -x0)
        np.testing.assert_allclose(y, -y0)
        self.assertEqual((name, unit), ("Current (forward)", "A"))
        rows = [line.split("\t") for line in w.data_text(None, header=False)[0].splitlines()]
        self.assertAlmostEqual(float(rows[0][0]), 1.0)           # the copied x column is mirrored too
        np.testing.assert_allclose(w.norm.sweep, np.sort(-x0))   # normalisation point chosen on the mirror
        self.assertIn("curve inverted (X-axis", w.processing_text())
        w.set_curve_steps([{"step": "smooth", "points": 3, "kernel": "average"}])
        np.testing.assert_allclose(w.curve(current)[1][1:-1], y0[1:-1])  # a straight line stays straight
        w.undo_curve_step()
        np.testing.assert_allclose(w.curve(current)[1], y0)

        path, _ = sf.write_nanonis_3ds(self.dir / "grid.3ds")
        grid = self.window(load_file(path)[0])
        raw = grid.cube().copy()
        grid.apply_curve_step({"step": "invert_y"})
        np.testing.assert_allclose(grid.cube(), -raw, equal_nan=True)
        with self.assertRaises(ValueError):
            grid.apply_curve_step({"step": "invert_x"})
        self.assertEqual(grid.curve_steps, [{"step": "invert_y"}])

    def test_show_average(self):
        w = self.window(self.spectrum())
        self.assertEqual(len(w.shown_channels()), 2)  # Current forward and backward
        self.assertTrue(w.can_average())
        w.set_show_average(True)
        x, mean, unit = w.average_curve()
        np.testing.assert_allclose(mean, 1.5e-9 * x)  # (V + 2V) / 2 nA
        names = [item.name() for item in w.plot.getPlotItem().listDataItems()]
        self.assertIn("Average", names)
        self.assertIn("average of the 2 curves", w.processing_label.text())
        text, description = w.data_text(None, header=True)
        self.assertIn("Average of 2 curves", text.splitlines()[0])
        saved, _ = w.processed_dataset()
        self.assertEqual(saved.channels[2].name, "Average of 2 curves")
        w.channel_list.item(1).setCheckState(QtCore.Qt.CheckState.Unchecked)  # one curve left
        self.assertFalse(w.can_average())
        self.assertIsNone(w.average_curve())
        w.channel_list.item(2).setCheckState(QtCore.Qt.CheckState.Checked)  # A and ... A (LI Demod 1 X is in A)
        self.assertTrue(w.can_average())


class GridAndLineTests(_Windows):
    def test_derivative_of_every_spectrum(self):
        from yispm.io.createc import read_vert_line

        path, _ = sf.write_nanonis_3ds(self.dir / "grid.3ds")
        grid = self.window(load_file(path)[0])
        raw = grid.cube().copy()
        grid.apply_curve_step(DERIVATIVE)
        np.testing.assert_allclose(grid.cube(), np.gradient(raw, grid.v, axis=-1), equal_nan=True)
        self.assertTrue(grid.label().startswith("d(Current"))
        self.assertEqual(grid.unit(), "S")
        self.assertIn("derivative", grid.processing_text())
        grid.set_curve_steps([])
        np.testing.assert_allclose(grid.cube(), raw, equal_nan=True)

        line = self.window(read_vert_line(sf.write_createc_line(self.dir, n=5)))
        before = line.data.copy()
        line.apply_curve_step(DERIVATIVE)
        np.testing.assert_allclose(line.data, np.gradient(before, line.v, axis=1), equal_nan=True)
        self.assertTrue(line.label.startswith("d("))


class SubtractCurveTests(_Windows):
    def test_subtract_a_reference_curve(self):
        """Curve tool bar ▸ Subtract curve (user's wish): on-site − off-site (another window, other Z), forward − backward
        (proposed by itself); the reference interpolated at the curve's X, the X outside it left out."""
        z = np.linspace(0.0, 2.0, 21)
        result = subtract_curves(("on", z, 3 * z), ("off", np.linspace(0.5, 3.0, 6), np.linspace(0.5, 3.0, 6)),
                                 ("Z", "nm"), ("Δf", "Hz"))
        np.testing.assert_allclose(result.x.values, z[z >= 0.5])
        np.testing.assert_allclose(result.channels[0].data, 2 * z[z >= 0.5])
        self.assertEqual([c.name for c in result.channels], ["on − off", "on", "off (reference)"])
        with self.assertRaises(ValueError):
            subtract_curves(("on", z, z), ("off", z + 10, z), ("Z", "nm"), ("Δf", "Hz"))
        dataset = SpectrumData(name="kpfm.dat", source_path=Path("k.dat"), source_format="test",
                               x=Axis(name="Bias", unit="V", values=np.linspace(-1, 1, 11)),
                               channels=[Channel(name="Δf", unit="Hz", data=np.zeros(11), direction="forward"),
                                         Channel(name="Δf", unit="Hz", data=np.ones(11), direction="backward")])
        w = self.window(dataset)
        w.apply_view_state({"shown": [True, True]})
        other_set = SpectrumData(name="offsite.dat", source_path=Path("o.dat"), source_format="test",
                                 x=Axis(name="Bias", unit="V", values=np.linspace(-1, 1, 11)),
                                 channels=[Channel(name="Δf", unit="Hz", data=np.full(11, 3.0))])
        other = self.window(other_set)
        other.apply_view_state({"shown": [True]})
        dialog = SubtractCurveDialog(w, [w, other])
        self.addCleanup(dialog.deleteLater)
        # the reference chosen on the graphs (tiles as Merge curves, user's wish): this window's first
        self.assertEqual(len(dialog.tiles.windows), 2)
        self.assertEqual(dialog.tiles.chosen(), [0])
        self.assertEqual(dialog.combo_reference.currentText(), "Δf (backward)")          # (proposed)
        self.assertEqual(len(dialog.preview.getPlotItem().listDataItems()), 3)          # curve, reference, difference
        difference = dialog.result()
        np.testing.assert_allclose(difference.channels[0].data, -1.0)
        self.assertEqual(difference.channels[0].name, "Δf (forward) − Δf (backward)")
        dialog.tiles.tile(1).setSelected(True)                                         # the other window's graph
        self.assertEqual(dialog.combo_reference.currentText(), "Δf")
        self.assertFalse(dialog.combo_reference.isEnabled())                            # (its only curve)
        np.testing.assert_allclose(dialog.result().channels[0].data, -3.0)
        np.testing.assert_allclose(dialog.preview.getPlotItem().listDataItems()[2].getData()[1], -3.0)
        dialog.tiles.tile(0).setSelected(True)                                         # back: not the curve itself
        self.assertEqual(dialog.combo_reference.currentText(), "Δf (backward)")
        dialog.combo_reference.setCurrentIndex(0)                                      # the curve minus itself
        self.assertFalse(dialog.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).isEnabled())
        self.assertFalse(dialog.label_problem.isHidden())


class DialogTests(unittest.TestCase):
    def test_curve_derivative_settings(self):
        dialog = CurveDerivativeDialog("auto", 7.0, 50)
        self.assertEqual(dialog.windowTitle(), "Curve derivative settings")
        self.assertFalse(dialog.spin_percent.isEnabled())  # only the chosen width is editable
        self.assertEqual(dialog.step(), DERIVATIVE)
        dialog.radio_points.setChecked(True)
        self.assertTrue(dialog.spin_points.isEnabled())
        self.assertEqual(dialog.step(), {"step": "derivative", "interval": "points", "value": 50})
        dialog.radio_percent.setChecked(True)
        dialog.spin_percent.setValue(12.5)
        self.assertEqual(dialog.step(), {"step": "derivative", "interval": "percent", "value": 12.5})
        dialog.deleteLater()


class MainWindowTests(_Windows):
    def setUp(self):
        super().setUp()
        from yispm.gui.main_window import MainWindow

        self.main = MainWindow()
        self.main.resize(1200, 800)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        super().tearDown()

    def test_curve_tool_bar(self):
        main = self.main
        sf.show_current(main.add_data_window(self.spectrum("a.dat")).widget())
        APP.processEvents()
        rows = main.curve_rows.used_rows()                        # (the rows the window's width wants)
        toolbar_texts = [a.iconText() for row in rows for a in row.actions()]
        for text in ("Merge curves", "Show average"):
            self.assertIn(text, toolbar_texts)
        button = main.curve_derivative_button                     # Derivative: one button with a drop-down list
        self.assertIn(button, [row.widgetForAction(a) for row in rows for a in row.actions()])
        self.assertEqual([a.iconText() for a in button.menu().actions()], ["Derivative", "Curve derivative settings"])
        self.assertIs(button.defaultAction(), main.act_curve_derivative)
        self.assertFalse(main.act_merge_curves.isEnabled())  # only one window of curves
        window = main.active_data_window()
        main.act_curve_derivative.trigger()
        self.assertEqual(window.curve_steps, [DERIVATIVE])
        self.assertTrue(main.act_undo_process.isEnabled())
        main.act_undo_process.trigger()  # Undo acts on the curves of a curve window
        self.assertEqual(window.curve_steps, [])
        self.assertTrue(main.act_show_average.isEnabled())
        main.act_show_average.trigger()
        self.assertTrue(window.show_average)
        self.assertTrue(main.act_show_average.isChecked())
        main.settings.setValue("curves/derivative_interval", "points")
        main.settings.setValue("curves/derivative_points", 3)
        self.assertTrue(main.apply_curve_step({"step": "derivative", "interval": "points", "value": 3}))
        self.assertIn("derivative (interval 3 points)", window.processing_text())

    def test_merge_curves(self):
        main = self.main
        for name in ("a.dat", "b.dat"):
            sf.show_current(main.add_data_window(self.spectrum(name)).widget())
        APP.processEvents()
        self.assertTrue(main.act_merge_curves.isEnabled())
        windows = main.spectrum_windows()
        windows[1].apply_curve_step(DERIVATIVE)
        dialog = CurveSelectionDialog(windows, main)
        ok = dialog.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
        self.assertFalse(ok.isEnabled())  # nothing chosen yet
        dialog.tile(0).setSelected(True)
        self.assertFalse(ok.isEnabled())  # at least two
        dialog.select_all()               # "Select all"
        self.assertTrue(ok.isEnabled())
        self.assertEqual(dialog.selected_windows(), windows)
        self.assertFalse(dialog.tile(0).icon().isNull())  # thumbnails of the graphs
        # Black lines between the tiles and around them, all one pixel wide — also on the right and at the bottom
        # (the table's own grid drew its line beside the border there: two pixels, user's report)
        dialog.list.clearSelection()
        dialog.show()
        APP.processEvents()
        picture = dialog.list.grab().toImage()

        def dark_runs(values):
            runs, length = [], 0
            for value in values:
                if value < 80:
                    length += 1
                elif length:
                    runs, length = runs + [length], 0
            return runs + ([length] if length else [])

        width, height = picture.width(), picture.height()
        across = dark_runs(QtGui.QColor(picture.pixel(x, height * 3 // 4)).value() for x in range(width))
        down = dark_runs(QtGui.QColor(picture.pixel(width * 7 // 10, y)).value() for y in range(height))
        self.assertEqual(across, [1] * 6)  # (the border, 4 lines between 5 columns, the border)
        self.assertEqual(down, [1] * 3)    # (the border, the line between the 2 rows, the border)
        dialog.hide()
        self.assertEqual((dialog.list.rowCount(), dialog.list.columnCount()), (2, 5))  # empty tiles fill rows
        self.assertEqual(dialog.list.item(1, 4).flags(), QtCore.Qt.ItemFlag.NoItemFlags)
        dialog.deleteLater()
        merged_window = main.open_merged_curves(windows)
        merged = merged_window.widget()
        self.assertIsInstance(merged, SpectrumWindow)
        self.assertEqual(merged.dataset.name, "Merged Curves")
        self.assertEqual(len(merged.dataset.channels), 4)        # 2 curves from each window
        self.assertEqual(len(merged.shown_channels()), 4)        # all plotted
        self.assertTrue(merged.dataset.channels[0].name.startswith("a.dat: "))
        np.testing.assert_allclose(merged.curve(merged.dataset.channels[2])[1], 1e-9)  # as plotted: derived
        self.assertEqual(merged.dataset.channels[2].meta["Signal"], "d(Current)/d(Bias calc)")
        self.assertEqual(len(main.spectrum_windows()), 3)
        with self.assertRaises(ValueError):
            for channel in range(windows[0].channel_list.count()):
                windows[0].channel_list.item(channel).setCheckState(QtCore.Qt.CheckState.Unchecked)
            merge_curves([windows[0]])  # nothing plotted


if __name__ == "__main__":
    unittest.main()
