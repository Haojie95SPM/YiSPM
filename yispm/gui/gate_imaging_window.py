# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Gate imaging windows (Advanced process ▸ Gate dependent imaging analysis): a stack of images against x, y and the
gate voltage (:mod:`~yispm.processing.gate_imaging`), or its Fourier transform against qx, qy and the gate.

A :class:`GateImagingWindow` is a QPI window (:class:`.qpi_window.QPIWindow`) whose maps are stacked against the gate
voltage instead of the energy: the map at the gate voltage chosen (the slider, or the red line), the signal against
the gate at the point clicked (the graph below the cut), the expanded mode (Image tool bar ▸ Expanded mode: the maps
at several gate voltages side by side — the topography, current... in real space, or their Fourier transforms in
q-space —, *Create window* under each), the 3D view of the maps stacked along the gate, the line cut — the signal
along a line against the gate —, Open cut, *Each map* and *Each gate voltage* normalised, Drift correction..., the
image tools of every map (Global plane, Flatten, Smooth, Derivative...), and **Fourier transform (each map)...**:
every map as shown transformed, the stack in q-space against the gate in a new gate imaging window.  Its own:

* the axes of the gate titled "Gate voltage" (the graph against the gate, the cut, the 3D view; as the gate STS
  window's), also in a stack made before they were (its sweep named "Gate");
* the channels of the maps — topography, current, dI/dV... in both scan directions —: *Channel* and *Scan* (forward,
  backward or their average);
* the bias voltage of the map shown beside its gate voltage (under each map of the expanded mode too), when the maps
  were measured at different biases;
* **Direction** of the line cut: free (drag the line), along X or Y, or along a direction of the atomic lattice — the
  atomic rows a₁, a₂ and the diagonals a₁ ± a₂ in real space, from q = 0 towards each Bragg peak and between two
  (Γ → Q₁, Q₂, Q₁ ± Q₂) in q-space —; **Find lattice** finds them in the map shown (a stack in q-space made here: the
  lattice found when it was transformed); in q-space the line is made long enough to reach the Bragg peak.  Dragging
  the line, or another angle, sets the direction back to *Free*;
* the normalisations by the current and by the bias (I/V...) are left out: the sweep is the gate, not the bias.
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np
from PySide6 import QtCore, QtWidgets

from ..core.data import GridData
from ..core.units import format_quantity
from ..processing.fourier2d import K_CONVENTIONS
from ..processing.gate_imaging import (GATE_NAME, GATE_STACK_FORMAT, OLD_GATE_NAME, bias_groups, bias_per_gate,
                                       lattice_directions, lattice_in_q, lattice_vectors, same_direction,
                                       transform_peaks)
from ..processing.qpi import Q_UNITS, QPISettings, pixel_step
from . import language
from .qpi_window import QPIWindow, normalisation_tips
from .portable import figure_pt  # (texts of figures as large on macOS as elsewhere)

# The normalisations of spectra that divide by the bias or need the current of the spectrum: not for maps against
# the gate (their sweep is the gate voltage)
BIAS_NORMALISATIONS = ("iv", "iv_broadened", "conductance")
REACH = 1.15         # q-space: the line made this many times as long as the vector of the direction chosen (± it)
SAME_ANGLE = 0.05    # degrees: the cut's angle is that of a direction of the list


class GateImagingWindow(QPIWindow):
    """A stack of maps against the gate voltage, in real space or in q-space, with a line cut (see the module's
    description)."""

    axis_word = "gate voltage"
    transform_title = "Fourier transform (each map)"
    expanded_marker = False  # the expanded mode: the maps without the cross of the point chosen (user's wish)

    def __init__(self, dataset: GridData, parent=None, reverse: bool = False):
        if dataset.sweep.name == OLD_GATE_NAME:  # (a stack made before: its axes titled "Gate voltage" too)
            dataset = dataclasses.replace(dataset, sweep=dataclasses.replace(dataset.sweep, name=GATE_NAME))
        self._directions_ready = False  # (the QPI window's set-up draws the cut before the Direction box exists)
        self._choosing = False  # a direction of the list being set: the box keeps it
        self._vectors: list[np.ndarray] = []  # the lattice found (reciprocal vectors, in the map's units)
        self._directions: list[tuple[str, float, float]] = []  # (name, angle, length) of its directions
        super().__init__(dataset, parent, reverse)
        self._relabel()
        self._restrict_normalisations()
        self._build_directions()
        self._directions_ready = True
        stored = ((dataset.metadata or {}).get(GATE_STACK_FORMAT) or {}).get("Lattice (q)")
        if self.q_space and isinstance(stored, list) and stored:
            try:
                self.set_lattice([np.array([float(v[0]), float(v[1])]) for v in stored])
            except (TypeError, ValueError, IndexError):
                pass

    # ================================================================ set-up
    def _relabel(self) -> None:
        """The texts of the QPI window for maps against the gate."""
        for label in self.view.findChildren(QtWidgets.QLabel):
            # (the grid window's sweep direction: here, the scan direction of the maps — its English text, whatever
            # the language shown: File ▸ Settings ▸ Language)
            if language.source_text(label) == "Sweep:":
                label.setText("Scan:")
        self.combo_direction.setToolTip("Scan direction of the maps: forward, backward, or the average of both")
        self.slider.setToolTip("Gate voltage of the map, from the lowest (left) to the highest (right)")
        normalisation_tips(self.combo_maps, "Each map (gate voltage) of the stack normalised over all its pixels, so "
                                            "that the maps of different gate voltages compare — the signal against the "
                                            "gate, the cut, the 3D view and the Fourier transform take them so:")
        self.check_3d.setToolTip("The maps at several gate voltages stacked in 3D, with the line cut and the signal "
                                 "along it against the gate (on the left of the window)")
        self.panel3d.spin_slices.setToolTip("Maps drawn, spread evenly over the gate voltages (the map shown is added, "
                                            "outlined in red)")
        self.panel3d.spin_height.setToolTip("Length of the gate axis, in sizes of the maps")
        self.btn_open_cut.setToolTip("The cut as shown — the signal along the line against the gate — in a window of its "
                                     "own: its cuts at a fixed place (against the gate) and at a fixed gate voltage "
                                     "(along the line), the waterfall, the curve and image tools of line windows")
        self.energy_line.setToolTip("The gate voltage of the map: drag it")
        self.place_line.setToolTip("A place on the cut: drag it, the graph below shows its signal against the gate")
        self.btn_drift.setToolTip("The maps aligned on one another and their distortions corrected (Lawler–Fujita, from "
                                  "the atomic lattice of a reference: e.g. the topography), in a new window — maps "
                                  "measured hours apart drift")

    def _restrict_normalisations(self) -> None:
        """The normalisations by the bias or the current greyed out (the sweep is the gate)."""
        combo = self.combo_norm
        for k in range(combo.count()):
            if combo.itemData(k) in BIAS_NORMALISATIONS:
                combo.model().item(k).setEnabled(False)
                combo.setItemData(k, "Not for maps against the gate: it divides by the bias of each spectrum",
                                  QtCore.Qt.ItemDataRole.ToolTipRole)
        combo.setToolTip("Normalisation of the signal of each point against the gate (point at an item for details)")

    def _build_directions(self) -> None:
        self.combo_cut_direction = QtWidgets.QComboBox()
        self.combo_cut_direction.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.combo_cut_direction.setToolTip(
            "Direction of the line cut: free (drag the line), along an axis, or along a direction of the atomic lattice "
            "(Find lattice) — " + ("from q = 0 towards a Bragg peak or between two, the line long enough to reach it"
                                   if self.q_space else "along the rows of atoms or their diagonals, the line turned "
                                                        "about its middle"))
        self.btn_lattice = QtWidgets.QPushButton("Find lattice")
        self.btn_lattice.setToolTip(
            "The atomic lattice of the map shown, from the Bragg peaks of its Fourier transform: "
            + ("its Bragg peaks" if self.q_space else "the directions of its rows of atoms") + " offered in Direction")
        row = self.cut_controls.layout()  # (with the cut's controls: hidden with the line cut)
        index = row.indexOf(self.spin_angle) + 1
        row.insertSpacing(index, 6)
        row.insertWidget(index + 1, QtWidgets.QLabel("Direction:"))
        row.insertWidget(index + 2, self.combo_cut_direction)
        row.insertWidget(index + 3, self.btn_lattice)
        self._fill_directions()
        self.combo_cut_direction.activated.connect(self._on_direction_chosen)
        self.btn_lattice.clicked.connect(self.find_lattice)

    # ================================================================ the bias of the maps
    def map_bias(self, index: int | None = None) -> float | None:
        """The bias (V) of the map at gate index ``index`` (default: the one shown), None when not known."""
        biases = bias_per_gate(self.dataset)
        index = self.slider.value() if index is None else int(index)
        if not biases or not 0 <= index < len(self.order):
            return None
        return biases[int(self.order[index])]

    def biases_differ(self) -> bool:
        """The maps were measured at different biases (allowed when the stack was made)."""
        return len(bias_groups(bias_per_gate(self.dataset))) > 1

    def sweep_value_text(self, index: int) -> str:
        """The gate voltage of the map at gate index ``index`` — beside the slider, under each map of the expanded
        mode —, with its bias voltage when the maps were measured at different biases."""
        text = super().sweep_value_text(index)
        bias = self.map_bias(index) if self.biases_differ() else None
        return f"{text}  (bias voltage {format_quantity(bias, 'V', 4)})" if bias is not None else text

    # ================================================================ texts
    def _update_spectrum(self) -> None:
        super()._update_spectrum()
        index = self._cut_index if self._cut_ready else None
        if index is not None and index < len(self.cut_places):
            name, unit = self.place_quantity()
            title = (f"Against the gate on the cut at {name} = "
                     f"{format_quantity(float(self.cut_places[index]), unit, 4)}")
        else:
            row, col = self.selected
            title = f"Against the gate at point [{row}, {col}]"
        self.spectrum.setTitle(title, size=f"{figure_pt(9)}pt")

    def _on_hover(self, hit) -> None:
        super()._on_hover(hit)
        if hit is not None and not self.q_space and self.measurement is None:
            text = self.readout.text()
            if "(click to show the spectrum)" in text:
                self.readout.setText(text.replace("(click to show the spectrum)", "(click: its signal against the gate)"))

    # ================================================================ the directions of the cut
    def _fill_directions(self) -> None:
        """Direction: Free, the axes, and the directions of the lattice found."""
        combo = self.combo_cut_direction
        combo.blockSignals(True)
        combo.clear()
        combo.addItem("Free (drag the line)", None)
        x_name, y_name = ("qx", "qy") if self.q_space else ("X", "Y")
        combo.addItem(f"Along {x_name} (0°)", (0.0, 0.0))
        combo.addItem(f"Along {y_name} (90°)", (90.0, 0.0))
        for name, angle, length in self._directions:
            combo.addItem(f"{name} ({angle:.1f}°)", (float(angle), float(length)))
        combo.blockSignals(False)
        self._sync_direction()

    def directions(self) -> list[tuple[str, float, float]]:
        """The directions of the lattice found: (name, angle in degrees, length)."""
        return list(self._directions)

    def set_lattice(self, vectors: list[np.ndarray]) -> None:
        """The lattice of reciprocal vectors ``vectors`` (in the units of the map's axes: rad/m in real space, q in
        q-space): its directions offered in Direction."""
        self._vectors = [np.asarray(v, dtype=float) for v in vectors]
        self._directions = lattice_directions(self._vectors, self.q_space)
        self._fill_directions()

    def find_lattice(self) -> list[tuple[str, float, float]]:
        """Find lattice: the directions of the atomic lattice of the map shown, offered in Direction (the read-out
        line says what was found); [] without a lattice."""
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            vectors = self._lattice_of_map()
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.set_lattice(vectors)
        if not self._directions:
            self.readout.setText("Find lattice: no atomic lattice in the map shown (no Bragg peak stands out of its "
                                 "Fourier transform) — choose another channel or gate voltage")
        else:
            unit = self._spatial_rect()[1]
            if self.q_space:
                found = ", ".join(f"|Q| = {format_quantity(float(np.hypot(*v)), unit, 4)}" for v in self._vectors[:2])
            else:
                found = "periods " + ", ".join(format_quantity(2 * math.pi / float(np.hypot(*v)), unit, 4)
                                               for v in self._vectors[:2])
            names = ", ".join(f"{name} {angle:.1f}°" for name, angle, _length in self._directions)
            self.readout.setText(f"Find lattice: {len(self._vectors)} Bragg peak(s) ({found}) — Direction: {names}")
        return self.directions()

    def _lattice_of_map(self) -> list[np.ndarray]:
        """The reciprocal vectors of the lattice of the map shown ([] without one)."""
        values = self.processed_map()
        if self.q_space:
            return transform_peaks(values, self._spatial_rect()[0])
        step, _unit = pixel_step(self.dataset)
        return lattice_vectors(values, step)

    def _on_direction_chosen(self, index: int) -> None:
        data = self.combo_cut_direction.itemData(index)
        if data is not None:
            self.set_direction(*data)

    def set_direction(self, angle: float, length: float = 0.0) -> None:
        """The cut along ``angle`` (degrees from X) about its middle — through q = 0 when it goes there —; in q-space
        with ``length`` (a Bragg peak's |Q|): long enough to reach ±``length``, within the map."""
        (x0, y0), (x1, y1) = self.cut()
        half = math.hypot(x1 - x0, y1 - y0) / 2
        cx, cy = (0.0, 0.0) if self.centred() else ((x0 + x1) / 2, (y0 + y1) / 2)
        a = math.radians(angle)
        if self.q_space and length > 0:
            half = min(REACH * length, self._room((cx, cy), a))
        self._choosing = True
        try:
            self.set_cut((cx - half * math.cos(a), cy - half * math.sin(a)), (cx + half * math.cos(a),
                                                                               cy + half * math.sin(a)))
        finally:
            self._choosing = False
        index = next((k for k in range(1, self.combo_cut_direction.count())
                      if self._same(angle, length, self.combo_cut_direction.itemData(k))), None)
        if index is not None:
            self.combo_cut_direction.blockSignals(True)
            self.combo_cut_direction.setCurrentIndex(index)
            self.combo_cut_direction.blockSignals(False)

    @staticmethod
    def _same(angle: float, length: float, data) -> bool:
        return data is not None and same_direction(angle, data[0], SAME_ANGLE) and math.isclose(length, data[1],
                                                                                                 rel_tol=1e-9)

    def _room(self, centre: tuple[float, float], angle: float) -> float:
        """The longest half-line from ``centre`` along ``angle`` (radians), both ways, inside the map."""
        (x0, y0, w, h), _unit = self._spatial_rect()
        c, s = abs(math.cos(angle)), abs(math.sin(angle))
        limits = []
        if c > 1e-9:
            limits.append(min(centre[0] - x0, x0 + w - centre[0]) / c)
        if s > 1e-9:
            limits.append(min(centre[1] - y0, y0 + h - centre[1]) / s)
        return max(min(limits), 0.0) if limits else math.inf

    def _show_angle(self) -> None:
        super()._show_angle()
        if self._directions_ready and not self._choosing:
            self._sync_direction()

    def _sync_direction(self) -> None:
        """Direction shows the item of the cut's angle (the one chosen, else the first of that angle), else Free."""
        if not hasattr(self, "combo_cut_direction"):
            return
        (x0, y0), (x1, y1) = self.cut()
        angle = math.degrees(math.atan2(y1 - y0, x1 - x0)) if (x1, y1) != (x0, y0) else 0.0
        combo = self.combo_cut_direction
        current = combo.currentData()
        if current is not None and same_direction(angle, current[0], SAME_ANGLE):
            return
        index = next((k for k in range(1, combo.count()) if same_direction(angle, combo.itemData(k)[0], SAME_ANGLE)), 0)
        combo.blockSignals(True)
        combo.setCurrentIndex(index)
        combo.blockSignals(False)

    # ================================================================ new windows, state
    def fourier_transform(self, settings: QPISettings, progress=None) -> GridData:
        """As a QPI window's (each map as shown transformed), named "… (FFT)"; the lattice of the maps (found now when
        it was not yet) kept with it, for the directions of its cuts in q-space."""
        result = super().fourier_transform(settings, progress)
        info = {("Fourier transform of" if key == "QPI of" else key): value for key, value in result.info.items()}
        metadata = dict(result.metadata or {})
        gate = dict(metadata.get(GATE_STACK_FORMAT) or {})
        gate.pop("Lattice (q)", None)
        if not self.q_space and self.dataset.xy_unit == "m":
            vectors = self._vectors
            if not vectors:
                try:
                    vectors = self._lattice_of_map()
                except (ValueError, FloatingPointError, IndexError):
                    vectors = []
            checked = settings.checked()
            q = lattice_in_q(vectors, K_CONVENTIONS[checked.k][1], Q_UNITS[checked.q_unit])
            if q:
                gate["Lattice (q)"] = [[float(v[0]), float(v[1])] for v in q]
        metadata[GATE_STACK_FORMAT] = gate
        return dataclasses.replace(result, name=f"{self.dataset.name} (FFT)", info=info, metadata=metadata)

    def mirrored(self, kind: str) -> tuple[GridData, dict]:
        """As a QPI window's; the lattice found (and the one kept with a stack in q-space) mirrored with the maps."""
        stack, state = super().mirrored(kind)
        sign = np.array([-1.0, 1.0]) if kind == "horizontal" else np.array([1.0, -1.0])
        if self._vectors:
            state["lattice"] = [[float(v) for v in vector * sign] for vector in self._vectors]
        gate = dict((stack.metadata or {}).get(GATE_STACK_FORMAT) or {})
        kept = gate.get("Lattice (q)")
        if isinstance(kept, list) and kept:
            gate["Lattice (q)"] = [[float(v[0]) * sign[0], float(v[1]) * sign[1]] for v in kept]
            stack = dataclasses.replace(stack, metadata={**stack.metadata, GATE_STACK_FORMAT: gate})
        return stack, state

    def view_state(self) -> dict:
        state = super().view_state()
        if self._vectors:
            state["lattice"] = [[float(v[0]), float(v[1])] for v in self._vectors]
        return state

    def apply_view_state(self, state: dict) -> None:
        lattice = state.get("lattice")
        if isinstance(lattice, list) and lattice:
            try:
                self.set_lattice([np.array([float(v[0]), float(v[1])]) for v in lattice])
            except (TypeError, ValueError, IndexError):
                pass
        super().apply_view_state(state)
