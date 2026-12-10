# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Advanced process ▸ Frequency shift deconvolution: the tip–sample force of an FM-AFM frequency shift curve Δf(Z)
(:mod:`yispm.processing.force_deconvolution`), in a window of its own beside the curve window (which is not changed).

* *Curve*: a curve of the window (the frequency shift found by its name, else its unit Hz); the X axis must be a
  length (Z, m).
* *Method*: Sader–Jarvis (any amplitude), the matrix method, the small- and the large-amplitude approximations — each
  with its formula (as written and as printed) and reference; the forward relation Δf(F) above them.
* *Cantilever*: the resonance frequency f0, the spring constant k and the oscillation amplitude a (zero-to-peak or
  peak-to-peak) — from the file's header or comment when written there, else those of the last time.
* *The curve*: its Z (the closest approach, or the oscillation's centre), which end is far from the surface, the
  long-range Δf subtracted — the far end's, a value, an **off-site curve** (the same Δf(Z) over the bare surface: one
  of this window's other curves or of another window of Δf(Z) curves) or a **power law** fitted to the far part (van
  der Waals) —, the continuation beyond the curve, a smoothing.
* *Result*: the strongest attraction, the energy minimum, the check of the method and the **inflection point test**
  (Sader et al. 2018: is the force valid at this amplitude? if not, the amplitudes to measure with), the inflection
  points marked on the force; **Fit the force**: a Morse or Lennard-Jones force (well depth, equilibrium Z, decay
  length), drawn dashed on the force (its potential on the energy).
* The pictures: Δf (as measured, as deconvolved, and recomputed from the force: their misfit tells whether the
  method suits the amplitude) and the force (or the energy, or the force gradient) against Z.  *Create window* opens
  the force, energy, force gradient and both Δf as a window of curves; each graph's own *Create window* (in its lower
  left corner, shown only while the mouse is over it — user's wish) its curves as plotted.
"""

from __future__ import annotations

import html
import math

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtWidgets

from ..core.data import Axis, Channel, SpectrumData
from ..core.units import format_quantity
from ..processing import force_deconvolution as fd
from .data_windows import add_create_window_button, add_grid_button, open_graph_curves, style_plot
from .fit_tools import NumberField
from .formula_view import FormulaView

PM = 1e-12  # (amplitudes typed in pm, kept in m)
SHOWN = {"force": ("Force", "N"), "energy": ("Energy", "eV"), "gradient": ("Force gradient k_ts", "N/m")}


class ForceDeconvolutionDialog(QtWidgets.QDialog):
    """Frequency shift deconvolution of a curve of a window of curves (see the module's description)."""

    open_dataset = QtCore.Signal(object, dict)  # a window to open: (dataset, its display settings)
    status = QtCore.Signal(str)

    def __init__(self, window, parent=None, store: QtCore.QSettings | None = None, others=None):
        """``window``: the window of curves (its graph ``plot``); ValueError without a curve against a length.
        ``others()``: the other windows of curves open (their Δf(Z) curves: the off-site curves offered)."""
        super().__init__(parent)
        self.window = window
        self.store = store
        self.others = others
        self.law: fd.ForceLawFit | None = None
        self.test: fd.InflectionTest | None = None
        self.curves = window.plotted_curves(window.plot)
        x_name, x_unit = window.x_quantity(window.plot)
        if not self.curves:
            raise ValueError("Frequency shift deconvolution: the window has no curve")
        if x_unit != "m":
            raise ValueError(f"Frequency shift deconvolution: a curve of Δf against Z (a length, m) — this one is "
                             f"against {x_name}{f' ({x_unit})' if x_unit else ''}")
        self.x_name = x_name
        self.result: fd.ForceResult | None = None
        self.setWindowTitle(f"Frequency shift deconvolution — {window.dataset.name}")
        found = fd.cantilever_from_header(window.dataset)
        value = (lambda key, default: float(store.value(f"force/{key}", default))) if store else \
            (lambda key, default: default)
        text = (lambda key, default: str(store.value(f"force/{key}", default))) if store else \
            (lambda key, default: default)

        # ---- settings
        self.combo_curve = QtWidgets.QComboBox()
        for name, *_rest in self.curves:
            self.combo_curve.addItem(name)
        shifts = fd.frequency_shift_curves(self.curves)
        self.combo_curve.setCurrentIndex(shifts[0] if shifts else 0)
        self.combo_curve.setToolTip("The frequency shift curve deconvolved (Δf against Z)")
        self.combo_method = QtWidgets.QComboBox()
        for key, (name, _formula, _reference) in fd.METHODS.items():
            self.combo_method.addItem(name, key)
        self.combo_method.setCurrentIndex(max(0, self.combo_method.findData(text("method", "sader_jarvis"))))
        self.combo_method.setToolTip("Sader–Jarvis: any amplitude (≤ ~5 % error).  Matrix method: exact to first "
                                     "order, but amplifies the noise (smooth Δf).  Small / large amplitude: only when "
                                     "a is much smaller / larger than the decay length of the force")
        self.label_formula = QtWidgets.QLabel()
        self.label_formula.setWordWrap(True)
        self.label_formula.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.label_formula.setStyleSheet("QLabel { background: #fffbe8; border: 1px solid #e0d5a8; padding: 3px; }")
        self.formula_view = FormulaView()
        self.formula_view.setToolTip("The method's formula as printed (Ω = Δf/f0, a the amplitude, z the distance of "
                                     "closest approach)")
        self.label_reference = QtWidgets.QLabel()
        self.label_reference.setWordWrap(True)
        self.label_reference.setStyleSheet("color: #555;")
        self.field_f0 = NumberField(1.0, found.get("f0", value("f0", 25_000.0)), 110)
        self.field_f0.setToolTip("The resonance frequency of the free cantilever (Hz)")
        self.field_k = NumberField(1.0, found.get("k", value("k", 1800.0)), 110)
        self.field_k.setToolTip("The spring constant (N/m): e.g. ~1800 N/m for a qPlus sensor, 1–50 N/m for silicon "
                                "cantilevers")
        self.field_amplitude = NumberField(PM, found.get("amplitude", value("amplitude", 50e-12)), 110)
        self.field_amplitude.setToolTip("The oscillation amplitude (pm)")
        self.combo_amplitude = QtWidgets.QComboBox()
        self.combo_amplitude.addItems(["zero-to-peak", "peak-to-peak"])
        self.combo_amplitude.setCurrentIndex(0 if "amplitude" in found else int(value("peak_to_peak", 0)))
        self.combo_amplitude.setToolTip("The formulas take a, the zero-to-peak amplitude (half the peak-to-peak)")
        found_text = ", ".join(f"{name} {format_quantity(found[key], unit, 6)}" for key, name, unit in
                               (("f0", "f0", "Hz"), ("k", "k", "N/m"), ("amplitude", "a", "m")) if key in found)
        self.label_found = QtWidgets.QLabel(f"From the file: {found_text} (check them)" if found_text
                                            else "Not in the file: type them")
        self.label_found.setWordWrap(True)
        self.label_found.setStyleSheet("color: #555;")
        self.combo_reference = self._combo(fd.REFERENCES, text("reference", "closest"),
                                           "The Z of the curve: the distance of closest approach (the lower turning "
                                           "point; the formulas' z), or the oscillation's centre (z = Z − a)")
        self.combo_far = self._combo(fd.FAR_ENDS, text("far", "auto"),
                                     "The end of the curve far from the surface, where the integrals end (auto: the "
                                     "end where |Δf| is smaller)")
        stored = text("offset", "far")
        self.combo_offset = self._combo(fd.OFFSETS, "far" if stored == "curve" else stored,  # (an off-site curve: chosen
                                        "The integrals take Δf = 0 beyond the curve: a long-range Δf (van der Waals, "
                                        "electrostatic) not decayed at its far end is subtracted — the force found is "
                                        "then the short-range force.\nOff-site curve: the same Δf(Z) measured over the "
                                        "bare surface beside the atom or molecule (the most reliable).\nPower law: "
                                        "A/(z − z₀)ⁿ fitted to the far part of the curve and extrapolated")
        self.field_offset = NumberField(1.0, value("offset_value", 0.0), 80)
        self.field_offset.setToolTip("The Δf subtracted (Hz)")
        self.combo_offsite = QtWidgets.QComboBox()  # (filled by _fill_offsite: this window's and the others' curves)
        self.combo_offsite.setSizeAdjustPolicy(
            QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo_offsite.setMinimumContentsLength(16)
        self.combo_offsite.setToolTip("The off-site curve subtracted: the same Δf(Z) over the bare surface beside the "
                                      "site — another curve of this window, or of another window of Δf(Z) curves "
                                      "(interpolated at the Z of the curve; the curve kept where both are)")
        self.spin_power = QtWidgets.QSpinBox()
        self.spin_power.setRange(10, 90)
        self.spin_power.setSingleStep(5)
        self.spin_power.setSuffix(" % of the curve (far end)")
        self.spin_power.setValue(int(value("power_part", 50)))
        self.spin_power.setToolTip("The power law A/(z − z₀)ⁿ (the van der Waals background) is fitted to this far part "
                                   "of the curve, where the short-range forces have decayed, then subtracted from all "
                                   "of it (drawn dashed on Δf)")
        self.combo_law = self._combo({key: name for key, (name, _f, _u) in fd.FORCE_LAWS.items()}, "none",
                                     "A force law fitted to the force recovered (over the curve, or up to the Z typed): "
                                     "Morse — U = E·[(1 − e^(−(z − ze)/λ))² − 1] —, or Lennard-Jones (12-6) — U = "
                                     "E·[(de/d)¹² − 2(de/d)⁶] —: the well depth E, the equilibrium Z, the decay "
                                     "length; drawn dashed on the force (its potential on the energy)")
        self.field_law_upto = NumberField(1e-12, math.nan, 80)
        self.field_law_upto.setToolTip("Fitted up to this Z (pm; empty: the whole curve) — e.g. the attractive part only")
        self.label_law = QtWidgets.QLabel()
        self.label_law.setWordWrap(True)
        self.label_law.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.label_test = QtWidgets.QLabel()
        self.label_test.setWordWrap(True)
        self.label_test.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.label_test.setToolTip("The inflection point test of Sader, Hughes, Huber & Giessibl (Nat. Nanotechnol. 13, "
                                   "1088 (2018)): at each inflection point of the force, S = (z_inf²/4)·F‴/F′ (z from "
                                   "the closest approach); S ≳ −1, or a negligible jump: valid for any amplitude; "
                                   "else the amplitudes √(−F′/F‴) ≲ a ≲ z_inf/2 are forbidden — the force closer than "
                                   "z_inf − 2a may be an artefact.  Forces alike at two amplitudes are robust")
        self.combo_tail = self._combo(fd.TAILS, text("tail", "zero"),
                                      "Beyond the curve: Δf = 0, or an exponential fitted to its far 20 % (a curve "
                                      "that stops before Δf has decayed)")
        self.spin_smooth = QtWidgets.QSpinBox()
        self.spin_smooth.setRange(0, 501)
        self.spin_smooth.setSingleStep(2)
        self.spin_smooth.setSpecialValueText("Off")
        self.spin_smooth.setSuffix(" points")
        self.spin_smooth.setValue(int(value("smooth", 0)))
        self.spin_smooth.setToolTip("Savitzky–Golay smoothing of Δf (cubic) before the deconvolution: the matrix "
                                    "method and the derivative of Sader–Jarvis amplify the noise")
        self.label_result = QtWidgets.QLabel()
        self.label_result.setWordWrap(True)
        self.label_result.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.btn_create = QtWidgets.QPushButton("Create window")
        self.btn_create.setToolTip("The force, the energy, the force gradient and both Δf against Z in a new window of "
                                   "curves (the force shown)")

        settings = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(settings)
        form.setContentsMargins(4, 4, 4, 4)
        form.addRow(QtWidgets.QLabel(f"<b>{html.escape(window.dataset.name)}</b>"))
        form.addRow("Curve:", self.combo_curve)
        forward = FormulaView()
        forward.set_latex(fd.FORWARD_LATEX, "Δf(z)/f0 = −(1/(π·a·k))·∫ F(z + a(1 + u))·u/√(1 − u²) du")
        forward.setToolTip("The frequency shift of the force (first order, Giessibl 1997): z the distance of closest "
                           "approach, a the amplitude, k the spring constant")
        form.addRow(QtWidgets.QLabel("<b>Method</b>"))
        form.addRow(forward)
        form.addRow(self.combo_method)
        form.addRow(self.label_formula)
        form.addRow(self.formula_view)
        form.addRow(self.label_reference)
        form.addRow(QtWidgets.QLabel("<b>Cantilever</b>"))
        form.addRow("f0 (Hz):", self.field_f0)
        form.addRow("k (N/m):", self.field_k)
        amplitude_row = QtWidgets.QHBoxLayout()
        amplitude_row.addWidget(self.field_amplitude)
        amplitude_row.addWidget(self.combo_amplitude)
        amplitude_row.addStretch(1)
        form.addRow("Amplitude (pm):", amplitude_row)
        form.addRow(self.label_found)
        form.addRow(QtWidgets.QLabel("<b>The curve</b>"))
        form.addRow("Z of the curve:", self.combo_reference)
        form.addRow("Far from the surface:", self.combo_far)
        offset_row = QtWidgets.QHBoxLayout()
        offset_row.addWidget(self.combo_offset, 1)
        offset_row.addWidget(self.field_offset)
        offset_row.addWidget(QtWidgets.QLabel("Hz"))
        form.addRow("Long-range Δf:", offset_row)
        form.addRow("Off-site curve:", self.combo_offsite)
        form.addRow("Power law fitted to:", self.spin_power)
        self._form = form
        form.addRow("Beyond the curve:", self.combo_tail)
        form.addRow("Smoothing:", self.spin_smooth)
        form.addRow(QtWidgets.QLabel("<b>Result</b>"))
        form.addRow(self.label_result)
        form.addRow("Inflection point test:", self.label_test)
        law_row = QtWidgets.QHBoxLayout()
        law_row.addWidget(self.combo_law, 1)
        law_row.addWidget(QtWidgets.QLabel("up to Z (pm):"))
        law_row.addWidget(self.field_law_upto)
        form.addRow("Fit the force:", law_row)
        form.addRow(self.label_law)
        form.addRow(self.btn_create)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidget(settings)
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(430)

        # ---- the pictures
        self.plot_df = pg.PlotWidget(background="w")
        self.plot_force = pg.PlotWidget(background="w")
        for plot in (self.plot_df, self.plot_force):
            style_plot(plot)
            add_grid_button(plot)
            # Create window in the graph's corner, beside its grid lines button, shown while the mouse is over it
            # (user's wish): its curves as plotted
            add_create_window_button(plot, lambda plot=plot: self.create_graph_window(plot))
            plot.addLegend(offset=(-10, 10))
            plot.setLabel("bottom", x_name, units="m")
        self.plot_df.setLabel("left", "Δf", units="Hz")
        self.curve_measured = self.plot_df.plot(pen=pg.mkPen((150, 150, 150), width=1), name="measured")
        self.curve_used = self.plot_df.plot(pen=pg.mkPen((30, 90, 200), width=1.6), name="deconvolved")
        self.curve_check = self.plot_df.plot(pen=pg.mkPen((210, 40, 40), width=1.4, style=QtCore.Qt.PenStyle.DashLine),
                                             name="Δf of the force")
        self.curve_background = self.plot_df.plot(pen=pg.mkPen((150, 60, 170), width=1.4,
                                                               style=QtCore.Qt.PenStyle.DotLine), name="long-range Δf")
        self.combo_shown = QtWidgets.QComboBox()
        for key, (name, _unit) in SHOWN.items():
            self.combo_shown.addItem(name, key)
        self.combo_shown.setToolTip("What the lower graph shows")
        self.curve_force = self.plot_force.plot(pen=pg.mkPen((20, 120, 60), width=2), name="recovered")
        self.curve_law = self.plot_force.plot(pen=pg.mkPen((230, 120, 0), width=1.6, style=QtCore.Qt.PenStyle.DashLine),
                                              name="force law fitted")
        self.marks_inflection = pg.ScatterPlotItem(size=11, symbol="o", pen=pg.mkPen((200, 0, 0), width=1.5),
                                                   brush=pg.mkBrush(255, 255, 255, 0), name="inflection points")
        self.marks_inflection.setToolTip("The inflection points of the force that matter (the inflection point test)")
        self.plot_force.addItem(self.marks_inflection)
        self.plot_force.addItem(pg.InfiniteLine(angle=0, pen=pg.mkPen((120, 120, 120), style=QtCore.Qt.PenStyle.DotLine)))
        shown_row = QtWidgets.QHBoxLayout()
        shown_row.addWidget(QtWidgets.QLabel("Show:"))
        shown_row.addWidget(self.combo_shown)
        shown_row.addStretch(1)
        pictures = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(pictures)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(self.plot_df, 1)
        column.addLayout(shown_row)
        column.addWidget(self.plot_force, 1)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(scroll)
        layout.addWidget(pictures, 1)

        self._timer = QtCore.QTimer(self, singleShot=True, interval=150)
        self._timer.timeout.connect(self.update_result)
        for signal in (self.combo_curve.currentIndexChanged, self.combo_method.currentIndexChanged,
                       self.combo_amplitude.currentIndexChanged, self.combo_reference.currentIndexChanged,
                       self.combo_far.currentIndexChanged, self.combo_offset.currentIndexChanged,
                       self.combo_tail.currentIndexChanged, self.spin_smooth.valueChanged, self.field_f0.edited,
                       self.field_k.edited, self.field_amplitude.edited, self.field_offset.edited,
                       self.combo_offsite.currentIndexChanged, self.spin_power.valueChanged,
                       self.combo_law.currentIndexChanged, self.field_law_upto.edited):
            signal.connect(lambda *_args: self._timer.start())
        self.combo_method.currentIndexChanged.connect(self._show_method)
        self.combo_offset.currentIndexChanged.connect(self._offset_changed)
        self.combo_shown.currentIndexChanged.connect(self._show_force)
        self.btn_create.clicked.connect(lambda: self.create_window())
        self._show_method()
        self._fill_offsite()
        self._offset_changed()
        self.update_result()
        self.resize(1300, 820)

    @staticmethod
    def _combo(items: dict[str, str], current: str, tooltip: str) -> QtWidgets.QComboBox:
        combo = QtWidgets.QComboBox()
        for key, text in items.items():
            combo.addItem(text, key)
        combo.setCurrentIndex(max(0, combo.findData(current)))
        combo.setToolTip(tooltip)
        return combo

    # ------------------------------------------------------------------ settings
    def settings(self) -> fd.DeconvolutionSettings:
        amplitude = self.field_amplitude.value()
        if self.combo_amplitude.currentIndex() == 1:
            amplitude /= 2
        return fd.DeconvolutionSettings(method=self.combo_method.currentData(), f0=self.field_f0.value(),
                                        k=self.field_k.value(), amplitude=amplitude,
                                        far=self.combo_far.currentData(), reference=self.combo_reference.currentData(),
                                        offset=self.combo_offset.currentData(), offset_value=self.field_offset.value()
                                        if math.isfinite(self.field_offset.value()) else 0.0,
                                        tail=self.combo_tail.currentData(), smooth=self.spin_smooth.value(),
                                        offsite=self.offsite_curve(), power_part=self.spin_power.value() / 100)

    def curve(self) -> tuple[str, np.ndarray, np.ndarray, str]:
        return self.curves[max(0, self.combo_curve.currentIndex())]

    def _show_method(self, *_args) -> None:
        key = self.combo_method.currentData()
        _name, formula, reference = fd.METHODS[key]
        self.label_formula.setText(formula)
        self.formula_view.set_latex(fd.LATEX[key], formula)
        self.label_reference.setText(reference)

    def _offset_changed(self, *_args) -> None:
        key = self.combo_offset.currentData()
        self.field_offset.setEnabled(key == "value")
        self._form.setRowVisible(self.combo_offsite, key == "curve")
        self._form.setRowVisible(self.spin_power, key == "power")
        if key == "curve":
            self._fill_offsite()

    # ------------------------------------------------------------------ the off-site curve
    def offsite_choices(self) -> list[tuple[str, np.ndarray, np.ndarray]]:
        """(label, Z, Δf) of the curves that can be the off-site one: this window's other curves, then the Δf(Z)
        curves of the other windows of curves against a length."""
        name = self.curve()[0]
        choices = [(f"this window: {other}", x, y) for other, x, y, _unit in self.curves if other != name]
        for window in (self.others() if self.others is not None else []):
            if window is self.window:
                continue
            try:
                if window.x_quantity(window.plot)[1] != "m":
                    continue
                curves = window.plotted_curves(window.plot)
            except RuntimeError:  # (closed)
                continue
            shifts = fd.frequency_shift_curves(curves) or list(range(len(curves)))
            choices += [(f"{window.dataset.name}: {curves[k][0]}", curves[k][1], curves[k][2]) for k in shifts]
        return choices

    def _fill_offsite(self) -> None:
        """The off-site curves offered again (windows opened or closed), the one chosen kept."""
        current = self.combo_offsite.currentText()
        self._offsite = self.offsite_choices()
        self.combo_offsite.blockSignals(True)
        self.combo_offsite.clear()
        for label, _x, _y in self._offsite:
            self.combo_offsite.addItem(label)
        if not self._offsite:
            self.combo_offsite.addItem("(none: open the off-site Δf(Z) curve in a window)")
        index = self.combo_offsite.findText(current)
        self.combo_offsite.setCurrentIndex(max(0, index))
        self.combo_offsite.blockSignals(False)

    def offsite_curve(self) -> tuple[np.ndarray, np.ndarray] | None:
        """(Z, Δf) of the off-site curve chosen, None without one."""
        offsite = getattr(self, "_offsite", [])
        index = self.combo_offsite.currentIndex()
        return (offsite[index][1], offsite[index][2]) if 0 <= index < len(offsite) else None

    def changeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        """Activated again: the off-site curves offered again (a window may have been opened meanwhile)."""
        if event.type() == QtCore.QEvent.Type.ActivationChange and self.isActiveWindow() \
                and self.combo_offset.currentData() == "curve":
            before = self.combo_offsite.count()
            self._fill_offsite()
            if self.combo_offsite.count() != before:
                self._timer.start()
        super().changeEvent(event)

    # ------------------------------------------------------------------ the result
    def update_result(self) -> fd.ForceResult | None:
        """The force again (the settings or the curve changed), and its pictures."""
        name, x, y, _unit = self.curve()
        self.curve_measured.setData(x, y, connect="finite")
        try:
            self.result = fd.deconvolve(x, y, self.settings())
        except ValueError as exc:
            self.result, self.test, self.law = None, None, None
            for item in (self.curve_used, self.curve_check, self.curve_force, self.curve_background, self.curve_law,
                         self.marks_inflection):
                item.setData([], [])
            self.label_result.setText(f"<span style='color:#b00000'>{html.escape(str(exc))}</span>")
            self.label_test.clear()
            self.label_law.clear()
            self.btn_create.setEnabled(False)
            return None
        r = self.result
        self.curve_used.setData(r.z, r.df)
        self.curve_check.setData(r.z, r.df_check)
        self.curve_background.setData(*((r.z, r.background) if r.background is not None else ([], [])))
        self._test_and_fit()
        self._show_force()
        self.btn_create.setEnabled(True)
        i = int(np.nanargmin(r.force))
        method = self.combo_method.currentData()
        settings = self.settings()
        longer = 2 * settings.amplitude > float(np.ptp(r.z))
        if method == "matrix":
            check = "the Δf of the force equals the curve by construction (the matrix method inverts it exactly)"
        else:
            check = (f"the Δf of the force differs from the curve by {r.misfit:.2%} of its range"
                     + (" — the method may not suit this amplitude: try another" if r.misfit > 0.03 and not longer
                        else ""))
        if longer:
            check += (f" (the oscillation, 2a = {format_quantity(2 * settings.amplitude, 'm', 3)}, is longer than the "
                      "curve: the force beyond it is taken as 0, the check is only indicative)")
        notes = "; ".join(r.notes)
        self.label_result.setText(
            f"Strongest attraction {format_quantity(float(r.force[i]), 'N', 4)} at Z = "
            f"{format_quantity(float(r.z[i]), 'm', 4)}; energy minimum "
            f"{format_quantity(float(np.nanmin(r.energy)) / fd.ELECTRON_VOLT, 'eV', 4)}.<br>Check: {html.escape(check)}."
            + (f"<br><span style='color:#555'>{html.escape(notes)}</span>" if notes else ""))
        return r

    def _test_and_fit(self) -> None:
        """The inflection point test of the force recovered, and the force law fitted (when asked for)."""
        r, settings = self.result, self.settings()
        self.test = fd.inflection_test(r, settings.amplitude)
        colour = "#1f7a1f" if self.test.valid else "#b00000"
        self.label_test.setText(f"<span style='color:{colour}'>{html.escape(self.test.text)}.</span>")
        self.law = None
        law = self.combo_law.currentData()
        if law == "none":
            self.label_law.clear()
            return
        upto = self.field_law_upto.value()
        try:
            self.law = fd.fit_force_law(r, law, upto if math.isfinite(upto) else None)
        except ValueError as exc:
            self.label_law.setText(f"<span style='color:#b00000'>{html.escape(str(exc))}</span>")
            return
        parts = []
        for name, value, unit in self.law.rows:
            parts.append(f"{name} {format_quantity(value, unit, 4) if unit else f'{value:.4f}'}")
        self.label_law.setText(f"{fd.FORCE_LAWS[law][0]}: " + html.escape("; ".join(parts)))

    def _show_force(self, *_args) -> None:
        r = self.result
        key = self.combo_shown.currentData()
        name, unit = SHOWN[key]
        self.plot_force.setLabel("left", name, units=unit)
        if r is None:
            self.curve_force.setData([], [])
            self.curve_law.setData([], [])
            self.marks_inflection.setData([], [])
            return
        values = {"force": r.force, "energy": r.energy / fd.ELECTRON_VOLT, "gradient": r.gradient}[key]
        self.curve_force.setData(r.z, values)
        law = {"force": self.law.force, "energy": self.law.energy / fd.ELECTRON_VOLT}.get(key) \
            if self.law is not None else None
        self.curve_law.setData(*((r.z, law) if law is not None else ([], [])))
        marks = [p.z_curve for p in (self.test.points if self.test is not None else []) if p.significant]
        self.marks_inflection.setData(marks, list(np.interp(marks, r.z, values)) if marks else [])

    # ------------------------------------------------------------------ new windows
    def info(self) -> dict:
        """The curve, the method and the settings (with a result: its processing and check) — of the windows made."""
        name, _x, _y, _unit = self.curve()
        settings = self.settings()
        info = {"Frequency shift deconvolution of": f"{self.window.dataset.name}: {name}",
                "Method": fd.METHODS[settings.method][0],
                "Formula": fd.METHODS[settings.method][1].replace("\n", "; "),
                "Reference": fd.METHODS[settings.method][2],
                "f0": (settings.f0, "Hz"), "k": (settings.k, "N/m"), "Amplitude (zero-to-peak)": (settings.amplitude,
                                                                                                    "m"),
                "Z": fd.REFERENCES[settings.reference], "Far from the surface": fd.FAR_ENDS[settings.far],
                "Beyond the curve": fd.TAILS[settings.tail]}
        if settings.offset == "curve":
            info["Off-site curve"] = self.combo_offsite.currentText()
        r = self.result
        if r is not None:
            info["Processing"] = "; ".join(r.notes) or "none"
            info["Δf of the force against the curve"] = f"{r.misfit:.3%} of its range (rms)"
        if self.test is not None:
            info["Inflection point test"] = self.test.text
        if self.law is not None:
            info[f"{fd.FORCE_LAWS[self.law.law][0]} fit"] = "; ".join(
                f"{name} {format_quantity(value, unit, 5) if unit else f'{value:.5f}'}" for name, value, unit in
                self.law.rows)
        return info

    def create_graph_window(self, plot: pg.PlotWidget) -> SpectrumData | None:
        """*Create window* in a graph's corner: its curves as plotted — Δf (measured, deconvolved, of the force), or
        the force, energy or force gradient shown below — in a window of curves (:func:`.open_graph_curves`)."""
        source = self.window.dataset
        what = "Δf" if plot is self.plot_df else SHOWN[self.combo_shown.currentData()][0]
        method = fd.METHODS[self.combo_method.currentData()][0].split(" (")[0]
        return open_graph_curves(self, plot, f"{source.name} ({what} against Z, {method})", self.open_dataset.emit,
                                 source_path=source.source_path, info=self.info())

    def create_window(self) -> SpectrumData | None:
        """Create window: the force (shown), the energy, the force gradient, Δf deconvolved and Δf of the force,
        against Z, in a new window of curves."""
        r = self.result
        if r is None:
            return None
        name, _x, _y, _unit = self.curve()
        settings = self.settings()
        method = fd.METHODS[settings.method][0]
        source = self.window.dataset
        channels = [Channel(name="Force", unit="N", data=r.force.copy(), meta={"Signal": "Force"}),
                    Channel(name="Energy", unit="eV", data=r.energy / fd.ELECTRON_VOLT, meta={"Signal": "Energy"}),
                    Channel(name="Force gradient k_ts", unit="N/m", data=r.gradient.copy(),
                            meta={"Signal": "Force gradient"}),
                    Channel(name="Δf deconvolved", unit="Hz", data=r.df.copy(), meta={"Signal": "Δf"}),
                    Channel(name="Δf of the force", unit="Hz", data=r.df_check.copy(), meta={"Signal": "Δf"})]
        if r.background is not None:
            channels.append(Channel(name="Long-range Δf (subtracted)", unit="Hz", data=r.background.copy(),
                                    meta={"Signal": "Δf"}))
        if self.law is not None:
            law = fd.FORCE_LAWS[self.law.law][0]
            channels += [Channel(name=f"{law} force (fitted)", unit="N", data=self.law.force.copy(),
                                 meta={"Signal": "Force"}),
                         Channel(name=f"{law} potential (fitted)", unit="eV",
                                 data=self.law.energy / fd.ELECTRON_VOLT, meta={"Signal": "Energy"})]
        info = self.info()
        z_name = "Z (closest approach)" if settings.reference == "centre" else self.x_name
        dataset = SpectrumData(name=f"{source.name} (force, {method.split(' (')[0]})", source_path=source.source_path,
                               source_format="Frequency shift deconvolution", channels=channels,
                               x=Axis(name=z_name, unit="m", values=r.z.copy()), info=info,
                               position=getattr(source, "position", None))
        shown = [True] + [False] * (len(channels) - 1)
        if self.law is not None:
            shown[-2] = True  # (the force law fitted, with the force)
        self.open_dataset.emit(dataset, {"shown": shown})
        self.status.emit(f"Frequency shift deconvolution: the force of {name} ({method}) in “{dataset.name}”")
        return dataset

    # ------------------------------------------------------------------ closing
    def closeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        if self.store is not None:
            for key, value in (("method", self.combo_method.currentData()), ("f0", self.field_f0.value()),
                               ("k", self.field_k.value()), ("amplitude", self.field_amplitude.value()),
                               ("peak_to_peak", self.combo_amplitude.currentIndex()),
                               ("reference", self.combo_reference.currentData()), ("far", self.combo_far.currentData()),
                               ("offset", self.combo_offset.currentData()),
                               ("offset_value", self.field_offset.value() if math.isfinite(self.field_offset.value())
                                else 0.0), ("tail", self.combo_tail.currentData()),
                               ("smooth", self.spin_smooth.value()), ("power_part", self.spin_power.value())):
                if value is not None and (not isinstance(value, float) or math.isfinite(value)):
                    self.store.setValue(f"force/{key}", value)
        super().closeEvent(event)
