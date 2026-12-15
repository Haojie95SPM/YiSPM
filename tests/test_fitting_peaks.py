# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Advanced process ▸ Fitting (Linear fit, Polynomial fit) and Peaks/dips and baseline (Peak Analyzer)."""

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
from yispm.gui.data_windows import create_data_window  # noqa: E402
from yispm.gui.fit_tools import CurveFitDialog, power_unit  # noqa: E402
from yispm.gui.peak_analyzer import GOALS, PeakAnalyzer  # noqa: E402
from yispm.processing.fitting import (best_order, compare_orders, fit_mask, fit_weights, linear_fit,  # noqa: E402
                                       polynomial_fit)
from yispm.processing.peaks import (BASELINE_MODES, BaselineSettings, PeakSettings, anchor_baseline,  # noqa: E402
                                     als_baseline, baseline, dataset_baseline, find_anchors, find_peaks, gap_estimate,
                                     integrate_peaks, polynomial_baseline, reference_level, shirley_baseline,
                                     sorted_range, straight_baseline, treat)


def dynes_gap(delta: float = 1.3e-3, gamma: float = 0.05e-3, points: int = 801, tilt: bool = True,
              noise: float = 2e-12, seed: int = 0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(V, dI/dV, background) of a superconducting gap (Dynes DOS) on a tilted, curved normal-state background."""
    v = np.linspace(-5e-3, 5e-3, points)
    e = v + 1j * gamma
    dos = np.abs(np.real(e / np.sqrt(e ** 2 - delta ** 2)))
    background = 2e-9 * ((1 + 80 * v + 3e4 * v ** 2) if tilt else np.ones_like(v))
    return v, dos * background + np.random.default_rng(seed).normal(0, noise, v.size), background


def gap_dataset(curves: int = 1) -> SpectrumData:
    v, didv, _background = dynes_gap()
    channels = [Channel(name=f"dIdV {k}", unit="S", data=didv * (1 + 0.1 * k)) for k in range(curves)]
    return SpectrumData(name="gap.dat", source_path=Path("gap.dat"), source_format="test",
                        x=Axis(name="Bias", unit="V", values=v), channels=channels)


class FittingTests(unittest.TestCase):
    def test_straight_line_as_ordinary_least_squares(self):
        rng = np.random.default_rng(1)
        x = np.linspace(-5e-3, 5e-3, 50)
        y = 2e-9 + 3e-7 * x + rng.normal(0, 1e-11, x.size)
        fit = linear_fit(x, y)
        n, xm, ym = x.size, x.mean(), y.mean()
        sxx = np.sum((x - xm) ** 2)
        slope = np.sum((x - xm) * (y - ym)) / sxx
        intercept = ym - slope * xm
        s2 = np.sum((y - intercept - slope * x) ** 2) / (n - 2)
        np.testing.assert_allclose(fit.coefficients, [intercept, slope], rtol=1e-10)
        np.testing.assert_allclose(fit.errors, [math.sqrt(s2 * (1 / n + xm ** 2 / sxx)), math.sqrt(s2 / sxx)],
                                   rtol=1e-8)
        self.assertEqual((fit.n, fit.dof), (50, 48))
        self.assertAlmostEqual(fit.pearson_r, np.corrcoef(x, y)[0, 1], places=12)
        self.assertAlmostEqual(fit.r2, fit.pearson_r ** 2, places=12)
        stats = fit.statistics()
        self.assertIn("Pearson's r", stats)
        self.assertAlmostEqual(stats["Root-MSE (SD)"], math.sqrt(s2))
        model, error, total = fit.anova()
        self.assertEqual((model[1], error[1], total[1]), (1, 48, 49))
        self.assertAlmostEqual(model[2] + error[2], total[2], delta=1e-12 * total[2])
        self.assertAlmostEqual(model[4], stats["F Value"])
        self.assertAlmostEqual(fit.f_value, fit.t_values[1] ** 2, delta=1e-6 * fit.f_value)  # F = t² of the slope
        self.assertLess(fit.probabilities[1], 1e-50)
        x0, x0_error = fit.x_intercept()
        self.assertAlmostEqual(x0, -intercept / slope, delta=1e-12)
        self.assertGreater(x0_error, 0)
        lcl, ucl = fit.confidence_limits()
        self.assertTrue(np.all(lcl < fit.coefficients) and np.all(fit.coefficients < ucl))
        self.assertEqual(fit.equation(3), "y = 2e-09 + 3e-07·x")

    def test_fixed_parameters(self):
        x = np.linspace(-1, 1, 21)
        y = 3 * x + 0.5 + 0.01 * np.sin(7 * x)
        through_origin = linear_fit(x, y, intercept=0.0)
        self.assertEqual(through_origin.coefficients[0], 0.0)
        self.assertEqual(through_origin.errors[0], 0.0)
        self.assertEqual(through_origin.dof, 20)                 # one parameter fitted
        self.assertEqual(through_origin.anova()[2][0], "Uncorrected Total")
        self.assertAlmostEqual(through_origin.coefficients[1], np.sum(x * y) / np.sum(x * x))
        fixed_slope = linear_fit(x, y, slope=3.0)
        self.assertAlmostEqual(fixed_slope.coefficients[0], np.mean(y - 3 * x))
        self.assertTrue(math.isnan(fixed_slope.t_values[1]))
        both = linear_fit(x, y, intercept=0.5, slope=3.0)
        self.assertEqual(both.parameters, 0)
        np.testing.assert_allclose(both.evaluate(x), 3 * x + 0.5)

    def test_polynomials_at_any_scale(self):
        x = np.linspace(-5e-3, 5e-3, 60)                         # bias in V: x⁹ ~ 1e-21
        y = 1e-9 * (1 + 300 * x - 2e4 * x ** 2 + 1e7 * x ** 3)
        np.testing.assert_allclose(polynomial_fit(x, y, 3).coefficients, [1e-9, 3e-7, -2e-5, 1e-2], rtol=1e-8)
        far = np.linspace(100.0, 101.0, 40)                      # far from 0: centred and scaled
        np.testing.assert_allclose(polynomial_fit(far, 2 * far ** 2 - far, 2).coefficients, [0, -1, 2], atol=1e-6)
        fit = polynomial_fit(x, y, 9)
        self.assertLess(np.max(np.abs(fit.residuals)), 1e-20)
        fixed = polynomial_fit(x, y, 3, fixed={0: 1e-9})
        np.testing.assert_allclose(fixed.coefficients, [1e-9, 3e-7, -2e-5, 1e-2], rtol=1e-8)
        self.assertEqual(fixed.dof, 57)
        with self.assertRaises(ValueError):
            polynomial_fit(x[:3], y[:3], 3)                      # 4 parameters, 3 points
        with self.assertRaises(ValueError):
            polynomial_fit(np.ones(10), np.arange(10.0), 2)      # one x value

    def test_best_order_vertex_and_find(self):
        rng = np.random.default_rng(2)
        x = np.linspace(-1, 1, 80)
        y = 1 + 2 * x - 3 * x ** 2 + 0.5 * x ** 3 + rng.normal(0, 0.01, x.size)
        rows = compare_orders(x, y, highest=6)
        self.assertEqual(best_order(rows), 3)
        self.assertLess(rows[2]["prob"], 1e-6)                    # the cubic term is needed
        parabola = polynomial_fit(x, 5 - 4 * (x - 0.2) ** 2, 2)
        vx, vx_error, vy, _vy_error = parabola.vertex()
        self.assertAlmostEqual(vx, 0.2)
        self.assertAlmostEqual(vy, 5.0)
        self.assertLess(vx_error, 1e-10)
        self.assertEqual([round(v, 6) for v in parabola.find_x(4.0)], [-0.3, 0.7])
        value, low, high = linear_fit(x, y).find_y(0.0)
        self.assertLess(low, value)
        self.assertLess(value, high)
        self.assertEqual(parabola.find_x(100.0), [])            # never reached

    def test_weights_residuals_and_bands(self):
        x = np.linspace(0, 10, 41)
        sigma = np.full(x.size, 0.5)
        y = 1 + 2 * x + np.random.default_rng(3).normal(0, 0.5, x.size)
        weights = fit_weights("instrumental", y, sigma)
        np.testing.assert_allclose(weights, 4.0)
        raw = polynomial_fit(x, y, 1, weights=weights, scale_error=False)
        xm = x.mean()
        np.testing.assert_allclose(raw.errors[1], 0.5 / math.sqrt(np.sum((x - xm) ** 2)))  # σ alone
        self.assertTrue(np.isnan(fit_weights("statistical", np.array([0.0, 2.0]))[0]))  # y = 0: left out
        outlier = y.copy()
        outlier[20] += 6.0
        fit = linear_fit(x, outlier)
        deleted = fit.residuals_of("deleted")
        self.assertEqual(int(np.argmax(np.abs(deleted))), 20)
        self.assertGreater(abs(deleted[20]), 3)
        self.assertGreater(abs(deleted[20]), abs(fit.residuals_of("studentized")[20]))
        c_low, c_high, p_low, p_high = fit.bands(x)
        self.assertTrue(np.all(p_low < c_low) and np.all(c_high < p_high))  # a new point: wider
        inside = (outlier >= p_low) & (outlier <= p_high)
        self.assertGreater(inside.mean(), 0.9)
        mask = fit_mask(x, y, 2.0, 8.0, exclude=(4.0, 6.0))
        self.assertTrue(mask[x == 3.0].all() and not mask[x == 5.0].any() and not mask[x == 9.0].any())

    def test_units_of_the_parameters(self):
        self.assertEqual([power_unit("A", "V", k) for k in range(3)], ["A", "A/V", "A/V²"])
        self.assertEqual(power_unit("", "V", 1), "1/V")


class BaselineAndPeakTests(unittest.TestCase):
    def test_baselines(self):
        x = np.linspace(-1, 1, 201)
        line = 2 + 0.5 * x
        peak = np.exp(-x ** 2 / 0.02)
        y = line + peak
        np.testing.assert_allclose(straight_baseline(x, line), line)            # through the ends
        np.testing.assert_allclose(polynomial_baseline(x, y, 1, exclude=(-0.5, 0.5)), line, atol=1e-6)
        settings = BaselineSettings(mode="constant", constant="minimum")
        np.testing.assert_allclose(baseline(x, y, settings), y.min())
        np.testing.assert_allclose(baseline(x, y, BaselineSettings(mode="end_points", percent=20)), line, atol=1e-6)
        anchors = find_anchors(x, y, 6)
        self.assertEqual(len(anchors), 6)
        np.testing.assert_allclose(anchor_baseline(x, [(-1, 0), (1, 2)], "line"), x + 1)
        self.assertEqual(anchor_baseline(np.array([-2.0, 2.0]), [(-1, 0), (0, 5), (1, 2)], "spline").tolist(),
                         [0.0, 2.0])                                             # flat outside the anchors
        als = als_baseline(y, 4.0, 0.001)
        self.assertLess(np.max(np.abs(als - line)[np.abs(x) > 0.6]), 0.05)      # under the peak, on the line
        shirley = shirley_baseline(x, y)
        self.assertAlmostEqual(shirley[0], y[0])
        self.assertAlmostEqual(shirley[-1], y[-1])
        reference = dataset_baseline(x, (np.array([-0.5, 0.5]), np.array([1.0, 3.0])))
        self.assertTrue(np.isnan(reference[0]) and reference[100] == 2.0)       # no value outside its range
        np.testing.assert_allclose(treat(y, line, "divide"), y / line)
        self.assertEqual((reference_level("divide"), reference_level("subtract")), (1.0, 0.0))
        for mode in BASELINE_MODES:  # every mode gives a baseline on the points
            settings = BaselineSettings(mode=mode, anchors=anchors, reference=(x, line))
            self.assertEqual(baseline(x, y, settings).shape, x.shape)
        with self.assertRaises(ValueError):
            baseline(x, y, BaselineSettings(mode="user"))                       # no anchor point

    def test_gaussian_peaks_and_areas(self):
        x = np.linspace(0, 10, 2001)
        sigma = 0.2
        y = 3 * np.exp(-(x - 3) ** 2 / (2 * sigma ** 2)) + np.exp(-(x - 7.01) ** 2 / (2 * sigma ** 2))
        peaks = find_peaks(x, y, PeakSettings())
        self.assertEqual(len(peaks), 2)
        self.assertAlmostEqual(peaks[1].x, 7.01, delta=1e-4)                     # between the points (parabola)
        self.assertAlmostEqual(peaks[0].height, 3.0, delta=1e-3)
        self.assertAlmostEqual(peaks[0].fwhm, 2 * math.sqrt(2 * math.log(2)) * sigma, delta=1e-3)
        integrated = integrate_peaks(x, y, peaks)
        self.assertAlmostEqual(integrated[0].area, 3 * sigma * math.sqrt(2 * math.pi), delta=1e-3)
        self.assertAlmostEqual(integrated[0].centroid, 3.0, delta=1e-3)
        widths = integrate_peaks(x, y, peaks, limits="width", factor=1.0)
        self.assertAlmostEqual(widths[0].area / integrated[0].area, 0.761, delta=0.002)  # ± HWHM of a Gaussian
        self.assertEqual(len(find_peaks(x, y, PeakSettings(max_peaks=1))), 1)
        self.assertEqual(len(find_peaks(x, y, PeakSettings(min_height=50))), 1)  # the small one under 50 %
        self.assertEqual(len(find_peaks(x, y, PeakSettings(min_distance=5))), 1)
        dips = find_peaks(x, -y, PeakSettings(direction="negative"))
        self.assertEqual([p.sign for p in dips], [-1, -1])
        for method in ("window", "first"):
            found = find_peaks(x, y, PeakSettings(method=method, smooth=11))
            self.assertEqual([round(p.x, 1) for p in found], [3.0, 7.0], method)

    def test_hidden_peak_by_the_second_derivative(self):
        x = np.linspace(0, 10, 1001)
        y = np.exp(-(x - 4) ** 2 / 0.5) + 0.5 * np.exp(-(x - 5.2) ** 2 / 0.3)  # a shoulder at 5.2
        self.assertEqual(len(find_peaks(x, y, PeakSettings(min_prominence=1))), 1)
        hidden = find_peaks(x, y, PeakSettings(method="second", min_prominence=5))
        self.assertEqual(len(hidden), 2)
        self.assertAlmostEqual(hidden[1].x, 5.2, delta=0.1)

    def test_superconducting_gap_made_symmetric(self):
        """A tilted background makes the coherence peaks unequal; the polynomial fitted outside the gap and divided
        out makes them equal again, Δ from their positions."""
        v, didv, _background = dynes_gap()
        x, y = sorted_range(v, didv)
        settings = PeakSettings(direction="both", min_prominence=10)
        raw = gap_estimate(find_peaks(x, y, settings))
        self.assertGreater(raw["ratio"], 1.15)
        corrected = BaselineSettings(mode="polynomial", order=2, exclude=(-3e-3, 3e-3), treatment="divide")
        normalised = treat(y, baseline(x, y, corrected), "divide")
        self.assertAlmostEqual(float(np.mean(normalised[-20:])), 1.0, delta=0.02)
        peaks = find_peaks(x, normalised, settings, reference=1.0)
        gap = gap_estimate(peaks, x, normalised)
        self.assertAlmostEqual(gap["ratio"], 1.0, delta=0.05)
        self.assertAlmostEqual(gap["delta"], 1.3e-3, delta=0.05e-3)
        self.assertAlmostEqual(gap["centre"], 0.0, delta=1e-5)
        self.assertLess(gap["at_centre"], 0.1)                                 # deep in the gap
        self.assertIn(-1, [p.sign for p in peaks])                              # the gap found as a dip


def hover_check(case, plot) -> None:
    """``plot``'s Create window: shown with the mouse over it only (user's wish)."""
    item = plot.plot if hasattr(plot, "colorbar") else plot.getPlotItem()
    button = plot.create_button
    case.assertFalse(button.isVisible())
    item.mouseHovering = True
    item.updateButtons()
    case.assertTrue(button.isVisible())
    item.mouseHovering = False
    item.updateButtons()
    case.assertFalse(button.isVisible())


class _Windows(unittest.TestCase):
    def setUp(self):
        self.windows = []
        self.dialogs = []

    def tearDown(self):
        for dialog in self.dialogs:  # (as the program: deleted once closed, not later by the garbage collector)
            for child in dialog.findChildren(QtWidgets.QDialog):
                child.close()
            dialog.close()
            dialog.deleteLater()
        for window in self.windows:
            window.close()
            window.deleteLater()
        APP.processEvents()

    def dialog(self, dialog):
        self.dialogs.append(dialog)
        return dialog

    def window(self, dataset: SpectrumData | None = None, shown: int = 1):
        dataset = dataset or gap_dataset(shown)
        window = create_data_window(dataset)
        window.apply_view_state({"shown": [True] * shown + [False] * (len(dataset.channels) - shown)})
        window.resize(700, 500)
        window.show()
        APP.processEvents()
        self.windows.append(window)
        return window


class FitDialogTests(_Windows):
    def test_linear_and_polynomial_fit_of_a_window(self):
        x = np.linspace(-5e-3, 5e-3, 201)
        y = 1e-9 * (1 + 300 * x - 2e4 * x ** 2)
        w = self.window(SpectrumData(name="t.dat", source_path=Path("t.dat"), source_format="test",
                                     x=Axis(name="Bias", unit="V", values=x),
                                     channels=[Channel(name="dIdV", unit="S", data=y)]))
        opened = []
        dialog = self.dialog(CurveFitDialog(w, w.plot, "polynomial"))
        dialog.open_dataset.connect(lambda dataset, state: opened.append((dataset, state)))
        dialog.show()
        APP.processEvents()
        np.testing.assert_allclose(dialog.fit.coefficients, [1e-9, 3e-7, -2e-5], rtol=1e-8)
        self.assertEqual(dialog.table_parameters.item(1, 0).text(), "B1")
        self.assertEqual(dialog.table_parameters.item(1, 7).text(), "S/V")
        self.assertEqual(dialog.table_parameters.item(3, 0).text(), "Vertex X")
        dialog.range.set_values(0.0, 5e-3)                                     # half of the curve
        dialog.compute()
        self.assertEqual(dialog.fit.n, 101)
        dialog.check_exclude.setChecked(True)
        dialog.exclude.set_values(1e-3, 2e-3)
        dialog.compute()
        self.assertEqual(dialog.fit.n, 101 - 19)                               # (the ends stay in)
        self.assertIn("left out", dialog.label_points.text())
        self.assertIsNotNone(dialog.find_best_order())                          # (exact data: any order fits)
        self.assertEqual(dialog.table_orders.rowCount(), 9)
        dialog.spin_order.setValue(2)
        self.assertTrue(dialog.report_text().startswith("Polynomial Fit of dIdV"))
        for what in ("fit", "residuals", "subtract", "divide"):
            dialog.create_window(what)
        names = [dataset.name for dataset, _state in opened]
        self.assertEqual(names[0], "t.dat (polynomial fit, order 2)")
        self.assertIn("t.dat (fit subtracted)", names)
        subtracted = opened[2][0]
        np.testing.assert_allclose(subtracted.channels[0].data, 0.0, atol=1e-18)  # the whole curve, extended
        self.assertEqual(opened[3][0].channels[0].unit, "")
        overlay = list(dialog._overlay) + [dialog.range.region]
        self.assertTrue(all(item.scene() is w.plot.scene() for item in overlay))
        self.assertEqual(len(w.plotted_curves(w.plot)), 1)                     # (the fit is not a curve)
        dialog.close()
        APP.processEvents()
        self.assertTrue(all(item.scene() is None for item in overlay))         # the graph as it was

    def test_fixed_intercept_and_every_curve(self):
        w = self.window(shown=3)
        dialog = self.dialog(CurveFitDialog(w, w.plot, "linear"))
        dialog.set_fixed(0, 0.0)
        dialog.compute()
        self.assertEqual(dialog.fit.coefficients[0], 0.0)
        self.assertEqual(dialog.table_parameters.item(0, 2).text(), "(fixed)")
        rows = dialog.fit_all_curves()
        self.assertEqual([row[0] for row in rows], ["dIdV 0", "dIdV 1", "dIdV 2"])
        dialog.close()


class FitPictureTests(_Windows):
    def test_create_window_of_the_residuals(self):
        """The residual graph's own Create window (user's wish): the residuals as plotted — against X as Create window ▸
        residuals; their histogram as bars."""
        x = np.linspace(-5e-3, 5e-3, 201)
        y = 1e-9 * (1 + 300 * x) + 1e-12 * np.sin(4000 * x)
        w = self.window(SpectrumData(name="t.dat", source_path=Path("t.dat"), source_format="test",
                                     x=Axis(name="Bias", unit="V", values=x),
                                     channels=[Channel(name="dIdV", unit="S", data=y)]))
        opened = []
        dialog = self.dialog(CurveFitDialog(w, w.plot, "linear"))
        dialog.open_dataset.connect(lambda dataset, state: opened.append((dataset, state)))
        dialog.show()
        APP.processEvents()
        hover_check(self, dialog.residual_plot)
        button = dialog.residual_plot.create_button
        button.clicked.emit(button)
        residuals, _state = opened[-1]
        np.testing.assert_allclose(residuals.channels[0].data, y - dialog.fit.fitted, atol=1e-18)
        dialog.combo_residual_plot.setCurrentIndex(dialog.combo_residual_plot.findData("histogram"))
        button.clicked.emit(button)
        histogram, state = opened[-1]
        self.assertEqual(histogram.channels[0].name, "Count")
        self.assertEqual(int(histogram.channels[0].data.sum()), 201)          # every point in a bin
        self.assertEqual(state["curve_styles"]["0"]["mode"], "bars")


class PeakAnalyzerTests(_Windows):
    def test_create_window_of_the_preview(self):
        """The preview's own Create window (user's wish): the curve shown, treated by its baseline, the peaks numbered;
        the Peak Analyzer stays open."""
        w = self.window(shown=2)
        v, _didv, background = dynes_gap()
        opened = []
        analyzer = self.dialog(PeakAnalyzer(w, w.plot, sources=lambda: [("normal state", v, background, "S")]))
        analyzer.open_dataset.connect(lambda dataset, state: opened.append((dataset, state)))
        analyzer.show()
        analyzer.goal_buttons["find"].setChecked(True)
        analyzer.combo_mode.setCurrentIndex(analyzer.combo_mode.findData("polynomial"))
        analyzer.treatment_buttons["divide"].setChecked(True)
        analyzer.compute()
        APP.processEvents()
        hover_check(self, analyzer.preview)
        analyzer.preview.create_button.clicked.emit(analyzer.preview.create_button)
        dataset, state = opened[-1]
        xs, ts = analyzer.result.finite
        np.testing.assert_allclose(dataset.channels[0].data, ts)
        np.testing.assert_allclose(dataset.channels[0].x, xs)
        self.assertIn("÷ baseline", dataset.channels[0].name)
        if analyzer.result.peaks:
            self.assertEqual(len(state["curve_styles"]["0"]["annotations"]), len(analyzer.result.peaks))
        self.assertTrue(analyzer.isVisible())

    def test_gap_normalised_and_windows_created(self):
        w = self.window(shown=2)
        v, _didv, background = dynes_gap()
        opened = []
        analyzer = self.dialog(PeakAnalyzer(w, w.plot, sources=lambda: [("normal state", v, background, "S")]))
        analyzer.open_dataset.connect(lambda dataset, state: opened.append((dataset, state)))
        analyzer.show()
        for goal, (_text, _subtitle, pages) in reversed(GOALS.items()):  # (Integrate Peaks last)
            analyzer.goal_buttons[goal].setChecked(True)
            self.assertEqual(len(analyzer.page_map.pages), len(pages))
            self.assertEqual(analyzer.edit_page.text(), "pa_goal")
        analyzer.go_to(len(GOALS["integrate"][2]) - 1)
        self.assertEqual(analyzer.edit_page.text(), "pa_finish")
        analyzer.combo_mode.setCurrentIndex(analyzer.combo_mode.findData("polynomial"))
        analyzer.spin_order.setValue(2)
        analyzer.exclude.set_values(-3e-3, 3e-3)
        analyzer.treatment_buttons["divide"].setChecked(True)
        analyzer.compute()
        self.assertIn("Δ = 1.33", analyzer.label_gap.text())
        self.assertEqual(analyzer.table_areas.rowCount(), len(analyzer.result.peaks))
        self.assertEqual(len(analyzer.baseline_item.getData()[0]), 801)        # the baseline on the window's graph
        analyzer.combo_mode.setCurrentIndex(analyzer.combo_mode.findData("dataset"))
        analyzer.compute()
        np.testing.assert_allclose(analyzer.result.baseline, background)
        analyzer.combo_mode.setCurrentIndex(analyzer.combo_mode.findData("none"))
        self.assertTrue(analyzer.treatment_buttons["subtract"].isChecked())    # nothing to divide by
        analyzer.combo_mode.setCurrentIndex(analyzer.combo_mode.findData("polynomial"))
        self.assertTrue(analyzer.treatment_buttons["divide"].isChecked())      # the choice back
        count = len(analyzer.result.peaks)
        analyzer._add_peak(3.5e-3, None)
        self.assertEqual(len(analyzer.result.peaks), count + 1)
        self.assertTrue(any(p.manual for p in analyzer.result.peaks))
        analyzer.radio_every.setChecked(True)
        analyzer.check_out_both.setChecked(True)
        analyzer.check_table.setChecked(False)
        made = analyzer.finish()
        self.assertEqual([d.name for d in made], ["gap.dat (baseline divided)", "gap.dat (with baseline)"])
        self.assertEqual(len(made[0].channels), 2)                              # every curve plotted
        self.assertEqual(made[0].channels[0].unit, "")
        self.assertIn("dIdV 0: gap", made[0].info)
        self.assertTrue(opened[0][1]["curve_styles"]["0"]["annotations"])       # the peaks labelled
        self.assertIsNone(analyzer.baseline_item.scene())                      # closed: the graph as it was

    def test_user_defined_anchors_follow_the_curve(self):
        w = self.window()
        analyzer = self.dialog(PeakAnalyzer(w, w.plot))
        analyzer.combo_mode.setCurrentIndex(analyzer.combo_mode.findData("user"))
        self.assertEqual(len(analyzer.anchors), analyzer.spin_anchors.value())  # found at once
        self.assertEqual(len(analyzer.anchor_items), len(analyzer.anchors))
        x, y = sorted_range(*w.plotted_curves(w.plot)[0][1:3])
        analyzer.set_anchors([(x[10], 0.0), (x[-10], 0.0)])
        analyzer.compute()
        self.assertAlmostEqual(analyzer.anchors[0][1], y[10])                  # snapped to the spectrum
        analyzer.close()
        self.assertEqual(analyzer.anchor_items, {})


class MainWindowTests(_Windows):
    def setUp(self):
        super().setUp()
        self.main = main_module.MainWindow()
        self.main.resize(1200, 800)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        super().tearDown()

    def test_advanced_menu_for_curve_windows_only(self):
        main = self.main
        self.assertEqual([a.text() for a in main.advanced_menu.actions() if not a.isSeparator()],
                         ["&Fitting", "Peaks/dips and &baseline...", "&Superconducting gap", "&Kondo resonance",
                          "&Gate dependent STS analysis...", "Gate dependent &imaging analysis...",
                          "&Lawler–Fujita correction...", "&QPI data analysis...",
                          "&Geometric phase analysis (GPA)", "&Spectroscopic maps",
                          "&Frequency shift deconvolution...", "&KPFM analysis...", "&Magnetic force microscopy...",
                          "&Nanomechanical analysis...", "&Miscellaneous"])
        self.assertEqual([a.text() for a in main.gap_menu.actions()],
                         ["SC &gap fit...", "&Multiple curve fit..."])
        self.assertEqual([a.text() for a in main.kondo_menu.actions()],
                         ["&Kondo fit...", "&Multiple curve fit..."])  # (as the Superconducting gap's: user's wish)
        self.assertEqual([a.text() for a in main.fitting_menu.actions()],
                         ["&Linear fit...", "&Polynomial fit...", "&Nonlinear curve fit...",
                          "&Force-distance curve fitting...", "&Custom defined fit..."])
        image = ImageData(name="img", source_path=Path("img"), source_format="test", x_size=1e-8, y_size=1e-8,
                          channels=[Channel(name="Z", unit="m", data=np.zeros((8, 8)))])
        main.add_data_window(image)
        APP.processEvents()
        main._update_advanced_actions()
        self.assertFalse(any(a.isEnabled() for a in main.advanced_actions))
        self.assertIsNone(main.curve_fit_dialog("linear"))                      # not on an image
        window = main.add_data_window(gap_dataset())
        APP.processEvents()
        main._update_advanced_actions()
        self.assertTrue(all(a.isEnabled() for a in main.advanced_actions))
        fit = main.curve_fit_dialog("polynomial")
        self.assertIsInstance(fit, CurveFitDialog)
        analyzer = main.peak_analyzer_dialog()                                  # one tool per window: the fit goes
        APP.processEvents()
        self.assertIs(main._advanced_tools[id(window.widget())], analyzer)
        self.assertIsNone(fit.range.region.scene())
        before = len(main.data_windows())
        analyzer.check_out_treated.setChecked(True)
        analyzer.check_table.setChecked(False)
        analyzer.finish()
        APP.processEvents()
        self.assertEqual(len(main.data_windows()), before + 1)
        self.assertNotIn(id(window.widget()), main._advanced_tools)


if __name__ == "__main__":
    unittest.main()
