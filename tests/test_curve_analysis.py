# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Zoom, Measure two points, Measure and the 1D Fourier transform of curve windows."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
import pyqtgraph as pg  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Axis, Channel, SpectrumData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.curve_tools import (NEUTRAL_CONTRAST, AxisRecalibration, CurveMeasurement,  # noqa: E402
                                         CurvePointer, CurveSelectionDialog, FourierDialog, contrast_colour,
                                         curve_colours, RecalibrateDialog, measurement_text, recalibrated_curves,
                                         units_differ, zoomed_curves)
from yispm.gui.data_windows import SpectrumWindow, create_data_window  # noqa: E402
from yispm.io import load_file  # noqa: E402
from yispm.processing import fourier_amplitude, fourier_peak, integral_between, profile_info  # noqa: E402

from . import synthetic_files as sf  # noqa: E402


def sine_spectrum(period: float = 0.25, amplitude: float = 2e-12, offset: float = 5e-12) -> SpectrumData:
    x = np.linspace(-1.0, 1.0, 201)
    y = offset + amplitude * np.sin(2 * np.pi * x / period)
    return SpectrumData(name="sine.dat", source_path=Path("sine.dat"), source_format="test",
                        x=Axis(name="Bias", unit="V", values=x), channels=[Channel(name="dIdV", unit="A", data=y)])


class FunctionTests(unittest.TestCase):
    def test_profile_info(self):
        x = np.linspace(0, 2, 5)
        info = profile_info(x, 3 * x + 1)
        self.assertAlmostEqual(info["average"], 4.0)
        self.assertAlmostEqual(info["max_height"], 6.0)
        self.assertAlmostEqual(info["slope"], 3.0)
        self.assertAlmostEqual(info["roughness"], np.std(3 * x + 1))

    def test_fourier_amplitude_and_peak(self):
        ds = sine_spectrum()
        k, amplitude = fourier_amplitude(ds.x.values[:-1], ds.channels[0].data[:-1])  # whole periods
        self.assertAlmostEqual(k[0], 0.0)
        self.assertAlmostEqual(amplitude[0], 5e-12, delta=1e-15)          # k = 0: the average
        peak_k, peak = fourier_peak(k, amplitude)
        self.assertAlmostEqual(peak_k, 2 * np.pi / 0.25, delta=k[1])      # k = 2π / period
        self.assertAlmostEqual(peak, 2e-12, delta=1e-14)                  # the sine's amplitude
        step = ds.x.values[1] - ds.x.values[0]
        self.assertAlmostEqual(k[-1], np.pi / step, delta=k[1])           # up to π / Δx
        uneven = np.sort(np.random.default_rng(0).uniform(-1, 1, 300))
        k2, a2 = fourier_amplitude(uneven, np.sin(2 * np.pi * uneven / 0.25))  # resampled evenly
        self.assertAlmostEqual(fourier_peak(k2, a2)[0], 2 * np.pi / 0.25, delta=2 * k2[1])
        with self.assertRaises(ValueError):
            fourier_amplitude([1.0], [2.0])

    def test_integral_and_text(self):
        x = np.linspace(0, 1, 11)
        self.assertAlmostEqual(integral_between(x, 2 * x, 0.0, 1.0), 1.0)
        self.assertAlmostEqual(integral_between(x, 2 * x, 1.0, 0.0), -1.0)
        self.assertAlmostEqual(integral_between(x, 2 * x, 0.25, 0.75), 0.5)
        text = measurement_text([(-0.81, 1.9e-12), (0.403, 0.2e-12)], 0.414e-12, "V", "A")
        self.assertIn("ΔX = 1.213 V", text)
        self.assertIn("ΔY = -1.7 pA", text)
        self.assertIn("Area: 0.414 V·pA", text)
        self.assertNotIn("P1", text)                     # the points themselves: not written (the user's wish)
        self.assertNotIn("P2", text)

    def test_contrast_colours(self):
        for curve in ((0, 120, 200), (200, 40, 40), (30, 160, 40), (230, 200, 0)):  # blue, red, green, yellow
            colour = contrast_colour(QtGui.QColor(*curve))
            hue = QtGui.QColor(*curve).hsvHueF()
            self.assertAlmostEqual(min(abs(colour.hsvHueF() - hue), 1 - abs(colour.hsvHueF() - hue)), 0.5, delta=0.01)
            self.assertLessEqual(colour.lightnessF(), 0.5)                     # seen on the white graph too
        self.assertEqual(contrast_colour(QtGui.QColor(0, 120, 200)).hsvHue() // 10, 2)  # blue → orange
        for grey in ((0, 0, 0), (128, 128, 128)):
            self.assertEqual(contrast_colour(QtGui.QColor(*grey)), NEUTRAL_CONTRAST)


class RecalibrationTests(unittest.TestCase):
    def test_axis_recalibration(self):
        cal = AxisRecalibration(factor=2.0, offset=1.0, source_unit="pA", unit="pA")
        values, unit = cal.apply(np.array([3e-12, -1e-12]))
        np.testing.assert_allclose(values, [7e-12, -1e-12])  # 3 pA × 2 + 1 = 7 pA
        self.assertEqual(unit, "A")
        values, unit = AxisRecalibration(1.0, 0.0, "V", "a.u.").apply(np.array([0.5]))
        self.assertEqual((float(values[0]), unit), (0.5, "a.u."))  # any unit: the numbers as typed
        self.assertTrue(AxisRecalibration(1000.0, 0.0, "V", "mV").is_identity())  # 1 V = 1000 mV
        self.assertFalse(AxisRecalibration(1.0, 0.0, "mV", "V").is_identity())    # 1 mV read as 1 V
        self.assertEqual(AxisRecalibration(2.0, -0.5, "V", "mV").text(), "× 2 − 0.5 (V → mV)")
        curves = [("LI (forward)", np.array([-1.3, 1.0]), np.array([1e-12, 9e-12]), "A")]
        data = recalibrated_curves("spec.dat", Path("spec.dat"), curves, ("Bias", "V"),
                                   AxisRecalibration(1000.0, 0.0, "V", "mV"), AxisRecalibration(1.0, 0.0, "pA", "pA"))
        self.assertEqual(data.name, "spec.dat (recalibrated)")
        np.testing.assert_allclose(data.channels[0].x, [-1.3, 1.0])  # in mV (× 1000): the same quantity
        relabelled = recalibrated_curves("spec.dat", Path("spec.dat"), curves, ("Bias", "V"),
                                         AxisRecalibration(1.0, 0.0, "V", "mV"), AxisRecalibration())
        np.testing.assert_allclose(relabelled.channels[0].x, [-1.3e-3, 1e-3])  # the numbers, now in mV
        self.assertEqual(data.channels[0].meta["Signal"], "LI")
        self.assertFalse(units_differ(["pA", "A", "nA"]))  # one quantity, other prefixes
        self.assertTrue(units_differ(["A", "V"]))

    def test_dialog_fields_follow_each_other(self):
        dialog = RecalibrateDialog(("Bias", "V", -1.3, 1.0), ("LI", "A", -0.002e-12, 9.543e-12))
        page = dialog.page_x
        self.assertEqual(page.source_unit, "V")
        self.assertEqual((page.edit_amplitude.text(), page.edit_high.text(), page.edit_low.text()),
                         ("2.3", "1", "-1.3"))
        page.edit_factor.setText("2")
        page.edit_offset.setText("0.5")
        page.edit_factor.editingFinished.emit()
        self.assertEqual((page.edit_amplitude.text(), page.edit_high.text(), page.edit_low.text()),
                         ("4.6", "2.5", "-2.1"))
        page.edit_high.setText("1")                 # type the new ends: factor and offset follow
        page.edit_low.setText("-1.3")
        page.edit_low.editingFinished.emit()
        self.assertEqual((page.edit_factor.text(), page.edit_offset.text()), ("1", "0"))
        page.edit_amplitude.setText("23")           # a new amplitude: a new factor
        page.edit_amplitude.editingFinished.emit()
        self.assertEqual(page.edit_factor.text(), "10")
        page.combo_unit.setCurrentText("mV")        # the same quantity in mV: numbers × 1000
        self.assertEqual(page.edit_factor.text(), "10000")
        x_cal, y_cal = dialog.recalibrations()
        np.testing.assert_allclose(x_cal.apply(np.array([1.0]))[0], [10.0])  # 1 V × 10 = 10 V (= 10000 mV)
        self.assertEqual(dialog.page_y.source_unit, "pA")
        self.assertTrue(y_cal.is_identity())
        dialog.deleteLater()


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

    def window(self, dataset=None):
        # Current = V nA (forward), 2V nA (backward); V = -1 ... 1 V (5 points) — the curves shown
        synthetic = dataset is None
        dataset = dataset or load_file(sf.write_nanonis_dat(self.dir / "spec.dat"))[0]
        window = create_data_window(dataset)
        if synthetic:
            sf.show_current(window)
        window.resize(640, 480)
        window.show()
        APP.processEvents()
        self.windows.append(window)
        return window


class WindowTests(_Windows):
    def test_measure_two_points(self):
        w = self.window()
        measurement = CurveMeasurement(w, w.plot)
        self.assertIs(w.measurement, measurement)
        first, second = measurement.lines
        first.setValue(0.0)
        second.setValue(1.0)
        text = w.readout.text()
        self.assertIn("ΔX = 1 V", text)
        self.assertIn("ΔY = 1 nA", text)                 # Current (forward) = V nA
        self.assertIn("Area: 0.5 V·nA", text)
        self.assertIn("on Current (forward)", text)      # two curves: the first one is measured
        w._on_hover(w.plot.getPlotItem().vb.sceneBoundingRect().center())
        self.assertEqual(w.readout.text(), text)         # hovering does not hide the measurement
        w.channel_list.item(2).setCheckState(QtCore.Qt.CheckState.Checked)  # drawn again
        self.assertTrue(first.scene() is w.plot.scene())  # the lines stay
        names = [item.name() for item in w.plot.getPlotItem().listDataItems()]
        self.assertEqual(len(names), 3)                  # (the marks are not curves)
        first.setValue(-5.0)                              # held inside the curve
        self.assertGreaterEqual(first.value(), -1.0)
        measurement.remove()
        self.assertIsNone(w.measurement)
        self.assertIsNone(first.scene())

    def test_measure_a_point(self):
        w = self.window()                                   # Current (forward) = V nA, (backward) = 2V nA
        pointer = CurvePointer(w)
        self.assertIs(w.measurement, pointer)
        box = w.plot.getPlotItem().vb
        scene = lambda x, y: box.mapViewToScene(QtCore.QPointF(x, y))  # noqa: E731

        class Click:  # a left click on the graph (what pyqtgraph's scene gives)
            def __init__(self, position):
                self.position = position

            def button(self):
                return QtCore.Qt.MouseButton.LeftButton

            def scenePos(self):
                return self.position

        pointer._moved(w.plot, scene(0.45, 0.4e-9))         # nearest: (0.5 V, 0.5 nA) of the forward curve
        self.assertEqual(pointer._point, (0, 3))
        cross, values, guides = pointer._items[w.plot]
        forward, backward = curve_colours(w.plot)
        self.assertEqual(cross.opts["pen"].color(), contrast_colour(forward))  # standing out on that curve
        self.assertEqual(values.border.color(), contrast_colour(forward))
        np.testing.assert_allclose([v[0] for v in cross.getData()], [0.5, 0.5e-9])
        (x0, _x1), (y0, _y1) = box.viewRange()
        guide_x, guide_y = guides.getData()                 # dashed, from the left and bottom axes to the point
        np.testing.assert_allclose(guide_x, [x0, 0.5, 0.5])
        np.testing.assert_allclose(guide_y, [0.5e-9, 0.5e-9, y0])
        self.assertEqual(values.textItem.toPlainText(), "500 mV, 500 pA")
        self.assertIn("Bias calc = 500 mV   Current (forward) = 500 pA   (point 4 of 5)", w.readout.text())
        pointer._moved(w.plot, scene(0.5, 0.9e-9))          # nearer the backward curve (1 nA)
        self.assertEqual(pointer._point, (1, 3))
        self.assertEqual(cross.opts["pen"].color(), contrast_colour(backward))  # its colour follows the curve
        pointer._clicked(w.plot, Click(scene(0.5, 0.9e-9)))  # fixed
        self.assertTrue(pointer.fixed)
        self.assertIn("fixed", w.readout.text())
        pointer._moved(w.plot, scene(-1.0, -1e-9))          # the mouse no longer moves it
        self.assertEqual(pointer._point, (1, 3))
        w._on_hover(scene(0.0, 0.0))
        self.assertIn("Current (backward) = 1 nA", w.readout.text())  # hovering does not hide it
        pointer._clicked(w.plot, Click(scene(-1.0, -1e-9)))  # follows the mouse again
        self.assertFalse(pointer.fixed)
        self.assertEqual(pointer._point, (0, 0))
        names = [item.name() for item in w.plot.getPlotItem().listDataItems()]
        self.assertEqual(len(names), 2)                     # (the marks are not curves)
        box.setXRange(-1.2, 0.8, padding=0)                 # the view moves: the dashed lines follow
        np.testing.assert_allclose(guides.getData()[0], [-1.2, -1.0, -1.0])
        pointer.remove()
        self.assertIsNone(w.measurement)
        self.assertIsNone(cross.scene())
        self.assertEqual(w.readout.text(), " ")

    def test_zoomed_curves(self):
        w = self.window()
        zoom = zoomed_curves(w, w.plot, (0.6, -0.6))
        self.assertEqual(zoom.name, "spec.dat (zoom)")
        self.assertEqual(len(zoom.channels), 2)
        np.testing.assert_allclose(zoom.channels[0].x, [-0.5, 0.0, 0.5])
        np.testing.assert_allclose(zoom.channels[0].data, [-0.5e-9, 0.0, 0.5e-9])
        self.assertEqual(zoom.channels[0].meta["Signal"], "Current")
        with self.assertRaises(ValueError):
            zoomed_curves(w, w.plot, (5.0, 6.0))

    def test_fourier_dialog(self):
        w = self.window(sine_spectrum())
        dialog = FourierDialog(w, w.plot)
        self.assertEqual(dialog.info_labels["average"].text(), "Average (pA):")
        self.assertAlmostEqual(float(dialog.info_fields["average"].text()), 5.0, places=2)
        self.assertEqual(dialog.info_labels["slope"].text(), "Average slope (pA/V):")
        self.assertEqual(dialog.plot.getAxis("bottom").labelText, "k (rad/V)")
        dialog.chk_maximum.setChecked(True)
        self.assertIn("period = 25", dialog.label_maximum.text())  # ≈ 0.25 V = 250 mV (one k step)
        dataset = dialog.dataset()
        self.assertEqual(dataset.name, "sine.dat (FFT)")
        self.assertEqual((dataset.x.name, dataset.x.unit), ("k", "rad/V"))
        self.assertEqual(dataset.channels[0].unit, "A")
        dialog.deleteLater()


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

    def test_recalibrate_one_and_several_windows(self):
        main = self.main
        first = main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / "a.dat"))[0])
        second = main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / "b.dat"))[0])
        for window in (first, second):
            sf.show_current(window.widget())
        APP.processEvents()
        self.assertTrue(main.act_recalibrate.isEnabled() and main.act_multi_recalibrate.isEnabled())
        self.assertEqual(main.curve_recalibrate_button.menu().actions(),  # one drop-down button in the tool bar
                         [main.act_recalibrate, main.act_multi_recalibrate])
        self.assertIs(main.curve_recalibrate_button.defaultAction(), main.act_recalibrate)

        def factor_two(dialog):  # instead of the user: Y × 2, X in mV
            dialog.page_y.edit_factor.setText("2")
            dialog.page_y.edit_factor.editingFinished.emit()
            dialog.page_x.combo_unit.setCurrentText("mV")
            return QtWidgets.QDialog.DialogCode.Accepted

        original = main_module.RecalibrateDialog.exec
        main_module.RecalibrateDialog.exec = factor_two
        try:
            main.mdi.setActiveSubWindow(second)
            main.recalibrate_dialog()
            new = main.active_data_window()
            self.assertEqual(new.dataset.name, "b.dat (recalibrated)")
            source = second.widget().dataset.channel("Current", "forward")
            np.testing.assert_allclose(new.dataset.channels[0].data, 2 * source.data)
            np.testing.assert_allclose(new.dataset.channels[0].x, second.widget().dataset.x.values)  # same in mV
            self.assertEqual(new.dataset.channels[0].x.size, 5)

            selection_exec = main_module.CurveSelectionDialog.exec
            main_module.CurveSelectionDialog.exec = lambda d: (d.tile(0).setSelected(True), d.tile(1).setSelected(True),
                                                               QtWidgets.QDialog.DialogCode.Accepted)[-1]
            try:
                before = len(main.data_windows())
                main.multiple_recalibrate_dialog()
            finally:
                main_module.CurveSelectionDialog.exec = selection_exec
        finally:
            main_module.RecalibrateDialog.exec = original
        names = [w.widget().dataset.name for w in main.data_windows()[before:]]
        self.assertEqual(names, ["a.dat (recalibrated)", "b.dat (recalibrated)"])  # one new window each
        first_new = main.data_windows()[before].widget()
        np.testing.assert_allclose(first_new.dataset.channels[0].data,
                                   2 * first.widget().dataset.channel("Current", "forward").data)
        # Recalibrate a curve always on the button (user's wish): after Multiple recalibrate, and while it is
        # unavailable for a moment (another window active)
        selection_exec = main_module.CurveSelectionDialog.exec
        main_module.CurveSelectionDialog.exec = lambda d: QtWidgets.QDialog.DialogCode.Rejected  # (chosen, cancelled)
        try:
            main.act_multi_recalibrate.trigger()
        finally:
            main_module.CurveSelectionDialog.exec = selection_exec
        self.assertIs(main.curve_recalibrate_button.defaultAction(), main.act_recalibrate)
        main.act_recalibrate.setEnabled(False)
        main._update_process_actions()
        self.assertIs(main.curve_recalibrate_button.defaultAction(), main.act_recalibrate)
        # every button with a list: its first tool always (user's wish), whatever was chosen from it
        for button in main._dropdown_buttons:
            self.assertIs(button.defaultAction(), button.menu().actions()[0])

    def test_recalibrate_refuses_curves_of_different_units(self):
        """One Destination unit for all the curves: A and m curves together would be mislabelled."""
        main = self.main
        x = np.linspace(-1.0, 1.0, 5)
        mixed = SpectrumData(name="mixed.dat", source_path=self.dir / "mixed.dat", source_format="test",
                             channels=[Channel(name="Current", unit="A", data=x * 1e-9),
                                       Channel(name="Z", unit="m", data=x * 1e-10)],
                             x=Axis(name="Bias", unit="V", values=x))
        window = main.add_data_window(mixed)
        window.widget().apply_view_state({"shown": [True, True]})
        APP.processEvents()
        self.assertEqual(len(window.widget().plotted_curves(window.widget().plot)), 2)
        messages = []
        original_info, original_exec = main_module.QtWidgets.QMessageBox.information, main_module.RecalibrateDialog.exec
        main_module.QtWidgets.QMessageBox.information = lambda *args: messages.append(args[2])
        main_module.RecalibrateDialog.exec = lambda d: self.fail("the Recalibrate window opened")
        try:
            before = len(main.data_windows())
            main.recalibrate_dialog()
        finally:
            main_module.QtWidgets.QMessageBox.information = original_info
            main_module.RecalibrateDialog.exec = original_exec
        self.assertEqual(len(main.data_windows()), before)  # no new window
        self.assertEqual(len(messages), 1)
        self.assertIn("different units (A, m)", messages[0])

    def test_closing_a_derived_window_brings_back_its_source(self):
        """Bug: closing a zoom / FFT / merged window brought the data browser to the front, hiding
        (as if closing) the curve window it came from."""
        main = self.main
        self.assertIsNotNone(main.browser_window)  # opened first, as in the program
        for kind in ("zoom", "fft", "merge"):
            with self.subTest(window=kind):
                source = main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / f"{kind}.dat"))[0])
                APP.processEvents()
                if kind == "zoom":
                    main.act_zoom.trigger()
                    derived = main._zoom_selected(QtCore.QRectF(-0.6, -1e-9, 1.2, 2e-9))
                elif kind == "fft":
                    original = main_module.FourierDialog.exec
                    main_module.FourierDialog.exec = lambda d: (setattr(d, "create_window", True),
                                                                QtWidgets.QDialog.DialogCode.Accepted)[1]
                    try:
                        main.fourier_dialog()
                    finally:
                        main_module.FourierDialog.exec = original
                    derived = main.mdi.currentSubWindow()
                else:
                    other = main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / "other.dat"))[0])
                    main.mdi.setActiveSubWindow(source)
                    derived = main.open_merged_curves([source.widget(), other.widget()])
                self.assertIsNot(derived, source)
                derived.close()
                APP.processEvents()
                self.assertIs(main.mdi.currentSubWindow(), source)  # the curve window it came from
                stacking = main.mdi.subWindowList(QtWidgets.QMdiArea.WindowOrder.StackingOrder)
                self.assertIs(stacking[-1], source)                  # on top, not hidden by the browser
                self.assertFalse(source.isHidden())

    def test_tool_bar_zoom_measure_fourier(self):
        main = self.main
        main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / "spec.dat"))[0])
        APP.processEvents()
        window = main.active_data_window()
        tools = [a for group in main._curve_tool_groups for a in group] + main.curve_zoom_button.menu().actions()
        for action in (main.act_zoom, main.act_measure, main.act_fourier):  # (Zoom: on its button, with Multiple zoom)
            self.assertIn(action, tools)
            self.assertFalse(action.icon().isNull())
            self.assertTrue(action.isEnabled())
        main.act_zoom.trigger()                                  # zoom mode
        box = window.plot.getPlotItem().vb
        self.assertEqual(box.state["mouseMode"], pg.ViewBox.RectMode)
        self.assertTrue(main.act_zoom.isChecked())
        zoomed = main._zoom_selected(QtCore.QRectF(-0.6, -1e-9, 1.2, 2e-9))  # what dragging a rectangle gives
        self.assertIsInstance(zoomed.widget(), SpectrumWindow)
        self.assertEqual(zoomed.widget().dataset.name, "spec.dat (zoom)")
        np.testing.assert_allclose(zoomed.widget().plot.getPlotItem().vb.viewRange()[0], (-0.6, 0.6))
        self.assertEqual(box.state["mouseMode"], pg.ViewBox.PanMode)  # back to normal
        self.assertFalse(main.act_zoom.isChecked())

        main.mdi.setActiveSubWindow(main.data_windows()[0])
        APP.processEvents()
        main.act_measure.trigger()
        self.assertIsNotNone(window.measurement)
        self.assertTrue(main.act_measure.isChecked())
        self.assertIn("ΔX = ", window.readout.text())
        self.assertNotIn("Distances", window.readout.text())
        main.act_measure.trigger()
        self.assertIsNone(window.measurement)

        def create(dialog):  # instead of the user clicking "Create Window"
            dialog.create_window = True
            return QtWidgets.QDialog.DialogCode.Accepted

        original = main_module.FourierDialog.exec
        main_module.FourierDialog.exec = create
        try:
            main.fourier_dialog()
        finally:
            main_module.FourierDialog.exec = original
        self.assertEqual(main.active_data_window().dataset.name, "spec.dat (FFT)")


if __name__ == "__main__":
    unittest.main()
