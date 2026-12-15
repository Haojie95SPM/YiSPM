# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the formulas of the fits as printed: the formulas typed (Custom defined fit) made LaTeX math, the
formulas of the built-in functions, lines and polynomials and the densities of states of the gap models, typeset by
mathtext, and the panel of every fitting window (Linear, Polynomial, Nonlinear curve, Custom defined, Superconducting
gap fit)."""

from __future__ import annotations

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
from yispm.gui.custom_fit_dialog import CustomFitDialog  # noqa: E402
from yispm.gui.data_windows import create_data_window  # noqa: E402
from yispm.gui.fit_tools import CurveFitDialog, polynomial_latex  # noqa: E402
from yispm.gui.formula_view import FormulaView, formula_image  # noqa: E402
from yispm.gui.gap_dialog import GapFitDialog  # noqa: E402
from yispm.gui.nlfit_dialog import NonlinearFitDialog  # noqa: E402
from yispm.processing.custom_fit import build_function, examples, formula_latex, latex_name  # noqa: E402
from yispm.processing.gap import GAP_MODELS  # noqa: E402
from yispm.processing.nonlinear import FUNCTIONS  # noqa: E402
from tests.test_fitting_peaks import gap_dataset  # noqa: E402


class LatexTests(unittest.TestCase):
    def test_names(self):
        for name, printed in (("x", "x"), ("y0", "y_{0}"), ("xc", "x_{c}"), ("A1", "A_{1}"), ("EF", "E_{F}"),
                              ("phi", r"\phi"), ("sigma1", r"\sigma_{1}"), ("Delta", r"\Delta"), ("Δ", "Δ"),
                              ("x_peak", r"x_{\mathrm{peak}}"), ("w_G", "w_{G}"), ("amp", r"\mathrm{amp}"),
                              ("kB_eV", "k_{B}"), ("hbar", r"\hbar"), ("pi", r"\pi")):
            with self.subTest(name=name):
                self.assertEqual(latex_name(name), printed)

    def test_formulas(self):
        for text, printed in (
                ("y0 + C*(coth(x - xc) - 1/(x - xc))",           # (the formula of the request, as in a paper)
                 [r"y = y_{0} + C\left(\coth\left(x - x_{c}\right) - \dfrac{1}{x - x_{c}}\right)"]),
                ("y0 + A*exp(-x/t)", [r"y = y_{0} + A\,e^{-x/t}"]),
                ("y = a·x² − b", [r"y = a\,x^{2} - b"]),
                ("u = (x - xc)/w\ny = A*exp(-u^2/2) + y0", [r"u = \dfrac{x - x_{c}}{w}", r"y = A\,e^{-u^{2}/2} + y_{0}"]),
                ("a*exp(-(x - xc)^2/(2*w^2))",
                 [r"y = a\,\exp\left(-\dfrac{\left(x - x_{c}\right)^{2}}{2w^{2}}\right)"]),
                ("2*x + x*2 - a*(-x) - (a - b)", [r"y = 2x + x \cdot 2 - a\left(-x\right) - \left(a - b\right)"]),
                ("a*sqrt(x) + abs(x - 1.5e-3) + 3e7*besselj(0, x)",
                 [r"y = a\,\sqrt{x} + \left|x - 1.5 \times 10^{-3}\right| + 3 \times 10^{7}\,J_{0}\left(x\right)"]),
                ("(a + b)^2 + exp(-x)^2 + sin(x)^2",
                 [r"y = \left(a + b\right)^{2} + \left(e^{-x}\right)^{2} + \left(\sin\left(x\right)\right)^{2}"]),
                ("a*(0 < x <= b) + c*(x > b and not x > d)",
                 [r"y = a\left(0 < x \leq b\right) + c\left(x > b \wedge \neg \left(x > d\right)\right)"]),
                ("y = a\ny += b", ["y = a", "y = y + b"])):
            with self.subTest(text=text):
                self.assertEqual(formula_latex(text), printed)
        piecewise = formula_latex("yb + (k1 if x < xb else k2)*(x - xb)")[0]
        self.assertIn(r"\left\{\genfrac{}{}{0}{0}{k_{1},\ \ \mathrm{if}\ x < x_{b}}{k_{2},\ \ \mathrm{otherwise}}",
                      piecewise)
        self.assertEqual(formula_latex("y0 + a*fermi(x - EF, kB_eV*T)"),
                         [r"y = y_{0} + a\,\dfrac{1}{e^{\left(x - E_{F}\right)/\left(k_{B}\,T\right)} + 1}"])

    def test_everything_typeset(self):
        """The 21 built-in functions, the examples, lines and polynomials, and every function a formula may use."""
        latex = [f.latex for f in FUNCTIONS.values()] + [build_function(d).latex for d in examples()]
        latex += [spec.latex for spec in GAP_MODELS.values()]                       # the densities of states
        latex += [polynomial_latex(1, ["Intercept", "Slope"]), polynomial_latex(4, ["B0"] * 5, True, True)]
        from yispm.processing.custom_fit import FUNCTIONS as USABLE
        for name, (arguments, _text) in USABLE.items():
            count = 3 if name in ("where", "voigt") else 2 if "," in arguments else 1
            latex.append("\n".join(formula_latex(f"a*{name}({', '.join(['x'] + ['b'] * (count - 1))})")))
        self.assertTrue(all(latex))
        for text in latex:
            with self.subTest(latex=text):
                image = formula_image(text.split("\n"))
                self.assertGreater(image.width(), 20)
        self.assertEqual(polynomial_latex(3, ["B0", "B1", "B2", "B3"]), r"y = B_{0} + B_{1}\,x + B_{2}\,x^{2} + B_{3}\,x^{3}")
        self.assertEqual(polynomial_latex(1, ["Intercept", "Slope"], log_x=True, log_y=True),
                         r"\log_{10} y = \mathrm{Intercept} + \mathrm{Slope}\cdot \log_{10} x")

    def test_view(self):
        view = FormulaView()
        self.assertTrue(view.set_latex(r"y = \dfrac{a}{b}" + "\n" + "z = 2", "y = a/b"))
        two = view.label.pixmap().height()
        self.assertTrue(view.set_latex(r"y = \dfrac{a}{b}"))
        self.assertGreater(two, view.label.pixmap().height())                        # (one line under the other)
        self.assertFalse(view.set_latex(r"y = \frac{a}{", "y = a/"))                 # not LaTeX: as written
        self.assertIn("y = a/", view.label.text())
        view.show_message("The formula cannot be read yet")
        self.assertFalse(view.typeset)

    def test_steady_between_two_widths(self):
        """A formula wider than the view is typeset smaller; a scroll bar of the page around it coming and going (its
        width given and taken back) must not make it grow and shrink without end — it did, within the resize events,
        until the stack overflowed (the program closed: Frequency shift deconvolution, matrix method) —, and a resize
        while it is placed is handled afterwards, not within."""
        view = FormulaView()
        self.assertTrue(view.set_latex(r"y = A_{1}\,e^{-x/t_{1}} + A_{2}\,e^{-x/t_{2}} + A_{3}\,e^{-x/t_{3}} + "
                                       r"A_{4}\,e^{-x/t_{4}} + y_{0}"))
        full = view._width
        view.resize(int(0.7 * full), 100)
        view._place()
        shrunk = view._scale
        self.assertLess(shrunk, 1.0)
        for _ in range(4):                                                           # a scroll bar: in, out
            view.resize(view.width() + 17, 100)
            view._place()
            self.assertEqual(view._scale, shrunk)                                    # (within the slack: kept)
            view.resize(view.width() - 17, 100)
            view._place()
            self.assertEqual(view._scale, shrunk)
        view.resize(int(full) + 200, 100)                                            # room to spare: full size
        view._place()
        self.assertEqual(view._scale, 1.0)
        view._placing = True                                                         # a resize while placing
        view._place()
        self.assertTrue(view._again)
        view._placing = False


class WindowTests(unittest.TestCase):
    def setUp(self):
        v = np.linspace(-0.02, 0.02, 201)
        dataset = SpectrumData(name="peak.dat", source_path=Path("peak.dat"), source_format="test",
                               x=Axis(name="Bias", unit="V", values=v),
                               channels=[Channel(name="dIdV", unit="S",
                                                 data=1e-10 + 1.5e-9 * np.exp(-((v - 2e-3) / 1.2e-3) ** 2 / 2))])
        self.window = create_data_window(dataset)
        self.window.apply_view_state({"shown": [True]})
        self.window.show()
        APP.processEvents()
        self.dialogs = []

    def tearDown(self):
        for dialog in self.dialogs:
            dialog.close()
            dialog.deleteLater()
        self.window.close()
        self.window.deleteLater()
        APP.processEvents()

    def open(self, dialog):
        dialog.show()
        APP.processEvents()
        self.dialogs.append(dialog)
        return dialog

    def test_linear_and_polynomial(self):
        linear = self.open(CurveFitDialog(self.window, self.window.plot, "linear"))
        self.assertTrue(linear.formula_view.typeset)
        polynomial = self.open(CurveFitDialog(self.window, self.window.plot, "polynomial"))
        height = polynomial.formula_view.label.pixmap().width()
        polynomial.spin_order.setValue(5)                                           # the formula follows the order
        self.assertGreater(polynomial.formula_view.label.pixmap().width(), height)

    def test_nonlinear_and_custom(self):
        nonlinear = self.open(NonlinearFitDialog(self.window, self.window.plot))
        self.assertTrue(nonlinear.formula_view.typeset)
        first = nonlinear.formula_view.label.pixmap().toImage()
        nonlinear.combo_function.setCurrentText("Voigt")
        self.assertTrue(nonlinear.formula_view.typeset)
        self.assertNotEqual(nonlinear.formula_view.label.pixmap().toImage(), first)
        custom = self.open(CustomFitDialog(self.window, self.window.plot))
        self.assertTrue(custom.formula_view.typeset)                                # (the first example)
        custom.edit_formula.setPlainText("y0 + C*(coth(x - xc) - 1/(x - xc))")
        custom._definition_changed()
        self.assertTrue(custom.formula_view.typeset)
        self.assertEqual(custom.function.latex,
                         r"y = y_{0} + C\left(\coth\left(x - x_{c}\right) - \dfrac{1}{x - x_{c}}\right)")
        custom.edit_formula.setPlainText("y0 + C*(coth(x - xc) - 1/(x - xc)")      # a bracket missing
        custom._definition_changed()
        self.assertFalse(custom.formula_view.typeset)
        self.assertIn("cannot be read yet", custom.formula_view.label.text())

    def test_gap_models(self):
        window = create_data_window(gap_dataset())
        window.apply_view_state({"shown": [True]})
        window.show()
        APP.processEvents()
        try:
            dialog = self.open(GapFitDialog(window, window.plot))
            self.assertTrue(dialog.formula_view.typeset)                            # the density of states
            dynes = dialog.formula_view.label.pixmap().toImage()
            dialog.combo_model.setCurrentIndex(dialog.combo_model.findData("gaussian"))
            self.assertTrue(dialog.formula_view.typeset)
            self.assertNotEqual(dialog.formula_view.label.pixmap().toImage(), dynes)
            self.assertGreater(dialog.formula_view.label.pixmap().height(), 1.5 * dynes.height() / 2)  # two lines
        finally:
            window.close()
            window.deleteLater()


if __name__ == "__main__":
    unittest.main()
