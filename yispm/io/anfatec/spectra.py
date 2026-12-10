# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Spectroscopy files of the Anfatec SXM software: text columns, a tab between two (the delimiter can be chosen in the
program).  Their first columns are ``time``, ``dz`` and ``Bias`` (``HeaderCols : 3`` in the scan's parameter file),
whatever was swept: the bias (X(U), X(U) CL, KPFM Δf(V)…), the height (X(z): I(z), Δf(z), force curves…) or nothing
(X(t)).  The swept column becomes the curves' X (Bias in V, Z in m — dz, the tip's height from where the spectrum
started —, else Time); a header column that changes too (e.g. dz while the bias is swept with the feedback on) becomes a
curve.  A sweep that goes there and back opens as forward and backward curves (:func:`~yispm.io.load_file`).

* **Grid spectroscopy** (``…_Matrix.dat``, one file per signal; checked on real files): line 1 ``time, dz, Bias``,
  then the X of every point; line 2 the units of the three columns (``s, nm, mV``), then the Y of every point; then one
  line per point of the sweep: time, dz, bias, the signal at every point.  The points' X and Y are the scanner's, in
  the unit of the scan (``XPhysUnit`` of the parameter file; nm when it is not found), point after point along the
  frame's X (the scan's fast direction), the lines from the top of the frame.  The grid's size is in the caption of
  the file's block in the parameter file (``X(U)-It_to_PC(100/100)``) and is found from the places of the points too;
  the signal's unit is that of its image (``PhysUnit`` of ``It_to_PCFwd``…), else guessed from its name.  Opened as a
  grid (a line of points: a line spectroscopy; one point: curves; places not on a grid: one curve per point) with the
  scan's image as its topography.
* **Single spectra** (numbered files, e.g. ``name0001.dat``; experimental: written from the program's documentation and
  the grid files, not yet checked on real files): the names of the columns, a line of their units if there is one,
  then the values.  Without units, those of the grid files are taken (s, nm, mV) and the signals' are guessed from
  their names (Δf: Hz, current: A, Topo: nm, amplitude: V, phase: °) — the Info says so.
"""

from __future__ import annotations

import io
import math
import re
from pathlib import Path

import numpy as np

from ...core.data import Axis, Channel, GridData, SpectrumData
from ...core.units import parse_unit
from .._common import split_name_unit
from ..registry import FileReader, ReaderError, register_reader
from .header import VENDOR, Header, caption_parts, decode, find_header, in_si, parse, scan_info, unit_from_name
from .scan import AnfatecScanReader, Frame, spectroscopy_caption

GRID_NAME = "Grid spectroscopy"
SPECTRUM_NAME = "Spectrum"
HEADER_WORDS = ("time", "dz", "bias")
DEFAULT_UNITS = {"time": "s", "dz": "nm", "bias": "mV"}   # (as the grid files write them)
SNIFF_SCORE = 95  # (above generic text columns; the files have no other mark)
DELIMITERS = ("\t", ";", ",")
_WORD = re.compile(r"[a-z]+")
_NUMBER = re.compile(r"^[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?$")
SAME_STEP = 0.25  # relative difference of two steps between points along a line of the grid


# ------------------------------------------------------------------------------------------- the file's layout
def _word(token: str) -> str:
    match = _WORD.match(token.strip().lower())
    return match.group(0) if match else ""


def _tokens(line: str, delimiter: str | None) -> list[str]:
    line = line.strip("\r\n")
    parts = line.split(delimiter) if delimiter else line.split()
    return [p.strip() for p in parts]


def layout(lines: list[str]) -> tuple[int, str | None] | None:
    """(the line of the column names, the delimiter) — the names start with time, dz, Bias; None for another file."""
    for index, line in enumerate(lines[:60]):
        text = line.strip()
        if not text or text.startswith((";", "#")):
            continue
        for delimiter in (*DELIMITERS, None):
            tokens = _tokens(text, delimiter)
            if len(tokens) >= 3 and tuple(_word(t) for t in tokens[:3]) == HEADER_WORDS:
                return index, delimiter
    return None


def _is_number(token: str) -> bool:
    return bool(_NUMBER.match(token.strip()))


def is_grid_line(tokens: list[str], cut: bool = False) -> bool:
    """Whether the column names hold the X of points after time, dz, Bias (a grid file); ``cut``: the line may be cut
    at its end (the bytes sniffed)."""
    rest = [t for t in tokens[3:] if t]
    if cut and rest:
        rest = rest[:-1]
    return bool(rest) and all(_is_number(t) for t in rest)


def sniff_kind(head: bytes) -> str:
    """"grid", "spectrum" or "" (another file) from the first bytes of a file."""
    if b"\0" in head[:4096]:
        return ""
    lines = decode(head).splitlines()
    found = layout(lines[:-1] if len(lines) > 1 else lines) or layout(lines)
    if found is None:
        return ""
    index, delimiter = found
    cut = index == len(lines) - 1  # (the line of names goes on after the bytes sniffed)
    return "grid" if is_grid_line(_tokens(lines[index], delimiter), cut) else "spectrum"


def _numbers(lines: list[str], delimiter: str | None, width: int) -> np.ndarray:
    """The rows of numbers of ``lines`` (``width`` values each; a shorter or longer line — e.g. the last one of a
    measurement stopped — left out)."""
    block = "\n".join(line for line in lines if line.strip())
    if not block:
        return np.zeros((0, width))
    try:
        table = np.loadtxt(io.StringIO(block), delimiter=delimiter, ndmin=2, dtype=float)
        if table.shape[1] == width:
            return table
    except ValueError:
        pass
    rows = []
    for line in lines:
        tokens = [t for t in _tokens(line, delimiter)]
        if len(tokens) > width and not any(tokens[width:]):
            tokens = tokens[:width]  # (a delimiter at the end of the line)
        if len(tokens) != width:
            continue
        try:
            rows.append([float(t.replace(",", ".")) if delimiter != "," else float(t) for t in tokens])
        except ValueError:
            continue
    return np.array(rows, dtype=float).reshape(-1, width)


def _header_column(name: str, unit: str) -> tuple[str, str]:
    """The quantity of a header column and its unit as written (the grid files' units when none)."""
    word = _word(name)
    return word, unit or DEFAULT_UNITS.get(word, "")


def _sweep(columns: dict[str, tuple[np.ndarray, str]]) -> tuple[str, Axis]:
    """The swept header column ("bias", "dz" or "time") as the curves' X."""
    for word, label in (("bias", "Bias"), ("dz", "Z")):
        values, unit = columns[word]
        finite = values[np.isfinite(values)]
        if finite.size > 1 and np.ptp(finite) > 0:
            si, si_unit = in_si(values, unit)
            return word, Axis(name=label, unit=si_unit, values=si)
    values, unit = columns["time"]
    si, si_unit = in_si(values, unit)
    return "time", Axis(name="Time", unit=si_unit, values=si)


def _spectroscopy_info(header: Header | None, block: dict | None) -> dict:
    """The scan's information (date, bias, set point…) and the spectroscopy's (its kind, delays)."""
    info = {}
    if header is not None:
        info.update(scan_info(header))
    if block:
        parsed = spectroscopy_caption(block.get("Caption", ""))
        if parsed:
            info["Spectroscopy"] = parsed[0]
        for key, value in block.items():
            if key.lower().startswith(("delays", "slewrate", "average")):
                info[key] = value
    return info


def _signal_unit(name: str, header: Header | None, written: str = "") -> tuple[str, bool]:
    """The unit of a signal: as written, else that of its image in the scan's parameter file, else guessed from its
    name; and whether it was guessed."""
    if written:
        return written, False
    if header is not None:
        for block in header.files:
            image, _direction = caption_parts(block.get("Caption", ""))
            if image.lower() == name.lower() and block.get("PhysUnit"):
                return block["PhysUnit"], False
    return unit_from_name(name), True


# ------------------------------------------------------------------------------------------------- the readers
@register_reader
class AnfatecGridReader(FileReader):
    """Grid (and line) spectroscopy: ``…_Matrix.dat`` files (see the module)."""

    name = GRID_NAME
    vendor = VENDOR
    patterns = ("*_matrix.dat",)
    data_kind = "grid"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return SNIFF_SCORE if sniff_kind(head) == "grid" else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        lines = decode(path.read_bytes()).splitlines()
        found = layout(lines)
        if found is None:
            raise ReaderError("No line of column names (time, dz, Bias…) found")
        index, delimiter = found
        names = _tokens(lines[index], delimiter)
        if not is_grid_line(names):
            raise ReaderError("Not a grid spectroscopy file: no point after time, dz, Bias")
        header_path = find_header(path)
        header = parse(decode(header_path.read_bytes())) if header_path else None
        block = next((b for b in (header.files if header else ())
                      if Path(b.get("FileName", "")).name.lower() == path.name.lower()), None)
        columns = int(float((block or {}).get("HeaderCols", 3) or 3))
        units = _tokens(lines[index + 1], delimiter) if index + 1 < len(lines) else []
        xs = np.array([float(t) for t in names[columns:] if t], dtype=float)
        try:
            ys = np.array([float(t) for t in units[columns:columns + xs.size]], dtype=float)
        except ValueError as exc:
            raise ReaderError(f"The second line does not hold the Y of the points: {exc}") from exc
        if ys.size != xs.size:
            raise ReaderError(f"{xs.size} X but {ys.size} Y of points in the first two lines")
        table = _numbers(lines[index + 2:], delimiter, columns + xs.size)
        if table.shape[0] == 0:
            raise ReaderError("No values under the first two lines")
        head = {word: (table[:, k], unit) for k, (word, unit) in
                enumerate(_header_column(n, u) for n, u in zip(names[:columns], units[:columns] + [""] * columns))}
        for word in HEADER_WORDS:
            head.setdefault(word, (np.arange(table.shape[0], dtype=float), ""))
        sweep_word, sweep = _sweep(head)
        values = table[:, columns:]                                        # (sweep, point)

        # the signal: its name (caption, else the file name), unit (its image's) and the spectroscopy
        parsed = spectroscopy_caption(block.get("Caption", "")) if block else None
        signal = parsed[1] if parsed else _signal_from_file_name(path, header_path)
        unit_text, guessed = _signal_unit(signal, header)
        data, unit = in_si(values, unit_text)
        info = _spectroscopy_info(header, block)
        info["Points"] = int(table.shape[0])
        if guessed:
            info["Unit"] = (f"{signal}: {unit_text or 'unknown'} — guessed from its name (no parameter file found)"
                            if unit_text else f"{signal}: unknown (no parameter file found)")

        # the places of the points (the scan's unit), and the grid they make
        length_unit = (header.fields.get("XPhysUnit") if header else None) or "nm"
        factor = parse_unit(length_unit)[0]
        places = np.column_stack([xs, ys]) * factor
        if header is None:
            info["Places"] = "X and Y of the points taken in nm (no parameter file found next to the file)"
        image, angle = None, None
        if header is not None:  # (the scan's image: the grid's topography; its frame's angle)
            try:
                angle = Frame(header).angle
                image = AnfatecScanReader.image(header_path, header)
            except (OSError, ValueError, ReaderError):
                pass
        metadata = {"File": {"Columns": ", ".join(names[:columns]), "Units": ", ".join(units[:columns]),
                             "Sweep": sweep_word, "Points": str(xs.size)}}
        if header is not None:
            metadata.update(header.metadata())
        shape = grid_shape(places, parsed[2:] if parsed else None)
        common = dict(source_path=path, source_format=GRID_NAME, metadata=metadata)
        if shape is None or shape == (1, 1):  # (one point, or points not on a grid: a curve per point, at its place)
            channels = [Channel(name=signal if xs.size == 1 else f"{signal} #{k + 1}", unit=unit,
                                data=data[:, k].copy(), position=(float(places[k, 0]), float(places[k, 1])),
                                meta={"Signal": signal, "Curve": k + 1}) for k in range(xs.size)]
            info["Spectra"] = xs.size
            return [SpectrumData(name=path.name, channels=channels, info=info, x=sweep,
                                 position=(float(places[0, 0]), float(places[0, 1])), **common)]
        ny, nx = shape
        positions = places.reshape(ny, nx, 2)
        cube = np.moveaxis(data.reshape(-1, ny, nx), 0, 2)                # [y, x, sweep]
        positions, cube, angle = orient(positions, cube, angle)
        info["Spectra"] = nx * ny
        step_x = float(np.hypot(*(positions[0, -1] - positions[0, 0]))) / (nx - 1) if nx > 1 else 0.0
        step_y = float(np.hypot(*(positions[-1, 0] - positions[0, 0]))) / (ny - 1) if ny > 1 else 0.0
        centre = positions.reshape(-1, 2).mean(axis=0)
        return [GridData(name=path.name, channels=[Channel(name=signal, unit=unit, data=cube,
                                                           meta={"Signal": signal})],
                         info=info, sweep=sweep, x_size=step_x * nx if ny > 1 else step_x * (nx - 1),
                         y_size=step_y * ny, x_offset=float(centre[0]), y_offset=float(centre[1]), angle=angle,
                         positions=positions, topography=image, **common)]


@register_reader
class AnfatecSpectrumReader(FileReader):
    """Single spectra (see the module)."""

    name = SPECTRUM_NAME
    vendor = VENDOR
    patterns = ("*.dat",)
    data_kind = "spectrum"
    experimental = True

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return SNIFF_SCORE if sniff_kind(head) == "spectrum" else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        lines = decode(path.read_bytes()).splitlines()
        found = layout(lines)
        if found is None:
            raise ReaderError("No line of column names (time, dz, Bias…) found")
        index, delimiter = found
        labels = _tokens(lines[index], delimiter)
        while labels and not labels[-1]:  # (a delimiter at the end of the line)
            labels.pop()
        start = index + 1
        written_units = [""] * len(labels)
        if start < len(lines):
            below = _tokens(lines[start], delimiter)
            if any(below) and not any(_is_number(t) for t in below if t):  # (a line of units)
                written_units = (below + [""] * len(labels))[:len(labels)]
                start += 1
        names, units = [], []
        for label, unit in zip(labels, written_units):
            name, in_label = split_name_unit(label)
            names.append(name or label)
            units.append(unit or in_label)
        table = _numbers(lines[start:], delimiter, len(labels))
        if table.shape[0] < 2:
            raise ReaderError("Fewer than two lines of values")
        head = {}
        for k, word in enumerate(_word(n) for n in names[:3]):
            head[word] = (table[:, k], _header_column(names[k], units[k])[1])
        sweep_word, sweep = _sweep(head)
        info: dict = {"Points": int(table.shape[0])}
        comment = [line.strip().lstrip(";#").strip() for line in lines[:index] if line.strip()]
        if comment:
            info["Comment"] = " ".join(comment)
        channels, guessed = [], []
        for word, label in (("dz", "Z"), ("bias", "Bias")):  # (a header column that changes too: a curve)
            values, unit = head[word]
            finite = values[np.isfinite(values)]
            if word != sweep_word and finite.size > 1 and np.ptp(finite) > 0:
                data, si_unit = in_si(values, unit)
                channels.append(Channel(name=label, unit=si_unit, data=data))
        for k in range(3, len(names)):
            unit_text, was_guessed = _signal_unit(names[k], None, units[k])
            if was_guessed:
                guessed.append(f"{names[k]}: {unit_text or 'unknown'}")
            data, unit = in_si(table[:, k], unit_text)
            channels.append(Channel(name=names[k], unit=unit, data=data))
        if not channels:
            raise ReaderError("No signal after the columns time, dz, Bias")
        if guessed:
            info["Units"] = "not written in the file — taken from the signals' names: " + ", ".join(guessed)
        info["Swept"] = {"bias": "the bias (X(U))", "dz": "the height (X(z))", "time": "nothing (X(t))"}[sweep_word]
        metadata = {"File": {"Columns": ", ".join(labels), "Units": ", ".join(written_units),
                             "Delimiter": {"\t": "tab", ";": "semicolon", ",": "comma"}.get(delimiter, "spaces")}}
        return [SpectrumData(name=path.name, source_path=path, source_format=SPECTRUM_NAME, channels=channels,
                             metadata=metadata, info=info, x=sweep)]


# ------------------------------------------------------------------------------------------------ the grid
def _signal_from_file_name(path: Path, header_path: Path | None) -> str:
    """The signal of a grid file from its name: what follows the scan's name, before "_Matrix" ("…457It_to_PC_Matrix"
    -> "It_to_PC")."""
    stem = re.sub(r"_matrix$", "", path.stem, flags=re.I)
    if header_path is not None and stem.lower().startswith(header_path.stem.lower()):
        rest = stem[len(header_path.stem):].strip(" _-")
        if rest:
            return rest
    match = re.search(r"\d([A-Za-z][\w\-]*)$", stem)
    return match.group(1) if match else (stem or "Signal")


def grid_shape(places: np.ndarray, caption: tuple[int, int] | None = None) -> tuple[int, int] | None:
    """(rows, columns) of the grid the points make, point after point along each line (a line: one row; a single
    point: 1 × 1); None when they make none.  ``caption``: the two numbers of the file's caption (a × b)."""
    n = len(places)
    if n == 1:
        return 1, 1
    steps = np.hypot(*np.diff(places, axis=0).T)
    first = steps[0]
    if not math.isfinite(first) or first <= 0:
        return None
    along = 1
    while along < len(steps) and abs(steps[along] - first) <= SAME_STEP * first:
        along += 1
    nx = along + 1                       # (points until the first jump to the next line)
    if caption:
        a, b = caption
        if a * b == n and nx in (a, b):
            return (b, a) if nx == a else (a, b)
    if n % nx:
        return None
    ny = n // nx
    if ny > 1:  # every line as long, each one the same step below the one before
        grid = places.reshape(ny, nx, 2)
        rows = np.hypot(*(grid[:, -1] - grid[:, 0]).T)
        if not np.allclose(rows, rows[0], rtol=SAME_STEP, atol=0):
            return None
    return ny, nx


def orient(positions: np.ndarray, cube: np.ndarray, angle: float | None) -> tuple[np.ndarray, np.ndarray, float]:
    """The grid as displayed: its first row the top one and its columns left to right in the frame turned by
    ``angle`` (degrees, counter-clockwise; None: the direction of the lines themselves)."""
    ny, nx = positions.shape[:2]
    along = positions[0, -1] - positions[0, 0]
    if angle is None or not math.isfinite(angle):
        angle = math.degrees(math.atan2(along[1], along[0])) if nx > 1 else 0.0
    a = math.radians(angle)
    x_axis, y_axis = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
    if nx > 1 and float(np.dot(along, x_axis)) < 0:  # (the lines go right to left)
        positions, cube = positions[:, ::-1], cube[:, ::-1]
    if ny > 1 and float(np.dot(positions[-1, 0] - positions[0, 0], y_axis)) > 0:  # (the lines go upwards)
        positions, cube = positions[::-1], cube[::-1]
    return np.ascontiguousarray(positions), np.ascontiguousarray(cube), float(angle)
