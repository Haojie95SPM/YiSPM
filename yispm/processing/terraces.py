# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Terraces and step heights of a stepped surface (``[row, column]``, NaN = no data).

1. :func:`segment_terraces` — the terraces: the image cut along its step edges (where the local slope is far
   above the typical slope of the image), each piece large enough a terrace.
2. :func:`fit_terraces` — one polynomial background (the sample's tilt and the scanner's bow, of degree 1 to 3)
   common to every terrace, plus a height for each terrace:

   * "step": the heights are whole multiples of a single step height h (z = background + c₀ + nᵢ·h), the levels
     nᵢ found together with h (from the free heights, or from a step height given);
   * "free": each terrace its own height.

   The result: the step height with its uncertainty (from how well the free terrace heights follow nᵢ·h), each
   terrace's level and height, and the image without the background (the terraces flat at their heights).

History step {"step": TERRACE_LEVEL, "degree": 1, "threshold": 5.0, "min_area": 50, "grow": 1, "mode": "step",
"expected": 0.0}: the image minus the background fitted with these settings.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

TERRACE_LEVEL = "terrace_level"
TERRACE_MODES: dict[str, str] = {"step": "Common step height", "free": "Independent heights"}
MAX_FIT_PIXELS = 250_000  # the fit takes every n-th pixel of larger images (the result is the same within noise)


@dataclass
class TerraceFit:
    """The terraces and their heights (:func:`fit_terraces`)."""

    labels: np.ndarray            # 0: step edges and pieces too small; 1…n: the terraces
    areas: np.ndarray             # pixels of each terrace
    heights: np.ndarray           # each terrace's height above the lowest one (after the background)
    levels: np.ndarray            # "step": each terrace's whole number of steps above the lowest; "free": -1
    step: float                   # step height h ("step"; NaN when there are fewer than two levels)
    step_error: float             # its standard error from the scatter of the free heights around nᵢ·h
    background: np.ndarray        # the fitted polynomial over the whole image (with the lowest terrace's height)
    residual_rms: float           # RMS of the terrace pixels around the fit
    mode: str = "step"
    degree: int = 1
    extra: dict = field(default_factory=dict)

    @property
    def count(self) -> int:
        return len(self.areas)

    def levelled(self, z: np.ndarray) -> np.ndarray:
        """``z`` without the background: the terraces flat, the lowest at 0."""
        return np.asarray(z, dtype=float) - self.background


def slope_map(z: np.ndarray) -> np.ndarray:
    """The local slope (per pixel) of ``z`` lightly smoothed, after its best plane is taken away."""
    from scipy import ndimage  # here: keeps start-up quick

    from .image import subtract_plane

    z = subtract_plane(np.asarray(z, dtype=float))
    finite = np.isfinite(z)
    filled = np.where(finite, z, np.nanmedian(z) if finite.any() else 0.0)
    smooth = ndimage.gaussian_filter(filled, 0.7, mode="nearest")
    gy, gx = np.gradient(smooth)
    slope = np.hypot(gx, gy)
    slope[~finite] = np.nan
    return slope


def edge_level(slope: np.ndarray, threshold: float) -> float:
    """The slope above which a pixel is a step edge: the median slope + ``threshold`` × 1.4826 × its median
    absolute deviation (the slopes of the terraces' noise)."""
    values = slope[np.isfinite(slope)]
    if values.size == 0:
        return math.inf
    median = float(np.median(values))
    spread = 1.4826 * float(np.median(np.abs(values - median)))
    return median + float(threshold) * (spread or median or 1.0)


def segment_terraces(z: np.ndarray, threshold: float = 5.0, min_area: int = 50, grow: int = 1) -> np.ndarray:
    """The terraces of ``z``: labels 1…n of the pieces left between the step edges (pixels steeper than
    :func:`edge_level` with ``threshold``, widened by ``grow`` pixels), largest first; pieces under ``min_area``
    pixels are left out (0)."""
    from scipy import ndimage

    z = np.asarray(z, dtype=float)
    slope = slope_map(z)
    edges = ~np.isfinite(slope) | (slope > edge_level(slope, threshold))
    if grow > 0:
        edges = ndimage.binary_dilation(edges, iterations=int(grow))
    labels, count = ndimage.label(~edges & np.isfinite(z))
    if not count:
        return labels
    sizes = np.bincount(labels.ravel(), minlength=count + 1)
    sizes[0] = 0
    order = [k for k in np.argsort(-sizes) if k > 0 and sizes[k] >= max(1, int(min_area))]
    mapping = np.zeros(count + 1, dtype=np.int64)
    mapping[order] = np.arange(1, len(order) + 1)
    return mapping[labels]


def _terms(shape: tuple[int, int], degree: int) -> list[np.ndarray]:
    """x^i·y^j (1 ≤ i + j ≤ degree) over the image, x and y from about −1 to 1: the background without its constant."""
    rows, cols = np.indices(shape, dtype=float)
    x = (cols - (shape[1] - 1) / 2) / max(shape[1] / 2, 1.0)
    y = (rows - (shape[0] - 1) / 2) / max(shape[0] / 2, 1.0)
    return [x ** i * y ** j for i in range(degree + 1) for j in range(degree + 1 - i) if 0 < i + j]


def fit_terraces(z: np.ndarray, labels: np.ndarray, degree: int = 1, mode: str = "step",
                 expected: float = 0.0) -> TerraceFit:
    """The background and heights of the terraces ``labels`` (see the module).  ``expected``: a step height to
    start from (0: found from the terraces).  Raises ValueError without any terrace."""
    if mode not in TERRACE_MODES:
        raise ValueError(f"Unknown terrace fit {mode!r}")
    z = np.asarray(z, dtype=float)
    labels = np.asarray(labels)
    count = int(labels.max()) if labels.size else 0
    if count < 1:
        raise ValueError("No terrace found: lower the edge threshold or the minimum area")
    degree = int(min(max(degree, 0), 3))
    terms = _terms(z.shape, degree)
    used = (labels > 0) & np.isfinite(z)
    picked = np.flatnonzero(used.ravel())
    if picked.size > MAX_FIT_PIXELS:
        picked = picked[:: int(math.ceil(picked.size / MAX_FIT_PIXELS))]
    values = z.ravel()[picked]
    which = labels.ravel()[picked] - 1
    columns = np.column_stack([t.ravel()[picked] for t in terms]) if terms else np.zeros((picked.size, 0))
    areas = np.bincount(labels[used].ravel(), minlength=count + 1)[1:].astype(float)

    # free heights: the background terms and one constant per terrace
    indicator = np.zeros((picked.size, count))
    indicator[np.arange(picked.size), which] = 1.0
    solution, *_ = np.linalg.lstsq(np.hstack([columns, indicator]), values, rcond=None)
    coefficients, free = solution[:len(terms)], solution[len(terms):]
    lowest = float(free.min())
    levels = np.full(count, -1)
    step = step_error = math.nan
    if mode == "step" and count >= 2:
        heights_free = free - lowest
        guess = float(expected) if expected and expected > 0 else _step_guess(heights_free, areas)
        for _ in range(20):
            if not (guess > 0 and math.isfinite(guess)):
                break
            new_levels = np.round(heights_free / guess).astype(int)
            new_levels -= new_levels.min()
            if new_levels.max() == 0:
                break
            design = np.column_stack([columns, np.ones(picked.size), new_levels[which].astype(float)])
            solution, *_ = np.linalg.lstsq(design, values, rcond=None)
            coefficients, base, step = solution[:len(terms)], float(solution[-2]), float(solution[-1])
            converged = np.array_equal(new_levels, levels)
            levels, lowest = new_levels, base
            if converged:
                break
            guess = abs(step)
        if levels.max() > 0 and step < 0:  # (levels counted upwards)
            step = abs(step)
        if levels.max() <= 0:
            levels, step = np.full(count, -1), math.nan
    background = sum((c * t for c, t in zip(coefficients, terms)), np.zeros(z.shape)) + lowest
    if mode == "step" and math.isfinite(step):
        heights = levels * step
        model = background.ravel()[picked] + levels[which] * step
        step_error = _step_error(free, levels, areas)
    else:
        background_free = sum((c * t for c, t in zip(coefficients, terms)), np.zeros(z.shape))
        background = background_free + float(free.min())
        heights = free - float(free.min())
        model = background_free.ravel()[picked] + free[which]
    residual = float(np.sqrt(np.mean((values - model) ** 2))) if values.size else math.nan
    return TerraceFit(labels=labels, areas=areas, heights=np.asarray(heights, dtype=float), levels=levels,
                      step=step, step_error=step_error, background=background, residual_rms=residual, mode=mode,
                      degree=degree, extra={"free_heights": free - float(free.min())})


def _step_guess(heights: np.ndarray, weights: np.ndarray) -> float:
    """A first step height: the smallest difference between terrace heights that is clearly above their scatter,
    refined as the best whole-number fit of every height."""
    ordered = np.sort(heights)
    gaps = np.diff(ordered)
    gaps = gaps[gaps > 0]
    if gaps.size == 0:
        return math.nan
    scale = float(gaps.max())
    significant = gaps[gaps > 0.25 * scale]
    guess = float(significant.min()) if significant.size else scale
    # the h near the guess with which every height is closest to a whole number of steps
    candidates = guess * np.linspace(0.5, 1.5, 201)
    misfit = [np.sum(weights * (heights / h - np.round(heights / h)) ** 2 * h ** 2) for h in candidates]
    best = float(candidates[int(np.argmin(misfit))])
    # (a half of the true step also fits well: keep the largest h that fits about as well)
    for divisor in (1, 2, 3):
        larger = best * divisor
        cost = np.sum(weights * (heights / larger - np.round(heights / larger)) ** 2 * larger ** 2)
        if cost <= 1.5 * min(misfit) + 1e-30:
            guess = larger
    return guess


def _step_error(free: np.ndarray, levels: np.ndarray, weights: np.ndarray) -> float:
    """The standard error of the slope of the free terrace heights against their levels (a straight-line fit, each
    terrace one point): how consistently the terraces are whole numbers of steps apart.  NaN for fewer than three
    terraces or two levels."""
    if np.unique(levels).size < 2 or levels.size < 3:
        return math.nan
    n, h = levels.astype(float), np.asarray(free, dtype=float)
    spread = float(np.sum((n - n.mean()) ** 2))
    slope = float(np.sum((n - n.mean()) * (h - h.mean())) / spread)
    residual = h - h.mean() - slope * (n - n.mean())
    return float(math.sqrt(np.sum(residual ** 2) / (levels.size - 2) / spread))


def terrace_level(z: np.ndarray, degree: int = 1, threshold: float = 5.0, min_area: int = 50, grow: int = 1,
                  mode: str = "step", expected: float = 0.0) -> np.ndarray:
    """``z`` without the background found by the terrace fit (the history step :data:`TERRACE_LEVEL`)."""
    labels = segment_terraces(z, threshold, min_area, grow)
    return fit_terraces(z, labels, degree, mode, expected).levelled(z)


def terrace_text(step: dict) -> str:
    degree = int(step.get("degree", 1))
    return f"terraces levelled (background of degree {degree}, {TERRACE_MODES.get(step.get('mode', 'step'), '').lower()})"
