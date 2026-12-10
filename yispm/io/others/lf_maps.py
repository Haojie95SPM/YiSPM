# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""LF STM maps: ``.1fl`` (a dI/dV map: a layer per bias) and ``.tfr`` (a topography) — a laboratory's binary format.

=======  =========  ===================================================================================================
Offset   Type       Field
=======  =========  ===================================================================================================
406      int32      points per line (X)
410      int32      lines (Y)
480      int16      layers (the biases of a map; 1 for a topography)
1046     float32    bias set point (mV)
1050     float32    current set point (nA)
1058     float32    scan size (Å, the frame square)
1280     float32    first bias of the sweep (V)
1284     float32    last bias of the sweep (V)
2112     uint16     the values: layers × lines × points, a layer after the other, line after line
=======  =========  ===================================================================================================

All numbers little-endian.  The values are the converter's raw counts (no scale to volts or metres is given): shown as
stored, in arbitrary units.  The order of the lines (first on top) and the biases evenly spaced from the first to the
last are assumptions not checked on real files: *experimental*.
"""

from __future__ import annotations

import struct
from pathlib import Path

import numpy as np

from ...core.data import Axis
from ..registry import FileReader, ReaderError, register_reader
from . import _shared as t

DATA_START = 2112
ANGSTROM = 1e-10


def lf_header(raw: bytes) -> dict:
    """The fields of an LF file's header (see the module's table); {} if the file is too short."""
    if len(raw) < DATA_START:
        return {}
    cols, rows = struct.unpack_from("<ii", raw, 406)
    (layers,) = struct.unpack_from("<h", raw, 480)
    bias_mv, current_na = struct.unpack_from("<ff", raw, 1046)
    (size_a,) = struct.unpack_from("<f", raw, 1058)
    first, last = struct.unpack_from("<ff", raw, 1280)
    return {"cols": cols, "rows": rows, "layers": layers, "bias_mv": bias_mv, "current_na": current_na,
            "size_a": size_a, "first_v": first, "last_v": last}


def _consistent(header: dict, size: int) -> bool:
    cols, rows, layers = header.get("cols", 0), header.get("rows", 0), header.get("layers", 0)
    return 0 < cols <= 65536 and 0 < rows <= 65536 and 0 < layers <= 65536 \
        and size >= DATA_START + 2 * cols * rows * layers


class _LfReader(FileReader):
    vendor = "Laboratory STM software (LF)"
    experimental = True
    listed = False

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if not cls.matches_name(path):
            return 0
        try:
            raw = path.read_bytes()[:DATA_START]
        except OSError:
            return 0
        return 90 if _consistent(lf_header(raw), t.file_size(path)) else 30

    @staticmethod
    def values(path: Path) -> tuple[dict, np.ndarray]:
        """The header and the values (layers, lines, points) of an LF file."""
        raw = Path(path).read_bytes()
        header = lf_header(raw)
        if not _consistent(header, len(raw)):
            raise ReaderError("The sizes in the header do not match the file's size (not an LF map?)")
        layers, rows, cols = header["layers"], header["rows"], header["cols"]
        data = t.array(raw, DATA_START, layers * rows * cols, "u16").reshape(layers, rows, cols)
        return header, data

    @staticmethod
    def information(header: dict) -> dict:
        return {"Bias set point (mV)": round(header["bias_mv"], 6), "Current set point (nA)": round(header["current_na"], 6),
                "Scan size (Å)": round(header["size_a"], 6), "Values": "raw counts, as stored"}


@register_reader
class LfMapReader(_LfReader):
    name = "LF dI/dV map"
    patterns = ("*.1fl",)
    data_kind = "grid"

    def read(self, path: Path) -> list:
        path = Path(path)
        header, data = self.values(path)
        size = header["size_a"] * ANGSTROM
        sweep = Axis(name="Bias", unit="V", values=np.linspace(header["first_v"], header["last_v"], header["layers"]))
        cube = np.moveaxis(data.astype(float), 0, 2)  # (lines, points, biases)
        metadata = {**self.information(header), "Bias sweep (V)": f"{header['first_v']:g} … {header['last_v']:g}"}
        return [t.grid(path, self.name, [t.channel("dI/dV", cube)], sweep, size, size, "m", metadata=metadata)]


@register_reader
class LfTopographyReader(_LfReader):
    name = "LF topography"
    patterns = ("*.tfr",)
    data_kind = "image"

    def read(self, path: Path) -> list:
        path = Path(path)
        header, data = self.values(path)
        size = header["size_a"] * ANGSTROM
        channels = [t.channel("Topography" if len(data) == 1 else f"Topography {k + 1}", layer)
                    for k, layer in enumerate(data)]
        return [t.image(path, self.name, channels, size, size, "m", metadata=self.information(header))]
