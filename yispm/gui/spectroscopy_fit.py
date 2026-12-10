# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The windows fitting a physical model to a spectrum — Advanced process ▸ Superconducting gap ▸ SC gap fit
(:class:`.gap_dialog.GapFitDialog`) and Kondo resonance ▸ Kondo fit (:class:`.kondo_dialog.KondoFitDialog`): what
they share on top of the Nonlinear curve fit (:class:`.nlfit_dialog.NonlinearFitDialog`).

* *Best fit* (beside *Fit until converged*): the range, the starting values and the background searched for the best
  goodness of fit, every candidate listed (:meth:`SpectroscopyFitDialog.run_best_fit`);
* the curves of the window followed: the spectrum of a line or gate map fitted again when its cursor moves;
* the Temperature & Broadening page kept as the Parameters tab (the values, fitted ones too, and Fixed);
* the statistics with the noise σ of the points and the reduced χ²/σ².

A subclass gives its settings (``setup()``), its function (``_make_function``), its best fit (``_best_fit``), the
fields of its physics page (``_physics_fields``, ``_physics_checks``), :attr:`SpectroscopyFitDialog.BACKGROUNDS` and
the recipe of its fit (:attr:`SpectroscopyFitDialog.RECIPE`: :meth:`~SpectroscopyFitDialog.recipe`, its settings used
by Multiple curve fit).
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtWidgets

from ..core.units import format_quantity, parse_unit
from ..processing.fitting import fit_mask
from ..processing.gap import noise_level
from ..processing.nonlinear import Bound
from . import portable
from .fit_tools import NumberField, fill_table, number
from .nlfit_dialog import NonlinearFitDialog


class SpectroscopyFitDialog(NonlinearFitDialog):
    """A physical model fitted to a spectrum (see the module's description)."""

    BACKGROUNDS: dict[str, str] = {}  # the backgrounds of the model: key -> name
    RANGE_K = 4.0                     # Best fit: the range tried when none is typed (± this many of its scale)
    RECIPE = None                     # the recipe of its fit (.gap.GapRecipe, .kondo.KondoRecipe)

    def __init__(self, window, plot: pg.PlotWidget, parent=None, store: QtCore.QSettings | None = None):
        super().__init__(window, plot, parent, store)
        self.btn_best = QtWidgets.QPushButton("Best fit")
        self.btn_best.setToolTip("Search the range, the starting values and the background for the best goodness of "
                                 "fit (Settings ▸ Best Fit)")
        buttons = self.layout().itemAt(2).layout()
        buttons.insertWidget(buttons.indexOf(self.btn_fit) + 1, self.btn_best)
        self.btn_best.clicked.connect(lambda: self.run_best_fit())
        self._followed = []  # the window's curves: fitted again when they change (a cursor moved)
        for item in plot.getPlotItem().listDataItems():
            item.sigPlotChanged.connect(self._source_changed)
            self._followed.append(item)
        portable.list_width(self.list_pages, 180)  # (the pages: wider than the Nonlinear curve fit's)
        self.settings_tabs.setMinimumWidth(560)
        self.resize(1340, 760)
        self.layout().itemAt(0).widget().setSizes([650, 690])

    # ------------------------------------------------------------------ the subclass's
    def setup(self):
        """The settings of the pages (a dataclass with ``background``)."""
        raise NotImplementedError

    def _make_function(self, setup, x: np.ndarray, y: np.ndarray):
        """The fitted function of ``setup`` for the curve (x, y)."""
        raise NotImplementedError

    def _best_fit(self, *args, **kwargs):
        """The best fit (:func:`.gap.best_fit`'s arguments)."""
        raise NotImplementedError

    def _physics_fields(self) -> list[tuple[str, QtWidgets.QWidget, float]]:
        """(parameter, its field in the Temperature & Broadening page, the field's value per parameter unit)."""
        return []

    def _physics_checks(self) -> list[tuple[str, QtWidgets.QCheckBox]]:
        """(parameter, its "Fit it" box in the Temperature & Broadening page)."""
        return []

    # ------------------------------------------------------------------ settings
    def _sample_x(self) -> tuple[str, str]:
        """(name, unit) of X of the model's sample curve (its Create window): the bias of the spectrum, in volts."""
        return self.x_name or "Bias", "V"

    def _energy_factor(self) -> float:
        """eV per unit of the bias (V: 1, mV: 1e-3)."""
        factor, si = parse_unit(self.x_unit)
        return factor if si == "V" else 1.0

    def _function_for(self, x: np.ndarray, y: np.ndarray, setup=None):
        """The function of the curve (x, y): its grid (and a background made of its points) from them."""
        return self._make_function(setup or self.setup(), x, y)

    def half_widths(self) -> list[float]:
        """Best Fit ▸ Ranges (± k): the k typed (ValueError if one is not a number)."""
        return [float(t) for t in self.edit_half_widths.text().replace(";", ",").split(",") if t.strip()]

    def description(self) -> str:
        """This window's fit in a few words, e.g. "Dynes — gap.dat: dIdV" (the windows listing it)."""
        return f"{self.function.name} — {self.window.dataset.name}: {self._curve()[0]}"

    def recipe(self):
        """The settings of this window — model, broadenings, background, range, the parameters' values, fixed,
        bounds, weighting, fit control and best fit — to fit other curves the same way (Multiple curve fit:
        :func:`.gap.fit_curves`), as a :attr:`RECIPE`.  ValueError if they cannot be used for other curves."""
        setup = self.setup()
        names = self.function.names
        weighting = self.combo_weight.currentData()
        if weighting in ("instrumental", "direct"):
            raise ValueError("Errors as weight from another curve belong to this window's curve: choose no weighting "
                             "or statistical weights (Fit Control)")
        return self.RECIPE(setup, *self.range.values(),
                           exclude=self.exclude.values() if self.check_exclude.isChecked() else None,
                           values={n: float(v) for n, v in zip(names, self.values)},
                           fixed={names[k]: float(v) for k, v in self.fixed().items()},
                           bounds=dict(zip(names, self.bounds())), statistical=weighting == "statistical",
                           iterations=self.spin_iterations.value(), tolerance=self.field_tolerance.value(),
                           confidence=self.spin_confidence.value() / 100.0, scale_error=self.check_scale.isChecked(),
                           half_widths=tuple(self.half_widths()) or (self.RANGE_K,),
                           whole=self.check_whole.isChecked(), starts=self.spin_starts.value(),
                           choose_background=self.check_choose_background.isChecked(),
                           criterion=self.combo_criterion.currentData())

    def _selected_function(self):
        _name, x, y, _unit = self._curve()
        try:
            return self._function_for(np.asarray(x, dtype=float), np.asarray(y, dtype=float))
        except ValueError as exc:
            if hasattr(self, "label_message"):
                self._message(str(exc), "error")
            return None

    def _structure_changed(self, *_args) -> None:
        """A setting that changes the parameters (model, lock-in, background...): the function again, its starting
        values found."""
        if not hasattr(self, "label_message"):
            return
        self._function_changed()

    def _setup_changed(self, *_args) -> None:
        """A setting that keeps the parameters (grid, rms / peak, the background's curve...): the function again, the
        values kept."""
        if not hasattr(self, "label_message"):
            return
        function = self._selected_function()
        if function is None:
            return
        self.function = function
        self._show_function()
        self._values_changed()

    def _set_parameter(self, name: str, value: float) -> None:
        """A value typed in the Temperature & Broadening page: the parameter's."""
        if self._filling or not hasattr(self, "label_message") or name not in self.function.names:
            return
        k = self.function.names.index(name)
        if self.values[k] != value:
            self.values[k] = value
            self._values_changed()

    def _fit_parameter(self, names: tuple[str, ...], on: bool) -> None:
        """A parameter fitted or fixed from the Temperature & Broadening page (its Fixed in the Parameters tab)."""
        if self._filling or not hasattr(self, "table_params"):
            return
        for name in names:
            if name in self.function.names:
                k = self.function.names.index(name)
                self.table_params.item(k, 3).setCheckState(QtCore.Qt.CheckState.Unchecked if on
                                                           else QtCore.Qt.CheckState.Checked)

    def set_values(self, values, errors=None, dependency=None) -> None:
        super().set_values(values, errors, dependency)
        self._sync_physics()

    def _parameter_edited(self, item: QtWidgets.QTableWidgetItem) -> None:
        super()._parameter_edited(item)
        if not self._filling:
            self._sync_physics()

    def _sync_physics(self) -> None:
        """The Temperature & Broadening page as the Parameters tab: the values (fitted ones too) and Fixed."""
        if not hasattr(self, "spin_temperature") or not hasattr(self, "table_params"):
            return
        names = self.function.names
        self._filling = True
        try:
            for name, widget, scale in self._physics_fields():
                if name in names and math.isfinite(self.values[names.index(name)]):
                    value = float(self.values[names.index(name)]) * scale
                    widget.blockSignals(True)
                    if isinstance(widget, NumberField):
                        widget.set_value(value)
                    else:
                        widget.setValue(value)
                    widget.blockSignals(False)
            for name, check in self._physics_checks():
                if name in names and self.table_params.rowCount() > names.index(name):
                    item = self.table_params.item(names.index(name), 3)
                    if item is not None:
                        check.blockSignals(True)
                        check.setChecked(item.checkState() == QtCore.Qt.CheckState.Unchecked)
                        check.blockSignals(False)
        finally:
            self._filling = False

    def _source_changed(self, *_args) -> None:
        """The window drew its curve again (e.g. the cursor of a line or gate map moved)."""
        if not hasattr(self, "label_message"):
            return
        if self.check_auto.isChecked():
            self._data_changed()
            self._timer.start()
        else:
            self._message("The spectrum changed (e.g. the cursor moved): Fit until converged to fit it", "info")

    def initialize(self, draw: bool = True) -> bool:
        function = self._selected_function()  # (the grid and background of the curve now)
        if function is None:
            return False
        if function.names == self.function.names:
            self.function = function
        return super().initialize(draw)

    # ------------------------------------------------------------------ results
    def _show_results(self) -> None:
        super()._show_results()
        fit = self.fit
        order = np.argsort(fit.x, kind="stable")
        noise = noise_level(fit.y[order])
        unit = self._unit()[1]
        rows = [[self.table_statistics.item(r, c).text() if self.table_statistics.item(r, c) else ""
                 for c in range(self.table_statistics.columnCount())] for r in range(self.table_statistics.rowCount())]
        rows.append(["Noise σ of the points", format_quantity(noise, unit, 4) if math.isfinite(noise) else "—"])
        rows.append(["Reduced χ² / σ²", number(fit.reduced_chi2 / noise ** 2 if noise > 0 and not fit.weighted
                                                else math.nan, 5)])
        fill_table(self.table_statistics, ["Statistic", "Value"], rows)

    # ------------------------------------------------------------------ best fit
    def _bounds_for(self, function) -> list[Bound]:
        """The bounds typed for the parameters of the same names, the function's own for the others."""
        typed = dict(zip(self.function.names, self.bounds()))
        return [typed.get(name, bound) for name, bound in zip(function.names, function.default_bounds())]

    def run_best_fit(self):
        """Best fit (the subclass's ``_best_fit``): the best range, starting values and background set and shown."""
        self._timer.stop()
        self._refresh_curves()
        name, x, y, _unit = self._curve()
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        try:
            setup = self.setup()
            weights = self.weights(y)
            half_widths = self.half_widths()
        except ValueError as exc:
            self._message(f"Best fit: {exc}", "error")
            return None
        fixed_names = {self.function.names[k]: v for k, v in self.fixed().items()}
        exclude = self.exclude.values() if self.check_exclude.isChecked() else None
        progress = QtWidgets.QProgressDialog("Best fit…", "Stop", 0, 100, self)
        progress.setWindowTitle(f"{self.title}: best fit")
        progress.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(300)

        def report(done: int, total: int, text: str) -> bool:
            progress.setMaximum(max(total, 1))
            progress.setValue(min(done, total))
            progress.setLabelText(f"Best fit: {text} ({done}/{total})")
            QtWidgets.QApplication.processEvents()
            return not progress.wasCanceled()

        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            result = self._best_fit(lambda kind: self._function_for(x, y, dataclasses.replace(setup, background=kind)),
                                    setup.background, x, y, self.values, fixed_names, self._bounds_for,
                                    weights=weights, exclude=exclude, half_widths=half_widths or (self.RANGE_K,),
                                    whole=self.check_whole.isChecked(), starts=self.spin_starts.value(),
                                    choose_background=self.check_choose_background.isChecked(),
                                    criterion=self.combo_criterion.currentData(),
                                    iterations=self.spin_iterations.value(), tolerance=self.field_tolerance.value(),
                                    confidence=self.spin_confidence.value() / 100,
                                    scale_error=self.check_scale.isChecked(), progress=report)
        except (ValueError, InterruptedError) as exc:
            self._message(f"Best fit: {exc}", "error" if isinstance(exc, ValueError) else "warning")
            return None
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
            progress.close()
        self._show_candidates(result.rows)
        if result.background != setup.background:  # (another background: its parameters)
            self.combo_background.blockSignals(True)
            self.combo_background.setCurrentIndex(self.combo_background.findData(result.background))
            self.combo_background.blockSignals(False)
            self._update_background_enabled()
            self.function = result.function
            self.values = np.array(result.fit.values)
            self._fill_parameters()
            self._fill_bounds()
            self._show_function()
        self.range.blockSignals(True)
        self.range.set_values(result.low, result.high)
        self.range.blockSignals(False)
        mask = fit_mask(x, y, result.low, result.high, exclude, weights)
        self._show_fit(name, x, y, result.fit, mask)
        chosen = next((r for r in result.rows if r.get("chosen")), None)
        if chosen is not None:
            self._message(f"Best fit: range {chosen['range']} ({format_quantity(result.low, self.x_unit, 4)} … "
                          f"{format_quantity(result.high, self.x_unit, 4)}), background "
                          f"{self.BACKGROUNDS[result.background].lower()}; {result.fit.message}; reduced χ²/σ² = "
                          f"{number(chosen.get('noise_ratio', math.nan), 4)}, adj. R² = "
                          f"{number(result.fit.adj_r2, 6)}", "ok" if result.fit.converged else "warning")
        return result

    def _show_candidates(self, rows: list[dict]) -> None:
        fill_table(self.table_best, ["Range", "Background", "Points", "Reduced χ²", "χ²/σ²", "Adj. R²", "BIC",
                                     "Status"],
                   [[("✔ " if r.get("chosen") else "") + r["range"], self.BACKGROUNDS.get(r.get("background", ""), "—"),
                     str(r.get("points", "")), number(r.get("reduced_chi2", math.nan), 5),
                     number(r.get("noise_ratio", math.nan), 4), number(r.get("adj_r2", math.nan), 6),
                     number(r.get("bic", math.nan), 6), r.get("status", "")] for r in rows])

    # ------------------------------------------------------------------ closing
    def closeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        for item in self._followed:
            try:
                item.sigPlotChanged.disconnect(self._source_changed)
            except (RuntimeError, TypeError):
                pass
        self._followed = []
        super().closeEvent(event)
