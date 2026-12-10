# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The common parameter header of .dat images and their spectra, and unit conversions.

Every data file of this family (.dat, .vert, .lat, .tspec, .pllspec, .specgrid.dat)
starts with a 16384-byte ASCII (ANSI / cp1252) parameter header: the first
line is the version tag (``[Paramco32]``, ``[ParVERT32]``, ...), followed by
``key=value`` lines; the header ends with the text ``DATA``.  Newer versions
write keys as ``Display name / Internal name=value`` - both names are
accepted by :meth:`CreatecHeader.get`.

Raw signals are in DAC units.  From the format's documentation ("File Formats"):

* volts      = raw * 10 / 2^19            (20-bit DAC, ±10 V)
* topography = raw * 10 / 2^19 * ZPiezoconst[Å/V] * GainZ
* current    = raw * 10 / 2^19 / 10^(preamp gain exponent)
* df         = Hz (no conversion)

The DAC resolution is read from ``DAC-Type`` (default 20 bit).  The current
and lock-in conversions were checked on real files (current at the
set-point bias = ``FBLogIset`` in pA; lock-in values equal to the ones plotted
by the acquisition software).
"""

from __future__ import annotations

import math
import re

import numpy as np

HEADER_SIZE = 16384
ANGSTROM = 1e-10

# Channel encoding of images (.dat) and time spectra (.tspec): bit -> name.
IMAGE_CHANNEL_BITS = {
    0: "Topography", 1: "Current", 2: "ADC1", 3: "ADC2", 4: "ADC3", 5: "Lock-in X",
    6: "Lock-in X(2f)", 7: "df", 8: "Damping", 9: "Amplitude", 10: "Bias DAC", 11: "Aux1",
    12: "Aux2", 15: "ADC4", 16: "ADC5", 17: "ADC6", 18: "ADC7", 20: "PotiVolt",
    21: "PotiCurrent", 22: "PIDOutval", 30: "Aux3", 31: "Aux4", 32: "Lock-in Y",
    33: "Lock-in Y(2f)", 56: "Countrate1", 57: "Countrate2", 58: "Countrate3",
    59: "Countrate4", 61: "Vert.Marker",
}

# Channel encoding of vertical spectroscopy (.vert) and lateral manipulation (.lat).
SPEC_CHANNEL_BITS = {
    0: "Current", 1: "Lock-in X", 2: "Lock-in X2", 3: "ADC0", 4: "ADC1", 5: "ADC2",
    6: "ADC3", 7: "df", 8: "Damping", 9: "Amplitude", 10: "Lock-in Y", 11: "Lock-in Y2",
    12: "Topography", 13: "Bias DAC", 15: "ADC4", 16: "ADC5", 17: "ADC6", 18: "ADC7",
    20: "Z-Topography", 21: "Potentiometry voltage", 22: "Potentiometry current",
    29: "Aux3", 30: "Aux4", 31: "Signal bias", 56: "Countrate1", 57: "Countrate2",
    58: "Countrate3", 59: "Countrate4", 61: "Vert.Marker", 62: "Reference counter",
}

# Header keys holding the preamplifier gain exponent (first valid one is used).
IMAGE_GAIN_KEYS = ("GainPre 10^", "Gainpreamp", "GainPre")
SPEC_GAIN_KEYS = ("VertPreampGainExponent", "Vertmangain", "VertManGain") + IMAGE_GAIN_KEYS


def decode_channels(value: int, table: dict[int, str]) -> list[str]:
    """Names of the channels encoded in a channel-list bit mask (in file order)."""
    return [table.get(bit, f"Channel bit {bit}") for bit in range(64) if value >> bit & 1]


class CreatecHeader:
    def __init__(self, raw: bytes):
        block = raw[:HEADER_SIZE]
        end = block.rfind(b"DATA")
        text = block[:end if end > 0 else len(block)].decode("cp1252", errors="replace")
        lines = text.replace("\x00", "").splitlines()
        self.version = lines[0].strip() if lines else ""
        self.entries: dict[str, str] = {}
        self._lookup: dict[str, str] = {}
        for line in lines[1:]:
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip()
            if not key:
                continue
            self.entries[key] = value
            for alias in [key, *(part.strip() for part in key.split(" / "))]:
                self._lookup.setdefault(alias.lower(), value)

    def get(self, *keys: str, default: str | None = None) -> str | None:
        for key in keys:
            value = self._lookup.get(key.lower())
            if value is not None:
                return value
        return default

    def number(self, *keys: str, default: float = math.nan) -> float:
        for key in keys:
            value = self.get(key)
            if value is not None:
                try:
                    return float(value.replace(",", "."))
                except ValueError:
                    continue
        return default

    def integer(self, *keys: str, default: int = 0) -> int:
        value = self.get(*keys)
        if value is None:
            return default
        try:
            return int(value)
        except ValueError:
            number = self.number(*keys)
            return int(number) if math.isfinite(number) else default

    # ---- unit conversions -------------------------------------------------
    @property
    def dac_bits(self) -> int:
        match = re.search(r"\d+", self.get("DAC-Type", default="20") or "20")
        return int(match.group(0)) if match else 20

    @property
    def dac_to_volt(self) -> float:
        return 20.0 / 2 ** self.dac_bits

    def z_dac_to_m(self) -> float:
        gain = self.number("GainZ", default=1.0)
        piezo = self.number("ZPiezoconst", "Zpiezoconst", default=math.nan)
        return self.dac_to_volt * gain * piezo * ANGSTROM

    def gain_exponent(self, keys: tuple[str, ...]) -> tuple[float, str]:
        """Return (exponent, key used); exponents outside 3..13 are rejected."""
        for key in keys:
            value = self.number(key)
            if math.isfinite(value) and 3 <= value <= 13:
                return value, key
        return math.nan, ""

    def xy_size_m(self) -> tuple[float, float]:
        """Physical scan size (nominal, i.e. assuming the scan was not aborted)."""
        nx, ny = self.integer("Num.X"), self.integer("Num.Y")
        size = []
        for axis, n in (("x", nx), ("y", ny)):
            length = self.number(f"Length {axis}[A]")
            if not math.isfinite(length):
                delta = self.number(f"Delta {axis.upper()} [Dac]", f"Delta {axis.upper()}")
                gain = self.number(f"Gain{axis.upper()}", default=1.0)
                piezo = self.number(f"{axis.upper()}piezoconst", f"{axis.upper()}Piezoconst")
                length = n * delta * self.dac_to_volt * gain * piezo
            size.append(length * ANGSTROM if math.isfinite(length) else float(n))
        return size[0], size[1]

    def offset_m(self) -> tuple[float, float]:
        """The scan offset as written (``OffsetX[nm]``, ``OffsetY[nm]``, in m), 0 if absent: the file's own axes, whose
        Y grows **down** the image; the point is the middle of the image's **top** edge (see :meth:`frame_centre_m`)."""
        x, y = self.number("OffsetX[nm]"), self.number("OffsetY[nm]")
        return (x * 1e-9 if math.isfinite(x) else 0.0), (y * 1e-9 if math.isfinite(y) else 0.0)

    # ---- places on the sample, in the program's axes (X right, Y up) -----------------------------------
    def scan_angle(self) -> float:
        """The scan rotation, counter-clockwise in the program's axes: ``Rotation`` turns the scan in the file's own
        axes (Y down), i.e. clockwise as shown (taken so; not checked: no example of a turned scan with another
        scan or a spectrum elsewhere)."""
        rotation = self.number("Rotation", default=0.0)
        return 0.0 - rotation if math.isfinite(rotation) else 0.0

    def sample_point(self, x: float, y: float) -> tuple[float, float]:
        """A point given as the file writes it (m, its axes: ``OffsetX[nm]`` + DAC position, Y down) on the
        sample in the program's axes: X kept, Y turned up; about the scan offset, the part relative to it is in the
        scan frame and turns with :meth:`scan_angle` (the offset is the centre of the rotation, "Scanrotoff")."""
        ox, oy = self.offset_m()
        u, v, a = x - ox, -(y - oy), math.radians(self.scan_angle())
        return ox + u * math.cos(a) - v * math.sin(a), -oy + u * math.sin(a) + v * math.cos(a)

    def frame_centre_m(self) -> tuple[float, float]:
        """The centre of the scanned image on the sample, in the program's axes.  The scan offset is the middle of
        the image's top edge, where the scan starts (``Scancentermode`` 0, all the example files), not its centre:
        the spectra taken on three aborted images (only their top lines scanned) lie 0.2 … 2.2 nm below their
        offset, and the 56 spectra of a line 2 nm below it (in a 100 nm image), X on both sides of it."""
        x0, y0 = self.offset_m()
        return self.sample_point(x0, y0 + self.xy_size_m()[1] / 2)

    def common_info(self) -> dict:
        info: dict = {}
        bias = self.number("BiasVolt.[mV]", "Biasvolt[mV]")
        if math.isfinite(bias):
            info["Bias"] = (bias * 1e-3, "V")
        current = self.number("Current[A]")
        if not math.isfinite(current):
            # FBLogIset is in pA: checked on real files, where the current measured
            # at the set-point bias equals it (e.g. 394 pA for FBLogIset=397).
            current = self.number("FBLogIset") * 1e-12
        if math.isfinite(current):
            info["Set point"] = (current, "A")
        for label, key in (("Title", "Titel"), ("Comment", "memo:0")):
            value = self.get(key)
            if value:
                info[label] = value
        info["Version"] = self.version
        return info


def convert_signal(name: str, raw: np.ndarray, header: CreatecHeader,
                   gain_keys: tuple[str, ...] = IMAGE_GAIN_KEYS) -> tuple[np.ndarray, str, dict]:
    """Convert a raw DAC signal into SI units according to its channel name."""
    k = header.dac_to_volt
    if name in ("Topography", "Z-Topography"):
        factor = header.z_dac_to_m()
        if math.isfinite(factor):
            return raw * factor, "m", {"conversion": "raw*20/2^bits*GainZ*ZPiezoconst"}
        return raw * k, "V", {"conversion": "ZPiezoconst missing: DAC volts"}
    if name == "Current":
        exponent, key = header.gain_exponent(gain_keys)
        if math.isfinite(exponent):
            return raw * k / 10 ** exponent, "A", {"conversion": f"raw*20/2^bits/10^{exponent:g} ({key})"}
        return raw * k, "V", {"conversion": "preamp gain missing: DAC volts"}
    if name == "df":
        return raw, "Hz", {}
    if name.startswith(("Countrate", "Vert.Marker", "Reference")):
        return raw, "counts", {}
    return raw * k, "V", {"conversion": "raw*20/2^bits"}
