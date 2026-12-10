# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Text generator (the Image and Curve tool bars, Process ▸ Text Generator...; user's wish): a text made of the
metadata of the active window — an image, a movie, curves, a grid or line spectroscopy, a gate or QPI map… —, the fields
chosen **in the order they were chosen**, each with its label (one's own if wished: e.g. V<sub>s</sub> for the sample
bias, I<sub>t</sub> for the tunnelling current, the letters lowered or raised with X₂ / X²), joined by a separator (a
comma at first), written on the map or the graph (then moved, changed or removed as any text there) or copied.  E.g.
``V<sub>s</sub> = 500 mV, I<sub>t</sub> = 100 pA, T = 4.3 K``.

Three kinds of fields (:func:`available`):

* the **measurement** fields (:data:`FIELDS`): values every window may have, worked out from its data whatever its file
  format — setpoint, tunnelling resistance, lock-in, temperature, field, date, frame, sweep, position, processing… —,
  under the same key for every window (``"bias"``);
* the entries of **Metadata ▸ General** of the window's data, by name (``"info:Scan speed"``);
* every entry of the file's **header**, by its name in the header (``"header:Bias>Bias (V)"``): a number whose unit the
  name gives (``(V)``, ``[nm]``) is written with the prefix of its size.

A field the window does not have is left out of its text.  :class:`TextChoice` is the choice (fields, labels, separator,
between a label and its value, digits, size): kept for the next start and in the sessions.  :func:`compose` makes the
parts of a window's text, :func:`marked_text` the text as written on a map (``\\n`` for a new line), :func:`html_text`
the text as written on a graph (HTML); :class:`TextGeneratorDialog` is the window where the choice is made.
"""

from __future__ import annotations

import dataclasses
import html
import json
import math
import numbers
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import GridData, ImageData, MovieData, SpectrumData
from ..core.units import BASE_UNITS, parse_unit, prefixed_unit
from ..processing import CONDUCTANCE_QUANTUM
from . import name_fields as nf
from .image_style import marked_html
from .lockin_dialog import header_number
from .metadata_view import format_value
from .text_format import HTML_ROLE, RichTextDelegate, letter_buttons
from .portable import figure_pt  # (texts of figures as large on macOS as elsewhere)

SETTINGS_KEY = "text_generator/choice"
SESSION_KEY = "text_generator"  # (its entry among the settings of a session)
INFO, HEADER = "info:", "header:"  # (the keys of the General entries and of the header's)
# Between two fields: (name in the list, text); a text of one's own: "Other"
SEPARATORS = (("Comma  ,", ", "), ("Semicolon  ;", "; "), ("Space", " "), ("Two spaces", "  "),
              ("Vertical bar  |", " | "), ("Slash  /", " / "), ("New line", "\n"))
OTHER = "Other..."
# Between a label and its value
JOINERS = (("Equals  V = 1 V", " = "), ("Colon  V: 1 V", ": "), ("Space  V 1 V", " "), ("Nothing  V1 V", ""))
MINUS = "−"
LONGEST = 120  # characters of a value of the header or of General at most (a long list: cut)
_UNIT_IN_NAME = re.compile(r"\s*[(\[]([^()\[\]]+)[)\]]\s*$")  # "Bias (V)", "Z [nm]"
_SCRIPT = re.compile(r"<(sub|sup)>(.*?)</\1>", re.IGNORECASE | re.DOTALL)
_SUPERSCRIPTS = str.maketrans("0123456789+-−=()n", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻⁼⁽⁾ⁿ")
_SUBSCRIPTS = str.maketrans("0123456789+-−=()aehiklmnoprstuvx", "₀₁₂₃₄₅₆₇₈₉₊₋₋₌₍₎ₐₑₕᵢₖₗₘₙₒₚᵣₛₜᵤᵥₓ")


# ---------------------------------------------------------------------------------------------------- the values
def _minus(text: str) -> str:
    """The minus signs before numbers as − (not the hyphen -)."""
    return re.sub(r"(?<![\w.])-(?=\d)", MINUS, text)


def significant(value: float, digits: int) -> str:
    """``value`` with ``digits`` significant digits, never as 5e+02 (500 with 2 digits: "500")."""
    if not math.isfinite(value) or value == 0:
        return _minus(f"{value:g}")
    text = f"{value:.{digits}g}"
    if "e" in text:
        rounded = float(text)
        text = f"{rounded:.{max(0, digits - 1 - math.floor(math.log10(abs(rounded))))}f}"
    return _minus(text)


def quantity(value: float | None, unit: str, digits: int) -> str:
    """A value in SI with the prefix of its size and its unit ("500 mV", "−1.2 nm"); "" for no value."""
    if value is None or not math.isfinite(value):
        return ""
    factor, shown = prefixed_unit(float(value), unit)
    return f"{significant(float(value) / factor, digits)} {shown}".strip()


def number(value: float, digits: int) -> str:
    """A plain number, ×10 to a power (raised) when very small or very large ("5.456×10<sup>−6</sup>")."""
    if not math.isfinite(value):
        return ""
    if value == 0 or 1e-3 <= abs(value) < 1e5:
        return significant(value, digits)
    exponent = math.floor(math.log10(abs(value)))
    mantissa = value / 10 ** exponent
    if round(abs(mantissa), digits - 1) >= 10:  # (9.9996 written 10 with 4 digits)
        mantissa, exponent = mantissa / 10, exponent + 1
    return f"{significant(mantissa, digits)}×10<sup>{_minus(str(exponent))}</sup>"


def plain_text(marked: str) -> str:
    """A marked text without its marks, the letters lowered or raised as such characters where they exist ("V_s"
    when not: "Vₛ", "10⁹"), for lists and tool tips."""
    def script(match: re.Match) -> str:
        lowered = match.group(1).lower() == "sub"
        inner = match.group(2)
        converted = inner.translate(_SUBSCRIPTS if lowered else _SUPERSCRIPTS)
        if all(a != b or not a.strip() for a, b in zip(inner, converted)):
            return converted
        return ("_" if lowered else "^") + inner
    return re.sub(r"</?(b|i|u)>", "", _SCRIPT.sub(script, marked), flags=re.IGNORECASE)


def _sweep(dataset):
    if isinstance(dataset, SpectrumData):
        return dataset.x
    if isinstance(dataset, GridData):
        return dataset.sweep
    return None


def _sweep_ends(dataset) -> tuple[float, float, int, str] | None:
    """(first, last, points, unit) of the sweep as measured; None without one."""
    axis = _sweep(dataset)
    if axis is None:
        return None
    values = [float(v) for v in axis.values if math.isfinite(float(v))]
    return (values[0], values[-1], len(axis.values), axis.unit) if len(values) >= 2 else None


def _frame(dataset) -> tuple[float, float, str, int, int] | None:
    """(width, height, unit, columns, rows) of an image's or a grid's frame; None for curves and lines."""
    if isinstance(dataset, ImageData):
        rows, cols = dataset.shape
    elif isinstance(dataset, GridData) and not dataset.is_line:
        rows, cols, _n = dataset.shape
    else:
        return None
    return float(dataset.x_size or 0.0), float(dataset.y_size or 0.0), dataset.xy_unit, cols, rows


def _scan(dataset) -> bool:
    """An image or a grid measured on a frame of the sample (not curves turned into an image)."""
    return _frame(dataset) is not None and not getattr(dataset, "axes", None)


def _bias(widget, digits):
    return quantity(nf._setpoint(widget)[0], "V", digits)


def _current(widget, digits):
    current = nf._setpoint(widget)[1]
    return quantity(abs(current), "A", digits) if math.isfinite(current) else ""


def _resistance(widget, digits):
    junction = nf._junction(widget)
    return quantity(junction[0], "Ω", digits) if junction else ""


def _conductance(widget, digits):
    junction = nf._junction(widget)
    return quantity(junction[1], "S", digits) if junction else ""


def _quantum(widget, digits):
    junction = nf._junction(widget)
    return f"{number(junction[1] / CONDUCTANCE_QUANTUM, digits)} G₀" if junction else ""


def _modulation(widget, digits):
    return quantity(nf.modulation_value(widget), "V", digits)


def _frequency(widget, digits):
    return quantity(nf.frequency_value(widget), "Hz", digits)


def _gain(widget, _digits):
    exponent = nf.gain_exponent(widget)
    return f"10<sup>{exponent:g}</sup> V/A" if math.isfinite(exponent) else ""


def _temperature(widget, digits):
    return quantity(nf.temperature_value(widget), "K", digits)


def _field(widget, digits):
    return quantity(nf.field_value(widget), "T", digits)


def _gate(widget, digits):
    """The gate voltage the file records (an entry "Gate…" in V or mV)."""
    for key, value in nf._header_items({**widget.dataset.info, **widget.dataset.metadata}):
        name = key.rsplit(">", 1)[-1]
        if "gate" not in name.lower():
            continue
        if isinstance(value, tuple) and len(value) == 2 and value[1] == "V":
            return quantity(float(value[0]), "V", digits)
        unit = _UNIT_IN_NAME.search(name)
        factor, si = parse_unit(unit.group(1)) if unit else (1.0, "")
        if si == "V" and math.isfinite(found := nf._number(value)):
            return quantity(found * factor, "V", digits)
    return ""


def _date(widget, _digits):
    return nf._date_parts(widget)[0]


def _time(widget, _digits):
    clock = nf._date_parts(widget)[1]
    return f"{clock[:2]}:{clock[2:]}" if clock else ""


def _date_time(widget, _digits):
    return str(widget.dataset.info.get("Date", "") or "").strip()


def _name(widget, _digits):
    return widget.dataset.name


def _file(widget, _digits):
    return Path(widget.dataset.source_path).name


def _folder(widget, _digits):
    return str(Path(widget.dataset.source_path).parent)


def _format(widget, _digits):
    return str(widget.dataset.source_format or "")


def _content(widget, _digits):
    return widget.dataset.summary()


def _channel(widget, _digits):
    return ", ".join(nf._channel_names(widget))


def _size(widget, digits):
    frame = _frame(widget.dataset)
    if frame is None or not _scan(widget.dataset) or not (frame[0] > 0 and frame[1] > 0):
        return ""
    width, height, unit, _cols, _rows = frame
    factor, shown = prefixed_unit(max(width, height), unit) if unit in BASE_UNITS else (1.0, unit)
    return f"{significant(width / factor, digits)} × {significant(height / factor, digits)} {shown}"


def _pixels(widget, _digits):
    frame = _frame(widget.dataset)
    return f"{frame[3]} × {frame[4]} px" if frame is not None else ""


def _angle(widget, digits):
    if not _scan(widget.dataset):
        return ""
    return f"{significant(float(widget.dataset.angle), digits)}°"


def _centre(widget, digits):
    dataset = widget.dataset
    if not _scan(dataset):
        return ""
    unit = dataset.xy_unit
    return f"({quantity(dataset.x_offset, unit, digits)}, {quantity(dataset.y_offset, unit, digits)})"


def _sweep_signal(widget, _digits):
    axis = _sweep(widget.dataset)
    return f"{axis.name} ({axis.unit})" if axis is not None and axis.unit else (axis.name if axis is not None else "")


def _sweep_range(widget, digits):
    ends = _sweep_ends(widget.dataset)
    if ends is None:
        return ""
    first, last, _points, unit = ends
    return f"{quantity(first, unit, digits)} … {quantity(last, unit, digits)}"


def _sweep_points(widget, _digits):
    axis = _sweep(widget.dataset)
    return f"{len(axis.values)} points" if axis is not None and len(axis.values) else ""


def _sweep_step(widget, digits):
    ends = _sweep_ends(widget.dataset)
    if ends is None or ends[2] < 2:
        return ""
    first, last, points, unit = ends
    return quantity(abs(last - first) / (points - 1), unit, digits)


def _spectra(widget, _digits):
    """How many spectra: a grid's (columns × rows), a line's, the curves shown of a window of curves."""
    dataset = widget.dataset
    if isinstance(dataset, GridData):
        rows, cols, _n = dataset.shape
        return f"{cols} spectra" if dataset.is_line else f"{cols} × {rows} spectra"
    if isinstance(dataset, SpectrumData):
        shown = widget.shown_channels() if hasattr(widget, "shown_channels") else dataset.channels
        return f"{len(shown)} curve{'s' if len(shown) != 1 else ''}"
    return ""


def _length(widget, digits):
    dataset = widget.dataset
    if isinstance(dataset, GridData) and dataset.is_line and dataset.x_size:
        return quantity(dataset.x_size, dataset.xy_unit, digits)
    return ""


def _position(widget, digits):
    dataset = widget.dataset
    position = getattr(dataset, "position", None)
    if position is None:
        x, y = header_number(dataset.metadata, "X (m)"), header_number(dataset.metadata, "Y (m)")
        position = (x, y) if math.isfinite(x) and math.isfinite(y) else None
    if position is None:
        return ""
    return f"({quantity(position[0], 'm', digits)}, {quantity(position[1], 'm', digits)})"


def _frames(widget, _digits):
    dataset = widget.dataset
    return f"{len(dataset.channels)} frames" if isinstance(dataset, MovieData) else ""


def _processing(widget, _digits):
    return widget.processing_text() if hasattr(widget, "processing_text") else ""


def _comment(widget, _digits):
    text = str(widget.dataset.info.get("Comment", "") or "").strip()
    return " / ".join(line.strip() for line in text.splitlines() if line.strip())


@dataclass(frozen=True)
class Field:
    """A measurement field: its key, its name in the list, its label at first (marked: <sub>, <sup>…), a tool tip and
    its value in a window (marked; "" when the window does not have it), with ``digits`` significant digits."""

    key: str
    name: str
    label: str
    tip: str
    value: Callable[[object, int], str]


FIELDS = (
    Field("bias", "Bias (setpoint)", "V<sub>s</sub>", "The setpoint bias (of a spectrum: before the feedback loop was "
          "opened)", _bias),
    Field("current", "Current (setpoint)", "I<sub>t</sub>", "The setpoint tunnelling current (its size)", _current),
    Field("resistance", "Tunnelling resistance", "R<sub>t</sub>", "R = |V / I| at the setpoint", _resistance),
    Field("conductance", "Conductance", "G", "G = 1 / R at the setpoint", _conductance),
    Field("quantum", "Conductance in G₀", "G", "G / G₀ at the setpoint (G₀ = 2e²/h = 77.48 µS)", _quantum),
    Field("modulation", "Lock-in modulation", "V<sub>mod</sub>", "The bias modulation of the lock-in, as the file "
          "gives it", _modulation),
    Field("frequency", "Lock-in frequency", "f<sub>mod</sub>", "The frequency of the lock-in", _frequency),
    Field("gain", "Current amplifier gain", "Gain", "The gain of the current amplifier, 10^n V/A", _gain),
    Field("temperature", "Temperature", "T", "The temperature the file records (not all of them do)", _temperature),
    Field("field", "Magnetic field", "B", "The magnetic field the file records (not all of them do)", _field),
    Field("gate", "Gate voltage", "V<sub>g</sub>", "The gate voltage the file records (an entry named Gate…)", _gate),
    Field("date", "Date", "", "The date of the measurement, year-month-day", _date),
    Field("time", "Time", "", "The time of the measurement, hours:minutes", _time),
    Field("date_time", "Date and time (as the file writes it)", "", "The date and time as the file writes them",
          _date_time),
    Field("name", "Window name", "", "The window's name (the file it comes from)", _name),
    Field("file", "File", "", "The name of the file the data come from", _file),
    Field("folder", "Folder", "", "The folder of the file the data come from", _folder),
    Field("format", "File format", "", "The format of the file the data come from", _format),
    Field("content", "Content", "", "What the data are (pixels and size, curves, spectra…), as Metadata ▸ General "
          "says", _content),
    Field("channel", "Channel", "", "The signal shown: an image's or a map's channel, the curves ticked", _channel),
    Field("size", "Scan size", "", "The size of an image's or a grid's frame (width × height)", _size),
    Field("pixels", "Pixels", "", "The pixels of an image or a grid, columns × rows", _pixels),
    Field("angle", "Scan angle", "θ", "The scan rotation of an image's or a grid's frame (counter-clockwise)",
          _angle),
    Field("centre", "Frame centre", "Centre", "X and Y of the centre of an image's or a grid's frame", _centre),
    Field("sweep_signal", "Sweep signal", "Sweep", "What the curves, the grid or the line are measured against",
          _sweep_signal),
    Field("sweep", "Sweep range", "", "The sweep from its first to its last value, as measured", _sweep_range),
    Field("points", "Sweep points", "", "The number of points of the sweep", _sweep_points),
    Field("step", "Sweep step", "Step", "The step between two points of the sweep", _sweep_step),
    Field("spectra", "Spectra / curves", "", "How many spectra: a grid's (columns × rows), a line's; the curves shown",
          _spectra),
    Field("length", "Line length", "L", "The length of a line spectroscopy", _length),
    Field("position", "Tip position", "(X, Y)", "The tip's position the file records for a spectrum", _position),
    Field("frames", "Frames", "", "The frames of a movie", _frames),
    Field("processing", "Processing", "Processing", "The processing of the window, step by step in the order applied",
          _processing),
    Field("comment", "Comment", "", "The file's comment (its lines joined by /)", _comment),
)
BY_KEY = {f.key: f for f in FIELDS}


def _header_name(key: str) -> str:
    """The name of a header entry without its group(s) and unit ("Bias>Bias (V)" -> "Bias")."""
    return _UNIT_IN_NAME.sub("", key.rsplit(">", 1)[-1]).strip() or key


def _cut(text: str) -> str:
    text = " / ".join(line.strip() for line in str(text).splitlines() if line.strip())
    return text if len(text) <= LONGEST else text[:LONGEST - 1].rstrip() + "…"


def info_text(value, digits: int) -> str:
    """An entry of Metadata ▸ General written: a quantity (value in SI, unit) with its prefix; else as listed."""
    if isinstance(value, tuple) and len(value) == 2 and isinstance(value[1], str) \
            and isinstance(value[0], numbers.Real) and not isinstance(value[0], bool):
        return quantity(float(value[0]), value[1], digits)
    return _cut(format_value(value))


def header_text(key: str, value, digits: int) -> str:
    """An entry of the file's header written: a number whose unit its name gives ("Bias (V)", "Z [nm]") with the
    prefix of its size ("500 mV"); else as the header has it."""
    unit = _UNIT_IN_NAME.search(key.rsplit(">", 1)[-1])
    if unit and not isinstance(value, (list, tuple, dict)):
        found = nf._number(value)
        factor, si = parse_unit(unit.group(1))
        numeric = re.fullmatch(r"\s*[-+]?[\d.,]+(e[-+]?\d+)?\s*", str(value), re.IGNORECASE)
        if math.isfinite(found) and numeric and si in BASE_UNITS:
            return quantity(found * factor, si, digits)
        if math.isfinite(found) and numeric and re.fullmatch(r"[A-Za-zµΩ°%/·²³]{1,8}", si):  # ("deg", "Hz/V"…)
            return f"{significant(found, digits)} {si}"
    return _cut(format_value(value))


def field_name(key: str) -> str:
    """The name of a field in the lists ("Bias (setpoint)", "General ▸ Scan speed", "Header ▸ Bias ▸ Bias (V)")."""
    if key.startswith(INFO):
        return f"General ▸ {key[len(INFO):]}"
    if key.startswith(HEADER):
        return "Header ▸ " + key[len(HEADER):].replace(">", " ▸ ")
    return BY_KEY[key].name if key in BY_KEY else key


def default_label(key: str) -> str:
    """The label of a field at first (marked)."""
    if key.startswith(INFO):
        return key[len(INFO):]
    if key.startswith(HEADER):
        return _header_name(key[len(HEADER):])
    return BY_KEY[key].label if key in BY_KEY else ""


def field_value(widget, key: str, digits: int = 4) -> str:
    """The value of field ``key`` in ``widget`` (marked: <sup>…), "" when it does not have it."""
    dataset = getattr(widget, "dataset", None)
    if dataset is None:
        return ""
    try:
        if key.startswith(INFO):
            name = key[len(INFO):]
            return info_text(dataset.info[name], digits) if name in dataset.info else ""
        if key.startswith(HEADER):
            name = key[len(HEADER):]
            found = dict(nf._header_items(dataset.metadata))
            return header_text(name, found[name], digits) if name in found else ""
        return BY_KEY[key].value(widget, digits) if key in BY_KEY else ""
    except (AttributeError, TypeError, ValueError, IndexError, KeyError, ZeroDivisionError):  # (a window without it)
        return ""


def available(widget, digits: int = 4) -> Iterator[tuple[str, str, str]]:
    """Every field a window may have: (group, key, value) — the measurement fields (value "" when it has none), the
    entries of its Metadata ▸ General, every entry of its file's header."""
    for item in FIELDS:
        yield "Measurement", item.key, field_value(widget, item.key, digits)
    dataset = getattr(widget, "dataset", None)
    if dataset is None:
        return
    for name, value in dataset.info.items():
        try:
            yield "General", INFO + str(name), info_text(value, digits)
        except (TypeError, ValueError):
            continue
    for name, value in nf._header_items(dataset.metadata):
        try:
            yield "File header", HEADER + name, header_text(name, value, digits)
        except (TypeError, ValueError):
            continue


# ---------------------------------------------------------------------------------------------------- the choice
@dataclass
class TextChoice:
    """The text generator's choice: the fields (keys, in the order chosen), the labels of one's own (key -> marked
    label; the others: as at first), the separator between two fields, the text between a label and its value, the
    significant digits of the numbers and the size of the text written (points)."""

    fields: list[str] = field(default_factory=lambda: ["bias", "current"])
    labels: dict[str, str] = field(default_factory=dict)
    separator: str = ", "
    joiner: str = " = "
    digits: int = 4
    size: float = 12.0

    def __post_init__(self):
        self.fields = [str(k) for k in dict.fromkeys(self.fields or [])]
        self.labels = {str(k): str(v) for k, v in (self.labels or {}).items()}
        self.digits = min(8, max(1, int(self.digits)))
        self.size = min(96.0, max(4.0, float(self.size)))
        self.separator, self.joiner = str(self.separator), str(self.joiner)

    def label(self, key: str) -> str:
        return self.labels.get(key, default_label(key))

    def set_label(self, key: str, label: str) -> None:
        """Field ``key``'s label (as at first: no label of one's own kept)."""
        if label == default_label(key):
            self.labels.pop(key, None)
        else:
            self.labels[key] = label

    def to_dict(self) -> dict:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, data) -> TextChoice:
        try:
            known = {f.name for f in dataclasses.fields(cls)}
            return cls(**{key: value for key, value in dict(data or {}).items() if key in known})
        except (TypeError, ValueError):
            return cls()

    @classmethod
    def load(cls, settings: QtCore.QSettings) -> TextChoice:
        try:
            return cls.from_dict(json.loads(settings.value(SETTINGS_KEY, "") or "{}"))
        except (TypeError, ValueError):
            return cls()

    def save(self, settings: QtCore.QSettings) -> None:
        settings.setValue(SETTINGS_KEY, json.dumps(self.to_dict(), ensure_ascii=False))


def compose(widget, choice: TextChoice) -> list[tuple[str, str, str]]:
    """The parts of a window's text: (key, label, value) of each field chosen that it has, in the order chosen."""
    parts = []
    for key in choice.fields:
        value = field_value(widget, key, choice.digits)
        if value:
            parts.append((key, choice.label(key), value))
    return parts


def _joined(parts: list[tuple[str, str, str]], choice: TextChoice) -> list[str]:
    return [f"{label}{choice.joiner}{value}" if label else value for _key, label, value in parts]


def marked_text(widget, choice: TextChoice) -> str:
    """The text as written on a map (:class:`.image_style.ImageText`): as typed, with its <sub>, <sup>, <b>… marks
    and a line break for New line; "" when the window has none of the fields."""
    return choice.separator.join(_joined(compose(widget, choice), choice))


def html_text(widget, choice: TextChoice) -> str:
    """The text as written on a graph (HTML, as its texts are)."""
    return marked_html(marked_text(widget, choice)).replace("\n", "<br>")


# ---------------------------------------------------------------------------------------------------- the window
class TextGeneratorDialog(QtWidgets.QDialog):
    """The metadata of the active window (``widget``) to tick — those of a measurement, of Metadata ▸ General, of
    the file's header (Search: by name or value) —, the fields ticked in the order ticked (dragged, or Up / Down, into
    another), the label of the one chosen (one's own: X₂ / X² lower / raise letters, e.g. V<sub>s</sub>; Default: as
    at first), the separator, between a label and its value, the digits and the size; a preview of the text.  *Write
    on the map / graph* (``target``: "map" or "graph") accepts the dialog; *Copy* puts the text on the clipboard."""

    def __init__(self, widget, choice: TextChoice, target: str = "map", parent: QtWidgets.QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Text Generator")
        self.widget, self.target = widget, target
        self._choice = TextChoice.from_dict(choice.to_dict())
        self._busy = False
        title = widget.windowTitle() or widget.dataset.name

        # ---- the metadata of the window
        self.edit_search = QtWidgets.QLineEdit()
        self.edit_search.setPlaceholderText("Search a field or a value")
        self.edit_search.setClearButtonEnabled(True)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setColumnCount(2)
        self.tree.setHeaderLabels(["Metadata", "Value"])
        self.tree.setToolTip("Tick a field: it goes at the end of the text (the order you tick them in)")
        self.tree.setAlternatingRowColors(True)
        self._items: dict[str, QtWidgets.QTreeWidgetItem] = {}
        self._groups: dict[str, QtWidgets.QTreeWidgetItem] = {}
        self._values: dict[str, str] = {}
        self._fill_tree()
        left = QtWidgets.QGroupBox(f"Metadata of {title}")
        column = QtWidgets.QVBoxLayout(left)
        column.addWidget(self.edit_search)
        column.addWidget(self.tree, 1)

        # ---- the fields of the text, in order
        self.list = QtWidgets.QListWidget()
        self.list.setDragDropMode(QtWidgets.QAbstractItemView.DragDropMode.InternalMove)
        self.list.setDefaultDropAction(QtCore.Qt.DropAction.MoveAction)
        self.list.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setToolTip("The fields of the text, in this order: drag one (or Up / Down) to move it")
        # (each field as it is written — V<sub>s</sub>, f<sub>mod</sub>, 10<sup>9</sup> lowered or raised alike —, not
        # as plain text, which lowers only some letters: "Vₛ" beside "f_mod", user's wish)
        self.list.setItemDelegate(RichTextDelegate(self.list))
        self.btn_up, self.btn_down = QtWidgets.QPushButton("Up"), QtWidgets.QPushButton("Down")
        self.btn_remove, self.btn_clear = QtWidgets.QPushButton("Remove"), QtWidgets.QPushButton("Clear")
        self.btn_remove.setToolTip("Leave the field chosen out of the text")
        self.btn_clear.setToolTip("Leave every field out of the text")
        side = QtWidgets.QVBoxLayout()
        for button in (self.btn_up, self.btn_down, self.btn_remove, self.btn_clear):
            side.addWidget(button)
        side.addStretch(1)
        lists = QtWidgets.QHBoxLayout()
        lists.addWidget(self.list, 1)
        lists.addLayout(side)
        self.edit_label = QtWidgets.QLineEdit()
        self.edit_label.setToolTip("The label of the field chosen, before its value (your own name for it; empty: "
                                   "the value alone).  X₂ / X²: the letters chosen lowered / raised (e.g. V<sub>s</sub>, "
                                   "I<sub>t</sub>); B, I, U: bold, italic, underlined; Ω: Greek letters and symbols")
        letters, self.letter_buttons = letter_buttons(self.edit_label, hint=False)
        self.btn_default = QtWidgets.QPushButton("Default")
        self.btn_default.setToolTip("The label of the field as at first")
        label_row = QtWidgets.QHBoxLayout()
        label_row.addWidget(self.edit_label, 1)
        label_row.addWidget(letters)
        label_row.addWidget(self.btn_default)
        self.label_box = QtWidgets.QWidget()
        label_form = QtWidgets.QFormLayout(self.label_box)
        label_form.setContentsMargins(0, 0, 0, 0)
        label_form.addRow("Label:", label_row)
        right = QtWidgets.QGroupBox("Text, in this order")
        column = QtWidgets.QVBoxLayout(right)
        column.addLayout(lists, 1)
        column.addWidget(self.label_box)

        splitter = QtWidgets.QSplitter()
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setChildrenCollapsible(False)
        splitter.setSizes([480, 420])

        # ---- how the fields are written
        self.combo_separator = QtWidgets.QComboBox()
        for name, text in SEPARATORS:
            self.combo_separator.addItem(name, text)
        self.combo_separator.addItem(OTHER, None)
        self.combo_separator.setToolTip("Between two fields (a comma at first)")
        self.edit_separator = QtWidgets.QLineEdit()
        self.edit_separator.setToolTip("Your own text between two fields")
        self.edit_separator.setMaximumWidth(90)
        self.combo_joiner = QtWidgets.QComboBox()
        for name, text in JOINERS:
            self.combo_joiner.addItem(name, text)
        self.combo_joiner.setToolTip("Between a label and its value")
        self.spin_digits = QtWidgets.QSpinBox()
        self.spin_digits.setRange(1, 8)
        self.spin_digits.setToolTip("Significant digits of the numbers")
        self.spin_size = QtWidgets.QDoubleSpinBox()
        self.spin_size.setRange(4.0, 96.0)
        self.spin_size.setDecimals(1)
        self.spin_size.setSuffix(" pt")
        self.spin_size.setToolTip(f"Size of the text written on the {target}")
        layout_row = QtWidgets.QHBoxLayout()
        for text, control in (("Separator:", self.combo_separator), ("", self.edit_separator),
                              ("Between label and value:", self.combo_joiner), ("Digits:", self.spin_digits),
                              ("Size:", self.spin_size)):
            if text:
                layout_row.addWidget(QtWidgets.QLabel(text))
            layout_row.addWidget(control)
        layout_row.addStretch(1)

        # ---- the text
        self.preview = QtWidgets.QLabel()
        self.preview.setTextFormat(QtCore.Qt.TextFormat.RichText)
        self.preview.setWordWrap(True)
        self.preview.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.preview.setMinimumHeight(48)
        self.preview.setContentsMargins(8, 6, 8, 6)
        colours = ("#3c3c3c", "white") if target == "map" else ("white", "black")  # (as written there at first)
        self.preview.setStyleSheet(f"QLabel {{ background:{colours[0]}; color:{colours[1]}; border:1px solid #999; }}")
        preview_box = QtWidgets.QGroupBox("Text")
        QtWidgets.QVBoxLayout(preview_box).addWidget(self.preview)

        self.buttons = QtWidgets.QDialogButtonBox()
        self.btn_write = self.buttons.addButton(f"Write on the {target}", QtWidgets.QDialogButtonBox.ButtonRole.AcceptRole)
        self.btn_write.setToolTip(f"Write the text on the {target} (top left; drag it to its place, double-click it to "
                                  "change it, click it and press Delete to remove it)")
        self.btn_copy = self.buttons.addButton("Copy", QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        self.btn_copy.setToolTip("Copy the text (with its subscripts and superscripts where they are kept)")
        self.buttons.addButton(QtWidgets.QDialogButtonBox.StandardButton.Close)
        self.btn_write.setDefault(True)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        intro = QtWidgets.QLabel("Tick the metadata to write, in the order you want them; give a field your own label "
                                 "if you wish.  A window without a field leaves it out of its text.  The choice is kept "
                                 "for the next time (and in the sessions saved).")
        intro.setWordWrap(True)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addWidget(splitter, 1)
        layout.addLayout(layout_row)
        layout.addWidget(preview_box)
        layout.addWidget(self.buttons)
        self.resize(960, 640)

        self._show_options()
        self._refresh_list(self._choice.fields[0] if self._choice.fields else None)
        self.tree.itemChanged.connect(self._ticked)
        self.edit_search.textChanged.connect(self._filter)
        self.list.currentRowChanged.connect(self._chosen)
        self.list.model().rowsMoved.connect(self._moved)
        self.btn_up.clicked.connect(lambda: self.move(-1))
        self.btn_down.clicked.connect(lambda: self.move(1))
        self.btn_remove.clicked.connect(self.remove_chosen)
        self.btn_clear.clicked.connect(self.clear)
        self.edit_label.textChanged.connect(self._label_edited)
        self.btn_default.clicked.connect(self.default_label)
        self.combo_separator.currentIndexChanged.connect(self._options_changed)
        self.edit_separator.textChanged.connect(self._options_changed)
        self.combo_joiner.currentIndexChanged.connect(self._options_changed)
        self.spin_digits.valueChanged.connect(self._digits_changed)
        self.spin_size.valueChanged.connect(self._options_changed)
        self.btn_copy.clicked.connect(self.copy)

    # ------------------------------------------------------------------ the metadata
    def _fill_tree(self) -> None:
        busy, self._busy = self._busy, True
        self.tree.clear()
        self._items.clear()
        self._groups.clear()
        disabled = self.palette().color(QtGui.QPalette.ColorGroup.Disabled, QtGui.QPalette.ColorRole.Text)
        for group, key, value in available(self.widget, self._choice.digits):
            parent = self._groups.get(group)
            if parent is None:
                parent = self._groups[group] = QtWidgets.QTreeWidgetItem(self.tree, [group, ""])
                parent.setFlags(parent.flags() & ~QtCore.Qt.ItemFlag.ItemIsUserCheckable)
            name = BY_KEY[key].name if key in BY_KEY else key.split(":", 1)[1].replace(">", " ▸ ")
            item = QtWidgets.QTreeWidgetItem(parent, [name, plain_text(value) if value else "—"])
            item.setData(0, QtCore.Qt.ItemDataRole.UserRole, key)
            item.setFlags(item.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(0, QtCore.Qt.CheckState.Checked if key in self._choice.fields
                               else QtCore.Qt.CheckState.Unchecked)
            tip = BY_KEY[key].tip if key in BY_KEY else field_name(key)
            item.setToolTip(0, tip + ("" if value else "\nThis window does not have it."))
            item.setToolTip(1, plain_text(value))
            if not value:
                item.setForeground(0, disabled)
                item.setForeground(1, disabled)
            self._items[key] = item
            self._values[key] = value
        for group, parent in self._groups.items():
            parent.setText(1, f"{parent.childCount()} fields")
            parent.setExpanded(group != "File header" or parent.childCount() <= 40)
        self.tree.resizeColumnToContents(0)
        self.tree.setColumnWidth(0, min(self.tree.columnWidth(0), 300))
        self._busy = busy

    def _filter(self, text: str) -> None:
        """Search: the fields whose name or value has the text typed (every field when nothing is typed)."""
        words = text.strip().lower()
        for group in self._groups.values():
            shown = 0
            for k in range(group.childCount()):
                item = group.child(k)
                hit = not words or words in item.text(0).lower() or words in item.text(1).lower()
                item.setHidden(not hit)
                shown += hit
            group.setHidden(not shown)
            if words and shown:
                group.setExpanded(True)

    def set_ticked(self, key: str, ticked: bool = True) -> None:
        """Tick (or untick) field ``key`` (as a click on its box): ticked, at the end of the text."""
        item = self._items.get(key)
        if item is not None:
            item.setCheckState(0, QtCore.Qt.CheckState.Checked if ticked else QtCore.Qt.CheckState.Unchecked)
        elif not ticked and key in self._choice.fields:  # (a field this window does not list)
            self._choice.fields.remove(key)
            self._refresh_list(None)

    def _ticked(self, item: QtWidgets.QTreeWidgetItem, column: int) -> None:
        key = item.data(0, QtCore.Qt.ItemDataRole.UserRole)
        if self._busy or column != 0 or key is None:
            return
        fields = self._choice.fields
        if item.checkState(0) == QtCore.Qt.CheckState.Checked:
            if key not in fields:
                fields.append(key)  # (the order of ticking: user's wish)
            self._refresh_list(key)
        else:
            if key in fields:
                fields.remove(key)
            self._refresh_list(None)

    # ------------------------------------------------------------------ the fields of the text
    def _value(self, key: str) -> str:
        return self._values[key] if key in self._values else field_value(self.widget, key, self._choice.digits)

    def _refresh_list(self, current: str | None) -> None:
        """The fields of the text, in order (``current`` chosen; None: the row chosen kept where it can)."""
        busy, self._busy = self._busy, True
        row = self.list.currentRow()
        self.list.clear()
        disabled = self.palette().color(QtGui.QPalette.ColorGroup.Disabled, QtGui.QPalette.ColorRole.Text)
        for key in self._choice.fields:
            value, label = self._value(key), self._choice.label(key)
            item = QtWidgets.QListWidgetItem()
            if value:
                self._show_field(item, label, value)
            else:
                text = f"{field_name(key)}   (not in this window)"
                item.setText(text)
                item.setData(HTML_ROLE, html.escape(text, quote=False))  # (drawn as the others)
            item.setData(QtCore.Qt.ItemDataRole.UserRole, key)
            item.setToolTip(field_name(key))
            item.setFlags(item.flags() & ~QtCore.Qt.ItemFlag.ItemIsDropEnabled)  # (dropped between, not onto)
            if not value:
                item.setForeground(disabled)
            self.list.addItem(item)
        self._busy = busy
        if current in self._choice.fields:
            row = self._choice.fields.index(current)
        self.list.setCurrentRow(min(max(row, 0), self.list.count() - 1) if self.list.count() else -1)
        self._chosen(self.list.currentRow())
        self._update_preview()

    def _chosen_key(self) -> str | None:
        item = self.list.currentItem()
        return item.data(QtCore.Qt.ItemDataRole.UserRole) if item is not None else None

    def _chosen(self, _row: int = -1) -> None:
        """The label field shows the label of the field chosen (none chosen: off)."""
        key = self._chosen_key()
        self.label_box.setEnabled(key is not None)
        for button in (self.btn_up, self.btn_down, self.btn_remove):
            button.setEnabled(key is not None)
        self.btn_clear.setEnabled(bool(self._choice.fields))
        busy, self._busy = self._busy, True
        self.edit_label.setText(self._choice.label(key) if key is not None else "")
        self._busy = busy

    def _moved(self, *_args) -> None:
        """Dragged into another order: the text follows the list."""
        self._choice.fields = [self.list.item(k).data(QtCore.Qt.ItemDataRole.UserRole) for k in range(self.list.count())]
        self._refresh_list(self._chosen_key())

    def move(self, step: int) -> None:
        """The field chosen one place up (−1) or down (+1) in the text."""
        key = self._chosen_key()
        fields = self._choice.fields
        if key is None or not 0 <= fields.index(key) + step < len(fields):
            return
        index = fields.index(key)
        fields.insert(index + step, fields.pop(index))
        self._refresh_list(key)

    def remove_chosen(self) -> None:
        key = self._chosen_key()
        if key is not None:
            self.set_ticked(key, False)

    def clear(self) -> None:
        """Every field out of the text."""
        busy, self._busy = self._busy, True
        for item in self._items.values():
            item.setCheckState(0, QtCore.Qt.CheckState.Unchecked)
        self._busy = busy
        self._choice.fields = []
        self._refresh_list(None)

    def _label_edited(self, text: str) -> None:
        key = self._chosen_key()
        if self._busy or key is None:
            return
        self._choice.set_label(key, text)
        item = self.list.currentItem()
        value = self._value(key)
        if value:
            self._show_field(item, text, value)
        self._update_preview()

    def _show_field(self, item: QtWidgets.QListWidgetItem, label: str, value: str) -> None:
        """A row of the list: the field as written (its label lowered, raised… as on the map: drawn as rich text), and
        as plain text (dragged, read aloud)."""
        marked = f"{label}{self._choice.joiner}{value}" if label else value
        item.setText(plain_text(marked))
        item.setData(HTML_ROLE, marked_html(marked))

    def set_label(self, key: str, label: str) -> None:
        """Field ``key``'s own label (as typed in the label field)."""
        self._choice.set_label(key, label)
        self._refresh_list(key)

    def default_label(self) -> None:
        key = self._chosen_key()
        if key is not None:
            self.edit_label.setText(default_label(key))

    # ------------------------------------------------------------------ how the fields are written
    def _show_options(self) -> None:
        busy, self._busy = self._busy, True
        choice = self._choice
        index = self.combo_separator.findData(choice.separator)
        self.combo_separator.setCurrentIndex(index if index >= 0 else self.combo_separator.count() - 1)
        self.edit_separator.setText(choice.separator if index < 0 else "")
        self.edit_separator.setEnabled(index < 0)
        joiner = self.combo_joiner.findData(choice.joiner)
        self.combo_joiner.setCurrentIndex(max(0, joiner))
        self.spin_digits.setValue(choice.digits)
        self.spin_size.setValue(choice.size)
        self._busy = busy

    def _options_changed(self, *_args) -> None:
        if self._busy:
            return
        separator = self.combo_separator.currentData()
        other = separator is None
        self.edit_separator.setEnabled(other)
        self._choice.separator = self.edit_separator.text() if other else separator
        self._choice.joiner = self.combo_joiner.currentData()
        self._choice.size = self.spin_size.value()
        self._refresh_list(self._chosen_key())

    def _digits_changed(self, digits: int) -> None:
        if self._busy:
            return
        self._choice.digits = digits
        self._fill_tree()  # (the values with as many digits)
        self._filter(self.edit_search.text())
        self._refresh_list(self._chosen_key())

    def set_separator(self, separator: str) -> None:
        """The separator between two fields (one of the list, or one's own)."""
        index = self.combo_separator.findData(separator)
        if index >= 0:
            self.combo_separator.setCurrentIndex(index)
        else:
            self.combo_separator.setCurrentIndex(self.combo_separator.count() - 1)
            self.edit_separator.setText(separator)

    # ------------------------------------------------------------------ the text
    def choice(self) -> TextChoice:
        """The choice shown (a copy)."""
        return TextChoice.from_dict(self._choice.to_dict())

    def text(self) -> str:
        """The text as written on a map (marked)."""
        return marked_text(self.widget, self._choice)

    def html(self) -> str:
        """The text as written on a graph (HTML)."""
        return html_text(self.widget, self._choice)

    def _update_preview(self) -> None:
        html = self.html()
        size = self._choice.size
        self.preview.setText(f'<span style="font-size:{figure_pt(size):g}pt">{html}</span>' if html else
                             '<i style="color:#888">No field of this window ticked</i>')
        self.btn_write.setEnabled(bool(html))
        self.btn_copy.setEnabled(bool(html))

    def copy(self) -> None:
        """Copy: the text on the clipboard — as HTML (subscripts, superscripts) and as plain text."""
        mime = QtCore.QMimeData()
        mime.setHtml(self.html())
        mime.setText(plain_text(self.text()))
        QtGui.QGuiApplication.clipboard().setMimeData(mime)
