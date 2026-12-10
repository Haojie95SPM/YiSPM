# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Advanced process ▸ Fitting ▸ Nonlinear curve fit of a curve window.

:class:`NonlinearFitDialog` stays open beside the curve window, as the Linear and Polynomial fits
(:class:`.fit_tools.CurveFitDialog`, whose range band on the graph, weighting, fitted curve with its bands, residuals,
Find X/Y, Copy report and Create window it shares).  Each graph of the window — the sample curve, the residuals — has
its own *Create window*, shown while the mouse is over it (user's wish).  Its tabs:

* *Settings* — a list of pages: *Function Selection* (the category and the function of
  :data:`.nonlinear.FUNCTIONS`, with its description, formula — also as printed — and sample curve), *Data
  Selection* (the curve, the
  range fitted, a range left out), *Fit Control* (errors as weight, errors scaled with √(reduced χ²), the confidence
  level, the most iterations, the tolerance on the reduced χ²), *Fitted Curves*, *Residuals* and *Find X/Y*;
* *Code* — the computation of the function and of its starting values;
* *Parameters* — each parameter's value (the starting value, then the fitted one; typed in SI units), Fixed, its
  error and dependency after a fit;
* *Bounds* — lower and upper bounds of the parameters (< or ≤; empty: none).

Choosing a function finds starting values from the points of the range (*Initialize*: again, e.g. after moving the
range); until a fit is made, the curve of the current values is drawn dashed on the graph.  *1 Iteration* makes one
Levenberg–Marquardt iteration, *Fit until converged* iterates until the reduced χ² changes by less than the
tolerance; the values found stay in the Parameters tab, the next iterations start from them.  *Auto update* fits
again at each change (from new starting values when the data change, as chosen in *Fit Control*).  The results: the
parameters (value, standard error, t-value, Prob>|t|, LCL, UCL, dependency), the derived parameters (FWHM, height,
half-life...), the statistics, the ANOVA table, the covariance and correlation matrices, and the messages of the fit.
"""

from __future__ import annotations

import html
import math
import time

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import Axis, SpectrumData
from ..core.units import format_quantity
from ..processing.fitting import fit_mask
from ..processing.force_curves import DEFAULT_FD_FUNCTION, FD_CATEGORIES, FD_FUNCTIONS
from ..processing.nonlinear import (CATEGORIES, FUNCTIONS, MAX_ITERATIONS, TOLERANCE, Bound, NonlinearFit,
                                    nonlinear_fit, parameter_unit)
from .data_windows import add_create_window_button, graph_curves_dataset
from .fit_tools import (CurveFitDialog, NumberField, fill_table, log_axes, number, preview_plot, results_table,
                        table_text, to_view)
from .formula_view import FormulaView
from . import portable
from .portable import figure_pt  # (texts of figures as large on macOS as elsewhere)

SETTINGS_PAGES = ("Function Selection", "Data Selection", "Fit Control", "Fitted Curves", "Residuals", "Find X/Y")
NAME, MEANING, VALUE, FIXED, ERROR, DEPENDENCY, UNIT = range(7)  # columns of the Parameters table
LOWER, LOWER_OP, BOUND_NAME, UPPER_OP, UPPER = range(5)          # columns of the Bounds table
MESSAGE_COLOURS = {"error": "#b00000", "warning": "#a05a00", "ok": "#006400", "info": "#555555"}
DEFAULT_FUNCTION = "Gauss"


def _bound_text(value: float | None) -> str:
    return f"{value:.10g}" if value is not None else ""


def _parse(text: str) -> float | None:
    """A number typed (empty: None); ValueError if it is not one."""
    text = text.strip().replace(",", ".")
    return float(text) if text else None


class NonlinearFitDialog(CurveFitDialog):
    """Nonlinear curve fit of a curve of a window (see the module's description); the base of the Superconducting
    gap fit (:class:`.gap_dialog.GapFitDialog`)."""

    TITLES = {"nonlinear": "Nonlinear Curve Fit"}
    KIND = "nonlinear"
    STORE = "nlfit"  # (the settings kept: under this group)
    # The functions offered (name -> function), their categories (the first: all of them) and the one at first: the
    # basic functions here; another set in a window built on this one (Force-distance curve fitting)
    FUNCTIONS = FUNCTIONS
    CATEGORIES = CATEGORIES
    DEFAULT_FUNCTION = DEFAULT_FUNCTION

    def __init__(self, window, plot: pg.PlotWidget, parent=None, store: QtCore.QSettings | None = None):
        super().__init__(window, plot, self.KIND, parent, store)
        # -- the sample curve's Create window, while the mouse is over it (user's wish); its graph: this class's
        #    Function Selection page or a subclass's model page (the Custom defined fit has none)
        if hasattr(self, "sample_plot"):
            add_create_window_button(self.sample_plot, self.create_sample_window)
        # -- results: the derived parameters and the messages of the fit
        self.table_derived = results_table()
        self.result_tabs.insertTab(1, self.table_derived, "Derived Parameters")
        self.text_messages = QtWidgets.QPlainTextEdit()
        self.text_messages.setReadOnly(True)
        self.result_tabs.addTab(self.text_messages, "Messages")
        # -- the message line and the iteration buttons
        buttons = self.layout().itemAt(1).layout()
        self.label_message = QtWidgets.QLabel()
        self.label_message.setWordWrap(True)
        self.label_message.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.label_message.setStyleSheet("QLabel { border: 1px solid #c8c8c8; padding: 3px 6px; }")
        self.layout().insertWidget(1, self.label_message)
        self.btn_initialize = QtWidgets.QPushButton("Initialize")
        self.btn_initialize.setToolTip("Starting values of the parameters found from the points of the range (the "
                                       "fixed ones kept)")
        self.btn_iterate = QtWidgets.QPushButton("1 Iteration")
        self.btn_iterate.setToolTip("One iteration from the current values (Parameters tab)")
        self.btn_fit.setText("Fit until converged")
        self.btn_fit.setToolTip("Iterate from the current values until the reduced χ² changes by less than the "
                                "tolerance (Fit Control)")
        index = buttons.indexOf(self.btn_fit)
        buttons.insertWidget(index, self.btn_initialize)
        buttons.insertWidget(index + 1, self.btn_iterate)
        self.btn_initialize.clicked.connect(lambda: self.initialize())
        self.btn_iterate.clicked.connect(lambda: self.iterate(1))
        self.check_auto.setToolTip("Fit again at each change (function, range, settings, parameters, the curves of "
                                   "the window)")
        self.check_auto.setChecked(self._stored("auto", False, bool))
        # -- the data: new starting values when they change (Auto update)
        for signal in (self.range.changed, self.exclude.changed, self.check_exclude.toggled,
                       self.combo_curve.currentIndexChanged):
            signal.connect(self._data_changed)
        self.settings_tabs.setMinimumWidth(480)
        self.resize(1200, 720)
        self.layout().itemAt(0).widget().setSizes([500, 700])  # (the settings | the results)
        self._connect_function()
        self._function_changed()

    # ------------------------------------------------------------------ settings tabs
    def _stored(self, key: str, default, kind=str):
        return self.store.value(f"{self.STORE}/{key}", default, type=kind) if self.store is not None else default

    def _initial_function(self):
        """The function at first: the one used last."""
        return self.FUNCTIONS.get(self._stored("function", self.DEFAULT_FUNCTION),
                                  self.FUNCTIONS[self.DEFAULT_FUNCTION])

    def _pages(self, value) -> list[tuple[str, QtWidgets.QWidget]]:
        """(title, page) of the Settings list, in order (Data Selection before the pages using its curve)."""
        pages = (self._function_page(), self._input_tab(), self._control_page(value), self._curve_tab(value),
                 self._residual_tab(value), self._find_tab())
        return list(zip(SETTINGS_PAGES, pages))

    def _connect_function(self) -> None:
        """The choice of the function connected (once the dialog is made)."""
        self.combo_category.currentIndexChanged.connect(self._category_changed)
        self.combo_function.currentIndexChanged.connect(self._function_changed)

    def _settings_pages(self, value) -> list[tuple[QtWidgets.QWidget, str]]:
        # (the base builds the tabs before this class's __init__ goes on: the state is set here)
        self._filling = False        # tables being filled: their changes are not the user's
        self._reinitialize = False   # Auto update: new starting values before the next fit (the data changed)
        self._each_curve = False     # Fit every curve plotted: starting values found for each
        self._iterations = MAX_ITERATIONS
        self.function = self._initial_function()
        self.values = np.full(len(self.function.parameters), np.nan)
        titled = self._pages(value)
        pages = [page for _title, page in titled]
        settings = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(settings)
        row.setContentsMargins(4, 4, 4, 4)
        self.list_pages = QtWidgets.QListWidget()
        self.list_pages.addItems([title for title, _page in titled])
        portable.list_width(self.list_pages, 135)  # (wider if a name would be cut off: .portable)
        self.stack_pages = QtWidgets.QStackedWidget()
        for page in pages:
            scroll = QtWidgets.QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
            scroll.setWidget(page)
            self.stack_pages.addWidget(scroll)
        self.list_pages.currentRowChanged.connect(self.stack_pages.setCurrentIndex)
        self.list_pages.setCurrentRow(0)
        row.addWidget(self.list_pages)
        row.addWidget(self.stack_pages, 1)
        return [(settings, "Settings"), (self._code_page(), "Code"), (self._parameters_page(), "Parameters"),
                (self._bounds_page(), "Bounds")]

    def _function_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        form = QtWidgets.QFormLayout()
        self.combo_category = QtWidgets.QComboBox()
        self.combo_category.addItems(self.CATEGORIES)
        self.combo_category.setToolTip(f"{self.CATEGORIES[0]}: every function; the others: a group of them")
        category = self._stored("category", self.CATEGORIES[0])
        self.combo_category.setCurrentIndex(max(self.combo_category.findText(category), 0))
        self.combo_function = QtWidgets.QComboBox()
        self.combo_function.setToolTip("The function fitted (its starting values are found from the data)")
        self._fill_functions()
        algorithm = QtWidgets.QComboBox()
        algorithm.addItem("Levenberg–Marquardt")
        algorithm.setToolTip("Damped least squares: between the Gauss–Newton step (near the minimum) and the steepest "
                             "descent (far from it); bounds kept at each step")
        self.label_description = QtWidgets.QLabel()
        self.label_description.setWordWrap(True)
        self.label_formula = QtWidgets.QLabel()
        self.label_formula.setWordWrap(True)
        self.label_formula.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.label_formula.setStyleSheet("QLabel { background: #fffbe8; border: 1px solid #e0d5a8; padding: 3px; }")
        self.label_parameters = QtWidgets.QLabel()
        self.label_parameters.setWordWrap(True)
        self.sample_plot = preview_plot()
        self.sample_plot.setMinimumHeight(130)
        self.sample_plot.setMaximumHeight(190)
        self.sample_plot.setToolTip("The shape of the function (sample parameters)")
        self.sample_curve = self.sample_plot.plot(pen=pg.mkPen((200, 30, 30), width=2))
        form.addRow("Category:", self.combo_category)
        form.addRow("Function:", self.combo_function)
        form.addRow("Iteration algorithm:", algorithm)
        form.addRow("Description:", self.label_description)
        form.addRow("Formula:", self.label_formula)
        self.formula_view = FormulaView()
        form.addRow(self.formula_view)
        form.addRow("Parameters:", self.label_parameters)
        layout.addLayout(form)
        layout.addWidget(QtWidgets.QLabel("Sample curve:"))
        layout.addWidget(self.sample_plot)
        layout.addStretch(1)
        return page

    def _control_page(self, value) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        self._error_rows(form, value)
        self.spin_iterations = QtWidgets.QSpinBox()
        self.spin_iterations.setRange(1, 100_000)
        self.spin_iterations.setValue(self._stored("iterations", MAX_ITERATIONS, int))
        self.spin_iterations.setToolTip("Fit until converged stops after this many iterations at most")
        form.addRow("Max. iterations:", self.spin_iterations)
        self.field_tolerance = NumberField(1.0, self._stored("tolerance", TOLERANCE, float))
        self.field_tolerance.setToolTip("Converged when the reduced χ² changes by less than this (relative) between "
                                        "two iterations")
        form.addRow("Tolerance:", self.field_tolerance)
        self.check_reinitialize = QtWidgets.QCheckBox("Auto update: new starting values when the data change")
        self.check_reinitialize.setChecked(self._stored("reinitialize", True, bool))
        self.check_reinitialize.setToolTip("With Auto update, a change of the curve or of the range finds the starting "
                                           "values again (off: the fit starts from the last values)")
        form.addRow(self.check_reinitialize)
        self.field_tolerance.edited.connect(self._changed)
        self.spin_iterations.valueChanged.connect(self._changed)
        return page

    def _code_page(self) -> QtWidgets.QWidget:
        self.text_code = QtWidgets.QPlainTextEdit()
        self.text_code.setReadOnly(True)
        self.text_code.setLineWrapMode(QtWidgets.QPlainTextEdit.LineWrapMode.NoWrap)
        self.text_code.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont))
        self.text_code.setToolTip("The computation of the function (x: the points, v: the parameters) and of its "
                                  "starting values")
        return self.text_code

    def _parameters_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        self.table_params = QtWidgets.QTableWidget(0, 7)
        self.table_params.setHorizontalHeaderLabels(["Parameter", "Meaning", "Value", "Fixed", "Error", "Dependency",
                                                     "Unit"])
        self.table_params.verticalHeader().hide()
        self.table_params.verticalHeader().setDefaultSectionSize(20)
        self.table_params.horizontalHeader().setStretchLastSection(True)
        self.table_params.setToolTip("Value: the starting value (found by Initialize, or typed in SI units), then the "
                                     "fitted one — the next iterations start from it.  Fixed: kept at its value.  "
                                     "Dependency near 1: a parameter the others can replace")
        self.table_params.itemChanged.connect(self._parameter_edited)
        layout.addWidget(self.table_params, 1)
        hint = QtWidgets.QLabel("Type a starting value, or tick Fixed to keep a parameter at its value; the curve of "
                                "the values is drawn dashed on the graph until a fit is made")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #555;")
        layout.addWidget(hint)
        return page

    def _bounds_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        self.table_bounds = QtWidgets.QTableWidget(0, 5)
        self.table_bounds.setHorizontalHeaderLabels(["Lower bound", "", "Parameter", "", "Upper bound"])
        self.table_bounds.verticalHeader().hide()
        self.table_bounds.verticalHeader().setDefaultSectionSize(22)
        self.table_bounds.horizontalHeader().setStretchLastSection(True)
        self.table_bounds.setToolTip("The values each parameter is kept within during the fit (SI units; empty: no "
                                     "bound)")
        self.table_bounds.itemChanged.connect(self._bound_edited)
        layout.addWidget(self.table_bounds, 1)
        row = QtWidgets.QHBoxLayout()
        reset = QtWidgets.QPushButton("Default bounds")
        reset.setToolTip("The bounds of the function (e.g. the widths of the peaks > 0)")
        reset.clicked.connect(lambda: (self._fill_bounds(), self._changed()))
        row.addWidget(reset)
        row.addStretch(1)
        layout.addLayout(row)
        return page

    # ------------------------------------------------------------------ the function
    def _fill_functions(self) -> None:
        """The functions of the category chosen (the current one kept when it is one of them)."""
        current = self.function.name
        self.combo_function.blockSignals(True)
        self.combo_function.clear()
        category = self.combo_category.currentText()
        for function in (f for f in self.FUNCTIONS.values() if category in (self.CATEGORIES[0], f.category)):
            self.combo_function.addItem(function.name, function.name)
            self.combo_function.setItemData(self.combo_function.count() - 1, function.description,
                                            QtCore.Qt.ItemDataRole.ToolTipRole)
        self.combo_function.setCurrentIndex(max(self.combo_function.findData(current), 0))
        self.combo_function.blockSignals(False)

    def _category_changed(self, *_args) -> None:
        self._fill_functions()
        if self.combo_function.currentData() != self.function.name:
            self._function_changed()

    def _selected_function(self):
        """The function chosen (None: none)."""
        name = self.combo_function.currentData()
        return self.FUNCTIONS[name] if name is not None else None

    def _function_changed(self, *_args) -> None:
        """A function chosen: its parameters, bounds, formula, sample curve and code; starting values from the data."""
        function = self._selected_function()
        if function is None:
            return
        self.function = function
        self.values = np.full(len(self.function.parameters), np.nan)
        self._fill_parameters()
        self._fill_bounds()
        self._show_function()
        self.fit = self.fit_data = None
        self._clear_results()
        if self.initialize() and self.check_auto.isChecked():
            self.compute()

    def _show_function(self) -> None:
        f = self.function
        self.label_description.setText(f.description)
        self.label_formula.setText(f.formula)
        self.formula_view.set_latex(f.latex, f.formula)
        self.label_parameters.setText(", ".join(f"{p.name} ({p.meaning})" for p in f.parameters))
        low, high, sample = f.sample
        x = np.linspace(low, high, 400)
        self.sample_curve.setData(x, f.evaluate(x, sample), connect="finite", name=f.name)  # (its window's curve)
        self.sample_plot.getPlotItem().setTitle(f"{f.name}: " + ", ".join(
            f"{p.name} = {v:g}" for p, v in zip(f.parameters, sample)), size=f"{figure_pt(8)}pt")
        self.sample_plot.getPlotItem().vb.enableAutoRange()
        header = [f"# {f.name}: {f.description}", f"# {f.formula}",
                  "# v = " + ", ".join(p.name for p in f.parameters), ""]
        self.text_code.setPlainText("\n".join(header) + "\n" + f.source())
        self.label_equation.setText(f"{html.escape(f.name)}: {html.escape(f.formula)}")

    def _sample_x(self) -> tuple[str, str]:
        """(name, unit) of X of the sample curve: the function's own variable."""
        return "x", ""

    def create_sample_window(self) -> SpectrumData | None:
        """*Create window* of the sample curve's graph (its own, shown while the mouse is over it — user's wish): its
        curves as plotted (:func:`.data_windows.graph_curves_dataset`: the sample parameters in the graph's title),
        against X of :meth:`_sample_x`."""
        try:
            dataset = graph_curves_dataset(self.sample_plot, f"{self.function.name} (sample curve)",
                                           source_path=self.window.dataset.source_path,
                                           info={"Sample curve of": self.title, "Function": self.function.formula})
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, self.title, str(exc))
            return None
        name, unit = self._sample_x()
        dataset.x = Axis(name=name, unit=unit, values=dataset.x.values)
        self.open_dataset.emit(dataset, {"shown": [True] * len(dataset.channels)})
        return dataset

    def _fill_parameters(self) -> None:
        """One row per parameter of the function (Fixed at first as the function says, e.g. x0 of the growths)."""
        x_unit, y_unit = self._unit()
        self._filling = True
        try:
            table = self.table_params
            table.setRowCount(len(self.function.parameters))
            for k, parameter in enumerate(self.function.parameters):
                cells = [QtWidgets.QTableWidgetItem(parameter.name), QtWidgets.QTableWidgetItem(parameter.meaning),
                         QtWidgets.QTableWidgetItem(self._value_text(k)), QtWidgets.QTableWidgetItem(),
                         QtWidgets.QTableWidgetItem(), QtWidgets.QTableWidgetItem(),
                         QtWidgets.QTableWidgetItem(parameter_unit(parameter.kind, x_unit, y_unit))]
                for column, cell in enumerate(cells):
                    if column == VALUE:
                        cell.setToolTip("The starting value (SI units); the fitted one after a fit")
                    elif column == FIXED:
                        cell.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
                        cell.setCheckState(QtCore.Qt.CheckState.Checked if parameter.fixed
                                           else QtCore.Qt.CheckState.Unchecked)
                    else:
                        cell.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsSelectable)
                    table.setItem(k, column, cell)
        finally:
            self._filling = False
        self.table_params.resizeColumnsToContents()

    def _fill_fixed_table(self) -> None:
        """(the base calls it when the curve changes) The units of the parameters."""
        if not hasattr(self, "table_params"):
            return
        x_unit, y_unit = self._unit()
        self._filling = True
        try:
            for k, parameter in enumerate(self.function.parameters):
                item = self.table_params.item(k, UNIT)
                if item is not None:
                    item.setText(parameter_unit(parameter.kind, x_unit, y_unit))
        finally:
            self._filling = False

    def _fill_bounds(self) -> None:
        """The function's bounds (e.g. a width > 0)."""
        self._filling = True
        try:
            table = self.table_bounds
            table.setRowCount(len(self.function.parameters))
            for k, (parameter, bound) in enumerate(zip(self.function.parameters, self.function.default_bounds())):
                name = QtWidgets.QTableWidgetItem(parameter.name)
                name.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled)
                name.setTextAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
                table.setItem(k, LOWER, QtWidgets.QTableWidgetItem(_bound_text(bound.lower)))
                table.setItem(k, BOUND_NAME, name)
                table.setItem(k, UPPER, QtWidgets.QTableWidgetItem(_bound_text(bound.upper)))
                for column, strict in ((LOWER_OP, bound.lower_strict), (UPPER_OP, bound.upper_strict)):
                    combo = QtWidgets.QComboBox()
                    combo.addItems(["<", "≤"])
                    combo.setCurrentIndex(0 if strict else 1)
                    combo.setToolTip("<: the bound itself excluded; ≤: allowed")
                    combo.currentIndexChanged.connect(self._changed)
                    table.setCellWidget(k, column, combo)
        finally:
            self._filling = False
        self.table_bounds.resizeColumnsToContents()

    # ------------------------------------------------------------------ parameters
    def _names(self) -> list[str]:
        return self.function.names

    def _value_text(self, k: int) -> str:
        value = self.values[k] if k < len(self.values) else math.nan
        return f"{value:.10g}" if math.isfinite(value) else ""

    def fixed(self) -> dict[int, float]:
        """Index -> value of the parameters ticked Fixed."""
        out = {}
        for k in range(self.table_params.rowCount()):
            check = self.table_params.item(k, FIXED)
            if check is not None and check.checkState() == QtCore.Qt.CheckState.Checked:
                out[k] = float(self.values[k])
        return out

    def set_fixed(self, index: int, value: float | None) -> None:
        """Fix parameter ``index`` at ``value`` (None: fitted)."""
        if value is not None:
            self.values[index] = value
            self.table_params.item(index, VALUE).setText(self._value_text(index))
        self.table_params.item(index, FIXED).setCheckState(
            QtCore.Qt.CheckState.Checked if value is not None else QtCore.Qt.CheckState.Unchecked)

    def bounds(self) -> list[Bound]:
        """The bounds typed (a number that cannot be read: no bound)."""
        out = []
        for k in range(self.table_bounds.rowCount()):
            ends = []
            for column in (LOWER, UPPER):
                item = self.table_bounds.item(k, column)
                try:
                    ends.append(_parse(item.text()) if item is not None else None)
                except ValueError:
                    ends.append(None)
            operators = [self.table_bounds.cellWidget(k, column) for column in (LOWER_OP, UPPER_OP)]
            out.append(Bound(ends[0], ends[1], *(combo is None or combo.currentIndex() == 0 for combo in operators)))
        return out

    def set_values(self, values, errors=None, dependency=None) -> None:
        """The values in the Parameters tab (with the errors and dependencies of a fit)."""
        self.values = np.asarray(values, dtype=float).copy()
        self._filling = True
        try:
            for k in range(min(len(self.values), self.table_params.rowCount())):
                self.table_params.item(k, VALUE).setText(self._value_text(k))
                fixed = self.table_params.item(k, FIXED).checkState() == QtCore.Qt.CheckState.Checked
                error = "" if errors is None else "(fixed)" if fixed else number(errors[k])
                depend = "" if dependency is None or fixed else number(dependency[k], 5)
                self.table_params.item(k, ERROR).setText(error)
                self.table_params.item(k, DEPENDENCY).setText(depend)
        finally:
            self._filling = False
        self.table_params.resizeColumnsToContents()

    def _parameter_edited(self, item: QtWidgets.QTableWidgetItem) -> None:
        if self._filling:
            return
        k, column = item.row(), item.column()
        if column == VALUE:
            try:
                value = _parse(item.text())
            except ValueError:
                self._filling = True
                item.setText(self._value_text(k))
                self._filling = False
                return
            value = math.nan if value is None else value
            if value == self.values[k] or (math.isnan(value) and math.isnan(self.values[k])):
                return
            self.values[k] = value
        elif column != FIXED:
            return
        self._values_changed()

    def _bound_edited(self, item: QtWidgets.QTableWidgetItem) -> None:
        if self._filling or item.column() not in (LOWER, UPPER):
            return
        try:
            _parse(item.text())
        except ValueError:
            self._filling = True
            item.setText("")
            self._filling = False
        self._changed()

    def _values_changed(self) -> None:
        """Values typed or Fixed ticked: the results are those of other values — the curve of the new ones drawn."""
        self.fit = self.fit_data = None
        self._clear_results()
        self.set_values(self.values)
        self._draw()
        self._draw_residuals()
        if self.check_auto.isChecked():
            self._timer.start()
        else:
            self._message("Parameters changed: 1 Iteration or Fit until converged to fit from them", "info")

    def initialize(self, draw: bool = True) -> bool:
        """Starting values of the parameters from the points of the range (the fixed ones kept)."""
        self._refresh_curves()
        name, x, y, _unit = self._curve()
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        exclude = self.exclude.values() if self.check_exclude.isChecked() else None
        mask = fit_mask(x, y, *self.range.values(), exclude)
        if mask.sum() < 2:
            self._message("Not enough points in the range to find starting values", "error")
            return False
        try:
            values = self.function.initialize(x[mask], y[mask], self.fixed(), self.bounds())
        except ValueError as exc:
            self._message(str(exc), "error")
            return False
        self.set_values(values)
        if draw:
            self.fit = self.fit_data = None
            self._clear_results()
            self._draw()
            self._draw_residuals()
            self._message(f"Starting values found from the {int(mask.sum())} points of the range (dashed curve): 1 "
                          f"Iteration or Fit until converged", "info")
        return True

    # ------------------------------------------------------------------------- fit
    def _changed(self, *_args) -> None:
        if not hasattr(self, "label_message"):  # (while the dialog is made)
            return
        if self.check_auto.isChecked():
            self._timer.start()
        elif self.fit is not None:
            self._message("The data or the settings changed: Fit until converged to fit again", "info")

    def _data_changed(self, *_args) -> None:
        if self.check_auto.isChecked() and self.check_reinitialize.isChecked():
            self._reinitialize = True

    def _scale_changed(self, *_args) -> None:
        self.range.place()
        self.exclude.place()
        self._update_enabled()
        self._draw()

    def _start(self) -> None:
        """(the starting values are found once the dialog is made: no fit yet)"""

    def _function_for(self, x: np.ndarray, y: np.ndarray):
        """The function fitted to the curve (x, y) (here: the one chosen, whatever the curve)."""
        return self.function

    def fit_curve(self, x: np.ndarray, y: np.ndarray, weights=None):
        """The fit of (x, y) with the dialog's settings, from the current values (Fit every curve plotted: from
        starting values found for each curve): (fit, mask of the points fitted)."""
        exclude = self.exclude.values() if self.check_exclude.isChecked() else None
        mask = fit_mask(x, y, *self.range.values(), exclude, weights)
        fixed, bounds = self.fixed(), self.bounds()
        function = self._function_for(x, y)
        start = function.initialize(x[mask], y[mask], fixed, bounds) if self._each_curve else self.values
        fit = nonlinear_fit(function, x[mask], y[mask], start,
                            weights=None if weights is None else weights[mask], fixed=fixed, bounds=bounds,
                            iterations=self._iterations, tolerance=self.field_tolerance.value(),
                            confidence=self.spin_confidence.value() / 100.0,
                            scale_error=self.check_scale.isChecked())
        return fit, mask

    def compute(self) -> None:
        """Fit until converged (Auto update: at each change; from new starting values when the data changed)."""
        self._timer.stop()
        if self._reinitialize:
            self._reinitialize = False
            self.initialize(draw=False)
        self.iterate(self.spin_iterations.value())

    def iterate(self, iterations: int = 1) -> NonlinearFit | None:
        """``iterations`` iterations at most from the current values; the results shown, the values kept."""
        self._timer.stop()
        self._refresh_curves()
        name, x, y, _unit = self._curve()
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        self._iterations = int(iterations)
        try:
            weights = self.weights(y)
            fit, mask = self.fit_curve(x, y, weights)
        except ValueError as exc:
            self.fit = self.fit_data = None
            self._clear_results()
            self.label_points.setText("")
            self._message(str(exc), "error")
            self._draw()
            self._draw_residuals()
            return None
        finally:
            self._iterations = MAX_ITERATIONS
        self._show_fit(name, x, y, fit, mask)
        return fit

    def _show_fit(self, name: str, x: np.ndarray, y: np.ndarray, fit: NonlinearFit, mask: np.ndarray) -> None:
        """A fit of the curve ``name`` (x, y; ``mask``: its points fitted) shown: the values kept, the results, the
        curve on the graph, the residuals, the message."""
        self.function = fit.function
        self.fit, self.fit_data = fit, (x, y, mask, (False, False))
        self.set_values(fit.values, fit.errors, fit.dependency)
        excluded = 0
        if self.check_exclude.isChecked():
            low, high = self.range.values()
            a, b = self.exclude.values()
            with np.errstate(invalid="ignore"):
                excluded = int(np.sum((x >= low) & (x <= high) & (x > a) & (x < b)))
        self.label_points.setText(f"{fit.n} points fitted" + (f" ({excluded} left out)" if excluded else ""))
        self._show_results()
        self._draw()
        self._draw_residuals()
        self._message(f"{fit.message}; reduced χ² = {number(fit.reduced_chi2, 6)}, R² = {number(fit.r2, 6)}",
                      "ok" if fit.converged else "warning")
        self.status.emit(f"{self.title} ({self.function.name}) of {name}: R² = {number(fit.r2, 6)}, "
                         f"{fit.iterations} iterations" + ("" if fit.converged else ", not converged"))

    def fit_all_curves(self) -> list[list[str]]:
        """Every curve plotted fitted with the same settings, each from its own starting values."""
        self._each_curve, self._iterations = True, self.spin_iterations.value()
        try:
            return super().fit_all_curves()
        finally:
            self._each_curve, self._iterations = False, MAX_ITERATIONS

    # --------------------------------------------------------------------- results
    def _message(self, text: str, kind: str = "info") -> None:
        """The message line (and the Messages tab)."""
        self.label_message.setText(f"<span style='color:{MESSAGE_COLOURS[kind]}'>{html.escape(text)}</span>")
        if hasattr(self, "text_messages"):
            self.text_messages.appendPlainText(f"{time.strftime('%H:%M:%S')}  {self.function.name}: {text}")

    def _clear_results(self) -> None:
        for table in (self.table_parameters, self.table_derived, self.table_statistics, self.table_anova,
                      self.table_covariance):
            table.clear()
            table.setRowCount(0)
            table.setColumnCount(0)

    def _show_results(self) -> None:
        fit = self.fit
        x_unit, y_unit = self._unit()
        f = self.function
        self.label_equation.setText(f"{html.escape(f.name)}: {html.escape(f.formula)}   <span style='font-weight:"
                                    f"normal;color:#555'>(x: {html.escape(self.x_name)} in {self.x_unit or 'no unit'}"
                                    f", y in {self._curve()[3] or 'no unit'}, SI)</span>")
        rows = []
        for row, parameter in zip(fit.parameter_rows(), f.parameters):
            fixed = row["fixed"]
            rows.append([row["name"], number(row["value"], 8), "(fixed)" if fixed else number(row["error"]),
                         "" if fixed else number(row["t"], 5), "" if fixed else number(row["prob"], 4),
                         number(row["lcl"]), number(row["ucl"]), "" if fixed else number(row["dependency"], 5),
                         parameter_unit(parameter.kind, x_unit, y_unit)])
        level = f"{self.spin_confidence.value():g}%"
        fill_table(self.table_parameters, ["Parameter", "Value", "Standard Error", "t-Value", "Prob>|t|",
                                           f"LCL ({level})", f"UCL ({level})", "Dependency", "Unit"], rows)
        derived = fit.derived_rows()
        fill_table(self.table_derived, ["Parameter", "Value", "Standard Error", "Unit"],
                   [[row["name"], number(row["value"], 8), number(row["error"]),
                     parameter_unit(row["kind"], x_unit, y_unit)] for row in derived])
        statistics = [["Fit Status", "Converged" if fit.converged else "Not converged"]]
        statistics += [[key, str(value) if isinstance(value, int) else number(value, 8)]
                       for key, value in fit.statistics().items()]
        fill_table(self.table_statistics, ["Statistic", "Value"], statistics)
        fill_table(self.table_anova, ["Source", "DF", "Sum of Squares", "Mean Square", "F Value", "Prob>F"],
                   [[source, str(df), number(ss), number(ms), number(f_value), number(p, 4)]
                    for source, df, ss, ms, f_value, p in fit.anova()])
        self._show_matrix()

    def report_text(self) -> str:
        """The report (Copy report): the function, the fit's status, the settings and the tables."""
        text = super().report_text()
        if not text:
            return text
        head, _newline, rest = text.partition("\n")
        lines = [head, f"Function\t{self.function.name}: {self.function.formula}", f"Fit status\t{self.fit.message}",
                 f"Tolerance\t{self.field_tolerance.value():g}", rest]
        if self.table_derived.rowCount():
            lines += ["", "Derived Parameters", table_text(self.table_derived)]
        return "\n".join(lines)

    def info(self) -> dict:
        """The fit for the Info tab of a window made of it."""
        fit = self.fit
        x_unit, y_unit = self._unit()
        low, high = self.range.values()
        info = {f"{self.title} of": f"{self.window.dataset.name}: {self._curve()[0]}",
                "Function": f"{self.function.name}: {self.function.formula}",
                "Range": f"{format_quantity(low, self.x_unit, 6)} … {format_quantity(high, self.x_unit, 6)}",
                "Points fitted": fit.n, "Weighting": self.combo_weight.currentText(), "Fit status": fit.message}
        for row, parameter in zip(fit.parameter_rows(), self.function.parameters):
            unit = parameter_unit(parameter.kind, x_unit, y_unit)
            info[row["name"]] = (f"{row['value']:.8g} (fixed)" if row["fixed"]
                                 else f"{row['value']:.8g} ± {row['error']:.4g}") + (f" {unit}" if unit else "")
        for row in fit.derived_rows():
            unit = parameter_unit(row["kind"], x_unit, y_unit)
            info[row["name"]] = f"{row['value']:.8g} ± {row['error']:.4g}" + (f" {unit}" if unit else "")
        statistics = fit.statistics()
        for key in ("R-Square (COD)", "Adj. R-Square", "Reduced Chi-Sqr", "Root-MSE (SD)"):
            info[key] = number(statistics[key], 8)
        return info

    def _short_title(self) -> str:
        return f"{self.function.name} fit"

    # ------------------------------------------------------------------- drawing
    def _draw(self, *_args) -> None:
        """The fitted curve (and its bands); before a fit, the curve of the current values, dashed."""
        if self.fit is not None:
            super()._draw()
            return
        self._remove_overlay()
        if not hasattr(self, "function") or not self.check_show_fit.isChecked() \
                or not np.all(np.isfinite(self.values)):
            return
        xs = self.curve_x()
        log_x, log_y = log_axes(self.plot)
        pen = pg.mkPen(QtGui.QColor(*self.btn_colour.colour), width=1.8, style=QtCore.Qt.PenStyle.DashLine)
        item = pg.PlotCurveItem(to_view(xs, log_x), to_view(self.function.evaluate(xs, self.values), log_y), pen=pen,
                                connect="finite")
        item.setToolTip("The curve of the current values (not fitted yet)")
        self._add(item)

    # ------------------------------------------------------------------- closing
    def _saved_settings(self) -> list[tuple[str, object]]:
        """(key, value) of the settings kept for the next time."""
        return [("function", self.function.name), ("category", self.combo_category.currentText()),
                ("auto", self.check_auto.isChecked()), ("iterations", self.spin_iterations.value()),
                ("tolerance", self.field_tolerance.value()), ("reinitialize", self.check_reinitialize.isChecked())]

    def save_settings(self) -> None:
        super().save_settings()
        if self.store is None:
            return
        for key, value in self._saved_settings():
            self.store.setValue(f"{self.STORE}/{key}", value)


class ForceDistanceFitDialog(NonlinearFitDialog):
    """Advanced process ▸ Fitting ▸ Force-distance curve fitting: the window of the Nonlinear curve fit with the models
    of force–distance curves (:data:`.force_curves.FD_FUNCTIONS`): the non-contact attractions (van der Waals of a
    sphere, cone, pyramid, flat cylinder; electrostatic) and the contact mechanics (Hertz, Sneddon, pyramid, flat punch,
    DMT, thin films).  Its settings are kept apart from the Nonlinear curve fit's."""

    TITLES = {"force_distance": "Force-Distance Curve Fit"}
    KIND = "force_distance"
    STORE = "fdfit"
    FUNCTIONS = FD_FUNCTIONS
    CATEGORIES = ["All models", *FD_CATEGORIES]
    DEFAULT_FUNCTION = DEFAULT_FD_FUNCTION
