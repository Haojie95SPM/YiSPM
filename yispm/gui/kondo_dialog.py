# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Advanced process ▸ Kondo resonance ▸ Kondo fit of a spectrum: a curve of a window of curves, the spectrum cut of a
line or gate map (it follows the cursor), or the spectrum of a grid.

:class:`KondoFitDialog` is the Nonlinear curve fit (:class:`.nlfit_dialog.NonlinearFitDialog`: parameters, fixed,
bounds, Initialize, 1 Iteration, Fit until converged, the results, residuals, Find X/Y, Copy report, Create window) of
the conductance of :mod:`yispm.processing.kondo`, with Best fit and the cursor of a map followed
(:class:`.spectroscopy_fit.SpectroscopyFitDialog`).  Its Settings pages:

* *Kondo Model* — the line shape of the resonance (by group: a single resonance — Lorentzian, Fano, Frota —, or split
  by a magnetic field), its description, formula (as written, and as printed below it), reference, and its shape (the
  conductance at 1 K, and the line shape unbroadened); the conventions of the Kondo temperature;
* *Data Selection* — the curve, the range fitted (the blue band; *Range ± k·HWHM* about the resonance), a range left
  out;
* *Temperature & Broadening* — the temperature (fixed, or fitted: an effective temperature), the lock-in's modulation
  broadening (only when ticked: off in every new window, whatever the last one used; the amplitude as rms or peak,
  fixed or fitted), a finer energy grid;
* *Background* — none (already subtracted), constant, linear, quadratic, cubic, or another curve of the window (e.g.
  measured on the bare substrate) times a factor, added to the resonance;
* *Best Fit* — the ranges (± k·HWHM, the whole curve), the starting values per range, the background chosen by BIC,
  the criterion; *Best fit* runs it and lists every candidate;
* *Fit Control*, *Fitted Curves*, *Residuals*, *Find X/Y*.

*Create window* also makes the data and the fit without the background (the resonance alone) and the line shape of
the fit without broadening, with the broadened one.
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
from ..processing import kondo as kondo_module
from ..processing.kondo import (BACKGROUNDS, CATEGORIES, KONDO_MODELS, KondoRecipe, KondoSetup, best_fit,
                                kondo_function, resonance_scale)
from .curve_style import LineStyle
from .data_windows import style_plot
from .fit_tools import NumberField, curve_output_style, data_line, results_table
from .formula_view import FormulaView
from .gap_dialog import CRITERIA, MEV
from .spectroscopy_fit import SpectroscopyFitDialog
from .portable import figure_pt  # (texts of figures as large on macOS as elsewhere)

ALL_MODELS = "All models"
DEFAULT_MODEL = "fano"
SETTINGS_PAGES = ("Kondo Model", "Data Selection", "Temperature & Broadening", "Background", "Best Fit", "Fit Control",
                  "Fitted Curves", "Residuals", "Find X/Y")
# The code of each line shape (the Code tab)
_SHAPE_CODE = {"lorentz": (kondo_module.lorentz, kondo_module.lorentz_primitive),
               "fano": (kondo_module.fano, kondo_module.fano_primitive),
               "frota": (kondo_module.frota, kondo_module.frota_primitive)}
TK_NOTE = ("Kondo temperature (derived parameters), from the half width (HWHM) of the resonance:\n"
           "• T_K (kB·T_K = HWHM): the width at T = 0 — the simplest convention, for T ≪ T_K;\n"
           "• T_K (Fermi liquid, at T): FWHM = √((2π·kB·T)² + (2·kB·T_K)²) (Nagaoka et al. 2002, Otte et al. 2008; "
           "empty when the resonance is narrower than π·kB·T);\n"
           "• T_K (Frota, Jacob, at T): HWHM(T) of the Frota peak after Jacob, Phys. Rev. B 108, L161109 (2023), "
           "Wilson's T_K (HWHM = 3.92·kB·T_K at T = 0) — about 4 times lower than kB·T_K = HWHM.\n"
           "T is the temperature of the fit (the tip's, for the thermal broadening).")


class KondoFitDialog(SpectroscopyFitDialog):
    """Kondo resonance fit of a spectrum (see the module's description)."""

    TITLES = {"kondo": "Kondo Resonance Fit"}
    KIND = "kondo"
    STORE = "kondofit"
    BACKGROUNDS = BACKGROUNDS
    RANGE_K = 8.0
    _best_fit = staticmethod(best_fit)
    RECIPE = KondoRecipe  # (Multiple curve fit: this window's settings — user's wish)

    def __init__(self, window, plot: pg.PlotWidget, parent=None, store: QtCore.QSettings | None = None):
        super().__init__(window, plot, parent, store)
        menu = self.btn_create.menu()
        menu.addSeparator()
        for text, what, tip in (("Data and fit − background (the resonance alone)", "resonance",
                                 "The points and the fitted curve minus the fitted background"),
                                ("Line shape (no broadening)", "shape",
                                 "The line shape of the fit (A·R), without the temperature and lock-in broadening, "
                                 "with the broadened one")):
            menu.addAction(text, lambda w=what: self.create_window(w)).setToolTip(tip)
        self._update_physics_enabled()

    # ------------------------------------------------------------------ settings
    def _initial_function(self):
        setup = self._stored_setup()
        _name, x, y, _unit = self.curves[0]
        try:
            return kondo_function(setup, x, y)
        except ValueError:
            return kondo_function(dataclasses.replace(setup, background="linear"), x, y)

    def _stored_setup(self) -> KondoSetup:
        s = self._stored
        model = s("model", DEFAULT_MODEL)
        background = s("background", "linear")
        return KondoSetup(model=model if model in KONDO_MODELS else DEFAULT_MODEL,
                          background="linear" if background == "curve" or background not in BACKGROUNDS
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
        self.combo_model.setToolTip("The line shape of the Kondo resonance")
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
        self.sample_plot.setToolTip("Red: the resonance at 1 K (HWHM = 1 meV, A = 1); grey dashed: the line shape "
                                    "without broadening")
        # (named: the curves of its Create window — in its corner with the mouse over it, user's wish)
        self.sample_bare = self.sample_plot.plot(pen=pg.mkPen((150, 150, 150), width=1.2,
                                                              style=QtCore.Qt.PenStyle.DashLine),
                                                 name="Line shape without broadening")
        self.sample_curve = self.sample_plot.plot(pen=pg.mkPen((200, 30, 30), width=2),
                                                  name="Resonance at 1 K (HWHM = 1 meV, A = 1)")
        form.addRow("Group:", self.combo_category)
        form.addRow("Model:", self.combo_model)
        form.addRow("Description:", self.label_description)
        form.addRow("Line shape:", self.label_formula)
        self.formula_view = FormulaView()
        self.formula_view.setToolTip("The line shape of the model as printed")
        form.addRow(self.formula_view)
        form.addRow("Parameters:", self.label_parameters)
        form.addRow("Reference:", self.label_reference)
        layout.addLayout(form)
        layout.addWidget(QtWidgets.QLabel("Shape (HWHM = 1 meV, 1 K):"))
        layout.addWidget(self.sample_plot)
        for text in ("Fitted: G(V) = B(V) + A·[R ⊗ thermal ⊗ lock-in](V) — the line shape R of the resonance (0 far "
                     "from it) broadened by the temperature (−∂f/∂E of the tip) and the lock-in's modulation, its "
                     "amplitude A, on the background B (the conductance without the resonance).", TK_NOTE):
            note = QtWidgets.QLabel(text)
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
        self.spin_range.setRange(1.0, 100.0)
        self.spin_range.setDecimals(1)
        self.spin_range.setValue(self._stored("range_k", 8.0, float))
        self.spin_range.setPrefix("± ")
        self.spin_range.setSuffix(" HWHM")
        button = QtWidgets.QPushButton("Set range")
        button.setToolTip("The range fitted: the resonance's position E_K ± this many times its half width (HWHM)")
        button.clicked.connect(self.set_range_from_resonance)
        row.addWidget(QtWidgets.QLabel("Range about the resonance:"))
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
        self.spin_temperature.setToolTip("The temperature of the thermal broadening (−∂f/∂E of the tip: FWHM 3.5 kT), "
                                         "also that of the Kondo temperatures corrected for T")
        self.check_fit_temperature = QtWidgets.QCheckBox("Fit it (effective temperature)")
        self.check_fit_temperature.setChecked(self._stored("fit_temperature", False, bool))
        self.check_fit_temperature.setToolTip("The temperature a free parameter: an effective temperature that also "
                                              "takes up other broadenings (electronic noise, the lock-in...)")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.spin_temperature)
        row.addWidget(self.check_fit_temperature)
        row.addStretch(1)
        form.addRow("Temperature:", row)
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
        # -- grid
        self.check_fine = QtWidgets.QCheckBox("Finer energy grid (slower)")
        self.check_fine.setChecked(self._stored("fine", False, bool))
        self.check_fine.setToolTip("The energy grid at a quarter of the points' spacing instead of a half")
        form.addRow(self.check_fine)
        self.label_grid = QtWidgets.QLabel()
        self.label_grid.setStyleSheet("color: #555;")
        form.addRow(self.label_grid)
        note = QtWidgets.QLabel("The width of the resonance is intrinsic: the thermal and lock-in broadenings are "
                                "deconvolved by the fit.  A resonance much narrower than the resolution (FWHM 3.5 kT "
                                "and √3·a) is poorly determined.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #555;")
        form.addRow(note)
        # -- connections: what changes the parameters / only their values
        self.check_lockin.toggled.connect(self._structure_changed)
        self.check_lockin.toggled.connect(self._update_physics_enabled)
        for signal in (self.check_fine.toggled, self.combo_rms.currentIndexChanged):
            signal.connect(self._setup_changed)
        self.spin_temperature.valueChanged.connect(lambda value: self._set_parameter("T", value))
        self.field_modulation.edited.connect(lambda value: self._set_parameter("Vmod", value))
        self.check_fit_temperature.toggled.connect(lambda on: self._fit_parameter(("T",), on))
        self.check_fit_modulation.toggled.connect(lambda on: self._fit_parameter(("Vmod",), on))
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
        self.combo_background.setToolTip("B(V), the conductance without the resonance, added to it: its parameters "
                                         "are fitted with the others")
        form.addRow("Background:", self.combo_background)
        self.combo_substrate = QtWidgets.QComboBox()
        self.combo_substrate.setToolTip("A curve plotted in the same window (e.g. measured on the bare substrate "
                                        "near the impurity): the background is this curve times a factor")
        form.addRow("Background curve:", self.combo_substrate)
        self._fill_substrate_curves()
        note = QtWidgets.QLabel("G(V) = B(V) + A·[R ⊗ broadening](V).  None: the background already subtracted.  "
                                "Polynomial: G0 + G1·V + G2·V² + G3·V³ (G0: the conductance without the resonance).  "
                                "Curve: the curve chosen times s.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #555;")
        form.addRow(note)
        self.combo_background.currentIndexChanged.connect(self._structure_changed)
        self.combo_background.currentIndexChanged.connect(self._update_background_enabled)
        self.combo_substrate.currentIndexChanged.connect(self._setup_changed)
        self._update_background_enabled()
        return page

    def _best_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        form = QtWidgets.QFormLayout()
        self.edit_half_widths = QtWidgets.QLineEdit(self._stored("half_widths", "3, 5, 8, 12, 20"))
        self.edit_half_widths.setToolTip("The ranges tried: the resonance's position ± these multiples of its half "
                                         "width (HWHM)")
        form.addRow("Ranges (± k·HWHM):", self.edit_half_widths)
        self.check_whole = QtWidgets.QCheckBox("Also the whole curve")
        self.check_whole.setChecked(self._stored("whole", True, bool))
        form.addRow(self.check_whole)
        self.spin_starts = QtWidgets.QSpinBox()
        self.spin_starts.setRange(1, 50)
        self.spin_starts.setValue(self._stored("starts", 6, int))
        self.spin_starts.setToolTip("Fits per range: from the current values, from those found from the points of the "
                                    "range, and from variations of the position, width, shape and amplitude (the best "
                                    "kept)")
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
        for key, spec in KONDO_MODELS.items():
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

    def _fill_substrate_curves(self) -> None:
        current = self.combo_substrate.currentText()
        self.combo_substrate.blockSignals(True)
        self.combo_substrate.clear()
        chosen = self.combo_curve.currentIndex() if hasattr(self, "combo_curve") else 0
        for k, (name, *_rest) in enumerate(self.curves):
            if k != chosen:
                self.combo_substrate.addItem(name, k)
        self.combo_substrate.setCurrentIndex(max(self.combo_substrate.findText(current), 0))
        self.combo_substrate.blockSignals(False)

    def _update_physics_enabled(self, *_args) -> None:
        """The modulation with the lock-in broadening only."""
        for widget in (self.field_modulation, self.combo_rms, self.check_fit_modulation):
            widget.setEnabled(self.check_lockin.isChecked())

    def _update_background_enabled(self, *_args) -> None:
        self.combo_substrate.setEnabled(self.combo_background.currentData() == "curve")

    def setup(self) -> KondoSetup:
        """The settings of the pages."""
        substrate = None
        if self.combo_background.currentData() == "curve":
            index = self.combo_substrate.currentData()
            if index is None:
                raise ValueError("Background: plot the curve of the background in the window (no other curve)")
            substrate = (self.curves[index][1], self.curves[index][2])
        return KondoSetup(model=self.combo_model.currentData() or DEFAULT_MODEL,
                          temperature=self.spin_temperature.value(),
                          fit_temperature=self.check_fit_temperature.isChecked(),
                          lockin=self.check_lockin.isChecked(), modulation=self.field_modulation.value(),
                          modulation_rms=self.combo_rms.currentIndex() == 0,
                          fit_modulation=self.check_fit_modulation.isChecked(),
                          background=self.combo_background.currentData(), substrate_curve=substrate,
                          fine=self.check_fine.isChecked(), energy_factor=self._energy_factor())

    def _make_function(self, setup: KondoSetup, x: np.ndarray, y: np.ndarray):
        """The Kondo function of the curve (x, y): its grid is made of its points."""
        return kondo_function(setup, x, y)

    def _physics_fields(self) -> list[tuple[str, QtWidgets.QWidget, float]]:
        return [("T", self.spin_temperature, 1.0), ("Vmod", self.field_modulation, 1.0)]

    def _physics_checks(self) -> list[tuple[str, QtWidgets.QCheckBox]]:
        return [("T", self.check_fit_temperature), ("Vmod", self.check_fit_modulation)]

    def _curve_changed(self, *_args) -> None:
        super()._curve_changed()
        if hasattr(self, "combo_substrate"):
            self._fill_substrate_curves()

    def _show_function(self) -> None:
        f = self.function
        spec = KONDO_MODELS[self.combo_model.currentData() or DEFAULT_MODEL]
        self.label_description.setText(spec.description)
        self.label_formula.setText(spec.formula)
        self.formula_view.set_latex(spec.latex, spec.formula)
        self.label_parameters.setText(", ".join(f"{p.name} ({p.meaning})" for p in spec.parameters))
        self.label_reference.setText(spec.reference or "—")
        low, high, sample = f.sample
        x = np.linspace(low, high, 500)
        model = f.model
        try:
            self.sample_curve.setData(x, model.resonance(x, sample), connect="finite")
            self.sample_bare.setData(x, model.bare(x, sample), connect="finite")
        except (ValueError, FloatingPointError):
            self.sample_curve.setData([], [])
            self.sample_bare.setData([], [])
        self.sample_plot.getPlotItem().setTitle(spec.name, size=f"{figure_pt(8)}pt")
        self.sample_plot.getPlotItem().vb.enableAutoRange()
        parts = list(_SHAPE_CODE[spec.key.removesuffix("_split")])
        if spec.split:
            parts.append(kondo_module._split)
        parts += [kondo_module.KondoModel.core, gap_module.thermal_kernel, gap_module.lockin_kernel]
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
        self.label_grid.setText(f"Energy grid: step {format_quantity(model.step, self.x_unit, 3)}")

    # ------------------------------------------------------------------ range
    def set_range_from_resonance(self) -> None:
        """Data Selection ▸ Set range: the resonance's position ± k·HWHM."""
        _name, x, y, _unit = self._curve()
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        keep = np.isfinite(x) & np.isfinite(y)
        centre, hwhm = resonance_scale(self.function, self.values, x[keep], y[keep])
        k = self.spin_range.value()
        self.range.set_values(centre - k * hwhm, centre + k * hwhm)

    # ------------------------------------------------------------------ results
    def _short_title(self) -> str:
        return f"{self.function.name} Kondo fit"

    def create_window(self, what: str = "fit") -> SpectrumData | None:
        """Also ``resonance`` (the points and the fit minus the background) and ``shape`` (the line shape A·R of the
        fit without broadening, with the broadened one)."""
        if what not in ("resonance", "shape"):
            return super().create_window(what)
        if self.fit is None:
            QtWidgets.QMessageBox.information(self, self.title, "No fit: Fit until converged first")
            return None
        name, x, y, unit = self._curve()
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        model, values = self.fit.function.model, self.fit.values
        amplitude = float(values[self.fit.function.names.index("A")])
        source = self.window.dataset
        if what == "resonance":
            keep = np.isfinite(x) & np.isfinite(y)
            order = np.argsort(x[keep], kind="stable")
            xs, ys = x[keep][order], y[keep][order]
            fine = self.curve_x()
            channels = [Channel(name=f"{name} − background", unit=unit, data=ys - model.background(xs, values), x=xs,
                                meta={"Signal": name}),
                        Channel(name=f"{self.function.name} fit − background", unit=unit,
                                data=amplitude * model.resonance(fine, values), x=fine, meta={"Signal": name})]
            lines = {0: data_line(), 1: LineStyle(colour=tuple(self.btn_colour.colour), width=2.0)}
            title = f"{source.name} (resonance, {self.function.name} Kondo fit)"
        else:
            low, high = self.range.values()
            energies = np.linspace(low, high, 2001)
            channels = [Channel(name="Line shape (no broadening)", unit=unit, data=amplitude * model.bare(energies,
                                                                                                         values),
                                x=energies, meta={"Signal": "A·R"}),
                        Channel(name="Broadened (thermal, lock-in)", unit=unit,
                                data=amplitude * model.resonance(energies, values), x=energies, meta={"Signal": "A·R"})]
            lines = {0: LineStyle(colour=(40, 40, 40), width=1.5), 1: LineStyle(colour=(200, 30, 30), width=1.5)}
            title = f"{source.name} (line shape, {self.function.name} Kondo fit)"
        dataset = SpectrumData(name=title, source_path=source.source_path, source_format=self.title,
                               channels=channels, x=Axis(name=self.x_name, unit=self.x_unit,
                                                         values=channels[0].x.copy()),
                               info=self.info(), position=getattr(source, "position", None),
                               frame_position=getattr(source, "frame_position", None))
        self.open_dataset.emit(dataset, {"shown": [True] * len(channels),
                                         "curve_styles": {"0": curve_output_style(lines)}})
        return dataset

    # ------------------------------------------------------------------ closing
    def _saved_settings(self) -> list[tuple[str, object]]:
        return [("model", self.combo_model.currentData()), ("auto", self.check_auto.isChecked()),
                ("iterations", self.spin_iterations.value()), ("tolerance", self.field_tolerance.value()),
                ("reinitialize", self.check_reinitialize.isChecked()), ("temperature", self.spin_temperature.value()),
                ("fit_temperature", self.check_fit_temperature.isChecked()),
                ("modulation", self.field_modulation.value()), ("modulation_rms", self.combo_rms.currentIndex() == 0),
                ("fine", self.check_fine.isChecked()), ("background", self.combo_background.currentData()),
                ("range_k", self.spin_range.value()), ("half_widths", self.edit_half_widths.text()),
                ("whole", self.check_whole.isChecked()), ("starts", self.spin_starts.value()),
                ("choose_background", self.check_choose_background.isChecked()),
                ("criterion", self.combo_criterion.currentData())]
