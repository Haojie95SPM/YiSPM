# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Heuristic Open: read any file whose layout the user describes.

The user gives (or lets the program suggest) the layout of the data — header
size, number of columns, rows and images, data type (integers, floats or
ASCII text), byte order and real sizes — in a :class:`RawLayout`.
:func:`read_raw` then returns an ordinary dataset (an image with one channel
per image, or curves) that the rest of the program handles like any file.

* Binary data: ``header_size`` bytes are skipped, then ``images × rows ×
  columns`` values follow (``image_gap`` bytes between two images).  Row 0
  is the top of the image (Invert Y when the file starts at the bottom).
* ASCII: ``header_size`` lines are skipped.  *Matrix*: one image row per line
  (several images one below the other); *XYZ*: three columns x, y, z on a
  grid; *Raw*: all numbers in reading order, like binary data.
* Curves: binary and raw values are ``rows × images`` curves of ``columns``
  points; in an ASCII matrix every column is a curve (the first one is X
  when ``first_column_x``).

The ``suggest_*`` functions guess the layout from the content (see
:func:`suggest_all`).  They are heuristics: the dialog shows a preview so the
user can check and correct them.
"""

from __future__ import annotations

import dataclasses
import functools
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..core.data import Axis, Channel, ImageData, SPMData, SpectrumData
from ..core.units import parse_unit
from .registry import ReaderError

DATA_TYPES = {"int8": 1, "int16": 2, "int32": 4, "float32": 4, "float64": 8, "ascii": 0}
ASCII_MODES = ("matrix", "xyz", "raw")
SOURCE_FORMAT = "Heuristic open"
_SAMPLE_BYTES = 1 << 20  # data looked at by the suggestions
_MAX_HEADER_LINES = 500  # header lines kept in the dataset (Info tab)


@dataclass
class RawLayout:
    """How the data are stored in a file (the settings of the Heuristic Open window)."""

    kind: str = "image"           # "image" or "curve"
    data_type: str = "int16"      # a key of DATA_TYPES
    ascii_mode: str = "matrix"    # one of ASCII_MODES (ASCII files)
    header_size: int = 0          # bytes (binary) or lines (ASCII) before the data
    columns: int = 256
    rows: int = 256
    images: int = 1
    unsigned: bool = False
    big_endian: bool = False
    invert_x: bool = False
    invert_y: bool = False
    x_amplitude: float = 1000.0
    x_unit: str = "nm"
    y_amplitude: float = 1000.0
    y_unit: str = "nm"
    use_z: bool = True            # False: raw values, unit "a.u."
    z_amplitude: float = 1000.0
    z_unit: str = "nm"
    z_mode: str = "range"         # "range": values from 0 to Z amplitude; "factor": value × Z amplitude
    # advanced
    image_gap: int = 0            # bytes between two images (binary)
    decimal_comma: bool = False   # ASCII numbers written as 1,5
    first_column_x: bool = True   # ASCII curves: the first column holds X
    signal_name: str = "Z"

    @property
    def is_ascii(self) -> bool:
        return self.data_type == "ascii"

    @property
    def item_size(self) -> int:
        return DATA_TYPES[self.data_type]

    def dtype(self) -> np.dtype:
        kind = "f" if self.data_type.startswith("float") else ("u" if self.unsigned else "i")
        return np.dtype(f"{'>' if self.big_endian else '<'}{kind}{self.item_size}")

    def values_needed(self) -> int:
        return self.columns * self.rows * self.images

    def bytes_needed(self) -> int:
        """Header + data (binary files)."""
        return self.header_size + self.values_needed() * self.item_size + self.image_gap * (self.images - 1)

    def to_dict(self) -> dict:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, values: dict) -> "RawLayout":
        """Rebuild from :meth:`to_dict` (unknown keys ignored, missing ones default)."""
        layout = cls()
        for f in dataclasses.fields(cls):
            if f.name in values:
                default = getattr(layout, f.name)
                try:
                    value = type(default)(values[f.name]) if not isinstance(default, bool) \
                        else values[f.name] in (True, "true", "True", 1, "1")
                except (TypeError, ValueError):
                    continue
                setattr(layout, f.name, value)
        if layout.data_type not in DATA_TYPES:
            layout.data_type = "int16"
        return layout

    def describe(self) -> str:
        """E.g. "int16 big endian, 256 × 256, header 1024 bytes"."""
        if self.is_ascii:
            what = f"ASCII {self.ascii_mode}"
            header = f"{self.header_size} header line(s)"
        else:
            what = ("u" if self.unsigned and not self.data_type.startswith("float") else "") + self.data_type
            what += " big endian" if self.big_endian and self.item_size > 1 else ""
            header = f"header {self.header_size} bytes"
        images = f" × {self.images}" if self.images > 1 else ""
        return f"{what}, {self.columns} × {self.rows}{images} ({self.kind}), {header}"


# ------------------------------------------------------------------ reading
def file_size(path: str | Path) -> int:
    return Path(path).stat().st_size


def looks_like_text(data: bytes) -> bool:
    """True for text (no NUL bytes, at least 97 % printable or line breaks)."""
    if not data or b"\x00" in data:
        return False
    a = np.frombuffer(data, np.uint8)
    text = (a >= 32) | (a == 9) | (a == 10) | (a == 13)
    return bool(text.mean() >= 0.97)


def is_text_file(path: str | Path) -> bool:
    """A text file: its beginning and its end are text."""
    path = Path(path)
    with path.open("rb") as f:
        head = f.read(8192)
        size = f.seek(0, 2)
        f.seek(max(0, size - 8192))
        tail = f.read()
    return looks_like_text(head) and looks_like_text(tail)


def text_header_end(path: str | Path) -> int:
    """Length of the text at the start of a binary file (0 if it starts with binary data)."""
    with Path(path).open("rb") as f:
        head = f.read(_SAMPLE_BYTES)
    a = np.frombuffer(head, np.uint8)
    text = (a >= 32) | (a == 9) | (a == 10) | (a == 13)
    if a.size == 0 or not text[: min(64, a.size)].all():
        return 0
    bad = np.flatnonzero(~text)
    return int(bad[0]) if bad.size else len(head)


def _numbers(line: str, decimal_comma: bool) -> list[float] | None:
    """The numbers of a text line, or None if it is not a line of numbers."""
    text = line.strip()
    if not text:
        return None
    text = text.replace(";", " ").replace("\t", " ")
    text = text.replace(",", ".") if decimal_comma else text.replace(",", " ")
    try:
        return [float(token) for token in text.split()]
    except ValueError:
        return None


@functools.lru_cache(maxsize=4)
def _text_lines(path: str, mtime_ns: int, size: int) -> tuple[str, ...]:
    return tuple(Path(path).read_bytes().decode("utf-8", errors="replace").splitlines())


def text_lines(path: str | Path) -> tuple[str, ...]:
    """Lines of a text file (cached: the dialog reads the file again at every change)."""
    stat = Path(path).stat()
    return _text_lines(str(path), stat.st_mtime_ns, stat.st_size)


@functools.lru_cache(maxsize=4)
def _ascii_rows(path: str, mtime_ns: int, size: int, header_lines: int, decimal_comma: bool) -> tuple:
    rows = []
    for line in _text_lines(path, mtime_ns, size)[header_lines:]:
        values = _numbers(line, decimal_comma)
        if values:
            rows.append(np.array(values))
    return tuple(rows)


def ascii_rows(path: str | Path, layout: RawLayout) -> tuple[np.ndarray, ...]:
    """The lines of numbers after the header (other lines are skipped)."""
    stat = Path(path).stat()
    return _ascii_rows(str(path), stat.st_mtime_ns, stat.st_size, layout.header_size, layout.decimal_comma)


def _ascii_table(rows: tuple[np.ndarray, ...], columns: int, count: int) -> np.ndarray:
    """``count`` rows of ``columns`` values (longer rows are cut)."""
    usable = [r[:columns] for r in rows if len(r) >= columns]
    if len(usable) < count:
        raise ReaderError(f"The file has {len(usable)} rows of at least {columns} numbers; "
                          f"{count} are needed")
    return np.array(usable[:count], dtype=float)


def read_values(path: str | Path, layout: RawLayout) -> np.ndarray:
    """The ``images × rows × columns`` numbers of a binary file, or of an ASCII file read as Raw."""
    path = Path(path)
    n = layout.values_needed()
    if layout.is_ascii:
        rows = ascii_rows(path, layout)
        values = np.concatenate(rows) if rows else np.zeros(0)
        if values.size < n:
            raise ReaderError(f"The file holds {values.size} numbers after the header; {n} are needed")
        return values[:n].astype(float)
    if layout.header_size < 0 or layout.columns < 1 or layout.rows < 1 or layout.images < 1:
        raise ReaderError("The header size must be ≥ 0 and the numbers of columns, rows and images ≥ 1")
    size = file_size(path)
    if layout.bytes_needed() > size:
        raise ReaderError(f"The file is too short: {layout.bytes_needed():,} bytes are needed, "
                          f"it has {size:,}")
    per_image = layout.columns * layout.rows
    if layout.image_gap == 0:
        values = np.fromfile(path, dtype=layout.dtype(), count=n, offset=layout.header_size)
    else:
        step = per_image * layout.item_size + layout.image_gap
        values = np.concatenate([np.fromfile(path, dtype=layout.dtype(), count=per_image,
                                             offset=layout.header_size + k * step)
                                 for k in range(layout.images)])
    return values.astype(float)


def _unique(values: np.ndarray) -> np.ndarray:
    """Sorted distinct values, equal within 1e-6 of the range (XYZ grids written with rounding)."""
    span = float(np.ptp(values)) or 1.0
    keys = np.round((values - values.min()) / span * 1e6)
    _, first = np.unique(keys, return_index=True)
    return np.sort(values[first])


def xyz_grid(table: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
    """Distinct x and y values when the points of an x, y, z table lie on a grid."""
    if table.ndim != 2 or table.shape[1] < 3 or table.shape[0] < 4:
        return None
    ux, uy = _unique(table[:, 0]), _unique(table[:, 1])
    if len(ux) < 2 or len(uy) < 2 or not 0.9 * len(table) <= len(ux) * len(uy) <= 1.01 * len(table):
        return None
    return ux, uy


def _xyz_image(table: np.ndarray) -> tuple[np.ndarray, float, float]:
    """Image (top row = largest y) and frame size (pixel spans) of an x, y, z table."""
    grid = xyz_grid(table)
    if grid is None:
        raise ReaderError("The x, y values do not form a regular grid")
    ux, uy = grid
    nx, ny = len(ux), len(uy)
    ix = np.clip(np.rint((table[:, 0] - ux[0]) / (ux[-1] - ux[0]) * (nx - 1)).astype(int), 0, nx - 1)
    iy = np.clip(np.rint((table[:, 1] - uy[0]) / (uy[-1] - uy[0]) * (ny - 1)).astype(int), 0, ny - 1)
    image = np.full((ny, nx), np.nan)
    image[ny - 1 - iy, ix] = table[:, 2]
    width = (ux[-1] - ux[0]) * nx / (nx - 1)
    height = (uy[-1] - uy[0]) * ny / (ny - 1)
    return image, width, height


def _scaled(raw: np.ndarray, layout: RawLayout) -> tuple[np.ndarray, str]:
    """Raw values converted with the Z amplitude (one image or curve at a time)."""
    if not layout.use_z:
        return raw, "a.u."
    factor, unit = parse_unit(layout.z_unit)
    unit = unit or "a.u."
    if layout.z_mode == "factor":
        return raw * layout.z_amplitude * factor, unit
    finite = raw[np.isfinite(raw)]  # "range": the values go from 0 to the Z amplitude
    low = float(finite.min()) if finite.size else 0.0
    span = float(finite.max()) - low if finite.size else 0.0
    return ((raw - low) * (layout.z_amplitude * factor / span) if span > 0 else (raw - low) * factor), unit


def _header_text(path: Path, layout: RawLayout) -> dict[str, str]:
    """The text before the data, line by line (shown in the Info tab)."""
    if layout.is_ascii:
        lines = text_lines(path)[: layout.header_size]
    else:
        end = min(text_header_end(path), layout.header_size)
        if end <= 0:
            return {}
        with path.open("rb") as f:
            lines = f.read(end).decode("latin-1").splitlines()
    lines = [line for line in lines if line.strip()][:_MAX_HEADER_LINES]
    return {f"{k + 1:03d}": line for k, line in enumerate(lines)}


def read_raw(path: str | Path, layout: RawLayout) -> SPMData:
    """Read ``path`` as described by ``layout``: an image (one channel per image) or curves."""
    path = Path(path)
    metadata = {"Heuristic open": layout.to_dict()}
    header = _header_text(path, layout)
    if header:
        metadata["File header"] = header
    common = dict(name=path.name, source_path=path, source_format=SOURCE_FORMAT, metadata=metadata,
                  info={"Read as": layout.describe()})
    if layout.kind == "curve":
        return _read_curves(path, layout, common)
    return _read_images(path, layout, common)


def _read_images(path: Path, layout: RawLayout, common: dict) -> ImageData:
    x_factor, xy_unit = parse_unit(layout.x_unit)
    y_factor, _ = parse_unit(layout.y_unit)
    width, height = layout.x_amplitude * x_factor, layout.y_amplitude * y_factor
    if layout.is_ascii and layout.ascii_mode == "xyz":
        rows = ascii_rows(path, layout)
        table = _ascii_table(rows, 3, sum(1 for r in rows if len(r) >= 3))
        image, width, height = _xyz_image(table)
        stack = image[np.newaxis]
        width, height = width * x_factor, height * x_factor  # x and y columns in the X unit
    elif layout.is_ascii and layout.ascii_mode == "matrix":
        table = _ascii_table(ascii_rows(path, layout), layout.columns, layout.rows * layout.images)
        stack = table.reshape(layout.images, layout.rows, layout.columns)
    else:
        stack = read_values(path, layout).reshape(layout.images, layout.rows, layout.columns)
    if layout.invert_y:
        stack = stack[:, ::-1, :]
    if layout.invert_x:
        stack = stack[:, :, ::-1]
    channels = []
    for k, raw in enumerate(stack):
        data, unit = _scaled(np.ascontiguousarray(raw), layout)
        name = layout.signal_name or "Z"
        channels.append(Channel(name=f"{name} #{k + 1}" if len(stack) > 1 else name, unit=unit, data=data))
    if xy_unit in ("", "px") or not (width > 0 and height > 0):
        width = height = 0.0  # shown in pixels
        xy_unit = "px"
    return ImageData(**common, channels=channels, x_size=width, y_size=height, xy_unit=xy_unit)


def _read_curves(path: Path, layout: RawLayout, common: dict) -> SpectrumData:
    x_factor, x_unit = parse_unit(layout.x_unit)
    if layout.is_ascii and layout.ascii_mode == "xyz":
        raise ReaderError("XYZ files hold images: choose Image, or Matrix for curves")
    if layout.is_ascii and layout.ascii_mode == "matrix":
        table = _ascii_table(ascii_rows(path, layout), layout.columns, layout.rows)
        if layout.first_column_x and layout.columns >= 2:
            x, curves = table[:, 0] * x_factor, table[:, 1:].T
        else:
            x, curves = np.linspace(0.0, layout.x_amplitude * x_factor, layout.rows), table.T
    else:
        curves = read_values(path, layout).reshape(layout.rows * layout.images, layout.columns)
        x = np.linspace(0.0, layout.x_amplitude * x_factor, layout.columns)
    name = layout.signal_name or "Signal"
    channels = []
    for k, raw in enumerate(curves):
        data, unit = _scaled(np.ascontiguousarray(raw), layout)
        channels.append(Channel(name=f"{name} #{k + 1}" if len(curves) > 1 else name, unit=unit, data=data))
    return SpectrumData(**common, channels=channels, x=Axis(name="X", unit=x_unit or "a.u.", values=x))


# --------------------------------------------------------------- suggestions
_CANDIDATE_TYPES = [("int16", False), ("int16", True), ("float32", False), ("float32", True),
                    ("int32", False), ("int32", True), ("float64", False), ("float64", True),
                    ("int8", False)]


def _roughness(values: np.ndarray) -> float:
    """Mean step between neighbouring values relative to their spread: small for
    measured data (smooth rows), about 1/3 for noise, i.e. a wrong data type."""
    if values.size < 16:
        return math.inf
    low, high = np.percentile(values, [5, 95])
    spread = high - low
    if not spread > 0:
        return 0.5  # constant: no information
    steps = np.minimum(np.abs(np.diff(values)), spread)
    return float(steps.mean() / spread)


def _type_score(sample: bytes, data_type: str, big_endian: bool) -> float:
    layout = RawLayout(data_type=data_type, big_endian=big_endian)
    size = layout.item_size
    with np.errstate(all="ignore"):  # random bytes read as floats: NaN, overflows...
        values = np.frombuffer(sample[: len(sample) // size * size], dtype=layout.dtype()).astype(float)
    if data_type.startswith("float"):
        finite = np.isfinite(values)
        if values.size == 0 or finite.mean() < 0.99:
            return math.inf
        values = values[finite]
        magnitude = np.abs(values[values != 0])
        if magnitude.size and not 1e-30 < float(np.median(magnitude)) < 1e30:
            return math.inf  # integers or text read as floats give absurd exponents
    return _roughness(values)


def _data_sample(path: Path, start: int) -> bytes:
    """Up to 1 MB of data at the end of the file (data usually end the file)."""
    size = file_size(path)
    length = max(0, min(_SAMPLE_BYTES, size - start)) // 8 * 8
    with path.open("rb") as f:
        f.seek(size - length)
        return f.read(length)


def suggest_data_type(path: str | Path, layout: RawLayout) -> RawLayout:
    """Data type, byte order and sign: the interpretation that gives the smoothest values."""
    path = Path(path)
    if is_text_file(path):
        return dataclasses.replace(layout, data_type="ascii")
    start = layout.header_size if layout.header_size else text_header_end(path)
    sample = _data_sample(path, start)
    scores = [(_type_score(sample, t, be), t, be) for t, be in _CANDIDATE_TYPES]
    best = min(score for score, _, _ in scores)
    if not math.isfinite(best):
        return layout
    # The same data read with a larger type look nearly as smooth (e.g. int16 as int32):
    # among the good candidates, take the smallest type.
    good = [(DATA_TYPES[t], score, t, be) for score, t, be in scores if score <= best * 1.5 + 0.005]
    _, _, data_type, big_endian = min(good)
    layout = dataclasses.replace(layout, data_type=data_type, big_endian=big_endian and DATA_TYPES[data_type] > 1)
    if not data_type.startswith("float"):
        layout = dataclasses.replace(layout, unsigned=_prefers_unsigned(sample, layout))
    return layout


def _prefers_unsigned(sample: bytes, layout: RawLayout) -> bool:
    """Unsigned when the signed reading jumps across the type's range more often (wrap-around)."""
    size = layout.item_size
    data = sample[: len(sample) // size * size]
    half = 2.0 ** (8 * size - 1)
    jumps = []
    for unsigned in (False, True):
        values = np.frombuffer(data, dtype=dataclasses.replace(layout, unsigned=unsigned).dtype()).astype(float)
        jumps.append(int((np.abs(np.diff(values)) > half).sum()))
    return jumps[1] < jumps[0]


ROW_PERIOD_THRESHOLD = 0.08  # correlation above which a row width is trusted


def _row_correlation(values: np.ndarray) -> np.ndarray | None:
    """Correlation of the steps between neighbouring values with themselves ``lag`` values
    later.  Image rows resemble each other, so it peaks at lag = image width.  The spectrum is
    whitened (divided by its amplitude), so that smooth data do not correlate at every lag."""
    steps = np.diff(np.asarray(values[: 1 << 20], dtype=float))
    steps = steps[np.isfinite(steps)]
    if steps.size < 64 or not np.std(steps) > 0:
        return None
    typical = float(np.percentile(np.abs(steps), 75))
    if typical > 0:  # a few huge steps (e.g. at the edges of padding) must not dominate
        steps = np.clip(steps, -10 * typical, 10 * typical)
    steps = steps - steps.mean()
    n = steps.size
    spectrum = np.fft.rfft(steps, 2 * n)
    power = np.abs(spectrum) ** 2
    correlation = np.fft.irfft(power / np.sqrt(power + power.mean() * 1e-6))[:n]
    return correlation / correlation[0]


def _row_period(values: np.ndarray, total: int | None = None) -> tuple[int, float] | None:
    """(image width, correlation) found from the repetition of the rows;
    widths dividing ``total`` are preferred."""
    correlation = _row_correlation(values)
    if correlation is None:
        return None
    lags = np.arange(4, min(correlation.size // 2, 16384))
    if lags.size == 0:
        return None
    if total:
        dividing = lags[total % lags == 0]
        if dividing.size and correlation[dividing].max() > ROW_PERIOD_THRESHOLD:
            best = int(dividing[np.argmax(correlation[dividing])])
            return best, float(correlation[best])
    best = int(lags[np.argmax(correlation[lags])])
    return best, float(correlation[best])


def _ascii_header_lines(path: Path, decimal_comma: bool) -> int:
    """Lines before the first of 3 lines of numbers with the same count."""
    lines = text_lines(path)
    for k in range(len(lines)):
        first = _numbers(lines[k], decimal_comma)
        if not first:
            continue
        following = [_numbers(line, decimal_comma) for line in lines[k + 1:k + 3]]
        if all(f is not None and len(f) == len(first) for f in following):
            return k
    return 0


def suggest_header(path: str | Path, layout: RawLayout) -> RawLayout:
    """ASCII: the lines before the numbers.  Binary: the data are assumed to end the
    file (header = file size − data size), but not to overlap a text header."""
    path = Path(path)
    if layout.is_ascii:
        return dataclasses.replace(layout, header_size=_ascii_header_lines(path, layout.decimal_comma))
    text_end = text_header_end(path)
    data = layout.bytes_needed() - layout.header_size
    header = file_size(path) - data
    return dataclasses.replace(layout, header_size=header if header >= text_end else text_end)


def _values_available(path: Path, layout: RawLayout) -> int:
    if layout.is_ascii:
        rows = ascii_rows(path, layout)
        return int(sum(len(r) for r in rows))
    gaps = layout.image_gap * (layout.images - 1)
    return max(0, (file_size(path) - layout.header_size - gaps) // layout.item_size)


def suggest_size(path: str | Path, layout: RawLayout) -> RawLayout:
    """Columns and rows of one image (or of the curves) from the data after the header."""
    path = Path(path)
    if layout.is_ascii and layout.ascii_mode == "xyz":
        rows = ascii_rows(path, layout)
        table = np.array([r[:3] for r in rows if len(r) >= 3])
        grid = xyz_grid(table) if table.size else None
        if grid is not None:
            return dataclasses.replace(layout, columns=len(grid[0]), rows=len(grid[1]), images=1)
        return layout
    if layout.is_ascii and layout.ascii_mode == "matrix":
        rows = ascii_rows(path, layout)
        if not rows:
            return layout
        lengths = np.array([len(r) for r in rows])
        columns = int(np.bincount(lengths).argmax())
        count = int((lengths >= columns).sum())
        if layout.kind == "curve":
            return dataclasses.replace(layout, columns=columns, rows=count, images=1)
        return dataclasses.replace(layout, columns=columns, rows=max(1, count // max(layout.images, 1)))
    per_image = _values_available(path, layout) // max(layout.images, 1)
    if per_image < 1:
        return layout
    if layout.kind == "curve":
        return dataclasses.replace(layout, columns=per_image, rows=1)
    side = math.isqrt(per_image)
    sample = read_values(path, dataclasses.replace(layout, columns=min(per_image, 1 << 20), rows=1, images=1))
    period = _row_period(sample, per_image)
    if side * side == per_image and (period is None or period[0] == side or not _clearly_better(sample, period, side)):
        return dataclasses.replace(layout, columns=side, rows=side)
    width = period[0] if period and period[1] > ROW_PERIOD_THRESHOLD else side
    return dataclasses.replace(layout, columns=width, rows=max(1, per_image // width))


def _clearly_better(sample: np.ndarray, period: tuple[int, float], side: int) -> bool:
    """The rows repeat much more clearly every ``period`` values than every ``side`` values."""
    correlation = _row_correlation(sample)
    if correlation is None or side >= correlation.size:
        return False
    return period[1] > ROW_PERIOD_THRESHOLD and period[1] > 2 * max(float(correlation[side]), 0.0)


def suggest_images(path: str | Path, layout: RawLayout) -> RawLayout:
    """As many images as the data after the header hold."""
    path = Path(path)
    if layout.is_ascii and layout.ascii_mode == "xyz":
        return dataclasses.replace(layout, images=1)
    if layout.is_ascii and layout.ascii_mode == "matrix":
        count = sum(1 for r in ascii_rows(path, layout) if len(r) >= layout.columns)
        per = layout.rows if layout.kind == "image" else count
        return dataclasses.replace(layout, images=max(1, count // max(per, 1)))
    per_image = layout.columns * layout.rows
    available = _values_available(path, dataclasses.replace(layout, images=1, image_gap=0))
    if layout.image_gap and not layout.is_ascii:
        step = per_image * layout.item_size + layout.image_gap
        count = (file_size(path) - layout.header_size + layout.image_gap) // step
    else:
        count = available // max(per_image, 1)
    return dataclasses.replace(layout, images=max(1, int(count)))


def _square_stack(available_bytes: int, item_size: int) -> tuple[int, int, int] | None:
    """(side, images, bytes left before the data) of square images filling the end of the data
    best: the fewest bytes left, then the fewest images."""
    best = None
    values = available_bytes // item_size
    for images in range(1, 65):
        side = math.isqrt(values // images)
        if side < 8:
            break
        left = available_bytes - images * side * side * item_size
        if best is None or (left, images) < (best[2], best[1]):
            best = (side, images, left)
    if best is None or best[2] > max(4096, 0.02 * available_bytes):
        return None
    return best


def suggest_all(path: str | Path, layout: RawLayout | None = None, keep_header: bool = False) -> RawLayout:
    """Guess the whole layout: text or binary, data type, header, size, images and kind.

    ``keep_header``: the header size is fixed (the "Fixed" box of the window).
    """
    path = Path(path)
    layout = dataclasses.replace(layout or RawLayout(), image_gap=0)
    if is_text_file(path):
        return _suggest_ascii(path, dataclasses.replace(layout, data_type="ascii"), keep_header)
    if not keep_header:
        layout = dataclasses.replace(layout, header_size=text_header_end(path))
    layout = suggest_data_type(path, layout)
    if layout.is_ascii:  # cannot happen for a binary file; kept for safety
        return layout
    size, item = file_size(path), layout.item_size
    values = max(0, size - layout.header_size) // item
    if values < 1:
        return layout
    # The data are assumed to end the file: look at the last values for the row width.
    count = min(values, 1 << 20)
    with np.errstate(all="ignore"):
        sample = np.fromfile(path, dtype=layout.dtype(), count=count, offset=size - count * item).astype(float)
    period = _row_period(sample)
    if period is not None and period[1] > ROW_PERIOD_THRESHOLD:
        width = period[0]
        images = values // (width * width)
        if images >= 1 and values - images * width * width < width * width // 2:
            columns, rows = width, width  # square images, one after the other
        else:
            columns, rows, images = width, values // width, 1
    else:
        stack = _square_stack(values * item, item)
        side = math.isqrt(values)
        columns, rows, images = (stack[0], stack[0], stack[1]) if stack else (side, side, 1)
    layout = dataclasses.replace(layout, kind="image", columns=max(columns, 1), rows=max(rows, 1), images=images)
    if not keep_header:
        layout = dataclasses.replace(layout, header_size=size - layout.values_needed() * item)
    return layout


def _suggest_ascii(path: Path, layout: RawLayout, keep_header: bool) -> RawLayout:
    if not keep_header:
        layout = dataclasses.replace(layout, header_size=_ascii_header_lines(path, layout.decimal_comma))
    rows = ascii_rows(path, layout)
    if not rows:
        return layout
    lengths = np.array([len(r) for r in rows])
    columns = int(np.bincount(lengths).argmax())
    if columns == 3:
        table = np.array([r[:3] for r in rows if len(r) >= 3])
        grid = xyz_grid(table)
        if grid is not None:
            return dataclasses.replace(layout, kind="image", ascii_mode="xyz", columns=len(grid[0]),
                                       rows=len(grid[1]), images=1)
    count = int((lengths >= columns).sum())
    if columns == 1:  # one number per line: a sequence
        layout = dataclasses.replace(layout, ascii_mode="raw", images=1)
        side = math.isqrt(count)
        if side * side == count and side >= 8:
            return dataclasses.replace(layout, kind="image", columns=side, rows=side)
        return dataclasses.replace(layout, kind="curve", columns=count, rows=1)
    layout = dataclasses.replace(layout, ascii_mode="matrix", columns=columns, images=1)
    if columns <= 8 and count >= 4 * columns:  # a few long columns: curves
        return dataclasses.replace(layout, kind="curve", rows=count, first_column_x=True)
    return dataclasses.replace(layout, kind="image", rows=count)
