# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Shapes on a map (Process ▸ Polygon Zoom, user's wish): a circle, an ellipse, a rectangle, a regular polygon or a
star, about a centre, turned by an angle — their outline, which points lie inside, the pixels of a map they take and
what becomes of the others.

* :class:`Shape`             - the kind and its numbers (axis units; the angle in degrees, counter-clockwise)
* :func:`outline`            - the points of its edge (a closed line)
* :func:`inside`             - which points (x, y) lie inside it
* :func:`pixel_mask`         - the pixels whose centres lie inside it, and their bounding box
* :func:`fill_outside`       - the values outside it: none (NaN), zero or the mean inside
* :func:`describe`           - "circle, radius 5 nm, about (10 nm, 12 nm)"
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np

from ..core.units import format_quantity

KINDS = {"circle": "Circle", "ellipse": "Ellipse", "rectangle": "Rectangle", "polygon": "Regular polygon",
         "star": "Star"}
FILLS = {"none": "No data (blank)", "mean": "Mean inside the shape", "zero": "Zero"}  # (the pixels outside)
MIN_SIDES, MAX_SIDES = 3, 24
CURVE_POINTS = 180  # points of the edge of a circle or an ellipse as drawn


@dataclasses.dataclass
class Shape:
    """A shape about (``cx``, ``cy``): ``radius`` (a circle; a polygon's and a star's corners, their circumradius),
    ``a`` and ``b`` (an ellipse's semi-axes, along its own X and Y), ``width`` and ``height`` (a rectangle), ``sides``
    (a regular polygon's sides, a star's tips), ``inner`` (a star's inner corners: a fraction of its radius), ``angle``
    (degrees, counter-clockwise; none for a circle).  Lengths in the axis units of the map (X and Y in one unit)."""

    kind: str = "circle"
    cx: float = 0.0
    cy: float = 0.0
    radius: float = 1.0
    a: float = 1.0
    b: float = 0.5
    width: float = 1.0
    height: float = 1.0
    sides: int = 6
    inner: float = 0.5
    angle: float = 0.0

    def scaled(self, factor: float) -> "Shape":
        """The shape ``factor`` times as large about its centre."""
        factor = max(float(factor), 1e-9)
        return dataclasses.replace(self, radius=self.radius * factor, a=self.a * factor, b=self.b * factor,
                                   width=self.width * factor, height=self.height * factor)

    def moved(self, cx: float, cy: float) -> "Shape":
        return dataclasses.replace(self, cx=float(cx), cy=float(cy))


def corners(shape: Shape) -> np.ndarray | None:
    """The corners of a rectangle, a regular polygon or a star (n × 2, counter-clockwise; None for a circle or an
    ellipse).  A polygon stands on a side (a square's sides along X and Y, a triangle's tip up), a star on a tip up."""
    turn = math.radians(shape.angle)
    if shape.kind == "rectangle":
        local = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]], dtype=float) * [shape.width / 2, shape.height / 2]
    elif shape.kind == "polygon":
        n = int(min(max(shape.sides, MIN_SIDES), MAX_SIDES))
        angles = -math.pi / 2 + math.pi / n + 2 * math.pi * np.arange(n) / n  # (a side at the bottom)
        local = shape.radius * np.column_stack([np.cos(angles), np.sin(angles)])
    elif shape.kind == "star":
        n = int(min(max(shape.sides, MIN_SIDES), MAX_SIDES))
        angles = math.pi / 2 + math.pi * np.arange(2 * n) / n  # (a tip up, then its inner corner…)
        radii = np.where(np.arange(2 * n) % 2 == 0, shape.radius, shape.radius * min(max(shape.inner, 0.05), 0.95))
        local = np.column_stack([radii * np.cos(angles), radii * np.sin(angles)])
    else:
        return None
    rotation = np.array([[math.cos(turn), -math.sin(turn)], [math.sin(turn), math.cos(turn)]])
    return local @ rotation.T + [shape.cx, shape.cy]


def outline(shape: Shape) -> np.ndarray:
    """The edge of ``shape`` as a closed line (n × 2, the first point again at the end)."""
    points = corners(shape)
    if points is None:
        t = np.linspace(0.0, 2 * math.pi, CURVE_POINTS, endpoint=False)
        a, b = (shape.radius, shape.radius) if shape.kind == "circle" else (shape.a, shape.b)
        turn = math.radians(0.0 if shape.kind == "circle" else shape.angle)
        u, v = a * np.cos(t), b * np.sin(t)
        points = np.column_stack([shape.cx + u * math.cos(turn) - v * math.sin(turn),
                                  shape.cy + u * math.sin(turn) + v * math.cos(turn)])
    return np.vstack([points, points[:1]])


def _in_polygon(x: np.ndarray, y: np.ndarray, vertices: np.ndarray) -> np.ndarray:
    """Which points lie inside the polygon ``vertices`` (even-odd rule: a star's points too)."""
    result = np.zeros(np.shape(x), dtype=bool)
    vx, vy = vertices[:, 0], vertices[:, 1]
    j = len(vertices) - 1
    for i in range(len(vertices)):
        crosses = (vy[i] > y) != (vy[j] > y)
        with np.errstate(divide="ignore", invalid="ignore"):
            at = (vx[j] - vx[i]) * (y - vy[i]) / (vy[j] - vy[i]) + vx[i]
        result ^= crosses & (x < at)
        j = i
    return result


def inside(shape: Shape, x, y) -> np.ndarray:
    """Which points (``x``, ``y``: arrays of one shape, axis units) lie inside ``shape``."""
    x, y = np.broadcast_arrays(np.asarray(x, dtype=float), np.asarray(y, dtype=float))
    if shape.kind in ("circle", "ellipse"):
        a, b = (shape.radius, shape.radius) if shape.kind == "circle" else (shape.a, shape.b)
        if a <= 0 or b <= 0:
            return np.zeros(x.shape, dtype=bool)
        turn = math.radians(0.0 if shape.kind == "circle" else shape.angle)
        dx, dy = x - shape.cx, y - shape.cy
        u = dx * math.cos(turn) + dy * math.sin(turn)
        v = -dx * math.sin(turn) + dy * math.cos(turn)
        return (u / a) ** 2 + (v / b) ** 2 <= 1.0
    return _in_polygon(x, y, corners(shape))


def bounds(shape: Shape) -> tuple[float, float, float, float]:
    """The smallest rectangle (x0, y0, x1, y1) around ``shape``."""
    points = outline(shape)
    return (float(points[:, 0].min()), float(points[:, 1].min()), float(points[:, 0].max()),
            float(points[:, 1].max()))


def pixel_mask(shape: Shape, xs: np.ndarray, ys: np.ndarray) -> tuple[list[int] | None, np.ndarray | None]:
    """The pixels of a map whose centres lie inside ``shape``: ``xs`` the X of the centres of its columns, ``ys`` the
    Y of the centres of its rows (in the order of the map's rows) — their bounding box [row0, row1, col0, col1] (ends
    excluded) and which of its pixels are inside (rows × columns); (None, None) if none is."""
    xs, ys = np.asarray(xs, dtype=float), np.asarray(ys, dtype=float)
    mask = inside(shape, xs[None, :], ys[:, None])
    rows, cols = np.flatnonzero(mask.any(axis=1)), np.flatnonzero(mask.any(axis=0))
    if not rows.size:
        return None, None
    row0, row1, col0, col1 = int(rows[0]), int(rows[-1]) + 1, int(cols[0]), int(cols[-1]) + 1
    return [row0, row1, col0, col1], mask[row0:row1, col0:col1]


def fill_outside(data: np.ndarray, mask: np.ndarray, how: str = "none") -> np.ndarray:
    """``data`` (rows × columns, or rows × columns × … : the mask over its first two axes) with the values outside
    ``mask`` replaced: "none" — NaN (no data: blank, left out of the processing) —, "zero", or "mean" (the mean of
    the finite values inside)."""
    data = np.array(data, dtype=float)
    outside = ~np.asarray(mask, dtype=bool)
    if how == "zero":
        value = 0.0
    elif how == "mean":
        values = data[np.asarray(mask, dtype=bool)]
        finite = values[np.isfinite(values)]
        value = float(finite.mean()) if finite.size else np.nan
    else:
        value = np.nan
    data[outside] = value
    return data


def describe(shape: Shape, unit: str = "", digits: int = 4) -> str:
    """The shape in words, e.g. "circle, radius 5 nm, about (10 nm, 12 nm)"."""
    def q(value: float) -> str:
        return format_quantity(value, unit, digits)

    kind = shape.kind
    if kind == "circle":
        size = f"radius {q(shape.radius)}"
    elif kind == "ellipse":
        size = f"semi-axes {q(shape.a)} × {q(shape.b)}"
    elif kind == "rectangle":
        size = f"{q(shape.width)} × {q(shape.height)}"
    elif kind == "polygon":
        size = f"{int(shape.sides)} sides, radius {q(shape.radius)}"
    else:
        size = f"{int(shape.sides)} tips, radius {q(shape.radius)}, inner {shape.inner:.0%}"
    turned = f", turned by {shape.angle:g}°" if kind != "circle" and shape.angle else ""
    name = KINDS.get(kind, kind).lower()
    return f"{name}, {size}{turned}, about ({q(shape.cx)}, {q(shape.cy)})"
