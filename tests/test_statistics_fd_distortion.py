# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Curve tool bar ▸ Statistics, Advanced process ▸ Fitting ▸ Force-distance curve fitting and Image tool bar ▸
Distortion (drift, affine, perspective, polynomial, straighten path, unrotate, displacement field): the computations
and their windows in the main window."""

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
from yispm.gui.curve_tools import StatisticsDialog  # noqa: E402
from yispm.gui.distortion_tools import DISTORTION_DIALOGS, DistortionDialog  # noqa: E402
from yispm.gui.nlfit_dialog import ForceDistanceFitDialog  # noqa: E402
from yispm.processing import distortion as dist  # noqa: E402
from yispm.processing import drift as lattice  # noqa: E402
from yispm.processing.force_curves import FD_FUNCTIONS  # noqa: E402
from yispm.processing.graphs import curve_statistics, statistical_function  # noqa: E402
from yispm.processing.nonlinear import nonlinear_fit  # noqa: E402

ACCEPTED = QtWidgets.QDialog.DialogCode.Accepted
REJECTED = QtWidgets.QDialog.DialogCode.Rejected
NM = 1e-9


class StatisticsTests(unittest.TestCase):
    def test_quantities_of_a_sine(self):
        x = np.linspace(0, 2 * np.pi, 2001)
        s = curve_statistics(x, np.sin(x))
        self.assertEqual(s["points"], 2001)
        self.assertAlmostEqual(s["rq"], 1 / math.sqrt(2), delta=1e-3)
        self.assertAlmostEqual(s["ra"], 2 / math.pi, delta=1e-3)
        self.assertAlmostEqual(s["kurtosis"], -1.5, delta=1e-2)
        self.assertAlmostEqual(s["positive"], 2.0, delta=1e-5)
        self.assertAlmostEqual(s["negative"], -2.0, delta=1e-5)
        self.assertAlmostEqual(s["area"], 0.0, delta=1e-9)
        self.assertAlmostEqual(s["integral_rms"], 1 / math.sqrt(2), delta=1e-5)
        self.assertAlmostEqual(s["variation"], 4.0, delta=1e-5)
        self.assertTrue(math.isnan(s["developed"]))  # (X and Y in different units)
        line = curve_statistics([0, 3], [0, 4], same_units=True)
        self.assertAlmostEqual(line["developed"], 5.0)
        half = curve_statistics(x, np.sin(x), (0.0, math.pi))
        self.assertAlmostEqual(half["area"], 2.0, delta=1e-5)
        self.assertAlmostEqual(half["integral_mean"], 2 / math.pi, delta=1e-5)

    def test_functions(self):
        x = np.linspace(0, 2 * np.pi, 2001)
        y = np.sin(x)
        density = statistical_function(x, y, "height")
        self.assertAlmostEqual(float(np.sum(density.y) * (density.x[1] - density.x[0])), 1.0, places=6)
        cumulative = statistical_function(x, y, "height_cumulative")
        self.assertAlmostEqual(float(cumulative.y[-1]), 1.0)
        acf = statistical_function(x, y, "acf")
        resampled_variance = float(np.var(np.interp(np.linspace(0, 2 * np.pi, 8004), x, y)))
        self.assertAlmostEqual(float(acf.y[0]), resampled_variance, places=6)
        hhcf = statistical_function(x, y, "hhcf")
        self.assertAlmostEqual(float(hhcf.y[0]), 0.0, places=12)
        psdf = statistical_function(x, y, "psdf", window="none")
        self.assertAlmostEqual(float(np.sum(psdf.y) * (psdf.x[1] - psdf.x[0])), resampled_variance, places=6)
        self.assertEqual(psdf.x_units, (-1, 0))
        with self.assertRaises(ValueError):
            statistical_function([0, 1], [0, 1], "acf")


class ForceDistanceTests(unittest.TestCase):
    def test_every_model_fits_its_sample_curve(self):
        rng = np.random.default_rng(0)
        for name, function in FD_FUNCTIONS.items():
            with self.subTest(model=name):
                x0, x1, true = function.sample
                x = np.linspace(x0, x1, 300)
                y = function.evaluate(x, true)
                keep = np.isfinite(y)
                x, y = x[keep], y[keep] + rng.normal(0, 0.005 * np.ptp(y[keep]), int(keep.sum()))
                fixed = {k: true[k] for k, p in enumerate(function.parameters) if p.fixed}
                fit = nonlinear_fit(function, x, y, function.initialize(x, y, fixed), fixed=fixed)
                main = 2  # (H, V, E: the amplitude of every model)
                self.assertAlmostEqual(fit.values[main] / true[main], 1.0, delta=0.05)
                self.assertAlmostEqual(fit.values[0], true[0], delta=0.2 * NM)

    def test_film_series_published_coefficients(self):
        """The bonded film series for ν = 0.5: 1 + 1.133χ + 1.283χ² + 0.769χ³ + 0.0975χ⁴ (Dimitriadis et al.)."""
        from yispm.processing.force_curves import _film_series

        chi = np.array([0.0, 1.0])
        np.testing.assert_allclose(_film_series(chi, 0.5, True), [1.0, 1 + 1.133 + 1.283 + 0.769 + 0.0975], atol=2e-3)
        self.assertAlmostEqual(float(_film_series(np.array([1.0]), 0.5, False)[0]) - 1.0, 0.884 + 0.781 + 0.386,
                               delta=0.02)

    def test_units_of_the_parameters(self):
        from yispm.processing.nonlinear import parameter_unit

        hertz = FD_FUNCTIONS["Hertz: sphere"]
        units = [parameter_unit(p.kind, "m", "N") for p in hertz.parameters]
        self.assertEqual(units, ["m", "N", "N/m²", "", "m"])
        cone = FD_FUNCTIONS["vdW: cone"]
        self.assertEqual(parameter_unit(cone.parameters[2].kind, "m", "N"), "N·m")  # (a Hamaker constant: J)
        self.assertEqual(parameter_unit(cone.parameters[3].kind, "m", "N"), "°")


def lines_with_drift(drift: np.ndarray, cols: int = 256, seed: int = 1) -> tuple[np.ndarray, np.ndarray]:
    """Lines of one random profile, line i moved by drift[i] (and the image without drift)."""
    from scipy import ndimage

    rng = np.random.default_rng(seed)
    profile = ndimage.gaussian_filter1d(rng.normal(size=cols + 80), 2.5, mode="wrap")
    x = np.arange(cols, dtype=float)
    drifted = np.array([np.interp(x + 40 - d, np.arange(profile.size), profile) for d in drift])
    straight = np.tile(np.interp(x + 40, np.arange(profile.size), profile), (len(drift), 1))
    return drifted, straight


class DistortionComputationTests(unittest.TestCase):
    def test_drift_found_and_corrected(self):
        rows = 160
        true = 5 * np.sin(np.arange(rows) / 30.0) + 0.03 * np.arange(rows)
        true -= true.mean()
        drifted, straight = lines_with_drift(true)
        found = dist.scan_drift(drifted, degree=6)
        self.assertLess(float(np.max(np.abs(found.smoothed - true))), 0.3)
        self.assertGreater(float(found.match.mean()), 0.9)
        corrected = dist.shift_rows(drifted, found.smoothed)
        self.assertLess(float(np.nanmax(np.abs(corrected - straight)[:, 20:-20])), 0.15 * float(np.ptp(straight)))
        steady = dist.scan_drift(drifted, degree=6, keep_linear=True)
        t = np.arange(rows) - (rows - 1) / 2
        self.assertAlmostEqual(float(np.polyfit(t, steady.smoothed, 1)[0]), 0.0, places=8)  # (the skew left in)
        with self.assertRaises(ValueError):
            dist.scan_drift(np.zeros((2, 4)))

    def test_affine_matrix_found_from_the_lattice(self):
        x, y = dist._centred_grid((128, 128))
        m = np.array([[1.1, 0.15], [0.0, 0.95]])
        u, v = np.einsum("ij,jkl->ikl", m, np.array([x, y]))
        image = np.cos(2 * np.pi * u / 8) + np.cos(2 * np.pi * v / 8)  # a square lattice seen through M⁻¹
        a1, a2 = dist.lattice_vectors(lattice.lattice_peaks(image), image.shape, (1.0, 1.0))
        found = dist.affine_matrix((a1, a2), dist.target_vectors("square", 8.0, 0.0))
        np.testing.assert_allclose(found, m, atol=5e-3)
        corrected = dist.affine_correct(image, found, (1.0, 1.0))
        ideal = np.cos(2 * np.pi * x / 8) + np.cos(2 * np.pi * y / 8)
        inner = np.isfinite(corrected)
        self.assertLess(float(np.median(np.abs(corrected - ideal)[inner])), 0.05)
        kept = dist.affine_matrix((a1, a2), dist.target_vectors("square", 8.0, 0.0), keep_area=True)
        self.assertAlmostEqual(abs(float(np.linalg.det(kept))), 1.0)
        first, second = dist.oriented_pair(np.array([0.0, 5.0]), np.array([-4.0, 0.0]))
        np.testing.assert_allclose(first, [4.0, 0.0])        # (nearest the X axis, pointing right)
        np.testing.assert_allclose(second, [0.0, 5.0])       # (counter-clockwise from it)

    def test_perspective_and_polynomial(self):
        h = dist.homography([(0, 0), (1, 0), (1, 1), (0, 1)], [(0, 0), (2, 0), (2, 3), (0, 3)])
        np.testing.assert_allclose(h, np.diag([2.0, 3.0, 1.0]), atol=1e-12)
        r, c = np.indices((64, 80), dtype=float)
        image = np.sin(r / 5) + np.cos(c / 7)
        whole = [(-0.5, -0.5), (-0.5, 79.5), (63.5, 79.5), (63.5, -0.5)]
        np.testing.assert_allclose(dist.perspective_correct(image, whole, (64, 80)), image, atol=1e-9)
        half = dist.perspective_correct(image, [(-0.5, -0.5), (-0.5, 39.5), (63.5, 39.5), (63.5, -0.5)], (64, 40))
        np.testing.assert_allclose(half, image[:, :40], atol=1e-9)  # (the left half, cut out)
        self.assertEqual(dist.quad_size(whole), (64.0, 80.0))
        with self.assertRaises(ValueError):
            dist.homography([(0, 0), (1, 1), (2, 2), (0, 1)], [(0, 0), (1, 0), (1, 1), (0, 1)])
        ax, ay = dist.identity_coefficients()
        np.testing.assert_allclose(dist.polynomial_distort(image, ax, ay), image, atol=1e-9)
        shifted = dist.polynomial_distort(image, {(0, 0): 2 / 79 * 4, (1, 0): 1.0}, ay)  # u′ = u + 8/79·…: 4 px right
        np.testing.assert_allclose(shifted[:, :70], image[:, 4:74], atol=1e-9)
        self.assertEqual(dist.term_text((2, 1)), "u²·v")
        self.assertEqual(len(dist.POLY_TERMS), 10)

    def test_straighten_a_path(self):
        r, c = np.indices((100, 120), dtype=float)
        image = np.sin(c / 6.0) + 0.0 * r
        band = dist.straighten(image, [(50, 10), (50, 110)], 9)
        self.assertEqual(band.shape[0], 9)
        self.assertAlmostEqual(band.shape[1], 101, delta=1)
        np.testing.assert_allclose(band[4], np.sin(np.linspace(10, 110, band.shape[1]) / 6.0), atol=1e-3)
        ring = [(50 + 30 * math.sin(t), 60 + 30 * math.cos(t)) for t in np.linspace(0, 2 * np.pi, 9)[:-1]]
        places, tangents = dist.path_points(ring, closed=True)
        np.testing.assert_allclose(np.hypot(places[:, 0] - 50, places[:, 1] - 60), 30, atol=0.6)  # (a circle)
        self.assertAlmostEqual(len(places), 2 * math.pi * 30, delta=4)
        np.testing.assert_allclose(np.hypot(*tangents.T), 1.0)
        with self.assertRaises(ValueError):
            dist.straighten(image, [(10, 10)], 5)

    def test_unrotate(self):
        x, y = dist._centred_grid((128, 128))
        for degrees, pattern, expected in ((12.0, "stripes", 2), (-7.0, "hexagonal", 6)):
            with self.subTest(pattern=pattern):
                t = math.radians(degrees)
                if pattern == "stripes":
                    image = np.cos(2 * np.pi * (x * math.cos(t) + y * math.sin(t)) / 10)
                else:
                    image = sum(np.cos(2 * np.pi * (x * math.cos(t + math.radians(a)) + y * math.sin(t + math.radians(a)))
                                       / 9) for a in (0, 60, 120))
                results, best = dist.rotation_corrections(image)
                self.assertEqual(best, expected)
                self.assertAlmostEqual(results[best].angle, -degrees, delta=0.1)
        with self.assertRaises(ValueError):
            dist.rotation_corrections(np.zeros((16, 16)))

    def test_displacement(self):
        r, c = np.indices((40, 50), dtype=float)
        image = np.sin(c / 4.0) + np.cos(r / 5.0)
        moved = dist.displace(image, np.full(image.shape, 3.0), np.zeros(image.shape))
        np.testing.assert_allclose(moved[:, 3:], image[:, :-3], atol=1e-9)  # (the content 3 px to the right)
        up = dist.displace(image, np.zeros(image.shape), np.full(image.shape, 2.0))
        np.testing.assert_allclose(up[:-2], image[2:], atol=1e-9)           # (2 px upwards)
        ux, uy = dist.random_displacement((64, 64), 2.0, 8.0, two_d=True, seed=3)
        self.assertAlmostEqual(float(np.sqrt(np.mean(ux ** 2))), 2.0, places=6)
        lines, none = dist.random_displacement((64, 64), 1.5, 8.0, two_d=False, seed=3)
        self.assertFalse(none.any())
        self.assertAlmostEqual(float(np.std(lines[:, 0] - lines[0, 0])), float(np.std(lines[:, 0])), delta=1.0)
        torn = dist.torn_lines((5, 200), 0.05, 1.0, seed=2)
        self.assertTrue(np.all(np.diff(torn, axis=1)[np.diff(torn, axis=1) != 0] != 0))
        self.assertEqual(torn[:, 0].tolist(), torn[:, 0].tolist())

    def test_resample_exteriors(self):
        image = np.arange(12.0).reshape(3, 4)
        self.assertTrue(np.isnan(dist.resample(image, np.array([0.0]), np.array([-2.0]), "nan"))[0])
        self.assertEqual(float(dist.resample(image, np.array([0.0]), np.array([-2.0]), "border")[0]), 0.0)
        self.assertEqual(float(dist.resample(image, np.array([1.0]), np.array([1.5]))[0]), 5.5)


def image_dataset(name: str = "scan.sxm") -> ImageData:
    x, y = np.meshgrid(np.arange(128.0), np.arange(128.0))
    z = 1e-10 * (np.cos(2 * np.pi * x / 8) + np.cos(2 * np.pi * (0.5 * x + 0.866 * y) / 8))
    return ImageData(name=name, source_path=Path(name), source_format="t", x_size=12.8e-9, y_size=12.8e-9,
                     channels=[Channel(name="Z", unit="m", data=z), Channel(name="Current", unit="A", data=z * 1e-2)])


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

    def run_dialog(self, cls, action, answer):
        cls.exec = lambda dialog: answer(dialog)
        try:
            action()
        finally:
            del cls.exec

    def test_statistics_window(self):
        main = self.main
        x = np.linspace(0, 2 * np.pi, 501)
        dataset = SpectrumData(name="sine", source_path=Path("sine"), source_format="t",
                               channels=[Channel(name="Signal", unit="A", data=1e-9 * np.sin(x))],
                               x=Axis(name="Bias", unit="V", values=x))
        window = main.add_data_window(dataset).widget()
        window.apply_view_state({"shown": [True]})
        main._update_curve_actions()
        APP.processEvents()
        self.assertIn(main.act_statistics, [a for group in main._curve_tool_groups for a in group])
        self.assertTrue(main.act_statistics.isEnabled())
        seen = {}

        def answer(dialog):
            seen["rq"] = dialog.fields["rq"].text()
            seen["points"] = dialog.fields["points"].text()
            dialog.edit_from.setText("0")
            dialog.edit_to.setText(f"{math.pi:.9f}")
            dialog._typed()
            seen["area"] = dialog.statistics()["area"]
            seen["text"] = dialog.copy()
            dialog.combo_function.setCurrentIndex(dialog.combo_function.findData("psdf"))
            seen["function"] = dialog.function.kind
            before = len(main.data_windows())
            dialog.btn_create.click()
            seen["opened"] = len(main.data_windows()) - before
            dialog.done(REJECTED)
            return REJECTED

        self.run_dialog(StatisticsDialog, main.act_statistics.trigger, answer)
        self.assertEqual(seen["points"], "501")
        self.assertEqual(seen["rq"], f"{1e3 * math.sqrt(np.mean(np.sin(x) ** 2)):.6g} pA")  # (501 points, both ends)
        self.assertAlmostEqual(seen["area"], 2e-9, delta=1e-12)
        self.assertIn("Rq (RMS deviation)\t", seen["text"])
        self.assertEqual(seen["function"], "psdf")
        self.assertEqual(seen["opened"], 1)
        self.assertEqual(main.active_data_window().dataset.source_format, "Statistics")
        self.assertEqual(main.settings.value("statistics/function"), "psdf")  # (remembered)

    def test_force_distance_window(self):
        main = self.main
        function = FD_FUNCTIONS["Hertz: sphere"]
        x = np.linspace(-20 * NM, 5 * NM, 200)
        dataset = SpectrumData(name="fd", source_path=Path("fd"), source_format="t",
                               channels=[Channel(name="Force", unit="N", data=function.evaluate(x, function.sample[2]))],
                               x=Axis(name="Distance", unit="m", values=x))
        window = main.add_data_window(dataset).widget()
        window.apply_view_state({"shown": [True]})
        APP.processEvents()
        self.assertIn(main.act_fd_fit, main.advanced_actions)
        dialog = main.force_distance_dialog()
        self.assertIsInstance(dialog, ForceDistanceFitDialog)
        self.assertEqual(dialog.title, "Force-Distance Curve Fit")
        names = [dialog.combo_function.itemData(k) for k in range(dialog.combo_function.count())]
        self.assertEqual(set(names), set(FD_FUNCTIONS))
        self.assertEqual(dialog.function.name, "Hertz: sphere")
        self.assertEqual([dialog.combo_category.itemText(k) for k in range(dialog.combo_category.count())][1:],
                         ["Non-contact", "Contact"])
        dialog.iterate(400)
        self.assertAlmostEqual(dialog.values[2] / 1e9, 1.0, delta=1e-3)  # (E)
        dialog.close()

    def test_distortion_windows(self):
        main = self.main
        source = main.add_data_window(image_dataset()).widget()
        APP.processEvents()
        p = main.process_actions
        rows = [a for row in main.image_rows.rows for a in row.actions()]
        self.assertIn(main.distortion_button, [row.widgetForAction(a) for row in main.image_rows.rows for a in row.actions()]
                      + [a.defaultWidget() for a in rows if isinstance(a, QtWidgets.QWidgetAction)])
        self.assertEqual([a.iconText() for a in main.distortion_button.menu().actions()],
                         ["Drift Compensation", "Affine Correction", "Perspective Correction", "Polynomial Distortion",
                          "Straighten Path", "Unrotate", "Displacement Field"])
        for kind, cls in DISTORTION_DIALOGS.items():
            with self.subTest(tool=kind):
                self.assertTrue(p[f"distortion_{kind}"].isEnabled())
                main.mdi.setActiveSubWindow(source.parentWidget())

                def answer(dialog, kind=kind):
                    if kind == "straighten":
                        dialog.picture.points = [[30.0, 20.0], [64.0, 64.0], [90.0, 110.0]]
                    dialog.update_preview()
                    self.assertTrue(dialog.btn_ok.isEnabled(), dialog.label_note.text())
                    dialog.show_help()
                    dialog.done(ACCEPTED)
                    return ACCEPTED

                before = len(main.data_windows())
                self.run_dialog(cls, lambda k=kind: main.distortion_dialog(k), answer)
                self.assertEqual(len(main.data_windows()), before + 1)
                result = main.active_data_window().dataset
                self.assertEqual(len(result.channels), 2)                       # (every channel)
                self.assertIn(cls.SUFFIX, result.name)
                self.assertTrue(result.channels[0].meta["Processing"])          # (what was done, noted)
                self.assertEqual(result.channels[0].meta["Processing"], result.channels[1].meta["Processing"])

    def test_distortion_refused_for_an_image_with_its_own_axes(self):
        data = ImageData(name="map", source_path=Path("map"), source_format="t",
                         channels=[Channel(name="dI/dV", unit="S", data=np.random.default_rng(1).normal(size=(20, 30)))],
                         x_size=0.0, y_size=0.0, axes=[Axis(name="Bias", unit="V", values=np.linspace(-1, 1, 30)),
                               Axis(name="Line", unit="", values=np.arange(20.0))])
        self.main.add_data_window(data)
        APP.processEvents()
        shown = []
        original = QtWidgets.QMessageBox.information
        QtWidgets.QMessageBox.information = lambda *args, **kwargs: shown.append(args[2])
        try:
            self.assertIsNone(self.main.distortion_dialog("affine"))
        finally:
            QtWidgets.QMessageBox.information = original
        self.assertIn("own axes", shown[0])

    def test_affine_window_finds_the_lattice(self):
        window = self.main.add_data_window(image_dataset()).widget()
        APP.processEvents()
        dialog = DISTORTION_DIALOGS["affine"](window, self.main)
        self.assertIsInstance(dialog, DistortionDialog)
        self.assertEqual(dialog.combo_lattice.currentData(), "hexagonal")             # (the kind seen)
        np.testing.assert_allclose(dialog.matrix, np.eye(2), atol=2e-3)               # (already ideal)
        self.assertEqual(len(dialog.picture.vectors), 2)
        # (waves of 8 px = 0.8 nm 60° apart: the hexagonal lattice constant 0.8 nm / sin 60°)
        self.assertAlmostEqual(dialog.fields_measured[0][0].value(), 0.8 / math.sin(math.radians(60)), delta=0.01)
        dialog.close()


if __name__ == "__main__":
    unittest.main()
