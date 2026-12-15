# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Advanced process ▸ Superconducting gap fit: the densities of states against their known limits, the
thermal, lock-in and SIS broadenings, the fits (temperature fixed or free, backgrounds, best fit, every spectrum of a
map) and the dialog on windows of curves and gate maps."""

from __future__ import annotations

import dataclasses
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

from yispm.core.data import Axis, Channel, GridData, SpectrumData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.data_windows import create_data_window  # noqa: E402
from yispm.gui.gap_dialog import GapFitDialog  # noqa: E402
from yispm.processing import gap as G  # noqa: E402
from yispm.processing.gate import GATE_FORMAT  # noqa: E402
from yispm.processing.nonlinear import nonlinear_fit  # noqa: E402

BIAS = np.linspace(-5e-3, 5e-3, 401)


def dynes_point(E, delta, gamma):
    z = E + 1j * gamma
    return (z / (np.sqrt(z - delta) * np.sqrt(z + delta))).real


def spectrum(setup: G.GapSetup, values, noise: float = 0.003, seed: int = 1, x=BIAS) -> np.ndarray:
    """The conductance of ``setup`` with ``values`` (its parameters in order), with noise (a share of its mean)."""
    function = G.gap_function(setup, x, np.ones_like(x))
    clean = function.evaluate(x, values)
    return clean + noise * np.mean(clean) * np.random.default_rng(seed).standard_normal(x.size)


def fitted(setup: G.GapSetup, x, y, fixed_names: dict[str, float] | None = None):
    function = G.gap_function(setup, x, y)
    fixed = {function.names.index(n): v for n, v in (fixed_names or {}).items()}
    for k, parameter in enumerate(function.parameters):  # (fixed as the setup says, at the setup's values)
        if parameter.fixed and k not in fixed:
            fixed[k] = {"T": setup.temperature, "V0": 0.0, "Vmod": setup.modulation, "Δtip": setup.tip_gap,
                        "Γtip": setup.tip_broadening}[parameter.name]
    start = function.initialize(x, y, fixed)
    return nonlinear_fit(function, x, y, start, fixed=fixed), function


class DensityOfStatesTests(unittest.TestCase):
    def test_limits_of_the_models(self):
        h = 2e-6
        E = np.arange(-25000, 25001) * h
        for gamma in (0.0, 5e-5):  # BCS (singular) and Dynes: averaged over cells exactly
            n = G.cell_dos(E, h, 1e-3, gamma)
            self.assertAlmostEqual(float(np.interp(3e-3, E, n)), 3 / math.sqrt(8), delta=2e-4)
            self.assertAlmostEqual(float(np.sum(n - 1) * h) / 1e-3, -1e-3 / 0.05, delta=2e-3)  # (only the far tails)
        e = np.linspace(-3e-3, 3e-3, 301)
        np.testing.assert_allclose(G.maki_dos(e, 1e-3, gamma=5e-5), dynes_point(e, 1e-3, 5e-5), atol=1e-12)
        split = G.maki_dos(e, 1e-3, zeeman=2e-4, gamma=5e-5)                # Zeeman: two shifted spins
        np.testing.assert_allclose(split, (dynes_point(e - 2e-4, 1e-3, 5e-5) + dynes_point(e + 2e-4, 1e-3, 5e-5)) / 2,
                                   atol=1e-12)
        omega = 1e-3 * (1 - 0.3 ** (2 / 3)) ** 1.5                           # Abrikosov–Gor'kov spectral gap
        n = G.maki_dos(np.array([0.9 * omega, 1.1 * omega]), 1e-3, zeta=0.3, gamma=1e-10)
        self.assertLess(n[0], 1e-6)
        self.assertGreater(n[1], 0.1)
        self.assertAlmostEqual(float(G.maki_dos(np.zeros(1), 1e-3, zeta=1.5, gamma=1e-10)[0]),
                               math.sqrt(1.5 ** 2 - 1) / 1.5, places=5)     # gapless
        spin_orbit = G.maki_dos(e, 1e-3, 0.05, 2e-4, 0.1, 1e-6)
        self.assertTrue(np.all(np.isfinite(spin_orbit)) and spin_orbit.min() >= -1e-9)
        n1, n2 = G.mcmillan_dos(e, 1e-3, 3e-4, 0.0, 0.0, 5e-5)              # no interband scattering: two Dynes
        np.testing.assert_allclose(n1, dynes_point(e, 1e-3, 5e-5), atol=1e-12)
        np.testing.assert_allclose(n2, dynes_point(e, 3e-4, 5e-5), atol=1e-12)
        a, b = G._mcmillan_gaps((1e-3, 0.0, 2e-4, 2e-4, 0.0, 0.5))           # proximity: a gap induced in band 2
        self.assertAlmostEqual(b, 2e-4 * a / (a + 2e-4))
        self.assertGreater(b, 0.0)

    def test_broadenings(self):
        h, kT = 2e-6, G.K_B * 1.5
        kernel = G.thermal_kernel(kT, h)
        e = (np.arange(kernel.size) - kernel.size // 2) * h
        self.assertAlmostEqual(kernel.sum(), 1.0)
        self.assertAlmostEqual(np.sum(kernel * e * e) / (math.pi ** 2 * kT ** 2 / 3), 1.0, places=3)
        kernel = G.lockin_kernel(3e-4, h)                                     # the semicircle: variance a²/4
        e = (np.arange(kernel.size) - kernel.size // 2) * h
        self.assertAlmostEqual(np.sum(kernel * e * e) / (3e-4 ** 2 / 4), 1.0, places=3)
        np.testing.assert_allclose(G.convolve(np.ones(50), kernel), 1.0)
        # SIS: the FFT against the current integrated directly over a much wider range
        step = 1e-5
        E = np.arange(-1500, 1501) * step
        ns, nt = G.cell_dos(E, step, 1e-3, 2e-5), G.cell_dos(E, step, 1.4e-3, 2e-5)
        kT = G.K_B * 1.0
        conductance = G.sis_conductance(E, ns, nt, kT)
        wide = np.arange(-20000, 20001) * step
        nsw, ntw = G.cell_dos(wide, step, 1e-3, 2e-5), G.cell_dos(wide, step, 1.4e-3, 2e-5)

        def current(k):
            return np.sum(np.roll(ntw, k) * nsw * (G.fermi(wide - k * step, kT) - G.fermi(wide, kT))) * step
        for bias in (1.5e-3, 2.4e-3, 3.0e-3):
            k = int(round(bias / step))
            self.assertAlmostEqual(conductance[k + 1500], (current(k + 1) - current(k - 1)) / (2 * step), places=4)
        self.assertGreater(conductance[240 + 1500], 10)                       # the peak at Δ + Δtip

    def test_every_model(self):
        for key, spec in G.GAP_MODELS.items():
            with self.subTest(model=key):
                function = G.gap_function(G.GapSetup(model=key, temperature=1.0, background="none"), BIAS,
                                          np.ones_like(BIAS))
                low, high, sample = function.sample
                self.assertTrue(np.all(np.isfinite(function.evaluate(BIAS, sample))))
                far = function.model.normalised(np.array([-5e-3, 5e-3]), sample)
                np.testing.assert_allclose(far, 1.0, atol=0.08)               # the normal state far from the gap
                self.assertTrue(spec.reference or spec.description)
                for name, _kind, value in function.derived_values(sample):
                    self.assertTrue(math.isfinite(value), name)


class FitTests(unittest.TestCase):
    def test_dynes_with_the_temperature_fixed_or_fitted(self):
        for fit_temperature in (False, True):
            with self.subTest(fit_temperature=fit_temperature):
                setup = G.GapSetup(model="dynes", temperature=1.2, fit_temperature=fit_temperature)
                truth = [1.3e-3, 6e-5, 1.2, 0.0, 2e-9, 3e-8]                  # Δ, Γ, T, V0, G0, G1
                y = spectrum(setup, truth)
                fit, function = fitted(dataclasses.replace(setup, temperature=1.5 if fit_temperature else 1.2),
                                       BIAS, y)                               # (fitted: from 1.5 K)
                self.assertTrue(fit.converged, fit.message)
                np.testing.assert_allclose(fit.values[:2], truth[:2], rtol=0.03)
                if fit_temperature:
                    self.assertAlmostEqual(fit.values[2], 1.2, delta=0.1)
                derived = {r["name"]: r for r in fit.derived_rows()}
                self.assertAlmostEqual(derived["Γ/Δ"]["value"], 6e-5 / 1.3e-3, delta=0.005)

    def test_lockin_two_gaps_and_superconducting_tip(self):
        setup = G.GapSetup(model="two_gap", temperature=0.8, lockin=True, modulation=3e-5)
        truth = [1.6e-3, 4e-5, 0.6e-3, 4e-5, 0.6, 0.8, 3e-5, 0.0, 1e-9, 0.0]
        fit, _f = fitted(setup, BIAS, spectrum(setup, truth))
        np.testing.assert_allclose(fit.values[[0, 2, 4]], [1.6e-3, 0.6e-3, 0.6], rtol=0.05)
        setup = G.GapSetup(model="dynes", temperature=1.0, tip="superconducting", tip_gap=1.4e-3,
                           tip_broadening=2e-5, background="constant")
        truth = [0.9e-3, 3e-5, 1.0, 1.4e-3, 2e-5, 0.0, 1e-9]
        y = spectrum(setup, truth)
        self.assertAlmostEqual(abs(BIAS[np.argmax(y)]), 2.3e-3, delta=5e-5)   # the SIS peak at Δ + Δtip
        fit, _f = fitted(setup, BIAS, y)
        self.assertAlmostEqual(fit.values[0], 0.9e-3, delta=2e-5)

    def test_backgrounds(self):
        truth_dos = [1.3e-3, 6e-5]
        x = np.linspace(-8e-3, 8e-3, 601)
        normal = 1e-9 * (1 + 30 * x + 4e3 * x ** 2)
        base = G.gap_function(G.GapSetup(model="dynes", temperature=1.0, background="none"), x, np.ones_like(x))
        dos = base.evaluate(x, truth_dos + [1.0, 0.0])
        y = dos * normal * (1 + 0.002 * np.random.default_rng(2).standard_normal(x.size))
        for kind, extra in (("quadratic", {}), ("spline", {}), ("curve", {"normal_curve": (x, normal)})):
            with self.subTest(background=kind):
                setup = G.GapSetup(model="dynes", temperature=1.0, background=kind, **extra)
                fit, function = fitted(setup, x, y)
                self.assertAlmostEqual(fit.values[0], 1.3e-3, delta=3e-5)
                self.assertGreater(fit.r2, 0.999)
        with self.assertRaises(ValueError):                                   # a curve background needs its curve
            G.gap_function(G.GapSetup(background="curve"), x, y)

    def test_best_fit(self):
        x = np.linspace(-10e-3, 10e-3, 801)
        setup = G.GapSetup(model="dynes", temperature=1.0, background="quadratic")
        truth = [1.2e-3, 5e-5, 1.0, 0.0, 1e-9, 0.0, 2e6 * 1e-9]
        y = spectrum(setup, truth, x=x)
        poor = G.gap_function(dataclasses.replace(setup, background="linear"), x, y)  # (a poor start: twice the gap)
        values = poor.initialize(x, y, {2: 1.0, 3: 0.0})
        values[0] *= 2
        calls = []
        result = G.best_fit(lambda kind: G.gap_function(dataclasses.replace(setup, background=kind), x, y), "linear",
                            x, y, values, {"T": 1.0, "V0": 0.0}, lambda f: f.default_bounds(), half_widths=(3, 6),
                            starts=3, progress=lambda done, total, text: calls.append(done) or True)
        self.assertEqual(result.background, "quadratic")                      # chosen by BIC
        self.assertAlmostEqual(result.fit.values[0], 1.2e-3, delta=3e-5)
        self.assertTrue(any(r["chosen"] for r in result.rows))
        self.assertEqual(calls[-1], max(calls))
        with self.assertRaises(InterruptedError):                             # stopped
            G.best_fit(lambda kind: G.gap_function(dataclasses.replace(setup, background=kind), x, y), "linear", x, y,
                       values, {"T": 1.0, "V0": 0.0}, lambda f: f.default_bounds(), progress=lambda *a: False)

    def test_every_spectrum_of_a_map(self):
        setup = G.GapSetup(model="dynes", temperature=1.0, background="constant")
        gaps = np.linspace(1.0e-3, 1.4e-3, 5)
        spectra = np.array([spectrum(setup, [g, 5e-5, 1.0, 0.0, 1e-9], seed=k) for k, g in enumerate(gaps)])
        function = G.gap_function(setup, BIAS, spectra[0])
        start = function.initialize(BIAS, spectra[0], {2: 1.0, 3: 0.0})
        fits = G.fit_spectra(lambda x, y: G.gap_function(setup, x, y), BIAS, spectra, start, {2: 1.0, 3: 0.0},
                             function.default_bounds(), lambda x, y: np.isfinite(y))
        np.testing.assert_allclose([f.values[0] for f in fits], gaps, rtol=0.02)


class _Windows(unittest.TestCase):
    def setUp(self):
        self.windows, self.dialogs = [], []

    def tearDown(self):
        for dialog in self.dialogs:
            dialog.close()
            dialog.deleteLater()
        for window in self.windows:
            window.close()
            window.deleteLater()
        APP.processEvents()

    def show(self, dataset):
        window = create_data_window(dataset)
        window.resize(900, 600)
        window.show()
        APP.processEvents()
        self.windows.append(window)
        return window

    def dialog(self, window, plot, store=None) -> GapFitDialog:
        dialog = GapFitDialog(window, plot, store=store)
        dialog.show()
        APP.processEvents()
        self.dialogs.append(dialog)
        return dialog


def gap_curve() -> SpectrumData:
    setup = G.GapSetup(model="dynes", temperature=1.2)
    y = spectrum(setup, [1.3e-3, 6e-5, 1.2, 0.0, 2e-9, 3e-8])
    return SpectrumData(name="gap.dat", source_path=Path("gap.dat"), source_format="test",
                        x=Axis(name="Bias", unit="V", values=BIAS), channels=[Channel(name="dIdV", unit="S", data=y)])


def gate_map() -> GridData:
    """A gap shrinking with the gate voltage."""
    gates = np.linspace(-20, 20, 9)
    setup = G.GapSetup(model="dynes", temperature=1.0, background="constant")
    data = np.array([spectrum(setup, [1.2e-3 + 1e-5 * g, 5e-5, 1.0, 0.0, 1e-9], seed=k)
                     for k, g in enumerate(gates)])
    return GridData(name="gate.dat", source_path=Path("gate.dat"), source_format=GATE_FORMAT,
                    channels=[Channel(name="dIdV", unit="S", data=data[np.newaxis])],
                    sweep=Axis(name="Bias", unit="V", values=BIAS), line_axis=Axis(name="Gate", unit="V",
                                                                                   values=gates))


class DialogTests(_Windows):
    def test_curve_window(self):
        w = self.show(gap_curve())
        dialog = self.dialog(w, w.plot)
        self.assertEqual(dialog.windowTitle(), "Superconducting Gap Fit — gap.dat")
        self.assertEqual(dialog.function.name, "Dynes")
        self.assertEqual(dialog.function.names, ["Δ", "Γ", "T", "V0", "G0", "G1"])
        self.assertEqual(dialog.table_params.item(0, 6).text(), "eV")
        self.assertIsNone(dialog.fit)                                         # starting values only, dashed
        dialog.spin_temperature.setValue(1.2)
        self.assertEqual(dialog.values[2], 1.2)
        dialog.compute()
        self.assertTrue(dialog.fit.converged, dialog.fit.message)
        np.testing.assert_allclose(dialog.fit.values[:2], [1.3e-3, 6e-5], rtol=0.03)
        statistics = [dialog.table_statistics.item(r, 0).text() for r in range(dialog.table_statistics.rowCount())]
        self.assertIn("Reduced χ² / σ²", statistics)
        derived = [dialog.table_derived.item(r, 0).text() for r in range(dialog.table_derived.rowCount())]
        self.assertIn("Resolution (FWHM)", derived)
        dialog.check_fit_temperature.setChecked(True)                         # T a free parameter
        self.assertNotIn(2, dialog.fixed())
        dialog.compute()
        self.assertAlmostEqual(dialog.spin_temperature.value(), dialog.fit.values[2], places=3)
        dialog.check_lockin.setChecked(True)                                  # a new parameter: Vmod (fixed)
        self.assertIn("Vmod", dialog.function.names)
        self.assertIn(dialog.function.names.index("Vmod"), dialog.fixed())
        dialog.combo_category.setCurrentText("Anisotropic / nodal (2D)")
        self.assertEqual(dialog.combo_model.currentData(), "aniso4")
        dialog.combo_category.setCurrentText("All models")
        dialog.combo_model.setCurrentIndex(dialog.combo_model.findData("dynes"))
        dialog.check_lockin.setChecked(False)
        dialog.check_fit_temperature.setChecked(False)
        dialog.spin_temperature.setValue(1.2)
        dialog.edit_half_widths.setText("3, 6")
        dialog.spin_starts.setValue(2)
        result = dialog.run_best_fit()
        self.assertIsNotNone(result)
        self.assertGreater(dialog.table_best.rowCount(), 1)
        self.assertAlmostEqual(dialog.fit.values[0], 1.3e-3, delta=4e-5)
        opened = []
        dialog.open_dataset.connect(lambda dataset, state: opened.append(dataset))
        for what in ("fit", "normalised", "dos"):
            dialog.create_window(what)
        self.assertEqual([d.name for d in opened][1:], ["gap.dat (normalised, Dynes gap fit)",
                                                         "gap.dat (density of states, Dynes gap fit)"])
        np.testing.assert_allclose(opened[1].channels[0].data[[0, -1]], 1.0, atol=0.05)
        dialog.close()

    def test_gate_map_follows_the_cursor_and_fits_every_spectrum(self):
        w = self.show(gate_map())
        dialog = self.dialog(w, w.spectrum)
        dialog.spin_temperature.setValue(1.0)
        dialog.combo_background.setCurrentIndex(dialog.combo_background.findData("constant"))
        dialog.compute()
        self.assertTrue(dialog.fit.converged)
        w.select(i_pos=0)                                                     # another gate voltage
        APP.processEvents()
        self.assertIn("spectrum changed", dialog.label_message.text())
        dialog.compute()
        self.assertAlmostEqual(dialog.fit.values[0], 1.2e-3 + 1e-5 * w.r[0], delta=3e-5)
        opened = []
        dialog.open_dataset.connect(lambda dataset, state: opened.append(dataset))
        dataset = dialog.fit_map()
        self.assertEqual(dataset.x.name, "Gate")
        gaps = dataset.channels[0].data
        np.testing.assert_allclose(gaps, 1.2e-3 + 1e-5 * np.asarray(w.r), atol=3e-5)
        self.assertEqual(dataset.channels[0].name, "Δ")
        self.assertEqual(dataset.channels[1].name, "σ(Δ)")
        self.assertIs(opened[0], dataset)

    def test_settings_kept(self):
        store = QtCore.QSettings(str(Path(SETTINGS_DIR) / "gap.ini"), QtCore.QSettings.Format.IniFormat)
        w = self.show(gap_curve())
        dialog = self.dialog(w, w.plot, store)
        dialog.combo_model.setCurrentIndex(dialog.combo_model.findData("dwave"))
        dialog.spin_temperature.setValue(0.4)
        dialog.check_lockin.setChecked(True)
        dialog.field_modulation.set_value(3e-4)
        dialog.field_modulation.edited.emit(3e-4)
        dialog.close()
        again = self.dialog(w, w.plot, store)
        self.assertEqual(again.combo_model.currentData(), "dwave")
        self.assertEqual(again.spin_temperature.value(), 0.4)
        self.assertFalse(again.check_lockin.isChecked())                     # only when ticked in this window
        self.assertNotIn("Vmod", again.function.names)
        self.assertAlmostEqual(again.field_modulation.value(), 3e-4)         # (its amplitude kept for when it is)

    def test_lockin_only_when_ticked(self):
        w = self.show(gap_curve())
        dialog = self.dialog(w, w.plot)
        self.assertFalse(dialog.check_lockin.isChecked())
        self.assertFalse(dialog.field_modulation.isEnabled())
        self.assertNotIn("Vmod", dialog.function.names)
        self.assertEqual(dialog.function.model.amplitude(dialog.values), 0.0)   # no lock-in broadening at all
        made = []

        def stopped(make, *args, **kwargs):  # (the functions the best fit gets, then Stop)
            made.append(make("linear"))
            raise InterruptedError("stopped")

        dialog._best_fit = stopped
        dialog.run_best_fit()
        self.assertNotIn("Vmod", made[0].names)
        self.assertNotIn(" ⊗ lock-in", made[0].formula)
        dialog.check_lockin.setChecked(True)                                 # ticked: Vmod, fixed at the amplitude
        k = dialog.function.names.index("Vmod")
        self.assertIn(k, dialog.fixed())
        self.assertGreater(dialog.function.model.amplitude(dialog.values), 0.0)
        dialog.check_lockin.setChecked(False)
        self.assertNotIn("Vmod", dialog.function.names)


class SampleCurveTests(_Windows):
    def test_create_window_of_the_sample_curve(self):
        """The model's sample curve's own Create window (user's wish): its curves, named, against the bias in volts."""
        window = self.show(gap_curve())
        dialog = self.dialog(window, window.plot)
        opened = []
        dialog.open_dataset.connect(lambda dataset, state: opened.append(dataset))
        item = dialog.sample_plot.getPlotItem()
        self.assertFalse(dialog.sample_plot.create_button.isVisible())
        item.mouseHovering = True
        item.updateButtons()
        self.assertTrue(dialog.sample_plot.create_button.isVisible())
        dialog.sample_plot.create_button.clicked.emit(dialog.sample_plot.create_button)
        self.assertEqual([c.name for c in opened[-1].channels], ['Density of states without broadening', 'Conductance at 1 K (Δ = 1 meV)'])
        self.assertEqual(opened[-1].x.unit, "V")
        np.testing.assert_allclose(opened[-1].channels[1].data, dialog.sample_curve.yData)


class MainWindowTests(_Windows):
    def test_menu(self):
        main = main_module.MainWindow()
        main.resize(1200, 800)
        main.show()
        APP.processEvents()
        try:
            self.assertIsNone(main.gap_fit_dialog())                         # no window
            window = main.add_data_window(gate_map())
            APP.processEvents()
            main._update_advanced_actions()
            self.assertTrue(main.act_gap_fit.isEnabled())                    # a gate map
            self.assertFalse(main.act_linear_fit.isEnabled())
            dialog = main.gap_fit_dialog()
            self.assertIsInstance(dialog, GapFitDialog)
            self.assertIs(dialog.plot, window.widget().spectrum)
            dialog.close()
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()
            APP.processEvents()


if __name__ == "__main__":
    unittest.main()
