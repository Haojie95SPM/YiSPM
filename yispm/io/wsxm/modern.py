# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Image, curve and spectroscopy files with a text header (format versions 4.0 / 5.0).

Binary image file (``.top``, ``.stp``, ``.ch1``, ``.f.top`` ...)::

    WSxM file copyright UAM
    SxM Image file
    Image header size: 3456

    [Control]
        X Amplitude: 100 nm
        ...
    [General Info]
        Image Data Type: double        (short | integer | float | double)
        Number of columns: 256
        Number of rows: 256
        Z Amplitude: 1.2 nm
        ...
    [Header end]
    <little-endian binary data>

* The declared header size is not always correct, so the data start is found
  from the ``[Header end]`` line.
* Integer data are scaled so that (``Maximum`` - ``Minimum``) equals
  ``Z Amplitude``; float data are in the unit of ``Z Amplitude``.  Both
  checked on real files (the scale equals the DSP range x conversion factor).
* The first value is the bottom-right pixel, so arrays are rotated by 180°
  on reading.  Checked on real files, whatever the "Y scanning direction": a
  zoomed scan matches the matching part of the larger scan it was taken in
  only with this rotation (correlation 0.8 vs 0.04 without).
* Lines never scanned (aborted image) are filled with one constant value;
  they become NaN.

Curve file (``.cur``): same header with ``IV curve file`` / ``FZ curve file``
/ ... as second line; the data are ASCII text with, on each row, one (x, y)
pair per curve.  ``First Forward`` tells which curve is the forward one.

Lithography curves (``.curves``): an image followed by binary curves, see
:class:`WSxMLithographyCurvesReader`.

ASCII exports (matrix and XYZ files) are also read.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np

from ...core.data import Axis, Channel, GridData, ImageData, SPMData, SpectrumData
from ...core.units import parse_quantity, parse_unit
from .._common import fill_to_length, numeric_rows, pad_columns, split_name_unit, to_float, to_int
from ..registry import FileReader, ReaderError, register_reader

MAGIC = b"WSxM file copyright"


class WSxMHeader:
    """Parsed text header: ``sections[section][key] = value``.

    ``type_line`` is the line holding the file type: 1 in files (line 0 is the
    copyright line), 0 for curves embedded in a ``.curves`` file.
    """

    def __init__(self, raw: bytes, type_line: int = 1):
        end = raw.find(b"[Header end]")
        if end < 0:
            raise ReaderError("Header end marker '[Header end]' not found")
        newline = raw.find(b"\n", end)
        self.data_offset = len(raw) if newline < 0 else newline + 1
        text = raw[:end].decode("latin-1")
        lines = text.splitlines()
        self.file_type = lines[type_line].strip() if len(lines) > type_line else ""
        self.sections: dict[str, dict[str, str]] = {"File": {"Type": self.file_type}}
        section = "File"
        for line in lines[type_line + 1:]:
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith("[") and stripped.endswith("]"):
                section = stripped[1:-1].strip()
                self.sections.setdefault(section, {})
            elif ":" in stripped:
                key, value = stripped.split(":", 1)
                self.sections.setdefault(section, {})[key.strip()] = value.strip()

    def get(self, key: str, default: str | None = None, section: str | None = None) -> str | None:
        """Case-insensitive lookup, optionally restricted to one section."""
        key_l = key.lower()
        for name, entries in self.sections.items():
            if section is not None and name.lower() != section.lower():
                continue
            for k, v in entries.items():
                if k.lower() == key_l:
                    return v
        return default

    def quantity(self, key: str, section: str | None = None, default_unit: str = "") -> tuple[float, str]:
        value = self.get(key, section=section)
        return parse_quantity(value, default_unit) if value else (math.nan, "")

    def common_info(self) -> dict:
        info = {}
        # Curve files write "Bias: -30" without unit: it is in mV ("Bias initial value (mV): -29.9").
        for label, keys, default_unit in (("Bias", ("Topography Bias", "Bias"), "mV"),
                                          ("Set point", ("Set Point", "Set point"), "")):
            for key in keys:
                value, unit = self.quantity(key, default_unit=default_unit)
                if math.isfinite(value):
                    info[label] = (value, unit)
                    break
        for label, keys in (("Date", ("Date", "Acquisition time")), ("Comment", ("Comments",)),
                            ("Head", ("Head type",)), ("Acquisition point", ("Acquisition point",)),
                            ("Saved with", ("Saved with version",))):
            value = next((v for v in (self.get(k) for k in keys) if v), "")
            if value:
                info[label] = value.replace("\\n", "\n")  # line breaks are stored as "\n"
        return info


def _sniff_wsxm(head: bytes, second_line_pattern: str) -> int:
    if not head.startswith(MAGIC):
        return 0
    lines = head.split(b"\n", 2)
    second = lines[1].decode("latin-1").strip() if len(lines) > 1 else ""
    return 100 if re.search(second_line_pattern, second, re.IGNORECASE) else 0


_DTYPES = {"short": ["<i2"], "integer": ["<i2", "<i4"], "float": ["<f4"],
           "simple": ["<f4"], "double": ["<f8"]}


def _image_dtype(header: WSxMHeader, rows: int, cols: int, payload: int) -> str:
    type_name = (header.get("Image Data Type") or "short").strip().lower()
    candidates = _DTYPES.get(type_name)
    if candidates is None:
        raise ReaderError(f"Unknown image data type '{type_name}'")
    dtype = candidates[0]
    for cand in candidates:  # "integer" is 2 bytes in most files but may be 4
        if payload >= rows * cols * np.dtype(cand).itemsize:
            dtype = cand
    return dtype


def _unscanned_rows(data: np.ndarray) -> np.ndarray:
    """Rows of an aborted scan: blocks of constant rows at the start or end of the file.

    The lines that were never scanned are filled with one value (0, or a
    constant in the forward image), checked on real aborted images.
    """
    constant = np.all(data == data[:, :1], axis=1)
    mask = np.zeros(len(data), dtype=bool)
    end = len(data)
    while end > 0 and constant[end - 1]:
        end -= 1
    start = 0
    while start < end and constant[start]:
        start += 1
    mask[:start] = mask[end:] = True
    return mask if not mask.all() and data.shape[1] > 1 else np.zeros(len(data), dtype=bool)


def _read_image(raw: bytes, header: WSxMHeader, path: Path, source_format: str,
                payload: int | None = None) -> ImageData:
    """Image from a binary file; ``payload`` limits the data bytes (.curves files)."""
    rows = to_int(header.get("Number of rows"))
    cols = to_int(header.get("Number of columns"))
    if rows <= 0 or cols <= 0:
        raise ReaderError("Invalid image size in the header")
    if payload is None:
        payload = len(raw) - header.data_offset
    dtype = _image_dtype(header, rows, cols, payload)
    count = min(rows * cols, payload // np.dtype(dtype).itemsize)
    values = np.frombuffer(raw, dtype, count=count, offset=header.data_offset).astype(float)
    data = fill_to_length(values, rows * cols).reshape(rows, cols)

    zamp_text = header.get("Z Amplitude") or ""
    zamp, zunit = parse_quantity(zamp_text)
    if dtype.startswith("<i"):
        # The format's rule: (Maximum - Minimum) of the raw values spans the Z amplitude.
        top, bottom = to_float(header.get("Maximum")), to_float(header.get("Minimum"))
        if not (math.isfinite(top) and math.isfinite(bottom) and top > bottom):
            top, bottom = np.nanmax(data), np.nanmin(data)
        span = top - bottom
        scale = zamp / span if (math.isfinite(zamp) and zamp > 0 and span > 0) else 1.0
        conversion = "raw * Z Amplitude / (Maximum - Minimum)"
    else:  # float data are stored in the unit of the Z amplitude
        unit_text = re.sub(r"^[-+0-9.eE\s]+", "", zamp_text)
        scale, zunit = parse_unit(unit_text) if unit_text else (1.0, "")
        conversion = f"raw * {scale:g}"
    unscanned = _unscanned_rows(data)
    data[unscanned] = np.nan
    data = data[::-1, ::-1]  # stored rotated by 180° (checked on real images, see module doc)

    info = header.common_info()
    if unscanned.any():
        info["Note"] = f"incomplete image: {int(unscanned.sum())} of {rows} rows not scanned"
    x_size, xy_unit = header.quantity("X Amplitude")
    y_size, y_unit = header.quantity("Y Amplitude")
    axes = _mixed_axes(header, x_size, xy_unit, y_size, y_unit, rows, cols)
    if axes is not None:  # e.g. distance × bias: no frame of the sample
        x_size = y_size = 0.0
    if not math.isfinite(y_size):
        y_size = x_size
    x_off, y_off = frame_offset(header)
    channel = Channel(name=header.get("Acquisition channel") or "Z", unit=zunit or "a.u.",
                      data=data * scale, direction=_direction_from_name(path),
                      meta={"conversion": conversion})
    return ImageData(name=path.name, source_path=path, source_format=source_format,
                     channels=[channel], metadata=header.sections, info=info,
                     x_size=x_size if math.isfinite(x_size) else float(cols),
                     y_size=y_size if math.isfinite(y_size) else float(rows),
                     x_offset=x_off, y_offset=y_off, angle=frame_angle(header), xy_unit=xy_unit or "m", axes=axes)


EMBEDDED_OFFSET = re.compile(r":SCAN_OFFSET:\s*([-+0-9.eE]+)\s+([-+0-9.eE]+)")


def frame_offset(header: WSxMHeader) -> tuple[float, float]:
    """The centre of the scan frame (m): ``X Offset``, ``Y Offset`` — or, in an image converted from a .sxm scan
    (which writes no offset), the ``SCAN_OFFSET`` of the original header kept in its comments."""
    x_off, _ = header.quantity("X Offset")
    y_off, _ = header.quantity("Y Offset")
    if math.isfinite(x_off) and math.isfinite(y_off):
        return x_off, y_off
    match = EMBEDDED_OFFSET.search(header.get("Comments") or "")
    if match:
        return float(match.group(1)), float(match.group(2))
    return (x_off if math.isfinite(x_off) else 0.0), (y_off if math.isfinite(y_off) else 0.0)


def frame_angle(header: WSxMHeader) -> float:
    """The scan rotation, counter-clockwise (core.data).  The header's ``Angle`` is clockwise: the value of the .sxm
    / .3ds file converted (checked on a line spectroscopy saved both ways: −19° here for −19.55° there, a line
    that runs at +19.55° from the X axis)."""
    return 0.0 - to_float(header.get("Rotation", default=header.get("Angle")), 0.0)


LINE_ANGLE_TOLERANCE = 1.5  # degrees: the angle of a line is written rounded (−19 for −19.55)


def line_positions(x_amplitude: float, y_amplitude: float, x_off: float, y_off: float, angle: float,
                   count: int) -> np.ndarray:
    """The tip positions (1, ``count``, 2) of a line spectroscopy saved as ``.gsi``.

    The ``X Amplitude`` and ``Y Amplitude`` of a line are its extent along X and along Y, from its first point to
    its last, and ``Angle`` its direction, rounded: checked on a line saved both as .3ds and as .gsi (24.05 nm ×
    8.54 nm at −19° in the .gsi; in the .3ds file the tip went 25.52 nm at +19.55°, from 184.28, 18.84 nm to 208.33,
    27.38 nm).  The points then go evenly from one end to the other about the frame's centre, in the direction of
    ``angle`` (counter-clockwise, :func:`frame_angle`) given exactly by the two extents.  When the extents do not give
    that angle (other files), the line is ``X Amplitude`` long along ``angle``, one point every length / ``count``
    (the file's own distance axis)."""
    a = math.radians(angle)
    folded = math.degrees(math.atan2(abs(math.sin(a)), abs(math.cos(a))))  # the angle with the X axis, 0…90°
    extent = math.degrees(math.atan2(abs(y_amplitude), abs(x_amplitude)))
    if all(math.isfinite(v) for v in (x_amplitude, y_amplitude)) and abs(folded - extent) <= LINE_ANGLE_TOLERANCE:
        dx, dy = math.copysign(abs(x_amplitude), math.cos(a)), math.copysign(abs(y_amplitude), math.sin(a))
        k = np.linspace(-0.5, 0.5, count)
    else:
        step = x_amplitude / count
        dx, dy = step * math.cos(a), step * math.sin(a)
        k = np.arange(count) - (count - 1) / 2
    return np.stack([x_off + k * dx, y_off + k * dy], axis=-1)[None]


ACQUISITION_POINT = re.compile(r"\(\s*([-+0-9.eE]+)\s*([a-zA-Zµ]*)\s*,\s*([-+0-9.eE]+)\s*([a-zA-Zµ]*)\s*\)")


def acquisition_point(header: WSxMHeader) -> tuple[float, float] | None:
    """Where a curve was measured (m), from the centre of the scan frame: ``Acquisition point: (0 nm,
    1.14716 nm)`` (checked on the curves of ``.curves`` files, which also give it from the frame's bottom left
    corner, without units: not that one)."""
    for entries in header.sections.values():
        for key, value in entries.items():
            match = ACQUISITION_POINT.search(value) if key.lower() == "acquisition point" else None
            if match and match.group(2) and match.group(4):
                (fx, _), (fy, _) = parse_unit(match.group(2)), parse_unit(match.group(4))
                return float(match.group(1)) * fx, float(match.group(3)) * fy
    return None


def _mixed_axes(header: WSxMHeader, x_size: float, x_unit: str, y_size: float, y_unit: str,
                rows: int, cols: int) -> list[Axis] | None:
    """The axes of an image whose X and Y are not the same quantity — e.g. a "3dModes" image of a
    line spectroscopy: X the distance along the line (m), Y the bias (``Y Amplitude: 80 mV``, ``Y starting
    offset: -40 mV``, bottom to top) — else None (a scan: X and Y lengths of the frame)."""
    if not (x_unit and y_unit and x_unit != y_unit and math.isfinite(x_size) and math.isfinite(y_size)):
        return None
    y_start, _ = header.quantity("Y starting offset")
    x_start, _ = header.quantity("X starting offset")
    y_start = y_start if math.isfinite(y_start) else 0.0
    x_start = x_start if math.isfinite(x_start) else 0.0
    y_name = header.get("Output channel") if y_unit == "V" and header.get("Output channel") else "Y"
    return [Axis(name="Distance" if x_unit == "m" else "X", unit=x_unit,
                 values=np.linspace(x_start, x_start + x_size, cols)),
            Axis(name=y_name, unit=y_unit, values=np.linspace(y_start, y_start + y_size, rows))]


def _direction_from_name(path: Path) -> str:
    name = path.name.lower()
    if ".f." in name or name.endswith(".f"):
        return "forward"
    if ".b." in name or name.endswith(".b"):
        return "backward"
    return ""


@register_reader
class WSxMImageReader(FileReader):
    name = "Image"
    vendor = "WSxM"
    # Channel files: .ch1, .ch2 ... (.ch5-.ch8 in nc-AFM).  Only "*"/"?" wildcards:
    # the native Windows file dialog ignores "[0-9]".
    patterns = ("*.top", "*.stp", "*.tom", "*.ch?", "*.ch??", "*.img")
    data_kind = "image"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return _sniff_wsxm(head, r"^SxM Image file")

    def read(self, path: Path) -> list[ImageData]:
        path = Path(path)
        raw = path.read_bytes()
        return [_read_image(raw, WSxMHeader(raw), path, self.name)]


@register_reader
class WSxMCurveReader(FileReader):
    name = "Curve"
    vendor = "WSxM"
    patterns = ("*.cur",)
    data_kind = "spectrum"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return _sniff_wsxm(head, r"curve file")

    def read(self, path: Path) -> list[SpectrumData]:
        path = Path(path)
        raw = path.read_bytes()
        header = WSxMHeader(raw)
        rows = numeric_rows(raw[header.data_offset:].decode("latin-1").splitlines())
        if not rows:
            raise ReaderError("No curve data found")
        table = pad_columns(rows)  # curves of different lengths leave NaN at the end
        ncurves = max(1, to_int(header.get("Number of lines"), 1))
        if table.shape[1] == 2 * ncurves:  # x1 y1 x2 y2 ...
            curves = [(table[:, 2 * j], table[:, 2 * j + 1]) for j in range(ncurves)]
        else:  # shared x column followed by y columns
            curves = [(table[:, 0], table[:, j]) for j in range(1, table.shape[1])]
        if not curves:
            raise ReaderError("Curve data need at least two columns (x, y)")
        return [_curve_dataset(header, curves, path, self.name)]


def _curve_dataset(header: WSxMHeader, curves: list[tuple[np.ndarray, np.ndarray]],
                   path: Path, source_format: str, name: str | None = None) -> SpectrumData:
    """Build one spectrum from (x, y) curves in file units.

    Forward and backward curves of F(z)/I(z) files may cover different
    x ranges; the channels then carry their own x values (``Channel.x``).
    """
    x_name, x_unit_text = split_name_unit(header.get("X axis text") or "X")
    y_name, y_unit_text = split_name_unit(header.get("Y axis text") or "Y")
    x_factor, x_unit = parse_unit(header.get("X axis unit") or x_unit_text)
    y_factor, y_unit = parse_unit(header.get("Y axis unit") or y_unit_text)
    if len(curves) == 2:
        first_forward = (header.get("First Forward") or "Yes").strip().lower() != "no"
        directions = ["forward", "backward"] if first_forward else ["backward", "forward"]
    else:
        directions = [""] * len(curves)
    axis = curves[0][0] * x_factor
    with np.errstate(invalid="ignore"):
        tolerance = 1e-6 * float(np.nanmax(np.abs(axis))) if np.isfinite(axis).any() else 0.0
    channels = []
    names = header.sections.get("Names of lines", {})  # e.g. merged curves: where each curve came from
    for k, ((x, y), direction) in enumerate(zip(curves, directions)):
        label = (names.get(f"Name of line{k}") or header.get(f"Line {k}") or header.get(f"Curve {k + 1}")
                 or f"Curve {k + 1}")
        same_x = np.allclose(x * x_factor, axis, rtol=0.0, atol=tolerance, equal_nan=True)
        own_x = None if same_x else x * x_factor
        channels.append(Channel(name=y_name if len(curves) <= 2 else label, unit=y_unit,
                                data=y * y_factor, direction=direction, x=own_x))
    return SpectrumData(name=name or path.name, source_path=path, source_format=source_format,
                        channels=channels, metadata=header.sections, info=header.common_info(),
                        x=Axis(name=x_name, unit=x_unit, values=axis), frame_position=acquisition_point(header))


@register_reader
class WSxMLithographyCurvesReader(FileReader):
    """"Lithography curves" (``.curves``): an image plus the curves measured on it.

    Layout (checked on real files of format version 5.0): a complete
    binary image (text header + data), then for each curve a header that
    starts with its type ("FZ curve file", no copyright line) and ends with
    ``[Header end]``, followed by the points as little-endian float64, curve
    after curve, each point as (x, y).  The image comes first in the result,
    the curves after it.
    """

    name = "Lithography curves"
    vendor = "WSxM"
    patterns = ("*.curves",)
    data_kind = "mixed"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return _sniff_wsxm(head, r"Lithography curves")

    def read(self, path: Path) -> list[SPMData]:
        path = Path(path)
        raw = path.read_bytes()
        header = WSxMHeader(raw)
        image_end = self._image_end(raw, header)
        image = _read_image(raw, header, path, self.name, payload=image_end - header.data_offset)
        datasets: list[SPMData] = [image]
        start = image_end
        while start < len(raw) and b"curve file" in raw[start:start + 40]:
            curve_header = WSxMHeader(raw[start:], type_line=0)
            points = [to_int(v) for k, v in curve_header.sections.get("Number of Points", {}).items()
                      if k.lower().startswith("number of points")]
            if not points:
                points = [to_int(curve_header.get("Number of points"))] * max(
                    1, to_int(curve_header.get("Number of lines"), 1))
            offset = start + curve_header.data_offset
            end = offset + 16 * sum(points)
            if min(points) <= 0 or end > len(raw):
                raise ReaderError("Curve data in .curves file is shorter than its header says")
            values = np.frombuffer(raw, "<f8", count=2 * sum(points), offset=offset)
            curves, k = [], 0
            for n in points:
                xy = values[2 * k:2 * (k + n)].reshape(n, 2)
                curves.append((xy[:, 0], xy[:, 1]))
                k += n
            curves = [(fill_to_length(x, max(points)), fill_to_length(y, max(points))) for x, y in curves]
            curve = _curve_dataset(curve_header, curves, path, self.name, name=f"{path.name} ({curve_header.file_type})")
            if curve.frame_position is not None:  # measured on the image of the file: its place on the sample
                u, v = curve.frame_position
                a = math.radians(image.angle)
                curve.position = (image.x_offset + u * math.cos(a) - v * math.sin(a),
                                  image.y_offset + u * math.sin(a) + v * math.cos(a))
            datasets.append(curve)
            start = end
        return datasets

    @staticmethod
    def _image_end(raw: bytes, header: WSxMHeader) -> int:
        rows = to_int(header.get("Number of rows"))
        cols = to_int(header.get("Number of columns"))
        type_name = (header.get("Image Data Type") or "short").strip().lower()
        for dtype in _DTYPES.get(type_name, []):
            end = header.data_offset + rows * cols * np.dtype(dtype).itemsize
            if b"curve file" in raw[end:end + 40] or end == len(raw):
                return end
        raise ReaderError("Curve section not found after the image")


@register_reader
class WSxMAsciiReader(FileReader):
    """Text exports: ASCII matrix and ASCII XYZ files (recognised by their first line)."""

    name = "ASCII image"
    vendor = "WSxM"
    patterns = ("*.txt", "*.xyz")
    data_kind = "image"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        first = b"\n".join(head.splitlines()[:2])
        return 100 if (b"WSxM ASCII Matrix file" in first or b"WSxM ASCII XYZ file" in first) else 0

    def read(self, path: Path) -> list[ImageData]:
        path = Path(path)
        lines = path.read_bytes().decode("latin-1").splitlines()
        header = {}
        for line in lines[:50]:
            if ":" in line and not line[:1].isdigit() and not line.startswith("-"):
                key, value = line.split(":", 1)
                header[key.strip()] = value.strip()
        rows = numeric_rows(lines)
        if not rows:
            raise ReaderError("No data found")
        if any("XYZ" in line for line in lines[:2]):
            return [self._xyz(path, lines, np.array(rows, dtype=float), header)]
        data = np.array([r for r in rows if len(r) == len(rows[-1])], dtype=float)
        data = data[::-1, ::-1]  # rows ascending in Y, columns descending in X
        x_size, xy_unit = parse_quantity(header.get("X Amplitude", "1"))
        y_size, _ = parse_quantity(header.get("Y Amplitude", "1"))
        z_text = header.get("Z Amplitude", "1")
        unit_text = re.sub(r"^[-+0-9.eE\s]+", "", z_text)
        z_factor, z_unit = parse_unit(unit_text)
        channel = Channel(name="Z", unit=z_unit or "a.u.", data=data * z_factor)
        return [ImageData(name=path.name, source_path=path, source_format=self.name,
                          channels=[channel], metadata=header, x_size=x_size, y_size=y_size,
                          xy_unit=xy_unit)]

    def _xyz(self, path: Path, lines: list[str], table: np.ndarray, header: dict) -> ImageData:
        units = re.findall(r"\[(.*?)\]", next((line for line in lines[:5] if "[" in line), ""))
        units = (units + ["", "", ""])[:3]
        factors = [parse_unit(u) for u in units]
        x = np.unique(table[:, 0])
        y = np.unique(table[:, 1])
        if x.size * y.size != table.shape[0]:
            raise ReaderError("XYZ data are not on a regular grid")
        z = table[:, 2].reshape(y.size, x.size)[::-1, :]  # first row = largest y
        return ImageData(name=path.name, source_path=path, source_format=self.name,
                         channels=[Channel(name="Z", unit=factors[2][1] or "a.u.",
                                           data=z * factors[2][0])],
                         metadata=header, x_size=float(np.ptp(x)) * factors[0][0],
                         y_size=float(np.ptp(y)) * factors[1][0], xy_unit=factors[0][1] or "a.u.")


def _stored_unit(text: str | None) -> tuple[float, str]:
    """(factor to SI, SI unit) of float data stored in the unit of an amplitude such as "92.66 pA"."""
    unit_text = re.sub(r"^[-+0-9.eE\s]+", "", text or "").strip()
    return parse_unit(unit_text) if unit_text else (1.0, "")


@register_reader
class WSxMSpectroscopyImagingReader(FileReader):
    """Grid and line spectroscopy ("Spectroscopy Imaging Image file", ``.gsi``: ``.3ds`` grids and lines
    converted to this format, e.g. in sessions).

    Layout (checked on 11 files of two sessions of format version 5.0): the text header, then the
    topography — rows × columns values in the unit of ``Z Amplitude`` — then one map per point of the
    ramp ("Image 000", "Image 001"... of ``[Spectroscopy images ramp value list]``, e.g. the bias), each
    rows × columns values in the unit of ``Spectroscopy Amplitude``; ``Image Data Type`` gives the type
    (double).  As the images of this format, the maps are stored rotated by 180°.  Checked against curves
    extracted from them by other software: the 49 curves of a 7 × 7 grid ("Curve from GS…cur") are the stored
    spectra; the 60 curves of a profile along a line ("Curves from profile LS…cur") are the stored spectra in
    reverse order, and the distance × bias image of that line ("3dModes from LS…") matches with the
    rotation.  A line (1 row) gets tip positions along it (:func:`line_positions`: from the extents ``X / Y
    Amplitude`` and the ``Angle``, about ``X/Y Offset``) — for the distance axis of the line window and to
    localize it on an image.
    """

    name = "Spectroscopy imaging"
    vendor = "WSxM"
    patterns = ("*.gsi",)
    data_kind = "grid"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return _sniff_wsxm(head, r"^Spectroscopy Imaging Image file")

    def read(self, path: Path) -> list[GridData]:
        path = Path(path)
        raw = path.read_bytes()
        header = WSxMHeader(raw)
        rows, cols = to_int(header.get("Number of rows")), to_int(header.get("Number of columns"))
        npts = to_int(header.get("Number of points per ramp"))
        if min(rows, cols, npts) <= 0:
            raise ReaderError("Incomplete header (rows / columns / points per ramp)")
        type_name = (header.get("Image Data Type") or "double").strip().lower()
        if type_name not in ("double", "float", "simple"):
            raise ReaderError(f"Spectroscopy imaging data of type '{type_name}' are not supported; "
                              "please report this file")
        dtype = _DTYPES[type_name][0]
        per_layer = rows * cols
        n_values = (len(raw) - header.data_offset) // np.dtype(dtype).itemsize
        if n_values >= per_layer * (npts + 1):
            has_topography = True
        elif n_values == per_layer * npts:
            has_topography = False
        else:
            raise ReaderError(f"The data ({n_values} values) are shorter than the header says "
                              f"({rows} × {cols} × {npts} points)")
        values = np.frombuffer(raw, dtype, count=per_layer * (npts + has_topography),
                               offset=header.data_offset).astype(float)
        start = per_layer if has_topography else 0
        factor, unit = _stored_unit(header.get("Spectroscopy Amplitude"))
        cube = values[start:].reshape(npts, rows, cols).transpose(1, 2, 0)[::-1, ::-1, :] * factor

        section = next((s for s in header.sections if "ramp value list" in s.lower()), None)
        ramp = [parse_quantity(v) for v in header.sections[section].values()] if section else []
        name = header.get("Output channel") or "Ramp"
        if len(ramp) == npts and all(math.isfinite(v) for v, _ in ramp):
            sweep = Axis(name=name, unit=ramp[0][1], values=np.array([v for v, _ in ramp]))
        else:
            sweep = Axis(name="Point", unit="", values=np.arange(npts, dtype=float))
        x_size, xy_unit = header.quantity("X Amplitude")
        y_size, _ = header.quantity("Y Amplitude")
        x_off, y_off = frame_offset(header)
        angle = frame_angle(header)
        x_size = x_size if math.isfinite(x_size) else float(cols)
        y_size = y_size if math.isfinite(y_size) else x_size
        channel = Channel(name=header.get("Acquisition channel") or "Signal", unit=unit or "a.u.", data=cube,
                          meta={"conversion": f"raw * {factor:g}"})
        parameters, topography = [], None
        if has_topography:
            z_factor, z_unit = _stored_unit(header.get("Z Amplitude"))
            topo = values[:per_layer].reshape(rows, cols)[::-1, ::-1] * z_factor
            parameters.append(Channel(name="Z", unit=z_unit or "a.u.", data=topo))
            if rows > 1:
                topography = ImageData(name=f"{path.name} (Z)", source_path=path, source_format=self.name,
                                       channels=[Channel(name="Z", unit=z_unit or "a.u.", data=topo)],
                                       x_size=x_size, y_size=y_size, x_offset=x_off, y_offset=y_off,
                                       angle=angle, xy_unit=xy_unit or "m")
        positions = line_positions(x_size, y_size, x_off, y_off, angle, cols) if rows == 1 and cols > 1 else None
        return [GridData(name=path.name, source_path=path, source_format=self.name, channels=[channel],
                         metadata=header.sections, info=header.common_info(), sweep=sweep,
                         x_size=x_size, y_size=y_size, x_offset=x_off, y_offset=y_off, angle=angle,
                         xy_unit=xy_unit or "m", parameters=parameters, topography=topography,
                         positions=positions)]


@register_reader
class WSxMCitsReader(FileReader):
    """CITS with a text header ('CITS Image file').

    EXPERIMENTAL: no specification or sample file was available.  The layout
    is inferred from the header keys of the format ("Number of points per IV",
    "Current images bias list") and validated against the file size; the
    reader refuses files that do not match instead of guessing silently.
    """

    name = "CITS (experimental)"
    vendor = "WSxM"
    patterns = ("*.cits",)
    data_kind = "grid"
    experimental = True

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return _sniff_wsxm(head, r"CITS")

    def read(self, path: Path) -> list[GridData]:
        path = Path(path)
        raw = path.read_bytes()
        header = WSxMHeader(raw)
        rows = to_int(header.get("Number of rows"))
        cols = to_int(header.get("Number of columns"))
        npts = to_int(header.get("Number of points per IV"))
        if min(rows, cols, npts) <= 0:
            raise ReaderError("Incomplete CITS header (rows/columns/points per IV)")
        type_name = (header.get("Image Data Type") or "short").strip().lower()
        dtype = _DTYPES.get(type_name, ["<i2"])[0]
        n_values = (len(raw) - header.data_offset) // np.dtype(dtype).itemsize
        per_layer = rows * cols
        if n_values == per_layer * (npts + 1):
            has_topography = True
        elif n_values == per_layer * npts:
            has_topography = False
        else:
            raise ReaderError("CITS data size does not match the header; "
                              "please report this file so the reader can be extended")
        values = np.frombuffer(raw, dtype, count=n_values, offset=header.data_offset).astype(float)
        start = per_layer if has_topography else 0
        cube = values[start:].reshape(npts, rows, cols).transpose(1, 2, 0)[::-1, ::-1, :]

        bias = []
        section = next((s for s in header.sections if "bias list" in s.lower()), None)
        if section:
            bias = [parse_quantity(v)[0] for v in header.sections[section].values()]
        sweep = (Axis(name="Bias", unit="V", values=np.array(bias[:npts]))
                 if len(bias) >= npts else Axis(name="Point", unit="", values=np.arange(npts, dtype=float)))
        x_size, xy_unit = header.quantity("X Amplitude")
        y_size, _ = header.quantity("Y Amplitude")
        grid = GridData(name=path.name, source_path=path, source_format=self.name,
                        channels=[Channel(name="Current", unit="a.u.", data=cube)],
                        metadata=header.sections, info=header.common_info(), sweep=sweep,
                        x_size=x_size, y_size=y_size if math.isfinite(y_size) else x_size,
                        xy_unit=xy_unit or "m")
        if has_topography:
            topo = values[:per_layer].reshape(rows, cols)[::-1, ::-1]
            grid.topography = ImageData(name=f"{path.name} (topography)", source_path=path,
                                        source_format=self.name,
                                        channels=[Channel(name="Topography", unit="a.u.", data=topo)],
                                        x_size=grid.x_size, y_size=grid.y_size, xy_unit=grid.xy_unit)
        return [grid]
