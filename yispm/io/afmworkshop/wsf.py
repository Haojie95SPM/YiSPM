# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Images saved as text (``.wsf``), one channel per file.

No specification was found and no example file was available: the layout follows the description of the format by
open-source readers, to be checked on real files (docs/FILE_FORMATS.md):

* the first line is the file's name; then empty lines;
* the header: ``Key: value`` lines — ``Pixels in X``, ``Lines in Y``, ``X Range`` and ``Y Range`` (µm),
  ``Display Type`` (the channel: ``Z_DRIVE``, ``Z_SENSE``, ``Z_ERR``, ``L-R``, ``T-B``, ``T+B``, ``Z_PHASE``,
  ``Z_AMPL``, ``Aux ADC 1``, ``Aux ADC 2``), sometimes ``Units``; a unit may follow a key in brackets, e.g.
  ``Scan Rate (Hz)`` —, ended by an empty line;
* the values: ``Lines in Y`` rows of ``Pixels in X`` numbers, the first row taken as the top one.

Without ``Units`` the values are in nm for the Z signals (``Z_DRIVE``, ``Z_SENSE``) and in mV for the others.
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from ...core.data import Channel, ImageData
from ...core.units import parse_quantity, parse_unit
from .._common import check_size, to_int
from ..registry import FileReader, ReaderError, register_reader

# the channels (Display Type) and their names here
CHANNEL_NAMES = {"Z_DRIVE": "Z drive", "Z_SENSE": "Z sensor", "Z_ERR": "Z error", "Z_PHASE": "Phase",
                 "Z_AMPL": "Amplitude", "L-R": "Lateral (L-R)", "T-B": "Deflection (T-B)", "T+B": "Sum (T+B)",
                 "AUX ADC 1": "Aux ADC 1", "AUX ADC 2": "Aux ADC 2"}
NM_CHANNELS = ("Z_DRIVE", "Z_SENSE")  # without "Units": in nm; the others listed in mV
MV_CHANNELS = ("Z_ERR", "L-R", "T-B", "T+B", "Z_PHASE", "Z_AMPL", "AUX ADC 1", "AUX ADC 2")
_SEPARATORS = re.compile(r"[\s,;]+")


def _marked(head: bytes, key: bytes) -> bool:
    """``key`` at the start of a line of ``head``."""
    return any(head.find(b + key) >= 0 for b in (b"\n", b"\r"))


def _field(header: dict[str, str], name: str) -> tuple[str, str] | None:
    """(value, unit of the key) of field ``name`` ("X Range" also matches "X Range (um)"), else None."""
    wanted = name.lower()
    for key, value in header.items():
        bare, _, rest = key.partition("(")
        if bare.strip().lower() == wanted:
            return value, rest.rstrip(")").strip()
    return None


@register_reader
class WSFReader(FileReader):
    name = "Scan image (text)"
    vendor = "AFMWorkshop"
    patterns = ("*.wsf",)
    data_kind = "image"
    experimental = True

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if _marked(head[:1024], b"Pixels in X:") and _marked(head[:1024], b"Lines in Y:"):
            return 100
        return 10 if cls.matches_name(path) else 0

    def read(self, path: Path) -> list[ImageData]:
        path = Path(path)
        text = path.read_bytes().decode("latin-1")
        lines = text.splitlines()
        first = next((i for i, line in enumerate(lines) if line.strip().lower().startswith("pixels in x:")), None)
        if first is None:
            raise ReaderError("Not a text image of this format (no 'Pixels in X:' line)")
        start = first  # the header: the "Key: value" lines around "Pixels in X:", up to empty lines
        while start > 1 and lines[start - 1].strip():  # (line 0: the file's name)
            start -= 1
        end = first
        while end < len(lines) and lines[end].strip() and ":" in lines[end]:
            end += 1
        saved_as = lines[0].strip() if start > 0 else ""
        header: dict[str, str] = {}
        for line in lines[start:end]:
            key, colon, value = line.partition(":")
            if colon:
                header[key.strip()] = value.strip()
        sizes = {k: _field(header, k) for k in ("Pixels in X", "Lines in Y", "X Range", "Y Range")}
        missing = [k for k, v in sizes.items() if v is None]
        if missing:
            raise ReaderError(f"The header has no {', '.join(missing)}")
        nx, ny = to_int(sizes["Pixels in X"][0]), to_int(sizes["Lines in Y"][0])
        if nx <= 0 or ny <= 0:
            raise ReaderError(f"Image size {nx} × {ny} in the header")
        check_size(nx * ny)
        width = self._length(*sizes["X Range"])
        height = self._length(*sizes["Y Range"])

        values, notes = self._values("\n".join(lines[end:]), nx * ny)
        kind = (_field(header, "Display Type") or ("", ""))[0]
        factor, unit, conversion = self._unit(kind, header)
        data = (values * factor).reshape(ny, nx)  # (first row: the top one, as written)
        channel = Channel(name=CHANNEL_NAMES.get(kind.upper(), kind or "Data"), unit=unit, data=data,
                          meta={"Display Type": kind, "conversion": conversion})
        info: dict = {}
        for key in ("Date", "Time"):
            if (found := _field(header, key)) and found[0]:
                info[key] = found[0]
        if saved_as:
            info["Saved as"] = saved_as
        if notes:
            info["Note"] = "; ".join(notes)
        return [ImageData(name=path.name, source_path=path, source_format=self.name, channels=[channel],
                          metadata={"Header": header, "First line": saved_as}, info=info,
                          x_size=width, y_size=height)]

    @staticmethod
    def _length(value: str, key_unit: str) -> float:
        """A length of the header in m: the value's own unit, else the key's, else µm."""
        length, unit = parse_quantity(value, key_unit or "um")
        if not np.isfinite(length) or unit != "m" or length == 0:
            raise ReaderError(f"Scan range {value!r} {key_unit} not understood")
        return abs(length)

    @staticmethod
    def _values(text: str, count: int) -> tuple[np.ndarray, list[str]]:
        """``count`` numbers from the text after the header (a shorter image: the rest without data)."""
        tokens = [t for t in _SEPARATORS.split(text.strip()) if t]
        try:
            values = np.array(tokens[:count], dtype=float)
        except ValueError:
            numbers = []
            for token in tokens[:count]:
                try:
                    numbers.append(float(token))
                except ValueError:
                    break  # (words after the numbers)
            values = np.array(numbers, dtype=float)
        notes = []
        if values.size < count:
            if values.size == 0:
                raise ReaderError("No values after the header")
            notes.append(f"incomplete image: {values.size} of {count} values (the rest without data)")
            values = np.concatenate([values, np.full(count - values.size, np.nan)])
        return values, notes

    @staticmethod
    def _unit(kind: str, header: dict[str, str]) -> tuple[float, str, str]:
        """(factor to SI, SI unit, how) of the values."""
        given = _field(header, "Units")
        if given and given[0]:
            factor, unit = parse_unit(given[0])
            return factor, unit, f"Units: {given[0]}"
        if kind.upper() in NM_CHANNELS:
            return 1e-9, "m", f"{kind} without Units: nm"
        if kind.upper() in MV_CHANNELS:
            return 1e-3, "V", f"{kind} without Units: mV"
        return 1.0, "a.u.", f"{kind or 'channel'} without Units: unit unknown"
