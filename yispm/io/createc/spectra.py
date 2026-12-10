# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""ASCII data files: vertical spectroscopy (``.vert``), lateral
manipulation (``.lat``), time spectroscopy (``.tspec``) and PLL frequency
sweeps (``.pllspec``).

All share the 16384-byte parameter header ending with ``DATA``; the data
follow as text.  ``.vert`` (``[ParVERT32]``), after a CRLF::

    npoints  xpos_dac  ypos_dac  channellist  outchannellist  channelcount  outchannelcount  xpos_nm  ypos_nm
    idx  V[mV]  Z[mV]  (X[mV] if outchannelcount = 3)  channel 1 ... channel n
    ...

(``[ParVERT30]`` has only the first 4 numbers; ``[ParVERT33]`` adds a 10th.)
Channel names come from the channel-list bit mask
(:data:`header.SPEC_CHANNEL_BITS`); signals are in DAC units and converted
like images.  The Z column (mV) is the Z offset applied during the sweep
(zero when Z is kept constant) and is converted with ZPiezoconst, assuming -
as stated in the format's manual - that it already includes the Z
high-voltage gain.  ``xpos_nm``/``ypos_nm`` are the image offset
(``OffsetX[nm]``) plus the DAC position "relative to the actual scan offset
point" (the manual), × Xpiezoconst × GainX × 20 / 2^20 (checked on real
files), in the file's axes whose Y grows down the image (the offset being the
middle of its top edge): :func:`vert_position` gives the place in the
program's axes, in the frame of the images.

The bias usually sweeps forward and back within one file (``Vpoint*`` ramps,
e.g. 20 points at 2.5 V, ramp to -1 V, ramp back to 2.5 V, 20 points at
2.5 V).  The reader splits every signal into a forward and a backward channel
on the bias values of the forward ramp; the points at constant bias are left
out (counted in the Info).  With a constant bias and a Z ramp the sweep axis
is Z (I(z) spectroscopy); with neither, the point index (time trace).

Spectra along a line are saved as separate files ``<name>.L0001.VERT``,
``<name>.L0002.VERT`` ...; :func:`line_series` groups them and
:func:`read_vert_line` combines a series into one line spectroscopy.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np

from ...core.data import Axis, Channel, GridData, SpectrumData, spectra_to_line
from ...core.units import format_quantity
from ...processing.spectra import forward_backward, resample
from .._common import find_file, floats, numeric_rows, pad_columns
from ..registry import FileReader, ReaderError, register_reader
from .header import (ANGSTROM, HEADER_SIZE, IMAGE_CHANNEL_BITS, SPEC_CHANNEL_BITS, SPEC_GAIN_KEYS,
                     CreatecHeader, convert_signal, decode_channels)
from .image import CreatecImageReader

# Column layout of .vert files older than version 3.0.
OLD_VERT_COLUMNS = ["Index", "Current", "Lock-in X", "V", "Z", "di2", "di3", "di4",
                    "ADC0", "ADC1", "ADC2", "ADC3", "DAC0"]
# Columns written by the spectroscopy output (not measured): bias, Z offset, lateral X.
OUTPUT_SIGNALS = ("Bias", "Z", "X")


def _read_ascii_block(raw: bytes, count_line: bool = True) -> tuple[list[float], list[str] | None, np.ndarray]:
    """Return (numbers of the first "count" line, column names if present, table)."""
    lines = raw[HEADER_SIZE:].decode("cp1252", errors="replace").splitlines()
    lines = [line for line in lines if line.strip()]
    if not lines:
        raise ReaderError("No data after the parameter header")
    first = floats(lines[0]) if count_line else []
    names = None
    body = lines[1:] if count_line else lines
    if body and re.search(r"[A-DF-Za-df-z]", body[0]):  # a text line (ignore exponent 'e'/'E')
        names = [c.strip() for c in re.split(r"\t|\s{2,}", body[0].strip()) if c.strip()]
        body = body[1:]
    table = pad_columns(numeric_rows(body))
    if table.size == 0:
        raise ReaderError("No numeric data rows")
    return first, names, table


def vert_position(header: CreatecHeader, x: float, y: float) -> tuple[float, float]:
    """The place on the sample (m, the program's axes: Y up) of a spectrum saved at ``x``, ``y`` (m; ``xpos_nm``,
    ``ypos_nm``: the file's axes, Y down the image): the scan offset plus the tip's place relative to it, in the
    scan frame (:meth:`.CreatecHeader.sample_point`) — as the images' frames, so that it lands where it was taken."""
    return header.sample_point(x, y)


class _CreatecAsciiReader(FileReader):
    vendor = "Createc"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        tag = getattr(cls, "magic", b"")
        if tag and head.startswith(tag):
            return 100
        return 60 if cls.matches_name(path) and head.startswith(b"[") else 0


@register_reader
class CreatecVertReader(_CreatecAsciiReader):
    name = "Vertical spectroscopy"
    patterns = ("*.vert",)
    data_kind = "spectrum"
    magic = b"[ParVERT"

    def read(self, path: Path) -> list[SpectrumData]:
        path = Path(path)
        raw = path.read_bytes()
        header = CreatecHeader(raw)
        first, names, table = _read_ascii_block(raw)
        ncols = table.shape[1]
        layout = self._layout(header.version, first, ncols, names)
        if "V" not in layout[:ncols]:
            raise ReaderError("Bias column not found in VERT file")
        # A spectrum stopped early ends with rows of zeros: not measured.
        measured = ~np.all(table[:, 1:] == 0, axis=1)
        stop = int(np.flatnonzero(measured)[-1]) + 1 if measured.any() else 0
        table = table.copy()
        table[stop:, 1:] = np.nan
        signals = [self._signal(name, table[:, k], header)
                   for k, name in enumerate(layout[:ncols]) if name != "Index"]
        outputs = {s[0]: s for s in signals if s[0] in OUTPUT_SIGNALS}

        info = header.common_info()
        meta = dict(header.entries)
        meta["DATA line"] = " ".join(f"{v:g}" for v in first)
        if stop < len(table):
            info["Note"] = f"incomplete spectrum: stopped after {stop} of {len(table)} points"
        # Sweep axis: the bias, or Z for I(z) spectroscopy at constant bias.
        swept = next(((n, ramps) for n in ("Bias", "Z") if n in outputs
                      and (ramps := forward_backward(outputs[n][2])) is not None), None)
        swept_name, swept_values = (swept[0], outputs[swept[0]][2]) if swept else ("", None)
        if swept is None:  # nothing swept: a time trace
            forward, backward = slice(None), None
            sweep = Axis(name="Point", unit="", values=np.arange(len(table), dtype=float))
        else:
            forward, backward = swept[1]
            unit = outputs[swept_name][1]
            sweep = Axis(name=swept_name, unit=unit, values=swept_values[forward])
            two_way = backward is not None or self._programmed_back_and_forth(header, swept_name)
            info["Sweep"] = (f"{format_quantity(swept_values[forward.start], unit, 4)} → "
                             f"{format_quantity(swept_values[forward.stop - 1], unit, 4)}"
                             f"{' and back' if two_way else ''}, {len(sweep)} points")
            used = ~np.isfinite(swept_values)  # not measured: not counted below
            for part in (forward, backward):
                if part is not None:
                    used[part] = True
            if not used.all():
                info["Points not shown"] = (f"{int((~used).sum())} "
                                            f"(constant {swept_name.lower()} before/after the sweep)")

        channels = []
        for name, unit, values, conversion in signals:
            if name == swept_name:
                continue
            if name in OUTPUT_SIGNALS and not np.nanmax(values) > np.nanmin(values):
                continue  # an output kept constant (e.g. Z offset 0): nothing to plot
            if swept is None or not two_way:
                channels.append(Channel(name=name, unit=unit, data=values[forward], meta=conversion))
                continue
            channels.append(Channel(name=name, unit=unit, data=values[forward], direction="forward",
                                    meta=conversion))
            if backward is not None:
                back = resample(swept_values[backward], values[backward], sweep.values)
            else:  # programmed but not measured (spectrum stopped during the forward sweep)
                back = np.full(len(sweep), np.nan)
            channels.append(Channel(name=name, unit=unit, data=back, direction="backward", meta=conversion))

        position = None
        if len(first) >= 9:
            position = vert_position(header, first[7] * 1e-9, first[8] * 1e-9)
            info["Position"] = f"x = {first[7]:.3f} nm, y = {first[8]:.3f} nm"  # (as written in the file)
        info["Points"] = int(first[0]) if first else len(table)
        return [SpectrumData(name=path.name, source_path=path, source_format=self.name,
                             channels=channels, metadata=meta, info=info, x=sweep, position=position)]

    @staticmethod
    def _signal(name: str, data: np.ndarray, header: CreatecHeader) -> tuple[str, str, np.ndarray, dict]:
        """(name, SI unit, converted values, conversion notes) of one column."""
        if name == "V":
            return "Bias", "V", data * 1e-3, {}
        if name == "Z":
            piezo = header.number("ZPiezoconst", default=math.nan)
            if math.isfinite(piezo):
                return "Z", "m", data * 1e-3 * piezo * ANGSTROM, {"conversion": "Z[mV]*1e-3*ZPiezoconst (gain included)"}
            return "Z", "V", data * 1e-3, {}
        if name == "X":
            return "X", "V", data * 1e-3, {}
        converted, unit, conversion = convert_signal(name, data, header, SPEC_GAIN_KEYS)
        return name, unit, converted, conversion

    @staticmethod
    def _programmed_back_and_forth(header: CreatecHeader, swept_name: str) -> bool:
        """True if the sweep table of the header (``Vpoint*`` / ``Zpoint*``) goes forward and back.

        Used for spectra stopped during the forward sweep, so that they get the
        same (empty) backward channels as the other spectra of their line.
        """
        prefix, key = ("Vpoint", "V") if swept_name == "Bias" else ("Zpoint", "z")
        times, values = [], []
        for i in range(16):
            t, v = header.number(f"{prefix}{i}.t"), header.number(f"{prefix}{i}.{key}")
            if not (math.isfinite(t) and math.isfinite(v)) or (times and t <= times[-1]):
                break
            times.append(t)
            values.append(v)
        ramps = forward_backward(np.array(values), min_points=2) if len(values) > 1 else None
        return ramps is not None and ramps[1] is not None

    @staticmethod
    def _layout(version: str, first: list[float], ncols: int, names: list[str] | None) -> list[str]:
        if not version.upper().startswith("[PARVERT3") and ncols == len(OLD_VERT_COLUMNS):
            return OLD_VERT_COLUMNS
        out_count = int(first[6]) if len(first) >= 7 else 2
        base = ["Index", "V", "Z", "X"][:1 + out_count]
        channel_list = int(first[3]) if len(first) >= 4 else 0
        layout = base + decode_channels(channel_list, SPEC_CHANNEL_BITS)
        if len(layout) == ncols:
            return layout
        if names and len(names) == ncols:  # a column-name line was present
            standard = {"idx": "Index", "index": "Index", "count": "Index", "v": "V",
                        "bias": "V", "z": "Z", "x": "X"}
            return [standard.get(n.split("[")[0].strip().lower(), n) for n in names]
        return base + [f"Channel {k + 1}" for k in range(ncols - len(base))]


_LINE_FILE = re.compile(r"^(?P<base>.*)\.L(?P<index>\d+)(?P<rest>(?:\.R\d+)?\.VERT)$", re.IGNORECASE)


def line_index(path: Path) -> int | None:
    """Index of a line-spectroscopy file, e.g. 3 for ``A230512.101010.L0003.VERT``."""
    match = _LINE_FILE.match(Path(path).name)
    return int(match.group("index")) if match else None


def line_series(paths: list[Path]) -> tuple[dict[str, list[Path]], list[Path]]:
    """Split files into .vert line spectroscopies and other files.

    Files ``<name>.L0001.VERT``, ``<name>.L0002.VERT`` ... of the same folder
    belong to one series (``<name>.L*.VERT``); each series is sorted by its L
    index.  Returns ({series name: files}, other files).
    """
    series: dict[str, list[Path]] = {}
    others: list[Path] = []
    for path in map(Path, paths):
        match = _LINE_FILE.match(path.name)
        if match:
            key = str(path.parent / f"{match.group('base')}.L*{match.group('rest')}")
            series.setdefault(key, []).append(path)
        else:
            others.append(path)
    return {k: sorted(v, key=lambda p: line_index(p)) for k, v in series.items()}, others


def read_vert_line(paths: list[Path]) -> GridData:
    """Combine ``*.L0001.VERT`` ... files of a line spectroscopy into one GridData.

    The position axis comes from the tip positions saved in each file.  The
    image the line was taken on (``LinkFilename``) is attached as topography
    when it is in the same folder.
    """
    paths = sorted((Path(p) for p in paths), key=lambda p: (line_index(p) or 0, p.name))
    spectra = [CreatecVertReader().read(p)[0] for p in paths]
    match = _LINE_FILE.match(paths[0].name)
    base = match.group("base") if match else paths[0].stem
    line = spectra_to_line(spectra, name=f"{base} (line, {len(spectra)} spectra)")
    indices = [line_index(p) for p in paths]
    notes = []
    if None not in indices:
        line.info["Spectra"] = f"L{min(indices):04d} – L{max(indices):04d} ({len(paths)} files)"
        missing = sorted(set(range(min(indices), max(indices) + 1)) - set(indices))
        if missing:
            notes.append(f"missing: {', '.join(f'L{k:04d}' for k in missing[:10])}")
    stopped = [f"L{line_index(p) or 0:04d}" for p, s in zip(paths, spectra) if "Note" in s.info]
    if stopped:
        notes.append(f"stopped before the end: {', '.join(stopped[:10])}")
    if notes:
        line.info["Note"] = "; ".join(notes)
    if line.positions is not None:
        (x0, y0), (x1, y1) = line.positions[0, 0], line.positions[0, -1]
        line.info["Line"] = (f"({x0 * 1e9:.2f}, {y0 * 1e9:.2f}) nm → ({x1 * 1e9:.2f}, {y1 * 1e9:.2f}) nm, "
                             f"length {format_quantity(line.x_size, 'm', 4)}")
    header = CreatecHeader(paths[0].read_bytes())
    image_name = header.get("LinkFilename")
    if image_name:
        image_path = find_file(paths[0].parent, image_name)  # (whatever its capitals: Linux)
        if image_path is not None:
            line.topography = CreatecImageReader().read(image_path)[0]
        line.info["Linked image"] = image_name + ("" if image_path is not None else " (not in this folder)")
    return line


def _generic_spectrum(reader: FileReader, path: Path, layout: list[str], x_name: str,
                      x_unit: str, x_values_col: int | None, header: CreatecHeader,
                      table: np.ndarray, convert: bool, extra_info: dict) -> SpectrumData:
    ncols = table.shape[1]
    if x_values_col is None:
        sweep = Axis(name="Point", unit="", values=np.arange(table.shape[0], dtype=float))
    else:
        sweep = Axis(name=x_name, unit=x_unit, values=table[:, x_values_col])
    channels = []
    for k in range(ncols):
        if k == x_values_col or layout[k] in ("Index", "Count"):
            continue
        if convert:
            data, unit, meta = convert_signal(layout[k], table[:, k], header)
        else:
            data, unit, meta = table[:, k], "a.u.", {}
        channels.append(Channel(name=layout[k], unit=unit, data=data, meta=meta))
    info = header.common_info()
    info.update(extra_info)
    return SpectrumData(name=path.name, source_path=path, source_format=reader.name,
                        channels=channels, metadata=dict(header.entries), info=info, x=sweep)


@register_reader
class CreatecLatReader(_CreatecAsciiReader):
    """Lateral manipulation: Z, current and tip position recorded along the path."""

    name = "Lateral manipulation"
    patterns = ("*.lat",)
    data_kind = "spectrum"
    magic = b"[ParLAT"
    experimental = True

    def read(self, path: Path) -> list[SpectrumData]:
        path = Path(path)
        raw = path.read_bytes()
        header = CreatecHeader(raw)
        first, names, table = _read_ascii_block(raw)
        ncols = table.shape[1]
        channels = decode_channels(int(first[2]), SPEC_CHANNEL_BITS) if len(first) >= 3 else []
        if len(channels) == ncols:
            layout, convert = channels, True
        elif names and len(names) == ncols:
            layout, convert = names, False
        elif ncols == 4:
            layout, convert = ["Z", "Current", "X", "Y"], False
        else:
            layout, convert = [f"Column {k + 1}" for k in range(ncols)], False
        extra = {"Manipulation mode": int(first[1]) if len(first) >= 2 else "?"}
        return [_generic_spectrum(self, path, layout, "", "", None, header, table, convert, extra)]


@register_reader
class CreatecTimeSpecReader(_CreatecAsciiReader):
    name = "Time spectroscopy"
    patterns = ("*.tspec", "*.timespec")
    data_kind = "spectrum"
    magic = b""
    experimental = True

    def read(self, path: Path) -> list[SpectrumData]:
        path = Path(path)
        raw = path.read_bytes()
        header = CreatecHeader(raw)
        first, names, table = _read_ascii_block(raw)
        ncols = table.shape[1]
        channels = decode_channels(int(first[2]), IMAGE_CHANNEL_BITS) if len(first) >= 3 else []
        if channels and ncols == len(channels) + 2:
            layout = ["Count", "Time"] + channels
            return [_generic_spectrum(self, path, layout, "Time", "s", 1, header, table, True, {})]
        if channels and ncols == len(channels) + 1:
            layout = ["Count"] + channels
            return [_generic_spectrum(self, path, layout, "", "", None, header, table, True, {})]
        layout = names if names and len(names) == ncols else [f"Column {k + 1}" for k in range(ncols)]
        return [_generic_spectrum(self, path, layout, layout[0], "", 0, header, table, False, {})]


@register_reader
class CreatecPllSpecReader(_CreatecAsciiReader):
    """AFM PLL frequency sweep: Count, f set [Hz], 2 reserved, phase [deg], amplitude [nm], PLL phase set [deg]."""

    name = "PLL frequency sweep"
    patterns = ("*.pllspec", "*.pllscan")
    data_kind = "spectrum"
    magic = b""

    def read(self, path: Path) -> list[SpectrumData]:
        path = Path(path)
        raw = path.read_bytes()
        header = CreatecHeader(raw)
        _, _, table = _read_ascii_block(raw, count_line=False)
        if table.shape[1] < 7:
            raise ReaderError("Expected 7 columns in a PLL sweep file")
        sweep = Axis(name="Frequency", unit="Hz", values=table[:, 1])
        channels = [Channel(name="Phase", unit="deg", data=table[:, 4]),
                    Channel(name="Amplitude", unit="m", data=table[:, 5] * 1e-9),
                    Channel(name="PLL phase set", unit="deg", data=table[:, 6])]
        return [SpectrumData(name=path.name, source_path=path, source_format=self.name,
                             channels=channels, metadata=dict(header.entries),
                             info=header.common_info(), x=sweep)]
