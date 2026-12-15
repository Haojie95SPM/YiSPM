# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Flat files (``*_flat``): the measurements of a result-file experiment exported one per file, each complete.

Named like the result files' data files, ``<prefix>--<run>_<scan>.<channel>_flat`` (``….Z_flat``, ``….I(V)_flat``),
they hold what a data file and its parameter file hold together.  Layout (from the descriptions of open-source
readers; no example file was available: see docs/FILE_FORMATS.md) — little-endian; a text is a uint32 count and as
many UTF-16LE characters:

* ``FLAT`` and the version ``0100``;
* the **axes**, the fastest first (uint32 count): name (``Default::XYScanner::X``, ``Default::Spectroscopy::V``;
  older files ``X``, ``V``), the next (slower) axis, unit, clocks (values along it, both ways when it is measured
  there and back), raw start and increment (int32), physical start and increment (float64), measured there and back
  (int32), then its **table sets** (uint32 count; on the fastest axis only): the name of an axis and its intervals
  (uint32 count of start clock, stop clock — from 1, both included —, step: int32) — the points measured along that
  axis, e.g. every 4th pixel of the lines of a grid spectroscopy, forward then backward;
* the **channel**: name (``Z``, ``I(V)``), transfer function (``TFF_Linear1D``: (raw − Offset) / Factor;
  ``TFF_MultiLinear1D``: (raw − Offset)(Raw_1 − PreOffset) / (NeutralFactor · PreFactor); ``TFF_Identity``), unit,
  its parameters (uint32 count of name, float64), the ways it is shown (uint32 count of uint32: 3 = image forward and
  backward, 4 = planes of a volume, 5 = spectroscopy, 6 = force curve, 7 = profile, 9 = continuous curve…);
* when it was made: Unix seconds (uint64) and a text;
* the **values**: the intended and the measured count (uint32), then the measured ones (int32), in the order measured
  (:mod:`.layout`);
* the **places** (uint32 count of x, y float64 pairs, m): where a curve was measured, the ends of a manipulation path;
* the experiment: name, version, description, file specification, file creator, result file creator, user, account,
  result data file (texts), run and scan cycle (uint32);
* the experiment's **parameters** in force (uint32 count of: instance, uint32 count of: name, type — 1 integer, 2
  float, 3 boolean, 4 enumeration, 5 text —, unit, value as text), as in the result files (``XYScanner`` ``Width``…);
* the deployment parameters (uint32 count of: instance, uint32 count of: name, value).

Images (axes X, Y): each line forward then backward (right to left), the "up" image from the bottom line, the "down"
image from the top — as the result files.  Curves (one axis): the sweep from the physical start by the increment, the
way back reversed.  Grid spectroscopy (axes sweep, X, Y): the spectra of the points the table sets give, oriented as
the images, placed in the scan frame; the image of the same scan (``….Z_flat``) as topography when it is there.
"""

from __future__ import annotations

import math
import re
import struct
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np

from ...core.data import Axis, Channel, GridData, ImageData, SpectrumData
from ...core.units import format_quantity, parse_unit
from .._common import check_size, find_file
from ..registry import FileReader, ReaderError, register_reader
from .layout import Frame, Pass, default_passes, grid_channels, interval_passes, sweep_name, unravel
from .matrix import UNITS, _number, _parameters, _quantity, physical

MAGIC = b"FLAT"
VERSION = b"0100"
MAX_TEXT = 10000  # characters of a text field: more is a damaged file
VIEWS = {1: "simple 2D", 2: "simple 1D", 3: "image, forward and backward", 4: "planes of a volume", 5: "spectroscopy",
         6: "force curve", 7: "profile", 8: "interferometer", 9: "continuous curve", 10: "phase and amplitude curve",
         11: "curve set", 12: "parameterised curve set", 13: "discrete energy map", 14: "ESP image map",
         15: "downward 2D"}
# <prefix>--<run>_<scan>.<channel>_flat
NAME_RE = re.compile(r"^(?P<prefix>.+)--(?P<run>\d+)_(?P<scan>\d+)\.(?P<channel>.+)_flat$", re.IGNORECASE)


class _Stream:
    """Sequential reading of the file (little-endian)."""

    def __init__(self, raw: bytes, name: str):
        self.raw, self.pos, self.name = raw, 0, name

    def _take(self, n: int) -> int:
        if n < 0 or self.pos + n > len(self.raw):
            raise ReaderError(f"{self.name} ends before its description does (damaged or cut short)")
        start, self.pos = self.pos, self.pos + n
        return start

    def u32(self) -> int:
        return struct.unpack_from("<I", self.raw, self._take(4))[0]

    def i32(self) -> int:
        return struct.unpack_from("<i", self.raw, self._take(4))[0]

    def u64(self) -> int:
        return struct.unpack_from("<Q", self.raw, self._take(8))[0]

    def f64(self) -> float:
        return struct.unpack_from("<d", self.raw, self._take(8))[0]

    def text(self) -> str:
        n = self.u32()
        if n > MAX_TEXT:
            raise ReaderError(f"{self.name}: a text of {n} characters (damaged file?)")
        start = self._take(2 * n)
        return self.raw[start:start + 2 * n].decode("utf-16-le", errors="replace")

    def count(self, what: str, limit: int = 100000) -> int:
        n = self.u32()
        if n > limit:
            raise ReaderError(f"{self.name}: {n} {what} (damaged file?)")
        return n


@dataclass
class FlatAxis:
    name: str  # "Default::XYScanner::X"
    parent: str  # the next, slower axis
    unit: str
    clocks: int  # values along it (both ways when mirrored)
    raw_start: int
    raw_step: int
    start: float  # physical value of the first clock
    step: float  # physical increment
    mirrored: bool  # measured there and back
    tables: list[tuple[str, list[tuple[int, int, int]]]] = field(default_factory=list)

    @property
    def short(self) -> str:
        return self.name.rpartition(":")[2]


@dataclass
class FlatFile:
    axes: list[FlatAxis]
    channel: str
    transfer: tuple[str, dict]
    unit: str
    views: list[int]
    created: int
    creation_text: str
    intended: int
    raw: np.ndarray  # int32 values measured
    places: list[tuple[float, float]]
    experiment: dict[str, str]
    run: int
    scan: int
    parameters: dict[str, dict[str, tuple]]  # {instance: {name: (value, unit)}}
    deployment: dict[str, dict[str, str]]


def _value(kind: int, text: str):
    """A parameter's value from its text by its type (1 integer, 2 float, 3 boolean, 4 enumeration, 5 text)."""
    try:
        if kind == 1:
            return int(text)
        if kind == 2:
            return float(text)
    except ValueError:
        return text
    if kind == 3:
        return text.strip().lower() == "true"
    return text


def parse_flat(raw: bytes, name: str) -> FlatFile:
    if raw[:4] != MAGIC:
        raise ReaderError(f"{name} is not a flat file (no FLAT signature)")
    if raw[4:8] != VERSION:
        raise ReaderError(f"Flat file version {raw[4:8].decode('latin-1')!r}: only version 0100 is known")
    s = _Stream(raw, name)
    s.pos = 8
    axes = []
    for _ in range(s.count("axes", 16)):
        axis = FlatAxis(name=s.text(), parent=s.text(), unit=s.text(), clocks=s.u32(), raw_start=s.i32(),
                        raw_step=s.i32(), start=s.f64(), step=s.f64(), mirrored=s.i32() != 0)
        for _ in range(s.count("table sets", 64)):
            table_name = s.text()
            intervals = [(s.i32(), s.i32(), s.i32()) for _ in range(s.count("intervals", 4096))]
            axis.tables.append((table_name, intervals))
        axes.append(axis)
    if not axes:
        raise ReaderError(f"{name}: no axis")
    channel, function, unit = s.text(), s.text(), s.text()
    parameters = {}
    for _ in range(s.count("transfer function parameters", 256)):
        label = s.text()
        parameters[label] = s.f64()
    views = [s.u32() for _ in range(s.count("views", 256))]
    created, creation_text = s.u64(), s.text()
    intended, measured = s.u32(), s.u32()
    if measured > intended:
        raise ReaderError(f"{name}: {measured} values measured of {intended} intended (damaged file?)")
    check_size(intended)
    start = s._take(4 * measured)
    values = np.frombuffer(raw, "<i4", count=measured, offset=start)
    places = [(s.f64(), s.f64()) for _ in range(s.count("places", 10 ** 6))]
    keys = ("Name", "Version", "Description", "File specification", "File creator", "Result file creator", "User",
            "Account", "Result data file")
    experiment = {key: s.text() for key in keys}
    run, scan = s.u32(), s.u32()
    state: dict[str, dict[str, tuple]] = {}
    for _ in range(s.count("parameter instances", 10000)):
        group = state.setdefault(s.text(), {})
        for _ in range(s.count("parameters", 100000)):
            label, kind, unit_name, text = s.text(), s.u32(), s.text(), s.text()
            group[label] = (_value(kind, text), unit_name)
    deployment: dict[str, dict[str, str]] = {}
    for _ in range(s.count("deployment instances", 10000)):
        group = deployment.setdefault(s.text(), {})
        for _ in range(s.count("deployment parameters", 100000)):
            label = s.text()
            group[label] = s.text()
    return FlatFile(axes=axes, channel=channel, transfer=(function, parameters), unit=unit, views=views,
                    created=created, creation_text=creation_text, intended=intended, raw=values, places=places,
                    experiment=experiment, run=run, scan=scan, parameters=state, deployment=deployment)


def _date(seconds: int) -> str:
    try:
        return datetime.fromtimestamp(seconds).strftime("%d/%m/%Y %H:%M:%S")
    except (OverflowError, OSError, ValueError):
        return ""


def _si_unit(unit: str) -> tuple[float, str]:
    """(factor, SI unit) of a unit as written (an SI symbol, or a name: Meter, Volt…)."""
    return parse_unit(UNITS.get(unit, unit))


def _base_name(channel: str) -> str:
    """"I(V)" -> "I": the axis says against what."""
    return re.sub(r"\(\w+\)$", "", channel) or channel


@register_reader
class OmicronFlatReader(FileReader):
    name = "Flat file"
    vendor = "Omicron (Vernissage)"
    patterns = ("*_flat",)
    data_kind = "mixed"
    experimental = True

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if head.startswith(MAGIC + VERSION):
            return 100
        if head.startswith(MAGIC) and cls.matches_name(path):
            return 60  # (another version: read() says so)
        return 15 if cls.matches_name(path) else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        flat = parse_flat(path.read_bytes(), path.name)
        values, conversion, understood = physical(flat.raw, flat.transfer)
        factor, unit = _si_unit(flat.unit)
        if understood:
            values = values * factor
        else:
            unit = "a.u."
        count = math.prod(self._count(flat, axis) for axis in flat.axes)  # (before any array: a damaged size)
        if count != flat.intended:
            raise ReaderError(f"The axes ({self._axes_text(flat)}) describe {count} values, the file "
                              f"{flat.intended}: this layout is not understood (please share the file so that the "
                              f"reader can be extended)")
        passes = self._passes(flat)
        notes = []
        if len(flat.raw) < flat.intended:
            notes.append(f"incomplete measurement: {len(flat.raw)} of {flat.intended} values (the rest without data)")
        info = self._info(flat)
        metadata = self._metadata(flat, unit, conversion)
        shorts = [a.short for a in flat.axes]
        if len(flat.axes) == 2 and shorts == ["X", "Y"]:
            datasets = [self._image(path, flat, passes, values, unit, conversion, info, metadata)]
        elif len(flat.axes) == 1:
            datasets = [self._curve(path, flat, passes[0], values, unit, conversion, info, metadata)]
        elif len(flat.axes) == 3 and shorts[1:] == ["X", "Y"]:
            datasets = self._grids(path, flat, passes, values, unit, conversion, info, metadata)
        else:
            raise ReaderError(f"Data along {self._axes_text(flat)} are not supported yet (please share the file so "
                              f"that the reader can be extended)")
        if notes:
            for dataset in datasets:
                dataset.info["Note"] = "; ".join(notes + ([dataset.info["Note"]] if "Note" in dataset.info else []))
        return datasets

    # ------------------------------------------------------------- layout
    @staticmethod
    def _count(flat: FlatFile, axis: FlatAxis) -> int:
        """The values measured along an axis (all its passes), from its clocks or the table set naming it."""
        intervals = next((i for name, i in flat.axes[0].tables if name == axis.name), None)
        if intervals is None:
            return axis.clocks
        return sum((stop - start) // step + 1 if step > 0 and stop >= start else 0 for start, stop, step in intervals)

    @staticmethod
    def _passes(flat: FlatFile) -> list[tuple[list[Pass], int]]:
        """The passes of every axis: from the table sets of the fastest axis when one names it, else one way or there
        and back."""
        tables = {name: intervals for name, intervals in flat.axes[0].tables}
        for axis in flat.axes[1:]:
            if axis.tables:
                raise ReaderError(f"Table sets on the axis {axis.name} (not the fastest one): not understood")
        for k in range(1, len(flat.axes)):
            if flat.axes[k].name != flat.axes[k - 1].parent:
                raise ReaderError(f"The axes are not listed from the fastest to the slowest ({flat.axes[k - 1].name} "
                                  f"is followed by {flat.axes[k - 1].parent!r}, not {flat.axes[k].name})")
        unknown = [name for name in tables if name not in {a.name for a in flat.axes}]
        if unknown:
            raise ReaderError(f"Table set of an unknown axis {unknown[0]!r}")
        result = []
        for axis in flat.axes:
            if axis.name in tables:
                result.append(interval_passes(axis.clocks, axis.mirrored, tables[axis.name]))
            else:
                result.append(default_passes(axis.clocks, axis.mirrored))
        return result

    @staticmethod
    def _axes_text(flat: FlatFile) -> str:
        return " × ".join(f"{a.short} ({a.clocks}{', there and back' if a.mirrored else ''}"
                          f"{', ' + str(sum(len(i) for _, i in a.tables)) + ' intervals' if a.tables else ''})"
                          for a in flat.axes)

    def _frame(self, flat: FlatFile, nx: int, ny: int) -> Frame:
        """The scan frame: its size from the X and Y axes (points × increment; else the scanner's Width, Height), its
        centre and angle from the scanner's parameters (else from the axes)."""
        x_axis, y_axis = flat.axes[-2], flat.axes[-1]
        sizes = []
        for axis, n, key in ((x_axis, nx, "Width"), (y_axis, ny, "Height")):
            factor, si = _si_unit(axis.unit)
            size = abs(axis.step * factor) * n if si == "m" and axis.step else math.nan
            if not (math.isfinite(size) and size > 0):
                size = abs(_number(flat.parameters, "XYScanner", key, float(n)))
            sizes.append(size or float(n))
        centre = []
        for axis, n, key in ((x_axis, nx, "X_Offset"), (y_axis, ny, "Y_Offset")):
            value = _number(flat.parameters, "XYScanner", key)
            if not math.isfinite(value):
                factor, si = _si_unit(axis.unit)
                value = (axis.start + axis.step * (n - 1) / 2) * factor if si == "m" else 0.0
            centre.append(value)
        return Frame(width=sizes[0], height=sizes[1], centre=(centre[0], centre[1]),
                     angle=_number(flat.parameters, "XYScanner", "Angle", 0.0))

    # ------------------------------------------------------------- images
    def _image(self, path, flat, passes, values, unit, conversion, info, metadata) -> ImageData:
        (x_passes, nx), (y_passes, ny) = passes
        blocks = unravel(values, [x_passes, y_passes])
        channels, empty = [], []
        for (iy, ix), block in blocks.items():
            name = flat.channel
            if len(y_passes) > 1:
                name += " down" if y_passes[iy].backward else " up"
                if len(y_passes) > 2:
                    name += f" {iy + 1}"
            direction = "backward" if x_passes[ix].backward else "forward"
            if len(x_passes) > 2:
                name += f" #{ix + 1}"
            image = block[::-1]  # (index 0: the bottom line; row 0 shown on top)
            if not np.isfinite(image).any():
                empty.append(f"{name} ({direction})")
                continue
            channels.append(Channel(name=name, unit=unit, data=np.ascontiguousarray(image), direction=direction,
                                    meta={"conversion": conversion}))
        if not channels:
            raise ReaderError(f"{path.name}: the scan was stopped before any line was measured")
        if empty:
            info["Not measured"] = ", ".join(empty)
        frame = self._frame(flat, nx, ny)
        shape = channels[0].data.shape
        return ImageData(name=path.name, source_path=path, source_format=self.name, channels=channels,
                         metadata=metadata, info=info, x_size=frame.width * shape[1] / nx,
                         y_size=frame.height * shape[0] / ny, x_offset=frame.centre[0], y_offset=frame.centre[1],
                         angle=frame.angle)

    # ------------------------------------------------------------- curves
    def _curve(self, path, flat, passes, values, unit, conversion, info, metadata) -> SpectrumData:
        v_passes, n = passes
        axis = flat.axes[0]
        factor, x_unit = _si_unit(axis.unit)
        x_all = (axis.start + axis.step * np.arange(n)) * factor
        blocks = unravel(values, [v_passes])
        reference = np.sort(v_passes[0].index)
        channels, empty = [], []
        base = _base_name(flat.channel)
        for k, one in enumerate(v_passes):
            index = np.sort(one.index)
            direction = ("backward" if one.backward else "forward") if len(v_passes) > 1 else ""
            name = base + (f" #{k + 1}" if len(v_passes) > 2 else "")
            data = blocks[(k,)]
            if not np.isfinite(data).any():
                empty.append(f"{name} ({direction})" if direction else name)
                continue
            same = len(index) == len(reference) and bool(np.all(index == reference))
            channels.append(Channel(name=name, unit=unit, data=data, direction=direction,
                                    x=None if same else x_all[index].copy(),
                                    meta={"channel": flat.channel, "conversion": conversion}))
        if not channels:
            raise ReaderError(f"{path.name}: the measurement was stopped before any point was measured")
        if empty:
            info["Not measured"] = ", ".join(empty)
        x = x_all[reference]
        name = sweep_name(axis.name, x_unit)
        if len(x):
            info["Sweep"] = (f"{format_quantity(x[0], x_unit, 4)} → {format_quantity(x[-1], x_unit, 4)}"
                             + (" and back" if any(p.backward for p in v_passes) else "") + f", {len(x)} points")
        position = None
        if flat.places:
            px, py = flat.places[0]
            if math.isfinite(px) and math.isfinite(py):
                position = (px, py)
                info["Position"] = f"x = {px * 1e9:.3f} nm, y = {py * 1e9:.3f} nm"
        return SpectrumData(name=path.name, source_path=path, source_format=self.name, channels=channels,
                            metadata=metadata, info=info, x=Axis(name=name, unit=x_unit, values=x),
                            position=position)

    # ------------------------------------------------------------- grids
    def _grids(self, path, flat, passes, values, unit, conversion, info, metadata) -> list[GridData]:
        """One grid per set of points (normally one: the forward and backward passes over the same points)."""
        (v_passes, nv), (x_passes, nx), (y_passes, ny) = passes
        blocks = unravel(values, [v_passes, x_passes, y_passes])
        sweep_axis = flat.axes[0]
        factor, s_unit = _si_unit(sweep_axis.unit)
        groups, empty = grid_channels(blocks, v_passes, x_passes, y_passes, _base_name(flat.channel), unit,
                                      {"channel": flat.channel, "conversion": conversion})
        if not groups:
            raise ReaderError(f"{path.name}: the measurement was stopped before any spectrum was measured")
        if empty:
            info["Not measured"] = ", ".join(empty)
        frame = self._frame(flat, nx, ny)
        topography = self._topography(path)
        grids = []
        for (columns, rows, sweep_index), channels in groups.items():
            sweep = (sweep_axis.start + sweep_axis.step * np.asarray(sweep_index, dtype=float)) * factor
            geometry = frame.grid(np.asarray(columns), np.asarray(rows), nx, ny)
            grid_info = dict(info)
            grid_info["Grid"] = (f"{len(columns)} × {len(rows)} points"
                                 + (f", every {int(columns[1] - columns[0])} pixels" if len(columns) > 1
                                    and columns[1] - columns[0] > 1 else "") + f" of a {nx} × {ny} scan")
            grid_info["Sweep"] = (f"{format_quantity(sweep[0], s_unit, 4)} → {format_quantity(sweep[-1], s_unit, 4)}"
                                  + (" and back" if len(v_passes) > 1 else "") + f", {len(sweep)} points")
            grids.append(GridData(name=path.name, source_path=path, source_format=self.name, channels=channels,
                                  metadata=metadata, info=grid_info,
                                  sweep=Axis(name=sweep_name(sweep_axis.name, s_unit), unit=s_unit, values=sweep),
                                  topography=topography, **geometry))
        return grids

    def _topography(self, path: Path) -> ImageData | None:
        """The image of the same scan (``….Z_flat``) in the folder, if there is one."""
        match = NAME_RE.match(path.name)
        if not match or match.group("channel").lower() == "z":
            return None
        image_file = find_file(path.parent, f"{match.group('prefix')}--{match.group('run')}_{match.group('scan')}"
                                            f".Z_flat")
        if image_file is None:
            return None
        try:
            found = [d for d in self.read(image_file) if isinstance(d, ImageData)]
        except (ReaderError, OSError, ValueError, struct.error):
            return None
        return found[0] if found else None

    # ------------------------------------------------------------- information
    @staticmethod
    def _info(flat: FlatFile) -> dict:
        info: dict = {}
        date = _date(flat.created)
        if date:
            info["Date"] = date
        bias = _quantity(flat.parameters, "GapVoltageControl", "Voltage")
        if bias is not None:
            info["Bias"] = bias
        set_point = _quantity(flat.parameters, "Regulator", "Setpoint_1")
        if set_point is not None:
            info["Set point"] = set_point
        info["Cycle"] = f"{flat.run}_{flat.scan}"
        software = flat.experiment.get("Result file creator") or flat.experiment.get("File creator")
        if software:
            info["Software"] = software
        name = " ".join(v for v in (flat.experiment.get("Name"), flat.experiment.get("Version")) if v)
        if name:
            info["Experiment"] = name
        if flat.experiment.get("User"):
            info["User"] = flat.experiment["User"]
        return info

    @staticmethod
    def _metadata(flat: FlatFile, unit: str, conversion: str) -> dict:
        return {
            "Flat file": {"Channel": flat.channel, "Unit": unit, "Transfer function": flat.transfer[0],
                          "Transfer parameters": dict(flat.transfer[1]), "Conversion": conversion,
                          "Shown as": ", ".join(VIEWS.get(v, str(v)) for v in flat.views),
                          "Values": f"{len(flat.raw)} of {flat.intended}", "Created": _date(flat.created),
                          "Creation text": flat.creation_text, "Run and scan cycle": f"{flat.run}_{flat.scan}"},
            "Axes": {a.name: {"Next axis": a.parent, "Unit": a.unit, "Clocks": a.clocks,
                              "There and back": a.mirrored, "Raw start": a.raw_start, "Raw increment": a.raw_step,
                              "Start": a.start, "Increment": a.step,
                              **({"Table sets": {name: [list(i) for i in intervals] for name, intervals in a.tables}}
                                 if a.tables else {})} for a in flat.axes},
            "Places (m)": [list(p) for p in flat.places],
            "Experiment": dict(flat.experiment),
            "Parameters": _parameters(flat.parameters),
            "Deployment": {k: dict(v) for k, v in flat.deployment.items()},
        }
