# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""AFM files with a ``\\*File list`` text header (``.spm``, ``.000``, ``.001`` ...).

Text header of ``\\Key: value`` lines in sections (``\\*File list``,
``\\*Scanner list``, ``\\*Ciao scan list``, one ``\\*Ciao image list`` per
channel ...) ending with ``\\*File list end``; the header size is the first
``\\Data length``.  Each channel gives ``Data offset``, ``Data length``,
``Samps/line``, ``Number of lines`` and its scale, e.g.::

    \\@2:Image Data: S [ZSensor] "Height Sensor"
    \\@2:Z scale: V [Sens. ZsensSens] (0.00000000572205 V/LSB) 0.3020446 V
    \\@Sens. ZsensSens: V 906.6849 nm/V          (in the scan or scanner list)

value = raw × 5.72205e-9 V/LSB × 906.6849 nm/V.
Data are little-endian integers.  Version 9.x files store every channel with 4
bytes even when ``Bytes/pixel`` says 2 (the size is taken from ``Data
length``); the stored values are then on the 16-bit scale, so the V/LSB
factor applies unchanged (checked on real files: Height and Height Sensor
agree, deflection errors are ~nm).  The first stored line is the bottom one
(rows are flipped).  A channel that was not
scanned completely has fewer lines; its height is scaled accordingly.

Force curves (``\\*Force file list``) are read EXPERIMENTALLY: two segments
(extend, retract) against the Z ramp given by "Ramp size"/"Z scan size".
"""

from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np

from ...core.data import Axis, Channel, ImageData, SpectrumData
from ...core.units import parse_unit
from .._common import floats
from ..registry import FileReader, ReaderError, register_reader

_SCALE_RE = re.compile(  # units may contain parentheses, e.g. "log(Arb)/LSB"
    r"^\s*V\s*(?:\[(?P<soft>[^\]]*)\])?\s*\((?P<hard>[-+\d.eE]+)\s*(?P<unit>.*?)/LSB\)\s*"
    r"(?P<value>[-+\d.eE]+)?\s*(?P<value_unit>.*)$")


def _clean_unit(unit: str) -> str:
    """These files write µ as '~' and degrees as 'º'."""
    return unit.strip().replace("~", "µ").replace("º", "deg").replace("°", "deg")


def parse_header(text: str) -> list[tuple[str, dict[str, str]]]:
    """``[(section name, {key: value})]`` in file order (sections can repeat)."""
    sections: list[tuple[str, dict[str, str]]] = []
    current: dict[str, str] | None = None
    for line in text.splitlines():
        if line.startswith("\\*"):
            name = line[2:].strip()
            if name.lower() == "file list end":
                break
            current = {}
            sections.append((name, current))
        elif line.startswith("\\") and current is not None:
            key, sep, value = line[1:].partition(": ")
            if not sep:
                key, value = line[1:].rstrip(":"), ""
            current[key.strip()] = value.strip()
    return sections


class _Header:
    def __init__(self, raw: bytes):
        end = raw.find(b"\\*File list end")
        if end < 0:
            raise ReaderError("Header end ('\\*File list end') not found")
        self.sections = parse_header(raw[:end].decode("latin-1"))
        # "@Sens. ZsensSens: V 906.6849 nm/V" -> {"Sens. ZsensSens": (906.6849, "nm/V")}
        self.sensitivities: dict[str, tuple[float, str]] = {}
        for _, entries in self.sections:
            for key, value in entries.items():
                match = re.match(r"^V\s+([-+\d.eE]+)\s*(.*)$", value)
                if key.startswith("@Sens.") and match:
                    self.sensitivities.setdefault(key[1:].strip(), (float(match.group(1)), match.group(2).strip()))

    def metadata(self) -> dict[str, dict[str, str]]:
        """Sections for the Info tab; repeated ones ("Ciao image list") are numbered."""
        titles = [title for title, _ in self.sections]
        result, seen = {}, {}
        for title, entries in self.sections:
            if titles.count(title) > 1:
                seen[title] = seen.get(title, 0) + 1
                title = f"{title} #{seen[title]}"
            result[title] = entries
        return result

    def section(self, name: str) -> dict[str, str]:
        return next((entries for title, entries in self.sections if title.lower() == name.lower()), {})

    def all_sections(self, name: str) -> list[dict[str, str]]:
        return [entries for title, entries in self.sections if title.lower() == name.lower()]

    def find(self, *keys: str) -> str | None:
        """First value of any of ``keys`` (also with an '@n:' prefix) in any section."""
        wanted = [k.lower() for k in keys]
        for _, entries in self.sections:
            for key, value in entries.items():
                bare = re.sub(r"^@(\d+:)?", "", key).lower()
                if bare in wanted:
                    return value
        return None

    def scale(self, value: str) -> tuple[float, str, str]:
        """Factor raw -> SI, the SI unit and a description, from a 'Z scale' value."""
        match = _SCALE_RE.match(value or "")
        if not match:
            return 1.0, "a.u.", "no scale found: raw values"
        hard = float(match.group("hard"))
        hard_factor, hard_unit = parse_unit(_clean_unit(match.group("unit")))
        factor, unit = hard * hard_factor, hard_unit
        note = f"raw × {hard:g} {match.group('unit')}/LSB"
        soft = (match.group("soft") or "").strip()
        if soft and soft in self.sensitivities:
            sens, sens_unit = self.sensitivities[soft]
            numerator, _, denominator = _clean_unit(sens_unit).partition("/")
            if numerator:
                num_factor, unit = parse_unit(numerator)
                den_factor = parse_unit(denominator)[0] if denominator else 1.0
                factor *= sens * num_factor / den_factor
            else:
                factor *= sens
            note += f" × {sens:g} {sens_unit} ({soft})"
        return factor, unit or "a.u.", note


def _channel_name(entries: dict[str, str]) -> str:
    value = next((v for k, v in entries.items() if k.endswith("Image Data")), "")
    quoted = re.search(r'"([^"]*)"', value)
    if quoted and quoted.group(1):
        return quoted.group(1)
    bracket = re.search(r"\[([^\]]*)\]", value)
    return bracket.group(1) if bracket and bracket.group(1) else (value or "Channel")


def _read_block(raw: bytes, entries: dict[str, str], count: int) -> np.ndarray:
    """The ``count`` raw values of a channel (2 or 4 bytes each, from ``Data length``)."""
    offset = int((floats(entries.get("Data offset", "")) or [0])[0])
    length = int((floats(entries.get("Data length", "")) or [0])[0])
    declared = int((floats(entries.get("Bytes/pixel", "")) or [2])[0])
    bpp = length // count if count and length // count in (2, 4) else declared
    if offset + count * bpp > len(raw):
        raise ReaderError("Data block outside the file (truncated file?)")
    dtype = "<i4" if bpp == 4 else "<i2"
    return np.frombuffer(raw, dtype, count=count, offset=offset).astype(float)


@register_reader
class NanoscopeReader(FileReader):
    name = "AFM data"
    vendor = "Bruker NanoScope"
    patterns = ("*.spm", "*.[0-9][0-9][0-9]", "*.pfc")  # older files: .000, .001, ...
    data_kind = "mixed"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        first = head.lstrip()[:40]
        if first.startswith(b"\\*") and b"file list" in first.lower() \
                and not first.startswith(b"\\*Surface file list"):  # "\*File list", "\*Force file list" (not .spm of
            return 100                                               # another kind: "\*Surface file list")
        return 0

    def read(self, path: Path) -> list:
        path = Path(path)
        raw = path.read_bytes()
        header = _Header(raw)
        if header.all_sections("Ciao force image list") or header.sections[0][0].lower().startswith("force"):
            return self._read_force(path, raw, header)
        images = header.all_sections("Ciao image list")
        if not images:
            raise ReaderError("No image channel found in the file")
        return self._read_images(path, raw, header, images)

    # ------------------------------------------------------------- images
    def _read_images(self, path, raw, header: _Header, images) -> list[ImageData]:
        scan = header.section("Ciao scan list")
        planned_lines = int(floats(scan.get("Lines", "0"))[0]) if scan.get("Lines") else 0
        groups: dict[tuple, list[Channel]] = {}
        frames: dict[tuple, tuple[float, float, str]] = {}
        for entries in images:
            cols = int(floats(entries.get("Samps/line", "0"))[0])
            rows = int(floats(entries.get("Number of lines", "0"))[0])
            if cols <= 0 or rows <= 0:
                continue
            values = _read_block(raw, entries, rows * cols)
            scale_value = next((v for k, v in entries.items() if k.endswith("Z scale")), "")
            factor, unit, note = header.scale(scale_value)
            data = (values * factor).reshape(rows, cols)[::-1, :]  # first stored line = bottom
            direction = {"retrace": "backward", "trace": "forward"}.get(
                entries.get("Line Direction", "").lower(), "")
            channel = Channel(name=_channel_name(entries), unit=unit, data=data, direction=direction,
                              meta={"conversion": note, "Line Direction": entries.get("Line Direction", "")})
            width, height, xy_unit = self._frame(entries, scan, rows, planned_lines)
            key = (rows, cols, round(height, 15))
            groups.setdefault(key, []).append(channel)
            frames[key] = (width, height, xy_unit)

        metadata = header.metadata()
        info = self._info(header)
        angle = (floats(scan.get("Rotate Ang.", "")) or [0.0])[0]
        datasets = []
        for key, channels in groups.items():
            width, height, xy_unit = frames[key]
            name = path.name if len(groups) == 1 else f"{path.name} ({key[1]}×{key[0]})"
            extra = dict(info)
            if planned_lines and key[0] < planned_lines:
                extra["Note"] = f"incomplete image: {key[0]} of {planned_lines} lines"
            datasets.append(ImageData(name=name, source_path=path, source_format=self.name,
                                      channels=channels, metadata=metadata, info=extra,
                                      x_size=width, y_size=height, xy_unit=xy_unit, angle=angle))
        return datasets

    @staticmethod
    def _frame(entries, scan, rows: int, planned_lines: int) -> tuple[float, float, str]:
        """(width, height, unit) of a channel; partial images are as high as their lines."""
        text = entries.get("Scan Size") or scan.get("Scan Size", "")
        numbers = floats(text)
        unit_text = re.sub(r"[-+\d.eE\s]+", " ", text).split()
        factor, unit = parse_unit(_clean_unit(unit_text[-1] if unit_text else "nm"))
        if not numbers:
            return 0.0, 0.0, "m"
        width = numbers[0] * factor
        height = (numbers[1] if len(numbers) > 1 else numbers[0]) * factor
        if planned_lines and 0 < rows < planned_lines:
            height *= rows / planned_lines
        return width, height, unit or "m"

    @staticmethod
    def _info(header: _Header) -> dict:
        info: dict = {}
        files = header.sections[0][1] if header.sections else {}
        if files.get("Date"):
            info["Date"] = files["Date"]
        mode = header.find("MicroscopeList")
        if mode:
            quoted = re.search(r'"([^"]*)"', mode)
            info["Mode"] = quoted.group(1) if quoted else mode
        scan = header.section("Ciao scan list")
        if scan.get("Scan Rate"):
            info["Scan rate"] = (floats(scan["Scan Rate"])[0], "Hz")
        if files.get("Version"):
            info["Version"] = files["Version"]
        return info

    # ------------------------------------------------------- force curves
    def _read_force(self, path, raw, header: _Header) -> list[SpectrumData]:
        channels_entries = header.all_sections("Ciao force image list")
        if not channels_entries:
            raise ReaderError("No force curve channel found")
        force = header.section("Ciao force list")
        size_value = header.find("Ramp size Zsweep", "Z scan size", "Ramp size")
        start_value = header.find("Ramp offset Zsweep", "Z scan start", "Ramp offset")
        ramp_size, z_unit = self._ramp(header, size_value)
        ramp_start, _ = self._ramp(header, start_value)
        channels: list[Channel] = []
        n_points = 0
        for entries in channels_entries:
            counts = [int(v) for v in floats(entries.get("Samps/line", ""))] or [0]
            total = sum(counts[:2]) if len(counts) >= 2 else 2 * counts[0]
            if total <= 0:
                continue
            values = _read_block(raw, entries, total)
            scale_value = next((v for k, v in entries.items() if k.endswith("Z scale")), "")
            factor, unit, note = header.scale(scale_value)
            n_extend = counts[0] if len(counts) >= 2 else total // 2
            segments = (("extend", values[:n_extend]), ("retract", values[n_extend:]))
            name = _channel_name(entries)
            for label, segment in segments:
                n = len(segment)
                z = np.linspace(ramp_start, ramp_start + ramp_size, n) if n else np.zeros(0)
                channels.append(Channel(name=name, unit=unit, data=segment * factor,
                                        direction="forward" if label == "extend" else "backward",
                                        x=z, meta={"conversion": note, "segment": label}))
                n_points = max(n_points, n)
        if not channels:
            raise ReaderError("Empty force curve")
        axis = Axis(name="Z", unit=z_unit, values=np.linspace(ramp_start, ramp_start + ramp_size, n_points))
        info = self._info(header)
        info["Note"] = "experimental force-curve reader: please check against the instrument's own analysis"
        return [SpectrumData(name=path.name, source_path=path, source_format="AFM force curve",
                             channels=channels, metadata=header.metadata(), info=info, x=axis)]

    @staticmethod
    def _ramp(header: _Header, value: str | None) -> tuple[float, str]:
        """A ramp parameter in metres: displayed value (V) × its Z sensitivity (nm/V)."""
        if not value:
            return 0.0, "m"
        match = _SCALE_RE.match(value)
        if match and match.group("value"):
            volts = float(match.group("value"))
            soft = (match.group("soft") or "").strip()
            if soft in header.sensitivities:
                sens, sens_unit = header.sensitivities[soft]
                numerator = _clean_unit(sens_unit).partition("/")[0]
                factor, unit = parse_unit(numerator or "nm")
                return volts * sens * factor, unit
            return volts, "V"
        numbers = floats(value)
        return (numbers[0] * 1e-9, "m") if numbers else (0.0, "m")
