# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""ASCII spectroscopy / sweep files (``.dat``).

Used for bias spectroscopy, Z spectroscopy, generic sweeper, history data,
long-term chart, ...  Layout::

    Experiment<TAB>bias spectroscopy<TAB>
    Date<TAB>15.10.2020 12:34:56<TAB>
    X (m)<TAB>1.2E-9<TAB>
    ...
    [DATA]
    Bias calc (V)<TAB>Current (A)<TAB>Current [bwd] (A) ...
    -1.0E+0<TAB>...

The first column is used as the sweep axis.  Column names ``Name (unit)``
are split into name and unit; ``[bwd]`` marks backward sweeps.
"""

from __future__ import annotations

import math
from pathlib import Path

from ...core.data import Axis, Channel, SpectrumData
from ...core.units import parse_unit
from .._common import numeric_rows, pad_columns, split_name_unit, to_float
from ..registry import FileReader, ReaderError, register_reader


def channel_name(label: str) -> tuple[str, str, str]:
    """``"Current [bwd] (A)"`` -> ("Current", "A", "backward")."""
    name, unit = split_name_unit(label)
    direction = ""
    if "[bwd]" in name:
        name, direction = name.replace("[bwd]", "").strip(), "backward"
    elif "[fwd]" in name:
        name, direction = name.replace("[fwd]", "").strip(), "forward"
    return name, unit, direction


@register_reader
class NanonisSpecReader(FileReader):
    name = "Spectrum"
    vendor = "Nanonis"
    patterns = ("*.dat",)
    data_kind = "spectrum"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if head.startswith(b"["):  # .dat images start with "[Param..."
            return 0
        if b"[DATA]" in head or head.startswith(b"Experiment\t"):
            return 90
        # Long headers may push [DATA] beyond the sniffed bytes: tab-separated key/value lines.
        if cls.matches_name(path) and b"\t" in head.split(b"\n", 1)[0]:
            return 40
        return 0

    def read(self, path: Path) -> list[SpectrumData]:
        path = Path(path)
        lines = path.read_bytes().decode("latin-1").splitlines()
        try:
            data_line = next(i for i, line in enumerate(lines) if line.strip() == "[DATA]")
        except StopIteration:
            raise ReaderError("[DATA] section not found") from None
        header: dict[str, str] = {}
        for line in lines[:data_line]:
            parts = line.split("\t")
            if parts[0].strip():
                header[parts[0].strip()] = "\t".join(parts[1:]).strip()

        body = [line for line in lines[data_line + 1:] if line.strip()]
        if not body:
            raise ReaderError("No data after [DATA]")
        labels = [c for c in body[0].split("\t") if c.strip()]
        table = pad_columns(numeric_rows(body[1:], "\t"))
        if table.size == 0:
            raise ReaderError("No numeric data rows")

        x_name, x_unit, _ = channel_name(labels[0])
        x_factor, x_si = parse_unit(x_unit)
        channels = []
        for col, label in enumerate(labels[1:table.shape[1]], start=1):
            name, unit, direction = channel_name(label)
            factor, si = parse_unit(unit)
            channels.append(Channel(name=name, unit=si, data=table[:, col] * factor, direction=direction))

        position = None
        x_pos, y_pos = to_float(header.get("X (m)")), to_float(header.get("Y (m)"))
        if math.isfinite(x_pos) and math.isfinite(y_pos):
            position = (x_pos, y_pos)
        return [SpectrumData(name=path.name, source_path=path, source_format=self.name,
                             channels=channels, metadata=header, info=self._info(header),
                             x=Axis(name=x_name, unit=x_si, values=table[:, 0] * x_factor),
                             position=position)]

    @staticmethod
    def _info(header: dict[str, str]) -> dict:
        info: dict = {}
        # "Date" is empty in real files (generic sweeps); "Start time" / "Saved Date" hold it.
        for label, keys in (("Experiment", ("Experiment",)),
                            ("Date", ("Date", "Start time", "Saved Date")),
                            ("Comment", ("Comment01",))):
            value = next((header[k] for k in keys if header.get(k)), "")
            if value:
                info[label] = value
        bias = to_float(header.get("Bias>Bias (V)"))
        if math.isfinite(bias):
            info["Bias"] = (bias, "V")
        setpoint = to_float(header.get("Z-Controller>Setpoint"))
        if math.isfinite(setpoint):
            info["Set point"] = (setpoint, header.get("Z-Controller>Setpoint unit", ""))
        return info
