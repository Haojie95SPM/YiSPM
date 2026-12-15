# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Advanced process ▸ Magnetic force microscopy: force gradient, lift height shift and difference, cantilever
tilt, stray fields and the tip's response, tip transfer function, magnetic / non-magnetic separation, domain analysis
(yispm.processing.mfm), and their windows in the main window."""

from __future__ import annotations

import math
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402
from scipy import ndimage  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Channel, ImageData, SpectrumData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.mfm_tools import MFM_DIALOGS, DomainDialog  # noqa: E402
from yispm.processing import mfm  # noqa: E402

PIXEL = (8e-9, 8e-9)
ACCEPTED = QtWidgets.QDialog.DialogCode.Accepted


def domains(shape=(128, 128), seed: int = 0, scale: float = 4.0) -> np.ndarray:
    """A random up / down domain pattern (periodic)."""
    rng = np.random.default_rng(seed)
    return np.where(ndimage.gaussian_filter(rng.normal(size=shape), scale, mode="wrap") > 0, 1.0, -1.0)


class ComputationTests(unittest.TestCase):
    def test_force_gradient(self):
        phase = np.array([0.0, 1.0])
        np.testing.assert_allclose(mfm.force_gradient(phase, "phase_deg", 2.0, 200.0, reference="none"),
                                   [0.0, -2.0 / 200.0 * math.radians(1.0)])
        np.testing.assert_allclose(mfm.force_gradient(np.array([-10.0]), "frequency", 2.0, frequency=70e3,
                                                      reference="none"), [2 * 2 * 10 / 70e3])
        np.testing.assert_allclose(mfm.force_gradient(np.array([1e-9]), "amplitude", 2.0, 100.0, amplitude=10e-9,
                                                      sign=1.0, reference="none"),
                                   [3 * math.sqrt(3) * 2.0 * 1e-9 / (2 * 10e-9 * 100.0)])
        gradient = mfm.force_gradient(np.array([0.5, 1.5]), "phase_rad", 1.0, 1.0, reference="median",
                                      output="mfm")
        np.testing.assert_allclose(gradient, [0.5 / mfm.MU_0, -0.5 / mfm.MU_0])
        self.assertEqual(mfm.signal_kind("°"), "phase_deg")
        self.assertEqual(mfm.signal_kind("Hz"), "frequency")
        self.assertEqual(mfm.signal_kind("V"), "amplitude")
        with self.assertRaises(ValueError):
            mfm.force_gradient(phase, "phase_deg", 0.0, 1.0)

    def test_lift_height_shift_and_back(self):
        x = np.arange(128) * PIXEL[1]
        k = 2 * math.pi / (16 * PIXEL[1])
        wave = np.tile(np.cos(k * x), (64, 1))
        away = mfm.shift_height(wave, PIXEL, 20e-9, mirror=False)
        np.testing.assert_allclose(away, wave * math.exp(-k * 20e-9), atol=1e-12)
        back = mfm.shift_height(away, PIXEL, -20e-9, regularisation=1e-14, mirror=False)
        np.testing.assert_allclose(back, wave, atol=1e-6)
        capped = mfm.shift_height(away, PIXEL, -20e-9, regularisation=1e-2, mirror=False)
        self.assertLess(float(np.max(np.abs(capped))), 1.0)  # (the gain capped: not all the way back)

    def test_lift_height_difference(self):
        big = domains((256, 256), seed=1)
        near = mfm.perpendicular_field(big, PIXEL, 50e-9, 20e-9, 5e5, "dhz")[40:168, 60:188]
        far = mfm.perpendicular_field(big, PIXEL, 75e-9, 20e-9, 5e5, "dhz")[40:168, 60:188]
        far = far + np.random.default_rng(2).normal(0, 0.02 * far.std(), far.shape)
        found = mfm.height_difference(near, far, PIXEL, 0.0, 60e-9)
        self.assertAlmostEqual(found.shift, 25e-9, delta=1.0e-9)
        self.assertEqual(found.scale, 1.0)
        scaled = mfm.height_difference(near, 2 * far, PIXEL, 0.0, 60e-9, scale=True)
        self.assertAlmostEqual(scaled.scale, 2.0, delta=0.25)
        with self.assertRaises(ValueError):
            mfm.height_difference(near, far[:10], PIXEL, 0, 1e-8)

    def test_tilt_round_trip(self):
        field = mfm.perpendicular_field(domains(), PIXEL, 50e-9, 20e-9, 5e5, "hz")
        for power in (2, 3):
            tilted = mfm.tilt_correction(field, PIXEL, 12.0, "x", power, undo=False, mirror=False)
            self.assertGreater(float(np.max(np.abs(tilted - field))), 0.01 * float(np.max(np.abs(field))))
            restored = mfm.tilt_correction(tilted, PIXEL, 12.0, "x", power, undo=True, floor=0.01, mirror=False)
            np.testing.assert_allclose(restored, field, atol=1e-6 * float(np.max(np.abs(field))))
        flat = mfm.tilt_correction(field, PIXEL, 0.0, "y", 2, undo=False, mirror=False)
        np.testing.assert_allclose(flat, field, atol=1e-6 * float(np.max(np.abs(field))))

    def test_perpendicular_field(self):
        x = np.arange(128) * PIXEL[1]
        period = 32 * PIXEL[1]
        stripes = np.tile(np.where(np.cos(2 * math.pi * x / period) >= 0, 1.0, -1.0), (16, 1))
        hz = mfm.perpendicular_field(stripes, PIXEL, 30e-9, 1e-6, 4e5, "hz")
        k = 2 * math.pi / period
        # the fundamental of the square wave (4/π) × M_s/2 × e^(−kh) (a thick film: 1 − e^(−kd) ≈ 1)
        amplitude = float(np.abs(np.fft.rfft(hz[0]))[4]) * 2 / 128
        # (a square wave of 32 samples per period: its fundamental 0.2 % below 4/π)
        self.assertAlmostEqual(amplitude, 4 / math.pi * 2e5 * math.exp(-k * 30e-9), delta=0.005 * amplitude)
        dhz = mfm.perpendicular_field(stripes, PIXEL, 30e-9, 1e-6, 4e5, "dhz")
        numeric = (mfm.perpendicular_field(stripes, PIXEL, 30.01e-9, 1e-6, 4e5, "hz")
                   - mfm.perpendicular_field(stripes, PIXEL, 29.99e-9, 1e-6, 4e5, "hz")) / 0.02e-9
        np.testing.assert_allclose(dhz, numeric, atol=1e-3 * float(np.abs(dhz).max()))
        self.assertAlmostEqual(float(mfm.perpendicular_field(np.ones((8, 8)), PIXEL, 10e-9, 10e-9, 1e5).max()), 0.0)
        walls = mfm.perpendicular_field(stripes, PIXEL, 30e-9, 1e-6, 4e5, "hz", wall_width=20e-9)
        self.assertLess(float(np.abs(walls).max()), float(np.abs(hz).max()))   # (wide walls: a weaker field)
        pattern = mfm.magnetisation_pattern(np.array([[1.0, 5.0], [3.0, 2.0]]))
        np.testing.assert_array_equal(pattern, [[-1, 1], [1, -1]])

    def test_parallel_and_current_fields(self):
        x = np.linspace(0, 400e-9, 401)

        def hz(h):
            return mfm.parallel_field(x, h, 20e-9, 4e5, 200e-9, 200e-9, 5e-9)
        numeric = (hz(30.001e-9) - hz(29.999e-9)) / 0.002e-9
        exact = mfm.parallel_field(x, 30e-9, 20e-9, 4e5, 200e-9, 200e-9, 5e-9, "dhz")
        np.testing.assert_allclose(exact, numeric, atol=1e-6 * float(np.abs(numeric).max()))
        np.testing.assert_allclose(hz(30e-9)[:201], -hz(30e-9)[200:], atol=1e-6 * float(np.abs(hz(30e-9)).max()))
        xs = np.linspace(-2e-6, 2e-6, 5)
        far = mfm.current_stripe_field(xs, 1e-6, 10e-9, 1e-3)
        np.testing.assert_allclose(far, -1e-3 * xs / (2 * math.pi * (xs ** 2 + 1e-12)), rtol=1e-4, atol=1e-9)
        hx = mfm.current_stripe_field(np.array([0.0]), 1e-6, 10e-9, 1e-3, "hx")
        self.assertAlmostEqual(float(hx[0]) / (1e-3 / (2 * math.pi * 1e-6)), 1.0, delta=1e-4)  # (a line: I/(2πh))
        with self.assertRaises(ValueError):
            mfm.current_stripe_field(xs, 0.0, 10e-9, 1e-3)

    def test_probe_response(self):
        m = domains()

        def field(component, offset):
            return mfm.perpendicular_field(m, PIXEL, 50e-9 + offset, 20e-9, 5e5, component)
        dipole = mfm.probe_response(field, "gradient", "dipole", 1e-16)
        np.testing.assert_allclose(dipole, mfm.MU_0 * 1e-16 * field("d2hz", 0.0))
        charge = mfm.probe_response(field, "force", "charge", 1e-8)
        np.testing.assert_allclose(charge, mfm.MU_0 * 1e-8 * field("hz", 0.0))
        bar = mfm.probe_response(field, "force", "bar", magnetisation=1e6, bar=(8e-9, 8e-9, 1e-3), pixel=PIXEL)
        np.testing.assert_allclose(bar, mfm.MU_0 * 1e6 * 64e-18 * field("hz", 0.0), rtol=1e-6,
                                   atol=1e-9 * float(np.abs(bar).max()))  # (a long bar, one pixel wide: a charge)

    def test_transfer_function_and_deconvolution(self):
        field = mfm.perpendicular_field(domains(), PIXEL, 50e-9, 20e-9, 5e5, "hz")
        measured = ndimage.gaussian_filter(field, 2.0, mode="wrap") * 1e-6
        transfer = mfm.transfer_function(measured, field, PIXEL, 1e-6, window=False)
        rows, cols = transfer.image.shape
        self.assertEqual(np.unravel_index(int(np.argmax(transfer.image)), transfer.image.shape), (rows // 2, cols // 2))
        self.assertAlmostEqual(float(transfer.image.sum()) / 1e-6, 1.0, delta=0.02)
        recovered = mfm.deconvolve(measured, transfer.image, 1e-6)
        self.assertGreater(float(np.corrcoef(recovered.ravel(), field.ravel())[0, 1]), 0.999)
        self.assertTrue(np.all(np.diff(transfer.k) > 0))

    def test_separation(self):
        rng = np.random.default_rng(3)
        magnetic = mfm.perpendicular_field(domains(), PIXEL, 50e-9, 20e-9, 5e5, "hz")
        magnetic /= magnetic.std()
        weak = ndimage.gaussian_filter(rng.normal(size=(128, 128)), 10) * 5  # (the magnetic part dominates)
        dominated = mfm.separate_signals(magnetic + weak, np.roll(-magnetic + weak, (2, 3), axis=(0, 1)))
        np.testing.assert_allclose(dominated.shift, (2.0, 3.0), atol=0.3)              # (aligned on the images)
        other = ndimage.gaussian_filter(rng.normal(size=(128, 128)), 10) * 20  # (comparable: std 0.68)
        first = magnetic + other
        second = np.roll(-magnetic + other, (2, 3), axis=(0, 1))
        topography = ndimage.gaussian_filter(rng.normal(size=(128, 128)), 2)
        result = mfm.separate_signals(first, second, reference=(topography, np.roll(topography, (2, 3), (0, 1))))
        np.testing.assert_allclose(result.shift, (2.0, 3.0), atol=0.1)                 # (aligned on the topography)
        inside = np.isfinite(result.magnetic)
        self.assertGreater(float(np.corrcoef(result.magnetic[inside], magnetic[inside])[0, 1]), 0.99)
        self.assertGreater(float(np.corrcoef(result.other[inside], other[inside])[0, 1]), 0.99)
        plain = mfm.separate_signals(first, -magnetic + other, align=False)
        np.testing.assert_allclose(plain.magnetic, magnetic)

    def test_domain_statistics(self):
        x = np.arange(256)
        yy, xx = np.indices((256, 256))
        for name, image in (("vertical", np.tile(np.where((x // 8) % 2 == 0, 1.0, -1.0), (256, 1))),
                            ("diagonal", np.where(((xx + yy) / (8 * math.sqrt(2))).astype(int) % 2 == 0, 1.0, -1.0))):
            with self.subTest(stripes=name):
                stats = mfm.domain_statistics(image, (1e-8, 1e-8), smooth=0)
                self.assertAlmostEqual(stats.domain_width, 80e-9, delta=4e-9)
                self.assertAlmostEqual(stats.period, 160e-9, delta=2e-9)
                self.assertAlmostEqual(stats.up_share, 0.5, delta=0.01)
        bubbles = -np.ones((128, 128))
        yy, xx = np.indices((128, 128))
        for cy, cx in ((30, 30), (30, 90), (90, 30), (90, 90), (60, 60)):
            bubbles[(yy - cy) ** 2 + (xx - cx) ** 2 <= 36] = 1
        stats = mfm.domain_statistics(bubbles, (1e-8, 1e-8), smooth=0)
        self.assertEqual(len(stats.bubbles), 5)
        np.testing.assert_allclose(stats.bubbles, 2 * math.sqrt(113 / math.pi) * 1e-8, rtol=0.01)  # (113 px each)
        self.assertEqual(stats.up_domains, 5)
        self.assertEqual(stats.down_domains, 1)


def mfm_image(name: str, data: np.ndarray, unit: str = "°") -> ImageData:
    rows, cols = data.shape
    return ImageData(name=name, source_path=Path(name), source_format="t", x_size=cols * PIXEL[1],
                     y_size=rows * PIXEL[0], channels=[Channel(name="Phase", unit=unit, data=data)])


class MainWindowTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1500, 950)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)

    def test_menu_and_every_tool(self):
        main = self.main
        field = mfm.perpendicular_field(domains(), PIXEL, 60e-9, 20e-9, 5e5, "d2hz")
        phase = -200 / 2.8 * mfm.MU_0 * 1e-16 * field * 180 / math.pi
        first = main.add_data_window(mfm_image("mfm.sxm", phase)).widget()
        main.add_data_window(mfm_image("opposite.sxm", np.roll(-phase, (1, 2), (0, 1))))
        main.add_data_window(mfm_image("higher.sxm", mfm.shift_height(phase, PIXEL, 25e-9)))
        APP.processEvents()
        texts = [a.text() for a in main.mfm_menu.actions()]
        self.assertEqual(len(texts), 8)
        self.assertEqual(main.mfm_menu.title(), "&Magnetic force microscopy...")
        for kind, cls in MFM_DIALOGS.items():
            with self.subTest(tool=kind):
                main.mdi.setActiveSubWindow(first.parentWidget())
                main._update_advanced_actions()
                self.assertTrue(main.mfm_actions[kind].isEnabled())
                before = len(main.data_windows())
                cls.exec = lambda dialog: (dialog.update_result(), dialog.done(ACCEPTED), ACCEPTED)[-1]
                try:
                    opened = main.mfm_dialog(kind)
                finally:
                    del cls.exec
                self.assertTrue(opened)
                self.assertEqual(len(main.data_windows()), before + len(opened))
        stats = main.data_windows()[-2].widget().dataset  # (Domain analysis: the domains, then the spectrum)
        self.assertIsInstance(stats, ImageData)
        self.assertIsInstance(main.data_windows()[-1].widget().dataset, SpectrumData)

    def test_force_gradient_window_reads_the_signal(self):
        window = self.main.add_data_window(mfm_image("f.sxm", np.zeros((32, 32)) + 1.0, "Hz")).widget()
        APP.processEvents()
        dialog = MFM_DIALOGS["gradient"](window, self.main)
        self.assertEqual(dialog.combo_signal.currentData(), "frequency")
        dialog.close()

    def test_tools_need_a_scan_and_the_domains_give_a_mask(self):
        main = self.main
        plain = ImageData(name="plain", source_path=Path("plain"), source_format="t", x_size=0.0, y_size=0.0,
                          channels=[Channel(name="Phase", unit="°", data=domains((32, 32)))])
        main.add_data_window(plain)
        APP.processEvents()
        shown = []
        original = QtWidgets.QMessageBox.information
        QtWidgets.QMessageBox.information = lambda *args, **kwargs: shown.append(args[2])
        try:
            self.assertEqual(main.mfm_dialog("lift_shift"), [])
        finally:
            QtWidgets.QMessageBox.information = original
        self.assertIn("metres", shown[0])
        window = main.add_data_window(mfm_image("d.sxm", domains())).widget()
        APP.processEvents()
        dialog = DomainDialog(window, main)
        dialog.set_mask.connect(main._grains_as_mask)
        dialog.btn_mask.click()
        self.assertIsNotNone(window.mask)
        self.assertAlmostEqual(float(window.mask.mean()), dialog.stats.up_share, places=6)
        self.assertIn("Up share", dialog.copy())
        dialog.close()


if __name__ == "__main__":
    unittest.main()
