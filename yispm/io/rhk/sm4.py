# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""``.sm4`` files of STM/AFM controllers.

Little-endian binary, made of *objects* (type, offset, size: three uint32):

* the file header — after a uint16 and the UTF-16 signature ``STiMage 005.…`` (36 bytes): the page count, the
  object count, the object field size and two reserved uint32, then the file's objects (1 = the page index header,
  13 / 15 = the PRM parameters and their header);
* the page index header — the page count, its object count, two reserved uint32 and its objects (2 = the page index
  array): for each page a 16-byte GUID, its data type (0 image, 1 line = curves), source, object count, minor
  version and objects (3 = the page header, 4 = the page data);
* a page header — uint16 field size and string count; page type, sub source, line type, x / y coordinates, x / y
  size, image type, scan direction (0 right, 1 left, 2 up, 3 down), group id, data size, z min / max (uint32 or
  int32); x, y, z scale, xy scale, x, y, z offset, period, bias, current, angle (float32); colour info count, grid
  x / y size, object count, 16 reserved uint32; its objects (10 = the strings: label, system / session / user text,
  path, date (MM/DD/YY), time, X / Y / Z units, X / Y labels...; 8 = the spectra's places: per curve time, x, y,
  dx, dy and the cumulative dx, dy, float32);
* the page data — x size × y size int32 (float32 for some line types); physical value = raw × z scale + z offset.

**Images**: x size columns × y size rows; a column is x offset… plus a step of x scale, a row a step of y scale —
both often negative.  Displayed with x growing to the right and y upwards: columns flipped when the x scale is
negative, rows when the y scale is positive (checked on a grid spectroscopy file: the place of each spectrum, which
the file gives, against its images).  X / Y offsets are the frame's centre.  Pages of one scan (same size, scales
and offsets) become the channels of one image; scan direction right / left = forward / backward.

**Curves** (data type 1): y size curves of x size points against x offset + k × x scale (the X units, e.g. V).
The places (x, y in m) of the spectra come from object 8.  Curves of a grid spectroscopy (grid x / y size > 0, one
curve per point) become a grid, oriented by their places like the images; other curves stay curves, with their
places.
"""

from __future__ import annotations

import math
import re
import struct
import zlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ...core.data import Axis, Channel, GridData, ImageData, SpectrumData
from ...core.units import parse_unit
from ..registry import FileReader, ReaderError, register_reader

SIGNATURE = "STiMage 005.".encode("utf-16-le")
STRING_NAMES = ("Label", "System text", "Session text", "User text", "Path", "Date", "Time", "X units", "Y units",
                "Z units", "X label", "Y label", "Status channel", "Completed lines", "Oversampling", "Sliced voltage",
                "PLL status", "Set point unit")
PAGE_TYPES = {1: "Topographic", 2: "Current", 3: "Aux", 4: "Force", 5: "Signal", 6: "FFT", 10: "IV spectra",
              16: "Interactive spectra", 18: "IZ spectra", 28: "CITS", 38: "Ramp spectroscopy (RP)",
              39: "Discrete spectroscopy (RP)"}
FLOAT_LINE_TYPES = {1, 6, 9, 10, 11, 13, 18, 19, 21, 22}  # line pages stored as float32
SCAN_DIRECTIONS = {0: "forward", 1: "backward", 2: "up", 3: "down"}
OBJECT_PAGE_INDEX_HEADER, OBJECT_PAGE_INDEX_ARRAY, OBJECT_PAGE_HEADER, OBJECT_PAGE_DATA = 1, 2, 3, 4
OBJECT_SPEC_DRIFT, OBJECT_STRINGS, OBJECT_PRM, OBJECT_PRM_HEADER = 8, 10, 13, 15


def _objects(raw: bytes, pos: int, count: int) -> dict[int, tuple[int, int]]:
    """{type: (offset, size)} of ``count`` objects listed at ``pos`` (the first of each type)."""
    found: dict[int, tuple[int, int]] = {}
    if pos + 12 * count > len(raw):
        raise ReaderError("SM4 object list beyond the end of the file (damaged file?)")
    for kind, offset, size in struct.iter_unpack("<III", raw[pos:pos + 12 * count]):
        if kind and offset + size <= len(raw):
            found.setdefault(kind, (offset, size))
    return found


@dataclass
class _Page:
    data_type: int
    page_type: int
    line_type: int
    x_size: int
    y_size: int
    scan: int
    scales: tuple[float, float, float]
    offsets: tuple[float, float, float]
    bias: float
    current: float
    angle: float
    period: float
    grid: tuple[int, int]
    strings: dict[str, str]
    values: np.ndarray
    places: np.ndarray | None = None  # (curves, 2) x, y in m
    times: np.ndarray | None = None
    extra: dict = field(default_factory=dict)

    @property
    def label(self) -> str:
        return self.strings.get("Label") or PAGE_TYPES.get(self.page_type, f"Page type {self.page_type}")


def _strings(raw: bytes, offset: int, size: int, count: int) -> dict[str, str]:
    out, p, end = {}, offset, offset + size
    for k in range(count):
        if p + 2 > end:
            break
        (n,) = struct.unpack_from("<H", raw, p)
        p += 2
        text = raw[p:p + 2 * n].decode("utf-16-le", "replace").split("\x00")[0].strip()
        p += 2 * n
        if k < len(STRING_NAMES) and text:
            out[STRING_NAMES[k]] = text
    return out


def read_pages(raw: bytes) -> tuple[list[_Page], str]:
    """The pages of an SM4 file, and its PRM text (the controller's parameters; "" if none)."""
    if raw[2:2 + len(SIGNATURE)] != SIGNATURE:
        raise ReaderError("Not an SM4 file (no STiMage 005 signature)")
    _pages, count, _size = struct.unpack_from("<III", raw, 38)
    file_objects = _objects(raw, 58, count)
    if OBJECT_PAGE_INDEX_HEADER not in file_objects:
        raise ReaderError("SM4 file without a page index")
    offset, _ = file_objects[OBJECT_PAGE_INDEX_HEADER]
    page_count, object_count = struct.unpack_from("<II", raw, offset)
    index_objects = _objects(raw, offset + 16, object_count)
    pos = index_objects[OBJECT_PAGE_INDEX_ARRAY][0]
    pages = []
    for _ in range(page_count):
        data_type, _source, n_objects, _minor = struct.unpack_from("<IIII", raw, pos + 16)
        objects = _objects(raw, pos + 32, n_objects)
        pos += 32 + 12 * n_objects
        if OBJECT_PAGE_HEADER not in objects or OBJECT_PAGE_DATA not in objects:
            continue
        page = _read_page(raw, data_type, objects)
        if page is not None:
            pages.append(page)
    return pages, _prm(raw, file_objects)


def _read_page(raw: bytes, data_type: int, objects: dict) -> _Page | None:
    p, _ = objects[OBJECT_PAGE_HEADER]
    _field, n_strings = struct.unpack_from("<HH", raw, p)
    (page_type, _sub, line_type, _xc, _yc, x_size, y_size, _image_type, scan, _group, _dsize, _zmin,
     _zmax) = struct.unpack_from("<IIIiiIIIIIIii", raw, p + 4)
    (x_scale, y_scale, z_scale, _xy, x_offset, y_offset, z_offset, period, bias, current,
     angle) = struct.unpack_from("<11f", raw, p + 56)
    _colours, grid_x, grid_y, n_objects = struct.unpack_from("<IIII", raw, p + 100)
    header_objects = _objects(raw, p + 180, n_objects)
    strings = _strings(raw, *header_objects[OBJECT_STRINGS], n_strings) if OBJECT_STRINGS in header_objects else {}
    offset, size = objects[OBJECT_PAGE_DATA]
    n = x_size * y_size
    if n == 0 or size < 4 * n:
        return None
    dtype = "<f4" if data_type == 1 and line_type in FLOAT_LINE_TYPES else "<i4"
    values = np.frombuffer(raw, dtype, count=n, offset=offset).astype(float) * z_scale + z_offset
    page = _Page(data_type=data_type, page_type=page_type, line_type=line_type, x_size=x_size, y_size=y_size,
                 scan=scan, scales=(x_scale, y_scale, z_scale), offsets=(x_offset, y_offset, z_offset), bias=bias,
                 current=current, angle=angle, period=period, grid=(grid_x, grid_y), strings=strings,
                 values=values)
    if OBJECT_SPEC_DRIFT in header_objects and data_type == 1:
        offset, size = header_objects[OBJECT_SPEC_DRIFT]
        count = min(y_size, (len(raw) - offset) // 28)
        if count:
            drift = np.frombuffer(raw, "<f4", count=7 * count, offset=offset).reshape(count, 7).astype(float)
            page.times, page.places = drift[:, 0], drift[:, 1:3]
    return page


def _prm(raw: bytes, file_objects: dict) -> str:
    """The PRM text (zlib-compressed or not)."""
    if OBJECT_PRM_HEADER not in file_objects or OBJECT_PRM not in file_objects:
        return ""
    compressed, size, _compressed_size = struct.unpack_from("<III", raw, file_objects[OBJECT_PRM_HEADER][0])
    offset, length = file_objects[OBJECT_PRM]
    try:
        text = zlib.decompress(raw[offset:offset + length]) if compressed else raw[offset:offset + size]
    except zlib.error:
        return ""
    return text.decode("cp437", "replace").replace("\r", "").strip("\x00")


def _unit(text: str) -> tuple[float, str]:
    factor, unit = parse_unit(text.strip())
    return factor, unit if unit.strip() else ""


def _date(strings: dict) -> str:
    match = re.match(r"(\d{1,2})/(\d{1,2})/(\d{2,4})", strings.get("Date", ""))
    if not match:
        return " ".join(v for v in (strings.get("Date", ""), strings.get("Time", "")) if v)
    month, day, year = match.groups()
    year = int(year) + (0 if len(year) == 4 else 2000)
    return f"{int(day):02d}/{int(month):02d}/{year} {strings.get('Time', '')}".strip()


def _info(page: _Page) -> dict:
    info: dict = {"Mode": PAGE_TYPES.get(page.page_type, f"page type {page.page_type}")}
    if math.isfinite(page.bias):
        info["Bias"] = (float(page.bias), "V")
    if math.isfinite(page.current) and page.current:
        info["Set point"] = (float(page.current), "A")
    date = _date(page.strings)
    if date:
        info["Date"] = date
    for key in ("Session text", "User text"):
        if page.strings.get(key):
            info["Comment" if key == "User text" else "Session"] = page.strings[key]
    return info


def _page_metadata(page: _Page) -> dict:
    return {"Page type": PAGE_TYPES.get(page.page_type, page.page_type), "Line type": page.line_type,
            "Scan direction": SCAN_DIRECTIONS.get(page.scan, page.scan), "Size": f"{page.x_size} × {page.y_size}",
            "Scales": page.scales, "Offsets": page.offsets, "Period": page.period, "Angle": page.angle,
            "Grid": page.grid, **page.strings}


@register_reader
class RHKSM4Reader(FileReader):
    name = "SM4 data"
    vendor = "RHK"
    patterns = ("*.sm4",)
    data_kind = "mixed"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 100 if head[2:2 + len(SIGNATURE)] == SIGNATURE else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        pages, prm = read_pages(path.read_bytes())
        images = [p for p in pages if p.data_type == 0]
        curves = [p for p in pages if p.data_type == 1]
        datasets: list = []
        frames: dict[tuple, list[_Page]] = {}
        for page in images:
            key = (page.x_size, page.y_size, *(round(v, 18) for v in page.scales[:2]),
                   *(round(v, 15) for v in page.offsets[:2]), round(page.angle, 6))
            frames.setdefault(key, []).append(page)
        for number, group in enumerate(frames.values()):
            datasets.append(self._image(path, group, prm, number, len(frames)))
        topography = datasets[0] if datasets else None
        sets: dict[tuple, list[_Page]] = {}
        for page in curves:
            key = (page.x_size, page.y_size, page.grid, round(page.scales[0], 12), round(page.offsets[0], 12))
            sets.setdefault(key, []).append(page)
        for group in sets.values():
            first = group[0]
            gx, gy = first.grid
            if gx and gy and first.y_size == gx * gy and first.places is not None and len(first.places) == gx * gy:
                datasets.append(self._grid(path, group, prm, topography))
            else:
                datasets.append(self._curves(path, group, prm))
        if not datasets:
            raise ReaderError("No image or curve in this SM4 file")
        return datasets

    # ------------------------------------------------------------------ images
    def _image(self, path: Path, pages: list[_Page], prm: str, number: int, count: int) -> ImageData:
        first = pages[0]
        x_scale, y_scale, _ = first.scales
        channels = []
        for page in pages:
            data = page.values.reshape(page.y_size, page.x_size)
            if x_scale < 0:
                data = data[:, ::-1]
            if y_scale > 0:
                data = data[::-1]
            factor, unit = _unit(page.strings.get("Z units", ""))
            channels.append(Channel(name=page.label, unit=unit or "a.u.", data=np.ascontiguousarray(data * factor),
                                    direction=SCAN_DIRECTIONS.get(page.scan, "") if page.scan in (0, 1) else "",
                                    meta=_page_metadata(page)))
        xy_factor, _ = _unit(first.strings.get("X units", "m"))
        name = path.name if count == 1 else f"{path.name} [{number + 1}]"
        return ImageData(name=name, source_path=path, source_format=self.name, channels=channels,
                         metadata={"Pages": [c.meta for c in channels], "PRM": prm}, info=_info(first),
                         x_size=abs(x_scale) * first.x_size * xy_factor,
                         y_size=abs(y_scale) * first.y_size * xy_factor,
                         x_offset=first.offsets[0] * xy_factor, y_offset=first.offsets[1] * xy_factor,
                         angle=float(first.angle))

    # ------------------------------------------------------------------ curves
    @staticmethod
    def _sweep(page: _Page) -> Axis:
        factor, unit = _unit(page.strings.get("X units", ""))
        values = (page.offsets[0] + np.arange(page.x_size) * page.scales[0]) * factor
        name = page.strings.get("X label") or {"V": "Bias", "m": "Z", "s": "Time"}.get(unit, "X")
        return Axis(name=name, unit=unit, values=values)

    def _curves(self, path: Path, pages: list[_Page], prm: str) -> SpectrumData:
        first = pages[0]
        channels = []
        places = first.places if first.places is not None else np.full((first.y_size, 2), np.nan)
        for page in pages:
            factor, unit = _unit(page.strings.get("Z units", ""))
            curves = page.values.reshape(page.y_size, page.x_size) * factor
            for k, curve in enumerate(curves):
                place = tuple(float(v) for v in places[k]) if k < len(places) and np.isfinite(places[k]).all() \
                    else None
                name = page.label if page.y_size == 1 else f"{page.label} #{k + 1}"
                channels.append(Channel(name=name, unit=unit or "a.u.", data=curve.copy(), position=place,
                                        meta={"Signal": page.label, "Curve": k + 1, **_page_metadata(page)}))
        info = _info(first)
        info["Curves"] = first.y_size
        position = next((c.position for c in channels if c.position is not None), None)
        return SpectrumData(name=f"{path.name} ({first.label})" if len(pages) == 1 else path.name, source_path=path,
                            source_format=self.name, channels=channels, x=self._sweep(first),
                            metadata={"Pages": [_page_metadata(p) for p in pages], "PRM": prm}, info=info,
                            position=position)

    # -------------------------------------------------------------------- grid
    def _grid(self, path: Path, pages: list[_Page], prm: str, topography: ImageData | None) -> GridData:
        first = pages[0]
        gx, gy = first.grid
        places = first.places.reshape(gy, gx, 2)
        flip_cols = gx > 1 and places[0, -1, 0] < places[0, 0, 0]   # x must grow to the right
        flip_rows = gy > 1 and places[-1, 0, 1] > places[0, 0, 1]   # row 0: the top (largest y)
        if flip_cols:
            places = places[:, ::-1]
        if flip_rows:
            places = places[::-1]
        channels = []
        for page in pages:
            factor, unit = _unit(page.strings.get("Z units", ""))
            cube = page.values.reshape(gy, gx, page.x_size) * factor
            if flip_cols:
                cube = cube[:, ::-1]
            if flip_rows:
                cube = cube[::-1]
            channels.append(Channel(name=page.label, unit=unit or "a.u.", data=np.ascontiguousarray(cube),
                                    meta=_page_metadata(page)))
        xs, ys = places[..., 0], places[..., 1]
        step_x = abs(float(np.nanmedian(np.diff(xs, axis=1)))) if gx > 1 else 0.0
        step_y = abs(float(np.nanmedian(np.diff(ys, axis=0)))) if gy > 1 else 0.0
        info = _info(first)
        info["Spectra"] = f"{gx} × {gy}"
        return GridData(name=f"{path.name} (grid)", source_path=path, source_format=self.name, channels=channels,
                        sweep=self._sweep(first), metadata={"Pages": [_page_metadata(p) for p in pages], "PRM": prm},
                        info=info, x_size=step_x * gx, y_size=step_y * gy,
                        x_offset=float(np.nanmean(xs)), y_offset=float(np.nanmean(ys)), angle=float(first.angle),
                        positions=np.ascontiguousarray(places), topography=topography)
