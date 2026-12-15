# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Advanced process ▸ Fitting ▸ Linear fit / Polynomial fit of a curve window.

:class:`CurveFitDialog` stays open beside the curve window: the range fitted is a band on the window's graph (drag
it or its edges, or type its ends; a second, red band can leave out a range, e.g. a superconducting gap), the fitted
curve with its confidence and prediction bands is drawn on the graph and follows every change.  The settings:
the curve, the polynomial order, any coefficient fixed at a value, errors as weight (statistical, or σ / w from
another curve), errors scaled with √(reduced χ²), the confidence level, an apparent fit on log10 axes, the
points of the fitted curve.  The results: the equation, the parameters (value, standard error, t-value, Prob>|t|,
LCL, UCL), the statistics (R², adjusted R², reduced χ², root-MSE, Pearson's r, Durbin–Watson, AIC, BIC…), the
ANOVA table, the covariance and correlation matrices, the comparison of polynomial orders, the residual plot
(regular, standardized, studentized, studentized deleted; against X, the fitted values, the order or as a
histogram), X found from Y and Y from X.  *Copy report* copies them as a table; *Create window* opens the data with
the fitted curve (and bands), the residuals, the data − fit or data ÷ fit of the whole curve, or a table of the
fit of every curve plotted.  The residual graph has its own *Create window*, shown while the mouse is over it (user's
wish): the residuals as plotted (:meth:`CurveFitDialog.create_residual_plot_window`).

The helpers (:class:`NumberField`, :class:`GraphRange`, log-axis conversions, tables) are shared with the Peak
Analyzer (:mod:`.peak_analyzer`).
"""

from __future__ import annotations

import math

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import Axis, Channel, SpectrumData
from ..core.units import format_quantity, prefixed_unit
from . import graph_colours
from ..processing.fitting import (MAX_ORDER, RESIDUALS, WEIGHTS, best_order, compare_orders, fit_mask, fit_weights,
                                  polynomial_fit)
from .colour_bar import contrast_colour, set_axis_label
from .curve_style import CurveStyle, LineStyle
from .curve_tools import curve_colours
from .data_windows import add_create_window_button, style_plot
from .formula_view import FormulaView
from .representation import ColourButton

FIT_COLOUR = (220, 0, 0)  # (a curve without colour; else the colour standing out on the curve: contrast_colour)
MARKED_POINTS = 300       # more points fitted: marked by a light band along them instead of circles
RANGE_BRUSH = (0, 120, 255, 28)
RANGE_PEN = (0, 90, 220, 160)
EXCLUDE_BRUSH = (255, 40, 0, 32)
EXCLUDE_PEN = (220, 40, 0, 170)
RESIDUAL_PLOTS = {"x": "Residual vs. independent (X)", "fitted": "Residual vs. predicted value",
                  "order": "Residual vs. order of the points", "histogram": "Histogram of the residuals"}
SUPERSCRIPTS = "⁰¹²³⁴⁵⁶⁷⁸⁹"


# ------------------------------------------------------------------------ helpers
def number(value, digits: int = 6) -> str:
    """A number for the tables ("—" if not finite)."""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return str(value)
    return f"{value:.{digits}g}" if math.isfinite(value) else "—"


def log_axes(plot: pg.PlotWidget) -> tuple[bool, bool]:
    """(x, y) on a log10 scale in ``plot``."""
    ctrl = plot.getPlotItem().ctrl
    return ctrl.logXCheck.isChecked(), ctrl.logYCheck.isChecked()


def to_view(values, log: bool) -> np.ndarray:
    """Data values as placed in a graph: log10 on a logarithmic axis (none for values ≤ 0)."""
    values = np.asarray(values, dtype=float)
    if not log:
        return values
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(values > 0, np.log10(values), np.nan)


def from_view(value: float, log: bool) -> float:
    return 10.0 ** value if log else value


def polynomial_latex(order: int, names: list[str], log_x: bool = False, log_y: bool = False) -> str:
    """The formula of a straight line (``names``: Intercept, Slope) or polynomial (B0…Bn) as printed (LaTeX math);
    an apparent fit on log10 axes: of their logarithms."""
    x = r"\log_{10} x" if log_x else "x"
    y = r"\log_{10} y" if log_y else "y"

    def power(k: int) -> str:
        if k == 1:
            return x
        return rf"\left({x}\right)^{{{k}}}" if log_x else f"{x}^{{{k}}}"

    if names[:2] == ["Intercept", "Slope"]:
        return rf"{y} = \mathrm{{Intercept}} + \mathrm{{Slope}}\cdot {x}"
    return f"{y} = B_{{0}} + " + " + ".join(rf"B_{{{k}}}\,{power(k)}" for k in range(1, order + 1))


def power_unit(y_unit: str, x_unit: str, power: int) -> str:
    """The unit of the coefficient of x^power: "A", "A/V", "A/V²"..."""
    if power == 0 or not x_unit:
        return y_unit
    x_part = x_unit + (SUPERSCRIPTS[power] if power > 1 else "")
    return f"{y_unit}/{x_part}" if y_unit else f"1/{x_part}"


def fill_table(table: QtWidgets.QTableWidget, header: list[str], rows: list[list[str]],
               vertical: list[str] | None = None) -> None:
    """Read-only cells (numbers right-aligned)."""
    table.clear()
    table.setColumnCount(len(header))
    table.setRowCount(len(rows))
    table.setHorizontalHeaderLabels(header)
    if vertical is not None:
        table.setVerticalHeaderLabels(vertical)
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            item = QtWidgets.QTableWidgetItem(text)
            item.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsSelectable)
            if c > 0:
                item.setTextAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
            table.setItem(r, c, item)
    table.resizeColumnsToContents()


def results_table(rows: int = 0, columns: int = 0) -> QtWidgets.QTableWidget:
    table = QtWidgets.QTableWidget(rows, columns)
    table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setAlternatingRowColors(True)
    table.verticalHeader().setDefaultSectionSize(20)
    table.verticalHeader().hide()  # (the first column names the rows)
    table.horizontalHeader().setStretchLastSection(True)
    return table


def table_text(table: QtWidgets.QTableWidget) -> str:
    """A table as tab-separated text, its header first."""
    header = [table.horizontalHeaderItem(c).text() if table.horizontalHeaderItem(c) else ""
              for c in range(table.columnCount())]
    vertical = [table.verticalHeaderItem(r).text() if table.verticalHeaderItem(r) else None
                for r in range(table.rowCount())]
    named = any(v for v in vertical)
    lines = ["\t".join(([""] if named else []) + header)]
    for r in range(table.rowCount()):
        cells = [table.item(r, c).text() if table.item(r, c) else "" for c in range(table.columnCount())]
        lines.append("\t".join(([vertical[r] or ""] if named else []) + cells))
    return "\n".join(lines)


def preview_plot() -> pg.PlotWidget:
    """A small white graph in the program's style (the dialogs' previews)."""
    plot = pg.PlotWidget(background="w")
    style_plot(plot)
    plot.getPlotItem().hideButtons()
    plot.setMenuEnabled(False)
    return plot


class NumberField(QtWidgets.QLineEdit):
    """A number typed in a prefixed unit (e.g. mV) for a value kept in SI (V); ``edited`` when the user changes
    it."""

    edited = QtCore.Signal(float)

    def __init__(self, factor: float = 1.0, value: float = math.nan, width: int = 90):
        super().__init__()
        self.factor = factor or 1.0
        self._value = value
        self.setFixedWidth(width)
        validator = QtGui.QDoubleValidator(self)
        validator.setLocale(QtCore.QLocale.c())
        validator.setNotation(QtGui.QDoubleValidator.Notation.ScientificNotation)
        self.setValidator(validator)
        self.editingFinished.connect(self._finished)
        self.set_value(value)

    def value(self) -> float:
        return self._value

    def set_value(self, value: float) -> None:
        self._value = float(value)
        self.setText(f"{value / self.factor:.6g}" if math.isfinite(value) else "")

    def _finished(self) -> None:
        try:
            value = float(self.text().replace(",", ".")) * self.factor
        except ValueError:
            self.set_value(self._value)
            return
        if not math.isclose(value, self._value, rel_tol=1e-9, abs_tol=0.0) and math.isfinite(value):
            self._value = value
            self.edited.emit(value)


class GraphRange(QtCore.QObject):
    """A range of x drawn on a graph of curves as a band (drag it or its edges), in step with two
    :class:`NumberField` (From, To) — in data units, whatever the scale of the axis (log10)."""

    changed = QtCore.Signal()

    def __init__(self, plot: pg.PlotWidget, low: float, high: float, factor: float, brush=RANGE_BRUSH,
                 pen=RANGE_PEN, tip: str = ""):
        super().__init__(plot)
        self.plot = plot
        self.low, self.high = sorted((float(low), float(high)))
        self.field_from, self.field_to = NumberField(factor, self.low), NumberField(factor, self.high)
        self.region = pg.LinearRegionItem(brush=pg.mkBrush(brush), pen=pg.mkPen(pen, width=1.5),
                                          hoverBrush=pg.mkBrush(*brush[:3], min(255, brush[3] * 2)),
                                          hoverPen=pg.mkPen(pen, width=2.5))
        self.region.setZValue(-5)
        if tip:
            self.region.setToolTip(tip)
        self._busy = False
        self.place()
        plot.getPlotItem().vb.addItem(self.region, ignoreBounds=True)  # (not a curve: stays when they are drawn)
        self.region.sigRegionChanged.connect(self._dragged)
        self.field_from.edited.connect(lambda value: self.set_values(value, self.high))
        self.field_to.edited.connect(lambda value: self.set_values(self.low, value))

    def values(self) -> tuple[float, float]:
        return self.low, self.high

    def set_values(self, low: float, high: float) -> None:
        self.low, self.high = sorted((float(low), float(high)))
        self.field_from.set_value(self.low)
        self.field_to.set_value(self.high)
        self.place()
        self.changed.emit()

    def place(self) -> None:
        """The band where the values are (again after a change of the axis scale)."""
        log_x, _ = log_axes(self.plot)
        ends = to_view([self.low, self.high], log_x)
        if not np.all(np.isfinite(ends)):  # (log scale, values ≤ 0: from the smallest positive one)
            ends = np.where(np.isfinite(ends), ends, -300.0)
        self._busy = True
        try:
            self.region.setRegion((float(ends[0]), float(ends[1])))
        finally:
            self._busy = False

    def _dragged(self, *_args) -> None:
        if self._busy:
            return
        log_x, _ = log_axes(self.plot)
        low, high = sorted(from_view(v, log_x) for v in self.region.getRegion())
        self.low, self.high = low, high
        self.field_from.set_value(low)
        self.field_to.set_value(high)
        self.changed.emit()

    def set_visible(self, visible: bool) -> None:
        self.region.setVisible(visible)
        for field in (self.field_from, self.field_to):
            field.setEnabled(visible)

    def remove(self) -> None:
        try:
            if self.region.scene() is not None:
                self.plot.getPlotItem().vb.removeItem(self.region)
        except RuntimeError:  # (the graph was closed)
            pass


def curve_output_style(lines: dict[int, LineStyle]) -> dict:
    """Display settings of a new window of curves with these lines (Create window)."""
    style = CurveStyle()
    style.lines = dict(lines)
    return style.to_dict()


def data_line() -> LineStyle:
    """The data of a fit in its window: grey line with small hollow circles."""
    return LineStyle(colour=(70, 70, 70), width=1.0, symbol="o", symbol_size=4, hollow=True)


def standing_out(plot: pg.PlotWidget, index: int) -> tuple[int, int, int]:
    """A colour standing out on curve ``index`` of ``plot`` (and on white): what is drawn over it (fit, baseline)."""
    colours = curve_colours(plot)
    if not 0 <= index < len(colours):
        return FIT_COLOUR
    colour = contrast_colour(colours[index])
    return colour.red(), colour.green(), colour.blue()


# ------------------------------------------------------------------- the dialog
class CurveFitDialog(QtWidgets.QDialog):
    """Linear Fit / Polynomial Fit of a curve of a window (see the module's description); the base of the Nonlinear
    curve fit (:class:`.nlfit_dialog.NonlinearFitDialog`)."""

    open_dataset = QtCore.Signal(object, dict)  # Create window: (dataset, its display settings)
    status = QtCore.Signal(str)                 # for the main window's status bar
    TITLES = {"linear": "Linear Fit", "polynomial": "Polynomial Fit"}  # of each kind

    def __init__(self, window, plot: pg.PlotWidget, kind: str = "linear", parent=None,
                 store: QtCore.QSettings | None = None):
        super().__init__(parent)
        self.window, self.plot, self.kind = window, plot, kind
        self.store = store
        self.curves = window.plotted_curves(plot)
        if not self.curves:
            raise ValueError("The graph shows no curve (tick the channels)")
        self.title = self.TITLES[kind]
        self.setWindowTitle(f"{self.title} — {window.dataset.name}")
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.WindowType.WindowMinMaxButtonsHint)
        self.x_name, self.x_unit = window.x_quantity(plot)
        x_all = np.concatenate([np.asarray(c[1], dtype=float) for c in self.curves])
        x_all = x_all[np.isfinite(x_all)]
        self.x_extent = (float(x_all.min()), float(x_all.max())) if x_all.size else (0.0, 1.0)
        self.x_factor, self.x_shown = prefixed_unit(max(abs(v) for v in self.x_extent), self.x_unit)
        self.fit = None             # the last PolynomialFit
        self.fit_data = None        # (x, y, mask, apparent (log x, log y)) of the last fit
        self.order_rows: list[dict] = []
        self._timer = QtCore.QTimer(self, singleShot=True, interval=0)
        self._timer.timeout.connect(self.compute)
        self._overlay: list[pg.GraphicsObject] = []
        value = (lambda key, default, kind_=str: store.value(f"fit/{key}", default, type=kind_)) if store \
            else (lambda key, default, kind_=str: default)

        # -- settings ------------------------------------------------------------------
        settings_tabs = self.settings_tabs = QtWidgets.QTabWidget()
        self.range = GraphRange(plot, *self.x_extent, self.x_factor,
                                tip="The range fitted: drag it or its edges (or type From and To)")
        self.exclude = GraphRange(plot, *self._middle(), self.x_factor, brush=EXCLUDE_BRUSH, pen=EXCLUDE_PEN,
                                  tip="Left out of the fit: drag it or its edges")
        for page, title in self._settings_pages(value):
            settings_tabs.addTab(page, title)
        settings_tabs.setMinimumWidth(380)

        # -- results -------------------------------------------------------------------
        self.label_equation = QtWidgets.QLabel()
        self.label_equation.setWordWrap(True)
        self.label_equation.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.label_equation.setStyleSheet("QLabel { background: #fffbe8; border: 1px solid #e0d5a8; "
                                          "padding: 4px 6px; font-weight: bold; }")
        self.table_parameters = results_table()
        self.table_statistics = results_table()
        self.table_anova = results_table()
        self.table_covariance = results_table()
        self.combo_matrix = QtWidgets.QComboBox()
        self.combo_matrix.addItems(["Covariance matrix", "Correlation matrix"])
        matrix_page = QtWidgets.QWidget()
        matrix_layout = QtWidgets.QVBoxLayout(matrix_page)
        matrix_layout.setContentsMargins(0, 0, 0, 0)
        matrix_layout.addWidget(self.combo_matrix)
        matrix_layout.addWidget(self.table_covariance, 1)
        self.result_tabs = QtWidgets.QTabWidget()
        self.result_tabs.addTab(self.table_parameters, "Parameters")
        self.result_tabs.addTab(self.table_statistics, "Statistics")
        self.result_tabs.addTab(self.table_anova, "ANOVA")
        self.result_tabs.addTab(matrix_page, "Covariance")
        if kind == "polynomial":
            self.table_orders = results_table()
            self.result_tabs.addTab(self.table_orders, "Compare orders")
        self.residual_plot = preview_plot()
        self.residual_plot.setMinimumHeight(150)
        self.residual_items = pg.ScatterPlotItem(size=5, pen=pg.mkPen(40, 40, 40), brush=pg.mkBrush(90, 140, 220))
        self.residual_bars = pg.BarGraphItem(x=[], height=[], width=1, brush=pg.mkBrush(90, 140, 220))
        self.residual_plot.addItem(self.residual_bars)
        self.residual_plot.addItem(self.residual_items)
        self.residual_plot.addItem(graph_colours.ink(pg.InfiniteLine(
            0.0, angle=0, pen=pg.mkPen((0, 0, 0), width=1, style=QtCore.Qt.PenStyle.DashLine)), self.residual_plot))
        # (in its corner while the mouse is over it, every fit's — user's wish)
        add_create_window_button(self.residual_plot, self.create_residual_plot_window)
        results = QtWidgets.QWidget()
        results_layout = QtWidgets.QVBoxLayout(results)
        results_layout.setContentsMargins(0, 0, 0, 0)
        results_layout.addWidget(self.label_equation)
        results_layout.addWidget(self.result_tabs, 3)
        results_layout.addWidget(self.residual_plot, 2)
        split = QtWidgets.QSplitter()
        split.addWidget(settings_tabs)
        split.addWidget(results)
        split.setStretchFactor(1, 1)

        # -- buttons -------------------------------------------------------------------
        self.check_auto = QtWidgets.QCheckBox("Auto update")
        self.check_auto.setChecked(True)
        self.check_auto.setToolTip("Fit again at each change (range, settings, the curves of the window)")
        self.btn_fit = QtWidgets.QPushButton("Fit")
        self.btn_fit.setToolTip("Fit now")
        self.btn_copy = QtWidgets.QPushButton("Copy report")
        self.btn_copy.setToolTip("Copy the equation, parameters, statistics and ANOVA as a table (paste in a "
                                 "spreadsheet, a text...)")
        self.btn_create = QtWidgets.QToolButton()
        self.btn_create.setText("Create window")
        self.btn_create.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.btn_create.setToolTip("The points fitted and the fitted curve (with the bands shown) in a new window; "
                                   "the arrow: the residuals, data − fit, data ÷ fit, every curve fitted")
        menu = QtWidgets.QMenu(self.btn_create)
        for text, what, tip in (("Data and fitted curve", "fit", "The points fitted, the fitted curve (and the bands "
                                                                  "shown) in a new window"),
                                ("Residuals", "residuals", "The residuals chosen (Residuals tab) against X"),
                                ("Data − fit (whole curve)", "subtract", "The whole curve minus the fitted "
                                                                         "polynomial (e.g. a background taken away)"),
                                ("Data ÷ fit (whole curve)", "divide", "The whole curve divided by the fitted "
                                                                       "polynomial (e.g. normalised by a background)")):
            action = menu.addAction(text, lambda w=what: self.create_window(w))
            action.setToolTip(tip)
            if what == "residuals":
                menu.addSeparator()
        menu.addSeparator()
        menu.addAction("Fit every curve plotted (table)...", self.fit_all_curves)
        menu.setToolTipsVisible(True)
        self.btn_create.setMenu(menu)
        self.btn_create.clicked.connect(lambda: self.create_window("fit"))
        self.btn_close = QtWidgets.QPushButton("Close")
        buttons = QtWidgets.QHBoxLayout()
        for widget in (self.check_auto, self.btn_fit):
            buttons.addWidget(widget)
        buttons.addStretch(1)
        for widget in (self.btn_copy, self.btn_create, self.btn_close):
            buttons.addWidget(widget)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(split, 1)
        layout.addLayout(buttons)

        # -- connections ---------------------------------------------------------------
        self.range.changed.connect(self._changed)
        self.exclude.changed.connect(self._changed)
        self.combo_matrix.currentIndexChanged.connect(self._show_matrix)
        self.check_auto.toggled.connect(lambda on: (self.btn_fit.setEnabled(not on), on and self._changed()))
        self.btn_fit.setEnabled(False)
        self.btn_fit.clicked.connect(self.compute)
        self.btn_copy.clicked.connect(self.copy_report)
        self.btn_close.clicked.connect(self.close)
        ctrl = plot.getPlotItem().ctrl
        for check in (ctrl.logXCheck, ctrl.logYCheck):
            check.toggled.connect(self._scale_changed)
        window.destroyed.connect(self.close)
        self.resize(1050, 640)
        self._update_enabled()
        self._start()

    def _start(self) -> None:
        """At the end of the construction: fit at once."""
        self.compute()

    # ------------------------------------------------------------------ settings tabs
    def _settings_pages(self, value) -> list[tuple[QtWidgets.QWidget, str]]:
        """(page, title) of the settings tabs, in order (Input first: the others use its curve)."""
        return [(self._input_tab(), "Input"), (self._control_tab(value), "Fit Control"),
                (self._curve_tab(value), "Fitted Curve"), (self._residual_tab(value), "Residuals"),
                (self._find_tab(), "Find X/Y")]

    def _middle(self) -> tuple[float, float]:
        low, high = self.x_extent
        if low < 0 < high:  # (a range around zero bias: e.g. a superconducting gap)
            return -0.25 * min(-low, high), 0.25 * min(-low, high)
        return low + 0.4 * (high - low), low + 0.6 * (high - low)

    def _input_tab(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        self.combo_curve = QtWidgets.QComboBox()
        for name, *_rest in self.curves:
            self.combo_curve.addItem(name)
        self.combo_curve.setToolTip("The curve of the graph to fit (as plotted: with the window's processing)")
        self.combo_curve.currentIndexChanged.connect(self._curve_changed)
        form.addRow("Curve:", self.combo_curve)
        unit = f" ({self.x_shown})" if self.x_shown else ""
        box = QtWidgets.QGroupBox(f"Range of {self.x_name} fitted")
        grid = QtWidgets.QGridLayout(box)
        grid.addWidget(QtWidgets.QLabel(f"From{unit}:"), 0, 0)
        grid.addWidget(self.range.field_from, 0, 1)
        grid.addWidget(QtWidgets.QLabel(f"To{unit}:"), 1, 0)
        grid.addWidget(self.range.field_to, 1, 1)
        whole, view = QtWidgets.QPushButton("Whole curve"), QtWidgets.QPushButton("Zoomed view")
        whole.setToolTip("Fit the whole curve")
        view.setToolTip("Fit the part of the curve shown in the graph (zoom in the window first)")
        whole.clicked.connect(self._whole_curve)
        view.clicked.connect(self._zoomed_view)
        grid.addWidget(whole, 0, 2)
        grid.addWidget(view, 1, 2)
        box.setToolTip("Drag the blue band on the window's graph, or its edges, or type the ends")
        form.addRow(box)
        self.check_exclude = QtWidgets.QCheckBox("Leave a range out of the fit")
        self.check_exclude.setToolTip("A red band on the graph: its points are not fitted (e.g. the gap of a "
                                      "superconductor, to fit the background around it)")
        self.check_exclude.toggled.connect(self._update_enabled)
        self.check_exclude.toggled.connect(self._changed)
        form.addRow(self.check_exclude)
        exclude = QtWidgets.QGridLayout()
        exclude.addWidget(QtWidgets.QLabel(f"From{unit}:"), 0, 0)
        exclude.addWidget(self.exclude.field_from, 0, 1)
        exclude.addWidget(QtWidgets.QLabel(f"To{unit}:"), 1, 0)
        exclude.addWidget(self.exclude.field_to, 1, 1)
        symmetric = QtWidgets.QPushButton("Symmetric about 0")
        symmetric.setToolTip("The excluded range from −a to +a (a: the larger of its ends)")
        symmetric.clicked.connect(self._symmetric_exclude)
        exclude.addWidget(symmetric, 0, 2)
        form.addRow(exclude)
        self.label_points = QtWidgets.QLabel()
        self.label_points.setStyleSheet("color: #555;")
        form.addRow(self.label_points)
        return page

    def _control_tab(self, value) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        self.spin_order = QtWidgets.QSpinBox()
        self.spin_order.setRange(1, MAX_ORDER)
        self.spin_order.setValue(1 if self.kind == "linear" else max(1, min(MAX_ORDER, value("order", 2, int))))
        self.spin_order.setToolTip("Polynomial order: y = B0 + B1·x + … + Bn·xⁿ")
        if self.kind != "linear":
            row = QtWidgets.QHBoxLayout()
            row.addWidget(self.spin_order)
            self.btn_best = QtWidgets.QPushButton("Find best order")
            self.btn_best.setToolTip("Fit the orders 1 to 9 to the same points and take the one with the lowest BIC "
                                     "(the best compromise between closeness and number of terms); the comparison "
                                     "in the Compare orders tab")
            self.btn_best.clicked.connect(self.find_best_order)
            row.addWidget(self.btn_best)
            row.addStretch(1)
            form.addRow("Polynomial order:", row)
            self.spin_order.valueChanged.connect(self._order_changed)
        self.formula_view = FormulaView()
        form.addRow("Formula:", self.formula_view)
        self.table_fixed = QtWidgets.QTableWidget(0, 4)
        self.table_fixed.setHorizontalHeaderLabels(["Parameter", "Fixed", "Value when fixed", "Unit"])
        self.table_fixed.verticalHeader().hide()
        self.table_fixed.verticalHeader().setDefaultSectionSize(20)
        self.table_fixed.horizontalHeader().setStretchLastSection(True)
        self.table_fixed.setToolTip("Tick Fixed to keep a parameter at the value typed (e.g. Intercept = 0: a line "
                                    "through the origin); the others are fitted")
        self.table_fixed.setMinimumHeight(90)
        self.table_fixed.itemChanged.connect(self._changed)
        form.addRow(self.table_fixed)
        self._fill_fixed_table()
        self._error_rows(form, value)
        self.check_apparent = QtWidgets.QCheckBox("Apparent fit (on the log10 axes shown)")
        self.check_apparent.setToolTip("With a logarithmic axis: fit log10 of the values, as the curve looks (e.g. a "
                                       "straight line on log–log axes: a power law)")
        self.check_apparent.toggled.connect(self._changed)
        self.check_apparent.toggled.connect(self._show_formula)
        form.addRow(self.check_apparent)
        self._show_formula()
        return page

    def _show_formula(self, *_args) -> None:
        """Fit Control ▸ Formula: the line or polynomial fitted, as printed."""
        if not hasattr(self, "check_apparent"):  # (the nonlinear fits show their functions' formulas)
            return
        log_x, log_y = self._apparent()
        names = self._names()
        fallback = ("log10(y)" if log_y else "y") + " = " + " + ".join(
            name + ("" if k == 0 else "·" + ("log10(x)" if log_x else "x") + (f"^{k}" if k > 1 else ""))
            for k, name in enumerate(names))
        self.formula_view.set_latex(polynomial_latex(self.order(), names, log_x, log_y), fallback)

    def _error_rows(self, form: QtWidgets.QFormLayout, value) -> None:
        """Errors as weight (σ / w from another curve), errors scaled with √(reduced χ²) and the confidence level."""
        self.combo_weight = QtWidgets.QComboBox()
        for key, text in WEIGHTS.items():
            self.combo_weight.addItem(text, key)
        self.combo_weight.setToolTip("Errors as weight: each point weighted w in Σ w (y − ŷ)²")
        self.combo_sigma = QtWidgets.QComboBox()
        self.combo_sigma.setToolTip("The curve of the graph giving σ (instrumental) or w (direct weight), on the same "
                                    "points as the fitted curve")
        form.addRow("Errors as weight:", self.combo_weight)
        form.addRow("σ / w from:", self.combo_sigma)
        self._fill_sigma_curves()
        index = self.combo_weight.findData(value("weight", "none"))
        self.combo_weight.setCurrentIndex(max(index, 0))
        self.combo_weight.currentIndexChanged.connect(self._update_enabled)
        self.combo_weight.currentIndexChanged.connect(self._changed)
        self.combo_sigma.currentIndexChanged.connect(self._changed)
        self.check_scale = QtWidgets.QCheckBox("Scale errors with √(reduced χ²)")
        self.check_scale.setChecked(value("scale_error", True, bool))
        self.check_scale.setToolTip("The standard errors of the parameters from the scatter of the points (on), or "
                                    "from the weights alone (off: instrumental weights giving the true σ)")
        self.check_scale.toggled.connect(self._changed)
        form.addRow(self.check_scale)
        self.spin_confidence = QtWidgets.QDoubleSpinBox()
        self.spin_confidence.setRange(50.0, 99.99)
        self.spin_confidence.setDecimals(2)
        self.spin_confidence.setSuffix(" %")
        self.spin_confidence.setValue(value("confidence", 95.0, float))
        self.spin_confidence.setToolTip("Confidence level of the limits of the parameters (LCL, UCL) and of the bands")
        self.spin_confidence.valueChanged.connect(self._changed)
        form.addRow("Confidence level:", self.spin_confidence)

    def _curve_tab(self, value) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        self.radio_points = QtWidgets.QRadioButton("Evenly spaced points:")
        self.radio_data_x = QtWidgets.QRadioButton("At the X of the data")
        self.spin_points = QtWidgets.QSpinBox()
        self.spin_points.setRange(2, 100_000)
        self.spin_points.setValue(value("points", 1000, int))
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.radio_points)
        row.addWidget(self.spin_points)
        row.addStretch(1)
        form.addRow(row)
        form.addRow(self.radio_data_x)
        (self.radio_data_x if value("data_x", False, bool) else self.radio_points).setChecked(True)
        self.combo_extent = QtWidgets.QComboBox()
        self.combo_extent.addItems(["The range fitted", "The whole curve", "The range fitted ± a margin"])
        self.spin_margin = QtWidgets.QDoubleSpinBox()
        self.spin_margin.setRange(0.0, 100.0)
        self.spin_margin.setSuffix(" %")
        self.spin_margin.setValue(10.0)
        self.spin_margin.setToolTip("Margin each side, a share of the range fitted")
        extent = QtWidgets.QHBoxLayout()
        extent.addWidget(self.combo_extent, 1)
        extent.addWidget(self.spin_margin)
        form.addRow("X range:", extent)
        box = QtWidgets.QGroupBox("On the window's graph")
        grid = QtWidgets.QVBoxLayout(box)
        self.check_show_fit = QtWidgets.QCheckBox("Fitted curve")
        self.check_show_fit.setChecked(True)
        self.check_confidence = QtWidgets.QCheckBox("Confidence band (where the fitted curve lies)")
        self.check_confidence.setChecked(value("show_confidence", True, bool))
        self.check_prediction = QtWidgets.QCheckBox("Prediction band (where a new point would lie)")
        self.check_prediction.setChecked(value("show_prediction", False, bool))
        self.check_used = QtWidgets.QCheckBox("Mark the points fitted")
        self.check_used.setChecked(value("show_used", True, bool))
        for check in (self.check_show_fit, self.check_confidence, self.check_prediction, self.check_used):
            grid.addWidget(check)
            check.toggled.connect(self._draw)
        colour = QtWidgets.QHBoxLayout()
        colour.addWidget(QtWidgets.QLabel("Colour:"))
        self.btn_colour = ColourButton(standing_out(self.plot, self.combo_curve.currentIndex()),
                                       "Colour of the fitted curve")
        self.btn_colour.setToolTip("Colour of the fitted curve and its bands (at first: one standing out on the "
                                   "curve fitted)")
        self._own_colour = False  # chosen by the user: kept for every curve
        self.btn_colour.colour_changed.connect(lambda _c: (setattr(self, "_own_colour", True), self._draw()))
        colour.addWidget(self.btn_colour)
        colour.addStretch(1)
        grid.addLayout(colour)
        form.addRow(box)
        for widget in (self.radio_points, self.radio_data_x):
            widget.toggled.connect(self._changed)
        self.spin_points.valueChanged.connect(self._changed)
        self.combo_extent.currentIndexChanged.connect(self._update_enabled)
        self.combo_extent.currentIndexChanged.connect(self._changed)
        self.spin_margin.valueChanged.connect(self._changed)
        return page

    def _residual_tab(self, value) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        self.combo_residual = QtWidgets.QComboBox()
        for key, text in RESIDUALS.items():
            self.combo_residual.addItem(text, key)
        self.combo_residual.setCurrentIndex(max(self.combo_residual.findData(value("residuals", "regular")), 0))
        self.combo_residual.setToolTip("Regular: y − ŷ; standardized: divided by the root-MSE; studentized: also by "
                                       "√(1 − leverage); studentized deleted: as if the point were not fitted "
                                       "(|value| > 3: an outlier)")
        self.combo_residual_plot = QtWidgets.QComboBox()
        for key, text in RESIDUAL_PLOTS.items():
            self.combo_residual_plot.addItem(text, key)
        form.addRow("Residuals:", self.combo_residual)
        form.addRow("Plot:", self.combo_residual_plot)
        self.label_outliers = QtWidgets.QLabel()
        self.label_outliers.setWordWrap(True)
        form.addRow(self.label_outliers)
        self.combo_residual.currentIndexChanged.connect(self._draw_residuals)
        self.combo_residual_plot.currentIndexChanged.connect(self._draw_residuals)
        return page

    def _find_tab(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        y_box = QtWidgets.QGroupBox("Find X from Y")
        y_grid = QtWidgets.QGridLayout(y_box)
        self.edit_find_y = QtWidgets.QLineEdit()
        self.edit_find_y.setPlaceholderText("Y (SI, e.g. 1.5e-9)")
        self.edit_find_y.setToolTip("A value of the fitted curve, in the unit of the curve (SI: A, S, V...)")
        btn_y = QtWidgets.QPushButton("Find X")
        self.label_found_x = QtWidgets.QLabel()
        self.label_found_x.setWordWrap(True)
        self.label_found_x.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        y_grid.addWidget(self.edit_find_y, 0, 0)
        y_grid.addWidget(btn_y, 0, 1)
        y_grid.addWidget(self.label_found_x, 1, 0, 1, 2)
        x_box = QtWidgets.QGroupBox("Find Y from X")
        x_grid = QtWidgets.QGridLayout(x_box)
        self.field_find_x = NumberField(self.x_factor, 0.0 if self.x_extent[0] <= 0 <= self.x_extent[1]
                                        else self.x_extent[0])
        btn_x = QtWidgets.QPushButton("Find Y")
        self.label_found_y = QtWidgets.QLabel()
        self.label_found_y.setWordWrap(True)
        self.label_found_y.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        x_grid.addWidget(QtWidgets.QLabel(f"X ({self.x_shown}):" if self.x_shown else "X:"), 0, 0)
        x_grid.addWidget(self.field_find_x, 0, 1)
        x_grid.addWidget(btn_x, 0, 2)
        x_grid.addWidget(self.label_found_y, 1, 0, 1, 3)
        layout.addWidget(y_box)
        layout.addWidget(x_box)
        layout.addStretch(1)
        btn_y.clicked.connect(self.find_x)
        self.edit_find_y.returnPressed.connect(self.find_x)
        btn_x.clicked.connect(self.find_y)
        self.field_find_x.edited.connect(lambda _v: self.find_y())
        return page

    # --------------------------------------------------------------------- settings
    def order(self) -> int:
        return 1 if self.kind == "linear" else self.spin_order.value()

    def _names(self) -> list[str]:
        return ["Intercept", "Slope"] if self.kind == "linear" else [f"B{k}" for k in range(self.order() + 1)]

    def _fill_fixed_table(self) -> None:
        """One row per parameter (fixed states kept for the parameters already there)."""
        kept = self.fixed()
        texts = {}
        for r in range(self.table_fixed.rowCount()):
            item = self.table_fixed.item(r, 2)
            texts[r] = item.text() if item else "0"
        unit = self._unit()
        self.table_fixed.blockSignals(True)
        names = self._names()
        self.table_fixed.setRowCount(len(names))
        for k, name in enumerate(names):
            label = QtWidgets.QTableWidgetItem(name)
            label.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled)
            check = QtWidgets.QTableWidgetItem()
            check.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
            check.setCheckState(QtCore.Qt.CheckState.Checked if k in kept else QtCore.Qt.CheckState.Unchecked)
            text = QtWidgets.QTableWidgetItem(texts.get(k, "0"))
            text.setToolTip("The value of the parameter when Fixed is ticked (SI units)")
            unit_item = QtWidgets.QTableWidgetItem(power_unit(unit[1], unit[0], k))
            unit_item.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled)
            for c, item in enumerate((label, check, text, unit_item)):
                self.table_fixed.setItem(k, c, item)
        self.table_fixed.blockSignals(False)
        self.table_fixed.resizeColumnsToContents()

    def fixed(self) -> dict[int, float]:
        """Power -> value of the parameters ticked Fixed."""
        out = {}
        for r in range(self.table_fixed.rowCount()):
            check, text = self.table_fixed.item(r, 1), self.table_fixed.item(r, 2)
            if check is not None and check.checkState() == QtCore.Qt.CheckState.Checked:
                try:
                    out[r] = float((text.text() if text else "0").replace(",", "."))
                except ValueError:
                    out[r] = 0.0
        return out

    def set_fixed(self, power: int, value: float | None) -> None:
        """Fix parameter ``power`` at ``value`` (None: fitted)."""
        self.table_fixed.item(power, 2).setText(f"{value:.10g}" if value is not None else "0")
        self.table_fixed.item(power, 1).setCheckState(
            QtCore.Qt.CheckState.Checked if value is not None else QtCore.Qt.CheckState.Unchecked)

    def _fill_sigma_curves(self) -> None:
        current = self.combo_sigma.currentText()
        self.combo_sigma.blockSignals(True)
        self.combo_sigma.clear()
        chosen = self.combo_curve.currentIndex()
        size = len(self.curves[chosen][1]) if 0 <= chosen < len(self.curves) else -1
        for k, (name, x, _y, _unit) in enumerate(self.curves):
            if k != chosen and len(x) == size:
                self.combo_sigma.addItem(name, k)
        index = self.combo_sigma.findText(current)
        self.combo_sigma.setCurrentIndex(index if index >= 0 else 0)
        self.combo_sigma.blockSignals(False)

    def _update_enabled(self, *_args) -> None:
        self.exclude.set_visible(self.check_exclude.isChecked())
        weight = self.combo_weight.currentData()
        self.combo_sigma.setEnabled(weight in ("instrumental", "direct"))
        self.spin_margin.setEnabled(self.combo_extent.currentIndex() == 2)
        log_x, log_y = log_axes(self.plot)
        if hasattr(self, "check_apparent"):  # (the nonlinear fit has none)
            self.check_apparent.setEnabled(log_x or log_y)

    def _unit(self) -> tuple[str, str]:
        """(x unit, y unit) of the parameters (an apparent fit on log axes: none for the log ones)."""
        index = max(self.combo_curve.currentIndex(), 0) if hasattr(self, "combo_curve") else 0
        y_unit = self.curves[index][3] if index < len(self.curves) else ""
        log_x, log_y = self._apparent()
        return ("" if log_x else self.x_unit), ("" if log_y else y_unit)

    def _apparent(self) -> tuple[bool, bool]:
        if not hasattr(self, "check_apparent") or not self.check_apparent.isChecked():
            return False, False
        return log_axes(self.plot)

    # --------------------------------------------------------------------- reactions
    def _changed(self, *_args) -> None:
        if self.check_auto.isChecked():
            self._timer.start()

    def _curve_changed(self, *_args) -> None:
        self._fill_sigma_curves()
        self._fill_fixed_table()
        if not self._own_colour:
            self.btn_colour.set_colour(standing_out(self.plot, self.combo_curve.currentIndex()))
        self._changed()

    def _order_changed(self, *_args) -> None:
        self._fill_fixed_table()
        self._show_formula()
        self._changed()

    def _scale_changed(self, *_args) -> None:
        self.range.place()
        self.exclude.place()
        self._update_enabled()
        self._show_formula()
        self.compute()

    def _whole_curve(self) -> None:
        name, x, y, _unit = self._curve()
        ok = np.isfinite(x) & np.isfinite(y)
        if ok.any():
            self.range.set_values(float(x[ok].min()), float(x[ok].max()))

    def _zoomed_view(self) -> None:
        log_x, _ = log_axes(self.plot)
        (x0, x1), _ = self.plot.getPlotItem().vb.viewRange()
        self.range.set_values(from_view(x0, log_x), from_view(x1, log_x))

    def _symmetric_exclude(self) -> None:
        a = max(abs(v) for v in self.exclude.values())
        self.exclude.set_values(-a, a)

    # ------------------------------------------------------------------------- fit
    def _curve(self) -> tuple[str, np.ndarray, np.ndarray, str]:
        return self.curves[max(self.combo_curve.currentIndex(), 0)]

    def _refresh_curves(self) -> None:
        """The curves as the window plots them now (the window may have drawn them again: processing, channels)."""
        try:
            curves = self.window.plotted_curves(self.plot)
        except RuntimeError:  # (the window was closed)
            return
        if not curves:
            return
        names = [c[0] for c in curves]
        if names != [c[0] for c in self.curves]:
            current = self.combo_curve.currentText()
            self.combo_curve.blockSignals(True)
            self.combo_curve.clear()
            self.combo_curve.addItems(names)
            self.combo_curve.setCurrentIndex(names.index(current) if current in names else 0)
            self.combo_curve.blockSignals(False)
            self.curves = curves
            self._fill_sigma_curves()
        self.curves = curves

    def weights(self, y: np.ndarray) -> np.ndarray | None:
        kind = self.combo_weight.currentData()
        other = None
        if kind in ("instrumental", "direct"):
            index = self.combo_sigma.currentData()
            if index is None:
                raise ValueError("Errors as weight: the graph has no other curve on the same points to give σ / w "
                                 "(plot it in the window, e.g. tick its channel)")
            other = np.asarray(self.curves[index][2], dtype=float)
        return fit_weights(kind, y, other)

    def fit_curve(self, x: np.ndarray, y: np.ndarray, weights=None):
        """The fit of (x, y) with the dialog's settings (range, excluded range, fixed parameters, confidence):
        (fit, mask of the points fitted)."""
        exclude = self.exclude.values() if self.check_exclude.isChecked() else None
        low, high = self.range.values()
        mask = fit_mask(x, y, low, high, exclude, weights)
        log_x, log_y = self._apparent()
        fx, fy = to_view(x, log_x), to_view(y, log_y)
        mask &= np.isfinite(fx) & np.isfinite(fy)
        fit = polynomial_fit(fx[mask], fy[mask], self.order(), weights=None if weights is None else weights[mask],
                             fixed=self.fixed(), confidence=self.spin_confidence.value() / 100.0,
                             scale_error=self.check_scale.isChecked(), names=self._names())
        return fit, mask

    def compute(self) -> None:
        """Fit with the settings, show the results and draw the fitted curve."""
        self._timer.stop()
        self._refresh_curves()
        name, x, y, unit = self._curve()
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        try:
            weights = self.weights(y)
            self.fit, mask = self.fit_curve(x, y, weights)
        except ValueError as exc:
            self.fit = self.fit_data = None
            self.label_equation.setText(f"<span style='color:#b00000'>{exc}</span>")
            for table in (self.table_parameters, self.table_statistics, self.table_anova, self.table_covariance):
                table.clear()
                table.setRowCount(0)
            self.label_points.setText("")
            self._draw()
            self._draw_residuals()
            return
        self.fit_data = (x, y, mask, self._apparent())
        excluded = 0
        if self.check_exclude.isChecked():
            low, high = self.range.values()
            a, b = self.exclude.values()
            with np.errstate(invalid="ignore"):
                excluded = int(np.sum((x >= low) & (x <= high) & (x > a) & (x < b)))
        self.label_points.setText(f"{self.fit.n} points fitted" + (f" ({excluded} left out)" if excluded else ""))
        self._show_results()
        self._draw()
        self._draw_residuals()
        stats = self.fit.statistics()
        self.status.emit(f"{self.title} of {name}: R² = {number(stats['R-Square (COD)'], 6)}, "
                         f"adj. R² = {number(stats['Adj. R-Square'], 6)}, {self.fit.n} points")

    def find_best_order(self) -> int | None:
        """Polynomial fit ▸ Find best order: the orders compared on the points of the range; the one with the
        lowest BIC chosen."""
        name, x, y, unit = self._curve()
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        try:
            weights = self.weights(y)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, self.title, str(exc))
            return None
        exclude = self.exclude.values() if self.check_exclude.isChecked() else None
        mask = fit_mask(x, y, *self.range.values(), exclude, weights)
        log_x, log_y = self._apparent()
        fx, fy = to_view(x, log_x), to_view(y, log_y)
        mask &= np.isfinite(fx) & np.isfinite(fy)
        self.order_rows = compare_orders(fx[mask], fy[mask], None if weights is None else weights[mask])
        best = best_order(self.order_rows)
        fill_table(self.table_orders, ["Order", "DF", "Residual Sum of Squares", "Reduced Chi-Sqr", "Adj. R-Square",
                                       "AIC", "BIC", "F (vs. order − 1)", "Prob>F"],
                   [[str(r["order"]) + (" ✔" if r["order"] == best else ""), str(r["dof"]), number(r["rss"]),
                     number(r["reduced_chi2"]), number(r["adj_r2"], 8), number(r["aic"]), number(r["bic"]),
                     number(r["f"]), number(r["prob"], 4)] for r in self.order_rows])
        self.result_tabs.setCurrentWidget(self.table_orders)
        if best is not None:
            self.spin_order.setValue(best)
        return best

    # --------------------------------------------------------------------- results
    def _show_results(self) -> None:
        fit = self.fit
        x_unit, y_unit = self._unit()
        log_x, log_y = self._apparent()
        x_name = "log10(x)" if log_x else "x"
        y_name = "log10(y)" if log_y else "y"
        self.label_equation.setText(f"{fit.equation(6, x_name, y_name)}   "
                                    f"<span style='font-weight:normal;color:#555'>(x: {self.x_name} in "
                                    f"{self.x_unit or 'no unit'}, y in {self._curve()[3] or 'no unit'}, SI)</span>")
        rows = []
        for k, row in enumerate(fit.parameter_rows()):
            fixed = row["fixed"]
            rows.append([row["name"], number(row["value"], 8), "(fixed)" if fixed else number(row["error"]),
                         "" if fixed else number(row["t"], 5), "" if fixed else number(row["prob"], 4),
                         number(row["lcl"]), number(row["ucl"]), power_unit(y_unit, x_unit, k)])
        if self.kind == "linear" and fit.order == 1:
            value, error = fit.x_intercept()
            rows.append(["X-Intercept", number(value, 8), number(error), "", "", "", "", x_unit])
        if fit.order == 2:
            vx, vx_error, vy, vy_error = fit.vertex()
            rows.append(["Vertex X", number(vx, 8), number(vx_error), "", "", "", "", x_unit])
            rows.append(["Vertex Y", number(vy, 8), number(vy_error), "", "", "", "", y_unit])
        level = f"{self.spin_confidence.value():g}%"
        fill_table(self.table_parameters, ["Parameter", "Value", "Standard Error", "t-Value", "Prob>|t|",
                                           f"LCL ({level})", f"UCL ({level})", "Unit"], rows)
        stats = fit.statistics()
        fill_table(self.table_statistics, ["Statistic", "Value"],
                   [[key, str(value) if isinstance(value, int) else number(value, 8)] for key, value in stats.items()])
        fill_table(self.table_anova, ["Source", "DF", "Sum of Squares", "Mean Square", "F Value", "Prob>F"],
                   [[source, str(df), number(ss), number(ms), number(f), number(p, 4)]
                    for source, df, ss, ms, f, p in fit.anova()])
        self._show_matrix()

    def _show_matrix(self, *_args) -> None:
        if self.fit is None:
            return
        matrix = self.fit.correlation if self.combo_matrix.currentIndex() else self.fit.covariance
        names = self.fit.names
        fill_table(self.table_covariance, [""] + names,
                   [[name] + [number(v, 5) for v in matrix[r]] for r, name in enumerate(names)])

    def report_text(self) -> str:
        """The report (Copy report): the settings, the equation and the tables, tab-separated."""
        if self.fit is None:
            return ""
        name, *_rest = self._curve()
        low, high = self.range.values()
        log_x, log_y = self._apparent()
        lines = [f"{self.title} of {name} ({self.window.dataset.name})",
                 f"Equation\t{self.fit.equation(10, 'log10(x)' if log_x else 'x', 'log10(y)' if log_y else 'y')}",
                 f"Range\t{format_quantity(low, self.x_unit, 6)} … {format_quantity(high, self.x_unit, 6)}"]
        if self.check_exclude.isChecked():
            a, b = self.exclude.values()
            lines.append(f"Left out\t{format_quantity(a, self.x_unit, 6)} … {format_quantity(b, self.x_unit, 6)}")
        lines += [f"Weighting\t{self.combo_weight.currentText()}"
                  + (f" ({self.combo_sigma.currentText()})" if self.combo_sigma.isEnabled() else ""),
                  f"Errors scaled with sqrt(reduced Chi-Sqr)\t{'yes' if self.check_scale.isChecked() else 'no'}",
                  f"Confidence level\t{self.spin_confidence.value():g} %"]
        if log_x or log_y:
            lines.append("Apparent fit\tlog10 of the values on the logarithmic axes")
        for title, table in (("Parameters", self.table_parameters), ("Statistics", self.table_statistics),
                             ("ANOVA", self.table_anova)):
            lines += ["", title, table_text(table)]
        return "\n".join(lines)

    def copy_report(self) -> None:
        text = self.report_text()
        if text:
            QtWidgets.QApplication.clipboard().setText(text)
            self.status.emit(f"{self.title}: report copied")

    def info(self) -> dict:
        """The fit for the Info tab of a window made of it."""
        fit = self.fit
        x_unit, y_unit = self._unit()
        low, high = self.range.values()
        info = {f"{self.title} of": f"{self.window.dataset.name}: {self._curve()[0]}",
                "Equation": fit.equation(8), "Range": f"{format_quantity(low, self.x_unit, 6)} … "
                                                      f"{format_quantity(high, self.x_unit, 6)}",
                "Points fitted": fit.n, "Weighting": self.combo_weight.currentText()}
        for k, row in enumerate(fit.parameter_rows()):
            unit = power_unit(y_unit, x_unit, k)
            info[row["name"]] = (f"{row['value']:.8g} (fixed)" if row["fixed"]
                                 else f"{row['value']:.8g} ± {row['error']:.4g}") + (f" {unit}" if unit else "")
        statistics = fit.statistics()
        for key in ("R-Square (COD)", "Adj. R-Square", "Reduced Chi-Sqr", "Root-MSE (SD)"):
            info[key] = number(statistics[key], 8)
        return info

    # ------------------------------------------------------------------- drawing
    def _remove_overlay(self) -> None:
        try:
            box = self.plot.getPlotItem().vb
            for item in self._overlay:
                if item.scene() is not None:
                    box.removeItem(item)
        except RuntimeError:  # (the window was closed)
            pass
        self._overlay = []

    def _add(self, item) -> None:
        item.setZValue(25)
        self.plot.getPlotItem().vb.addItem(item, ignoreBounds=True)
        self._overlay.append(item)

    def curve_x(self) -> np.ndarray:
        """The x of the fitted curve (Fitted Curve tab), in data units (no fit yet: evenly spaced)."""
        if self.radio_data_x.isChecked() and self.fit_data is not None:
            x, y, mask, _apparent = self.fit_data
            return np.sort(x[mask])
        extent = self.combo_extent.currentIndex()
        low, high = self.range.values()
        if extent == 1:
            low, high = self.x_extent
        elif extent == 2:
            margin = self.spin_margin.value() / 100.0 * (high - low)
            low, high = low - margin, high + margin
        log_x, _ = log_axes(self.plot)
        if log_x and low > 0:
            return np.geomspace(low, high, self.spin_points.value())
        return np.linspace(low, high, self.spin_points.value())

    def fitted_values(self, x: np.ndarray, bands: bool = False):
        """The fitted curve at ``x`` (data units): y, or (y, conf low, conf high, pred low, pred high)."""
        log_x, log_y = self.fit_data[3]
        fx = to_view(x, log_x)
        back = (lambda v: 10.0 ** v) if log_y else (lambda v: v)
        if not bands:
            return back(self.fit.evaluate(fx))
        return (back(self.fit.evaluate(fx)), *(back(b) for b in self.fit.bands(fx)))

    def _draw(self, *_args) -> None:
        self._remove_overlay()
        if self.fit is None or self.fit_data is None:
            return
        log_x, log_y = log_axes(self.plot)
        colour = QtGui.QColor(*self.btn_colour.colour)
        xs = self.curve_x()
        y, c_low, c_high, p_low, p_high = self.fitted_values(xs, bands=True)
        vx = to_view(xs, log_x)
        if self.check_confidence.isChecked():
            fill = QtGui.QColor(colour)
            fill.setAlpha(45)
            dashed = pg.mkPen(colour, width=1, style=QtCore.Qt.PenStyle.DashLine)
            low_item = pg.PlotCurveItem(vx, to_view(c_low, log_y), pen=dashed, connect="finite")
            high_item = pg.PlotCurveItem(vx, to_view(c_high, log_y), pen=dashed, connect="finite")
            for item in (low_item, high_item):
                self._add(item)
            band = pg.FillBetweenItem(low_item, high_item, brush=pg.mkBrush(fill))
            self._add(band)
        if self.check_prediction.isChecked():
            dotted = pg.mkPen(colour, width=1, style=QtCore.Qt.PenStyle.DotLine)
            for values in (p_low, p_high):
                self._add(pg.PlotCurveItem(vx, to_view(values, log_y), pen=dotted, connect="finite"))
        if self.check_used.isChecked():
            x, data_y, mask, _apparent = self.fit_data
            if mask.sum() <= MARKED_POINTS:
                used = pg.ScatterPlotItem(to_view(x[mask], log_x), to_view(data_y[mask], log_y), size=6, symbol="o",
                                          pen=pg.mkPen(colour, width=1), brush=None)
            else:  # (many points: a light band along those fitted, broken where they are left out)
                order = np.argsort(x, kind="stable")
                light = QtGui.QColor(colour)
                light.setAlpha(70)
                used = pg.PlotCurveItem(to_view(x[order], log_x), to_view(np.where(mask, data_y, np.nan)[order], log_y),
                                        pen=pg.mkPen(light, width=7), connect="finite")
            used.setToolTip("The points fitted")
            self._add(used)
        if self.check_show_fit.isChecked():
            self._add(pg.PlotCurveItem(vx, to_view(y, log_y), pen=pg.mkPen(colour, width=2.2), connect="finite"))

    def _draw_residuals(self, *_args) -> None:
        plot = self.residual_plot
        kind = self.combo_residual.currentData()
        how = self.combo_residual_plot.currentData()
        self.residual_items.setData([], [])
        self.residual_bars.setOpts(x=[], height=[], width=1)
        if self.fit is None:
            self.label_outliers.clear()
            return
        residuals = self.fit.residuals_of(kind)
        unit = self._unit()[1] if kind == "regular" else ""
        name = f"{self.combo_residual.currentText()} residual"
        x = self.fit.x
        if how == "histogram":
            values = residuals[np.isfinite(residuals)]
            bins = max(5, min(50, int(round(math.sqrt(values.size))))) if values.size else 5
            counts, edges = np.histogram(values, bins=bins) if values.size else (np.array([]), np.array([0.0, 1.0]))
            self.residual_bars.setOpts(x=(edges[:-1] + edges[1:]) / 2, height=counts,
                                       width=float(edges[1] - edges[0]) * 0.9)
            set_axis_label(plot.getAxis("bottom"), name, unit)
            set_axis_label(plot.getAxis("left"), "Count", "")
        else:
            order = np.argsort(x, kind="stable")
            horizontal = {"x": x, "fitted": self.fit.fitted, "order": np.argsort(order).astype(float)}[how]
            self.residual_items.setData(horizontal, residuals)
            labels = {"x": (self.x_name, "" if self._apparent()[0] else self.x_unit),
                      "fitted": ("Fitted value", self._unit()[1]), "order": ("Point", "")}
            set_axis_label(plot.getAxis("bottom"), *labels[how])
            set_axis_label(plot.getAxis("left"), name, unit)
        plot.getPlotItem().vb.enableAutoRange()
        if kind in ("studentized", "deleted"):
            outliers = np.flatnonzero(np.abs(residuals) > 3)
            self.label_outliers.setText(f"{outliers.size} point(s) with |residual| > 3 (possible outliers)"
                                        + (": X = " + ", ".join(format_quantity(float(x[i]), self.x_unit, 5)
                                                                for i in outliers[:8]) if outliers.size else ""))
        else:
            self.label_outliers.setText("Studentized residuals beyond ±3: possible outliers")

    # --------------------------------------------------------------- find X / Y
    def find_x(self) -> list[float]:
        if self.fit is None:
            return []
        try:
            target = float(self.edit_find_y.text().replace(",", "."))
        except ValueError:
            self.label_found_x.setText("Type a value of Y")
            return []
        log_x, log_y = self.fit_data[3]
        found = self.fit.find_x(math.log10(target) if log_y and target > 0 else target)
        found = [10.0 ** v for v in found] if log_x else found
        unit = self._curve()[3]
        self.label_found_x.setText(
            (f"Y = {format_quantity(target, unit, 6)} at X = " + ", ".join(format_quantity(v, self.x_unit, 6)
                                                                           for v in found))
            if found else "The fitted curve does not reach this value in the range fitted")
        return found

    def find_y(self) -> tuple[float, float, float] | None:
        if self.fit is None:
            return None
        x0 = self.field_find_x.value()
        y, low, high = (float(v[0]) for v in self.fitted_values(np.array([x0]), bands=True)[:3])
        unit = self._curve()[3]
        self.label_found_y.setText(f"Y = {format_quantity(y, unit, 6)}   ({self.spin_confidence.value():g}% "
                                   f"confidence: {format_quantity(low, unit, 5)} … {format_quantity(high, unit, 5)})")
        return y, low, high

    # ------------------------------------------------------------------- windows
    def _short_title(self) -> str:
        """The fit in the titles of the windows it creates."""
        return "linear fit" if self.kind == "linear" else f"polynomial fit, order {self.order()}"

    def create_window(self, what: str = "fit") -> SpectrumData | None:
        """Create window: ``fit`` (the points fitted, the fitted curve and the bands shown), ``residuals``,
        ``subtract`` (the whole curve − the fitted function) or ``divide`` (the whole curve ÷ it)."""
        if self.fit is None:
            QtWidgets.QMessageBox.information(self, self.title, "No fit: check the range and the settings")
            return None
        name, x, y, unit = self._curve()
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        mask = self.fit_data[2]
        source = self.window.dataset
        short = self._short_title()
        info = self.info()
        lines: dict[int, LineStyle] = {}
        if what == "fit":
            order = np.argsort(x[mask], kind="stable")
            channels = [Channel(name=f"{name} (points fitted)", unit=unit, data=y[mask][order], x=x[mask][order],
                                meta={"Signal": name})]
            lines[0] = data_line()
            xs = self.curve_x()
            fitted, c_low, c_high, p_low, p_high = self.fitted_values(xs, bands=True)
            colour = tuple(self.btn_colour.colour)
            channels.append(Channel(name=f"{self.title}", unit=unit, data=fitted, x=xs, meta={"Signal": name}))
            lines[1] = LineStyle(colour=colour, width=2.0)
            for check, label, values, style in (
                    (self.check_confidence, "confidence", (c_low, c_high), "dash"),
                    (self.check_prediction, "prediction", (p_low, p_high), "dot")):
                if check.isChecked():
                    for side, band in zip(("lower", "upper"), values):
                        lines[len(channels)] = LineStyle(colour=colour, width=1.0, style=style)
                        channels.append(Channel(name=f"{self.spin_confidence.value():g}% {label} band ({side})",
                                                unit=unit, data=band, x=xs, meta={"Signal": name}))
            title = f"{source.name} ({short})"
        elif what == "residuals":
            kind = self.combo_residual.currentData()
            residuals = self.fit.residuals_of(kind)
            order = np.argsort(self.fit.x, kind="stable")
            rx = 10.0 ** self.fit.x if self.fit_data[3][0] else self.fit.x
            channels = [Channel(name=f"{self.combo_residual.currentText()} residual of {name}",
                                unit=self._unit()[1] if kind == "regular" else "", data=residuals[order],
                                x=rx[order], meta={"Signal": "Residual"})]
            lines[0] = LineStyle(colour=(40, 90, 200), width=1.0, symbol="o", symbol_size=4)
            title = f"{source.name} (residuals of the {short})"
        else:
            keep = np.isfinite(x) & np.isfinite(y)
            fitted = self.fitted_values(x[keep])
            with np.errstate(divide="ignore", invalid="ignore"):
                values = y[keep] - fitted if what == "subtract" else y[keep] / fitted
            values[~np.isfinite(values)] = np.nan
            word = "− fit" if what == "subtract" else "÷ fit"
            channels = [Channel(name=f"{name} {word}", unit=unit if what == "subtract" else "", data=values,
                                x=x[keep], meta={"Signal": f"{name} {word}"})]
            low, high = self.range.values()
            info["Fitted curve"] = (f"extended beyond the range fitted ({format_quantity(low, self.x_unit, 5)} … "
                                    f"{format_quantity(high, self.x_unit, 5)})")
            title = f"{source.name} ({'fit subtracted' if what == 'subtract' else 'divided by the fit'})"
        dataset = SpectrumData(name=title, source_path=source.source_path, source_format=self.title,
                               channels=channels, x=Axis(name=self.x_name, unit=self.x_unit,
                                                         values=channels[0].x.copy()),
                               info=info, position=getattr(source, "position", None),
                               frame_position=getattr(source, "frame_position", None))
        state = {"shown": [True] * len(channels), "curve_styles": {"0": curve_output_style(lines)}} if lines \
            else {"shown": [True] * len(channels)}
        self.open_dataset.emit(dataset, state)
        return dataset

    def create_residual_plot_window(self) -> SpectrumData | None:
        """*Create window* of the residual graph (its own, shown while the mouse is over it — user's wish): the
        residuals as plotted (Residuals ▸ Plot) — against X: :meth:`create_window` ``("residuals")``; against the
        fitted value or the order of the points: as circles, sorted along it; their histogram: as bars (the count at
        the centre of each bin)."""
        how = self.combo_residual_plot.currentData()
        if how == "x" or self.fit is None:  # (no fit: create_window's message)
            return self.create_window("residuals")
        if how == "histogram":
            x = np.asarray(self.residual_bars.opts["x"], dtype=float)
            y = np.asarray(self.residual_bars.opts["height"], dtype=float)
        else:
            x, y = (np.asarray(values, dtype=float) for values in self.residual_items.getData())
        order = np.argsort(x, kind="stable")
        x, y = x[order], y[order]
        x_name, x_unit = getattr(self.residual_plot.getAxis("bottom"), "title_parts", ("x", ""))
        y_name, y_unit = getattr(self.residual_plot.getAxis("left"), "title_parts", ("Residual", ""))
        name = self._curve()[0]
        source = self.window.dataset
        short = self._short_title()
        if how == "histogram":
            label, signal = "Count", "Count"
            title = f"{source.name} (histogram of the residuals of the {short})"
        else:
            label, signal = f"{y_name} of {name}", "Residual"
            title = f"{source.name} (residuals of the {short} vs. {'fitted value' if how == 'fitted' else 'order'})"
        info = self.info()
        info["Residual plot"] = RESIDUAL_PLOTS[how]
        dataset = SpectrumData(name=title, source_path=source.source_path, source_format=self.title,
                               channels=[Channel(name=label, unit=y_unit, data=y, x=x, meta={"Signal": signal})],
                               x=Axis(name=x_name, unit=x_unit, values=x.copy()), info=info,
                               position=getattr(source, "position", None),
                               frame_position=getattr(source, "frame_position", None))
        style = CurveStyle()
        style.mode = "bars" if how == "histogram" else "circles"
        style.lines = {0: LineStyle(colour=(40, 90, 200), width=1.0, symbol="o", symbol_size=4)}
        self.open_dataset.emit(dataset, {"shown": [True], "curve_styles": {"0": style.to_dict()}})
        return dataset

    def fit_all_curves(self) -> list[list[str]]:
        """Fit every curve plotted with the same settings: a table of their parameters and statistics."""
        self._refresh_curves()
        header = ["Curve", "Points"]
        for name in self._names():
            header += [name, f"{name} error"]
        header += ["R-Square (COD)", "Adj. R-Square", "Reduced Chi-Sqr"]
        rows = []
        for name, x, y, _unit in self.curves:
            x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
            try:
                fit, _mask = self.fit_curve(x, y, self.weights(y))
            except ValueError as exc:
                rows.append([name, "—"] + ["—"] * (2 * len(self._names())) + ["—", "—", str(exc)])
                continue
            row = [name, str(fit.n)]
            for value, error in zip(fit.coefficients, fit.errors):
                row += [number(value, 8), number(error)]
            row += [number(fit.r2, 8), number(fit.adj_r2, 8), number(fit.reduced_chi2)]
            rows.append(row)
        dialog = QtWidgets.QDialog(self)
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.setWindowTitle(f"{self.title} of every curve — {self.window.dataset.name}")
        table = results_table()
        fill_table(table, header, rows)
        copy = QtWidgets.QPushButton("Copy table")
        copy.clicked.connect(lambda: QtWidgets.QApplication.clipboard().setText(table_text(table)))
        close = QtWidgets.QPushButton("Close")
        close.clicked.connect(dialog.close)
        buttons = QtWidgets.QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(copy)
        buttons.addWidget(close)
        layout = QtWidgets.QVBoxLayout(dialog)
        layout.addWidget(QtWidgets.QLabel("The same range, settings, fixed parameters and weighting for every curve "
                                          "(units: SI)"))
        layout.addWidget(table, 1)
        layout.addLayout(buttons)
        dialog.resize(900, 360)
        dialog.show()
        self._table_dialog = dialog
        return rows

    # ------------------------------------------------------------------- closing
    def save_settings(self) -> None:
        if self.store is None:
            return
        for key, value in (("confidence", self.spin_confidence.value()), ("weight", self.combo_weight.currentData()),
                           ("scale_error", self.check_scale.isChecked()), ("points", self.spin_points.value()),
                           ("data_x", self.radio_data_x.isChecked()),
                           ("show_confidence", self.check_confidence.isChecked()),
                           ("show_prediction", self.check_prediction.isChecked()),
                           ("show_used", self.check_used.isChecked()),
                           ("residuals", self.combo_residual.currentData())):
            self.store.setValue(f"fit/{key}", value)
        if self.kind == "polynomial":
            self.store.setValue("fit/order", self.spin_order.value())

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        if getattr(self, "_closed", False):  # (Esc and the close that follows: once)
            super().closeEvent(event)
            return
        self._closed = True
        self.save_settings()
        self._timer.stop()
        self._remove_overlay()
        self.range.remove()
        self.exclude.remove()
        try:
            ctrl = self.plot.getPlotItem().ctrl
            for check in (ctrl.logXCheck, ctrl.logYCheck):
                check.toggled.disconnect(self._scale_changed)
        except (RuntimeError, TypeError):
            pass
        super().closeEvent(event)
