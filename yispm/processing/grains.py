# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Grain (particle, island) analysis of images (``[row, column]``, NaN = no data).

1. **Marking** (:func:`mark_grains`): the pixels above a level ("hills": particles, islands) or below it ("holes":
   pits, vacancy islands) — the level chosen, or found by Otsu's method — then, if asked, touching grains split
   along the valleys between their summits (watershed from the summits at least ``min_distance`` pixels apart);
   holes in grains filled, grains smaller than ``min_area`` pixels left out.
2. **Measuring** (:func:`measure_grains`): for each grain its area, equivalent disc diameter, boundary length,
   centre, the mean / highest / lowest value, its height (highest − the level), its volume above the level, the
   axes and orientation of the ellipse with the same second moments, and whether it touches the image's edge.
3. **Filtering** (:func:`filter_grains`): grains kept by ranges of any of these quantities, without those that
   touch the edge if asked.

Areas, lengths and positions are in the units of the pixel size given (m for scans), heights in the image's unit.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .masks import otsu_threshold

GRAIN_KINDS: dict[str, str] = {"hills": "Hills (above the level)", "holes": "Holes (below the level)"}
#: the quantities measured: key -> (title, kind) with kind "area", "length", "height", "volume", "angle", "count"
QUANTITIES: dict[str, tuple[str, str]] = {
    "area": ("Area", "area"),
    "diameter": ("Equivalent diameter", "length"),
    "perimeter": ("Boundary length", "length"),
    "height": ("Height", "height"),
    "mean": ("Mean value", "height"),
    "maximum": ("Highest value", "height"),
    "minimum": ("Lowest value", "height"),
    "volume": ("Volume", "volume"),
    "major": ("Major axis", "length"),
    "minor": ("Minor axis", "length"),
    "orientation": ("Orientation", "angle"),
    "centre_x": ("X", "length"),
    "centre_y": ("Y", "length"),
}


@dataclass
class Grains:
    """The grains of :func:`measure_grains`: their labels and one array per quantity of :data:`QUANTITIES`."""

    labels: np.ndarray                      # 0 outside, 1…n
    values: dict[str, np.ndarray]           # quantity -> one value per grain
    touches_edge: np.ndarray                # bool per grain
    pixel: tuple[float, float]              # (size along Y, size along X)
    image_area: float
    level: float
    kind: str = "hills"
    extra: dict = field(default_factory=dict)

    @property
    def count(self) -> int:
        return int(self.touches_edge.size)

    def coverage(self) -> float:
        """The share of the image the grains cover."""
        return float(self.values["area"].sum() / self.image_area) if self.image_area > 0 else math.nan

    def density(self) -> float:
        """Grains per unit area (per m² for scans)."""
        return self.count / self.image_area if self.image_area > 0 else math.nan

    def statistics(self, key: str) -> tuple[float, float, float, float]:
        """(mean, standard deviation, lowest, highest) of a quantity over the grains."""
        values = self.values[key]
        values = values[np.isfinite(values)]
        if values.size == 0:
            return (math.nan,) * 4
        return (float(values.mean()), float(values.std(ddof=1)) if values.size > 1 else 0.0,
                float(values.min()), float(values.max()))


def mark_grains(z: np.ndarray, level: float | None = None, kind: str = "hills", split: bool = False,
                min_distance: int = 5, min_area: int = 4, fill: bool = True) -> tuple[np.ndarray, float]:
    """The grains of ``z`` as labels (1…n, 0 elsewhere) and the level used (None: Otsu's level)."""
    from scipy import ndimage  # here: keeps start-up quick

    if kind not in GRAIN_KINDS:
        raise ValueError(f"Unknown grains {kind!r}")
    z = np.asarray(z, dtype=float)
    finite = np.isfinite(z)
    if not finite.any():
        return np.zeros(z.shape, dtype=np.int64), math.nan
    level = otsu_threshold(z) if level is None or not math.isfinite(level) else float(level)
    heights = z if kind == "hills" else -z   # grains are where "heights" are above the level
    top = level if kind == "hills" else -level
    with np.errstate(invalid="ignore"):
        mask = finite & (heights > top)
    if fill:
        mask = ndimage.binary_fill_holes(mask)
    if split and mask.any():
        labels = _watershed(np.where(finite, heights, top), mask, int(min_distance))
    else:
        labels, _ = ndimage.label(mask)
    return _drop_small(labels, int(min_area)), level


def _watershed(heights: np.ndarray, mask: np.ndarray, min_distance: int) -> np.ndarray:
    """``mask`` cut into one grain per summit (the highest point within ``min_distance`` pixels), along the valleys
    between them."""
    from scipy import ndimage

    smooth = ndimage.gaussian_filter(heights, 1.0, mode="nearest")
    size = 2 * max(1, min_distance) + 1
    summits = mask & (smooth == ndimage.maximum_filter(smooth, size=size, mode="nearest"))
    markers, count = ndimage.label(summits)
    if count <= 1:
        return ndimage.label(mask)[0]
    low, high = float(smooth[mask].min()), float(smooth[mask].max())
    scaled = (high - smooth) / ((high - low) or 1.0) * 65000  # the valleys high: the summits flood out first
    flooding = np.clip(scaled, 0, 65535).astype(np.uint16)
    markers = markers.astype(np.int32)
    markers[~mask] = -1  # the outside: a basin of its own
    basins = ndimage.watershed_ift(flooding, markers)
    basins[~mask | (basins < 0)] = 0
    return basins.astype(np.int64)


def _drop_small(labels: np.ndarray, minimum: int) -> np.ndarray:
    """Labels 1…n again, without the grains under ``minimum`` pixels."""
    count = int(labels.max()) if labels.size else 0
    if not count:
        return labels.astype(np.int64)
    sizes = np.bincount(labels.ravel(), minlength=count + 1)
    keep = sizes >= max(1, minimum)
    keep[0] = False
    mapping = np.zeros(count + 1, dtype=np.int64)
    mapping[keep] = np.arange(1, int(keep.sum()) + 1)
    return mapping[labels]


def measure_grains(z: np.ndarray, labels: np.ndarray, pixel: tuple[float, float] = (1.0, 1.0),
                   level: float = 0.0, kind: str = "hills",
                   frame: tuple[float, float] = (0.0, 0.0)) -> Grains:
    """The quantities of :data:`QUANTITIES` for each grain of ``labels``.  ``pixel``: (size along Y, size along
    X); ``level``: the marking level (heights and volumes above it — below it for holes); ``frame``: X and Y of the
    image's left and bottom edges (for the centres)."""
    z = np.asarray(z, dtype=float)
    labels = np.asarray(labels, dtype=np.int64)
    rows, cols = z.shape
    dy, dx = pixel
    pixel_area = dx * dy
    n = int(labels.max()) + 1 if labels.size else 1
    flat = labels.ravel()
    finite = np.isfinite(z).ravel()
    values_z = np.where(finite, z.ravel(), 0.0)
    pixels = np.bincount(flat, minlength=n).astype(float)
    counted = np.bincount(flat, weights=finite.astype(float), minlength=n)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.bincount(flat, weights=values_z, minlength=n) / counted
    highest = np.full(n, -np.inf)
    lowest = np.full(n, np.inf)
    np.maximum.at(highest, flat[finite], z.ravel()[finite])
    np.minimum.at(lowest, flat[finite], z.ravel()[finite])
    sign = 1.0 if kind == "hills" else -1.0
    depth = np.where(finite, np.maximum(sign * (z.ravel() - level), 0.0), 0.0)
    volume = np.bincount(flat, weights=depth, minlength=n) * pixel_area
    height = (highest - level) if kind == "hills" else (level - lowest)
    r_idx, c_idx = np.indices((rows, cols))
    x0, y0 = frame
    xs = (x0 + (c_idx + 0.5) * dx).ravel()
    ys = (y0 + (rows - r_idx - 0.5) * dy).ravel()
    with np.errstate(invalid="ignore", divide="ignore"):
        cx = np.bincount(flat, weights=xs, minlength=n) / pixels
        cy = np.bincount(flat, weights=ys, minlength=n) / pixels
        ex = xs - cx[flat]
        ey = ys - cy[flat]
        sxx = np.bincount(flat, weights=ex * ex, minlength=n) / pixels + dx * dx / 12  # (a pixel's own spread)
        syy = np.bincount(flat, weights=ey * ey, minlength=n) / pixels + dy * dy / 12
        sxy = np.bincount(flat, weights=ex * ey, minlength=n) / pixels
    half_trace, root = (sxx + syy) / 2, np.sqrt(((sxx - syy) / 2) ** 2 + sxy ** 2)
    major = 4 * np.sqrt(np.maximum(half_trace + root, 0.0))     # full axes of the ellipse with these moments
    minor = 4 * np.sqrt(np.maximum(half_trace - root, 0.0))
    orientation = np.degrees(0.5 * np.arctan2(2 * sxy, sxx - syy))  # of the major axis, counter-clockwise from X
    perimeter = np.zeros(n)
    padded = np.pad(labels, 1)
    for axis, length in ((1, dy), (0, dx)):  # edges between neighbours along X (length dy) and along Y (dx)
        first = padded[:, :-1] if axis == 1 else padded[:-1, :]
        second = padded[:, 1:] if axis == 1 else padded[1:, :]
        differ = first != second
        perimeter += np.bincount(first[differ], minlength=n) * length
        perimeter += np.bincount(second[differ], minlength=n) * length
    edge_labels = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    touches = np.zeros(n, dtype=bool)
    touches[edge_labels] = True
    area = pixels * pixel_area
    values = {"area": area, "diameter": 2 * np.sqrt(area / math.pi), "perimeter": perimeter, "height": height,
              "mean": mean, "maximum": highest, "minimum": lowest, "volume": volume, "major": major, "minor": minor,
              "orientation": orientation, "centre_x": cx, "centre_y": cy}
    return Grains(labels=labels, values={k: np.asarray(v[1:], dtype=float) for k, v in values.items()},
                  touches_edge=touches[1:], pixel=(dy, dx), image_area=rows * cols * pixel_area, level=float(level),
                  kind=kind, extra={"pixel_area": pixel_area})


def filter_grains(grains: Grains, ranges: dict[str, tuple[float | None, float | None]] | None = None,
                  drop_edge: bool = False) -> np.ndarray:
    """The labels of the grains kept (numbered 1…m again): each quantity of ``ranges`` within (low, high) (None:
    no limit), and none touching the image's edge with ``drop_edge``."""
    keep = np.ones(grains.count, dtype=bool)
    for key, (low, high) in (ranges or {}).items():
        values = grains.values[key]
        if low is not None:
            keep &= values >= low
        if high is not None:
            keep &= values <= high
    if drop_edge:
        keep &= ~grains.touches_edge
    mapping = np.zeros(grains.count + 1, dtype=np.int64)
    mapping[1:][keep] = np.arange(1, int(keep.sum()) + 1)
    return mapping[grains.labels]
