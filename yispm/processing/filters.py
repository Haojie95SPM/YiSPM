# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Nonlinear filters of images (``[row, column]``, NaN = no data): each pixel from the values of a square window
around it, not a weighted sum (as the smooths and the matrix convolution are).

* "median" — the median of the window: spikes and salt-and-pepper noise gone, edges kept sharp;
* "conservative" — the pixel clipped to the lowest … highest value of its neighbours (conservative denoise): only
  the pixels that stand out alone change;
* "minimum" / "maximum" — the lowest / highest value of the window (erosion / dilation of the heights);
* "kuwahara" — the mean of whichever of the four corner squares of the window (each (size + 1)/2 wide) varies
  least: noise smoothed, edges kept.

History step {"step": RANK_FILTER, "filter": "median", "size": 3} (size: the window's width in pixels, odd).
Pixels without data stay without data; inside a window they count as the median of the image.
"""

from __future__ import annotations

import numpy as np

RANK_FILTER = "rank_filter"
RANK_FILTERS: dict[str, str] = {"median": "Median", "conservative": "Conservative denoise", "minimum": "Minimum",
                                "maximum": "Maximum", "kuwahara": "Kuwahara"}
RANK_SIZES = (3, 5, 7, 9, 11, 15, 21)


def rank_filter(z: np.ndarray, kind: str = "median", size: int = 3) -> np.ndarray:
    """``z`` filtered by the nonlinear filter ``kind`` over windows of ``size`` × ``size`` pixels (odd, ≥ 3)."""
    from scipy import ndimage  # here: keeps start-up quick

    if kind not in RANK_FILTERS:
        raise ValueError(f"Unknown filter {kind!r}")
    size = int(size)
    if size < 3 or size % 2 == 0:
        raise ValueError("The window of a filter is an odd number of pixels, at least 3")
    z = np.asarray(z, dtype=float)
    missing = ~np.isfinite(z)
    if missing.all():
        return z.copy()
    filled = np.where(missing, np.median(z[~missing]), z)
    if kind == "median":
        out = ndimage.median_filter(filled, size=size, mode="nearest")
    elif kind == "minimum":
        out = ndimage.minimum_filter(filled, size=size, mode="nearest")
    elif kind == "maximum":
        out = ndimage.maximum_filter(filled, size=size, mode="nearest")
    elif kind == "conservative":
        footprint = np.ones((size, size), dtype=bool)
        footprint[size // 2, size // 2] = False  # the neighbours, not the pixel itself
        low = ndimage.minimum_filter(filled, footprint=footprint, mode="nearest")
        high = ndimage.maximum_filter(filled, footprint=footprint, mode="nearest")
        out = np.clip(filled, low, high)
    else:
        out = kuwahara(filled, size)
    out[missing] = np.nan
    return out


def kuwahara(z: np.ndarray, size: int = 5) -> np.ndarray:
    """Kuwahara filter: each pixel the mean of the least varying of the four (size + 1)/2 × (size + 1)/2 squares
    that have it as a corner."""
    z = np.asarray(z, dtype=float)
    reach = size // 2
    side = reach + 1
    padded = np.pad(z, reach, mode="reflect" if min(z.shape) > reach else "edge")
    sums = np.zeros((padded.shape[0] + 1, padded.shape[1] + 1))
    squares = np.zeros_like(sums)
    sums[1:, 1:] = padded.cumsum(axis=0).cumsum(axis=1)
    squares[1:, 1:] = (padded ** 2).cumsum(axis=0).cumsum(axis=1)
    rows, cols = z.shape
    best_mean = np.zeros(z.shape)
    best_variance = np.full(z.shape, np.inf)

    def at(table: np.ndarray, row: int, col: int) -> np.ndarray:
        """``table`` at (r + row, c + col) for every pixel (r, c): a shifted block of it."""
        return table[row:row + rows, col:col + cols]

    for dr, dc in ((0, 0), (0, reach), (reach, 0), (reach, reach)):  # top-left corners of the four squares
        total = at(sums, dr + side, dc + side) - at(sums, dr, dc + side) - at(sums, dr + side, dc) + at(sums, dr, dc)
        total2 = (at(squares, dr + side, dc + side) - at(squares, dr, dc + side) - at(squares, dr + side, dc)
                  + at(squares, dr, dc))
        mean = total / side ** 2
        variance = total2 / side ** 2 - mean ** 2
        better = variance < best_variance
        np.copyto(best_mean, mean, where=better)
        np.copyto(best_variance, variance, where=better)
    return best_mean


def rank_filter_text(step: dict) -> str:
    size = int(step.get("size", 3))
    return f"{RANK_FILTERS.get(step.get('filter', 'median'), 'median').lower()} filter ({size} × {size} px)"
