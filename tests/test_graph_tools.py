# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Curvature (Image tool bar) and of Graph level, Graph align, Find peaks and Multiple zoom (Curve tool bar): the
computations (yispm.processing.curvature, yispm.processing.graphs) and their windows in the main window; windows that
grow with their processing bar."""

from __future__ import annotations

import math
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

from yispm.core.data import Axis, Channel, ImageData, SpectrumData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.curve_tools import CurveSelectionDialog, FindPeaksDialog, GraphAlignDialog  # noqa: E402
from yispm.gui.surface_analysis import CurvatureDialog  # noqa: E402
from yispm.processing import curve_step_text, process_curves  # noqa: E402
from yispm.processing.curvature import fit_curvature, line_in_frame, pixel_centres, principal_profile  # noqa: E402
from yispm.processing.graphs import (align_curves, align_shift, graph_peaks, level_curves,  # noqa: E402
                                     widest_curve)

NM = 1e-9
ACCEPTED = QtWidgets.QDialog.DialogCode.Accepted
REJECTED = QtWidgets.QDialog.DialogCode.Rejected


def quadric(shape, frame, k1, k2, angle_deg, centre, z0=0.0, tilt=(0.0, 0.0)):
    """A quadric surface with principal curvatures k1, k2 along angle (κ1 direction), level at ``centre``."""
    xs, ys = pixel_centres(shape, frame)
    x, y = np.meshgrid(xs, ys)
    a = math.radians(angle_deg)
    u = (x - centre[0]) * math.cos(a) + (y - centre[1]) * math.sin(a)
    v = -(x - centre[0]) * math.sin(a) + (y - centre[1]) * math.cos(a)
    return z0 + 0.5 * k1 * u * u + 0.5 * k2 * v * v + tilt[0] * x + tilt[1] * y


def gaussian(x, centre, height, sigma):
    return height * np.exp(-(x - centre) ** 2 / (2 * sigma ** 2))


class CurvatureTests(unittest.TestCase):
    FRAME = (0.0, 0.0, 100 * NM, 80 * NM)

    def test_saddle_rotated(self):
        z = quadric((80, 100), self.FRAME, -1 / (200 * NM), 1 / (500 * NM), 30, (40 * NM, 30 * NM), z0=2 * NM)
        fit = fit_curvature(z, self.FRAME)
        np.testing.assert_allclose(fit.radii, (-200 * NM, 500 * NM), rtol=1e-6)
        np.testing.assert_allclose(fit.centre, (40 * NM, 30 * NM), atol=1e-15)
        self.assertAlmostEqual(fit.z0, 2 * NM, delta=1e-15)
        self.assertAlmostEqual(math.degrees(fit.angles[0]), 30, places=5)
        self.assertAlmostEqual(math.degrees(fit.angles[1]), -60, places=5)  # perpendicular, in (−90°, 90°]
        self.assertLess(fit.residual_rms, 1e-18)
        self.assertEqual(fit.pixels, 8000)
        np.testing.assert_allclose(fit.surface(40 * NM, 30 * NM), 2 * NM)

    def test_dome_signs_and_a_tilt_moves_only_the_centre(self):
        dome = quadric((60, 60), (0, 0, 60 * NM, 60 * NM), -1 / (300 * NM), -1 / (300 * NM), 0, (30 * NM, 30 * NM))
        fit = fit_curvature(dome, (0, 0, 60 * NM, 60 * NM))
        np.testing.assert_allclose(fit.curvatures, (-1 / (300 * NM),) * 2, rtol=1e-6)  # negative: a dome
        tilted = fit_curvature(dome + 0.01 * pixel_centres((60, 60), (0, 0, 60 * NM, 60 * NM))[0][None, :],
                               (0, 0, 60 * NM, 60 * NM))
        np.testing.assert_allclose(tilted.curvatures, fit.curvatures, rtol=1e-6)
        self.assertGreater(abs(tilted.centre[0] - fit.centre[0]), 1 * NM)  # (the level point moved along X)

    def test_cylinder_has_a_flat_direction(self):
        # bent along Y (R = 100 nm, level at y = 10 nm), flat but tilted along X
        z = quadric((50, 70), (0, 0, 70 * NM, 50 * NM), 1 / (100 * NM), 0.0, 90, (20 * NM, 10 * NM),
                    tilt=(0.02, 0.0))
        fit = fit_curvature(z, (0, 0, 70 * NM, 50 * NM))
        self.assertEqual(fit.flat, (True, False))  # κ1 = 0 ≤ κ2
        self.assertAlmostEqual(abs(math.degrees(fit.angles[0])), 0.0, places=6)  # the flat direction: X
        self.assertEqual(fit.radii[0], math.inf)
        self.assertAlmostEqual(fit.radii[1], 100 * NM, delta=1e-12)
        # no level point along the flat direction (X): there the centre is the frame's centre
        np.testing.assert_allclose(fit.centre, (35 * NM, 10 * NM), atol=1e-15)

    def test_mask_and_errors(self):
        z = quadric((40, 40), (0, 0, 40 * NM, 40 * NM), 1 / (80 * NM), 1 / (60 * NM), 0, (20 * NM, 20 * NM))
        mask = np.zeros(z.shape, dtype=bool)
        mask[:20] = True
        z_bad = z.copy()
        z_bad[20:] += 5 * NM * np.random.default_rng(1).normal(size=(20, 40))  # noise outside the mask
        inside = fit_curvature(z_bad, (0, 0, 40 * NM, 40 * NM), mask, "inside")
        np.testing.assert_allclose(sorted(inside.radii), (60 * NM, 80 * NM), rtol=1e-6)
        self.assertEqual(inside.pixels, 800)
        self.assertEqual(fit_curvature(z, (0, 0, 40 * NM, 40 * NM), mask, "outside").pixels, 800)
        with self.assertRaises(ValueError):
            fit_curvature(z, (0, 0, 1, 1), None, "inside")  # no mask
        with self.assertRaises(ValueError):
            fit_curvature(np.ones((1, 40)), (0, 0, 1, 1))  # one row: no spread along Y
        with self.assertRaises(ValueError):
            fit_curvature(np.full((10, 10), np.nan), (0, 0, 1, 1))

    def test_profiles(self):
        frame = (0.0, 0.0, 100 * NM, 80 * NM)
        z = quadric((80, 100), frame, -1 / (200 * NM), 1 / (500 * NM), 30, (40 * NM, 30 * NM))
        fit = fit_curvature(z, frame)
        for which in (0, 1):
            t, values, surface, points = principal_profile(z, frame, fit, which)
            self.assertGreater(len(t), 50)
            self.assertLess(t[0], 0)
            self.assertGreater(t[-1], 0)
            np.testing.assert_allclose(values, surface, atol=1e-12)  # (bilinear on a smooth surface)
            direction = np.diff(points, axis=0)[0]
            self.assertAlmostEqual(math.atan2(direction[1], direction[0]) % math.pi, fit.angles[which] % math.pi)
        self.assertIsNone(line_in_frame((5.0, 5.0), (1.0, 0.0), (0.0, 1.0, 0.0, 1.0)))  # misses the box
        self.assertEqual(line_in_frame((0.5, 0.5), (1.0, 0.0), (0.0, 1.0, 0.0, 1.0)), (-0.5, 0.5))


class GraphFunctionTests(unittest.TestCase):
    def test_level(self):
        x = np.linspace(-1, 1, 101)
        y = np.stack([3 + 2 * x + np.sin(4 * x), -1 + 0.5 * x])
        y[0, 10] = np.nan
        levelled = level_curves(x, y)
        np.testing.assert_allclose(levelled[1], 0.0, atol=1e-14)
        self.assertTrue(np.isnan(levelled[0, 10]))
        ok = np.isfinite(levelled[0])
        self.assertAlmostEqual(float(np.mean(levelled[0][ok])), 0.0, places=12)
        self.assertAlmostEqual(float(np.polyfit(x[ok], levelled[0][ok], 1)[0]), 0.0, places=12)  # no trend left
        grid = level_curves(x, np.broadcast_to(2 * x + 1, (3, 2, x.size)))  # every spectrum of a grid
        np.testing.assert_allclose(grid, 0.0, atol=1e-14)
        _x, steps, _unit = process_curves(x, y[1], [{"step": "level"}])
        np.testing.assert_allclose(steps, 0.0, atol=1e-14)
        self.assertIn("levelled", curve_step_text({"step": "level"}))

    def test_align(self):
        def shape(t):
            return gaussian(t, 4, 1, 1) + gaussian(t, 7, 0.5, 0.5)

        xr = np.linspace(0, 10, 501)
        xc = np.linspace(2, 9, 300)
        for shift in (0.737, -1.21):
            found = align_shift((xr, shape(xr)), (xc, shape(xc + shift)))
            self.assertAlmostEqual(found.shift, shift, delta=2e-3)
            self.assertLess(found.rms, 5e-3)  # (the linear interpolation's error only)
            offset = align_shift((xr, shape(xr)), (xc, shape(xc + shift) + 3.0), offsets=True)
            self.assertAlmostEqual(offset.shift, shift, delta=2e-3)  # a constant offset in Y ignored
        curves = [(xc, shape(xc + 0.5)), (xr, shape(xr))]
        self.assertEqual(widest_curve(curves), 1)
        alignment = align_curves(curves)
        self.assertEqual(alignment.reference, 1)
        self.assertEqual(alignment.shifts[1].shift, 0.0)
        self.assertAlmostEqual(alignment.shifts[0].shift, 0.5, delta=2e-3)
        with self.assertRaises(ValueError):
            align_curves(curves[:1])
        with self.assertRaises(ValueError):  # an overlap of 100 % of the reference: impossible for a shorter curve
            align_shift((xc, shape(xc)), (xr, shape(xr)), min_overlap=1.5)

    def test_peaks(self):
        x = np.linspace(0, 10, 1001)
        y = gaussian(x, 3, 1.0, 0.2) + gaussian(x, 7, 0.5, 0.4) + gaussian(x, 5, 0.05, 0.1)
        peaks = graph_peaks(x, y, 2, "position", "zero")
        self.assertEqual(len(peaks), 2)  # the small one left out (the least prominent)
        self.assertAlmostEqual(peaks[0].position, 3, delta=1e-3)
        self.assertAlmostEqual(peaks[1].position, 7, delta=1e-3)
        self.assertAlmostEqual(peaks[0].height, 1.0, delta=2e-3)
        self.assertAlmostEqual(peaks[0].width, 2 * math.sqrt(2 * math.log(2)) * 0.2, delta=0.01)  # FWHM
        self.assertAlmostEqual(peaks[0].area, 0.2 * math.sqrt(2 * math.pi), delta=0.01)
        self.assertGreater(peaks[0].prominence, peaks[1].prominence)
        by_prominence = graph_peaks(x, y, 3, "prominence")
        self.assertEqual([round(p.position) for p in by_prominence], [3, 7, 5])
        # a peak on a sloping background: the line between its feet takes the slope away
        sloped = gaussian(x, 6, 1.0, 0.3) + 0.2 * x
        zero, feet = graph_peaks(x, sloped, 1, background="zero")[0], graph_peaks(x, sloped, 1, background="feet")[0]
        self.assertGreater(zero.height, 2.0)
        self.assertAlmostEqual(feet.height, 1.0, delta=0.05)
        self.assertAlmostEqual(feet.width, 2.3548 * 0.3, delta=0.03)
        np.testing.assert_allclose(feet.background_at(np.array(feet.feet)), feet.foot_values)
        dips = graph_peaks(x, 2 - y, 2, "position", dips=True)
        self.assertEqual([round(p.position) for p in dips], [3, 7])
        self.assertAlmostEqual(dips[0].value, 1.0, delta=2e-3)  # the curve's own value at the bottom
        self.assertEqual(graph_peaks(x, x, 3), [])  # no maximum
        self.assertEqual(graph_peaks([0, 1], [0, 1]), [])


def spectra(name="spectra") -> SpectrumData:
    x = np.linspace(-1, 1, 401)
    channels = [Channel(name="dI/dV 1", unit="S", data=1e-9 * (gaussian(x, -0.3, 1, 0.05) + gaussian(x, 0.4, 0.6, 0.08))
                        + 1e-10 * x),
                Channel(name="dI/dV 2", unit="S", data=1e-9 * (gaussian(x, -0.2, 1, 0.05) + gaussian(x, 0.5, 0.6, 0.08))
                        + 1e-10 * x)]
    return SpectrumData(name=name, source_path=Path(name), source_format="test", channels=channels,
                        x=Axis(name="Bias", unit="V", values=x))


def dome_image(name="dome") -> ImageData:
    frame = (0.0, 0.0, 100 * NM, 80 * NM)
    z = quadric((80, 100), frame, -1 / (400 * NM), -1 / (250 * NM), 20, (50 * NM, 40 * NM), z0=3 * NM)
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=100 * NM, y_size=80 * NM,
                     channels=[Channel(name="Z", unit="m", data=z)])


class MainWindowTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1500, 950)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        for dialog in self.main.findChildren(QtWidgets.QDialog):
            dialog.close()
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)

    def run_dialog(self, cls, action, answer):
        """Trigger ``action`` with ``cls.exec`` answered by ``answer(dialog)``."""
        cls.exec = lambda dialog: answer(dialog)
        try:
            action.trigger()
        finally:
            del cls.exec

    def curves_window(self):
        window = self.main.add_data_window(spectra()).widget()
        window.apply_view_state({"shown": [True, True]})
        self.main._update_curve_actions()  # (as ticking the channels does: their list's itemChanged)
        APP.processEvents()
        return window

    def test_curvature(self):
        main = self.main
        window = main.add_data_window(dome_image()).widget()
        APP.processEvents()
        action = main.process_actions["curvature"]
        self.assertTrue(action.isEnabled())
        image_tools = [a for group in main._image_tool_groups for a in group]
        self.assertIn(action, image_tools)  # (a button of the Image tool bar)
        self.assertEqual(action.iconText(), "Curvature")
        action.trigger()
        dialogs = main.findChildren(CurvatureDialog)
        self.assertEqual(len(dialogs), 1)
        dialog = dialogs[0]
        self.assertTrue(dialog.isVisible())  # (it stays open beside the others)
        self.assertEqual(dialog.fields["r1"].text(), "-250 nm")
        self.assertEqual(dialog.fields["r2"].text(), "-400 nm")
        self.assertEqual(dialog.fields["phi2"].text(), "20.00°")
        self.assertIn("1/nm", dialog.fields["k1"].text())
        self.assertEqual(len(dialog.picture.lines), 2)
        self.assertIsNotNone(dialog.picture.centre)
        self.assertFalse(dialog.combo_pixels.model().item(1).isEnabled())  # no mask: every pixel only
        text = dialog.copy()
        self.assertIn("Radius R1\t-2.5e-07\tm", text)
        before = len(main.data_windows())
        dialog.btn_create.click()
        APP.processEvents()
        self.assertEqual(len(main.data_windows()), before + 1)
        profiles = main.active_data_window()
        self.assertEqual(profiles.dataset.source_format, "Curvature")
        self.assertEqual([c.name.split(" (")[0] for c in profiles.dataset.channels],
                         ["Profile 1", "Profile 2", "Fitted surface 1", "Fitted surface 2"])
        dialog.close()
        # with a mask: inside / outside it
        mask = np.zeros(window.dataset.shape, dtype=bool)
        mask[:40] = True
        window.set_mask(mask)
        main.mdi.setActiveSubWindow(window.parentWidget())
        dialog = main.curvature_dialog()
        self.assertTrue(dialog.combo_pixels.model().item(1).isEnabled())
        dialog.combo_pixels.setCurrentIndex(1)
        self.assertEqual(dialog.fit.pixels, 40 * 100)
        self.assertEqual(dialog.fields["r1"].text(), "-250 nm")
        dialog.show_help()
        dialog.close()

    def test_curvature_of_values_that_are_not_heights(self):
        data = dome_image()
        data.channels[0] = Channel(name="Current", unit="A", data=data.channels[0].data * 1e-3)
        self.main.add_data_window(data)
        APP.processEvents()
        dialog = self.main.curvature_dialog()
        self.assertEqual(dialog.fields["r1"].text(), "—")
        self.assertIn("A/m²", dialog.fields["k1"].text())
        dialog.close()

    def test_curve_tool_bar_has_the_graph_tools(self):
        main = self.main
        self.curves_window()
        actions = main.curve_toolbar.actions()
        for action, text in ((main.act_graph_level, "Graph level"), (main.act_graph_align, "Graph align"),
                             (main.act_find_peaks, "Find peaks")):
            self.assertIn(action, actions)
            self.assertEqual(action.iconText(), text)
            self.assertFalse(action.icon().isNull())
            self.assertTrue(action.isEnabled())

    def test_graph_level(self):
        main = self.main
        window = self.curves_window()
        main.act_graph_level.trigger()
        self.assertEqual(window.curve_steps, [{"step": "level"}])
        self.assertIn("graph levelled", window.processing_text())
        for _name, x, y, _unit in window.plotted_curves(window.plot):
            self.assertAlmostEqual(float(np.polyfit(x, y, 1)[0]), 0.0, delta=1e-20)
        main.act_undo_process.trigger()
        self.assertEqual(window.curve_steps, [])

    def test_find_peaks(self):
        main = self.main
        self.curves_window()
        main.settings.setValue("find_peaks/count", 2)
        main.settings.setValue("find_peaks/order", "position")
        seen = {}

        def answer(dialog):
            seen["positions"] = [round(p.position, 2) for p in dialog.peaks]
            dialog.combo_curve.setCurrentIndex(1)
            seen["second"] = [round(p.position, 2) for p in dialog.peaks]
            seen["rows"] = dialog.table.rowCount()
            seen["header"] = dialog.table.horizontalHeaderItem(1).text()
            dialog.combo_background.setCurrentIndex(1)
            seen["text"] = dialog.copy()
            dialog.spin_count.setValue(1)
            dialog.done(REJECTED)
            return REJECTED

        self.run_dialog(FindPeaksDialog, main.act_find_peaks, answer)
        self.assertEqual(seen["positions"], [-0.3, 0.4])
        self.assertEqual(seen["second"], [-0.2, 0.5])
        self.assertEqual(seen["rows"], 2)
        self.assertEqual(seen["header"], "Position (mV)")  # (−300 … 500 mV: a readable prefix)
        self.assertIn("Position (V)\tHeight (S)\tArea (S·V)", seen["text"])
        self.assertEqual(main.settings.value("find_peaks/count", type=int), 1)  # (remembered)

    def test_graph_align(self):
        main = self.main
        self.curves_window()
        seen = {}

        def answer(dialog):
            seen["reference"] = dialog.alignment.reference
            seen["shift"] = dialog.alignment.shifts[1].shift
            dialog.done(ACCEPTED)
            return ACCEPTED

        before = len(main.data_windows())
        self.run_dialog(GraphAlignDialog, main.act_graph_align, answer)
        self.assertEqual(seen["reference"], 0)  # (equal ranges: the first)
        self.assertAlmostEqual(seen["shift"], -0.1, delta=2e-3)  # the second curve's features 0.1 V to the right
        self.assertEqual(len(main.data_windows()), before + 1)
        aligned = main.active_data_window()
        self.assertEqual(aligned.dataset.source_format, "Graph align")
        np.testing.assert_allclose(aligned.dataset.channels[1].x, spectra().x.values + seen["shift"])

    def test_multiple_zoom_of_curves(self):
        main = self.main
        first = self.curves_window()
        second = self.curves_window()
        self.assertIn(main.act_multiple_zoom, main.curve_zoom_button.menu().actions())  # (in the Zoom button's list)
        self.assertTrue(main.act_multiple_zoom.isEnabled())
        seen = {}

        def answer(dialog):
            seen["selected"] = dialog.selected_windows()  # (the active window chosen at first)
            dialog.select_all()
            return ACCEPTED

        self.run_dialog(CurveSelectionDialog, main.act_multiple_zoom, answer)
        self.assertEqual(seen["selected"], [second])
        self.assertTrue(main.act_multiple_zoom.isChecked() and not main.act_zoom.isChecked())
        self.assertEqual(main._zoom[3], [first])
        before = len(main.data_windows())
        window = main._zoom_selected(QtCore.QRectF(-0.5, 0.0, 0.4, 1e-9))  # (the rectangle drawn: X −0.5 … −0.1 V)
        APP.processEvents()
        self.assertEqual(len(main.data_windows()), before + 2)  # the same area of both windows
        self.assertIs(window.widget().dataset.name.endswith("(zoom)"), True)
        for frame in main.data_windows()[-2:]:
            for channel in frame.widget().dataset.channels:
                self.assertGreaterEqual(channel.x.min(), -0.5 - 1e-12)
                self.assertLessEqual(channel.x.max(), -0.1 + 1e-12)
            y_low, y_high = frame.widget().plot.getPlotItem().vb.viewRange()[1]
            self.assertAlmostEqual(y_low, 0.0, delta=1e-12)  # (the same Y range: the same unit)
            self.assertAlmostEqual(y_high, 1e-9, delta=1e-12)
        self.assertIsNone(main._zoom)
        self.assertFalse(main.act_multiple_zoom.isChecked())
        main.mdi.setActiveSubWindow(second.parentWidget())
        self.run_dialog(CurveSelectionDialog, main.act_multiple_zoom, lambda dialog: ACCEPTED)
        main.act_multiple_zoom.trigger()  # again: cancelled
        self.assertIsNone(main._zoom)
        self.assertFalse(main.act_multiple_zoom.isChecked())

    def test_windows_grow_with_their_processing_bar(self):
        """Many processing steps make the processing bar take several lines: the window grows by as much (and shrinks
        on Undo), so that its graph keeps its size (user's wish) — windows of curves and images alike."""
        main = self.main
        window = self.curves_window()
        frame = window.parentWidget()
        plot_height, frame_height = window.plot.height(), frame.height()
        for _ in range(20):
            main.apply_curve_step({"step": "level"})
        APP.processEvents()
        self.assertGreater(frame.height(), frame_height + 100)
        self.assertEqual(window.plot.height(), plot_height)
        for _ in range(20):
            main.undo_process()
        APP.processEvents()
        self.assertEqual((frame.height(), window.plot.height()), (frame_height, plot_height))
        image = main.add_data_window(dome_image()).widget()
        APP.processEvents()
        frame, map_height = image.parentWidget(), image.plot.height()
        frame_height = frame.height()
        for _ in range(15):
            image.apply_step("smooth")
        image.update_processing_label()
        APP.processEvents()
        self.assertGreater(frame.height(), frame_height)
        self.assertEqual(image.plot.height(), map_height)
        frame.showMaximized()  # (maximized: the window keeps the workspace's size)
        APP.processEvents()
        maximized = frame.height()
        image.apply_step("smooth")
        image.update_processing_label()
        APP.processEvents()
        self.assertEqual(frame.height(), maximized)


if __name__ == "__main__":
    unittest.main()
