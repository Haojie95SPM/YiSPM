# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Formats held in containers — NetCDF, XML, ZIP archives.

* **NetCDF image** (``.nc``, written by GSXM): a NetCDF file in the classic (``CDF\\x01``) or 64-bit-offset
  (``CDF\\x02``) format of Unidata's specification (big-endian header of dimensions, attributes and variables, each
  variable with its type, size and offset).  The data: the variable ``H`` (or ``FloatField``) of dimensions (time,
  value, dimy, dimx).  ``rangex``, ``rangey``, ``offsetx``, ``offsety`` give the frame in Å (GSXM's own note: "always
  stored in Angstroem, the unit is used for display only"); ``dz`` is the step of the values, in the unit written in
  the ``unit`` attribute of ``rangez``.  Several layers (or times) evenly spaced make a grid against them, else an
  image each; a ``basename`` holding ``-Xm-`` was scanned right to left (mirrored here).
* **XML scan** (``.xml``): ``<scan xmlns=".../SPM">``; every value inside ``<v>`` elements.  Under
  ``vector/contents``: ``size`` (fast / slow axis pixels), ``area`` (unit, size), ``axis`` (name, unit, start, stop)
  and ``direction`` groups (name forward / backward) of ``channel`` entries (name, unit, data: float32 LE in Base64,
  possibly fewer values than pixels for a stopped scan), and ``instrumental_parameters`` (groups such as
  ``z_control`` of values, ``<name>_unit`` giving the unit of ``<name>``).  Images from the bottom line; a scan of
  one line: curves against the first axis; several lines with two axes or more: a curve per line against the first
  axis, the lines going from the second axis's start to its stop.
* **Archive of scans (NSTDAT)** (``.nstdat``): a ZIP archive of ``<n>.lsdlsd`` items whose first line says the kind
  (UTF-8 with a BOM, else Cyrillic cp1251): ``3d`` — header lines (``XCUnit <unit> <n>``, ``ZCUnit …``,
  ``PlotsXLimits <min> <max>``, ``PlotsYLimits …``, ``Name …``, ``Attributes`` k*_*|^_^v pairs with XMin / XMax /
  YMin / YMax / RawBinData), ``[BeginOfItem]``, then ``x y z`` lines or, binary, the number of lines and each line's
  count and float64 values —; ``2d`` — curves of ``x y`` lines between ``[BeginOfItem]`` and ``[EndOfItem]``; ``4d``
  — a spectral map: a binary header (direction, start corner, columns, rows, X / Y limits, the spectrum's window...)
  and one spectrum (uint32 count, float64 values) per point.
* **Archive of scans (NAO)** (``.nao``): a ZIP archive.  Version 1.33: ``NAO_v133.txt``, ``Data/Imaging.xml``
  (``ImagingParameters`` text: Resolution, Size in m; ``ChannelData`` Name, Unit with ``Left`` / ``Right``
  sub-files; ``FlexGrid/Locus`` spectra at pixel X, Y) or ``Data/Spectro.xml`` (sweep from / to / unit, the values
  as text).  Version 1.23: ``Scan/Measure.xml`` (Streams, Parameters) and ``Scan/Data/<stream>_Left.dat``.  An
  image stream: width, height, the number of lines, then each line's number (from the bottom) and float32 values.
"""

from __future__ import annotations

import base64
import re
import struct
import xml.etree.ElementTree as ElementTree
from pathlib import Path

import numpy as np

from ...core.data import Axis
from ...core.units import format_quantity
from ..registry import FileReader, ReaderError, register_reader
from . import _shared as t

ANGSTROM = 1e-10


# ---------------------------------------------------------------------------------------------------- NetCDF
_NC = {1: "i1", 2: "S1", 3: ">i2", 4: ">i4", 5: ">f4", 6: ">f8"}


class NetCdfHeader:
    """The header of a classic NetCDF file (Unidata's format specification)."""

    def __init__(self, raw: bytes, dimensions_only: bool = False):
        if raw[:4] not in (b"CDF\x01", b"CDF\x02"):
            raise ReaderError("Not a NetCDF file")
        self.raw, self.pos = raw, 4
        self.wide = raw[3] == 2
        self.records = self._int()
        self.dimensions = [(name, length) for name, length in self._list(10, self._dimension)]
        self.attributes = {} if dimensions_only else dict(self._list(12, self._attribute))
        self.variables = {} if dimensions_only else dict(self._list(11, self._variable))

    def _int(self) -> int:
        value, self.pos = t.record(self.raw, self.pos, [("v", "I")], ">")
        return value["v"]

    def _text(self) -> str:
        n = self._int()
        text = self.raw[self.pos:self.pos + n].decode("latin-1")
        self.pos += -(-n // 4) * 4   # (padded to 4 bytes)
        return text

    def _list(self, tag: int, item) -> list:
        found, count = self._int(), self._int()
        if found not in (0, tag) or (count and not found):
            raise ReaderError("Damaged NetCDF header")
        return [item() for _ in range(count)]

    def _dimension(self) -> tuple[str, int]:
        return self._text(), self._int()

    def _attribute(self) -> tuple[str, object]:
        name, kind, count = self._text(), self._int(), self._int()
        if kind not in _NC:
            raise ReaderError(f"Unknown NetCDF type {kind}")
        size = np.dtype(_NC[kind]).itemsize * count
        block = self.raw[self.pos:self.pos + size]
        self.pos += -(-size // 4) * 4
        return name, (t.text_of(block) if kind == 2 else np.frombuffer(block, _NC[kind]).astype(float))

    def _variable(self) -> tuple[str, dict]:
        name = self._text()
        dims = [self._int() for _ in range(self._int())]
        attributes = dict(self._list(12, self._attribute))
        kind, size = self._int(), self._int()
        start = (self._int() << 32 | self._int()) if self.wide else self._int()
        if kind not in _NC:
            raise ReaderError(f"Unknown NetCDF type {kind}")
        return name, {"dims": dims, "attributes": attributes, "kind": kind, "size": size, "start": start}

    def values(self, name: str, count: int | None = None) -> np.ndarray:
        var = self.variables[name]
        dtype = np.dtype(_NC[var["kind"]])
        count = var["size"] // dtype.itemsize if count is None else count
        if var["start"] + count * dtype.itemsize > len(self.raw):
            raise ReaderError(f"The NetCDF variable {name} lies outside the file")
        return np.frombuffer(self.raw, dtype, count, var["start"])

    def number(self, name: str) -> float | None:
        if name not in self.variables or self.variables[name]["kind"] not in (5, 6):
            return None
        value = float(self.values(name, 1)[0])
        return value if np.isfinite(value) else None

    def string(self, name: str) -> str:
        var = self.variables.get(name)
        return t.text_of(self.raw[var["start"]:var["start"] + var["size"]]) if var else ""


@register_reader
class NetCdfImageReader(FileReader):
    name = "NetCDF image"
    vendor = "GSXM (NetCDF)"
    patterns = ("*.nc",)
    data_kind = "mixed"
    experimental = True
    listed = False

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if head[:4] not in (b"CDF\x01", b"CDF\x02"):
            return 0
        try:
            names = {name for name, _ in NetCdfHeader(head, dimensions_only=True).dimensions}
        except ReaderError:
            return 0
        return 80 if {"dimx", "dimy"} <= names else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        cdf = NetCdfHeader(path.read_bytes())
        if cdf.records:
            raise ReaderError("NetCDF files with records are not supported")
        name = next((n for n in ("H", "FloatField") if n in cdf.variables), None)
        if name is None:
            raise ReaderError("No data variable (H or FloatField) in the file")
        var = cdf.variables[name]
        dims = [cdf.dimensions[i] for i in var["dims"]]
        if [d[0] for d in dims] != ["time", "value", "dimy", "dimx"]:
            raise ReaderError("The data do not have the dimensions time, value, dimy, dimx")
        times, layers, rows, cols = (max(1, d[1]) for d in dims)
        if cdf.number("sranger_mk2_hwi_fast_scan_flag") == 1 or (
                "sranger_mk2_hwi_fast_scan_flag" in cdf.variables
                and int(cdf.values("sranger_mk2_hwi_fast_scan_flag", 1)[0]) == 1):
            raise ReaderError("Fast-scan files are not supported")
        data = cdf.values(name, times * layers * rows * cols).astype(float).reshape(times, layers, rows, cols)
        if "-Xm-" in cdf.string("basename") and "-Xp-" not in cdf.string("basename"):
            data = data[..., ::-1]
        z_attrs = cdf.variables.get("rangez", {}).get("attributes", {})
        q_z, z_unit = t.unit(next((z_attrs[k] for k in ("unit", "unitSymbol", "var_unit")
                                   if isinstance(z_attrs.get(k), str)), ""))
        step = cdf.number("dz") or 1.0
        data *= step * q_z
        width = (cdf.number("rangex") or cols) * ANGSTROM
        height = (cdf.number("rangey") or rows) * ANGSTROM
        left = (cdf.number("offsetx") or 0.0) * ANGSTROM - width / 2
        top = (cdf.number("offsety") or 0.0) * ANGSTROM - height / 2
        meta = {k: cdf.string(k) for k in ("comment", "dateofscan", "basename", "title") if cdf.string(k)}
        meta.update({k: v for k, v in cdf.attributes.items() if isinstance(v, str)})
        label = var["attributes"].get("long_name") if isinstance(var["attributes"].get("long_name"), str) else "Data"
        layer_values = cdf.values("value", layers).astype(float) if layers > 1 and "value" in cdf.variables \
            else np.arange(layers, dtype=float)
        time_values = cdf.values("time", times).astype(float) if times > 1 and "time" in cdf.variables \
            else np.arange(times, dtype=float)
        if (layers > 1) != (times > 1):  # one series: a grid when evenly spaced
            series, values = (data[0], layer_values) if layers > 1 else (data[:, 0], time_values)
            if _evenly_spaced(values):
                if layers > 1:
                    unit_text = cdf.variables["value"]["attributes"].get("unit", "") if "value" in cdf.variables \
                        else ""
                    q, u = t.unit(unit_text if isinstance(unit_text, str) else "")
                    sweep = Axis(name="Value", unit=u, values=values * q)
                else:
                    sweep = Axis(name="Time", unit="s", values=values)
                cube = np.moveaxis(series, 0, -1)
                if sweep.values[-1] < sweep.values[0]:
                    cube, sweep = cube[..., ::-1], Axis(name=sweep.name, unit=sweep.unit, values=sweep.values[::-1])
                return [t.grid(path, self.name, [t.channel(label, cube, z_unit)], sweep, width, height, "m", left,
                               top, meta)]
        frames = []
        for layer in range(layers):
            for moment in range(times):
                parts = ([f"layer {layer_values[layer]:g}"] if layers > 1 else []) + \
                        ([f"time {time_values[moment]:g}"] if times > 1 else [])
                frames.append(t.Frame(channel=t.channel(", ".join(parts) or label, data[moment, layer], z_unit),
                                      width=width, height=height, xy_unit="m", left=left, top=top))
        return t.images(path, self.name, frames, meta)


def _evenly_spaced(values: np.ndarray, tolerance: float = 0.01) -> bool:
    steps = np.diff(values)
    if not steps.size or np.any(steps == 0):
        return False
    return bool(np.all(np.abs(steps / steps[0] - 1) <= tolerance))


# ---------------------------------------------------------------------------------------------------- XML scan
def _bare(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _find(element, path: str):
    """The element at ``path`` ("a/b/c", namespaces ignored) under ``element``, or None."""
    for name in path.split("/"):
        if element is None:
            return None
        element = next((child for child in element if _bare(child.tag) == name), None)
    return element


def _value(element, path: str = "") -> str | None:
    """The text inside the innermost ``<v>`` of the element at ``path``."""
    element = _find(element, path) if path else element
    if element is None:
        return None
    texts = [item.text.strip() for item in element.iter() if _bare(item.tag) == "v" and item.text and item.text.strip()]
    return texts[-1] if texts else None


def _entries(element, path: str) -> list:
    """The ``contents`` children of the ``vector`` at ``path``."""
    vector = _find(element, path)
    return [child for child in vector if _bare(child.tag) == "contents"] if vector is not None else []


def _own_value(element) -> str | None:
    """The text of the ``<v>`` right inside ``element`` (not of a ``<v>`` deeper in it), or None."""
    v = next((child for child in element if _bare(child.tag) == "v"), None)
    if v is None:
        return None
    return (v.text or "").strip() or None


def _parameters(group, into: dict[str, str] | None = None, title: str = "") -> dict[str, str]:
    """The settings under ``group``, one entry per value: those of a group of settings (``z_control``...) as
    "Z control: Setpoint", each ``<name>_unit`` written after the value of ``<name>``."""
    into = {} if into is None else into
    if group is None:
        return into
    children = [child for child in group if _bare(child.tag) != "v"]
    values = {_bare(child.tag): value for child in children if (value := _own_value(child)) is not None}
    for child in children:
        name = _bare(child.tag)
        label = ": ".join(filter(None, (title, name.replace("_", " ").capitalize())))
        if name not in values:      # a group of settings, or the <contents> / <vector> holding them
            _parameters(child, into, title if name in ("contents", "vector") else label)
        elif not (name.endswith("_unit") and name[:-len("_unit")] in values):
            into[label] = " ".join(filter(None, (values[name], values.get(name + "_unit"))))
    return into


@register_reader
class XmlScanReader(FileReader):
    name = "XML scan"
    vendor = "Nanoscan"
    patterns = ("*.xml",)
    data_kind = "mixed"
    experimental = True
    listed = False

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        start = head[:1024]
        spaces = (b'xmlns="http://www.swissprobe.com/SPM"', b'xmlns="http://www.nanoscan.ch/SPM"')
        return 100 if start.startswith(b"<?xml") and b"<scan" in start and any(s in start for s in spaces) else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        try:
            root = ElementTree.parse(path).getroot()
        except ElementTree.ParseError as exc:
            raise ReaderError(f"XML error: {exc}") from exc
        scan = _find(root, "vector/contents")
        if _bare(root.tag) != "scan" or scan is None:
            raise ReaderError("Not an XML scan of this kind")
        cols = int(float(_value(scan, "size/contents/fast_axis") or 0))
        rows = int(float(_value(scan, "size/contents/slow_axis") or 0))
        if cols <= 0 or rows <= 0:
            raise ReaderError("Invalid scan size")
        area_unit = _value(scan, "area/contents/unit")
        q_xy, xy_unit = t.unit(area_unit) if area_unit else (1.0, "px")
        width = abs(float(_value(scan, "area/contents/size/contents/fast_axis") or 0)) * q_xy
        height = abs(float(_value(scan, "area/contents/size/contents/slow_axis") or 0)) * q_xy
        axes = [{"name": _value(a, "name") or "X", "unit": _value(a, "unit") or "",
                 "start": float(_value(a, "start/vector") or 0), "stop": float(_value(a, "stop/vector") or 1)}
                for a in _entries(scan, "axis/vector")]
        measured = []
        for group in _entries(scan, "direction/vector"):
            direction = {"forward": "forward", "backward": "backward"}.get((_value(group, "name") or "").lower(), "")
            for entry in _entries(group, "channel/vector"):
                encoded = _value(entry, "data")
                if not encoded:
                    continue
                raw = base64.b64decode(encoded)
                values = np.frombuffer(raw[:len(raw) // 4 * 4], "<f4").astype(float)[:rows * cols]
                q, unit = t.unit(_value(entry, "unit"))
                measured.append((_value(entry, "name") or "Data", values * q, unit, direction))
        if not measured:
            raise ReaderError("No channel data in the file")
        meta = _parameters(_find(scan, "instrumental_parameters/contents"))
        if axes and (rows == 1 or len(axes) >= 2):
            return [self._curves(path, cols, rows, axes, measured, meta)]
        frames = []
        for name, values, unit, direction in measured:
            lines = -(-values.size // cols)
            full = np.full(lines * cols, np.nan)
            full[:values.size] = values
            frames.append(t.Frame(channel=t.channel(name, t.bottom_up(full.reshape(lines, cols)), unit, direction),
                                  width=width or cols, height=(height or rows) * lines / rows, xy_unit=xy_unit))
        return t.images(path, self.name, frames, meta)

    def _curves(self, path: Path, cols: int, rows: int, axes: list[dict], measured: list, meta: dict):
        """Sweeps against the first axis: one curve per channel for one line; for several lines (with a second
        axis) one curve per line, named after its value of the second axis (the lines from its start to its stop)."""
        sweep = axes[0]
        q, unit = t.unit(sweep["unit"])
        if sweep["stop"] == sweep["start"]:     # a sweep without extent: its points numbered
            x = t.sampled_axis("Point", "", cols, 0.0, float(cols))
        else:
            x = t.sampled_axis(sweep["name"], unit, cols, sweep["start"] * q, (sweep["stop"] - sweep["start"]) * q)
        if rows > 1:
            q_line, line_unit = t.unit(axes[1]["unit"])
            settings = np.linspace(axes[1]["start"], axes[1]["stop"], rows) * q_line
        chans = []
        for name, values, unit_, direction in measured:
            for line in range(rows):
                part = values[line * cols:(line + 1) * cols]
                if not part.size:       # a stopped measurement: the lines it did not reach
                    break
                label = name if rows == 1 else \
                    f"{name} ({axes[1]['name']} = {format_quantity(settings[line], line_unit, 4)})"
                chans.append(t.channel(label, np.pad(part, (0, cols - part.size), constant_values=np.nan), unit_,
                                       direction))
        return t.curves(path, self.name, x, chans, meta)


# ------------------------------------------------------------------------------------------- NSTDAT archives
def _scale(line: str) -> tuple[float, str, str]:
    """A ``XCUnit <unit> <n>`` line: (factor of the unit's prefix, SI unit, the third field as written)."""
    parts = line.split(" ")
    factor, unit = t.unit(parts[1] if len(parts) > 1 else "")
    return factor, unit, parts[2] if len(parts) > 2 else ""


def _attributes(line: str) -> dict[str, str]:
    parts = line.split(" ", 1)[1].split("*_*|^_^") if " " in line else []
    return dict(zip(parts[0::2], parts[1::2]))


@register_reader
class NstdatReader(FileReader):
    name = "Archive of scans (NSTDAT)"
    vendor = "NanoScanTech"
    patterns = ("*.nstdat",)
    data_kind = "mixed"
    experimental = True
    listed = False

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 100 if head.startswith(b"PK\x03\x04") and t.zip_holds(path, "0.lsdlsd") else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        out = []
        with t.open_zip(path) as archive:
            items = [n for n in archive.namelist() if n.endswith(".lsdlsd")]
            for number, item in enumerate(items):
                raw = archive.read(item)
                codec = "utf-8" if raw.startswith(b"\xef\xbb\xbf") else "cp1251"
                body = raw[3:] if codec == "utf-8" else raw
                kind, _, rest = body.partition(b"\n")
                reader = {b"3d": self._image, b"2d": self._curves, b"4d": self._spectral_map}.get(kind.strip())
                if reader is None:
                    continue
                try:
                    out.extend(reader(path, rest, codec, f"{path.name} [{number}]"))
                except (ReaderError, ValueError, IndexError, struct.error):
                    continue
        if not out:
            raise ReaderError("No data could be read from the archive")
        return out

    @staticmethod
    def _header(body: bytes, codec: str) -> tuple[list[str], int]:
        """The text lines before ``[BeginOfItem]``, and where the item starts."""
        marker = body.find(b"[BeginOfItem]")
        if marker < 0:
            raise ReaderError("An item has no [BeginOfItem]")
        end = body.find(b"\n", marker)
        return body[:marker].decode(codec, "replace").splitlines(), (len(body) if end < 0 else end + 1)

    def _image(self, path: Path, body: bytes, codec: str, name: str) -> list:
        lines, start = self._header(body, codec)
        q_xy, xy_unit, q_z, z_unit = 1.0, "", 1.0, ""
        limits = {"x": (0.0, 1.0), "y": (0.0, 1.0)}
        title, meta, binary = "", {}, False
        for line in lines:
            if line.startswith("XCUnit"):
                q_xy, xy_unit, meta["XCUnit"] = _scale(line)
            elif line.startswith("ZCUnit"):
                q_z, z_unit, meta["ZCUnit"] = _scale(line)
            elif line.startswith(("PlotsXLimits", "PlotsYLimits")):
                low, high = (float(v) for v in line.split(" ")[1:3])
                limits["x" if line.startswith("PlotsX") else "y"] = (low, high)
            elif line.startswith("Name") and not title:
                title = line.partition(" ")[2]
            elif line.startswith("Attributes"):
                attributes = _attributes(line)
                meta.update(attributes)
                title = title or attributes.get("Name", "")
                for axis in ("X", "Y"):
                    low = float(attributes.get(f"{axis}Min", limits[axis.lower()][0]))
                    high = float(attributes.get(f"{axis}Max", limits[axis.lower()][1]))
                    limits[axis.lower()] = (low, high)
                binary = attributes.get("RawBinData", "").lower() == "true"
        if binary:
            count, pos = t.record(body, start, [("lines", "I")])
            rows = []
            for _ in range(count["lines"]):
                n, pos = t.record(body, pos, [("n", "I")])
                rows.append(t.array(body, pos, n["n"], "f64"))
                pos += 8 * n["n"]
            z = np.array(rows)
        else:
            table = np.array([line.split()[:3] for line in body[start:].decode(codec, "replace").splitlines()
                              if line.strip()], dtype=float)
            cols, rows_ = int(table[:, 0].max()) + 1, int(table[:, 1].max()) + 1
            z = np.full((rows_, cols), np.nan)
            z[table[:, 1].astype(int), table[:, 0].astype(int)] = table[:, 2]
        (x0, x1), (y0, y1) = limits["x"], limits["y"]
        return [t.image(path, self.name, [t.channel(title or "Data", z * q_z, z_unit)], (x1 - x0) * q_xy,
                        (y1 - y0) * q_xy, xy_unit or "px", x0 * q_xy, y0 * q_xy, metadata=meta, name=name)]

    def _curves(self, path: Path, body: bytes, codec: str, name: str) -> list:
        text = body.decode(codec, "replace")
        q_x, x_unit, q_y, y_unit = 1.0, "", 1.0, ""
        for line in text.splitlines():
            if line.startswith("XCUnit"):
                q_x, x_unit, _ = _scale(line)
            elif line.startswith("YCUnit"):
                q_y, y_unit, _ = _scale(line)
        out = []
        for match in re.finditer(r"\[BeginOfItem\]\n(.*?)\[EndOfItem\]", text.replace("\r", ""), re.S):
            lines = match.group(1).splitlines()
            label = next((l.partition(" ")[2] for l in lines if l.startswith("Name")), "") or \
                next((l.partition(" ")[2] for l in text.splitlines() if l.startswith("Name")), "Spectrum")
            points = np.array([l.split()[:2] for l in lines if l[:1] not in ("",) and not l[:1].isalpha()],
                              dtype=float)
            if points.size:
                axis = Axis(name="X", unit=x_unit, values=points[:, 0] * q_x)
                out.append(t.curves(path, self.name, axis, [t.channel(label, points[:, 1] * q_y, y_unit)],
                                    name=f"{name} ({label})"))
        return out

    def _spectral_map(self, path: Path, body: bytes, codec: str, name: str) -> list:
        lines, start = self._header(body, codec)
        meta = {}
        for line in lines:
            if line.startswith("Attributes"):
                meta.update(_attributes(line))
        layout = [("direction", "i"), ("corner", "i"), ("cols", "I"), ("rows", "I"), ("x_min", "d"), ("x_max", "d"),
                  ("y_min", "d"), ("y_max", "d"), ("filter_min", "d"), ("filter_max", "d"), ("window_min", "d"),
                  ("window_max", "d"), ("laser_nm", "d"), ("centre_nm", "d"), ("dispersion", "d"),
                  ("pixel_mm", "d"), ("pixels", "d"), ("central_pixel", "d")]
        head, pos = t.record(body, start, layout)
        cols, rows = head["cols"], head["rows"]
        length = int(head["window_max"] - head["window_min"])
        if cols <= 0 or rows <= 0 or length <= 0:
            raise ReaderError("Invalid spectral map size")
        # (corner 0 bottom-left, 1 bottom-right, 2 top-left, 3 top-right; direction 1: along the lines)
        xs = list(range(cols)) if head["corner"] in (0, 2) else list(range(cols - 1, -1, -1))
        ys = list(range(rows)) if head["corner"] in (2, 3) else list(range(rows - 1, -1, -1))
        visits = [(y, x) for y in ys for x in xs] if head["direction"] == 1 else [(y, x) for x in xs for y in ys]
        cube = np.full((rows, cols, length), np.nan)
        for y, x in visits:
            if pos + 4 > len(body):
                break
            n, pos = t.record(body, pos, [("n", "I")])
            if pos + 8 * n["n"] > len(body):
                break
            cube[y, x, :min(length, n["n"])] = t.array(body, pos, n["n"], "f64")[:length]
            pos += 8 * n["n"]
        sweep = Axis(name="Pixel", unit="", values=head["window_min"] + np.arange(length, dtype=float))
        return [t.grid(path, self.name, [t.channel(meta.get("Name") or "Spectra", cube, "")], sweep,
                       head["x_max"] - head["x_min"], head["y_max"] - head["y_min"], "m", head["x_min"],
                       head["y_min"], dict(meta, **head), name=name)]


# ---------------------------------------------------------------------------------------------- NAO archives
def _stream(raw: bytes, height_m: float) -> tuple[np.ndarray, float]:
    """An image stream: (the scanned lines, first row on top; the height they cover)."""
    head, pos = t.record(raw, 0, [("cols", "I"), ("rows", "I"), ("lines", "I")])
    cols, rows = head["cols"], head["rows"]
    if not head["lines"] or len(raw) < 12 + 4 * head["lines"] * (cols + 1):
        raise ReaderError("An image stream has no lines or is cut")
    image = np.full((rows, cols), np.nan)
    for _ in range(head["lines"]):
        line = struct.unpack_from("<I", raw, pos)[0]
        if line < rows:
            image[rows - 1 - line] = t.array(raw, pos + 4, cols, "f32")
        pos += 4 + 4 * cols
    scanned = np.flatnonzero(np.isfinite(image).any(axis=1))
    if not scanned.size:
        raise ReaderError("An image stream has no valid line")
    return image[scanned[0]:scanned[-1] + 1], height_m * (scanned[-1] + 1 - scanned[0]) / rows


def _xml(raw: bytes):
    try:
        return ElementTree.fromstring(raw.decode("utf-8-sig", "replace").replace("\r", ""))
    except ElementTree.ParseError as exc:
        raise ReaderError(f"XML error: {exc}") from exc


def _frame_size(fields: dict) -> tuple[float, float]:
    try:
        cols, rows = (int(v) for v in fields["Resolution"].split(","))
        width, height = (float(v) for v in fields["Size"].split(","))
    except (KeyError, ValueError) as exc:
        raise ReaderError("The image size (Resolution, Size) is missing") from exc
    if min(cols, rows) <= 0 or min(width, height) <= 0:
        raise ReaderError("Invalid image size")
    return width, height


@register_reader
class NaoReader(FileReader):
    name = "Archive of scans (NAO)"
    vendor = "Nano-Solution (NanoObserver)"
    patterns = ("*.nao",)
    data_kind = "mixed"
    experimental = True
    listed = False

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if not head.startswith(b"PK\x03\x04"):
            return 0
        kinds = (("NAO_v133.txt", "Data/Imaging.xml"), ("NAO_v133.txt", "Data/Spectro.xml"), ("Scan/Measure.xml",))
        return 100 if any(t.zip_holds(path, *kind) for kind in kinds) else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        with t.open_zip(path) as archive:
            names = set(archive.namelist())
            if {"NAO_v133.txt", "Data/Imaging.xml"} <= names:
                return self._imaging(path, archive, names)
            if {"NAO_v133.txt", "Data/Spectro.xml"} <= names:
                return self._spectra(path, archive.read("Data/Spectro.xml"))
            if "Scan/Measure.xml" in names:
                return self._measure(path, archive, names)
        raise ReaderError("Not an archive of this kind")

    def _measure(self, path: Path, archive, names: set) -> list:
        root = _xml(archive.read("Scan/Measure.xml"))
        units = {s.get("Id"): s.get("Unit") for s in root.iter("Stream") if s.get("Id")}
        parameters = root.find("Parameters")
        fields = {e.tag: e.text.strip() for e in (parameters.iter() if parameters is not None else [])
                  if e is not parameters and e.text and e.text.strip()}
        width, height = _frame_size(fields)
        frames = []
        for member in sorted(n for n in names if n.startswith("Scan/Data/") and n.endswith(".dat")):
            stem = member[len("Scan/Data/"):-len(".dat")]
            stream, _, side = stem.rpartition("_")
            if stream in units and side in ("Left", "Right"):
                image, covered = _stream(archive.read(member), height)
                frames.append(t.Frame(channel=t.channel(f"{stream} {side}", image, units[stream] or "",
                                                        "forward" if side == "Left" else "backward"),
                                      width=width, height=covered))
        if not frames:
            raise ReaderError("No image stream in the archive")
        return t.images(path, self.name, frames, fields)

    def _imaging(self, path: Path, archive, names: set) -> list:
        root = _xml(archive.read("Data/Imaging.xml"))
        parameters = root.find("ImagingParameters")
        fields = t.key_values(parameters.text or "", "=") if parameters is not None else {}
        width, height = _frame_size(fields)
        view_units = {v.get("Name"): v.get("Unit") for v in root.iter("ChannelView") if v.get("Name")}
        frames = []
        for entry in root.iter("ChannelData"):
            for side in (s for s in entry if s.tag in ("Left", "Right") and s.get("NaoSubFile")):
                member = side.get("NaoSubFile").replace("\\", "/")
                if member not in names:
                    raise ReaderError(f"The archive lacks its stream {member}")
                image, covered = _stream(archive.read(member), height)
                unit = entry.get("Unit") or view_units.get(entry.get("Name")) or ""
                frames.append(t.Frame(channel=t.channel(f"{entry.get('Name', 'Data')} {side.tag}", image, unit,
                                                        "forward" if side.tag == "Left" else "backward"),
                                      width=width, height=covered))
        out = t.images(path, self.name, frames, fields) if frames else []
        shape = frames[0]["channel"].data.shape if frames else None
        for locus in root.iter("Locus"):
            member = (locus.get("NaoSubFile") or "").replace("\\", "/")
            if member not in names:
                continue  # (planned, not measured)
            try:
                spectra = self._spectra(path, archive.read(member))
            except ReaderError:
                continue
            if shape:
                rows, cols = shape
                where = ((float(locus.get("X", 0)) + 0.5) * width / cols,
                         (rows - 0.5 - float(locus.get("Y", 0))) * height / rows)
                for spectrum in spectra:
                    spectrum.position = where
            out.extend(spectra)
        if not out:
            raise ReaderError("No data in the archive")
        return out

    def _spectra(self, path: Path, raw: bytes) -> list:
        root = _xml(raw)
        parameters = root.find("SpectroParameters")
        fields = t.key_values(parameters.text or "", "=") if parameters is not None else {}
        try:
            start, stop = float(fields["SweepFromValue"]), float(fields["SweepToValue"])
        except (KeyError, ValueError) as exc:
            raise ReaderError("The sweep of the spectrum is missing") from exc
        sweep_unit = fields.get("SweepSignalUnitName") or fields.get("SweepSignalUnitSymbol") or ""
        out = []
        for entry in root.iter("ChannelData"):
            for passage in entry.iter("PassData"):
                values = t.numbers_in(passage.text or "")[:int(passage.get("SizeUsed", 0) or 0)]
                if not values.size:
                    continue
                low, high = sorted((start, stop))
                x = low + np.arange(values.size) * (high - low) / values.size
                y = values if stop >= start else values[::-1]
                axis = Axis(name=fields.get("SweepSignal", "Sweep"), unit=sweep_unit, values=x)
                label = f"{entry.get('Name', '')} {passage.get('Name', '')}".strip()
                out.append(t.curves(path, self.name, axis, [t.channel(entry.get("Name") or "Signal", y,
                                                                      entry.get("Unit") or "")],
                                    fields, name=f"{path.name} ({label})"))
        if not out:
            raise ReaderError("No spectrum data")
        return out
