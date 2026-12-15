# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Result files (``*_mtrx`` data files, with the experiment's ``*_0001.mtrx``).

Every measurement is saved in its own data file, ``<prefix>--<run>_<frame>.<channel>_mtrx``
(``….Z_mtrx``, ``….I_mtrx``, ``….I(V)_mtrx``, ``….Aux2(V)_mtrx``...), and what is needed to understand it —
the sizes, scales and settings — in the experiment's parameter file ``<prefix>_0001.mtrx`` (the "result file
chain"), which grows during the whole experiment.  Layout, worked out from open-source readers of the format and
checked on real files (see docs/FILE_FORMATS.md):

* Both files start with ``ONTMATRX0101``, then records: a 4-letter tag written backwards (``ATEM`` = META), a
  uint32 length, 8 bytes of time (Unix seconds as uint32, then a flag) and the content.  Little-endian; strings
  are a uint32 count and UTF-16LE characters; typed values are a tag (``LONG``, ``BOOL``: 4 bytes, ``DOUB``:
  float64, ``STRG``: a string) and the value.
* The parameter file's records, in time order: META (program, version, profile, user), EXPD (experiment),
  EEPA (every parameter at the start: instance "XYScanner", name "Width", unit "Meter", value), PMOD (one
  parameter changed), INCI (the experiment started, paused, stopped...), MARK (sample name, comments, the
  places of point spectroscopy ``MTRX$STS_LOCATION-<px>,<py>;<x>,<y>%%…``), CCSY (channel definitions) and
  BREF (a data file saved); VIEW, PROC, EXPS and FSEQ (displays, plug-ins, set-up) are not read.
* CCSY holds untimed sub-records: DICT — the independent axes (key, the next, slower axis, a name such as
  ``Default::XYScanner::X``, ``linear`` or ``triangular`` = measured there and back), the dependent axes (key,
  their independent axis, name ``Z``, unit ``m``) and the channels (the key written in the data files); CHCS —
  the axis lengths (both ways); XFER — the transfer function from the raw integers to the physical values:
  ``TFF_Linear1D`` (raw − Offset) / Factor, ``TFF_MultiLinear1D`` (raw − Offset)(Raw_1 − PreOffset) /
  (NeutralFactor · PreFactor).
* A data file: one BKLT record (its time: when it was saved) with DESC (the channel key, a number, the intended
  and the captured count of values, ``SI32``) and DATA (int32 values in the order they were measured).
* Images (X, then Y axis, usually both ``triangular``): each line is ``Points`` values left to right, then the
  backward ones right to left; the first ``Lines`` lines go up from the bottom, the next ``Lines`` down from the
  top (the "up" and "down" images).  A stopped scan has fewer values: the rest is NaN.
* Curves (one ``Spectroscopy::V``, ``Spectroscopy::Z`` or ``ClockN::t`` axis): ``Spectroscopy::Device_1``
  (V) or ``Device_2`` (Z) ``_Start`` … ``_End``, both ends included, or ``ClockN::Period`` steps; a
  ``triangular`` sweep is stored there and back (the backward curve is reversed here).
* Grid spectroscopy (spectra measured during a scan; no example file, after the descriptions of open-source
  readers): three axes (the sweep, X, Y), or a sweep axis whose file holds more values than one curve — then the
  grid comes from the scanner's settings: ``Points`` × ``Lines``, every ``Subgrid_X`` × ``Subgrid_Y`` pixels (rounded
  up: points 0, 3, 6, 9 of 10) or all of them, on the backward lines (``X_Retrace``) and in the down frame
  (``Y_Retrace``) or not, the first layout whose count is the file's.  Stored in the order measured
  (:mod:`.layout`): the lines up from the bottom (then down from the top), each line's points forward then backward,
  each point's sweep there and back.  A layout that does not give the count is not guessed further.
* A data file is saved, and its BREF written, when its measurement **ends**.  An image frame was measured with
  the frame size in force when it started — after the previous frame was saved or the scan was (re)started
  (a size changed during a frame applies to the next one) — so its frame and settings are taken there; a curve's
  at its BREF (curves are short; their sweep then matches the CCSY written with it).
"""

from __future__ import annotations

import math
import re
import struct
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np

from ...core.data import Axis, Channel, GridData, ImageData, SpectrumData
from ...core.units import format_quantity, parse_unit
from .._common import check_size, find_file
from ..registry import FileReader, ReaderError, register_reader
from .layout import Frame, Pass, default_passes, grid_channels, unravel

MAGIC = b"ONTMATRX0101"
PARAMETER_TAG = b"ATEM"  # "META" backwards: the first record of a parameter file
DATA_TAG = b"TLKB"  # "BKLT": the one record of a data file
# MATRIX unit names -> SI symbols (values are already in SI)
UNITS = {"Meter": "m", "Volt": "V", "Ampere": "A", "Second": "s", "Hertz": "Hz", "Degree": "deg", "Percent": "%",
         "Kelvin": "K", "Newton": "N", "Meter/second": "m/s", "Volt/second": "V/s", "Count": "", "--": "",
         "a.u.": ""}
# <prefix>--<run>_<frame>.<channel>_mtrx
NAME_RE = re.compile(r"^(?P<prefix>.+?)--(?P<run>\d+)_(?P<frame>\d+)\.(?P<channel>.+)_mtrx$", re.IGNORECASE)
# MTRX$STS_LOCATION-<px>,<py>;<x>,<y>%%<channel key (hex)>-<number>-<run>-<direction>%%
STS_RE = re.compile(r"^MTRX\$STS_LOCATION-(-?\d+),(-?\d+);([^,;%]+),([^,;%]+)%%([0-9a-fA-F]+)-(\d+)")
# MTRX$IMAGE_COMMENT-<channel>.-<channel key (decimal)>-<number>-…%<comment>
COMMENT_RE = re.compile(r"^MTRX\$IMAGE_COMMENT-.*?\.-(\d+)-(\d+)-[^%]*%(.*)$", re.DOTALL)
MAX_CHANGES = 6  # parameter changes listed in the info (all of them are in the metadata)


# ------------------------------------------------------------------ records
class _Content:
    """Sequential reading of a record's content (little-endian)."""

    def __init__(self, raw: bytes, start: int, end: int):
        self.raw, self.pos, self.end = raw, start, end

    def left(self) -> int:
        return self.end - self.pos

    def _take(self, n: int) -> int:
        if n < 0 or self.pos + n > self.end:
            raise ReaderError("Record shorter than its content (damaged file?)")
        start, self.pos = self.pos, self.pos + n
        return start

    def skip(self, n: int) -> None:
        self._take(n)

    def u32(self) -> int:
        return struct.unpack_from("<I", self.raw, self._take(4))[0]

    def u64(self) -> int:
        return struct.unpack_from("<Q", self.raw, self._take(8))[0]

    def tag(self) -> str:
        start = self._take(4)
        return self.raw[start:start + 4][::-1].decode("latin-1")

    def string(self) -> str:
        n = self.u32()
        start = self._take(2 * n)
        return self.raw[start:start + 2 * n].decode("utf-16-le", errors="replace")

    def value(self):
        kind = self.tag()
        if kind == "LONG":  # read signed: counts are small, an angle may be negative
            return struct.unpack_from("<i", self.raw, self._take(4))[0]
        if kind == "BOOL":
            return self.u32() != 0
        if kind == "DOUB":
            return struct.unpack_from("<d", self.raw, self._take(8))[0]
        if kind == "STRG":
            return self.string()
        raise ReaderError(f"Unknown MATRIX value type {kind!r}")

    def parameter(self) -> tuple[str, tuple]:
        """``(name, (value, MATRIX unit))``."""
        name, unit = self.string(), self.string()
        self.skip(4)
        return name, (self.value(), unit)


@dataclass
class _Axis:
    """An independent axis: what is swept (``Default::XYScanner::X``), there and back or not."""

    name: str
    mirrored: bool
    next: int  # key of the next, slower axis (0: none)
    length: int = 0  # values along it, both ways


@dataclass
class _Signal:
    """A dependent axis: the measured signal, its unit, its axis and its transfer function."""

    name: str
    unit: str
    axis: int
    transfer: tuple[str, dict] | None = None


@dataclass
class _Definitions:
    """One CCSY record: the channels of the data files saved after it."""

    axes: dict[int, _Axis]
    signals: dict[int, _Signal]
    channels: dict[int, int]  # channel key (in the data files) -> signal key

    def chain(self, key: int) -> tuple[_Signal, list[_Axis]]:
        """The signal of channel ``key`` and its axes, the fastest first."""
        signal = self.signals.get(self.channels.get(key, -1))
        if signal is None:
            raise ReaderError("The parameter file does not describe this channel")
        axes, axis_key = [], signal.axis
        while axis_key and axis_key in self.axes and len(axes) < 8:
            axes.append(self.axes[axis_key])
            axis_key = self.axes[axis_key].next
        return signal, axes


def _parse_definitions(content: _Content) -> _Definitions:
    axes: dict[int, _Axis] = {}
    signals: dict[int, _Signal] = {}
    channels: dict[int, int] = {}
    content.skip(4)
    while content.left() >= 8:
        tag, length = content.tag(), content.u32()
        sub = _Content(content.raw, content.pos, content.pos + length)
        content.skip(length)
        if tag == "DICT":
            sub.skip(8)
            for _ in range(sub.u32()):
                key, following = sub.u64(), sub.u64()
                name, pattern = sub.string(), sub.string()
                axes[key] = _Axis(name=name, mirrored=pattern == "triangular", next=following)
            for _ in range(sub.u32()):
                key, axis = sub.u64(), sub.u64()
                name, unit = sub.string(), sub.string()
                signals[key] = _Signal(name=name, unit=unit, axis=axis)
            for _ in range(sub.u32()):
                key, signal = sub.u64(), sub.u64()
                sub.string()  # "ChannelData: channel = Z, storage = ..."
                channels[key] = signal
        elif tag == "CHCS":
            for _ in range(sub.u32()):
                key, length_both_ways = sub.u64(), sub.u32()
                sub.skip(8)
                if key in axes:
                    axes[key].length = length_both_ways
        elif tag == "XFER":
            while sub.left() > 0:
                key = sub.u64()
                name, _unit = sub.string(), sub.string()
                parameters = {}
                for _ in range(sub.u32()):
                    label = sub.string()
                    parameters[label] = sub.value()
                if key in signals:
                    signals[key].transfer = (name, parameters)
    return _Definitions(axes=axes, signals=signals, channels=channels)


# --------------------------------------------------------- parameter file
@dataclass
class _Event:
    tag: str  # PMOD, BREF, MARK, INCI or CCSY
    time: int  # Unix seconds
    payload: object


class Experiment:
    """The parameter file ``<prefix>_0001.mtrx`` of a MATRIX experiment: the parameters at the start and every
    later event in time order."""

    def __init__(self, path: Path):
        self.path = Path(path)
        raw = self.path.read_bytes()
        if not raw.startswith(MAGIC + PARAMETER_TAG):
            raise ReaderError(f"{self.path.name} is not a result-file parameter file")
        self.about: dict = {}
        self.initial: dict[str, dict[str, tuple]] = {}
        self.events: list[_Event] = []
        pos = len(MAGIC)
        while pos + 16 <= len(raw):
            tag = raw[pos:pos + 4][::-1].decode("latin-1")
            length, time = struct.unpack_from("<II", raw, pos + 4)
            start, end = pos + 16, pos + 16 + length
            if end > len(raw):
                break  # the last record is still being written (experiment running)
            pos = end
            if tag == "EOED":
                break
            try:
                self._record(tag, time, _Content(raw, start, end))
            except (ReaderError, struct.error, UnicodeDecodeError):
                continue  # a damaged record: the others still count

    def _record(self, tag: str, time: int, content: _Content) -> None:
        if tag == "META":
            self.about["Program"] = f"{content.string()} {content.string()}".strip()
            content.skip(4)
            self.about["Profile"], self.about["User"] = content.string(), content.string()
        elif tag == "EXPD":
            content.skip(4)
            name, version, description, _path, project = (content.string() for _ in range(5))
            self.about["Experiment"] = f"{name} ({version}): {description}" if description else name
            self.about["Project"] = project
        elif tag == "EEPA":
            content.skip(4)
            for _ in range(content.u32()):
                instance = content.string()
                group = self.initial.setdefault(instance, {})
                for _ in range(content.u32()):
                    name, value = content.parameter()
                    group[name] = value
        elif tag == "PMOD":
            content.skip(4)
            instance = content.string()
            self.events.append(_Event("PMOD", time, (instance, *content.parameter())))
        elif tag == "BREF":
            content.skip(4)
            self.events.append(_Event("BREF", time, content.string()))
        elif tag == "MARK":
            self.events.append(_Event("MARK", time, content.string()))
        elif tag == "INCI":
            content.skip(4)
            self.events.append(_Event("INCI", time, content.u32() if content.left() >= 4 else 0))
        elif tag == "CCSY":
            self.events.append(_Event("CCSY", time, _parse_definitions(content)))

    # ---- finding things
    def saved(self, name: str, channel: str, time: int) -> int | None:
        """Index of the BREF of data file ``name`` (else of a file of that channel saved within 2 s of ``time``:
        a renamed file)."""
        lower = name.lower()
        for i, event in enumerate(self.events):
            if event.tag == "BREF" and str(event.payload).lower() == lower:
                return i
        near = [(abs(e.time - time), i) for i, e in enumerate(self.events) if e.tag == "BREF"
                and abs(e.time - time) <= 2 and _channel_of(str(e.payload)).lower() == channel.lower()]
        return min(near)[1] if near else None

    def definitions(self, key: int, index: int) -> _Definitions:
        """The channel definitions in force for a file saved at event ``index``."""
        ccsy = [i for i, e in enumerate(self.events) if e.tag == "CCSY" and key in e.payload.channels]
        if not ccsy:
            raise ReaderError(f"The parameter file {self.path.name} does not describe this file's channel "
                              f"(key {key:#x})")
        before = [i for i in ccsy if i < index]
        return self.events[before[-1] if before else ccsy[0]].payload

    def frame_start(self, index: int) -> int:
        """Index of the event after which the image frame saved at BREF ``index`` started: the previous frame
        saved (another image file) or the scan (re)started (INCI), whichever came last; -1: the start."""
        saved = self.events[index]
        frame = _frame_of(str(saved.payload))
        for i in range(index - 1, -1, -1):
            event = self.events[i]
            if event.tag == "INCI" and event.time < saved.time:  # not the stop that saved this one
                return i
            if event.tag == "BREF" and _is_image_name(str(event.payload)) and _frame_of(str(event.payload)) != frame:
                return i
        return -1

    def state(self, index: int) -> dict[str, dict[str, tuple]]:
        """Every parameter ``{instance: {name: (value, MATRIX unit)}}`` just after event ``index``."""
        state = {instance: dict(group) for instance, group in self.initial.items()}
        for event in self.events[:index + 1]:
            if event.tag == "PMOD":
                instance, name, value = event.payload
                state.setdefault(instance, {})[name] = value
        return state

    def changes(self, start: int, stop: int) -> list[tuple[int, str, str, tuple]]:
        """Parameters changed between events ``start`` and ``stop``: (time, instance, name, (value, unit))."""
        return [(e.time, *e.payload) for e in self.events[start + 1:stop] if e.tag == "PMOD"]

    def last_mark(self, index: int, pattern: re.Pattern) -> tuple[int, re.Match] | None:
        """The last MARK before event ``index`` matching ``pattern``: (its index, the match)."""
        for i in range(index - 1, -1, -1):
            event = self.events[i]
            if event.tag == "MARK" and (match := pattern.match(str(event.payload))):
                return i, match
        return None

    def marks(self, prefix: str) -> list[str]:
        """The text of the MARKs starting with ``MTRX$<prefix>-``, in time order."""
        tag = f"MTRX${prefix}-"
        return [str(e.payload)[len(tag):] for e in self.events if e.tag == "MARK" and str(e.payload).startswith(tag)]

    def comments(self, key: int, number: int) -> list[str]:
        """Comments written on data file (channel ``key``, ``number``)."""
        found = []
        for event in self.events:
            if event.tag == "MARK" and (match := COMMENT_RE.match(str(event.payload))):
                if int(match.group(1)) == key and int(match.group(2)) == number and match.group(3).strip():
                    found.append(match.group(3).strip())
        return found

    def description(self) -> dict:
        """The experiment's description for the Info tab (program, sample, comment...)."""
        about = dict(self.about)
        for label, prefix in (("Sample", "SAMPLE_NAME"), ("Data set", "DATA_SET_NAME"), ("Comment", "CREATION_COMMENT")):
            values = [v.strip() for v in self.marks(prefix) if v.strip()]
            if values:
                about[label] = values[-1]
        instrument = [str(e.payload) for e in self.events if e.tag == "MARK"
                      and str(e.payload).startswith("Instrument information:")]
        if instrument:
            about["Instrument"] = instrument[-1].split(":", 1)[1].strip()
        about["Parameter file"] = self.path.name
        return {k: v for k, v in about.items() if v}


_CACHE: dict[tuple, Experiment] = {}


def load_experiment(path: Path) -> Experiment:
    """The parsed parameter file (kept while it is unchanged: the data files of one experiment share it)."""
    stat = path.stat()
    key = (str(path.resolve()), stat.st_size, stat.st_mtime_ns)
    if key not in _CACHE:
        _CACHE.clear()
        _CACHE[key] = Experiment(path)
    return _CACHE[key]


def _channel_of(name: str) -> str:
    match = NAME_RE.match(name)
    return match.group("channel") if match else ""


def _frame_of(name: str) -> str:
    match = NAME_RE.match(name)
    return f"{match.group('run')}_{match.group('frame')}" if match else name


def _is_image_name(name: str) -> bool:
    """Image channels are plain names (Z, I, Aux1...); curves name their sweep (I(V), Aux2(t)...)."""
    channel = _channel_of(name)
    return bool(channel) and "(" not in channel


def parameter_files(path: Path) -> list[Path]:
    """The parameter files ``<prefix>_NNNN.mtrx`` next to data file ``path``."""
    match = NAME_RE.match(path.name)
    if not match:
        return []
    prefix = match.group("prefix").lower()
    found = []
    for candidate in path.parent.iterdir():
        name = candidate.name.lower()
        if name.startswith(prefix + "_") and name.endswith(".mtrx") and re.fullmatch(r"\d{4}", name[len(prefix) + 1:-5]):
            found.append(candidate)
    return sorted(found)


# ---------------------------------------------------------------- data file
@dataclass
class _DataFile:
    key: int  # channel key (CCSY)
    number: int  # the file's number for that channel
    intended: int  # values a complete measurement has
    time: int  # Unix seconds: when it was saved
    raw: np.ndarray  # int32 values measured


def read_data_file(path: Path) -> _DataFile:
    raw = path.read_bytes()
    if raw.startswith(MAGIC + PARAMETER_TAG):
        raise ReaderError(parameter_file_message(path))
    if not raw.startswith(MAGIC + DATA_TAG) or len(raw) < 32:
        raise ReaderError("Not a *_mtrx data file (no ONTMATRX0101 / BKLT header)")
    time = struct.unpack_from("<I", raw, 20)[0]
    pos, desc, data = 32, None, None  # magic, BKLT tag, length, time, 4 empty bytes
    while pos + 8 <= len(raw):
        tag = raw[pos:pos + 4][::-1].decode("latin-1")
        length = struct.unpack_from("<I", raw, pos + 4)[0]
        start, pos = pos + 8, pos + 8 + length
        if tag == "DESC":
            desc = _Content(raw, start, min(pos, len(raw)))
        elif tag == "DATA":
            count = (min(pos, len(raw)) - start) // 4
            data = np.frombuffer(raw, "<i4", count=count, offset=start)
    if desc is None or data is None:
        raise ReaderError("Data file without DESC or DATA block (damaged file?)")
    try:
        key, number = desc.u64(), desc.u32()
        desc.skip(8)
        intended, captured = desc.u32(), desc.u32()
        kind = desc.string()
    except ReaderError:
        raise ReaderError("Data file with a damaged DESC block") from None
    if kind != "SI32":
        raise ReaderError(f"MATRIX data type {kind!r} is not supported (only SI32 so far)")
    return _DataFile(key=key, number=number, intended=intended, time=time, raw=data[:min(captured, len(data))])


def parameter_file_message(path: Path) -> str:
    prefix = re.sub(r"_\d{4}\.mtrx$", "", path.name, flags=re.IGNORECASE).lower()
    data = [p.name for p in path.parent.iterdir()
            if p.name.lower().startswith(prefix + "--") and p.name.lower().endswith("_mtrx")]
    images = sum(1 for name in data if _is_image_name(name))
    found = (f"{len(data)} of them are in this folder ({images} images, {len(data) - images} curves)" if data
             else "none of them is in this folder")
    return (f"{path.name} is the parameter file of an experiment: it holds the sizes, scales and "
            f"settings, not the data.  Open the experiment's data files instead (…--1_1.Z_mtrx, …--1_1.I(V)_mtrx…); "
            f"{found}.")


# ----------------------------------------------------------------- helpers
def _si(value: tuple):
    """(value, MATRIX unit) as shown in the Info tab: (value, SI symbol) for numbers, else the value."""
    number, unit = value
    symbol = UNITS.get(unit, unit)
    if isinstance(number, bool) or not isinstance(number, (int, float)):
        return number
    return (float(number), symbol) if symbol else number


def _number(state: dict, instance: str, name: str, default: float = math.nan) -> float:
    value = state.get(instance, {}).get(name)
    if value is None or isinstance(value[0], (bool, str)):
        return default
    return float(value[0])


def _quantity(state: dict, instance: str, name: str):
    """(value, SI unit) of a parameter, or None."""
    value = state.get(instance, {}).get(name)
    if value is None or isinstance(value[0], (bool, str)):
        return None
    return float(value[0]), UNITS.get(value[1], value[1])


def _date(time: int) -> str:
    return datetime.fromtimestamp(time).strftime("%d/%m/%Y %H:%M:%S")


def _clock(time: int) -> str:
    return datetime.fromtimestamp(time).strftime("%H:%M:%S")


def physical(raw: np.ndarray, transfer: tuple[str, dict] | None) -> tuple[np.ndarray, str, bool]:
    """Raw integers -> (physical values, the conversion, whether it was understood)."""
    values = raw.astype(float)
    if transfer is None:
        return values, "no transfer function in the parameter file: raw values", False
    name, p = transfer
    try:
        if name == "TFF_Linear1D":
            return (values - p["Offset"]) / p["Factor"], f"{name}: (raw − {p['Offset']:g}) / {p['Factor']:g}", True
        if name == "TFF_MultiLinear1D":
            factor = (p["Raw_1"] - p["PreOffset"]) / (p["NeutralFactor"] * p["PreFactor"])
            return (values - p["Offset"]) * factor, f"{name}: (raw − {p['Offset']:g}) × {factor:g}", True
        if name == "TFF_Identity":
            return values, f"{name}: raw values", True
    except (KeyError, TypeError, ZeroDivisionError):
        pass
    return values, f"transfer function {name} {p} not understood: raw values", False


def _parameters(state: dict) -> dict:
    return {instance: {name: _si(value) for name, value in group.items()} for instance, group in sorted(state.items())}


def _changes_text(changes: list) -> str:
    shown = [f"{instance} {name} → {_short(value)} ({_clock(time)})" for time, instance, name, value in changes]
    more = len(shown) - MAX_CHANGES
    return "; ".join(shown[:MAX_CHANGES]) + (f"; … ({more} more, see the metadata)" if more > 0 else "")


def _short(value: tuple) -> str:
    shown = _si(value)
    if isinstance(shown, tuple):
        return format_quantity(shown[0], shown[1])
    return str(shown)


# ------------------------------------------------------------------ reader
@register_reader
class OmicronMatrixReader(FileReader):
    name = "Result file"
    vendor = "Omicron MATRIX"
    patterns = ("*_mtrx",)
    data_kind = "mixed"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if head.startswith(MAGIC):
            return 100  # data files and the parameter file (which explains itself when opened)
        return 20 if cls.matches_name(path) else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        candidates = parameter_files(path)  # (first: without it the data cannot be understood anyway)
        if candidates or not NAME_RE.match(path.name):  # (a parameter file explains itself in read_data_file)
            data = read_data_file(path)
        if not candidates:
            prefix = NAME_RE.match(path.name).group("prefix") if NAME_RE.match(path.name) else "<prefix>"
            raise ReaderError(f"The experiment's parameter file {prefix}_0001.mtrx is missing: MATRIX keeps the "
                              f"sizes, scales and settings of {path.name} in it.  Copy it into the same folder.")
        channel = _channel_of(path.name)
        experiment, index = None, None
        for candidate in candidates:
            experiment = load_experiment(candidate)
            index = experiment.saved(path.name, channel, data.time)
            if index is not None:
                break
        notes = []
        if index is None:
            index = len(experiment.events)
            notes.append(f"{path.name} is not listed in {experiment.path.name}: the settings at the end of the "
                         f"experiment are used")
        definitions = experiment.definitions(data.key, index)
        signal, axes = definitions.chain(data.key)
        values, conversion, understood = physical(data.raw, signal.transfer)
        factor, unit = parse_unit(signal.unit)
        if understood:
            values = values * factor
        else:
            unit = "a.u."
        common = {
            "Data file": {"Channel": signal.name, "Unit": unit, "Saved": _date(data.time), "Number": data.number,
                          "Values": f"{len(data.raw)} of {data.intended}", "Conversion": conversion,
                          "Axes": ", ".join(f"{a.name} ({'there and back' if a.mirrored else 'one way'}, "
                                            f"{a.length})" for a in axes)},
            "Experiment": experiment.description(),
        }
        comments = experiment.comments(data.key, data.number)
        names = [a.name.split("::")[-1] for a in axes]
        if len(axes) == 2 and names == ["X", "Y"]:
            return [self._image(path, data, experiment, index, signal, axes, values, unit, common, comments, notes)]
        if (len(axes) == 3 and names[1:] == ["X", "Y"]) or (len(axes) == 1 and data.intended > axes[0].length > 0):
            grid = self._grid(path, data, experiment, index, signal, axes, values, unit, common, comments, notes)
            if grid is not None:
                return [grid]
            if len(axes) == 3:
                raise ReaderError(f"Grid spectroscopy of {' × '.join(str(a.length) for a in axes)} values for "
                                  f"{data.intended} in the file: inconsistent file")
        if len(axes) == 1:
            return [self._curve(path, data, experiment, index, signal, axes[0], values, unit, common, comments,
                                notes)]
        raise ReaderError(f"MATRIX data along {' × '.join(a.name for a in axes) or 'no axis'} are not supported "
                          f"yet (please share an example file so the reader can be extended)")

    # ------------------------------------------------------------ info
    @staticmethod
    def _info(experiment: Experiment, state: dict, data: _DataFile, comments: list[str]) -> dict:
        info: dict = {"Date": _date(data.time)}
        bias = _quantity(state, "GapVoltageControl", "Voltage")
        if bias is not None:
            info["Bias"] = bias
        set_point = _quantity(state, "Regulator", "Setpoint_1")
        if set_point is not None:
            info["Set point"] = set_point
        about = experiment.description()
        for label in ("Sample", "Data set"):
            if about.get(label):
                info[label] = about[label]
        text = [about["Comment"]] if about.get("Comment") else []
        text += comments
        if text:
            info["Comment"] = "\n".join(text)
        if about.get("Program"):
            info["Software"] = about["Program"]
        return info

    # ----------------------------------------------------------- images
    def _image(self, path, data, experiment, index, signal, axes, values, unit, common, comments, notes):
        fast, slow = axes
        nx = fast.length // 2 if fast.mirrored else fast.length
        ny = slow.length // 2 if slow.mirrored else slow.length
        if nx < 1 or ny < 1 or fast.length * slow.length != data.intended:
            raise ReaderError(f"Image of {fast.length}×{slow.length} values for {data.intended} in the file: "
                              f"inconsistent file")
        start = experiment.frame_start(index) if index < len(experiment.events) else index
        state = experiment.state(start)
        if (_number(state, "XYScanner", "Points"), _number(state, "XYScanner", "Lines")) != (nx, ny):
            later = experiment.state(index)  # the frame start was missed: take the settings when it was saved
            if (_number(later, "XYScanner", "Points"), _number(later, "XYScanner", "Lines")) == (nx, ny):
                state = later

        full = np.full(fast.length * slow.length, np.nan)
        full[:len(values)] = values
        lines = full.reshape(slow.length, fast.length)  # in the order measured
        frames = [("up", lines[:ny][::-1])]  # up: from the bottom line; row 0 is the top one
        if slow.mirrored:
            frames.append(("down", lines[ny:]))  # down: from the top line
        channels, empty = [], []
        for label, part in frames:
            name = f"{signal.name} {label}" if slow.mirrored else signal.name
            sweeps = [("forward", part[:, :nx])]
            if fast.mirrored:
                sweeps.append(("backward", part[:, nx:][:, ::-1]))  # measured right to left
            for direction, image in sweeps:
                if not np.isfinite(image).any():
                    empty.append(f"{name} ({direction})")
                    continue
                channels.append(Channel(name=name, unit=unit, data=np.ascontiguousarray(image), direction=direction,
                                        meta={"conversion": common["Data file"]["Conversion"]}))
        if not channels:
            raise ReaderError(f"{path.name}: the scan was stopped before any line was measured")

        info = self._info(experiment, state, data, comments)
        raster = _quantity(state, "XYScanner", "Raster_Time")
        if raster is not None:
            info["Raster time"] = raster
        if len(data.raw) < data.intended:
            done = len(data.raw) // fast.length
            where = (f"{done} of {ny} lines of the up image" if done < ny or not slow.mirrored
                     else f"the up image and {done - ny} of {ny} lines of the down image")
            notes.append(f"incomplete image: the scan was stopped after {where} ({len(data.raw)} of "
                         f"{data.intended} values); the rest is empty"
                         + (f", {', '.join(empty)} not measured" if empty else ""))
        changes = experiment.changes(start, index) if index < len(experiment.events) else []
        if changes:
            info["Changed during the scan"] = _changes_text(changes)
        if notes:
            info["Note"] = "; ".join(notes)
        metadata = dict(common)
        metadata["Parameters (scan start)"] = _parameters(state)
        if changes:
            metadata["Changed during the scan"] = {f"{_clock(t)} {inst} {name}": _si(v) for t, inst, name, v in changes}
        return ImageData(name=path.name, source_path=path, source_format=self.name, channels=channels,
                         metadata=metadata, info=info,
                         x_size=_number(state, "XYScanner", "Width", float(nx)),
                         y_size=_number(state, "XYScanner", "Height", float(ny)),
                         x_offset=_number(state, "XYScanner", "X_Offset", 0.0),
                         y_offset=_number(state, "XYScanner", "Y_Offset", 0.0),
                         angle=_number(state, "XYScanner", "Angle", 0.0))

    # ----------------------------------------------------------- curves
    def _curve(self, path, data, experiment, index, signal, axis, values, unit, common, comments, notes):
        state = experiment.state(index)
        n = axis.length // 2 if axis.mirrored else axis.length
        if n < 1 or axis.length != data.intended:
            n = data.intended // 2 if axis.mirrored else data.intended
        full = np.full(2 * n if axis.mirrored else n, np.nan)
        full[:min(len(values), len(full))] = values[:len(full)]
        x, x_name, x_unit, sweep = self._sweep(state, axis.name, n)
        name = re.sub(r"\(\w+\)$", "", signal.name) or signal.name  # "I(V)" -> "I": the axis says against what
        parts = [("forward" if axis.mirrored else "", full[:n])]
        if axis.mirrored:
            parts.append(("backward", full[n:][::-1]))  # measured from the end back to the start
        channels, empty = [], []
        for direction, curve in parts:
            if not np.isfinite(curve).any():
                empty.append(direction)
                continue
            channels.append(Channel(name=name, unit=unit, data=curve, direction=direction,
                                    meta={"channel": signal.name, "conversion": common["Data file"]["Conversion"]}))
        if not channels:
            raise ReaderError(f"{path.name}: the measurement was stopped before any point was measured")

        info = self._info(experiment, state, data, comments)
        if sweep:
            info["Sweep"] = sweep + (" and back" if axis.mirrored else "") + f", {n} points"
        if len(data.raw) < len(full):
            notes.append(f"incomplete curve: stopped after {len(data.raw)} of {len(full)} points"
                         + (" (no backward curve)" if empty else ""))
        position = None
        metadata = dict(common)
        located = experiment.last_mark(index, STS_RE) if x_name != "Time" else None
        if located is not None:
            i, match = located
            position = self._position(experiment.state(i), float(match.group(3)), float(match.group(4)))
            if position is not None:
                info["Position"] = f"x = {position[0] * 1e9:.3f} nm, y = {position[1] * 1e9:.3f} nm"
                metadata["Spectroscopy location"] = {"Mark": str(experiment.events[i].payload),
                                                     "Time": _clock(experiment.events[i].time),
                                                     "Pixel": f"{match.group(1)}, {match.group(2)}",
                                                     "From the scan centre": f"{match.group(3)}, {match.group(4)} m"}
        if notes:
            info["Note"] = "; ".join(notes)
        metadata["Parameters"] = _parameters(state)
        return SpectrumData(name=path.name, source_path=path, source_format=self.name, channels=channels,
                            metadata=metadata, info=info, x=Axis(name=x_name, unit=x_unit, values=x),
                            position=position)

    # ----------------------------------------------------- grid spectroscopy
    def _grid(self, path, data, experiment, index, signal, axes, values, unit, common, comments, notes):
        """Spectra measured during a scan, at its pixels or every n-th of them: from three axes (the sweep, X, Y) or
        from a sweep axis whose file holds more than one curve and the scanner's settings.  None when no layout gives
        the file's count of values."""
        start = experiment.frame_start(index) if index < len(experiment.events) else index
        states = [experiment.state(start)] + ([experiment.state(index)] if index < len(experiment.events) else [])
        for state in states:  # (the frame's settings when it started, else when it was saved)
            layout = self._grid_layout(state, axes, data.intended)
            if layout is not None:
                break
        else:
            return None
        v_passes, x_passes, y_passes, (points, lines), description = layout
        blocks = unravel(values, [v_passes, x_passes, y_passes])
        base = re.sub(r"\(\w+\)$", "", signal.name) or signal.name
        groups, empty = grid_channels(blocks, v_passes, x_passes, y_passes, base, unit,
                                      {"channel": signal.name, "conversion": common["Data file"]["Conversion"]})
        if not groups:
            raise ReaderError(f"{path.name}: the scan was stopped before any spectrum was measured")
        (columns, rows, sweep_index), channels = next(iter(groups.items()))
        nv = len(v_passes[0].index)
        x, x_name, x_unit, sweep = self._sweep(state, axes[0].name, nv)
        x = x[np.asarray(sweep_index)]
        frame = Frame(width=_number(state, "XYScanner", "Width", float(points)),
                      height=_number(state, "XYScanner", "Height", float(lines)),
                      centre=(_number(state, "XYScanner", "X_Offset", 0.0), _number(state, "XYScanner", "Y_Offset", 0.0)),
                      angle=_number(state, "XYScanner", "Angle", 0.0))
        info = self._info(experiment, state, data, comments)
        info["Grid"] = description
        if sweep:
            info["Sweep"] = sweep + (" and back" if len(v_passes) > 1 else "") + f", {nv} points"
        if empty:
            info["Not measured"] = ", ".join(empty)
        if len(data.raw) < data.intended:
            notes.append(f"incomplete grid: the scan was stopped after {len(data.raw)} of {data.intended} values; "
                         f"the rest is empty")
        if notes:
            info["Note"] = "; ".join(notes)
        metadata = dict(common)
        metadata["Parameters (scan start)"] = _parameters(state)
        return GridData(name=path.name, source_path=path, source_format=self.name, channels=channels,
                        metadata=metadata, info=info, sweep=Axis(name=x_name, unit=x_unit, values=x),
                        topography=self._grid_image(path), **frame.grid(np.asarray(columns), np.asarray(rows),
                                                                        points, lines))

    @staticmethod
    def _grid_layout(state: dict, axes: list[_Axis], intended: int):
        """(sweep passes, X passes, Y passes, (scan points, lines), description) of a grid spectroscopy whose values
        number ``intended``, or None.  Three axes: their lengths.  One sweep axis: the scan's points and lines,
        every Subgrid_X-th / Subgrid_Y-th of them (or all), on the backward lines (X_Retrace) and the down frame
        (Y_Retrace) or not — the first layout that gives the count."""
        sweep = axes[0]
        if not 0 < sweep.length <= intended or (sweep.mirrored and sweep.length < 2):
            return None
        check_size(intended)  # (the arrays below: at most the file's count of values)
        v_passes, _ = default_passes(sweep.length, sweep.mirrored)
        points = int(_number(state, "XYScanner", "Points", 0) or 0)
        lines = int(_number(state, "XYScanner", "Lines", 0) or 0)

        def passes(n: int, step: int, both: bool) -> list[Pass]:
            index = np.arange(n) * step
            return [Pass(index)] + ([Pass(index[::-1], backward=True)] if both else [])

        if len(axes) == 3:
            x_axis, y_axis = axes[1], axes[2]
            if sweep.length * x_axis.length * y_axis.length != intended:
                return None
            nx = x_axis.length // 2 if x_axis.mirrored else x_axis.length
            ny = y_axis.length // 2 if y_axis.mirrored else y_axis.length
            if nx < 1 or ny < 1:
                return None
            points, lines = max(points, nx), max(lines, ny)
            step_x, step_y = max(1, round(points / nx)), max(1, round(lines / ny))
            return (v_passes, passes(nx, step_x, x_axis.mirrored), passes(ny, step_y, y_axis.mirrored),
                    (points, lines), f"{nx} × {ny} points of a {points} × {lines} scan")
        if points < 1 or lines < 1:
            return None
        sub = (max(1, int(_number(state, "XYScanner", "Subgrid_X", 1))),
               max(1, int(_number(state, "XYScanner", "Subgrid_Y", 1))))
        enabled = bool(state.get("XYScanner", {}).get("Enable_Subgrid", (False, ""))[0])
        retrace = (bool(state.get("XYScanner", {}).get("X_Retrace", (False, ""))[0]),
                   bool(state.get("XYScanner", {}).get("Y_Retrace", (False, ""))[0]))
        subgrids = list(dict.fromkeys([sub, (1, 1)] if enabled else [(1, 1), sub]))
        both_ways = list(dict.fromkeys([retrace, (False, retrace[1]), (retrace[0], False), (False, False)]))
        for sx, sy in subgrids:
            nx, ny = -(-points // sx), -(-lines // sy)  # (rounded up: points 0, 3, 6, 9 of 10)
            for x_back, y_back in both_ways:
                if nx * ny > 1 and sweep.length * nx * (1 + x_back) * ny * (1 + y_back) == intended:
                    every = f", every {sx} × {sy} pixels" if (sx, sy) != (1, 1) else ""
                    return (v_passes, passes(nx, sx, x_back), passes(ny, sy, y_back), (points, lines),
                            f"{nx} × {ny} points of a {points} × {lines} scan{every}"
                            + (", forward and backward lines" if x_back else "")
                            + (", up and down" if y_back else ""))
        return None

    def _grid_image(self, path: Path) -> ImageData | None:
        """The topography scanned with a grid (``…--<run>_<frame>.Z_mtrx`` in the folder), if there is one."""
        match = NAME_RE.match(path.name)
        if not match:
            return None
        image_file = find_file(path.parent, f"{match.group('prefix')}--{match.group('run')}_{match.group('frame')}"
                                            f".Z_mtrx")
        if image_file is None or image_file == path:
            return None
        try:
            found = [d for d in self.read(image_file) if isinstance(d, ImageData)]
        except (ReaderError, OSError, ValueError, struct.error):
            return None
        return found[0] if found else None

    @staticmethod
    def _sweep(state: dict, axis: str, n: int) -> tuple[np.ndarray, str, str, str]:
        """(values, name, unit, description) of a curve's sweep: Spectroscopy Device_1 (V) / Device_2 (Z)
        start … end, or the steps of a clock."""
        instance, _, swept = axis.rpartition("::")
        instance = instance.rpartition("::")[2]
        if instance == "Spectroscopy" and swept in ("V", "Z"):
            unit = {"V": "Volt", "Z": "Meter"}[swept]
            device = next((d for d in (1, 2, 3, 4) if state.get("Spectroscopy", {}).get(f"Device_{d}_Start",
                                                                                      (0, ""))[1] == unit), None)
            if device is not None:
                start = _number(state, "Spectroscopy", f"Device_{device}_Start")
                end = _number(state, "Spectroscopy", f"Device_{device}_End")
                if math.isfinite(start) and math.isfinite(end):
                    si = UNITS[unit]
                    return (np.linspace(start, end, n), "Bias" if swept == "V" else "Z", si,
                            f"{format_quantity(start, si, 4)} → {format_quantity(end, si, 4)}")
        if instance.startswith("Clock"):
            period = _number(state, instance, "Period")
            if math.isfinite(period) and period > 0:
                return np.arange(n) * period, "Time", "s", f"every {format_quantity(period, 's', 4)}"
        return np.arange(float(n)), "Point", "", ""

    @staticmethod
    def _position(state: dict, dx: float, dy: float) -> tuple[float, float] | None:
        """The tip on the sample: the scan centre plus the mark's place from it, turned with the frame."""
        if not (math.isfinite(dx) and math.isfinite(dy)):
            return None
        x0, y0 = _number(state, "XYScanner", "X_Offset", 0.0), _number(state, "XYScanner", "Y_Offset", 0.0)
        a = math.radians(_number(state, "XYScanner", "Angle", 0.0))
        return x0 + dx * math.cos(a) - dy * math.sin(a), y0 + dx * math.sin(a) + dy * math.cos(a)
