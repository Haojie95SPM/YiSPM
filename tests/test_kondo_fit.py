# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Advanced process ▸ Kondo resonance ▸ Kondo fit: the line shapes (their antiderivatives, limits and widths),
the thermal and lock-in broadenings, the Kondo temperatures, the fits of every model (temperature fixed or free,
backgrounds, best fit) and the dialog on windows of curves and gate maps."""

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

from yispm.core.data import Axis, Channel, GridData, SpectrumData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.data_windows import create_data_window  # noqa: E402
from yispm.gui.kondo_dialog import KondoFitDialog  # noqa: E402
from yispm.processing import kondo as K  # noqa: E402
from yispm.processing.gate import GATE_FORMAT  # noqa: E402
from yispm.processing.nonlinear import nonlinear_fit  # noqa: E402

BIAS = np.linspace(-15e-3, 15e-3, 601)
# the line shape's parameters of each model (E_K, the width, q or φ, ΔZ, A)
TRUTH = {"lorentz": [1.0e-3, 2.0e-3, 0.8], "fano": [0.5e-3, 3.0e-3, 0.6, 1.0], "frota": [0.3e-3, 1.0e-3, 0.5, 1.0],
         "fano_split": [0.2e-3, 1.5e-3, 3.0, 4e-3, 0.5], "frota_split": [-0.2e-3, 0.6e-3, 0.3, 4e-3, 1.0]}


def spectrum(setup: K.KondoSetup, values, noise: float = 0.004, seed: int = 1, x=BIAS) -> np.ndarray:
    """The conductance of ``setup`` with ``values`` (its parameters in order), with noise (a share of its range)."""
    function = K.kondo_function(setup, x, np.ones_like(x))
    clean = function.evaluate(x, values)
    return clean + noise * np.ptp(clean) * np.random.default_rng(seed).standard_normal(x.size)


def fitted(setup: K.KondoSetup, x, y, fixed_names: dict[str, float] | None = None):
    function = K.kondo_function(setup, x, y)
    fixed = {function.names.index(n): v for n, v in (fixed_names or {}).items()}
    for k, parameter in enumerate(function.parameters):  # (fixed as the setup says, at the setup's values)
        if parameter.fixed and k not in fixed:
            fixed[k] = {"T": setup.temperature, "Vmod": setup.modulation}[parameter.name]
    start = function.initialize(x, y, fixed)
    return nonlinear_fit(function, x, y, start, fixed=fixed), function


class LineShapeTests(unittest.TestCase):
    def test_antiderivatives_and_limits(self):
        u = np.linspace(-6e-3, 6e-3, 24001)
        h = u[1] - u[0]
        for shape, primitive, s in ((K.lorentz, K.lorentz_primitive, 0.0), (K.fano, K.fano_primitive, -0.7),
                                    (K.frota, K.frota_primitive, 1.1)):
            with self.subTest(shape=shape.__name__):
                np.testing.assert_allclose(np.gradient(primitive(u, 5e-4, s), h)[2:-2], shape(u, 5e-4, s)[2:-2],
                                           atol=2e-5)
        e = np.linspace(-5, 5, 11)
        np.testing.assert_allclose(K.fano(e, 1.0, 0.0), -K.lorentz(e, 1.0))            # q = 0: a dip
        np.testing.assert_allclose(K.fano(e, 1.0, 1e6) / 1e12, K.lorentz(e, 1.0), rtol=1e-4)  # |q| → ∞: a peak
        np.testing.assert_allclose(K.frota(e, 1.0, math.pi), -K.frota(e, 1.0, 0.0))    # φ = π: the dip
        self.assertAlmostEqual(float(K.frota(np.array(0.0), 1.0, 0.0)), 1.0)
        self.assertAlmostEqual(float(K.frota(np.array(K.FROTA_HWHM), 1.0, 0.0)), 0.5, places=6)  # HWHM = 2.542 Γ_F
        self.assertAlmostEqual(K.FROTA_HWHM, 2.542, places=3)

    def test_cells_and_broadenings(self):
        x = np.linspace(-20e-3, 20e-3, 81)                                   # (a step of 0.5 mV)
        for model, values in (("lorentz", [0.0, 5e-5, 1.0]), ("fano", [0.0, 5e-5, 1.0, 1.0])):
            with self.subTest(model=model):
                setup = K.KondoSetup(model=model, temperature=0.0, background="none")
                function = K.kondo_function(setup, x, np.ones_like(x))
                E, shape = function.model.core(-20e-3, 20e-3, np.array(values + [0.0]))
                h = E[1] - E[0]
                self.assertGreater(h, 5e-5)                                  # a resonance narrower than a cell...
                expected = (K.lorentz_primitive if model == "lorentz" else
                            lambda u, w, _s: K.fano_primitive(u, w, 1.0))(E[[0, -1]] + [-h / 2, h / 2], 5e-5, 0.0)
                self.assertAlmostEqual(float(shape.sum() * h), float(expected[1] - expected[0]), delta=1e-9)  # exact
        setup = K.KondoSetup(model="lorentz", temperature=10.0, background="none")
        cold = K.kondo_function(K.KondoSetup(model="lorentz", temperature=0.0, background="none"), BIAS, BIAS)
        warm = K.kondo_function(setup, BIAS, BIAS)
        values = np.array([0.0, 1e-3, 1.0, 10.0])
        broad = warm.evaluate(BIAS, values)
        sharp = cold.evaluate(BIAS, np.r_[values[:3], 0.0])
        self.assertLess(broad.max(), sharp.max())                            # lower and wider, the area kept
        self.assertAlmostEqual(np.trapezoid(broad, BIAS) / np.trapezoid(sharp, BIAS), 1.0, delta=0.02)
        lockin = K.kondo_function(K.KondoSetup(model="lorentz", temperature=0.0, background="none", lockin=True,
                                               modulation=1e-3), BIAS, BIAS)
        self.assertLess(lockin.evaluate(BIAS, [0.0, 1e-3, 1.0, 0.0, 1e-3]).max(), sharp.max())

    def test_kondo_temperatures(self):
        self.assertAlmostEqual(K.kondo_temperature_fermi_liquid(1e-3, 0.0), 1e-3 / K.K_B)
        hwhm = math.hypot(math.pi * K.K_B * 5.0, 1e-3)                       # T_K = 1 meV/kB seen at 5 K
        self.assertAlmostEqual(K.kondo_temperature_fermi_liquid(hwhm, 5.0), 1e-3 / K.K_B, places=6)
        self.assertTrue(math.isnan(K.kondo_temperature_fermi_liquid(1e-4, 10.0)))  # narrower than π·kB·T
        for temperature in (0.0, 2.0, 20.0):
            with self.subTest(T=temperature):
                width = K.jacob_hwhm(2e-3, temperature)
                self.assertAlmostEqual(K.kondo_temperature_jacob(width, temperature), 2e-3 / (K.WILSON * K.K_B),
                                       places=6)
        self.assertAlmostEqual(K.jacob_hwhm(1.0, 0.0), K.FROTA_HWHM)          # HWHM = 2.542·Δ_K at T = 0
        self.assertAlmostEqual(K.jacob_hwhm(1.0, 0.0) / K.WILSON, 1.6488, places=3)  # = 3.92·kB·T_K / 2.38
        self.assertTrue(math.isnan(K.kondo_temperature_jacob(1e-5, 10.0)))


class FitTests(unittest.TestCase):
    def test_every_model(self):
        for key, model_values in TRUTH.items():
            with self.subTest(model=key):
                setup = K.KondoSetup(model=key, temperature=1.5)
                y = spectrum(setup, model_values + [1.5, 2.0, 30.0], seed=3)
                fit, function = fitted(setup, BIAS, y)
                self.assertTrue(fit.converged, fit.message)
                np.testing.assert_allclose(fit.values[:len(model_values)], model_values, rtol=0.03, atol=2e-5)
                derived = {name: value for name, _kind, value in function.derived_values(fit.values)}
                hwhm = model_values[1] * (K.FROTA_HWHM if "frota" in key else 1.0)
                self.assertAlmostEqual(derived["FWHM"], 2 * hwhm, delta=0.03 * 2 * hwhm)
                self.assertAlmostEqual(derived["T_K (kB·T_K = HWHM)"], hwhm / K.K_B, delta=0.03 * hwhm / K.K_B)
                self.assertEqual("T_K (Frota, Jacob, at T)" in derived, "frota" in key)

    def test_temperature_and_lockin(self):
        setup = K.KondoSetup(model="frota", temperature=3.0, lockin=True, modulation=3e-4)
        values = TRUTH["frota"] + [3.0, 3e-4, 2.0, 30.0]
        y = spectrum(setup, values, noise=0.002)
        fit, function = fitted(setup, BIAS, y)
        np.testing.assert_allclose(fit.values[:4], TRUTH["frota"], rtol=0.03, atol=2e-5)
        free = K.KondoSetup(model="frota", temperature=2.0, fit_temperature=True)  # T free: an effective one
        fit, function = fitted(free, BIAS, spectrum(K.KondoSetup(model="frota", temperature=6.0),
                                                    TRUTH["frota"] + [6.0, 2.0, 30.0], noise=0.001))
        self.assertAlmostEqual(fit.values[function.names.index("T")], 6.0, delta=1.0)

    def test_backgrounds(self):
        for kind, background in (("none", []), ("constant", [2.0]), ("quadratic", [2.0, 30.0, 5e3])):
            with self.subTest(background=kind):
                setup = K.KondoSetup(model="fano", temperature=1.5, background=kind)
                fit, function = fitted(setup, BIAS, spectrum(setup, TRUTH["fano"] + [1.5] + background))
                self.assertEqual(len(function.names), 5 + len(background))
                np.testing.assert_allclose(fit.values[:4], TRUTH["fano"], rtol=0.03, atol=2e-5)
        substrate = 2.0 + 30.0 * BIAS + 0.3 * np.sin(BIAS / 6e-3)            # a curve measured on the substrate
        setup = K.KondoSetup(model="fano", temperature=1.5, background="curve", substrate_curve=(BIAS, substrate))
        y = spectrum(setup, TRUTH["fano"] + [1.5, 0.8])
        fit, function = fitted(setup, BIAS, y)
        self.assertEqual(function.names[-1], "s")
        self.assertAlmostEqual(fit.values[-1], 0.8, delta=0.01)
        with self.assertRaisesRegex(ValueError, "curve of the background"):
            K.kondo_function(K.KondoSetup(background="curve"), BIAS, y)

    def test_best_fit(self):
        setup = K.KondoSetup(model="frota", temperature=1.5)
        y = spectrum(setup, TRUTH["frota"] + [1.5, 2.0, 30.0])

        def make(kind):
            return K.kondo_function(K.KondoSetup(model="frota", temperature=1.5, background=kind), BIAS, y)

        result = K.best_fit(make, "linear", BIAS, y, make("linear").initialize(BIAS, y), {"T": 1.5},
                            lambda f: f.default_bounds(), half_widths=(3.0, 8.0), starts=3)
        self.assertTrue(result.fit.converged)
        np.testing.assert_allclose(result.fit.values[:4], TRUTH["frota"], rtol=0.03, atol=2e-5)
        self.assertTrue(any(r["range"] == "±8 HWHM" for r in result.rows))
        self.assertEqual(sum(1 for r in result.rows if r.get("chosen")), 1)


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

    def dialog(self, window, plot, store=None) -> KondoFitDialog:
        dialog = KondoFitDialog(window, plot, store=store)
        dialog.show()
        APP.processEvents()
        self.dialogs.append(dialog)
        return dialog


def kondo_curve() -> SpectrumData:
    y = spectrum(K.KondoSetup(model="fano", temperature=1.2), TRUTH["fano"] + [1.2, 2e-9, 3e-8], noise=0.003)
    return SpectrumData(name="kondo.dat", source_path=Path("kondo.dat"), source_format="test",
                        x=Axis(name="Bias", unit="V", values=BIAS), channels=[Channel(name="dIdV", unit="S", data=y)])


def gate_map() -> GridData:
    """A Kondo resonance widening with the gate voltage."""
    gates = np.linspace(-20, 20, 9)
    setup = K.KondoSetup(model="frota", temperature=1.0, background="constant")
    data = np.array([spectrum(setup, [0.0, 1e-3 + 2e-5 * g, 0.3, 1e-9, 1.0, 2e-9], seed=k)
                     for k, g in enumerate(gates)])
    return GridData(name="gate.dat", source_path=Path("gate.dat"), source_format=GATE_FORMAT,
                    channels=[Channel(name="dIdV", unit="S", data=data[np.newaxis])],
                    sweep=Axis(name="Bias", unit="V", values=BIAS), line_axis=Axis(name="Gate", unit="V",
                                                                                   values=gates))


class DialogTests(_Windows):
    def test_curve_window(self):
        w = self.show(kondo_curve())
        dialog = self.dialog(w, w.plot)
        self.assertEqual(dialog.windowTitle(), "Kondo Resonance Fit — kondo.dat")
        self.assertEqual(dialog.function.name, "Fano")
        self.assertEqual(dialog.function.names, ["E_K", "Γ", "q", "A", "T", "G0", "G1"])
        self.assertEqual(dialog.table_params.item(0, 6).text(), "eV")
        self.assertIsNone(dialog.fit)                                         # starting values only, dashed
        dialog.spin_temperature.setValue(1.2)
        self.assertEqual(dialog.values[4], 1.2)
        dialog.compute()
        self.assertTrue(dialog.fit.converged, dialog.fit.message)
        np.testing.assert_allclose(dialog.fit.values[:3], TRUTH["fano"][:3], rtol=0.03)
        derived = [dialog.table_derived.item(r, 0).text() for r in range(dialog.table_derived.rowCount())]
        for name in ("FWHM", "T_K (kB·T_K = HWHM)", "T_K (Fermi liquid, at T)", "Resolution (FWHM)"):
            self.assertIn(name, derived)
        statistics = [dialog.table_statistics.item(r, 0).text() for r in range(dialog.table_statistics.rowCount())]
        self.assertIn("Reduced χ² / σ²", statistics)
        dialog.check_fit_temperature.setChecked(True)                         # T a free parameter
        self.assertNotIn(4, dialog.fixed())
        dialog.check_fit_temperature.setChecked(False)
        dialog.check_lockin.setChecked(True)                                  # a new parameter: Vmod (fixed)
        self.assertIn("Vmod", dialog.function.names)
        self.assertIn(dialog.function.names.index("Vmod"), dialog.fixed())
        dialog.check_lockin.setChecked(False)
        dialog.combo_category.setCurrentText(K.ZEEMAN)
        self.assertEqual(dialog.combo_model.currentData(), "fano_split")
        self.assertIn("ΔZ", dialog.function.names)
        dialog.combo_category.setCurrentText("All models")
        dialog.combo_model.setCurrentIndex(dialog.combo_model.findData("frota"))
        self.assertIn("Jacob", dialog.label_reference.text())
        self.assertIn("frota_primitive", dialog.text_code.toPlainText())       # (the Code tab: its line shape)
        dialog.combo_model.setCurrentIndex(dialog.combo_model.findData("fano"))
        dialog.spin_temperature.setValue(1.2)
        dialog.edit_half_widths.setText("4, 8")
        dialog.spin_starts.setValue(2)
        result = dialog.run_best_fit()
        self.assertIsNotNone(result)
        self.assertGreater(dialog.table_best.rowCount(), 1)
        self.assertAlmostEqual(dialog.fit.values[1], TRUTH["fano"][1], delta=1e-4)
        dialog.spin_range.setValue(5.0)
        dialog.set_range_from_resonance()
        low, high = dialog.range.values()
        self.assertAlmostEqual(high - low, 10 * dialog.fit.values[1], delta=1e-6)
        opened = []
        dialog.open_dataset.connect(lambda dataset, state: opened.append(dataset))
        for what in ("fit", "resonance", "shape"):
            dialog.create_window(what)
        self.assertEqual([d.name for d in opened][1:], ["kondo.dat (resonance, Fano Kondo fit)",
                                                         "kondo.dat (line shape, Fano Kondo fit)"])
        points, curve = opened[1].channels                                   # the data − background on the fit's
        misfit = points.data - np.interp(points.x, curve.x, curve.data)
        self.assertLess(float(np.std(misfit)), 0.02 * float(np.ptp(points.data)))

    def test_gate_map_follows_the_cursor(self):
        w = self.show(gate_map())
        dialog = self.dialog(w, w.spectrum)
        dialog.combo_model.setCurrentIndex(dialog.combo_model.findData("frota"))
        dialog.spin_temperature.setValue(1.0)
        dialog.combo_background.setCurrentIndex(dialog.combo_background.findData("constant"))
        dialog.compute()
        self.assertTrue(dialog.fit.converged)
        w.select(i_pos=0)                                                     # another gate voltage
        APP.processEvents()
        self.assertIn("spectrum changed", dialog.label_message.text())
        dialog.compute()
        self.assertAlmostEqual(dialog.fit.values[1], 1e-3 + 2e-5 * w.r[0], delta=3e-5)

    def test_settings_kept(self):
        store = QtCore.QSettings(str(Path(SETTINGS_DIR) / "kondo.ini"), QtCore.QSettings.Format.IniFormat)
        w = self.show(kondo_curve())
        dialog = self.dialog(w, w.plot, store)
        dialog.combo_model.setCurrentIndex(dialog.combo_model.findData("frota_split"))
        dialog.spin_temperature.setValue(0.4)
        dialog.check_lockin.setChecked(True)
        dialog.field_modulation.set_value(3e-4)
        dialog.field_modulation.edited.emit(3e-4)
        dialog.close()
        again = self.dialog(w, w.plot, store)
        self.assertEqual(again.combo_model.currentData(), "frota_split")
        self.assertEqual(again.spin_temperature.value(), 0.4)
        self.assertFalse(again.check_lockin.isChecked())                     # only when ticked in this window
        self.assertNotIn("Vmod", again.function.names)
        self.assertAlmostEqual(again.field_modulation.value(), 3e-4)         # (its amplitude kept for when it is)

    def test_lockin_only_when_ticked(self):
        w = self.show(kondo_curve())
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
        window = self.show(kondo_curve())
        dialog = self.dialog(window, window.plot)
        opened = []
        dialog.open_dataset.connect(lambda dataset, state: opened.append(dataset))
        item = dialog.sample_plot.getPlotItem()
        self.assertFalse(dialog.sample_plot.create_button.isVisible())
        item.mouseHovering = True
        item.updateButtons()
        self.assertTrue(dialog.sample_plot.create_button.isVisible())
        dialog.sample_plot.create_button.clicked.emit(dialog.sample_plot.create_button)
        self.assertEqual([c.name for c in opened[-1].channels], ['Line shape without broadening', 'Resonance at 1 K (HWHM = 1 meV, A = 1)'])
        self.assertEqual(opened[-1].x.unit, "V")
        np.testing.assert_allclose(opened[-1].channels[1].data, dialog.sample_curve.yData)


class MainWindowTests(_Windows):
    def test_menu(self):
        main = main_module.MainWindow()
        main.resize(1200, 800)
        main.show()
        APP.processEvents()
        try:
            self.assertIsNone(main.kondo_fit_dialog())                       # no window
            window = main.add_data_window(gate_map())
            APP.processEvents()
            main._update_advanced_actions()
            self.assertTrue(main.act_kondo_fit.isEnabled())                  # a gate map
            dialog = main.kondo_fit_dialog()
            self.assertIsInstance(dialog, KondoFitDialog)
            self.assertIs(dialog.plot, window.widget().spectrum)
            self.assertEqual(main._gap_fit_windows(), [])                    # (not a gap fit: Multiple curve fit)
            dialog.close()
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()
            APP.processEvents()


if __name__ == "__main__":
    unittest.main()
