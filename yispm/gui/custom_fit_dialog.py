# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Advanced process ▸ Fitting ▸ Custom defined fit of a curve window: a function written by the user.

:class:`CustomFitDialog` is the Nonlinear curve fit (:class:`.nlfit_dialog.NonlinearFitDialog`: the range bands,
the parameters, Fixed, Bounds, Initialize, 1 Iteration, Fit until converged, the results, residuals, Find X/Y, Copy
report, Create window) of a function defined in its first pages (:mod:`yispm.processing.custom_fit`):

* *Function Definition* — the functions kept (yours, then examples) with *New*, *Save*, *Delete*, *Import...* and
  *Export...* (``*.yifit`` files: a function used on another computer, or given); the name, the description and the
  formula of y (several lines: intermediate quantities), checked a moment after it is typed — shown as printed below
  it (:class:`.formula_view.FormulaView`), its parameters, or what is wrong and where; the functions and constants
  to insert;
* *Parameter Definition* — each parameter's meaning, unit (y, x, y/x...: the units of the results, the scale of its
  automatic starting value) and starting value (auto, a number, or an expression of the quantities of the data —
  peak_x, peak_fwhm, ymax − ymin... — and of the parameters above);
* *Derived Parameters* — quantities computed from the fitted parameters, with their errors (e.g. FWHM = 2.3548·w);
* *Data Selection*, *Fit Control*, *Fitted Curves*, *Residuals*, *Find X/Y*.

The bounds (Bounds tab) and Fixed (Parameters tab) are saved with the function.  A formula changed with the same
parameters keeps their values; with other parameters, new starting values are found.

Nothing has to be saved by hand: a function changed is kept among yours (under its name) as soon as it can be used —
a function of yours changed in place, one renamed or an example changed added as another —, and the function used
last comes back when the window is opened again (even after the program was closed).  *Save* keeps it at once, or
replaces a function of yours of the same name.
"""

from __future__ import annotations

import dataclasses
import html
import re
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..processing.custom_fit import (AUTO, CONSTANTS, DATA_QUANTITIES, FILE_EXTENSION, FUNCTIONS, UNIT_KINDS,
                                     CustomDefinition, DerivedDefinition, FormulaError, ParameterDefinition,
                                     build_function, check_expression, compile_formula, definitions_from_text,
                                     definitions_to_text, examples, read_definitions, write_definitions)
from ..processing.nonlinear import parameter_unit
from . import portable
from .formula_view import FormulaView
from .nlfit_dialog import MEANING, UNIT, NonlinearFitDialog, _bound_text

SETTINGS_PAGES = ("Function Definition", "Parameter Definition", "Derived Parameters", "Data Selection",
                  "Fit Control", "Fitted Curves", "Residuals", "Find X/Y")
P_NAME, P_MEANING, P_UNIT, P_START = range(4)  # columns of the Parameter Definition table
D_NAME, D_EXPRESSION, D_UNIT = range(3)         # columns of the Derived Parameters table
EDIT_DELAY = 600                                # ms after the last key: the definition checked, the function built
FILE_FILTER = f"Fit functions (*{FILE_EXTENSION})"
ERROR_COLOUR = QtGui.QColor(176, 0, 0)


class CustomFitDialog(NonlinearFitDialog):
    """Custom defined fit of a curve of a window (see the module's description)."""

    TITLES = {"custom": "Custom Defined Fit"}
    KIND = "custom"
    STORE = "customfit"

    def __init__(self, window, plot: pg.PlotWidget, parent=None, store: QtCore.QSettings | None = None):
        super().__init__(window, plot, parent, store)
        portable.list_width(self.list_pages, 165)  # (the pages: wider than the Nonlinear curve fit's)
        self.settings_tabs.setMinimumWidth(560)
        self.resize(1320, 780)
        self.layout().itemAt(0).widget().setSizes([640, 680])

    # ------------------------------------------------------------------ settings
    def _initial_function(self):
        """The function at first: the one used last (else the first example)."""
        self._defining = False      # the definition tables being filled: their changes are not the user's
        self._tabs_current = False  # the Parameters and Bounds tabs are those of the definition
        self._spare: dict[str, ParameterDefinition] = {}  # settings of the parameters taken out of the formula
        self._unstored: list[CustomDefinition] = []       # the functions saved, without settings to keep them in
        self._edit_timer = QtCore.QTimer(self, singleShot=True, interval=EDIT_DELAY)
        self._edit_timer.timeout.connect(self._definition_changed)
        try:
            stored = definitions_from_text(self._stored("definition", ""))
        except ValueError:
            stored = []
        definition = stored[0] if stored else examples()[0]
        kept_as = self._stored("kept_as", "") if stored else ""
        try:
            function = build_function(definition, strict=False)
        except FormulaError:  # (kept with a formula that cannot be used)
            definition, kept_as = examples()[0], ""
            function = build_function(definition, strict=False)
        # the function of yours this one is (None: not kept yet), and whether it was made here (renamed: the same)
        self._kept_as = kept_as if kept_as in {d.name for d in self._library()} else None
        self._own = self._kept_as is not None and self._stored("own", False, bool)
        self.definition, self._valid, self._loaded = definition, definition.copy(), definition.copy()
        return function

    def _pages(self, value) -> list[tuple[str, QtWidgets.QWidget]]:
        pages = (self._definition_page(), self._parameter_page(), self._derived_page(), self._input_tab(),
                 self._control_page(value), self._curve_tab(value), self._residual_tab(value), self._find_tab())
        return list(zip(SETTINGS_PAGES, pages))

    def _definition_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        row = QtWidgets.QHBoxLayout()
        self.combo_library = QtWidgets.QComboBox()
        self.combo_library.setPlaceholderText("(not saved)")
        self.combo_library.setToolTip("The functions saved (yours, then examples): choose one to use it")
        row.addWidget(QtWidgets.QLabel("Functions:"))
        row.addWidget(self.combo_library, 1)
        layout.addLayout(row)
        row = QtWidgets.QHBoxLayout()
        for text, tip, slot in (
                ("New", "A new function (a straight line to change)", self.new_function),
                ("Save", "Your functions are kept as you change them (formula, parameters with their bounds and "
                         "Fixed, derived parameters); Save keeps this one at once, or replaces a function of yours of "
                         "the same name", lambda: self.save_function()),
                ("Delete", "Delete the function chosen in the list (the examples stay)", lambda: self.delete_function()),
                ("Import...", f"Add the functions of a file (*{FILE_EXTENSION}) to yours",
                 lambda: self.import_functions()),
                ("Export...", f"Save the function in a file (*{FILE_EXTENSION}): to use it on another computer, or "
                              f"give it", lambda: self.export_function())):
            button = QtWidgets.QPushButton(text)
            button.setToolTip(tip)
            button.clicked.connect(slot)
            row.addWidget(button)
        row.addStretch(1)
        layout.addLayout(row)
        form = QtWidgets.QFormLayout()
        self.edit_name = QtWidgets.QLineEdit(self.definition.name)
        self.edit_name.setToolTip("The name of the function: in the results, the windows created and the list")
        self.edit_description = QtWidgets.QLineEdit(self.definition.description)
        self.edit_description.setPlaceholderText("What it describes (optional)")
        form.addRow("Name:", self.edit_name)
        form.addRow("Description:", self.edit_description)
        layout.addLayout(form)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Formula of y:"))
        row.addStretch(1)
        row.addWidget(self._insert_button(
            "Function", "Insert a function at the cursor",
            [(f"{name}({arguments})", f"{name}()", text) for name, (arguments, text) in FUNCTIONS.items()]))
        row.addWidget(self._insert_button(
            "Constant", "Insert a constant at the cursor (SI)",
            [(f"{name} = {value:.10g}", name, text) for name, (value, text) in CONSTANTS.items() if name != "π"]))
        layout.addLayout(row)
        self.edit_formula = QtWidgets.QPlainTextEdit(self.definition.formula)
        self.edit_formula.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont))
        self.edit_formula.setPlaceholderText("e.g. y0 + A*exp(-x/t)")
        self.edit_formula.setTabChangesFocus(True)
        self.edit_formula.setMinimumHeight(80)
        self.edit_formula.setMaximumHeight(150)
        self.edit_formula.setToolTip("y as a function of x, the curve's variable: every other name is a parameter "
                                     "(except the functions and constants).  Several lines: intermediate quantities "
                                     "(u = (x - xc)/w), then y = …")
        layout.addWidget(self.edit_formula)
        self.formula_view = FormulaView()
        self.formula_view.setToolTip("The formula as printed, a moment after it is typed: check how it reads")
        layout.addWidget(self.formula_view)
        self.label_check = QtWidgets.QLabel()
        self.label_check.setWordWrap(True)
        self.label_check.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.label_check)
        note = QtWidgets.QLabel(
            "+ − * / and ^ (power); comparisons (&lt; &lt;= &gt; &gt;= == !=), <i>and</i>, <i>or</i>, <i>not</i>, "
            "<i>a if condition else b</i> and <i>where(condition, a, b)</i> work point by point (a piecewise "
            "function).  Several lines: intermediate quantities, then <i>y = …</i>; <i>#</i> starts a comment.  "
            "Numbers as 1.5e-3, in SI as the curve.  Every name that is not x, a function or a constant is a "
            "parameter.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #555;")
        layout.addWidget(note)
        layout.addStretch(1)
        self._fill_library()
        return page

    def _insert_button(self, text: str, tip: str, items: list[tuple[str, str, str]]) -> QtWidgets.QToolButton:
        """A button whose menu inserts in the formula: (label, text inserted, tooltip) of each item."""
        button = QtWidgets.QToolButton()
        button.setText(text)
        button.setToolTip(tip)
        button.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QtWidgets.QMenu(button)
        menu.setToolTipsVisible(True)
        for label, inserted, item_tip in items:
            menu.addAction(label, lambda t=inserted: self._insert(t)).setToolTip(item_tip)
        button.setMenu(menu)
        return button

    def _insert(self, text: str) -> None:
        """``text`` at the cursor of the formula (a function: the cursor between its brackets)."""
        cursor = self.edit_formula.textCursor()
        cursor.insertText(text)
        if text.endswith("()"):
            cursor.movePosition(QtGui.QTextCursor.MoveOperation.Left)
        self.edit_formula.setTextCursor(cursor)
        self.edit_formula.setFocus()

    def _parameter_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        self.table_definition = QtWidgets.QTableWidget(0, 4)
        self.table_definition.setHorizontalHeaderLabels(["Parameter", "Meaning", "Unit", "Starting value"])
        self.table_definition.verticalHeader().hide()
        self.table_definition.verticalHeader().setDefaultSectionSize(24)
        self.table_definition.horizontalHeader().setStretchLastSection(True)
        self.table_definition.setMinimumHeight(150)
        self.table_definition.setToolTip("The parameters of the formula, in the order they appear in it")
        layout.addWidget(self.table_definition, 1)
        quantities = "<br>".join(f"&nbsp;&nbsp;<b>{name}</b> — {html.escape(text)}"
                                 for name, text in DATA_QUANTITIES.items())
        hint = QtWidgets.QLabel(
            "<b>Unit</b>: of the results (that of x, of y, ...), and the scale over which an automatic starting value "
            "is searched.<br><b>Starting value</b>: <b>auto</b> (a parameter entering the formula linearly — an "
            "amplitude, an offset, a slope — solved by least squares; the others searched along the scale of their "
            "unit), a number (SI), or an expression of the parameters above and of the points of the range, e.g. "
            "<i>peak_fwhm/2.355</i>:<br>" + quantities + "<br>Bounds and Fixed: the Bounds and Parameters tabs "
            "(saved with the function).")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #555;")
        layout.addWidget(hint)
        return page

    def _derived_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        self.table_derived_definition = QtWidgets.QTableWidget(0, 3)
        self.table_derived_definition.setHorizontalHeaderLabels(["Name", "Expression of the parameters", "Unit"])
        self.table_derived_definition.verticalHeader().hide()
        self.table_derived_definition.verticalHeader().setDefaultSectionSize(24)
        self.table_derived_definition.horizontalHeader().setStretchLastSection(True)
        self.table_derived_definition.setMinimumHeight(120)
        layout.addWidget(self.table_derived_definition, 1)
        row = QtWidgets.QHBoxLayout()
        add, remove = QtWidgets.QPushButton("Add"), QtWidgets.QPushButton("Remove")
        add.setToolTip("A new derived parameter: type its name and expression")
        remove.setToolTip("Remove the derived parameter selected")
        add.clicked.connect(self.add_derived)
        remove.clicked.connect(self.remove_derived)
        row.addWidget(add)
        row.addWidget(remove)
        row.addStretch(1)
        layout.addLayout(row)
        hint = QtWidgets.QLabel("Quantities computed from the fitted parameters, e.g. <i>FWHM</i> = "
                                "<i>2*sqrt(2*ln(2))*w</i>, <i>Area</i> = <i>A*w*sqrt(2*pi)</i>: their values and "
                                "standard errors (from the covariance of the parameters) among the results.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #555;")
        layout.addWidget(hint)
        return page

    def _connect_function(self) -> None:
        self.combo_library.activated.connect(self._library_chosen)
        self.edit_formula.textChanged.connect(lambda: self._edit_timer.start())
        for edit in (self.edit_name, self.edit_description):
            edit.textEdited.connect(lambda _text: self._edit_timer.start())
        self.table_definition.itemChanged.connect(self._definition_edited)
        self.table_derived_definition.itemChanged.connect(self._derived_edited)

    # ------------------------------------------------------------------ the definition tables
    def _unit_texts(self, combo: QtWidgets.QComboBox) -> None:
        """The units listed with those of the curve, e.g. "y/x (S/V)"."""
        x_unit, y_unit = self._unit()
        for index in range(combo.count()):
            kind = combo.itemData(index)
            label, unit = UNIT_KINDS[kind], parameter_unit(kind, x_unit, y_unit)
            combo.setItemText(index, f"{label} ({unit})" if unit and unit != label else label)

    def _unit_cell(self, table: QtWidgets.QTableWidget, row: int, column: int, kind: str, chosen) -> None:
        """The list of units of a cell, ``kind`` chosen (``chosen(kind)``: the user's choice).  The list already
        there is kept: one replaced lingers on the table until Qt deletes it."""
        combo = table.cellWidget(row, column)
        if not isinstance(combo, QtWidgets.QComboBox):
            combo = QtWidgets.QComboBox()
            for key in UNIT_KINDS:
                combo.addItem("", key)
            self._unit_texts(combo)  # (before it is placed: the width of the column from them)
            combo.setToolTip("The unit: that of x, of y, of y/x... of the curve fitted")
            combo.currentIndexChanged.connect(lambda _index, c=combo: chosen(c.currentData()))
            table.setCellWidget(row, column, combo)
        self._unit_texts(combo)
        combo.blockSignals(True)
        combo.setCurrentIndex(max(combo.findData(kind), 0))
        combo.blockSignals(False)

    def _fill_definition_tables(self) -> None:
        """The Parameter Definition and Derived Parameters tables as the definition says."""
        self._defining = True
        try:
            table = self.table_definition
            table.setRowCount(len(self.definition.parameters))
            for row, parameter in enumerate(self.definition.parameters):
                name = QtWidgets.QTableWidgetItem(parameter.name)
                name.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsSelectable)
                table.setItem(row, P_NAME, name)
                table.setItem(row, P_MEANING, QtWidgets.QTableWidgetItem(parameter.meaning))
                self._unit_cell(table, row, P_UNIT, parameter.kind, lambda kind, r=row: self._unit_chosen(r, kind))
                table.setItem(row, P_START, QtWidgets.QTableWidgetItem(parameter.start.strip() or AUTO))
            table.resizeColumnsToContents()
            table.setColumnWidth(P_MEANING, max(table.columnWidth(P_MEANING), 130))
            table.setColumnWidth(P_UNIT, max(table.columnWidth(P_UNIT), 120))
            derived = self.table_derived_definition
            derived.setRowCount(len(self.definition.derived))
            for row, item in enumerate(self.definition.derived):
                derived.setItem(row, D_NAME, QtWidgets.QTableWidgetItem(item.name))
                derived.setItem(row, D_EXPRESSION, QtWidgets.QTableWidgetItem(item.expression))
                self._unit_cell(derived, row, D_UNIT, item.kind, lambda kind, r=row: self._derived_unit_chosen(r, kind))
            derived.resizeColumnsToContents()
            derived.setColumnWidth(D_NAME, max(derived.columnWidth(D_NAME), 110))
            derived.setColumnWidth(D_EXPRESSION, max(derived.columnWidth(D_EXPRESSION), 220))
            derived.setColumnWidth(D_UNIT, max(derived.columnWidth(D_UNIT), 120))
        finally:
            self._defining = False
        self._mark_errors()

    def _mark_errors(self) -> None:
        """The starting values and derived parameters that cannot be used: in red, what is wrong in their tooltip."""
        names = [p.name for p in self.definition.parameters]
        self._defining = True
        try:
            for row, parameter in enumerate(self.definition.parameters):
                item = self.table_definition.item(row, P_START)
                text = parameter.start.strip()
                if item is not None:
                    error = "" if text.lower() in ("", AUTO) else \
                        check_expression(text, set(DATA_QUANTITIES) | set(names[:row]))
                    self._mark(item, error, "auto, a number (SI), or an expression of the quantities of the data and "
                                            "of the parameters above")
            for row, derived in enumerate(self.definition.derived):
                item = self.table_derived_definition.item(row, D_EXPRESSION)
                if item is not None:
                    error = check_expression(derived.expression, names) if derived.expression.strip() else ""
                    self._mark(item, error, "An expression of the parameters (and constants), e.g. 2*sqrt(2*ln(2))*w")
        finally:
            self._defining = False

    @staticmethod
    def _mark(item: QtWidgets.QTableWidgetItem, error: str, tip: str) -> None:
        item.setData(QtCore.Qt.ItemDataRole.ForegroundRole, ERROR_COLOUR if error else None)
        item.setToolTip(error or tip)

    def _definition_edited(self, item: QtWidgets.QTableWidgetItem) -> None:
        if self._defining or item.row() >= len(self.definition.parameters):
            return
        parameter = self.definition.parameters[item.row()]
        if item.column() == P_MEANING:
            parameter.meaning = item.text().strip()
            self._rebuild("cosmetic")
        elif item.column() == P_START:
            text = item.text().strip()
            parameter.start = text or AUTO
            if not text:
                self._defining = True
                item.setText(AUTO)
                self._defining = False
            self._mark_errors()
            self._rebuild("start")

    def _unit_chosen(self, row: int, kind: str) -> None:
        if self._defining or row >= len(self.definition.parameters):
            return
        self.definition.parameters[row].kind = kind
        self._rebuild("cosmetic")

    def _derived_edited(self, item: QtWidgets.QTableWidgetItem) -> None:
        if self._defining or item.row() >= len(self.definition.derived):
            return
        derived = self.definition.derived[item.row()]
        if item.column() == D_NAME:
            derived.name = item.text().strip()
        elif item.column() == D_EXPRESSION:
            derived.expression = item.text().strip()
        self._mark_errors()
        self._rebuild("cosmetic")

    def _derived_unit_chosen(self, row: int, kind: str) -> None:
        if self._defining or row >= len(self.definition.derived):
            return
        self.definition.derived[row].kind = kind
        self._rebuild("cosmetic")

    def add_derived(self) -> None:
        """Derived Parameters ▸ Add: a new row, its name to type."""
        self.definition.derived.append(DerivedDefinition("", ""))
        self._fill_definition_tables()
        item = self.table_derived_definition.item(len(self.definition.derived) - 1, D_NAME)
        self.table_derived_definition.setCurrentItem(item)
        self.table_derived_definition.editItem(item)

    def remove_derived(self) -> None:
        """Derived Parameters ▸ Remove: the row selected."""
        row = self.table_derived_definition.currentRow()
        if 0 <= row < len(self.definition.derived):
            del self.definition.derived[row]
            self._fill_definition_tables()
            self._rebuild("cosmetic")

    def _refresh_texts(self) -> None:
        """The meanings and units of the Parameters tab (the parameters unchanged)."""
        x_unit, y_unit = self._unit()
        self._filling = True
        try:
            for k, parameter in enumerate(self.function.parameters):
                for column, text in ((MEANING, parameter.meaning),
                                     (UNIT, parameter_unit(parameter.kind, x_unit, y_unit))):
                    item = self.table_params.item(k, column)
                    if item is not None:
                        item.setText(text)
        finally:
            self._filling = False

    def _fill_fixed_table(self) -> None:
        """(the base calls it when the curve changes) The units of the parameters, and those listed."""
        super()._fill_fixed_table()
        for table, column in ((getattr(self, "table_definition", None), P_UNIT),
                              (getattr(self, "table_derived_definition", None), D_UNIT)):
            for row in range(table.rowCount() if table is not None else 0):
                combo = table.cellWidget(row, column)
                if combo is not None:
                    self._unit_texts(combo)

    # ------------------------------------------------------------------ building the function
    def _read_editors(self) -> None:
        self.definition.name = self.edit_name.text().strip()
        self.definition.description = self.edit_description.text().strip()
        self.definition.formula = self.edit_formula.toPlainText()

    def _set_editors(self) -> None:
        for edit, text in ((self.edit_name, self.definition.name),
                           (self.edit_description, self.definition.description)):
            edit.blockSignals(True)
            edit.setText(text)
            edit.blockSignals(False)
        self.edit_formula.blockSignals(True)
        self.edit_formula.setPlainText(self.definition.formula)
        self.edit_formula.blockSignals(False)

    def _definition_changed(self) -> None:
        """The name, description or formula typed (a moment after the last key): the function built again."""
        self._edit_timer.stop()
        change = "formula" if self.edit_formula.toPlainText() != self._valid.formula else "cosmetic"
        self._read_editors()
        self._rebuild(change)

    def _function_changed(self, *_args) -> None:
        """(once the dialog is made) The function of the definition: the tables, its starting values."""
        self._rebuild("load")
        self._loaded = self.definition.copy()  # (as the tables have it: unchanged so far)

    def _changed(self, *_args) -> None:
        """(also a bound typed) The bounds kept with the function."""
        super()._changed()
        if hasattr(self, "label_message"):
            self._capture_tabs()
            self._keep_current()

    def _values_changed(self) -> None:
        """(also Fixed ticked) Fixed kept with the function."""
        super()._values_changed()
        self._capture_tabs()
        self._keep_current()

    def _selected_function(self):
        return self._build()

    def _sync_parameters(self, names: tuple[str, ...]) -> None:
        """The settings of the parameters of the formula ``names`` (those taken out kept aside: back with their
        name)."""
        current = {p.name: p for p in self.definition.parameters}
        for name, parameter in current.items():
            if name not in names:
                self._spare[name] = parameter
        self.definition.parameters = [current.get(name) or self._spare.pop(name, None) or ParameterDefinition(name)
                                      for name in names]

    def _build(self):
        """The function of the definition (None: it cannot be built — what is wrong shown)."""
        try:
            names = compile_formula(self.definition.formula).parameters
            self._sync_parameters(names)
            if [p.name for p in self.definition.parameters] != [
                    self.table_definition.item(r, P_NAME).text() if self.table_definition.item(r, P_NAME) else ""
                    for r in range(self.table_definition.rowCount())]:
                self._fill_definition_tables()
            function = build_function(self.definition, strict=False)
        except FormulaError as exc:
            self._show_check(f"✖ {exc}", False)
            self.formula_view.show_message("The formula cannot be read yet: see below")
            self._message(str(exc), "error")
            self._mark_errors()
            return None
        self._valid = self.definition.copy()
        return function

    def _capture_tabs(self) -> None:
        """The bounds (Bounds tab) and Fixed (Parameters tab) into the definition: they are kept with the
        function."""
        names = self.function.names
        if not self._tabs_current or self.table_params.rowCount() != len(names) \
                or self.table_bounds.rowCount() != len(names):
            return
        bounds, fixed = self.bounds(), self.fixed()
        settings = {p.name: p for p in self.definition.parameters}
        for k, name in enumerate(names):
            parameter = settings.get(name) or self._spare.get(name)
            if parameter is not None:
                bound = bounds[k]
                for attribute, value in (("lower", bound.lower), ("upper", bound.upper)):
                    if _bound_text(getattr(parameter, attribute)) != _bound_text(value):  # (π shown: still π)
                        setattr(parameter, attribute, value)
                parameter.lower_strict, parameter.upper_strict = bound.lower_strict, bound.upper_strict
                parameter.fixed = k in fixed

    def _rebuild(self, change: str) -> None:
        """The function built again from the definition after a change: ``cosmetic`` (name, description, meaning,
        unit, derived parameters: the fit kept), ``start`` (a starting value: new starting values), ``formula``
        (the same parameters: their values kept, the fit to make again; other parameters: new starting values),
        ``load`` (another function)."""
        if change != "load":
            self._capture_tabs()
        function = self._build()
        if function is None:
            return
        if change == "load" or function.names != self.function.names \
                or self.table_params.rowCount() != len(function.names):
            self._reset(function, keep=change != "load")
            if change != "load":
                self._keep_current()
            return
        self._keep_current()
        self.function = function
        self._refresh_texts()
        self._show_function()
        if change == "cosmetic":
            if self.fit is not None:
                self.fit = dataclasses.replace(self.fit, function=function)  # (the same values of y)
                self._show_results()
        elif change == "start":
            if self.initialize() and self.check_auto.isChecked():
                self.compute()
        else:
            self.fit = self.fit_data = None
            self._clear_results()
            self._draw()
            self._draw_residuals()
            if self.check_auto.isChecked():
                self._timer.start()
            else:
                self._message("The formula changed (the same parameters, their values kept): Fit until converged",
                              "info")

    def _reset(self, function, keep: bool = True) -> None:
        """Other parameters: the tables filled again, new starting values (the fixed parameters kept at their
        values when ``keep``)."""
        previous = dict(zip(self.function.names, self.values)) \
            if keep and len(self.values) == len(self.function.names) else {}
        self.function = function
        self.values = np.array([previous.get(name, np.nan) for name in function.names], dtype=float)
        self._fill_parameters()
        self._fill_bounds()
        self._fill_definition_tables()
        self._tabs_current = True
        self._show_function()
        self.fit = self.fit_data = None
        self._clear_results()
        if self.initialize() and self.check_auto.isChecked():
            self.compute()

    def _show_check(self, text: str, ok: bool, problems: tuple[str, ...] = ()) -> None:
        colour = "#006400" if ok else "#b00000"
        self.label_check.setText(f"<span style='color:{colour}'>{html.escape(text)}</span>"
                                 + "".join(f"<br><span style='color:#a05a00'>⚠ {html.escape(problem)}</span>"
                                           for problem in problems))

    def _show_function(self) -> None:
        f = self.function
        self.formula_view.set_latex(f.latex, f.formula)
        self.text_code.setPlainText(f.source())
        self.label_equation.setText(f"{html.escape(f.name)}: {html.escape(f.formula)}")
        self._show_check("✔ Parameters: " + ", ".join(f.names), True, f.problems)
        for problem in f.problems:
            self._message(problem, "warning")

    # ------------------------------------------------------------------ the functions kept
    def _library(self) -> list[CustomDefinition]:
        """Your functions."""
        if self.store is None:
            return [d.copy() for d in self._unstored]
        try:
            return definitions_from_text(self._stored("library", ""))
        except ValueError:
            return []

    def _keep_library(self, library: list[CustomDefinition]) -> None:
        library = sorted(library, key=lambda d: d.name.lower())
        if self.store is None:
            self._unstored = [d.copy() for d in library]
        else:
            self.store.setValue(f"{self.STORE}/library", definitions_to_text(library))

    def _fill_library(self, chosen: tuple[str, str] | None = None) -> None:
        """The list: your functions, then the examples; ``chosen`` (source "user" or "example", name) shown (None:
        the current function, if kept)."""
        library, samples = self._library(), examples()
        combo = self.combo_library
        combo.blockSignals(True)
        combo.clear()
        for k, definition in enumerate(library):
            combo.addItem(definition.name, ("user", k))
            combo.setItemData(combo.count() - 1, definition.description or definition.formula,
                              QtCore.Qt.ItemDataRole.ToolTipRole)
        if library:
            combo.insertSeparator(combo.count())
        for k, definition in enumerate(samples):
            combo.addItem(f"{definition.name} (example)", ("example", k))
            combo.setItemData(combo.count() - 1, definition.description, QtCore.Qt.ItemDataRole.ToolTipRole)
        wanted = [chosen] if chosen else [("user", self._kept_as)] if self._kept_as else \
            [("example", self.definition.name)]
        index = -1
        for source, name in wanted:
            for i in range(combo.count()):
                data = combo.itemData(i)
                if data and data[0] == source and (library if source == "user" else samples)[data[1]].name == name:
                    index = i
                    break
            if index >= 0:
                break
        combo.setCurrentIndex(index)
        combo.blockSignals(False)

    def _library_chosen(self, index: int) -> None:
        data = self.combo_library.itemData(index)
        if data:
            source, k = data
            chosen = (self._library() if source == "user" else examples())[k]
            self.load_definition(chosen, chosen.name if source == "user" else None)

    def load_definition(self, definition: CustomDefinition, kept_as: str | None = None) -> None:
        """Use ``definition`` (``kept_as``: the function of yours it is): its parameters with their bounds and Fixed,
        new starting values.  The function used until now kept first."""
        self._settle()
        self.definition = definition.copy()
        self._spare = {}
        self._tabs_current = False
        self._kept_as, self._own = kept_as, False
        self._set_editors()
        self._rebuild("load")
        self._loaded = self.definition.copy()
        self._store_last()
        self._fill_library(("user", kept_as) if kept_as else ("example", self.definition.name))

    def new_function(self) -> None:
        """New: a straight line, to change."""
        names = {d.name for d in self._library()}
        n = 1
        while f"MyFunction{n}" in names:
            n += 1
        self.load_definition(CustomDefinition(f"MyFunction{n}", "", "a + b*x"))
        self.list_pages.setCurrentRow(0)
        self.edit_formula.setFocus()
        self.edit_formula.selectAll()

    def _settle(self) -> None:
        """The edits typed last applied, the bounds and Fixed taken, the function kept."""
        if self._edit_timer.isActive():
            self._definition_changed()
        self._capture_tabs()
        self._keep_current()

    def _store_last(self) -> None:
        """The function used last (the last one that could be used), to come back when the window opens again."""
        if self.store is None:
            return
        try:
            build_function(self.definition, strict=False)
            last = self.definition
        except FormulaError:
            last = self._valid
        for key, value in (("definition", definitions_to_text([last])), ("kept_as", self._kept_as or ""),
                           ("own", self._own)):
            self.store.setValue(f"{self.STORE}/{key}", value)

    def _mine(self, name: str) -> bool:
        """The function of yours this one is, kept before, to be replaced by it under ``name`` (one made here, or
        changed under the same name; a function of yours renamed: kept as another)."""
        return self._kept_as is not None and (self._own or self._kept_as == name)

    def _keep_current(self) -> None:
        """The function kept among yours without Save, once changed (see the module's description); a name taken
        by another function of yours: not kept (said), the function stored as the one used last."""
        if self.definition.to_dict() == self._loaded.to_dict():
            return
        name = self.definition.name.strip()
        try:
            build_function(self.definition, strict=False)
        except FormulaError:
            return  # (the last one that could be used is stored)
        others = {d.name for d in self._library() if not (self._mine(name) and d.name == self._kept_as)}
        if not name or name in others:
            self._message(f"Not kept: a function of yours is already called “{name}” — rename this one, or Save "
                          f"to replace it" if name else "Not kept: give the function a name", "warning")
            self._store_last()
            return
        self._keep(name)

    def _keep(self, name: str) -> None:
        """The function among yours under ``name`` (one of that name replaced)."""
        library = self._library()
        if self._mine(name):
            library = [d for d in library if d.name != self._kept_as]
        library = [d for d in library if d.name != name] + [self.definition.copy()]
        self._keep_library(library)
        self._own = self._own or self._kept_as != name
        self._kept_as = name
        self._loaded = self.definition.copy()
        self._store_last()
        self._fill_library(("user", name))

    def _apply_edits(self) -> bool:
        """The edits typed last applied, the bounds and Fixed taken: True if the function can be kept (else what is
        wrong said)."""
        if self._edit_timer.isActive():
            self._definition_changed()
        self._capture_tabs()
        if not self.definition.name.strip():
            QtWidgets.QMessageBox.information(self, self.title, "Give the function a name (Function Definition)")
            return False
        try:
            build_function(self.definition, strict=False)
        except FormulaError as exc:
            QtWidgets.QMessageBox.information(self, self.title, f"The function cannot be kept yet: {exc}")
            return False
        return True

    def save_function(self, overwrite: bool | None = None) -> bool:
        """Save: the function — formula, parameters with their bounds and Fixed, derived parameters — kept now among
        yours (``overwrite`` another function of yours of the same name: None — ask)."""
        if not self._apply_edits():
            return False
        name = self.definition.name.strip()
        others = {d.name for d in self._library() if not (self._mine(name) and d.name == self._kept_as)}
        if name in others:
            if overwrite is None:
                overwrite = QtWidgets.QMessageBox.question(self, self.title, f"Replace your function “{name}”?") \
                    == QtWidgets.QMessageBox.StandardButton.Yes
            if not overwrite:
                return False
        self._keep(name)
        self._message(f"Function “{name}” saved", "ok")
        return True

    def delete_function(self, confirm: bool = True) -> bool:
        """Delete: the function of yours chosen in the list (it stays in this window, kept again if changed)."""
        data = self.combo_library.currentData()
        if not data or data[0] != "user":
            QtWidgets.QMessageBox.information(self, self.title, "Choose one of your functions in the list (the "
                                                                "examples stay)")
            return False
        library = self._library()
        name = library[data[1]].name
        if confirm and QtWidgets.QMessageBox.question(self, self.title, f"Delete your function “{name}”?") \
                != QtWidgets.QMessageBox.StandardButton.Yes:
            return False
        del library[data[1]]
        self._keep_library(library)
        if name == self._kept_as:
            self._kept_as, self._own = None, False
            self._loaded = self.definition.copy()
            self._store_last()
        self._fill_library()
        self._message(f"Function “{name}” deleted", "info")
        return True

    def _remember_folder(self, path: str | Path) -> None:
        if self.store is not None:
            self.store.setValue(f"{self.STORE}/folder", str(Path(path).parent))

    def import_functions(self, path: str | Path | None = None) -> list[CustomDefinition]:
        """Import...: the functions of a file added to yours (those of the same name replaced), the first one
        used."""
        if path is None:
            path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Import fit functions",
                                                            self._stored("folder", str(Path.home())), FILE_FILTER)
            if not path:
                return []
        try:
            imported = read_definitions(path)
        except ValueError as exc:
            QtWidgets.QMessageBox.warning(self, self.title, str(exc))
            return []
        if not imported:
            QtWidgets.QMessageBox.information(self, self.title, "The file holds no function")
            return []
        self._remember_folder(path)
        self._settle()  # (the function used until now kept before the list changes)
        library = {d.name: d for d in self._library()}
        replaced = 0
        for definition in imported:
            definition.name = definition.name.strip() or "Imported function"
            replaced += definition.name in library
            library[definition.name] = definition
        self._keep_library(list(library.values()))
        if self._kept_as in {d.name for d in imported}:  # (replaced by an imported one: not this window's any more)
            self._kept_as, self._own = None, False
        self.load_definition(imported[0], imported[0].name)
        self._message(f"{len(imported)} function{'s' if len(imported) > 1 else ''} imported"
                      + (f" ({replaced} replaced)" if replaced else ""), "ok")
        return imported

    def export_function(self, path: str | Path | None = None) -> Path | None:
        """Export...: the function in a file, to use it on another computer or give it."""
        if not self._apply_edits():
            return None
        if path is None:
            name = re.sub(r'[\\/:*?"<>|]', "_", self.definition.name.strip())
            start = Path(self._stored("folder", str(Path.home()))) / f"{name}{FILE_EXTENSION}"
            path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Export fit function", str(start), FILE_FILTER)
            if not path:
                return None
            if not path.lower().endswith(FILE_EXTENSION):
                path += FILE_EXTENSION
        try:
            written = write_definitions(path, [self.definition])
        except OSError as exc:
            QtWidgets.QMessageBox.warning(self, self.title, f"The file cannot be written: {exc}")
            return None
        self._remember_folder(written)
        self._message(f"Function “{self.definition.name}” saved in {written.name}", "ok")
        return written

    # ------------------------------------------------------------------- closing
    def _saved_settings(self) -> list[tuple[str, object]]:
        return [("auto", self.check_auto.isChecked()), ("iterations", self.spin_iterations.value()),
                ("tolerance", self.field_tolerance.value()), ("reinitialize", self.check_reinitialize.isChecked())]

    def save_settings(self) -> None:
        """(closing) The edits typed last and the function kept — not built again, nothing fitted."""
        self._edit_timer.stop()
        self._read_editors()
        self._capture_tabs()
        self._keep_current()
        self._store_last()
        super().save_settings()
