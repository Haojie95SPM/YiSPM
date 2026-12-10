# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""What the header of exported data files holds (Header contents: File ▸ Save As of a data matrix or curve data with
header, File ▸ Batch Export ▸ Header contents...; one choice for both).

A data matrix or curve data *with header* begins with ``#`` lines (then, for curves, the line of the columns' names).
Every part of it is chosen (:data:`ITEMS`; at first the first four): the **title and content** — the first line, the
kind of file, and what the data are (the curves, the channel, the point of a grid, relative Z…) —, the **column labels
and units** — a data matrix's axes, size and unit of the values; curves: the line of the columns' names and units —,
the source file, the processing step by step, the setpoint, the lock-in and current amplifier, the temperature and
magnetic field, the date, the scan frame and sweep, the tip position, the comment, the date of the export, every
entry of Metadata ▸ General, the file's complete header.  Nothing ticked: the numbers alone.  A data matrix without its
title is not recognised by the program when it opens it again, without its labels and units it has no size nor unit
then (the window says so).  A part a window does not have (e.g. a temperature its file does not record) is left out
of its file.

Each part is written as ``Key: value`` lines (a comment of several lines on one, its lines joined by " / "), the two
long ones under a title of their own (``[File header]``).  The title and content come first, then the source and the
processing, then the column labels and units, then the other parts.  E.g. a topography::

    # YiSPM data matrix
    # Channel: Topography (forward)
    # Source file: C:\\data\\A260813.171838.dat
    # Format: Createc image
    # Processing: 2 steps, in the order applied
    # Processing 1: global plane subtracted
    # Processing 2: lines flattened (median)
    # Width: 9.87 nm
    # ...
    # Size: 256 × 256 (columns × rows)
    # Setpoint bias: 500 mV
    # Setpoint current: 100 pA

:class:`HeaderFields` is the choice (kept for the next exports); :meth:`HeaderFields.compose` makes a window's
header; :class:`HeaderFieldsDialog` is the window where it is chosen, with a preview of each file's header.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from PySide6 import QtCore, QtGui, QtWidgets

from .. import APP_NAME, __version__
from ..core.data import Channel
from ..core.units import BASE_UNITS, prefixed_unit
from ..processing import CONDUCTANCE_QUANTUM
from . import export
from . import name_fields as nf
from .data_windows import ImageWindow, SpectrumWindow
from .lockin_dialog import header_number
from .metadata_view import format_value

SETTINGS_KEY = "batch_export/header_fields"  # (Save As and Batch Export: one choice)
VERSION = 2                          # (of the choice saved; before 2 the title and the labels were always written)
TITLE, LABELS = "title", "labels"    # the first line and what the data are; the column labels and units
DEFAULT = (TITLE, LABELS, "source", "processing")  # (at first: what the files' headers held before the choice)
HEAD = ("source", "processing")      # written before the column labels and units (where they were before)
LAYOUT = (TITLE, LABELS)             # (parts the header's layout writes: :class:`.export.HeaderLines`)
SAVE_AS_KEYS = ("Source file", "Format", "Processing")  # (the window's export details those parts replace)
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


# ---------------------------------------------------------------------------------------------------- the values
def quantity(value: float, unit: str, digits: int = 6) -> str:
    """A value with the prefix of its size and its unit ("1.1 mV", "340 mK", "5.5 kΩ", "-500 mT")."""
    factor, prefixed = prefixed_unit(value, "V")  # (the prefix by the size alone, whatever the unit)
    return f"{value / factor:.{digits}g} {prefixed[:-1]}{unit}"


def one_line(text) -> str:
    """A key or a value on one header line: its lines joined by " / ", no control characters."""
    lines = (line.strip() for line in str(text).splitlines())
    return CONTROL.sub(" ", " / ".join(line for line in lines if line)).strip()


def _shown_channels(widget) -> list[Channel]:
    """The channels whose values are written: the curves ticked, the channel shown of an image or a grid."""
    if isinstance(widget, SpectrumWindow):
        return list(widget.shown_channels())
    channels = widget.dataset.channels
    if isinstance(widget, ImageWindow):
        index = widget.combo_channel.currentIndex()
        return [channels[index]] if 0 <= index < len(channels) else []
    try:
        channel = getattr(widget, "channel", None)  # (a grid's: the one shown)
    except (StopIteration, KeyError, ValueError):
        channel = None
    if isinstance(channel, Channel):
        return [channel]
    combo = getattr(widget, "combo_channel", None)
    shown = combo.currentText() if combo is not None else ""
    return [c for c in channels if shown in (c.name, c.label)][:1]


def _earlier(widget) -> str:
    """The processing the data had before this window got them: a window made by a tool (a profile, an FFT…), a
    session of WSxM, a file saved as SPM processed data."""
    texts = [widget.earlier_processing(), widget.dataset.info.get("Processing", ""),
             *(channel.meta.get("Processing", "") for channel in _shown_channels(widget))]
    texts = [one_line(text) for text in texts if isinstance(text, str)]
    return "; ".join(dict.fromkeys(text for text in texts if text and text.lower() != "none"))


def _source(widget):
    ds = widget.dataset
    path = str(getattr(ds, "source_path", "") or "")
    return ([("Source file", path)] if path else []) + ([("Format", ds.source_format)] if ds.source_format else [])


def _processing(widget):
    """The processing before this window, then each step of this window's, in the order applied."""
    earlier = _earlier(widget)
    entries = [("Processed before", earlier)] if earlier else []
    steps = [one_line(step) for step in widget.processing_steps() if step]
    if not steps:
        return entries + [("Processing", "none in this window" if earlier else "none (the data as read from the file)")]
    entries.append(("Processing", f"{len(steps)} step{'s' if len(steps) > 1 else ''}, in the order applied"))
    return entries + [(f"Processing {k}", step) for k, step in enumerate(steps, 1)]


def _setpoint(widget):
    """The setpoint (of a spectrum: before the feedback loop was opened), R = |V / I| and G = 1 / R."""
    if isinstance(widget, SpectrumWindow):
        bias, current, source = widget.setpoint()
    else:
        (bias, current), source = nf._setpoint(widget), "file"
    note = " (the first point of the sweep)" if source == "spectra" else ""
    entries = [("Setpoint bias", quantity(bias, "V") + note)] if math.isfinite(bias) else []
    if math.isfinite(current):
        entries.append(("Setpoint current", quantity(current, "A") + note))
    junction = nf._junction(widget)
    if junction is not None and all(math.isfinite(v) for v in junction):
        resistance, conductance = junction
        entries += [("Tunnelling resistance", quantity(resistance, "Ω")),
                    ("Conductance", f"{quantity(conductance, 'S')} = {conductance / CONDUCTANCE_QUANTUM:.6g} G₀")]
    return entries


def _lockin(widget):
    modulation, frequency = nf.modulation_value(widget), nf.frequency_value(widget)
    gain = nf.gain_exponent(widget)
    entries = [("Lock-in modulation", quantity(modulation, "V"))] if math.isfinite(modulation) else []
    if math.isfinite(frequency):
        entries.append(("Lock-in frequency", quantity(frequency, "Hz")))
    if math.isfinite(gain):
        entries.append(("Current amplifier gain", f"10^{gain:g} V/A"))
    return entries


def _conditions(widget):
    temperature, magnetic = nf.temperature_value(widget), nf.field_value(widget)
    entries = [("Temperature", quantity(temperature, "K"))] if math.isfinite(temperature) else []
    return entries + ([("Magnetic field", quantity(magnetic, "T"))] if math.isfinite(magnetic) else [])


def _date(widget):
    """Year-month-day and the time (a date the program does not understand: as the file writes it)."""
    day, clock = nf._date_parts(widget)
    if day:
        return [("Date", day + (f" {clock[:2]}:{clock[2:]}" if clock else ""))]
    text = str(widget.dataset.info.get("Date", "") or "").strip()
    return [("Date", text)] if text else []


def _frame(widget):
    """An image's or a grid's frame as measured; the sweep of curves, a grid or a line."""
    entries = []
    frame = nf._frame(widget)
    if frame is not None and frame[0] > 0 and frame[1] > 0:
        width, height, unit, cols, rows = frame
        factor, shown = prefixed_unit(max(width, height), unit) if unit in BASE_UNITS else (1.0, unit)
        entries += [("Scan size", f"{width / factor:.6g} × {height / factor:.6g} {shown}".rstrip()),
                    ("Pixels", f"{cols} × {rows} (columns × rows)")]
        ds = widget.dataset
        x, y, angle = (float(getattr(ds, name, 0.0) or 0.0) for name in ("x_offset", "y_offset", "angle"))
        if x or y:
            entries.append(("Scan centre", f"x = {quantity(x, unit)}, y = {quantity(y, unit)}"))
        if angle:
            entries.append(("Scan rotation", f"{angle:g}°"))
    axis = nf._sweep(widget)
    values = [float(v) for v in axis.values if math.isfinite(float(v))] if axis is not None else []
    if values:
        first, last = values[0], values[-1]  # (as measured: its direction)
        factor, prefixed = prefixed_unit(max(abs(first), abs(last)), axis.unit) if axis.unit else (1.0, "")
        entries.append(("Sweep", f"{axis.name} from {first / factor:.6g} to {last / factor:.6g} {prefixed}".rstrip()
                        + f", {len(axis.values)} points"))
    return entries


def _position(widget):
    ds = widget.dataset
    place = getattr(ds, "position", None)
    if place is None or len(place) != 2:
        place = (header_number(ds.metadata, "X (m)"), header_number(ds.metadata, "Y (m)"))
    x, y = (float(v) for v in place)
    if math.isfinite(x) and math.isfinite(y):
        return [("Tip position", f"x = {quantity(x, 'm')}, y = {quantity(y, 'm')}")]
    text = ds.info.get("Position")
    return [("Tip position", str(text))] if text else []


def _comment(widget):
    text = str(widget.dataset.info.get("Comment", "") or "").strip()
    return [("Comment", text)] if text else []


def _export(_widget):
    return [("Exported", f"{datetime.now():%Y-%m-%d %H:%M:%S}"), ("Program", f"{APP_NAME} {__version__}")]


def _summary(widget):
    return [(key, format_value(value)) for key, value in nf._header_items(widget.dataset.info)]


def _file_header(widget):
    return [(key, format_value(value)) for key, value in nf._header_items(widget.dataset.metadata)]


@dataclass(frozen=True)
class Item:
    key: str
    label: str
    short: str     # (in the summary of the choice)
    tip: str
    entries: Callable[[object], list[tuple[str, str]]] | None  # the window -> (key, value) of each line
    section: str = ""  # written under this title ("[File header]")


ITEMS = (
    Item(TITLE, "Title and content", "Title and content",
         "The first line, the kind of file (“YiSPM data matrix”, “YiSPM curve data”), and what the data are: the "
         "curves (“Content: 2 curve(s) against Bias”), the channel, the point or the map of a grid, relative Z…  "
         "Without it the program does not recognise a data matrix as one when it opens it again.", None),
    Item(LABELS, "Column labels and units", "Column labels and units",
         "For a data matrix the axes (X: columns, Y: rows) with their ranges, the size, the name and the unit of the "
         "values; for curve data the line of the columns' names and units (the last line before the numbers).  "
         "Without them a data matrix opened again in the program has no size nor unit.", None),
    Item("source", "Source file", "Source file", "The measured file the data come from, and its format", _source),
    Item("processing", "Processing, step by step", "Processing",
         "Every step applied to the data written, one per line in the order applied (lock-in calibration, plane "
         "subtraction, flattening, filters, normalisation…), and the processing the data had before this window got "
         "them; “none” when they are as read from the file", _processing),
    Item("setpoint", "Setpoint: bias, current, R and G", "Setpoint",
         "The bias and current of the setpoint — of a spectrum: before the feedback loop was opened —, the tunnelling "
         "resistance R = |V / I| and the conductance G = 1 / R, also in G₀ = 2e²/h", _setpoint),
    Item("lockin", "Lock-in and current amplifier", "Lock-in",
         "The bias modulation of the lock-in (as the file gives it), its frequency, the gain of the current "
         "amplifier", _lockin),
    Item("conditions", "Temperature and magnetic field", "Temperature and field",
         "As the file records them (not all files do)", _conditions),
    Item("date", "Date and time of the measurement", "Date", "Year-month-day and the time the file records", _date),
    Item("frame", "Scan frame and sweep", "Frame and sweep",
         "The size, pixels, centre and rotation of an image's or a grid's frame, as measured; the range and the "
         "points of the sweep of curves, a grid or a line", _frame),
    Item("position", "Tip position", "Tip position", "Where the tip was for a spectrum, as the file records it",
         _position),
    Item("comment", "Comment", "Comment", "The file's comment, whole", _comment),
    Item("export", "Export date and program", "Export date",
         "When the file was written, and the program and its version", _export),
    Item("summary", "Measurement summary (Metadata ▸ General)", "Measurement summary",
         "Every entry the program read as the summary of the measurement, as Metadata ▸ General shows them (mode, "
         "feedback, scan speed, notes…), under the title [Measurement summary]", _summary, "Measurement summary"),
    Item("file_header", "Complete file header (Metadata ▸ File header)", "File header",
         "Every entry of the file's own header, as the file records it — often hundreds of lines —, under the title "
         "[File header]", _file_header, "File header"),
)
BY_KEY = {item.key: item for item in ITEMS}


def entries(item: Item, widget) -> list[tuple[str, str]]:
    """The ``Key: value`` entries of a part for a window, each on one line ([] if it does not have it)."""
    if item.entries is None:
        return []
    try:
        found = item.entries(widget)
    except (AttributeError, TypeError, ValueError, IndexError, KeyError, StopIteration):  # (a window without it)
        found = []
    cleaned = ((one_line(key), one_line(value)) for key, value in found)
    return [(key, value) for key, value in cleaned if key and value]


def lines(item: Item, widget) -> list[str]:
    """A part's lines in a window's header (without "# "): under its title, if it has one."""
    found = [f"{key}: {value}" for key, value in entries(item, widget)]
    return ([f"[{item.section}]"] if item.section and found else []) + found


# ---------------------------------------------------------------------------------------------------- the choice
@dataclass
class HeaderFields:
    """The parts of the header written (keys of :data:`ITEMS`); none: the numbers alone."""

    ticked: list[str] = field(default_factory=lambda: list(DEFAULT))

    def __post_init__(self):  # (in the order of the list; unknown keys dropped)
        chosen = set(self.ticked)
        self.ticked = [item.key for item in ITEMS if item.key in chosen]

    def chosen(self) -> list[Item]:
        return [BY_KEY[key] for key in self.ticked]

    def summary(self) -> str:
        """The parts chosen, e.g. "Title and content + Column labels and units + Source file + Processing"."""
        return " + ".join(item.short for item in self.chosen()) or "Nothing: the numbers alone"

    def compose(self, window, plot, details: dict[str, str]) -> export.HeaderLines:
        """A window's header, part by part, from what the window says its plot shows (``details``:
        :meth:`.DataWindow.export_details`, of which the plot's channel, point… are the content): the parts chosen."""
        chosen = set(self.ticked)
        title = TITLE in chosen
        content = [f"{key}: {one_line(value)}" for key, value in details.items() if key not in SAVE_AS_KEYS]
        head = [line for key in HEAD if key in chosen for line in lines(BY_KEY[key], window)]
        tail = [line for item in ITEMS if item.key in chosen and item.key not in (*HEAD, *LAYOUT)
                for line in lines(item, window)]
        return export.HeaderLines(title=title, content=content if title else [], head=head, labels=LABELS in chosen,
                                  tail=tail)

    def to_json(self) -> str:
        return json.dumps({"ticked": self.ticked, "version": VERSION})

    @classmethod
    def from_json(cls, text: str | None) -> HeaderFields:
        try:
            data = json.loads(text or "{}")
        except (TypeError, ValueError):
            return cls()
        ticked = data.get("ticked") if isinstance(data, dict) else None
        if not isinstance(ticked, list):
            return cls()
        ticked = [str(key) for key in ticked]
        version = data.get("version", 1)
        if not isinstance(version, int) or version < VERSION:  # (saved when the title and the labels were always
            ticked = [*LAYOUT, *ticked]                          # written: kept)
        return cls(ticked=ticked)

    @classmethod
    def load(cls, settings: QtCore.QSettings) -> HeaderFields:
        return cls.from_json(settings.value(SETTINGS_KEY, ""))

    def save(self, settings: QtCore.QSettings) -> None:
        settings.setValue(SETTINGS_KEY, self.to_json())


# ---------------------------------------------------------------------------------------------------- the window
class HeaderFieldsDialog(QtWidgets.QDialog):
    """The parts of the exported data files' headers: each ticked or not, in how many of the files each is; a preview
    of the header of each file, as written (and what a data matrix without its title or labels loses)."""

    def __init__(self, fields: HeaderFields, files: list[tuple[str, object, object]], fmt: export.SaveFormat,
                 parent: QtWidgets.QWidget | None = None, ok_text: str = ""):
        """``files``: (name, window, plot) of each file to export; ``fmt``: their format (a data matrix or curve
        data, with header); ``ok_text``: the OK button's (Save As: "Save")."""
        super().__init__(parent)
        self.setWindowTitle("File Header Contents")
        self.files, self.fmt = list(files), fmt
        self._columns: dict[int, tuple[str, str]] = {}  # (curves: their names, made once for each file previewed)
        intro = QtWidgets.QLabel(
            "Tick the information to write in the header of each data file — the “#” lines before the numbers, which "
            "numpy, pandas, Origin and Igor read as comments, and for curves the line of the columns' names.  Nothing "
            "ticked: the numbers alone.  A file whose window does not have a part leaves it out.")
        intro.setWordWrap(True)

        self.list = QtWidgets.QListWidget()
        self.list.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        windows = [window for _name, window, _plot in self.files]
        greyed = self.palette().color(QtGui.QPalette.ColorGroup.Disabled, QtGui.QPalette.ColorRole.Text)
        for part in ITEMS:
            found = len(windows) if part.entries is None else sum(1 for window in windows if entries(part, window))
            text = part.label + (f"   ({found} of {len(windows)} files)" if found < len(windows) else "")
            item = QtWidgets.QListWidgetItem(text)
            item.setData(QtCore.Qt.ItemDataRole.UserRole, part.key)
            item.setToolTip(part.tip + ("" if found or not windows else "\nNone of the files to export has it."))
            item.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(QtCore.Qt.CheckState.Checked if part.key in fields.ticked
                               else QtCore.Qt.CheckState.Unchecked)
            if not found:
                item.setForeground(greyed)
            self.list.addItem(item)
        self.btn_defaults = QtWidgets.QPushButton("Defaults")
        self.btn_defaults.setToolTip("The title and content, the column labels and units, the source file and the "
                                     "processing")
        self.btn_all = QtWidgets.QPushButton("All")
        self.btn_none = QtWidgets.QPushButton("None")
        self.btn_none.setToolTip("No header: the numbers alone")
        quick = QtWidgets.QHBoxLayout()  # (under the list: the whole width for the parts' names)
        for button in (self.btn_defaults, self.btn_all, self.btn_none):
            quick.addWidget(button)
        quick.addStretch(1)
        choice = QtWidgets.QWidget()
        choice_layout = QtWidgets.QVBoxLayout(choice)
        choice_layout.setContentsMargins(0, 0, 0, 0)
        choice_layout.addWidget(self.list, 1)
        choice_layout.addLayout(quick)

        self.combo_file = QtWidgets.QComboBox()
        for name, _window, _plot in self.files:
            self.combo_file.addItem(name)
        self.combo_file.setToolTip("The file whose header is shown")
        self.preview = QtWidgets.QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setLineWrapMode(QtWidgets.QPlainTextEdit.LineWrapMode.NoWrap)
        self.preview.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont))
        self.preview_note = QtWidgets.QLabel()
        self.preview_note.setStyleSheet("color: #777")
        self.preview_note.setWordWrap(True)
        box = QtWidgets.QGroupBox("Preview")
        box_layout = QtWidgets.QVBoxLayout(box)
        file_row = QtWidgets.QHBoxLayout()
        file_row.addWidget(QtWidgets.QLabel("File:"))
        file_row.addWidget(self.combo_file, 1)
        box_layout.addLayout(file_row)
        box_layout.addWidget(self.preview, 1)
        box_layout.addWidget(self.preview_note)

        splitter = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)
        splitter.addWidget(choice)
        splitter.addWidget(box)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        self.buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                                  | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        if ok_text:
            self.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setText(ok_text)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addWidget(splitter, 1)
        layout.addWidget(self.buttons)
        self.resize(1120, 600)
        splitter.setSizes([540, 580])

        self.list.itemChanged.connect(self._update_preview)
        self.combo_file.currentIndexChanged.connect(self._update_preview)
        self.btn_defaults.clicked.connect(lambda: self.set_choice(DEFAULT))
        self.btn_all.clicked.connect(lambda: self.set_choice([part.key for part in ITEMS]))
        self.btn_none.clicked.connect(lambda: self.set_choice(()))
        self._update_preview()

    def _items(self):
        return (self.list.item(k) for k in range(self.list.count()))

    def fields(self) -> HeaderFields:
        """The choice shown."""
        return HeaderFields(ticked=[item.data(QtCore.Qt.ItemDataRole.UserRole) for item in self._items()
                                    if item.checkState() == QtCore.Qt.CheckState.Checked])

    def set_ticked(self, key: str, ticked: bool) -> None:
        """Tick (or untick) part ``key`` (as a click on its box)."""
        for item in self._items():
            if item.data(QtCore.Qt.ItemDataRole.UserRole) == key:
                item.setCheckState(QtCore.Qt.CheckState.Checked if ticked else QtCore.Qt.CheckState.Unchecked)

    def set_choice(self, keys) -> None:
        """Exactly the parts ``keys`` ticked."""
        chosen = set(keys)
        self.list.blockSignals(True)
        for item in self._items():
            key = item.data(QtCore.Qt.ItemDataRole.UserRole)
            item.setCheckState(QtCore.Qt.CheckState.Checked if key in chosen else QtCore.Qt.CheckState.Unchecked)
        self.list.blockSignals(False)
        self._update_preview()

    def _update_preview(self, *_args) -> None:
        index = self.combo_file.currentIndex()
        if not 0 <= index < len(self.files):
            self.preview.setPlainText("")
            self.preview_note.setText("No file to export in this format: tick a window in the list.")
            return
        _name, window, plot = self.files[index]
        try:
            if self.fmt.kind == "curves" and index not in self._columns:
                self._columns[index] = export.curve_columns(window, plot)
            text = export.header_preview(window, plot, self.fmt, self.fields(), self._columns.get(index))
        except Exception as exc:  # (a preview never stops the choice)
            self.preview.setPlainText("")
            self.preview_note.setText(f"No preview: {type(exc).__name__}: {exc}")
            return
        scroll = self.preview.verticalScrollBar().value()
        self.preview.setPlainText(text)
        self.preview.verticalScrollBar().setValue(scroll)  # (where it was: the effect of a tick seen in place)
        self.preview_note.setText(self._note(text, plot))

    def _note(self, text: str, plot) -> str:
        """Under the preview: how many header lines, what follows; for a data matrix, what it loses without its
        title or its column labels and units when the program opens it again."""
        count, chosen = text.count("\n"), set(self.fields().ticked)
        numbers = (f"the {plot.data.shape[0]} rows of {plot.data.shape[1]} values" if self.fmt.kind == "matrix"
                   else "the numbers, one row per point")
        header = f"{count} header line{'s' if count != 1 else ''}"
        if not count:
            note = f"No header: {numbers} alone"
        elif self.fmt.kind == "curves" and LABELS in chosen:
            note = f"{header}, the last one the columns' names and units; then {numbers}"
        else:
            note = f"{header}, then {numbers}"
        if self.fmt.kind == "matrix" and TITLE not in chosen:
            return note + "<br><span style='color:#a05a00'>Without its title, YiSPM will not recognise the file " \
                          "as a data matrix when it opens it again.</span>"
        if self.fmt.kind == "matrix" and LABELS not in chosen:
            return note + "<br><span style='color:#a05a00'>Without its column labels and units, the data matrix " \
                          "opened again in YiSPM has no size nor unit.</span>"
        return note
