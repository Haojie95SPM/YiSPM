# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Colour maps for image display.

All the colour maps come from one folder of palettes (``*.lut`` files, classic or of this program,
see :mod:`.palettes`), chosen by the user: File ▸ Settings ▸ Palette folder, the
same as the Selected Folder of Process ▸ Palette Settings (:func:`use_palette_folder`).  The
program's own maps are files of its default folder (``palettes/``); ``_POINTS``, ``_CUSTOM`` and
``_BUILTIN`` keep their definitions for a folder that lacks them (e.g. the default map "Default").
Palettes changed in Palette Settings and not saved ("… (edited)"), or brought by a copied window or
a session, are added with :func:`register_palette`.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pyqtgraph as pg

from . import palettes
from .palettes import PROGRAM_FORMAT, WSXM_FORMAT, ZERO, Palette, read_palette

# Palettes given by control points (entry, intensity), as in their files (Default.lut, Nanox.lut): "Default" is the
# program's default palette.
_POINTS = {
    "Default": ({"red": [(0, 0), (32, 119), (94, 198), (152, 238), (188, 249), (255, 249)],
               "green": [(0, 0), (17, 0), (47, 21), (106, 96), (182, 208), (232, 248), (255, 249)],
               "blue": [(0, 0), (85, 0), (160, 76), (220, 213), (255, 251)]}, None),
    "Nanox": ({"red": [(0, 1), (255, 255)],
               "green": [(0, 4), (48, 1), (93, 3), (156, 107), (229, 219), (230, 221), (255, 255)],
               "blue": [(0, 0), (88, 1), (147, 1), (179, 36), (231, 192), (255, 250)]}, ZERO),
}
# (position, (r, g, b)) stops
_CUSTOM = {
    "Gray": [(0.0, (0, 0, 0)), (1.0, (255, 255, 255))],
    "Blue-White-Red": [(0.0, (30, 60, 180)), (0.5, (255, 255, 255)), (1.0, (180, 30, 30))],
    # cyclic (the same colour at both ends): phases, −π … π (Geometric phase analysis) — twilight.lut, every 16th entry
    "twilight": [(0.0, (226, 217, 226)), (0.0627, (192, 205, 211)), (0.1255, (148, 180, 200)),
                 (0.1882, (117, 150, 193)), (0.251, (100, 117, 185)), (0.3137, (94, 80, 170)), (0.3765, (87, 44, 139)),
                 (0.4392, (69, 21, 93)), (0.502, (47, 20, 54)), (0.5608, (74, 20, 66)), (0.6235, (114, 31, 77)),
                 (0.6863, (150, 55, 80)), (0.749, (176, 87, 84)), (0.8118, (193, 124, 102)),
                 (0.8745, (205, 162, 137)), (0.9373, (215, 197, 187)), (1.0, (226, 217, 226))],
}
_BUILTIN = ["viridis", "inferno", "plasma", "magma"]  # shipped with pyqtgraph
DEFAULT_COLORMAP = "Default"
# names of the program's maps in earlier versions (saved windows, sessions, settings)
_RENAMED = {"WSxM": "Nanox", "Julio": "Default"}
_PALETTES: dict[str, Palette] = {}  # name -> palette (the folder's files, or edited in Palette Settings)
_TABLES: dict[str, np.ndarray] = {}  # name -> its (256, 3) uint8 table
_loaded_folder: Path | None = None  # the folder whose palettes are registered


def read_lut(path: str | Path) -> np.ndarray:
    """A palette file (``*.lut``, classic or this program's) as a (256, 3) uint8 RGB table."""
    return read_palette(path).table()


def builtin_names() -> list[str]:
    """The maps defined in the program (also files of its default palette folder)."""
    return list(_POINTS) + list(_CUSTOM) + _BUILTIN


def _points_palette(name: str) -> Palette:
    """One of the palettes given by control points (``_POINTS``)."""
    points, derivative = _POINTS[name]
    palette = Palette(name=name, points={colour: list(p) for colour, p in points.items()})
    if derivative:
        palette.derivative = {colour: derivative for colour in palette.derivative}
    return palette


def register_palette(palette: Palette) -> str:
    """Make ``palette`` available as a colour map; returns its name.  A palette of this program keeps
    its name against a classic file of the same name (no duplicates)."""
    name = palette.name
    existing = _PALETTES.get(name)
    if (existing is not None and existing.file_format == PROGRAM_FORMAT and palette.file_format == WSXM_FORMAT
            and existing.path != palette.path):
        return name
    _PALETTES[name] = palette.copy()
    _TABLES[name] = palette.table()
    return name


def register_lut(path: str | Path) -> str:
    """Load a palette file; returns its colour-map name (the file name without extension)."""
    return register_palette(read_palette(path))


def use_palette_folder(folder: str | Path | None) -> Path:
    """Take the colour maps from ``folder`` ("" or None: the program's palettes folder)."""
    palettes.set_palette_folder(folder)
    load_folder_palettes(force=True)
    return palettes.palette_folder()


def load_folder_palettes(force: bool = False) -> None:
    """Register the palettes of the palette folder (those of a former folder are dropped; palettes not
    from a file, e.g. edited ones, stay)."""
    global _loaded_folder
    folder = palettes.palette_folder()
    if _loaded_folder == folder and not force:
        return
    _loaded_folder = folder
    kept = {name: palette for name, palette in _PALETTES.items() if palette.path is None}
    _PALETTES.clear()
    _TABLES.clear()
    for entry in palettes.palette_files(folder):
        try:
            register_lut(entry.path)
        except (OSError, ValueError):
            continue
    for palette in kept.values():
        if palette.name not in _PALETTES:
            register_palette(palette)


def folder_names() -> list[str]:
    """The colour maps of the palette folder (its files), sorted by name."""
    load_folder_palettes()
    return [name for name, palette in _PALETTES.items() if palette.path is not None]


def colormap_names() -> list[str]:
    """Every colour map available: the palette folder's, palettes edited or brought by windows, and the
    default map (defined in the program, if the folder lacks it)."""
    load_folder_palettes()
    names = list(_PALETTES)
    return names if DEFAULT_COLORMAP in names else [DEFAULT_COLORMAP] + names


def get_colormap(name: str, reverse: bool = False) -> pg.ColorMap:
    """The colour map ``name`` (``reverse``: from the high end to the low end): its palette (file), else
    the program's definition."""
    load_folder_palettes()
    if name not in _TABLES and name in _RENAMED:
        name = _RENAMED[name]
    if name in _TABLES:
        cmap = pg.ColorMap(np.linspace(0.0, 1.0, 256), _TABLES[name])
    elif name in _CUSTOM:
        stops = _CUSTOM[name]
        cmap = pg.ColorMap(np.array([p for p, _ in stops]), np.array([c for _, c in stops], dtype=np.ubyte))
    elif name in _BUILTIN:
        cmap = pg.colormap.get(name)
    else:  # palettes of control points; e.g. a palette of another folder, in a window saved earlier: the default map
        palette = _points_palette(name if name in _POINTS else DEFAULT_COLORMAP)
        cmap = pg.ColorMap(np.linspace(0.0, 1.0, 256), palette.table())
    if reverse:  # a new map: pyqtgraph's built-in maps are shared objects
        colors = cmap.getLookupTable(0.0, 1.0, 256, alpha=True)
        cmap = pg.ColorMap(np.linspace(0.0, 1.0, 256), colors[::-1])
    return cmap


def lookup_table(name: str = DEFAULT_COLORMAP, n: int = 256, reverse: bool = False) -> np.ndarray:
    """(n, 3) uint8 RGB table; a plain array, so it can be used in worker threads."""
    table = np.asarray(get_colormap(name).getLookupTable(0.0, 1.0, n, alpha=False), dtype=np.uint8)
    return table[::-1].copy() if reverse else table


# Colours for marks drawn on an image (Remove Lines' lines chosen): saturated, of every hue, so one is far from any
# palette's colours
MARK_COLOURS = ((0, 225, 255), (255, 0, 220), (40, 110, 255), (0, 220, 60), (255, 225, 0), (255, 30, 30))


def _lab(rgb: np.ndarray) -> np.ndarray:
    """sRGB colours (…, 3), 0–255, in CIELAB (D65): distances there follow how different colours look."""
    c = np.asarray(rgb, dtype=float) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    xyz = c @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]])
    xyz /= np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > (6 / 29) ** 3, np.cbrt(xyz), xyz / (3 * (6 / 29) ** 2) + 4 / 29)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


def mark_colour(lut: np.ndarray, z: np.ndarray | None = None,
                levels: tuple[float, float] | None = None) -> tuple[int, int, int]:
    """The colour of :data:`MARK_COLOURS` that stands out most on an image in the colours ``lut``: the farthest from
    the palette's colours as they look — those the image ``z`` shows over ``levels`` (each by how much of it it
    covers; none: the whole palette) — all but the closest 2 % of the image."""
    table = np.asarray(lut)[:, :3]
    weights = np.ones(len(table))
    if z is not None:
        z = np.asarray(z, dtype=float)
        z = z[np.isfinite(z)]
        if z.size:
            lo, hi = levels if levels is not None else (float(z.min()), float(z.max()))
            index = (np.clip((z - lo) / ((hi - lo) or 1.0), 0.0, 1.0) * (len(table) - 1)).astype(np.intp)
            weights = np.bincount(index, minlength=len(table)).astype(float)
    shown = _lab(table)
    best, best_score = MARK_COLOURS[0], -1.0
    for colour in MARK_COLOURS:
        distance = np.linalg.norm(shown - _lab(np.array(colour)), axis=1)
        order = np.argsort(distance)
        covered = np.cumsum(weights[order]) / weights.sum()
        score = float(distance[order][np.searchsorted(covered, 0.02)])  # (the closest 2 % of the image left out)
        if score > best_score:
            best, best_score = colour, score
    return best


def palette_for(name: str) -> Palette:
    """Control points of the colour map ``name``, to edit it (Palette Settings): those of its file,
    else points that redraw it."""
    load_folder_palettes()
    if name not in _PALETTES and name in _RENAMED:
        name = _RENAMED[name]
    if name in _PALETTES:
        return _PALETTES[name].copy()
    if name in _CUSTOM:
        return Palette.from_stops(name, _CUSTOM[name])
    if name in _BUILTIN:
        return Palette.from_table(name, lookup_table(name))
    return _points_palette(name if name in _POINTS else DEFAULT_COLORMAP)  # an unknown name: the default map


# ----------------------------------------- palettes carried by windows
def colormap_state(name: str) -> dict | None:
    """What a window saves with its colour map ``name`` so that it can be shown again elsewhere
    (copy, sessions): the palette itself if it is not a built-in map."""
    return _PALETTES[name].to_dict() if name in _PALETTES else None


def restore_colormap(name: str, state: dict | None) -> str:
    """The colour-map name to show for a saved ``name`` (its palette registered again if needed; a palette
    saved under the palette's former name: by its name now, e.g. "Julio" → "Default")."""
    load_folder_palettes()
    if name not in _PALETTES and name in _RENAMED:
        return _RENAMED[name]
    if name in _PALETTES or not state:
        return name
    palette = Palette.from_dict(state)
    palette.name = name
    return register_palette(palette)
