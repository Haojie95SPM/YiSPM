# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Curvature of an image (Image tool bar ▸ Curvature), no GUI code.

The values z(x, y) of the image — every pixel, or those inside / outside its mask — are fitted by least squares with
the quadric surface

    z = a0 + a1·x + a2·y + a3·x² + a4·x·y + a5·y²        (x, y from the centre of the frame)

whose second derivatives make the constant matrix H = [[2·a3, a4], [a4, 2·a5]].  Its two eigenvalues κ1 ≤ κ2 are the
principal curvatures, along its two perpendicular eigenvectors (angles φ1, φ2 to the x axis, in (−90°, 90°]).  They
are taken at the *centre* (x0, y0), where the surface is level (its gradient a1 + 2·a3·x + a4·y, a2 + a4·x + 2·a5·y is
zero): there they are exactly the curvatures of the fitted surface, and R = 1/κ its radii of curvature.  κ > 0: the
surface bends up along that direction (a hollow, a cup); κ < 0: it bends down (a dome, a cap).  Along a direction in
which the surface does not bend (κ = 0: a cylinder, a plane), no point is level: the centre is then the point closest
to the frame's centre.

:func:`principal_profile` gives the image's values along the straight line through the centre in a principal
direction, cut at the frame (bilinear interpolation between the pixel centres).
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np

CURVATURE_PIXELS = {"all": "Every pixel", "inside": "Inside the mask only", "outside": "Outside the mask only"}

FLAT = 1e-9  # an eigenvalue this small (relative to the spread of the values over half the frame): no bending


def pixel_centres(shape: tuple[int, int], frame: tuple[float, float, float, float]) -> tuple[np.ndarray, np.ndarray]:
    """(x of each column, y of each row) of an image of ``shape`` (rows, columns) drawn in ``frame`` = (left, bottom,
    width, height): the centres of its pixels, row 0 at the top."""
    rows, cols = shape
    left, bottom, width, height = (float(v) for v in frame)
    x = left + (np.arange(cols) + 0.5) * (width / cols)
    y = bottom + height - (np.arange(rows) + 0.5) * (height / rows)
    return x, y


@dataclasses.dataclass
class CurvatureFit:
    """The quadric fitted to an image (:func:`fit_curvature`), in the image's units: lengths of the frame, values of
    the image (the curvatures: value unit / length unit², 1 / length when the values are lengths too)."""

    coefficients: tuple[float, ...]  # a0 … a5, with x and y from the frame's centre
    frame_centre: tuple[float, float]
    centre: tuple[float, float]  # (x0, y0): where the surface is level
    z0: float  # the surface's value there
    curvatures: tuple[float, float]  # κ1 ≤ κ2
    angles: tuple[float, float]  # φ1, φ2 (radians, in (−π/2, π/2])
    flat: tuple[bool, bool]  # no bending along that direction
    pixels: int  # how many were fitted
    residual_rms: float  # √⟨(z − surface)²⟩ over them

    @property
    def radii(self) -> tuple[float, float]:
        """R = 1/κ (infinite along a direction without bending)."""
        return tuple(math.inf if flat or kappa == 0 else 1.0 / kappa
                     for kappa, flat in zip(self.curvatures, self.flat))

    def surface(self, x, y) -> np.ndarray:
        """The fitted surface at the points (x, y) of the image's frame."""
        a0, a1, a2, a3, a4, a5 = self.coefficients
        u = np.asarray(x, dtype=float) - self.frame_centre[0]
        v = np.asarray(y, dtype=float) - self.frame_centre[1]
        return a0 + a1 * u + a2 * v + a3 * u * u + a4 * u * v + a5 * v * v

    def direction(self, which: int) -> tuple[float, float]:
        """The unit vector of principal direction ``which`` (0: κ1, 1: κ2)."""
        return math.cos(self.angles[which]), math.sin(self.angles[which])


def _half_turn(angle: float) -> float:
    """``angle`` (a direction, so modulo π) in (−π/2, π/2]."""
    angle = math.remainder(angle, math.pi)  # in [−π/2, π/2]
    return math.pi / 2 if angle <= -math.pi / 2 + 1e-15 else angle


def fit_curvature(z: np.ndarray, frame: tuple[float, float, float, float], mask: np.ndarray | None = None,
                  pixels: str = "all") -> CurvatureFit:
    """The curvature of the image ``z`` (row 0 at the top) drawn in ``frame`` = (left, bottom, width, height): the
    quadric fitted to its pixels with a value — all of them, or (``pixels`` "inside" / "outside") those inside or
    outside ``mask`` —, its principal curvatures, their directions and the centre.  ValueError when fewer than six
    pixels are fitted or they do not spread over both directions."""
    z = np.asarray(z, dtype=float)
    if z.ndim != 2 or min(z.shape) < 1:
        raise ValueError("Curvature needs an image")
    keep = np.isfinite(z)
    if pixels in ("inside", "outside"):
        if mask is None:
            raise ValueError("The image has no mask: fit every pixel")
        mask = np.asarray(mask, dtype=bool)
        if mask.shape != z.shape:
            raise ValueError("The mask does not match the image")
        keep &= mask if pixels == "inside" else ~mask
    count = int(keep.sum())
    if count < 6:
        raise ValueError("Curvature needs at least 6 pixels with a value to fit the surface")
    xs, ys = pixel_centres(z.shape, frame)
    left, bottom, width, height = (float(v) for v in frame)
    centre = (left + width / 2, bottom + height / 2)
    # Fitted in numbers of order 1 (lengths of 1e-9 m, heights of 1e-11 m), then scaled back
    scale = max(abs(width), abs(height)) / 2 or 1.0
    rows, cols = np.nonzero(keep)
    u = (xs[cols] - centre[0]) / scale
    v = (ys[rows] - centre[1]) / scale
    values = z[keep]
    middle = float(np.mean(values))
    spread = float(np.std(values)) or 1.0
    design = np.column_stack([np.ones_like(u), u, v, u * u, u * v, v * v])
    c, _residues, rank, _singular = np.linalg.lstsq(design, (values - middle) / spread, rcond=None)
    if rank < 6:
        raise ValueError("The pixels fitted do not spread over both directions of the image: no curvature")
    residual = (values - middle) / spread - design @ c
    hessian = np.array([[2 * c[3], c[4]], [c[4], 2 * c[5]]])
    eigenvalues, vectors = np.linalg.eigh(hessian)  # (ascending: κ1 ≤ κ2)
    flat = tuple(bool(abs(value) <= FLAT) for value in eigenvalues)
    # The level point: gradient (c1, c2) + H·p = 0, solved along each eigenvector (none along a flat one: 0 there)
    along = vectors.T @ np.array([c[1], c[2]])
    steps = np.array([0.0 if flat[k] else -along[k] / eigenvalues[k] for k in range(2)])
    p = vectors @ steps
    z0 = float(c[0] + c[1] * p[0] + c[2] * p[1] + c[3] * p[0] ** 2 + c[4] * p[0] * p[1] + c[5] * p[1] ** 2)
    coefficients = (middle + spread * c[0], spread * c[1] / scale, spread * c[2] / scale,
                    spread * c[3] / scale ** 2, spread * c[4] / scale ** 2, spread * c[5] / scale ** 2)
    angles = tuple(_half_turn(math.atan2(vectors[1, k], vectors[0, k])) for k in range(2))
    return CurvatureFit(coefficients=coefficients, frame_centre=centre,
                        centre=(centre[0] + p[0] * scale, centre[1] + p[1] * scale), z0=middle + spread * z0,
                        curvatures=tuple(float(value) * spread / scale ** 2 for value in eigenvalues), angles=angles,
                        flat=flat, pixels=count, residual_rms=float(np.sqrt(np.mean(residual ** 2))) * spread)


def line_in_frame(point: tuple[float, float], direction: tuple[float, float],
                  box: tuple[float, float, float, float]) -> tuple[float, float] | None:
    """(t_start, t_end) of the straight line ``point`` + t·``direction`` inside ``box`` = (x_min, x_max, y_min, y_max),
    None when it misses the box."""
    low, high = -math.inf, math.inf
    for start, step, lo, hi in ((point[0], direction[0], box[0], box[1]), (point[1], direction[1], box[2], box[3])):
        if abs(step) < 1e-15:
            if not lo <= start <= hi:
                return None
            continue
        t1, t2 = sorted(((lo - start) / step, (hi - start) / step))
        low, high = max(low, t1), min(high, t2)
    return (low, high) if high > low else None


def principal_profile(z: np.ndarray, frame: tuple[float, float, float, float], fit: CurvatureFit,
                      which: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """The profile of ``z`` along principal direction ``which`` (0: κ1, 1: κ2) through the centre of ``fit``, between
    the outermost pixel centres: (distance from the centre, the image's values, the fitted surface's values, the
    line's points as an (n, 2) array of x, y).  Points about one pixel apart; empty arrays when the line misses the
    image."""
    from scipy import ndimage

    z = np.asarray(z, dtype=float)
    rows, cols = z.shape
    xs, ys = pixel_centres(z.shape, frame)
    box = (min(xs[0], xs[-1]), max(xs[0], xs[-1]), min(ys[0], ys[-1]), max(ys[0], ys[-1]))
    direction = fit.direction(which)
    ends = line_in_frame(fit.centre, direction, box)
    empty = np.zeros(0)
    if ends is None:
        return empty, empty, empty, np.zeros((0, 2))
    dx = abs(xs[1] - xs[0]) if cols > 1 else math.inf
    dy = abs(ys[1] - ys[0]) if rows > 1 else math.inf
    pixel = min(dx, dy) if math.isfinite(min(dx, dy)) else 1.0
    count = max(2, int(math.ceil((ends[1] - ends[0]) / pixel)) + 1)
    t = np.linspace(ends[0], ends[1], count)
    x = fit.centre[0] + t * direction[0]
    y = fit.centre[1] + t * direction[1]
    column = (x - xs[0]) / (xs[1] - xs[0]) if cols > 1 else np.zeros_like(x)
    row = (y - ys[0]) / (ys[1] - ys[0]) if rows > 1 else np.zeros_like(y)
    finite = np.isfinite(z)
    filled = np.where(finite, z, 0.0)
    values = ndimage.map_coordinates(filled, [row, column], order=1, mode="nearest")
    weight = ndimage.map_coordinates(finite.astype(float), [row, column], order=1, mode="nearest")
    values = np.where(weight > 0.999, values, np.nan)  # (next to a pixel without a value: none)
    return t, values, fit.surface(x, y), np.column_stack([x, y])
