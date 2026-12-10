# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Gate dependent STS window (Advanced process ▸ Gate dependent STS analysis): the signal against bias and gate
voltage, e.g. dI/dV(V, Vg), with its cuts.

A :class:`GateWindow` is a line spectroscopy window (:class:`~.line_window.LineWindow`) whose place along the line
is the gate voltage: the channel, the sweep direction (forward / backward / average), the normalisation (also
log₁₀|value|), the cuts (averaging, cursors, arrow keys), the waterfall, every image tool of the map (palette,
colour bar, Equalize, Smooth, Flatten, Derivative / Derivative advanced — in the units of the axis taken along, e.g.
d(dI/dV)/d(Bias) in S/V —, Nonlinear filters, 2D FFT, Zoom, Redimension, Recalibrate, Rotate, Mirror, Find Maximum
and Minimum — at the gate voltage of the spectrum found —, Data readout and Measure data — the gate voltage of the
spectrum, the slope ΔBias/ΔGate (a lever arm) —...) and the curve tools of the cuts (Measure, Smooth,
Derivative...) work as in line windows.  Several gate windows can be open at once.  Its own:

* the bias along X and the gate along Y at first, titled "Bias voltage" and "Gate voltage", and **X/Y axis swap** in
  the same window; the map fills its room; gate voltages that are not evenly spaced are drawn where they are (each
  row from halfway to the gate before to halfway to the next);
* **Line cuts**: off, at a fixed gate (the signal against bias), at a fixed bias (against gate) or both, in two
  graphs of one height; their Y axis fits the curve shown each time it is drawn again (a cursor dragged), unless
  Graph settings fix it; **Multiple** (at fixed gate, at fixed bias, both): several cuts in each graph, each in its
  colour with a legend (two at first) — a right click on the map adds one there (one per gate voltage / bias point
  at most), a cut is dragged with either mouse button and a right click removes it; both graphs stay in every mode
  (the same layout: the graph of a kind not chosen empty); *Create window* in each graph's corner, beside its grid
  lines button: a curve window of its curves as plotted;
* **Create window** in the map's corner, beside its "A" button, and on the waterfall (the line window's): the gate map
  as shown in an image window of its own (its processing, colours, contrast and zoom; filling its window, as here);
* **Recalibrate gate voltage**: a formula of the gate voltage, or the carrier density of a model of the gated stack
  (Graphene / hBN / SiO₂ / Si⁺⁺, or dielectric layers of its own; the neutrality voltage, the quantum capacitance of
  monolayer or bilayer graphene), for the gate axis itself or for a second gate axis on the opposite side (the gate
  axis kept, its numbers hidden if wanted); the signal in siemens: the Lock-in calibration (S) tick box.

*X/Y axis swap* and *Recalibrate gate voltage...* are on the second row of controls, after the line cuts'.  The rows
of controls wrap onto more lines when the window is narrower than them (the line window's), so the window can be made
as narrow as wanted; with the line cuts off, their controls (averaging, Show cursors) are hidden.
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np
from PySide6 import QtCore, QtWidgets

from ..core.data import Axis, GridData
from ..core.units import BASE_UNITS, format_quantity, parse_unit, prefixed_unit
from ..processing import DERIVATIVE_ADVANCED
from ..processing.gate import (DENSITY_LABEL, DENSITY_UNIT, DIELECTRICS, FORMULA_HELP, GATE_MODELS, GATED_SAMPLES,
                               DielectricLayer, GateStack, compile_formula, is_identity, monotonic)
from .line_window import CONVENTIONAL_Y, DERIVED_STATE, ExtraCut, LineWindow, cut_colour  # noqa: F401 (here too)
from .scale_bar import new_scale_bar

MAX_GRID_ROWS = 2000  # uneven gate voltages: rows of the map at most (each gate a band of rows)
# Line cuts (the line window's, "pos": at a gate voltage, "sweep": at a bias point), named for gate maps
CUT_MODES = {"off": "Off", "pos": "At fixed gate", "sweep": "At fixed bias", "both": "Both",
             "multi_pos": "Multiple at fixed gate", "multi_sweep": "Multiple at fixed bias",
             "multi_both": "Multiple (both)"}
# (the names of the cuts' kinds and modes in windows and sessions saved before the line windows had them)
OLD_KINDS = {"gate": "pos", "bias": "sweep"}
OLD_MODES = {"gate": "pos", "bias": "sweep", "multi_gate": "multi_pos", "multi_bias": "multi_sweep"}
GATE_STATE = ("second_axis", "cut_mode", "data_readout")
# The titles of the axes (the map's, the cuts') showing the bias and the gate voltage (user's wish)
AXIS_TITLES = {"Bias": "Bias voltage", "Gate": "Gate voltage"}


def swapped_step(step):
    """A processing step of the map for the map with its axes swapped: a derivative along X (Image tool bar ▸
    Derivative / Derivative advanced) taken along Y and back — along the same quantity; other steps as they are."""
    if step == "derivative":
        return dict(CONVENTIONAL_Y)
    if step == CONVENTIONAL_Y:
        return "derivative"
    if isinstance(step, dict) and step.get("step") == DERIVATIVE_ADVANCED:
        return {**step, "direction": "y" if step.get("direction", "x") == "x" else "x"}
    return step


def modern_cut_state(state: dict) -> dict:
    """A gate window's settings with the names of its cuts as they are now ("gate" / "bias": "pos" / "sweep")."""
    state = dict(state)
    if state.get("cut_mode") in OLD_MODES:
        state["cut_mode"] = OLD_MODES[state["cut_mode"]]
    for key in ("cut_smooth", "cut_derivative", "multiple_cuts"):
        if isinstance(state.get(key), dict):
            state[key] = {OLD_KINDS.get(kind, kind): value for kind, value in state[key].items()}
    return state


def _si(values: np.ndarray, unit: str) -> tuple[np.ndarray, str]:
    """Values typed in ``unit`` as SI values and their unit ("mV" -> V; a unit without prefix, e.g. "cm⁻²": as is)."""
    scale, base = parse_unit(unit)
    if base in BASE_UNITS and scale != 1.0:
        return np.asarray(values, dtype=float) * scale, base
    return np.asarray(values, dtype=float), unit.strip()


def nice_ticks(low: float, high: float, count: int = 5) -> np.ndarray:
    """About ``count`` round values from ``low`` to ``high`` (1, 2, 2.5 or 5 × a power of ten apart)."""
    low, high = sorted((float(low), float(high)))
    span = high - low
    if not (math.isfinite(span) and span > 0):
        return np.array([low]) if math.isfinite(low) else np.array([])
    raw = span / max(count, 1)
    power = 10.0 ** math.floor(math.log10(raw))
    step = next((m * power for m in (1.0, 2.0, 2.5, 5.0, 10.0) if m * power >= raw), 10.0 * power)
    first = math.ceil(low / step - 1e-9)
    ticks = np.arange(first, math.floor(high / step + 1e-9) + 1) * step
    return np.round(ticks, max(0, 3 - math.floor(math.log10(step))))  # (0.6, not 0.6000000000000001)


class GateWindow(LineWindow):
    """Signal against bias and gate voltage, with its cuts (see the module's description)."""

    # map, both cuts and the two control rows (user's layout; lower since the third row and the cuts' rows of tools
    # went: the whole window, read-out line included, fits a workspace of a laptop's height; as wide as the rows of
    # controls, each on one line — narrower, they wrap)
    preferred_size = (1170, 800)
    keep_aspect = True  # a smaller workspace: the same layout, smaller
    split_sizes = (708, 391)  # the map wider than the cuts (user's layout)
    default_swapped = True  # bias along X, gate along Y
    square_points = False  # the map fills its room (a few gates over many bias points)
    refit_cut_y = True  # the cuts' Y axis on the curves at each redraw (user's wish)
    CUT_MODE_NAMES = CUT_MODES
    CUT_MODES_TIP = ("Line cuts: the signal against bias at a fixed gate voltage, against gate at a fixed bias, or "
                     "both — in the graphs beside the map (both graphs in every mode: a cut not chosen leaves its graph "
                     "empty).\nDrag the cursors, click the map or use the arrow keys.  Off: the map takes the room of "
                     "the graphs.\nMultiple: several cuts in each graph, each in its colour (two at first) — "
                     "right-click the map to add one there (one per gate voltage or bias point at most), drag a cut "
                     "with the left or right mouse button, right-click a cut to remove it.")

    def __init__(self, dataset: GridData, parent=None, reverse: bool = False):
        n = dataset.shape[1]
        axis = dataset.line_axis if dataset.line_axis is not None and len(dataset.line_axis) == n else None
        self.raw_gate = np.asarray(axis.values, dtype=float) if axis is not None else np.arange(n, dtype=float)
        self.raw_quantity = (axis.name, axis.unit) if axis is not None else ("Gate", "V")
        self.gate_file = self.raw_gate.copy()  # the gate axis's value of each spectrum, in the file's order
        self.gate_order = np.arange(n)  # the spectra in the order of the gate axis
        self.gate_calibration = {"formula": "x", "label": "", "unit": ""}
        self.second_axis = {"formula": "x", "label": "", "unit": "", "shown": False, "hide_gate": False}
        self._layout_for = None
        self._second_applied: tuple | None = None
        self._restyling = False
        self._gate_ready = False  # (the line window's set-up calls the methods overridden here)
        super().__init__(dataset, parent, reverse)
        self.map.set_scale_bar(new_scale_bar(show=False))  # (a length along bias or gate: shown when asked for)
        self.profile.zero_marker_x = True  # (the cut at a fixed bias: against gate, whose 0 matters)
        self._build_gate_controls()
        self._gate_ready = True
        self.map.after_draw_style.append(self._draw_second_axis)
        self.map.plot.vb.sigRangeChanged.connect(lambda *_args: self._draw_second_axis())
        for index in range(self.cuts.count()):  # both graphs of one height (user's wish), also when resized
            self.cuts.setStretchFactor(index, 1)
        self.cuts.setSizes([1000, 1000])
        self.set_cut_mode(self.cut_mode)
        self._update_data()

    # ================================================================ controls
    def _build_gate_controls(self) -> None:
        """X/Y axis swap and Recalibrate gate voltage... on the second row, after the controls of the line cuts."""
        self.btn_swap = QtWidgets.QPushButton("X/Y axis swap")
        self.btn_swap.setToolTip("Bias along Y and gate along X, or back (the cuts and the processing follow; a "
                                 "derivative of the map stays along the same quantity)")
        self.btn_gate_cal = QtWidgets.QPushButton("Recalibrate gate voltage...")
        self.btn_gate_cal.setToolTip("The gate axis (or a second gate axis on the opposite side) as a formula of the "
                                     "gate voltage, or as the carrier density of the gated stack (graphene / hBN / "
                                     "SiO₂ / Si⁺⁺, or dielectric layers of your own)")
        for button in (self.btn_swap, self.btn_gate_cal):  # (the rows of the line window, wrapping: the second's end)
            self.controls.add_widget(button)
        self.btn_swap.clicked.connect(self.swap_axes)
        self.btn_gate_cal.clicked.connect(self.gate_calibration_dialog)

    def _arrange_cuts(self) -> None:
        """The cut at a fixed gate on top, at a fixed bias below (whichever axis the gate is along)."""
        self.cuts.insertWidget(0, self.spectrum)

    def axis_title(self, name: str) -> str:
        """"Bias voltage" and "Gate voltage" on the axes showing them (the map's, the cuts'); a gate axis recalibrated
        into another quantity: its own name."""
        return AXIS_TITLES.get(name, name)

    # ================================================================ the gate axis
    def _layout(self) -> None:
        """The rows of the map for the gate axis: one per gate voltage when they are evenly spaced, else an even
        grid (the smallest step) whose rows each show the gate voltage nearest to them."""
        if self._layout_for is self.r:
            return
        r = np.asarray(self.r, dtype=float)
        n = len(r)
        steps = np.diff(r)
        if n < 3 or np.allclose(steps, steps.mean(), rtol=0.01):
            grid, rows, pick = r, np.arange(n), np.arange(n)
        else:
            step = float(steps[steps > 0].min())
            count = int(np.clip(round((r[-1] - r[0]) / step) + 1, n, MAX_GRID_ROWS))
            grid = np.linspace(r[0], r[-1], count)
            rows = np.searchsorted((r[:-1] + r[1:]) / 2, grid)  # each row: the gate voltage nearest to it
            pick = np.clip(np.round((r - r[0]) / (grid[1] - grid[0])).astype(int), 0, count - 1)
        self._grid, self._rows, self._pick, self._layout_for = grid, rows, pick, self.r

    def uneven_gates(self) -> bool:
        self._layout()
        return len(self._grid) != len(self.r)

    def map_axes(self):
        """(values, name, unit) of the map's X and Y axes (uneven gate voltages: the even grid of the rows)."""
        self._layout()
        sweep = self.dataset.sweep
        position, values = (self._grid, self.r_name, self.r_unit), (self.v, sweep.name, sweep.unit)
        return (values, position) if self.swapped else (position, values)

    def _shown(self, data: np.ndarray) -> np.ndarray:
        self._layout()
        return super()._shown(data[self._rows])

    def _unshown(self, image: np.ndarray) -> np.ndarray:
        self._layout()
        return super()._unshown(image)[self._pick]

    def _indices(self, row: int, col: int) -> tuple[int, int]:
        self._layout()
        count = len(self._grid)
        grid, sweep = (count - 1 - row, col) if self.swapped else (col, len(self.v) - 1 - row)
        return int(self._rows[int(np.clip(grid, 0, count - 1))]), int(sweep)

    def _region_indices(self, region: list[int]) -> tuple[tuple[int, int], tuple[int, int]]:
        self._layout()
        row0, row1, col0, col1 = (int(v) for v in region)
        count = len(self._grid)
        if self.swapped:
            (g0, g1), points = (count - row1, count - row0), (col0, col1)
        else:
            (g0, g1), points = (col0, col1), (len(self.v) - row1, len(self.v) - row0)
        g0, g1 = max(g0, 0), min(max(g1, g0 + 1), count)
        return (int(self._rows[g0]), int(self._rows[g1 - 1]) + 1), points

    def _set_gate_axis(self) -> None:
        """The gate axis from the measured gate voltages and the gate recalibration; the cuts stay at the same
        gate voltage."""
        old_order, old_index = self.gate_order, self.i_pos
        cal = self.gate_calibration
        if is_identity(cal["formula"]):
            values, name, unit = self.raw_gate.copy(), *self.raw_quantity
        else:
            values, unit = _si(compile_formula(cal["formula"])(self.raw_gate), cal["unit"])
            values = values + 0.0  # (no "-0 V" from a formula turning the sign)
            name = cal["label"].strip() or self.raw_quantity[0]
        if len(values) > 1 and monotonic(values[np.argsort(self.raw_gate)]) == 0:
            raise ValueError("The formula must give each gate voltage its own value, rising or falling with it")
        self.gate_file = values
        self.gate_order = np.argsort(values, kind="stable")
        self.r, self.r_name, self.r_unit = values[self.gate_order], name, unit
        for line in (self.cursor_pos, self.profile_marker, *(extra.line for extra in self.extra_cuts["pos"])):
            line.setBounds((float(self.r[0]), float(self.r[-1])))
        measured = int(old_order[min(old_index, len(old_order) - 1)])  # the same spectrum selected again
        self.i_pos = int(np.flatnonzero(self.gate_order == measured)[0])
        for extra in self.extra_cuts["pos"]:  # (each cut at its spectrum too)
            measured = int(old_order[min(extra.index, len(old_order) - 1)])
            extra.index = int(np.flatnonzero(self.gate_order == measured)[0])

    def second_values(self, indices: np.ndarray | None = None):
        """The second gate axis's values of the spectra (in the order of the gate axis) or of those ``indices``, and
        its (name, unit); None without one."""
        second = self.second_axis
        if not second["shown"]:
            return None
        try:
            values, unit = _si(compile_formula(second["formula"])(self.raw_gate[self.gate_order]), second["unit"])
        except ValueError:
            return None
        values = values if indices is None else values[np.asarray(indices, dtype=int)]
        return values, (second["label"].strip() or self.raw_quantity[0], unit)

    def set_gate_calibration(self, formula: str, label: str = "", unit: str = "", model: dict | None = None) -> None:
        """Recalibrate gate voltage ▸ the gate axis: its values f(Vg) (``formula`` of x, the measured gate voltage in
        V), named ``label`` in ``unit``; ``model``: the carrier-density model the formula was made of
        (:class:`~yispm.processing.gate.GateStack` as a dict), shown again by the window.  ValueError (nothing
        changed) for a formula that does not keep the gate voltages apart.  Another quantity (name or unit): a title
        typed for the gate axis (Image drawn settings) gives way to its name."""
        previous, quantity = dict(self.gate_calibration), (self.r_name, self.r_unit)
        self.gate_calibration = {"formula": formula.strip() or "x", "label": label, "unit": unit,
                                 **({"model": dict(model)} if model else {})}
        try:
            self._set_gate_axis()
        except ValueError:
            self.gate_calibration = previous
            self._set_gate_axis()
            raise
        if (self.r_name, self.r_unit) != quantity:
            self._forget_gate_title()
        self._update_data()

    def _forget_gate_title(self) -> None:
        """The title typed for the gate axis in Image drawn settings (e.g. "Gate voltage") dropped: it was the name of
        the quantity before — the gate axis recalibrated (e.g. into a carrier density) shows its own name, not the
        old title with the new unit."""
        look = self.map.draw_style()
        axis = look.y if self.swapped else look.x  # (the gate along Y, or along X after X/Y axis swap)
        if axis.title is not None:
            axis.title = None
            self.map.set_draw_style(look)

    def set_second_axis(self, formula: str, label: str = "", unit: str = "", shown: bool = True,
                        hide_gate: bool = False, model: dict | None = None) -> None:
        """Recalibrate gate voltage ▸ a second gate axis: f(Vg) on the side opposite the gate axis (top or right),
        ``hide_gate``: the gate axis without its numbers, ``model``: the carrier-density model of the formula (as
        :meth:`set_gate_calibration`).  ValueError for a formula that does not keep the gate voltages apart."""
        if shown:
            sample = np.linspace(self.raw_gate.min(), self.raw_gate.max(), 257)
            if monotonic(compile_formula(formula)(sample)) == 0:
                raise ValueError("The formula must give each gate voltage its own value, rising or falling with it")
        self.second_axis = {"formula": formula.strip() or "x", "label": label, "unit": unit, "shown": bool(shown),
                            "hide_gate": bool(hide_gate and shown), **({"model": dict(model)} if model else {})}
        self._refresh_axes()
        self._update_cuts()  # (the title of the cut at a fixed gate: its value on the second axis)

    def swap_axes(self) -> None:
        """X/Y axis swap: bias along Y and gate along X, or back.  The processing of the map applies to the map as
        shown: a derivative of the map (Image tool bar) turns with it, along the same quantity; so do the titles typed
        for the axes in Image drawn settings ("Bias voltage" stays on the bias)."""
        self.history = [swapped_step(step) for step in self.history]
        look = self.map.draw_style()
        if look.x.title is not None or look.y.title is not None:
            look.x.title, look.y.title = look.y.title, look.x.title
            self.map.set_draw_style(look)
        self.set_swapped(not self.swapped)

    # (the map's derivatives in the units of the axis they are taken along, named by it: the line window's)

    # ============================================================== the signal
    def signal(self):
        """The signal as a (gates × sweep) array — rows in the order of the gate axis —, its name and unit: the line
        window's (channel, direction, lock-in calibration, curve processing, normalisation)."""
        data, label, unit = super().signal()
        return data[self.gate_order], label, unit

    def _signal_steps(self) -> list[str]:
        steps = super()._signal_steps()
        if not is_identity(self.gate_calibration["formula"]):
            steps.append(f"gate axis = {self._gate_text()}")
        return steps

    def _gate_text(self) -> str:
        """The gate axis's recalibration in words: its carrier-density model, else its formula."""
        model = self.gate_calibration.get("model")
        if model:
            try:
                return GateStack.from_dict(model).describe()
            except (TypeError, ValueError):
                pass
        return f"{self.gate_calibration['formula']} (x: {self.raw_quantity[0]} in {self.raw_quantity[1]})"

    def display_notes(self) -> list[str]:
        notes = [n for n in super().display_notes() if not n.startswith("axes swapped")]
        if not self.swapped:
            notes.append(f"gate along X ({self.dataset.sweep.name} along Y)")
        second = self.second_axis
        if second["shown"]:
            notes.append(f"second gate axis: {second['label'] or self.raw_quantity[0]} = {second['formula']}")
        return notes

    def title_details(self) -> str:
        return f"{len(self.r)} gate voltages × {len(self.v)} points"

    def _update_data(self) -> None:
        super()._update_data()
        if not self._gate_ready:  # (while the line window is made)
            return
        self.update_title()
        self._refresh_axes()

    # ================================================================== the cuts
    def set_cut_mode(self, mode: str) -> None:
        """Line cuts (:data:`CUT_MODES`), as the line window's ("gate", "bias", "multi_gate"... of windows saved
        earlier understood)."""
        super().set_cut_mode(OLD_MODES.get(mode, mode))


    def _cut_title(self, kind: str) -> str:
        """A single cut: at its gate voltage (with the second gate axis's value) or bias, its averaging (±n)."""
        if self._extras_in(kind):
            return super()._cut_title(kind)
        sweep = self.dataset.sweep
        if kind == "pos":
            averaged = self.spin_avg_pos.value()
            gate_text = f"{self.r_name} = {format_quantity(self.r[self.i_pos], self.r_unit, 4)}"
            second = self.second_values(np.array([self.i_pos]))
            if second is not None:
                gate_text += f" ({second[1][0]} = {format_quantity(float(second[0][0]), second[1][1], 4)})"
            return f"At {gate_text}" + (f" (mean of ±{averaged})" if averaged else "")
        averaged = self.spin_avg_sweep.value()
        return (f"At {sweep.name} = {format_quantity(self.v[self.i_sweep], sweep.unit, 4)}"
                + (f" (mean of ±{averaged} points)" if averaged else ""))

    def _cut_description(self, kind: str, count: int) -> str:
        where = CUT_MODES[kind].lower()
        return f"{count} cuts {where}" if count > 1 else f"cut {where}"

    # ================================================================ axes and marks
    def _gate_sides(self) -> tuple[str, str]:
        """(side of the gate axis, side of the second gate axis) on the map."""
        return ("left", "right") if self.swapped else ("bottom", "top")

    def _refresh_axes(self) -> None:
        """The second gate axis (and the gate axis's numbers) as chosen: the frame redrawn first when they change
        side or go."""
        if not self._gate_ready:
            return
        wanted = (self._gate_sides()[1], self.second_axis["hide_gate"]) if self.second_axis["shown"] else None
        if wanted != self._second_applied:
            previous, self._second_applied = self._second_applied, wanted
            if previous is not None:  # the side it was on: a plain frame line again (its ticks: as the settings say)
                axis = self.map.plot.getAxis(previous[0])
                axis.setTicks([[]])
                axis.setStyle(showValues=False, tickLength=0)
                axis.showLabel(False)
            self._restyling = True
            try:
                self.map.set_draw_style(self.map.draw_style())  # (the frame as the Image drawn settings want it)
            finally:
                self._restyling = False
        self._draw_second_axis()

    def _draw_second_axis(self) -> None:
        """The second gate axis's ticks at round values of f(Vg) over the gate range shown."""
        if not getattr(self, "_gate_ready", False) or not self.second_axis["shown"]:
            return
        gate_side, side = self._gate_sides()
        if self.map.log_axes()[1 if self.swapped else 0]:  # (a log10 gate axis: no second axis)
            return
        plot = self.map.plot
        axis, primary = plot.getAxis(side), plot.getAxis(gate_side)
        second = self.second_axis
        raw = np.linspace(self.raw_gate.min(), self.raw_gate.max(), 2001)
        try:
            positions = (compile_formula(self.gate_calibration["formula"])(raw) if not
                         is_identity(self.gate_calibration["formula"]) else raw)
            positions = _si(positions, self.gate_calibration["unit"])[0] if not is_identity(
                self.gate_calibration["formula"]) else positions
            values, unit = _si(compile_formula(second["formula"])(raw), second["unit"])
        except ValueError:
            return
        (x0, x1), (y0, y1) = plot.vb.viewRange()
        low, high = sorted((y0, y1) if self.swapped else (x0, x1))
        inside = (positions >= low) & (positions <= high)
        shown = values[inside] if inside.sum() > 1 else values
        factor, shown_unit = prefixed_unit(float(np.max(np.abs(shown))) if shown.size else 0.0, unit)
        ticks = nice_ticks(shown.min() / factor, shown.max() / factor) * factor if shown.size else np.array([])
        order = np.argsort(values)
        places = np.interp(ticks, values[order], positions[order])
        labels = [f"{t / factor:.6g}" for t in ticks]
        axis.setTicks([[(float(p), text) for p, text in zip(places, labels)], []])
        axis.setStyle(showValues=True, tickLength=5)
        axis.enableAutoSIPrefix(False)
        axis.autoSIPrefixScale = 1.0
        axis.labelUnitPrefix = ""
        name = second["label"].strip() or self.raw_quantity[0]
        axis.setLabel(f"{name} ({shown_unit})" if shown_unit else name)
        axis.showLabel(True)
        if second["hide_gate"]:
            primary.setStyle(showValues=False)
            primary.showLabel(False)
        axis.picture = None
        axis.update()

    def _on_hover(self, hit) -> None:
        """The read-out line: the data point under the mouse — its bias, gate (and second gate axis), indices and
        signal (Image tool bar ▸ Data readout: the cross on the map too, :meth:`map_sample`)."""
        if self.measurement is not None:  # the read-out line shows the measurement
            return
        if hit is None:
            self.readout.setText(" ")
            return
        _x, _y, row, col, value = hit
        i_gate, i_bias = self._indices(row, col)
        sweep = self.dataset.sweep
        gate_text = f"{self.r_name} = {format_quantity(self.r[i_gate], self.r_unit)}"
        second = self.second_values(np.array([i_gate]))
        if second is not None:
            gate_text += f"   {second[1][0]} = {format_quantity(float(second[0][0]), second[1][1])}"
        self.readout.setText(f"{sweep.name} = {format_quantity(self.v[i_bias], sweep.unit)}   {gate_text}   "
                             f"[{i_gate}, {i_bias}]   {self.label} = {format_quantity(value, self.unit)}")

    # ======================================================= Data readout, Measure data
    def map_sample(self, plot, row: int, col: int) -> dict | None:
        """As the line window's — the bias and the gate voltage of the spectrum (not the place of its row when the
        gate voltages are unevenly spaced) —, with the second gate axis's value."""
        sample = super().map_sample(plot, row, col)
        if sample is None or plot is not self.map:
            return sample
        second = self.second_values(np.array([sample["index"][0]]))
        if second is not None:
            values, (name, unit) = second
            sample["extra"] = [(name, unit, float(values[0]))]
        return sample

    def measure_slope(self) -> tuple[str, str]:
        """Measure data: the slope ΔBias/ΔGate (a lever arm), whichever axis each is along."""
        return ("x", "y") if self.swapped else ("y", "x")


    # ============================================================= recalibration
    def gate_calibration_dialog(self) -> bool:
        dialog = GateCalibrationDialog(self, self.window())
        try:
            return dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted
        finally:
            dialog.deleteLater()

    # ============================================================ window settings
    def view_state(self) -> dict:
        state = super().view_state()
        state.update(gate_calibration=dict(self.gate_calibration), second_axis=dict(self.second_axis))
        return state

    def apply_view_state(self, state: dict) -> None:
        state = modern_cut_state(state)  # (a window saved before the line windows had these cuts too)
        # (the state's own: a model of the calibration before not kept with a formula of the state; a window saved
        # with a dI/dV recalibration — no longer — shows the signal as measured: Lock-in calibration instead)
        self.gate_calibration = {"formula": "x", "label": "", "unit": "", **state.get("gate_calibration", {})}
        try:
            self._set_gate_axis()
        except ValueError:
            self.gate_calibration = {"formula": "x", "label": "", "unit": ""}
            self._set_gate_axis()
        self.second_axis = {"formula": "x", "label": "", "unit": "", "shown": False, "hide_gate": False,
                            **state.get("second_axis", {})}
        # A window saved with the window's own derivative along the gate (no longer): the map's derivative along the
        # gate instead (Image tool bar ▸ Derivative advanced, in the units of the gate); its gradient: no longer.
        # The cuts' own Smooth and Derivative and the axis origin lines are gone too (the curve tool bar's instead).
        if state.get("gate_derivative") == "gate":
            along = "y" if state.get("swapped", self.default_swapped) else "x"
            state = {**state, "map_processing": [*state.get("map_processing", []),
                                                 {**CONVENTIONAL_Y, "direction": along}]}
        super().apply_view_state(state)  # (the line cuts: their mode, the cuts of Multiple line cuts; Data readout)
        self._refresh_axes()
        self._update_cuts()

    def processed_dataset(self):
        """As the line window's, the spectra in the order of the gate axis and the gate axis's values (recalibrated)
        as the place of each spectrum."""
        dataset, state = super().processed_dataset()
        added = len(dataset.channels) > len(self.dataset.channels)  # (the signal shown, first: in the gate's order)
        order = self.gate_order
        channels = [c if (added and k == 0) or np.array_equal(order, np.arange(len(order)))
                    else dataclasses.replace(c, data=np.asarray(c.data)[:, order])
                    for k, c in enumerate(dataset.channels)]
        state.update(gate_calibration={"formula": "x", "label": "", "unit": ""})
        if not is_identity(self.gate_calibration["formula"]):  # (the second axis is a formula of the measured gate)
            state["second_axis"] = {**self.second_axis, "shown": False, "hide_gate": False}
        return dataclasses.replace(dataset, channels=channels,
                                   line_axis=Axis(name=self.r_name, unit=self.r_unit, values=np.array(self.r))), state

    def _derived(self, note: str) -> tuple[GridData, dict]:
        """A new window made of this one (Zoom, Redimension, Recalibrate, Rotate): the line window's, with the gate
        window's display (second axis, cuts, marks)."""
        line, state = super()._derived(note)
        full = self.view_state()
        for key in GATE_STATE:
            if key in full and key not in DERIVED_STATE:
                state[key] = full[key]
        if not is_identity(self.gate_calibration["formula"]):
            state["second_axis"] = {**self.second_axis, "shown": False, "hide_gate": False}
        return line, state


# ===================================================================== recalibration windows
class _FormulaDialog(QtWidgets.QDialog):
    """A formula of x with the name and unit of its values; Apply shows it at once (the window stays open), Reset
    goes back to the values measured."""

    def __init__(self, title: str, intro: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.edit_formula = QtWidgets.QLineEdit()
        self.edit_formula.setToolTip(FORMULA_HELP)
        self.edit_label, self.edit_unit = QtWidgets.QLineEdit(), QtWidgets.QLineEdit()
        self.edit_unit.setToolTip("The unit of the new values: with an SI prefix (mV, nS...) they are kept in SI; "
                                  "any other text (e.g. 10¹² cm⁻², a.u.) is written as typed")
        intro_label = QtWidgets.QLabel(intro)
        intro_label.setWordWrap(True)
        intro_label.setStyleSheet("color: #404040;")
        self.form = QtWidgets.QFormLayout()
        self.form.addRow(intro_label)
        self.form.addRow("Formula f(x) =", self.edit_formula)
        self.form.addRow("Axis label:", self.edit_label)
        self.form.addRow("Unit:", self.edit_unit)
        self.label_preview = QtWidgets.QLabel()
        self.label_preview.setWordWrap(True)
        self.label_preview.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.buttons = QtWidgets.QDialogButtonBox()
        self.btn_apply = self.buttons.addButton("Apply", QtWidgets.QDialogButtonBox.ButtonRole.ApplyRole)
        self.btn_reset = self.buttons.addButton("Reset", QtWidgets.QDialogButtonBox.ButtonRole.ResetRole)
        close = self.buttons.addButton(QtWidgets.QDialogButtonBox.StandardButton.Close)
        self.btn_apply.setDefault(True)
        self.btn_apply.clicked.connect(self.apply)
        self.btn_reset.clicked.connect(self.reset)
        close.clicked.connect(self.accept)
        self.edit_formula.textChanged.connect(self.preview)
        self.edit_formula.returnPressed.connect(self.apply)

    def finish_layout(self) -> None:
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(self.form)
        layout.addWidget(self.label_preview)
        layout.addWidget(self.buttons)
        self.resize(520, self.sizeHint().height())
        self.preview()

    def _show(self, text: str, error: bool = False) -> None:
        self.label_preview.setText(f"<span style='color:{'#b00000' if error else '#305080'}'>{text}</span>")

    def preview(self, *_args) -> None:
        """f(x) at the ends of the range (subclasses)."""

    def apply(self) -> bool:
        return True

    def reset(self) -> None:
        """Back to the values measured (subclasses)."""


def _number_spin(low: float, high: float, value: float, decimals: int, suffix: str = "",
                 tip: str = "") -> QtWidgets.QDoubleSpinBox:
    spin = QtWidgets.QDoubleSpinBox()
    spin.setRange(low, high)
    spin.setDecimals(decimals)
    spin.setValue(value)
    spin.setSuffix(suffix)
    spin.setKeyboardTracking(False)
    spin.setToolTip(tip)
    return spin


class GateCalibrationDialog(_FormulaDialog):
    """Recalibrate gate voltage: f(Vg) for the gate axis itself or for a second gate axis (top / right) — a formula
    typed, or the carrier density of a model of the gated stack (:class:`~yispm.processing.gate.GateStack`):
    Graphene / hBN / SiO₂ / Si⁺⁺ (the two thicknesses), or a dielectric stack of its own (layers from the sample
    down to the gate); its neutrality voltage and the sample's quantum capacitance.  A model writes its formula
    (shown, read only): Apply as for a formula."""

    MODEL_TIP = ("The carrier density n (10¹² cm⁻², electrons > 0) put in the sample by the back gate: the dielectrics "
                 "as parallel-plate capacitors in series, C = ε₀ / Σ tᵢ/εᵢ, n = C (Vg − V₀)/e — with the sample's "
                 "quantum capacitance in series (monolayer graphene: solved exactly; bilayer: its constant density of "
                 "states).  No trapped charge, fringing fields or top gate")

    def __init__(self, window: GateWindow, parent=None):
        name, unit = window.raw_quantity
        super().__init__("Recalibrate gate voltage",
                         f"x: the gate voltage measured, in {unit or 'its unit'} "
                         f"({format_quantity(window.raw_gate.min(), unit, 4)} … "
                         f"{format_quantity(window.raw_gate.max(), unit, 4)}).  Formula examples: (x - 0.8) * 7.2 (a "
                         "carrier density in 10¹² cm⁻²: capacitance and charge-neutrality voltage), x * 0.05 (a "
                         "potential in V through a lever arm), -x.  Values in SI units get their prefix by themselves "
                         "(mV, µV...).  Or a Model: the carrier density from the thicknesses of the gated stack.",
                         parent)
        self.window = window
        self._building = True
        self.combo_model = QtWidgets.QComboBox()
        for key, text in GATE_MODELS.items():
            self.combo_model.addItem(text, key)
        self.combo_model.setToolTip(self.MODEL_TIP)
        self.form.insertRow(1, "Model:", self.combo_model)
        self.model_box = self._model_box()
        self.form.insertRow(2, self.model_box)
        self.radio_axis = QtWidgets.QRadioButton("The gate axis (its values)")
        self.radio_second = QtWidgets.QRadioButton("A second gate axis (opposite side), the gate axis kept")
        self.check_hide = QtWidgets.QCheckBox("Hide the numbers of the gate axis (only the second axis numbered)")
        target = QtWidgets.QVBoxLayout()
        for widget in (self.radio_axis, self.radio_second, self.check_hide):
            target.addWidget(widget)
        self.form.addRow("Apply to:", target)
        second, calibration = window.second_axis, window.gate_calibration
        if second["shown"]:
            self.radio_second.setChecked(True)
            self._fill(second["formula"], second["label"], second["unit"], second.get("model"))
            self.check_hide.setChecked(second["hide_gate"])
        else:
            self.radio_axis.setChecked(True)
            self._fill(calibration["formula"], calibration["label"], calibration["unit"], calibration.get("model"))
        self.radio_second.toggled.connect(self._target_changed)
        self.combo_model.currentIndexChanged.connect(self._model_changed)
        self._building = False
        self.finish_layout()
        self._model_changed()
        self._target_changed()

    # -- the models ------------------------------------------------------------------
    def _model_box(self) -> QtWidgets.QWidget:
        """The model's settings: the stack (two thicknesses, or a table of layers), the neutrality voltage, the
        sample, and the capacitance found."""
        box = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        self.model_pages = QtWidgets.QStackedWidget()
        self.model_pages.addWidget(QtWidgets.QWidget())  # (Formula: none)
        # Graphene / hBN / SiO₂ / Si⁺⁺
        simple = QtWidgets.QGroupBox("Graphene / hBN / SiO₂ / Si⁺⁺ (doped silicon, the gate)")
        grid = QtWidgets.QGridLayout(simple)
        self.spin_hbn = _number_spin(0.0, 100000.0, 20.0, 2, " nm", "The hBN between the graphene and the SiO₂ "
                                                                    "(0: graphene on SiO₂)")
        self.spin_eps_hbn = _number_spin(0.01, 10000.0, DIELECTRICS["hBN"], 3, "",
                                         "The relative permittivity of hBN out of plane (about 3 to 4)")
        self.spin_sio2 = _number_spin(0.0, 100000.0, 285.0, 2, " nm", "The SiO₂ on the doped silicon")
        self.spin_eps_sio2 = _number_spin(0.01, 10000.0, DIELECTRICS["SiO₂"], 3, "",
                                          "The relative permittivity of SiO₂ (thermal oxide: 3.9)")
        for row, (text, spin, eps) in enumerate((("hBN thickness:", self.spin_hbn, self.spin_eps_hbn),
                                                 ("SiO₂ thickness:", self.spin_sio2, self.spin_eps_sio2))):
            grid.addWidget(QtWidgets.QLabel(text), row, 0)
            grid.addWidget(spin, row, 1)
            grid.addWidget(QtWidgets.QLabel("ε:"), row, 2)
            grid.addWidget(eps, row, 3)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        self.model_pages.addWidget(simple)
        # A dielectric stack of its own
        stack = QtWidgets.QGroupBox("Dielectric layers, from the sample down to the gate (Si⁺⁺, graphite...)")
        stack_layout = QtWidgets.QHBoxLayout(stack)
        self.table_layers = QtWidgets.QTableWidget(0, 3)
        self.table_layers.setHorizontalHeaderLabels(["Material", "Thickness", "ε"])
        self.table_layers.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.table_layers.verticalHeader().setVisible(False)
        self.table_layers.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table_layers.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self.table_layers.setMinimumHeight(130)
        self.table_layers.setToolTip("Each layer: its material (typical ε filled in: change it to your own), its "
                                     "thickness and ε; the layers in series")
        stack_layout.addWidget(self.table_layers, 1)
        buttons = QtWidgets.QVBoxLayout()
        self.btn_layer: dict[str, QtWidgets.QPushButton] = {}
        for key, text in (("add", "Add layer"), ("remove", "Remove"), ("up", "Up"), ("down", "Down")):
            button = QtWidgets.QPushButton(text)
            button.clicked.connect(lambda _checked=False, key=key: self.edit_layers(key))
            buttons.addWidget(button)
            self.btn_layer[key] = button
        buttons.addStretch(1)
        stack_layout.addLayout(buttons)
        self.model_pages.addWidget(stack)
        layout.addWidget(self.model_pages)
        # Both models: the neutrality voltage and the sample
        common = QtWidgets.QGridLayout()
        self.spin_neutrality = _number_spin(-100000.0, 100000.0, 0.0, 3, " V",
                                            "The gate voltage of charge neutrality (the Dirac point): n = 0 there")
        self.combo_sample = QtWidgets.QComboBox()
        for key, text in GATED_SAMPLES.items():
            self.combo_sample.addItem(text, key)
        self.combo_sample.setToolTip("What is gated: the quantum capacitance of its density of states, in series with "
                                     "the dielectrics (thin dielectrics: a smaller density than the geometric one)")
        self.spin_fermi = _number_spin(0.1, 10.0, 1.0, 3, " ×10⁶ m/s", "The Fermi velocity of monolayer graphene")
        self.spin_mass = _number_spin(0.001, 10.0, 0.033, 4, " mₑ", "The effective mass of bilayer graphene")
        common.addWidget(QtWidgets.QLabel("Neutrality at:"), 0, 0)
        common.addWidget(self.spin_neutrality, 0, 1)
        common.addWidget(QtWidgets.QLabel("Sample:"), 1, 0)
        common.addWidget(self.combo_sample, 1, 1, 1, 3)
        self.label_fermi, self.label_mass = QtWidgets.QLabel("v_F:"), QtWidgets.QLabel("m*:")
        common.addWidget(self.label_fermi, 0, 2)
        common.addWidget(self.spin_fermi, 0, 3)
        common.addWidget(self.label_mass, 0, 2)
        common.addWidget(self.spin_mass, 0, 3)
        common.setColumnStretch(1, 1)
        common.setColumnStretch(3, 1)
        layout.addLayout(common)
        self.label_capacitance = QtWidgets.QLabel()
        self.label_capacitance.setStyleSheet("color: #305080;")
        layout.addWidget(self.label_capacitance)
        self._set_layers(GateStack(kind="stack").layers)
        for spin in (self.spin_hbn, self.spin_eps_hbn, self.spin_sio2, self.spin_eps_sio2, self.spin_neutrality,
                     self.spin_fermi, self.spin_mass):
            spin.valueChanged.connect(self._model_edited)
        self.combo_sample.currentIndexChanged.connect(self._model_edited)
        return box

    def model(self) -> str:
        """The model chosen: "formula", "simple" or "stack" (:data:`GATE_MODELS`)."""
        return self.combo_model.currentData() or "formula"

    def stack(self) -> GateStack:
        """The gated stack shown (the two thicknesses, or the layers of the table), its neutrality and sample."""
        if self.model() == "simple":
            layers = [DielectricLayer("hBN", self.spin_hbn.value(), self.spin_eps_hbn.value()),
                      DielectricLayer("SiO₂", self.spin_sio2.value(), self.spin_eps_sio2.value())]
        else:
            layers = self._layers()
        return GateStack(layers=layers, neutrality=self.spin_neutrality.value(),
                         sample=self.combo_sample.currentData() or "monolayer",
                         fermi_velocity=self.spin_fermi.value() * 1e6, effective_mass=self.spin_mass.value(),
                         kind="stack" if self.model() == "stack" else "simple")

    def _load_stack(self, stack: GateStack) -> None:
        """A model saved with the window, shown again."""
        self.combo_model.setCurrentIndex(max(self.combo_model.findData("stack" if stack.kind == "stack" else
                                                                       "simple"), 0))
        layers = {layer.material: layer for layer in stack.layers}
        if stack.kind != "stack" and "hBN" in layers and "SiO₂" in layers:
            for spin, value in ((self.spin_hbn, layers["hBN"].thickness_nm),
                                (self.spin_eps_hbn, layers["hBN"].permittivity),
                                (self.spin_sio2, layers["SiO₂"].thickness_nm),
                                (self.spin_eps_sio2, layers["SiO₂"].permittivity)):
                spin.setValue(value)
        else:
            self.combo_model.setCurrentIndex(max(self.combo_model.findData("stack"), 0))
            self._set_layers(stack.layers)
        self.spin_neutrality.setValue(stack.neutrality)
        self.combo_sample.setCurrentIndex(max(self.combo_sample.findData(stack.sample), 0))
        self.spin_fermi.setValue(stack.fermi_velocity / 1e6)
        self.spin_mass.setValue(stack.effective_mass)

    def _model_changed(self, *_args) -> None:
        """Another model: its settings shown, the formula written by it (read only) — or typed (Formula).  From
        Graphene / hBN / SiO₂ / Si⁺⁺ to a stack of its own: its two layers in the table, to add others to."""
        model = self.model()
        if model == "stack" and getattr(self, "_shown_model", None) == "simple" and not self._building:
            self._set_layers([DielectricLayer("hBN", self.spin_hbn.value(), self.spin_eps_hbn.value()),
                              DielectricLayer("SiO₂", self.spin_sio2.value(), self.spin_eps_sio2.value())])
        self._shown_model = model
        self.model_box.setVisible(model != "formula")
        current = list(GATE_MODELS).index(model)
        for index in range(self.model_pages.count()):  # (as tall as the page shown, not as the tallest)
            policy = (QtWidgets.QSizePolicy.Policy.Preferred if index == current else
                      QtWidgets.QSizePolicy.Policy.Ignored)
            self.model_pages.widget(index).setSizePolicy(policy, policy)
        self.model_pages.setCurrentIndex(current)
        self.edit_formula.setReadOnly(model != "formula")
        if model != "formula" and not self._building:
            name, raw_unit = self.window.raw_quantity
            if self.edit_label.text() in ("", name):
                self.edit_label.setText(DENSITY_LABEL)
            if self.edit_unit.text() in ("", raw_unit):
                self.edit_unit.setText(DENSITY_UNIT)
        self._model_edited()
        self.adjustSize()

    def _model_edited(self, *_args) -> None:
        """A setting of the model changed: its formula written again, its capacitance shown."""
        sample = self.combo_sample.currentData()
        for widget in (self.label_fermi, self.spin_fermi):
            widget.setVisible(sample == "monolayer")
        for widget in (self.label_mass, self.spin_mass):
            widget.setVisible(sample == "bilayer")
        if self.model() == "formula" or self._building:
            return
        try:
            stack = self.stack()
            formula = stack.formula()
            capacitance = stack.capacitance()
        except ValueError as exc:
            self.label_capacitance.setText(f"<span style='color:#b00000'>{exc}</span>")
            return
        per_volt = stack.per_volt() * 100  # (in 10¹⁰ cm⁻² per V)
        self.label_capacitance.setText(
            f"C = {capacitance * 1e5:.4g} nF/cm² (the dielectrics), n = {per_volt:.4g}×10¹⁰ cm⁻² per V"
            + (" far from neutrality" if stack.sample == "monolayer" else ""))
        self.edit_formula.setText(formula)
        self.edit_formula.setCursorPosition(0)  # (its start in sight; all of it in its tip)
        self.edit_formula.setToolTip(f"{formula}\n\n{FORMULA_HELP}")

    # -- the layers of a stack of its own -----------------------------------------------
    def _layer_row(self, row: int, layer: DielectricLayer) -> None:
        material = QtWidgets.QComboBox()
        material.setEditable(True)
        material.addItems(list(DIELECTRICS))
        material.setCurrentText(layer.material)
        thickness = _number_spin(0.0, 100000.0, layer.thickness_nm, 2, " nm")
        permittivity = _number_spin(0.01, 10000.0, layer.permittivity, 3)
        material.currentTextChanged.connect(  # (a known material: its typical ε)
            lambda text, eps=permittivity: eps.setValue(DIELECTRICS[text]) if text in DIELECTRICS else None)
        material.currentTextChanged.connect(self._model_edited)
        for spin in (thickness, permittivity):
            spin.valueChanged.connect(self._model_edited)
        for column, widget in enumerate((material, thickness, permittivity)):
            self.table_layers.setCellWidget(row, column, widget)

    def _set_layers(self, layers: list[DielectricLayer]) -> None:
        """The table showing ``layers``: the widgets of its rows given their values (made for new rows only)."""
        while self.table_layers.rowCount() > len(layers):
            self.table_layers.removeRow(self.table_layers.rowCount() - 1)
        for row, layer in enumerate(layers):
            if row >= self.table_layers.rowCount():
                self.table_layers.insertRow(row)
                self._layer_row(row, layer)
            else:
                self._show_layer(row, layer)

    def _show_layer(self, row: int, layer: DielectricLayer) -> None:
        material, thickness, permittivity = (self.table_layers.cellWidget(row, column) for column in range(3))
        for widget in (material, thickness, permittivity):
            widget.blockSignals(True)
        material.setCurrentText(layer.material)
        thickness.setValue(layer.thickness_nm)
        permittivity.setValue(layer.permittivity)
        for widget in (material, thickness, permittivity):
            widget.blockSignals(False)

    def _layers(self) -> list[DielectricLayer]:
        layers = []
        for row in range(self.table_layers.rowCount()):
            material, thickness, permittivity = (self.table_layers.cellWidget(row, column) for column in range(3))
            layers.append(DielectricLayer(material.currentText().strip() or f"Layer {row + 1}", thickness.value(),
                                          permittivity.value()))
        return layers

    def edit_layers(self, key: str) -> None:
        """Add layer (under the one chosen), Remove, Up, Down: the stack's layers."""
        layers, row = self._layers(), self.table_layers.currentRow()
        if key == "add":
            row = row + 1 if row >= 0 else len(layers)
            self.table_layers.insertRow(row)
            self._layer_row(row, DielectricLayer("hBN", 10.0, DIELECTRICS["hBN"]))
        elif key == "remove" and 0 <= row < len(layers) and len(layers) > 1:
            self.table_layers.removeRow(row)
            row = min(row, len(layers) - 2)
        elif key in ("up", "down") and 0 <= row < len(layers):
            other = row - 1 if key == "up" else row + 1
            if not 0 <= other < len(layers):
                return
            self._show_layer(row, layers[other])
            self._show_layer(other, layers[row])
            row = other
        else:
            return
        self.table_layers.selectRow(row)
        self._model_edited()

    # -- the formula -----------------------------------------------------------------------
    def _fill(self, formula: str, label: str, unit: str, model: dict | None = None) -> None:
        name, raw_unit = self.window.raw_quantity
        if model:
            try:
                self._load_stack(GateStack.from_dict(model))
            except (TypeError, ValueError):
                self.combo_model.setCurrentIndex(0)
        else:
            self.combo_model.setCurrentIndex(0)
        self.edit_formula.setText(formula or "x")
        self.edit_label.setText(label or name)
        self.edit_unit.setText(unit or raw_unit)

    def _target_changed(self, *_args) -> None:
        self.check_hide.setEnabled(self.radio_second.isChecked())
        self.preview()

    def preview(self, *_args) -> None:
        try:
            formula = compile_formula(self.edit_formula.text())
            ends = (self.window.raw_gate.min(), self.window.raw_gate.max())
            values = formula(np.linspace(*ends, 257))
        except ValueError as exc:
            self._show(str(exc), error=True)
            return
        unit = self.window.raw_quantity[1]
        if monotonic(values) == 0:
            self._show("The values must rise (or fall) with the gate voltage, each its own value", error=True)
            return
        self._show(f"{format_quantity(ends[0], unit, 4)} → {values[0]:.6g} {self.edit_unit.text()}    "
                   f"{format_quantity(ends[1], unit, 4)} → {values[-1]:.6g} {self.edit_unit.text()}")

    def apply(self) -> bool:
        window = self.window
        formula, label, unit = self.edit_formula.text(), self.edit_label.text(), self.edit_unit.text()
        try:
            model = self.stack().to_dict() if self.model() != "formula" else None
            if model is not None:
                formula = GateStack.from_dict(model).formula()  # (the model's own, whatever the field shows)
            if self.radio_second.isChecked():
                window.set_second_axis(formula, label, unit, True, self.check_hide.isChecked(), model=model)
            else:
                window.set_gate_calibration(formula, "" if label == window.raw_quantity[0] else label,
                                            "" if is_identity(formula) else unit, model=model)
                window.set_second_axis(window.second_axis["formula"], window.second_axis["label"],
                                       window.second_axis["unit"], False)
        except ValueError as exc:
            self._show(str(exc), error=True)
            return False
        self._show("Applied")
        return True

    def reset(self) -> None:
        self.window.set_gate_calibration("x")
        self.window.set_second_axis("x", shown=False)
        self.radio_axis.setChecked(True)
        self.check_hide.setChecked(False)
        self._fill("x", "", "")
        self._show("The gate voltages as measured")

