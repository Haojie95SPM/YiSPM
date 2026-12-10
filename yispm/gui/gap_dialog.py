# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Advanced process ▸ Superconducting gap fit of a spectrum: a curve of a window of curves, the spectrum cut of a
line or gate map (it follows the cursor), or the spectrum of a grid.

:class:`GapFitDialog` is the Nonlinear curve fit (:class:`.nlfit_dialog.NonlinearFitDialog`: parameters, fixed,
bounds, Initialize, 1 Iteration, Fit until converged, the results, residuals, Find X/Y, Copy report, Create window) of
the conductance of :mod:`yispm.processing.gap`, with Best fit and the cursor of a map followed
(:class:`.spectroscopy_fit.SpectroscopyFitDialog`).  Its Settings pages:

* *Gap Model* — the model of the density of states (by group: isotropic s-wave, anisotropic / nodal, p-wave, multigap,
  pair breaking and spin), its description, formula (as written, and as printed below it), reference, and its shape
  (the conductance at 1 K, and the density of states unbroadened);
* *Data Selection* — the curve, the range fitted (the blue band; *Range ±k·Δ* about the gap's centre), a range left
  out;
* *Temperature & Broadening* — the temperature (fixed, or fitted: an effective temperature), the tip (normal metal, or
  superconducting: its gap and broadening), the lock-in's modulation broadening (only when ticked: off in every new
  window, whatever the last one used; the amplitude as rms or peak, fixed or fitted), a bias offset, an ungapped
  fraction, Tc (2Δ/kTc derived), a finer energy grid;
* *Background* — none (normalised data), constant, linear, quadratic, cubic, a spline through the points outside the
  gap, or another curve (the normal state);
* *Best Fit* — the ranges (±k·Δ, the whole curve), the starting values per range, the background chosen by BIC, the
  criterion; *Best fit* runs it and lists every candidate;
* *Fit Control*, *Fitted Curves*, *Residuals*, *Find X/Y*.

*Create window* also makes the data and the fit divided by the background (normalised), the density of states of
the fit without broadening, and — line and gate maps — every spectrum of the map fitted: each parameter against the
position or the gate voltage, with its error.
"""

from __future__ import annotations

import dataclasses
import html
import inspect
import math

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtWidgets

from ..core.data import Axis, Channel, SpectrumData
from ..core.units import format_quantity
from ..processing import gap as gap_module
from ..processing.fitting import fit_mask
from ..processing.gap import (BACKGROUNDS, CATEGORIES, GAP_MODELS, TIPS, GapRecipe, GapSetup, best_fit, fit_spectra,
                              gap_function)
from ..processing.nonlinear import parameter_unit
from .curve_style import LineStyle
from .data_windows import style_plot
from .fit_tools import NumberField, curve_output_style, data_line, results_table
from .formula_view import FormulaView
from .spectroscopy_fit import SpectroscopyFitDialog
from .portable import figure_pt  # (texts of figures as large on macOS as elsewhere)

ALL_MODELS = "All models"
DEFAULT_MODEL = "dynes"
SETTINGS_PAGES = ("Gap Model", "Data Selection", "Temperature & Broadening", "Background", "Best Fit", "Fit Control",
                  "Fitted Curves", "Residuals", "Find X/Y")
CRITERIA = {"noise": "Lowest reduced χ² relative to the noise of the points", "adj_r2": "Highest adjusted R²"}
MEV = 1e-3  # (energies typed in meV, kept in eV)


class GapFitDialog(SpectroscopyFitDialog):
    """Superconducting gap fit of a spectrum (see the module's description)."""

    TITLES = {"gap": "Superconducting Gap Fit"}
    KIND = "gap"
    STORE = "gapfit"
    BACKGROUNDS = BACKGROUNDS
    _best_fit = staticmethod(best_fit)
    RECIPE = GapRecipe  # (Multiple curve fit: this window's settings)

    def __init__(self, window, plot: pg.PlotWidget, parent=None, store: QtCore.QSettings | None = None):
        super().__init__(window, plot, parent, store)
        menu = self.btn_create.menu()
        menu.addSeparator()
        for text, what, tip in (("Normalised data and fit (÷ background)", "normalised",
                                 "The points and the fitted curve divided by the fitted background"),
                                ("Density of states (no broadening)", "dos",
                                 "The density of states of the fit, without the temperature and lock-in broadening, "
                                 "with the broadened one")):
            menu.addAction(text, lambda w=what: self.create_window(w)).setToolTip(tip)
        self.act_map = menu.addAction("Fit every spectrum of the map...", self.fit_map)
        self.act_map.setToolTip("Every spectrum of the line or gate map fitted with these settings: each parameter "
                                "against the position or the gate voltage, in a new window")
        self.act_map.setEnabled(hasattr(window, "displayed_spectra"))
        self._update_physics_enabled()

    # ------------------------------------------------------------------ settings
    def _initial_function(self):
        setup = self._stored_setup()
        _name, x, y, _unit = self.curves[0]
        try:
            return gap_function(setup, x, y)
        except ValueError:
            return gap_function(dataclasses.replace(setup, background="linear"), x, y)

    def _stored_setup(self) -> GapSetup:
        s = self._stored
        model = s("model", DEFAULT_MODEL)
        background = s("background", "linear")
        return GapSetup(model=model if model in GAP_MODELS else DEFAULT_MODEL,
                        background="linear" if background in ("curve",) or background not in BACKGROUNDS
                        else background,
                        temperature=s("temperature", 4.2, float), energy_factor=self._energy_factor())

    def _pages(self, value) -> list[tuple[str, QtWidgets.QWidget]]:
        pages = (self._model_page(), self._data_page(), self._physics_page(), self._background_page(),
                 self._best_page(), self._control_page(value), self._curve_tab(value), self._residual_tab(value),
                 self._find_tab())
        return list(zip(SETTINGS_PAGES, pages))

    def _model_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        form = QtWidgets.QFormLayout()
        self.combo_category = QtWidgets.QComboBox()
        self.combo_category.addItems([ALL_MODELS] + CATEGORIES)
        self.combo_category.setToolTip("A group of models, or all of them")
        self.combo_model = QtWidgets.QComboBox()
        self.combo_model.setToolTip("The model of the density of states of the superconductor")
        self.combo_function = self.combo_model  # (the name the Nonlinear curve fit uses)
        self._fill_models(self._stored("model", DEFAULT_MODEL))
        self.label_description = QtWidgets.QLabel()
        self.label_description.setWordWrap(True)
        self.label_formula = QtWidgets.QLabel()
        self.label_formula.setWordWrap(True)
        self.label_formula.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.label_formula.setStyleSheet("QLabel { background: #fffbe8; border: 1px solid #e0d5a8; padding: 3px; }")
        self.label_parameters = QtWidgets.QLabel()
        self.label_parameters.setWordWrap(True)
        self.label_reference = QtWidgets.QLabel()
        self.label_reference.setWordWrap(True)
        self.label_reference.setStyleSheet("color: #555;")
        self.sample_plot = pg.PlotWidget(background="w")
        style_plot(self.sample_plot)
        self.sample_plot.getPlotItem().hideButtons()
        self.sample_plot.setMenuEnabled(False)
        self.sample_plot.setMinimumHeight(130)
        self.sample_plot.setMaximumHeight(190)
        self.sample_plot.setToolTip("Red: the conductance at 1 K (Δ = 1 meV); grey dashed: the density of states "
                                    "without broadening")
        # (named: the curves of its Create window — in its corner with the mouse over it, user's wish)
        self.sample_dos = self.sample_plot.plot(pen=pg.mkPen((150, 150, 150), width=1.2,
                                                             style=QtCore.Qt.PenStyle.DashLine),
                                                name="Density of states without broadening")
        self.sample_curve = self.sample_plot.plot(pen=pg.mkPen((200, 30, 30), width=2),
                                                  name="Conductance at 1 K (Δ = 1 meV)")
        form.addRow("Group:", self.combo_category)
        form.addRow("Model:", self.combo_model)
        form.addRow("Description:", self.label_description)
        form.addRow("Density of states:", self.label_formula)
        self.formula_view = FormulaView()
        self.formula_view.setToolTip("The density of states of the model as printed")
        form.addRow(self.formula_view)
        form.addRow("Parameters:", self.label_parameters)
        form.addRow("Reference:", self.label_reference)
        layout.addLayout(form)
        layout.addWidget(QtWidgets.QLabel("Shape (Δ = 1 meV, 1 K):"))
        layout.addWidget(self.sample_plot)
        note = QtWidgets.QLabel("Fitted: G(V) = B(V)·[N ⊗ thermal ⊗ lock-in](V − V0) — the density of states N "
                                "broadened by the temperature (−∂f/∂E, or the current between two superconductors "
                                "with a superconducting tip) and the lock-in's modulation, times the background B.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #555;")
        layout.addWidget(note)
        layout.addStretch(1)
        return page

    def _data_page(self) -> QtWidgets.QWidget:
        page = self._input_tab()
        form = page.layout()
        row = QtWidgets.QHBoxLayout()
        self.spin_range = QtWidgets.QDoubleSpinBox()
        self.spin_range.setRange(1.0, 50.0)
        self.spin_range.setDecimals(1)
        self.spin_range.setValue(self._stored("range_k", 4.0, float))
        self.spin_range.setPrefix("± ")
        self.spin_range.setSuffix(" Δ")
        button = QtWidgets.QPushButton("Set range")
        button.setToolTip("The range fitted: the gap's centre (V0, or the middle of the coherence peaks) ± this many "
                          "times the gap")
        button.clicked.connect(self.set_range_from_gap)
        row.addWidget(QtWidgets.QLabel("Range about the gap:"))
        row.addWidget(self.spin_range)
        row.addWidget(button)
        row.addStretch(1)
        form.addRow(row)
        return page

    def _physics_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        # -- temperature
        self.spin_temperature = QtWidgets.QDoubleSpinBox()
        self.spin_temperature.setRange(0.0, 300.0)
        self.spin_temperature.setDecimals(3)
        self.spin_temperature.setSuffix(" K")
        self.spin_temperature.setValue(self._stored("temperature", 4.2, float))
        self.spin_temperature.setToolTip("The temperature of the thermal broadening (−∂f/∂E: FWHM 3.5 kT)")
        self.check_fit_temperature = QtWidgets.QCheckBox("Fit it (effective temperature)")
        self.check_fit_temperature.setChecked(self._stored("fit_temperature", False, bool))
        self.check_fit_temperature.setToolTip("The temperature a free parameter: an effective temperature that also "
                                              "takes up other broadenings (electronic noise, the lock-in...)")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.spin_temperature)
        row.addWidget(self.check_fit_temperature)
        row.addStretch(1)
        form.addRow("Temperature:", row)
        self.spin_tc = QtWidgets.QDoubleSpinBox()
        self.spin_tc.setRange(0.0, 300.0)
        self.spin_tc.setDecimals(2)
        self.spin_tc.setSuffix(" K")
        self.spin_tc.setSpecialValueText("—")
        self.spin_tc.setValue(self._stored("tc", 0.0, float))
        self.spin_tc.setToolTip("The critical temperature: 2Δ/kB·Tc among the derived parameters (BCS: 3.53)")
        form.addRow("Tc (for 2Δ/kTc):", self.spin_tc)
        # -- tip
        self.combo_tip = QtWidgets.QComboBox()
        for key, text in TIPS.items():
            self.combo_tip.addItem(text, key)
        self.combo_tip.setCurrentIndex(max(self.combo_tip.findData(self._stored("tip", "normal")), 0))
        self.combo_tip.setToolTip("A normal tip measures the density of states broadened by −∂f/∂E; a "
                                  "superconducting tip (e.g. Nb, Pb) sharpens the spectrum, the peaks at Δ + Δtip")
        form.addRow("Tip:", self.combo_tip)
        self.field_tip_gap = NumberField(MEV, self._stored("tip_gap", 1.4e-3, float))
        self.field_tip_gap.setToolTip("The gap of the tip (meV)")
        self.field_tip_broadening = NumberField(MEV, self._stored("tip_broadening", 1e-5, float))
        self.field_tip_broadening.setToolTip("The Dynes broadening of the tip's gap (meV)")
        self.check_fit_tip = QtWidgets.QCheckBox("Fit them")
        row = QtWidgets.QHBoxLayout()
        for label, widget in (("Δtip (meV):", self.field_tip_gap), ("Γtip (meV):", self.field_tip_broadening)):
            row.addWidget(QtWidgets.QLabel(label))
            row.addWidget(widget)
        row.addWidget(self.check_fit_tip)
        row.addStretch(1)
        form.addRow(row)
        # -- lock-in
        self.check_lockin = QtWidgets.QCheckBox("Lock-in modulation broadening")
        self.check_lockin.setChecked(False)  # (only when ticked in this window: never taken from the last one)
        self.check_lockin.setToolTip("Ticked: a sinusoidal bias modulation of peak amplitude a taken into account — "
                                     "the measured dI/dV is the true one convolved with (2/πa²)·√(a² − V²) (FWHM "
                                     "√3·a).  Off: no lock-in broadening in the fit (off in every new window)")
        form.addRow(self.check_lockin)
        self.field_modulation = NumberField(MEV, self._stored("modulation", 1e-4, float))
        self.field_modulation.setToolTip("The modulation amplitude (mV)")
        self.combo_rms = QtWidgets.QComboBox()
        self.combo_rms.addItems(["rms", "zero-to-peak"])
        self.combo_rms.setCurrentIndex(0 if self._stored("modulation_rms", True, bool) else 1)
        self.combo_rms.setToolTip("rms: a = √2 × the value")
        self.check_fit_modulation = QtWidgets.QCheckBox("Fit it")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Amplitude (mV):"))
        row.addWidget(self.field_modulation)
        row.addWidget(self.combo_rms)
        row.addWidget(self.check_fit_modulation)
        row.addStretch(1)
        form.addRow(row)
        # -- others
        self.check_fit_offset = QtWidgets.QCheckBox("Fit a bias offset V0 (the gap's centre)")
        self.check_fit_offset.setChecked(self._stored("fit_offset", False, bool))
        self.check_fit_offset.setToolTip("Off: the gap centred on zero bias")
        form.addRow(self.check_fit_offset)
        self.check_ungapped = QtWidgets.QCheckBox("Ungapped fraction p (a normal channel in parallel)")
        self.check_ungapped.setChecked(self._stored("ungapped", False, bool))
        self.check_ungapped.setToolTip("N = (1 − p)·N_s + p: e.g. ungapped bands, normal regions under the tip")
        form.addRow(self.check_ungapped)
        self.check_fine = QtWidgets.QCheckBox("Finer energy grid (slower)")
        self.check_fine.setChecked(self._stored("fine", False, bool))
        self.check_fine.setToolTip("The energy grid at a quarter of the points' spacing instead of a half")
        form.addRow(self.check_fine)
        self.label_grid = QtWidgets.QLabel()
        self.label_grid.setStyleSheet("color: #555;")
        form.addRow(self.label_grid)
        # -- connections: what changes the parameters / only their values
        for signal in (self.combo_tip.currentIndexChanged, self.check_lockin.toggled, self.check_ungapped.toggled):
            signal.connect(self._structure_changed)
            signal.connect(self._update_physics_enabled)
        for signal in (self.spin_tc.valueChanged, self.check_fine.toggled, self.combo_rms.currentIndexChanged):
            signal.connect(self._setup_changed)
        self.spin_temperature.valueChanged.connect(lambda value: self._set_parameter("T", value))
        self.field_modulation.edited.connect(lambda value: self._set_parameter("Vmod", value))
        self.field_tip_gap.edited.connect(lambda value: self._set_parameter("Δtip", value / self._energy_factor()))
        self.field_tip_broadening.edited.connect(
            lambda value: self._set_parameter("Γtip", value / self._energy_factor()))
        self.check_fit_temperature.toggled.connect(lambda on: self._fit_parameter(("T",), on))
        self.check_fit_modulation.toggled.connect(lambda on: self._fit_parameter(("Vmod",), on))
        self.check_fit_tip.toggled.connect(lambda on: self._fit_parameter(("Δtip", "Γtip"), on))
        self.check_fit_offset.toggled.connect(lambda on: self._fit_parameter(("V0",), on))
        return page

    def _background_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        self.combo_background = QtWidgets.QComboBox()
        for key, text in BACKGROUNDS.items():
            self.combo_background.addItem(text, key)
        stored = self._stored("background", "linear")
        self.combo_background.setCurrentIndex(max(self.combo_background.findData(
            stored if stored != "curve" else "linear"), 0))
        self.combo_background.setToolTip("B(V), the normal-state conductance multiplying the superconductor's: its "
                                         "parameters are fitted with the others")
        form.addRow("Background:", self.combo_background)
        self.field_exclusion = NumberField(MEV, self._stored("exclusion", 0.0, float))
        self.field_exclusion.setToolTip("Spline: the points within this half-width (mV) of the gap's centre are left "
                                        "out (empty or 0: 2 Δ); the others are divided by the estimated density of "
                                        "states before the spline is fitted")
        form.addRow("Spline: leave out ± (mV):", self.field_exclusion)
        self.combo_normal = QtWidgets.QComboBox()
        self.combo_normal.setToolTip("The curve of the normal state (above Tc, or in a field above Hc2), plotted in the "
                                     "same window: the background is this curve times a factor")
        form.addRow("Normal-state curve:", self.combo_normal)
        self._fill_normal_curves()
        note = QtWidgets.QLabel("G(V) = B(V) · [N ⊗ broadening](V − V0).  None: the data already divided by the normal "
                                "state.  Polynomial: G0 + G1·V + G2·V² + G3·V³.  Spline: a smoothing spline through "
                                "the points outside the gap, times s.  Curve: the normal-state curve times s.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #555;")
        form.addRow(note)
        self.combo_background.currentIndexChanged.connect(self._structure_changed)
        self.combo_background.currentIndexChanged.connect(self._update_background_enabled)
        self.combo_normal.currentIndexChanged.connect(self._setup_changed)
        self.field_exclusion.edited.connect(self._setup_changed)
        self._update_background_enabled()
        return page

    def _best_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        form = QtWidgets.QFormLayout()
        self.edit_half_widths = QtWidgets.QLineEdit(self._stored("half_widths", "2, 3, 4, 6, 8"))
        self.edit_half_widths.setToolTip("The ranges tried: the gap's centre ± these multiples of the gap")
        form.addRow("Ranges (± k·Δ):", self.edit_half_widths)
        self.check_whole = QtWidgets.QCheckBox("Also the whole curve")
        self.check_whole.setChecked(self._stored("whole", True, bool))
        form.addRow(self.check_whole)
        self.spin_starts = QtWidgets.QSpinBox()
        self.spin_starts.setRange(1, 50)
        self.spin_starts.setValue(self._stored("starts", 6, int))
        self.spin_starts.setToolTip("Fits per range: from the current values, from those found from the points of the "
                                    "range, and from variations of the gaps and broadenings (the best kept)")
        form.addRow("Starting values per range:", self.spin_starts)
        self.check_choose_background = QtWidgets.QCheckBox("Choose the background (constant, linear, quadratic) by "
                                                           "BIC")
        self.check_choose_background.setChecked(self._stored("choose_background", True, bool))
        self.check_choose_background.setToolTip("With a polynomial background: the others fitted on the best range, the "
                                                "one of clearly lower BIC (by more than 2) kept")
        form.addRow(self.check_choose_background)
        self.combo_criterion = QtWidgets.QComboBox()
        for key, text in CRITERIA.items():
            self.combo_criterion.addItem(text, key)
        self.combo_criterion.setCurrentIndex(max(self.combo_criterion.findData(self._stored("criterion", "noise")),
                                                 0))
        self.combo_criterion.setToolTip("The goodness of fit comparing the ranges: the reduced χ² over the scatter σ² "
                                        "of the points (σ from the second differences of the whole curve; 1: the "
                                        "model fits within the noise), or the adjusted R²; of the ranges within 5 % "
                                        "of the best, the widest")
        form.addRow("Best range:", self.combo_criterion)
        layout.addLayout(form)
        button = QtWidgets.QPushButton("Run best fit")
        button.clicked.connect(lambda: self.run_best_fit())
        layout.addWidget(button)
        self.table_best = results_table()
        self.table_best.setToolTip("Every candidate: ✔ the one kept (its range and background are set)")
        layout.addWidget(self.table_best, 1)
        return page

    # ------------------------------------------------------------------ the model
    def _fill_models(self, current: str) -> None:
        self.combo_model.blockSignals(True)
        self.combo_model.clear()
        group = self.combo_category.currentText()
        for key, spec in GAP_MODELS.items():
            if group in (ALL_MODELS, spec.category):
                self.combo_model.addItem(spec.name, key)
                self.combo_model.setItemData(self.combo_model.count() - 1, spec.description,
                                             QtCore.Qt.ItemDataRole.ToolTipRole)
        self.combo_model.setCurrentIndex(max(self.combo_model.findData(current), 0))
        self.combo_model.blockSignals(False)

    def _connect_function(self) -> None:
        self.combo_category.currentIndexChanged.connect(self._category_changed)
        self.combo_model.currentIndexChanged.connect(self._function_changed)

    def _category_changed(self, *_args) -> None:
        current = self.combo_model.currentData()
        self._fill_models(current)
        if self.combo_model.currentData() != current:
            self._function_changed()

    def _fill_normal_curves(self) -> None:
        current = self.combo_normal.currentText()
        self.combo_normal.blockSignals(True)
        self.combo_normal.clear()
        chosen = self.combo_curve.currentIndex() if hasattr(self, "combo_curve") else 0
        for k, (name, *_rest) in enumerate(self.curves):
            if k != chosen:
                self.combo_normal.addItem(name, k)
        self.combo_normal.setCurrentIndex(max(self.combo_normal.findText(current), 0))
        self.combo_normal.blockSignals(False)

    def _update_physics_enabled(self, *_args) -> None:
        """The tip's gap with a superconducting tip only, the modulation with the lock-in broadening only."""
        sis = self.combo_tip.currentData() == "superconducting"
        for widget in (self.field_tip_gap, self.field_tip_broadening, self.check_fit_tip):
            widget.setEnabled(sis)
        for widget in (self.field_modulation, self.combo_rms, self.check_fit_modulation):
            widget.setEnabled(self.check_lockin.isChecked())

    def _update_background_enabled(self, *_args) -> None:
        kind = self.combo_background.currentData()
        self.field_exclusion.setEnabled(kind == "spline")
        self.combo_normal.setEnabled(kind == "curve")

    def setup(self) -> GapSetup:
        """The settings of the pages."""
        normal = None
        if self.combo_background.currentData() == "curve":
            index = self.combo_normal.currentData()
            if index is None:
                raise ValueError("Background: plot the curve of the normal state in the window (no other curve)")
            normal = (self.curves[index][1], self.curves[index][2])
        return GapSetup(model=self.combo_model.currentData() or DEFAULT_MODEL, tip=self.combo_tip.currentData(),
                        temperature=self.spin_temperature.value(),
                        fit_temperature=self.check_fit_temperature.isChecked(), lockin=self.check_lockin.isChecked(),
                        modulation=self.field_modulation.value(), modulation_rms=self.combo_rms.currentIndex() == 0,
                        fit_modulation=self.check_fit_modulation.isChecked(), tip_gap=self.field_tip_gap.value(),
                        tip_broadening=self.field_tip_broadening.value(), fit_tip=self.check_fit_tip.isChecked(),
                        fit_offset=self.check_fit_offset.isChecked(), ungapped=self.check_ungapped.isChecked(),
                        background=self.combo_background.currentData(),
                        exclusion=self.field_exclusion.value() if math.isfinite(self.field_exclusion.value()) else 0.0,
                        normal_curve=normal, critical_temperature=self.spin_tc.value(),
                        fine=self.check_fine.isChecked(), energy_factor=self._energy_factor())

    def _make_function(self, setup: GapSetup, x: np.ndarray, y: np.ndarray):
        """The gap function of the curve (x, y): its grid and spline background are made of its points."""
        return gap_function(setup, x, y)

    def _physics_fields(self) -> list[tuple[str, QtWidgets.QWidget, float]]:
        factor = self._energy_factor()
        return [("T", self.spin_temperature, 1.0), ("Vmod", self.field_modulation, 1.0),
                ("Δtip", self.field_tip_gap, factor), ("Γtip", self.field_tip_broadening, factor)]

    def _physics_checks(self) -> list[tuple[str, QtWidgets.QCheckBox]]:
        return [("T", self.check_fit_temperature), ("Vmod", self.check_fit_modulation), ("Δtip", self.check_fit_tip),
                ("V0", self.check_fit_offset)]

    def _curve_changed(self, *_args) -> None:
        super()._curve_changed()
        if hasattr(self, "combo_normal"):
            self._fill_normal_curves()

    def _show_function(self) -> None:
        f = self.function
        spec = GAP_MODELS[self.combo_model.currentData() or DEFAULT_MODEL]
        self.label_description.setText(spec.description)
        self.label_formula.setText(spec.formula)
        self.formula_view.set_latex(spec.latex, spec.formula)
        self.label_parameters.setText(", ".join(f"{p.name} ({p.meaning})" for p in spec.parameters))
        self.label_reference.setText(spec.reference or "—")
        low, high, sample = f.sample
        x = np.linspace(low, high, 500)
        model = f.model
        try:
            self.sample_curve.setData(x, model.normalised(x, sample), connect="finite")
            self.sample_dos.setData(x, model.bare_dos(x, sample), connect="finite")
        except (ValueError, FloatingPointError):
            self.sample_curve.setData([], [])
            self.sample_dos.setData([], [])
        self.sample_plot.getPlotItem().setTitle(spec.name, size=f"{figure_pt(8)}pt")
        self.sample_plot.getPlotItem().vb.enableAutoRange()
        parts = [spec.dos]
        if spec.key in ("ag", "maki"):
            parts.append(gap_module.maki_dos)
        elif spec.key == "mcmillan":
            parts.append(gap_module.mcmillan_dos)
        parts += [gap_module.cell_dos, gap_module._primitive, gap_module.GapModel.core, gap_module.thermal_kernel,
                  gap_module.lockin_kernel]
        if self.combo_tip.currentData() == "superconducting":
            parts.append(gap_module.sis_conductance)
        code = []
        for part in parts:
            try:
                code.append(inspect.getsource(part).rstrip())
            except (OSError, TypeError):
                continue
        header = [f"# {spec.name}: {spec.description}", f"# {spec.formula}", f"# {f.formula}",
                  "# parameters: " + ", ".join(f.names), ""]
        self.text_code.setPlainText("\n".join(header) + "\n" + "\n\n\n".join(code))
        self.label_equation.setText(f"{html.escape(spec.name)}: {html.escape(f.formula)}")
        self.label_grid.setText(f"Energy grid: step {format_quantity(model.step, self.x_unit, 3)}"
                                + (f", {model.nodes} points over the Fermi surface / distribution"
                                   if model.nodes > 1 else ""))

    # ------------------------------------------------------------------ range
    def _gap_and_centre(self) -> tuple[float, float]:
        """The first gap of the current values and the gap's centre (V0 when fitted, else from the spectrum)."""
        names = self.function.names
        delta = next((float(self.values[k]) for k, p in enumerate(self.function.parameters)
                      if p.kind == "E" and p.name.startswith("Δ") and math.isfinite(self.values[k])
                      and self.values[k] > 0), math.nan)
        _name, x, y, _unit = self._curve()
        estimate = gap_module.estimate_gap(x, y)
        centre = float(self.values[names.index("V0")]) if self.check_fit_offset.isChecked() else estimate["centre"]
        if not math.isfinite(delta):
            delta = estimate["delta"]
        return delta, centre

    def set_range_from_gap(self) -> None:
        """Data Selection ▸ Set range: the gap's centre ± k·Δ."""
        delta, centre = self._gap_and_centre()
        k = self.spin_range.value()
        self.range.set_values(centre - k * delta, centre + k * delta)

    # ------------------------------------------------------------------ results
    def _short_title(self) -> str:
        return f"{self.function.name} gap fit"

    def create_window(self, what: str = "fit") -> SpectrumData | None:
        """Also ``normalised`` (the points and the fit divided by the background) and ``dos`` (the density of states
        of the fit without broadening, with the broadened one)."""
        if what not in ("normalised", "dos"):
            return super().create_window(what)
        if self.fit is None:
            QtWidgets.QMessageBox.information(self, self.title, "No fit: Fit until converged first")
            return None
        name, x, y, unit = self._curve()
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        model, values = self.fit.function.model, self.fit.values
        source = self.window.dataset
        if what == "normalised":
            keep = np.isfinite(x) & np.isfinite(y)
            order = np.argsort(x[keep], kind="stable")
            xs, ys = x[keep][order], y[keep][order]
            with np.errstate(divide="ignore", invalid="ignore"):
                data = ys / model.background(xs, values)
            fine = self.curve_x()
            channels = [Channel(name=f"{name} ÷ background", unit="", data=data, x=xs, meta={"Signal": name}),
                        Channel(name=f"{self.function.name} fit ÷ background", unit="", data=model.normalised(fine,
                                                                                                             values),
                                x=fine, meta={"Signal": name})]
            lines = {0: data_line(), 1: LineStyle(colour=tuple(self.btn_colour.colour), width=2.0)}
            title = f"{source.name} (normalised, {self.function.name} gap fit)"
        else:
            delta, _centre = self._gap_and_centre()
            low, high = self.range.values()
            span = max(abs(low), abs(high), 4 * delta)
            energies = np.linspace(-span, span, 2001)
            shift = float(values[self.fit.function.names.index("V0")])
            channels = [Channel(name="Density of states (no broadening)", unit="", data=model.bare_dos(energies,
                                                                                                         values),
                                x=energies, meta={"Signal": "DOS"}),
                        Channel(name="Broadened (thermal, lock-in)", unit="", data=model.normalised(energies + shift,
                                                                                                    values),
                                x=energies, meta={"Signal": "DOS"})]
            lines = {0: LineStyle(colour=(40, 40, 40), width=1.5), 1: LineStyle(colour=(200, 30, 30), width=1.5)}
            title = f"{source.name} (density of states, {self.function.name} gap fit)"
        dataset = SpectrumData(name=title, source_path=source.source_path, source_format=self.title,
                               channels=channels, x=Axis(name="Energy" if what == "dos" else self.x_name,
                                                         unit=("eV" if self._energy_factor() == 1.0 else self.x_unit)
                                                         if what == "dos" else self.x_unit,
                                                         values=channels[0].x.copy()),
                               info=self.info(), position=getattr(source, "position", None),
                               frame_position=getattr(source, "frame_position", None))
        self.open_dataset.emit(dataset, {"shown": [True] * len(channels),
                                         "curve_styles": {"0": curve_output_style(lines)}})
        return dataset

    # ------------------------------------------------------------------ maps
    def fit_map(self) -> SpectrumData | None:
        """Every spectrum of the line or gate map fitted (from the previous one's values): each free parameter
        against the position or gate voltage, with its error, R² and the reduced χ², in a new window."""
        window = self.window
        if not hasattr(window, "displayed_spectra"):
            QtWidgets.QMessageBox.information(self, self.title, "Fit every spectrum: for line and gate maps")
            return None
        try:
            setup = self.setup()
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, self.title, str(exc))
            return None
        if setup.background == "curve":
            QtWidgets.QMessageBox.information(self, self.title, "Fit every spectrum: choose another background (not a "
                                                                "curve of the window)")
            return None
        spectra, label, unit = window.displayed_spectra()
        x = np.asarray(window.v, dtype=float)
        positions = np.asarray(window.r, dtype=float)
        exclude = self.exclude.values() if self.check_exclude.isChecked() else None
        low, high = self.range.values()
        progress = QtWidgets.QProgressDialog("Fitting the spectra…", "Stop", 0, len(spectra), self)
        progress.setWindowTitle(f"{self.title}: every spectrum")
        progress.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(300)

        def report(done: int, total: int, text: str) -> bool:
            progress.setValue(done)
            progress.setLabelText(text)
            QtWidgets.QApplication.processEvents()
            return not progress.wasCanceled()

        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            fits = fit_spectra(lambda xx, yy: gap_function(setup, xx, yy), x, spectra, self.values, self.fixed(),
                               self.bounds(), lambda xx, yy: fit_mask(xx, yy, low, high, exclude),
                               iterations=self.spin_iterations.value(), tolerance=self.field_tolerance.value(),
                               confidence=self.spin_confidence.value() / 100,
                               scale_error=self.check_scale.isChecked(), progress=report)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
            progress.close()
        if not fits:
            return None
        count = len(fits)
        positions = positions[:count]
        x_unit, y_unit = self._unit()
        names = self.function.names
        fixed = self.fixed()
        channels, shown = [], []
        for k, parameter in enumerate(self.function.parameters):
            if k in fixed:
                continue
            values = np.array([f.values[k] if not isinstance(f, str) else np.nan for f in fits])
            errors = np.array([f.errors[k] if not isinstance(f, str) else np.nan for f in fits])
            p_unit = parameter_unit(parameter.kind, x_unit, y_unit)
            channels.append(Channel(name=names[k], unit=p_unit, data=values, x=positions.copy(),
                                    meta={"Signal": names[k]}))
            channels.append(Channel(name=f"σ({names[k]})", unit=p_unit, data=errors, x=positions.copy(),
                                    meta={"Signal": f"σ({names[k]})"}))
            shown += [parameter.kind == "E", False]
        for title, values in (("R²", [f.r2 if not isinstance(f, str) else np.nan for f in fits]),
                              ("Reduced χ²", [f.reduced_chi2 if not isinstance(f, str) else np.nan for f in fits])):
            channels.append(Channel(name=title, unit="", data=np.array(values, dtype=float), x=positions.copy(),
                                    meta={"Signal": title}))
            shown.append(False)
        failed = sum(1 for f in fits if isinstance(f, str) or not f.converged)
        source = window.dataset
        info = {f"{self.title} of every spectrum of": f"{source.name}: {label}",
                "Model": self.function.name, "Function": self.function.formula,
                "Range": f"{format_quantity(low, self.x_unit, 6)} … {format_quantity(high, self.x_unit, 6)}",
                "Spectra fitted": count, "Not converged or failed": failed,
                "Fixed": ", ".join(f"{names[k]} = {v:.6g}" for k, v in fixed.items()) or "—"}
        dataset = SpectrumData(name=f"{source.name} ({self.function.name} gap fit vs {window.r_name.lower()})",
                               source_path=source.source_path, source_format=self.title, channels=channels,
                               x=Axis(name=window.r_name, unit=window.r_unit, values=positions.copy()), info=info)
        self.open_dataset.emit(dataset, {"shown": shown or [True] * len(channels)})
        self._message(f"Every spectrum fitted: {count} spectra, {failed} not converged or failed", "ok" if not failed
                      else "warning")
        return dataset

    # ------------------------------------------------------------------ closing
    def _saved_settings(self) -> list[tuple[str, object]]:
        return [("model", self.combo_model.currentData()), ("auto", self.check_auto.isChecked()),
                ("iterations", self.spin_iterations.value()), ("tolerance", self.field_tolerance.value()),
                ("reinitialize", self.check_reinitialize.isChecked()), ("temperature", self.spin_temperature.value()),
                ("fit_temperature", self.check_fit_temperature.isChecked()), ("tc", self.spin_tc.value()),
                ("tip", self.combo_tip.currentData()), ("tip_gap", self.field_tip_gap.value()),
                ("tip_broadening", self.field_tip_broadening.value()),
                ("modulation", self.field_modulation.value()), ("modulation_rms", self.combo_rms.currentIndex() == 0),
                ("fit_offset", self.check_fit_offset.isChecked()), ("ungapped", self.check_ungapped.isChecked()),
                ("fine", self.check_fine.isChecked()), ("background", self.combo_background.currentData()),
                ("exclusion", self.field_exclusion.value() if math.isfinite(self.field_exclusion.value()) else 0.0),
                ("range_k", self.spin_range.value()), ("half_widths", self.edit_half_widths.text()),
                ("whole", self.check_whole.isChecked()), ("starts", self.spin_starts.value()),
                ("choose_background", self.check_choose_background.isChecked()),
                ("criterion", self.combo_criterion.currentData())]
