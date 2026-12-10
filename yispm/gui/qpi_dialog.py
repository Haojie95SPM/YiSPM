# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Advanced process ▸ QPI data analysis: the dI/dV maps of a QPI stack, and the settings of its Fourier transform.

:class:`QPIStackDialog` offers two sources:

* **dI/dV maps, one per bias**: the image windows of the workspace — each a single map measured at a fixed bias —
  and the image files selected in the data browser.  The dialog is a window of its own: the data browser stays
  usable, and the files selected in it are followed (:class:`.browser_follow.BrowserFollower`: Ctrl / Shift + click
  adds more; the files staying keep their tick, signal and bias); *Auto-select similar files* (unticked at each
  opening) adds the files of the browser's folder named like the chosen ones (the same name with another bias) and
  selects them in the browser.  The table gives each map's
  signal — the dI/dV channel, found by its name ("LI_Demod_1_X", "Lock-in X", "dI/dV"...;
  :func:`~yispm.processing.qpi.didv_map_channel`), another one can be chosen — and its bias, read from its header
  (else from its file name; typed in otherwise, in mV).  The maps with a dI/dV channel are ticked at first.  The
  sweep direction (forward, backward, or their average) and the processing of each window (as shown) apply to all;
* **a grid spectroscopy** window: its maps, the signal as shown in it (with its normalisation, derivative and the
  processing of its maps) or one of its channels.

The energy axis is chosen (E − E_F = ±e·V, or the bias); *Make stack* makes the stack
(:func:`~yispm.processing.qpi.map_stack`, :func:`~yispm.processing.qpi.grid_stack`) and sends it
(:attr:`QPIStackDialog.made`) to open in a QPI window (:class:`.qpi_window.QPIWindow`).

:class:`QPITransformDialog`: how the maps of a stack are Fourier transformed
(:class:`~yispm.processing.qpi.QPISettings`), kept for the next time.
"""

from __future__ import annotations

import dataclasses
import json
import math
import re
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import numpy as np
from PySide6 import QtCore, QtWidgets

from ..core.data import GridData, ImageData
from ..core.units import format_quantity, parse_unit
from ..processing import nanmean
from ..processing.fourier2d import FFT_WINDOWS
from ..processing.qpi import (BACKGROUNDS, ENERGY_AXES, MAP_NORMALISATIONS, PADDINGS, Q_UNITS, QUANTITIES, SCALES,
                              SYMMETRIES, QPISettings, didv_map_channel, grid_stack, map_bias, map_stack, q_limits,
                              topography_channel)
from .browser_follow import BrowserFollower
from .data_windows import DIRECTIONS

COLUMNS =("Use", "Map", "Signal", "Bias (mV)", "Bias from", "Size")
LAWLER_FUJITA_SUFFIX = " (Lawler–Fujita)"  # the name of an image corrected by Advanced process ▸ Lawler–Fujita
SHOWN = "As shown in its window"  # the grid's signal as its window shows it
K_NAMES = {"2pi": "q = 2π/λ", "inverse": "q = 1/λ", "pi": "q = π/λ"}


@dataclasses.dataclass
class MapSource:
    """A map offered: an image window of the workspace (``window``), or an image read from a file."""

    dataset: ImageData
    window: object | None = None  # the ImageWindow

    def shown_channel(self) -> str | None:
        """The name of the channel its window shows (None: a file)."""
        if self.window is None:
            return None
        index = self.window.combo_channel.currentIndex()
        channels = self.dataset.channels
        return channels[index].name if 0 <= index < len(channels) else None


def default_signal(source: MapSource) -> str:
    """The signal of a map at first: the channel its window shows when it is the dI/dV, else its dI/dV channel, else
    the channel shown (a file: its first)."""
    shown = source.shown_channel()
    if shown is not None and didv_map_channel([c for c in source.dataset.channels if c.name == shown]):
        return shown
    return didv_map_channel(source.dataset.channels) or shown or source.dataset.channels[0].name


def map_data(source: MapSource, name: str, direction: str = "forward", processed: bool = True) -> np.ndarray:
    """The map of the channel ``name`` of ``source``, in ``direction`` ("forward", "backward", "average"; a channel
    of one direction: that one) — with the processing of its window when ``processed``."""
    channels = source.dataset.channels
    same = [k for k, c in enumerate(channels) if c.name == name]
    if not same:
        raise ValueError(f"{source.dataset.name} has no channel {name!r}")
    by_direction = {channels[k].direction: k for k in same}

    def data(k: int) -> np.ndarray:
        if processed and source.window is not None:
            return np.asarray(source.window.processed_data(k), dtype=float)
        return np.asarray(channels[k].data, dtype=float)

    if direction == "average" and "forward" in by_direction and "backward" in by_direction:
        return nanmean(np.stack([data(by_direction["forward"]), data(by_direction["backward"])]), axis=0)
    return data(by_direction.get(direction, same[0]))


def stack_name(names: list[str]) -> str:
    """A name for the stack of maps: what their names have in common (without the numbers at its end)."""
    stems = [Path(n).stem for n in names]
    common = stems[0] if stems else ""
    for stem in stems[1:]:
        while common and not stem.startswith(common):
            common = common[:-1]
    common = re.sub(r"[\s_\-=.+]+$", "", re.sub(r"[+\-]?\d*\.?\d*$", "", common)).strip()
    return f"{common} (QPI maps)" if len(common) >= 3 else f"QPI maps ({len(names)} maps)"


class QPIStackDialog(QtWidgets.QDialog, BrowserFollower):
    """The maps of a QPI stack (see the module's description); :attr:`result` holds the stack after Make stack, also
    sent by :attr:`made`."""

    made = QtCore.Signal(object)  # GridData: the stack of Make stack

    def __init__(self, images: list, grids: list | None = None, active=None, paths: list[Path] | None = None,
                 listed: list[Path] | None = None, select: Callable[[list[Path]], None] | None = None, parent=None,
                 store: QtCore.QSettings | None = None):
        """``images``: the image windows of the workspace; ``grids``: its grid spectroscopy windows; ``active``: the
        active window (a grid: chosen at first); ``paths``: the files selected in the data browser, ``listed``: its
        files (Auto-select similar files), ``select(paths)``: selects files in it."""
        super().__init__(parent)
        self.setWindowTitle("QPI data analysis")
        self.store = store
        self.grids = list(grids or [])
        self.sources: list[MapSource] = []
        self.result: GridData | None = None
        self._skipped = ""
        value = (lambda key, default, kind=str: store.value(f"qpi/{key}", default, type=kind)) if store \
            else (lambda key, default, kind=str: default)

        intro = QtWidgets.QLabel(
            "dI/dV maps measured one bias at a time become one stack against x, y and the energy — the bias of each "
            "map from its header —, or the maps of a grid spectroscopy.  The QPI window shows it with a line cut "
            "(the dispersion); its Fourier transform gives the QPI against qx, qy and the energy.  The files selected "
            "in the data browser are listed as you select them (Ctrl / Shift + click to add more).")
        intro.setWordWrap(True)
        self.radio_maps = QtWidgets.QRadioButton("dI/dV maps, one per bias")
        self.radio_maps.setToolTip("Image windows of the workspace (each a map at one bias) and image files added")
        self.radio_grid = QtWidgets.QRadioButton("A grid spectroscopy:")
        self.radio_grid.setToolTip("The maps of a grid spectroscopy window (CITS) at every sweep value")
        self.combo_grid = QtWidgets.QComboBox()
        self.combo_grid.addItems([g.dataset.name for g in self.grids])
        sources = QtWidgets.QHBoxLayout()
        sources.addWidget(self.radio_maps)
        sources.addSpacing(20)
        sources.addWidget(self.radio_grid)
        sources.addWidget(self.combo_grid, 1)
        for widget in (self.radio_maps, self.radio_grid, self.combo_grid):  # (no grid open: the maps only)
            widget.setVisible(bool(self.grids))

        # -- the maps
        maps_page = QtWidgets.QWidget()
        self.table = QtWidgets.QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(22)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setToolTip("Tick the maps of the stack; choose a map's signal; double-click a bias to type it (mV)")
        self.btn_all = QtWidgets.QPushButton("Tick all")
        self.btn_none = QtWidgets.QPushButton("Untick all")
        buttons_row = QtWidgets.QHBoxLayout()
        buttons_row.addWidget(self._init_follow(paths, listed, select, "bias"))
        buttons_row.addStretch(1)
        for button in (self.btn_all, self.btn_none):
            buttons_row.addWidget(button)
        self.combo_direction = QtWidgets.QComboBox()
        self.combo_direction.addItems(list(DIRECTIONS))
        self.combo_direction.setCurrentText(value("direction", DIRECTIONS[0]))
        self.combo_direction.setToolTip("Maps measured in both scan directions: the forward one, the backward one or "
                                        "the average of both")
        self.check_processed = QtWidgets.QCheckBox("With the processing of each window (as shown)")
        self.check_processed.setChecked(bool(value("processed", True, bool)))
        self.check_processed.setToolTip("The maps of image windows with their processing (plane, flatten, "
                                        "filters...); off: as measured")
        options = QtWidgets.QHBoxLayout()
        options.addWidget(QtWidgets.QLabel("Scan direction:"))
        options.addWidget(self.combo_direction)
        options.addSpacing(16)
        options.addWidget(self.check_processed)
        options.addStretch(1)
        maps_layout = QtWidgets.QVBoxLayout(maps_page)
        maps_layout.setContentsMargins(0, 0, 0, 0)
        maps_layout.addWidget(self.table, 1)
        maps_layout.addLayout(buttons_row)
        maps_layout.addLayout(options)

        # -- a grid
        grid_page = QtWidgets.QWidget()
        self.combo_grid_signal = QtWidgets.QComboBox()
        self.combo_grid_signal.setToolTip(f"{SHOWN}: the signal of the grid window with its normalisation, derivative "
                                          "and the processing of its maps; or a channel as measured")
        self.label_grid = QtWidgets.QLabel()
        self.label_grid.setWordWrap(True)
        grid_form = QtWidgets.QFormLayout(grid_page)
        grid_form.addRow("Signal:", self.combo_grid_signal)
        grid_form.addRow(self.label_grid)
        self.pages = QtWidgets.QStackedWidget()
        self.pages.addWidget(maps_page)
        self.pages.addWidget(grid_page)

        # -- the stack
        self.combo_energy = QtWidgets.QComboBox()
        for key, (name, *_rest) in ENERGY_AXES.items():
            self.combo_energy.addItem(name, key)
        energy = value("energy", "sample")
        self.combo_energy.setCurrentIndex(max(0, list(ENERGY_AXES).index(energy) if energy in ENERGY_AXES else 0))
        self.combo_energy.setToolTip("The energy axis of the stack: E − E_F = e·V when the bias is applied to the "
                                     "sample (the usual case), −e·V when it is applied to the tip; or the bias itself")
        self.edit_name = QtWidgets.QLineEdit()
        form = QtWidgets.QFormLayout()
        form.addRow("Energy axis:", self.combo_energy)
        form.addRow("Name:", self.edit_name)
        self.label_summary = QtWidgets.QLabel()
        self.label_summary.setWordWrap(True)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setText("Make stack")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addLayout(sources)
        layout.addWidget(self.pages, 1)
        layout.addLayout(form)
        layout.addWidget(self.label_summary)
        layout.addWidget(buttons)

        self.radio_maps.toggled.connect(self._source_changed)
        self.combo_grid.currentIndexChanged.connect(self._grid_changed)
        self.combo_grid_signal.currentIndexChanged.connect(self._summarise)
        self.btn_all.clicked.connect(lambda: self._tick_all(True))
        self.btn_none.clicked.connect(lambda: self._tick_all(False))
        self.table.itemChanged.connect(lambda *_args: self._summarise())

        self.add_sources([MapSource(w.dataset, w) for w in images])
        if self.chosen:
            self.show_files(self.wanted_paths())
        if active is not None and active in self.grids:
            self.combo_grid.setCurrentIndex(self.grids.index(active))
            self.radio_grid.setChecked(True)
        else:
            self.radio_maps.setChecked(True)
        self._grid_changed()
        self._source_changed()
        self.resize(900, 560)

    # ------------------------------------------------------------------ the maps
    def add_sources(self, sources: list[MapSource]) -> None:
        """More maps in the table, sorted by bias (those without one last); those with a dI/dV channel ticked (none
        has one: all ticked)."""
        open_files = {Path(t.dataset.source_path) for t in self.sources if t.window is not None}
        sources = [s for s in sources if s.dataset.channels and not any(s.dataset is t.dataset for t in self.sources)
                   and not (s.window is None and Path(s.dataset.source_path) in open_files)]  # (open: its window)
        if not sources:
            return
        sources.sort(key=lambda s: (map_bias(s.dataset)[0] is None, map_bias(s.dataset)[0] or 0.0))
        tick_all = not any(didv_map_channel(s.dataset.channels) for s in sources)
        # a map whose Lawler–Fujita corrected image is listed too: the corrected one only (not both, averaged)
        corrected = {s.dataset.name[:-len(LAWLER_FUJITA_SUFFIX)] for s in [*self.sources, *sources]
                     if s.dataset.name.endswith(LAWLER_FUJITA_SUFFIX)}
        self.table.blockSignals(True)
        for row, source in enumerate(self.sources):
            if source.dataset.name in corrected:
                self.table.item(row, 0).setCheckState(QtCore.Qt.CheckState.Unchecked)
        for source in sources:
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.sources.append(source)
            ds = source.dataset
            use = QtWidgets.QTableWidgetItem()
            use.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
            ticked = (tick_all or didv_map_channel(ds.channels) is not None) and ds.name not in corrected
            use.setCheckState(QtCore.Qt.CheckState.Checked if ticked else QtCore.Qt.CheckState.Unchecked)
            name = QtWidgets.QTableWidgetItem(ds.name + ("" if source.window is not None else "  (file)"))
            name.setToolTip(str(ds.source_path))
            combo = QtWidgets.QComboBox()
            combo.addItems(list(dict.fromkeys(c.name for c in ds.channels)))
            combo.setCurrentText(default_signal(source))
            combo.currentIndexChanged.connect(lambda *_args: self._summarise())
            bias, found = map_bias(ds)
            bias_item = QtWidgets.QTableWidgetItem(f"{bias * 1e3:.6g}" if bias is not None else "")
            bias_item.setToolTip("The bias of the map in mV (double-click to type it)")
            rows, cols = ds.channels[0].data.shape[:2]
            size = (f"{cols}×{rows} px, {format_quantity(ds.x_size, ds.xy_unit, 3)} × "
                    f"{format_quantity(ds.y_size, ds.xy_unit, 3)}" if ds.x_size > 0 and ds.y_size > 0 and not ds.axes
                    else f"{cols}×{rows} px")
            cells = {0: use, 1: name, 3: bias_item, 4: QtWidgets.QTableWidgetItem(found or "type it"),
                     5: QtWidgets.QTableWidgetItem(size)}
            for column, item in cells.items():
                if column in (1, 4, 5):
                    item.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsSelectable)
                self.table.setItem(row, column, item)
            self.table.setCellWidget(row, 2, combo)
        self.table.blockSignals(False)
        self.table.resizeColumnsToContents()
        self._summarise()

    def _tick_all(self, on: bool) -> None:
        self.table.blockSignals(True)
        for row in range(self.table.rowCount()):
            self.table.item(row, 0).setCheckState(QtCore.Qt.CheckState.Checked if on else QtCore.Qt.CheckState.Unchecked)
        self.table.blockSignals(False)
        self._summarise()

    def file_paths(self) -> list[Path]:
        """The files listed (the maps not of a window)."""
        return list(dict.fromkeys(Path(s.dataset.source_path) for s in self.sources if s.window is None))

    def show_files(self, paths: list[Path]) -> None:
        """The files of the browser listed (every image of each): those no longer selected out — their rows
        removed —, the new ones in."""
        wanted = [Path(p) for p in paths]
        keep = set(wanted)
        self.table.blockSignals(True)
        for row in range(len(self.sources) - 1, -1, -1):
            source = self.sources[row]
            if source.window is None and Path(source.dataset.source_path) not in keep:
                self.table.removeRow(row)
                del self.sources[row]
        self.table.blockSignals(False)
        images = self.images_of(wanted)
        self._skipped = self.skipped_text(wanted)
        self.add_sources([MapSource(image) for found in images.values() if not isinstance(found, str)
                          for image in found])
        self._summarise()

    def ticked_rows(self) -> list[int]:
        return [row for row in range(self.table.rowCount())
                if self.table.item(row, 0).checkState() == QtCore.Qt.CheckState.Checked]

    def row_bias(self, row: int) -> float | None:
        """The bias of the map of ``row`` (V), as typed in mV; None without one."""
        text = self.table.item(row, 3).text().strip().replace(",", ".")
        try:
            value = float(text) * 1e-3
        except ValueError:
            return None
        return value if math.isfinite(value) else None

    def row_signal(self, row: int) -> str:
        return self.table.cellWidget(row, 2).currentText()

    # ------------------------------------------------------------------ a grid
    def grid(self):
        index = self.combo_grid.currentIndex()
        return self.grids[index] if 0 <= index < len(self.grids) else None

    def _grid_changed(self, *_args) -> None:
        grid = self.grid()
        self.combo_grid_signal.blockSignals(True)
        self.combo_grid_signal.clear()
        if grid is not None:
            self.combo_grid_signal.addItem(f"{SHOWN}: {grid.label()}", SHOWN)
            names = list(dict.fromkeys(c.name for c in grid.dataset.channels))
            for name in names:
                self.combo_grid_signal.addItem(name, name)
            shown = grid.combo_channel.currentText()
            didv = didv_map_channel(grid.dataset.channels)
            if didv is not None and didv != shown:
                self.combo_grid_signal.setCurrentIndex(1 + names.index(didv))
        self.combo_grid_signal.blockSignals(False)
        self._summarise()

    def _source_changed(self, *_args) -> None:
        maps = self.radio_maps.isChecked()
        self.pages.setCurrentIndex(0 if maps else 1)
        self.combo_grid.setEnabled(not maps)
        self._summarise()

    def _summarise(self, *_args) -> None:
        """What the stack will be (a summary line), and its name when not typed."""
        if self.radio_maps.isChecked():
            rows = self.ticked_rows()
            biases = [b for b in (self.row_bias(r) for r in rows) if b is not None]
            text = f"{len(rows)} map(s) ticked"
            if biases:
                text += f", bias {format_quantity(min(biases), 'V', 4)} … {format_quantity(max(biases), 'V', 4)}"
            if len(biases) < len(rows):
                text += f" — {len(rows) - len(biases)} without a bias: type it in"
            signals = Counter(self.row_signal(r) for r in rows)
            if len(signals) > 1:
                text += f" — signals: {', '.join(signals)}"
            if getattr(self, "_skipped", ""):
                text += f" — <span style='color:#a05000'>{self._skipped}</span>"
            if not self.sources:
                text = ("Select the dI/dV maps in the data browser (one file per bias; Ctrl / Shift + click several, or "
                        "one with Auto-select similar files)")
            self.label_summary.setText(text)
            name = stack_name([self.sources[r].dataset.name for r in rows]) if rows else ""
        else:
            grid = self.grid()
            if grid is None:
                self.label_summary.setText("")
                return
            rows, cols, n = grid.dataset.shape
            sweep = grid.dataset.sweep
            self.label_grid.setText(f"{cols}×{rows} points, {n} maps: {sweep.name} "
                                    f"{format_quantity(float(np.nanmin(grid.v)), sweep.unit, 4)} … "
                                    f"{format_quantity(float(np.nanmax(grid.v)), sweep.unit, 4)}")
            self.label_summary.setText(f"The {n} maps of {grid.dataset.name}")
            name = f"{grid.dataset.name} (QPI maps)"
        if not self.edit_name.isModified():
            self.edit_name.setText(name)

    # ------------------------------------------------------------------ the stack
    def energy(self) -> str:
        return self.combo_energy.currentData()

    def make_stack(self) -> GridData:
        """The stack of the maps chosen (ValueError if they cannot make one)."""
        name = self.edit_name.text().strip() or None
        if self.radio_grid.isChecked():
            grid = self.grid()
            if grid is None:
                raise ValueError("Choose a grid spectroscopy window")
            return self._grid_stack(grid, name)
        rows = self.ticked_rows()
        if len(rows) < 2:
            raise ValueError("Tick at least two dI/dV maps")
        direction = self.combo_direction.currentText().lower()
        processed = self.check_processed.isChecked()
        maps, biases, frames, units = [], [], [], []
        for row in rows:
            source, signal = self.sources[row], self.row_signal(row)
            maps.append(map_data(source, signal, direction, processed))
            biases.append(self.row_bias(row))
            frames.append(source.dataset)
            units.append(next(c.unit for c in source.dataset.channels if c.name == signal))
        if len({parse_unit(u)[1] for u in units}) > 1:
            raise ValueError(f"The signals of the maps are in different units ({', '.join(dict.fromkeys(units))}): "
                             "choose one signal for all")
        signal = Counter(self.row_signal(r) for r in rows).most_common(1)[0][0]
        unit = Counter(units).most_common(1)[0][0]
        # the topography recorded with each map, when every map has one: the reference of a drift correction
        topographies = [topography_channel(self.sources[r].dataset) for r in rows]
        extra = []
        if all(t is not None for t in topographies):
            extra.append((topographies[0].name, topographies[0].unit,
                          [map_data(self.sources[r], t.name, direction, processed)
                           for r, t in zip(rows, topographies)]))
        stack = map_stack(maps, biases, frames, (signal, unit), self.energy(), name or stack_name(
            [f.name for f in frames]), extra=extra)
        notes = []
        if processed and any(self.sources[r].window is not None and self.sources[r].window.history for r in rows):
            notes.append("the maps with the processing of their windows")
        if direction == "average":
            notes.append("average of the forward and backward scans")
        if notes:
            stack.info["Processing"] = "; ".join(notes)
        return stack

    def _grid_stack(self, grid, name: str | None) -> GridData:
        choice = self.combo_grid_signal.currentData()
        if choice == SHOWN:
            cube = grid.cube()
            if grid.history:
                cube = np.stack([grid.processed_map(k) for k in range(cube.shape[2])], axis=2)
            return grid_stack(grid.dataset, cube, grid.v, (grid.label(), grid.unit()), self.energy(), name,
                              grid.processing_text())
        channels = [c for c in grid.dataset.channels if c.name == choice]
        by_direction = {c.direction: c for c in channels}
        direction = self.combo_direction.currentText().lower()
        if direction == "average" and "forward" in by_direction and "backward" in by_direction:
            data = nanmean(np.stack([by_direction["forward"].data, by_direction["backward"].data]), axis=0)
        else:
            data = by_direction.get(direction, channels[0]).data
        # (the bias as the grid's window shows it: Bias auto offset correction, if on)
        sweep = np.asarray(grid.dataset.sweep.values, dtype=float) - grid.x_offset()
        return grid_stack(grid.dataset, np.asarray(data, dtype=float), sweep, (choice, channels[0].unit),
                          self.energy(), name, grid.x_offset_text() if grid.x_offset() else "")

    def accept(self) -> None:
        """Make stack: the stack (kept in :attr:`result`, sent by :attr:`made`), the window closed; a message (the
        window stays) if the maps cannot make one."""
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            self.result = self.make_stack()
        except ValueError as exc:
            QtWidgets.QApplication.restoreOverrideCursor()
            QtWidgets.QMessageBox.information(self, "QPI data analysis", str(exc))
            return
        QtWidgets.QApplication.restoreOverrideCursor()
        if self.store is not None:
            self.store.setValue("qpi/energy", self.energy())
            self.store.setValue("qpi/direction", self.combo_direction.currentText())
            self.store.setValue("qpi/processed", self.check_processed.isChecked())
        super().accept()
        self.made.emit(self.result)


class QPITransformDialog(QtWidgets.QDialog):
    """The settings of the Fourier transform of the maps of a stack (:class:`~yispm.processing.qpi.QPISettings`),
    those of the last time at first."""

    def __init__(self, settings: QPISettings | None = None, store: QtCore.QSettings | None = None, parent=None,
                 step: tuple[tuple[float, float], str] | None = None, title: str = "Fourier transform (QPI)",
                 axis: str = "energy"):
        """``step``: the pixel size of the maps (along Y, along X) and its unit (:func:`.qpi.pixel_step`): the q range
        of the whole transform shown beside *Keep |q| up to*; ``axis``: what the maps are stacked against (the energy,
        the gate voltage)."""
        super().__init__(parent)
        self.setWindowTitle(title)
        self.store = store
        self.step = step
        if settings is None:
            settings = self.stored() or QPISettings()

        what = "the QPI stack" if axis == "energy" else "the stack in q-space"
        intro = QtWidgets.QLabel("Each map of the stack is prepared (normalised, its background subtracted), "
                                 f"windowed and Fourier transformed; the transforms make {what} against qx, qy "
                                 f"and the {axis}.")
        intro.setWordWrap(True)

        def combo(items: dict, tooltip: str = "") -> QtWidgets.QComboBox:
            box = QtWidgets.QComboBox()
            for key, value in items.items():
                name, text = (value, "") if isinstance(value, str) else (value[0], value[1] if len(value) > 1
                                                                                  and isinstance(value[1], str) else "")
                box.addItem(name, key)
                if text:
                    box.setItemData(box.count() - 1, text, QtCore.Qt.ItemDataRole.ToolTipRole)
            box.setToolTip(tooltip)
            return box

        self.combo_background = combo(BACKGROUNDS, "Subtracted from each map before its transform")
        self.combo_normalise = combo(MAP_NORMALISATIONS, "Each map normalised before its transform")
        self.combo_window = combo({k: v for k, v in FFT_WINDOWS.items() if k != "ellipse"},
                                  "The window over each map: its edges brought to 0 (no cross at q = 0 from the "
                                  "jump between opposite edges); Rectangle: none")
        self.combo_window.setItemText(0, "Rectangle (none)")
        self.combo_padding = QtWidgets.QComboBox()
        for factor in PADDINGS:
            self.combo_padding.addItem("None" if factor == 1 else f"×{factor}", factor)
        self.combo_padding.setToolTip("Zero padding: each map in a frame this many times larger — finer q steps "
                                      "(interpolated, no more resolution)")
        self.combo_quantity = combo(QUANTITIES)
        self.combo_scale = combo(SCALES, "How the amplitudes are stored: as they are, their square root or their "
                                         "logarithm (weak features brought up)")
        self.spin_centre = QtWidgets.QDoubleSpinBox()
        self.spin_centre.setRange(0.0, 100.0)
        self.spin_centre.setDecimals(1)
        self.spin_centre.setSuffix(" px")
        self.spin_centre.setSpecialValueText("Off")
        self.spin_centre.setToolTip("The disc of this radius (q pixels) around q = 0 set to 0: the large "
                                    "long-wavelength part out of the colour scale")
        self.spin_smooth = QtWidgets.QDoubleSpinBox()
        self.spin_smooth.setRange(0.0, 20.0)
        self.spin_smooth.setDecimals(2)
        self.spin_smooth.setSingleStep(0.25)
        self.spin_smooth.setSuffix(" px")
        self.spin_smooth.setSpecialValueText("Off")
        self.spin_smooth.setToolTip("Gaussian smoothing of each transform: σ in q pixels")
        self.combo_symmetry = combo(SYMMETRIES, "Each transform averaged over the rotations about q = 0 (and mirrors) "
                                                "of the lattice's symmetry")
        self.spin_mirror = QtWidgets.QDoubleSpinBox()
        self.spin_mirror.setRange(-180.0, 180.0)
        self.spin_mirror.setDecimals(1)
        self.spin_mirror.setSuffix("°")
        self.spin_mirror.setToolTip("The mirror line, counter-clockwise from qx (e.g. along a Bragg peak)")
        self.combo_k = combo(K_NAMES, "The convention of q")
        self.combo_unit = QtWidgets.QComboBox()
        for unit in Q_UNITS:
            self.combo_unit.addItem(f"1/{unit}", unit)
        self.combo_unit.setToolTip("The unit of q (maps without a size: 1/pixel)")
        q_row = QtWidgets.QHBoxLayout()
        q_row.addWidget(self.combo_k)
        q_row.addWidget(self.combo_unit)
        self.spin_qmax = QtWidgets.QDoubleSpinBox()
        self.spin_qmax.setRange(0.0, 1000.0)
        self.spin_qmax.setDecimals(3)
        self.spin_qmax.setSingleStep(0.05)
        self.spin_qmax.setSpecialValueText("Off")
        self.spin_qmax.setToolTip("Only the part of each transform with |qx| and |qy| up to this value is kept (the "
                                  "QPI usually lies well inside the whole transform); Off: the whole transform")
        self.label_limits = QtWidgets.QLabel()
        qmax_row = QtWidgets.QHBoxLayout()
        qmax_row.addWidget(self.spin_qmax)
        qmax_row.addWidget(self.label_limits, 1)
        mirror_row = QtWidgets.QHBoxLayout()
        mirror_row.addWidget(self.combo_symmetry, 1)
        mirror_row.addWidget(QtWidgets.QLabel("mirror line at"))
        mirror_row.addWidget(self.spin_mirror)

        form = QtWidgets.QFormLayout()
        form.addRow("Normalise each map:", self.combo_normalise)
        form.addRow("Background:", self.combo_background)
        form.addRow("Window:", self.combo_window)
        form.addRow("Zero padding:", self.combo_padding)
        form.addRow("Quantity:", self.combo_quantity)
        form.addRow("Remove the centre:", self.spin_centre)
        form.addRow("Symmetrize:", mirror_row)
        form.addRow("Smoothing:", self.spin_smooth)
        form.addRow("Scale:", self.combo_scale)
        form.addRow("q:", q_row)
        form.addRow("Keep |q| up to:", qmax_row)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel
                                             | QtWidgets.QDialogButtonBox.StandardButton.RestoreDefaults)
        buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setText("Transform")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QtWidgets.QDialogButtonBox.StandardButton.RestoreDefaults).clicked.connect(
            lambda: self.set_settings(QPISettings()))
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addLayout(form)
        layout.addWidget(buttons)
        self.combo_symmetry.currentIndexChanged.connect(self._symmetry_changed)
        self.combo_k.currentIndexChanged.connect(self._show_limits)
        self.combo_unit.currentIndexChanged.connect(self._show_limits)
        self.set_settings(settings)

    def stored(self) -> QPISettings | None:
        """The settings of the last transform, None the first time."""
        text = self.store.value("qpi/transform", "") if self.store is not None else ""
        try:
            return QPISettings.from_dict(json.loads(text)).checked() if text else None
        except (ValueError, TypeError):
            return None

    def set_settings(self, settings: QPISettings) -> None:
        for box, value in ((self.combo_background, settings.background), (self.combo_normalise, settings.normalise),
                           (self.combo_window, settings.window), (self.combo_padding, int(settings.padding)),
                           (self.combo_quantity, settings.quantity), (self.combo_scale, settings.scale),
                           (self.combo_symmetry, settings.symmetry), (self.combo_k, settings.k),
                           (self.combo_unit, settings.q_unit)):
            index = box.findData(value)
            box.setCurrentIndex(max(index, 0))
        self.spin_centre.setValue(settings.centre)
        self.spin_smooth.setValue(settings.smooth)
        self.spin_mirror.setValue(settings.mirror_angle)
        self.spin_qmax.setValue(settings.q_max)
        self._symmetry_changed()
        self._show_limits()

    def _symmetry_changed(self, *_args) -> None:
        self.spin_mirror.setEnabled(SYMMETRIES[self.combo_symmetry.currentData()][2])

    def _show_limits(self, *_args) -> None:
        """The unit of *Keep |q| up to* and the q range of the whole transform (the maps' Nyquist limit)."""
        if self.step is None:
            self.spin_qmax.setSuffix(f" {self.combo_unit.currentText()}")
            self.label_limits.setText("")
            return
        (q_y, q_x), unit = q_limits(*self.step, self.combo_k.currentData(), self.combo_unit.currentData())
        self.spin_qmax.setSuffix(f" {unit}")
        whole = f"±{q_x:.3g}" if math.isclose(q_x, q_y, rel_tol=1e-3) else f"qx ±{q_x:.3g}, qy ±{q_y:.3g}"
        self.label_limits.setText(f"(the whole transform: {whole} {unit})")

    def settings(self) -> QPISettings:
        return QPISettings(background=self.combo_background.currentData(), normalise=self.combo_normalise.currentData(),
                           window=self.combo_window.currentData(), padding=int(self.combo_padding.currentData()),
                           quantity=self.combo_quantity.currentData(), scale=self.combo_scale.currentData(),
                           centre=self.spin_centre.value(), smooth=self.spin_smooth.value(),
                           symmetry=self.combo_symmetry.currentData(), mirror_angle=self.spin_mirror.value(),
                           k=self.combo_k.currentData(), q_unit=self.combo_unit.currentData(),
                           q_max=self.spin_qmax.value()).checked()

    def accept(self) -> None:
        if self.store is not None:
            self.store.setValue("qpi/transform", json.dumps(self.settings().to_dict()))
        super().accept()
