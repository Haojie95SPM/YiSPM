# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Curve smooth settings, Symmetrize, the Intensity Histogram of two images and the Program font (user's
wishes)."""

from __future__ import annotations

import json
import math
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

from yispm.core.data import Axis, Channel, ImageData, SpectrumData  # noqa: E402
from yispm.gui import representation  # noqa: E402
from yispm.gui.analysis_tools import IntensityHistogramDialog, intensity_histogram_dataset  # noqa: E402
from yispm.gui.curve_tools import CurveSmoothDialog  # noqa: E402
from yispm.gui.data_windows import ImageWindow  # noqa: E402
from yispm.gui.image_transforms import SymmetrizeDialog, origin_pixel, symmetrized_image  # noqa: E402
from yispm.gui.representation import RepresentationDialog, RepresentationSettings  # noqa: E402
from yispm.processing import analysis, geometry  # noqa: E402
from yispm.processing.spectra import (curve_step_text, process_curves, savgol_coefficients,  # noqa: E402
                                      smooth_gaussian_sigma, smooth_savgol)


def flush_deletes() -> None:
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


def image(z: np.ndarray, name: str = "image", pixel: float = 1e-10, **fields) -> ImageData:
    rows, cols = z.shape
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=cols * pixel,
                     y_size=rows * pixel, channels=[Channel(name="Z", unit="m", data=z)], **fields)


def hexagonal(rows: int = 64, cols: int = 64, angle: float = 0.0) -> np.ndarray:
    """A hexagonal lattice about the middle of the image (period 8 pixels), rotated by ``angle`` degrees."""
    y, x = np.indices((rows, cols), dtype=float)
    x, y = x - (cols - 1) / 2, (rows - 1) / 2 - y
    z = np.zeros((rows, cols))
    for k in range(3):
        theta = math.radians(angle + 60 * k)
        z += np.cos(2 * math.pi / 8 * (x * math.cos(theta) + y * math.sin(theta)))
    return z


# ------------------------------------------------------------------------- curve smoothing
class CurveSmoothTests(unittest.TestCase):
    def test_savitzky_golay_keeps_polynomials_and_peaks(self):
        x = np.linspace(-1, 1, 101)
        cubic = 2 * x ** 3 - x + 0.5
        np.testing.assert_allclose(smooth_savgol(cubic, 11, 3), cubic, atol=1e-10)   # a cubic: exact, ends too
        self.assertAlmostEqual(float(savgol_coefficients(5, 2).sum()), 1.0)
        np.testing.assert_allclose(savgol_coefficients(5, 2) * 35, [-3, 12, 17, 12, -3], atol=1e-9)  # the classic
        peak = np.exp(-x ** 2 / (2 * 0.05 ** 2))
        noisy = peak + np.random.default_rng(1).normal(0, 0.05, x.size)
        savgol = smooth_savgol(noisy, 11, 3)
        average = process_curves(x, noisy, [{"step": "smooth", "kernel": "average", "points": 11}])[1]
        self.assertLess(np.std(savgol - peak), np.std(noisy - peak))                 # the noise smoothed...
        self.assertGreater(savgol.max(), average.max())                               # ...the peak kept higher
        with_gap = noisy.copy()
        with_gap[50] = np.nan
        smooth = smooth_savgol(with_gap, 11, 3)
        self.assertTrue(np.isnan(smooth[45:56]).all() and np.isfinite(smooth[:45]).all())  # (no data near the gap)
        stack = np.stack([noisy, 2 * noisy])
        np.testing.assert_allclose(smooth_savgol(stack, 11, 3)[1], 2 * savgol)       # each curve of a grid
        with self.assertRaises(ValueError):
            smooth_savgol(noisy, 5, 5)                                                # order below the points
        with self.assertRaises(ValueError):
            smooth_savgol(noisy[:5], 11, 3)

    def test_gaussian_of_sigma(self):
        y = np.zeros(41)
        y[20] = 1.0
        smooth = smooth_gaussian_sigma(y, 3.0)
        self.assertAlmostEqual(float(smooth.sum()), 1.0, places=6)
        k = np.arange(41) - 20
        self.assertAlmostEqual(float(np.sqrt((smooth * k ** 2).sum())), 3.0, delta=0.05)  # its width: σ
        with self.assertRaises(ValueError):
            smooth_gaussian_sigma(y, 0)

    def test_steps_and_their_texts(self):
        x = np.linspace(0, 1, 50)
        y = np.sin(6 * x)
        for step, text in (({"step": "smooth", "kernel": "gaussian", "sigma": 2.0}, "Gaussian, σ = 2 points"),
                           ({"step": "smooth", "kernel": "savgol", "points": 9, "order": 2}, "Savitzky–Golay, 9 points"),
                           ({"step": "smooth", "kernel": "average", "points": 5}, "average of 5 points"),
                           ({"step": "smooth", "points": 3}, "Gaussian, 3 points")):           # (windows saved before)
            with self.subTest(text=text):
                self.assertIn(text, curve_step_text(step))
                self.assertEqual(process_curves(x, y, [step])[1].shape, y.shape)

    def test_the_dialog(self):
        x = np.linspace(-1, 1, 101)
        y = np.exp(-x ** 2 / 0.01) + 0.05 * np.cos(80 * x)
        dialog = CurveSmoothDialog({}, (x, y))
        self.assertEqual(dialog.step(), {"step": "smooth", "kernel": "savgol", "points": 11, "order": 3})
        self.assertEqual(len(dialog.preview.getPlotItem().listDataItems()), 2)       # as it is, smoothed
        dialog.radios["gaussian"].setChecked(True)
        dialog.spin_sigma.setValue(4.0)
        self.assertEqual(dialog.step(), {"step": "smooth", "kernel": "gaussian", "sigma": 4.0})
        self.assertFalse(dialog.spin_window.isEnabled())
        dialog.radios["average"].setChecked(True)
        dialog.spin_average.setValue(8)                                               # even: one more
        self.assertEqual(dialog.step()["points"], 9)
        dialog.radios["savgol"].setChecked(True)
        dialog.spin_window.setValue(5)
        dialog.spin_order.setValue(6)
        self.assertFalse(dialog.btn_ok.isEnabled())                                   # order ≥ points
        self.assertIn("order", dialog.label_problem.text())
        dialog.deleteLater()
        again = CurveSmoothDialog({"step": "smooth", "kernel": "gaussian", "sigma": 1.5}, None)  # the last choice
        self.assertEqual(again.step(), {"step": "smooth", "kernel": "gaussian", "sigma": 1.5})
        self.assertTrue(again.preview.isHidden())
        again.deleteLater()


# ------------------------------------------------------------------------------ symmetrize
class SymmetrizeTests(unittest.TestCase):
    def test_symmetric_images_unchanged_others_made_symmetric(self):
        lattice = hexagonal()
        np.testing.assert_allclose(geometry.symmetrize(lattice, "c6")[16:48, 16:48], lattice[16:48, 16:48],
                                   atol=0.05 * np.ptp(lattice))                       # already six-fold
        rng = np.random.default_rng(3)
        noisy = lattice + rng.normal(0, 0.5, lattice.shape)
        sym = geometry.symmetrize(noisy, "c6")
        self.assertLess(np.std((sym - lattice)[16:48, 16:48]), np.std((noisy - lattice)[16:48, 16:48]))
        turned = geometry.rotate(sym, 60, expand=False)
        middle = slice(20, 44)
        np.testing.assert_allclose(turned[middle, middle], sym[middle, middle], atol=0.1 * np.ptp(sym))
        one_spot = np.zeros((41, 41))
        one_spot[20, 30] = 1.0                                                        # 10 px right of the middle
        c4 = geometry.symmetrize(one_spot, "c4")
        for row, col in ((20, 30), (10, 20), (20, 10), (30, 20)):                     # four spots now
            self.assertAlmostEqual(float(c4[row, col]), 0.25)
        mirrored = geometry.symmetrize(one_spot, "mirror", mirror_angle=90.0)        # (a vertical mirror line)
        self.assertAlmostEqual(float(mirrored[20, 10]), 0.5)
        about = geometry.symmetrize(one_spot, "c2", centre=(20.0, 25.0))             # about another centre
        self.assertAlmostEqual(float(about[20, 20]), 0.5)
        np.testing.assert_array_equal(geometry.symmetrize(one_spot, "none"), one_spot)

    def test_origin_of_a_transform(self):
        scan = image(np.zeros((8, 10)))
        self.assertIsNone(origin_pixel(scan))                                         # (0, 0) at its corner
        centred = image(np.zeros((8, 10)), origin=(-0.5e-9, -0.4e-9))                # (0, 0) in its middle
        row, col = origin_pixel(centred)
        self.assertAlmostEqual(col, 4.5)
        self.assertAlmostEqual(row, 3.5)
        axes = image(np.zeros((5, 7)), axes=[Axis(name="kx", unit="1/nm", values=np.arange(7) - 3.0),
                                             Axis(name="ky", unit="1/nm", values=np.arange(5) - 2.0)])
        self.assertEqual(origin_pixel(axes), (2.0, 3.0))                              # k = 0 at the middle pixel

    def test_dialog_and_window(self):
        window = ImageWindow(image(hexagonal(48, 48, angle=7.0), "lattice"))
        window.resize(400, 400)
        window.show()
        APP.processEvents()
        try:
            dialog = SymmetrizeDialog(window.displayed_data(), (1e-10, 1e-10), "Gray", origin=None, kind="c3v",
                                      mirror_angle=15.0)
            self.assertEqual((dialog.kind(), dialog.mirror_angle(), dialog.about_origin()), ("c3v", 15.0, False))
            self.assertTrue(dialog.spin_mirror.isEnabled())
            self.assertFalse(dialog.radio_origin.isEnabled())                         # (no (0, 0) inside)
            dialog.combo_kind.setCurrentIndex(dialog.combo_kind.findData("c4"))
            self.assertFalse(dialog.spin_mirror.isEnabled())                          # (no mirror in C4)
            dialog.deleteLater()
            result = symmetrized_image(window, "c6")
            self.assertEqual(result.name, "lattice (symmetrized C6)")
            self.assertIn("symmetrized: C6", result.channels[0].meta.get("Processing", "")
                          + str(result.channels[0].meta))
            with self.assertRaises(ValueError):
                symmetrized_image(window, "c6", about_origin=True)
        finally:
            window.close()
            window.deleteLater()
            flush_deletes()


# ---------------------------------------------------------------------- intensity histogram
class IntensityHistogramTests(unittest.TestCase):
    def test_correlated_and_anticorrelated_images(self):
        rng = np.random.default_rng(5)
        a = rng.normal(size=(64, 64))
        b = 2 * a + 1 + rng.normal(0, 0.1, a.shape)
        result = analysis.intensity_histogram(a, b, bins=50, sigma=None)
        self.assertEqual(result.counts.shape, (50, 50))
        self.assertEqual(int(result.counts.sum()), a.size)
        self.assertGreater(result.r, 0.99)
        self.assertAlmostEqual(result.slope, 2.0, delta=0.05)
        self.assertAlmostEqual(result.intercept, 1.0, delta=0.05)
        self.assertLess(analysis.intensity_histogram(a, -b).r, -0.99)                 # bright with dark
        spiky = a.copy()
        spiky[0, 0] = 1e3                                                              # a spike...
        within = analysis.intensity_histogram(spiky, b, sigma=3.0)
        self.assertLess(within.used, a.size)                                          # ...left out (± 3 σ)
        self.assertLess(within.a_centres.max(), 10)
        with self.assertRaises(ValueError):
            analysis.intensity_histogram(a, b[:10])

    def test_dataset_dialog_and_main_window(self):
        rng = np.random.default_rng(7)
        a = rng.normal(size=(40, 40)) * 1e-10
        windows = [ImageWindow(image(a, "topography")), ImageWindow(image(-a * 1e-2 + 1e-12, "map"))]
        for window in windows:
            window.resize(300, 300)
            window.show()
        APP.processEvents()
        try:
            data = intensity_histogram_dataset(windows[0], windows[1], bins=30, sigma=None)
            self.assertEqual(data.channels[0].data.shape, (30, 30))
            self.assertEqual([axis.name for axis in data.axes], ["Z", "Z"])
            self.assertLess(float(data.info["Correlation coefficient r"]), -0.99)
            counts = data.channels[0].data[::-1]                                       # (rows: Y ascending)
            self.assertGreater(counts[0, -1] + counts[1, -2], counts[0, 0] + counts[-1, -1])  # an anti-diagonal
            dialog = IntensityHistogramDialog(windows[0], windows[1:], bins=30, sigma=2.5, use_sigma=True)
            self.assertTrue(dialog.btn_ok.isEnabled())
            self.assertIn("r = -", dialog.label_result.text())
            self.assertEqual(dialog.options(), {"bins": 30, "sigma": 2.5, "use_sigma": True})
            dialog.chk_sigma.setChecked(False)
            self.assertIsNone(dialog.sigma())
            self.assertIn(f"{a.size} of {a.size}", dialog.result.info["Pixels counted"])
            dialog.deleteLater()
        finally:
            for window in windows:
                window.close()
                window.deleteLater()
            flush_deletes()


# ---------------------------------------------------------------------------- program font
class ProgramFontTests(unittest.TestCase):
    def setUp(self):
        self.original = QtGui.QFont(QtWidgets.QApplication.font())
        self.addCleanup(representation.apply_program_font, RepresentationSettings())  # (the system's again)

    def test_the_font_of_the_whole_program(self):
        family = self.original.family()
        settings = RepresentationSettings(program_font=family, program_font_size=15)
        representation.apply_program_font(settings)
        self.assertEqual(QtWidgets.QApplication.font().pointSize(), 15)
        self.assertEqual(QtWidgets.QApplication.font().family(), family)
        label = QtWidgets.QLabel("text")                                              # (new widgets too)
        self.assertEqual(label.font().pointSize(), 15)
        representation.apply_program_font(RepresentationSettings())                  # the system's again
        self.assertEqual(QtWidgets.QApplication.font().pointSize(), self.original.pointSize())
        self.assertEqual(RepresentationSettings(program_font_size=99).checked().program_font_size, 24)
        self.assertEqual(RepresentationSettings(program_font_size=0).checked().program_font_size, 0)

    def test_the_dialog(self):
        dialog = RepresentationDialog(RepresentationSettings(), ["All Supported Files"])
        self.assertEqual(dialog.font_choice(), ("", 0))                               # the system's at first
        self.assertFalse(dialog.combo_font.isEnabled())
        dialog.chk_font_size_default.setChecked(False)
        dialog.spin_font_size.setValue(13)
        self.assertEqual(dialog.settings().program_font_size, 13)
        self.assertEqual(dialog.label_font_sample.font().pointSize(), 13)              # the sample shows it
        dialog.chk_font_default.setChecked(False)
        self.assertTrue(dialog.combo_font.isEnabled())
        self.assertEqual(dialog.settings().program_font, dialog.combo_font.currentFont().family())
        dialog.deleteLater()
        chosen = RepresentationSettings(program_font=self.original.family(), program_font_size=11)
        again = RepresentationDialog(chosen, ["All Supported Files"])
        self.assertEqual(again.font_choice(), (again.combo_font.currentFont().family(), 11))
        again.deleteLater()
        path = Path(SETTINGS_DIR) / "font.ini"
        chosen.save(QtCore.QSettings(str(path), QtCore.QSettings.Format.IniFormat))
        loaded = RepresentationSettings.load(QtCore.QSettings(str(path), QtCore.QSettings.Format.IniFormat))
        self.assertEqual((loaded.program_font, loaded.program_font_size), (self.original.family(), 11))


# ------------------------------------------------------------------------------ main window
class MainWindowTests(unittest.TestCase):
    def setUp(self):
        from yispm.gui.main_window import MainWindow

        self.main = MainWindow()
        self.main.resize(1200, 800)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        flush_deletes()

    def test_menus_and_tools(self):
        main = self.main
        for key in ("symmetrize", "intensity_histogram"):
            self.assertFalse(main.process_actions[key].icon().isNull(), key)
        self.assertIn(main.process_actions["symmetrize"], main.rotate_menu.actions())
        self.assertIn(main.process_actions["intensity_histogram"], main.correlation_menu.actions())
        self.assertEqual([a.iconText() for a in main.curve_smooth_button.menu().actions()],
                         ["Smooth", "Curve smooth settings"])
        main.add_data_window(image(hexagonal(32, 32), "lattice"))
        APP.processEvents()
        self.assertTrue(main.process_actions["symmetrize"].isEnabled())
        self.assertTrue(main.process_actions["intensity_histogram"].isEnabled())
        QtCore.QTimer.singleShot(0, lambda: main._last_symmetrize_dialog.accept())
        before = len(main.data_windows())
        main.symmetrize_dialog()
        self.assertEqual(len(main.data_windows()), before + 1)
        self.assertIn("symmetrized", main.data_windows()[-1].widget().dataset.name)
        main.mdi.setActiveSubWindow(main.data_windows()[0])                            # the lattice, against...
        APP.processEvents()
        QtCore.QTimer.singleShot(0, lambda: main._last_histogram_dialog.accept())     # ...its symmetrized image
        main.intensity_histogram_dialog()
        self.assertEqual(len(main.data_windows()), before + 2)
        histogram = main.data_windows()[-1].widget().dataset
        self.assertIn("intensity histogram", histogram.name)
        self.assertIn("Correlation coefficient r", histogram.info)
        for window in main.data_windows()[1:]:
            window.close()
        APP.processEvents()
        with unittest.mock.patch.object(QtWidgets.QMessageBox, "information") as told:  # one image only
            self.assertIsNone(main.intensity_histogram_dialog())
            told.assert_called_once()

    def test_curve_smooth_settings_on_a_spectrum(self):
        main = self.main
        x = np.linspace(-1, 1, 81)
        spectrum = SpectrumData(name="curve", source_path=Path("curve"), source_format="test",
                                x=Axis(name="Bias", unit="V", values=x),
                                channels=[Channel(name="Current", unit="A", data=np.sin(5 * x) * 1e-10)])
        main.add_data_window(spectrum)
        APP.processEvents()
        self.assertTrue(main.act_smooth_settings.isEnabled())

        def accept():
            dialog = main._last_smooth_dialog
            dialog.radios["gaussian"].setChecked(True)
            dialog.spin_sigma.setValue(2.5)
            dialog.accept()

        QtCore.QTimer.singleShot(0, accept)
        main.curve_smooth_settings()
        widget = main.active_data_window()
        self.assertEqual(widget.curve_steps[-1], {"step": "smooth", "kernel": "gaussian", "sigma": 2.5})
        self.assertEqual(json.loads(main.settings.value("curves/smooth")), widget.curve_steps[-1])  # kept
        main.settings.remove("curves/smooth")


import unittest.mock  # noqa: E402  (after the tests: used inside them)

if __name__ == "__main__":
    unittest.main()
