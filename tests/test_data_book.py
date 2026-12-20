# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the data books (Window ▸ Open Data Book): the book itself, its formulas, its window, its plots, its tool bar
and its place in sessions."""

from __future__ import annotations

import dataclasses
import math
import os
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtGui, QtTest, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core import session  # noqa: E402
from yispm.core.databook import (DEFAULT_ROWS, ERRORS_META, ROW_NUMBERS, Column, DataBook, Sheet,  # noqa: E402
                                 cell_text, column_name, column_number, curves, header_parts, parse_cell, parse_table,
                                 plot_pairs, sheet_from_columns, sheet_text, split_header, table_text)
from yispm.core.databook import MAX_PANELS, panel_layout, panel_of, share_out, with_panels  # noqa: E402
from yispm.core.databook import BORDERS, SheetLook, sorted_order  # noqa: E402
from yispm.core import serialize  # noqa: E402
from yispm.core.units import parse_unit  # noqa: E402
from yispm.processing import book_histograms as bh  # noqa: E402
from yispm.io.general.text_columns import read_table  # noqa: E402
from yispm.processing import book_statistics  # noqa: E402
from yispm.gui import data_book as book_module  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.data_book import HEADERS, FORMULA, LONG_NAME, UNITS, DataBookWindow, PlotColumnsDialog  # noqa: E402
from yispm.gui.data_windows import SpectrumWindow, create_data_window  # noqa: E402
from yispm.gui.panels_window import PanelsWindow  # noqa: E402
from yispm.gui import export  # noqa: E402
from yispm.processing import book_formulas as bf  # noqa: E402
from yispm.processing.custom_fit import FormulaError  # noqa: E402


def flush_deletes() -> None:
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


def sheet_of(*columns: tuple[str, str, list]) -> Sheet:
    """A sheet of columns (name, role, values)."""
    sheet = Sheet(columns=[])
    for name, role, values in columns:
        column = Column(name, role)
        for row, value in enumerate(values):
            column.set_cell(row, value)
        sheet.columns.append(column)
    return sheet


# ------------------------------------------------------------------------------------------------- the book
class BookTests(unittest.TestCase):
    def test_column_names(self):
        self.assertEqual([column_name(k) for k in (0, 1, 25, 26, 27, 51, 52, 701, 702)],
                         ["A", "B", "Z", "AA", "AB", "AZ", "BA", "ZZ", "AAA"])
        for k in (0, 25, 26, 700, 18277):
            self.assertEqual(column_number(column_name(k)), k)
        self.assertEqual([column_number(t) for t in ("", "a", "A1", "É")], [-1, -1, -1, -1])

    def test_cells_typed_and_shown(self):
        self.assertEqual(parse_cell("  2.5 "), 2.5)
        self.assertEqual(parse_cell("1,5"), 1.5)                         # (a decimal comma, as many spreadsheets)
        self.assertEqual(parse_cell("1e-3"), 1e-3)
        self.assertEqual(parse_cell("inf"), math.inf)
        self.assertEqual(parse_cell("Si(111)"), "Si(111)")
        self.assertEqual(parse_cell("1,000.5"), "1,000.5")               # (not a number this program guesses)
        self.assertIsNone(parse_cell(""))
        self.assertIsNone(parse_cell("nan"))
        self.assertEqual([cell_text(v) for v in (None, 2.0, 0.1, 1 / 3, 1e20, -math.inf, "text")],
                         ["", "2", "0.1", "0.3333333333", "1e+20", "-inf", "text"])
        self.assertEqual(cell_text(1 / 3, 17), repr(1 / 3))             # (edited and copied: every digit)

    def test_tables_of_text(self):
        rows = [[1.0, None, "a"], [2.5, 1 / 3, None]]
        self.assertEqual(parse_table(table_text(rows) + "\r\n"), rows)   # (every digit kept)
        names, rest = split_header(parse_table("Bias (V)\tI [pA]\n1\t2\n3\t4\n"))
        self.assertEqual(names, ["Bias (V)", "I [pA]"])
        self.assertEqual(rest, [[1.0, 2.0], [3.0, 4.0]])
        self.assertEqual(split_header([[1.0, 2.0], [3.0, 4.0]]), (None, [[1.0, 2.0], [3.0, 4.0]]))
        self.assertEqual(split_header([["a", "b"], ["c", 1.0]])[0], None)  # (text below: no line of names)
        self.assertEqual([header_parts(t) for t in ("Bias (V)", "I [pA]", "Height", "log(Pa)")],
                         [("Bias", "V"), ("I", "pA"), ("Height", ""), ("log", "Pa")])

    def test_columns_and_rows_of_a_sheet(self):
        sheet = Sheet()
        self.assertEqual([c.header for c in sheet.columns], ["A(X)", "B(Y)"])
        self.assertEqual(sheet.rows, DEFAULT_ROWS)
        sheet.add_column()
        sheet.add_column("yerr", at=1)
        self.assertEqual([c.header for c in sheet.columns], ["A(X)", "D(yEr)", "B(Y)", "C(Y)"])
        sheet.remove_columns([1])
        self.assertEqual(sheet.new_column_name(), "D")
        column = sheet.columns[1]
        for row, value in enumerate([1.0, 2.0, 3.0]):
            column.set_cell(row, value)
        column.set_cell(5, None)                                         # (empty beyond the last: nothing kept)
        self.assertEqual(column.cells, [1.0, 2.0, 3.0])
        sheet.insert_rows(1, 2)
        self.assertEqual(column.cells, [1.0, None, None, 2.0, 3.0])
        self.assertEqual(sheet.rows, DEFAULT_ROWS + 2)
        self.assertEqual(sheet.remove_rows([1, 2, 99]), 2)
        self.assertEqual(column.cells, [1.0, 2.0, 3.0])
        np.testing.assert_array_equal(column.numbers(4), [1.0, 2.0, 3.0, np.nan])

    def test_the_x_of_each_column(self):
        sheet = sheet_of(("A", "y", []), ("B", "x", []), ("C", "y", []), ("D", "x", []), ("E", "y", []))
        self.assertEqual([sheet.x_column(k) for k in range(5)], [1, 3, 1, 1, 3])  # (on its left, else the first)
        self.assertIsNone(sheet_of(("A", "y", []), ("B", "y", [])).x_column(1))

    def test_kept_as_text(self):
        book = DataBook(name="Data book 7")
        book.sheets[0].columns[0].long_name, book.sheets[0].columns[0].units = "Bias", "mV"
        for row, value in enumerate([1.0, math.inf, "label", None, -2.5]):
            book.sheets[0].columns[1].set_cell(row, value)
        book.sheets[0].columns[1].formula = ""
        book.add_sheet("Other")
        again = DataBook.from_text(book.to_text())
        self.assertEqual(again, book)
        path = Path(tempfile.mkdtemp()) / "book.yibook"
        self.assertEqual(DataBook.read(book.write(path)), book)
        for text in ("{}", "[1, 2]", '{"format": "YiSPM data book", "format_version": 99, "sheets": []}', "not json",
                     '{"format": "YiSPM data book", "sheets": [{"columns": [{"name": "1"}]}]}'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                DataBook.from_text(text)


class PlotTests(unittest.TestCase):
    def sheet(self) -> Sheet:
        sheet = sheet_of(("A", "x", [-10.0, 0.0, 10.0, None, 20.0]), ("B", "y", [-5.0, 0.0, 6.0, 9.0, None]),
                         ("C", "y", [None, 0.5, None, 0.7, 0.8]), ("D", "yerr", [0.1, 0.1, 0.1]),
                         ("E", "x", [1.0, 2.0, 3.0]), ("F", "y", [4.0, 5.0, 6.0]))
        sheet.columns[0].long_name, sheet.columns[0].units = "Bias", "mV"
        sheet.columns[1].long_name, sheet.columns[1].units = "Current", "pA"
        sheet.columns[4].units = "nm"
        return sheet

    def test_which_columns_are_plotted(self):
        sheet = self.sheet()
        self.assertEqual(plot_pairs(sheet, [1, 2]), [(0, 1), (0, 2)])                   # (each Y with its X)
        self.assertEqual(plot_pairs(sheet, [5]), [(4, 5)])
        self.assertEqual(plot_pairs(sheet, [4, 1]), [(4, 1)])          # an X chosen with them: theirs
        self.assertEqual(plot_pairs(sheet, [0, 3]), [])                # (an X and errors: no curve)
        self.assertEqual(plot_pairs(sheet, [1], x=ROW_NUMBERS), [(ROW_NUMBERS, 1)])
        self.assertEqual(plot_pairs(sheet_of(("A", "y", [1.0])), [0]), [(ROW_NUMBERS, 0)])

    def test_curves_in_si_units(self):
        sheet = self.sheet()
        [dataset] = curves("Data book 1", sheet, plot_pairs(sheet, [1, 2]))
        self.assertIsInstance(dataset.x.values, np.ndarray)
        self.assertEqual((dataset.x.name, dataset.x.unit), ("Bias", "V"))
        np.testing.assert_allclose(dataset.x.values, [-0.01, 0.0, 0.01])  # (the row without X left out; B ends there)
        current, other = dataset.channels
        self.assertEqual((current.name, current.unit), ("Current", "A"))
        np.testing.assert_allclose(current.data, [-5e-12, 0.0, 6e-12])
        self.assertIsNone(current.x)
        self.assertEqual((other.name, other.unit), ("C", ""))            # (no long name: its short name)
        np.testing.assert_allclose(other.data, [0.5, np.nan, 0.8])       # (from its first value; a gap)
        np.testing.assert_allclose(other.x, [0.0, 0.01, 0.02])           # (its own X values)
        self.assertEqual(current.meta["Column"], "B(Y)")
        self.assertEqual(dataset.name, "Data book 1 (Sheet1: B, C)")
        self.assertEqual(dataset.source_format, "Data book")

    def test_x_in_other_units_and_rows(self):
        sheet = self.sheet()
        datasets = curves("Book", sheet, [(0, 1), (4, 5)])
        self.assertEqual([d.x.unit for d in datasets], ["V", "m"])     # one window for each unit of X
        np.testing.assert_allclose(datasets[1].x.values, [1e-9, 2e-9, 3e-9])
        [part] = curves("Book", sheet, [(0, 1)], rows=(1, 2))
        np.testing.assert_allclose(part.channels[0].data, [0.0, 6e-12])
        [rows] = curves("Book", sheet, [(ROW_NUMBERS, 5)])
        self.assertEqual((rows.x.name, rows.x.unit), ("Row", ""))
        np.testing.assert_allclose(rows.x.values, [1, 2, 3])
        self.assertEqual(curves("Book", sheet, [(0, 3 + 0)], rows=(4, 4)), [])  # (no value there: nothing)

    def test_error_columns(self):
        sheet = sheet_of(("A", "x", [1.0, 2.0, 3.0, 4.0]), ("B", "y", [None, 2.0, 4.0, 6.0]),
                         ("C", "yerr", [0.1, -0.2, 0.3, 0.4]), ("D", "y", [1.0, 1.0, 1.0, 1.0]),
                         ("E", "x", [1.0]), ("F", "yerr", [9.0]))
        sheet.columns[1].units, sheet.columns[2].units = "pA", ""
        self.assertEqual([sheet.error_column(k) for k in (1, 3)], [2, None])  # (the next X or Y ends the search)
        [dataset] = curves("Book", sheet, plot_pairs(sheet, [1, 3]))
        current, other = dataset.channels                                 # (no channel more: errors on the curve)
        np.testing.assert_allclose(current.meta[ERRORS_META], [2e-13, 3e-13, 4e-13])  # its points, its unit, ± ≥ 0
        self.assertEqual(current.meta["Error bars"], "C(yEr)")
        self.assertNotIn(ERRORS_META, other.meta)
        sheet.columns[2].units = "fA"                                     # (its own units)
        np.testing.assert_allclose(curves("Book", sheet, [(0, 1)])[0].channels[0].meta[ERRORS_META], [2e-16, 3e-16, 4e-16])
        self.assertNotIn(ERRORS_META, curves("Book", sheet, [(0, 1)], errors=False)[0].channels[0].meta)

    def test_tables_and_text_files(self):
        sheet = sheet_from_columns("IV", ["Bias (mV)", "I [pA]", "note"], [[1.0, 2.0, "a"], [2.0, None, "b, c"]],
                                   x_columns=(0,))
        self.assertEqual([(c.header, c.long_name, c.units) for c in sheet.columns],
                         [("A(X)", "Bias", "mV"), ("B(Y)", "I", "pA"), ("C(Y)", "note", "")])
        self.assertEqual(sheet.rows, DEFAULT_ROWS)
        self.assertEqual(sheet_text(sheet), 'Bias (mV),I (pA),note\n1,2,a\n2,,"b, c"\n')  # (CSV: quoted)
        self.assertEqual(sheet_text(sheet, "\t").splitlines()[1], "1\t2\ta")
        units = sheet_from_columns("U", ["Gate", "n"], [[1.0, 2.0]], units=["(V)", "[cm-2]"])
        self.assertEqual([(c.long_name, c.units) for c in units.columns], [("Gate", "V"), ("n", "cm-2")])
        table = read_table("# sample 3\nGate;Density\nV;A\n1,5;2,0\n2,5;3,0\n3,5;4,5\n".encode("utf-8"))
        self.assertEqual((table.names, table.units), (["Gate", "Density"], ["V", "A"]))
        np.testing.assert_allclose(table.values, [[1.5, 2.0], [2.5, 3.0], [3.5, 4.5]])  # (a decimal comma)
        self.assertIn("semicolons", table.description)

    def test_copies_of_a_sheet(self):
        sheet = sheet_of(("A", "x", [1.0, 2.0]))
        copy = sheet.copy()
        copy.columns[0].set_cell(0, 9.0)
        copy.columns[0].long_name = "changed"
        copy.add_column()
        self.assertEqual((sheet.columns[0].cells, sheet.columns[0].long_name, len(sheet.columns)), ([1.0, 2.0], "", 1))


# ------------------------------------------------------------------------------------------------ formulas
class FormulaTests(unittest.TestCase):
    def setUp(self):
        self.sheet = sheet_of(("A", "x", [0.0, 1.0, 2.0, 3.0]), ("B", "y", [0.0, 1.0, 4.0, 9.0]), ("C", "y", []))

    def values(self, name: str) -> list:
        return self.sheet.columns[self.sheet.index_of(name)].cells

    def test_a_formula_follows_its_columns(self):
        done = bf.set_formula(self.sheet, 2, "B*2 + 1")
        self.assertIn("computed again", done)
        self.assertEqual(self.values("C"), [1.0, 3.0, 9.0, 19.0])
        self.assertEqual(self.sheet.columns[2].formula, "B*2 + 1")
        self.sheet.columns[1].set_cell(4, 16.0)                          # B longer and changed: C follows
        self.assertEqual(bf.recalculate(self.sheet), {})
        self.assertEqual(self.values("C"), [1.0, 3.0, 9.0, 19.0, 33.0])
        self.assertEqual(bf.dependents(self.sheet, "B"), ["C"])
        self.assertEqual(bf.set_formula(self.sheet, 2, ""), "C: formula taken away (its values stay)")
        self.assertEqual(self.values("C"), [1.0, 3.0, 9.0, 19.0, 33.0])

    def test_formulas_written_as_on_paper(self):
        bf.set_formula(self.sheet, 2, "B^2 − A·2 + sqrt(B) + pi*0")
        np.testing.assert_allclose(self.values("C"), [0.0, 0.0, 14.0, 78.0])
        bf.set_formula(self.sheet, 2, "where(A > 1, 1, 0) + i")
        self.assertEqual(self.values("C"), [1.0, 2.0, 4.0, 5.0])

    def test_between_rows(self):
        for formula, expected in (("diff(B)", [None, 1.0, 3.0, 5.0]), ("shift(B, 1)", [None, 0.0, 1.0, 4.0]),
                                  ("shift(B, -1)", [1.0, 4.0, 9.0]), ("cumsum(B)", [0.0, 1.0, 5.0, 14.0]),
                                  ("deriv(B, A)", [1.0, 2.0, 4.0, 5.0]), ("integ(B, A)", [0.0, 0.5, 3.0, 9.5]),
                                  ("mean(B)", [3.5] * 4), ("sum(B) + count(B)", [18.0] * 4),
                                  ("colmax(B) - colmin(B)", [9.0] * 4), ("median(B)", [2.5] * 4)):
            with self.subTest(formula=formula):
                bf.set_formula(self.sheet, 2, formula)
                self.assertEqual(self.values("C"), expected)
        bf.set_formula(self.sheet, 2, "std(B)")
        self.assertAlmostEqual(self.values("C")[0], float(np.std([0, 1, 4, 9], ddof=1)))  # (of a sample: n − 1)

    def test_rows_of_several_columns(self):
        sheet = sheet_of(("A", "y", [1.0, 2.0, None, 4.0]), ("B", "y", [3.0, None, None, 8.0]), ("C", "y", []))
        for formula, expected in (("rowmean(A, B)", [2.0, 2.0, None, 6.0]), ("rowsum(A, B)", [4.0, 2.0, None, 12.0]),
                                  ("rowmin(A, B)", [1.0, 2.0, None, 4.0]), ("rowmax(A, B)", [3.0, 2.0, None, 8.0]),
                                  ("rowcount(A, B)", [2.0, 1.0, 0.0, 2.0])):
            with self.subTest(formula=formula):
                bf.set_formula(sheet, 2, formula)
                self.assertEqual(sheet.columns[2].cells, expected)
        bf.set_formula(sheet, 2, "rowstd(A, B)")
        self.assertAlmostEqual(sheet.columns[2].cells[0], math.sqrt(2))   # (n − 1)
        self.assertEqual(sheet.columns[2].cells[1:3], [None, None])        # (one value or none: no deviation)
        with self.assertRaises(FormulaError):
            bf.compile_formula("rowmean()", ["A"])

    def test_applied_once(self):
        done = bf.set_formula(self.sheet, 1, "B*10")                      # the column itself: once
        self.assertIn("applied once", done)
        self.assertEqual(self.values("B"), [0.0, 10.0, 40.0, 90.0])
        self.assertEqual(self.sheet.columns[1].formula, "")
        bf.set_formula(self.sheet, 2, "rand()")                           # random numbers: drawn once
        self.assertEqual(self.sheet.columns[2].formula, "")
        values = self.values("C")
        self.assertEqual(len(values), 4)
        self.assertTrue(all(0.0 <= v < 1.0 for v in values))

    def test_rows_of_a_formula(self):
        empty = Sheet()
        bf.set_formula(empty, 1, "i*0.5")                                 # nothing to follow: every row shown
        self.assertEqual(len(empty.columns[1].cells), DEFAULT_ROWS)
        bf.set_formula(self.sheet, 2, "i")                                # else as long as the sheet's values
        self.assertEqual(self.values("C"), [1.0, 2.0, 3.0, 4.0])

    def test_refused(self):
        for formula, why in (("", "Write the formula"), ("D + 1", "no column D"), ("x + 1", "unknown name x"), ("foo(A)", "unknown function"),
                             ("A.real", "'.'"), ("A[0]", "indexing"), ("__import__('os')", "unknown function"),
                             ("'x'", "only numbers"), ("shift(A)", "takes 2 values"), ("A +", "invalid syntax"),
                             ("lambda: 1", "lambda")):
            with self.subTest(formula=formula):
                with self.assertRaises(FormulaError) as caught:
                    bf.compile_formula(formula, ["A", "B", "C"])
                self.assertIn(why, str(caught.exception))
        bf.set_formula(self.sheet, 2, "B + 1")
        before = list(self.values("B"))
        with self.assertRaises(FormulaError) as caught:                   # B = C + 1 while C = B + 1: a circle
            bf.set_formula(self.sheet, 1, "C + 1")
        self.assertIn("circle", str(caught.exception))
        self.assertEqual(self.values("B"), before)                        # (nothing changed)
        self.assertEqual(self.sheet.columns[1].formula, "")

    def test_a_column_taken_away(self):
        bf.set_formula(self.sheet, 2, "B + 1")
        values = list(self.values("C"))
        self.sheet.remove_columns([1])
        errors = bf.recalculate(self.sheet)
        self.assertIn("no column B", errors["C"])
        self.assertEqual(self.values("C"), values)                        # (its values stay)


class StatisticsTests(unittest.TestCase):
    def test_statistics_of_columns(self):
        sheet = sheet_of(("A", "x", [1.0, 2.0, 3.0, 4.0]), ("B", "y", [2.0, "text", 4.0, 6.0]), ("C", "y", []))
        sheet.columns[1].long_name, sheet.columns[1].units = "Current", "pA"
        result = book_statistics.column_statistics(sheet, [1, 2], "Stats")
        self.assertEqual([c.long_name for c in result.columns],
                         ["Column", "Long Name", "Units", "N", "Missing", "Mean", "SD", "SE of mean", "Minimum",
                          "Median", "Maximum", "Range", "Sum"])
        self.assertEqual([c.designation for c in result.columns[:3]], ["label"] * 3)
        row = {c.long_name: c.cell(0) for c in result.columns}
        self.assertEqual((row["Column"], row["Long Name"], row["Units"]), ("B(Y)", "Current", "pA"))
        self.assertEqual((row["N"], row["Missing"], row["Mean"], row["Median"], row["Range"], row["Sum"]),
                         (3.0, 1.0, 4.0, 4.0, 4.0, 12.0))                # (a text: missing)
        self.assertAlmostEqual(row["SD"], 2.0)                            # (n − 1)
        self.assertAlmostEqual(row["SE of mean"], 2.0 / math.sqrt(3))
        empty = {c.long_name: c.cell(1) for c in result.columns}
        self.assertEqual((empty["N"], empty["Mean"]), (0.0, None))

    def test_statistics_of_rows_are_formulas(self):
        self.assertEqual(book_statistics.row_statistics(["B", "C"])[:2],
                         [("Mean", "rowmean(B, C)", "y"), ("SD", "rowstd(B, C)", "yerr")])


# ------------------------------------------------------------------------------------------------ the window
class BookWindowTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow(open_browser=False)
        self.main.resize(1300, 850)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        flush_deletes()

    def open_book(self) -> DataBookWindow:
        self.main.act_open_book.trigger()
        APP.processEvents()
        return self.main.active_book()

    def type_in(self, book: DataBookWindow, row: int, col: int, text: str) -> bool:
        """``text`` typed in a cell (``row``: of the values, from 0; negative: the rows above them, −HEADERS…)."""
        model = book.current_model()
        return model.setData(model.index(HEADERS + row, col), text)

    def test_window_menu_opens_numbered_books(self):
        main = self.main
        main._update_window_menu()
        self.assertIs(main.window_menu.actions()[0], main.act_open_book)  # (user's wish: first in Window)
        self.assertEqual(main.act_open_book.text(), "Open Data Book...")
        self.assertFalse(main.act_open_book.icon().isNull())
        first = self.open_book()
        self.assertEqual(first.book.name, "Data book 1")
        self.assertEqual(main.mdi.currentSubWindow().windowTitle(), "Data book 1")
        second = self.open_book()
        self.assertEqual(second.book.name, "Data book 2")
        self.assertEqual([w.widget() for w in main.data_books()], [first, second])
        self.assertEqual(main.data_windows(), [])                         # (not a window of SPM data)
        self.assertTrue(main.rename_window("Gate sweep"))
        self.assertEqual((second.book.name, main.mdi.currentSubWindow().windowTitle()), ("Gate sweep", "Gate sweep"))
        self.assertEqual(self.open_book().book.name, "Data book 3")

    def test_the_tool_bar_follows_the_active_window(self):
        main = self.main
        book = self.open_book()
        self.assertTrue(main.book_rows.shown)
        self.assertTrue(main.book_toolbar.isVisible())
        self.assertFalse(main.image_rows.shown or main.curve_rows.shown)
        self.assertFalse(main.act_book_plot.isEnabled())                 # (nothing to plot yet)
        self.type_in(book, 0, 0, "1")
        self.type_in(book, 0, 1, "2")
        for action in main.book_actions:
            self.assertEqual(action.isEnabled(), action not in (main.act_book_redo,), action.text())
        shown = [a for row in main.book_rows.used_rows() for a in row.actions() if not a.isSeparator()
                 and a is not main.book_rows.title]
        tools = [a for item in shown for a in (item.defaultWidget().menu().actions()
                                                  if isinstance(item, QtWidgets.QWidgetAction) else [item])]
        self.assertEqual(tools, main.book_actions)                       # (undo, the plots, statistics, files)
        buttons = [item.defaultWidget() for item in shown if isinstance(item, QtWidgets.QWidgetAction)]
        self.assertEqual([b.defaultAction() for b in buttons],           # (sorts, borders, fill, the waterfalls,
                         [main.book_sort_actions["sheet_up"], main.book_border_actions["all"],  # panels, histograms:
                          main.act_book_fill]                                                    # lists)
                         + [main.book_plot_actions[k] for k in ("waterfall", "panels_vertical", "histogram")])
        self.assertEqual(shown[:4], [main.act_book_undo, main.act_book_redo,  # Undo and Redo first, the text files
                                     main.act_book_import, main.act_book_export])  # right after them (user's wish)
        self.assertEqual(tools[-1], main.book_plot_actions["pyramid"])    # the plots last (user's wish)
        curves_window = main.add_data_window(curves("B", book.current_sheet(), [(0, 1)])[0])
        APP.processEvents()
        self.assertFalse(main.book_rows.shown)                            # a window of curves: its own tools
        main.mdi.setActiveSubWindow(main.data_books()[0])
        APP.processEvents()
        self.assertTrue(main.book_rows.shown)
        main.set_icon_size("Large")
        self.assertEqual(main.book_toolbar.iconSize(), QtCore.QSize(32, 32))
        for name in ("Left", "Top"):
            main.set_tool_bar_area(name)
            APP.processEvents()
            self.assertEqual(main.toolBarArea(main.book_toolbar), main_module.TOOL_BAR_AREAS[name])
        curves_window.close()

    def test_typing_in_cells(self):
        book = self.open_book()
        sheet = book.current_sheet()
        self.assertTrue(self.type_in(book, 0, 0, "1.5"))
        self.assertTrue(self.type_in(book, 1, 0, "text"))
        self.assertTrue(self.type_in(book, -HEADERS + LONG_NAME, 0, " Bias "))
        self.assertTrue(self.type_in(book, -HEADERS + UNITS, 0, "mV"))
        self.assertEqual(sheet.columns[0].cells, [1.5, "text"])
        self.assertEqual((sheet.columns[0].long_name, sheet.columns[0].units), ("Bias", "mV"))
        model = book.current_model()
        self.assertEqual(model.data(model.index(HEADERS, 0)), "1.5")
        self.assertEqual(model.headerData(0, QtCore.Qt.Orientation.Horizontal), "A(X)")
        self.assertEqual([model.headerData(k, QtCore.Qt.Orientation.Vertical) for k in range(HEADERS + 2)],
                         ["Long Name", "Units", "Comments", "F(x)=", "1", "2"])
        self.type_in(book, DEFAULT_ROWS - 1, 1, "7")                     # the last row: one more below it
        self.assertEqual(sheet.rows, DEFAULT_ROWS + 1)
        self.assertEqual(model.rowCount(), HEADERS + DEFAULT_ROWS + 1)

    def test_formulas_in_the_window(self):
        book = self.open_book()
        sheet = book.current_sheet()
        for row in range(3):
            self.type_in(book, row, 0, str(row))
            self.type_in(book, row, 1, str(row * 10))
        book.add_column()
        self.assertTrue(self.type_in(book, -HEADERS + FORMULA, 2, "B/10 + A"))  # the F(x)= row
        self.assertEqual(sheet.columns[2].cells, [0.0, 2.0, 4.0])
        self.type_in(book, 0, 1, "100")                                  # B changed: C follows
        self.assertEqual(sheet.columns[2].cells, [10.0, 2.0, 4.0])
        model = book.current_model()
        self.assertIsNotNone(model.data(model.index(HEADERS, 2), QtCore.Qt.ItemDataRole.ForegroundRole))
        self.assertFalse(self.type_in(book, -HEADERS + FORMULA, 2, "B +"))  # cannot be used: nothing changed
        self.assertEqual(sheet.columns[2].formula, "B/10 + A")
        self.assertIn("C = B +", self.main.statusBar().currentMessage())
        book._message_box.close()
        self.type_in(book, 1, 2, "5")                                    # a value typed in it: no formula
        self.assertEqual(sheet.columns[2].formula, "")
        self.assertEqual(sheet.columns[2].cells, [10.0, 5.0, 4.0])
        self.assertIn("formula taken away", self.main.statusBar().currentMessage())

    def test_paste_copy_and_clear(self):
        book = self.open_book()
        sheet = book.current_sheet()
        self.assertTrue(book.paste("Bias (mV)\tI (pA)\tdI/dV (nS)\n-10\t-5\t0.4\n0\t0\t0.5\n10\t6\t0.7\n"))
        self.assertEqual([c.header for c in sheet.columns], ["A(X)", "B(Y)", "C(Y)"])   # (a column added)
        self.assertEqual([(c.long_name, c.units) for c in sheet.columns],
                         [("Bias", "mV"), ("I", "pA"), ("dI/dV", "nS")])
        self.assertEqual(sheet.columns[2].cells, [0.4, 0.5, 0.7])
        view = book.current_view()
        view.selectColumn(1)
        text = book.copy()
        self.assertEqual(text, "I (pA)\n-5\n0\n6")
        self.assertEqual(QtWidgets.QApplication.clipboard().text(), text)
        model = book.current_model()
        view.selectionModel().select(QtCore.QItemSelection(model.index(HEADERS + 1, 0), model.index(HEADERS + 2, 1)),
                                     QtCore.QItemSelectionModel.SelectionFlag.ClearAndSelect)
        self.assertEqual(book.copy(), "0\t0\n10\t6")
        book.clear_cells()
        self.assertEqual(sheet.columns[0].cells, [-10.0])
        self.assertEqual(sheet.columns[1].cells, [-5.0])
        view.setCurrentIndex(model.index(HEADERS + 4, 1))
        view.selectionModel().select(model.index(HEADERS + 4, 1), QtCore.QItemSelectionModel.SelectionFlag.ClearAndSelect)
        book.paste("1\t2\n3\t4")                                           # from the current cell on
        self.assertEqual(sheet.columns[1].cells, [-5.0, None, None, None, 1.0, 3.0])
        self.assertEqual(sheet.columns[2].cells, [0.4, 0.5, 0.7, None, 2.0, 4.0])
        self.assertFalse(book.paste(""))

    def test_the_tables_keys(self):
        """While the table has the focus, Ctrl+C, Ctrl+V, Delete and F2 are its own (not the main window's Copy, Paste,
        Delete and Rename Window); Enter goes to the cell below."""
        book = self.open_book()
        view = book.current_view()
        for key, modifiers in ((QtCore.Qt.Key.Key_C, QtCore.Qt.KeyboardModifier.ControlModifier),
                               (QtCore.Qt.Key.Key_V, QtCore.Qt.KeyboardModifier.ControlModifier),
                               (QtCore.Qt.Key.Key_Delete, QtCore.Qt.KeyboardModifier.NoModifier),
                               (QtCore.Qt.Key.Key_F2, QtCore.Qt.KeyboardModifier.NoModifier)):
            event = QtGui.QKeyEvent(QtCore.QEvent.Type.ShortcutOverride, key, modifiers)
            event.ignore()
            QtWidgets.QApplication.sendEvent(view, event)
            self.assertTrue(event.isAccepted(), key)
        model = book.current_model()
        self.type_in(book, 0, 0, "3")
        view.setCurrentIndex(model.index(HEADERS, 0))
        QtWidgets.QApplication.sendEvent(view, QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_Return,
                                                               QtCore.Qt.KeyboardModifier.NoModifier))
        self.assertEqual(view.currentIndex().row(), HEADERS + 1)
        view.setCurrentIndex(model.index(HEADERS, 0))
        view.selectionModel().select(model.index(HEADERS, 0), QtCore.QItemSelectionModel.SelectionFlag.ClearAndSelect)
        QtWidgets.QApplication.sendEvent(view, QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_Delete,
                                                               QtCore.Qt.KeyboardModifier.NoModifier))
        self.assertEqual(book.current_sheet().columns[0].cells, [])

    def test_columns_and_rows(self):
        book = self.open_book()
        sheet = book.current_sheet()
        book.paste("1\t10\n2\t20\n3\t30")
        book.set_designation("yerr", [1])
        self.assertEqual(sheet.columns[1].header, "B(yEr)")
        book.current_view().selectColumn(1)
        book.insert_column()
        self.assertEqual([c.header for c in sheet.columns], ["A(X)", "C(Y)", "B(yEr)"])
        self.assertEqual(book.current_model().columnCount(), 3)
        book.fill_column("rows", [1])
        self.assertEqual(sheet.columns[1].cells, [1.0, 2.0, 3.0])
        self.assertEqual(book.delete_columns([0, 1, 2]), 2)              # (a sheet keeps one column)
        self.assertEqual([c.name for c in sheet.columns], ["A"])
        book.add_column()
        model = book.current_model()
        book.current_view().selectionModel().select(
            QtCore.QItemSelection(model.index(HEADERS + 1, 0), model.index(HEADERS + 2, 0)),
            QtCore.QItemSelectionModel.SelectionFlag.ClearAndSelect)
        self.assertEqual(book.insert_rows(), 2)
        self.assertEqual(sheet.columns[0].cells, [1.0, None, None, 2.0, 3.0])
        self.assertEqual(book.delete_rows(), 2)
        self.assertEqual(sheet.columns[0].cells, [1.0, 2.0, 3.0])
        rows = sheet.rows
        book.add_rows()
        self.assertEqual(book.current_model().rowCount(), HEADERS + rows + book_module.ADD_ROWS)
        self.assertTrue(book.apply_properties(0, " Gate ", "V", "swept", "x", "i*2"))
        self.assertEqual((sheet.columns[0].long_name, sheet.columns[0].units, sheet.columns[0].comments),
                         ("Gate", "V", "swept"))
        self.assertEqual(sheet.columns[0].formula, "i*2")
        menu = book.menu()                                              # (the right click's menu)
        texts = [a.text() for a in menu.actions() if not a.isSeparator()]
        for text in ("Plot", "Statistics on Columns", "Statistics on Rows", "Set As", "Set Column Values...",
                     "Fill Column With", "Column Properties...", "Add Column", "Insert Column", "Delete Column",
                     "Insert Rows", "Delete Rows", "Undo", "Redo", "Copy", "Paste", "Clear", "Import Text Files...",
                     "Export Sheet as Text..."):
            self.assertIn(text, texts)
        plots = next(a for a in menu.actions() if a.text() == "Plot").menu()
        self.assertEqual([a.text() for a in plots.actions() if not a.isSeparator()],
                         ["XY plot", "Scatter plot", "Line + Symbol plot", "Column plot", "Several curves", "Panels",
                          "Histograms", "Choose Columns to Plot..."])
        lists = {a.text(): [b.text() for b in a.menu().actions()] for a in plots.actions() if a.menu() is not None}
        self.assertEqual(lists["Several curves"][0], "Double-Y")
        self.assertEqual(lists["Panels"][-1], "Stack...")                 # (it asks for the rows and columns)
        self.assertEqual(len(lists["Histograms"]), 9)
        menu.deleteLater()

    def test_dialogs_of_a_column(self):
        book = self.open_book()
        book.paste("1\t2\n3\t4")
        sheet = book.current_sheet()
        dialog = book_module.ColumnValuesDialog(sheet, 1, book)
        try:
            dialog.edit.setText("A +")
            self.assertIn("syntax", dialog.message.text())               # (checked as it is typed)
            dialog.accept()
            self.assertEqual(sheet.columns[1].cells, [2.0, 4.0])          # (not used: the dialog stays)
            dialog.edit.clear()
            dialog.columns.itemDoubleClicked.emit(dialog.columns.item(0))  # (a double click: into the formula)
            dialog.edit.insert("*10")
            self.assertEqual(dialog.edit.text(), "A*10")
            self.assertIn("can be used", dialog.message.text())
            dialog.accept()
            self.assertEqual(dialog.result(), QtWidgets.QDialog.DialogCode.Accepted)
            self.assertEqual((sheet.columns[1].cells, sheet.columns[1].formula), ([10.0, 30.0], "A*10"))
            self.assertIn("B = A*10", self.main.statusBar().currentMessage())
        finally:
            dialog.deleteLater()
        properties = book_module.ColumnPropertiesDialog(sheet.columns[1], book)
        try:
            properties.edit_units.setText("pA")
            properties.combo_role.setCurrentIndex(properties.combo_role.findData("yerr"))
            self.assertEqual(properties.values(), {"long_name": "", "units": "pA", "comments": "",
                                                   "designation": "yerr", "formula": "A*10"})
        finally:
            properties.deleteLater()

    def test_sheets(self):
        book = self.open_book()
        self.type_in(book, 0, 1, "5")
        added = book.add_sheet()
        self.assertEqual(added.name, "Sheet2")
        self.assertEqual(book.tabs.count(), 2)
        self.assertIs(book.current_sheet(), added)
        self.assertTrue(book.rename_sheet(1, "Gate"))
        self.assertFalse(book.rename_sheet(1, "Sheet1"))                  # (the name of another sheet)
        self.assertEqual(book.tabs.tabText(1), "Gate")
        copy = book.duplicate_sheet(0)
        self.assertEqual((copy.name, copy.columns[1].cells), ("Sheet1 copy", [5.0]))
        self.assertIsNot(copy.columns[1], book.book.sheets[0].columns[1])
        self.assertEqual([s.name for s in book.book.sheets], ["Sheet1", "Sheet1 copy", "Gate"])
        self.assertTrue(book.delete_sheet(1))
        self.assertTrue(book.delete_sheet(0))
        self.assertFalse(book.delete_sheet(0))                            # (the last one stays)
        self.assertEqual([s.name for s in book.book.sheets], ["Gate"])
        self.assertTrue(book.tabs.property("yispm_tr_keep"))              # (its names: data, never translated)

    def test_xy_plot(self):
        main = self.main
        book = self.open_book()
        book.paste("Bias (mV)\tI (pA)\tdI/dV (nS)\n-10\t-5\t0.4\n0\t0\t0.5\n10\t6\t0.7\n")
        view, model = book.current_view(), book.current_model()
        view.selectionModel().select(QtCore.QItemSelection(model.index(0, 1), model.index(0, 2)),
                                     QtCore.QItemSelectionModel.SelectionFlag.ClearAndSelect
                                     | QtCore.QItemSelectionModel.SelectionFlag.Columns)
        before = len(main.data_windows())
        main.act_book_plot.trigger()
        APP.processEvents()
        new = [w.widget() for w in main.data_windows()[before:]]
        self.assertEqual(len(new), 1)
        self.assertIsInstance(new[0], SpectrumWindow)
        dataset = new[0].dataset
        self.assertEqual((dataset.x.name, dataset.x.unit), ("Bias", "V"))
        np.testing.assert_allclose(dataset.x.values, [-0.01, 0.0, 0.01])
        self.assertEqual([(c.name, c.unit) for c in dataset.channels], [("I", "A"), ("dI/dV", "S")])
        np.testing.assert_allclose(dataset.channels[1].data, [4e-10, 5e-10, 7e-10])
        self.assertEqual([c.name for c in new[0].shown_channels()], ["I", "dI/dV"])  # every curve shown (not only dI/dV)
        self.assertIsNone(getattr(new[0].plot, "curve_style", None))      # (a line plot: the window's own look)
        self.assertIn("Plotted 2 curves", main.statusBar().currentMessage())
        main.mdi.setActiveSubWindow(main.data_books()[0])                 # the rows selected only
        view.selectionModel().select(QtCore.QItemSelection(model.index(HEADERS + 1, 1), model.index(HEADERS + 2, 1)),
                                     QtCore.QItemSelectionModel.SelectionFlag.ClearAndSelect)
        [part] = main.plot_book()
        np.testing.assert_allclose(part.channels[0].data, [0.0, 6e-12])

    def test_choose_columns_to_plot(self):
        main = self.main
        book = self.open_book()
        book.paste("1\t2\t3\n4\t5\t6\n7\t8\t9")
        book.current_view().selectColumn(0)                               # an X alone: the columns are asked

        def choose(dialog):
            self.assertEqual(dialog.combo_kind.currentData(), "lines")
            dialog.combo_kind.setCurrentIndex(dialog.combo_kind.findData("circles"))  # a scatter plot
            self.assertEqual(dialog.combo_x.currentData(), 0)
            self.assertEqual(dialog.y_columns(), [1, 2])                  # (every Y ticked at first)
            dialog.combo_x.setCurrentIndex(dialog.combo_x.findData(ROW_NUMBERS))
            dialog.list_y.item(1).setCheckState(QtCore.Qt.CheckState.Unchecked)
            dialog.spin_first.setValue(2)
            return QtWidgets.QDialog.DialogCode.Accepted

        original = PlotColumnsDialog.exec
        PlotColumnsDialog.exec = choose
        try:
            [dataset] = main.plot_book()
        finally:
            PlotColumnsDialog.exec = original
        self.assertEqual((dataset.x.name, [c.name for c in dataset.channels]), ("Row", ["C"]))
        np.testing.assert_allclose(dataset.x.values, [2, 3])
        np.testing.assert_allclose(dataset.channels[0].data, [6, 9])
        self.assertEqual(main.data_windows()[-1].widget().plot.curve_style.mode, "circles")

    def test_kept_in_sessions(self):
        main = self.main
        book = self.open_book()
        book.paste("Bias (V)\tI (A)\n1\t2\n3\t4")
        book.set_formula(1, "A*2")
        book.add_sheet()
        main.open_data_book()
        path = Path(tempfile.mkdtemp()) / "books.yisession"
        main.mdi.setActiveSubWindow(main.data_books()[0])
        saved = main.save_session_to(path)
        files = sorted(p.name for p in session.files_folder(saved).iterdir())
        self.assertEqual(files, ["01 Data book 1.yibook", "02 Data book 2.yibook"])
        loaded, errors = session.load_session(saved)
        self.assertEqual(errors, [])
        self.assertEqual([b.book.name for b in loaded.books], ["Data book 1", "Data book 2"])
        self.assertEqual([b.active for b in loaded.books], [True, False])
        self.assertEqual(loaded.books[0].state, {"sheet": 1})
        self.assertEqual(main.load_session_from(saved, close_open=True), 2)
        books = [w.widget() for w in main.data_books()]
        self.assertEqual([b.book.name for b in books], ["Data book 1", "Data book 2"])
        self.assertIs(main.active_book(), books[0])
        self.assertEqual(books[0].current_index(), 1)                    # (the sheet shown)
        first = books[0].book.sheets[0]
        self.assertEqual((first.columns[1].formula, first.columns[1].cells), ("A*2", [2.0, 6.0]))
        main.close_data_windows()
        flush_deletes()
        self.assertEqual(main.data_books(), [])

    def test_ask_before_discarding_a_book(self):
        from yispm.gui import representation
        main = self.main
        saved = representation.current()
        representation.set_current(dataclasses.replace(saved, ask_discard=True))
        asked = []
        original = main.ask_discard
        main.ask_discard = lambda widgets: asked.append([type(w).__name__ for w in widgets]) or False
        try:
            empty = self.open_book()
            main.mdi.currentSubWindow().close()                          # empty: closed without a question
            flush_deletes()
            self.assertEqual(asked, [])
            book = self.open_book()
            self.type_in(book, 0, 0, "1")
            main.mdi.currentSubWindow().close()                          # values: asked (No: it stays)
            self.assertEqual(asked, [["DataBookWindow"]])
            self.assertIn(book, [w.widget() for w in main.data_books()])
        finally:
            main.ask_discard = original
            representation.set_current(saved)
        del empty

    def test_edit_menu_on_a_book(self):
        main = self.main
        book = self.open_book()
        main._update_edit_actions()
        self.assertTrue(main.act_copy.isEnabled())
        self.assertTrue(main.act_rename_window.isEnabled())
        self.assertFalse(main.act_save_as.isEnabled())                   # (not a window of SPM data)
        book.paste("1\t2")
        book.current_view().selectColumn(0)
        main.act_copy.trigger()
        self.assertEqual(QtWidgets.QApplication.clipboard().text(), "1")



class BookToolsTests(BookWindowTests):
    """The tools of this round: error bars and kinds of plots, Undo / Redo, statistics, text files, curves sent to a
    book, the look of the table."""

    def plotted(self, book: DataBookWindow, columns: list[int], kind: str = "lines"):
        self.main.mdi.setActiveSubWindow(book.parentWidget())
        view, model = book.current_view(), book.current_model()
        view.selectionModel().select(QtCore.QItemSelection(model.index(0, columns[0]), model.index(0, columns[-1])),
                                     QtCore.QItemSelectionModel.SelectionFlag.ClearAndSelect
                                     | QtCore.QItemSelectionModel.SelectionFlag.Columns)
        before = len(self.main.data_windows())
        self.main.plot_book(kind)
        APP.processEvents()
        [window] = self.main.data_windows()[before:]
        return window.widget()

    def test_error_bars_and_kinds_of_plots(self):
        book = self.open_book()
        book.paste("Bias (mV)\tI (pA)\tdI (pA)\n-10\t-5\t1\n0\t0\t0.5\n10\t6\t0.9\n")
        book.set_designation("yerr", [2])
        window = self.plotted(book, [1], "lines_circles")
        self.assertEqual([c.name for c in window.dataset.channels], ["I"])  # (the errors: on the curve)
        style = window.plot.curve_style
        self.assertEqual((style.mode, style.lines[0].errors), ("lines_circles", "data"))
        item = window.plot.getPlotItem().listDataItems()[0]
        np.testing.assert_allclose(item.data_errors, [1e-12, 0.5e-12, 0.9e-12])
        bars = [e for e in window.plot._style_extras if type(e).__name__ == "ErrorBarItem"]
        self.assertEqual(len(bars), 1)                                    # the error bars drawn
        window.apply_curve_step({"step": "derivative"})                    # processed: not the errors of its values
        self.assertIsNone(window.plot.getPlotItem().listDataItems()[0].data_errors)
        dataset, _state = window.processed_dataset()
        self.assertNotIn(ERRORS_META, dataset.channels[0].meta)
        self.main.mdi.setActiveSubWindow(self.main.data_books()[0])
        for kind in ("circles", "bars"):
            with self.subTest(kind=kind):
                self.assertEqual(self.plotted(book, [1], kind).plot.curve_style.mode, kind)

    def test_undo_and_redo(self):
        book = self.open_book()
        sheet = lambda: book.current_sheet()  # noqa: E731 (the sheets are new ones after Undo)
        self.assertFalse(book.can_undo())
        self.type_in(book, 0, 0, "1")
        self.type_in(book, 0, 0, "1")                                     # (the same value: nothing to undo)
        self.type_in(book, 1, 0, "2")
        book.paste("Bias (V)\tI (A)\n5\t6")
        book.set_formula(1, "A*10")
        book.add_sheet()
        self.assertEqual(len(book._undo), 5)
        book.tabs.setCurrentIndex(0)
        self.assertTrue(book.undo())                                     # the sheet added
        self.assertEqual(len(book.book.sheets), 1)
        self.assertIn("Undone: Sheet2 added", self.main.statusBar().currentMessage())
        self.assertTrue(book.undo())                                     # the formula
        self.assertEqual((sheet().columns[1].formula, sheet().columns[1].cells), ("", [6.0]))
        self.assertTrue(book.undo())                                     # the paste
        self.assertEqual((sheet().columns[0].cells, sheet().columns[0].long_name), ([1.0, 2.0], ""))
        self.assertTrue(book.redo())
        self.assertEqual((sheet().columns[0].cells, sheet().columns[0].long_name), ([5.0, 2.0], "Bias"))
        self.assertEqual(book.current_model().rowCount(), HEADERS + sheet().rows)  # (the views made again)
        while book.can_undo():
            book.undo()
        self.assertEqual(sheet().columns[0].cells, [])
        self.assertFalse(book.undo())
        self.type_in(book, 0, 0, "7")                                     # a change: nothing to redo any more
        self.assertFalse(book.can_redo())
        view = book.current_view()                                       # Ctrl+Z in the table; Process ▸ Undo
        view.setFocus()
        event = QtGui.QKeyEvent(QtCore.QEvent.Type.ShortcutOverride, QtCore.Qt.Key.Key_Z,
                                QtCore.Qt.KeyboardModifier.ControlModifier)
        event.ignore()
        QtWidgets.QApplication.sendEvent(view, event)
        self.assertTrue(event.isAccepted())
        QtWidgets.QApplication.sendEvent(view, QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_Z,
                                                               QtCore.Qt.KeyboardModifier.ControlModifier))
        self.assertEqual(sheet().columns[0].cells, [])
        self.main.book_undo(redo=True)
        self.main.undo_process()
        self.assertEqual(sheet().columns[0].cells, [])

    def test_statistics_in_the_window(self):
        book = self.open_book()
        book.paste("x\ta\tb\n1\t2\t4\n2\t3\t5\n3\t4\t9\n")
        added = book.statistics_on_columns([1, 2])
        self.assertEqual(added.name, "Statistics of Sheet1")
        self.assertIs(book.current_sheet(), added)
        self.assertEqual([c.cell(0) for c in added.columns[3:6]], [3.0, 0.0, 3.0])  # N, missing, mean of a
        book.tabs.setCurrentIndex(0)
        columns = book.statistics_on_rows([1, 2])
        sheet = book.current_sheet()
        self.assertEqual([(c.long_name, c.designation, c.formula) for c in columns[:2]],
                         [("Mean", "y", "rowmean(B, C)"), ("SD", "yerr", "rowstd(B, C)")])
        self.assertEqual(columns[0].cells, [3.0, 4.0, 6.5])
        self.type_in(book, 2, 2, "11")                                    # they follow the values
        self.assertEqual(columns[0].cells, [3.0, 4.0, 7.5])
        self.assertEqual(sheet.error_column(sheet.index_of(columns[0].name)), sheet.index_of(columns[1].name))
        self.assertEqual(book.statistics_on_rows([1]), [])                # (two columns at least)
        self.assertIsNone(book.statistics_on_columns([0, 99][1:]))        # (no column of numbers)

    def test_text_files(self):
        folder = Path(tempfile.mkdtemp())
        (folder / "iv.csv").write_text("# measured at 4 K\nBias (mV),Current (pA)\n-10,-5\n0,0\n10,6\n20,13\n",
                                       encoding="utf-8")
        (folder / "gate.txt").write_text("Gate\tDensity\nV\tA\n1,5\t2,0\n2,5\t3,0\n3,5\t4,5\n", encoding="utf-8")
        (folder / "picture.dat").write_bytes(bytes(range(256)))
        book = self.open_book()
        made = book.import_files([folder / "iv.csv", folder / "gate.txt", folder / "picture.dat"])
        book._message_box.close()
        self.assertEqual([s.name for s in made], ["iv", "gate"])
        self.assertEqual([s.name for s in book.book.sheets], ["iv", "gate"])  # (the empty sheet of a new book replaced)
        iv = book.book.sheets[0]
        self.assertEqual([(c.header, c.long_name, c.units) for c in iv.columns],
                         [("A(X)", "Bias", "mV"), ("B(Y)", "Current", "pA")])
        self.assertEqual(iv.columns[1].cells, [-5.0, 0.0, 6.0, 13.0])
        self.assertEqual(book.book.sheets[1].columns[0].cells, [1.5, 2.5, 3.5])
        self.assertIn("not imported: picture.dat", self.main.statusBar().currentMessage())
        book.undo()                                                      # (one change for Undo)
        self.assertEqual([s.name for s in book.book.sheets], ["Sheet1"])
        book.redo()
        book.tabs.setCurrentIndex(0)
        path = book.export_sheet(folder / "out.csv")
        self.assertEqual(path.read_text(encoding="utf-8").splitlines(),
                         ["Bias (mV),Current (pA)", "-10,-5", "0,0", "10,6", "20,13"])
        tabbed = book.export_sheet(folder / "out.txt").read_text(encoding="utf-8")
        self.assertEqual(tabbed.splitlines()[1], "-10\t-5")
        again = book.import_files([folder / "out.csv"])                  # (the same names: a free one)
        self.assertEqual(again[0].name, "out")
        self.assertEqual(again[0].columns[1].cells, iv.columns[1].cells)

    def test_send_curves_to_a_book(self):
        main = self.main
        book = self.open_book()
        book.paste("Bias (mV)\tI (pA)\tdI/dV (nS)\n-10\t-5\t0.4\n0\t0\t0.5\n10\t6\t0.7\n")
        window = self.plotted(book, [1, 2])
        window.apply_curve_step({"step": "smooth"})                       # as plotted: processed
        main.mdi.setActiveSubWindow(window.parentWidget())
        main._update_curve_actions()
        self.assertTrue(main.act_curves_to_book.isEnabled())
        self.assertIn(main.act_curves_to_book, [a for row in main.curve_rows.rows for a in row.actions()])
        target = main.send_curves_to_book()
        self.assertIs(target, book)                                       # (the book used last: a new sheet)
        sheet = book.current_sheet()
        self.assertEqual([(c.header, c.units) for c in sheet.columns[:2]], [("A(X)", "mV"), ("B(Y)", "pA")])
        self.assertTrue(sheet.columns[2].units.endswith("S"))            # (in the unit that suits the values)
        np.testing.assert_allclose(sheet.columns[0].numbers(), [-10, 0, 10])
        factor = parse_unit(sheet.columns[2].units)[0]
        np.testing.assert_allclose(sheet.columns[2].numbers() * factor, window.curve(window.shown_channels()[1])[1])
        self.assertIs(main.active_book(), book)
        for window_ in main.data_books():                                # no book open: a new one
            window_.close()
        flush_deletes()
        main.mdi.setActiveSubWindow(window.parentWidget())
        fresh = main.send_curves_to_book()
        self.assertEqual([s.name for s in fresh.book.sheets], [window.dataset.name])
        self.assertEqual(fresh.book.name, "Data book 2")

    def test_the_look_of_the_table(self):
        """Every line of the table alike (user's wish) — between the cells, around the column headers, the row numbers
        and the corner: one pixel of one colour (darker than the style's, in both themes) —, the + button right after
        the last tab of the sheets."""
        book = self.open_book()
        book.paste("1\t2\n3\t4")
        frame = self.main.data_books()[0]
        frame.resize(600, 500)
        for _ in range(4):
            APP.processEvents()
        view = book.current_view()
        self.assertFalse(view.showGrid())                                 # (drawn by the view itself)
        self.assertEqual(view.frameShape(), QtWidgets.QFrame.Shape.NoFrame)
        palette = view.palette()
        base, text = (palette.color(QtGui.QPalette.ColorRole.Base), palette.color(QtGui.QPalette.ColorRole.Text))
        grid = view.grid_colour()
        self.assertLess(abs(grid.lightnessF() - (base.lightnessF() + 0.4 * (text.lightnessF() - base.lightnessF()))),
                        0.05)
        across, down = view.horizontalHeader(), view.verticalHeader()
        self.assertIsInstance(across, book_module.SheetHeader)
        self.assertIsInstance(down, book_module.SheetHeader)
        width, height = across.sectionSize(0), down.sectionSize(0)

        def colour(widget, x, y):
            return widget.grab().toImage().pixelColor(x, y).name()

        line = grid.name()
        self.assertEqual(colour(view.viewport(), width - 1, height // 2), line)          # between cells
        self.assertEqual(colour(view.viewport(), width // 2, height - 1), line)
        self.assertEqual(colour(across, width - 1, across.height() // 2), line)          # between column headers
        self.assertEqual(colour(across, width // 2, across.height() - 1), line)          # above the cells
        self.assertEqual(colour(across, width // 2, 0), line)                            # (the outer line)
        self.assertEqual(colour(down, down.width() - 1, height // 2), line)              # left of the cells
        self.assertEqual(colour(down, down.width() // 2, height - 1), line)              # between row numbers
        self.assertEqual(colour(down, 0, height // 2), line)
        corner = view.corner
        self.assertEqual(corner.geometry().size(), QtCore.QSize(down.width(), across.height()))
        self.assertEqual(colour(corner, corner.width() - 1, corner.height() // 2), line)
        self.assertEqual(colour(corner, corner.width() // 2, corner.height() - 1), line)
        view.clearSelection()                                            # (the current cell below: no shade there)
        view.setCurrentIndex(book.current_model().index(HEADERS + 1, 1))
        tinted = colour(view.viewport(), 1, 1)                           # (the rows above the values: edge to edge)
        self.assertEqual(tinted, colour(view.viewport(), width // 2, height // 2))
        self.assertEqual(colour(down, 1, 1), tinted)                     # (their names tinted alike)
        self.assertFalse(book.tabs.drawBase())                            # (no empty box beside the tabs)
        self.assertEqual(book.tabs.width(), book.tabs.tabRect(0).width())  # + right after the last tab
        self.assertLessEqual(book.add_button.x() - book.tabs.geometry().right(), 4)
        book.add_sheet()
        for _ in range(4):
            APP.processEvents()
        self.assertEqual(book.tabs.width(), book.tabs.tabRect(0).width() + book.tabs.tabRect(1).width())
        self.assertLessEqual(book.add_button.x() - book.tabs.geometry().right(), 4)


# ------------------------------------------------------------------------- histograms, panels, the plots' looks
def numbers_sheet() -> Sheet:
    """A, B in nm (normal values), C in V; D: an X column."""
    rng = np.random.default_rng(7)
    sheet = Sheet(name="Sheet1", columns=[])
    for name, mean, units in (("Height", 5.0, "nm"), ("Width", 7.0, "nm"), ("Bias", 0.5, "V")):
        column = sheet.add_column("y")
        column.long_name, column.units = name, units
        column.set_numbers(rng.normal(mean, 1.0, 80))
    sheet.add_column("x").set_numbers(np.arange(80.0))
    return sheet


class HistogramTests(unittest.TestCase):
    def test_round_bins_shared_by_the_columns(self):
        self.assertEqual([bh.nice_width(w) for w in (0.37, 1.1, 2.2, 4.0, 7.0, 0.001)], [0.5, 2.0, 2.5, 5.0, 10.0, 0.001])
        values = np.random.default_rng(1).uniform(0.3, 9.7, 500)
        edges = bh.bin_edges([values[:250], values[250:]])
        width = edges[1] - edges[0]
        self.assertAlmostEqual(width, bh.nice_width(width))                   # a round width...
        np.testing.assert_allclose(edges / width, np.round(edges / width), atol=1e-9)  # ...edges on its multiples
        self.assertLessEqual(edges[0], values.min())
        self.assertGreaterEqual(edges[-1], values.max())
        wide = bh.bin_edges([np.concatenate([np.zeros(500), [1e6]])])          # (quartiles that meet, a far value)
        self.assertLessEqual(len(wide) - 1, bh.MAX_BINS + 1)
        np.testing.assert_allclose(bh.bin_edges([np.array([3.0, 3.0])]), [2.75, 3.25])  # one value: a round bin about it
        with self.assertRaises(ValueError):
            bh.bin_edges([np.array([np.nan])])
        np.testing.assert_array_equal(bh.counts(np.array([0.5, 1.0, 2.0, np.nan]), np.array([0.0, 1.0, 2.0])),
                                      [1, 2])                                 # (on an edge: the bin above it)

    def test_normal_curve_scaled_to_the_counts(self):
        values = np.random.default_rng(2).normal(10.0, 2.0, 400)
        edges = bh.bin_edges([values])
        x, y = bh.normal_curve(values, edges)
        area = float(np.sum((y[1:] + y[:-1]) / 2 * np.diff(x)))
        self.assertAlmostEqual(area / (values.size * (edges[1] - edges[0])), 1.0, places=2)
        self.assertIsNone(bh.normal_curve(np.array([1.0]), edges))

    def test_the_kinds_of_histogram_plots(self):
        sheet = numbers_sheet()
        datasets = bh.histogram_datasets("Book", sheet, [0, 1, 2], "histogram")
        self.assertEqual([d.x.unit for d in datasets], ["m", "V"])          # (one unit: shared bins)
        self.assertEqual(datasets[0].x.name, "Value")                          # (two columns of other names)
        self.assertLess(datasets[0].x.values.max(), 1e-7)                     # nm counted in metres
        self.assertEqual(sum(datasets[0].channels[0].data), 80)
        roles = lambda kind, columns=(0,): [c.meta[bh.ROLE_META] for c in  # noqa: E731
                                            bh.histogram_datasets("Book", sheet, list(columns), kind)[0].channels]
        self.assertEqual(roles("histogram_rug"), ["bars", "rug"])
        self.assertEqual(roles("histogram_probabilities"), ["bars", "cumulative"])
        self.assertEqual(roles("distribution"), ["bars", "line"])
        self.assertEqual(roles("distribution_rug"), ["line", "rug"])
        self.assertEqual(roles("histogram_labels"), ["labelled bars"])
        (one,) = bh.histogram_datasets("Book", sheet, [0], "histogram_probabilities")
        cumulative = one.channels[1]
        self.assertEqual((cumulative.unit, cumulative.data[0], cumulative.data[-1]), ("%", 0.0, 100.0))
        np.testing.assert_allclose(cumulative.x[1:] - cumulative.x[:-1], one.x.values[1] - one.x.values[0])
        (stacked,) = bh.histogram_datasets("Book", sheet, [0, 1], "histogram_stacked")
        self.assertEqual([c.name for c in stacked.channels], ["Width", "Height"])  # (the highest stack first)
        np.testing.assert_allclose(stacked.channels[0].data.sum(), 160)
        (pyramid,) = bh.histogram_datasets("Book", sheet, [0, 1], "pyramid")
        left, right = pyramid.channels
        self.assertTrue(np.all(left.x <= 0) and np.all(right.x >= 0))         # to the left, to the right
        np.testing.assert_allclose(left.data, right.data)                     # (against their values' axis)
        self.assertEqual((pyramid.x.name, -left.x.sum(), right.x.sum()), ("Count", 80, 80))
        with self.assertRaises(ValueError):
            bh.histogram_datasets("Book", sheet, [0, 2], "pyramid")            # (two columns of one unit)


class PanelLayoutTests(unittest.TestCase):
    def test_curves_shared_out_and_kept_with_the_data(self):
        self.assertEqual(share_out(3, 4), [0, 1, 2])
        self.assertEqual(share_out(6, 4), [0, 0, 1, 1, 2, 3])
        self.assertEqual(share_out(0, 2), [])
        (dataset,) = curves("Book", numbers_sheet(), [(3, 0), (3, 1), (3, 2)])
        self.assertIsNone(panel_layout(dataset))
        panels = with_panels(dataset, 2, 2)
        self.assertEqual(panel_layout(panels), (2, 2, False))
        self.assertEqual([panel_of(c, 4) for c in panels.channels], [0, 1, 2])
        self.assertIsNone(panel_layout(dataset))                               # (a copy: the dataset unchanged)
        again, _extra = serialize.from_bytes(serialize.to_bytes(with_panels(dataset, 3, 1, stacked=True)))
        self.assertEqual(panel_layout(again), (3, 1, True))                    # (its files open in panels again)
        with self.assertRaises(ValueError):
            with_panels(dataset, MAX_PANELS, 2)


class PlotLookTests(unittest.TestCase):
    """The drawn settings each kind of plot opens with (:func:`.data_book.plot_state`)."""

    def style(self, dataset, kind, panel: str = "0"):
        from yispm.gui.curve_style import CurveStyle
        return CurveStyle.from_dict(book_module.plot_state(dataset, kind)["curve_styles"][panel])

    def test_several_curves_in_one_graph(self):
        (dataset,) = curves("Book", numbers_sheet(), [(3, 0), (3, 1)])
        style = self.style(dataset, "double_y")
        self.assertEqual([style.lines.get(k, None) and style.lines[k].axis for k in (0, 1)], [None, "right"])
        style = self.style(dataset, "waterfall")
        width = 79.0                                                           # (X: 0 … 79)
        self.assertAlmostEqual(style.stack_x, book_module.WATERFALL_X * width / 2)
        self.assertGreater(style.stack_y, 0)
        self.assertEqual(style.colour_by, "")
        self.assertEqual((self.style(dataset, "waterfall_y").colour_by, self.style(dataset, "waterfall_y").colour_map),
                         ("value", book_module.WATERFALL_PALETTE))
        self.assertEqual(self.style(dataset, "waterfall_z").colour_by, "curve")
        stacked = self.style(dataset, "stacked_lines")
        tallest = max(np.ptp(c.data) for c in dataset.channels)
        self.assertEqual(stacked.stack_x, 0.0)
        self.assertAlmostEqual(stacked.stack_y, book_module.STACK_GAP * tallest)
        self.assertEqual(book_module.plot_state(dataset, "lines"), {"shown": [True, True]})  # (the window's own look)

    def test_histograms(self):
        sheet = numbers_sheet()
        (two,) = bh.histogram_datasets("Book", sheet, [0, 1], "histogram")
        style = self.style(two, "histogram")
        self.assertEqual(style.bar_width, 1.0)
        self.assertEqual([(style.lines[k].mode, style.lines[k].opacity) for k in (0, 1)],
                         [("bars", book_module.OVERLAP_OPACITY)] * 2)          # (over one another: half transparent)
        (labels,) = bh.histogram_datasets("Book", sheet, [0], "histogram_labels")
        self.assertTrue(self.style(labels, "histogram_labels").lines[0].labels)
        (probabilities,) = bh.histogram_datasets("Book", sheet, [0], "histogram_probabilities")
        line = self.style(probabilities, "histogram_probabilities").lines[1]
        self.assertEqual((line.mode, line.axis), ("lines", "right"))
        (pyramid,) = bh.histogram_datasets("Book", sheet, [0, 1], "pyramid")
        style = self.style(pyramid, "pyramid")
        self.assertEqual([style.lines[k].mode for k in (0, 1)], ["hbars", "hbars"])
        self.assertTrue(style.axes["bottom"].unsigned)                        # (the counts: positive both sides)
        panels = with_panels(two, 2, 1, stacked=True)
        state = book_module.plot_state(panels, "histogram_panels")
        self.assertEqual(sorted(state["curve_styles"]), ["0", "1"])            # each panel its own look...
        for key in ("0", "1"):                                                 # ...its curve numbered 0 in it
            look = self.style(panels, "histogram_panels", key)
            self.assertEqual((sorted(look.lines), look.lines[0].mode, look.lines[0].opacity), ([0], "bars", 1.0))


class MorePlotsTests(unittest.TestCase):
    """The plots of several curves, panels and histograms from the Data book tool bar (the helpers of the book's window
    tests, not their tests again)."""

    setUp, tearDown, open_book = BookWindowTests.setUp, BookWindowTests.tearDown, BookWindowTests.open_book
    plotted = BookToolsTests.plotted

    TABLE = ("Bias (V)\tA (nS)\tB (nS)\tC (nS)\n" + "".join(f"{v}\t{v * v}\t{v + 1}\t{2 - v}\n"
                                                              for v in np.linspace(-1, 1, 21)))

    def filled_book(self) -> DataBookWindow:
        book = self.open_book()
        book.paste(self.TABLE)
        return book

    def test_several_curves_from_the_tool_bar(self):
        book = self.filled_book()
        window = self.plotted(book, [1, 2, 3], "double_y")
        self.assertIsNotNone(window.plot._y2)                                 # B and C: the second axis
        for kind in ("waterfall", "waterfall_y", "waterfall_z", "stacked_lines"):
            with self.subTest(kind=kind):
                window = self.plotted(book, [1, 2, 3], kind)
                self.assertIsInstance(window, SpectrumWindow)
                self.assertGreater(window.plot.curve_style.stack_y, 0)
                self.assertEqual(len(window.shown_channels()), 3)
        self.main.mdi.setActiveSubWindow(book.parentWidget())
        before = len(self.main.data_windows())
        model = book.current_model()
        book.current_view().selectionModel().select(model.index(0, 1), QtCore.QItemSelectionModel.SelectionFlag
                                                    .ClearAndSelect | QtCore.QItemSelectionModel.SelectionFlag.Columns)
        self.main.plot_book("double_y")                                       # one Y column: no Double-Y
        self.assertEqual(len(self.main.data_windows()), before)
        self.assertIn("two Y columns", self.main.statusBar().currentMessage())

    def test_histograms_from_the_tool_bar(self):
        book = self.filled_book()
        for kind in bh.HISTOGRAM_KINDS:
            with self.subTest(kind=kind):
                window = self.plotted(book, [0, 1, 2, 3], kind)              # (the X column selected too: left out)
                counted = {c.meta.get("Column") for c in window.dataset.channels}
                self.assertNotIn("A(X)", counted)
                self.assertIsInstance(window, PanelsWindow if kind == "histogram_panels" else SpectrumWindow)
        self.assertEqual(len(window.dataset.channels), 2)                     # (the pyramid: the first two)

    def test_panels_and_stack(self):
        book = self.filled_book()
        window = self.plotted(book, [1, 2, 3], "panels_4")
        self.assertIsInstance(window, PanelsWindow)
        self.assertEqual(len(window.panels), 4)
        self.assertEqual([len(p.getPlotItem().listDataItems()) for p in window.panels], [1, 1, 1, 0])
        self.assertEqual([name for name, *_rest in window.plotted_curves(window.panels[1])], ["B"])
        accepted = QtWidgets.QDialog.DialogCode.Accepted
        with mock.patch.object(book_module.StackDialog, "exec", return_value=accepted):
            window = self.plotted(book, [1, 2, 3], "panels_stack")         # (as it opens: a panel per curve, stacked)
        self.assertEqual((window.layout_rows, window.layout_columns, window.stacked), (3, 1, True))
        with mock.patch.object(book_module.StackDialog, "exec", return_value=QtWidgets.QDialog.DialogCode.Rejected):
            self.main.mdi.setActiveSubWindow(book.parentWidget())
            before = len(self.main.data_windows())
            self.main.plot_book("panels_stack")
            self.assertEqual(len(self.main.data_windows()), before)           # (cancelled)
        dialog = book_module.StackDialog(5)
        dialog.spin_columns.setValue(2)
        self.assertFalse(dialog.chk_shared.isEnabled())                       # (two columns: apart)
        self.assertEqual(dialog.layout_chosen(), (5, 2, False))
        self.assertEqual(dialog.spin_rows.maximum(), MAX_PANELS // 2)
        dialog.deleteLater()

    def test_the_plot_window_offers_every_kind(self):
        book = self.filled_book()
        dialog = book_module.PlotColumnsDialog(book.current_sheet(), [1], book, "histogram")
        kinds = [dialog.combo_kind.itemData(k) for k in range(dialog.combo_kind.count())]
        self.assertEqual([k for k in kinds if k], list(book_module.ALL_PLOTS))
        self.assertFalse(dialog.combo_x.isEnabled())                          # histograms: no X
        dialog.combo_kind.setCurrentIndex(dialog.combo_kind.findData("waterfall"))
        self.assertTrue(dialog.combo_x.isEnabled())
        dialog.deleteLater()


class PanelsWindowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        (dataset,) = curves("Book", numbers_sheet(), [(3, 0), (3, 1), (3, 2)])
        self.dataset = dataset

    def tearDown(self):
        self.tmp.cleanup()

    def window(self, dataset) -> PanelsWindow:
        window = create_data_window(dataset)
        window.resize(900, 640)
        window.show()
        for _ in range(3):
            APP.processEvents()
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)
        return window

    def test_stacked_panels_share_their_x_axis(self):
        window = self.window(with_panels(self.dataset, 3, 1, stacked=True))
        ranges = {tuple(np.round(p.getPlotItem().vb.viewRange()[0], 9)) for p in window.panels}
        self.assertEqual(len(ranges), 1)                                      # one X range...
        self.assertEqual(len({p.getAxis("left").width() for p in window.panels}), 1)  # ...at the same place
        axes = [p.getAxis("bottom") for p in window.panels]
        self.assertEqual([a.style["showValues"] for a in axes], [False, False, True])  # the lowest one numbered
        self.assertEqual([a.label.isVisible() for a in axes], [False, False, True])
        window.panels[0].getPlotItem().vb.setXRange(10, 20, padding=0)       # a zoom: every panel follows
        APP.processEvents()
        np.testing.assert_allclose(window.panels[2].getPlotItem().vb.viewRange()[0], (10, 20))

    def test_the_panels_copied_and_saved_together(self):
        window = self.window(with_panels(self.dataset, 1, 2))
        figure = window.picture_view()
        size = figure.figure_size()
        self.assertGreater(size.width(), window.panels[0].viewport().width() * 1.9)  # (two panels side by side)
        image = figure.picture()
        self.assertEqual((image.width(), image.height()), (round(size.width() * 2), round(size.height() * 2)))
        parts, (width, height) = figure.vector_parts()
        self.assertEqual((width, height), (size.width(), size.height()))
        folder = Path(self.tmp.name)
        for fmt in (export.SVG, export.PDF) + ((export.EMF,) if sys.platform == "win32" else ()):
            path = folder / f"panels{fmt.extensions[0]}"
            message = export.save(path, fmt, window, window.active_plot(), map_only=False)
            self.assertIn("Saved the panels", message)
            self.assertGreater(path.stat().st_size, 1000)
        svg = (folder / "panels.svg").read_text(encoding="utf-8")
        self.assertIn(f'viewBox="0 0 {width} {height}"', svg)
        self.assertEqual(svg.count("translate("), sum(1 for part in parts))     # (each piece at its panel's place)

    def test_its_state_kept(self):
        window = self.window(with_panels(self.dataset, 2, 2))
        window.panels[1].getPlotItem().vb.setXRange(5, 15, padding=0)
        state = window.view_state()
        again = self.window(window.dataset)
        again.apply_view_state(state)
        APP.processEvents()
        np.testing.assert_allclose(again.panels[1].getPlotItem().vb.viewRange()[0], (5, 15))
        self.assertFalse(again.can_average())


# ------------------------------------------------------------------------------- the cells' look, sorting
class CellLookTests(unittest.TestCase):
    def test_sorting_numbers_texts_and_empty_cells(self):
        values = [3.0, "b", None, 1.0, "A", 3.0]
        self.assertEqual(sorted_order(values), [3, 0, 5, 4, 1, 2])           # numbers, texts (any case), empty last
        self.assertEqual(sorted_order(values, descending=True), [1, 4, 0, 5, 3, 2])  # texts first; equal: in order
        sheet = sheet_of(("A", "x", [2.0, 1.0, 2.0, 1.0, 3.0]), ("B", "y", [1.0, 4.0, 3.0, 2.0, 0.0]),
                         ("C", "y", ["a", "b", "c", "d", "e"]))
        sheet.sort_rows([(0, False), (1, True)])                              # by A, then B going down
        self.assertEqual(sheet.columns[0].cells, [1.0, 1.0, 2.0, 2.0, 3.0])
        self.assertEqual(sheet.columns[1].cells, [4.0, 2.0, 3.0, 1.0, 0.0])
        self.assertEqual(sheet.columns[2].cells, ["b", "d", "c", "a", "e"])  # (every column moved with the rows)
        sheet.sort_rows([(1, False)], rows=(0, 2), columns=[1])               # three rows of B alone
        self.assertEqual(sheet.columns[1].cells, [2.0, 3.0, 4.0, 1.0, 0.0])
        self.assertEqual(sheet.columns[2].cells[:3], ["b", "d", "c"])
        sheet.sort_column(2, descending=True)
        self.assertEqual(sheet.columns[2].cells, ["e", "d", "c", "b", "a"])

    def test_borders_merges_and_colours(self):
        look = SheetLook()
        self.assertTrue(look.empty())
        self.assertEqual(look.edges("frame", (0, 0, 1, 1)),
                         {("h", 0, 0), ("h", 0, 1), ("h", 2, 0), ("h", 2, 1), ("v", 0, 0), ("v", 1, 0), ("v", 0, 2),
                          ("v", 1, 2)})
        self.assertEqual(look.edges("inside", (0, 0, 1, 1)), {("h", 1, 0), ("h", 1, 1), ("v", 0, 1), ("v", 1, 1)})
        self.assertEqual(look.edges("all", (0, 0, 1, 1)), look.edges("none", (0, 0, 1, 1)))
        self.assertEqual(set(BORDERS), {"none", "left", "top", "right", "bottom", "frame", "inside_h", "inside_v",
                                        "inside", "all_h", "all_v", "all"})
        look.set_borders("none", (0, 0, 1, 1))                                # every line of the block left out...
        self.assertFalse(look.line_shown("v", 0, 1))
        look.set_borders("frame", (0, 0, 1, 1))                               # ...but its frame
        self.assertEqual(look.hidden, look.edges("inside", (0, 0, 1, 1)))
        look.set_borders("all", (0, 0, 1, 1))
        self.assertEqual(look.hidden, set())
        self.assertFalse(look.merge((2, 2, 2, 2)))                            # (one cell: nothing to merge)
        self.assertTrue(look.merge((-4, 0, -4, 2)))                           # a long name over three columns
        self.assertEqual(look.merge_at(-4, 1), (-4, 0, -4, 2))
        self.assertTrue(look.merge((-4, 1, -3, 1)))                           # (a merge it meets: given up)
        self.assertEqual(look.merges, [(-4, 1, -3, 1)])
        self.assertEqual(look.unmerge((-3, 0, -3, 5)), 1)
        look.set_fill((0, 0, 1, 0), "#ff0000")
        look.set_fill((1, 0, 1, 0), None)
        self.assertEqual(look.fills, {(0, 0): "#ff0000"})

    def test_the_look_moves_with_rows_and_columns(self):
        sheet = sheet_of(("A", "x", [1.0, 2.0, 3.0, 4.0]), ("B", "y", [5.0, 6.0, 7.0, 8.0]), ("C", "y", []))
        look = sheet.look
        look.merge((1, 0, 2, 1))
        look.merge((-4, 0, -4, 1))
        look.set_fill((3, 1, 3, 1), "#00ff00")
        look.set_borders("none", (3, 0, 3, 0))
        sheet.insert_rows(2, 2)                                               # inside the merge: it grows
        self.assertEqual(sorted(look.merges), [(-4, 0, -4, 1), (1, 0, 4, 1)])
        self.assertEqual(look.fills, {(5, 1): "#00ff00"})
        self.assertIn(("v", 5, 0), look.hidden)
        sheet.remove_rows([1, 2, 3])                                          # most of it gone: a single row left
        self.assertEqual(sorted(look.merges), [(-4, 0, -4, 1), (1, 0, 1, 1)])
        sheet.add_column("y", 0)                                              # a column before: everything right
        self.assertEqual(sorted(look.merges), [(-4, 1, -4, 2), (1, 1, 1, 2)])
        self.assertEqual(look.fills, {(2, 2): "#00ff00"})
        sheet.remove_columns([1])                                             # the merges of two columns: one left
        self.assertEqual(look.merges, [])
        copy = sheet.copy()
        copy.look.set_fill((0, 0, 0, 0), "#0000ff")
        self.assertNotIn((0, 0), sheet.look.fills)                           # (a copy: its own look)
        self.assertNotIn("look", sheet_of(("A", "x", [1.0])).to_dict())       # (no formatting: written as before)
        again = DataBook.from_text(DataBook(name="B", sheets=[sheet]).to_text()).sheets[0]
        self.assertEqual(again.look, sheet.look)
        broken = SheetLook.from_dict({"merges": [[1, 2]], "fills": [[0, 0, "red"], [1, 1, "#123456"]],
                                      "hidden": [["x", 1, 1], ["h", 2, 3]]})
        self.assertEqual((broken.merges, broken.fills, broken.hidden), ([], {(1, 1): "#123456"}, {("h", 2, 3)}))


class FormatAndSortTests(unittest.TestCase):
    """Merge Cells, Borders, Fill Colour and Sort from the Data book tool bar and the keys."""

    setUp, tearDown, open_book = BookWindowTests.setUp, BookWindowTests.tearDown, BookWindowTests.open_book

    def filled_book(self) -> DataBookWindow:
        """X: 3, 1, 2 — A: 30, 10, 20 — B: c, a, b."""
        book = self.open_book()
        book.current_view().setCurrentIndex(book.current_model().index(HEADERS, 0))
        book.paste("3\t30\tc\n1\t10\ta\n2\t20\tb\n")
        return book

    def select(self, book: DataBookWindow, top: int, left: int, bottom: int, right: int) -> None:
        """The cells (rows of the model) selected, the first one current."""
        view, model = book.current_view(), book.current_model()
        view.setCurrentIndex(model.index(top, left))
        view.selectionModel().select(QtCore.QItemSelection(model.index(top, left), model.index(bottom, right)),
                                     QtCore.QItemSelectionModel.SelectionFlag.ClearAndSelect)

    def test_merge_cells_with_ctrl_r(self):
        book = self.filled_book()
        view, sheet = book.current_view(), book.current_sheet()
        self.select(book, HEADERS, 1, HEADERS + 1, 2)                         # A1:B2 hold values
        yes = QtWidgets.QMessageBox.StandardButton.Yes
        with mock.patch.object(QtWidgets.QMessageBox, "question", return_value=yes) as asked:
            QtTest.QTest.keyClick(view, QtCore.Qt.Key.Key_R, QtCore.Qt.KeyboardModifier.ControlModifier)
        asked.assert_called_once()
        self.assertEqual(sheet.look.merges, [(0, 1, 1, 2)])
        self.assertEqual((view.rowSpan(HEADERS, 1), view.columnSpan(HEADERS, 1)), (2, 2))
        self.assertEqual([sheet.columns[1].cell(r) for r in range(3)], [30.0, None, 20.0])  # the first value kept
        self.assertIsNone(sheet.columns[2].cell(0))
        QtTest.QTest.keyClick(view, QtCore.Qt.Key.Key_R, QtCore.Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(sheet.look.merges, [])                               # merged: split again
        self.assertEqual(view.rowSpan(HEADERS, 1), 1)
        book.undo()
        book.undo()                                                           # before the merge: the values back
        sheet = book.current_sheet()
        self.assertEqual((sheet.look.merges, sheet.columns[2].cell(0)), ([], "c"))
        self.select(book, 0, 1, 0, 2)                                         # two empty long names: not asked
        with mock.patch.object(QtWidgets.QMessageBox, "question", side_effect=AssertionError("asked")):
            self.main.act_book_merge.trigger()
        self.assertEqual(book.current_sheet().look.merges, [(-4, 1, -4, 2)])
        book.current_model().insert_rows(0, 1)                                # (rows put in: the spans follow)
        self.assertEqual(book.current_view().columnSpan(0, 1), 2)

    def test_borders_and_fill_colours(self):
        book = self.filled_book()
        main, look = self.main, book.current_sheet().look
        self.assertEqual(main.book_border_actions["all"], next(iter(main.book_border_actions.values())))
        self.select(book, HEADERS, 0, HEADERS + 2, 2)
        main.book_border_actions["none"].trigger()
        main.book_border_actions["frame"].trigger()
        self.assertEqual(look.hidden, look.edges("inside", (0, 0, 2, 2)))
        self.assertFalse(book.current_view().grab().isNull())                 # (drawn without those lines)
        main.book_fill_actions[2].trigger()                                   # Green
        model = book.current_model()
        brush = model.data(model.index(HEADERS + 1, 1), QtCore.Qt.ItemDataRole.BackgroundRole)
        self.assertEqual(brush.color().name(), book_module.FILL_COLOURS["Green"])
        main.book_fill_actions[-1].trigger()                                  # No Fill
        self.assertIsNone(model.data(model.index(HEADERS + 1, 1), QtCore.Qt.ItemDataRole.BackgroundRole))

        class Chooser:  # (the colour window, answered)
            def exec(self):
                return QtWidgets.QDialog.DialogCode.Accepted

            def selectedColor(self):  # noqa: N802 (Qt name)
                return QtGui.QColor("#123456")

            def deleteLater(self):  # noqa: N802
                pass

        with mock.patch.object(book_module, "colour_dialog", return_value=Chooser()):
            self.assertTrue(main.choose_book_fill())
        self.assertEqual(book_module.fill_colour(), "#123456")               # Fill Colour gives it from now on
        self.select(book, HEADERS, 0, HEADERS, 0)
        main.act_book_fill.trigger()
        self.assertEqual(look.fills[(0, 0)], "#123456")
        menu = book.menu()
        texts = [a.text() for a in menu.actions()]
        for text in ("Sort", "Merge Cells", "Borders", "Fill Colour"):
            self.assertIn(text, texts)
        menu.deleteLater()

    def test_sorting_from_the_tool_bar(self):
        book = self.filled_book()
        main = self.main
        sheet = lambda: book.current_sheet()  # noqa: E731 (Undo: other sheets)
        book.add_column()
        book.set_formula(3, "B*2")
        self.select(book, HEADERS, 1, HEADERS, 1)                             # the current cell in A
        main.book_sort_actions["sheet_up"].trigger()
        self.assertEqual(sheet().columns[1].cells, [10.0, 20.0, 30.0])
        self.assertEqual(sheet().columns[2].cells, ["a", "b", "c"])          # the rows kept whole
        self.assertEqual(sheet().columns[3].cells, [20.0, 40.0, 60.0])       # the formula: computed again
        main.book_sort_actions["sheet_down"].trigger()
        self.assertEqual(sheet().columns[0].cells, [3.0, 2.0, 1.0])
        self.select(book, HEADERS, 0, HEADERS + 2, 0)
        main.book_sort_actions["columns_up"].trigger()                        # X alone
        self.assertEqual(sheet().columns[0].cells, [1.0, 2.0, 3.0])
        self.assertEqual(sheet().columns[1].cells, [30.0, 20.0, 10.0])
        self.select(book, HEADERS, 1, HEADERS + 1, 2)                         # two rows of A and B, by A
        main.book_sort_actions["range_up"].trigger()
        self.assertEqual(sheet().columns[1].cells, [20.0, 30.0, 10.0])
        self.assertEqual(sheet().columns[2].cells, ["b", "c", "a"])
        self.assertEqual(sheet().columns[0].cells, [1.0, 2.0, 3.0])          # (X left as it is)
        book.undo()
        self.assertEqual(sheet().columns[1].cells, [30.0, 20.0, 10.0])
        accepted = QtWidgets.QDialog.DialogCode.Accepted
        with mock.patch.object(book_module.SortDialog, "exec", return_value=accepted), \
                mock.patch.object(book_module.SortDialog, "chosen", return_value=([(2, True)], None, None)):
            main.book_sort_actions["custom"].trigger()
        self.assertEqual(sheet().columns[2].cells, ["c", "b", "a"])
        dialog = book_module.SortDialog(sheet(), [2], (0, 1), book)
        dialog.keys[1][0].setCurrentIndex(dialog.keys[1][0].findData(1))
        dialog.keys[1][1].setCurrentIndex(1)
        dialog.radio_selected_columns.setChecked(True)
        self.assertEqual(dialog.chosen(), ([(2, False), (1, True)], (0, 1), [1, 2]))  # (the keys move with them)
        dialog.deleteLater()


if __name__ == "__main__":
    unittest.main()
