# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Images with a 16384-byte parameter header (``.dat``).

Layout (the format's documentation):

==============  =====================================================
``[Parameter]``  int16 data, start at byte 16384 + 2  (very old files)
``[Paramet32]``  float32 data, start at byte 16384 + 4
``[Paramco32]``  zlib-compressed block from byte 16384; after
                 decompression skip 4 bytes, then float32 data
==============  =====================================================

Channels are stored one after the other, each ``Num.X * Num.Y`` values row
by row (first row = top of the image).  The channel list is encoded in
``Channelselectval`` (see :data:`header.IMAGE_CHANNEL_BITS`).  When the file
holds twice as many channels as selected bits, the first half is the forward
scan and the second half the backward scan, already in the same left-right
orientation as the forward scan.  Rows never scanned (aborted image) are zero
and are replaced by NaN.  Some files have a few unused values after the last
channel; they are ignored.

Checked on real files: orientation (against the JPEG preview saved with them),
forward/backward order and orientation (line-by-line correlation), aborted
rows (``ImageYPosMax``).  The image saved with a grid spectroscopy
(``*.specgrid.dat``, ``[Paramet32]``) is an ordinary image and is read here.
"""

from __future__ import annotations

import zlib
from pathlib import Path

import numpy as np

from ...core.data import Channel, ImageData
from .._common import fill_to_length
from ..registry import FileReader, ReaderError, register_reader
from .header import HEADER_SIZE, IMAGE_CHANNEL_BITS, CreatecHeader, convert_signal, decode_channels


def _raw_values(raw: bytes, version: str) -> np.ndarray:
    if version.startswith("[Parameter]"):
        return np.frombuffer(raw, "<i2", offset=HEADER_SIZE + 2,
                             count=(len(raw) - HEADER_SIZE - 2) // 2).astype(float)
    try:
        block = zlib.decompress(raw[HEADER_SIZE:])
        return np.frombuffer(block, "<f4", offset=4, count=(len(block) - 4) // 4).astype(float)
    except zlib.error:
        if "co" in version.lower():
            raise ReaderError("Could not decompress the image data") from None
        return np.frombuffer(raw, "<f4", offset=HEADER_SIZE + 4,
                             count=(len(raw) - HEADER_SIZE - 4) // 4).astype(float)


def _channel_names(header: CreatecHeader, n_channels: int) -> list[tuple[str, str]]:
    """Return (name, direction) for each stored channel."""
    selected = decode_channels(header.integer("Channelselectval", default=0), IMAGE_CHANNEL_BITS)
    if len(selected) == n_channels:
        return [(name, "") for name in selected]
    if selected and 2 * len(selected) == n_channels:
        return [(n, "forward") for n in selected] + [(n, "backward") for n in selected]
    if n_channels == 1:
        return [("Topography", "")]
    return [(f"Channel {k + 1}", "") for k in range(n_channels)]


@register_reader
class CreatecImageReader(FileReader):
    name = "Image"
    vendor = "Createc"
    patterns = ("*.dat",)
    data_kind = "image"

    # Other files share the same header; they are handled by other readers.
    OTHER_SUFFIXES = (".vert", ".lat", ".tspec", ".timespec", ".pllspec", ".pllscan", ".specgrid")

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if path.suffix.lower() in cls.OTHER_SUFFIXES:
            return 0
        return 100 if head.startswith(b"[Param") else 0

    def read(self, path: Path) -> list[ImageData]:
        path = Path(path)
        raw = path.read_bytes()
        if len(raw) <= HEADER_SIZE:
            raise ReaderError("File too short for an image")
        header = CreatecHeader(raw)
        nx, ny = header.integer("Num.X"), header.integer("Num.Y")
        n_channels = max(1, header.integer("Channels", default=1))
        if nx <= 0 or ny <= 0:
            raise ReaderError("Invalid image size (Num.X / Num.Y)")
        values = fill_to_length(_raw_values(raw, header.version), nx * ny * n_channels)
        stack = values.reshape(n_channels, ny, nx)
        unscanned = np.all(stack == 0, axis=(0, 2))  # rows that are zero in every channel
        stack[:, unscanned, :] = np.nan

        channels = []
        is_int16 = header.version.startswith("[Parameter]")
        for (name, direction), data in zip(_channel_names(header, n_channels), stack):
            if is_int16:
                converted, unit, meta = data, "DAC", {"conversion": "raw int16 (old format)"}
            else:
                converted, unit, meta = convert_signal(name, data, header)
            channels.append(Channel(name=name, unit=unit, data=converted, direction=direction, meta=meta))

        x_size, y_size = header.xy_size_m()
        x_offset, y_offset = header.frame_centre_m()  # (the scan offset is the middle of the top edge, Y down)
        info = header.common_info()
        if unscanned.any():
            info["Note"] = f"incomplete image: {int(unscanned.sum())} of {ny} rows not scanned"
        # The frame in the program's axes (Y up): spectra and grids taken in the scan keep their places on it.
        return [ImageData(name=path.name, source_path=path, source_format=self.name,
                          channels=channels, metadata=dict(header.entries), info=info,
                          x_size=x_size, y_size=y_size, x_offset=x_offset, y_offset=y_offset,
                          angle=header.scan_angle())]
