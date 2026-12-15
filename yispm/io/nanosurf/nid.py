# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""AFM ``.nid`` files (and the older ``.ezd`` files of the same layout: :class:`NanosurfEzdReader`).

Layout, from the format's published open-source readers (MIT) and checked on example files
(``Real file examples``, see docs/FILE_FORMATS.md):

* A UTF-8 text header of INI sections, then ``#!`` and the binary data, which end with the file.
* ``[DataSet]`` lists the groups (``Gr<g>-Name``, the *frame*: "Scan forward", "Scan backward",
  "2nd scan forward/backward", "Spec forward/backward", "Spec fwd/bwd pause", "Spectrum
  FFT/Fit", "Frequency sweep (SHO)", and results of the acquisition software's analysis) and their channels
  ``Gr<g>-Ch<c>=DataSet-<g>:<c>`` (not every number is used).  The data blocks follow each other
  in that order: group by group, channel by channel.
* Each channel section gives ``Points`` × ``Lines``, ``SaveBits`` (16 or 32), ``SaveSign``,
  ``SaveOrder`` (Intel: little-endian) and three axes ``Dim0`` (X, or the swept signal),
  ``Dim1`` (Y) and ``Dim2`` (the values): ``Name``, ``Unit``, ``Min``, ``Range``.
  value = (raw + 2^(bits-1)) / 2^bits × Dim2Range + Dim2Min.
* Images: line 0 is the bottom one (Y = Dim1Min), whatever the scan direction; ``CurLine`` is
  the last line scanned (an "Up" scan ends at the top line, a "Down" scan at line 0).  The
  lines a stopped scan did not reach still hold the previous frame: they become NaN here.
* Spectroscopy: one curve per line.  Version-3 sections give each curve its own number of
  points and X range (``LineDim<i>Points``, ``LineDim<i>Min``, ``LineDim<i>Range``); the rest
  of the line is padding.  Both directions are stored with X increasing (the retract curve from
  its far end).  A map (``[DataSet\\SpecInfos\\SpecMapTable] Map0=xmin;xmax;ymin;ymax;nx;ny;…``)
  is measured in serpentine order from (xmin, ymin): the first row left to right, the next one
  right to left, and so on.
* Thermal tune and frequency sweeps: one curve against frequency.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ...core.data import Axis, Channel, GridData, ImageData, SpectrumData
from ...core.units import format_quantity, parse_quantity, parse_unit
from ..registry import FileReader, ReaderError, register_reader

DATA_MARK = b"#!"
# frame -> (direction, suffix of the channel name)
IMAGE_FRAMES = {"Scan forward": ("forward", ""), "Scan backward": ("backward", ""),
                "2nd scan forward": ("forward", " (2nd scan)"), "2nd scan backward": ("backward", " (2nd scan)")}
SPEC_FRAMES = {"Spec forward": "forward", "Spec backward": "backward"}
PAUSE_FRAMES = {"Spec fwd pause": "forward", "Spec bwd pause": "backward"}
SWEEP_FRAMES = {"Spectrum FFT": "", "Spectrum Fit": " fit", "Frequency sweep": "", "Frequency sweep SHO": " (SHO fit)"}
MAX_TEXT = 200  # longer header values (camera settings as XML...) are shortened in the Info tab
MAX_RESAMPLING = 4  # a common sweep axis has at most this many times the points of a curve


# ------------------------------------------------------------------ header
def parse_header(text: str) -> tuple[dict[str, dict[str, str]], list[tuple[str, str]]]:
    """``({section: {key: value}}, [(key, value)] of [DataSet-Info] in file order)``."""
    sections: dict[str, dict[str, str]] = {}
    info_pairs: list[tuple[str, str]] = []
    current, name = None, ""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            name = line[1:-1]
            current = sections.setdefault(name, {})
        elif current is not None and "=" in line:
            key, _, value = line.partition("=")
            current[key.strip()] = value.strip()
            if name == "DataSet-Info":
                info_pairs.append((key.strip(), value.strip()))
    return sections, info_pairs


_TYPED_RE = re.compile(r"^([DLBVS])\[(.*)\]\*\[(.*)\]$", re.S)


def typed_value(text: str):
    """A value of the Calibration / Parameters sections as shown in the Info tab:
    ``D[48]*[N/m]`` → (48.0, "N/m"), ``L[2]*[]`` → 2, ``B[1]*[]`` → True,
    ``V[2.5e-06,2.5e-06,0]*[m,m,m]`` → "2.5 µm, 2.5 µm, 0 m", ``S[text]*[]`` → "text"."""
    match = _TYPED_RE.match(text)
    if not match:
        return _short(text)
    kind, value, unit = match.groups()
    try:
        if kind == "D":
            return (float(value), _unit(unit)) if unit else float(value)
        if kind == "L":
            return int(float(value))
        if kind == "B":
            return value.strip() not in ("0", "", "false", "False")
        if kind == "V":
            values, units = value.split(","), unit.split(",")
            units += [""] * (len(values) - len(units))
            return ", ".join(format_quantity(float(v), _unit(u)) for v, u in zip(values, units))
    except ValueError:
        pass
    return _short(value)


def _short(text: str) -> str:
    return text if len(text) <= MAX_TEXT else f"{text[:MAX_TEXT]}… ({len(text)} characters)"


def _unit(unit: str) -> str:
    return "deg" if unit.strip() == "°" else unit.strip()


def _number(text: str | None, default: float = math.nan) -> float:
    try:
        return float(text)
    except (TypeError, ValueError):
        return default


def _quantity(text: str | None):
    """"600ms" → (0.6, "s"), "80 %" → (80.0, "%"), "-45 °" → (-45.0, "deg"), "40 °C" → (40.0, "°C"),
    "Dyn190Al" → None."""
    if not text:
        return None
    value, unit = parse_quantity(re.sub(r"°(?![CF])", " deg", text))
    return (value, unit) if math.isfinite(value) else None


class _Header:
    def __init__(self, raw: bytes):
        mark = raw.find(DATA_MARK)
        if mark < 0:
            raise ReaderError("No '#!' data mark: not a NID file (or a truncated one)")
        self.data_start = mark + len(DATA_MARK)
        try:
            text = raw[:mark].decode("utf-8")
        except UnicodeDecodeError:  # older software may write Latin-1
            text = raw[:mark].decode("latin-1")
        self.sections, self.info_pairs = parse_header(text)
        if "DataSet" not in self.sections:
            raise ReaderError("No [DataSet] section: not a NID file")

    def section(self, name: str) -> dict[str, str]:
        return self.sections.get(name, {})

    def channel_sections(self) -> list[str]:
        """The data blocks in file order (group, then channel), as the published readers take them."""
        dataset = self.section("DataSet")
        names = []
        for group in range(int(_number(dataset.get("GroupCount"), 0))):
            for channel in range(int(_number(dataset.get(f"Gr{group}-Count"), 0))):
                name = dataset.get(f"Gr{group}-Ch{channel}")
                if name is None:
                    continue
                if name not in self.sections:
                    raise ReaderError(f"The NID header lists {name} but has no such section")
                names.append(name)
        return names

    def info_value(self, *keys: str) -> str | None:
        """First value of any of ``keys`` in [DataSet-Info] ("Setpoint" / "Set point"...)."""
        for key in keys:
            for k, v in self.info_pairs:
                if k == key and v:
                    return v
        return None

    def info_groups(self) -> dict[str, dict[str, str]]:
        """[DataSet-Info] by its "-- Scan --", "-- Approach --"... separators (Info tab)."""
        groups: dict[str, dict[str, str]] = {}
        current = groups.setdefault("Info", {})
        for key, value in self.info_pairs:
            match = re.match(r"^--\s*(.*?)\s*--$", key)
            if match:
                current = groups.setdefault(match.group(1) or "Info", {})
            else:
                current[key] = value
        return {name: entries for name, entries in groups.items() if entries}

    def typed(self, section: str, key: str):
        text = self.section(section).get(key)
        return None if text is None else _TYPED_RE.match(text)

    def vector(self, section: str, key: str) -> list[float]:
        """The numbers of a ``V[a,b,c]*[...]`` value (in SI, the units are base units)."""
        match = self.typed(section, key)
        if not match or match.group(1) != "V":
            return []
        values, units = match.group(2).split(","), match.group(3).split(",")
        units += [""] * (len(values) - len(units))
        result = []
        for value, unit in zip(values, units):
            factor = parse_unit(_unit(unit))[0] if unit.strip() not in ("", "°") else 1.0
            result.append(_number(value, 0.0) * factor)
        return result

    def spec_map(self) -> tuple[float, float, float, float, int, int] | None:
        """(xmin, xmax, ymin, ymax, nx, ny) of a spectroscopy map, None if not a map."""
        if self.section("DataSet\\SpecInfos\\SpecHeader").get("SpecMode", "").lower() != "map":
            return None
        fields = self.section("DataSet\\SpecInfos\\SpecMapTable").get("Map0", "").split(";")
        if len(fields) < 6:
            return None
        try:
            xmin, xmax, ymin, ymax = (float(v) for v in fields[:4])
            nx, ny = int(float(fields[4])), int(float(fields[5]))
        except ValueError:
            return None
        return (xmin, xmax, ymin, ymax, nx, ny) if nx > 0 and ny > 0 else None

    def metadata(self, blocks: list[_Block]) -> dict:
        """Info tab: [DataSet-Info] groups, Calibration, Parameters... and the data blocks."""
        metadata: dict = dict(self.info_groups())
        for name, entries in self.sections.items():
            if not name.startswith("DataSet\\") or name.startswith("DataSet\\DataSetInfos"):
                continue
            node = metadata
            parts = name.split("\\")[1:]
            for part in parts[:-1]:
                child = node.get(part)
                node = child if isinstance(child, dict) else node.setdefault(part, {})
            leaf = node.setdefault(parts[-1], {})
            if isinstance(leaf, dict):
                leaf.update({key: typed_value(value) for key, value in entries.items()
                             if not key.startswith("SubSection")})
        data_sets = {}
        for block in blocks:
            label = f"{block.frame}: {block.entries.get('Dim2Name', block.section)}"
            if label in data_sets:
                label = f"{label} ({block.section})"
            data_sets[label] = {key: value for key, value in block.entries.items()
                                if not key.startswith("LineDim")}
            curves = sum(1 for key in block.entries if re.match(r"LineDim\d+Points$", key))
            if curves:
                data_sets[label]["Curves (own points and X range)"] = curves
        metadata["Data sets"] = data_sets
        return metadata


# -------------------------------------------------------------- data blocks
@dataclass
class _Block:
    section: str
    entries: dict[str, str]
    values: np.ndarray  # (lines, points), in SI

    @property
    def frame(self) -> str:
        return self.entries.get("Frame", "")

    @property
    def name(self) -> str:
        return self.entries.get("Dim2Name") or "Channel"

    @property
    def unit(self) -> str:
        return parse_unit(_unit(self.entries.get("Dim2Unit", "")))[1]

    @property
    def lines(self) -> int:
        return self.values.shape[0]

    @property
    def points(self) -> int:
        return self.values.shape[1]

    def axis(self, dim: int) -> tuple[float, float, str, str]:
        """(min, range, unit, name) of Dim0 or Dim1, in SI."""
        factor, unit = parse_unit(_unit(self.entries.get(f"Dim{dim}Unit", "")))
        return (_number(self.entries.get(f"Dim{dim}Min"), 0.0) * factor,
                _number(self.entries.get(f"Dim{dim}Range"), 0.0) * factor,
                unit, self.entries.get(f"Dim{dim}Name", "").rstrip("*"))

    def cur_line(self) -> int | None:
        value = _number(self.entries.get("CurLine"))
        return int(value) if math.isfinite(value) else None

    def curves(self) -> list[tuple[np.ndarray, np.ndarray]]:
        """(x, values) of each line: its own points and X range (version 3), else the block's."""
        x_min, x_range, _, _ = self.axis(0)
        factor = parse_unit(_unit(self.entries.get("Dim0Unit", "")))[0]
        measured = self.lines
        cur = self.cur_line()
        if cur is not None and 0 <= cur < self.lines - 1:
            measured = cur + 1  # a measurement stopped early: the later lines are empty
        result = []
        for i in range(self.lines):
            n = int(_number(self.entries.get(f"LineDim{i}Points"), self.points))
            n = max(0, min(n, self.points)) if i < measured else 0
            lo = _number(self.entries.get(f"LineDim{i}Min"), math.nan) * factor
            span = _number(self.entries.get(f"LineDim{i}Range"), math.nan) * factor
            if not (math.isfinite(lo) and math.isfinite(span)):
                lo, span = x_min, x_range
            x = np.linspace(lo, lo + span, n) if n > 1 else np.full(n, lo)
            result.append((x, self.values[i, :n]))
        return result


def read_blocks(raw: bytes, header: _Header, from_start: bool = False) -> list[_Block]:
    """The data blocks; they end with the file (as the published readers of .nid files take them) or, with
    ``from_start``, begin right after ``#!`` (as open-source readers take .ezd files) — the same in every example
    .nid file."""
    sections = header.channel_sections()
    layouts = []
    for name in sections:
        entries = header.section(name)
        points, lines = int(_number(entries.get("Points"), 0)), int(_number(entries.get("Lines"), 0))
        bits = int(_number(entries.get("SaveBits"), 32))
        if bits not in (8, 16, 32) or points < 0 or lines < 0:
            raise ReaderError(f"{name}: unsupported data layout ({points}×{lines}, {bits} bits)")
        if entries.get("SaveMode", "Binary").strip().lower() != "binary":
            raise ReaderError(f"{name}: data saved as {entries['SaveMode']!r}, only binary data are read")
        layouts.append((name, entries, points, lines, bits))
    total = sum(points * lines * bits // 8 for _, _, points, lines, bits in layouts)
    offset = header.data_start if from_start else len(raw) - total
    if offset < header.data_start or header.data_start + total > len(raw):
        raise ReaderError(f"The file holds {len(raw) - header.data_start} bytes of data, its header "
                          f"describes {total} (truncated file?)")
    blocks = []
    for name, entries, points, lines, bits in layouts:
        signed = entries.get("SaveSign", "Signed").lower() != "unsigned"
        order = ">" if entries.get("SaveOrder", "Intel").lower().startswith("motorola") else "<"
        dtype = np.dtype(f"{order}{'i' if signed else 'u'}{bits // 8}")
        count = points * lines
        stored = np.frombuffer(raw, dtype, count=count, offset=offset).astype(float)
        offset += count * dtype.itemsize
        q = 2.0 ** bits
        factor = parse_unit(_unit(entries.get("Dim2Unit", "")))[0]
        z_min = _number(entries.get("Dim2Min"), 0.0)
        z_range = _number(entries.get("Dim2Range"), 1.0)
        values = ((stored + (q / 2 if signed else 0.0)) / q * z_range + z_min) * factor
        blocks.append(_Block(section=name, entries=entries, values=values.reshape(lines, points)))
    return blocks


# ------------------------------------------------------------------ reader
@register_reader
class NanosurfNidReader(FileReader):
    name = "NID data"
    vendor = "Nanosurf"
    patterns = ("*.nid",)
    data_kind = "mixed"
    DATA_FROM_START = False  # (the data blocks end with the file; True: they begin right after "#!")

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if head.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"[DataSet]"):
            return 90 if path.suffix.lower() == ".ezd" else 100  # (.ezd: the older files, NanosurfEzdReader)
        return 25 if cls.matches_name(path) else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        raw = path.read_bytes()
        header = _Header(raw)
        blocks = read_blocks(raw, header, from_start=self.DATA_FROM_START)
        info = self._info(header)
        metadata = header.metadata(blocks)
        images = self._images(path, header, [b for b in blocks if b.frame in IMAGE_FRAMES], info, metadata)
        datasets: list = []
        spec = [b for b in blocks if b.frame in SPEC_FRAMES]
        if spec:
            datasets.append(self._spectroscopy(path, header, spec, SPEC_FRAMES, "", info, metadata))
        pause = [b for b in blocks if b.frame in PAUSE_FRAMES]
        if pause:
            datasets.append(self._spectroscopy(path, header, pause, PAUSE_FRAMES, " (pause)", info, metadata))
        sweeps = [b for b in blocks if b.frame in SWEEP_FRAMES]
        if sweeps:
            datasets.append(self._sweeps(path, sweeps, info, metadata))
        grids = [d for d in datasets if isinstance(d, GridData)]
        if grids and len(images) == 1:
            grids[0].topography = images[0]  # the image scanned with the spectroscopy (Topography button)
            images = []
        datasets = images + datasets
        if not datasets:
            frames = sorted({b.frame for b in blocks})
            raise ReaderError(f"No image, spectroscopy or spectrum in this NID file (data: {', '.join(frames)})")
        others = sorted({b.frame for b in blocks} - set(IMAGE_FRAMES) - set(SPEC_FRAMES) - set(PAUSE_FRAMES)
                        - set(SWEEP_FRAMES))
        if others:
            for dataset in datasets:
                dataset.info["Not shown"] = (f"{len(others)} more data sets (results of the acquisition "
                                             f"software's analysis:{', '.join(others[:4])}{'…' if len(others) > 4 else ''})")
        return datasets

    # ------------------------------------------------------------- info
    @staticmethod
    def _info(header: _Header) -> dict:
        info: dict = {}
        date, time = header.info_value("Date"), header.info_value("Time")
        if date:
            info["Date"] = f"{date.replace('-', '/')} {time or ''}".strip()  # day-month-year
        for label, keys in (("Mode", ("Op. mode",)), ("Instrument", ("Head type",)),
                            ("Cantilever", ("Cantilever type",)), ("Scan direction", ("Scan direction",)),
                            ("Software", ("Software ver.",))):
            value = header.info_value(*keys)
            if value:
                info[label] = value
        for label, keys in (("Set point", ("Setpoint", "Set point")), ("Tip voltage", ("Tip voltage",)),
                            ("Time/line", ("Time/Line",)), ("Vibration frequency", ("Vibration freq.",)),
                            ("Resonance frequency", ("Frequency:",)), ("Spring constant", ("Spring Constant:",)),
                            ("Peak value", ("Peak Value:",)), ("Cantilever temperature", ("Cantilever temperature",))):
            text = header.info_value(*keys)
            quantity = _quantity(text)
            if quantity is not None:
                info[label] = quantity
            elif text:
                info[label] = text
        q_factor = header.info_value("Q Factor:")
        if q_factor:
            quantity = _quantity(q_factor)  # "442", or "1.2k"
            info["Q factor"] = quantity[0] * (1e3 if quantity[1] == "k" else 1.0) if quantity else q_factor
        return info

    # ----------------------------------------------------------- images
    def _images(self, path: Path, header: _Header, blocks: list[_Block], info: dict, metadata: dict) -> list[ImageData]:
        if not blocks:
            return []
        direction = (header.info_value("Scan direction") or "").lower()
        groups: dict[tuple, list[Channel]] = {}
        frames: dict[tuple, tuple[float, float, str]] = {}
        notes: dict[tuple, str] = {}
        for block in blocks:
            sweep, suffix = IMAGE_FRAMES[block.frame]
            data = block.values.copy()
            unscanned = self._unscanned(block, direction)
            if unscanned.any():
                data[unscanned] = np.nan
            data = data[::-1]  # line 0 is the bottom one; row 0 of an image is the top
            _, width, xy_unit, _ = block.axis(0)
            _, height, _, _ = block.axis(1)
            key = (block.lines, block.points, round(width, 15), round(height, 15))
            groups.setdefault(key, []).append(Channel(name=block.name + suffix, unit=block.unit, data=data,
                                                      direction=sweep, meta={"section": block.section}))
            frames[key] = (width, height, xy_unit or "m")
            if unscanned.any():
                notes[key] = (f"incomplete image: {int(unscanned.sum())} of {block.lines} lines not scanned "
                              f"(scan stopped at line {block.cur_line() + 1}, direction {direction}; "
                              f"those lines still held the previous frame)")
        offset = header.vector("DataSet\\Parameters\\Imaging", "ScanOffset")
        if len(offset) < 2:
            offset = [(_quantity(header.info_value(k)) or (0.0, "m"))[0] for k in ("X-Pos", "Y-Pos")]
        rotation = header.vector("DataSet\\Parameters\\Imaging", "ScanRotation")
        angle = rotation[0] if rotation else (_quantity(header.info_value("Rotation")) or (0.0, ""))[0]
        datasets = []
        for key, channels in groups.items():
            width, height, xy_unit = frames[key]
            name = path.name if len(groups) == 1 else f"{path.name} ({key[1]}×{key[0]})"
            extra = dict(info)
            if key in notes:
                extra["Note"] = notes[key]
            datasets.append(ImageData(name=name, source_path=path, source_format=self.name, channels=channels,
                                      metadata=metadata, info=extra, x_size=width, y_size=height, xy_unit=xy_unit,
                                      x_offset=offset[0], y_offset=offset[1], angle=angle))
        return datasets

    @staticmethod
    def _unscanned(block: _Block, direction: str) -> np.ndarray:
        """Lines (line 0 = bottom) that a stopped scan did not reach."""
        mask = np.zeros(block.lines, dtype=bool)
        cur = block.cur_line()
        if cur is None or not 0 <= cur < block.lines:
            return mask
        if direction == "up":
            mask[cur + 1:] = True
        elif direction == "down":
            mask[:cur] = True
        return mask

    # ----------------------------------------------------- spectroscopy
    def _spectroscopy(self, path: Path, header: _Header, blocks: list[_Block], frames: dict, label: str,
                      info: dict, metadata: dict):
        curves = {id(block): block.curves() for block in blocks}
        n_curves = max(len(c) for c in curves.values())
        x_min, _, x_unit, x_name = blocks[0].axis(0)
        x_name = x_name or "X"
        name = f"{path.name}{label}"
        extra = dict(info)
        mod = header.info_value("Mod. output")
        extra["Spectroscopy"] = f"{n_curves} curve{'s' if n_curves != 1 else ''}" + (f", modulated: {mod}" if mod else "")
        if n_curves == 1:
            channels = []
            for block in blocks:
                x, values = curves[id(block)][0]
                channels.append(Channel(name=block.name, unit=block.unit, data=values.copy(), x=x,
                                        direction=frames[block.frame], meta={"section": block.section}))
            longest = max(channels, key=lambda c: len(c.data))
            return SpectrumData(name=name, source_path=path, source_format="NID spectroscopy",
                                channels=channels, metadata=metadata, info=extra,
                                x=Axis(name=x_name, unit=x_unit, values=longest.x.copy()))

        sweep = self._common_sweep([c for block in blocks for c in curves[id(block)]], blocks[0].points)
        spec_map = header.spec_map()
        if spec_map is not None and spec_map[4] * spec_map[5] == n_curves:
            xmin, xmax, ymin, ymax, nx, ny = spec_map
        else:
            spec_map, nx, ny = None, n_curves, 1
        channels = []
        for block in blocks:
            cube = np.full((ny, nx, len(sweep)), np.nan)
            for i, (x, values) in enumerate(curves[id(block)]):
                if len(x) < 2:
                    continue
                order = np.argsort(x)
                row, col = self._map_cell(i, nx, ny) if spec_map is not None else (0, i)
                cube[row, col] = np.interp(sweep, x[order], values[order], left=np.nan, right=np.nan)
            channels.append(Channel(name=block.name, unit=block.unit, data=cube, direction=frames[block.frame],
                                    meta={"section": block.section}))
        extra["Note"] = ("each curve has its own range of " + x_name + ": the curves are placed on a common "
                         "axis (linear interpolation; empty outside their own range)")
        grid = GridData(name=name, source_path=path, source_format="NID spectroscopy",
                        channels=channels, metadata=metadata, info=extra,
                        sweep=Axis(name=x_name, unit=x_unit, values=sweep))
        if spec_map is not None:
            extra["Map"] = f"{nx}×{ny} points, serpentine from the bottom-left corner"
            dx = (xmax - xmin) / (nx - 1) if nx > 1 else 0.0
            dy = (ymax - ymin) / (ny - 1) if ny > 1 else 0.0
            grid.x_size, grid.y_size = nx * abs(dx), ny * abs(dy)
            grid.x_offset, grid.y_offset = (xmin + xmax) / 2, (ymin + ymax) / 2
            positions = np.zeros((ny, nx, 2))
            for row in range(ny):
                for col in range(nx):
                    positions[row, col] = (xmin + col * dx, ymin + (ny - 1 - row) * dy)
            grid.positions = positions
        return grid

    @staticmethod
    def _map_cell(i: int, nx: int, ny: int) -> tuple[int, int]:
        """(row from the top, column) of the i-th curve of a map measured in serpentine order
        from the bottom-left corner."""
        line, k = divmod(i, nx)
        return ny - 1 - line, (k if line % 2 == 0 else nx - 1 - k)

    @staticmethod
    def _common_sweep(curves: list[tuple[np.ndarray, np.ndarray]], points: int) -> np.ndarray:
        """Evenly spaced values covering all curves, about as finely spaced as they are."""
        ranges = [(x.min(), x.max(), (x.max() - x.min()) / (len(x) - 1)) for x, _ in curves if len(x) > 1]
        if not ranges:
            return np.arange(float(points))
        lo, hi = min(r[0] for r in ranges), max(r[1] for r in ranges)
        steps = [r[2] for r in ranges if r[2] > 0]
        if hi <= lo or not steps:
            return np.linspace(lo, lo + 1.0, points)
        n = int(round((hi - lo) / float(np.median(steps)))) + 1
        return np.linspace(lo, hi, max(2, min(n, MAX_RESAMPLING * points)))

    # -------------------------------------------- thermal tune, sweeps
    def _sweeps(self, path: Path, blocks: list[_Block], info: dict, metadata: dict) -> SpectrumData:
        x_min, x_range, x_unit, x_name = blocks[0].axis(0)
        channels = []
        for block in blocks:
            b_min, b_range, _, _ = block.axis(0)
            x = np.linspace(b_min, b_min + b_range, block.points) if block.points > 1 else np.full(block.points, b_min)
            for line in range(block.lines):
                number = f" #{line + 1}" if block.lines > 1 else ""
                channels.append(Channel(name=block.name + SWEEP_FRAMES[block.frame] + number, unit=block.unit,
                                        data=block.values[line].copy(), x=x, meta={"section": block.section}))
        longest = max(channels, key=lambda c: len(c.data))
        extra = dict(info)
        if any(b.frame.startswith("Spectrum") for b in blocks):
            extra["Measurement"] = "thermal tuning"
        return SpectrumData(name=path.name, source_path=path, source_format="NID spectrum",
                            channels=channels, metadata=metadata, info=extra,
                            x=Axis(name=x_name or "Frequency", unit=x_unit, values=longest.x.copy()))


@register_reader
class NanosurfEzdReader(NanosurfNidReader):
    """``.ezd`` files of the older software (easyScan): the same layout as ``.nid`` files — the ``[DataSet]``
    header, ``#!``, each channel's integers in turn — as open-source readers describe it, the data read right after
    ``#!``.  No example file was available: experimental."""

    name = "EZD data"
    vendor = "Nanosurf"
    patterns = ("*.ezd",)
    data_kind = "mixed"
    experimental = True
    DATA_FROM_START = True

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if path.suffix.lower() == ".ezd" and head.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"[DataSet]"):
            return 100
        return 20 if cls.matches_name(path) else 0
