# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Advanced process ▸ Fitting ▸ Nonlinear curve fit: the functions and their starting values, the
Levenberg–Marquardt iterations, fixed parameters and bounds, the statistics (against the linear fit), the derived
parameters, and the dialog on a curve window."""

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

from yispm.core.data import Axis, Channel, SpectrumData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.data_windows import create_data_window  # noqa: E402
from yispm.gui.nlfit_dialog import FIXED, VALUE, NonlinearFitDialog  # noqa: E402
from yispm.processing.fitting import linear_fit  # noqa: E402
from yispm.processing.nonlinear import (ALL, CATEGORIES, FUNCTIONS, Bound, functions_of,  # noqa: E402
                                         nonlinear_fit, parameter_unit)

# x range and parameters of each function's test curve
CASES = {
    "Allometric1": (0.1, 10, (2.0, 1.3)),
    "Beta": (-5, 5, (0.2, 0.5, 2.0, 6.0, 3.0, 5.0)),
    "Boltzmann": (-5, 5, (1.0, 3.0, 0.7, 0.8)),
    "dHyperbl": (0, 10, (1.0, 0.4, 2.0, 6.0, 0.05)),
    "ExpAssoc": (0, 10, (0.5, 1.0, 0.7, 2.0, 5.0)),
    "ExpDec1": (0, 10, (0.3, 2.0, 1.7)),
    "ExpDec2": (0, 10, (0.1, 2.0, 0.4, 1.0, 3.0)),
    "ExpDec3": (0, 20, (0.1, 2.0, 0.3, 1.0, 2.0, 1.0, 9.0)),
    "ExpGrow1": (0, 5, (0.5, 0.0, 0.3, 1.2)),
    "ExpGrow2": (0, 5, (0.5, 0.0, 0.3, 0.6, 0.1, 2.0)),
    "Gauss": (-5, 5, (0.2, 0.4, 1.5, 2.0)),
    "GaussAmp": (-5, 5, (0.2, -0.4, 0.8, 1.5)),
    "Hyperbl": (0, 10, (3.0, 1.5)),
    "LJForce": (0.95, 4, (1.0, 1.0, 0.0)),
    "LJPotential": (0.9, 4, (1.0, 1.0, 0.0)),
    "Logistic": (0.05, 10, (0.2, 2.0, 1.5, 2.5)),
    "LogNormal": (0.05, 5, (0.1, 1.2, 0.4, 2.0)),
    "Lorentz": (-5, 5, (0.1, -0.5, 1.2, 3.0)),
    "MorseForce": (0.8, 4, (1.0, 1.0, 0.4)),
    "MorsePotential": (0.6, 4, (1.0, 1.0, 0.5)),
    "Poisson": (0, 15, (0.01, 4.5)),
    "Pulse": (0, 10, (0.1, 1.0, 2.0, 0.6, 2.0, 2.5)),
    "Rational0": (0, 10, (0.3, 1.0, 2.0)),
    "Sine": (0, 10, (0.6, 1.7, 1.3, 0.4)),
    "Voigt": (-5, 5, (0.1, 0.3, 2.0, 1.0, 0.8)),
}
ILL_CONDITIONED = {"dHyperbl", "ExpDec2", "ExpDec3", "ExpGrow2", "ExpAssoc"}  # (several sets fit nearly as well)


def noisy(name: str, noise: float = 0.002, points: int = 400, seed: int = 1):
    low, high, truth = CASES[name]
    x = np.linspace(low, high, points)
    clean = FUNCTIONS[name].evaluate(x, truth)
    return x, clean + noise * np.ptp(clean) * np.random.default_rng(seed).standard_normal(points), np.array(truth)


def peak_dataset(curves: int = 1) -> SpectrumData:
    """A Gaussian peak in dI/dV (S) against bias (V), on a background, one curve per (slightly different) height."""
    v = np.linspace(-0.02, 0.02, 401)
    rng = np.random.default_rng(3)
    channels = []
    for k in range(curves):
        didv = 1e-10 + (1 + 0.2 * k) * 1.5e-9 * np.exp(-((v - 2e-3) ** 2) / (2 * 1.2e-3 ** 2))
        channels.append(Channel(name=f"dIdV {k}", unit="S", data=didv + 2e-12 * rng.standard_normal(v.size)))
    return SpectrumData(name="peak.dat", source_path=Path("peak.dat"), source_format="test",
                        x=Axis(name="Bias", unit="V", values=v), channels=channels)


class FunctionTests(unittest.TestCase):
    def test_the_functions(self):
        self.assertEqual(len(FUNCTIONS), 25)                                     # (Morse, Lennard-Jones: 4)
        self.assertEqual(list(FUNCTIONS), sorted(FUNCTIONS, key=str.lower))       # as listed in the dialog
        self.assertEqual(len(functions_of(ALL)), 25)
        self.assertEqual(sum(len(functions_of(c)) for c in CATEGORIES[1:]), 25)  # each in one category
        self.assertEqual(len(functions_of("Interatomic forces")), 4)
        for function in FUNCTIONS.values():
            low, high, sample = function.sample
            self.assertEqual(len(sample), len(function.parameters), function.name)
            self.assertTrue(np.all(np.isfinite(function.evaluate(np.linspace(low, high, 50), sample))), function.name)
            self.assertIn("def ", function.source())                             # the Code tab
        self.assertEqual(parameter_unit("xy", "V", "S"), "S·V")
        self.assertEqual(parameter_unit("y/x", "V", "S"), "S/V")
        self.assertEqual(parameter_unit("1/x", "s", ""), "1/s")

    def test_every_function_fitted_from_its_starting_values(self):
        for name in CASES:
            with self.subTest(function=name):
                function = FUNCTIONS[name]
                x, y, truth = noisy(name)
                fixed = {1: 0.0} if name.startswith("ExpGrow") else None             # (x0 fixed, as by default)
                start = function.initialize(x, y, fixed)
                self.assertTrue(np.all(np.isfinite(start)))
                fit = nonlinear_fit(function, x, y, start, fixed=fixed)
                self.assertTrue(fit.converged, fit.message)
                self.assertGreater(fit.r2, 0.9995)
                if name not in ILL_CONDITIONED:
                    np.testing.assert_allclose(fit.values, truth, rtol=0.03, atol=0.03)

    def test_statistics_as_the_linear_fit(self):
        """Rational0 with a = 0 is a straight line: the same values, errors, R², bands and residuals."""
        rng = np.random.default_rng(5)
        x = np.linspace(0, 10, 60)
        y = 1.5 + 0.7 * x + rng.normal(0, 0.3, x.size)
        weights = 1 / (0.2 + 0.05 * x) ** 2
        for w in (None, weights):
            line = linear_fit(x, y, weights=w)
            fit = nonlinear_fit(FUNCTIONS["Rational0"], x, y, [0.0, 1.0, 1.0], weights=w, fixed={0: 0.0})
            np.testing.assert_allclose(fit.values[1:], line.coefficients, rtol=1e-7)
            np.testing.assert_allclose(fit.errors[1:], line.errors, rtol=1e-5)
            self.assertEqual(fit.errors[0], 0.0)                                  # fixed
            for key in ("R-Square (COD)", "Adj. R-Square", "Reduced Chi-Sqr", "Durbin-Watson", "AIC", "BIC"):
                self.assertAlmostEqual(fit.statistics()[key], line.statistics()[key], places=6, msg=key)
            np.testing.assert_allclose(fit.bands(x), line.bands(x), rtol=1e-5)
            for kind in ("standardized", "studentized", "deleted"):
                np.testing.assert_allclose(fit.residuals_of(kind), line.residuals_of(kind), rtol=1e-5)
            regression, residual, uncorrected, corrected = fit.anova()
            self.assertAlmostEqual(regression[2] + residual[2], uncorrected[2])
            self.assertEqual((regression[1], residual[1], corrected[1]), (2, 58, 59))

    def test_peaks_at_the_scale_of_spectra(self):
        """dI/dV in S against bias in V: the parameters, their errors and the derived FWHM and height."""
        v = np.linspace(-0.02, 0.02, 801)
        rng = np.random.default_rng(2)
        for name, truth, fwhm, height in (("Gauss", (1e-10, 2e-3, 1.5e-3, 3e-12), math.sqrt(2 * math.log(2)) * 1.5e-3,
                                           3e-12 / (1.5e-3 * math.sqrt(math.pi / 2))),
                                          ("Lorentz", (2e-10, -1e-3, 2e-3, 4e-12), None, 2 * 4e-12 / (math.pi * 2e-3)),
                                          ("Voigt", (1e-10, 0.0, 3e-12, 1e-3, 8e-4),
                                           0.5346 * 8e-4 + math.sqrt(0.2166 * 8e-4 ** 2 + 1e-3 ** 2), None)):
            with self.subTest(function=name):
                function = FUNCTIONS[name]
                clean = function.evaluate(v, truth)
                y = clean + 1e-3 * np.ptp(clean) * rng.standard_normal(v.size)
                fit = nonlinear_fit(function, v, y, function.initialize(v, y))
                np.testing.assert_allclose(fit.values, truth, rtol=0.01, atol=2e-6)
                self.assertTrue(np.all(fit.errors[1:] < 0.01 * np.maximum(np.abs(fit.values[1:]), 1e-3)))
                derived = {row["name"]: row for row in fit.derived_rows()}
                if fwhm is not None:
                    self.assertAlmostEqual(derived["FWHM"]["value"] / fwhm, 1.0, places=2)
                    self.assertGreater(derived["FWHM"]["error"], 0.0)
                if height is not None:
                    self.assertAlmostEqual(derived["Height"]["value"] / height, 1.0, places=2)

    def test_fixed_parameters_and_bounds(self):
        function = FUNCTIONS["Gauss"]
        x, y, truth = noisy("Gauss")
        start = function.initialize(x, y)
        fit = nonlinear_fit(function, x, y, start, fixed={2: 1.0})                # w kept at 1
        self.assertEqual(fit.values[2], 1.0)
        self.assertEqual(fit.parameters, 3)
        self.assertTrue(math.isnan(fit.t_values[2]))
        bounds = function.default_bounds()
        bounds[2] = Bound(0.0, 1.2, True, False)                                  # 0 < w ≤ 1.2
        fit = nonlinear_fit(function, x, y, start, bounds=bounds)
        self.assertAlmostEqual(fit.values[2], 1.2)                                # (the best w is 1.5)
        bounds[2] = Bound(0.0, 1.2, True, True)                                   # w < 1.2: a hair below
        self.assertLess(nonlinear_fit(function, x, y, start, bounds=bounds).values[2], 1.2)
        with self.assertRaises(ValueError):
            nonlinear_fit(function, x, y, start, bounds=[Bound()] * 2 + [Bound(2.0, 1.0)] + [Bound()])
        with self.assertRaises(ValueError):                                       # a value missing
            nonlinear_fit(function, x, y, [0.0, math.nan, 1.0, 1.0])
        with self.assertRaises(ValueError):                                       # x^1.3 of negative x
            nonlinear_fit(FUNCTIONS["Allometric1"], np.linspace(-1, 1, 20), np.ones(20), [1.0, 1.3])
        self.assertGreater(FUNCTIONS["Beta"].initialize(*noisy("Beta")[:2])[4], 1.0)  # w2 > 1 (its bound)

    def test_iterations_step_by_step(self):
        function = FUNCTIONS["Lorentz"]
        x, y, truth = noisy("Lorentz")
        start = np.array([0.0, 0.5, 3.0, 1.0])                                    # far from the curve
        first = nonlinear_fit(function, x, y, start, iterations=1)
        self.assertEqual(first.iterations, 1)
        self.assertFalse(first.converged)
        self.assertIn("Not converged after 1 iteration", first.message)
        before = float(np.sum((y - function.evaluate(x, start)) ** 2))
        self.assertLess(first.rss, before)                                        # χ² lowered
        done = nonlinear_fit(function, x, y, first.values)                        # on from there
        self.assertTrue(done.converged)
        np.testing.assert_allclose(done.values, truth, rtol=0.03, atol=0.03)
        # x0 and A1 of a growth replace each other: dependency 1
        x, y, _truth = noisy("ExpGrow1")
        fit = nonlinear_fit(FUNCTIONS["ExpGrow1"], x, y, FUNCTIONS["ExpGrow1"].initialize(x, y))
        self.assertGreater(fit.dependency[1], 0.99)

    def test_find_x_and_y(self):
        function = FUNCTIONS["Boltzmann"]
        x, y, truth = noisy("Boltzmann")
        fit = nonlinear_fit(function, x, y, function.initialize(x, y))
        middle = (fit.values[0] + fit.values[1]) / 2
        found = fit.find_x(middle)
        self.assertEqual(len(found), 1)
        self.assertAlmostEqual(found[0], fit.values[2], places=6)                 # the centre x0
        value, low, high = fit.find_y(found[0])
        self.assertAlmostEqual(value, middle)
        self.assertLess(low, value)
        self.assertLess(value, high)
        self.assertEqual(fit.find_x(100.0), [])


class _Windows(unittest.TestCase):
    def setUp(self):
        self.windows = []
        self.dialogs = []

    def tearDown(self):
        for dialog in self.dialogs:
            for child in dialog.findChildren(QtWidgets.QDialog):
                child.close()
            dialog.close()
            dialog.deleteLater()
        for window in self.windows:
            window.close()
            window.deleteLater()
        APP.processEvents()

    def window(self, curves: int = 1):
        dataset = peak_dataset(curves)
        window = create_data_window(dataset)
        window.apply_view_state({"shown": [True] * curves})
        window.resize(700, 500)
        window.show()
        APP.processEvents()
        self.windows.append(window)
        return window

    def dialog(self, window, store=None) -> NonlinearFitDialog:
        dialog = NonlinearFitDialog(window, window.plot, store=store)
        dialog.show()
        APP.processEvents()
        self.dialogs.append(dialog)
        return dialog


class DialogTests(_Windows):
    def test_starting_values_iterations_and_results(self):
        w = self.window()
        dialog = self.dialog(w)
        self.assertEqual(dialog.windowTitle(), "Nonlinear Curve Fit — peak.dat")
        self.assertEqual(dialog.function.name, "Gauss")
        self.assertIsNone(dialog.fit)                                             # starting values only
        self.assertTrue(np.all(np.isfinite(dialog.values)))
        self.assertEqual(len(dialog._overlay), 1)                                 # their curve, dashed
        self.assertEqual(dialog._overlay[0].opts["pen"].style(), QtCore.Qt.PenStyle.DashLine)
        self.assertEqual(dialog.table_params.item(3, 6).text(), "S·V")            # A: an area
        self.assertEqual([dialog.list_pages.item(k).text() for k in range(dialog.list_pages.count())][0],
                         "Function Selection")
        self.assertIn("def _gauss", dialog.text_code.toPlainText())
        one = dialog.iterate(1)
        self.assertEqual(one.iterations, 1)
        dialog.compute()                                                          # Fit until converged
        fit = dialog.fit
        self.assertTrue(fit.converged, fit.message)
        np.testing.assert_allclose(fit.values[1:3], [2e-3, 2.4e-3], rtol=0.01)    # centre, w = 2σ
        self.assertEqual(dialog.table_params.item(1, VALUE).text(), f"{fit.values[1]:.10g}")  # kept for the next
        self.assertEqual(dialog.table_statistics.item(0, 1).text(), "Converged")
        derived = [dialog.table_derived.item(r, 0).text() for r in range(dialog.table_derived.rowCount())]
        self.assertEqual(derived, ["sigma", "FWHM", "Height"])
        self.assertEqual(dialog.table_parameters.horizontalHeaderItem(7).text(), "Dependency")
        self.assertIn("Fit converged", dialog.label_message.text())
        report = dialog.report_text()
        self.assertTrue(report.startswith("Nonlinear Curve Fit of dIdV 0 (peak.dat)"))
        self.assertIn("Derived Parameters", report)
        opened = []
        dialog.open_dataset.connect(lambda dataset, state: opened.append(dataset))
        for what in ("fit", "residuals", "subtract", "divide"):
            dialog.create_window(what)
        self.assertEqual(opened[0].name, "peak.dat (Gauss fit)")
        self.assertIn("FWHM", opened[0].info)
        # a value typed: the results go, the curve of the values drawn again
        item = dialog.table_params.item(2, VALUE)
        item.setText("0.003")
        self.assertIsNone(dialog.fit)
        self.assertEqual(dialog.values[2], 0.003)
        self.assertEqual(dialog.table_statistics.rowCount(), 0)
        item.setText("not a number")                                              # refused
        self.assertEqual(item.text(), "0.003")
        dialog.table_params.item(2, FIXED).setCheckState(QtCore.Qt.CheckState.Checked)
        dialog.compute()
        self.assertEqual(dialog.fit.values[2], 0.003)                             # w fixed
        self.assertEqual(dialog.table_params.item(2, 4).text(), "(fixed)")
        overlay = list(dialog._overlay) + [dialog.range.region]
        dialog.close()
        APP.processEvents()
        self.assertTrue(all(item.scene() is None for item in overlay))           # the graph as it was

    def test_functions_categories_bounds_and_every_curve(self):
        w = self.window(curves=3)
        dialog = self.dialog(w)
        dialog.combo_category.setCurrentText("Exponential")
        names = [dialog.combo_function.itemText(k) for k in range(dialog.combo_function.count())]
        self.assertEqual(names, ["ExpAssoc", "ExpDec1", "ExpDec2", "ExpDec3", "ExpGrow1", "ExpGrow2"])
        self.assertEqual(dialog.function.name, "ExpAssoc")                        # Gauss is not one of them
        dialog.combo_function.setCurrentText("ExpGrow1")
        self.assertEqual(dialog.fixed(), {1: dialog.values[1]})                   # x0 fixed at first
        dialog.combo_category.setCurrentText("Peak Functions")
        dialog.combo_function.setCurrentText("Lorentz")
        self.assertEqual(dialog.table_params.rowCount(), 4)
        self.assertEqual(dialog.bounds()[2].lower, 0.0)                           # w > 0
        dialog.table_bounds.item(2, 4).setText("1e-3")                            # w < 1 mV
        dialog.compute()
        self.assertLess(dialog.fit.values[2], 1e-3)
        dialog.table_bounds.item(2, 4).setText("")
        rows = dialog.fit_all_curves()
        self.assertEqual([row[0] for row in rows], ["dIdV 0", "dIdV 1", "dIdV 2"])
        self.assertEqual(len(rows[0]), 2 + 2 * 4 + 3)
        dialog.iterate(5)
        self.assertEqual(dialog.fit.n, 401)
        dialog.range.set_values(0.0, 0.02)                                        # Manual: nothing fitted again
        self.assertEqual(dialog.fit.n, 401)
        self.assertIn("changed", dialog.label_message.text())

    def test_auto_update_and_settings_kept(self):
        store = QtCore.QSettings(str(Path(SETTINGS_DIR) / "nlfit.ini"), QtCore.QSettings.Format.IniFormat)
        w = self.window()
        dialog = self.dialog(w, store)
        dialog.combo_function.setCurrentText("GaussAmp")
        dialog.check_auto.setChecked(True)
        APP.processEvents()
        self.assertTrue(dialog.fit.converged)
        dialog.range.set_values(-0.005, 0.01)                                     # fitted again, new start
        APP.processEvents()
        self.assertTrue(dialog.fit.converged)
        self.assertLess(dialog.fit.n, 401)
        dialog.spin_iterations.setValue(50)
        dialog.close()
        again = self.dialog(w, store)
        self.assertEqual(again.function.name, "GaussAmp")
        self.assertTrue(again.check_auto.isChecked())
        self.assertEqual(again.spin_iterations.value(), 50)


class SampleCurveTests(_Windows):
    def test_create_window_of_the_sample_curve(self):
        """The sample curve's own Create window (user's wish): the function's shape, against its own x."""
        window = self.window()
        dialog = self.dialog(window)
        opened = []
        dialog.open_dataset.connect(lambda dataset, state: opened.append(dataset))
        item = dialog.sample_plot.getPlotItem()
        button = dialog.sample_plot.create_button
        self.assertFalse(button.isVisible())
        item.mouseHovering = True
        item.updateButtons()
        self.assertTrue(button.isVisible())                                 # (its "A" button hidden: still shown)
        button.clicked.emit(button)
        np.testing.assert_allclose(opened[-1].channels[0].data, dialog.sample_curve.yData)
        self.assertEqual((opened[-1].x.name, opened[-1].x.unit), ("x", ""))


class MainWindowTests(_Windows):
    def test_menu_opens_the_dialog(self):
        main = main_module.MainWindow()
        main.resize(1200, 800)
        main.show()
        APP.processEvents()
        try:
            self.assertIn("&Nonlinear curve fit...", [a.text() for a in main.fitting_menu.actions()])
            self.assertIsNone(main.nonlinear_fit_dialog())                        # no window of curves
            window = main.add_data_window(peak_dataset())
            APP.processEvents()
            main._update_advanced_actions()
            self.assertTrue(main.act_nonlinear_fit.isEnabled())
            dialog = main.nonlinear_fit_dialog()
            self.assertIsInstance(dialog, NonlinearFitDialog)
            self.assertIs(main._advanced_tools[id(window.widget())], dialog)
            dialog.close()
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()
            APP.processEvents()


if __name__ == "__main__":
    unittest.main()
