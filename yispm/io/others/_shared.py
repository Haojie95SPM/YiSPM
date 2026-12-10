# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The toolkit of the readers of :mod:`yispm.io.others`: binary records described as tables of fields, ``key: value``
text headers, quantities with units, and the datasets built from them (images, movies, grids, curves).

Conventions: images first row on top; frames placed by their centre (``x_offset``, ``y_offset``); values in SI units.
"""

from __future__ import annotations

import math
import re
import struct
import zipfile
from pathlib import Path

import numpy as np

from ...core.data import Axis, Channel, GridData, ImageData, MovieData, SpectrumData
from ...core.units import parse_unit
from ..registry import ReaderError

_NUMBER = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
# Unit spellings found in these files besides those of core.units
_SPELLINGS = {"AA": (1e-10, "m"), "Ang.": (1e-10, "m"), "um": (1e-6, "m"), "°": (1.0, "deg")}
# numpy dtypes of the integer and real types of the formats
DTYPES = {"i8": "i1", "u8": "u1", "i16": "i2", "u16": "u2", "i32": "i4", "u32": "u4", "f32": "f4", "f64": "f8"}


# ------------------------------------------------------------------------------------------------- binary data
def record(raw: bytes, offset: int, fields: list[tuple[str, str | int]], order: str = "<") -> tuple[dict, int]:
    """Read a binary record laid out as ``fields``: (name, struct code) or (name, n) for a text of n bytes; a name
    starting with "_" is skipped.  Returns (the values by name, the offset after the record)."""
    values: dict = {}
    pos = offset
    for name, kind in fields:
        size = kind if isinstance(kind, int) else struct.calcsize(order + kind)
        if pos + size > len(raw):
            raise ReaderError("The file is too short for its header (truncated file?)")
        if not name.startswith("_"):
            if isinstance(kind, int):
                values[name] = text_of(raw[pos:pos + size])
            else:
                unpacked = struct.unpack_from(order + kind, raw, pos)
                values[name] = unpacked[0] if len(unpacked) == 1 else unpacked
        pos += size
    return values, pos


def array(raw: bytes, offset: int, count: int, kind: str, order: str = "<") -> np.ndarray:
    """``count`` numbers of type ``kind`` (:data:`DTYPES`) from ``offset``, as floats."""
    dtype = np.dtype(order + DTYPES[kind])
    if offset < 0 or count < 0 or offset + count * dtype.itemsize > len(raw):
        raise ReaderError("The data run past the end of the file (truncated file?)")
    return np.frombuffer(raw, dtype, count=count, offset=offset).astype(float)


def text_of(raw: bytes, fallback: str = "latin-1") -> str:
    """Bytes as text, up to the first NUL: UTF-8 when valid, else ``fallback``."""
    raw = raw.split(b"\0", 1)[0]
    try:
        return raw.decode("utf-8").strip()
    except UnicodeDecodeError:
        return raw.decode(fallback, "replace").strip()


def pascal_strings(raw: bytes, offset: int, count: int) -> tuple[list[str], int]:
    """``count`` strings each preceded by its length in one byte."""
    out = []
    for _ in range(count):
        if offset >= len(raw) or offset + 1 + raw[offset] > len(raw):
            raise ReaderError("A text field runs past the end of the file")
        n = raw[offset]
        out.append(text_of(raw[offset + 1:offset + 1 + n]))
        offset += 1 + n
    return out, offset


def file_size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return -1


# ------------------------------------------------------------------------------------------------ text headers
def key_values(text: str, sep: str = "=", prefix: str = "", skip: tuple[str, ...] = ()) -> dict[str, str]:
    """The ``key <sep> value`` lines of ``text`` (with ``prefix``: only the lines starting with it, which is dropped;
    lines starting with one of ``skip`` ignored); keys and values stripped, the last of a repeated key kept."""
    found: dict[str, str] = {}
    for line in text.splitlines():
        if prefix:
            if not line.startswith(prefix):
                continue
            line = line[len(prefix):]
        if skip and line.lstrip().startswith(skip):
            continue
        key, mark, value = line.partition(sep)
        if mark and key.strip():
            found[key.strip()] = value.strip()
    return found


def numbers_in(text: str, count: int | None = None) -> np.ndarray:
    """The numbers written in ``text`` (any separators; nan / inf too), the first ``count`` of them when given."""
    values = np.array(re.findall(_NUMBER + r"|[-+]?(?:nan|inf)", text, re.IGNORECASE), dtype=float)
    if count is not None:
        if values.size < count:
            raise ReaderError(f"{values.size} values where {count} are expected (truncated file?)")
        values = values[:count]
    return values


# ------------------------------------------------------------------------------------------------------- units
def unit(text: str | None, default: str = "") -> tuple[float, str]:
    """(factor to SI, SI unit) of a unit written in a file: SI prefixes, nm / um / µm, Å / AA / Ang, deg..."""
    text = (text or "").strip().strip("[]()").strip() or default
    return _SPELLINGS.get(text) or parse_unit(text)


def quantity(text: str | None) -> tuple[float, float, str]:
    """``"12.5 nm"`` -> (12.5, 1e-9, "m"): the number, its unit's factor to SI, the SI unit (NaN without a number)."""
    match = re.match(r"\s*(" + _NUMBER + r")\s*(.*)", text or "")
    if not match:
        return math.nan, 1.0, ""
    factor, si = unit(match.group(2))
    return float(match.group(1)), factor, si


def usable(size: float, fallback: float = 1.0) -> float:
    """A frame size that can be drawn: its absolute value, ``fallback`` when it is 0, missing or not finite."""
    try:
        size = abs(float(size))
    except (TypeError, ValueError):
        return fallback
    return size if math.isfinite(size) and size > 0 else fallback


# ---------------------------------------------------------------------------------------------------- datasets
def channel(name: str, data: np.ndarray, unit_: str = "", direction: str = "", meta: dict | None = None) -> Channel:
    return Channel(name=name or "Data", unit=unit_ or "a.u.", data=np.asarray(data, dtype=float),
                   direction=direction, meta=dict(meta or {}))


def bottom_up(data: np.ndarray) -> np.ndarray:
    """An image stored from its bottom line, put first row on top."""
    return np.ascontiguousarray(np.asarray(data)[::-1])


def image(path: Path, format_name: str, channels: list[Channel], width: float, height: float, xy_unit: str = "m",
          left: float = 0.0, top: float = 0.0, metadata: dict | None = None, info: dict | None = None,
          name: str | None = None) -> ImageData:
    """An image of ``channels`` (all of one shape) over a frame ``width`` × ``height`` whose corner is at (``left``,
    ``top``)."""
    rows, cols = channels[0].data.shape
    width, height = usable(width, cols), usable(height, rows)
    return ImageData(name=name or path.name, source_path=path, source_format=format_name, channels=channels,
                     metadata=dict(metadata or {}), info=dict(info or {}), x_size=width, y_size=height,
                     x_offset=left + width / 2, y_offset=top + height / 2, xy_unit=xy_unit or "px")


class Frame(dict):
    """One channel and the frame it was measured over: keys ``channel``, ``width``, ``height``, ``xy_unit``,
    ``left``, ``top``."""


def images(path: Path, format_name: str, frames: list[Frame], metadata: dict | None = None,
           info: dict | None = None) -> list[ImageData]:
    """The images of ``frames``: the channels of one shape and one frame together."""
    groups: dict[tuple, list[Frame]] = {}
    for frame in frames:
        key = (frame["channel"].data.shape, round(usable(frame.get("width", 0)), 15),
               round(usable(frame.get("height", 0)), 15), frame.get("xy_unit", "m"), frame.get("left", 0.0),
               frame.get("top", 0.0))
        groups.setdefault(key, []).append(frame)
    out = []
    for number, group in enumerate(groups.values(), start=1):
        first = group[0]
        out.append(image(path, format_name, [f["channel"] for f in group], first.get("width", 0.0),
                         first.get("height", 0.0), first.get("xy_unit", "m"), first.get("left", 0.0),
                         first.get("top", 0.0), metadata, info,
                         name=path.name if len(groups) == 1 else f"{path.name} [{number}]"))
    return out


def movie(path: Path, format_name: str, frames: np.ndarray, name: str, unit_: str, width: float, height: float,
          metadata: dict | None = None, delay: float = 1.0) -> MovieData:
    """A movie of ``frames`` (frame, row, column): one channel per frame."""
    channels = [Channel(name=name, unit=unit_ or "a.u.", data=np.asarray(f, dtype=float),
                        meta={"Frame": f"{name} {k + 1}"}) for k, f in enumerate(frames)]
    width, height = usable(width, frames.shape[2]), usable(height, frames.shape[1])
    return MovieData(name=f"{path.name} ({name})", source_path=path, source_format=format_name, channels=channels,
                     metadata=dict(metadata or {}), x_size=width, y_size=height, x_offset=width / 2,
                     y_offset=height / 2, frame_delay=delay if delay > 0 else 1.0)


def grid(path: Path, format_name: str, channels: list[Channel], sweep: Axis, width: float, height: float,
         xy_unit: str = "m", left: float = 0.0, top: float = 0.0, metadata: dict | None = None,
         name: str | None = None) -> GridData:
    """Spectra on a grid: ``channels`` of data (row, column, sweep)."""
    rows, cols = channels[0].data.shape[:2]
    width, height = usable(width, cols), usable(height, rows)
    return GridData(name=name or path.name, source_path=path, source_format=format_name, channels=channels,
                    metadata=dict(metadata or {}), sweep=sweep, x_size=width, y_size=height,
                    x_offset=left + width / 2, y_offset=top + height / 2, xy_unit=xy_unit or "px")


def curves(path: Path, format_name: str, x: Axis, channels: list[Channel], metadata: dict | None = None,
           name: str | None = None, position: tuple[float, float] | None = None) -> SpectrumData:
    return SpectrumData(name=name or path.name, source_path=path, source_format=format_name, channels=channels,
                        metadata=dict(metadata or {}), x=x, position=position)


def sampled_axis(name: str, unit_: str, n: int, start: float, span: float) -> Axis:
    """``n`` samples from ``start``, ``span`` / n apart."""
    return Axis(name=name, unit=unit_, values=start + np.arange(n) * (span / n if n else 0.0))


def curve_map(path: Path, format_name: str, names: list[str], units: list[str], pixels: list[list[np.ndarray]],
              cols: int, rows: int, width: float, height: float, xy_unit: str = "m", left: float = 0.0,
              top: float = 0.0, metadata: dict | None = None, name: str | None = None) -> GridData:
    """Curves measured at every pixel, of free lengths, as a grid against the point number: ``pixels[p][k]`` is
    curve ``k`` of pixel ``p`` (pixels line by line); points beyond a curve's end left without data."""
    longest = max((len(p[0]) for p in pixels if p), default=0)
    if not longest:
        raise ReaderError("The file holds no curve")
    channels = []
    for k, label in enumerate(names):
        cube = np.full((rows, cols, longest), np.nan)
        for p, sets in enumerate(pixels):
            if k < len(sets):
                cube[p // cols, p % cols, :len(sets[k])] = sets[k]
        channels.append(channel(label or f"Curve {k + 1}", cube, units[k] if k < len(units) else ""))
    sweep = Axis(name="Point", unit="", values=np.arange(longest, dtype=float))
    return grid(path, format_name, channels, sweep, width, height, xy_unit, left, top, metadata, name)


def points_to_image(x: np.ndarray, y: np.ndarray, z: np.ndarray) -> tuple[np.ndarray, float, float, float, float]:
    """Scattered points (x, y, z) as an image (largest y on top): placed on their own lattice when they form one,
    else interpolated linearly on about as many pixels as points (no value outside their hull).  Returns (image,
    width, height, left, bottom)."""
    keep = np.isfinite(x) & np.isfinite(y)
    x, y, z = x[keep], y[keep], z[keep]
    if x.size < 3:
        raise ReaderError("Too few points to make an image")
    xs, ys = np.unique(np.round(x, 12)), np.unique(np.round(y, 12))
    if len(xs) > 1 and len(ys) > 1 and len(xs) * len(ys) == x.size:
        cols, rows = len(xs), len(ys)
        out = np.full((rows, cols), np.nan)
        out[rows - 1 - np.searchsorted(ys, np.round(y, 12)), np.searchsorted(xs, np.round(x, 12))] = z
        dx, dy = (xs[-1] - xs[0]) / (cols - 1), (ys[-1] - ys[0]) / (rows - 1)
        return out, dx * cols, dy * rows, xs[0] - dx / 2, ys[0] - dy / 2
    from scipy.interpolate import griddata

    width, height = float(np.ptp(x)) or 1.0, float(np.ptp(y)) or 1.0
    cols = max(2, round(math.sqrt(x.size * width / height)))
    rows = max(2, round(x.size / cols))
    gx = x.min() + (np.arange(cols) + 0.5) * width / cols
    gy = y.min() + (np.arange(rows)[::-1] + 0.5) * height / rows
    mx, my = np.meshgrid(gx, gy)
    return griddata((x, y), z, (mx, my), method="linear"), width, height, float(x.min()), float(y.min())


# ---------------------------------------------------------------------------------------------------- archives
def open_zip(path: Path) -> zipfile.ZipFile:
    try:
        return zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise ReaderError(f"Not a readable ZIP archive: {exc}") from exc


def zip_holds(path: Path, *members: str) -> bool:
    """True if the ZIP archive ``path`` holds every one of ``members``."""
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
    except (zipfile.BadZipFile, OSError):
        return False
    return all(m in names for m in members)
