# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Binary wave files (``.ibw``, version 5) of AFM images and force curves.

A binary header (64 bytes: version, checksum, the sizes of the wave, formula, note, extended units and the
dimension labels...) and a wave header (320 bytes: the number of points, the data type — 2 float32, 4 float64, 8
int8, 0x10 int16, 0x20 int32, + 0x40 unsigned —, the wave's name, the size of its 4 dimensions, their step
``sfA`` and start ``sfB``, the data and dimension units), then the data (the first dimension fastest), the
formula, the note (``Key: value`` lines: ScanSize, XOffset, YOffset, ScanAngle, SetPoint, SpringConstant, InvOLS,
Date, Time, ...), the extended units and the dimension labels (32 bytes each, the first one the dimension's own).
Little-endian (big-endian files: the version reads backwards).

* **Images**: a 3D wave, X × Y × channels; each channel named by its label (``HeightTrace``, ``HeightRetrace``,
  ``ZSensorTrace``, ``AmplitudeRetrace``, ``UserIn0Trace``...: Trace / Retrace = forward / backward), its unit from
  the note (``<Name>Unit``) or from its name (Height, ZSensor, Deflection, Amplitude: m; Phase: deg; Current: A;
  Frequency: Hz; inputs: V; a Z sensor never calibrated — ``ZLVDTSens`` −1 — in V).  The first Y index is the bottom line (rows flipped here); retrace lines are stored
  left to right like the trace ones.  X / YOffset: the frame's centre.
* **Force curves**: a 2D wave, points × channels (``Raw`` V, ``Defl`` m, ``ZSnsr`` m...) against time; the note's
  ``Indexes`` (e.g. ``0,1008,2015``) and ``Direction`` (``NaN,1,-1``) give the segments: 1 approach (forward),
  −1 retract (backward).  Curves against the Z sensor, the force Defl × SpringConstant added.
* Other waves: their columns as curves against the first dimension.
"""

from __future__ import annotations

import math
import re
import struct
from pathlib import Path

import numpy as np

from ...core.data import Axis, Channel, ImageData, SpectrumData
from ...core.units import parse_unit
from ..registry import FileReader, ReaderError, register_reader

TYPES = {2: "f4", 4: "f8", 8: "i1", 0x10: "i2", 0x20: "i4", 0x48: "u1", 0x50: "u2", 0x60: "u4"}
UNITS_BY_NAME = (("Height", "m"), ("ZSensor", "m"), ("ZSnsr", "m"), ("Deflection", "m"), ("Defl", "m"),
                 ("Amplitude", "m"), ("Amp", "m"), ("LVDT", "m"), ("Phase", "deg"), ("Current", "A"),
                 ("Frequency", "Hz"), ("Freq", "Hz"), ("Potential", "V"), ("UserIn", "V"), ("Lateral", "V"),
                 ("Raw", "m"), ("DAC", "V"), ("Force", "N"))


def read_wave(raw: bytes) -> dict:
    """The parts of a binary wave (version 5): shape, steps, starts, units, data, note, labels, name."""
    if len(raw) < 384:
        raise ReaderError("Too short for a binary wave")
    endian = "<" if struct.unpack_from("<h", raw, 0)[0] in (1, 2, 3, 5) else ">"
    (version,) = struct.unpack_from(endian + "h", raw, 0)
    if version != 5:
        raise ReaderError(f"Binary wave version {version}: only version 5 is read (AFM files)")
    header = struct.unpack_from(endian + "hhiiii4i4iiii", raw, 0)
    formula, note_size, extended_units = header[3], header[4], header[5]
    dim_extended_units, label_sizes = header[6:10], header[10:14]
    npnts, kind = struct.unpack_from(endian + "ih", raw, 64 + 12)
    name = raw[64 + 30:64 + 62].split(b"\0")[0].decode("latin-1")
    shape = [n for n in struct.unpack_from(endian + "4i", raw, 64 + 68) if n > 0] or [npnts]
    steps = struct.unpack_from(endian + "4d", raw, 64 + 84)
    starts = struct.unpack_from(endian + "4d", raw, 64 + 116)
    units = raw[64 + 148:64 + 152].split(b"\0")[0].decode("latin-1")
    dim_units = [raw[64 + 152 + 4 * k:64 + 156 + 4 * k].split(b"\0")[0].decode("latin-1") for k in range(4)]
    if kind & 1:
        raise ReaderError("Complex waves are not supported")
    if kind not in TYPES:
        raise ReaderError(f"Wave data type {kind:#x} is not supported")
    dtype = np.dtype(endian + TYPES[kind])
    start = 384
    if start + npnts * dtype.itemsize > len(raw):
        raise ReaderError("The wave is shorter than its data (damaged file?)")
    data = np.frombuffer(raw, dtype, count=npnts, offset=start).astype(float)
    p = start + npnts * dtype.itemsize + formula
    note = raw[p:p + note_size].decode("latin-1", "replace")
    p += note_size
    if extended_units:
        units = raw[p:p + extended_units].decode("latin-1", "replace").strip("\0") or units
    p += extended_units
    for k in range(4):
        if dim_extended_units[k]:
            dim_units[k] = raw[p:p + dim_extended_units[k]].decode("latin-1", "replace").strip("\0") or dim_units[k]
        p += dim_extended_units[k]
    labels = []
    for k in range(4):
        block = raw[p:p + label_sizes[k]]
        labels.append([block[i:i + 32].split(b"\0")[0].decode("latin-1") for i in range(0, len(block), 32)])
        p += label_sizes[k]
    # the data: the first dimension fastest -> numpy shape (n_last, ..., n_first)
    data = data.reshape(tuple(reversed(shape)))
    return {"name": name, "shape": shape, "steps": steps, "starts": starts, "units": units, "dim_units": dim_units,
            "data": data, "note": note, "labels": labels}


def parse_note(note: str) -> dict[str, str]:
    """The ``Key: value`` lines of a wave note (the last value of a key repeated)."""
    values = {}
    for line in re.split(r"[\r\n]+", note):
        key, colon, value = line.partition(":")
        if colon and key.strip() and len(key) < 80:
            values[key.strip()] = value.strip()
    return values


def _float(note: dict, key: str, default: float = math.nan) -> float:
    try:
        return float(note.get(key, "").split(",")[0])
    except ValueError:
        return default


def channel_name(label: str) -> tuple[str, str]:
    """"HeightRetrace" -> ("Height", "backward"); "ZSensorTrace" -> ("ZSensor", "forward")."""
    for suffix, direction in (("Retrace", "backward"), ("Trace", "forward")):
        if label.endswith(suffix) and len(label) > len(suffix):
            return label[:-len(suffix)], direction
    return label, ""


def channel_unit(name: str, note: dict, fallback: str = "") -> tuple[float, str]:
    """(factor to SI, unit) of a channel: the note's <name>Unit, else from its name, else ``fallback``."""
    text = note.get(f"{name}Unit", "").strip()
    if not text or not text.isprintable():
        text = next((unit for prefix, unit in UNITS_BY_NAME if name.startswith(prefix)), fallback)
    if name.startswith(("ZSensor", "ZSnsr")) and not _float(note, "ZLVDTSens", 1.0) > 0:
        text = "V"  # a Z sensor never calibrated (ZLVDTSens -1): its volts
    return parse_unit(text)


def _info(note: dict) -> dict:
    info: dict = {}
    mode = note.get("ImagingMode", "")
    info_mode = {"0": "Contact", "1": "AC mode", "2": "FM mode"}.get(mode, mode)
    if info_mode:
        info["Mode"] = info_mode
    for label, key, unit in (("Set point", "SetPoint", ""), ("Spring constant", "SpringConstant", "N/m"),
                             ("Deflection sensitivity", "InvOLS", "m/V"), ("Scan rate", "ScanRate", "Hz"),
                             ("Drive frequency", "DriveFrequency", "Hz"), ("Bias", "SurfaceVoltage", "V")):
        value = _float(note, key)
        if math.isfinite(value) and value:
            info[label] = (value, unit) if unit else value
    date = " ".join(v for v in (note.get("Date", ""), note.get("Time", "")) if v and v.isprintable())
    if date:
        info["Date"] = date
    return info


@register_reader
class AsylumIBWReader(FileReader):
    name = "Binary wave"
    vendor = "Asylum Research"
    patterns = ("*.ibw",)
    data_kind = "mixed"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if len(head) < 2 or not cls.matches_name(path):
            return 0
        return 90 if head[:2] in (b"\x05\x00", b"\x00\x05") else 10

    def read(self, path: Path) -> list:
        path = Path(path)
        wave = read_wave(path.read_bytes())
        note = parse_note(wave["note"])
        if len(wave["shape"]) == 3:
            return [self._image(path, wave, note)]
        if len(wave["shape"]) <= 2:
            return [self._curves(path, wave, note)]
        raise ReaderError(f"Binary waves of {len(wave['shape'])} dimensions are not supported")

    def _image(self, path: Path, wave: dict, note: dict) -> ImageData:
        nx, ny, count = wave["shape"]
        labels = wave["labels"][2][1:] if len(wave["labels"][2]) > 1 else []
        channels = []
        for k in range(count):
            label = labels[k] if k < len(labels) and labels[k] else f"Channel {k + 1}"
            name, direction = channel_name(label)
            factor, unit = channel_unit(name, note, wave["units"])
            data = wave["data"][k][::-1] * factor  # (the first line is the bottom one)
            channels.append(Channel(name=name, unit=unit or "a.u.", data=np.ascontiguousarray(data),
                                    direction=direction, meta={"Label": label}))
        xy_factor, xy_unit = parse_unit(wave["dim_units"][0] or "m")
        width = abs(wave["steps"][0]) * nx * xy_factor
        height = abs(wave["steps"][1]) * ny * xy_factor
        return ImageData(name=path.name, source_path=path, source_format=self.name, channels=channels,
                         metadata={"Wave": wave["name"], "Note": note}, info=_info(note),
                         x_size=width, y_size=height, x_offset=_float(note, "XOffset", 0.0),
                         y_offset=_float(note, "YOffset", 0.0), angle=_float(note, "ScanAngle", 0.0),
                         xy_unit=xy_unit or "m")

    def _curves(self, path: Path, wave: dict, note: dict) -> SpectrumData:
        data = wave["data"]
        columns = data[None, :] if data.ndim == 1 else data      # (channels, points)
        labels = wave["labels"][1][1:] if len(wave["labels"]) > 1 and len(wave["labels"][1]) > 1 else []
        names = [labels[k] if k < len(labels) and labels[k] else (wave["name"] if len(columns) == 1 else
                                                                    f"Column {k + 1}") for k in range(len(columns))]
        n = columns.shape[1]
        t_factor, t_unit = parse_unit(wave["dim_units"][0])
        time = (wave["starts"][0] + np.arange(n) * wave["steps"][0]) * t_factor
        values = {}
        for name, column in zip(names, columns):
            factor, unit = channel_unit(name, note, wave["units"])
            values[name] = (column * factor, unit or "a.u.")
        spring = _float(note, "SpringConstant")
        if "Defl" in values and math.isfinite(spring) and values["Defl"][1] == "m":
            values["Force"] = (values["Defl"][0] * spring, "N")
        segments = self._segments(note, n)
        x_name = "ZSnsr" if "ZSnsr" in values else ("LVDT" if "LVDT" in values else None)
        info = _info(note)
        channels = []
        if x_name is not None and segments:
            z = values[x_name][0]
            first = next(s for s in segments if s[2] == "forward") if any(s[2] == "forward" for s in segments) \
                else segments[0]
            axis = Axis(name="Z sensor", unit="m", values=z[first[0]:first[1]])
            for start, stop, direction in segments:
                if direction not in ("forward", "backward"):
                    continue
                for name, (column, unit) in values.items():
                    if name == x_name:
                        continue
                    same = (start, stop) == first[:2]
                    channels.append(Channel(name=name, unit=unit, data=column[start:stop].copy(),
                                            direction=direction, x=None if same else z[start:stop].copy()))
            info["Segments"] = ", ".join(f"{d or 'dwell'} {b - a} points" for a, b, d in segments)
        else:
            axis = Axis(name="Time" if t_unit == "s" else "X", unit=t_unit, values=time)
            channels = [Channel(name=name, unit=unit, data=column.copy()) for name, (column, unit) in values.items()]
        position = None
        x, y = _float(note, "XLVDT"), _float(note, "YLVDT")
        if math.isfinite(x) and math.isfinite(y):
            position = (x, y)
        return SpectrumData(name=path.name, source_path=path, source_format=self.name, channels=channels,
                            metadata={"Wave": wave["name"], "Note": note}, info=info, x=axis, position=position)

    @staticmethod
    def _segments(note: dict, n: int) -> list[tuple[int, int, str]]:
        """(start, stop, direction) of the parts of a force curve from the note's Indexes and Direction."""
        try:
            indexes = [int(float(v)) for v in note.get("Indexes", "").split(",") if v.strip()]
        except ValueError:
            return []
        directions = [v.strip() for v in note.get("Direction", "").split(",")]
        segments = []
        for k in range(len(indexes) - 1):
            start, stop = indexes[k], min(indexes[k + 1] + 1, n) if k == len(indexes) - 2 else indexes[k + 1]
            sign = directions[k + 1] if k + 1 < len(directions) else ""
            direction = {"1": "forward", "-1": "backward"}.get(sign, "")
            if stop > start:
                segments.append((start, stop, direction))
        return segments
