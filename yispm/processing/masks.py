# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Masks of images: a True / False array of the image's shape marking pixels to treat apart (particles, defects,
a terrace...).

* made by :func:`threshold_mask` (heights above / below / between levels; :func:`otsu_threshold` finds the level
  that best splits the heights in two), :func:`outlier_mask` (pixels far from the median of their neighbours) or
  :func:`shape_mask` (a rectangle or an ellipse drawn on the image);
* changed by :func:`grow`, :func:`shrink`, :func:`fill_holes`, :func:`remove_small`, inversion and combination
  (union, difference, intersection: :func:`combine`);
* used by the history steps :data:`FILL_MASK` (the masked pixels filled in from around them,
  :func:`~yispm.processing.defects.fill_laplace`) and :data:`MASK_LEVEL` (the plane or 2nd-order surface fitted to
  the pixels outside the mask, subtracted from the whole image), which carry the mask packed into text
  (:func:`pack_mask`).
"""

from __future__ import annotations

import base64

import numpy as np

FILL_MASK = "fill_mask"    # history step {"step": ..., "mask": pack_mask(mask), "shape": [rows, cols]}
MASK_LEVEL = "mask_level"  # {"step": ..., "mask": ..., "shape": ..., "order": 1 | 2}: fitted outside the mask
COMBINE_MODES: dict[str, str] = {"replace": "Replace", "add": "Add to the mask", "remove": "Remove from the mask",
                                 "intersect": "Keep the common part"}


def pack_mask(mask: np.ndarray) -> str:
    """A mask as text (one bit per pixel, base64): for history steps and saved windows."""
    return base64.b64encode(np.packbits(np.asarray(mask, dtype=bool).ravel()).tobytes()).decode("ascii")


def unpack_mask(text: str, shape) -> np.ndarray:
    """The mask of :func:`pack_mask` (``shape``: its rows and columns).  Raises ValueError for a wrong text."""
    rows, cols = (int(v) for v in shape)
    try:
        bits = np.unpackbits(np.frombuffer(base64.b64decode(text.encode("ascii"), validate=True), dtype=np.uint8))
    except (ValueError, TypeError) as exc:
        raise ValueError("Not a mask") from exc
    if bits.size < rows * cols:
        raise ValueError("The mask is smaller than its shape")
    return bits[:rows * cols].reshape(rows, cols).astype(bool)


def step_mask(step: dict, shape) -> np.ndarray:
    """The mask of a :data:`FILL_MASK` / :data:`MASK_LEVEL` step, checked against the image's ``shape``."""
    mask = unpack_mask(step["mask"], step["shape"])
    if mask.shape != tuple(shape):
        raise ValueError("The mask was made for an image of another size")
    return mask


def threshold_mask(z: np.ndarray, low: float | None = None, high: float | None = None) -> np.ndarray:
    """The pixels at or above ``low`` and at or below ``high`` (either may be None: no limit)."""
    z = np.asarray(z, dtype=float)
    mask = np.isfinite(z)
    with np.errstate(invalid="ignore"):
        if low is not None:
            mask &= z >= low
        if high is not None:
            mask &= z <= high
    return mask


def otsu_threshold(z: np.ndarray, bins: int = 256) -> float:
    """The level that splits the values in the two groups that differ most (Otsu's method: the largest variance
    between the groups)."""
    values = np.asarray(z, dtype=float)
    values = values[np.isfinite(values)]
    if values.size == 0:
        return float("nan")
    low, high = float(values.min()), float(values.max())
    if high <= low:
        return low
    counts, edges = np.histogram(values, bins=bins, range=(low, high))
    centres = (edges[:-1] + edges[1:]) / 2
    weight = np.cumsum(counts).astype(float)
    total = weight[-1]
    mean = np.cumsum(counts * centres)
    with np.errstate(invalid="ignore", divide="ignore"):
        between = (mean[-1] * weight - mean * total) ** 2 / (weight * (total - weight))
    between[~np.isfinite(between)] = -1.0
    # two well separated groups: every level of the gap between them splits them alike — its middle
    best = np.flatnonzero(between >= between.max() * (1 - 1e-9))
    return float((edges[best[0] + 1] + edges[best[-1] + 1]) / 2)


def outlier_mask(z: np.ndarray, sigma: float = 4.0, size: int = 5) -> np.ndarray:
    """Pixels farther than ``sigma`` × the typical deviation from the median of the ``size`` × ``size`` pixels
    around them (spikes, single bad pixels, specks)."""
    from scipy import ndimage  # here: keeps start-up quick

    z = np.asarray(z, dtype=float)
    finite = np.isfinite(z)
    if not finite.any():
        return np.zeros(z.shape, dtype=bool)
    filled = np.where(finite, z, np.median(z[finite]))
    deviation = filled - ndimage.median_filter(filled, size=int(size), mode="nearest")
    typical = 1.4826 * np.median(np.abs(deviation[finite]))
    if typical <= 0:
        typical = float(np.std(deviation[finite])) or 1.0
    return finite & (np.abs(deviation) > float(sigma) * typical)


def shape_mask(shape: tuple[int, int], region, form: str = "rectangle") -> np.ndarray:
    """A rectangle [row0, row1, col0, col1] (ends excluded), or the ellipse inscribed in it."""
    from .defects import spots_mask

    return spots_mask(shape, [[*list(region)[:4], "rectangle" if form == "rectangle" else "ellipse"]])


def _disc(radius: int) -> np.ndarray:
    rows, cols = np.indices((2 * radius + 1, 2 * radius + 1)) - radius
    return rows ** 2 + cols ** 2 <= radius ** 2 + radius  # (a round disc: a little more than the circle)


def grow(mask: np.ndarray, pixels: int = 1) -> np.ndarray:
    """The mask grown by ``pixels`` in every direction."""
    from scipy import ndimage

    mask = np.asarray(mask, dtype=bool)
    return ndimage.binary_dilation(mask, structure=_disc(int(pixels))) if pixels > 0 and mask.any() else mask.copy()


def shrink(mask: np.ndarray, pixels: int = 1) -> np.ndarray:
    """The mask shrunk by ``pixels`` (the image's edge does not eat into it)."""
    from scipy import ndimage

    mask = np.asarray(mask, dtype=bool)
    if pixels <= 0 or not mask.any():
        return mask.copy()
    return ndimage.binary_erosion(mask, structure=_disc(int(pixels)), border_value=1)


def fill_holes(mask: np.ndarray) -> np.ndarray:
    """The mask with the holes it encloses filled."""
    from scipy import ndimage

    return ndimage.binary_fill_holes(np.asarray(mask, dtype=bool))


def remove_small(mask: np.ndarray, minimum: int) -> np.ndarray:
    """The mask without its parts (connected along X and Y) of fewer than ``minimum`` pixels."""
    from scipy import ndimage

    mask = np.asarray(mask, dtype=bool)
    labels, count = ndimage.label(mask)
    if not count or minimum <= 1:
        return mask.copy()
    sizes = np.bincount(labels.ravel())
    keep = sizes >= int(minimum)
    keep[0] = False
    return keep[labels]


def combine(old: np.ndarray | None, new: np.ndarray, mode: str = "replace") -> np.ndarray:
    """A new mask put together with the old one: "replace", "add" (union), "remove" (difference), "intersect"."""
    new = np.asarray(new, dtype=bool)
    if old is None or mode == "replace" or np.shape(old) != new.shape:
        return new.copy()
    old = np.asarray(old, dtype=bool)
    if mode == "add":
        return old | new
    if mode == "remove":
        return old & ~new
    if mode == "intersect":
        return old & new
    raise ValueError(f"Unknown mask combination {mode!r}")


def fill_mask_text(step: dict) -> str:
    count = int(unpack_mask(step["mask"], step["shape"]).sum()) if step.get("mask") else 0
    return f"masked data interpolated ({count} px)"


def mask_level_text(step: dict) -> str:
    what = "plane" if int(step.get("order", 1)) == 1 else "2nd-order fit"
    return f"{what} subtracted (fitted outside the mask)"
