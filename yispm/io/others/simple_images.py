# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Single images with a short header.

=================  ==========  ================================================================================
Format             Files       Layout
=================  ==========  ================================================================================
AFM image (n × n)  ``.afm``    uint16 n, float32 size (Å), n² int16 heights stored column after column from the
                               bottom-left corner, float32 height range (Å) that the heights span
ASCII image        ``.asc``    ``# Daisy …`` / ``# <date>T<time>`` / ``# key: value`` lines (x-pixels,
                               y-pixels, x-length, y-length, x-unit, z-unit, x/y-offset, display),
                               ``# Start of Data:``, the values as text, line after line
BCR / BCRF         ``.bcr``,   a 2048-character ``key = value`` header (UTF-16 in the ``*_unicode`` variants: 4096
                   ``.bcrf``   bytes, or 2 × ``headersize``), then int16 (``bcrstm``, × ``bit2nm``) or float32
                               (``bcrf``) values; 32767 / > 1.7e38: no data; lengths in nm unless ``xunit`` …
SPM image          ``.spm``    a 512-byte header (step and size along X and Y, nm per unit along X, Y, Z, unit
                               texts, date, note, version), int16 values; known by its size, 512 + 2·X·Y
SPM image          ``.001``…   ``Data_File_Type 7`` and ``key = value`` lines in 2048 bytes (num_samp, scan_sz
                               nm, z_scale: nm per 16384 units), then num_samp² int16 values from the bottom line
Text image         ``.plt``    ``#Key: value`` lines (Channel, Frame, Lines, Points, XRange / YRange / ZRange with
                               their units), then the values as text
Simple field       ``.gsf``    ``Gwyddion Simple Field 1.0``, ``Key = Value`` lines (XRes, YRes, XReal, YReal,
                               XOffset, YOffset, XYUnits, ZUnits, Title, others), NUL bytes up to the next multiple
                               of 4, float32 values in SI units (NaN: no data)
=================  ==========  ================================================================================

All numbers little-endian unless said otherwise.
"""

from __future__ import annotations

import re
import struct
from pathlib import Path

import numpy as np

from ..registry import FileReader, ReaderError, register_reader
from . import _shared as t

ANGSTROM, NANOMETRE = 1e-10, 1e-9


@register_reader
class SquareAfmReader(FileReader):
    name = "AFM image"
    vendor = "Assing"
    patterns = ("*.afm",)
    data_kind = "image"
    experimental = True
    listed = False

    @staticmethod
    def side(head: bytes) -> int:
        return struct.unpack_from("<H", head, 0)[0] if len(head) >= 12 else 0

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        n = cls.side(head)
        return 90 if n and t.file_size(path) == 2 * n * n + 10 else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        raw = path.read_bytes()
        n = self.side(raw)
        if not n or len(raw) < 2 * n * n + 10:
            raise ReaderError("The file's size does not match its number of pixels")
        size = struct.unpack_from("<f", raw, 2)[0] * ANGSTROM
        stored = t.array(raw, 6, n * n, "i16").reshape(n, n)   # (stored[i] = column i, from the bottom)
        heights = stored.T[::-1]
        height_range = struct.unpack_from("<f", raw, 6 + 2 * n * n)[0] * ANGSTROM
        lowest, span = heights.min(), np.ptp(heights)
        z = (heights - lowest) * (height_range / span) if span else np.zeros_like(heights)
        return [t.image(path, self.name, [t.channel("Topography", z, "m")], size, size,
                        metadata={"Height range (Å)": height_range / ANGSTROM})]


@register_reader
class DaisyAscReader(FileReader):
    name = "ASCII image"
    vendor = "Attocube Systems"
    patterns = ("*.asc",)
    data_kind = "image"
    experimental = True
    listed = False

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 100 if head.startswith(b"# Daisy ") else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        header, marker, body = t.text_of(path.read_bytes() + b"\0").partition("# Start of Data:")
        lines = header.splitlines()
        if not marker or len(lines) < 2 or not lines[0].startswith("# Daisy "):
            raise ReaderError("Not an ASC image of this kind (# Start of Data: missing)")
        fields = t.key_values("\n".join(lines[2:]), ":", "#")
        try:
            cols, rows = int(fields["x-pixels"]), int(fields["y-pixels"])
            width, height = float(fields["x-length"]), float(fields["y-length"])
        except (KeyError, ValueError) as exc:
            raise ReaderError(f"Missing or invalid header field {exc}") from exc
        q_xy, xy_unit = t.unit(fields.get("x-unit"), "m")
        q_z, z_unit = t.unit(fields.get("z-unit"))
        z = t.numbers_in(body, rows * cols).reshape(rows, cols) * q_z
        left = t.quantity(fields.get("x-offset"))[0]
        top = t.quantity(fields.get("y-offset"))[0]
        fields["Date"] = lines[1].lstrip("# ").strip()
        return [t.image(path, self.name, [t.channel(fields.get("display", "Data"), z, z_unit)], width * q_xy,
                        height * q_xy, xy_unit or "m", left * q_xy if left == left else 0.0,
                        top * q_xy if top == top else 0.0, metadata=fields)]


@register_reader
class BcrReader(FileReader):
    name = "BCR image"
    vendor = "Image Metrology"
    patterns = ("*.bcr", "*.bcrf")
    data_kind = "image"
    experimental = True
    listed = False
    KINDS = {"bcrstm": "i16", "bcrstm_unicode": "i16", "bcrf": "f32", "bcrf_unicode": "f32"}

    @staticmethod
    def wide(raw: bytes) -> bool:
        return raw.startswith("fileformat = bcr".encode("utf-16-le"))

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        first = (head[:96].decode("utf-16-le", "replace") if cls.wide(head) else head[:40].decode("latin-1"))
        kind = first.split("\n")[0].partition("=")[2].strip()
        return 100 if first.startswith("fileformat") and kind in cls.KINDS else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        raw = path.read_bytes()
        if self.wide(raw):
            start = 4096
            declared = re.search(r"headersize\s*=\s*(\d+)", raw[:4096].decode("utf-16-le", "replace"))
            if declared and int(declared.group(1)) > 0:
                start = 2 * int(declared.group(1))
            text = raw[:start].decode("utf-16-le", "replace")
        else:
            start = 2048
            text = raw[:start].decode("latin-1")
        fields = t.key_values(text.split("\0")[0], "=", skip=("#", "%"))
        kind = self.KINDS.get(fields.get("fileformat", ""))
        if kind is None:
            raise ReaderError(f"Unknown BCR file type {fields.get('fileformat')!r}")
        try:
            cols, rows = int(fields["xpixels"]), int(fields["ypixels"])
        except (KeyError, ValueError) as exc:
            raise ReaderError(f"Missing or invalid header field {exc}") from exc
        order = "<" if fields.get("intelmode", "1").strip() != "0" else ">"
        values = t.array(raw, start, rows * cols, kind, order).reshape(rows, cols)
        missing = values == 32767 if kind == "i16" else values > 1.7e38
        q_z, z_unit = t.unit(fields.get("zunit"), "nm")
        scale = float(fields.get("bit2nm", 0) or 0) if kind == "i16" else 1.0
        z = values * q_z * (scale if scale > 0 else 1.0)
        z[missing] = np.nan
        z_min = float(fields.get("zmin", 0) or 0)
        if z_min > 0 and np.isfinite(z).any():
            z += q_z * z_min - np.nanmin(z)
        q_x, xy_unit = t.unit(fields.get("xunit"), "nm")
        q_y = t.unit(fields.get("yunit"), "nm")[0]
        width = float(fields.get("xlength", 0) or 0) * q_x
        height = float(fields.get("ylength", 0) or 0) * q_y
        return [t.image(path, self.name, [t.channel("Topography", z, z_unit)], width or 1e-6, height or 1e-6,
                        xy_unit or "m", metadata=fields)]


_NANOTOP = [("_step_x", "H"), ("cols", "H"), ("_step_y", "H"), ("rows", "H"), ("kx", "f"), ("ky", "f"), ("kz", "f"),
            ("z_unit", 6), ("xy_unit", 6), ("_min", "H"), ("_max", "H"), ("line_time", "H"), ("date", 8),
            ("time", 5), ("note", 301), ("_reserved", 94), ("version", 64)]


@register_reader
class NanotopReader(FileReader):
    name = "SPM image"
    vendor = "Nanotop"
    patterns = ("*.spm",)
    data_kind = "image"
    experimental = True
    listed = False

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if len(head) < 8:
            return 0
        cols, rows = struct.unpack_from("<2xH2xH", head, 0)
        return 100 if cols and rows and t.file_size(path) == 512 + 2 * cols * rows else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        raw = path.read_bytes()
        header, _ = t.record(raw, 0, _NANOTOP)
        cols, rows = header["cols"], header["rows"]
        if not cols or not rows:
            raise ReaderError("Invalid image size in the header")
        values = t.array(raw, 512, rows * cols, "i16").reshape(rows, cols)
        in_degrees = header["z_unit"] == "deg"
        z = values * header["kz"] * (1.0 if in_degrees else NANOMETRE)
        when = f"{header['date']} {header['time']}".strip()
        return [t.image(path, self.name, [t.channel("Topography", z, "deg" if in_degrees else "m")],
                        cols * header["kx"] * NANOMETRE, rows * header["ky"] * NANOMETRE, metadata=header,
                        info={"Date": when} if when else {})]


@register_reader
class DataFileType7Reader(FileReader):
    name = "SPM image"
    vendor = "Veeco (Nanoscope II)"
    patterns = ("*.[0-9][0-9][0-9]",)
    data_kind = "image"
    experimental = True
    listed = False
    MAGIC = b"Data_File_Type 7\r\n"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 100 if head.startswith(cls.MAGIC) else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        raw = path.read_bytes()
        if not raw.startswith(self.MAGIC) or len(raw) <= 2048:
            raise ReaderError("Not a file of this kind (Data_File_Type 7)")
        text = raw[len(self.MAGIC):2048].split(b"\x1a")[0].split(b"\0")[0].decode("latin-1")
        fields = {k: v for k, v in t.key_values(text, "=").items() if v}
        try:
            n = int(fields["num_samp"])
            size = float(fields["scan_sz"]) * NANOMETRE
            per_unit = float(fields["z_scale"]) * NANOMETRE / 16384
        except (KeyError, ValueError) as exc:
            raise ReaderError(f"Missing or invalid header field {exc}") from exc
        if n <= 0 or size <= 0 or per_unit <= 0:
            raise ReaderError("Invalid image size or scale")
        z = t.bottom_up(t.array(raw, 2048, n * n, "i16").reshape(n, n)) * per_unit
        info = {}
        if "bias_volt[0]" in fields:
            info["Bias"] = (t.quantity(fields["bias_volt[0]"])[0] * 1e-3, "V")
        if "time" in fields:
            info["Date"] = fields["time"]
        return [t.image(path, self.name, [t.channel("Topography", z, "m")], size, size, metadata=fields, info=info)]


@register_reader
class PltReader(FileReader):
    name = "Text image"
    vendor = "Nanosurf"  # (user's wish: in the Nanosurf row of Help ▸ Supported File Formats)
    patterns = ("*.plt",)
    data_kind = "image"
    experimental = True

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        keys = (b"#Frame  :", b"#Lines  :", b"#Points :")
        return 90 if head.startswith(b"#Channel:") and all(k in head for k in keys) else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        lines = t.text_of(path.read_bytes() + b"\0").splitlines()
        header = [line for line in lines if line.startswith("#")]
        body = [line for line in lines if line.strip() and not line.startswith("#")]
        fields = t.key_values("\n".join(header), ":", "#")
        try:
            cols, rows = int(fields["Points"]), int(fields["Lines"])
        except (KeyError, ValueError) as exc:
            raise ReaderError(f"Missing or invalid header field {exc}") from exc
        width, q_x, xy_unit = t.quantity(fields.get("XRange"))
        height, q_y, _ = t.quantity(fields.get("YRange"))
        _, q_z, z_unit = t.quantity(fields.get("ZRange"))
        z = t.numbers_in("\n".join(body), rows * cols).reshape(rows, cols) * q_z
        direction = {"scan forward": "forward", "scan backward": "backward"}.get(fields.get("Frame", "").lower(), "")
        return [t.image(path, self.name, [t.channel(fields.get("Channel", "Data"), z, z_unit, direction)],
                        width * q_x, height * q_y, xy_unit or "m", metadata=fields)]


@register_reader
class SimpleFieldReader(FileReader):
    name = "Simple field image"
    vendor = "Gwyddion"
    patterns = ("*.gsf",)
    data_kind = "image"
    listed = False
    MAGIC = b"Gwyddion Simple Field 1.0\n"
    OWN_KEYS = ("XRes", "YRes", "XReal", "YReal", "XOffset", "YOffset", "XYUnits", "ZUnits", "Title")

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 100 if head.startswith(cls.MAGIC) else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        raw = path.read_bytes()
        end = raw.find(b"\0", len(self.MAGIC))
        if not raw.startswith(self.MAGIC) or end < 0:
            raise ReaderError("Not a simple field file (or its header is cut)")
        fields = t.key_values(t.text_of(raw[len(self.MAGIC):end]), "=")
        start = (end // 4 + 1) * 4   # (the data start at the first multiple of 4 after the header's NUL)

        def number(key: str, default: float) -> float:
            try:
                value = float(fields.get(key, default))
            except ValueError:
                return default
            return value if np.isfinite(value) else default

        cols, rows = int(number("XRes", 0)), int(number("YRes", 0))
        if cols <= 0 or rows <= 0:
            raise ReaderError("Missing or invalid XRes / YRes")
        z = t.array(raw, start, rows * cols, "f32").reshape(rows, cols)
        extra = {k: v for k, v in fields.items() if k not in self.OWN_KEYS}
        return [t.image(path, self.name, [t.channel(fields.get("Title", "Data"), z, fields.get("ZUnits", ""))],
                        number("XReal", 1.0), number("YReal", 1.0), fields.get("XYUnits", "") or "px",
                        number("XOffset", 0.0), number("YOffset", 0.0), metadata=extra)]
