# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Advanced process ▸ Gate dependent STS analysis: the spectra chosen in the data browser (one file per gate
voltage) made into a gate map (:func:`~yispm.processing.gate.gate_map`), shown in a gate window
(:class:`.gate_window.GateWindow`).

:class:`GateMapDialog` lists the files with the gate voltage of each — from the file names, or from a key of their
headers (the keys that change from file to file are offered), or typed in the table — and what they have in common
(bias range, channels).  It is a window of its own: the data browser stays usable, and the files selected in it
are followed (:meth:`GateMapDialog.follow`: Ctrl / Shift + click adds more).  *Auto-select similar files* (unticked
at each opening) adds the files of the browser's folder named like the chosen ones (the same name with another gate
voltage) and selects them in the browser.  *Plot* sends the map (:attr:`GateMapDialog.plotted`) to open in a new
gate window; the dialog can be used again for other files: several gate windows can be open at once.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from pathlib import Path

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import GridData, SpectrumData
from ..core.units import format_quantity
from ..io import load_file
from ..processing.gate import gate_from_header, gate_map, gates_from_filenames, header_gate_keys, similar_files

COLUMNS = ("Use", "File", "Gate (V)", "Points", "Bias range", "Channels")


def natural_key(name: str) -> list:
    """Sorting key of a file name with its numbers as numbers, signs included ("Vg-10V" before "Vg+2V" before
    "Vg+10V")."""
    parts = re.split(r"([+\-]?\d+(?:\.\d+)?)", name.lower())
    return [(0, float(p), "") if k % 2 else (1, 0.0, p) for k, p in enumerate(parts) if p]


def series_name(paths: list[Path]) -> str:
    """A name for a gate map of these files: what their names have in common, else their folder's name."""
    stems = [p.stem for p in paths]
    common = stems[0] if stems else ""
    for stem in stems[1:]:
        while common and not stem.startswith(common):
            common = common[:-1]
    common = re.sub(r"[\s_\-=.+]+$", "", re.sub(r"[+\-]?\d*\.?\d*$", "", common)).strip()
    return f"{common or (paths[0].parent.name if paths else 'Gate')} (gate map)"


class GateMapDialog(QtWidgets.QDialog):
    """The files of a gate map and their gate voltages (see the module's description)."""

    plotted = QtCore.Signal(object)  # GridData: the gate map of Plot

    def __init__(self, paths: list[Path], listed: list[Path] | None = None,
                 select: Callable[[list[Path]], None] | None = None, parent=None,
                 store: QtCore.QSettings | None = None):
        """``listed``: the files listed in the data browser (Auto-select similar files); ``select(paths)``: select
        them in the browser."""
        super().__init__(parent)
        self.setWindowTitle("Gate dependent STS analysis")
        self.store = store
        self.listed = list(listed or [])
        self._select = select
        self._selecting = False  # selecting files in the browser: its selection change is not followed back
        self.chosen = [Path(p) for p in paths]  # the files chosen in the browser
        self.loaded: dict[Path, SpectrumData | str] = {}  # each file's spectrum, or why it is not one
        self.typed: dict[Path, float] = {}  # gate voltages typed in the table
        self.paths: list[Path] = []  # the files of the table, in order
        self.result: GridData | None = None
        value = (lambda key, default, kind=str: store.value(f"gate/{key}", default, type=kind)) if store \
            else (lambda key, default, kind=str: default)

        source = QtWidgets.QGroupBox("Gate voltage of each file")
        grid = QtWidgets.QGridLayout(source)
        self.radio_names = QtWidgets.QRadioButton("From the file names")
        self.radio_names.setToolTip("\"Vg=-10V\", \"gate_2.5V\", \"-3V_gate\"..., or the number that changes from "
                                    "name to name (a unit after it: V, mV...; none: V)")
        self.radio_header = QtWidgets.QRadioButton("From the headers, key:")
        self.radio_header.setToolTip("The entry of the files' headers holding the gate voltage (its unit in brackets "
                                     "optional); the entries that change from file to file are listed")
        self.combo_key = QtWidgets.QComboBox()
        self.combo_key.setEditable(True)
        self.combo_key.setMinimumContentsLength(28)
        self.combo_key.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.check_similar = QtWidgets.QCheckBox("Auto-select similar files")  # (unticked at each opening)
        self.check_similar.setToolTip("Add the files of the data browser's folder named like the chosen ones (the same "
                                      "name with another gate voltage), and select them in the browser")
        grid.addWidget(self.radio_names, 0, 0)
        grid.addWidget(self.check_similar, 0, 2)
        grid.addWidget(self.radio_header, 1, 0)
        grid.addWidget(self.combo_key, 1, 1, 1, 2)
        grid.setColumnStretch(1, 1)
        (self.radio_header if value("source", "names") == "header" else self.radio_names).setChecked(True)
        self.combo_key.setEditText(value("header_key", ""))

        self.table = QtWidgets.QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(20)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setToolTip("Untick a file to leave it out; double-click a gate voltage to type it (in V)")
        self.label_summary = QtWidgets.QLabel()
        self.label_summary.setWordWrap(True)
        self.label_summary.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        buttons = QtWidgets.QDialogButtonBox()
        self.btn_plot = buttons.addButton("Plot", QtWidgets.QDialogButtonBox.ButtonRole.AcceptRole)
        self.btn_plot.setDefault(True)
        self.btn_plot.setToolTip("Open the gate map of the ticked files in a new gate window")
        buttons.addButton(QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.plot)
        buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(source)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.label_summary)
        layout.addWidget(buttons)

        self.radio_names.toggled.connect(self._fill)
        self.combo_key.currentTextChanged.connect(lambda _t: self.radio_header.isChecked() and self._fill())
        self.check_similar.toggled.connect(self._similar_toggled)
        self.table.itemChanged.connect(self._item_changed)
        self._set_files(self.chosen)
        self._offer_keys()
        self.resize(860, 520)

    # ------------------------------------------------------------------ files
    def _load(self, paths: list[Path]) -> None:
        """Read the files not read yet (their first spectrum)."""
        new = [p for p in paths if p not in self.loaded]
        if not new:
            return
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            for path in new:
                try:
                    spectrum = next((d for d in load_file(path) if isinstance(d, SpectrumData)), None)
                except Exception as exc:  # noqa: BLE001 (shown in the table instead)
                    self.loaded[path] = f"cannot read: {exc}"
                    continue
                self.loaded[path] = spectrum if spectrum is not None else "not a spectrum"
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()

    def _set_files(self, paths: list[Path]) -> None:
        """These files in the table (the files staying in it keep their tick)."""
        self._load(paths)
        unticked = {self.paths[row] for row in range(self.table.rowCount())
                    if self.table.item(row, 0).checkState() != QtCore.Qt.CheckState.Checked}
        self.paths = sorted(dict.fromkeys(paths), key=lambda p: natural_key(p.name))
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.paths))
        for row, path in enumerate(self.paths):
            data = self.loaded[path]
            use = QtWidgets.QTableWidgetItem()
            use.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
            use.setCheckState(QtCore.Qt.CheckState.Checked if isinstance(data, SpectrumData) and path not in unticked
                              else QtCore.Qt.CheckState.Unchecked)
            if not isinstance(data, SpectrumData):
                use.setFlags(QtCore.Qt.ItemFlag.NoItemFlags)
            cells = [use, QtWidgets.QTableWidgetItem(path.name), QtWidgets.QTableWidgetItem("")]
            if isinstance(data, SpectrumData):
                x = np.asarray(data.x.values, dtype=float)
                x = x[np.isfinite(x)]
                cells += [QtWidgets.QTableWidgetItem(str(len(data.x))),
                          QtWidgets.QTableWidgetItem(f"{format_quantity(x.min(), data.x.unit, 4)} … "
                                                     f"{format_quantity(x.max(), data.x.unit, 4)}" if x.size else ""),
                          QtWidgets.QTableWidgetItem(", ".join(dict.fromkeys(c.name for c in data.channels)))]
            else:
                cells += [QtWidgets.QTableWidgetItem(""), QtWidgets.QTableWidgetItem(""),
                          QtWidgets.QTableWidgetItem(str(data))]
            cells[1].setToolTip(str(path))
            for column, item in enumerate(cells):
                if column != 2 and column:
                    item.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsSelectable)
                self.table.setItem(row, column, item)
        self.table.blockSignals(False)
        self.table.resizeColumnsToContents()
        self._fill()

    def _spectra_rows(self) -> list[int]:
        """The rows of the ticked spectra."""
        return [row for row, path in enumerate(self.paths) if isinstance(self.loaded[path], SpectrumData)
                and self.table.item(row, 0).checkState() == QtCore.Qt.CheckState.Checked]

    def _offer_keys(self) -> None:
        """The header entries that change from file to file, in the key box."""
        spectra = [self.loaded[p] for p in self.paths if isinstance(self.loaded[p], SpectrumData)]
        keys = header_gate_keys([s.metadata for s in spectra])
        text = self.combo_key.currentText()
        self.combo_key.blockSignals(True)
        self.combo_key.clear()
        self.combo_key.addItems(keys)
        self.combo_key.setEditText(text if text else (keys[0] if keys else ""))
        self.combo_key.blockSignals(False)
        if not keys:
            self.combo_key.lineEdit().setPlaceholderText("no header entry changes from file to file")

    def _similar_toggled(self, on: bool) -> None:
        self._show_chosen()
        self._select_in_browser(self.paths if on else self.chosen)

    def _show_chosen(self) -> None:
        """The chosen files in the table; with Auto-select similar files, every file named like them."""
        on = self.check_similar.isChecked()
        self._set_files(similar_files(self.chosen or self.paths, self.listed) if on else self.chosen)
        self._offer_keys()

    def _select_in_browser(self, paths: list[Path]) -> None:
        if self._select is None:
            return
        self._selecting = True
        try:
            self._select(paths)
        except RuntimeError:  # (the data browser was closed)
            self._select = None
        finally:
            self._selecting = False

    def follow(self, paths: list[Path], listed: list[Path] | None = None,
               select: Callable[[list[Path]], None] | None = None) -> None:
        """The files selected in the data browser changed (``listed``: its files now, ``select``: selects files in
        it): the table shows them — with Auto-select similar files, every file named like them, selected in the
        browser too.  Nothing selected (another folder...): the table unchanged."""
        paths = [Path(p) for p in paths]
        listed = self.listed if listed is None else list(listed)
        if self._selecting or not paths or (paths == self.chosen and listed == self.listed):
            return
        self.chosen, self.listed = paths, listed
        if select is not None:
            self._select = select
        self._show_chosen()
        if self.check_similar.isChecked():
            self._select_in_browser(self.paths)

    # ------------------------------------------------------------ gate values
    def gates(self) -> dict[Path, float | None]:
        """The gate voltage of each ticked spectrum (typed, else from the names / the headers; None: not found)."""
        rows = self._spectra_rows()
        paths = [self.paths[r] for r in rows]
        found: list[float | None]
        if self.radio_header.isChecked():
            key = self.combo_key.currentText().strip()
            found = [gate_from_header(self.loaded[p].metadata, key, p) if key else None for p in paths]
        else:
            from_names = gates_from_filenames([p.name for p in paths]) if paths else None
            found = list(from_names) if from_names is not None else [None] * len(paths)
        return {p: self.typed.get(p, value) for p, value in zip(paths, found)}

    def _fill(self, *_args) -> None:
        """The gate voltages in the table and what the ticked files have in common."""
        gates = self.gates()
        self.table.blockSignals(True)
        for row, path in enumerate(self.paths):
            item = self.table.item(row, 2)
            value = gates.get(path)
            item.setText("" if value is None else f"{value:.6g}")
            typed = path in self.typed
            item.setForeground(QtGui.QBrush(QtGui.QColor(0, 90, 200) if typed else QtGui.QColor(0, 0, 0)))
            item.setToolTip("typed" if typed else ("not found: type it (double-click)" if value is None
                                                   and path in gates else ""))
            if path in gates and value is None:
                item.setBackground(QtGui.QBrush(QtGui.QColor(255, 225, 225)))
            else:
                item.setBackground(QtGui.QBrush())
        self.table.blockSignals(False)
        self._summary(gates)

    def _summary(self, gates: dict[Path, float | None]) -> None:
        known = [v for v in gates.values() if v is not None]
        missing = len(gates) - len(known)
        text = [f"{len(gates)} spectra ticked"]
        if known:
            unique = sorted({round(v, 12) for v in known})
            text.append(f"{len(unique)} gate voltages from {format_quantity(unique[0], 'V', 4)} to "
                        f"{format_quantity(unique[-1], 'V', 4)}"
                        + (f" ({len(known) - len(unique)} file(s) at a gate voltage measured before: averaged)"
                           if len(known) > len(unique) else ""))
        if missing:
            source = "the header key" if self.radio_header.isChecked() else "the file names"
            text.append(f"<span style='color:#b00000'>no gate voltage from {source} for {missing} file(s): type "
                        "them, untick them or choose another source</span>")
        spectra = [self.loaded[p] for p in gates]
        if spectra:
            lows, highs = [], []
            for s in spectra:
                x = np.asarray(s.x.values, dtype=float)
                x = x[np.isfinite(x)]
                if x.size:
                    lows.append(x.min())
                    highs.append(x.max())
            if lows:
                low, high = max(lows), min(highs)
                unit = spectra[0].x.unit
                text.append(f"common {spectra[0].x.name}: {format_quantity(low, unit, 4)} … "
                            f"{format_quantity(high, unit, 4)}" if low < high else
                            "<span style='color:#b00000'>no bias range in common</span>")
            common = [c.label for c in spectra[0].channels
                      if all(any(d.label == c.label for d in s.channels) for s in spectra[1:])]
            text.append("channels: " + (", ".join(dict.fromkeys(common)) if common else
                                        "<span style='color:#b00000'>none in common</span>"))
        self.label_summary.setText(";  ".join(text))
        self.btn_plot.setEnabled(len(known) >= 2 and missing == 0)

    def _item_changed(self, item: QtWidgets.QTableWidgetItem) -> None:
        path = self.paths[item.row()]
        if item.column() == 2:
            text = item.text().strip().replace(",", ".")
            if not text:
                self.typed.pop(path, None)
            else:
                try:
                    value = float(text)
                except ValueError:
                    value = math.nan
                if math.isfinite(value):
                    self.typed[path] = value
        self._fill()

    # ------------------------------------------------------------------- plot
    def plot(self) -> GridData | None:
        """The gate map of the ticked files (kept in :attr:`result`, sent by :attr:`plotted`), the dialog closed;
        None (with a message) if they cannot make one."""
        gates = self.gates()
        paths = list(gates)
        if any(v is None for v in gates.values()):
            QtWidgets.QMessageBox.information(self, self.windowTitle(), "Every ticked file needs a gate voltage.")
            return None
        source = (f"the header key {self.combo_key.currentText().strip()!r}" if self.radio_header.isChecked()
                  else "the file names") + (" (some typed)" if any(p in self.typed for p in paths) else "")
        try:
            self.result = gate_map([self.loaded[p] for p in paths], [gates[p] for p in paths], series_name(paths),
                                   source)
        except ValueError as exc:
            QtWidgets.QMessageBox.warning(self, self.windowTitle(), f"Could not make the gate map:\n{exc}")
            return None
        if self.store is not None:
            self.store.setValue("gate/source", "header" if self.radio_header.isChecked() else "names")
            self.store.setValue("gate/header_key", self.combo_key.currentText().strip())
        self.accept()
        self.plotted.emit(self.result)
        return self.result
