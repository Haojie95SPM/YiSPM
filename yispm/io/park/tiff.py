# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""SPM images in TIFF files with private tags (``.tiff``).

Such a file is an ordinary 8-bit TIFF picture (for other programs) with the
measurement in private TIFF tags:

======  ==========================================================
50432   magic number 0x0E031301
50433   version
50434   data: ``xres * yres`` values (int16, int32 or float32)
50435   binary header (layout below, little-endian, packed)
50441   XML "extended header" (optional)
======  ==========================================================

Physical value = raw * data_gain (+ z_offset), in ``z_unit`` (um, nm, deg,
V...); sizes and offsets are in µm.  The first stored row is the bottom one
(checked against the JPEG pictures exported with them), so rows are
flipped; backward images are already left-right in display orientation.

Only 2D images are read; line profiles and spectroscopy files of this kind are
refused with a clear message until example files are available.
"""

from __future__ import annotations

import math
import re
import struct
from pathlib import Path

import numpy as np

from ...core.data import Channel, ImageData
from ...core.units import parse_unit
from .._tiff import is_tiff, read_tags, tag_int
from ..registry import FileReader, ReaderError, register_reader

DATA_MAGIC = 0x0E031301
TAG_MAGIC, TAG_VERSION, TAG_DATA, TAG_HEADER, TAG_XML = 50432, 50433, 50434, 50435, 50441
IMAGE_TYPES = {0: "2D image", 1: "line profile", 2: "spectroscopy"}
DATA_TYPES = {0: "<i2", 1: "<i4", 2: "<f4"}

# (name, struct format or number of UTF-16 characters) in file order.
HEADER_FIELDS = [
    ("image_type", "i"), ("source_name", 32), ("image_mode", 8), ("lpf_strength", "d"),
    ("auto_flatten", "i"), ("ac_track", "i"), ("xres", "i"), ("yres", "i"), ("angle", "d"),
    ("sine_scan", "i"), ("overscan_rate", "d"), ("forward", "i"), ("scan_up", "i"), ("swap_xy", "i"),
    ("xreal", "d"), ("yreal", "d"), ("xoff", "d"), ("yoff", "d"), ("scan_rate", "d"),
    ("set_point", "d"), ("set_point_unit", 8), ("tip_bias", "d"), ("sample_bias", "d"),
    ("data_gain", "d"), ("z_scale", "d"), ("z_offset", "d"), ("z_unit", 8), ("data_min", "i"),
    ("data_max", "i"), ("data_avg", "i"), ("compression", "i"), ("logscale", "i"), ("square", "i"),
    ("z_servo_gain", "d"), ("z_scanner_range", "d"), ("xy_voltage_mode", 8), ("z_voltage_mode", 8),
    ("xy_servo_mode", 8), ("data_type", "i"), ("reserved1", "i"), ("reserved2", "i"),
    ("ncm_amplitude", "d"), ("ncm_frequency", "d"), ("head_rotation_angle", "d"),
    ("cantilever_name", 16),
]


def parse_header(raw: bytes) -> dict:
    """Decode the binary header; fields beyond the header length (older versions) are skipped."""
    header, offset = {}, 0
    for name, fmt in HEADER_FIELDS:
        size = 2 * fmt if isinstance(fmt, int) else struct.calcsize("<" + fmt)
        if offset + size > len(raw):
            break
        if isinstance(fmt, int):
            header[name] = raw[offset:offset + size].decode("utf-16-le", errors="replace").split("\x00")[0]
        else:
            header[name] = struct.unpack_from("<" + fmt, raw, offset)[0]
        offset += size
    return header


def _sniff_magic(head: bytes) -> bool:
    """Look for the magic number among the first IFD entries (no full parse)."""
    if not is_tiff(head) or head[:2] != b"II":
        return False
    (ifd,) = struct.unpack_from("<I", head, 4)
    if ifd + 2 > len(head):
        return False
    (count,) = struct.unpack_from("<H", head, ifd)
    for k in range(min(count, (len(head) - ifd - 2) // 12)):
        tag, _, _, value = struct.unpack_from("<HHII", head, ifd + 2 + 12 * k)
        if tag == TAG_MAGIC:
            return value == DATA_MAGIC
    return False


def _direction(path: Path, header: dict) -> str:
    name = path.stem.lower()
    if "backward" in name:
        return "backward"
    if "forward" in name:
        return "forward"
    return "forward" if header.get("forward", 1) else "backward"


@register_reader
class ParkTiffReader(FileReader):
    name = "TIFF image"
    vendor = "Park Systems"
    patterns = ("*.tiff", "*.tif")
    data_kind = "image"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 100 if _sniff_magic(head) else 0

    def read(self, path: Path) -> list[ImageData]:
        path = Path(path)
        raw = path.read_bytes()
        tags, _ = read_tags(raw)
        if tag_int(tags, TAG_MAGIC) != DATA_MAGIC or TAG_HEADER not in tags or TAG_DATA not in tags:
            raise ReaderError("Not an SPM TIFF data file (its TIFF tags are missing)")
        header = parse_header(tags[TAG_HEADER])
        image_type = header.get("image_type", 0)
        if image_type != 0:
            kind = IMAGE_TYPES.get(image_type, f"type {image_type}")
            raise ReaderError(f"TIFF {kind} files are not supported yet "
                              "(please share an example file so the reader can be extended)")
        cols, rows = header.get("xres", 0), header.get("yres", 0)
        data = tags[TAG_DATA]
        if cols <= 0 or rows <= 0 or len(data) < 2 * cols * rows:
            raise ReaderError("Image size in the header does not match the data")
        bytes_per_value = len(data) // (cols * rows)
        dtype = DATA_TYPES.get(header.get("data_type", 0), "<i2")
        if np.dtype(dtype).itemsize != bytes_per_value:  # older headers without data_type
            dtype = "<i2" if bytes_per_value == 2 else "<f4"
        values = np.frombuffer(data, dtype, count=cols * rows).astype(float).reshape(rows, cols)
        values = values[::-1, :]  # first stored row = bottom of the image

        factor, unit = parse_unit(header.get("z_unit", ""))
        gain = header.get("data_gain", 1.0) or 1.0
        z = (values * gain + header.get("z_offset", 0.0)) * factor
        channel = Channel(name=header.get("source_name") or "Z", unit=unit or "a.u.", data=z,
                          direction=_direction(path, header),
                          meta={"conversion": f"raw * data_gain ({gain:g}) in {header.get('z_unit', '')}"})

        metadata = dict(header)
        metadata["Software"] = tags.get(305, b"").decode("latin-1").strip("\x00")
        metadata["Date"] = tags.get(306, b"").decode("latin-1").strip("\x00")
        if TAG_VERSION in tags:
            metadata["Version"] = hex(tag_int(tags, TAG_VERSION))
        if TAG_XML in tags:
            metadata["Extended header (XML)"] = tags[TAG_XML].decode("utf-8", errors="replace").strip("\x00")
        um = 1e-6
        return [ImageData(name=path.name, source_path=path, source_format=self.name,
                          channels=[channel], metadata=metadata, info=self._info(header, metadata),
                          x_size=header.get("xreal", cols) * um, y_size=header.get("yreal", rows) * um,
                          x_offset=header.get("xoff", 0.0) * um, y_offset=header.get("yoff", 0.0) * um,
                          angle=header.get("angle", 0.0))]

    @staticmethod
    def _info(header: dict, metadata: dict) -> dict:
        info: dict = {}
        if header.get("image_mode"):
            info["Mode"] = header["image_mode"]
        set_point = header.get("set_point")
        if set_point is not None and math.isfinite(set_point):
            factor, unit = parse_unit(header.get("set_point_unit", ""))
            info["Set point"] = (set_point * factor, unit)
        for label, key in (("Sample bias", "sample_bias"), ("Tip bias", "tip_bias")):
            if header.get(key):
                info[label] = (header[key], "V")
        if header.get("scan_rate"):
            info["Scan rate"] = (header["scan_rate"], "Hz")
        if header.get("cantilever_name"):
            info["Cantilever"] = header["cantilever_name"]
        if header.get("ncm_frequency"):
            info["NCM frequency"] = (header["ncm_frequency"], "Hz")
        date = re.sub(r"^(\d{4}):(\d{2}):(\d{2})", r"\3/\2/\1", metadata.get("Date", ""))
        if date:
            info["Date"] = date
        return info
