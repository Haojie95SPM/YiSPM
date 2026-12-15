# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Force maps (``.ardf``): the force curves of every point of a map and the images made of them.

Layout, from open-source readers and checked on a real force map (docs/FILE_FORMATS.md).  Little-endian; every block
starts with 16 bytes: a CRC-32, the block's size in bytes (these 16 included), its type (4 letters) and a number.

* ``ARDF`` (16 bytes), then ``FTOC``, the file's table of contents: the table's size (uint64), the number and size of
  its entries (uint32), then the entries — each a 16-byte head of the type it points to (``IMAG``, ``VOLM``,
  ``NEXT``, ``NSET``, ``THMB``; ``0000``: the end) and the place of that block (uint64).  At 16 + the table's size,
  ``TTOC``, the notes' table (32-byte entries ``TOFF``: an index and the place of a ``TEXT`` block: 4 bytes, the
  length (uint32), the note — ``Key: value`` lines ended by CR, as in the binary waves: FastScanSize, SlowScanSize,
  XOffset, YOffset, ScanAngle, SpringConstant, InvOLS, FMapScanPoints, FMapScanLines…).
* ``IMAG``, an image (e.g. MapHeight, MapAdhesion): its table, its ``TTOC`` (its notes), ``IDEF`` (points, lines,
  96 bytes, the title in 32 characters), ``IBOX`` — a table whose entries are the image's lines (``IDAT``: float32
  values; ``0000`` for the last ones) —, ``GAMI``.
* ``VOLM``, the curves: its table, its ``TTOC``, ``VDEF`` (points, lines, 144 bytes, the names of the parts of a
  curve, e.g. ``Ext;Ret;Away;``), one ``VCHN`` per channel (its name in 32 characters: Raw, Defl, ZSnsr, Cur, Bias,
  Amp, Phase…), ``XDEF`` (4 bytes, a length, the names of the values stored with each curve: ``XLVDT;YLVDT;Seconds;
  TriggerTime;…``), ``VTOC`` (40-byte entries ``VOFF``: the number of points, the line, 8 bytes, the place of the
  line's first curve; 0: a line never measured), ``MLOV``.
* Each curve: ``VSET`` (its number, line, point, 4 bytes, the places of the previous and next curves), ``VNAM``
  (number, line, point, a length and the name ``Line0000Point0000``), one ``VDAT`` per channel (number, line, point,
  the count of values, the channel's number, the starts of the parts — three uint32 —, 8 bytes, the float32 values),
  ``XDAT`` (number, line, point, a count, then that many float64: the values named by XDEF).

Checked on the real map (4 × 4 points): image line k is the curves' line k (the height map is −ZSnsr at each curve's
turning point: correlation 1.000 as read, below 0.83 flipped or transposed); the stored X and Y of the curves grow with
the point and with the line — **line 0 is the bottom one** (rows turned here) — and span the scan size from the first
point to the last; the parts' starts (0, 1117, 2125) fall on the turning point of the Z sensor; every curve says its
own line and point (the map was measured in snake order).
"""

from __future__ import annotations

import math
import mmap
import struct
from pathlib import Path

import numpy as np

from ...core.data import Axis, Channel, GridData, ImageData
from ...core.units import parse_unit
from .._common import check_size, common_axis
from ..registry import FileReader, ReaderError, register_reader
from .ibw import _float, _info, channel_name, channel_unit, parse_note

MAGIC = b"ARDF"
END = "\0\0\0\0"
DIRECTIONS = {"ext": "forward", "extend": "forward", "approach": "forward", "app": "forward",
              "ret": "backward", "retract": "backward"}
MAP_UNITS = (("Adhesion", "N"), ("Force", "N"), ("Young", "Pa"), ("Modulus", "Pa"), ("Voltage", "V"),
             ("Potential", "V"), ("Dissipation", "J"), ("Time", "s"), ("Indentation", "m"), ("Height", "m"),
             ("ZSensor", "m"), ("Deflection", "m"))
EXTRA_UNITS = (("LVDT", "m"), ("Seconds", "s"), ("Time", "s"), ("Temperature", "°C"), ("Humidity", "%"))
# the curves' channels by their short names (else as the binary waves' channels: Defl, ZSnsr, Raw, Amp, Phase… m / deg)
CURVE_UNITS = {"Cur": "A", "Bias": "V", "Drive": "V", "Lat": "V", "Freq": "Hz", "Phase": "deg", "Amp": "m"}
EXTRA_NAMES = {"XLVDT": "X sensor", "YLVDT": "Y sensor", "TriggerTime": "Trigger time", "Seconds": "Time"}
MAX_RESAMPLING = 4  # the common Z axis has at most this many times the points of a curve's part


class _Blocks:
    """Reading the blocks of the file (a memory map: force maps can be several GB)."""

    def __init__(self, data):
        self.data, self.size = data, len(data)

    def head(self, pos: int) -> tuple[int, str]:
        """(size, type) of the block at ``pos``."""
        if pos < 0 or pos + 16 > self.size:
            raise ReaderError("A block lies outside the file (damaged or cut short)")
        size, kind = struct.unpack_from("<I4s", self.data, pos + 4)
        return size, kind.decode("latin-1")

    def expect(self, pos: int, kind: str) -> int:
        size, found = self.head(pos)
        if found != kind:
            raise ReaderError(f"Found a {found!r} block where a {kind!r} one belongs (damaged file?)")
        if size < 16 or pos + size > self.size:
            raise ReaderError(f"The {kind} block runs past the end of the file")
        return size

    def table(self, pos: int, kind: str) -> tuple[int, list[tuple[str, int]], int]:
        """(the table's size, its entries (type, where their content starts), where the table ends)."""
        self.expect(pos, kind)
        table_size, count, entry = struct.unpack_from("<QII", self.data, pos + 16)
        if entry < 16 or count > 10 ** 7:
            raise ReaderError(f"Damaged {kind} table")
        entries, p = [], pos + 32
        for _ in range(count):
            if p + entry > self.size:
                raise ReaderError(f"The {kind} table runs past the end of the file")
            entries.append((self.head(p)[1], p + 16))
            p += entry
            if entries[-1][0] == END and kind not in ("IBOX", "VTOC"):
                break
        return table_size, entries, p

    def text(self, pos: int) -> str:
        self.expect(pos, "TEXT")
        length = struct.unpack_from("<I", self.data, pos + 20)[0]
        if pos + 24 + length > self.size:
            raise ReaderError("A note runs past the end of the file")
        return bytes(self.data[pos + 24:pos + 24 + length]).decode("latin-1")

    def name(self, pos: int, length: int = 32) -> str:
        return bytes(self.data[pos:pos + length]).split(b"\0")[0].decode("latin-1").strip()

    def floats(self, pos: int, count: int, dtype: str = "<f4") -> np.ndarray:
        if count < 0 or pos + count * np.dtype(dtype).itemsize > self.size:
            raise ReaderError("Values run past the end of the file")
        return np.frombuffer(self.data, dtype, count=count, offset=pos).astype(float)


def _notes(blocks: _Blocks, ttoc_pos: int) -> list[dict[str, str]]:
    _, entries, _ = blocks.table(ttoc_pos, "TTOC")
    notes = []
    for kind, content in entries:
        if kind == "TOFF":
            notes.append(parse_note(blocks.text(struct.unpack_from("<QQ", blocks.data, content)[1])))
    return notes


def _map_unit(title: str, note: dict) -> tuple[float, str]:
    name = title[3:] if title.startswith("Map") and len(title) > 3 else title
    unit = next((u for prefix, u in MAP_UNITS if name.startswith(prefix)), None)
    if unit is not None:
        return parse_unit(unit)
    return channel_unit(name, note, "")


def _extra_unit(name: str) -> str:
    return next((u for word, u in EXTRA_UNITS if word in name), "")


@register_reader
class AsylumArdfReader(FileReader):
    name = "Force map"
    vendor = "Asylum Research"
    patterns = ("*.ardf",)
    data_kind = "grid"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 100 if head[8:12] == MAGIC else (10 if cls.matches_name(path) else 0)

    def read(self, path: Path) -> list:
        path = Path(path)
        with open(path, "rb") as f:
            try:
                data = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
            except ValueError as exc:  # (an empty file)
                raise ReaderError("Empty file") from exc
            try:
                return self._read(path, _Blocks(data))
            finally:
                try:
                    data.close()
                except BufferError:  # (a view still alive: released with it)
                    pass

    def _read(self, path: Path, blocks: _Blocks) -> list:
        blocks.expect(0, "ARDF")
        ftoc_size, entries, _ = blocks.table(16, "FTOC")
        pointers: dict[str, list[int]] = {}
        for kind, content in entries:
            if kind != END:
                pointers.setdefault(kind, []).append(struct.unpack_from("<Q", blocks.data, content)[0])
        notes = _notes(blocks, 16 + ftoc_size)
        note: dict[str, str] = {}
        for found in notes:
            note.update(found)
        images = [self._image(blocks, pos, note) for pos in pointers.get("IMAG", [])]
        volumes = [self._volume(blocks, pos) for pos in pointers.get("VOLM", [])]
        if not images and not volumes:
            raise ReaderError("The file holds neither images nor force curves")
        info = _info(note)
        datasets: list = []
        image = None
        if images:
            image = self._images(path, images, note, info)
            datasets.append(image)
        for k, volume in enumerate(volumes):
            datasets.append(self._grid(path, volume, note, info, image, k, len(volumes)))
        return datasets

    # ----------------------------------------------------------------- images
    @staticmethod
    def _image(blocks: _Blocks, pos: int, note: dict) -> tuple[str, np.ndarray, dict]:
        """(title, values [line 0 = the bottom one], its note)."""
        size, _, _ = blocks.table(pos, "IMAG")
        ttoc = pos + size
        ttoc_size, _, _ = blocks.table(ttoc, "TTOC")
        image_notes = _notes(blocks, ttoc)
        idef = ttoc + ttoc_size
        idef_size = blocks.expect(idef, "IDEF")
        points, lines = struct.unpack_from("<II", blocks.data, idef + 16)
        title = blocks.name(idef + 16 + 8 + 96)
        _, rows, end = blocks.table(idef + idef_size, "IBOX")
        values = []
        for kind, content in rows:
            if kind in ("IDAT", END):
                values.append(blocks.floats(content, points))
        blocks.expect(end, "GAMI")
        if len(values) < lines:
            values += [np.full(points, np.nan)] * (lines - len(values))
        own = {}
        for found in image_notes:
            own.update(found)
        return title or "Image", np.array(values[:lines]), own

    def _images(self, path: Path, images: list, note: dict, info: dict) -> ImageData:
        channels = []
        shapes = {values.shape for _, values, _ in images}
        if len(shapes) > 1:
            images = [i for i in images if i[1].shape == images[0][1].shape]
        lines, points = images[0][1].shape
        for title, values, own in images:
            name, direction = channel_name(title)
            factor, unit = _map_unit(name, {**note, **own})
            channels.append(Channel(name=name, unit=unit or "a.u.", data=np.ascontiguousarray(values[::-1] * factor),
                                    direction=direction, meta={"Title": title}))
        width, height = self._frame_size(note, points, lines)
        return ImageData(name=path.name, source_path=path, source_format=self.name, channels=channels,
                         metadata={"Note": note, "Images": {t: o for t, _, o in images if o}}, info=dict(info),
                         x_size=width, y_size=height, x_offset=_float(note, "XOffset", 0.0),
                         y_offset=_float(note, "YOffset", 0.0), angle=_float(note, "ScanAngle", 0.0))

    @staticmethod
    def _frame_size(note: dict, points: int, lines: int) -> tuple[float, float]:
        """The frame whose pixels are centred on the curves: the scan size spans the first point to the last."""
        width, height = _float(note, "FastScanSize"), _float(note, "SlowScanSize", _float(note, "FastScanSize"))
        if not (math.isfinite(width) and width > 0):
            return float(points), float(lines)
        height = height if math.isfinite(height) and height > 0 else width
        return (width * points / (points - 1) if points > 1 else width,
                height * lines / (lines - 1) if lines > 1 else height)

    # ----------------------------------------------------------------- the curves
    @staticmethod
    def _volume(blocks: _Blocks, pos: int) -> dict:
        size, _, _ = blocks.table(pos, "VOLM")
        ttoc = pos + size
        ttoc_size, _, _ = blocks.table(ttoc, "TTOC")
        vdef = ttoc + ttoc_size
        vdef_size = blocks.expect(vdef, "VDEF")
        points, lines = struct.unpack_from("<II", blocks.data, vdef + 16)
        parts = [p.strip() for p in blocks.name(vdef + 16 + 8 + 144).split(";") if p.strip()]
        q, channels, extras = vdef + vdef_size, [], []
        while True:
            size, kind = blocks.head(q)
            if kind == "VCHN":
                channels.append(blocks.name(q + 16))
            elif kind == "XDEF":
                length = struct.unpack_from("<I", blocks.data, q + 20)[0]
                extras = [e.strip() for e in blocks.name(q + 24, length).split(";") if e.strip()]
            else:
                raise ReaderError(f"Found a {kind!r} block among the channels of the curves")
            if size < 16:
                raise ReaderError("Damaged block among the channels of the curves")
            q += size
            if kind == "XDEF":
                break
        _, offsets, end = blocks.table(q, "VTOC")
        blocks.expect(end, "MLOV")
        starts = [struct.unpack_from("<IIQQ", blocks.data, content)[3] for kind, content in offsets
                  if kind in ("VOFF", END)]
        check_size(points * lines)
        return {"points": points, "lines": lines, "parts": parts, "channels": channels, "extras": extras,
                "starts": starts, "blocks": blocks}

    @staticmethod
    def _curves(volume: dict):
        """Every curve: (line, point, {channel: values}, part starts, {extra: value})."""
        blocks: _Blocks = volume["blocks"]
        for start in volume["starts"]:
            if not start:
                continue  # (a line never measured)
            q = start
            for _ in range(volume["points"]):
                size, kind = blocks.head(q)
                if kind != "VSET":
                    break
                _, line, point = struct.unpack_from("<III", blocks.data, q + 16)
                q += size
                q += blocks.expect(q, "VNAM")
                values, parts = {}, None
                for channel in volume["channels"]:
                    size = blocks.expect(q, "VDAT")
                    count = struct.unpack_from("<I", blocks.data, q + 28)[0]
                    starts = struct.unpack_from("<III", blocks.data, q + 36)
                    values[channel] = blocks.floats(q + 56, count)
                    parts = parts or starts
                    q += size
                extra = {}
                size, kind = blocks.head(q)
                if kind == "XDAT":
                    count = struct.unpack_from("<I", blocks.data, q + 28)[0]
                    numbers = blocks.floats(q + 32, min(count, (size - 32) // 8), "<f8")
                    extra = dict(zip(volume["extras"], numbers))
                    q += size
                yield line, point, values, parts, extra

    def _grid(self, path: Path, volume: dict, note: dict, info: dict, image: ImageData | None, k: int,
              count: int) -> GridData:
        points, lines, names = volume["points"], volume["lines"], volume["channels"]
        z_name = "ZSnsr" if "ZSnsr" in names else ("Raw" if "Raw" in names else None)
        if z_name is None:
            raise ReaderError(f"The curves have no Z sensor channel (channels: {', '.join(names)})")
        parts = [DIRECTIONS.get(p.lower(), "") for p in volume["parts"]] or ["forward", "backward"]
        spring = _float(note, "SpringConstant")
        units = {n: parse_unit(CURVE_UNITS[n]) if n in CURVE_UNITS else channel_unit(n, note, "") for n in names}
        stored: list = []
        heights = []
        for line, point, values, starts, extra in self._curves(volume):
            if not (0 <= line < lines and 0 <= point < points):
                continue
            n = len(values[z_name])
            edges = [min(int(s), n) for s in starts[:len(parts)]] + [n]  # (each part from its start to the next)
            segments = {}
            for i, direction in enumerate(parts[:len(edges) - 1]):
                if direction and direction not in segments and edges[i + 1] - edges[i] > 1:
                    segments[direction] = (edges[i], edges[i + 1])
            stored.append((line, point, values, segments, extra))
            for a, b in segments.values():
                heights.append(values[z_name][a:b] * units[z_name][0])
        if not stored or not heights:
            raise ReaderError("No force curve could be read")
        sweep = common_axis(heights, MAX_RESAMPLING)
        signals = [n for n in names if n != z_name]
        with_force = "Defl" in signals and units["Defl"][1] == "m" and math.isfinite(spring) and spring > 0
        labels = [(n, d) for n in signals + (["Force"] if with_force else []) for d in ("forward", "backward")]
        check_size(lines * points * sweep.size * len(labels))
        cubes = {label: np.full((lines, points, sweep.size), np.nan) for label in labels}
        extras: dict[str, np.ndarray] = {}
        for line, point, values, segments, extra in stored:
            row = lines - 1 - line  # (line 0 is the bottom one)
            for direction, (a, b) in segments.items():
                z = values[z_name][a:b] * units[z_name][0]
                order = np.argsort(z)
                for name in signals + (["Force"] if with_force else []):
                    source = values["Defl"] * units["Defl"][0] * spring if name == "Force" else \
                        values[name] * units[name][0]
                    cubes[(name, direction)][row, point] = np.interp(sweep, z[order], source[a:b][order],
                                                                     left=np.nan, right=np.nan)
            for key, value in extra.items():
                extras.setdefault(key, np.full((lines, points), np.nan))[row, point] = value
        channels = [Channel(name=n, unit=(units[n][1] if n != "Force" else "N") or "a.u.", data=cubes[(n, d)],
                            direction=d, meta={"Channel": n, **({"Conversion": f"Defl × SpringConstant {spring:g} N/m"}
                                                               if n == "Force" else {})})
                    for n, d in labels if np.isfinite(cubes[(n, d)]).any()]
        parameters = []
        for key, values in extras.items():
            if not np.isfinite(values).any():
                continue
            if key == "Seconds":
                values = values - np.nanmin(values)  # (the time of each curve from the first one)
            parameters.append(Channel(name=EXTRA_NAMES.get(key, key), unit=_extra_unit(key), data=values,
                                      meta={"Stored as": key}))
        width, height = self._frame_size(note, points, lines)
        x0, y0, angle = _float(note, "XOffset", 0.0), _float(note, "YOffset", 0.0), _float(note, "ScanAngle", 0.0)
        a = math.radians(angle)
        positions = np.zeros((lines, points, 2))
        for row in range(lines):
            for col in range(points):
                u = (col + 0.5) / points * width - width / 2
                v = height / 2 - (row + 0.5) / lines * height
                positions[row, col] = (x0 + u * math.cos(a) - v * math.sin(a), y0 + u * math.sin(a) + v * math.cos(a))
        grid_info = dict(info)
        grid_info["Map"] = (f"{points} × {lines} points, {len(stored)} curves; parts {', '.join(volume['parts'])} "
                            f"(shown: the approach and the retract)")
        grid_info["Channels"] = ", ".join(names)
        grid_info["Note"] = ("each curve has its own range of Z sensor: the curves are placed on a common axis (linear "
                             "interpolation; empty outside their own range)")
        topography = image if image is not None and image.channels[0].data.shape == (lines, points) else None
        return GridData(name=path.name if count == 1 else f"{path.name} ({k + 1})", source_path=path,
                        source_format=self.name, channels=channels, metadata={"Note": note,
                                                                               "Curves": {"Parts": volume["parts"],
                                                                                          "Channels": names,
                                                                                          "Stored with each curve": volume["extras"]}},
                        info=grid_info, sweep=Axis(name="Z sensor", unit=units[z_name][1] or "m", values=sweep),
                        x_size=width, y_size=height, x_offset=x0, y_offset=y0, angle=angle, positions=positions,
                        parameters=parameters, topography=topography)
