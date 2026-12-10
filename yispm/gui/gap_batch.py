# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Advanced process ▸ Superconducting gap ▸ Multiple curve fit and Kondo resonance ▸ Multiple curve fit (user's wish):
several curves of the windows open in the workspace fitted by the same sequence as a Superconducting gap fit window,
or as a Kondo fit window.

:class:`MultipleCurveFitDialog` lists the curves of the data windows open in the workspace — the curves plotted in the
windows of curves, the spectrum cut (at the cursor) of line and gate maps, the spectrum of grids —, each to tick, and
(user's wish) the files selected in the data browsers and not open in a window — one channel of each, followed as the
selection changes: the files selected later are added, ticked (:class:`FileCurve`).  The
fit is that of an open fit window of its kind (:data:`KINDS`: "gap" or "kondo"; its
:meth:`.spectroscopy_fit.SpectroscopyFitDialog.recipe`: model, temperature, tip, lock-in, background, range, the
parameters' values, those fixed, their bounds, the weighting, the fit control and the best fit's settings), chosen
among those open, or set up on the first curve ticked.  For each curve the same sequence (:func:`.gap.fit_curves`):
the starting values (found from the curve, the fit window's, or the previous curve's result), the range (the fit
window's, or ± k·Δ about the curve's gap / ± k·HWHM about its resonance), then Fit until converged or the best fit.
The results: a table (each parameter with its error, the range, the background, R², χ²/σ², the status), the fits
drawn on the windows' graphs, *Copy table*, and a window of every parameter against the curve number or a number in
the names (e.g. Δ against the temperature of a series of files, the width of a Kondo resonance against the field).
"""

from __future__ import annotations

import dataclasses
import html
import math
import re
from pathlib import Path
from typing import Callable

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import Axis, Channel, SpectrumData
from ..core.units import format_quantity
from ..processing.gap import BACKGROUNDS, GAP_MODELS, SEQUENCES, STARTS, TIPS, CurveResult, GapRecipe, fit_curves
from ..processing.kondo import BACKGROUNDS as KONDO_BACKGROUNDS
from ..processing.kondo import KONDO_MODELS
from ..io import load_file
from ..processing.nonlinear import parameter_unit
from ..processing.spectra import didv_channel_names
from .fit_tools import fill_table, log_axes, number, results_table, standing_out, table_text, to_view

NUMBER = re.compile(r"[-+]?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?")
AXES = {"number": "Parameters against the curve number", "name": "Parameters against a number in the names"}


@dataclasses.dataclass(frozen=True)
class BatchKind:
    """A kind of Multiple curve fit: the fit window whose settings it uses (``fit_window``, e.g. "Kondo fit"), the
    feature and its scale (the ranges ± k·``scale`` about each curve's ``feature``), the models and backgrounds of the
    fit (their names), its settings in a few lines (``describe(recipe, x unit)``), where its settings are kept
    (``store``) and an example of its window of parameters (``example``)."""

    key: str
    fit_window: str
    feature: str
    scale: str
    models: dict
    backgrounds: dict
    describe: Callable
    store: str
    example: str

    def ranges(self) -> dict[str, str]:
        return {"recipe": "The range of the fit window", "gap": f"± k·{self.scale} about each curve's {self.feature}"}


@dataclasses.dataclass
class CurveSource:
    """A curve of a window of the workspace: the window's title, the window, its graph, the curve's name and its
    place among the graph's curves.  ``cut``: the spectrum cut of a line or gate map (its only curve, named by the
    graph's title, which follows the cursor)."""

    title: str
    window: QtWidgets.QWidget
    plot: pg.PlotWidget
    name: str
    index: int
    cut: bool = False

    @property
    def label(self) -> str:
        return f"{self.title}: {self.name}"

    def current_label(self) -> str:
        """The label now (a cut: at the cursor's place now)."""
        if self.cut:
            try:
                return f"{self.title}: {_cut_name(self.plot) or self.name}"
            except RuntimeError:
                pass
        return self.label

    def key(self) -> tuple:
        return (id(self.window), self.index) if self.cut else (id(self.window), self.name)

    def data(self) -> tuple[np.ndarray, np.ndarray, str]:
        """(x, y, unit) of the curve as plotted now (RuntimeError: the window was closed; LookupError: the curve is
        no longer plotted — e.g. unticked in its window: never another curve in its place)."""
        curves = self.window.plotted_curves(self.plot)
        names = [c[0] for c in curves]
        if self.cut:
            k = self.index if self.index < len(curves) else None
        else:
            k = names.index(self.name) if self.name in names else None
        if k is None:
            raise LookupError(f"{self.label}: no longer plotted")
        _name, x, y, unit = curves[k]
        return np.asarray(x, dtype=float), np.asarray(y, dtype=float), unit


@dataclasses.dataclass
class FileCurve(CurveSource):
    """A curve of a file selected in the data browser and not open in a window (user's wish: those are listed too):
    its channel ``name`` (index ``index``) of the file's ``dataset``, as read from the file (no window: none of a
    window's processing)."""

    path: Path | None = None
    dataset: SpectrumData | None = None

    def key(self) -> tuple:
        return ("file", str(self.path), self.name)

    def data(self) -> tuple[np.ndarray, np.ndarray, str]:
        channel = next((c for c in self.dataset.channels if c.label == self.name), None)
        if channel is None:
            raise LookupError(f"{self.label}: no such channel")
        x = channel.x if channel.x is not None else self.dataset.x.values
        return np.asarray(x, dtype=float), np.asarray(channel.data, dtype=float), channel.unit


BROWSER_GROUP = "Files selected in the data browser"
MAX_BROWSER_FILES = 300  # (the files selected at most read: a whole folder selected by mistake stays quick)


def file_curves(datasets: list[tuple[Path, SpectrumData]], channel: str) -> list[FileCurve]:
    """The curve of the channel ``channel`` (its label, e.g. "LI Demod 1 X") of each file that has it (path, its first
    spectrum)."""
    out = []
    for path, dataset in datasets:
        k = next((k for k, c in enumerate(dataset.channels) if c.label == channel), None)
        if k is not None and np.size(dataset.channels[k].data) >= 5:
            out.append(FileCurve(path.name, None, None, channel, k, path=path, dataset=dataset))
    return out


def default_channel(names: list[str], datasets: list[SpectrumData], plotted: list[str]) -> str:
    """The channel of the browser's files fitted at first: a dI/dV signal plotted in the windows (e.g. the LI Demod 1 X
    fitted there), else the most likely dI/dV signal of the files, else one plotted in the windows, else the first."""
    channels = [c for d in datasets for c in d.channels]
    didv = [label for name in didv_channel_names(channels) for label in dict.fromkeys(c.label for c in channels
                                                                                    if c.name == name)]
    for choices in ([n for n in plotted if n in didv], didv, [n for n in plotted if n in names]):
        if choices:
            return choices[0]
    return names[0] if names else ""


def _cut_name(plot: pg.PlotWidget) -> str:
    return re.sub("<[^>]+>", "", plot.getPlotItem().titleLabel.text or "")


def curve_sources(windows: list[tuple[str, QtWidgets.QWidget, pg.PlotWidget]]) -> list[CurveSource]:
    """The curves of the windows (title, window, graph): those plotted; a line or gate map's spectrum cut named by
    its graph's title (e.g. "At Gate = 0 V")."""
    out = []
    for title, window, plot in windows:
        try:
            curves = window.plotted_curves(plot)
            cut = hasattr(window, "displayed_spectra")
            cut_name = _cut_name(plot) if cut else ""
        except RuntimeError:  # (closed meanwhile)
            continue
        for k, (name, x, _y, _unit) in enumerate(curves):
            if len(x) >= 5:
                out.append(CurveSource(title, window, plot, cut_name or name, k, cut))
    return out


def numbers_in_names(names: list[str]) -> np.ndarray | None:
    """The first number of the names that changes from one name to another (e.g. the temperatures of
    "gap_1.5K_001.dat", "gap_1.5K_002.dat", "gap_3K_003.dat": 1.5, 1.5, 3 — not the counter after them), None
    without such a number."""
    found = [[float(m.replace(",", ".")) for m in NUMBER.findall(re.sub(r"\.[A-Za-z]\w{0,4}\b", " ", n))]
             for n in names]
    if len(names) < 2 or not found or any(len(f) != len(found[0]) for f in found):
        return None
    for position in range(len(found[0])):
        values = np.array([f[position] for f in found])
        if len(np.unique(values)) > 1:
            return values
    return None


class MultipleCurveFitDialog(QtWidgets.QDialog):
    """Multiple curve fit (see the module's description) of a ``kind`` of :data:`KINDS` ("gap", "kondo").
    ``sources()``: the (title, window, graph) of the data windows of the workspace; ``templates()``: the fit windows
    of the kind open; ``open_template(window, graph)``: one opened on a window (None if it cannot be);
    ``browser_files()``: the files selected in the data browsers; ``open_file(path, channel)``: the window of a file
    opened (its channel plotted; None if it cannot be)."""

    open_dataset = QtCore.Signal(object, dict)  # Create window: (dataset, its display settings)
    status = QtCore.Signal(str)                 # for the main window's status bar

    def __init__(self, sources: Callable[[], list], templates: Callable[[], list], open_template: Callable,
                 parent=None, store: QtCore.QSettings | None = None, kind: str = "gap",
                 browser_files: Callable[[], list] | None = None, open_file: Callable | None = None):
        super().__init__(parent)
        self._sources, self._templates, self._open_template = sources, templates, open_template
        self._browser_files, self._open_file = browser_files, open_file
        self._read: dict[str, tuple[float, SpectrumData | None]] = {}  # file -> (its time, its first spectrum)
        self._seen: set[tuple] = set()  # the curves listed so far (new ones come ticked)
        self.store = store
        self.kind = KINDS[kind]
        fit_window = self.kind.fit_window
        self.setWindowTitle("Multiple Curve Fit" if kind == "gap" else f"Multiple Curve Fit — {fit_window}")
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.WindowType.WindowMinMaxButtonsHint)
        self.entries: list[CurveSource] = []
        self.templates: list = []
        self.results: list[tuple[CurveResult, CurveSource, str]] = []  # (result, its curve, the curve's unit)
        self.recipe: GapRecipe | None = None
        self._overlay: list[tuple[pg.PlotWidget, pg.PlotCurveItem]] = []
        self._watched: set[int] = set()  # the fit windows whose closing is followed
        self._derived_rows: dict[int, list[dict]] = {}  # (each result's derived parameters, with their errors)
        value = (lambda key, default, of=str: store.value(f"{self.kind.store}/{key}", default, type=of)) if store \
            else (lambda key, default, of=str: default)

        # -- the curves
        curves_box = QtWidgets.QGroupBox("Curves of the windows open and of the data browser")
        curves_layout = QtWidgets.QVBoxLayout(curves_box)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderLabels(["Window / curve", "Points"])
        self.tree.setToolTip("Tick the curves to fit (the curves plotted in the windows of curves, the spectrum cut "
                             "of line and gate maps — at their cursor —, the spectrum of grids; and the files "
                             f"selected in the data browser, under “{BROWSER_GROUP}”)")
        self.tree.itemChanged.connect(self._ticked)
        curves_layout.addWidget(self.tree, 1)
        browser_row = QtWidgets.QHBoxLayout()
        self.check_browser = QtWidgets.QCheckBox("Also the files selected in the data browser, channel:")
        self.check_browser.setChecked(value("browser", True, bool))
        self.check_browser.setToolTip("The spectra selected in the data browsers and not open in a window are listed "
                                      "too (one channel of each, as read from the file), and followed: the files "
                                      "selected later are added, ticked")
        self.combo_file_channel = QtWidgets.QComboBox()
        self.combo_file_channel.setToolTip("The channel of the browser's files to fit (at first: the one plotted in "
                                           "the windows, else the dI/dV signal)")
        self.combo_file_channel.setSizeAdjustPolicy(
            QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo_file_channel.setMinimumContentsLength(12)
        self._channel_wanted = value("file_channel", "")  # (the channel chosen last: chosen again when there)
        browser_row.addWidget(self.check_browser)
        browser_row.addWidget(self.combo_file_channel, 1)
        curves_layout.addLayout(browser_row)
        self.check_browser.setVisible(browser_files is not None)
        self.combo_file_channel.setVisible(browser_files is not None)
        self.check_browser.toggled.connect(lambda _on: self.refresh())
        self.combo_file_channel.activated.connect(self._channel_chosen)
        row = QtWidgets.QHBoxLayout()
        for text, tip, slot in (("All", "Tick every curve", lambda: self._tick_all(True)),
                                ("None", "Untick every curve", lambda: self._tick_all(False)),
                                ("Refresh", "The windows and curves of the workspace, and the files selected in "
                                            "the data browser, again", self.refresh)):
            button = QtWidgets.QPushButton(text)
            button.setToolTip(tip)
            button.clicked.connect(slot)
            row.addWidget(button)
        row.addStretch(1)
        curves_layout.addLayout(row)
        self.label_ticked = QtWidgets.QLabel()
        self.label_ticked.setStyleSheet("color: #555;")
        curves_layout.addWidget(self.label_ticked)

        # -- the fit: that of a fit window of its kind
        fit_box = QtWidgets.QGroupBox(f"Fit (the settings of a {fit_window} window)")
        fit_layout = QtWidgets.QVBoxLayout(fit_box)
        self.combo_template = QtWidgets.QComboBox()
        self.combo_template.setToolTip(f"The {fit_window} window whose settings are used for every curve: model, "
                                       "temperature, lock-in, background, range, fixed parameters, bounds, fit "
                                       "control, best fit")
        self.combo_template.currentIndexChanged.connect(self._show_recipe)
        fit_layout.addWidget(self.combo_template)
        self.label_recipe = QtWidgets.QLabel()
        self.label_recipe.setWordWrap(True)
        self.label_recipe.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.label_recipe.setStyleSheet("QLabel { background: #fffbe8; border: 1px solid #e0d5a8; padding: 4px; }")
        fit_layout.addWidget(self.label_recipe)
        row = QtWidgets.QHBoxLayout()
        self.btn_setup = QtWidgets.QPushButton("Set up a fit window on the first curve ticked")
        self.btn_setup.setToolTip(f"Open the {fit_window} of the window of the first curve ticked: choose the "
                                  "model, the temperature, the range... there, then fit the curves here")
        self.btn_setup.clicked.connect(self.set_up_template)
        self.btn_show = QtWidgets.QPushButton("Show it")
        self.btn_show.setToolTip("Bring the fit window chosen to the front (to change its settings)")
        self.btn_show.clicked.connect(self._show_template)
        row.addWidget(self.btn_setup)
        row.addWidget(self.btn_show)
        row.addStretch(1)
        fit_layout.addLayout(row)

        # -- the sequence for each curve
        sequence_box = QtWidgets.QGroupBox("For each curve")
        form = QtWidgets.QFormLayout(sequence_box)
        self.combo_start = self._combo(STARTS, value("start", "initialize"))
        self.combo_start.setToolTip("The starting values: found from each curve (as Initialize), those of the fit "
                                    "window, or the result of the previous curve (a series changing slowly)")
        form.addRow("Starting values:", self.combo_start)
        self.combo_sequence = self._combo(SEQUENCES, value("sequence", "converge"))
        self.combo_sequence.setToolTip("Fit until converged; or the best fit with the fit window's Best Fit settings "
                                       "(ranges, starting values per range, background chosen by BIC)")
        form.addRow("Fit:", self.combo_sequence)
        self.combo_range = self._combo(self.kind.ranges(), value("ranges", "recipe"))
        self.spin_k = QtWidgets.QDoubleSpinBox()
        self.spin_k.setRange(1.0, 50.0)
        self.spin_k.setDecimals(1)
        self.spin_k.setPrefix("± ")
        self.spin_k.setSuffix(f" {self.kind.scale}")
        self.spin_k.setValue(value("k", 4.0 if kind == "gap" else 8.0, float))
        self.spin_k.setToolTip("The range about each curve's gap (its centre and Δ from its coherence peaks)"
                               if kind == "gap" else "The range about each curve's resonance (its position and half "
                                                     "width HWHM from the shape of the curve)")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.combo_range, 1)
        row.addWidget(self.spin_k)
        form.addRow("Range:", row)
        self.combo_sequence.currentIndexChanged.connect(self._update_enabled)
        self.combo_range.currentIndexChanged.connect(self._update_enabled)
        self.btn_run = QtWidgets.QPushButton("Fit the curves ticked")
        self.btn_run.setDefault(True)
        self.btn_run.clicked.connect(lambda: self.run())

        # -- the results
        self.table = results_table()
        self.table.setToolTip("Each curve's fit (SI units; σ: the standard error)")
        self.label_summary = QtWidgets.QLabel()
        self.label_summary.setWordWrap(True)
        self.check_draw = QtWidgets.QCheckBox("Draw the fits on the windows' graphs")
        self.check_draw.setChecked(value("draw", True, bool))
        self.check_draw.toggled.connect(self._draw)
        self.btn_copy = QtWidgets.QPushButton("Copy table")
        self.btn_copy.clicked.connect(self.copy_table)
        self.btn_create = QtWidgets.QToolButton()
        self.btn_create.setText("Create window")
        self.btn_create.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.btn_create.setToolTip("Every parameter (with its error), R² and χ²/σ² against the curve number; the arrow: "
                                   f"against a number of the names ({self.kind.example})")
        menu = QtWidgets.QMenu(self.btn_create)
        for key, text in AXES.items():
            menu.addAction(text, lambda k=key: self.create_window(k))
        self.btn_create.setMenu(menu)
        self.btn_create.clicked.connect(lambda: self.create_window("number"))
        self.btn_close = QtWidgets.QPushButton("Close")
        self.btn_close.clicked.connect(self.close)

        left = QtWidgets.QWidget()
        left_layout = QtWidgets.QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(curves_box, 1)
        right = QtWidgets.QWidget()
        right_layout = QtWidgets.QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(fit_box)
        right_layout.addWidget(sequence_box)
        right_layout.addWidget(self.btn_run)
        right_layout.addWidget(self.table, 1)
        right_layout.addWidget(self.label_summary)
        split = QtWidgets.QSplitter()
        split.addWidget(left)
        split.addWidget(right)
        split.setStretchFactor(1, 1)
        split.setSizes([330, 770])
        buttons = QtWidgets.QHBoxLayout()
        buttons.addWidget(self.check_draw)
        buttons.addStretch(1)
        for widget in (self.btn_copy, self.btn_create, self.btn_close):
            buttons.addWidget(widget)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(split, 1)
        layout.addLayout(buttons)
        self.resize(1120, 720)
        self.refresh()
        self._update_enabled()

    @staticmethod
    def _combo(items: dict[str, str], current: str) -> QtWidgets.QComboBox:
        combo = QtWidgets.QComboBox()
        for key, text in items.items():
            combo.addItem(text, key)
        combo.setCurrentIndex(max(combo.findData(current), 0))
        return combo

    # ------------------------------------------------------------------ the curves
    def refresh(self) -> None:
        """The curves and the fit windows of the workspace again, and the files selected in the data browser (the
        curves ticked stay ticked, those unticked unticked; the curves new to the list come ticked)."""
        ticked = {entry.key() for entry in self.checked()}
        windows = curve_sources(self._sources())
        self.entries = windows + self._browser_curves(windows)
        self.tree.blockSignals(True)
        self.tree.clear()
        parents: dict[object, QtWidgets.QTreeWidgetItem] = {}
        for k, entry in enumerate(self.entries):
            group = id(entry.window) if entry.window is not None else BROWSER_GROUP
            parent = parents.get(group)
            if parent is None:
                parent = QtWidgets.QTreeWidgetItem([entry.title if entry.window is not None else BROWSER_GROUP, ""])
                parent.setFlags(parent.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable
                                | QtCore.Qt.ItemFlag.ItemIsAutoTristate)
                parent.setCheckState(0, QtCore.Qt.CheckState.Unchecked)
                if entry.window is None:
                    parent.setToolTip(0, "Spectra selected in the data browser, not open in a window (the channel "
                                         "chosen below, as read from the file)")
                self.tree.addTopLevelItem(parent)
                parents[group] = parent
            try:
                count = str(len(entry.data()[0]))
            except (RuntimeError, LookupError):
                count = ""
            item = QtWidgets.QTreeWidgetItem([entry.name if entry.window is not None else entry.label, count])
            item.setFlags(item.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
            item.setData(0, QtCore.Qt.ItemDataRole.UserRole, k)
            item.setTextAlignment(1, QtCore.Qt.AlignmentFlag.AlignRight)
            on = entry.key() in ticked or entry.key() not in self._seen
            item.setCheckState(0, QtCore.Qt.CheckState.Checked if on else QtCore.Qt.CheckState.Unchecked)
            parent.addChild(item)
        self._seen |= {entry.key() for entry in self.entries}
        self.tree.expandAll()
        self.tree.resizeColumnToContents(0)
        self.tree.blockSignals(False)
        self._ticked()
        self._refresh_templates()

    # -- the files of the data browser
    def follow_browser(self) -> None:
        """Other files selected in the data browser: the list again (the new ones added, ticked)."""
        if self._browser_files is not None and self.check_browser.isChecked():
            self.refresh()

    @staticmethod
    def _same_file(path) -> str:
        try:
            return str(Path(path).resolve()).lower()
        except (OSError, RuntimeError, TypeError):
            return str(path).lower()

    def _spectrum_of(self, path: Path) -> SpectrumData | None:
        """The first spectrum of a file (read once, again when it changes; None: not a spectrum, or unreadable)."""
        key = self._same_file(path)
        try:
            stamp = path.stat().st_mtime
        except OSError:
            return None
        known = self._read.get(key)
        if known is not None and known[0] == stamp:
            return known[1]
        try:
            spectrum = next((d for d in load_file(path) if isinstance(d, SpectrumData)), None)
        except Exception:  # noqa: BLE001 (an image, an unknown or broken file: not listed)
            spectrum = None
        self._read[key] = (stamp, spectrum)
        return spectrum

    def _browser_curves(self, windows: list[CurveSource]) -> list[FileCurve]:
        """The channel chosen of each spectrum selected in the data browser and not open in a window."""
        if self._browser_files is None or not self.check_browser.isChecked():
            self.combo_file_channel.setEnabled(False)
            return []
        open_files = set()
        for _title, window, _plot in self._sources():
            try:
                open_files.add(self._same_file(window.dataset.source_path))
            except (RuntimeError, AttributeError):
                continue
        paths = [Path(p) for p in dict.fromkeys(self._browser_files())][:MAX_BROWSER_FILES]
        paths = [p for p in paths if self._same_file(p) not in open_files]
        unread = [p for p in paths if self._same_file(p) not in self._read]
        if unread:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            datasets = [(p, d) for p in paths if (d := self._spectrum_of(p)) is not None]
        finally:
            if unread:
                QtWidgets.QApplication.restoreOverrideCursor()
        names = list(dict.fromkeys(c.label for _p, d in datasets for c in d.channels))
        current = self.combo_file_channel.currentText() or self._channel_wanted
        if current not in names:
            current = default_channel(names, [d for _p, d in datasets], [e.name for e in windows])
        self.combo_file_channel.blockSignals(True)
        self.combo_file_channel.clear()
        self.combo_file_channel.addItems(names)
        self.combo_file_channel.setCurrentIndex(max(self.combo_file_channel.findText(current), 0))
        self.combo_file_channel.blockSignals(False)
        self.combo_file_channel.setEnabled(bool(names))
        return file_curves(datasets, self.combo_file_channel.currentText())

    def _channel_chosen(self, *_args) -> None:
        self._channel_wanted = self.combo_file_channel.currentText()
        self.refresh()

    def checked(self) -> list[CurveSource]:
        """The curves ticked, in the order of the list."""
        out = []
        for p in range(self.tree.topLevelItemCount()):
            parent = self.tree.topLevelItem(p)
            for c in range(parent.childCount()):
                item = parent.child(c)
                if item.checkState(0) == QtCore.Qt.CheckState.Checked:
                    out.append(self.entries[item.data(0, QtCore.Qt.ItemDataRole.UserRole)])
        return out

    def set_checked(self, labels: list[str] | None) -> None:
        """Tick the curves of these labels ("window: curve"; None: every one), untick the others."""
        self.tree.blockSignals(True)
        for p in range(self.tree.topLevelItemCount()):
            parent = self.tree.topLevelItem(p)
            for c in range(parent.childCount()):
                item = parent.child(c)
                label = self.entries[item.data(0, QtCore.Qt.ItemDataRole.UserRole)].label
                on = labels is None or label in labels
                item.setCheckState(0, QtCore.Qt.CheckState.Checked if on else QtCore.Qt.CheckState.Unchecked)
        self.tree.blockSignals(False)
        self._ticked()

    def _tick_all(self, on: bool) -> None:
        self.set_checked(None if on else [])

    def _ticked(self, *_args) -> None:
        count = len(self.checked())
        self.label_ticked.setText(f"{count} curve{'s' if count != 1 else ''} ticked of {len(self.entries)}")
        self.btn_run.setEnabled(count > 0)

    # ------------------------------------------------------------------ the fit
    def _refresh_templates(self) -> None:
        current = self.current_template()
        alive = []
        for dialog in self._templates():
            try:
                dialog.description()
            except RuntimeError:  # (closed)
                continue
            alive.append(dialog)
        self.templates = alive
        self.combo_template.blockSignals(True)
        self.combo_template.clear()
        for dialog in alive:
            self.combo_template.addItem(dialog.description())
        if current in alive:
            self.combo_template.setCurrentIndex(alive.index(current))
        self.combo_template.blockSignals(False)
        self._watched &= {id(dialog) for dialog in alive}  # (ids of closed ones: free for new windows)
        for dialog in alive:  # (closed: the list again)
            if id(dialog) not in self._watched:
                self._watched.add(id(dialog))
                dialog.destroyed.connect(self._template_closed)
        self._show_recipe()

    def _template_closed(self, *_args) -> None:
        QtCore.QTimer.singleShot(0, self._refresh_templates)

    def current_template(self):
        """The fit window chosen (None: none open)."""
        k = self.combo_template.currentIndex() if hasattr(self, "combo_template") else -1
        return self.templates[k] if 0 <= k < len(self.templates) else None

    def _show_recipe(self, *_args) -> None:
        """The settings of the fit window chosen, in a few lines."""
        template = self.current_template()
        self.btn_show.setEnabled(template is not None)
        if template is None:
            self.recipe = None
            self.label_recipe.setText(f"No {self.kind.fit_window} window is open: set one up on a curve (model, "
                                      "temperature, range...), its settings are then used for every curve.")
            return
        try:
            self.recipe = template.recipe()
        except (ValueError, RuntimeError) as exc:
            self.recipe = None
            self.label_recipe.setText(f"<span style='color:#b00000'>{html.escape(str(exc))}</span>")
            return
        self.label_recipe.setText(self.kind.describe(self.recipe, template.x_unit))

    def _show_template(self) -> None:
        template = self.current_template()
        if template is not None:
            template.show()
            template.raise_()
            template.activateWindow()

    def set_up_template(self):
        """The fit window of the first curve ticked — the one open on its window (its settings kept), else a new one
        —, on that curve, chosen."""
        ticked = self.checked() or self.entries
        if not ticked:
            QtWidgets.QMessageBox.information(self, self.windowTitle(), "No curve in the windows open or selected in "
                                                                         "the data browser")
            return None
        entry = next((e for e in ticked if e.window is not None), None)
        if entry is None:  # (only files of the data browser: the first one opened in a window, its channel plotted)
            entry = self._opened(ticked[0])
            if entry is None:
                return None
        self._refresh_templates()
        dialog = next((d for d in self.templates if d.window is entry.window), None)
        if dialog is None:
            dialog = self._open_template(entry.window, entry.plot)
            self._refresh_templates()
        if dialog is None:
            return None
        index = dialog.combo_curve.findText(entry.name)  # (on the curve ticked, not the window's first)
        if not entry.cut and index >= 0 and index != dialog.combo_curve.currentIndex():
            dialog.combo_curve.setCurrentIndex(index)
        self._refresh_templates()
        if dialog in self.templates:
            self.combo_template.setCurrentIndex(self.templates.index(dialog))
        dialog.show()
        dialog.raise_()
        return dialog

    def _opened(self, entry: FileCurve) -> CurveSource | None:
        """A file of the data browser opened in a window (a fit window needs one): the curve of that window."""
        window = self._open_file(entry.path, entry.name) if self._open_file is not None else None
        if window is None:
            QtWidgets.QMessageBox.information(self, self.windowTitle(), f"{entry.path.name}: it could not be opened in "
                                                                         "a window for the fit window")
            return None
        self.refresh()
        mine = [e for e in self.entries if e.window is window]
        return next((e for e in mine if e.name == entry.name), mine[0] if mine else None)

    def _update_enabled(self, *_args) -> None:
        best = self.combo_sequence.currentData() == "best"
        self.combo_range.setEnabled(not best)  # (the best fit chooses its range)
        self.spin_k.setEnabled(not best and self.combo_range.currentData() == "gap")

    def changeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        if (event.type() == QtCore.QEvent.Type.ActivationChange and self.isActiveWindow()
                and hasattr(self, "label_recipe")):
            self._refresh_templates()  # (the fit window's settings may have changed meanwhile)
        super().changeEvent(event)

    def run(self) -> list[CurveResult] | None:
        """Fit the curves ticked (see the module's description)."""
        self._refresh_templates()
        if self.recipe is None:
            text = self.label_recipe.text() if self.current_template() is not None else (
                f"Open a {self.kind.fit_window} window on one of the curves first (Set up a fit window...): its "
                "model, temperature, range and parameters are used for every curve")
            QtWidgets.QMessageBox.information(self, self.windowTitle(), re.sub("<[^>]+>", "", text))
            return None
        curves, used, missing = [], [], []
        open_windows = {id(window) for _title, window, _plot in self._sources()}  # (a window closed: not fitted)
        for entry in self.checked():
            try:
                if entry.window is not None and id(entry.window) not in open_windows:
                    raise LookupError(entry.label)
                x, y, unit = entry.data()
            except (RuntimeError, LookupError):
                missing.append(entry.label)
                continue
            curves.append((entry.current_label(), x, y))
            used.append((entry, unit))
        if not curves:
            QtWidgets.QMessageBox.information(self, self.windowTitle(), "No curve to fit: tick some (Refresh after "
                                                                         "opening windows)")
            return None
        progress = QtWidgets.QProgressDialog("Fitting the curves…", "Stop", 0, len(curves), self)
        progress.setWindowTitle(self.windowTitle())
        progress.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(300)

        def report(done: int, total: int, name: str) -> bool:
            progress.setValue(done)
            progress.setLabelText(f"Curve {min(done + 1, total)} of {total}: {name}" if name else "Done")
            QtWidgets.QApplication.processEvents()
            return not progress.wasCanceled()

        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            results = fit_curves(self.recipe, curves, self.combo_start.currentData(),
                                 self.combo_sequence.currentData(), self.combo_range.currentData(),
                                 self.spin_k.value(), progress=report)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, self.windowTitle(), str(exc))
            return None
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
            progress.close()
        self.results = [(result, entry, unit) for result, (entry, unit) in zip(results, used)]
        self._derived_rows = {}
        self._fill_table()
        self._draw()
        fitted = sum(1 for r in results if r.fit is not None)
        converged = sum(1 for r in results if r.fit is not None and r.fit.converged)
        text = (f"{len(results)} of {len(curves)} curves fitted ({self.kind.models[self.recipe.setup.model].name}, "
                f"{SEQUENCES[self.combo_sequence.currentData()].lower()}): {converged} converged, "
                f"{len(results) - fitted} failed")
        if len(results) < len(curves):
            text += f"; stopped after {len(results)}"
        if missing:
            text += f"; not found (window closed?): {', '.join(missing)}"
        self.label_summary.setText(text)
        self.status.emit(f"Multiple curve fit: {text}")
        return results

    # ------------------------------------------------------------------ results
    def parameter_names(self) -> list[str]:
        """The parameters of the fits, in order (a background chosen by the best fit: its own too)."""
        names: list[str] = []
        for result, _entry, _unit in self.results:
            if result.fit is not None:
                for name in result.fit.function.names:
                    if name not in names:
                        names.append(name)
        return names

    def _derived(self, result: CurveResult) -> list[dict]:
        """The derived parameters of a fit (FWHM, T_K, Γ/Δ, the resolution...), each with its error (worked out
        once)."""
        if result.fit is None:
            return []
        if id(result) not in self._derived_rows:
            self._derived_rows[id(result)] = result.fit.derived_rows()
        return self._derived_rows[id(result)]

    def derived_names(self) -> list[str]:
        """The derived parameters of the fits, in order (e.g. the Kondo temperatures: user's wish, against a series)."""
        names: list[str] = []
        for result, _entry, _unit in self.results:
            for row in self._derived(result):
                if row["name"] not in names:
                    names.append(row["name"])
        return names

    def _parameter(self, result: CurveResult, name: str) -> tuple[float, float, bool, str]:
        """(value, standard error, fixed, unit kind) of a parameter — or a derived parameter — of a fit (NaN: not one
        of its parameters)."""
        fit = result.fit
        if fit is None:
            return math.nan, math.nan, False, ""
        if name in fit.function.names:
            k = fit.function.names.index(name)
            return float(fit.values[k]), float(fit.errors[k]), k in fit.fixed, fit.function.parameters[k].kind
        row = next((r for r in self._derived(result) if r["name"] == name), None)
        if row is None:
            return math.nan, math.nan, False, ""
        return float(row["value"]), float(row["error"]), False, row["kind"]

    def _fill_table(self) -> None:
        names = self.parameter_names() + self.derived_names()
        header = ["Curve"]
        for name in names:
            header += [name, f"σ({name})"]
        header += ["Range", "Background", "R²", "Adj. R²", "χ²/σ²", "Iterations", "Status"]
        rows = []
        for result, _entry, _unit in self.results:
            row = [result.name]
            for name in names:
                value, error, fixed, _kind = self._parameter(result, name)
                row += [number(value, 8), "(fixed)" if fixed else number(error)]
            fit = result.fit
            if fit is None:
                row += ["", "", "—", "—", "—", "", result.message]
            else:
                row += [f"{format_quantity(result.low, self._x_unit(), 4)} … "
                        f"{format_quantity(result.high, self._x_unit(), 4)}",
                        self.kind.backgrounds.get(result.background, result.background), number(fit.r2, 6),
                        number(fit.adj_r2, 6), number(result.noise_ratio, 4), str(fit.iterations),
                        "Converged" if fit.converged else result.message]
            rows.append(row)
        fill_table(self.table, header, rows)

    def _x_unit(self) -> str:
        template = self.current_template()
        try:
            return template.x_unit if template is not None else "V"
        except RuntimeError:
            return "V"

    def table_text(self) -> str:
        return table_text(self.table)

    def copy_table(self) -> None:
        if self.table.rowCount():
            QtWidgets.QApplication.clipboard().setText(self.table_text())
            self.status.emit("Multiple curve fit: table copied")

    def _remove_overlay(self) -> None:
        for plot, item in self._overlay:
            try:
                if item.scene() is not None:
                    plot.getPlotItem().vb.removeItem(item)
            except RuntimeError:  # (the window was closed)
                pass
        self._overlay = []

    def _draw(self, *_args) -> None:
        """Each fit drawn (dashed) on its window's graph, over its range."""
        self._remove_overlay()
        if not self.check_draw.isChecked():
            return
        for result, entry, _unit in self.results:
            if result.fit is None or entry.plot is None:  # (a file of the data browser: no graph to draw on)
                continue
            try:
                log_x, log_y = log_axes(entry.plot)
                xs = np.linspace(result.low, result.high, 600)
                pen = pg.mkPen(QtGui.QColor(*standing_out(entry.plot, entry.index)), width=2.0,
                               style=QtCore.Qt.PenStyle.DashLine)
                item = pg.PlotCurveItem(to_view(xs, log_x), to_view(result.fit.evaluate(xs), log_y), pen=pen,
                                        connect="finite")
                item.setToolTip(f"Multiple curve fit: {result.name}")
                item.setZValue(25)
                entry.plot.getPlotItem().vb.addItem(item, ignoreBounds=True)
                self._overlay.append((entry.plot, item))
            except RuntimeError:  # (the window was closed)
                continue

    def create_window(self, against: str = "number") -> SpectrumData | None:
        """Every parameter fitted and every derived one (with its error: e.g. T_K), R² and χ²/σ² against the curve
        number or (``against`` "name") a number of the names, in a new window of curves."""
        rows = [(r, e, u) for r, e, u in self.results if r.fit is not None]
        if not rows:
            QtWidgets.QMessageBox.information(self, self.windowTitle(), "No fit: Fit the curves ticked first")
            return None
        axis = Axis(name="Curve", unit="", values=np.arange(1, len(rows) + 1, dtype=float))
        note = ""
        if against == "name":
            numbers = numbers_in_names([e.title for _r, e, _u in rows])
            if numbers is None:
                numbers = numbers_in_names([e.name for _r, e, _u in rows])
            if numbers is None:
                note = "no number differing from one name to the next: the curve number instead"
            else:
                axis = Axis(name="Number in the name", unit="", values=numbers)
        x_unit, y_unit = self._x_unit(), rows[0][2]
        channels, shown = [], []
        fitted = self.parameter_names()
        free = [n for n in fitted + self.derived_names()
                if any(not self._parameter(r, n)[2] and math.isfinite(self._parameter(r, n)[0]) for r, _e, _u in rows)]
        for name in free:
            values, errors, kind = [], [], ""
            for result, _entry, _unit in rows:
                value, error, _fixed, k = self._parameter(result, name)
                values.append(value)
                errors.append(error)
                kind = kind or k
            unit = parameter_unit(kind, x_unit, y_unit)
            channels.append(Channel(name=name, unit=unit, data=np.array(values), x=axis.values.copy(),
                                    meta={"Signal": name}))
            channels.append(Channel(name=f"σ({name})", unit=unit, data=np.array(errors), x=axis.values.copy(),
                                    meta={"Signal": f"σ({name})"}))
            shown += [kind == "E" and name in fitted, False]  # (the derived ones listed, to tick)
        for title, values in (("R²", [r.fit.r2 for r, _e, _u in rows]),
                              ("χ²/σ²", [r.noise_ratio for r, _e, _u in rows])):
            channels.append(Channel(name=title, unit="", data=np.array(values, dtype=float), x=axis.values.copy(),
                                    meta={"Signal": title}))
            shown.append(False)
        recipe = self.recipe
        model = self.kind.models[recipe.setup.model].name if recipe is not None else self.kind.feature
        info = {"Multiple curve fit": f"{len(rows)} curves, {model}",
                "Sequence": f"{STARTS[self.combo_start.currentData()]}; {SEQUENCES[self.combo_sequence.currentData()]}"}
        for k, (result, _entry, _unit) in enumerate(rows, start=1):
            info[f"Curve {k}"] = f"{result.name} (x = {axis.values[k - 1]:g})"
        if note:
            info["Note"] = note
        order = np.argsort(axis.values, kind="stable")
        if against == "name" and not note:  # (the points in the order of the numbers)
            channels = [dataclasses.replace(c, data=c.data[order], x=c.x[order]) for c in channels]
            axis = Axis(name=axis.name, unit=axis.unit, values=axis.values[order])
        try:
            first = rows[0][1]
            source_path = first.path if isinstance(first, FileCurve) else first.window.dataset.source_path
        except (RuntimeError, AttributeError):  # (its window closed meanwhile)
            source_path = Path("Multiple curve fit")
        dataset = SpectrumData(name=f"Multiple curve fit ({model}, {len(rows)} curves)", source_path=source_path,
                               source_format="Multiple Curve Fit", channels=channels, x=axis, info=info)
        self.open_dataset.emit(dataset, {"shown": shown})
        if note:
            self.status.emit(f"Multiple curve fit: {note}")
        return dataset

    # ------------------------------------------------------------------ closing
    def closeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        self._remove_overlay()
        if self.store is not None:
            for key, value in (("start", self.combo_start.currentData()), ("sequence", self.combo_sequence.currentData()),
                               ("ranges", self.combo_range.currentData()), ("k", self.spin_k.value()),
                               ("draw", self.check_draw.isChecked()), ("browser", self.check_browser.isChecked()),
                               ("file_channel", self._channel_wanted)):
                self.store.setValue(f"{self.kind.store}/{key}", value)
        super().closeEvent(event)


def _temperature(recipe) -> str:
    setup = recipe.setup
    temperature = f"{setup.temperature:g} K, " + ("fitted" if "T" not in recipe.fixed else "fixed")
    if "T" in recipe.values and math.isfinite(recipe.values["T"]):
        temperature = f"{recipe.values['T']:.4g} K, " + ("fitted" if "T" not in recipe.fixed else "fixed")
    return temperature


def _lockin(setup, x_unit: str) -> str:
    return "lock-in broadening: " + (f"{format_quantity(setup.modulation, x_unit, 3)} "
                                     f"{'rms' if setup.modulation_rms else 'peak'}" if setup.lockin else "off")


def _common(recipe, x_unit: str, backgrounds: dict, scale: str) -> list[str]:
    """The lines every kind shares: background and range, fixed parameters and fit control, best fit."""
    return [f"Background: {backgrounds[recipe.setup.background].lower()}; range "
            f"{format_quantity(recipe.low, x_unit, 4)} … {format_quantity(recipe.high, x_unit, 4)}"
            + (f", left out {format_quantity(recipe.exclude[0], x_unit, 4)} … "
               f"{format_quantity(recipe.exclude[1], x_unit, 4)}" if recipe.exclude else ""),
            "Fixed: " + (", ".join(f"{html.escape(n)} = {v:.4g}" for n, v in recipe.fixed.items()) or "none")
            + f"; weighting: {'statistical' if recipe.statistical else 'none'}; at most {recipe.iterations} "
              f"iterations, tolerance {recipe.tolerance:g}",
            "Best fit: ranges ± " + ", ".join(f"{k:g}" for k in recipe.half_widths) + f" {scale}"
            + (" and the whole curve" if recipe.whole else "") + f", {recipe.starts} starting values each"
            + (", background chosen by BIC" if recipe.choose_background else "")]


def describe(recipe: GapRecipe, x_unit: str = "V") -> str:
    """The settings of a Superconducting gap fit's recipe in a few lines (rich text)."""
    setup = recipe.setup
    spec = GAP_MODELS[setup.model]
    lines = [f"<b>{html.escape(spec.name)}</b> — {html.escape(spec.formula)}",
             f"Temperature {_temperature(recipe)}; tip: {TIPS[setup.tip]}"
             + (f" (Δtip {format_quantity(setup.tip_gap, 'eV', 4)})" if setup.tip == "superconducting" else "")
             + "; " + _lockin(setup, x_unit)]
    return "<br>".join(lines + _common(recipe, x_unit, BACKGROUNDS, "Δ"))


def describe_kondo(recipe, x_unit: str = "V") -> str:
    """The settings of a Kondo fit's recipe in a few lines (rich text)."""
    setup = recipe.setup
    spec = KONDO_MODELS[setup.model]
    lines = [f"<b>{html.escape(spec.name)}</b> — {html.escape(spec.formula)}",
             f"Temperature {_temperature(recipe)}; {_lockin(setup, x_unit)}"
             + ("; finer energy grid" if setup.fine else "")]
    return "<br>".join(lines + _common(recipe, x_unit, KONDO_BACKGROUNDS, "HWHM"))


KINDS: dict[str, BatchKind] = {
    "gap": BatchKind("gap", "Superconducting gap fit", "gap", "Δ", GAP_MODELS, BACKGROUNDS, describe, "gapbatch",
                     "e.g. Δ against the temperature"),
    "kondo": BatchKind("kondo", "Kondo fit", "resonance", "HWHM", KONDO_MODELS, KONDO_BACKGROUNDS, describe_kondo,
                       "kondobatch", "e.g. the width or T_K against the temperature or the field"),
}
MultipleGapFitDialog = MultipleCurveFitDialog  # (its former name: the Superconducting gap's)
