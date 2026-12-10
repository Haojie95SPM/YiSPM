# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""A text parameter file (``.par``) and one data file per channel.

The ``.par`` file has "key : value ;comment" lines (a comment ``;[nm]`` gives the value's unit) and, for each
channel, a block of indented lines:

* **Topographic Channel** (an image): direction (Forward / Backward), lowest and highest raw value, lowest and
  highest physical value, resolution, unit, file name, display name.  Its file (``.tf0``, ``.tb0``, ``.tf1``...:
  forward / backward, then the channel's number) holds ``xres × yres`` big-endian int16 values; physical value =
  raw × (highest − lowest physical) / (highest − lowest raw), i.e. raw × resolution.  **The first stored row is
  the bottom one** (checked on zooms matched with the larger scans they were taken in: rows flipped here);
  backward images are stored left to right like the forward ones (they overlay as stored).
* **Spectroscopy Channel**: the swept parameter (V, Z, I), direction, raw and physical ranges, resolution, unit,
  number of points, start, end, increment, acquisition and delay times, feedback, file name, display name.
  ``.cs0``... files are text ("single point spectroscopy"): the number of curves, their places (nm from the
  frame's bottom-left corner) between ``BEGIN COORD`` / ``END COORD``, then each curve between ``BEGIN n`` /
  ``END n`` as lines "parameter, raw value" (physical value = raw × resolution).  ``.sf0`` / ``.sb0``...
  (forward / backward) hold spectra measured on a grid during the scan: big-endian int16, one map per point of
  the sweep (*Spectroscopy Points in X* × *Lines in Y*, every *Grid Value* pixels, bottom row first), physical
  value = raw × q + (lowest physical − q × lowest raw) with q as for images.

Sizes and offsets (the frame's centre) are in nm, the scan angle in degrees.  A data file shorter than the
image (a scan stopped early) leaves its missing rows without data.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np

from ...core.data import Axis, Channel, GridData, ImageData, SpectrumData
from ...core.units import parse_quantity, parse_unit
from .._common import fill_to_length, floats, to_float, to_int
from ..registry import FileReader, ReaderError, register_reader

MAGIC = b"Omicron SPM Control"
TOPOGRAPHIC_FIELDS = ("direction", "min_raw", "max_raw", "min_phys", "max_phys", "resolution", "unit", "file",
                      "display")
SPECTROSCOPY_FIELDS = ("parameter", "direction", "min_raw", "max_raw", "min_phys", "max_phys", "resolution", "unit",
                       "points", "start", "end", "increment", "acquisition_time", "delay_time", "feedback", "file",
                       "display")
#: the unit of a swept parameter
PARAMETER_UNITS = {"V": "V", "E": "V", "Z": "nm", "I": "nA"}
NM = 1e-9


def parse_par(text: str) -> tuple[dict[str, str], list[dict[str, str]]]:
    """The header's fields ("value unit" when a ``;[unit]`` comment gives the unit; a field continued on indented
    lines, e.g. *V Parameter*, as "value (comment), value (comment)...") and the channel blocks: dicts of
    :data:`TOPOGRAPHIC_FIELDS` or :data:`SPECTROSCOPY_FIELDS` with "kind" ("topographic" / "spectroscopy") and
    "channel"."""
    header: dict[str, str] = {}
    blocks: list[dict[str, str]] = []
    block: dict | None = None
    values: list[str] = []
    key = None
    for line in text.splitlines():
        if not line.strip() or line.startswith(";"):
            block, key = None, None  # a blank or comment line ends a block
            continue
        value, _, comment = line.partition(";")
        if line[0].isspace():  # a line of the block or field above
            if block is not None:
                values.append(value.strip())
            elif key is not None:
                part = f"{value.strip()} ({comment.strip()})" if comment.strip() else value.strip()
                header[key] = ", ".join(p for p in (header[key], part) if p)
            continue
        name, colon, value = value.partition(":")
        if not colon:
            continue
        name, value = name.strip(), value.strip()
        if name in ("Topographic Channel", "Spectroscopy Channel"):
            values = []
            block = {"kind": name.split()[0].lower(), "channel": value, "_values": values}
            blocks.append(block)
            key = None
            continue
        block = None
        unit = re.match(r"\s*\[([^\]]*)\]", comment)
        header[name] = f"{value} {unit.group(1)}" if unit and value else value
        key = name
    for block in blocks:
        names = TOPOGRAPHIC_FIELDS if block["kind"] == "topographic" else SPECTROSCOPY_FIELDS
        block.update(zip(names, block.pop("_values")))
    return header, blocks


def _data_file(par: Path, name: str) -> Path | None:
    """The file ``name`` next to the parameter file, whatever the case of its letters."""
    if not name:
        return None
    exact = par.parent / Path(name).name
    if exact.is_file():
        return exact
    wanted = Path(name).name.lower()
    return next((p for p in par.parent.iterdir() if p.name.lower() == wanted and p.is_file()), None)


def _q(block: dict[str, str]) -> float:
    """Physical value per raw unit."""
    raw = to_float(block.get("max_raw")) - to_float(block.get("min_raw"))
    phys = to_float(block.get("max_phys")) - to_float(block.get("min_phys"))
    q = phys / raw if raw and math.isfinite(raw) and math.isfinite(phys) else math.nan
    return q if math.isfinite(q) and q else to_float(block.get("resolution"), 1.0)


def _direction(block: dict[str, str]) -> str:
    text = block.get("direction", "").lower()
    return "forward" if text.startswith("forw") else "backward" if text.startswith("back") else ""


def _date(text: str) -> str:
    """"03.07.13 17:00" -> "03/07/2013 17:00"."""
    match = re.match(r"\s*(\d{1,2})\.(\d{1,2})\.(\d{2,4})\s*(.*)", text or "")
    if not match:
        return (text or "").strip()
    day, month, year, rest = match.groups()
    year = int(year) + (0 if len(year) == 4 else 1900 if int(year) >= 80 else 2000)
    return f"{int(day):02d}/{int(month):02d}/{year} {rest}".strip()


class _Frame:
    """The scan frame: size, centre, angle (from the header) and its pixels."""

    def __init__(self, header: dict[str, str]):
        self.xres, self.yres = to_int(header.get("Image Size in X")), to_int(header.get("Image Size in Y"))
        if self.xres <= 0 or self.yres <= 0:
            raise ReaderError("No image size in the parameter file")
        self.width = abs(to_float(header.get("Field X Size in nm"), 1.0)) * NM or NM
        self.height = abs(to_float(header.get("Field Y Size in nm"), 1.0)) * NM or NM
        self.centre = (to_float(header.get("X Offset"), 0.0) * NM, to_float(header.get("Y Offset"), 0.0) * NM)
        self.angle = to_float(header.get("Scan Angle"), 0.0)

    def place(self, x: np.ndarray | float, y: np.ndarray | float) -> tuple:
        """Scanner X, Y (m) of points at ``x``, ``y`` (m) from the frame's bottom-left corner."""
        a = math.radians(self.angle)
        u, v = np.asarray(x) - self.width / 2, np.asarray(y) - self.height / 2
        return (self.centre[0] + u * math.cos(a) - v * math.sin(a),
                self.centre[1] + u * math.sin(a) + v * math.cos(a))


@register_reader
class ScalaReader(FileReader):
    name = "Parameter file with data files"
    vendor = "Omicron SCALA"
    patterns = ("*.par",)
    data_kind = "mixed"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 100 if head[:1] == b";" and MAGIC in head[:300] else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        header, blocks = parse_par(path.read_bytes().decode("latin-1"))
        frame = _Frame(header)
        info = self._info(header)
        metadata = {"Header": header, "Channels": [dict(b) for b in blocks]}
        notes: list[str] = []
        image = self._image(path, frame, [b for b in blocks if b["kind"] == "topographic"], info, metadata, notes)
        datasets: list = [image] if image is not None else []
        spectra = [b for b in blocks if b["kind"] == "spectroscopy"]
        groups: dict[tuple, list[dict]] = {}
        for block in spectra:
            kind = "points" if Path(block.get("file", "")).suffix.lower().startswith(".cs") else "grid"
            groups.setdefault((kind, block.get("display") or block["channel"], block.get("parameter", "")),
                              []).append(block)
        for (kind, name, parameter), group in groups.items():
            try:
                if kind == "points":
                    dataset = self._points(path, frame, name, parameter, group, info, metadata)
                else:
                    dataset = self._grid(path, frame, header, name, parameter, group, info, metadata, image)
            except (OSError, ValueError, ReaderError) as exc:
                notes.append(f"{name}({parameter}) spectroscopy not read: {exc}")
                continue
            if dataset is not None:
                datasets.append(dataset)
        if notes:
            for dataset in datasets:
                dataset.info["Note"] = "; ".join(notes)
        if not datasets:
            raise ReaderError("No data file of this parameter file was found"
                              + (f" ({'; '.join(notes)})" if notes else ""))
        return datasets

    # ------------------------------------------------------------------ images
    @staticmethod
    def _image(path: Path, frame: _Frame, blocks: list[dict], info: dict, metadata: dict,
               notes: list[str]) -> ImageData | None:
        channels = []
        n = frame.xres * frame.yres
        for block in blocks:
            file = _data_file(path, block.get("file", ""))
            if file is None:
                notes.append(f"{block.get('file') or block['channel']} missing")
                continue
            raw = file.read_bytes()
            values = np.frombuffer(raw, ">i2", count=min(len(raw) // 2, n)).astype(float)
            if values.size < n:  # a scan stopped early: the rows not stored stay without data
                notes.append(f"{file.name}: incomplete image ({values.size // frame.xres} of {frame.yres} lines)")
                values = fill_to_length(values, n)  # (a size of a damaged header refused: ReaderError)
            factor, unit = parse_unit(block.get("unit", ""))
            data = (values * _q(block) * factor).reshape(frame.yres, frame.xres)[::-1]  # first stored row: bottom
            channels.append(Channel(name=block.get("display") or block["channel"], unit=unit or "a.u.",
                                    data=data, direction=_direction(block),
                                    meta={"File": file.name, "conversion": f"raw × {_q(block):g} {block.get('unit', '')}"}))
        if not channels:
            return None
        _fix_current_ranges(channels, info, notes)
        return ImageData(name=path.name, source_path=path, source_format=ScalaReader.name, channels=channels,
                         metadata=metadata, info=dict(info), x_size=frame.width, y_size=frame.height,
                         x_offset=frame.centre[0], y_offset=frame.centre[1], angle=frame.angle)

    # ------------------------------------------------------- point spectroscopy
    @staticmethod
    def _points(path: Path, frame: _Frame, name: str, parameter: str, blocks: list[dict], info: dict,
                metadata: dict) -> SpectrumData | None:
        channels, axis = [], None
        x_factor, x_unit = parse_unit(PARAMETER_UNITS.get(parameter[:1].upper(), ""))
        positions = []
        for block in blocks:
            file = _data_file(path, block.get("file", ""))
            if file is None:
                continue
            coords, curves = _point_curves(file.read_bytes().decode("latin-1"))
            factor, unit = parse_unit(block.get("unit", ""))
            q = to_float(block.get("resolution"), 1.0)
            for k, (x, raw) in enumerate(curves):
                x = x * x_factor
                if axis is None:
                    axis = x
                place = None
                if k < len(coords):
                    px, py = frame.place(coords[k][0] * NM, coords[k][1] * NM)
                    place = (float(px), float(py))
                if len(positions) <= k:
                    positions.append(place)
                same = x.shape == axis.shape and np.allclose(x, axis)
                channels.append(Channel(name=f"{name} #{k + 1}", unit=unit or "a.u.", data=raw * q * factor,
                                        direction=_direction(block), x=None if same else x, position=place,
                                        meta={"Signal": name, "Curve": k + 1, "File": file.name}))
        if not channels:
            return None
        spectrum_info = dict(info)
        spectrum_info.update(ScalaReader._sweep_info(blocks[0], len(positions)))
        return SpectrumData(name=f"{path.stem} {name}({parameter})", source_path=path,
                            source_format=ScalaReader.name, channels=channels, metadata=metadata, info=spectrum_info,
                            x=Axis(name=parameter or "Parameter", unit=x_unit, values=axis),
                            position=next((p for p in positions if p is not None), None))

    # -------------------------------------------------------- grid spectroscopy
    @staticmethod
    def _grid(path: Path, frame: _Frame, header: dict, name: str, parameter: str, blocks: list[dict], info: dict,
              metadata: dict, image: ImageData | None) -> GridData | None:
        nx, ny = abs(to_int(header.get("Spectroscopy Points in X"))), abs(to_int(header.get("Spectroscopy Lines in Y")))
        step_x = abs(to_int(header.get("Spectroscopy Grid Value in X"), 1)) or 1
        step_y = abs(to_int(header.get("Spectroscopy Grid Value in Y"), 1)) or 1
        if nx <= 0 or ny <= 0:
            raise ReaderError("no spectroscopy grid size in the header")
        channels = []
        points = to_int(blocks[0].get("points"))
        for block in blocks:
            file = _data_file(path, block.get("file", ""))
            if file is None:
                continue
            n = to_int(block.get("points"))
            raw = file.read_bytes()
            if n <= 0 or len(raw) < 2 * nx * ny * n:
                raise ReaderError(f"{file.name} is shorter than {nx} × {ny} spectra of {n} points")
            q = _q(block)
            offset = to_float(block.get("min_phys"), 0.0) - q * to_float(block.get("min_raw"), 0.0)
            factor, unit = parse_unit(block.get("unit", ""))
            cube = np.frombuffer(raw, ">i2", count=nx * ny * n).astype(float).reshape(n, ny, nx)
            data = np.moveaxis((cube * q + offset) * factor, 0, 2)[::-1]  # [y, x, sweep], first stored row: bottom
            channels.append(Channel(name=name, unit=unit or "a.u.", data=data, direction=_direction(block),
                                    meta={"File": file.name}))
        if not channels:
            return None
        x_factor, x_unit = parse_unit(PARAMETER_UNITS.get(parameter[:1].upper(), ""))
        sweep = np.linspace(to_float(blocks[0].get("start"), 0.0), to_float(blocks[0].get("end"), 1.0), points)
        pixel_x, pixel_y = frame.width / frame.xres, frame.height / frame.yres
        cols, rows = np.meshgrid((np.arange(nx) * step_x + 0.5) * pixel_x, (np.arange(ny) * step_y + 0.5) * pixel_y)
        px, py = frame.place(cols, rows)
        positions = np.stack([px, py], axis=2)[::-1]
        width, height = nx * step_x * pixel_x, ny * step_y * pixel_y
        centre = frame.place(width / 2, height / 2)
        grid_info = dict(info)
        grid_info.update(ScalaReader._sweep_info(blocks[0], nx * ny))
        return GridData(name=f"{path.stem} {name}({parameter})", source_path=path, source_format=ScalaReader.name,
                        channels=channels, metadata=metadata, info=grid_info,
                        sweep=Axis(name=parameter or "Parameter", unit=x_unit, values=sweep * x_factor),
                        x_size=width, y_size=height, x_offset=float(centre[0]), y_offset=float(centre[1]),
                        angle=frame.angle, positions=positions, topography=image)

    # -------------------------------------------------------------------- info
    @staticmethod
    def _sweep_info(block: dict, curves: int) -> dict:
        info: dict = {"Spectra": curves, "Points": to_int(block.get("points"))}
        for label, key in (("Acquisition time per point", "acquisition_time"), ("Delay per point", "delay_time")):
            value = to_float(block.get(key))
            if math.isfinite(value):
                info[label] = (value, "s")
        if block.get("feedback"):
            info["Feedback"] = block["feedback"]
        return info

    @staticmethod
    def _info(header: dict[str, str]) -> dict:
        info: dict = {}
        if header.get("SPM Method"):
            info["Mode"] = header["SPM Method"]
        bias = parse_quantity(header.get("Gap Voltage", ""), "V")
        if math.isfinite(bias[0]):
            info["Bias"] = (bias[0], bias[1] or "V")
        if header.get("VGAP Contact"):
            info["Bias applied to"] = header["VGAP Contact"].lower()
        set_point = parse_quantity(header.get("Feedback Set", ""))
        if math.isfinite(set_point[0]):
            info["Set point"] = set_point
        speed = to_float(header.get("Scan Speed"))
        if math.isfinite(speed):
            info["Scan speed"] = (speed * NM, "m/s")
        if header.get("Date"):
            info["Date"] = _date(header["Date"])
        if header.get("Comment", "-") not in ("", "-"):
            info["Comment"] = header["Comment"]
        return info


def _fix_current_ranges(channels: list[Channel], info: dict, notes: list[str]) -> None:
    """A current image of a constant-current (STM) scan is the set point; some files give a current channel a range
    ten times too large or small (e.g. a backward current "0 … 50 nA" whose raw values are those of the forward
    "0 … 5 nA" one: ten times the set point).  Such a channel — its median 7 to 14 times the set point, or a
    7th to a 14th of it — is scaled by that power of ten, with a note."""
    set_point = info.get("Set point")
    if info.get("Mode", "").upper() != "STM" or not set_point or set_point[1] != "A" or not set_point[0]:
        return
    for channel in channels:
        if channel.unit != "A":
            continue
        ratio = float(np.nanmedian(np.abs(channel.data))) / abs(set_point[0])
        factor = 0.1 if 7 < ratio < 14 else 10.0 if 1 / 14 < ratio < 1 / 7 else None
        if factor is not None:
            channel.data = channel.data * factor
            text = (f"{channel.label}: the header's range gives {ratio:.1f} × the set point; "
                    f"values × {factor:g} (the range that matches the set point)")
            channel.meta["Range corrected"] = text
            notes.append(text)


def _point_curves(text: str) -> tuple[list[tuple[float, float]], list[tuple[np.ndarray, np.ndarray]]]:
    """The places (nm, from the frame's bottom-left corner) and the curves (parameter, raw values) of a single
    point spectroscopy file."""
    coords: list[tuple[float, float]] = []
    curves: list[tuple[np.ndarray, np.ndarray]] = []
    rows: list[list[float]] | None = None
    in_coords = False
    for line in text.splitlines():
        word = line.strip().upper()
        if word.startswith("BEGIN COORD"):
            in_coords = True
        elif word.startswith("END COORD"):
            in_coords = False
        elif word.startswith("BEGIN"):
            rows = []
        elif word.startswith("END"):
            if rows:
                table = np.array(rows, dtype=float)
                curves.append((table[:, 0], table[:, 1]))
            rows = None
        elif not word or word.startswith(";"):
            continue
        else:
            numbers = floats(line)
            if len(numbers) >= 2:
                if in_coords:
                    coords.append((numbers[0], numbers[1]))
                elif rows is not None:
                    rows.append(numbers[:2])
    return coords, curves
