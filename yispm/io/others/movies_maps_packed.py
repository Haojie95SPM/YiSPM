# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Movies, curve maps and packed experiments.

* **High-speed AFM movie** (``.asd``): a little-endian header, versions 0, 1 or 2 (see ``_HEADERS``: the two
  channels' types — ``TP`` topography, ``ER`` error, ``PH`` phase —, header and frame-header sizes, operator and
  comment lengths, frames, columns, rows, scan size in nm, frame time in ms, the A/D converter's range code and bits,
  the sensitivities: Z piezo nm/V × gain, phase deg/V...; version 2 adds a colour map), then for each channel and
  each frame a frame header and the frame's int16 values.  The range codes are the converter's voltage span (1, 2,
  4: 0…1, 2.5, 5 V; 0x10000, 0x20000, 0x40000: ±1, 2.5, 5 V): volts = start + raw / 2^bits × span, then × the
  channel's sensitivity (topography in m, phase in degrees, error in V).  No example file confirmed this scaling.
* **Force curve map** (``.ps-ppt``): ``PS-PPT/v1\\n``, the number of frames (24 bits), 12 bytes, a frame table (one
  big-endian word per frame: type in the high byte — 0 scan start, 1 scan stop, 16 parameters, 17 data, 255 unused —
  and its offset), then JSON frames: ``scan.start`` (geometry: pixelWidth, pixelHeight, width and height in µm,
  direction), ``ppt.param``, one ``ppt.rtfd`` per point (info: channels — id, unit — and index fast / slow; numbers:
  each channel's curve, float32 LE in Base64), ``scan.stop``.  A grid of the curves against their point number.
* **Packed experiment** (``.pxp``): a series of records, each an 8-byte header (uint16 type, int16 version, uint32
  size; big- or little-endian, told by the first type) and its content; type 3 holds a binary wave, read as the
  ``.ibw`` files are (version 5).
"""

from __future__ import annotations

import base64
import json
import struct
from pathlib import Path

import numpy as np

from ..asylum.ibw import AsylumIBWReader, parse_note, read_wave
from ..registry import FileReader, ReaderError, register_reader
from . import _shared as t

# ------------------------------------------------------------------------------------------------------- ASD
_CHANNELS = {0x5054: ("Topography", "m"), 0x5245: ("Error", "V"), 0x4850: ("Phase", "deg")}
_SPANS = {1: (0.0, 1.0), 2: (0.0, 2.5), 4: (0.0, 5.0), 0x10000: (-1.0, 2.0), 0x20000: (-2.5, 5.0),
          0x40000: (-5.0, 10.0)}   # range code -> (start, span) in V
_SMALLEST = {0: 117, 1: 165, 2: 201}
_HEADERS = {
    0: [("version", "I"), ("ch1", "H"), ("ch2", "H"), ("header_size", "I"), ("frame_header_size", "I"),
        ("operator_length", "I"), ("comment_offset", "I"), ("comment_length", "I"), ("cols", "H"), ("rows", "H"),
        ("width_nm", "H"), ("height_nm", "H"), ("frame_ms", "f"), ("z_nm_per_v", "f"), ("z_gain", "f"),
        ("ad_range", "I"), ("ad_bits", "I"), ("averaging", "B"), ("average_count", "I"), ("_unused", "H"),
        ("year", "H"), ("month", "B"), ("day", "B"), ("hour", "B"), ("minute", "B"), ("second", "B"),
        ("rounding", "B"), ("x_max_nm", "f"), ("y_max_nm", "f"), ("_reserved", 12), ("frames_recorded", "I"),
        ("frames", "I"), ("machine", "I"), ("file_id", "H")],
    1: [("version", "I"), ("header_size", "I"), ("frame_header_size", "I"), ("encoding", "I"),
        ("operator_length", "I"), ("comment_length", "I"), ("ch1", "I"), ("ch2", "I"), ("frames_recorded", "I"),
        ("frames", "I"), ("scan_direction", "I"), ("file_id", "I"), ("cols", "I"), ("rows", "I"),
        ("width_nm", "I"), ("height_nm", "I"), ("averaging", "B"), ("average_count", "I"), ("year", "I"),
        ("month", "I"), ("day", "I"), ("hour", "I"), ("minute", "I"), ("second", "I"), ("x_rounding", "I"),
        ("y_rounding", "I"), ("frame_ms", "f"), ("z_sensor_nm_per_v", "f"), ("phase_deg_per_v", "f"),
        ("offset", "i"), ("_reserved", 12), ("machine", "I"), ("ad_range", "I"), ("ad_bits", "I"),
        ("x_max_nm", "f"), ("y_max_nm", "f"), ("x_nm_per_v", "f"), ("y_nm_per_v", "f"), ("z_nm_per_v", "f"),
        ("z_gain", "f")],
}


def _asd_header(raw: bytes) -> tuple[dict, int]:
    """The header and where the first frame starts."""
    version = struct.unpack_from("<I", raw, 0)[0] if len(raw) >= 4 else -1
    if version not in _SMALLEST or len(raw) <= _SMALLEST[version]:
        raise ReaderError("Not a high-speed AFM movie of a known version")
    header, pos = t.record(raw, 0, _HEADERS[0 if version == 0 else 1])
    if version == 0:
        header["operator"] = t.text_of(raw[pos:pos + header["operator_length"]])
        pos += header["operator_length"]
        more, pos = t.record(raw, pos, [("z_sensor_nm_per_v", "f"), ("phase_deg_per_v", "f"),
                                        ("scan_direction", "I")])
        header.update(more)
        pos += header["comment_offset"]
        header["comment"] = t.text_of(raw[pos:pos + header["comment_length"]])
        pos += header["comment_length"]
    else:
        header["operator"] = t.text_of(raw[pos:pos + header["operator_length"]])
        pos += header["operator_length"]
        header["comment"] = t.text_of(raw[pos:pos + header["comment_length"]])
        pos += header["comment_length"]
        if version == 2:
            colours, pos = t.record(raw, pos, [("frames_again", "I"), ("feed_forward", "I"), ("feed_gain", "d"),
                                               ("colour_max", "I"), ("colour_min", "I"), ("red", "I"),
                                               ("green", "I"), ("blue", "I")])
            if max(colours["red"], colours["green"], colours["blue"]) > 65536:
                raise ReaderError("Invalid colour map in the header")
            pos += 8 * (colours["red"] + colours["green"] + colours["blue"])
    smallest = _SMALLEST[version]
    if not (smallest <= header["header_size"] <= smallest + 2048 and 11 <= header["frame_header_size"] <= 2059):
        raise ReaderError("Invalid header sizes")
    return header, pos


@register_reader
class HighSpeedMovieReader(FileReader):
    name = "High-speed AFM movie"
    vendor = "ASD (high-speed AFM)"
    patterns = ("*.asd",)
    data_kind = "image"
    experimental = True
    listed = False

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        try:
            header, _ = _asd_header(head)
        except (ReaderError, struct.error):
            return 0
        if header["ch1"] in _CHANNELS and header["ch2"] in _CHANNELS:
            return 100
        return 60 if cls.matches_name(path) else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        raw = path.read_bytes()
        header, pos = _asd_header(raw)
        kinds = [k for k in (header["ch1"], header["ch2"]) if k]
        frames, cols, rows = header["frames"], header["cols"], header["rows"]
        if not kinds or not frames or not cols or not rows:
            raise ReaderError("The file holds no frame")
        step = header["frame_header_size"] + 2 * rows * cols
        if len(raw) < pos + len(kinds) * frames * step:
            raise ReaderError("The file is shorter than its frames (truncated file?)")
        start, span = _SPANS.get(header["ad_range"], (0.0, 1.0))
        levels = 2.0 ** header["ad_bits"] if 0 < header["ad_bits"] < 32 else 1.0
        sensitivity = {0x5054: header.get("z_nm_per_v", 1.0) * header.get("z_gain", 1.0) * 1e-9,
                       0x4850: header.get("phase_deg_per_v", 1.0), 0x5245: 1.0}
        when = (f"{header['year']:04d}-{header['month']:02d}-{header['day']:02d} "
                f"{header['hour']:02d}:{header['minute']:02d}:{header['second']:02d}")
        out = []
        for kind in kinds:
            counts, shifts = np.empty((frames, rows, cols)), []
            for k in range(frames):
                shifts.append(struct.unpack_from("<hh", raw, pos + 8))
                counts[k] = t.array(raw, pos + header["frame_header_size"], rows * cols, "i16").reshape(rows, cols)
                pos += step
            if not counts.any():
                continue  # (a channel not recorded: only zeros)
            stack = (start + counts / levels * span) * sensitivity.get(kind, 1.0)
            name, unit = _CHANNELS.get(kind, ("Data", "a.u."))
            meta = dict(header, Scaling="assumed: converter span and sensitivities (not confirmed on example files)")
            clip = t.movie(path, self.name, stack, name, unit, header["width_nm"] * 1e-9, header["height_nm"] * 1e-9,
                           meta, header["frame_ms"] / 1000)
            clip.info["Date"] = when
            for frame, (dx, dy) in zip(clip.channels, shifts):
                frame.meta["Frame offset (nm)"] = f"{dx}, {dy}"
            out.append(clip)
        if not out:
            raise ReaderError("Every channel of the file is empty")
        return out


# ---------------------------------------------------------------------------------------------------- PS-PPT
def _flat(prefix: str, value, out: dict) -> None:
    """Nested JSON values as "a: b: c" entries."""
    if isinstance(value, dict):
        for key, item in value.items():
            if key != "type":
                _flat(f"{prefix}: {key}", item, out)
    elif isinstance(value, (str, int, float, bool)):
        out[prefix] = str(value)


@register_reader
class ForceCurveMapReader(FileReader):
    name = "Force curve map"
    vendor = "Park Systems"  # (user's wish: in the Park Systems row of Help ▸ Supported File Formats)
    patterns = ("*.ps-ppt",)
    data_kind = "grid"
    experimental = True
    MAGIC = b"PS-PPT/v1\n"
    FIRST_CHANNELS = ("ZHeight", "Force")   # (shown first: the curve's abscissa and force)

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 80 if head.startswith(cls.MAGIC) else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        raw = path.read_bytes()
        table = len(self.MAGIC) + 16   # (the frame count and 12 reserved bytes, then the table)
        if not raw.startswith(self.MAGIC) or len(raw) < table:
            raise ReaderError("Not a force curve map of this kind")
        count = struct.unpack_from(">I", raw, len(self.MAGIC))[0] & 0xFFFFFF
        if len(raw) < table + 8 * count:
            raise ReaderError("The frame table is cut")
        entries = []
        for k in range(count):
            word, offset = struct.unpack_from(">II", raw, table + 8 * k)
            if word >> 24 != 255:
                entries.append(offset)
        entries.sort()
        if not entries or entries[0] < table + 8 * count or entries[-1] >= len(raw):
            raise ReaderError("Damaged frame table")
        documents = []
        for start, end in zip(entries, entries[1:] + [len(raw)]):
            try:
                documents.append(json.loads(raw[start:end].decode("utf-8")))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ReaderError(f"A frame is not valid JSON: {exc}") from exc
        scan = next((d for d in documents if d.get("type") == "scan.start"), None)
        if scan is None:
            raise ReaderError("No scan.start frame")
        geometry = scan.get("geometry", {})
        cols, rows = int(geometry.get("pixelWidth", 0)), int(geometry.get("pixelHeight", 0))
        if cols <= 0 or rows <= 0:
            raise ReaderError("Invalid scan geometry")
        pixels: list[list[np.ndarray]] = [[] for _ in range(cols * rows)]
        names: list[str] = []
        units: list[str] = []
        order: list[int] = []
        for doc in (d for d in documents if d.get("type") == "ppt.rtfd"):
            info = doc.get("info", {})
            channels, numbers = info.get("channels", []), doc.get("numbers", [])
            if not channels or len(channels) != len(numbers):
                raise ReaderError("A point's curves do not match its channels")
            if not names:
                ids = [c.get("id", "") for c in channels]
                order = sorted(range(len(ids)), key=lambda i: (self.FIRST_CHANNELS.index(ids[i])
                                                               if ids[i] in self.FIRST_CHANNELS else 9, i))
                factors = [t.unit(c.get("unit", ""))[0] for c in channels]
                names = [ids[i] for i in order]
                units = [t.unit(channels[i].get("unit", ""))[1] for i in order]
            index = info.get("index", {})
            col, row = int(index.get("fast", -1)), int(index.get("slow", -1))
            if 0 <= col < cols and 0 <= row < rows:
                curves = [np.frombuffer(base64.b64decode(n), "<f4").astype(float) * f
                          for n, f in zip(numbers, factors)]
                pixels[row * cols + col] = [curves[i] for i in order]
        if not names:
            raise ReaderError("The file holds no curve")
        meta: dict = {}
        _flat("Parameters", next((d for d in documents if d.get("type") == "ppt.param"), {}), meta)
        _flat("Scan", scan, meta)
        title = f"{path.name} ({geometry['direction']})" if geometry.get("direction") else path.name
        return [t.curve_map(path, self.name, names, units, pixels, cols, rows,
                            float(geometry.get("width", 0)) * 1e-6, float(geometry.get("height", 0)) * 1e-6,
                            metadata=meta, name=title)]


# ------------------------------------------------------------------------------------------- packed experiment
@register_reader
class PackedExperimentReader(FileReader):
    name = "Packed experiment"
    vendor = "WaveMetrics (IGOR packed)"
    patterns = ("*.pxp",)
    data_kind = "mixed"
    experimental = True
    listed = False
    WAVE = 3

    @staticmethod
    def byte_order(raw: bytes) -> str | None:
        """The byte order in which the first record's type is plausible (its high byte 0, but for the "superseded"
        bit 0x80)."""
        for order in (">", "<"):
            if len(raw) >= 8 and not struct.unpack_from(order + "H", raw, 0)[0] & 0x7F00:
                return order
        return None

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 50 if cls.byte_order(head) and cls.matches_name(path) else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        raw = path.read_bytes()
        order = self.byte_order(raw)
        if order is None:
            raise ReaderError("Not a packed experiment")
        out, pos, waves = [], 0, AsylumIBWReader()
        while pos + 8 <= len(raw):
            kind, _version, size = struct.unpack_from(order + "HhI", raw, pos)
            body = raw[pos + 8:pos + 8 + size]
            pos += 8 + size
            if len(body) < size:
                raise ReaderError("A record is cut (truncated file?)")
            if kind != self.WAVE:
                continue
            try:
                wave = read_wave(body)
            except (ReaderError, struct.error, ValueError):
                continue  # (other wave versions are left out)
            shape = wave["shape"]
            if len(shape) == 2 and min(shape) > 8:   # (an image of one channel)
                wave = dict(wave, shape=[*shape, 1], data=wave["data"][np.newaxis])
            try:
                note = parse_note(wave["note"])
                dataset = (waves._image(path, wave, note) if len(wave["shape"]) == 3
                           else waves._curves(path, wave, note) if len(wave["shape"]) <= 2 else None)
            except (ReaderError, ValueError, IndexError, KeyError):
                dataset = None
            if dataset is not None:
                dataset.name = f"{path.name} ({wave['name'] or 'wave'})"
                dataset.source_format = self.name
                out.append(dataset)
        if not out:
            raise ReaderError("The experiment holds no wave that can be read (version 5 waves only)")
        return out
