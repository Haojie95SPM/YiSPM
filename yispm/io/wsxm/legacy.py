# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Legacy formats (DOS-era binary + ASCII curves) of the text-header formats' family.

These are the formats of the legacy example files (``Real file examples``):

* ``STM_IMG`` binary images (``.top``, ``.stp``, ``.stm``)
* ``MOV_IMG`` binary image sequences (``.mot``)
* CITS current-imaging-tunnelling-spectroscopy cubes (``.cit``, with a ``.stm`` topography)
* ASCII curves ``.iv``, ``.zv``, ``.iz*``, ``.fz*``

There is no public documentation of the binary layout.  The header offsets
below were reverse-engineered from the example files and checked against the
values displayed by other software (scan size, bias) and against the data min/max.
Offsets marked "?" are plausible guesses kept only as metadata.  See
docs/FILE_FORMATS.md for details.

Orientation: like the text-header format (:mod:`.modern`), the data
are stored rotated by 180° with respect to the displayed image, so all
arrays are rotated on reading.
"""

from __future__ import annotations

import re
import struct
from pathlib import Path

import numpy as np

from ...core.data import Axis, Channel, GridData, ImageData, SpectrumData
from ...core.units import parse_unit
from .._common import numeric_rows, pad_columns, to_float
from ..registry import FileReader, ReaderError, register_reader

ANGSTROM = 1e-10
LEGACY_HEADER_SIZE = 512


def _cstring(raw: bytes, offset: int, max_len: int) -> str:
    chunk = raw[offset:offset + max_len].split(b"\x00", 1)[0]
    text = chunk.decode("cp437", errors="replace").strip()
    # Uninitialized header bytes sometimes contain garbage: keep printable text only.
    return text if text.isprintable() else ""


def _comment(raw: bytes, length_offset: int) -> str:
    """Comment string: uint16 maximum length, then the text (e.g. 32 characters)."""
    length = struct.unpack_from("<H", raw, length_offset)[0]
    return _cstring(raw, length_offset + 2, length) if 0 < length <= 80 else ""


def _date_or_empty(text: str, pattern: str) -> str:
    return text if re.fullmatch(pattern, text) else ""


def _f32(raw: bytes, offset: int) -> float:
    return struct.unpack_from("<f", raw, offset)[0]


def _parse_stm_img_header(raw: bytes) -> dict:
    """Decode the 512-byte header shared by STM_IMG and MOV_IMG files."""
    if len(raw) < LEGACY_HEADER_SIZE:
        raise ReaderError(f"File cut short: its {LEGACY_HEADER_SIZE}-byte header is incomplete (damaged file?)")
    hsize, rows, cols, flag = struct.unpack_from("<4H", raw, 8)
    unk16, unk18, zmax, zmin = struct.unpack_from("<4h", raw, 16)
    return {
        "Magic": raw[:7].decode("ascii", errors="replace"),
        "Header size": hsize,
        "Number of rows": rows,
        "Number of columns": cols,
        "Flag @14 (?)": flag,
        "Int16 @16 (?)": unk16,
        "Int16 @18 (?)": unk18,
        "Maximum (raw)": zmax,
        "Minimum (raw)": zmin,
        "Scan amplitude @28 (Å, ?)": _f32(raw, 28),
        "Pixel size @32 (Å, ?)": _f32(raw, 32),
        "Gain @36 (?)": _f32(raw, 36),
        "Float @40 (?)": _f32(raw, 40),
        "Float @44 (?)": _f32(raw, 44),
        "Float @48 (?)": _f32(raw, 48),
        "Bits (?)": _cstring(raw, 56, 8),
        "Head / label (?)": _cstring(raw, 146, 10),
        "Z amplitude (Å)": _f32(raw, 156),
        "X amplitude (Å)": _f32(raw, 160),
        "Y amplitude (Å)": _f32(raw, 164),
        "Bias (mV)": _f32(raw, 168),
        "Set point (?)": _f32(raw, 172),
        "Comment": _comment(raw, 176),
        "X calibration (Å/V, ?)": _f32(raw, 256),
        "Z calibration (Å/V, ?)": _f32(raw, 260),
        "Float @268 (?)": _f32(raw, 268),
        "Float @272 (?)": _f32(raw, 272),
        "Number of frames": struct.unpack_from("<h", raw, 324)[0],
        "Date": _date_or_empty(_cstring(raw, 336, 12), r"\d{1,2}-\d{1,2}-\d{2,4}"),
        "Time": _date_or_empty(_cstring(raw, 348, 12), r"[\d:.]+"),
    }


def _z_scale(header: dict) -> tuple[float, str]:
    """Conversion of raw int16 values: (max - min) spans the Z amplitude."""
    zamp = header["Z amplitude (Å)"]
    span = header["Maximum (raw)"] - header["Minimum (raw)"]
    if zamp > 0 and span > 0:
        if header["Flag @14 (?)"] == 0:
            return zamp * ANGSTROM / span, "m"
        return zamp / span, "a.u."  # non-topography signal of unknown unit
    return 1.0, "a.u."


def _legacy_info(header: dict) -> dict:
    info = {"Bias": (header["Bias (mV)"] * 1e-3, "V")}
    if header["Comment"]:
        info["Comment"] = header["Comment"]
    if header.get("Date"):
        info["Date"] = f"{header['Date']} {header['Time']}".strip()
    return info


def _read_image_block(raw: bytes, offset: int, rows: int, cols: int) -> np.ndarray:
    count = rows * cols
    if len(raw) < offset + 2 * count:
        raise ReaderError("File is truncated")
    data = np.frombuffer(raw, "<i2", count=count, offset=offset).reshape(rows, cols)
    return data[::-1, ::-1].astype(float)  # stored rotated by 180°


@register_reader
class WSxMLegacyImageReader(FileReader):
    name = "Legacy image (STM_IMG)"
    vendor = "WSxM"
    patterns = ("*.top", "*.stp", "*.stm")
    data_kind = "image"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 100 if head.startswith(b"STM_IMG\x00") else 0

    def read(self, path: Path) -> list[ImageData]:
        raw = Path(path).read_bytes()
        return [self.read_bytes(raw, Path(path))]

    @staticmethod
    def read_bytes(raw: bytes, path: Path) -> ImageData:
        header = _parse_stm_img_header(raw)
        rows, cols = header["Number of rows"], header["Number of columns"]
        scale, unit = _z_scale(header)
        data = _read_image_block(raw, header["Header size"], rows, cols) * scale
        channel = Channel(name="Topography" if unit == "m" else "Signal", unit=unit, data=data,
                          meta={"conversion": "raw * Z amplitude / (max - min)"})
        return ImageData(name=path.name, source_path=path, source_format=WSxMLegacyImageReader.name,
                         channels=[channel], metadata=header, info=_legacy_info(header),
                         x_size=header["X amplitude (Å)"] * ANGSTROM,
                         y_size=header["Y amplitude (Å)"] * ANGSTROM)


@register_reader
class WSxMLegacyMovieReader(FileReader):
    name = "Legacy movie (MOV_IMG)"
    vendor = "WSxM"
    patterns = ("*.mot",)
    data_kind = "grid"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 100 if head.startswith(b"MOV_IMG\x00") else 0

    def read(self, path: Path) -> list[GridData]:
        path = Path(path)
        raw = path.read_bytes()
        header = _parse_stm_img_header(raw)
        rows, cols = header["Number of rows"], header["Number of columns"]
        frame_bytes = 2 * rows * cols
        available = (len(raw) - header["Header size"]) // frame_bytes
        frames = header["Number of frames"] if header["Number of frames"] > 0 else available
        frames = min(frames, available)
        if frames <= 0:
            raise ReaderError("No frames found in movie file")
        scale, unit = _z_scale(header)
        stack = np.empty((rows, cols, frames))
        for k in range(frames):
            stack[:, :, k] = _read_image_block(raw, header["Header size"] + k * frame_bytes,
                                               rows, cols) * scale
        channel = Channel(name="Topography" if unit == "m" else "Signal", unit=unit, data=stack)
        sweep = Axis(name="Frame", unit="", values=np.arange(1, frames + 1, dtype=float))
        return [GridData(name=path.name, source_path=path, source_format=self.name,
                         channels=[channel], metadata=header, info=_legacy_info(header),
                         sweep=sweep, x_size=header["X amplitude (Å)"] * ANGSTROM,
                         y_size=header["Y amplitude (Å)"] * ANGSTROM)]


@register_reader
class WSxMLegacyCITSReader(FileReader):
    """CITS cube: header (512 B) + int16 data stored as [row][voltage][column].

    The voltage list (float32) and two reference curves (int16) are stored in
    the header starting at byte 130: curve 1, curve 2, voltages (n values each).
    The current is kept in raw ADC units (scale unknown).
    """

    name = "Legacy CITS"
    vendor = "WSxM"
    patterns = ("*.cit",)
    data_kind = "grid"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if not cls.matches_name(path) or len(head) < 6:
            return 0
        hsize, rows, cols = struct.unpack_from("<3H", head, 0)
        if hsize != LEGACY_HEADER_SIZE or rows == 0 or cols == 0:
            return 0
        payload = path.stat().st_size - hsize
        return 95 if payload > 0 and payload % (2 * rows * cols) == 0 else 0

    def read(self, path: Path) -> list[GridData]:
        path = Path(path)
        raw = path.read_bytes()
        hsize, rows, cols = struct.unpack_from("<3H", raw, 0)
        nv = (len(raw) - hsize) // (2 * rows * cols)
        if nv <= 0:
            raise ReaderError("No spectroscopy data found")
        header = {
            "Header size": hsize, "Number of rows": rows, "Number of columns": cols,
            "Number of points per IV": nv,
            "Scan amplitude @6 (Å, ?)": _f32(raw, 6),
            "Pixel size @10 (Å, ?)": _f32(raw, 10),
            "Gain @14 (?)": _f32(raw, 14),
            "X amplitude (Å)": _f32(raw, 22),
            "Y amplitude (Å)": _f32(raw, 26),
            "Bias (mV)": _f32(raw, 30),
            "Set point (?)": _f32(raw, 34),
            "Comment": _comment(raw, 38),
            "X calibration (Å/V, ?)": _f32(raw, 118),
            "Z calibration (Å/V, ?)": _f32(raw, 122),
        }
        volts = None
        table = 130 + 4 * nv  # two int16 curves of nv points, then nv float32 voltages
        if table + 4 * nv <= hsize:
            header["Reference curve 1 (raw, ?)"] = np.frombuffer(raw, "<i2", nv, 130).tolist()
            header["Reference curve 2 (raw, ?)"] = np.frombuffer(raw, "<i2", nv, 130 + 2 * nv).tolist()
            volts = np.frombuffer(raw, "<f4", nv, table).astype(float)
            if not (np.all(np.isfinite(volts)) and np.all(np.abs(volts) < 1e3)):
                volts = None
        sweep = (Axis(name="Bias", unit="V", values=volts) if volts is not None
                 else Axis(name="Point", unit="", values=np.arange(nv, dtype=float)))

        data = np.frombuffer(raw, "<i2", count=rows * nv * cols, offset=hsize)
        cube = data.reshape(rows, nv, cols).transpose(0, 2, 1)[::-1, ::-1, :].astype(float)
        channel = Channel(name="Current", unit="a.u.", data=cube,
                          meta={"note": "raw ADC units, conversion unknown"})
        grid = GridData(name=path.name, source_path=path, source_format=self.name,
                        channels=[channel], metadata=header,
                        info={"Bias": (header["Bias (mV)"] * 1e-3, "V"),
                              "Comment": header["Comment"]},
                        sweep=sweep, x_size=header["X amplitude (Å)"] * ANGSTROM,
                        y_size=header["Y amplitude (Å)"] * ANGSTROM)
        topo_path = self._find_topography(path)
        if topo_path is not None:
            grid.topography = WSxMLegacyImageReader.read_bytes(topo_path.read_bytes(), topo_path)
        return [grid]

    @staticmethod
    def _find_topography(path: Path) -> Path | None:
        """The topography of a CITS is saved next to it with the same name (.stm)."""
        for candidate in path.parent.iterdir():
            if candidate.stem.lower() == path.stem.lower() and candidate.suffix.lower() == ".stm":
                with open(candidate, "rb") as f:
                    if f.read(8) == b"STM_IMG\x00":
                        return candidate
        return None


@register_reader
class WSxMLegacyCurveReader(FileReader):
    """ASCII curves: I(V) ``.iv``, Z(V) ``.zv``, I(z) ``.iz*`` and F(z) ``.fz*``.

    Layout: a line of '=' characters, ``KEY:value`` header lines, a second '='
    line, then whitespace-separated columns.  Text is DOS code page 437
    (the byte 0x8F is 'Å').
    """

    name = "Legacy curve (ASCII)"
    vendor = "WSxM"
    patterns = ("*.iv", "*.zv", "*.iz?", "*.fz?")
    data_kind = "spectrum"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        start = head.lstrip()
        return 95 if start.startswith(b"=====") and b"AVERAGE#" in head[:400] else 0

    def read(self, path: Path) -> list[SpectrumData]:
        path = Path(path)
        lines = path.read_bytes().decode("cp437", errors="replace").splitlines()
        separators = [i for i, line in enumerate(lines) if line.strip().startswith("=====")]
        if len(separators) < 2:
            raise ReaderError("Header separators ('=====') not found")
        header_lines = lines[separators[0] + 1:separators[1]]
        header: dict[str, str] = {}
        column_line = ""
        for line in header_lines:
            if "COL." in line or re.search(r"\bZfor\b", line):
                column_line = line.strip()
                continue
            pairs = re.findall(r"(\S[^=]*?)=\s*(\S+)", line)
            if "=" in line and pairs:
                header.update({k.strip(): v for k, v in pairs})
            elif ":" in line:
                key, value = line.split(":", 1)
                header[key.strip()] = value.lstrip(":").strip()
        header["Columns"] = column_line

        table = pad_columns(numeric_rows(lines[separators[1] + 1:]))
        if table.size == 0:
            raise ReaderError("No data rows found")
        ext = path.suffix.lower()
        x_name, x_unit, y_name, y_unit, y_cols, notes = self._columns(ext, column_line, table.shape[1])
        x_factor, x_si = parse_unit(x_unit)
        y_factor, y_si = parse_unit(y_unit)
        directions = ["forward", "backward"] if len(y_cols) == 2 else [""] * len(y_cols)
        channels = [Channel(name=y_name, unit=y_si, data=table[:, c] * y_factor, direction=d,
                            meta={"note": notes} if notes else {})
                    for c, d in zip(y_cols, directions)]
        info = {}
        if "SAMPLE BIAS V.(mV)" in header:
            info["Bias"] = (to_float(header["SAMPLE BIAS V.(mV)"]) * 1e-3, "V")
        if "Iset(nA)" in header:
            info["Set point"] = (to_float(header["Iset(nA)"]) * 1e-9, "A")
        if "SET POINT(V)" in header:
            info["Set point"] = (to_float(header["SET POINT(V)"]), "V")
        return [SpectrumData(name=path.name, source_path=path, source_format=self.name,
                             channels=channels, metadata=header, info=info,
                             x=Axis(name=x_name, unit=x_si, values=table[:, 0] * x_factor))]

    @staticmethod
    def _columns(ext: str, column_line: str, ncols: int):
        """Return (x name, x unit, y name, y unit, y column indices, note)."""
        match = re.search(r"COL\.\s*1:\s*(.*?)\s*\[(.*?)\].*COL\.\s*[\d-]+:\s*(.*?)\s*\[(.*?)\]", column_line)
        if match:  # e.g. "COL. 1: SAMPLE VOLTAGE [Volt]***COL. 2-3: CURRENT [nAmp]"
            x_name, x_unit, y_name, y_unit = match.groups()
            x_name = "Bias" if "VOLT" in x_name.upper() else x_name.title()
            y_name = y_name.title()
            return x_name, x_unit, y_name, y_unit, list(range(1, ncols)), ""
        if ncols >= 4:  # "Zfor  I  Zback  I": the Z columns are identical
            if ext.startswith(".fz"):
                return ("Z", "Å", "Signal", "V", [1, 3],
                        "units assumed: Z in Å, signal in V (from SET POINT(V))")
            return ("Z", "Å", "Current", "nA", [1, 3],
                    "units assumed: Z in Å, current in nA (from Iset(nA))")
        return "X", "", "Y", "", list(range(1, ncols)), "unknown column layout"
