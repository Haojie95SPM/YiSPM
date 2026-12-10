# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Profiles of images: the values along a line drawn on the image (Profile, Multiple profile)."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .geometry import bilinear

LOOK_FOR = ("maximum", "minimum", "average")


@dataclass
class ProfileOptions:
    """How a profile takes its values: interpolated on the line, or with an influence radius (pixels) the
    maximum / minimum / average of the pixels around each point (see :func:`influence_profile`)."""

    influence: bool = False
    look_for: str = "maximum"
    radius: float = 4.0

    def text(self) -> str:
        return f"{self.radius:g} px, {self.look_for} of the pixels within it" if self.influence else ""


def profile_points(start: tuple[float, float], end: tuple[float, float]) -> int:
    """How many points a profile from ``start`` to ``end`` ((row, col) in pixels) gets: one per pixel
    crossed (the length in pixels + 1), at least 2."""
    return max(2, int(round(math.hypot(end[0] - start[0], end[1] - start[1]))) + 1)


def line_profile(z: np.ndarray, start: tuple[float, float], end: tuple[float, float],
                 points: int | None = None) -> np.ndarray:
    """The values of ``z`` at ``points`` evenly spaced points from ``start`` to ``end`` (both included).

    ``start`` and ``end`` are (row, col) in pixels, fractional: pixel (r, c) has its centre at (r, c),
    row 0 is the first row of ``z``.  Values between pixel centres are interpolated bilinearly; the
    half pixel between the outer centres and the edge of the image takes the edge pixels' values;
    points outside the image are NaN (e.g. a line of Multiple profile that leaves a smaller image).
    """
    n = profile_points(start, end) if points is None else max(2, int(points))
    return bilinear(z, np.linspace(start[0], end[0], n), np.linspace(start[1], end[1], n))


def influence_profile(z: np.ndarray, start: tuple[float, float], end: tuple[float, float], radius: float,
                      look_for: str = "maximum", points: int | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Profile with an influence radius: at each of the points of :func:`line_profile`, the highest
    ("maximum"), lowest ("minimum") or mean ("average") value of the pixels whose centres lie within
    ``radius`` pixels of it — e.g. the tops of the atoms along a row that the line does not follow exactly.

    Returns ``(values, chosen)``: ``chosen`` is (points × 2) (row, col) of the pixel taken at each point
    (maximum / minimum; NaN for "average" and where no pixel is near)."""
    if look_for not in LOOK_FOR:
        raise ValueError(f"Unknown look for {look_for!r}")
    z = np.asarray(z, dtype=float)
    rows, cols = z.shape
    n = profile_points(start, end) if points is None else max(2, int(points))
    r = np.linspace(start[0], end[0], n)
    c = np.linspace(start[1], end[1], n)
    reach = int(math.ceil(radius)) + 1
    dr, dc = (a.ravel() for a in np.mgrid[-reach:reach + 1, -reach:reach + 1])
    near_r = np.rint(r).astype(int)[:, None] + dr[None, :]   # candidate pixels around each point
    near_c = np.rint(c).astype(int)[:, None] + dc[None, :]
    usable = ((near_r - r[:, None]) ** 2 + (near_c - c[:, None]) ** 2 <= radius ** 2) \
        & (near_r >= 0) & (near_r < rows) & (near_c >= 0) & (near_c < cols)
    values = np.where(usable, z[np.clip(near_r, 0, rows - 1), np.clip(near_c, 0, cols - 1)], np.nan)
    inside = (r >= -0.5) & (r <= rows - 0.5) & (c >= -0.5) & (c <= cols - 0.5)  # (as line_profile)
    values[~inside] = np.nan
    found = np.isfinite(values).any(axis=1)
    chosen = np.full((n, 2), np.nan)
    result = np.full(n, np.nan)
    if look_for == "average":
        with np.errstate(invalid="ignore", divide="ignore"):
            totals = np.nansum(values, axis=1)
            counts = np.isfinite(values).sum(axis=1)
            result = np.where(counts > 0, totals / np.maximum(counts, 1), np.nan)
        return result, chosen
    filled = np.where(np.isfinite(values), values, -np.inf if look_for == "maximum" else np.inf)
    index = np.argmax(filled, axis=1) if look_for == "maximum" else np.argmin(filled, axis=1)
    k = np.arange(n)
    result[found] = values[k, index][found]
    chosen[found] = np.stack([near_r[k, index], near_c[k, index]], axis=1)[found]
    return result, chosen


def polyline_profile(z: np.ndarray, vertices: list[tuple[float, float]], options: ProfileOptions | None = None
                     ) -> tuple[np.ndarray, np.ndarray, list[int]]:
    """The profile along a line of several segments (vertices (row, col) in pixels): each segment sampled as
    :func:`line_profile` (or :func:`influence_profile` with ``options.influence``), the shared vertices once.

    Returns ``(values, chosen, counts)``: ``chosen`` as :func:`influence_profile` (all NaN without influence
    radius), ``counts`` the number of points of each segment (its first one being the previous segment's last,
    except for the first segment)."""
    if len(vertices) < 2:
        raise ValueError("A profile needs at least two points")
    options = options or ProfileOptions()
    values, chosen, counts = [], [], []
    for k, (a, b) in enumerate(zip(vertices, vertices[1:])):
        if options.influence:
            v, c = influence_profile(z, a, b, options.radius, options.look_for)
        else:
            v = line_profile(z, a, b)
            c = np.full((len(v), 2), np.nan)
        counts.append(len(v))
        values.append(v if k == 0 else v[1:])
        chosen.append(c if k == 0 else c[1:])
    return np.concatenate(values), np.concatenate(chosen), counts
