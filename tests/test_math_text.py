# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
r"""LaTeX math in the texts of graphs and maps (user's wish): $…$ drawn as printed — italic letters, subscripts and
superscripts, Greek letters, symbols, fractions, roots, accents, function names, spaces around relations and operators
— in axis titles, legends, plot titles, texts and panel labels of graphs, texts on maps and the lists showing them;
\$ and texts without a formula left alone; the $x$ button of the text fields."""

from __future__ import annotations

import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

import pyqtgraph as pg  # noqa: E402

from yispm.gui import colour_bar  # noqa: E402,F401  (installs the formulas in pyqtgraph's titles)
from yispm.gui.colour_bar import EndValuesAxis, set_axis_label  # noqa: E402
from yispm.gui.curve_style import Annotation, CurveStyle, PanelLabel, apply_style  # noqa: E402
from yispm.gui.image_style import marked_html, text_html  # noqa: E402
from yispm.gui.math_text import DOLLAR, has_math, math_html, math_parts, tex_html  # noqa: E402
from yispm.gui.text_format import HTML_ROLE, MATH_BUTTON, RichTextDelegate, letter_buttons  # noqa: E402

THIN = " "


def plain(html_text: str) -> str:
    return QtGui.QTextDocumentFragment.fromHtml(html_text).toPlainText()


class FormulaTests(unittest.TestCase):
    def test_letters_scripts_and_greek(self):
        self.assertEqual(tex_html(r"V_\mathrm{bias}"), "<i>V</i><sub>bias</sub>")
        self.assertEqual(tex_html(r"10^{12}"), "10<sup>12</sup>")
        self.assertEqual(tex_html("dI/dV"), "<i>dI</i>/<i>dV</i>")                    # (italic runs merged)
        self.assertEqual(tex_html(r"\Delta E"), "Δ<i>E</i>")                          # capital Greek upright
        self.assertEqual(tex_html(r"\alpha"), "<i>α</i>")                             # small Greek italic, as LaTeX
        self.assertEqual(tex_html(r"\mathrm{\mu m}"), "μm")
        self.assertEqual(tex_html(r"k_\mathrm{B}T"), "<i>k</i><sub>B</sub><i>T</i>")
        self.assertEqual(tex_html(r"e^{-x^2}"), "<i>e</i><sup>−<i>x</i><sup>2</sup></sup>")
        self.assertEqual(tex_html(r"\mathbf{B}"), "<b>B</b>")
        self.assertEqual(tex_html(r"\text{Bias (mV)}"), "Bias (mV)")                 # (spaces kept in \text)
        self.assertEqual(tex_html(r"f'(x)"), "<i>f</i>′(<i>x</i>)")

    def test_spaces_signs_and_symbols(self):
        self.assertEqual(tex_html("x=-1"), "<i>x</i> = −1")                           # relation; a sign: no space
        self.assertEqual(tex_html("a+b"), f"<i>a</i>{THIN}+{THIN}<i>b</i>")
        self.assertEqual(tex_html(r"E \approx 2\Delta"), "<i>E</i> ≈ 2Δ")
        self.assertEqual(tex_html(r"\pm 5"), "±5")
        self.assertEqual(tex_html(r"T \leq T_c"), "<i>T</i> ≤ <i>T</i><sub><i>c</i></sub>")
        self.assertEqual(tex_html(r"\hbar\omega"), "ħ<i>ω</i>")
        self.assertEqual(tex_html(r"3\,\AA"), f"3{THIN}Å")
        self.assertEqual(tex_html(r"f(x,y)"), f"<i>f</i>(<i>x</i>,{THIN}<i>y</i>)")
        self.assertEqual(tex_html(r"\langle n \rangle"), "⟨<i>n</i>⟩")
        self.assertEqual(tex_html(r"\left( a \right)"), "(<i>a</i>)")
        self.assertEqual(tex_html(r"90^\circ"), "90<sup>∘</sup>")

    def test_fractions_roots_accents_functions(self):
        self.assertEqual(tex_html(r"\frac{a+b}{2}"), f"(<i>a</i>{THIN}+{THIN}<i>b</i>)/2")
        self.assertEqual(tex_html(r"\frac{dI}{dV}"), "<i>dI</i>/<i>dV</i>")
        self.assertEqual(tex_html(r"\sqrt{T/T_c}"), "√(<i>T</i>/<i>T</i><sub><i>c</i></sub>)")
        self.assertEqual(tex_html(r"\sqrt{2}"), "√2")
        self.assertEqual(tex_html(r"\sqrt[3]{x}"), "<sup>3</sup>√<i>x</i>")
        self.assertEqual(plain(tex_html(r"\hat{k}")), "k̂")
        self.assertEqual(plain(tex_html(r"\vec{q}")), "q⃗")
        self.assertEqual(plain(tex_html(r"\overline{ab}")), "a̅b̅")
        self.assertEqual(tex_html(r"\sin\theta"), f"sin{THIN}<i>θ</i>")               # function names upright
        self.assertEqual(tex_html(r"\exp(-E/k_BT)"), "exp(−<i>E</i>/<i>k</i><sub><i>B</i></sub><i>T</i>)")
        self.assertEqual(tex_html(r"\sum_i x_i"), f"∑<sub><i>i</i></sub>{THIN}<i>x</i><sub><i>i</i></sub>")

    def test_odd_input(self):
        self.assertEqual(tex_html(r"\foo x"), r"\foo<i>x</i>")                        # unknown: shown as typed
        self.assertEqual(tex_html("a<b"), "<i>a</i> &lt; <i>b</i>")                   # escaped
        self.assertEqual(tex_html("x}"), "<i>x</i>")                                  # a brace without its pair
        self.assertEqual(tex_html("x^"), "<i>x</i><sup></sup>")
        self.assertEqual(tex_html(r"\$5"), f"{DOLLAR}5")
        self.assertEqual(tex_html(""), "")


class TextTests(unittest.TestCase):
    def test_texts_with_and_without_formulas(self):
        self.assertEqual(math_html("dI/dV (a.u.)"), "dI/dV (a.u.)")                   # no dollar sign: unchanged
        self.assertEqual(math_html("<b>I</b> (A)"), "<b>I</b> (A)")
        self.assertEqual(math_html(r"$V_g$ (V)"), "<i>V</i><sub><i>g</i></sub> (V)")
        self.assertEqual(math_html(r"$\Delta$ = 1 meV, $T$ = 4 K"), "Δ = 1 meV, <i>T</i> = 4 K")
        self.assertEqual(math_html("Price $5"), f"Price {DOLLAR}5")                     # a dollar sign without its pair
        self.assertEqual(math_html(r"\$5 and \$6"), f"{DOLLAR}5 and {DOLLAR}6")          # \$: a dollar sign
        self.assertEqual(math_html(math_html(r"\$5 and \$6")), math_html(r"\$5 and \$6"))  # (a second look: the same)
        self.assertEqual(math_html("$a &lt; b$"), "<i>a</i> &lt; <i>b</i>")             # entities read as such
        self.assertEqual(math_parts(r"a $x$ b"), [(False, "a "), (True, "x"), (False, " b")])
        self.assertTrue(has_math("$x$"))
        self.assertFalse(has_math("costs $5"))
        self.assertIsNone(math_html(None))

    def test_texts_on_maps(self):
        self.assertEqual(marked_html(r"Bi<sub>2</sub>Se<sub>3</sub>, $T_c$ < 9 K"),
                         "Bi<sub>2</sub>Se<sub>3</sub>, <i>T</i><sub><i>c</i></sub> &lt; 9 K")
        self.assertEqual(marked_html(r"\$5"), f"{DOLLAR}5")
        self.assertEqual(plain(text_html(r"$2\Delta/k_\mathrm{B}T_c$")), "2Δ/kBTc")


class GraphTests(unittest.TestCase):
    def setUp(self):
        self.plot = pg.PlotWidget()
        self.plot.resize(400, 300)
        self.plot.show()
        APP.processEvents()

    def tearDown(self):
        self.plot.close()
        self.plot.deleteLater()
        APP.processEvents()

    def test_axis_titles_legends_and_titles(self):
        item = self.plot.getPlotItem()
        self.plot.setLabel("bottom", r"$V_\mathrm{bias}$", units="V")
        axis = item.getAxis("bottom")
        self.assertEqual(axis.label.toPlainText(), "Vbias (V)")
        self.assertIn("vertical-align:sub", axis.label.toHtml())                         # (Qt's form of <sub>)
        self.assertEqual(axis.labelText, r"$V_\mathrm{bias}$")                          # the text kept as typed
        self.plot.setLabel("left", "Current", units="A")                                # (no formula: as before)
        self.assertEqual(item.getAxis("left").label.toPlainText(), "Current (A)")
        legend = self.plot.addLegend()
        self.plot.plot([1, 2, 3], name=r"$\Delta E$ fit")
        _sample, label = legend.items[0]
        self.assertEqual(label.item.toPlainText(), "ΔE fit")
        self.assertEqual(label.text, r"$\Delta E$ fit")
        self.plot.setTitle(r"$\alpha = 2$")
        self.assertEqual(item.titleLabel.item.toPlainText(), "α = 2")

    def test_map_axes_with_their_unit_styles(self):
        axis = EndValuesAxis("bottom")
        plot = pg.PlotWidget(axisItems={"bottom": axis})
        try:
            set_axis_label(axis, r"$x$ position", "m")
            self.assertEqual(axis.label.toPlainText(), "x position (m)")
            axis.unit_style = "[]"
            set_axis_label(axis, r"$\lambda$", "a.u.")
            self.assertTrue(axis.label.toPlainText().startswith("λ ["))
        finally:
            plot.deleteLater()

    def test_texts_and_panel_label_of_a_graph(self):
        self.plot.plot([0, 1, 2], [0, 1, 4])
        style = CurveStyle(annotations=[Annotation(text=r"$\Delta = 1.2$ meV", x=0.5, y=2.0)],
                           label=PanelLabel(text=r"($\mathbf{a}$)"))
        apply_style(self.plot, style)
        APP.processEvents()
        self.assertEqual(self.plot._annotations[0].textItem.toPlainText(), "Δ = 1.2 meV")
        self.assertEqual(self.plot._panel_label.toPlainText(), "(a)")


class FieldTests(unittest.TestCase):
    def test_math_button_and_lists(self):
        edit = QtWidgets.QLineEdit("Vbias")
        row, buttons = letter_buttons(edit)
        try:
            self.assertEqual(buttons["math"].text(), MATH_BUTTON)
            self.assertIn("LaTeX", buttons["math"].toolTip())
            edit.setSelection(1, 4)
            buttons["math"].click()
            self.assertEqual(edit.text(), "V$bias$")
            edit.setText("E")
            edit.setCursorPosition(1)
            buttons["math"].click()                                                     # nothing chosen: typed next
            edit.insert(r"_\mathrm{F}")
            self.assertEqual(edit.text(), r"E$_\mathrm{F}$")
        finally:
            row.deleteLater()
        delegate = RichTextDelegate()
        model = QtGui.QStandardItemModel()
        model.appendRow(QtGui.QStandardItem("x"))
        index = model.index(0, 0)
        model.setData(index, r"$\Delta$ map", HTML_ROLE)
        option = QtWidgets.QStyleOptionViewItem()
        option.font = QtWidgets.QApplication.font()
        self.assertEqual(delegate._document(model.data(index, HTML_ROLE), option).toPlainText(), "Δ map")


if __name__ == "__main__":
    unittest.main()
