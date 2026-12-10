# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Iso-contours (user's wish), no GUI code: where data equal a level.

* **Contour lines of a map** (:func:`contour_segments`, :func:`contour_lines`): marching squares — in each cell of four
  neighbouring pixels the level crosses the edges between a pixel above it and one below, at the place given by linear
  interpolation; a cell whose two diagonals are on opposite sides (a saddle) is decided by the mean of its four
  corners.  Cells with a missing value are left out.  The segments, joined end to end, make the lines.
* **Levels** (:func:`contour_levels`): evenly spaced between the lowest and highest values, every step from a level,
  or the values given.
* **Level crossings of a curve** (:func:`level_crossings`, the iso-points): where it crosses the level, rising or
  falling, with its slope there.
* **Iso-surfaces of a stack** (:func:`isosurface`): marching tetrahedra — each cell of eight neighbouring voxels split
  into six tetrahedra, each crossed by a triangle or two quadrilateral halves where the level separates its corners —,
  with the normal of each triangle (for shading).

Coordinates: maps ``[row, column]`` (row 0 on top), stacks ``[row, column, layer]``; the results in the same index
units (fractions of a pixel).
"""

from __future__ import annotations

import math

import numpy as np

LEVEL_MODES = {"count": "Evenly spaced levels", "step": "Every step from a level", "list": "The levels given"}


def contour_levels(values: np.ndarray, mode: str = "count", count: int = 5, start: float = 0.0, step: float = 0.0,
                   given: list[float] | None = None) -> list[float]:
    """The levels of the contour lines of ``values``: ``count`` evenly spaced strictly between the lowest and the
    highest value (mode "count"), every ``step`` from ``start`` within them ("step"), or ``given`` ("list")."""
    finite = np.asarray(values, dtype=float)
    finite = finite[np.isfinite(finite)]
    if not finite.size:
        return []
    low, high = float(finite.min()), float(finite.max())
    if mode == "list":
        return sorted(float(v) for v in (given or []) if math.isfinite(float(v)))
    if mode == "step":
        if not step > 0:
            return []
        first = start + math.ceil((low - start) / step) * step
        levels = []
        level = first
        while level <= high and len(levels) < 1000:
            levels.append(level)
            level += step
        return levels
    count = max(1, int(count))
    return [low + (high - low) * (k + 1) / (count + 1) for k in range(count)]


# the edges of a cell: 0 top (a–b), 1 right (b–c), 2 bottom (d–c), 3 left (a–d); corners a top left, b top right,
# c bottom right, d bottom left; the case: a·8 + b·4 + c·2 + d (1: above the level)
_EDGES = {1: [(3, 2)], 2: [(2, 1)], 3: [(3, 1)], 4: [(0, 1)], 6: [(0, 2)], 7: [(0, 3)], 8: [(3, 0)], 9: [(0, 2)],
          11: [(0, 1)], 12: [(3, 1)], 13: [(2, 1)], 14: [(3, 2)]}
_SADDLES = {5: ([(3, 0), (2, 1)], [(0, 1), (3, 2)]),   # b and d above: centre above → a and c cut off, else b and d
            10: ([(0, 1), (3, 2)], [(3, 0), (2, 1)])}  # a and c above: centre above → b and d cut off, else a and c


def contour_segments(values: np.ndarray, level: float) -> np.ndarray:
    """The segments of the contour line(s) of ``values`` at ``level``: an array (segments × 4) of (row, column) of
    their two ends, in pixel units."""
    z = np.asarray(values, dtype=float)
    if z.ndim != 2 or min(z.shape) < 2:
        return np.zeros((0, 4))
    z = _nudged(z, level)
    a, b, c, d = z[:-1, :-1], z[:-1, 1:], z[1:, 1:], z[1:, :-1]
    valid = np.isfinite(a) & np.isfinite(b) & np.isfinite(c) & np.isfinite(d)
    case = ((a > level).astype(int) * 8 + (b > level) * 4 + (c > level) * 2 + (d > level)) * valid
    rows, cols = np.indices(case.shape, dtype=float)

    def across(p, q):  # where the level is between p and q (0 … 1 from p)
        with np.errstate(invalid="ignore", divide="ignore"):
            t = (level - p) / (q - p)
        return np.clip(np.nan_to_num(t, nan=0.5), 0.0, 1.0)

    points = [(rows, cols + across(a, b)), (rows + across(b, c), cols + 1.0), (rows + 1.0, cols + across(d, c)),
              (rows + across(a, d), cols)]
    centre_above = (a + b + c + d) / 4.0 > level
    out = []

    def add(mask, pairs):
        if not mask.any():
            return
        for e1, e2 in pairs:
            r1, c1 = points[e1]
            r2, c2 = points[e2]
            out.append(np.stack([r1[mask], c1[mask], r2[mask], c2[mask]], axis=1))

    for code, pairs in _EDGES.items():
        add(case == code, pairs)
    for code, (above, below) in _SADDLES.items():
        add((case == code) & centre_above, above)
        add((case == code) & ~centre_above, below)
    return np.concatenate(out) if out else np.zeros((0, 4))


def _nudged(values: np.ndarray, level: float) -> np.ndarray:
    """Values exactly on the level moved a hair above it: a line then never runs through a pixel shared by several
    cells (it would branch there)."""
    exact = values == level
    if not exact.any():
        return values
    finite = np.abs(values[np.isfinite(values)])
    hair = 1e-9 * (float(finite.max()) if finite.size and finite.max() > 0 else 1.0)
    return np.where(exact, level + hair, values)


def contour_lines(values: np.ndarray, level: float) -> list[np.ndarray]:
    """The contour lines of ``values`` at ``level``: the segments joined end to end, each line an array (points × 2)
    of (row, column) — closed lines end on their first point."""
    segments = contour_segments(values, level)
    if not len(segments):
        return []
    keys = np.round(segments * 1e6).astype(np.int64)
    ends: dict[tuple[int, int], list[int]] = {}
    for index, (r1, c1, r2, c2) in enumerate(keys):
        ends.setdefault((r1, c1), []).append(index)
        ends.setdefault((r2, c2), []).append(index)
    used = np.zeros(len(segments), dtype=bool)
    lines = []

    def walk(start_index: int, point: tuple[int, int]) -> list[int]:
        chain = []
        current = point
        while True:
            nxt = next((k for k in ends.get(current, []) if not used[k]), None)
            if nxt is None:
                return chain
            used[nxt] = True
            r1, c1, r2, c2 = keys[nxt]
            current = (r2, c2) if (r1, c1) == current else (r1, c1)
            chain.append((nxt, current))

    for index in range(len(segments)):
        if used[index]:
            continue
        used[index] = True
        r1, c1, r2, c2 = keys[index]
        forward = walk(index, (r2, c2))
        backward = walk(index, (r1, c1))
        points = [key for _k, key in reversed(backward)] + [(r1, c1), (r2, c2)] + [key for _k, key in forward]
        lines.append(np.array(points, dtype=float) / 1e6)
    return lines


def segment_length(segments: np.ndarray, step: tuple[float, float] = (1.0, 1.0)) -> float:
    """The total length of segments (row, column ends), physical lengths from ``step`` (along Y, along X)."""
    if not len(segments):
        return 0.0
    dy = (segments[:, 2] - segments[:, 0]) * step[0]
    dx = (segments[:, 3] - segments[:, 1]) * step[1]
    return float(np.sum(np.hypot(dx, dy)))


def level_crossings(x: np.ndarray, y: np.ndarray, level: float) -> list[tuple[float, int, float]]:
    """Where a curve crosses ``level`` (the iso-points): (x, +1 rising / −1 falling, the slope dy/dx there), linear
    between the points (a point exactly on the level: a crossing when the curve goes on to the other side)."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    crossings = []
    above = y - level
    for k in range(len(y) - 1):
        p, q = above[k], above[k + 1]
        if p == 0 and k > 0 and np.sign(above[k - 1]) != np.sign(q) and above[k - 1] != 0 and q != 0:
            slope = (y[k + 1] - y[k - 1]) / (x[k + 1] - x[k - 1]) if x[k + 1] != x[k - 1] else math.nan
            crossings.append((float(x[k]), 1 if q > 0 else -1, float(slope)))
            continue
        if p * q < 0:
            t = p / (p - q)
            slope = (y[k + 1] - y[k]) / (x[k + 1] - x[k]) if x[k + 1] != x[k] else math.nan
            crossings.append((float(x[k] + t * (x[k + 1] - x[k])), 1 if q > p else -1, float(slope)))
    return crossings


# ---------------------------------------------------------------------------------------------------- iso-surfaces
# the six tetrahedra of a cube (corners 0 … 7: bit 0 column, bit 1 row, bit 2 layer), all about the diagonal 0–7
_TETRAHEDRA = ((0, 1, 3, 7), (0, 3, 2, 7), (0, 2, 6, 7), (0, 6, 4, 7), (0, 4, 5, 7), (0, 5, 1, 7))
_CORNERS = np.array([(r, c, l) for l in (0, 1) for r in (0, 1) for c in (0, 1)], dtype=float)[:, [0, 1, 2]]


def isosurface(cube: np.ndarray, level: float) -> tuple[np.ndarray, np.ndarray]:
    """The iso-surface of a stack (rows × columns × layers) at ``level`` by marching tetrahedra: (vertices (n × 3) of
    (row, column, layer), triangles (m × 3) of their indices).  Cells with a missing value are left out."""
    v = np.asarray(cube, dtype=float)
    if v.ndim != 3 or min(v.shape) < 2:
        return np.zeros((0, 3)), np.zeros((0, 3), dtype=int)
    v = _nudged(v, level)
    rows, cols, layers = v.shape
    # the eight corners of every cell: index k = column bit + 2·row bit + 4·layer bit
    corner_values = []
    for k in range(8):
        dc, dr, dl = k & 1, (k >> 1) & 1, (k >> 2) & 1
        corner_values.append(v[dr:rows - 1 + dr, dc:cols - 1 + dc, dl:layers - 1 + dl])
    corner_values = np.stack(corner_values, axis=-1)  # (cells…, 8)
    valid = np.all(np.isfinite(corner_values), axis=-1)
    above = corner_values > level
    crossed = valid & np.any(above, axis=-1) & ~np.all(above, axis=-1)
    origin = np.argwhere(crossed).astype(float)  # (cells, 3): row, column, layer of their first corner
    values = corner_values[crossed]  # (cells, 8)
    offsets = np.array([((k >> 1) & 1, k & 1, (k >> 2) & 1) for k in range(8)], dtype=float)
    triangles = []
    for tetra in _TETRAHEDRA:
        idx = list(tetra)
        tv = values[:, idx]  # (cells, 4)
        tp = origin[:, None, :] + offsets[idx][None, :, :]  # (cells, 4, 3)
        inside = tv > level
        count = inside.sum(axis=1)
        for n_inside in (1, 2, 3):
            mask = count == n_inside
            if not mask.any():
                continue
            values_m, points_m, inside_m = tv[mask], tp[mask], inside[mask]
            # (outwards: from the corners above the level to those below — every triangle turned that way)
            weights_in = inside_m[:, :, None].astype(float)
            outward = (np.sum(points_m * (1 - weights_in), axis=1) / np.maximum(4 - n_inside, 1)
                       - np.sum(points_m * weights_in, axis=1) / n_inside)
            if n_inside in (1, 3):  # one corner apart from the three others: a triangle
                lone = inside_m if n_inside == 1 else ~inside_m
                single = np.argmax(lone, axis=1)
                others = np.argsort(lone, axis=1, kind="stable")[:, :3]  # (the three not alone)
                tri = []
                for j in range(3):
                    tri.append(_edge_point(values_m, points_m, single, others[:, j], level))
                triangles.append(_turned(np.stack(tri, axis=1), outward))
            else:  # two and two: a quadrilateral, as two triangles
                order = np.argsort(~inside_m, axis=1, kind="stable")
                i0, i1, o0, o1 = order[:, 0], order[:, 1], order[:, 2], order[:, 3]
                p00 = _edge_point(values_m, points_m, i0, o0, level)
                p01 = _edge_point(values_m, points_m, i0, o1, level)
                p11 = _edge_point(values_m, points_m, i1, o1, level)
                p10 = _edge_point(values_m, points_m, i1, o0, level)
                triangles.append(_turned(np.stack([p00, p01, p11], axis=1), outward))
                triangles.append(_turned(np.stack([p00, p11, p10], axis=1), outward))
    if not triangles:
        return np.zeros((0, 3)), np.zeros((0, 3), dtype=int)
    corners = np.concatenate(triangles)  # (triangles, 3, 3)
    vertices = corners.reshape(-1, 3)
    faces = np.arange(len(vertices)).reshape(-1, 3)
    return vertices, faces


def _turned(triangles: np.ndarray, outward: np.ndarray) -> np.ndarray:
    """Triangles (n × 3 corners × 3) with their corners in the order whose normal points ``outward`` (n × 3)."""
    normal = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    flip = np.sum(normal * outward, axis=1) < 0
    turned = triangles.copy()
    turned[flip, 1], turned[flip, 2] = triangles[flip, 2], triangles[flip, 1]
    return turned


def _edge_point(values: np.ndarray, points: np.ndarray, i: np.ndarray, j: np.ndarray, level: float) -> np.ndarray:
    """The point where the level crosses the edge between corners i and j of each tetrahedron (linear)."""
    rows = np.arange(len(values))
    vi, vj = values[rows, i], values[rows, j]
    with np.errstate(invalid="ignore", divide="ignore"):
        t = np.clip(np.nan_to_num((level - vi) / (vj - vi), nan=0.5), 0.0, 1.0)
    return points[rows, i] + t[:, None] * (points[rows, j] - points[rows, i])


def face_normals(vertices: np.ndarray, faces: np.ndarray, scale: tuple[float, float, float] = (1.0, 1.0, 1.0)
                 ) -> np.ndarray:
    """The unit normal of each triangle (in the physical coordinates given by ``scale`` of row, column, layer)."""
    p = vertices[faces] * np.asarray(scale)[None, None, :]
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    length = np.linalg.norm(n, axis=1)
    return n / np.where(length > 0, length, 1.0)[:, None]
