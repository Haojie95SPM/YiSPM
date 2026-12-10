# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Spectrum files (``.nsp``, spectrum analyzer / long-term spectrum).

EXPERIMENTAL (no sample file available): the header uses ``:TAG:`` blocks
like ``.sxm`` and ends with ``:HEADER_END:``; the data are big-endian float32
arranged as ``DATASIZEROWS`` spectra of ``DATASIZECOLS`` points.  The result
is returned as a line-type grid (one row of spectra) so it can be shown as a
time-frequency map; the reader refuses files whose size does not match.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from ...core.data import Axis, Channel, GridData
from .._common import to_float, to_int
from ..registry import FileReader, ReaderError, register_reader
from .sxm import parse_sxm_header


@register_reader
class NanonisNSPReader(FileReader):
    name = "Spectrum series (experimental)"
    vendor = "Nanonis"
    patterns = ("*.nsp",)
    data_kind = "grid"
    experimental = True

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 90 if cls.matches_name(path) and head.lstrip().startswith(b":") else 0

    def read(self, path: Path) -> list[GridData]:
        path = Path(path)
        raw = path.read_bytes()
        end = raw.find(b":HEADER_END:")
        if end < 0:
            raise ReaderError(":HEADER_END: not found")
        offset = raw.find(b"\n", end) + 1
        header = parse_sxm_header(raw[:end].decode("latin-1"))
        rows, cols = to_int(header.get("DATASIZEROWS")), to_int(header.get("DATASIZECOLS"))
        if rows <= 0 or cols <= 0 or len(raw) - offset < 4 * rows * cols:
            raise ReaderError("Data size does not match DATASIZEROWS x DATASIZECOLS")
        data = np.frombuffer(raw, ">f4", count=rows * cols, offset=offset).astype(float)
        df = to_float(header.get("DELTA_f"))
        freq = np.arange(cols) * df if math.isfinite(df) else np.arange(cols, dtype=float)
        sweep = Axis(name="Frequency" if math.isfinite(df) else "Point",
                     unit="Hz" if math.isfinite(df) else "", values=freq)
        channel = Channel(name="Spectrum", unit="a.u.", data=data.reshape(1, rows, cols))
        return [GridData(name=path.name, source_path=path, source_format=self.name,
                         channels=[channel], metadata=header, sweep=sweep,
                         info={"Note": "experimental reader"})]
