# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generic text data (user's wish): ``.dat`` and ``.txt`` files of numbers in columns, with or without a header, written
by any program — opened as curves.

How a file is understood
------------------------
* **The numbers**: the longest run of lines that are only numbers, as many on each line.  The separator is found from
  the lines — tabs, semicolons, commas or spaces —, and a decimal comma with it (``0,25;1,5``).  An empty field (two
  separators side by side) is a missing value; a column without any number is left out.
* **The header**: the lines before the numbers (and those after them).  Lines starting with ``#``, ``%``, ``!``,
  ``;``, ``//`` or ``*`` are comments, their mark dropped.  The last header line, when it splits into one name per
  column, names the columns — their units in brackets: ``Bias (V)``, ``Current [nA]``; a line of units under the names
  (``V  A``) is read too.  The other ``key: value``, ``key = value`` (or key and value separated as the numbers) lines
  are the file's information; the other lines are kept as its header text.
* **The curves**: the first column is their X when it goes one way, or there and back (a forward and a backward
  sweep), or is named as an X (Bias, Voltage, Energy, Z, Distance, Time, Frequency…); otherwise every column is a curve
  against the point number.  Values in a unit with a prefix are stored in the unit itself (nA → A, mV → V).
* A few long rows of numbers without names (``x1 x2 x3…`` / ``y1 y2 y3…``): each row is a curve.  A wide table of
  numbers only (more than :data:`MATRIX_COLUMNS` columns, more than :data:`FEW_ROWS` rows, no names): a data matrix,
  opened as an image (its first row on top, lengths in pixels).

The other files with these extensions — scans and spectra of SPM programs, this program's data matrices — are
recognised by their own readers first (they score higher, by what their files begin with); this one takes the files
they do not know.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

import numpy as np

from ...core.data import Axis, SPMData
from ...processing.spectra import is_monotonic, sweep_ramps
from .._common import split_name_unit
from ..others import _shared as t
from ..registry import HEAD_SIZE, FileReader, ReaderError, register_reader
from .arrays import X_NAMES

FORMAT_NAME = "Generic text data"
SCORE = 50                 # above a name-only guess (40), below every reader that knows what its files begin with
SNIFF_MORE = 256 * 1024    # a header longer than the bytes sniffed: this much read to find the numbers
SAMPLE_LINES = 200         # lines (from the top and from the end) the separator is found from
MIN_ROWS, MIN_VALUES = 2, 6  # the least a table of numbers holds
FEW_ROWS, MANY_COLUMNS = 8, 16  # rows that are curves: at most this many rows of at least this many numbers
MATRIX_COLUMNS = 64        # more columns (and more than FEW_ROWS rows), no names: a data matrix — an image
HEADER_LINES = 500         # header lines kept in the dataset's information
X_WORDS = {"bias", "voltage", "energy", "time", "distance", "position"}  # an X when its name begins with one
UNITS = {"v", "a", "m", "s", "hz", "k", "t", "ev", "ohm", "Ω", "w", "n", "pa", "deg", "°", "rad", "%", "a.u.", "au",
         "arb.u.", "counts", "cps", "g", "oe", "emu", "j", "c", "f", "h", "°c", "sec", "min", "mbar", "torr"}
SEPARATORS = {None: "spaces", "\t": "tabs", ";": "semicolons", ",": "commas"}
_COMMENT = re.compile(r"^\s*(?://+|[#%!;*]+)\s?")
_KEY_VALUE = re.compile(r"^\s*([^:=\t]{1,80}?)\s*[:=\t]\s*(.*?)\s*$")
_WITH_UNIT = re.compile(r"[^\s(\[]+(?:\s*[(\[][^)\]]*[)\]])?")  # "Bias (V)" kept whole when splitting at spaces
_CANDIDATES = (("\t", False), ("\t", True), (";", False), (";", True), (",", False), (None, False), (None, True))


class _Layout(NamedTuple):
    delimiter: str | None   # None: spaces (any number)
    comma: bool             # decimal comma
    trailing: bool          # each line ends with the separator (dropped)

    def fields(self, line: str) -> list[str]:
        if self.comma and self.delimiter != ",":
            line = line.replace(",", ".")
        if self.delimiter is None:
            return line.split()
        line = line.strip(" \r\n") if self.delimiter == "\t" else line.strip()
        if self.trailing and line.endswith(self.delimiter):
            line = line[:-1]
        return line.split(self.delimiter)


@dataclass
class _Table:
    layout: _Layout
    start: int              # its first line
    end: int                # after its last line
    rows: list[list[float]]

    @property
    def width(self) -> int:
        return len(self.rows[0])


# --------------------------------------------------------------------------------------------------- the numbers
def decode(raw: bytes) -> str | None:
    """``raw`` as text (UTF-8, UTF-16 with its mark, else Latin-1); None: not text (binary data)."""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return raw.decode("utf-16")
        except UnicodeDecodeError:
            return None
    if b"\0" in raw:
        return None
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        if error.start >= len(raw) - 3:  # (a character cut at the end of the bytes sniffed)
            return raw[:error.start].decode("utf-8-sig")
        return raw.decode("latin-1")     # (another encoding: µ, Å, ° of older programs)


def _row(line: str, layout: _Layout) -> list[float] | None:
    """The numbers of ``line`` (an empty field: NaN), None if it is not a line of numbers."""
    fields = layout.fields(line)
    try:
        return [float(f) for f in fields]  # (plain numbers: quickly)
    except ValueError:
        pass
    values, real = [], False
    for field in fields:
        field = field.strip().strip("\"'")
        if not field:
            values.append(math.nan)
            continue
        try:
            values.append(float(field))
        except ValueError:
            return None
        real = True
    return values if real else None


def _sample(lines: list[str]) -> list[str]:
    """Lines to find the separator from: the first and the last :data:`SAMPLE_LINES` that are not empty."""
    first = [line for line in lines[:4 * SAMPLE_LINES] if line.strip()][:SAMPLE_LINES]
    last = [line for line in lines[-4 * SAMPLE_LINES:] if line.strip()][-SAMPLE_LINES:]
    return first + last if len(lines) > 8 * SAMPLE_LINES else list(dict.fromkeys(first + last))


def _layout(lines: list[str]) -> _Layout | None:
    """The separator (and decimal mark) that makes the most lines of numbers, as many on each (then: a decimal point
    rather than a comma, more columns)."""
    sample = _sample(lines)
    starts = [line.rstrip(" \r\n") for line in sample if line.lstrip()[:1] in "0123456789+-.\"'"]
    best, best_key = None, None
    for delimiter, comma in _CANDIDATES:
        trailing = bool(delimiter) and sum(line.endswith(delimiter) for line in starts) * 2 > max(len(starts), 1)
        layout = _Layout(delimiter, comma, trailing)
        widths = Counter(len(values) for values in (_row(line, layout) for line in sample) if values is not None)
        if not widths:
            continue
        width, count = max(widths.items(), key=lambda item: (item[1], item[0]))
        key = (count, not comma, width)
        if best_key is None or key > best_key:
            best, best_key = layout, key
    return best


def find_table(lines: list[str]) -> _Table | None:
    """The numbers of ``lines``: the longest run of lines of numbers, as many on each (empty lines inside it skipped);
    None when there is none of at least :data:`MIN_ROWS` rows and :data:`MIN_VALUES` numbers."""
    layout = _layout(lines)
    if layout is None:
        return None
    best: _Table | None = None
    start, rows, last = 0, [], 0
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        values = _row(line, layout)
        if values is not None and rows and len(values) == len(rows[0]):
            rows.append(values)
            last = index
            continue
        if rows and (best is None or len(rows) > len(best.rows)):
            best = _Table(layout, start, last + 1, rows)
        start, rows, last = index, ([values] if values is not None else []), index
    if rows and (best is None or len(rows) > len(best.rows)):
        best = _Table(layout, start, last + 1, rows)
    if best is None or len(best.rows) < MIN_ROWS or len(best.rows) * best.width < MIN_VALUES:
        return None
    return best


# ---------------------------------------------------------------------------------------------------- the header
def _uncommented(line: str) -> str:
    return _COMMENT.sub("", line, count=1).strip()


def _is_number(text: str) -> bool:
    try:
        float(text.replace(",", "."))
    except ValueError:
        return False
    return True


def _split_names(line: str, layout: _Layout, width: int) -> list[str] | None:
    """``line`` as one name per column (None: it does not split so)."""
    text = _uncommented(line)
    if not text:
        return None
    ways = []
    if layout.delimiter is not None:
        ways.append(lambda: _Layout(layout.delimiter, False, layout.trailing).fields(text))
    ways.append(lambda: re.split(r"\t|\s{2,}", text))
    if not re.search(r"[:=]", text):  # (a "key: value" line is not names split at its spaces)
        ways += [lambda: _WITH_UNIT.findall(text), text.split]
    for way in ways:
        names = [name.strip().strip("\"'").strip() for name in way()]
        if len(names) == width and not all(_is_number(name) or not name for name in names):
            return names
    return None


def _is_unit(text: str) -> bool:
    text = text.strip()
    if not text or (text[0] in "([" and text[-1] in ")]"):
        return True
    if len(text) > 10 or " " in text:
        return False
    factor, unit = t.unit(text)
    return factor != 1.0 or unit.lower() in UNITS or text.lower() in UNITS


def _header(lines: list[str], layout: _Layout, width: int) -> tuple[list[str] | None, list[str] | None, int]:
    """(the columns' names, their units — each None when not written —, the header lines they take) from the last
    lines of the header ``lines``."""
    written = [k for k, line in enumerate(lines) if _uncommented(line)]
    if not written:
        return None, None, 0
    last = _split_names(lines[written[-1]], layout, width)
    if last is None:
        return None, None, 0
    if len(written) >= 2 and all(_is_unit(unit) for unit in last):
        names = _split_names(lines[written[-2]], layout, width)
        if names is not None and not all(_is_unit(name) for name in names):
            return names, last, 2  # (the names, then a line of their units)
    return last, None, 1


def _information(lines: list[str], layout: _Layout) -> tuple[dict[str, str], list[str]]:
    """The ``key: value`` lines of a header (also ``key<separator>value``) and the other lines written."""
    found, text = {}, []
    for line in lines[:HEADER_LINES]:
        line = _uncommented(line)
        if not line:
            continue
        match = _KEY_VALUE.match(line)
        if match:
            key, value = match.groups()
        elif layout.delimiter in (";", ",") and layout.delimiter in line:  # ("TITLE,Sample 3")
            key, _, value = line.partition(layout.delimiter)
        else:
            key = value = ""
        key, value = key.strip().strip("\"'"), value.strip().strip(layout.delimiter or " ").strip().strip("\"'")
        if key and value and not _is_number(key):
            found[key] = value
        else:
            text.append(line)
    return found, text


# ---------------------------------------------------------------------------------------------------- the curves
def _named_x(name: str) -> bool:
    plain = name.strip().lower()
    return plain in X_NAMES or (plain.split() or [""])[0] in X_WORDS


def _is_x(values: np.ndarray, name: str) -> bool:
    """A column the others are curves against: one way, there and back, or named as an X."""
    finite = np.isfinite(values)
    if finite.sum() < 2:
        return False
    if _named_x(name):
        return True
    if finite.all() and is_monotonic(values) and np.ptp(values) > 0:
        return True
    ramps = sweep_ramps(values)  # (a forward and a backward sweep: split by load_file)
    return finite.all() and 1 <= len(ramps) <= 2 and sum(r.stop - r.start for r in ramps) >= 0.9 * values.size


def _column(name: str | None, unit: str | None, unnamed: str) -> tuple[str, str, float]:
    """(name, SI unit, factor to it) of a column: "Bias (mV)" -> ("Bias", "V", 1e-3); without a name: ``unnamed``."""
    name = (name or "").strip()
    written = unit
    if written is None:
        name, written = split_name_unit(name) if name else ("", "")
    factor, si = t.unit(written) if written else (1.0, "")
    return name or unnamed, si, factor


@dataclass
class TextTable:
    """The numbers of a text file in columns, as written (a data book's Import): the columns' names and units ("" where
    the file writes none; a name such as "Bias (mV)" keeps its unit in it), the numbers (rows × columns, NaN: an empty
    field) and how they were found."""

    names: list[str]
    units: list[str]
    values: np.ndarray
    description: str


def read_table(raw: bytes) -> TextTable:
    """The table of numbers of a text file (``raw``: its bytes) as the file writes it — the separator, decimal mark,
    names and units found as for curves (see the module), the values in the file's own units.  ReaderError: not a text,
    or no columns of numbers."""
    text = decode(raw)
    if text is None:
        raise ReaderError("Not a text file: it holds binary data")
    lines = text.splitlines()
    table = find_table(lines)
    if table is None:
        raise ReaderError("No columns of numbers found in the file")
    names, units, _taken = _header(lines[:table.start], table.layout, table.width)
    values = np.array(table.rows, dtype=float)
    separator = SEPARATORS[table.layout.delimiter] + (", decimal comma" if table.layout.comma else "")
    return TextTable(names=list(names) if names else [""] * table.width,
                     units=list(units) if units else [""] * table.width, values=values,
                     description=f"{values.shape[0]} rows × {values.shape[1]} columns, separated by {separator}")


def read_text_columns(path: Path, raw: bytes | None = None, format_name: str = FORMAT_NAME) -> list[SPMData]:
    """The curves (or the data matrix) of a text file of numbers in columns (see the module)."""
    path = Path(path)
    text = decode(raw if raw is not None else path.read_bytes())
    if text is None:
        raise ReaderError("Not a text file: it holds binary data")
    lines = text.splitlines()
    table = find_table(lines)
    if table is None:
        raise ReaderError("No columns of numbers found in the file")
    head = lines[:table.start]
    names, units, taken = _header(head, table.layout, table.width)
    information, header_text = _information(head[:len(head) - taken] if taken else head, table.layout)
    footer = [_uncommented(line) for line in lines[table.end:] if _uncommented(line)]
    metadata: dict[str, object] = dict(information)
    if header_text:
        metadata["Header"] = "\n".join(header_text)
    if footer:
        metadata["After the numbers"] = "\n".join(footer[:HEADER_LINES])
    values = np.array(table.rows, dtype=float)
    separator = SEPARATORS[table.layout.delimiter] + (", decimal comma" if table.layout.comma else "")
    metadata["Numbers"] = f"{values.shape[0]} rows × {values.shape[1]} columns, separated by {separator}"
    keep = ~np.all(np.isnan(values), axis=0)  # (a column without any number: left out)
    unnamed = [f"Column {k + 1}" for k in range(values.shape[1]) if keep[k]]
    names = [names[k] for k in range(values.shape[1]) if keep[k]] if names else None
    units = [units[k] for k in range(values.shape[1]) if keep[k]] if units else None
    values = values[:, keep]
    rows, columns = values.shape

    if names is None and columns > MATRIX_COLUMNS and rows > FEW_ROWS:  # a data matrix: an image
        return [t.image(path, format_name, [t.channel("Values", values)], columns, rows, "px", metadata=metadata)]
    if names is None and rows <= FEW_ROWS and columns >= MANY_COLUMNS and columns >= 4 * rows:
        values, unnamed = values.T, [f"Row {k + 1}" for k in range(rows)]  # (each row a curve)
        metadata["Numbers"] += "; each row a curve"
        rows, columns = values.shape
    described = [_column(names[k] if names else None, units[k] if units else None, unnamed[k])
                 for k in range(columns)]
    if columns >= 2 and _is_x(values[:, 0], described[0][0]):
        name, unit, factor = described[0]
        x, first = Axis(name=name, unit=unit, values=values[:, 0] * factor), 1
    else:
        x, first = Axis(name="Point", unit="", values=np.arange(rows, dtype=float)), 0
    channels = [t.channel(name, values[:, k] * factor, unit) for k, (name, unit, factor) in enumerate(described)
                if k >= first]
    return [t.curves(path, format_name, x, channels, metadata=metadata)]


@register_reader
class TextColumnsReader(FileReader):
    """Numbers in columns written as text by any program (see the module)."""

    name = FORMAT_NAME
    vendor = "Any program (text columns)"
    patterns = ("*.dat", "*.txt")
    data_kind = "mixed"
    listed = False  # (user's wish: in Help ▸ Supported File Formats by its extensions only)

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if not cls.matches_name(path) or not head or b"[DATA]" in head:  # ([DATA]: a spectrum of an SPM program)
            return 0
        text = decode(head)
        if text is None:
            return 0
        lines = text.splitlines()
        cut = len(head) >= HEAD_SIZE
        if find_table(lines[:-1] if cut else lines) is not None:
            return SCORE
        if not cut:
            return 0
        try:  # (a header longer than the bytes sniffed: the numbers further on)
            with open(path, "rb") as file:
                more = file.read(SNIFF_MORE)
        except OSError:
            return 0
        text = None if b"[DATA]" in more else decode(more)
        if text is None:
            return 0
        lines = text.splitlines()
        return SCORE if find_table(lines[:-1] if len(more) >= SNIFF_MORE else lines) is not None else 0

    def read(self, path: Path) -> list[SPMData]:
        return read_text_columns(Path(path))
