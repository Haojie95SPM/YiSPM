# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Advanced process ▸ Fitting ▸ Custom defined fit: the formulas (as written, refused, safe), the automatic
starting values and those from the data, derived parameters, the files of functions, the dialog on a curve window and
the functions kept for the next time."""

from __future__ import annotations

import math
import os
import tempfile
import time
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
from yispm.gui.custom_fit_dialog import P_START, P_UNIT, CustomFitDialog  # noqa: E402
from yispm.gui.data_windows import create_data_window  # noqa: E402
from yispm.gui.nlfit_dialog import FIXED, UNIT  # noqa: E402
from yispm.processing.custom_fit import (FUNCTIONS, CustomDefinition, DerivedDefinition, FormulaError,  # noqa: E402
                                          ParameterDefinition, build_function, compile_formula, data_quantities,
                                          definitions_from_text, definitions_to_text, examples, read_definitions,
                                          write_definitions)
from yispm.processing.nonlinear import FUNCTIONS as BUILT_IN, Bound, nonlinear_fit  # noqa: E402

EXAMPLE_TRUTHS = {"Gauss + line": (np.linspace(-0.02, 0.02, 801), (1e-10, 2e-9, 1.5e-9, 2e-3, 1.2e-3)),
                  "Fermi edge": (np.linspace(-0.02, 0.02, 801), (1e-10, 2e-9, -2e-8, 1e-3, 30.0)),
                  "Two slopes": (np.linspace(-0.02, 0.02, 801), (1e-9, 5e-8, 4e-3, -2e-8)),
                  "Damped sine": (np.linspace(0, 10, 801), (0.3, 2.0, 4.0, 1.7, 0.6))}


def noisy(function, x, truth, noise=1e-3, seed=1):
    clean = function.evaluate(x, truth)
    return clean + noise * np.ptp(clean) * np.random.default_rng(seed).standard_normal(x.size)


def peak_dataset() -> SpectrumData:
    """A Gaussian peak in dI/dV (S) against bias (V), on a background."""
    v = np.linspace(-0.02, 0.02, 401)
    didv = 1e-10 + 1.5e-9 * np.exp(-((v - 2e-3) ** 2) / (2 * 1.2e-3 ** 2))
    didv += 2e-12 * np.random.default_rng(3).standard_normal(v.size)
    return SpectrumData(name="peak.dat", source_path=Path("peak.dat"), source_format="test",
                        x=Axis(name="Bias", unit="V", values=v), channels=[Channel(name="dIdV", unit="S", data=didv)])


class FormulaTests(unittest.TestCase):
    def test_formulas_as_written(self):
        for text, names in (("y0 + A*exp(-x/t)", ("y0", "A", "t")),
                            ("y = a·x² − b", ("a", "b")),                              # the signs the program shows
                            ("u = (x - xc)/w   # a comment\ny = A*exp(-u^2/2) + y0", ("xc", "w", "A", "y0")),
                            ("beta*gamma(x) + gamma", ("beta", "gamma")),               # names of functions, as such
                            ("y = a*x\ny += b", ("a", "b"))):
            with self.subTest(text=text):
                self.assertEqual(compile_formula(text).parameters, names)
        self.assertEqual(compile_formula("y0 + A*exp(-x/t)").shown, "y = y0 + A*exp(-x/t)")
        self.assertEqual(compile_formula("u = x/w\ny = A*u").shown, "u = x/w; y = A*u")
        x = np.array([-2.0, -0.5, 0.5, 2.0])
        for text, values, expected in (
                ("a if x < 0 else b", (1.0, 2.0), [1, 1, 2, 2]),                       # point by point
                ("a*(-1 < x < 1)", (3.0,), [0, 3, 3, 0]),
                ("where(x > 0 and not x > 1, a, 0)", (5.0,), [0, 0, 5, 0]),
                ("a*kB/kB + pi - π", (2.0,), [2, 2, 2, 2]),
                ("a*sqrt(x)", (1.0,), [np.nan, np.nan, math.sqrt(0.5), math.sqrt(2)]),   # NaN where it cannot be
                ("a*max(x, 0, -1)", (1.0,), [0, 0, 0.5, 2]),
                ("a*fermi(x, 1e-9)", (1.0,), [1, 1, 0, 0])):
            with self.subTest(text=text):
                function = build_function(CustomDefinition(formula=text))
                np.testing.assert_allclose(function.evaluate(x, values), expected, atol=1e-12)

    def test_refused_formulas(self):
        for text, said in (("y0 + A*expp(-x/t)", "unknown function expp() — exp()?"),
                           ("a*np.exp(x)", "not np.exp(x)"),
                           ("import os", "only formulas"),
                           ("a + ().__class__", "'.'"),
                           ("__import__('os')", "unknown function __import__()"),
                           ("a*__builtins__", "cannot start with '_'"),
                           ("y = 2x", "write 2*x"),
                           ("y = a, b", "decimals take a point"),
                           ("a + 'text'", "only numbers"),
                           ("a = 1\nb = 2", "gives no y"),
                           ("x = 3\ny = a*x", "line 1: x is the variable"),
                           ("a*exp(1, 2)", "exp(x) takes 1 value, not 2"),
                           ("y = y + a", "y is used before"),
                           ("y = a\nk = a + 1\na = 2", "line 3: a is used above as a parameter"),
                           ("kB = 2\ny = a*kB", "kB is a constant"),
                           ("a*(lambda: 1)()", "only the functions of the list"),
                           ("a*[1, 2][0]", "indexing"),
                           ("y = 3*pi", "no parameter"),
                           ("", "Write the formula")):
            with self.subTest(text=text):
                with self.assertRaises(FormulaError) as caught:
                    compile_formula(text)
                self.assertIn(said, str(caught.exception))

    def test_no_endless_computation(self):
        """Whole numbers are floats: 9^9^9 overflows at once (NaN) instead of computing a huge integer."""
        function = build_function(CustomDefinition(formula="a*x + 9^9^9"))
        start = time.perf_counter()
        self.assertTrue(np.all(np.isnan(function.evaluate(np.ones(3), [1.0]))))
        self.assertLess(time.perf_counter() - start, 1.0)

    def test_every_function_listed_works(self):
        x = np.linspace(0.1, 0.9, 5)
        for name, (arguments, _text) in FUNCTIONS.items():
            count = 3 if name in ("where", "voigt") else 2 if "," in arguments else 1
            args = ", ".join(["x + 1" if name == "acosh" else "x"] + ["0.5"] * (count - 1))
            with self.subTest(function=name):
                values = build_function(CustomDefinition(formula=f"a*{name}({args})")).evaluate(x, [1.0])
                self.assertTrue(np.all(np.isfinite(values)), name)


class FitTests(unittest.TestCase):
    def test_same_as_the_built_in_gauss(self):
        """The Gauss function written as the program shows it: the same values, errors and statistics."""
        x = np.linspace(-5, 5, 400)
        built_in = BUILT_IN["Gauss"]
        y = noisy(built_in, x, (0.2, 0.4, 1.5, 2.0), 2e-3)
        custom = build_function(CustomDefinition("G", formula="y0 + A/(w·√(π/2))·exp(−2·((x − xc)/w)²)"))
        self.assertEqual(custom.names, ["y0", "A", "w", "xc"])
        order = [custom.names.index(n) for n in built_in.names]
        start = built_in.initialize(x, y)
        expected = nonlinear_fit(built_in, x, y, start)
        values = np.empty(4)
        values[order] = start
        fit = nonlinear_fit(custom, x, y, values)
        np.testing.assert_allclose(fit.values[order], expected.values, rtol=1e-7)
        np.testing.assert_allclose(fit.errors[order], expected.errors, rtol=1e-5)
        self.assertAlmostEqual(fit.r2, expected.r2, places=10)

    def test_examples_fitted_from_their_starting_values(self):
        for definition in examples():
            with self.subTest(function=definition.name):
                function = build_function(definition)
                x, truth = EXAMPLE_TRUTHS[definition.name]
                y = noisy(function, x, truth)
                fit = nonlinear_fit(function, x, y, function.initialize(x, y))
                self.assertTrue(fit.converged, fit.message)
                np.testing.assert_allclose(fit.values, truth, rtol=0.02)
                self.assertTrue(all(math.isfinite(row["error"]) for row in fit.derived_rows()))

    def test_automatic_starting_values_without_units(self):
        """Formulas typed with every unit and starting value left as they come (spectra in SI, nm...)."""
        for formula, x, truth in (
                ("y0 + B*x + A/(1 + ((x - xc)/g)^2)", np.linspace(-0.02, 0.02, 801),
                 (1e-10, 3e-9, 2e-9, -3e-3, 1.5e-3)),
                ("y0 + A*exp(-x/t)", np.linspace(0, 10, 300), (0.3, 2.0, 1.7)),
                ("a*x^b", np.linspace(0.1, 10, 300), (2.0, 1.3)),
                ("A*exp(-(x - xc)^2/(2*s^2)) + c", np.linspace(-5e-9, 5e-9, 500), (3e-11, 1e-9, 8e-10, 1e-12)),
                ("y0 + A1*exp(-x/t1) + A2*exp(-x/t2)", np.linspace(0, 10, 400), (0.1, 2.0, 0.4, 1.0, 3.0))):
            with self.subTest(formula=formula):
                function = build_function(CustomDefinition(formula=formula))
                y = noisy(function, x, truth, 2e-3, seed=4)
                fit = nonlinear_fit(function, x, y, function.initialize(x, y))
                self.assertTrue(fit.converged, fit.message)
                self.assertGreater(fit.r2, 0.9998)
                np.testing.assert_allclose(fit.values, truth, rtol=0.03, atol=1e-3 * np.abs(truth).max())

    def test_linear_parameters_solved_exactly(self):
        x = np.linspace(0, 10, 200)
        y = noisy(build_function(CustomDefinition(formula="a + b*x + c*x^2")), x, (1.0, -2.0, 0.3), 0.01)
        start = build_function(CustomDefinition(formula="a + b*x + c*x^2")).initialize(x, y)
        np.testing.assert_allclose(start, np.polyfit(x, y, 2)[::-1], rtol=1e-8)

    def test_starting_values_from_the_data(self):
        x = np.linspace(-0.02, 0.02, 801)
        y = 1e-10 + 1.5e-9 * np.exp(-((x - 2e-3) ** 2) / (2 * 1.2e-3 ** 2))
        q = data_quantities(x, y)
        self.assertAlmostEqual(q["peak_x"], 2e-3, delta=1e-4)
        self.assertAlmostEqual(q["peak_fwhm"], 2.3548 * 1.2e-3, delta=1e-4)
        self.assertAlmostEqual(q["peak_height"], 1.5e-9, delta=5e-11)            # (of the curve lightly smoothed)
        self.assertAlmostEqual(q["xspan"], 0.04)
        self.assertAlmostEqual(q["area"], 1.5e-9 * 1.2e-3 * math.sqrt(2 * math.pi) + 1e-10 * 0.04, delta=1e-14)
        p = ParameterDefinition
        definition = CustomDefinition(formula="y0 + A*exp(-(x - xc)^2/(2*w^2))", parameters=[
            p("y0", start="baseline"), p("A", start="ymax - y0"), p("xc", start="peak_x"),
            p("w", start="peak_fwhm/2.355")])
        start = build_function(definition).initialize(x, y)
        np.testing.assert_allclose(start, [q["baseline"], q["ymax"] - q["baseline"], q["peak_x"],
                                           q["peak_fwhm"] / 2.355])
        fixed = build_function(definition).initialize(x, y, fixed={1: 7.0})       # a fixed value kept...
        self.assertEqual(fixed[1], 7.0)
        for start_text, said in (("peak", "Starting value of w: unknown name peak — peak_x?"),
                                 ("x/2", "unknown name x"),                          # (not the points)
                                 ("A + B", "unknown name B")):
            with self.subTest(start=start_text):
                definition.parameters[3].start = start_text
                with self.assertRaises(FormulaError) as caught:
                    build_function(definition)
                self.assertIn(said, str(caught.exception))
        definition.parameters[0].start = "w"                                      # (only the parameters above)
        definition.parameters[3].start = "auto"
        with self.assertRaises(FormulaError):
            build_function(definition)

    def test_derived_parameters_and_bounds(self):
        x = np.linspace(-0.02, 0.02, 801)
        built_in = BUILT_IN["GaussAmp"]
        y = noisy(built_in, x, (1e-10, 2e-3, 1.2e-3, 1.5e-9))
        expected = nonlinear_fit(built_in, x, y, built_in.initialize(x, y))
        definition = CustomDefinition(
            formula="y0 + A*exp(-(x - xc)^2/(2*w^2))",
            parameters=[ParameterDefinition("w", lower=0.0)],
            derived=[DerivedDefinition("FWHM", "2*sqrt(2*ln(2))*w", "x"), DerivedDefinition("", ""),
                     DerivedDefinition("", "A*w")])
        function = build_function(definition)
        self.assertEqual([name for name, _kind, _f in function.derived], ["FWHM", "A*w"])  # (empty: left out)
        self.assertEqual(function.default_bounds()[3], Bound(0.0, None, True, True))
        fit = nonlinear_fit(function, x, y, function.initialize(x, y))
        reference = {row["name"]: row for row in expected.derived_rows()}["FWHM"]
        mine = fit.derived_rows()[0]
        self.assertAlmostEqual(mine["value"] / reference["value"], 1.0, places=6)
        self.assertAlmostEqual(mine["error"] / reference["error"], 1.0, places=3)
        with self.assertRaises(FormulaError):
            build_function(CustomDefinition(formula="a*x", derived=[DerivedDefinition("D", "a*x")]))  # (no x)
        # a width of nanometres bounded at 0 (no margin of the size of 1 left inside the bound)
        x = np.linspace(-5e-9, 5e-9, 400)
        definition = CustomDefinition(formula="A*exp(-(x - xc)^2/(2*s^2))",
                                      parameters=[ParameterDefinition("s", lower=0.0)])
        function = build_function(definition)
        y = noisy(function, x, (3e-11, 1e-9, 8e-10))
        fit = nonlinear_fit(function, x, y, function.initialize(x, y))
        np.testing.assert_allclose(fit.values, (3e-11, 1e-9, 8e-10), rtol=0.02)

    def test_files_of_functions(self):
        definitions = examples()
        again = definitions_from_text(definitions_to_text(definitions))
        self.assertEqual([d.to_dict() for d in again], [d.to_dict() for d in definitions])
        path = Path(tempfile.mkdtemp()) / "mine.yifit"
        write_definitions(path, definitions[:2])
        self.assertEqual([d.name for d in read_definitions(path)], ["Gauss + line", "Fermi edge"])
        data = definitions[0].to_dict()
        data["unknown"] = 1
        data["parameters"][0]["colour"] = "red"                                   # (keys of a newer version)
        self.assertEqual(definitions_from_text(f'{{"fit functions": [{__import__("json").dumps(data)}]}}')[0].name,
                         "Gauss + line")
        path.write_text("{not json", encoding="utf-8")
        for bad in (path, path.with_name("missing.yifit")):
            with self.assertRaises(ValueError):
                read_definitions(bad)
        with self.assertRaises(ValueError):
            definitions_from_text('{"fit functions": [{"name": "no formula"}]}')


class _Windows(unittest.TestCase):
    def setUp(self):
        self.windows = []
        self.dialogs = []
        self.ini = Path(tempfile.mkdtemp()) / "custom.ini"

    def tearDown(self):
        for dialog in self.dialogs:
            try:
                dialog.close()
                dialog.deleteLater()
            except RuntimeError:
                pass
        for window in self.windows:
            window.close()
            window.deleteLater()
        APP.processEvents()

    def store(self) -> QtCore.QSettings:
        """The settings file, read again (as when the program starts again)."""
        return QtCore.QSettings(str(self.ini), QtCore.QSettings.Format.IniFormat)

    def window(self):
        window = create_data_window(peak_dataset())
        window.apply_view_state({"shown": [True]})
        window.resize(700, 500)
        window.show()
        APP.processEvents()
        self.windows.append(window)
        return window

    def dialog(self, window, store=None) -> CustomFitDialog:
        dialog = CustomFitDialog(window, window.plot, store=store)
        dialog.show()
        APP.processEvents()
        self.dialogs.append(dialog)
        return dialog

    @staticmethod
    def type_formula(dialog: CustomFitDialog, text: str) -> None:
        dialog.edit_formula.setPlainText(text)
        dialog._definition_changed()  # (as a moment after the last key)


class DialogTests(_Windows):
    def test_the_first_example_fitted(self):
        dialog = self.dialog(self.window())
        self.assertEqual(dialog.windowTitle(), "Custom Defined Fit — peak.dat")
        self.assertEqual(dialog.function.name, "Gauss + line")
        self.assertEqual([dialog.list_pages.item(k).text() for k in range(3)],
                         ["Function Definition", "Parameter Definition", "Derived Parameters"])
        self.assertEqual(dialog.combo_library.currentText(), "Gauss + line (example)")
        self.assertEqual(dialog.table_definition.rowCount(), 5)
        self.assertEqual(dialog.table_definition.cellWidget(3, P_UNIT).currentText(), "x (V)")
        self.assertEqual(dialog.table_params.item(1, UNIT).text(), "S/V")          # B: a slope
        self.assertTrue(np.all(np.isfinite(dialog.values)))
        self.assertIsNone(dialog.fit)
        self.assertEqual(len(dialog._overlay), 1)                                 # the dashed curve
        self.assertIn("✔ Parameters: y0, B, A, xc, w", dialog.label_check.text())
        self.assertIn("y = y0 + B * x + A * exp(-(x - xc) ** 2 / (2 * w ** 2))", dialog.text_code.toPlainText())
        dialog.compute()
        fit = dialog.fit
        self.assertTrue(fit.converged, fit.message)
        np.testing.assert_allclose(fit.values[2:], [1.5e-9, 2e-3, 1.2e-3], rtol=0.01)
        self.assertEqual([dialog.table_derived.item(r, 0).text() for r in range(dialog.table_derived.rowCount())],
                         ["FWHM", "Area"])
        self.assertTrue(dialog.report_text().startswith("Custom Defined Fit of dIdV (peak.dat)"))
        opened = []
        dialog.open_dataset.connect(lambda dataset, state: opened.append(dataset))
        dialog.create_window("fit")
        self.assertEqual(opened[0].name, "peak.dat (Gauss + line fit)")
        self.assertIn("FWHM", opened[0].info)

    def test_formula_typed(self):
        dialog = self.dialog(self.window())
        self.type_formula(dialog, "y0 + A*exp(-(x - xc)^2/(2*s^2))")
        self.assertEqual(dialog.function.names, ["y0", "A", "xc", "s"])
        self.assertEqual(dialog.table_definition.rowCount(), 4)
        self.assertEqual(dialog.table_definition.item(2, P_START).text(), "peak_x")  # (xc: as it was)
        self.assertTrue(np.all(np.isfinite(dialog.values)))
        self.assertIn("Derived parameter FWHM: unknown name w (left out)", dialog.label_check.text())  # (w gone)
        dialog.compute()
        self.assertTrue(dialog.fit.converged)
        np.testing.assert_allclose(np.abs(dialog.fit.values[1:]), [1.5e-9, 2e-3, 1.2e-3], rtol=0.01)  # (s² only)
        values = dialog.values.copy()
        self.type_formula(dialog, "y0 + A*exp(-(x - xc)^2/(2*s^2")                # a mistake: nothing changes
        self.assertIn("✖", dialog.label_check.text())
        self.assertIn("never closed", dialog.label_message.text())
        self.assertEqual(dialog.function.names, ["y0", "A", "xc", "s"])
        self.assertIsNotNone(dialog.fit)
        self.type_formula(dialog, "y0 + A/(1 + ((x - xc)/s)^2)")                 # the same parameters: kept
        self.assertIsNone(dialog.fit)
        np.testing.assert_array_equal(dialog.values, values)
        self.assertIn("same parameters", dialog.label_message.text())
        self.type_formula(dialog, "y0 + A*exp(-(x - xc)^2/(2*s^2)) + B*x")        # B back: its settings
        self.assertEqual(dialog.definition.parameters[-1].kind, "y/x")
        # a starting value typed, then a wrong one (red, said)
        dialog.table_definition.item(3, P_START).setText("xspan/7")
        self.assertAlmostEqual(dialog.values[3], 0.04 / 7)
        dialog.table_definition.item(3, P_START).setText("span/7")                # (auto meanwhile)
        self.assertIn("Starting value of s: unknown name span", dialog.label_check.text())
        self.assertIn("(auto instead)", dialog.label_check.text())
        self.assertIn("unknown name span", dialog.table_definition.item(3, P_START).toolTip())
        self.assertTrue(np.all(np.isfinite(dialog.values)))
        dialog.table_definition.item(3, P_START).setText("")                     # empty: auto
        self.assertEqual(dialog.table_definition.item(3, P_START).text(), "auto")
        # a unit chosen: the Parameters tab says it
        dialog.table_definition.cellWidget(3, P_UNIT).setCurrentIndex(
            dialog.table_definition.cellWidget(3, P_UNIT).findData("x"))
        self.assertEqual(dialog.table_params.item(3, UNIT).text(), "V")
        # a derived parameter added: in the results without fitting again
        dialog.compute()
        fit = dialog.fit
        dialog.add_derived()
        row = dialog.table_derived_definition.rowCount() - 1
        dialog.table_derived_definition.item(row, 0).setText("Twice s")
        dialog.table_derived_definition.item(row, 1).setText("2*s")
        self.assertIs(dialog.fit.x, fit.x)
        derived = {dialog.table_derived.item(r, 0).text(): dialog.table_derived.item(r, 1).text()
                   for r in range(dialog.table_derived.rowCount())}
        self.assertAlmostEqual(float(derived["Twice s"]) / (2 * fit.values[3]), 1.0, places=6)

    def test_examples_and_new(self):
        dialog = self.dialog(self.window())
        index = dialog.combo_library.findText("Two slopes (example)")
        dialog.combo_library.setCurrentIndex(index)
        dialog._library_chosen(index)
        self.assertEqual(dialog.function.names, ["yb", "k1", "xb", "k2"])
        self.assertEqual(dialog.edit_formula.toPlainText(), "yb + (k1 if x < xb else k2)*(x - xb)")
        dialog.new_function()
        self.assertEqual(dialog.definition.name, "MyFunction1")
        self.assertEqual(dialog.function.names, ["a", "b"])
        self.assertEqual(dialog.combo_library.currentIndex(), -1)                  # (not kept: unchanged)
        self.assertEqual(dialog._library(), [])


class KeptFunctionTests(_Windows):
    def test_functions_kept_for_the_next_time(self):
        """A function typed is kept at once, with its bounds and Fixed, and comes back when the window is opened
        again after the program was closed — without Save."""
        window = self.window()
        store = self.store()
        dialog = self.dialog(window, store)
        self.assertEqual(dialog._library(), [])                                   # (the example, unchanged)
        dialog.edit_name.setText("My Lorentz")
        self.type_formula(dialog, "y0 + A/(1 + ((x - xc)/g)^2)")
        self.assertEqual([d.name for d in dialog._library()], ["My Lorentz"])    # kept at once
        dialog.table_bounds.item(3, 4).setText("0.01")                            # g < 10 mV
        dialog.table_params.item(0, FIXED).setCheckState(QtCore.Qt.CheckState.Checked)  # y0 fixed
        kept = dialog._library()[0]
        self.assertEqual(kept.parameters[3].upper, 0.01)
        self.assertTrue(kept.parameters[0].fixed)
        self.assertEqual(dialog.combo_library.currentText(), "My Lorentz")
        dialog.edit_description.setText("typed, not applied yet")                 # (closing applies it)
        dialog.close()
        APP.processEvents()
        store.sync()
        again = self.dialog(window, self.store())                                 # (the program started again)
        self.assertEqual(again.definition.formula, "y0 + A/(1 + ((x - xc)/g)^2)")
        self.assertEqual(again.function.name, "My Lorentz")
        self.assertEqual(again.definition.description, "typed, not applied yet")
        self.assertEqual(again.combo_library.currentText(), "My Lorentz")
        self.assertEqual(again.bounds()[3].upper, 0.01)
        self.assertEqual(list(again.fixed()), [0])
        again.compute()
        self.assertTrue(again.fit.converged)

    def test_renamed_copies_and_names_taken(self):
        dialog = self.dialog(self.window(), self.store())
        self.type_formula(dialog, "y0 + A*exp(-(x - xc)^2/(2*w^2))")              # the example changed
        self.assertEqual([d.name for d in dialog._library()], ["Gauss + line"])
        dialog.edit_name.setText("Gauss")                                         # made here: renamed
        dialog._definition_changed()
        self.assertEqual([d.name for d in dialog._library()], ["Gauss"])
        index = dialog.combo_library.findText("Gauss")
        dialog._library_chosen(index)                                             # one of yours...
        dialog.edit_name.setText("Gauss 2")                                       # ...renamed: a copy
        dialog._definition_changed()
        self.assertEqual([d.name for d in dialog._library()], ["Gauss", "Gauss 2"])
        dialog.edit_name.setText("Gauss")                                         # the other one's name
        self.type_formula(dialog, "y0 + A*exp(-(x - xc)^2/(2*w^2)) + c*x")
        self.assertIn("already called “Gauss”", dialog.label_message.text())
        self.assertEqual(dialog._library()[0].formula, "y0 + A*exp(-(x - xc)^2/(2*w^2))")  # not replaced
        self.assertTrue(dialog.save_function(overwrite=True))                     # Save: replaced on purpose
        self.assertEqual([d.name for d in dialog._library()], ["Gauss"])
        self.assertTrue(dialog._library()[0].formula.endswith("+ c*x"))
        self.assertTrue(dialog.delete_function(confirm=False))
        self.assertEqual(dialog._library(), [])

    def test_import_and_export(self):
        dialog = self.dialog(self.window(), self.store())
        dialog.edit_name.setText("Shared")
        self.type_formula(dialog, "a + b*x + c*x^2")
        path = dialog.export_function(Path(tempfile.mkdtemp()) / "shared.yifit")
        self.assertEqual(read_definitions(path)[0].formula, "a + b*x + c*x^2")
        other = self.dialog(self.window(), QtCore.QSettings(str(self.ini.with_name("other.ini")),
                                                            QtCore.QSettings.Format.IniFormat))
        self.assertEqual(other._library(), [])
        other.import_functions(path)
        self.assertEqual([d.name for d in other._library()], ["Shared"])
        self.assertEqual(other.function.names, ["a", "b", "c"])
        self.assertEqual(other.combo_library.currentText(), "Shared")


class MainWindowTests(_Windows):
    def test_menu_opens_the_dialog(self):
        main = main_module.MainWindow()
        main.resize(1200, 800)
        main.show()
        APP.processEvents()
        try:
            self.assertIn("&Custom defined fit...", [a.text() for a in main.fitting_menu.actions()])
            self.assertIsNone(main.custom_fit_dialog())                           # no window of curves
            window = main.add_data_window(peak_dataset())
            APP.processEvents()
            main._update_advanced_actions()
            self.assertTrue(main.act_custom_fit.isEnabled())
            dialog = main.custom_fit_dialog()
            self.assertIsInstance(dialog, CustomFitDialog)
            self.assertIs(main._advanced_tools[id(window.widget())], dialog)
            dialog.close()
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()
            APP.processEvents()


if __name__ == "__main__":
    unittest.main()
