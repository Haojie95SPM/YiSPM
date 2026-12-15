# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Small helpers shared by several readers."""

from __future__ import annotations

import math
import os
import re
import sys
from functools import lru_cache
from pathlib import Path, PureWindowsPath

import numpy as np

from .registry import ReaderError

_FLOAT_RE = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def find_file(folder: Path, name: str) -> Path | None:
    """The file ``name`` in ``folder``, whatever the case of its letters (user's wish: the program runs on Linux too,
    where "A.DAT" and "a.dat" are two names — a file copied from a USB stick or renamed has other capitals than the
    data file says); a folder written before the name (as Windows writes it, or with "/") left out.  None if it is
    not there."""
    name = PureWindowsPath(name).name if name else ""  # (splits at backslashes and "/" on every system)
    if not name:
        return None
    exact = Path(folder) / name
    if exact.is_file():
        return exact
    wanted = name.casefold()
    try:
        return next((p for p in Path(folder).iterdir() if p.name.casefold() == wanted and p.is_file()), None)
    except OSError:
        return None


def to_float(text: str | None, default: float = math.nan) -> float:
    """Parse the first number in ``text``; return ``default`` if there is none."""
    if text is None:
        return default
    match = _FLOAT_RE.search(str(text))
    return float(match.group(0)) if match else default


def to_int(text: str | None, default: int = 0) -> int:
    value = to_float(text, math.nan)
    return int(value) if math.isfinite(value) else default


def floats(text: str) -> list[float]:
    """All numbers found in ``text``."""
    return [float(m) for m in _FLOAT_RE.findall(text)]


def split_name_unit(label: str) -> tuple[str, str]:
    """Split ``"Current (A)"`` or ``"Bias [V]"`` into ``("Current", "A")``."""
    match = re.match(r"^(.*?)\s*[(\[]([^()\[\]]*)[)\]]\s*$", label.strip())
    if match:
        return match.group(1).strip(), match.group(2).strip()
    return label.strip(), ""


def pad_columns(rows: list[list[float]]) -> np.ndarray:
    """Turn rows of possibly different lengths into a 2D array padded with NaN."""
    width = max((len(r) for r in rows), default=0)
    out = np.full((len(rows), width), np.nan)
    for i, row in enumerate(rows):
        out[i, :len(row)] = row
    return out


def numeric_rows(lines: list[str], separator: str | None = None) -> list[list[float]]:
    """Parse lines of numbers; lines that are not purely numeric are skipped."""
    rows = []
    for line in lines:
        parts = line.split(separator) if separator else line.split()
        parts = [p for p in (q.strip() for q in parts) if p]
        if not parts:
            continue
        try:
            rows.append([float(p) for p in parts])
        except ValueError:
            continue
    return rows


@lru_cache(maxsize=1)
def physical_memory() -> int | None:
    """The computer's memory in bytes (None: not known)."""
    try:
        if sys.platform == "win32":
            import ctypes

            class _Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                    (name, ctypes.c_ulonglong) for name in ("total", "available", "total_page", "available_page",
                                                             "total_virtual", "available_virtual", "extended")]

            status = _Status()
            status.length = ctypes.sizeof(_Status)
            return int(status.total) if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)) else None
        return int(os.sysconf("SC_PAGE_SIZE")) * int(os.sysconf("SC_PHYS_PAGES"))  # (Linux, macOS)
    except (AttributeError, OSError, ValueError):
        return None


def check_size(count: int, itemsize: int = 8) -> None:
    """ReaderError when ``count`` values of ``itemsize`` bytes — a size a file's header gives — need more memory than
    the computer has: a damaged header (a size of terabytes), not data to read (never tried: on Linux and macOS the
    system may grant such a block at first and stop the program when it is filled)."""
    needed = max(int(count), 0) * int(itemsize)
    memory = physical_memory() or 2 ** 40
    if needed > memory:
        raise ReaderError(f"The file's header gives a size of {needed / 2 ** 30:,.0f} GiB, more than this computer's "
                          f"memory ({memory / 2 ** 30:,.0f} GiB): the header is probably damaged")


def common_axis(curves_x: list[np.ndarray], max_resampling: int = 4) -> np.ndarray:
    """Evenly spaced values covering every curve's X (each curve its own range: force maps), about as finely spaced as
    the most finely spaced curve — at most ``max_resampling`` times the points of the longest curve."""
    low = min(float(np.nanmin(x)) for x in curves_x)
    high = max(float(np.nanmax(x)) for x in curves_x)
    points = max(len(x) for x in curves_x)
    steps = [float(np.nanmax(x) - np.nanmin(x)) / max(len(x) - 1, 1) for x in curves_x if np.nanmax(x) > np.nanmin(x)]
    step = min(steps) if steps else (high - low) / max(points - 1, 1)
    count = int(min(max((high - low) / step + 1, 2), max_resampling * points)) if step > 0 else points
    return np.linspace(low, high, count)


def fill_to_length(values: np.ndarray, length: int) -> np.ndarray:
    """Truncate or NaN-pad a 1D array (used for incomplete/aborted measurements)."""
    values = np.asarray(values, dtype=float)
    if values.size >= length:
        return values[:length]
    check_size(length)
    out = np.full(length, np.nan)
    out[:values.size] = values
    return out
