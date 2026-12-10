# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Metadata in the names of exported files (File ▸ Batch Export ▸ Metadata fields...).

A file name is made of **fields**, in the order chosen, joined by a separator: the window's name and values of the
measurement — the setpoint (bias, current, tunnelling resistance, conductance), the lock-in (modulation, frequency),
the current amplifier's gain, the temperature and magnetic field, the date and time, the channel, the frame (size,
pixels), the sweep (range, points), the tip's position, the comment.  A field a window does not have (e.g. the scan
size of curves, a temperature the file does not record) is left out of that window's name.  E.g.
``PS_Al(111)_241111_340mK_00049_V1.1mV_I200nA_R5.5kOhm``.

:class:`NameFields` is the choice (which fields, their order, the separator, labels before the values, plain
characters only); :func:`compose` makes a window's name with it; :class:`NameFieldsDialog` is the window where it is
chosen (each field ticked or not, dragged into its order, an example of each and a preview of a whole name).
"""

from __future__ import annotations

import dataclasses
import html
import json
import math
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from PySide6 import QtCore, QtGui, QtWidgets

from ..core import session
from ..core.units import BASE_UNITS, prefixed_unit
from ..processing import CONDUCTANCE_QUANTUM, tunnelling_resistance
from . import export
from .data_windows import GridWindow, ImageWindow, SpectrumWindow
from .line_window import LineWindow
from .lockin_dialog import GAIN_KEYS, MODULATION_KEYS, header_number, info_value

SETTINGS_KEY = "batch_export/name_fields"
INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')  # (not in a file name on Windows)
SEPARATORS = (("Underscore  _", "_"), ("Hyphen  -", "-"), ("Space", " "))
# Characters written plainly (Plain characters only): units and signs that some programs and scripts mishandle
PLAIN = {"µ": "u", "μ": "u", "Ω": "Ohm", "−": "-", "×": "x", "°": "deg", "₀": "0", "²": "2", "³": "3"}
FREQUENCY_KEYS = ("Lock-in>Frequency (Hz)", "Lock-in>Frequency", "LockinFreq")


# ---------------------------------------------------------------------------------------------------- the values
def quantity(value: float, unit: str, digits: int = 4) -> str:
    """A value with the prefix of its size and its unit, without a space ("250nA", "-1.2mV", "340mK", "0.5T")."""
    factor, prefixed = prefixed_unit(value, "V")  # (the prefix by the size alone, whatever the unit)
    return f"{value / factor:.{digits}g}{prefixed[:-1]}{unit}"


def _header_items(metadata: dict, prefix: str = "") -> Iterator[tuple[str, object]]:
    """The entries of a file's header, those of a header grouped by module as "Module>Name"."""
    for key, value in (metadata or {}).items():
        if isinstance(value, dict):
            yield from _header_items(value, f"{prefix}{key}>")
        else:
            yield f"{prefix}{key}", value


def _number(value) -> float:
    try:
        return float(str(value).replace(",", ".").split()[0])
    except (TypeError, ValueError, IndexError):
        return math.nan


def _header_value(widget, words: tuple[str, ...], units: tuple[str, ...]) -> float:
    """The first header entry whose name has one of ``words`` and gives its unit as one of ``units`` ("(K)",
    "[K]"), as a number; NaN if none."""
    for key, value in _header_items(widget.dataset.metadata):
        name = key.lower()
        if any(word in name for word in words) and any(f"({u})" in key or f"[{u}]" in key for u in units):
            number = _number(value)
            if math.isfinite(number):
                return number
    return math.nan


def _setpoint(widget) -> tuple[float, float]:
    """(bias V, current A) of the setpoint: a window of curves' (the file's, else the first point of the sweep),
    else the file's."""
    if isinstance(widget, SpectrumWindow):
        bias, current, _source = widget.setpoint()
        return bias, current
    info = widget.dataset.info
    return info_value(info, "Bias", "V"), info_value(info, "Set point", "A")


def _junction(widget) -> tuple[float, float] | None:
    """(R, G) at the setpoint (a window of curves: as its Tunnelling resistance shows them); None without one."""
    try:
        if isinstance(widget, SpectrumWindow):
            return widget.resistance()
        return tunnelling_resistance(*_setpoint(widget))
    except ValueError:
        return None


def _date_parts(widget) -> tuple[str, str]:
    """("2024-11-13", "2138") of the file's date ("13.11.2024 21:38:20", "2024-11-13T21:38", "13/11/2024"…: the
    day first, as the files write it); "" for what it does not give."""
    text = str(widget.dataset.info.get("Date", "") or "")
    iso = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", text)
    day_first = re.search(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4}|\d{2})\b", text)
    if iso:
        year, month, day = iso.groups()
    elif day_first:
        day, month, year = day_first.groups()
        year = year if len(year) == 4 else f"20{year}"
    else:
        return "", ""
    if not (1 <= int(month) <= 12 and 1 <= int(day) <= 31):
        return "", ""
    clock = re.search(r"(?<!\d)(\d{1,2}):(\d{2})", text)  # (also "2026-10-17T09:05")
    return f"{year}-{int(month):02d}-{int(day):02d}", (f"{int(clock.group(1)):02d}{clock.group(2)}" if clock else "")


def _channel_names(widget) -> list[str]:
    """The signal shown: an image's or a map's channel, the curves ticked (their names)."""
    if isinstance(widget, SpectrumWindow):
        return list(dict.fromkeys(c.meta.get("Signal", c.name) for c in widget.shown_channels()))
    combo = getattr(widget, "combo_channel", None)
    if isinstance(widget, ImageWindow) and combo is not None:
        channels = widget.dataset.channels
        index = combo.currentIndex()
        return [channels[index].label] if 0 <= index < len(channels) else []
    return [combo.currentText()] if combo is not None and combo.currentText() else []


def _sweep(widget):
    """The sweep axis of curves, a grid or a line spectroscopy (None for an image)."""
    if isinstance(widget, SpectrumWindow):
        return widget.dataset.x
    if isinstance(widget, (GridWindow, LineWindow)):
        return widget.dataset.sweep
    return None


def _frame(widget) -> tuple[float, float, str, int, int] | None:
    """(width, height, unit, columns, rows) of an image's or a grid's frame; None for curves and lines."""
    ds = widget.dataset
    if isinstance(widget, ImageWindow):
        rows, cols = ds.shape
    elif isinstance(widget, GridWindow):
        rows, cols, _n = ds.shape
    else:
        return None
    return float(getattr(ds, "x_size", 0.0) or 0.0), float(getattr(ds, "y_size", 0.0) or 0.0), \
        getattr(ds, "xy_unit", "m"), cols, rows


def _bias(widget):
    bias = _setpoint(widget)[0]
    return [("V", quantity(bias, "V"))] if math.isfinite(bias) else []


def _current(widget):
    current = _setpoint(widget)[1]
    return [("I", quantity(abs(current), "A"))] if math.isfinite(current) else []


def _resistance(widget):
    junction = _junction(widget)
    return [("R", quantity(junction[0], "Ω"))] if junction else []


def _conductance(widget):
    junction = _junction(widget)
    return [("G", quantity(junction[1], "S"))] if junction else []


def _quantum(widget):
    junction = _junction(widget)
    if not junction:
        return []
    ratio = re.sub(r"e([+-])0*(\d)", lambda m: f"e{m.group(1).replace('+', '')}{m.group(2)}",
                   f"{junction[1] / CONDUCTANCE_QUANTUM:.4g}")  # ("5.456e-6", not "5.456e-06")
    return [("G", f"{ratio}G₀")]


# The values themselves (in SI, NaN when the file does not give them): also written in the files' headers
# (:mod:`.header_fields`)
def modulation_value(widget) -> float:
    """The bias modulation of the lock-in in V, as the file gives it."""
    value = info_value(widget.dataset.info, "Lock-in modulation", "V")
    if not math.isfinite(value):
        value = next((number * factor for key, factor in MODULATION_KEYS
                      if math.isfinite(number := header_number(widget.dataset.metadata, key))), math.nan)
    return value if math.isfinite(value) and value > 0 else math.nan


def frequency_value(widget) -> float:
    """The frequency of the lock-in in Hz."""
    value = header_number(widget.dataset.metadata, *FREQUENCY_KEYS)
    return value if math.isfinite(value) and value > 0 else math.nan


def gain_exponent(widget) -> float:
    """n of the current amplifier's gain, 10^n V/A."""
    for key, value in _header_items(widget.dataset.metadata):  # (e.g. "Current>Gain: LN 10^6")
        if key.lower().endswith("current>gain") and (match := re.search(r"10\s*\^\s*(\d+)", str(value))):
            return float(match.group(1))
    return next((value for key in GAIN_KEYS if 3 <= (value := header_number(widget.dataset.metadata, key)) <= 13),
                math.nan)


def temperature_value(widget) -> float:
    """The temperature in K the file records."""
    value = info_value(widget.dataset.info, "Temperature", "K")
    if not math.isfinite(value):
        value = _header_value(widget, ("temperature",), ("K",))
    return value if math.isfinite(value) and value > 0 else math.nan


def field_value(widget) -> float:
    """The magnetic field in T the file records."""
    value = info_value(widget.dataset.info, "Magnetic field", "T")
    return value if math.isfinite(value) else _header_value(widget, ("field", "magnet"), ("T",))


def _modulation(widget):
    value = modulation_value(widget)
    return [("Vmod", quantity(value, "V"))] if math.isfinite(value) else []


def _frequency(widget):
    value = frequency_value(widget)
    return [("f", quantity(value, "Hz"))] if math.isfinite(value) else []


def _gain(widget):
    """The current amplifier's gain, 10^n V/A: "Gain1e9"."""
    exponent = gain_exponent(widget)
    return [("Gain", f"1e{exponent:g}")] if math.isfinite(exponent) else []


def _temperature(widget):
    value = temperature_value(widget)
    return [("T", quantity(value, "K"))] if math.isfinite(value) else []


def _field(widget):
    value = field_value(widget)
    return [("B", quantity(value, "T"))] if math.isfinite(value) else []


def _date(widget):
    day = _date_parts(widget)[0]
    return [("", day)] if day else []


def _time(widget):
    clock = _date_parts(widget)[1]
    return [("", clock)] if clock else []


def _channel(widget):
    names = _channel_names(widget)
    return [("", "+".join(names))] if names else []


def _size(widget):
    frame = _frame(widget)
    if frame is None or not (frame[0] > 0 and frame[1] > 0):
        return []
    width, height, unit, _cols, _rows = frame
    factor, shown = prefixed_unit(max(width, height), unit) if unit in BASE_UNITS else (1.0, unit)
    return [("", f"{width / factor:.4g}x{height / factor:.4g}{shown}")]


def _pixels(widget):
    frame = _frame(widget)
    return [("", f"{frame[3]}x{frame[4]}px")] if frame is not None else []


def _sweep_range(widget):
    axis = _sweep(widget)
    if axis is None:
        return []
    values = [float(v) for v in axis.values if math.isfinite(float(v))]
    if len(values) < 2:
        return []
    first, last = values[0], values[-1]  # (as measured: its direction)
    factor, prefixed = prefixed_unit(max(abs(first), abs(last)), axis.unit) if axis.unit else (1.0, "")
    return [("", f"{first / factor:.4g}to{last / factor:.4g}{prefixed}")]


def _points(widget):
    axis = _sweep(widget)
    return [("", f"{len(axis.values)}pts")] if axis is not None and len(axis.values) else []


def _position(widget):
    metadata = widget.dataset.metadata
    x, y = header_number(metadata, "X (m)"), header_number(metadata, "Y (m)")
    return [("X", quantity(x, "m")), ("Y", quantity(y, "m"))] if math.isfinite(x) and math.isfinite(y) else []


def _comment(widget):
    text = str(widget.dataset.info.get("Comment", "") or "").strip()
    slug = re.sub(r"[-\s,;]*[\s,;][-\s,;]*|-{2,}", "-", INVALID.sub("-", text))  # (one hyphen between words)
    slug = slug.strip("-.")[:40].rstrip("-.")
    return [("", slug)] if slug else []


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    tip: str
    values: Callable[[object], list[tuple[str, str]]]  # the window -> (label, value) of each part ([]: none)


def _name(widget):
    return [("", export.file_stem(widget.dataset.name))]


FIELDS = (
    Field("name", "Window name", "The window's name, as Save As offers it (the file it comes from)", _name),
    Field("bias", "Bias (setpoint)", "The setpoint bias — before the feedback loop was opened for a spectrum: V",
          _bias),
    Field("current", "Current (setpoint)", "The setpoint current: I", _current),
    Field("resistance", "Tunnelling resistance (setpoint)", "R = |V / I| at the setpoint: R", _resistance),
    Field("conductance", "Conductance (setpoint)", "G = 1 / R at the setpoint: G", _conductance),
    Field("quantum", "Conductance in G₀ (setpoint)", "G / G₀ at the setpoint (G₀ = 2e²/h = 77.48 µS)", _quantum),
    Field("modulation", "Lock-in modulation", "The bias modulation of the lock-in, as the file gives it: Vmod",
          _modulation),
    Field("frequency", "Lock-in frequency", "The frequency of the lock-in: f", _frequency),
    Field("gain", "Current amplifier gain", "The gain of the current amplifier, 10^n V/A: Gain", _gain),
    Field("temperature", "Temperature", "The temperature the file records (not all of them do): T", _temperature),
    Field("field", "Magnetic field", "The magnetic field the file records (not all of them do): B", _field),
    Field("date", "Date", "The date of the measurement, year-month-day (e.g. 2024-11-13)", _date),
    Field("time", "Time", "The time of the measurement, hours and minutes (e.g. 2138)", _time),
    Field("channel", "Channel", "The signal shown: an image's or a map's channel, the curves ticked", _channel),
    Field("size", "Scan size", "The size of an image's or a grid's frame (e.g. 200x200nm)", _size),
    Field("pixels", "Pixels", "The pixels of an image or a grid, columns × rows (e.g. 256x256px)", _pixels),
    Field("sweep", "Sweep range", "The sweep of curves, a grid or a line, from its first to its last value "
                                  "(e.g. 1.1to-1.1mV)", _sweep_range),
    Field("points", "Sweep points", "The number of points of the sweep (e.g. 320pts)", _points),
    Field("position", "Tip position", "The tip's position the file records for a spectrum: X and Y", _position),
    Field("comment", "Comment", "The file's comment (its first 40 characters)", _comment),
)
BY_KEY = {f.key: f for f in FIELDS}


# ---------------------------------------------------------------------------------------------------- the choice
@dataclass
class NameFields:
    """Which fields make the file names, in which order, and how they are written."""

    order: list[str] = field(default_factory=lambda: [f.key for f in FIELDS])
    ticked: list[str] = field(default_factory=lambda: ["name"])  # (at first: the window's name alone, as before)
    separator: str = "_"
    labels: bool = True       # "V1.1mV" (else "1.1mV")
    plain: bool = True        # "uV", "Ohm" (else "µV", "Ω")

    def __post_init__(self):  # (fields added since a choice was saved: at the end; unknown ones dropped)
        self.order = [k for k in dict.fromkeys(self.order) if k in BY_KEY] + \
            [f.key for f in FIELDS if f.key not in self.order]
        self.ticked = [k for k in self.order if k in set(self.ticked)]

    def chosen(self) -> list[Field]:
        return [BY_KEY[key] for key in self.ticked]

    def summary(self) -> str:
        """The fields chosen, e.g. "Window name + Bias + Current"."""
        return " + ".join(f.label.replace(" (setpoint)", "") for f in self.chosen()) or "the windows' names"

    def to_json(self) -> str:
        return json.dumps(dataclasses.asdict(self))

    @classmethod
    def from_json(cls, text: str | None) -> NameFields:
        try:
            data = json.loads(text or "{}")
            known = {f.name for f in dataclasses.fields(cls)}
            fields = cls(**{key: value for key, value in data.items() if key in known})
        except (AttributeError, TypeError, ValueError):  # (not a choice saved by the program: e.g. a list)
            fields = cls()
        if fields.separator not in {sep for _name, sep in SEPARATORS}:
            fields.separator = "_"
        return fields

    @classmethod
    def load(cls, settings: QtCore.QSettings) -> NameFields:
        return cls.from_json(settings.value(SETTINGS_KEY, ""))

    def save(self, settings: QtCore.QSettings) -> None:
        settings.setValue(SETTINGS_KEY, self.to_json())


def field_text(widget, item: Field, fields: NameFields) -> str:
    """A field of a window as written in a file name ("V1.1mV", "X-234.8nm_Y-259.5nm"); "" when the window does not
    have it.  The window's name as it is; the others with their label (if asked), plain characters (if asked),
    no spaces nor characters a file name cannot have."""
    try:
        parts = item.values(widget)
    except (AttributeError, TypeError, ValueError, IndexError):  # (a window without it)
        parts = []
    if item.key == "name":
        return parts[0][1] if parts else ""
    written = []
    for label, value in parts:
        text = f"{label}{value}" if fields.labels else value
        if fields.plain:
            for character, plain in PLAIN.items():
                text = text.replace(character, plain)
        text = re.sub(r"\s+", "-", INVALID.sub("-", text).strip())  # (a minus sign in front kept: "-1.2mV")
        if text:
            written.append(text)
    return fields.separator.join(written)


def compose(widget, fields: NameFields) -> str:
    """The file name (without extension) of a window with the fields chosen, those it has, joined; "" if none."""
    texts = [field_text(widget, item, fields) for item in fields.chosen()]
    name = fields.separator.join(text for text in texts if text).strip(" .")
    return session.not_reserved(name) if name else ""  # (Windows' device names: CON, NUL... — "con_")


# ---------------------------------------------------------------------------------------------------- the window
class NameFieldsDialog(QtWidgets.QDialog):
    """The metadata fields of the exported files' names: each field ticked or not (an example of it from the first
    window, and in how many of the windows it is), dragged (or moved up and down) into its order; the separator,
    labels before the values, plain characters; a preview of a whole name."""

    def __init__(self, fields: NameFields, widgets: list, extension: str = "",
                 parent: QtWidgets.QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("File Name Metadata")
        self.widgets, self.extension = list(widgets), extension
        intro = QtWidgets.QLabel("Tick the information to put in the file names, in the order of the list (drag a "
                                 "field, or Up / Down).  A window without a field leaves it out of its name.")
        intro.setWordWrap(True)
        self.list = QtWidgets.QListWidget()
        self.list.setDragDropMode(QtWidgets.QAbstractItemView.DragDropMode.InternalMove)
        self.list.setDefaultDropAction(QtCore.Qt.DropAction.MoveAction)
        self.list.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        sample = self.widgets[0] if self.widgets else None
        for key in fields.order:
            item_field = BY_KEY[key]
            found = sum(1 for widget in self.widgets if field_text(widget, item_field, fields))
            example = field_text(sample, item_field, fields) if sample is not None else ""
            text = item_field.label + (f"   —   e.g. {example}" if example else "")
            text += f"   ({found} of {len(self.widgets)} windows)" if found < len(self.widgets) else ""
            item = QtWidgets.QListWidgetItem(text)
            item.setData(QtCore.Qt.ItemDataRole.UserRole, key)
            item.setFlags(item.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable | QtCore.Qt.ItemFlag.ItemIsDragEnabled)
            item.setFlags(item.flags() & ~QtCore.Qt.ItemFlag.ItemIsDropEnabled)  # (dropped between, not onto)
            item.setCheckState(QtCore.Qt.CheckState.Checked if key in fields.ticked
                               else QtCore.Qt.CheckState.Unchecked)
            item.setToolTip(item_field.tip + ("" if found else "\nNone of the windows to export has it."))
            if not found:
                item.setForeground(self.palette().color(QtGui.QPalette.ColorGroup.Disabled,
                                                        QtGui.QPalette.ColorRole.Text))
            self.list.addItem(item)
        self.btn_up, self.btn_down = QtWidgets.QPushButton("Up"), QtWidgets.QPushButton("Down")
        self.btn_reset = QtWidgets.QPushButton("Window name only")
        self.btn_reset.setToolTip("Only the window's name, as at first (the order of the list kept)")
        side = QtWidgets.QVBoxLayout()
        for button in (self.btn_up, self.btn_down):
            side.addWidget(button)
        side.addStretch(1)
        side.addWidget(self.btn_reset)
        lists = QtWidgets.QHBoxLayout()
        lists.addWidget(self.list, 1)
        lists.addLayout(side)

        self.combo_separator = QtWidgets.QComboBox()
        for name, separator in SEPARATORS:
            self.combo_separator.addItem(name, separator)
        self.combo_separator.setCurrentIndex(max(0, self.combo_separator.findData(fields.separator)))
        self.check_labels = QtWidgets.QCheckBox("Labels before the values (V1.1mV, I200nA, R5.5kOhm…)")
        self.check_labels.setChecked(fields.labels)
        self.check_plain = QtWidgets.QCheckBox("Plain characters only (u for µ, Ohm for Ω)")
        self.check_plain.setToolTip("Names that every program, script and file server reads alike")
        self.check_plain.setChecked(fields.plain)
        form = QtWidgets.QFormLayout()
        form.addRow("Separator:", self.combo_separator)
        form.addRow("", self.check_labels)
        form.addRow("", self.check_plain)
        self.preview = QtWidgets.QLabel()
        self.preview.setWordWrap(True)
        self.preview.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        box = QtWidgets.QGroupBox("Preview" + (f" ({sample.windowTitle()})" if sample is not None else ""))
        QtWidgets.QVBoxLayout(box).addWidget(self.preview)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addLayout(lists, 1)
        layout.addLayout(form)
        layout.addWidget(box)
        layout.addWidget(buttons)
        self.resize(620, 620)

        self.list.itemChanged.connect(self._update_preview)
        self.list.model().rowsMoved.connect(self._update_preview)
        self.combo_separator.currentIndexChanged.connect(self._update_preview)
        self.check_labels.toggled.connect(self._update_preview)
        self.check_plain.toggled.connect(self._update_preview)
        self.btn_up.clicked.connect(lambda: self.move(-1))
        self.btn_down.clicked.connect(lambda: self.move(1))
        self.btn_reset.clicked.connect(self.window_name_only)
        self._update_preview()

    def fields(self) -> NameFields:
        """The choice shown."""
        keys = [self.list.item(k).data(QtCore.Qt.ItemDataRole.UserRole) for k in range(self.list.count())]
        ticked = [key for k, key in enumerate(keys)
                  if self.list.item(k).checkState() == QtCore.Qt.CheckState.Checked]
        return NameFields(order=keys, ticked=ticked, separator=self.combo_separator.currentData(),
                          labels=self.check_labels.isChecked(), plain=self.check_plain.isChecked())

    def set_ticked(self, key: str, ticked: bool) -> None:
        """Tick (or untick) field ``key`` (as a click on its box)."""
        for k in range(self.list.count()):
            if self.list.item(k).data(QtCore.Qt.ItemDataRole.UserRole) == key:
                self.list.item(k).setCheckState(QtCore.Qt.CheckState.Checked if ticked
                                                else QtCore.Qt.CheckState.Unchecked)

    def move(self, step: int) -> None:
        """The selected field one place up (−1) or down (+1)."""
        row = self.list.currentRow()
        target = row + step
        if row < 0 or not 0 <= target < self.list.count():
            return
        item = self.list.takeItem(row)
        self.list.insertItem(target, item)
        self.list.setCurrentRow(target)
        self._update_preview()

    def window_name_only(self) -> None:
        for k in range(self.list.count()):
            key = self.list.item(k).data(QtCore.Qt.ItemDataRole.UserRole)
            self.list.item(k).setCheckState(QtCore.Qt.CheckState.Checked if key == "name"
                                            else QtCore.Qt.CheckState.Unchecked)

    def _update_preview(self, *_args) -> None:
        fields = self.fields()
        if not self.widgets:
            self.preview.setText("")
            return
        name = compose(self.widgets[0], fields) or export.file_stem(self.widgets[0].dataset.name)
        self.preview.setText(f"<b>{html.escape(name + self.extension)}</b>")
