# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Burleigh, FemtoScan and Hitachi images.

* **BII** (``.bii``): a Windows bitmap (``BM6``…) whose pixels are int16 heights from byte 0x36, the bottom line
  first; width and height (int32) at 0x12; after the pixels, the X and Y scan sizes (float64, nm) at +0x74 and the nm
  per height unit (float64) at +0xCC.  The program's name, "Burleigh Instruments", is written near the end.
* **IMG 2.1** (``.img``): float32 version 2.1, uint16 columns and rows, the int16 values, a 40-byte footer: uint32
  X / Y / Z maximum ranges, X / Y ranges (Å), Z range; uint16 scan speed, zoom level (1…5: × 1, 2, 10, 50, 250), data
  type (0 current in pA, 1 topography in Å), Z gain; float32 bias and current.  Value = raw × Z range / 4095.
* **Exported data** (``.txt``, ``.bin``): lines starting with ``.`` (the first ``.Image Data``; ``.Binary Format,
  Header Length=<n>, Integer 16 bits`` for binary files), then ``X Scale``, ``X Pixel``, ``Y Scale``, ``Y Pixel``,
  ``Z Scale``, ``Z Res.(value/digital)`` lines; the int16 values (from byte n) or the integers as text; value = raw ×
  Z Scale / 32768.
* **FemtoScan SPM** (``.spm``): a text header ``\\*Surface file list`` of ``\\*section`` lines and ``\\key: value``
  lines (``stream: …`` without the backslash), its length the first ``\\Data length``; an image section has Samps/line,
  Number of lines, Scan size, Scan size Y, Z scale (with units), Data offset, Data length, Image data (its name):
  int16 values from the bottom line, × Z scale / 65536.
* **FemtoScan text** (``.txt``): ``<tab>X,nm<tab>x₀<tab>x₁…``, ``Y,nm<tab>Z,<unit>``, then for each line its y and
  its values.
* **Hitachi AFM** (``.afm``): ``AFM/Ver. `` and a 0x280-byte header (X, Y sizes in nm, float64, at 0x16C and 0x176;
  the nm per unit at 0x184; uint32 columns and rows at 0x1DC), then uint16 values from the bottom line; value = raw
  × scale / 131072 (the factor that makes these files agree with their instrument).  Older files: a 0x100-byte header
  starting with 00 01 (float64 X, Y, Z scales at 0x42; uint32 X, Y speeds at 0x82: size = scale × speed; uint16 columns
  and rows at 0xC2), uint16 values × the Z scale.
* **Hitachi SEM** (``.txt`` + picture): ``[SemImageFile]`` and ``Key=Value`` lines; the picture ``ImageName`` beside
  it (``DataSize`` = its pixels, ``PixelSize`` in nm): its grey level, the mean of R, G and B from 0 to 1.
"""

from __future__ import annotations

import re
import struct
from pathlib import Path

import numpy as np

from ..registry import FileReader, ReaderError, register_reader
from . import _shared as t

ANGSTROM, NANOMETRE, PICOAMPERE = 1e-10, 1e-9, 1e-12


@register_reader
class BiiReader(FileReader):
    name = "AFM image"
    vendor = "Burleigh (BII)"
    patterns = ("*.bii",)
    data_kind = "image"
    experimental = True
    listed = False
    PIXELS, SCALES, Z_SCALE = 0x36, 0x74, 0xCC

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if not head.startswith(b"BM6"):
            return 0
        try:
            with open(path, "rb") as f:
                f.seek(max(0, t.file_size(path) - 4096))
                signed = b"Burleigh Instruments" in f.read()
        except OSError:
            return 0
        return 95 if signed else (30 if cls.matches_name(path) else 0)

    def read(self, path: Path) -> list:
        path = Path(path)
        raw = path.read_bytes()
        info, _ = t.record(raw, 0x12, [("cols", "i"), ("rows", "i")])
        cols, rows = info["cols"], info["rows"]
        after = self.PIXELS + 2 * cols * rows
        if cols <= 0 or rows <= 0 or len(raw) < after + self.Z_SCALE + 8:
            raise ReaderError("The file's size does not match its image")
        sizes, _ = t.record(raw, after + self.SCALES, [("width", "d"), ("height", "d")])
        per_unit = struct.unpack_from("<d", raw, after + self.Z_SCALE)[0] * NANOMETRE
        z = t.bottom_up(t.array(raw, self.PIXELS, rows * cols, "i16").reshape(rows, cols)) * per_unit
        return [t.image(path, self.name, [t.channel("Topography", z, "m")], sizes["width"] * NANOMETRE,
                        sizes["height"] * NANOMETRE, metadata={"nm per unit": per_unit / NANOMETRE})]


_IMG_FOOTER = [("_x_max", "I"), ("_y_max", "I"), ("_z_max", "I"), ("x_range", "I"), ("y_range", "I"),
               ("z_range", "I"), ("scan_speed", "H"), ("zoom_level", "H"), ("data_type", "H"), ("z_gain", "H"),
               ("bias", "f"), ("current", "f")]
_ZOOM = {1: 1.0, 2: 2.0, 3: 10.0, 4: 50.0, 5: 250.0}


@register_reader
class Img21Reader(FileReader):
    name = "AFM image"
    vendor = "Burleigh (IMG v2.1)"
    patterns = ("*.img",)
    data_kind = "image"
    experimental = True
    listed = False

    @staticmethod
    def shape(head: bytes) -> tuple[int, int] | None:
        if len(head) < 8 or abs(struct.unpack_from("<f", head, 0)[0] - 2.1) > 0.04:
            return None
        return struct.unpack_from("<HH", head, 4)

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        shape = cls.shape(head)
        return 100 if shape and t.file_size(path) == 48 + 2 * shape[0] * shape[1] else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        raw = path.read_bytes()
        shape = self.shape(raw)
        if not shape:
            raise ReaderError("Only version 2.1 of these IMG files is read")
        cols, rows = shape
        footer, _ = t.record(raw, 8 + 2 * cols * rows, _IMG_FOOTER)
        values = t.array(raw, 8, rows * cols, "i16").reshape(rows, cols) * (footer["z_range"] / 4095.0)
        kind = footer["data_type"]
        name, unit, factor = {0: ("Current", "A", PICOAMPERE), 1: ("Topography", "m", ANGSTROM)}.get(
            kind, ("Data", "a.u.", 1.0))
        zoom = _ZOOM.get(footer["zoom_level"], 1.0)
        return [t.image(path, self.name, [t.channel(name, values * factor, unit)],
                        footer["x_range"] * ANGSTROM / zoom, footer["y_range"] * ANGSTROM / zoom, metadata=footer,
                        info={"Bias": (footer["bias"], "V")})]


@register_reader
class ExportedImageReader(FileReader):
    name = "Exported image"
    vendor = "Burleigh (exported data)"
    patterns = ("*.txt", "*.bin")
    data_kind = "image"
    experimental = True
    listed = False
    KEYS = ("X Scale", "X Pixel", "Y Scale", "Y Pixel", "Z Scale", "Z Res.(value/digital)")

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 100 if len(head) > 121 and head.startswith(b".Image Data") else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        raw = path.read_bytes()
        if not raw.startswith(b".Image Data"):
            raise ReaderError("Not an exported image of this kind")
        lines = raw.split(b"\n")
        dotted = 0
        while dotted < len(lines) and lines[dotted].startswith(b"."):
            dotted += 1
        binary = None
        for line in lines[:dotted]:
            found = re.match(rb"\.Binary Format, Header Length=(\d+), Integer (\d+) bits", line)
            if found:
                binary = (int(found.group(1)), int(found.group(2)))
        fields = {}
        for key, line in zip(self.KEYS, lines[dotted:dotted + len(self.KEYS)]):
            name, colon, value = line.decode("latin-1").partition(":")
            if not colon or name.strip() != key:
                raise ReaderError(f"Missing header line {key!r}")
            fields[key] = value.strip()
        if len(fields) < len(self.KEYS):
            raise ReaderError("The header is incomplete")
        cols, rows = int(fields["X Pixel"]), int(fields["Y Pixel"])
        width, q_x, xy_unit = t.quantity(fields["X Scale"])
        height, q_y, _ = t.quantity(fields["Y Scale"])
        z_scale, q_z, z_unit = t.quantity(fields["Z Scale"])
        if binary:
            start, bits = binary
            if bits != 16:
                raise ReaderError(f"Values of {bits} bits are not supported (16 bits only)")
            values = t.array(raw, start, rows * cols, "i16")
        else:
            body = b"\n".join(lines[dotted + len(self.KEYS):]).decode("latin-1")
            values = np.array(re.findall(r"[-+]?\d+", body)[:rows * cols], dtype=float)
            if values.size < rows * cols:
                raise ReaderError("Fewer values than pixels (truncated file?)")
        z = values.reshape(rows, cols) * (z_scale * q_z / 32768)
        return [t.image(path, self.name, [t.channel("Topography", z, z_unit)], width * q_x, height * q_y,
                        xy_unit or "m", metadata=fields)]


@register_reader
class SurfaceListReader(FileReader):
    name = "SPM image"
    vendor = "FemtoScan"
    patterns = ("*.spm",)
    data_kind = "image"
    experimental = True
    listed = False
    NEEDED = ("samps/line", "number of lines", "scan size", "scan size y", "data offset", "data length",
              "image data", "z scale")

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 100 if head.startswith(b"\\*Surface file list\n") else 0

    @staticmethod
    def sections(text: str) -> list[dict[str, str]]:
        """The ``\\*section`` blocks: their ``\\key: value`` lines, keys in lower case, the name under "*"."""
        blocks: list[dict[str, str]] = []
        for line in text.splitlines():
            if line.startswith("\\*"):
                blocks.append({"*": line[2:].strip()})
            elif blocks and line.startswith("stream: "):
                blocks[-1]["stream"] = line[8:].strip()
            elif blocks and line.startswith("\\"):
                key, colon, value = line[1:].partition(":")
                if colon:
                    blocks[-1][key.strip().lower()] = value.strip()
        return blocks

    def read(self, path: Path) -> list:
        path = Path(path)
        raw = path.read_bytes()
        declared = re.search(rb"\\Data length:\s*(\d+)", raw[:4096])
        length = int(declared.group(1)) if declared else 0
        if not 0 < length < min(len(raw), 4096):
            raise ReaderError("The header length (Data length) is missing or invalid")
        blocks = self.sections(raw[:length].split(b"\x1a")[0].decode("latin-1"))
        frames, metadata = [], {}
        for block in blocks:
            for key, value in block.items():
                if key != "*":
                    metadata[f"{block['*']}: {key}"] = value.replace("\xba", "deg").replace("~", "µ")
            if not all(k in block for k in self.NEEDED):
                continue
            offset, size = int(block["data offset"]), int(block["data length"])
            cols, rows = int(block["samps/line"]), int(block["number of lines"])
            if offset + size > len(raw) or 2 * rows * cols > size:
                continue
            width, q_x, xy_unit = t.quantity(block["scan size"])
            height, q_y, _ = t.quantity(block["scan size y"])
            z_scale, q_z, z_unit = t.quantity(block["z scale"].replace("~", "µ"))
            z = t.bottom_up(t.array(raw, offset, rows * cols, "i16").reshape(rows, cols)) * (z_scale * q_z / 65536)
            frames.append(t.Frame(channel=t.channel(block["image data"], z, z_unit), width=width * q_x,
                                  height=height * q_y, xy_unit=xy_unit or "m"))
        if not frames:
            raise ReaderError("No image in the file")
        return t.images(path, self.name, frames, metadata)


@register_reader
class XyTableReader(FileReader):
    name = "Text image"
    vendor = "FemtoScan (text)"
    patterns = ("*.txt",)
    data_kind = "image"
    experimental = True
    listed = False

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 100 if head.startswith(b"\tX,nm\t") and head.split(b"\n")[0][6:8] in (b"0\t", b"0.") else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        lines = [line for line in t.text_of(path.read_bytes() + b"\0").splitlines()]
        if len(lines) < 3 or not lines[1].startswith("Y,nm\tZ,"):
            raise ReaderError("Not an X / Y table of this kind")
        xs = t.numbers_in(lines[0].split("X,nm", 1)[1])
        q_z, z_unit = t.unit(lines[1].split("Z,", 1)[1])
        table = [t.numbers_in(line) for line in lines[2:] if line.strip()]
        if any(row.size != xs.size + 1 for row in table):
            raise ReaderError("A line does not have one value per X")
        table = np.array(table)
        ys, z = table[:, 0], table[:, 1:] * q_z
        if xs.size < 2 or ys.size < 2:
            raise ReaderError("The image is too small")
        width = (xs[-1] - xs[0]) * xs.size / (xs.size - 1) * NANOMETRE    # (pixel centres -> frame)
        height = (ys[-1] - ys[0]) * ys.size / (ys.size - 1) * NANOMETRE
        return [t.image(path, self.name, [t.channel("Topography", z, z_unit)], width, height)]


@register_reader
class HitachiAfmReader(FileReader):
    name = "AFM image"
    vendor = "Hitachi (AFM)"
    patterns = ("*.afm",)
    data_kind = "image"
    experimental = True
    listed = False

    @staticmethod
    def old_shape(head: bytes) -> tuple[int, int] | None:
        if len(head) < 0x100 or head[:2] != b"\x00\x01":
            return None
        return struct.unpack_from("<HH", head, 0xC2)

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        size = t.file_size(path)
        if head.startswith(b"AFM/Ver. "):
            return 100 if size >= 0x282 else 0
        shape = cls.old_shape(head)
        return 100 if shape and size == 0x100 + 2 * shape[0] * shape[1] else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        raw = path.read_bytes()
        if raw.startswith(b"AFM/Ver. "):
            cols, rows = struct.unpack_from("<II", raw, 0x1DC)
            width, height, per_unit = (struct.unpack_from("<d", raw, at)[0] * NANOMETRE
                                       for at in (0x16C, 0x176, 0x184))
            z = t.bottom_up(t.array(raw, 0x280, rows * cols, "u16").reshape(rows, cols)) * (per_unit / 131072)
            meta = {"Version": t.text_of(raw[9:16])}
        else:
            shape = self.old_shape(raw)
            if not shape:
                raise ReaderError("Not an AFM file of this kind")
            cols, rows = shape
            scales, _ = t.record(raw, 0x42, [("x", "d"), ("y", "d"), ("z", "d")])
            speeds, _ = t.record(raw, 0x82, [("x", "I"), ("y", "I")])
            width, height = scales["x"] * speeds["x"], scales["y"] * speeds["y"]
            z = t.array(raw, 0x100, rows * cols, "u16").reshape(rows, cols) * scales["z"]
            meta = {"Header": "older layout"}
        return [t.image(path, self.name, [t.channel("Topography", z, "m")], width, height, metadata=meta)]


@register_reader
class SemPictureReader(FileReader):
    name = "SEM image"
    vendor = "Hitachi (S-3700, S-4800 SEM)"
    patterns = ("*.txt",)
    data_kind = "image"
    experimental = True
    listed = False

    @staticmethod
    def fields(path: Path) -> dict[str, str]:
        text = t.text_of(path.read_bytes() + b"\0", "cp1252")
        first, _, rest = text.partition("\n")
        if first.strip() != "[SemImageFile]":
            raise ReaderError("Not an SEM image description")
        return t.key_values(rest, "=")

    @staticmethod
    def picture(path: Path, name: str) -> Path | None:
        return next((path.parent / n for n in (name, name.upper(), name.lower()) if (path.parent / n).is_file()),
                    None)

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if not head.startswith(b"[SemImageFile]"):
            return 0
        try:
            name = cls.fields(path).get("ImageName", "")
        except (OSError, ReaderError):
            return 0
        return 100 if name and cls.picture(path, name) else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        fields = self.fields(path)
        missing = [k for k in ("ImageName", "DataSize", "PixelSize") if k not in fields]
        if missing:
            raise ReaderError(f"Missing description field(s): {', '.join(missing)}")
        picture = self.picture(path, fields["ImageName"])
        if picture is None:
            raise ReaderError(f"The picture {fields['ImageName']} is not beside the description")
        try:
            from PIL import Image  # (installed with Matplotlib)
        except ImportError as exc:
            raise ReaderError("Reading the picture needs the Pillow package") from exc
        with Image.open(picture) as img:
            grey = np.asarray(img.convert("RGB"), dtype=float).mean(axis=2) / 255.0
        size = re.match(r"\s*(\d+)\s*x\s*(\d+)", fields["DataSize"])
        if not size or (int(size.group(1)), int(size.group(2))) != (grey.shape[1], grey.shape[0]):
            raise ReaderError(f"DataSize {fields['DataSize']} does not match the picture "
                              f"({grey.shape[1]}x{grey.shape[0]})")
        pixel = t.usable(t.quantity(fields["PixelSize"])[0]) * NANOMETRE
        return [t.image(path, self.name, [t.channel(fields.get("SampleName") or "SEM", grey, "")],
                        grey.shape[1] * pixel, grey.shape[0] * pixel, metadata=dict(fields, Picture=picture.name))]
