# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Relief of height maps for the 3D view (user's wish: a better 3D picture): the heights as drawn, how much of the sky
each point sees (ambient occlusion) and the shadows the surface casts — worked out once per image and light from the
heights alone, so that the 3D view (on the graphics card or the processor) only looks them up.

* :func:`prepare_heights`   - the heights as drawn, 0 … 1: their full range or without outliers, smoothed, finer
  (cubic) for small images
* :func:`ambient_occlusion` - the share of the sky hidden at each point by the surface around it (horizons in 8
  directions)
* :func:`cast_shadows`      - which points see the light (rays cast over the height field; soft edges for a light of
  some size)
* :func:`resample`          - an array (and its colours) on another number of rows and columns

Heights are in world units (those of the 3D view), ``dx`` / ``dy`` the distance between columns / rows in the same
units; row 0 is the top of the image (+y), the light's rotation is measured from +x towards +y (as in the 3D view).
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np
from scipy import ndimage

from .image import robust_levels

HEIGHT_RANGES = {"full": "Full range", "robust": "Without outliers (0.5 … 99.5 %)"}
INTERPOLATIONS = {"linear": "As measured (linear)", "cubic": "Smooth (cubic, small images)"}
CUBIC_TARGET = 512      # "cubic": small images resampled to about this many points per side (at most 8 times finer)
MAX_SIDE = 4096         # heights drawn: at most this many points per side
AO_SIDE = 512           # ambient occlusion: worked out on at most this many points per side
SHADOW_SIDE = 640       # shadows: likewise
AO_DIRECTIONS = 8


@dataclasses.dataclass
class Heights:
    """The heights as drawn: ``values`` 0 … 1 (``low`` … ``high`` of the data, clipped), ``mask`` where there are
    data; ``factor`` = points drawn per point of the image (along each axis)."""
    values: np.ndarray
    mask: np.ndarray
    low: float
    high: float
    factor: tuple[float, float]


def resample(values: np.ndarray, shape: tuple[int, int], order: int = 1) -> np.ndarray:
    """``values`` (rows × cols, or rows × cols × channels) on ``shape`` rows × cols: the first and last points kept in
    place (linear: ``order`` 1, cubic: 3, nearest: 0)."""
    values = np.asarray(values)
    if values.shape[:2] == tuple(shape):
        return values
    zoom = (shape[0] / values.shape[0], shape[1] / values.shape[1]) + (1.0,) * (values.ndim - 2)
    out = ndimage.zoom(values, zoom, order=order, mode="nearest", grid_mode=False)
    if out.shape[:2] != tuple(shape):  # (rounding of the zoom)
        fixed = np.empty(tuple(shape) + values.shape[2:], dtype=out.dtype)
        rows, cols = min(shape[0], out.shape[0]), min(shape[1], out.shape[1])
        fixed[...] = out[-1:, -1:] if out.size else 0
        fixed[:rows, :cols] = out[:rows, :cols]
        fixed[rows:, :cols] = out[rows - 1:rows, :cols]
        fixed[:, cols:] = fixed[:, cols - 1:cols]
        out = fixed
    return out


def _filled(z: np.ndarray, known: np.ndarray) -> np.ndarray:
    """``z`` with each point without data given the value of the nearest point with data (no cliff at the edge of a
    missing part: the surface around it keeps its slopes)."""
    if known.all():
        return z
    _distance, (rows, cols) = ndimage.distance_transform_edt(~known, return_indices=True)
    return z[rows, cols]


def prepare_heights(z: np.ndarray, height_range: str = "full", smoothing: float = 0.0,
                    interpolation: str = "linear") -> Heights:
    """The heights of ``z`` as the 3D view draws them (see :class:`Heights`).

    ``height_range``: "full" (minimum … maximum) or "robust" (0.5 … 99.5 % of the values: a spike or a tip change does
    not flatten the rest; the values beyond are clipped); ``smoothing``: Gaussian σ in points (0: none) — the data are
    not changed, only their 3D picture; ``interpolation`` "cubic": an image smaller than :data:`CUBIC_TARGET` points is
    drawn on more points, between its own by cubic splines (smooth slopes instead of facets)."""
    z = np.asarray(z, dtype=float)
    known = np.isfinite(z)
    if not known.any():
        return Heights(np.zeros(z.shape, np.float32), known, 0.0, 0.0, (1.0, 1.0))
    finite = z[known]
    low, high = robust_levels(finite) if height_range == "robust" else (float(finite.min()), float(finite.max()))
    filled = _filled(z, known)
    if smoothing > 0:
        filled = ndimage.gaussian_filter(filled, float(smoothing), mode="nearest")
    values = np.clip((filled - low) / (high - low), 0.0, 1.0) if high > low else np.zeros(z.shape)
    rows, cols = z.shape
    factor = 1.0
    if interpolation == "cubic" and max(rows, cols) < CUBIC_TARGET:
        factor = min(8.0, CUBIC_TARGET / max(rows, cols))
    elif max(rows, cols) > MAX_SIDE:
        factor = MAX_SIDE / max(rows, cols)
    mask = known
    if factor != 1.0:
        shape = (max(2, round(rows * factor)), max(2, round(cols * factor)))
        values = np.clip(resample(values, shape, 3 if factor > 1 else 1), 0.0, 1.0)
        mask = resample(known.astype(np.uint8), shape, 0).astype(bool)
    return Heights(values.astype(np.float32), mask, low, high,
                   (values.shape[0] / rows, values.shape[1] / cols))


def _isotropic(heights: np.ndarray, dx: float, dy: float, side: int) -> tuple[np.ndarray, float]:
    """``heights`` on a grid of equal steps along both axes (at most ``side`` points per side, never finer than the
    data's own steps) and that step."""
    rows, cols = heights.shape
    width, length = dx * max(cols - 1, 1), dy * max(rows - 1, 1)
    step = max(max(width, length) / max(side - 1, 1), min(dx, dy))
    shape = (max(2, round(length / step) + 1), max(2, round(width / step) + 1))
    return resample(heights, shape, 1), step


def _radii(largest: float) -> list[int]:
    """Distances (in steps) at which the horizon is looked for: every step at first, then further apart."""
    radii, r = [], 1
    while r <= max(largest, 1.0):
        radii.append(r)
        r = max(r + 1, round(r * 1.35))
    return radii


def ambient_occlusion(heights: np.ndarray, dx: float, dy: float, radius: float,
                      directions: int = AO_DIRECTIONS, side: int = AO_SIDE) -> np.ndarray:
    """The share of the sky (0 … 1) hidden at each point by the surface within ``radius`` (world units): in each of
    ``directions`` directions, the highest horizon — the steepest rise to a point up to ``radius`` away — hides
    sin(its angle) of the sky; their mean.  0 on a peak or a flat surface, towards 1 at the bottom of a deep narrow
    pit; the foot of a step edge and the hollows between atoms are partly hidden.  Same shape as ``heights``."""
    heights = np.asarray(heights, dtype=float)
    work, step = _isotropic(heights, dx, dy, side)
    rows, cols = work.shape
    reach = max(1.0, radius / step)
    pad = int(math.ceil(reach)) + 1
    padded = np.pad(work, pad, mode="edge")
    hidden = np.zeros_like(work)
    best = np.empty_like(work)
    rise = np.empty_like(work)
    for k in range(directions):
        angle = 2 * math.pi * k / directions
        best.fill(0.0)  # (a horizon below the horizontal hides nothing)
        seen = set()
        for r in _radii(reach):
            dc, dr = round(r * math.cos(angle)), round(-r * math.sin(angle))
            if (dc, dr) in seen or (dc, dr) == (0, 0):
                continue
            seen.add((dc, dr))
            distance = math.hypot(dc, dr) * step
            np.subtract(padded[pad + dr:pad + dr + rows, pad + dc:pad + dc + cols], work, out=rise)
            rise /= distance
            np.maximum(best, rise, out=best)
        hidden += best / np.sqrt(1.0 + best * best)  # sin(atan(slope))
    hidden /= directions
    return np.clip(resample(hidden, heights.shape, 1), 0.0, 1.0).astype(np.float32)


def _lit(work: np.ndarray, step: float, rotation: float, tilt: float, softness: float) -> np.ndarray:
    """How much of a light from (``rotation``, ``tilt``) degrees, ``softness`` degrees wide, each point of ``work``
    (equal steps ``step``) sees: 0 … 1.

    The map is sampled on a grid turned so that the light's rays run along its rows (``u`` away from the light, ``v``
    across).  Along each row the highest horizon towards the light is a running maximum: a point is in shadow when an
    earlier point (nearer the light) rises above the ray from the point to the light, h(u′) + u′·s·cot θ >
    h(u) + u·s·cot θ for some u′ < u.  For a light of some size the edge is soft: the horizon's elevation e′ seen from
    the point, against the light's elevation e, hides the part (e′ − e)/width + ½ of the light's disc — so the
    half-shadow widens with the distance to what casts it, as under the sun."""
    rows, cols = work.shape
    phi, theta = math.radians(rotation), math.radians(min(tilt, 89.9))
    away = np.array([-math.cos(phi), math.sin(phi)])  # (columns, rows): from the light (rows grow downwards: -y)
    across = np.array([-away[1], away[0]])
    centre = np.array([(cols - 1) / 2.0, (rows - 1) / 2.0])
    half = int(math.ceil(0.5 * math.hypot(rows, cols))) + 1
    u = np.arange(-half, half + 1, dtype=float)
    uu, vv = np.meshgrid(u, u)  # [v, u]
    floor = float(work.min()) - 1e6 * (float(np.ptp(work)) + 1.0)  # (outside the image: nothing casts a shadow)
    turned = ndimage.map_coordinates(work, [centre[1] + uu * away[1] + vv * across[1],
                                            centre[0] + uu * away[0] + vv * across[0]],
                                     order=1, mode="constant", cval=floor)
    ray = turned + uu * step * (math.cos(theta) / math.sin(theta))
    before = np.maximum.accumulate(ray, axis=1)
    highest = np.full_like(ray, -np.inf)
    highest[:, 1:] = before[:, :-1]
    if softness <= 0:
        tolerance = 1e-6 * (float(np.ptp(work)) + step)
        lit = (ray >= highest - tolerance).astype(np.float32)
    else:
        index = np.arange(ray.shape[1], dtype=float)
        where = np.maximum.accumulate(np.where(ray >= before, index, 0.0), axis=1)  # (the running maximum's place)
        caster = np.zeros_like(ray)
        caster[:, 1:] = where[:, :-1]
        distance = np.maximum(index - caster, 1.0) * step
        with np.errstate(invalid="ignore", over="ignore"):
            # tan e′ − tan e = (highest − ray) / distance; × cos² e = sin² θ: the difference of the angles
            above = (highest - ray) / distance * math.sin(theta) ** 2
            lit = np.clip(0.5 - above / math.radians(softness), 0.0, 1.0)
        lit = np.where(np.isfinite(lit), lit, 1.0).astype(np.float32)
    r, c = np.indices(work.shape, dtype=float)
    du, dv = c - centre[0], r - centre[1]
    back_u = du * away[0] + dv * away[1] + half
    back_v = du * across[0] + dv * across[1] + half
    return ndimage.map_coordinates(lit, [back_v, back_u], order=1, mode="nearest")


def cast_shadows(heights: np.ndarray, dx: float, dy: float, rotation: float, tilt: float, softness: float = 0.0,
                 side: int = SHADOW_SIDE) -> np.ndarray:
    """How much of the light (0 … 1) reaches each point of the height field: a light from ``rotation`` degrees around
    the image (from +x towards +y) and ``tilt`` degrees from the vertical (0: straight above — no shadows), its rays
    stopped by the surface itself.  ``softness``: the light's size in degrees (soft shadow edges, as the sun's).  Same
    shape as ``heights``."""
    heights = np.asarray(heights, dtype=float)
    if tilt < 0.5:
        return np.ones(heights.shape, np.float32)
    work, step = _isotropic(heights, dx, dy, side)
    seen = ndimage.gaussian_filter(_lit(work, step, rotation, tilt, softness), 0.6, mode="nearest")  # (grid steps)
    return np.clip(resample(seen, heights.shape, 1), 0.0, 1.0).astype(np.float32)
