# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The parameter file (``.txt``) of a scan saved by the Anfatec SXM software, and the helpers its readers share.

The format (checked on files saved by SXM versions 1.12 / VistaScan 3.4, and on files of other users):

* **Text** in the Windows code page (cp1252: ``µm``, ``°``), starting with the line ``;ANFATEC Parameterfile`` (after
  an empty line).  Lines ``key : value``, the value sometimes followed by ``; comment`` (often its unit: ``Speed : 1 ;
  lines/sec``); lines starting with ``;`` are comments (``;(at 2025/05/08 14:58:48): Completed scan``).
* **The scan**: ``xPixel``, ``yPixel``; ``XScanRange``, ``YScanRange`` in ``XPhysUnit`` / ``YPhysUnit`` (µm or nm);
  the frame's centre ``xCenter``, ``yCenter`` (same unit); ``Angle`` in degrees, counter-clockwise (checked: the
  places of the points of a grid spectroscopy turn so); ``Date`` (month/day/year) and ``Time`` (12 hours, AM/PM);
  ``Bias`` / ``BiasPhysUnit``, ``SetPoint`` / ``SetPointPhysUnit``, ``FeedBackModus`` (``STM2``, ``ncAFM R``...),
  lock-in and dynamic-mode settings (``LockInFreq``, ``dncFreq`` — the working frequency of the cantilever —,
  ``Cantilever Q``...).
* **One block per data file**, ``FileDescBegin`` … ``FileDescEnd``: ``FileName``, ``Caption`` (the channel and its
  direction: ``TopoFwd``, ``AmplitudeBwd``...), ``Scale``, ``PhysUnit``, ``Offset``.  Images are ``.int`` files: the
  ``xPixel × yPixel`` values as little-endian 32-bit signed integers, no header, the physical value raw × Scale +
  Offset in PhysUnit.  **The first stored row is the top one** and backward images are stored as displayed (checked
  against the ``.bmp`` pictures the program saves next to them).  The block of a grid spectroscopy file
  (``…_Matrix.dat``) gives its spectroscopy and its size in its caption (``X(U)-It_to_PC(100/100)``) and
  ``HeaderCols`` / ``HeaderRows`` (see :mod:`.spectra`).
* ``FileDesc2Begin`` … ``FileDesc2End``: a spectrum per pixel (``DataType : Spectrogram``, ``BytesPerPixel``,
  ``BytesPerReading``, the sweep values in the text file ``FileNameWavelengths``); ``AFMSpectrumDescBegin`` …
  ``AFMSpectrumDescEnd``: optical spectra taken at a point (kept in the Info only).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ...core.units import parse_unit
from .._common import to_float

MAGIC = b";ANFATEC Parameterfile"
VENDOR = "Anfatec (SXM software)"
MAX_HEADER = 4 * 1024 * 1024  # bytes: a parameter file is a few kB
# Block of lines: its first word -> (its last word, the list of the header it goes to)
BLOCKS = {"filedescbegin": ("filedescend", "files"), "filedesc2begin": ("filedesc2end", "spectrograms"),
          "afmspectrumdescbegin": ("afmspectrumdescend", "spectra")}
DIRECTIONS = {"fwd": "forward", "bwd": "backward"}


@dataclass
class Header:
    """A parsed parameter file."""
    fields: dict[str, str] = field(default_factory=dict)        # "key : value" (the value without its "; comment")
    notes: dict[str, str] = field(default_factory=dict)         # the "; comment" after a value (e.g. its unit)
    files: list[dict[str, str]] = field(default_factory=list)   # FileDescBegin … FileDescEnd
    spectrograms: list[dict[str, str]] = field(default_factory=list)  # FileDesc2Begin … FileDesc2End
    spectra: list[dict[str, str]] = field(default_factory=list)  # AFMSpectrumDescBegin … End (optical spectra)
    comments: list[str] = field(default_factory=list)            # the ";" lines

    def value(self, key: str, default: float = math.nan) -> float:
        return to_float(self.fields.get(key), default)

    def metadata(self) -> dict:
        """The whole header, for the Info tab."""
        fields = {key: f"{value} ({self.notes[key]})" if key in self.notes else value
                  for key, value in self.fields.items()}
        out: dict = {"Header": fields, "Data files": [dict(b) for b in self.files]}
        if self.spectrograms:
            out["Spectrograms"] = [dict(b) for b in self.spectrograms]
        if self.spectra:
            out["Optical spectra"] = [dict(b) for b in self.spectra]
        if self.comments:
            out["Comments"] = "\n".join(self.comments)
        return out


def is_parameter_file(head: bytes) -> bool:
    """Whether ``head`` (the first bytes of a file) is the beginning of a parameter file."""
    return MAGIC.lower() in head[:1024].lower()


def decode(raw: bytes) -> str:
    """The text of a file of the program: UTF-8 if it is (with or without its mark), else the Windows code page."""
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", "replace")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", "replace")


def parse(text: str) -> Header:
    """The fields, data-file blocks and comments of a parameter file's ``text``."""
    header = Header()
    block: dict[str, str] | None = None
    end, kind = "", ""
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith(";"):
            comment = line[1:].strip()
            if comment and block is None:
                header.comments.append(comment)
            continue
        word = line.lower()
        if block is None and word in BLOCKS:
            block, (end, kind) = {}, BLOCKS[word]
            continue
        if block is not None and word == end:
            getattr(header, kind).append(block)
            block = None
            continue
        key, colon, value = line.partition(":")
        if not colon or not key.strip():
            continue
        value, _semicolon, note = value.partition(";")
        key, value, note = key.strip(), value.strip(), note.strip()
        target = block if block is not None else header.fields
        target.setdefault(key, value)
        if note and block is None:
            header.notes.setdefault(key, note)
    if block is not None:  # (a block not closed: kept)
        getattr(header, kind).append(block)
    return header


def read_header(path: Path) -> Header:
    raw = Path(path).read_bytes()[:MAX_HEADER]
    return parse(decode(raw))


def data_file(header_path: Path, name: str) -> Path | None:
    """The file ``name`` next to the parameter file, whatever the case of its letters."""
    if not name:
        return None
    exact = header_path.parent / Path(name).name
    if exact.is_file():
        return exact
    wanted = Path(name).name.lower()
    try:
        return next((p for p in header_path.parent.iterdir() if p.name.lower() == wanted and p.is_file()), None)
    except OSError:
        return None


def find_header(path: Path) -> Path | None:
    """The parameter file that lists the data file ``path`` (a ``…_Matrix.dat``, a ``.int``): ``<base>.txt`` in the
    same folder, ``<base>`` being the beginning of the data file's name (e.g. ``S45B00.txt`` for
    ``S45B00ItFwd.int``)."""
    path = Path(path)
    wanted = path.name.lower()
    stem = path.stem
    for cut in range(len(stem), 0, -1):
        candidate = path.parent / (stem[:cut].rstrip() + ".txt")
        if candidate.name.lower() == wanted or not candidate.is_file():
            continue
        try:
            with open(candidate, "rb") as file:
                raw = file.read(MAX_HEADER)
        except OSError:
            continue
        if not is_parameter_file(raw):
            continue
        if any(Path(b.get("FileName", "")).name.lower() == wanted for b in parse(decode(raw)).files):
            return candidate
    return None


# --------------------------------------------------------------------------------------------------- channels
def caption_parts(caption: str) -> tuple[str, str]:
    """(name, direction) of an image's caption: "TopoFwd" -> ("Topo", "forward"), "Sweep PiFMBwd" -> ("Sweep PiFM",
    "backward"); a caption without Fwd / Bwd: (caption, "")."""
    caption = caption.strip()
    direction = DIRECTIONS.get(caption[-3:].lower(), "") if len(caption) > 3 else ""
    name = caption[:-3].rstrip(" _-") if direction else caption
    return name or caption, direction


def in_si(values, unit_text: str) -> tuple[np.ndarray, str]:
    """``values`` in ``unit_text`` (µm, nm, mV, pA, °...) as SI values and their unit ("a.u." when none)."""
    factor, unit = parse_unit((unit_text or "").strip())
    return np.asarray(values, dtype=float) * factor, unit or "a.u."


# Units of a signal from its name, when the file gives none (spectra): (pattern of the name, unit)
_NAME_UNITS = (
    (re.compile(r"^(df|d_f|δf|delta ?f|freq.*shift|frequency.*|pll.*(df|freq))", re.I), "Hz"),
    (re.compile(r"^(it|i|current|it_to_pc|it-pc|itpc|i_t)\b|^it[_\-]", re.I), "A"),
    (re.compile(r"^(topo|topography|z|height|zpos)", re.I), "nm"),
    (re.compile(r"^(amplitude|ampl|amp|excitation|drive|dissipation|t-b|tb|normal ?force|lateral|l-r|lr)", re.I),
     "V"),
    (re.compile(r"^phase", re.I), "°"),
    (re.compile(r"^(bias|u|ut|voltage)$", re.I), "mV"),
)


def unit_from_name(name: str) -> str:
    """The unit a signal of this name is written in by the program, when the file does not say ("": unknown)."""
    plain = name.strip()
    for pattern, unit in _NAME_UNITS:
        if pattern.search(plain):
            return unit
    return ""


# ---------------------------------------------------------------------------------------------------- the info
def _date(date: str, time: str) -> str:
    """"5/4/2025", "8:29:30 PM" -> "04/05/2025 20:29:30" (the program writes the month first; a first number above 12
    is the day)."""
    match = re.match(r"\s*(\d{1,2})[/.](\d{1,2})[/.](\d{2,4})", date or "")
    if not match:
        return " ".join(p for p in (date.strip(), time.strip()) if p)
    first, second, year = (int(g) for g in match.groups())
    month, day = (second, first) if first > 12 else (first, second)
    year += 2000 if year < 100 else 0
    clock = re.match(r"\s*(\d{1,2}):(\d{2})(?::(\d{2}))?\s*([AaPp][Mm])?", time or "")
    text = f"{day:02d}/{month:02d}/{year}"
    if clock:
        hours, minutes, seconds, half = clock.groups()
        hours = int(hours) % 12 + (12 if half and half.lower() == "pm" else 0) if half else int(hours)
        text += f" {hours:02d}:{minutes}" + (f":{seconds}" if seconds else "")
    return text


def scan_info(header: Header) -> dict:
    """The standard information of a scan (Info tab, the data browser): date, mode, bias, set point, line rate, lock-in
    and cantilever."""
    fields = header.fields
    info: dict = {}
    if fields.get("Date"):
        info["Date"] = _date(fields["Date"], fields.get("Time", ""))
    for label, key in (("Mode", "FeedBackModus"), ("Feedback", "FeedbackMode"), ("Sample", "SampleName"),
                       ("User", "UserName"), ("Instrument", "SystemType"), ("Scanner", "Scanner")):
        if fields.get(key):
            info[label] = fields[key]
    cantilever = " ".join(fields.get(k, "") for k in ("CantileverType", "CantileverID")).strip()
    if cantilever:
        info["Cantilever"] = cantilever
    for label, key, unit_key, default_unit in (("Bias", "Bias", "BiasPhysUnit", "V"),
                                               ("Set point", "SetPoint", "SetPointPhysUnit", ""),
                                               ("Lock-in frequency", "LockInFreq", "LockInFreqPhysUnit", "Hz"),
                                               ("Lock-in amplitude", "LockInAmpl", "LockInAmplPhysUnit", "V"),
                                               ("Lock-in amplitude (physical)", "LockInPhysAmpl",
                                                "LockInPhysAmplPhysUnit", "")):
        value = header.value(key)
        if math.isfinite(value):
            values, unit = in_si([value], fields.get(unit_key, default_unit))
            info[label] = (float(values[0]), unit if unit != "a.u." else "")
    speed = header.value("Speed")
    if math.isfinite(speed) and speed > 0:
        info["Line rate"] = (speed, "Hz")  # (lines per second)
    # Dynamic mode (ncAFM): the cantilever's working frequency (near its resonance) and Q factor — the frequency shift
    # deconvolution reads "Resonance frequency"
    frequency = header.value("dncFreq")
    if math.isfinite(frequency) and frequency > 0:
        info["Resonance frequency (DNC working frequency)"] = (frequency, "Hz")
    q_factor = header.value("Cantilever Q")
    if math.isfinite(q_factor) and q_factor > 0:
        info["Q factor"] = q_factor
    return info
