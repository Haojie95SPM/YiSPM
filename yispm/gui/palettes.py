# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Colour palettes made of control points, and their files (``*.lut``).

A palette gives the red, green and blue intensity (0…255) of each of its 256 entries (entry 0:
the lowest value of the map) by control points (entry, intensity) joined by straight lines or,
with *smooth*, by a spline whose end slopes are those of its end segments ("automatic") or zero.
One entry may be given a colour of its own ("particular palette index").  *Discrete* palettes keep
the intensity of each control point up to the next one (bands of colour).

Files (``*.lut``)
-----------------
* Classic palettes: a copyright header line (:data:`WSXM_HEADER`, in two variants), "New Format
  Palette. 2001" and "Image header size: …", then INI sections [Blue Info], [Green Info],
  [Palette Generation Settings], [Red Info] and [Header end].  A control point is written
  "Control Point n: (entry , y)" with y = 255 − intensity; the
  keys are sorted as text ("Control Point 10" before "Control Point 2").  [Palette Generation
  Settings]: "Derivate Mode for the last red Point: Automatic|Zero", "Smooth Red: Yes|No", "Is
  there a particular palette index colored?: Yes|No", "Particular palette index colored: n",
  "Level of R,G,B Color for the particular palette index: (r , g , b)".
* This program's palettes: this program's header (:data:`PROGRAM_HEADER`, the format version, and the
  palette mode, which the classic format does not store), then these sections (one reader for both).

Both are read; palettes are saved in this program's format.  In a list of palettes two files with
the same name are shown once — this program's file rather than a classic one (:func:`palette_files`).
Advanced process ▸ Miscellaneous ▸ Color palette generator also writes the classic format (:func:`wsxm_palette_text`:
its header, "Image header size" the size of the file in bytes, lines ending in CR LF, as the format has them).

Colour tables (``*.pal``, written by :func:`createc_palette_text`): three header lines that the reading
software skips (:data:`CREATEC_HEADER`), then exactly 256 lines of red, green and blue (0…255, eight
characters each), entry 0 first.

Colour ramps (``*.cpal``, in the acquisition software's ``Color palettes`` folder, :func:`nanonis_palette_folder`;
:func:`nanonis_palette_text`), CR LF lines: ``[ramp]`` — ``indexes=`` the control points on the scale 0…252,
``colors=`` two colours that every such palette has first (41DC, FF0000: below and above the range, as the software
writes them), then the colour of each control point — and ``[colors]``, the colours of the software's scan window
(background, frame, tip...).  Colours are RGB in hexadecimal, capitals, no leading zeros (0: black; 41DC: 0x0041DC).

All the colour maps come from one folder chosen by the user (:func:`palette_folder`).
"""

from __future__ import annotations

import os
import re
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .. import APP_NAME

PROGRAM_HEADER = f"{APP_NAME} palette file"
FORMAT_VERSION = 1
PROGRAM_FORMAT, WSXM_FORMAT, CREATEC_FORMAT, NANONIS_FORMAT = "program", "WSxM", "Createc", "Nanonis"
WSXM_HEADER = "WSxM file copyright UAM"
CREATEC_HEADER = ("STMAFM-Palette", "0", "0")
NANONIS_LAST = 252                      # the last control point of a *.cpal colour ramp (its scale: 0…252)
NANONIS_RANGE_COLOURS = (0x0041DC, 0xFF0000)  # the two colours every *.cpal colour ramp has first
# the [colors] section of the acquisition software's own colour ramps (its Grey.cpal): the colours of its scan window
NANONIS_WINDOW_COLOURS = {"bkg": 0x5A5A5A, "info": 0xFFD22A, "piezo": 0x00FF24, "frame": 0xFFCD00, "line": 0xFF0000,
                          "grid": 0x000000, "tip": 0xDC002C}
EVEN, ADAPTIVE = "even", "adaptive"  # control points of a palette made of colours: evenly spaced, where they bend
COLOURS = ("red", "green", "blue")
ENTRIES = 256
LAST = ENTRIES - 1
AUTOMATIC, ZERO = "automatic", "zero"
# The palette folder: the one source of the program's colour maps, chosen by the user (Representation
# Settings ▸ Palette folder = Palette Settings ▸ Selected Folder).  At first: the program's "palettes"
# folder, which holds its own colour maps as *.lut files (this program's format).
BUNDLED_FOLDER = Path(__file__).resolve().parents[2] / "palettes"


def user_data_folder(platform: str | None = None) -> Path:
    """The program's folder in the user's application data, as each system has it: %APPDATA%\\YiSPM (Windows),
    ~/Library/Application Support/YiSPM (macOS), $XDG_DATA_HOME/YiSPM or ~/.local/share/YiSPM (Linux)."""
    platform = sys.platform if platform is None else platform
    if platform == "win32":
        return Path(os.environ.get("APPDATA") or Path.home() / ".local" / "share") / APP_NAME
    if platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / APP_NAME


def program_palette_folder(bundled: Path = BUNDLED_FOLDER) -> Path:
    """The program's palettes folder: its "palettes" folder.  The single-file program (YiSPM.exe, PyInstaller) unpacks
    its own files anew at each start, in a folder deleted when it closes — a palette saved there would be lost: it
    takes the "palettes" folder next to it when there is one (e.g. in the program's own folder), else a "palettes"
    folder in the user's application data, given the program's own colour maps it lacks at each start (the user's
    palettes kept).  The macOS application (YiSPM.app) keeps its files inside itself, never to be written (that would
    break its signature): there is no "palettes" folder next to its executable (Contents/MacOS), so it takes the
    folder in the user's application data too.  Run from its source, the program keeps its "palettes" folder — unless
    that folder cannot be written (a source folder installed read-only): then the folder in the user's application
    data, as above."""
    if not getattr(sys, "frozen", False):
        if os.access(bundled, os.W_OK):
            return bundled
    else:
        beside = Path(sys.executable).resolve().parent / "palettes"
        if beside.is_dir():
            return beside
    folder = user_data_folder() / "palettes"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for lut in sorted(bundled.glob("*.lut")):
            if not (folder / lut.name).exists():
                shutil.copy2(lut, folder / lut.name)
    except OSError:  # (not writable: the program's own colour maps, as they are)
        return bundled
    return folder


DEFAULT_FOLDER = program_palette_folder()
_folder = DEFAULT_FOLDER


def palette_folder() -> Path:
    """The folder the colour maps come from."""
    return _folder


def set_palette_folder(folder: str | Path | None) -> Path:
    """Take the colour maps from ``folder`` ("" or None: the program's palettes folder)."""
    global _folder
    _folder = Path(folder) if folder else DEFAULT_FOLDER
    return _folder

_POINT_RE = re.compile(r"^Control Point\s+(\d+)\s*:\s*\(\s*([-+\d.eE]+)\s*,\s*([-+\d.eE]+)\s*\)")
_RGB_RE = re.compile(r"\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)")


@dataclass
class Palette:
    """A palette: ``points[colour]`` = sorted (entry 0…255, intensity 0…255) control points."""

    name: str = "Palette"
    points: dict[str, list[tuple[int, int]]] = field(
        default_factory=lambda: {c: [(0, 0), (LAST, 255)] for c in COLOURS})
    smooth: dict[str, bool] = field(default_factory=lambda: {c: False for c in COLOURS})
    derivative: dict[str, str] = field(default_factory=lambda: {c: AUTOMATIC for c in COLOURS})
    particular_active: bool = False   # one entry in a colour of its own
    particular_index: int = 0
    particular_colour: tuple[int, int, int] = (0, 255, 255)
    discrete: bool = False            # bands: each control point's intensity up to the next point
    path: Path | None = None          # the file it was read from / saved to
    file_format: str = ""             # PROGRAM_FORMAT, WSXM_FORMAT or "" (not from a file)

    # ------------------------------------------------------------ colours
    def channel(self, colour: str) -> np.ndarray:
        """The 256 intensities (float, 0…255) of one colour."""
        points = _clean(self.points[colour])
        x = np.array([p[0] for p in points], dtype=float)
        v = np.array([p[1] for p in points], dtype=float)
        entries = np.arange(ENTRIES, dtype=float)
        if len(points) == 1:
            return np.full(ENTRIES, v[0])
        if self.discrete:  # each point's intensity up to the next point
            return v[np.clip(np.searchsorted(x, entries, side="right") - 1, 0, len(v) - 1)]
        if not self.smooth[colour]:
            return np.interp(entries, x, v)
        from scipy.interpolate import CubicSpline

        if self.derivative[colour] == ZERO:
            ends = ((1, 0.0), (1, 0.0))
        else:  # the slopes of the end segments
            ends = ((1, (v[1] - v[0]) / (x[1] - x[0])), (1, (v[-1] - v[-2]) / (x[-1] - x[-2])))
        spline = CubicSpline(x, v, bc_type=ends)
        inside = np.clip(entries, x[0], x[-1])  # constant beyond the first and last points
        return np.clip(spline(inside), 0.0, 255.0)

    def table(self) -> np.ndarray:
        """(256, 3) uint8 RGB table."""
        table = np.stack([self.channel(c) for c in COLOURS], axis=1)
        table = np.clip(np.round(table), 0, 255).astype(np.uint8)
        if self.particular_active and 0 <= self.particular_index <= LAST:
            table[self.particular_index] = self.particular_colour
        return table

    # ------------------------------------------------------------ editing
    def copy(self) -> Palette:
        return Palette(name=self.name, points={c: list(p) for c, p in self.points.items()},
                       smooth=dict(self.smooth), derivative=dict(self.derivative),
                       particular_active=self.particular_active, particular_index=self.particular_index,
                       particular_colour=tuple(self.particular_colour), discrete=self.discrete,
                       path=self.path, file_format=self.file_format)

    def inverted(self) -> Palette:
        """The palette from the high end to the low end."""
        result = self.copy()
        result.points = {c: sorted((LAST - x, v) for x, v in p) for c, p in self.points.items()}
        result.particular_index = LAST - self.particular_index
        return result

    def adjusted(self, brightness: float = 0.0, contrast: float = 1.0) -> Palette:
        """Intensities × ``contrast`` around the middle (127.5), + ``brightness`` (−255…255)."""
        result = self.copy()
        result.points = {c: [(x, int(np.clip(round((v - 127.5) * contrast + 127.5 + brightness), 0, 255)))
                             for x, v in p] for c, p in self.points.items()}
        return result

    def same_colours(self, other: Palette) -> bool:
        return np.array_equal(self.table(), other.table())

    # --------------------------------------------- saved with the windows
    def to_dict(self) -> dict:
        return {"name": self.name, "points": {c: [list(p) for p in pts] for c, pts in self.points.items()},
                "smooth": dict(self.smooth), "derivative": dict(self.derivative),
                "particular": [self.particular_active, self.particular_index, list(self.particular_colour)],
                "discrete": self.discrete}

    @classmethod
    def from_dict(cls, state: dict) -> Palette:
        palette = cls(name=str(state.get("name", "Palette")))
        for colour in COLOURS:
            points = state.get("points", {}).get(colour)
            if points:
                palette.points[colour] = _clean((int(x), int(v)) for x, v in points)
            palette.smooth[colour] = bool(state.get("smooth", {}).get(colour, False))
            palette.derivative[colour] = ZERO if state.get("derivative", {}).get(colour) == ZERO else AUTOMATIC
        active, index, colour = (state.get("particular") or [False, 0, [0, 255, 255]])[:3]
        palette.particular_active, palette.particular_index = bool(active), int(index)
        palette.particular_colour = tuple(int(c) for c in colour)
        palette.discrete = bool(state.get("discrete", False))
        return palette

    # ---------------------------------------------------- from other maps
    @classmethod
    def from_table(cls, name: str, table: np.ndarray, tolerance: float = 1.5) -> Palette:
        """Control points that redraw ``table`` (256 × 3) within ``tolerance`` intensity levels."""
        table = np.asarray(table, dtype=float)
        entries = np.linspace(0, LAST, len(table))
        palette = cls(name=name)
        for k, colour in enumerate(COLOURS):
            values = np.interp(np.arange(ENTRIES), entries, table[:, k])
            keep = _simplify(values, tolerance)
            palette.points[colour] = [(int(x), int(round(values[x]))) for x in keep]
        return palette

    @classmethod
    def from_stops(cls, name: str, stops: list[tuple[float, tuple[int, int, int]]]) -> Palette:
        """A colour map given as (position 0…1, (r, g, b)) stops."""
        palette = cls(name=name)
        for k, colour in enumerate(COLOURS):
            palette.points[colour] = _clean((int(round(p * LAST)), int(c[k])) for p, c in stops)
        return palette


def merge_palettes(first: Palette, second: Palette, at: int = 128) -> Palette:
    """A new palette: ``first`` squeezed into entries 0…``at``, ``second`` into the entries above
    (each with its own smooth / discrete / particular colours, redrawn by control points)."""
    at = int(np.clip(at, 1, LAST - 1))
    low, high = first.table().astype(float), second.table().astype(float)
    entries = np.arange(ENTRIES, dtype=float)
    lower = np.stack([np.interp(np.linspace(0, LAST, at + 1), entries, low[:, k]) for k in range(3)], axis=1)
    upper = np.stack([np.interp(np.linspace(0, LAST, LAST - at), entries, high[:, k]) for k in range(3)], axis=1)
    return Palette.from_table(f"{first.name} + {second.name}", np.vstack([lower, upper]), tolerance=1.0)


def _clean(points) -> list[tuple[int, int]]:
    """Points sorted by entry, one per entry (the last one given), within 0…255."""
    by_entry: dict[int, int] = {}
    for x, v in points:
        by_entry[int(np.clip(round(x), 0, LAST))] = int(np.clip(round(v), 0, 255))
    return sorted(by_entry.items()) or [(0, 0), (LAST, 255)]


def _simplify(values: np.ndarray, tolerance: float) -> list[int]:
    """Entries to keep so that straight lines between them stay within ``tolerance`` of ``values``
    (Ramer–Douglas–Peucker on the vertical distance)."""
    keep = {0, len(values) - 1}
    stack = [(0, len(values) - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        x = np.arange(a, b + 1)
        line = values[a] + (values[b] - values[a]) * (x - a) / (b - a)
        error = np.abs(values[a:b + 1] - line)
        worst = int(np.argmax(error))
        if error[worst] > tolerance:
            keep.add(a + worst)
            stack += [(a, a + worst), (a + worst, b)]
    return sorted(keep)


# ------------------------------------------------------------------ files
def file_format(path: str | Path) -> str | None:
    """PROGRAM_FORMAT, WSXM_FORMAT, or None if ``path`` is not a palette file."""
    try:
        with open(path, "rb") as f:
            head = f.read(400).decode("latin-1")
    except OSError:
        return None
    lines = [line.strip() for line in head.splitlines() if line.strip()]
    if not lines:
        return None
    if lines[0] == PROGRAM_HEADER:
        return PROGRAM_FORMAT
    if lines[0].startswith("WSxM file copyright") and any("Palette" in line for line in lines[1:3]):
        return WSXM_FORMAT
    return None


def read_palette(path: str | Path) -> Palette:
    """A palette file, classic or of this program (recognised by its header)."""
    path = Path(path)
    kind = file_format(path)
    if kind is None:
        raise ValueError(f"{path.name}: not a palette file (neither a classic nor a {APP_NAME} palette header)")
    text = path.read_text(encoding="utf-8", errors="replace")
    palette = Palette(name=path.stem, path=path, file_format=kind)
    section = None
    sections: dict[str, dict[str, str]] = {}
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            sections.setdefault(section, {})
            continue
        if section is None:  # the header
            if line.lower().startswith("palette mode:"):
                palette.discrete = line.split(":", 1)[1].strip().lower() == "discrete"
            continue
        if ":" in line:
            key, value = line.split(":", 1)  # (the keys have no colon)
            sections[section][key.strip()] = value.strip()
    return palette_from_sections(palette, sections, path.name)


def palette_from_sections(palette: Palette, sections: dict[str, dict[str, str]], source: str = "") -> Palette:
    """``palette`` with the colours of the classic palette sections — ``[Red Info]``, ``[Green Info]``,
    ``[Blue Info]`` ("Control Point N: (entry , 255 − intensity)") and ``[Palette Generation Settings]``
    — as in a palette file and in the header of every .top / .stp image (``sections[section][key] = value``,
    as text).  Raises ValueError without control points."""
    lower = {name.strip().lower(): {k.strip().lower(): str(v).strip() for k, v in keys.items()}
             for name, keys in sections.items() if isinstance(keys, dict)}
    settings = lower.get("palette generation settings", {})
    for colour in COLOURS:
        raw = []
        keys = lower.get(f"{colour} info", {})
        count = keys.get("number of control points", "")
        count = int(count) if count.isdigit() else None  # (old points may be left after the counted ones)
        for key, value in keys.items():
            match = _POINT_RE.match(f"{key}: {value}".replace("control point", "Control Point"))
            if match and (count is None or int(match.group(1)) < count):
                number, x, y = match.groups()
                raw.append((int(number), int(round(float(x))), 255 - int(round(float(y)))))
        if not raw:
            raise ValueError(f"{source}: no control points for {colour}")
        ordered = sorted(raw)  # by point number (the keys are sorted as text)
        palette.points[colour] = _clean(sorted(((x, v) for _, x, v in ordered), key=lambda p: p[0]))
        palette.smooth[colour] = settings.get(f"smooth {colour}", "no").lower() == "yes"
        mode = settings.get(f"derivate mode for the last {colour} point", "automatic").lower()
        palette.derivative[colour] = ZERO if mode.startswith("zero") else AUTOMATIC
    palette.particular_active = settings.get("is there a particular palette index colored?", "no").lower() == "yes"
    index = settings.get("particular palette index colored", "")
    if index.strip().lstrip("-").isdigit():
        palette.particular_index = int(np.clip(int(index), 0, LAST))
    rgb = _RGB_RE.search(settings.get("level of r,g,b color for the particular palette index", ""))
    if rgb:
        palette.particular_colour = tuple(int(np.clip(int(c), 0, 255)) for c in rgb.groups())
    return palette


def palette_text(palette: Palette) -> str:
    """The palette in this program's format: this program's header, then the classic sections."""
    lines = [PROGRAM_HEADER, f"Format version: {FORMAT_VERSION}",
             f"Palette mode: {'Discrete' if palette.discrete else 'Continuous'}", ""]
    return "\r\n".join(lines + _sections(palette))


def wsxm_palette_text(palette: Palette) -> str:
    """The palette in the classic format: its header ("Image header size": the size of the file in bytes), then
    the sections.  The format has no discrete palettes: the bands are drawn by control points."""
    if palette.discrete:
        palette = Palette.from_table(palette.name, palette.table(), tolerance=0.5)
    body = _sections(palette)
    size = 0
    while True:  # (the size counts its own digits)
        text = "\r\n".join([WSXM_HEADER, "New Format Palette. 2001", f"Image header size: {size}", ""] + body)
        if len(text.encode("latin-1")) == size:
            return text
        size = len(text.encode("latin-1"))


def _sections(palette: Palette) -> list[str]:
    """The classic sections of a palette, from [Blue Info] to [Header end] (lines)."""
    lines = []

    def points(colour: str) -> list[str]:
        pts = _clean(palette.points[colour])
        body = [f"    Control Point {k}: ({x} , {255 - v})" for k, (x, v) in enumerate(pts)]
        return [f"[{colour.capitalize()} Info]", ""] + body + [f"    Number of Control Points: {len(pts)}", ""]

    lines += points("blue") + points("green")
    lines += ["[Palette Generation Settings]", ""]
    lines += [f"    Derivate Mode for the last {c} Point: {'Zero' if palette.derivative[c] == ZERO else 'Automatic'}"
              for c in ("blue", "green", "red")]
    lines.append(f"    Is there a particular palette index colored?: {'Yes' if palette.particular_active else 'No'}")
    if palette.particular_active:
        r, g, b = palette.particular_colour
        lines += [f"    Level of R,G,B Color for the particular palette index: ({r} , {g} , {b})",
                  f"    Particular palette index colored: {palette.particular_index}"]
    lines += [f"    Smooth {c.capitalize()}: {'Yes' if palette.smooth[c] else 'No'}" for c in ("blue", "green", "red")]
    return lines + [""] + points("red") + ["[Header end]", ""]


def write_palette(path: str | Path, palette: Palette) -> Path:
    """Save ``palette`` in this program's format; it then belongs to that file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(palette_text(palette).encode("utf-8"))
    palette.name, palette.path, palette.file_format = path.stem, path, PROGRAM_FORMAT
    return path


def write_wsxm_palette(path: str | Path, palette: Palette) -> Path:
    """Save ``palette`` in the classic format (:func:`wsxm_palette_text`); it then belongs to that file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(wsxm_palette_text(palette).encode("latin-1"))
    palette.name, palette.path, palette.file_format = path.stem, path, WSXM_FORMAT
    return path


def createc_palette_text(table) -> str:
    """A (256, 3) RGB table as a colour table (``*.pal``): three header lines, then 256 lines of red,
    green and blue, entry 0 (the lowest value) first."""
    table = np.asarray(table)
    if table.shape != (ENTRIES, 3):
        raise ValueError(f"a colour table (.pal) has {ENTRIES} colours (red, green, blue), not {table.shape}")
    table = np.clip(np.round(table), 0, 255).astype(int)
    lines = list(CREATEC_HEADER) + [f"{r:8d}{g:8d}{b:8d}" for r, g, b in table]
    return "\r\n".join(lines) + "\r\n"


def write_createc_palette(path: str | Path, table) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(createc_palette_text(table).encode("ascii"))
    return path


def read_createc_palette(path: str | Path) -> np.ndarray:
    """The (256, 3) uint8 table of a colour table (``*.pal``).  ValueError if it is not one."""
    lines = Path(path).read_text(encoding="latin-1").splitlines()
    rows = [line.split() for line in lines[len(CREATEC_HEADER):] if line.strip()]
    try:
        table = np.array([[int(v) for v in row] for row in rows[:ENTRIES]])
    except ValueError as exc:
        raise ValueError(f"{Path(path).name}: not a colour table ({exc})") from None
    if table.shape != (ENTRIES, 3) or table.min() < 0 or table.max() > 255:
        raise ValueError(f"{Path(path).name}: not a colour table ({ENTRIES} lines of three values 0…255 after "
                         f"{len(CREATEC_HEADER)} header lines)")
    return table.astype(np.uint8)


def nanonis_palette_folder() -> Path:
    """Where the acquisition software that reads *.cpal colour ramps takes them from (in ``C:\\ProgramData``)."""
    return Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Nanonis" / "Color palettes"


def nanonis_palette_text(palette: Palette, window_colours: dict[str, int] | None = None) -> str:
    """The palette as a colour ramp (``*.cpal``): its control points — those of the three colours together,
    with the colours of the palette there — on the scale 0…252 (at most 253 points: two entries falling on
    one place, the later kept), the colours of the scan window (``window_colours``: the software's own at first)."""
    table = palette.table().astype(int)
    entries = sorted({0, LAST} | {x for points in palette.points.values() for x, _v in _clean(points)})
    if palette.discrete or any(palette.smooth.values()):  # (no straight lines between the points: redrawn)
        entries = sorted(set(entries) | set(_simplify_table(table)))
    places: dict[int, int] = {}
    for entry in entries:
        places[int(round(entry * NANONIS_LAST / LAST))] = entry
    colours = [_hex(c) for c in NANONIS_RANGE_COLOURS]
    colours += [_hex((int(table[e, 0]) << 16) | (int(table[e, 1]) << 8) | int(table[e, 2])) for e in places.values()]
    lines = ["[ramp]", "indexes=" + ",".join(str(place) for place in places), "colors=" + ",".join(colours),
             "[colors]"]
    lines += [f"{key}={_hex(value)}" for key, value in (window_colours or NANONIS_WINDOW_COLOURS).items()]
    return "\r\n".join(lines) + "\r\n"


def _hex(colour: int) -> str:
    return f"{int(colour):X}"


def _simplify_table(table: np.ndarray) -> list[int]:
    """Entries redrawing a (256, 3) table by straight lines within half an intensity level (every colour)."""
    return sorted(set().union(*(_simplify(table[:, k].astype(float), 0.5) for k in range(3))))


def write_nanonis_palette(path: str | Path, palette: Palette) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(nanonis_palette_text(palette).encode("ascii"))
    return path


def read_nanonis_palette(path: str | Path) -> tuple[Palette, dict[str, int]]:
    """A colour ramp (``*.cpal``): (the palette — control points at the entries of its places on 0…252 —, the
    colours of the scan window of its [colors] section).  ValueError if it is not one."""
    path = Path(path)
    sections: dict[str, dict[str, str]] = {}
    section = None
    for line in path.read_text(encoding="latin-1").splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            section = sections.setdefault(line[1:-1].lower(), {})
        elif section is not None and "=" in line:
            key, value = line.split("=", 1)
            section[key.strip().lower()] = value.strip()
    ramp = sections.get("ramp", {})
    try:
        places = [int(v) for v in ramp["indexes"].split(",")]
        colours = [int(v, 16) for v in ramp["colors"].split(",")][len(NANONIS_RANGE_COLOURS):]
        window = {key: int(value, 16) for key, value in sections.get("colors", {}).items()}
    except (KeyError, ValueError) as exc:
        raise ValueError(f"{path.name}: not a colour ramp ({exc})") from None
    if len(places) != len(colours) or len(places) < 1:
        raise ValueError(f"{path.name}: not a colour ramp ({len(places)} places, {len(colours)} colours)")
    palette = Palette(name=path.stem, path=path, file_format=NANONIS_FORMAT)
    entries = [int(round(p * LAST / NANONIS_LAST)) for p in places]
    for k, colour in enumerate(COLOURS):
        palette.points[colour] = _clean((e, (c >> (16 - 8 * k)) & 0xFF) for e, c in zip(entries, colours))
    return palette, window


# ------------------------------------------------------------ palettes made of colours
def resample_colours(colours, count: int = ENTRIES) -> np.ndarray:
    """(count, 3) colours along ``colours`` ((n, 3), first to last) at evenly spaced places."""
    colours = np.asarray(colours, dtype=float).reshape(-1, 3)
    if len(colours) == 0:
        raise ValueError("no colours")
    if len(colours) == 1:
        return np.repeat(colours, count, axis=0)
    where = np.linspace(0.0, 1.0, len(colours))
    places = np.linspace(0.0, 1.0, count)
    return np.stack([np.interp(places, where, colours[:, k]) for k in range(3)], axis=1)


def control_entries(table: np.ndarray, count: int, placement: str = EVEN) -> list[int]:
    """The entries (0…255) of ``count`` control points (2…256) redrawing ``table`` ((256, 3)) by straight lines:
    evenly spaced (:data:`EVEN`), or (:data:`ADAPTIVE`) each one where the lines then differ most from the
    table (bends and steps kept; once it is redrawn exactly, in the widest gaps)."""
    count = int(np.clip(count, 2, ENTRIES))
    if placement != ADAPTIVE:
        return sorted({int(e) for e in np.round(np.linspace(0, LAST, count))})
    table = np.asarray(table, dtype=float)
    entries = np.arange(ENTRIES)
    chosen = [0, LAST]
    while len(chosen) < count:
        drawn = np.stack([np.interp(entries, chosen, np.round(table[chosen, k])) for k in range(3)], axis=1)
        error = np.max(np.abs(table - drawn), axis=1)
        error[chosen] = -1.0
        worst = int(np.argmax(error))
        if error[worst] <= 0.5:
            gaps = np.diff(chosen)
            widest = int(np.argmax(gaps))
            if gaps[widest] < 2:
                break
            worst = chosen[widest] + int(gaps[widest]) // 2
        chosen = sorted(chosen + [worst])
    return chosen


def palette_from_colours(name: str, colours, count: int, placement: str = EVEN) -> tuple[Palette, np.ndarray]:
    """A palette of ``count`` control points (straight lines between them) following ``colours`` ((n, 3), from
    entry 0 to entry 255, e.g. the pixels along a colour bar): (palette, the colours as 256 entries)."""
    ideal = resample_colours(colours)
    palette = Palette(name=name)
    entries = control_entries(ideal, count, placement)
    for k, colour in enumerate(COLOURS):
        palette.points[colour] = [(e, int(round(ideal[e, k]))) for e in entries]
    return palette, ideal


@dataclass
class PaletteFile:
    name: str
    path: Path
    file_format: str


def palette_files(*folders: str | Path | None) -> list[PaletteFile]:
    """The palette files of ``folders``, sorted by name.  Of two files with the same name (in two of
    the folders) only one is listed: this program's rather than a classic one, else the earlier folder's."""
    best: dict[str, tuple[tuple[int, int], PaletteFile]] = {}
    seen: set[Path] = set()
    for rank, folder in enumerate(folders):
        if not folder:
            continue
        folder = Path(folder)
        try:
            resolved = folder.resolve()
            if resolved in seen or not folder.is_dir():
                continue
            seen.add(resolved)
            # (*.lut and *.LUT: on Linux and macOS a pattern matches the case of the letters, and older programs name
            # their palettes in capitals)
            paths = sorted(p for p in folder.iterdir() if p.suffix.lower() == ".lut" and p.is_file())
        except OSError:
            continue
        for path in paths:
            kind = file_format(path)
            if kind is None:
                continue
            score = (0 if kind == PROGRAM_FORMAT else 1, rank)
            key = path.stem.casefold()
            if key not in best or score < best[key][0]:
                best[key] = (score, PaletteFile(path.stem, path, kind))
    return sorted((entry for _, entry in best.values()), key=lambda f: f.name.casefold())
