# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""AFM files: images (``.jpk``, ``.jpk-qi-image``) and force curves (``.jpk-force``,
``.jpk-force-map``, ``.jpk-qi-data``, ``.jpk-qi-series``).

**Images** are TIFF files: the first image file directory (IFD) a small preview with the scan's tags (0x8000 file
format version, 0x8003 start date, 0x8004 name, 0x8040 / 0x8041 the frame's origin x0, y0, 0x8042 / 0x8043 its
lengths u, v, 0x8044 its angle θ (rad), 0x8045 reflect...), then one IFD per channel: 32-bit integers (or floats),
with the channel's name (0x8050, its "fancy" name 0x8052), retrace (0x8051) and its calibration slots — their count
(0x8080), the default one (0x8081), and from 0x8090 + n × 0x30 each slot's name, then (+0x10) its calibration, unit
(+0x12), scaling type (+0x13: LinearScaling), multiplier (+0x14) and offset (+0x15): physical value = raw ×
multiplier + offset, from the raw integers.  The first stored row is the bottom line (rows flipped here) unless the
frame is *reflected*; retrace lines are stored left to right.  The frame's centre: x0, y0 + half of u, v (turned by
θ).

**Force curves** are zip archives of Java properties files and big-endian binary channels: ``segments/<n>/``
(one curve) or ``index/<k>/segments/<n>/`` (maps: one curve per index, its place in ``index/<k>/header.properties``;
the grid in ``…position-pattern.grid.*``).  Each segment (style extend, retract, pause) lists its channels; each
channel's data (short / integer / float / double), its encoder (raw → base slot, e.g. volts: × multiplier + offset)
and its conversion set (e.g. volts → distance → force: each × multiplier + offset of the slot it builds on), in the
segment's header or, for maps, in ``shared-data/header.properties`` (``lcd-info.<k>``).  The default conversion is
used (deflection: force in N); one kept in an external calibration file falls back to the next defined one (e.g. a
height's "nominal" in m), or to the base slot.  Curves against the measured height (strain gauge / capacitive
sensor / measured height, else the piezo height); extend = forward, retract = backward.  A map's curves are put on
a common height axis (linear interpolation, empty outside each curve's own range).
"""

from __future__ import annotations

import math
import re
import struct
import zipfile
from pathlib import Path

import numpy as np

from ...core.data import Axis, Channel, GridData, ImageData, SpectrumData
from ...core.units import parse_unit
from ..registry import FileReader, ReaderError, register_reader

TIFF_TYPES = {1: ("B", 1), 2: ("s", 1), 3: ("H", 2), 4: ("I", 4), 5: ("II", 8), 6: ("b", 1), 7: ("B", 1),
              8: ("h", 2), 9: ("i", 4), 10: ("ii", 8), 11: ("f", 4), 12: ("d", 8), 16: ("Q", 8)}
TAG_VERSION, TAG_START, TAG_NAME, TAG_COMMENT = 0x8000, 0x8003, 0x8004, 0x8005
TAG_X0, TAG_Y0, TAG_U, TAG_V, TAG_THETA, TAG_REFLECT = 0x8040, 0x8041, 0x8042, 0x8043, 0x8044, 0x8045
TAG_CHANNEL, TAG_RETRACE, TAG_FANCY, TAG_SLOTS, TAG_DEFAULT_SLOT = 0x8050, 0x8051, 0x8052, 0x8080, 0x8081
TAG_FEEDBACK_MODE, TAG_SETPOINT, TAG_SPRING = 0x8030, 0x8033, 0x8011
DATA_TYPES = {"short": ">i2", "short-data": ">i2", "integer": ">i4", "integer-data": ">i4", "long": ">i8",
              "float": ">f4", "float-data": ">f4", "double": ">f8", "double-data": ">f8"}
ENCODER_TYPES = {"signedshort": ">i2", "unsignedshort": ">u2", "signedinteger": ">i4", "unsignedinteger": ">u4",
                 "signedlong": ">i8"}
HEIGHT_CHANNELS = ("strainGaugeHeight", "capacitiveSensorHeight", "measuredHeight", "smoothedMeasuredHeight",
                   "height")
MAX_RESAMPLING = 4  # a map's common height axis has at most this many times the points of a curve
#: the names of the force curves' channels as shown
CHANNEL_NAMES = {"vDeflection": "Vertical deflection", "hDeflection": "Lateral deflection", "height": "Height (piezo)",
                 "measuredHeight": "Height (measured)", "smoothedMeasuredHeight": "Height (measured, smoothed)",
                 "capacitiveSensorHeight": "Height (capacitive sensor)", "strainGaugeHeight": "Height (strain gauge)",
                 "error": "Error", "head-height": "Head height"}


# ===================================================================== TIFF images
def tiff_directories(raw: bytes) -> tuple[list[dict[int, object]], str]:
    """Every IFD of a TIFF file as {tag: value} (numbers: a value or a tuple; text: str), and the byte order."""
    if raw[:4] not in (b"II*\x00", b"MM\x00*"):
        raise ReaderError("Not a TIFF file")
    if len(raw) < 8:
        raise ReaderError("TIFF file cut short (damaged or incomplete file?)")
    order = "<" if raw[:2] == b"II" else ">"
    (offset,) = struct.unpack_from(order + "I", raw, 4)
    directories, seen = [], set()
    while offset and offset + 2 <= len(raw) and offset not in seen and len(directories) < 1000:
        seen.add(offset)
        (count,) = struct.unpack_from(order + "H", raw, offset)
        tags: dict[int, object] = {}
        for k in range(count):
            entry = offset + 2 + 12 * k
            if entry + 12 > len(raw):  # (a file cut short: the entries it still holds)
                break
            tag, kind, n = struct.unpack_from(order + "HHI", raw, entry)
            code, size = TIFF_TYPES.get(kind, ("B", 1))
            total = size * n
            where = entry + 8 if total <= 4 else struct.unpack_from(order + "I", raw, entry + 8)[0]
            if where + total > len(raw):
                continue
            if kind == 2:
                tags[tag] = raw[where:where + total].split(b"\0")[0].decode("utf-8", "replace")
            else:
                values = struct.unpack_from(order + code[0] * (n * len(code)), raw, where)
                tags[tag] = values[0] if len(values) == 1 else values
        directories.append(tags)
        following = offset + 2 + 12 * count  # (where the next directory's place is written)
        if following + 4 > len(raw):
            break
        (offset,) = struct.unpack_from(order + "I", raw, following)
    return directories, order


def _whole_numbers(value, tag: int) -> tuple[int, ...]:
    """The numbers of a TIFF tag (one or several) as whole numbers (ReaderError: text or other data, a damaged
    file)."""
    values = value if isinstance(value, tuple) else (value,)
    if not values or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in values):
        raise ReaderError(f"TIFF tag {tag} does not hold numbers (damaged file?)")
    return tuple(int(v) for v in values)


def _strip_data(raw: bytes, tags: dict, order: str) -> np.ndarray:
    """The pixels of an uncompressed TIFF image (rows as stored)."""
    width, height = _whole_numbers(tags.get(256, 0), 256)[0], _whole_numbers(tags.get(257, 0), 257)[0]
    bits = tags.get(258, 32)
    bits = bits[0] if isinstance(bits, tuple) else bits
    fmt = tags.get(339, 1)
    fmt = fmt[0] if isinstance(fmt, tuple) else fmt
    if tags.get(259, 1) != 1:
        raise ReaderError("Compressed images are not supported")
    kind = {(3, 32): "f4", (3, 64): "f8", (2, 32): "i4", (2, 16): "i2", (1, 32): "u4", (1, 16): "u2",
            (1, 8): "u1"}.get((fmt, bits))
    if kind is None:
        raise ReaderError(f"Image data of {bits} bits (format {fmt}) are not supported")
    offsets, counts = _whole_numbers(tags.get(273), 273), _whole_numbers(tags.get(279), 279)
    data = b"".join(raw[o:o + c] for o, c in zip(offsets, counts))
    dtype = np.dtype(order + kind)
    if len(data) < width * height * dtype.itemsize:
        raise ReaderError("Image shorter than its size (damaged file?)")
    return np.frombuffer(data, dtype, count=width * height).astype(float).reshape(height, width)


def _slot(tags: dict, name: str) -> tuple[float, float, str] | None:
    """(multiplier, offset, unit) of calibration slot ``name`` of a channel's IFD (None: not found or not linear)."""
    for n in range(int(tags.get(TAG_SLOTS, 0) or 0)):
        base = 0x8090 + n * 0x30
        if tags.get(base) != name:
            continue
        if tags.get(base + 0x13) != "LinearScaling":
            return (1.0, 0.0, "") if tags.get(base + 0x13) == "NullScaling" else None
        return float(tags.get(base + 0x14, 1.0)), float(tags.get(base + 0x15, 0.0)), str(tags.get(base + 0x12, ""))
    return None


@register_reader
class JPKImageReader(FileReader):
    name = "AFM image"
    vendor = "JPK"
    patterns = ("*.jpk", "*.jpk-qi-image")
    data_kind = "image"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if head[:4] not in (b"II*\x00", b"MM\x00*"):
            return 0
        order = "<" if head[:2] == b"II" else ">"
        (offset,) = struct.unpack_from(order + "I", head, 4)
        if offset + 2 > len(head):
            return 40 if cls.matches_name(path) else 0
        (count,) = struct.unpack_from(order + "H", head, offset)
        for k in range(min(count, (len(head) - offset - 2) // 12)):
            (tag,) = struct.unpack_from(order + "H", head, offset + 2 + 12 * k)
            if tag == TAG_VERSION:
                return 100
        return 40 if cls.matches_name(path) else 0

    def read(self, path: Path) -> list[ImageData]:
        path = Path(path)
        raw = path.read_bytes()
        directories, order = tiff_directories(raw)
        if not directories or TAG_VERSION not in directories[0]:
            raise ReaderError("Not an AFM image of this kind (its TIFF tags are missing)")
        main = directories[0]
        reflect = bool(main.get(TAG_REFLECT, 0))
        channels, notes = [], []
        for tags in directories[1:]:
            if TAG_CHANNEL not in tags:
                continue
            values = _strip_data(raw, tags, order)
            default = str(tags.get(TAG_DEFAULT_SLOT, "raw"))
            scaling = _slot(tags, default)
            if scaling is None:
                notes.append(f"{tags.get(TAG_FANCY, tags[TAG_CHANNEL])}: slot {default!r} not understood, raw values")
                scaling = (1.0, 0.0, "")
            multiplier, offset, unit_text = scaling
            factor, unit = parse_unit(unit_text)
            data = (values * multiplier + offset) * factor
            if not reflect:
                data = data[::-1]  # (the first stored row is the bottom line)
            channels.append(Channel(name=str(tags.get(TAG_FANCY) or tags[TAG_CHANNEL]), unit=unit or "a.u.",
                                    data=np.ascontiguousarray(data),
                                    direction="backward" if tags.get(TAG_RETRACE) else "forward",
                                    meta={"Channel": tags[TAG_CHANNEL], "Slot": default}))
        if not channels:
            raise ReaderError("No channel in this image")
        u, v = float(main.get(TAG_U, 0.0) or 0.0), float(main.get(TAG_V, 0.0) or 0.0)
        x0, y0 = float(main.get(TAG_X0, 0.0) or 0.0), float(main.get(TAG_Y0, 0.0) or 0.0)
        theta = float(main.get(TAG_THETA, 0.0) or 0.0)
        centre = (x0 + u / 2 * math.cos(theta) - v / 2 * math.sin(theta),
                  y0 + u / 2 * math.sin(theta) + v / 2 * math.cos(theta))
        rows, cols = channels[0].data.shape
        info = {"Date": str(main.get(TAG_START, ""))}
        for label, tag in (("Name", TAG_NAME), ("Comment", TAG_COMMENT), ("Mode", TAG_FEEDBACK_MODE)):
            text = str(main.get(tag, "") or "")
            if text and text != "<empty>":
                info[label] = text
        set_point = main.get(TAG_SETPOINT)
        if isinstance(set_point, float):
            info["Set point"] = set_point
        if notes:
            info["Note"] = "; ".join(notes)
        metadata = {f"{tag:#06x}": value for tag, value in main.items() if tag >= 0x8000}
        return [ImageData(name=path.name, source_path=path, source_format=self.name, channels=channels,
                          metadata=metadata, info={k: v for k, v in info.items() if v != ""},
                          x_size=u or float(cols), y_size=v or float(rows), x_offset=centre[0],
                          y_offset=centre[1], angle=math.degrees(theta))]


# ===================================================================== force curves
def parse_properties(text: str) -> dict[str, str]:
    """A Java properties file: ``key=value`` lines (``#`` comments; ``\\:`` and the like unescaped)."""
    values = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line[0] in "#!":
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = re.sub(r"\\(.)", r"\1", value.strip())
    return values


def _number(props: dict, key: str, default: float = math.nan) -> float:
    try:
        return float(props.get(key, ""))
    except ValueError:
        return default


class _Archive:
    """A force-curve zip: its properties files, read once."""

    def __init__(self, path: Path):
        try:
            self.zip = zipfile.ZipFile(path)
        except zipfile.BadZipFile as exc:
            raise ReaderError("Not a force-curve file (not a zip archive)") from exc
        self.names = set(self.zip.namelist())
        self._cache: dict[str, dict] = {}
        self.shared = self.properties("shared-data/header.properties") if "shared-data/header.properties" \
            in self.names else {}

    def properties(self, name: str) -> dict:
        if name not in self._cache:
            self._cache[name] = parse_properties(self.zip.read(name).decode("utf-8", "replace"))
        return self._cache[name]

    def channel(self, folder: str, name: str) -> tuple[np.ndarray, str, str]:
        """(values, unit, slot) of channel ``name`` of the segment in ``folder`` (e.g. ``segments/0/``)."""
        header = self.properties(folder + "segment-header.properties")
        prefix = f"channel.{name}."
        reference = header.get(prefix + "lcd-info.*")
        info, info_prefix = (self.shared, f"lcd-info.{reference}.") if reference is not None else (header, prefix)
        file = header.get(prefix + "data.file.name", f"channels/{name}.dat")
        data_type = info.get(info_prefix + "type") or info.get(info_prefix + "data.type") or "short"
        encoder_prefix = info_prefix + ("encoder." if reference is not None else "data.encoder.")
        encoder = info.get(encoder_prefix + "type", "")
        dtype = ENCODER_TYPES.get(encoder) or DATA_TYPES.get(data_type, ">i2")
        raw = self.zip.read(folder + file)
        values = np.frombuffer(raw, dtype, count=len(raw) // np.dtype(dtype).itemsize).astype(float)
        multiplier = _number(info, encoder_prefix + "scaling.multiplier", 1.0)
        offset = _number(info, encoder_prefix + "scaling.offset", 0.0)
        base_values = values * multiplier + offset
        base_unit = info.get(encoder_prefix + "scaling.unit.unit", "")
        conversions = info_prefix + "conversion-set."
        base = info.get(conversions + "conversions.base", "volts")
        order = [info.get(conversions + "conversions.default", base)]
        order += [s for s in reversed(info.get(conversions + "conversions.list", "").split()) if s not in order]
        for slot in order:
            converted = self._convert(info, conversions, slot, base, base_values, base_unit, 0)
            if converted is not None:
                return converted[0], converted[1], slot
        return base_values, base_unit, base

    def _convert(self, info, prefix, slot, base, values, unit, depth):
        if slot == base or depth > 6:
            return (values, unit) if slot == base else None
        conversion = f"{prefix}conversion.{slot}."
        if info.get(conversion + "defined", "true") == "false" or info.get(conversion + "type", "simple") != "simple":
            return None
        source = info.get(conversion + "base-calibration-slot", base)
        below = self._convert(info, prefix, source, base, values, unit, depth + 1)
        if below is None:
            return None
        multiplier = _number(info, conversion + "scaling.multiplier")
        offset = _number(info, conversion + "scaling.offset", 0.0)
        if not math.isfinite(multiplier):
            return None
        return below[0] * multiplier + offset, info.get(conversion + "scaling.unit.unit", "")


def _style(archive: _Archive, folder: str, index: int) -> str:
    header = archive.properties(folder + "segment-header.properties")
    style = header.get("force-segment-header.settings.style") or \
        archive.shared.get(f"force-segment-header-info.{index}.settings.style", "")
    return {"extend": "forward", "retract": "backward"}.get(style, "")


def _segment_curves(archive: _Archive, root: str) -> list[tuple[str, dict[str, tuple[np.ndarray, str]]]]:
    """(direction, {channel: (values, unit)}) of the segments under ``root`` (``""`` or ``index/<k>/``)."""
    segments = sorted({int(n[len(root) + 9:].split("/")[0]) for n in archive.names
                       if n.startswith(root + "segments/") and n[len(root) + 9:].split("/")[0].isdigit()})
    out = []
    for index in segments:
        folder = f"{root}segments/{index}/"
        if folder + "segment-header.properties" not in archive.names:
            continue
        header = archive.properties(folder + "segment-header.properties")
        channels = {}
        for name in header.get("channels.list", "").split():
            try:
                values, unit, _slot_name = archive.channel(folder, name)
            except KeyError:
                continue
            factor, si = parse_unit(unit)
            channels[name] = (values * factor, si)
        out.append((_style(archive, folder, index), channels))
    return out


def _height_name(channels: dict) -> str | None:
    return next((n for n in HEIGHT_CHANNELS if n in channels and channels[n][1] == "m"),
                next((n for n in HEIGHT_CHANNELS if n in channels), None))


@register_reader
class JPKForceReader(FileReader):
    name = "Force curves"
    vendor = "JPK"
    patterns = ("*.jpk-force", "*.jpk-force-map", "*.jpk-qi-data", "*.jpk-qi-series")
    data_kind = "mixed"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 95 if head[:2] == b"PK" and cls.matches_name(path) else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        archive = _Archive(path)
        header = archive.properties("header.properties") if "header.properties" in archive.names else {}
        indexes = sorted({int(n.split("/")[1]) for n in archive.names
                          if n.startswith("index/") and len(n.split("/")) > 2 and n.split("/")[1].isdigit()})
        info = self._info(header)
        if indexes:
            return [self._map(path, archive, header, indexes, info)]
        return [self._curve(path, archive, header, info)]

    @staticmethod
    def _info(header: dict) -> dict:
        info = {}
        for key, value in header.items():
            if key.endswith(("description.instrument", "description.source-software")) and value:
                info["Instrument" if "instrument" in key else "Software"] = value
            elif key.endswith("start-time") and re.match(r"\d{4}-\d{2}-\d{2}", value):
                info["Date"] = value
            elif key.endswith(("force-settings.relative-setpoint", "force-settings.setpoint")) and value:
                info["Force set point"] = f"{value} ({'relative' if 'relative' in key else 'absolute'})"
        return info

    def _curve(self, path: Path, archive: _Archive, header: dict, info: dict) -> SpectrumData:
        segments = [s for s in _segment_curves(archive, "") if s[1]]
        if not segments:
            raise ReaderError("No force curve in this file")
        height = _height_name(segments[0][1])
        first = next((s for s in segments if s[0] == "forward"), segments[0])
        channels = []
        for direction, values in segments:
            if direction not in ("forward", "backward"):
                continue
            x = values[height][0] if height else None
            for name, (data, unit) in values.items():
                if name == height:
                    continue
                own_x = None if x is None or values is first[1] else x
                channels.append(Channel(name=CHANNEL_NAMES.get(name, name), unit=unit or "a.u.", data=data.copy(), direction=direction,
                                        x=None if own_x is None else own_x.copy()))
        if height:
            axis = Axis(name=CHANNEL_NAMES.get(height, height), unit=first[1][height][1], values=first[1][height][0].copy())
        else:
            n = len(next(iter(first[1].values()))[0])
            axis = Axis(name="Point", unit="", values=np.arange(float(n)))
        x = _number(header, "force-scan-series.header.position.x")
        y = _number(header, "force-scan-series.header.position.y")
        info["Segments"] = ", ".join(d or "pause" for d, _ in segments)
        return SpectrumData(name=path.name, source_path=path, source_format=self.name, channels=channels,
                            metadata={"Header": header}, info=info, x=axis,
                            position=(x, y) if math.isfinite(x) and math.isfinite(y) else None)

    def _map(self, path: Path, archive: _Archive, header: dict, indexes: list[int], info: dict) -> GridData:
        grid = {k.split("position-pattern.grid.")[1]: v for k, v in header.items() if "position-pattern.grid." in k}
        nx, ny = int(_number(grid, "ilength", 1)), int(_number(grid, "jlength", 1))
        u, v = _number(grid, "ulength", 0.0), _number(grid, "vlength", 0.0)
        xc, yc = _number(grid, "xcenter", 0.0), _number(grid, "ycenter", 0.0)
        theta = _number(grid, "theta", 0.0)
        curves, places = {}, {}
        for k in indexes:
            root = f"index/{k}/"
            segments = [s for s in _segment_curves(archive, root) if s[1]]
            if not segments:
                continue
            curves[k] = segments
            props = archive.properties(root + "header.properties") if root + "header.properties" in archive.names \
                else {}
            places[k] = (_number(props, "force-scan-series.header.position.x"),
                         _number(props, "force-scan-series.header.position.y"))
        if not curves:
            raise ReaderError("No force curve in this map")
        height = _height_name(next(iter(curves.values()))[0][1])
        if height is None:
            raise ReaderError("The curves of this map have no height channel")
        names = [n for n in next(iter(curves.values()))[0][1] if n != height]
        units = {n: next(iter(curves.values()))[0][1][n][1] for n in names}
        heights = [values[height][0] for segments in curves.values() for d, values in segments if d]
        sweep = self._common_axis(heights)
        cubes = {(n, d): np.full((ny, nx, len(sweep)), np.nan) for n in names for d in ("forward", "backward")}
        positions = np.full((ny, nx, 2), np.nan)
        cos, sin = math.cos(-theta), math.sin(-theta)
        for k, segments in curves.items():
            x, y = places[k]
            if not (math.isfinite(x) and math.isfinite(y)) or not u or not v:
                row, col = divmod(k, nx)
                row = ny - 1 - row
            else:  # the place in the grid's own axes (turned back by θ), row 0 at the top
                dx, dy = (x - xc) * cos - (y - yc) * sin, (x - xc) * sin + (y - yc) * cos
                col = int(round((dx + u / 2) / u * nx - 0.5))
                row = int(round((v / 2 - dy) / v * ny - 0.5))
            if not (0 <= row < ny and 0 <= col < nx):
                continue
            positions[row, col] = (x, y)
            for direction, values in segments:
                if direction not in ("forward", "backward"):
                    continue
                z = values[height][0]
                order = np.argsort(z)
                for name in names:
                    if name in values:
                        cubes[(name, direction)][row, col] = np.interp(sweep, z[order], values[name][0][order],
                                                                       left=np.nan, right=np.nan)
        channels = [Channel(name=CHANNEL_NAMES.get(n, n), unit=units[n] or "a.u.", data=cubes[(n, d)], direction=d)
                    for n in names for d in ("forward", "backward") if np.isfinite(cubes[(n, d)]).any()]
        info["Map"] = f"{nx} × {ny} points, {len(curves)} curves"
        info["Note"] = (f"each curve has its own range of {height}: the curves are placed on a common axis (linear "
                        "interpolation; empty outside their own range)")
        return GridData(name=path.name, source_path=path, source_format=self.name, channels=channels,
                        metadata={"Header": header}, info=info, sweep=Axis(name=CHANNEL_NAMES.get(height, height), unit="m", values=sweep),
                        x_size=u, y_size=v, x_offset=xc, y_offset=yc, angle=math.degrees(theta),
                        positions=positions)

    @staticmethod
    def _common_axis(heights: list[np.ndarray]) -> np.ndarray:
        """Evenly spaced heights covering every curve, about as finely spaced as they are."""
        low = min(float(np.nanmin(h)) for h in heights)
        high = max(float(np.nanmax(h)) for h in heights)
        points = max(len(h) for h in heights)
        steps = [float(np.ptp(h)) / max(len(h) - 1, 1) for h in heights if np.ptp(h) > 0]
        step = min(steps) if steps else (high - low) / max(points - 1, 1)
        count = int(min(max((high - low) / step + 1, 2), MAX_RESAMPLING * points)) if step > 0 else points
        return np.linspace(low, high, count)
