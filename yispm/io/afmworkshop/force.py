# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Force-distance curves (``.csv``) and force maps (a ``.zip`` archive of the curve files of a map).

A curve file is text (Windows line ends), written for each curve::

    Force-Distance Curve
    File Format:<TAB>3                       (older software; newer: "Software Version:<TAB>4.0.0.62")

    Date:<TAB>Wednesday, August 1, 2018     (newer: "15 January 2021")
    Time:<TAB>1:06:09 PM                    (newer: "13:11:45")
    Mode:<TAB>Single                        (Mapping: one point of a force map)
    Point:<TAB>1                            (its number in the map, from 1)
    X, um:<TAB>25.000000                    (where it was measured, in µm)
    Y, um:<TAB>25.000000
    Light Lever Gain, mV/nm:<TAB>1.000000   (newer files: the calibration — 1, the software's default, when it was
    Force Constant, nN/nm:<TAB>1.000000      not calibrated —, the ramp, the trigger and the hold at the surface)
    Z Rate, nm/s:<TAB>500.000000
    …

    Extend Z-Sense(nm),Extend T-B(V),Retract Z-Sense(nm),Retract T-B(V)
    13843.5800,0.6861,14355.6800,1.2196
    …

The columns go by segment — *Extend* (towards the sample) and *Retract* —, each with its Z sensor (nm) and the
deflection signal T-B (top − bottom of the photodetector, V) or the force (nN, ``Extend Force(nN)``), comma
separated.  The retract segment is stored in the order measured, from the turning point back (its Z sensor is the
extend's in reverse in every example file).  Checked on four real files of three software versions (the test data of
the afmformats project, see docs/FILE_FORMATS.md).

A map is measured as one such file per point (``Mode: Mapping``, ``Point: n``); a ``.zip`` archive of them (any
names, folders allowed) opens as the map: the curves placed by their X, Y on the grid those positions make, on a common
Z axis.
"""

from __future__ import annotations

import math
import re
import struct
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

import numpy as np

from ...core.data import Axis, Channel, GridData, SpectrumData
from ...core.units import format_quantity, parse_unit
from .._common import common_axis, to_int
from ..registry import FileReader, ReaderError, register_reader

MAGIC = b"Force-Distance Curve"
# Lines of the header the files start with (after the first line): a file with one of them is surely a curve file
HEADER_KEYS = (b"File Format:\t", b"Software Version:\t", b"Mode:\t", b"Point:\t", b"X, um:\t", b"Date:\t")
DIRECTIONS = {"extend": "forward", "retract": "backward"}
SIGNAL_NAMES = {"t-b": "Deflection", "force": "Force", "l-r": "Lateral (L-R)", "t+b": "Sum (T+B)"}
CALIBRATION_DEFAULT = 1.0  # the light lever gain and force constant written when they were not calibrated
MAX_RESAMPLING = 4  # a map's common Z axis has at most this many times the points of a curve
MAX_MEMBER = 256 * 2 ** 20  # an archive member larger than this is not a curve file (a curve file: ~100 kB)
MONTHS = {name: number for number, name in enumerate(
    ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november",
     "december"), start=1)}


# --------------------------------------------------------------------- one curve file
@dataclass
class Curve:
    """A curve file: its header, where it was measured and its columns by segment."""

    name: str  # the file's name (in an archive: the member's)
    header: dict[str, str]  # "Key": "value unit", as written (the unit of "Key, unit" moved to the value)
    numbers: dict[str, tuple[float, str]]  # the header's numbers: "Key": (value, unit as written)
    columns: list[str]  # the names of the columns, as written
    # segment as written ("Extend") -> signal as written ("Z-Sense", "T-B") -> (values in SI, SI unit)
    segments: dict[str, dict[str, tuple[np.ndarray, str]]] = field(default_factory=dict)

    @property
    def mode(self) -> str:
        return self.header.get("Mode", "")

    @property
    def point(self) -> int:
        return to_int(self.header.get("Point"), 0)

    @property
    def position(self) -> tuple[float, float] | None:
        """(x, y) in m where the curve was measured."""
        places = []
        for key in ("X", "Y"):
            value, unit = self.numbers.get(key, (math.nan, ""))
            factor, si = parse_unit(unit or "um")
            places.append(value * factor if si == "m" else math.nan)
        return (places[0], places[1]) if all(math.isfinite(p) for p in places) else None

    def calibration(self, key: str) -> float:
        """A calibration of the header (light lever gain in mV/nm, force constant in nN/nm), NaN when absent or at
        the software's default."""
        value = self.numbers.get(key, (math.nan, ""))[0]
        return math.nan if not math.isfinite(value) or value <= 0 or value == CALIBRATION_DEFAULT else value


def _split_key(key: str) -> tuple[str, str]:
    """"Light Lever Gain, mV/nm" -> ("Light Lever Gain", "mV/nm"); "Hold at Surface" -> ("Hold at Surface", "")."""
    name, comma, unit = key.rpartition(", ")
    if comma and unit and " " not in unit.strip() and len(unit) <= 12:
        return name.strip(), unit.strip()
    return key.strip(), ""


def _number(text: str) -> float:
    try:
        return float(text)
    except ValueError:
        return math.nan


def parse_curve(text: str, name: str) -> Curve:
    """Read one curve file (its text)."""
    lines = text.lstrip("\ufeff").splitlines()
    if not lines or not lines[0].strip().startswith(MAGIC.decode()):
        raise ReaderError(f"{name} is not a force-distance curve file (no 'Force-Distance Curve' line at the start)")
    header: dict[str, str] = {}
    numbers: dict[str, tuple[float, str]] = {}
    start = None
    for i in range(1, len(lines)):
        line = lines[i].strip()
        if not line:
            continue
        if ":" not in line:  # the names of the columns (they and the numbers have no colon)
            start = i
            break
        key, _, value = line.partition(":")  # "Key:<TAB>value", "X, um:<TAB>25.0", "Time:<TAB>1:06:09 PM"
        key, unit = _split_key(key)
        value = value.strip()
        header[key] = f"{value} {unit}".strip() if unit and value else value
        number = _number(value)
        if math.isfinite(number):
            numbers[key] = (number, unit)
    if start is None:
        raise ReaderError(f"{name}: no columns of data after the header")
    columns = [c.strip() for c in lines[start].split(",")]
    rows: list[list[float]] = []
    for line in lines[start + 1:]:
        if not line.strip():
            continue
        fields = line.split(",")
        values = [_number(f) if f.strip() else math.nan for f in fields]
        if all(math.isnan(v) for v in values) and any(f.strip() for f in fields):
            break  # words after the numbers: the data are over
        rows.append(values + [math.nan] * (len(columns) - len(values)))
    if not rows:
        raise ReaderError(f"{name}: no data under the column names")
    table = np.array([row[:len(columns)] for row in rows], dtype=float)
    curve = Curve(name=name, header=header, numbers=numbers, columns=columns)
    for k, column in enumerate(columns):
        segment, signal, unit = _column(column)
        factor, si = parse_unit(unit)
        values = table[:, k] * factor
        curve.segments.setdefault(segment, {})[signal] = (values, si if unit else "a.u.")
    for segment, signals in curve.segments.items():  # a segment shorter than the others: its empty rows left out
        filled = np.zeros(len(table), dtype=bool)
        for values, _unit in signals.values():
            filled |= np.isfinite(values)
        last = int(np.nonzero(filled)[0][-1]) + 1 if filled.any() else 0
        curve.segments[segment] = {s: (v[:last], u) for s, (v, u) in signals.items()}
    return curve


def _column(name: str) -> tuple[str, str, str]:
    """"Extend Z-Sense(nm)" -> ("Extend", "Z-Sense", "nm")."""
    match = re.match(r"^\s*(.*?)\s*\(([^()]*)\)\s*$", name)
    label, unit = (match.group(1), match.group(2).strip()) if match else (name.strip(), "")
    segment, _, signal = label.partition(" ")
    return (segment, signal.strip(), unit) if signal.strip() else ("", label, unit)


def _same(a: np.ndarray, b: np.ndarray) -> bool:
    """The same Z values (as written: equal to rounding)."""
    return len(a) == len(b) and bool(np.allclose(a, b, rtol=1e-9, atol=0.0, equal_nan=True))


def _is_z(signal: str) -> bool:
    return signal.lower().replace(" ", "").replace("_", "-") in ("z-sense", "zsense", "z-sensor", "height")


def _decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


# --------------------------------------------------------------------- info
def _date(header: dict[str, str]) -> str:
    """"Wednesday, August 1, 2018" / "15 January 2021" and "1:06:09 PM" / "13:11:45" -> "01/08/2018 13:06:09"."""
    text, clock = header.get("Date", "").strip(), header.get("Time", "").strip()
    day = month = year = None
    if match := re.search(r"([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})", text):  # (Weekday,) Month Day, Year
        month, day, year = MONTHS.get(match.group(1).lower()), int(match.group(2)), int(match.group(3))
    elif match := re.search(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", text):  # Day Month Year
        day, month, year = int(match.group(1)), MONTHS.get(match.group(2).lower()), int(match.group(3))
    if match := re.match(r"(\d{1,2}):(\d{2})(?::(\d{2}))?\s*([AaPp][Mm])?$", clock):
        hour, minute, second = int(match.group(1)), int(match.group(2)), int(match.group(3) or 0)
        if match.group(4):
            hour = hour % 12 + (12 if match.group(4).lower() == "pm" else 0)
        clock = f"{hour:02d}:{minute:02d}:{second:02d}"
    if not (day and month and year):
        return f"{text} {clock}".strip()
    return f"{day:02d}/{month:02d}/{year} {clock}".strip()


def _info(curve: Curve) -> dict:
    info: dict = {}
    date = _date(curve.header)
    if date:
        info["Date"] = date
    if curve.header.get("Software Version"):
        info["Software"] = f"version {curve.header['Software Version']}"
    elif curve.header.get("File Format"):
        info["Software"] = f"file format {curve.header['File Format']}"
    gain, spring = curve.calibration("Light Lever Gain"), curve.calibration("Force Constant")
    if math.isfinite(spring):
        info["Spring constant"] = (spring, "N/m")  # (nN/nm = N/m)
    if math.isfinite(gain):
        info["Deflection sensitivity"] = (1e-6 / gain, "m/V")  # (1 / (mV/nm) = 1e-6 m/V)
    rate = curve.numbers.get("Z Rate", (math.nan, ""))
    if math.isfinite(rate[0]) and rate[1] == "nm/s":
        info["Z rate"] = (rate[0] * 1e-9, "m/s")
    for key in ("Z Extend", "Z Retract"):
        value = curve.numbers.get(key, (math.nan, ""))
        if math.isfinite(value[0]):
            factor, si = parse_unit(value[1])
            info[key] = (value[0] * factor, si)
    deflection = any(s.lower() == "t-b" for signals in curve.segments.values() for s in signals)
    missing = [name for name, value in (("light lever gain", gain), ("force constant", spring))
               if not math.isfinite(value)]
    if deflection and missing:
        info["Calibration"] = (f"{' and '.join(missing)} not in the file or at the default 1 (not calibrated): the "
                               "deflection is in volts (the nanomechanical tools convert it with yours)")
    return info


def _position_text(position: tuple[float, float]) -> str:
    return f"x = {format_quantity(position[0], 'm', 5)}, y = {format_quantity(position[1], 'm', 5)}"


# --------------------------------------------------------------------- a curve as curves
def curve_dataset(curve: Curve, path: Path, source_format: str) -> SpectrumData:
    """The curves of one file: each segment's signals against its Z sensor (extend forward, retract backward)."""
    with_z = [(seg, signals) for seg, signals in curve.segments.items()
              if any(_is_z(s) for s in signals) and seg]
    if not with_z:
        raise ReaderError(f"{curve.name}: no Z sensor column (Extend Z-Sense, Retract Z-Sense)")
    first = next(((seg, sig) for seg, sig in with_z if seg.lower() == "extend"), with_z[0])
    axis = next(v for s, (v, _u) in first[1].items() if _is_z(s))
    channels: list[Channel] = []
    notes: list[str] = []
    for segment, signals in curve.segments.items():
        z_key = next((s for s in signals if _is_z(s)), None)
        if z_key is None:
            notes.append(f"{', '.join(f'{segment} {s}' for s in signals)}: no Z sensor in that segment, not shown")
            continue
        z = signals[z_key][0]
        direction = DIRECTIONS.get(segment.lower(), "")
        own_x, reverse = z, False
        if _same(z, axis):
            own_x = None
        elif _same(z[::-1], axis):
            own_x, reverse = None, True  # the retract measured from the turning point back: on the extend's Z
        for signal, (values, unit) in signals.items():
            if signal == z_key:
                continue
            name = SIGNAL_NAMES.get(signal.lower(), signal)
            if not direction:
                name = f"{name} ({segment.lower()})"
            channels.append(Channel(name=name, unit=unit, data=(values[::-1] if reverse else values).copy(),
                                    direction=direction, x=None if own_x is None else own_x.copy(),
                                    meta={"Column": f"{segment} {signal}",
                                          **({"Order": "reversed to follow the extend's Z"} if reverse else {})}))
    if not channels:
        raise ReaderError(f"{curve.name}: no signal besides the Z sensor")
    info = _info(curve)
    position = curve.position
    if position is not None:
        info["Position"] = _position_text(position)
    if curve.mode:
        info["Mode"] = curve.mode + (f" (point {curve.point} of a map)" if curve.mode.lower() == "mapping"
                                     and curve.point else "")
    if notes:
        info["Note"] = "; ".join(notes)
    return SpectrumData(name=path.name, source_path=path, source_format=source_format, channels=channels,
                        metadata={"Header": dict(curve.header), "Columns": list(curve.columns)}, info=info,
                        x=Axis(name="Z sensor", unit="m", values=axis.copy()), position=position)


# --------------------------------------------------------------------- a map
def _levels(values: np.ndarray) -> np.ndarray:
    """The distinct values (rows or columns of a map) among ``values``: neighbours closer than a quarter of the
    largest gap belong to one level (positions written with rounding or a little noise)."""
    ordered = np.sort(values)
    gaps = np.diff(ordered)
    if not gaps.size or gaps.max() <= 0:
        return np.array([float(ordered.mean())])
    breaks = np.nonzero(gaps > 0.25 * gaps.max())[0]
    groups = np.split(ordered, breaks + 1)
    return np.array([float(g.mean()) for g in groups])


def map_dataset(curves: list[Curve], path: Path, source_format: str, notes: list[str]) -> GridData | SpectrumData:
    """The curves of a map on the grid of their positions (rows from the top: the highest Y), on a common Z axis; a
    line when the positions make one row (or column) or no grid, in the order of the points."""
    curves = sorted(curves, key=lambda c: (c.point if c.point > 0 else 10 ** 9, c.name))
    if len(curves) == 1:
        dataset = curve_dataset(curves[0], path, source_format)
        if notes:
            dataset.info["Note"] = "; ".join(([dataset.info["Note"]] if "Note" in dataset.info else []) + notes)
        return dataset
    places = [c.position for c in curves]
    cells: list[tuple[int, int]] = []
    nx = ny = 0
    if all(p is not None for p in places):
        xs, ys = np.array([p[0] for p in places]), np.array([p[1] for p in places])
        columns, rows = _levels(xs), _levels(ys)
        nx, ny = len(columns), len(rows)
        cells = [(ny - 1 - int(np.argmin(np.abs(rows - y))), int(np.argmin(np.abs(columns - x))))
                 for x, y in zip(xs, ys)]
        if nx == 1 or ny == 1 or len(set(cells)) < len(cells):  # one row or column, or not a grid: a line
            nx = 0
    if not nx:
        nx, ny = len(curves), 1
        cells = [(0, k) for k in range(len(curves))]
        columns = rows = None
    # the signals of the map: those of the first curve with a Z sensor, by segment
    datasets = []
    for curve in curves:
        try:
            datasets.append(curve_dataset(curve, path, source_format))
        except ReaderError as exc:
            datasets.append(None)
            notes.append(str(exc))
    if not any(datasets):
        raise ReaderError("No curve of the archive could be read" + (f" ({'; '.join(notes)})" if notes else ""))
    reference = next(d for d in datasets if d is not None)
    labels = [(c.name, c.direction, c.unit) for c in reference.channels]
    curves_z = []
    for dataset in datasets:
        if dataset is not None:
            curves_z += [c.x if c.x is not None else dataset.x.values for c in dataset.channels]
    curves_z = [z for z in curves_z if np.isfinite(z).sum() > 1]
    if not curves_z:
        raise ReaderError("The curves of the archive have fewer than two Z sensor values each")
    sweep = common_axis(curves_z, MAX_RESAMPLING)
    cubes = {label: np.full((ny, nx, len(sweep)), np.nan) for label in labels}
    positions = np.full((ny, nx, 2), np.nan)
    for (row, col), dataset, place in zip(cells, datasets, places):
        if dataset is None:
            continue
        if place is not None:
            positions[row, col] = place
        for channel in dataset.channels:
            label = (channel.name, channel.direction, channel.unit)
            if label not in cubes:
                continue
            z = channel.x if channel.x is not None else dataset.x.values
            ok = np.isfinite(z) & np.isfinite(channel.data)
            if ok.sum() < 2:
                continue
            order = np.argsort(z[ok])
            cubes[label][row, col] = np.interp(sweep, z[ok][order], channel.data[ok][order], left=np.nan,
                                               right=np.nan)
    channels = [Channel(name=name, unit=unit, data=cubes[(name, direction, unit)], direction=direction,
                        meta={"Column": next(c.meta.get("Column", "") for c in reference.channels
                                             if (c.name, c.direction, c.unit) == (name, direction, unit))})
                for name, direction, unit in labels if np.isfinite(cubes[(name, direction, unit)]).any()]
    info = {k: v for k, v in reference.info.items() if k not in ("Position", "Mode", "Note")}
    first_date, last_date = _date(curves[0].header), _date(curves[-1].header)
    if first_date:
        info["Date"] = first_date + (f" … {last_date}" if last_date and last_date != first_date else "")
    measured = sum(d is not None for d in datasets)
    shape = f"{nx} × {ny} points" if ny > 1 else f"line of {nx} points"
    info["Map"] = f"{shape}, {measured} curves" + (" (by their numbers)" if columns is None else "")
    notes = [*notes, "each curve has its own range of Z sensor: the curves are placed on a common axis (linear "
             "interpolation; empty outside their own range)"]
    info["Note"] = "; ".join(notes)
    metadata = {"Header (first curve)": dict(curves[0].header), "Columns": list(curves[0].columns),
                "Curves": {c.name: {"Point": c.point, "Position": _position_text(c.position) if c.position else "",
                                    "Date": _date(c.header)} for c in curves}}
    grid = GridData(name=path.name, source_path=path, source_format=source_format, channels=channels,
                    metadata=metadata, info=info, sweep=Axis(name="Z sensor", unit="m", values=sweep),
                    positions=positions if np.isfinite(positions).any() else None)
    if columns is not None:  # a grid: its frame from the positions
        dx = float(np.median(np.diff(columns)))
        dy = float(np.median(np.diff(rows)))
        grid.x_size, grid.y_size = nx * dx, ny * dy
        grid.x_offset = (float(columns[0]) + float(columns[-1])) / 2
        grid.y_offset = (float(rows[0]) + float(rows[-1])) / 2
    elif grid.positions is not None and nx > 1:  # a line: its length between its ends
        ends = grid.positions[0, [0, -1]]
        if np.isfinite(ends).all():
            grid.x_size = float(np.hypot(*(ends[1] - ends[0])))
    return grid


# --------------------------------------------------------------------- archives
def _hidden(name: str) -> bool:
    """Members of an archive that are not data: folders, macOS's resource forks (``__MACOSX/``, ``._name``)."""
    parts = PurePosixPath(name.replace("\\", "/")).parts
    return name.endswith("/") or not parts or parts[0] == "__MACOSX" or parts[-1].startswith(".")


def read_archive(path: Path) -> tuple[list[Curve], list[str]]:
    """The curve files of a ``.zip`` archive (members ``*.csv``) and notes on those left out."""
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, NotImplementedError) as exc:  # (a damaged archive, a zip version Python cannot read)
        raise ReaderError(f"Not a readable zip archive ({exc})") from exc
    curves: list[Curve] = []
    notes: list[str] = []
    with archive:
        for member in archive.infolist():
            if member.is_dir() or _hidden(member.filename) or not member.filename.lower().endswith(".csv"):
                continue
            name = PurePosixPath(member.filename.replace("\\", "/")).name
            if member.file_size > MAX_MEMBER:
                notes.append(f"{name}: too large for a curve file, left out")
                continue
            try:
                raw = archive.read(member)
            except (NotImplementedError, RuntimeError, zipfile.BadZipFile, zlib.error, EOFError, OSError,
                    ValueError) as exc:
                # (a compression this Python cannot read, a password, a damaged member or its place in the archive:
                # the others still count)
                notes.append(f"{name}: not readable from the archive ({exc})")
                continue
            try:
                curves.append(parse_curve(_decode(raw), name))
            except ReaderError as exc:
                notes.append(str(exc))
    if not curves:
        raise ReaderError("No force-distance curve file (.csv starting with 'Force-Distance Curve') in this archive"
                          + (f" ({'; '.join(notes[:3])})" if notes else ""))
    return curves, notes


def _first_member_text(head: bytes) -> bytes | None:
    """The start of the first ``.csv`` member of a zip archive from its first bytes (``head``), decompressed; None
    when the head does not reach it."""
    pos = 0
    while pos + 30 <= len(head) and head[pos:pos + 4] == b"PK\x03\x04":
        flags, method = struct.unpack_from("<HH", head, pos + 6)
        size = struct.unpack_from("<I", head, pos + 18)[0]
        name_length, extra_length = struct.unpack_from("<HH", head, pos + 26)
        name = head[pos + 30:pos + 30 + name_length].decode("utf-8", "replace")
        start = pos + 30 + name_length + extra_length
        if _hidden(name) or not name.lower().endswith(".csv"):
            if flags & 0x08 and not name.endswith("/"):
                return None  # (its size comes after its data: the next member cannot be found)
            pos = start + size
            continue
        chunk = head[start:start + size] if size else head[start:]
        if method == 0:
            return chunk
        if method == 8:
            return zlib.decompressobj(-15).decompress(chunk, 256)
        return b""  # another compression: not one of ours
    return None


# --------------------------------------------------------------------- readers
def _sniff_text(head: bytes) -> int:
    head = head.lstrip(b"\xef\xbb\xbf")
    if not head.startswith(MAGIC) or head[len(MAGIC):len(MAGIC) + 1] not in (b"\r", b"\n"):
        return 0
    return 100 if any(key in head[:2048] for key in HEADER_KEYS) else 70


@register_reader
class AFMWorkshopCurveReader(FileReader):
    name = "Force curves"
    vendor = "AFMWorkshop"
    patterns = ("*.csv",)
    data_kind = "spectrum"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return _sniff_text(head)

    def read(self, path: Path) -> list:
        path = Path(path)
        curve = parse_curve(_decode(path.read_bytes()), path.name)
        return [curve_dataset(curve, path, self.name)]


@register_reader
class AFMWorkshopMapReader(FileReader):
    name = "Force map (zip archive of curves)"
    vendor = "AFMWorkshop"
    patterns = ("*.zip",)
    data_kind = "grid"
    experimental = True  # (no real map: only an example made of one curve; the curve files themselves are checked)

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if not head.startswith(b"PK\x03\x04"):
            return 0
        text = _first_member_text(head)
        if text is None:  # (the first curve file is further in: decided when the archive is read)
            return 10 if cls.matches_name(path) else 0
        return 100 if _sniff_text(text) else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        curves, notes = read_archive(path)
        return [map_dataset(curves, path, self.name, notes)]
