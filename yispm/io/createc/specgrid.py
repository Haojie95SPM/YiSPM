# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Grid spectroscopy (``.specgrid``).

A grid spectroscopy is saved as two files:

* ``<name>.specgrid.dat``: the image scanned during the grid.  It is an
  ordinary .dat image (read by :mod:`.image`); here it provides the
  parameter header and is attached as the grid's topography.
* ``<name>.specgrid``: the spectra, described below.

This layout is not documented.  It was worked out from a real file
(121 x 121 grid); meanings marked "?" are not confirmed.

1. A 1024-byte header of little-endian int32 values (two of them float32):

   ======  ===========================================  ==============
   index   meaning                                      example
   ======  ===========================================  ==============
   0       file version (?)                             4700
   1, 2    image pixels (Num.X, Num.Y)                  612, 612
   3, 4    image pixel step (Delta X/Y [DAC])           52, 52
   7       points per spectrum                          600
   8       delay (Vertmandelay)                         792
   9       preamp gain exponent (Vertmangain)           9
   10      bias [mV] (float32)                          1000.0
   11      current set point [A] (float32)              3.97e-10
   14      number of channels                           2
   15      channel list (bit mask, as in .vert files)   3
   23, 24  grid points in x, y                          121, 121
   25, 26  grid step in image pixels                    5, 5
   27, 28  grid centre in image pixels                  306, 306
   ======  ===========================================  ==============

2. A float32 table with one row per sweep point holding the output signals
   (V [mV], Z [mV], X), like the first columns of a ``.vert`` file.
3. The spectra as float32, one per grid point, row by row from the top-left
   corner, every row in the same direction.  A spectrum holds ``points``
   rows of ``channels`` values.  A grid stopped early simply contains fewer
   spectra; the missing points become NaN.

Checked on the real file: the current at the set-point bias equals the set
point (394 vs 397 pA); maps at any bias correlate with the image scanned at
the same time without flipping; the grid points coincide with the
spectroscopy marks visible in that image.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from ...core.data import Axis, Channel, GridData
from .._common import find_file
from ..registry import FileReader, ReaderError, register_reader
from .header import SPEC_CHANNEL_BITS, SPEC_GAIN_KEYS, CreatecHeader, convert_signal, decode_channels
from .image import CreatecImageReader

BINARY_HEADER_SIZE = 1024
TABLE_COLUMNS = (3, 2, 4, 1)  # possible widths of the output-signal table, most likely first
MAX_BIAS_MV = 10500.0


def parse_specgrid_header(raw: bytes) -> dict:
    h = np.frombuffer(raw, "<i4", count=BINARY_HEADER_SIZE // 4)
    f = np.frombuffer(raw, "<f4", count=BINARY_HEADER_SIZE // 4)
    return {
        "Version (?)": int(h[0]),
        "Image pixels": (int(h[1]), int(h[2])),
        "Image step [DAC]": (int(h[3]), int(h[4])),
        "Points per spectrum": int(h[7]),
        "Delay": int(h[8]),
        "Preamp gain exponent": int(h[9]),
        "Bias [mV]": float(f[10]),
        "Set point [A]": float(f[11]),
        "Channels": int(h[14]),
        "Channel list": int(h[15]),
        "Grid points": (int(h[23]), int(h[24])),
        "Grid step [px]": (int(h[25]), int(h[26])),
        "Grid centre [px]": (int(h[27]), int(h[28])),
    }


def _layout(values: np.ndarray, points: int, n_channels: int, n_grid: int) -> tuple[int, int]:
    """Return (columns of the output table, number of stored spectra)."""
    per_spectrum = points * n_channels
    for columns in TABLE_COLUMNS:
        rest = values.size - points * columns
        if rest <= 0 or rest % per_spectrum or rest // per_spectrum > n_grid:
            continue
        bias = values[:points * columns:columns]
        if np.all(np.isfinite(bias)) and np.all(np.abs(bias) <= MAX_BIAS_MV):
            return columns, rest // per_spectrum
    raise ReaderError("specgrid data size does not match the known layout; "
                      "please report this file so the reader can be extended")


@register_reader
class CreatecSpecGridReader(FileReader):
    name = "Grid spectroscopy"
    vendor = "Createc"
    patterns = ("*.specgrid",)
    data_kind = "grid"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 95 if cls.matches_name(path) else 0

    def read(self, path: Path) -> list[GridData]:
        path = Path(path)
        raw = path.read_bytes()
        if len(raw) <= BINARY_HEADER_SIZE:
            raise ReaderError("File too short")
        binary = parse_specgrid_header(raw)
        nx, ny = binary["Grid points"]
        points, n_channels = binary["Points per spectrum"], binary["Channels"]
        if min(nx, ny, points, n_channels) <= 0:
            raise ReaderError("Unrecognized specgrid header (grid size, points or channels)")

        values = np.frombuffer(raw, "<f4", count=(len(raw) - BINARY_HEADER_SIZE) // 4,
                               offset=BINARY_HEADER_SIZE)
        columns, n_spectra = _layout(values, points, n_channels, nx * ny)
        table = values[:points * columns].reshape(points, columns)
        start = points * columns
        cube = np.full((nx * ny, points, n_channels), np.nan, dtype=np.float32)
        cube[:n_spectra] = values[start:start + n_spectra * points * n_channels].reshape(
            n_spectra, points, n_channels)
        cube = cube.reshape(ny, nx, points, n_channels)

        params_file = find_file(path.parent, path.name + ".dat")  # (whatever its capitals: Linux)
        header = CreatecHeader(params_file.read_bytes()) if params_file is not None else None
        if header is None:  # enough to convert the current; other signals stay in DAC volts
            header = CreatecHeader(f"[specgrid]\r\nVertmangain={binary['Preamp gain exponent']}\r\n"
                                   .encode("cp1252"))
        names = decode_channels(binary["Channel list"], SPEC_CHANNEL_BITS)
        if len(names) != n_channels:
            names = [f"Channel {k + 1}" for k in range(n_channels)]
        channels = []
        for k, name in enumerate(names):
            data, unit, meta = convert_signal(name, cube[..., k].astype(float), header, SPEC_GAIN_KEYS)
            channels.append(Channel(name=name, unit=unit, data=data, meta=meta))

        info = header.common_info()
        if n_spectra < nx * ny:
            info["Note"] = f"incomplete grid: {n_spectra} of {nx * ny} spectra measured"
        metadata: dict = {"Binary header": binary}
        grid = GridData(name=path.name, source_path=path, source_format=self.name,
                        channels=channels, metadata=metadata, info=info,
                        sweep=Axis(name="Bias", unit="V", values=table[:, 0].astype(float) * 1e-3))
        if params_file is not None:
            metadata["Parameters (.specgrid.dat)"] = dict(header.entries)
            self._set_frame(grid, header, binary)
            grid.topography = CreatecImageReader().read(params_file)[0]
        return [grid]

    @staticmethod
    def _set_frame(grid: GridData, header: CreatecHeader, binary: dict) -> None:
        """Grid size, centre and angle from the image frame: the grid lies in the image (its centre and step in
        image pixels), so it turns with the image (:meth:`.CreatecHeader.frame_centre_m`, ``scan_angle``)."""
        image_w, image_h = header.xy_size_m()
        num_x, num_y = header.integer("Num.X"), header.integer("Num.Y")
        if num_x <= 0 or num_y <= 0:
            return
        px_x, px_y = image_w / num_x, image_h / num_y
        (nx, ny), (sx, sy) = binary["Grid points"], binary["Grid step [px]"]
        cx, cy = binary["Grid centre [px]"]
        x_offset, y_offset = header.frame_centre_m()
        angle = header.scan_angle()
        u, v, a = (cx - num_x / 2) * px_x, -(cy - num_y / 2) * px_y, math.radians(angle)
        grid.x_size, grid.y_size = nx * max(sx, 1) * px_x, ny * max(sy, 1) * px_y
        grid.x_offset = x_offset + u * math.cos(a) - v * math.sin(a)
        grid.y_offset = y_offset + u * math.sin(a) + v * math.cos(a)
        grid.angle = angle
