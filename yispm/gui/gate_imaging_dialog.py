# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Advanced process ▸ Gate dependent imaging analysis: images measured at several gate voltages made into one stack
against x, y and the gate (:func:`~yispm.processing.gate_imaging.gate_stack`), opened in a gate imaging window
(:class:`.gate_imaging_window.GateImagingWindow`).

:class:`GateImagingDialog` lists the image windows of the workspace and the image files selected in the image
browser, one map per gate voltage — any kind of image: topography, constant-current or constant-height current, dI/dV
maps...  It is a window of its own: the data browser stays usable, and the files selected in it are followed
(:class:`.browser_follow.BrowserFollower`: Ctrl / Shift + click adds more; the files staying keep their tick and what
was typed for them); *Auto-select similar files* (unticked at each opening) adds the files of the browser's folder
named like the chosen ones (the same name with another gate voltage) and selects them in the browser.  For each map:

* its **gate voltage**, from the file names ("Vg+10V", "gate_-2.5V"..., or the number that changes from name to name)
  or from a key of the headers; typed in the table otherwise (double-click);
* its **bias** (from its header, else its file name; it can be typed, in mV): the maps of a stack are measured at one
  bias — one energy from the Fermi level —: maps at another bias than most are unticked at first, and refused unless
  *Allow maps measured at different biases* is ticked (e.g. a bias changed with the gate to follow a feature);
* its **order** of acquisition (the counter at the end of the file names, else the files' times) and the **sweep**
  of the gate it belongs to (↑ the gate rising, ↓ falling): *Tick ↑ sweep* / *Tick ↓ sweep* keep one branch of a gate
  swept up and back down (a hysteresis);
* the channels it has (the stack keeps those every map has, both scan directions) and its size.

*Same gate voltage measured again* (average, the first or the last measured), the *topography of each map* (plane
subtracted, line by line, as measured), *With the processing of each window* and the channel shown first apply to
all.  *Make stack* sends the stack (:attr:`GateImagingDialog.made`) to open in a new window.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import GridData
from ..core.units import format_quantity
from ..processing.gate import gate_from_filename, gate_from_header, gates_from_filenames, header_gate_keys
from ..processing.gate_imaging import (BRANCH_NAMES, LEVELLING, REPEATS, acquisition_order, bias_groups, bias_text,
                                       common_channels, counter_from_filename, file_time, gate_stack, reference_bias,
                                       same_bias, stack_name, sweep_branches)
from ..processing.qpi import map_bias
from .browser_follow import BrowserFollower
from .qpi_dialog import LAWLER_FUJITA_SUFFIX, MapSource

COLUMNS = ("Use", "Map", "Gate voltage (V)", "Bias voltage (mV)", "Order", "Sweep", "Channels", "Size")
USE, MAP, GATE, BIAS, ORDER, SWEEP, CHANNELS, SIZE = range(len(COLUMNS))
TITLE = "Gate dependent imaging analysis"
MISSING = QtGui.QColor(255, 225, 225)       # a gate voltage not found
OTHER_BIAS = QtGui.QColor(255, 236, 200)    # a map at another bias than most
TYPED = QtGui.QColor(0, 90, 200)            # a value typed in


def source_key(source: MapSource) -> str:
    """What a map is known by in the window (its tick, what was typed for it): its file, or its window."""
    return f"window:{id(source.dataset)}" if source.window is not None else f"file:{Path(source.dataset.source_path)}"


class GateImagingDialog(QtWidgets.QDialog, BrowserFollower):
    """The maps of a stack against the gate (see the module's description); :attr:`result` holds it after Make
    stack, also sent by :attr:`made`."""

    made = QtCore.Signal(object)  # GridData: the stack of Make stack

    def __init__(self, images: list, paths: list[Path] | None = None, listed: list[Path] | None = None,
                 select: Callable[[list[Path]], None] | None = None, parent=None,
                 store: QtCore.QSettings | None = None):
        """``images``: the image windows of the workspace; ``paths``: the files selected in the data browser,
        ``listed``: its files (Auto-select similar files), ``select(paths)``: selects files in it."""
        super().__init__(parent)
        self.setWindowTitle(TITLE)
        self.store = store
        self.sources: list[MapSource] = []
        self.keys: list[str] = []                   # source_key of each map
        self.ticks: dict[str, bool] = {}            # key -> ticked
        self.typed_gates: dict[str, float] = {}     # key -> gate voltage typed (V)
        self.typed_biases: dict[str, float] = {}    # key -> bias typed (V)
        self.times: dict[str, float | None] = {}    # key -> when its file was written
        self.rows: list[int] = []                   # the source of each row of the table
        self.result: GridData | None = None
        self._gates: list[float | None] = []
        self._ranks: list[int] = []
        self._order_source = ""
        self._branches: list[str] = []
        self._skipped = ""
        value = (lambda key, default, kind=str: store.value(f"gate_imaging/{key}", default, type=kind)) if store \
            else (lambda key, default, kind=str: default)

        intro = QtWidgets.QLabel(
            "Images measured one after the other at several gate voltages — topography, current, dI/dV maps... at one "
            "bias — become one stack against x, y and the gate: the maps in 3D, line cuts (the signal along a line "
            "against the gate), the Fourier transform of each map...  The files selected in the data browser are "
            "listed as you select them (Ctrl / Shift + click to add more).")
        intro.setWordWrap(True)

        # -- the gate voltage of each map
        source = QtWidgets.QGroupBox("Gate voltage of each map")
        grid = QtWidgets.QGridLayout(source)
        self.radio_names = QtWidgets.QRadioButton("From the file names")
        self.radio_names.setToolTip("\"Vg+10V\", \"gate_-2.5V\", \"-3V_gate\"..., or the number that changes from name to "
                                    "name (a unit after it: V, mV...; none: V)")
        self.radio_header = QtWidgets.QRadioButton("From the headers, key:")
        self.radio_header.setToolTip("The entry of the headers holding the gate voltage; the entries that change from "
                                     "map to map are listed")
        self.combo_key = QtWidgets.QComboBox()
        self.combo_key.setEditable(True)
        self.combo_key.setMinimumContentsLength(28)
        self.combo_key.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        similar = self._init_follow(paths, listed, select, "gate voltage")
        grid.addWidget(self.radio_names, 0, 0)
        grid.addWidget(similar, 0, 2)
        grid.addWidget(self.radio_header, 1, 0)
        grid.addWidget(self.combo_key, 1, 1, 1, 2)
        grid.setColumnStretch(1, 1)
        (self.radio_header if value("source", "names") == "header" else self.radio_names).setChecked(True)
        self.combo_key.setEditText(value("header_key", ""))

        # -- the maps
        self.table = QtWidgets.QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(22)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setToolTip("Tick the maps of the stack; double-click a gate voltage (V) or a bias (mV) to type it")
        self.btn_all = QtWidgets.QPushButton("Tick all")
        self.btn_none = QtWidgets.QPushButton("Untick all")
        self.btn_up = QtWidgets.QPushButton("Tick ↑ sweep")
        self.btn_up.setToolTip("Only the maps measured while the gate was rising (in the order of acquisition)")
        self.btn_down = QtWidgets.QPushButton("Tick ↓ sweep")
        self.btn_down.setToolTip("Only the maps measured while the gate was falling (in the order of acquisition)")
        buttons_row = QtWidgets.QHBoxLayout()
        buttons_row.addStretch(1)
        for button in (self.btn_all, self.btn_none, self.btn_up, self.btn_down):
            buttons_row.addWidget(button)

        # -- the stack
        self.combo_repeats = QtWidgets.QComboBox()
        for key, (name, tip) in REPEATS.items():
            self.combo_repeats.addItem(name, key)
            self.combo_repeats.setItemData(self.combo_repeats.count() - 1, tip, QtCore.Qt.ItemDataRole.ToolTipRole)
        self.combo_repeats.setCurrentIndex(max(0, self.combo_repeats.findData(value("repeats", "average"))))
        self.combo_repeats.setToolTip("Maps measured at a gate voltage measured before (e.g. a gate swept up and back "
                                      "down): averaged, or the first / last measured kept — or tick one sweep only")
        self.combo_levelling = QtWidgets.QComboBox()
        for key, (name, tip) in LEVELLING.items():
            self.combo_levelling.addItem(name, key)
            self.combo_levelling.setItemData(self.combo_levelling.count() - 1, tip, QtCore.Qt.ItemDataRole.ToolTipRole)
        self.combo_levelling.setCurrentIndex(max(0, self.combo_levelling.findData(value("levelling", "plane"))))
        self.combo_levelling.setToolTip("The topography (channels of heights) of each map; the other signals (current, "
                                        "dI/dV) are kept as measured: their values compare from gate to gate")
        self.check_processed = QtWidgets.QCheckBox("With the processing of each window (as shown)")
        self.check_processed.setChecked(bool(value("processed", True, bool)))
        self.check_processed.setToolTip("The maps of image windows with their processing (plane, flatten, filters...); "
                                        "off: as measured")
        self.check_biases = QtWidgets.QCheckBox("Allow maps measured at different biases")
        self.check_biases.setToolTip("A map at a fixed bias shows the states at one energy from the Fermi level: the maps "
                                     "of a stack are measured at one bias.  Ticked: maps at other biases too (e.g. the "
                                     "bias changed with the gate to follow a feature) — the bias of each map is kept and "
                                     "shown with it")
        self.combo_first = QtWidgets.QComboBox()
        self.combo_first.setToolTip("The channel shown when the stack opens (every channel the maps share is kept)")
        self.edit_name = QtWidgets.QLineEdit()
        form = QtWidgets.QFormLayout()
        form.addRow("Same gate voltage measured again:", self.combo_repeats)
        form.addRow("Topography of each map:", self.combo_levelling)
        form.addRow("Channel shown first:", self.combo_first)
        form.addRow(self.check_processed)
        form.addRow(self.check_biases)
        form.addRow("Name:", self.edit_name)
        self.label_summary = QtWidgets.QLabel()
        self.label_summary.setWordWrap(True)
        self.label_summary.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        self.btn_make = buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
        self.btn_make.setText("Make stack")
        self.btn_make.setToolTip("Open the stack of the ticked maps in a new window")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addWidget(source)
        layout.addWidget(self.table, 1)
        layout.addLayout(buttons_row)
        layout.addLayout(form)
        layout.addWidget(self.label_summary)
        layout.addWidget(buttons)

        self.radio_names.toggled.connect(lambda *_args: self._refresh(resort=True))
        self.combo_key.currentTextChanged.connect(lambda _t: self.radio_header.isChecked()
                                                  and self._refresh(resort=True))
        self.btn_all.clicked.connect(lambda: self.tick(lambda k: True))
        self.btn_none.clicked.connect(lambda: self.tick(lambda k: False))
        self.btn_up.clicked.connect(lambda: self.tick_sweep("up"))
        self.btn_down.clicked.connect(lambda: self.tick_sweep("down"))
        self.check_biases.toggled.connect(lambda *_args: self._refresh())
        self.combo_first.currentIndexChanged.connect(lambda *_args: self._summarise())
        self.table.itemChanged.connect(self._item_changed)

        self.add_sources([MapSource(w.dataset, w) for w in images])
        if self.chosen:
            self.show_files(self.wanted_paths())
        self.resize(980, 660)

    # ------------------------------------------------------------------ the maps
    def add_sources(self, sources: list[MapSource]) -> None:
        """More maps in the table: ticked when they have a gate voltage and were measured at the bias of most maps
        (a map whose Lawler–Fujita corrected image is listed too: only the corrected one; a map ticked or unticked
        before, as it was)."""
        ids = {id(s.dataset) for s in self.sources}
        paths = {str(s.dataset.source_path) for s in self.sources if str(s.dataset.source_path) not in ("", ".")}
        new = []
        for s in sources:  # (a file listed already, or open in a window: not twice)
            path = str(s.dataset.source_path)
            if not s.dataset.channels or id(s.dataset) in ids or (s.window is None and path in paths):
                continue
            new.append(s)
            ids.add(id(s.dataset))
            if path not in ("", "."):
                paths.add(path)
        if not new:
            return
        start = len(self.sources)
        for s in new:
            key = source_key(s)
            self.sources.append(s)
            self.keys.append(key)
            self.times[key] = file_time(s.dataset.source_path)
        self._compute()
        corrected = {s.dataset.name[:-len(LAWLER_FUJITA_SUFFIX)] for s in self.sources
                     if s.dataset.name.endswith(LAWLER_FUJITA_SUFFIX)}
        biases = [self.bias(k) for k in range(len(self.sources)) if self._gates[k] is not None]
        usual = reference_bias(biases)
        for k in range(start, len(self.sources)):
            if self.keys[k] in self.ticks:  # (listed before: as it was)
                continue
            bias = self.bias(k)
            self.ticks[self.keys[k]] = (self._gates[k] is not None and self.sources[k].dataset.name not in corrected
                                        and (bias is None or usual is None or same_bias(bias, usual)))
        for k in range(start):
            if self.sources[k].dataset.name in corrected:
                self.ticks[self.keys[k]] = False
        self._refresh(resort=True)

    def remove_sources(self, keep: Callable[[MapSource], bool]) -> None:
        """The maps ``keep`` refuses out of the table (their tick and what was typed for them remembered)."""
        kept = [(s, key) for s, key in zip(self.sources, self.keys) if keep(s)]
        if len(kept) == len(self.sources):
            return
        self.sources, self.keys = [s for s, _key in kept], [key for _s, key in kept]
        self._refresh(resort=True)

    def file_paths(self) -> list[Path]:
        """The files listed (the maps not of a window)."""
        return [Path(s.dataset.source_path) for s in self.sources if s.window is None]

    def show_files(self, paths: list[Path]) -> None:
        """The files of the browser listed: those no longer selected out, the new ones in (one map per file)."""
        wanted = {Path(p) for p in paths}
        self.remove_sources(lambda s: s.window is not None or Path(s.dataset.source_path) in wanted)
        images = self.images_of([Path(p) for p in paths])
        self._skipped = self.skipped_text([Path(p) for p in paths])
        self.add_sources([MapSource(found[0]) for found in images.values() if not isinstance(found, str)])
        self._summarise()

    def tick(self, keep: Callable[[int], bool]) -> None:
        """Tick the maps (source indices) ``keep`` says, untick the others."""
        for k in range(len(self.sources)):
            self.ticks[self.keys[k]] = bool(keep(k))
        self._refresh()

    def tick_sweep(self, branch: str) -> None:
        """Tick ↑ / ↓ sweep: only the maps of that sweep of the gate ("up", "down")."""
        self.tick(lambda k: self._branches[k] == branch)

    def ticked(self) -> list[int]:
        """The source indices of the maps ticked, in the order of the table."""
        return [k for k in self.rows if self.ticks.get(self.keys[k])]

    # ------------------------------------------------------------------ values of each map
    def _names(self) -> list[str]:
        return [Path(str(s.dataset.source_path)).name if s.window is None or str(s.dataset.source_path) not in ("", ".")
                else s.dataset.name for s in self.sources]

    def _found_gates(self) -> list[float | None]:
        """The gate voltage of every map, from the file names or the header key chosen (None: not found)."""
        if self.radio_header.isChecked():
            key = self.combo_key.currentText().strip()
            return [gate_from_header(s.dataset.metadata, key,
                                     Path(s.dataset.source_path) if Path(str(s.dataset.source_path)).is_file()
                                     else None) if key else None for s in self.sources]
        names = self._names()
        direct = [gate_from_filename(n) for n in names]
        if all(v is not None for v in direct):
            return direct
        together = gates_from_filenames(names) if len(names) > 1 else None
        counters = [counter_from_filename(n) for n in names]
        if together is None or all(c is not None and math.isclose(g, c) for g, c in zip(together, counters)):
            return direct  # (the number that changes from name to name is the counter: not a gate voltage)
        return list(together)

    def gate(self, k: int) -> float | None:
        """The gate voltage of map ``k`` (V): typed, else found."""
        return self.typed_gates.get(self.keys[k], self._gates[k] if k < len(self._gates) else None)

    def bias(self, k: int) -> float | None:
        """The bias of map ``k`` (V): typed, else from its header or file name."""
        if self.keys[k] in self.typed_biases:
            return self.typed_biases[self.keys[k]]
        return map_bias(self.sources[k].dataset)[0]

    def _compute(self) -> None:
        """The gate voltages, the order of acquisition and the sweeps of the gate."""
        found = self._found_gates()
        self._gates = [self.typed_gates.get(key, g) for key, g in zip(self.keys, found)]
        self._ranks, self._order_source = acquisition_order(self._names(), [self.times.get(key) for key in self.keys])
        self._branches = sweep_branches(self._gates, self._ranks)

    def _offer_keys(self) -> None:
        keys = header_gate_keys([s.dataset.metadata for s in self.sources])
        text = self.combo_key.currentText()
        self.combo_key.blockSignals(True)
        self.combo_key.clear()
        self.combo_key.addItems(keys)
        self.combo_key.setEditText(text if text else (keys[0] if keys else ""))
        self.combo_key.blockSignals(False)
        if not keys:
            self.combo_key.lineEdit().setPlaceholderText("no header entry changes from map to map")

    # ------------------------------------------------------------------ the table
    def _refresh(self, resort: bool = False) -> None:
        """The values of the maps again, the table and the summary (``resort``: the rows by gate voltage, then by
        order)."""
        self._compute()
        if resort or len(self.rows) != len(self.sources):
            self._offer_keys()
            self.rows = sorted(range(len(self.sources)), key=lambda k: (self._gates[k] is None, self._gates[k] or 0.0,
                                                                        self._ranks[k]))
        ticked = self.ticked()
        usual = reference_bias([self.bias(k) for k in ticked])
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.rows))
        for row, k in enumerate(self.rows):
            ds, key = self.sources[k].dataset, self.keys[k]
            use = QtWidgets.QTableWidgetItem()
            use.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
            use.setCheckState(QtCore.Qt.CheckState.Checked if self.ticks.get(key) else QtCore.Qt.CheckState.Unchecked)
            name = QtWidgets.QTableWidgetItem(ds.name + ("" if self.sources[k].window is not None else "  (file)"))
            name.setToolTip(str(ds.source_path))
            gate = self.gate(k)
            gate_item = QtWidgets.QTableWidgetItem("" if gate is None else f"{gate:.6g}")
            if key in self.typed_gates:
                gate_item.setForeground(QtGui.QBrush(TYPED))
                gate_item.setToolTip("typed")
            elif gate is None:
                gate_item.setBackground(QtGui.QBrush(MISSING))
                gate_item.setToolTip("not found: type it (double-click), or choose another source")
            bias = self.bias(k)
            bias_item = QtWidgets.QTableWidgetItem("" if bias is None else f"{bias * 1e3:.6g}")
            bias_item.setToolTip("The bias voltage of the map in mV (double-click to type it)")
            if key in self.typed_biases:
                bias_item.setForeground(QtGui.QBrush(TYPED))
            if self.ticks.get(key) and bias is not None and usual is not None and not same_bias(bias, usual):
                bias_item.setBackground(QtGui.QBrush(OTHER_BIAS))
                bias_item.setToolTip(f"Measured at another bias than most maps ({format_quantity(usual, 'V', 4)})")
            order = QtWidgets.QTableWidgetItem(str(self._ranks[k]))
            order.setToolTip(f"Order of acquisition, from {self._order_source}")
            sweep = QtWidgets.QTableWidgetItem(BRANCH_NAMES.get(self._branches[k], ""))
            sweep.setToolTip({"up": "Measured while the gate was rising", "down": "Measured while the gate was falling"}
                             .get(self._branches[k], ""))
            sweep.setTextAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            channels = QtWidgets.QTableWidgetItem(", ".join(dict.fromkeys(c.name for c in ds.channels)))
            rows_, cols = ds.channels[0].data.shape[:2]
            size = QtWidgets.QTableWidgetItem(
                f"{cols}×{rows_} px, {format_quantity(ds.x_size, ds.xy_unit, 3)} × "
                f"{format_quantity(ds.y_size, ds.xy_unit, 3)}" if ds.x_size > 0 and ds.y_size > 0 and not ds.axes
                else f"{cols}×{rows_} px")
            cells = {USE: use, MAP: name, GATE: gate_item, BIAS: bias_item, ORDER: order, SWEEP: sweep,
                     CHANNELS: channels, SIZE: size}
            for column, item in cells.items():
                if column not in (USE, GATE, BIAS):
                    item.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsSelectable)
                self.table.setItem(row, column, item)
        self.table.blockSignals(False)
        if resort:
            self.table.resizeColumnsToContents()
        self._offer_channels()
        self._summarise()

    def _item_changed(self, item: QtWidgets.QTableWidgetItem) -> None:
        key = self.keys[self.rows[item.row()]]
        if item.column() == USE:
            self.ticks[key] = item.checkState() == QtCore.Qt.CheckState.Checked
        elif item.column() in (GATE, BIAS):
            typed = self.typed_gates if item.column() == GATE else self.typed_biases
            text = item.text().strip().replace(",", ".")
            if not text:
                typed.pop(key, None)
            else:
                try:
                    number = float(text) * (1e-3 if item.column() == BIAS else 1.0)
                except ValueError:
                    number = math.nan
                if math.isfinite(number):
                    typed[key] = number
        self._refresh()

    def _offer_channels(self) -> None:
        """Channel shown first: the channels every ticked map has (the one shown in the first ticked window at
        first)."""
        frames = [self.sources[k].dataset for k in self.ticked()]
        names = list(dict.fromkeys(name for name, _direction in common_channels(frames)[0])) if frames else []
        current = self.combo_first.currentText()
        if not current and frames:
            shown = next((self.sources[k].shown_channel() for k in self.ticked()
                          if self.sources[k].shown_channel() is not None), None)
            current = shown or ""
        self.combo_first.blockSignals(True)
        self.combo_first.clear()
        self.combo_first.addItems(names)
        if current in names:
            self.combo_first.setCurrentText(current)
        self.combo_first.blockSignals(False)

    def _summarise(self) -> None:
        """What the stack will be (a summary line, problems in red), its name when not typed, and Make stack."""
        ticked = self.ticked()
        gates = [self.gate(k) for k in ticked]
        known = [g for g in gates if g is not None]
        missing = len(gates) - len(known)
        text = [f"{len(ticked)} map(s) ticked"]
        unique = sorted({round(g, 9) for g in known})
        if unique:
            text.append(f"{len(unique)} gate voltages from {format_quantity(unique[0], 'V', 4)} to "
                        f"{format_quantity(unique[-1], 'V', 4)}")
        if len(known) > len(unique):
            done = {"average": "averaged", "first": "the first measured kept",
                    "last": "the last measured kept"}[self.combo_repeats.currentData()]
            text.append(f"{len(known) - len(unique)} map(s) at a gate voltage measured before: {done} (or tick one "
                        "sweep: ↑ / ↓)")
        if missing:
            text.append(f"<span style='color:#b00000'>no gate voltage for {missing} map(s): type them, untick them or "
                        "choose another source</span>")
        biases = [self.bias(k) for k in ticked]
        groups = bias_groups(biases)
        if len(groups) > 1:
            colour = "#a05000" if self.check_biases.isChecked() else "#b00000"
            advice = ("allowed: each map's bias is kept" if self.check_biases.isChecked() else
                      "untick the maps at another bias (orange) or allow different biases")
            text.append(f"<span style='color:{colour}'>bias {bias_text(biases)}: {advice}</span>")
        else:
            text.append(f"bias {bias_text(biases)}")
        frames = [self.sources[k].dataset for k in ticked]
        if frames:
            labels = common_channels(frames)[0]
            text.append("channels: " + (", ".join(dict.fromkeys(name for name, _d in labels)) if labels else
                                        "<span style='color:#b00000'>none in common</span>"))
        text.append(f"order from {self._order_source}")
        if self._skipped:
            text.append(f"<span style='color:#a05000'>{self._skipped}</span>")
        if not self.sources:
            text = ["Select the images in the data browser (one file per gate voltage; Ctrl / Shift + click several, "
                    "or one with Auto-select similar files)"]
        self.label_summary.setText(";  ".join(text))
        bad_bias = len(groups) > 1 and not self.check_biases.isChecked()
        self.btn_make.setEnabled(len(unique) >= 2 and not missing and not bad_bias)
        if not self.edit_name.isModified():
            self.edit_name.setText(stack_name([self._names()[k] for k in ticked]) if ticked else "")

    # ------------------------------------------------------------------ the stack
    def gate_source(self) -> str:
        """Where the gate voltages come from, in words."""
        text = (f"the header key {self.combo_key.currentText().strip()!r}" if self.radio_header.isChecked()
                else "the file names")
        return text + (" (some typed)" if any(self.keys[k] in self.typed_gates for k in self.ticked()) else "")

    def make_stack(self) -> GridData:
        """The stack of the maps ticked (ValueError if they cannot make one)."""
        ticked = self.ticked()
        if len(ticked) < 2:
            raise ValueError("Tick at least two maps")
        processed = self.check_processed.isChecked()
        data = []
        for k in ticked:
            source = self.sources[k]
            if processed and source.window is not None and getattr(source.window, "history", None):
                data.append({(c.name, c.direction): source.window.processed_data(i)
                             for i, c in enumerate(source.dataset.channels)})
            else:
                data.append({})
        frames = [self.sources[k].dataset for k in ticked]
        notes = "the maps with the processing of their windows" if any(data) else ""
        return gate_stack(frames, [self.gate(k) for k in ticked], data, [self.bias(k) for k in ticked],
                          [self._ranks[k] for k in ticked], self.combo_repeats.currentData(),
                          self.combo_levelling.currentData(), self.check_biases.isChecked(),
                          self.combo_first.currentText() or None,
                          self.edit_name.text().strip() or stack_name([f.name for f in frames]), self.gate_source(),
                          notes)

    def accept(self) -> None:
        """Make stack: the stack of the ticked maps (kept in :attr:`result`, sent by :attr:`made`), the window
        closed; a message (the window stays) if they cannot make one."""
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            self.result = self.make_stack()
        except ValueError as exc:
            QtWidgets.QApplication.restoreOverrideCursor()
            QtWidgets.QMessageBox.information(self, TITLE, str(exc))
            return
        QtWidgets.QApplication.restoreOverrideCursor()
        if self.store is not None:
            self.store.setValue("gate_imaging/source", "header" if self.radio_header.isChecked() else "names")
            self.store.setValue("gate_imaging/header_key", self.combo_key.currentText().strip())
            self.store.setValue("gate_imaging/repeats", self.combo_repeats.currentData())
            self.store.setValue("gate_imaging/levelling", self.combo_levelling.currentData())
            self.store.setValue("gate_imaging/processed", self.check_processed.isChecked())
        super().accept()
        self.made.emit(self.result)
