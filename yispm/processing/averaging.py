# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Average Image: images of the same pixels and frame averaged pixel by pixel, to lower the noise of one image.

* :func:`average_images` — the **mean** (the noise of N images down by √N) or the **median** (spikes, a tip change
  in one image left out) of the images, pixel by pixel; pixels without data in an image are left out of that pixel's
  average.  Optionally the images are first **aligned** on the first one (thermal drift between consecutive scans: the
  shift of each from the first by cross-correlation, to a fraction of a pixel — :func:`.drift.image_shift` —, each
  moved back by it; the parts moved in from outside have no data) and their **offsets matched** (each one's median
  difference from the first subtracted: the heights of consecutive topographies drift too).
* The **scatter** of the images around their average (1.4826 × the median absolute deviation, × √(M/(M − 1))) is the
  noise of one image; the noise of the average is that ÷ √M (the mean; 1.2533 × that for the median).
* **Copies** (:func:`copies_of`): images with exactly the same values — duplicates of one scan — add no information:
  the noise of a pixel is the same number in each copy, so their average is that same image (user's test: 12
  duplicates of one scan).  Only the M **independent** images count for the noise; copies only weigh their scan more
  (the noise of the average: σ·√(Σ cᵢ²) / Σ cᵢ, cᵢ the copies of each scan).  Averaging lowers the noise only for
  independent scans of the same area (consecutive scans, forward and backward...).

Plain numpy functions, no Qt.
"""

from __future__ import annotations

import dataclasses
import hashlib
import math
import warnings

import numpy as np

AVERAGE_METHODS: dict[str, str] = {"mean": "Mean", "median": "Median"}


@dataclasses.dataclass
class AverageResult:
    """The average ``values``; the ``shifts`` (dy, dx; pixels, rows downwards) each image was moved back by (all 0
    when not aligned); the ``offsets`` subtracted from each one (all 0 when not matched); ``count``: how many images
    have data at each pixel; ``scatter``: the noise of one image (data units), ``noise``: that of the average — both NaN
    (unknown) when the images are all copies of one; ``copies``: for each image, the first one with the same values
    (itself when none: :func:`copies_of`); ``independent``: how many images are not copies of others."""

    values: np.ndarray
    shifts: list[tuple[float, float]]
    offsets: list[float]
    count: np.ndarray
    scatter: float
    noise: float
    copies: list[int] = dataclasses.field(default_factory=list)
    independent: int = 0


def copies_of(images: list[np.ndarray]) -> list[int]:
    """For each image, the index of the first image with exactly the same values (its own index when none): copies of
    one scan (duplicated windows) — averaging them changes nothing."""
    first: dict[tuple, int] = {}
    found = []
    for k, z in enumerate(images):
        array = np.ascontiguousarray(np.asarray(z, dtype=float))
        key = (array.shape, hashlib.blake2b(array.tobytes(), digest_size=16).digest())
        found.append(first.setdefault(key, k))
    return found


def image_shifts(images: list[np.ndarray]) -> list[tuple[float, float]]:
    """The shift (dy, dx) in pixels of each image from the first one (the first: (0, 0)), by cross-correlation."""
    from .drift import image_shift

    reference = np.asarray(images[0], dtype=float)
    return [(0.0, 0.0)] + [image_shift(reference, np.asarray(z, dtype=float)) for z in images[1:]]


def moved_back(z: np.ndarray, shift: tuple[float, float]) -> np.ndarray:
    """``z`` moved back by ``shift`` (dy, dx): the pixel r takes the value at r + shift (bilinear between pixels;
    from outside the image: no data) — an image shifted by ``shift`` from another lies on it again."""
    z = np.asarray(z, dtype=float)
    dy, dx = (float(v) for v in shift)
    if dy == 0 and dx == 0:
        return z.copy()
    from .geometry import bilinear

    rows, cols = np.indices(z.shape, dtype=float)
    return bilinear(z, rows + dy, cols + dx)


def _quiet(function, *args, **kwargs):
    with warnings.catch_warnings():  # (a pixel without data in every image: NaN, no warning)
        warnings.simplefilter("ignore", RuntimeWarning)
        return function(*args, **kwargs)


def average_images(images: list[np.ndarray], method: str = "mean", align: bool = False, match_offsets: bool = False,
                   common_only: bool = False, shifts: list[tuple[float, float]] | None = None) -> AverageResult:
    """The average of ``images`` (2D arrays of one shape) pixel by pixel — ``method`` "mean" or "median" — after
    aligning them on the first one (``align``; ``shifts``: those already known, see :func:`image_shifts`) and matching
    their offsets to it (``match_offsets``).  ``common_only``: the pixels where an image has no data (e.g. moved in by
    the alignment) left without data.  Raises ValueError for fewer than two images, images of other shapes or an
    unknown method."""
    if method not in AVERAGE_METHODS:
        raise ValueError(f"Unknown way to average {method!r}")
    if len(images) < 2:
        raise ValueError("Choose at least two images to average")
    arrays = [np.asarray(z, dtype=float) for z in images]
    if len({z.shape for z in arrays}) > 1:
        raise ValueError("The images have different numbers of pixels: they cannot be averaged")
    copies = copies_of(arrays)
    if align:
        shifts = list(shifts) if shifts is not None and len(shifts) == len(arrays) else image_shifts(arrays)
        arrays = [moved_back(z, s) for z, s in zip(arrays, shifts)]
    else:
        shifts = [(0.0, 0.0)] * len(arrays)
    offsets = [0.0] * len(arrays)
    if match_offsets:
        for k in range(1, len(arrays)):
            offset = float(_quiet(np.nanmedian, arrays[k] - arrays[0]))
            offsets[k] = offset if math.isfinite(offset) else 0.0
            arrays[k] = arrays[k] - offsets[k]
    stack = np.stack(arrays)
    count = np.isfinite(stack).sum(axis=0)
    values = _quiet(np.nanmean if method == "mean" else np.nanmedian, stack, axis=0)
    if common_only:
        values = np.where(count == len(arrays), values, np.nan)
    # the noise: from the independent images only (copies do not scatter: they would give a noise of 0)
    originals = sorted(set(copies))
    m = len(originals)
    scatter = noise = math.nan
    if m >= 2:
        distinct = stack[originals]
        centre = _quiet(np.nanmean, distinct, axis=0)
        residuals = (distinct - centre[None])[np.isfinite(distinct) & np.isfinite(centre)[None]]
        if residuals.size:
            spread = 1.4826 * float(np.median(np.abs(residuals - np.median(residuals))))
            scatter = spread * math.sqrt(m / (m - 1))
            finite = distinct[np.isfinite(distinct)]
            span = float(np.ptp(finite)) if finite.size else 0.0
            if scatter <= 1e-9 * span:  # (the same values but for rounding, e.g. one scan levelled twice: copies)
                copies, m, scatter = [0] * len(arrays), 1, math.nan
            else:
                weights = np.array([copies.count(k) for k in originals], dtype=float)  # (copies weigh their scan more)
                noise = scatter * math.sqrt(float(np.sum(weights ** 2))) / float(np.sum(weights))
                noise *= 1.0 if method == "mean" else 1.2533
    return AverageResult(values=values, shifts=[(float(a), float(b)) for a, b in shifts], offsets=offsets,
                         count=count, scatter=scatter, noise=noise, copies=copies, independent=m)
