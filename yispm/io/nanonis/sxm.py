# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Scan files (``.sxm``).

Layout: a text header of ``:TAG:`` lines, each followed by its value lines,
ending with ``:SCANIT_END:``; then the bytes ``0x1A 0x04``; then the images as
4-byte floats (big-endian, "MSBFIRST").  Channels are listed in the
``:DATA_INFO:`` table; a channel with direction ``both`` stores the forward
image followed by the backward image.  Each image is ``SCAN_PIXELS`` = nx ny
values, line by line, in the order the lines were scanned.

Orientation: backward images are mirrored left-right, and
for ``SCAN_DIR: up`` the first stored line is the bottom one, so it is flipped.
The stored values are already in physical units (``Unit`` column).

A safety check (user's wish): some programs that convert grid spectroscopies (.3ds) to .sxm list every channel as
``both`` but store **one** scan per channel.  Read as listed, the second channel's scan would become the first
channel's backward scan, and so on, every channel shifted and the last ones empty — wrong data without a sign.  That
exact layout (every channel ``both``, exactly one scan's worth of values per channel in the file) is recognised: each
channel is read once, as stored, as its forward scan, and the image's Info says so (*Note*).  Other counts are read as
listed (a file cut short: what is missing left empty).
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from ...core.data import Channel, ImageData
from ...core.units import parse_quantity
from .._common import fill_to_length, floats, to_float
from ..registry import FileReader, ReaderError, register_reader

ONE_SCAN_NOTE = ("each channel holds one scan, though the header lists it as forward and backward (a file written by a "
                 "converter?): read as stored, as the forward scan")


def one_scan_per_channel(table: list[dict[str, str]], count: int, pixels: int) -> bool:
    """The layout of the safety check: every channel of ``table`` (DATA_INFO) listed as ``both`` while the file holds
    ``count`` values — exactly one scan of ``pixels`` values per channel."""
    return (bool(table) and pixels > 0 and count == len(table) * pixels
            and all(info.get("Direction", "both").lower() == "both" for info in table))


def parse_sxm_header(text: str) -> dict[str, str]:
    """Return ``{tag: value}`` with multi-line values joined by newlines."""
    header: dict[str, list[str]] = {}
    tag = None
    for line in text.splitlines():
        match = re.fullmatch(r":(.+):", line.strip())
        if match:
            tag = match.group(1)
            header.setdefault(tag, [])
        elif tag is not None:
            header[tag].append(line.rstrip("\r"))
    return {k: "\n".join(v).strip("\n") for k, v in header.items()}


def parse_table(value: str) -> list[dict[str, str]]:
    """Parse a tab-separated table value (``DATA_INFO``, ``Z-CONTROLLER``)."""
    rows = [[c.strip() for c in line.strip().split("\t")] for line in value.splitlines() if line.strip()]
    if not rows:
        return []
    names = rows[0]
    return [dict(zip(names, row)) for row in rows[1:]]


@register_reader
class NanonisSXMReader(FileReader):
    name = "Scan image"
    vendor = "Nanonis"
    patterns = ("*.sxm",)
    data_kind = "image"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 100 if head.lstrip().startswith(b":NANONIS_VERSION:") else 0

    def read(self, path: Path) -> list[ImageData]:
        path = Path(path)
        raw = path.read_bytes()
        end = raw.find(b":SCANIT_END:")
        if end < 0:
            raise ReaderError(":SCANIT_END: not found")
        marker = raw.find(b"\x1a\x04", end)
        if marker < 0:
            raise ReaderError("Data marker 0x1A04 not found")
        header = parse_sxm_header(raw[:end].decode("latin-1"))

        nx, ny = (int(v) for v in floats(header.get("SCAN_PIXELS", ""))[:2])
        if to_float(header.get("NANONIS_VERSION"), 2) < 2:
            nx, ny = ny, nx
        x_size, y_size = (floats(header.get("SCAN_RANGE", "")) + [0.0, 0.0])[:2]
        x_off, y_off = (floats(header.get("SCAN_OFFSET", "")) + [0.0, 0.0])[:2]
        scan_up = header.get("SCAN_DIR", "").strip().lower() == "up"
        dtype = "<f4" if "LSBFIRST" in header.get("SCANIT_TYPE", "") else ">f4"

        values = np.frombuffer(raw, dtype, offset=marker + 2,
                               count=(len(raw) - marker - 2) // 4).astype(float)
        table = parse_table(header.get("DATA_INFO", ""))
        one_each = one_scan_per_channel(table, values.size, nx * ny)
        channels: list[Channel] = []
        position = 0
        for info in table:
            direction = info.get("Direction", "both").lower()
            directions = ["forward", "backward"] if direction == "both" else [direction]
            if one_each:  # (listed as both, one scan stored: read as stored, as the forward one)
                directions = ["forward"]
            for d in directions:
                block = fill_to_length(values[position:position + nx * ny], nx * ny)
                position += nx * ny
                image = block.reshape(ny, nx)
                if d == "backward":
                    image = image[:, ::-1]
                if scan_up:
                    image = image[::-1, :]
                channels.append(Channel(name=info.get("Name", "?"), unit=info.get("Unit", ""),
                                        data=image, direction=d,
                                        meta={"Calibration": info.get("Calibration", ""),
                                              "Offset": info.get("Offset", "")}))
        if not channels:
            raise ReaderError("No channels listed in DATA_INFO")

        info_out: dict = {"Bias": (to_float(header.get("BIAS")), "V"),
                          "Date": f"{header.get('REC_DATE', '').strip()} {header.get('REC_TIME', '').strip()}",
                          "Scan direction": header.get("SCAN_DIR", "").strip()}
        zctrl = parse_table(header.get("Z-CONTROLLER", ""))
        if zctrl and "Setpoint" in zctrl[0]:
            info_out["Set point"] = parse_quantity(zctrl[0]["Setpoint"])
        if header.get("COMMENT", "").strip():
            info_out["Comment"] = header["COMMENT"].strip()
        if header.get("ACQ_TIME"):
            info_out["Acquisition time"] = (to_float(header["ACQ_TIME"]), "s")
        if one_each:
            info_out["Note"] = ONE_SCAN_NOTE
        # SCAN_ANGLE is clockwise (as the angle of the .3ds grids): counter-clockwise here (core.data)
        return [ImageData(name=path.name, source_path=path, source_format=self.name,
                          channels=channels, metadata=header, info=info_out,
                          x_size=x_size, y_size=y_size, x_offset=x_off, y_offset=y_off,
                          angle=0.0 - to_float(header.get("SCAN_ANGLE"), 0.0))]
