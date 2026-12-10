# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Images whose header takes more work.

* **STM image, header + data** (``.hdr`` + ``.dat``): a text header ``:STM data`` whose meaningful lines (those not
  starting with a tab and ``:``) come in a fixed order — a free line, the format version, date, time, sample name,
  remark, "ASCII flag, data type" (2 uint8, 3 int8, 4 uint16, 5 int16, 8 float32), "columns rows", the dimension
  types, the X unit, "X start, X end", the Y unit, "Y start, Y end…", the Z unit, "raw max, raw min, max, min…",
  "bias, current, scan time, accumulations", a reserved line, the bias and current units, the A/D channel's name —
  and the raw values in the ``.dat`` file of the same name; the raw range is mapped linearly onto [min, max].
* **Profilometry image** (``.spm``): bytes C8 00, four strings preceded by their length (comment, date ``YYYY-MM-DD
  hh:mm:ss``, setup, a fourth one), the measurement type, a flag (13: the number of columns follows; 0: it is
  640), the columns and rows (uint32), another uint32, the X and Y pixel sizes (float32), 8 bytes, a float32, 4
  bytes; then float32 heights in µm and one byte per pixel (1: measured; else no data), the bottom line first.
* **SPM image** (``.sph``, ``.spp``, ``.001``…, ASCII ``.txt``): ``Shimadzu SPM File Format Version …`` (after an
  ``ASCII:`` line in text files), a header of 32768 bytes of ``[SECTION]`` and ``Key: value`` lines (``[SCANNING
  PARAMS]``: PixelsX / Y / Z, SizeX / Y / Z with units, OffsetX / Y / Z; ``[UNIT]``: Unit, Name, Conv; DataType:
  short or float), then uint16 or float32 values × SizeZ / PixelsZ, the bottom line first — or, in text files, the
  values written after a ``[DATA Unit(<unit>)]`` line.  Unsigned phase data are shifted by −180°.
* **HDF4 image** (``.hdf``): an HDF4 file (``0E 03 13 01``, then chained blocks of data descriptors: tag, reference,
  offset, length, big-endian); the descriptor 0x8009 holds a binary header (title, instrument, columns, rows, X / Y
  sizes in µm, offsets, rotation, set point, sample and tip bias, Z gain and its unit), the descriptor 702 the int16
  values, the bottom line first.  Compressed data (descriptor 40) are not read.
* **EZD data** (``.ezd``): an INI-like text header — ``[DataSet]`` (GroupCount, Gr<g>-Count, Gr<g>-Ch<c> = the
  section of each channel) and one section per channel (Points, Lines, SaveBits 8 / 16 / 32, SaveMode Binary,
  SaveSign Signed, SaveOrder Intel, Frame, Dim0 / 1 / 2 Name, Unit, Min, Range) —, ``#!``, then each channel's signed
  integers in turn, the bottom line first: value = Min + Range × (raw + 2^bits / 2) / 2^bits.
"""

from __future__ import annotations

import re
import struct
from pathlib import Path

import numpy as np

from ..registry import FileReader, ReaderError, read_head, register_reader
from . import _shared as t

MICROMETRE = 1e-6


# ------------------------------------------------------------------------------------- STM header + data
def _pair(path: Path, suffix: str) -> Path | None:
    for candidate in (path.with_suffix(suffix.lower()), path.with_suffix(suffix.upper())):
        if candidate.is_file():
            return candidate
    return None


def _leading(text: str, count: int) -> list[float]:
    """The numbers at the start of ``text``, up to ``count`` (fewer if the line stops earlier)."""
    found = []
    for match in re.finditer(r"\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)", text):
        if match.start() != (found[-1][1] if found else 0) or len(found) == count:
            break
        found.append((float(match.group(1)), match.end()))
    return [value for value, _ in found]


@register_reader
class StmHeaderDataReader(FileReader):
    name = "STM image (header + data)"
    vendor = "Unisoku"
    patterns = ("*.hdr",)
    data_kind = "image"
    experimental = True
    listed = False
    MAGIC = b":STM data\r\n"
    TYPES = {2: "u8", 3: "i8", 4: "u16", 5: "i16", 8: "f32"}

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        suffix = path.suffix.lower()
        if suffix == ".hdr" and head.startswith(cls.MAGIC):
            return 100 if _pair(path, ".dat") else 0
        if suffix == ".dat":  # (the data file opened: read through its header)
            header = _pair(path, ".hdr")
            try:
                return 90 if header and read_head(header, len(cls.MAGIC)) == cls.MAGIC else 0
            except OSError:
                return 0
        return 0

    def read(self, path: Path) -> list:
        path = Path(path)
        header_path = _pair(path, ".hdr") if path.suffix.lower() == ".dat" else path
        text = header_path.read_bytes().replace(b"\0", b" ").decode("latin-1")
        lines = [line.strip() for line in text.splitlines() if not line.startswith("\t:")]
        if len(lines) < 21 or not lines[0].startswith(":STM data"):
            raise ReaderError("The header is incomplete")
        (version, date, time, sample, remark, flags, shape, _dims, x_unit, x_span, _y_unit, y_span, z_unit,
         z_span, scan, _reserved, bias_unit, current_unit, channel_name) = lines[2:21]
        kind = _leading(flags, 2)
        size = _leading(shape, 2)
        xs, ys, zs, stm = _leading(x_span, 2), _leading(y_span, 2), _leading(z_span, 4), _leading(scan, 4)
        if len(kind) < 2 or len(size) < 2 or len(xs) < 2 or len(ys) < 2 or len(zs) < 4 or len(stm) < 4:
            raise ReaderError("A header line is missing or invalid")
        raw_type = self.TYPES.get(int(kind[1]))
        if raw_type is None:
            raise ReaderError(f"Data type {int(kind[1])} is not supported")
        cols, rows = int(size[0]), int(size[1])
        data_path = _pair(header_path, ".dat")
        if data_path is None:
            raise ReaderError("The data file (.dat) of this header is not beside it")
        values = t.array(data_path.read_bytes(), 0, rows * cols, raw_type).reshape(rows, cols)
        raw_max, raw_min, z_max, z_min = zs[:4]
        q_z, unit = t.unit(z_unit)
        if raw_max != raw_min:
            values = q_z * (z_min + (values - raw_min) * (z_max - z_min) / (raw_max - raw_min))
        q_xy, xy_unit = t.unit(x_unit, "nm")
        meta = {"Version": version, "Date": f"{date} {time}", "Sample": sample, "Remark": remark,
                "Bias": f"{stm[0]} {bias_unit}", "Current": f"{stm[1]} {current_unit}", "Scan time": stm[2],
                "Accumulations": stm[3], "Channel": channel_name}
        info = {"Date": f"{date} {time}"}
        for label, value, written in (("Bias", stm[0], bias_unit), ("Set point", stm[1], current_unit)):
            factor, si = t.unit(written)
            if si in ("V", "A"):
                info[label] = (value * factor, si)
        return [t.image(data_path, self.name, [t.channel(channel_name or "Data", values, unit)],
                        (xs[1] - xs[0]) * q_xy, (ys[1] - ys[0]) * q_xy, xy_unit or "m", metadata=meta, info=info)]


# ------------------------------------------------------------------------------------- profilometry
def _profilometry_header(raw: bytes) -> tuple[dict, int]:
    (comment, when, setup, other), pos = t.pascal_strings(raw, 2, 4)
    head, pos = t.record(raw, pos, [("measurement", "B"), ("columns_given", "B")])
    if head["columns_given"]:
        size, pos = t.record(raw, pos, [("cols", "I"), ("rows", "I")])
    else:
        size, pos = t.record(raw, pos, [("rows", "I")])
        size["cols"] = 640
    rest, pos = t.record(raw, pos, [("_one", "I"), ("dx", "f"), ("dy", "f"), ("_zeros", 8), ("value", "f"),
                                    ("_more", 4)])
    return {"Comment": comment, "Date": when, "Setup": setup, "Note": other, **head, **size, **rest}, pos


@register_reader
class ProfilometryReader(FileReader):
    name = "Profilometry image"
    vendor = "NanoSystem"
    patterns = ("*.spm",)
    data_kind = "image"
    experimental = True
    listed = False

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if not head.startswith(b"\xc8\x00"):
            return 0
        try:
            header, start = _profilometry_header(head)
        except ReaderError:
            return 0
        sized = start + 5 * header["cols"] * header["rows"] == t.file_size(path)
        dated = re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", header["Date"])
        return 95 if sized and dated else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        raw = path.read_bytes()
        if not raw.startswith(b"\xc8\x00"):
            raise ReaderError("Not a profilometry file of this kind")
        header, start = _profilometry_header(raw)
        cols, rows = header["cols"], header["rows"]
        heights = t.bottom_up(t.array(raw, start, rows * cols, "f32").reshape(rows, cols)) * MICROMETRE
        measured = t.bottom_up(t.array(raw, start + 4 * rows * cols, rows * cols, "u8").reshape(rows, cols))
        heights[measured != 1] = np.nan
        # (the pixel sizes are written in mm)
        dx, dy = t.usable(header["dx"]) * 1e-3, t.usable(header["dy"]) * 1e-3
        meta = {k: v for k, v in header.items() if k not in ("cols", "rows", "columns_given")}
        return [t.image(path, self.name, [t.channel("Height", heights, "m")], cols * dx, rows * dy, metadata=meta,
                        info={"Date": header["Date"]})]


# --------------------------------------------------------------------------------------- SPM 32 k header
_SHIMADZU = "Shimadzu SPM File Format Version "


def _sections(text: str) -> tuple[dict[str, str], str | None, int]:
    """The header's fields ("SECTION/Key"; "Key" before any section), the unit of text data (None: binary data)
    and where text data start (characters)."""
    fields: dict[str, str] = {}
    section, pending, offset = "", None, 0
    for raw_line in text.split("\n"):
        offset += len(raw_line) + 1
        line = raw_line.lstrip("/").strip()
        if line.startswith("\x1a"):
            break
        heading = re.match(r"\[(.*?)\]", line)
        if heading:
            section = heading.group(1).strip()
            data_unit = re.fullmatch(r"DATA\s+Unit\((.*)\)", section)
            if data_unit or section.startswith("DATA "):
                return fields, (data_unit.group(1) if data_unit else ""), offset
            pending = section if section in ("PROCESS PROFILE", "COMMENT") else None
            continue
        if pending:
            fields[pending.title().replace(" ", "")] = line
            pending = None
            continue
        key, colon, value = line.partition(":")
        if colon:
            fields[f"{section}/{key.strip()}" if section else key.strip()] = value.strip()
    return fields, None, 0


@register_reader
class Spm32kReader(FileReader):
    name = "SPM image"
    vendor = "Shimadzu"
    patterns = ("*.sph", "*.spp", "*.[0-9][0-9][0-9]", "*.txt")
    data_kind = "image"
    experimental = True
    listed = False
    HEADER = 32768

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        magic = _SHIMADZU.encode()
        if head.startswith(magic):
            return 100 if t.file_size(path) >= cls.HEADER + 2 else 0
        if head.startswith(b"ASCII:"):
            second = head.split(b"\n", 2)[1] if head.count(b"\n") >= 1 else b""
            return 100 if second.lstrip(b"\r").startswith(magic) else 0
        return 0

    def read(self, path: Path) -> list:
        path = Path(path)
        raw = path.read_bytes()
        text = raw[:self.HEADER].split(b"\0")[0].decode("latin-1")
        lines = text.split("\n", 2)
        first = lines[1] if lines[0].strip() == "ASCII:" and len(lines) > 1 else lines[0]
        if not first.strip().startswith(_SHIMADZU):
            raise ReaderError("Not an SPM file of this kind")
        fields, text_unit, text_start = _sections(text)
        fields["Version"] = first.strip()[len(_SHIMADZU):]
        p = "SCANNING PARAMS/"
        try:
            cols, rows = int(fields[p + "PixelsX"]), int(fields[p + "PixelsY"])
            levels = int(fields.get(p + "PixelsZ", "1") or 1) or 1
        except (KeyError, ValueError) as exc:
            raise ReaderError(f"Missing or invalid header field {exc}") from exc
        width, q_x, xy_unit = t.quantity(fields.get(p + "SizeX"))
        height, q_y, _ = t.quantity(fields.get(p + "SizeY"))
        left, top = 0.0, 0.0
        for key in ("OffsetX", "OffsetY"):
            value, q, u = t.quantity(fields.get(p + key))
            if value == value and u == xy_unit:
                left, top = (value * q, top) if key == "OffsetX" else (left, value * q)
        if text_unit is not None:  # values written as text
            q, z_unit = t.unit(text_unit)
            body = raw[text_start:].decode("latin-1").replace(",", " ").replace(";", " ")
            z = t.numbers_in(body, rows * cols).reshape(rows, cols) * q
        else:
            kind = next((v for k, v in fields.items() if k.split("/")[-1] == "DataType"), "").lower()
            raw_type = {"short": "u16", "float": "f32"}.get(kind)
            if raw_type is None:
                raise ReaderError(f"Unsupported data type {kind!r}")
            z_range, q_z, z_unit = t.quantity(fields.get(p + "SizeZ"))
            step, shift = z_range * q_z / levels, 0.0
            if "UNIT/Unit" in fields:
                q, z_unit = t.unit(fields["UNIT/Unit"])
                step *= q * (t.quantity(fields.get("UNIT/Conv", "1"))[0] if "UNIT/Conv" in fields else 1.0)
                shift = -180.0 if fields.get("UNIT/Name") == "Phase" else 0.0
            else:
                value, q, u = t.quantity(fields.get(p + "OffsetZ"))
                shift = value * q if value == value and u == z_unit else 0.0
            values = t.array(raw, self.HEADER, rows * cols, raw_type).reshape(rows, cols)
            z = t.bottom_up(values * step + shift)
        title = next((v for k, v in fields.items() if k.split("/")[-1] == "Channel" and v), "Data")
        return [t.image(path, self.name, [t.channel(title, z, z_unit)], width * q_x, height * q_y, xy_unit or "m",
                        left, top, metadata=fields)]


# ---------------------------------------------------------------------------------------------- HDF4
_HDF4 = b"\x0e\x03\x13\x01"
_IMAGE_HEADER, _VALUES, _COMPRESSED = 0x8009, 702, 40
_PSI = [("_unknown", "I"), ("title", 32), ("instrument", 8), ("x_direction", "H"), ("y_direction", "H"),
        ("show_offset", "B"), ("no_units", "B"), ("cols", "H"), ("rows", "H"), ("_reserved", 12), ("width_um", "f"),
        ("height_um", "f"), ("x_offset", "f"), ("y_offset", "f"), ("rotation", "f"), ("_unknown2", "f"),
        ("lines_per_s", "f"), ("set_point", "f"), ("set_point_unit", 8), ("sample_bias", "f"), ("tip_bias", "f"),
        ("z_gain", "f"), ("z_gain_unit", 8), ("raw_min", "h"), ("raw_max", "h")]


def _descriptors(raw: bytes) -> dict[int, tuple[int, int]]:
    """{tag: (offset, length)} of the data descriptors, following the chain of blocks from byte 4."""
    found: dict[int, tuple[int, int]] = {}
    block, visited = 4, set()
    while block and block not in visited:
        visited.add(block)
        head, pos = t.record(raw, block, [("count", "H"), ("next", "I")], ">")
        for _ in range(head["count"]):
            entry, pos = t.record(raw, pos, [("tag", "H"), ("_ref", "H"), ("offset", "I"), ("length", "I")], ">")
            if entry["tag"] != 1 and 0xFFFFFFFF not in (entry["offset"], entry["length"]):
                found.setdefault(entry["tag"], (entry["offset"], entry["length"]))
        block = head["next"]
    return found


@register_reader
class Hdf4ImageReader(FileReader):
    name = "HDF4 image"
    vendor = "Psi (HDF4)"
    patterns = ("*.hdf",)
    data_kind = "image"
    experimental = True
    listed = False

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if not head.startswith(_HDF4):
            return 0
        try:
            return 100 if _IMAGE_HEADER in _descriptors(path.read_bytes()) else 0
        except (OSError, ReaderError):
            return 0

    def read(self, path: Path) -> list:
        path = Path(path)
        raw = path.read_bytes()
        parts = _descriptors(raw)
        if _IMAGE_HEADER not in parts or _VALUES not in parts:
            raise ReaderError("The HDF file holds no image of this kind")
        if _COMPRESSED in parts:
            raise ReaderError("Compressed HDF data are not supported")
        header, _ = t.record(raw, parts[_IMAGE_HEADER][0], _PSI)
        cols, rows = header["cols"], header["rows"]
        if not cols or not rows:
            raise ReaderError("Invalid image size")
        q_z, z_unit = t.unit(header["z_gain_unit"])
        values = t.array(raw, parts[_VALUES][0], rows * cols, "i16").reshape(rows, cols)
        z = t.bottom_up(values) * header["z_gain"] * q_z
        info = {"Sample bias": (header["sample_bias"], "V"), "Tip bias": (header["tip_bias"], "V")}
        return [t.image(path, self.name, [t.channel(header["title"] or "Data", z, z_unit)],
                        header["width_um"] * MICROMETRE, header["height_um"] * MICROMETRE, metadata=header,
                        info=info)]


# ----------------------------------------------------------------------------------------------- EZD
def _ini(text: str) -> list[tuple[str, dict[str, str]]]:
    """The ``[section]`` blocks of an INI-like text, in order, with their ``key=value`` lines (``--``: comments)."""
    blocks: list[tuple[str, dict[str, str]]] = []
    for line in (raw.strip() for raw in text.splitlines()):
        if line.startswith("[") and line.endswith("]"):
            blocks.append((line[1:-1], {}))
        elif line and not line.startswith("--"):
            if not blocks:
                raise ReaderError("Text before the first [section]")
            key, eq, value = line.partition("=")
            if not eq:
                raise ReaderError(f"Header line without '=': {line[:40]}")
            blocks[-1][1][key] = value
    return blocks


@register_reader
class EzdReader(FileReader):
    name = "EZD data"
    vendor = "Nanosurf (EZD)"
    patterns = ("*.ezd",)
    data_kind = "image"
    experimental = True
    listed = False

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 100 if head.startswith(b"[DataSet]\r\n") and path.suffix.lower() == ".ezd" else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        raw = path.read_bytes()
        marker = raw.find(b"#!")
        if marker < 0:
            raise ReaderError("The data marker #! is missing")
        blocks = _ini(raw[:marker].decode("latin-1"))
        if not blocks or blocks[0][0] != "DataSet":
            raise ReaderError("The header does not start with [DataSet]")
        dataset, by_name = blocks[0][1], dict(blocks[1:])

        def number(block: dict, key: str, default: float = 0.0) -> float:
            try:
                return float(block.get(key, default))
            except ValueError:
                return default

        order = [dataset[f"Gr{g}-Ch{c}"] for g in range(int(number(dataset, "GroupCount")))
                 for c in range(int(number(dataset, f"Gr{g}-Count"))) if f"Gr{g}-Ch{c}" in dataset]
        pos, frames = marker + 2, []
        for name in order:
            block = by_name.get(name)
            if block is None:
                continue
            cols, rows, bits = int(number(block, "Points")), int(number(block, "Lines")), int(number(block, "SaveBits"))
            plain = (block.get("SaveMode", "Binary"), block.get("SaveSign", "Signed"),
                     block.get("SaveOrder", "Intel")) == ("Binary", "Signed", "Intel")
            if rows < 2 or bits not in (8, 16, 32) or not plain:
                continue  # (not stored: no data block for it)
            levels = 2.0 ** bits
            values = t.array(raw, pos, rows * cols, f"i{bits}").reshape(rows, cols)
            pos += rows * cols * bits // 8
            q_z, z_unit = t.unit(block.get("Dim2Unit"))
            z = q_z * (number(block, "Dim2Min") + t.usable(number(block, "Dim2Range")) * (values + levels / 2) / levels)
            q_x, xy_unit = t.unit(block.get("Dim0Unit"))
            q_y = t.unit(block.get("Dim1Unit"))[0]
            direction = {"Scan forward": "forward", "Scan backward": "backward"}.get(block.get("Frame", ""), "")
            frames.append(t.Frame(channel=t.channel(block.get("Dim2Name", name), t.bottom_up(z), z_unit, direction),
                                  width=q_x * t.usable(number(block, "Dim0Range")),
                                  height=q_y * t.usable(number(block, "Dim1Range")), xy_unit=xy_unit or "m"))
        if not frames:
            raise ReaderError("No image in the file")
        info = next((b for n, b in blocks if n == "DataSet-Info"), {})
        return t.images(path, self.name, frames, info)
