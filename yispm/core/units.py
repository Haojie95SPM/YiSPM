# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Unit parsing and formatting.

Convention used in the whole program: numerical data are stored in SI base
units (m, V, A, Hz, s, ...).  Readers convert vendor units (nm, Å, mV, nA, ...)
with :func:`parse_unit` / :func:`parse_quantity`, and the GUI formats values
back with :func:`format_quantity`.
"""

from __future__ import annotations

import math
import re

# SI prefixes (both "u" and the micro signs are accepted for 1e-6).
PREFIXES: dict[str, float] = {
    "y": 1e-24, "z": 1e-21, "a": 1e-18, "f": 1e-15, "p": 1e-12, "n": 1e-9,
    "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "m": 1e-3, "c": 1e-2, "d": 1e-1,
    "k": 1e3, "M": 1e6, "G": 1e9, "T": 1e12,
}

# Units that may carry an SI prefix (eV: energies of QPI stacks, E − E_F shown in meV).
BASE_UNITS: tuple[str, ...] = (
    "m", "V", "A", "Hz", "s", "N", "W", "F", "C", "S", "K", "Pa", "Ohm", "Ω", "rad", "g", "eV",
)

# Units with a fixed conversion to an SI base unit.
SPECIAL_UNITS: dict[str, tuple[float, str]] = {
    "Å": (1e-10, "m"),
    "Angstrom": (1e-10, "m"),
    "angstrom": (1e-10, "m"),
    "Ang": (1e-10, "m"),
    "A°": (1e-10, "m"),
    "Pi": (math.pi, "rad"),     # phase images of the text-header format (.top...)
    "Volt": (1.0, "V"),
    "Amp": (1.0, "A"),
    "nAmp": (1e-9, "A"),
    "pAmp": (1e-12, "A"),
    "deg": (1.0, "deg"),
    "Deg": (1.0, "deg"),
    "°": (1.0, "deg"),
}

_NUMBER_RE = re.compile(r"^\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*(.*?)\s*$")


def parse_unit(unit: str) -> tuple[float, str]:
    """Return ``(factor, si_unit)`` so that ``value_si = value * factor``.

    Unknown units are returned unchanged with a factor of 1.

    >>> parse_unit("nm")
    (1e-09, 'm')
    >>> parse_unit("mV")
    (0.001, 'V')
    """
    unit = (unit or "").strip()
    if len(unit) >= 2 and (unit[0], unit[-1]) in (("[", "]"), ("(", ")")):  # "[nm]" -> "nm", not "log(Pa)"
        unit = unit[1:-1].strip()
    if not unit:
        return 1.0, ""
    if unit in SPECIAL_UNITS:
        return SPECIAL_UNITS[unit]
    if unit in BASE_UNITS:
        return 1.0, unit
    prefix, rest = unit[0], unit[1:]
    if prefix in PREFIXES and rest in BASE_UNITS:
        return PREFIXES[prefix], rest
    return 1.0, unit


def parse_quantity(text: str, default_unit: str = "") -> tuple[float, str]:
    """Parse strings such as ``"500 nm"`` or ``"-1.2e-3 V"`` into SI.

    Returns ``(nan, "")`` when no number can be found.

    >>> parse_quantity("500 nm")
    (5e-07, 'm')
    """
    match = _NUMBER_RE.match(text or "")
    if not match:
        return math.nan, ""
    value = float(match.group(1))
    unit = match.group(2) or default_unit
    factor, si_unit = parse_unit(unit)
    return value * factor, si_unit


_FORMAT_PREFIXES = [(1e12, "T"), (1e9, "G"), (1e6, "M"), (1e3, "k"), (1.0, ""),
                    (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"), (1e-12, "p"), (1e-15, "f")]


def prefixed_unit(value: float, unit: str) -> tuple[float, str]:
    """``(factor, prefixed unit)`` that makes ``value`` readable, e.g. ``(1e-9, "nm")``.

    Divide values by ``factor`` to express them in the prefixed unit.  Units
    that are not SI base units (``"a.u."``, ``"deg"``...) are returned unchanged.
    """
    if unit not in BASE_UNITS or value is None or not math.isfinite(value) or value == 0:
        return 1.0, unit
    magnitude = abs(value)
    for factor, prefix in _FORMAT_PREFIXES:
        if magnitude >= factor * 0.9995:
            return factor, prefix + unit
    factor, prefix = _FORMAT_PREFIXES[-1]
    return factor, prefix + unit


# Units as written in titles and labels (user's wish): arbitrary units "a. u.", the space between the two
# abbreviations as typography wants; the data keep "a.u." (the files read and written, the computations)
WRITTEN_UNITS = {"a.u.": "a. u."}


def written_unit(unit: str) -> str:
    """``unit`` as a title or a label writes it ("a.u." → "a. u."); other units as they are."""
    return WRITTEN_UNITS.get(unit, unit)


def format_quantity(value: float, unit: str = "", digits: int = 4) -> str:
    """Format a value in SI base units with a readable prefix (``5.16 nm``)."""
    if value is None or not math.isfinite(value):
        return f"{value} {unit}".strip()
    factor, shown_unit = prefixed_unit(value, unit)
    return f"{value / factor:.{digits}g} {shown_unit}".strip()
