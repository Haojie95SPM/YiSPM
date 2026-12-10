# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Defects of SPM images: scars along the scan lines, spots, areas to fill in (``[row, column]``, NaN = no data).

* :func:`mark_scars` / :func:`remove_scars` — stretches of one to a few scan lines that stand out from the lines
  above and below them (a tip change for a moment, a burst of noise), replaced by the values interpolated
  across them from the lines around.
* :func:`fill_laplace` — the pixels of a mask replaced by the smoothest surface that joins the pixels around them
  (Laplace's equation, ∇²z = 0, with the surrounding values as its edge); used by :func:`remove_spots` (areas
  drawn on the image) and by the masks (Mask ▸ Interpolate masked data).

Plain numpy / scipy functions, no Qt; they return new arrays.
"""

from __future__ import annotations

import math

import numpy as np

REMOVE_SCARS = "remove_scars"  # history step {"step": ..., "threshold": 3.0, "min_length": 16, "max_width": 4,
#                                "kind": "both"}
SCAR_KINDS: dict[str, str] = {"both": "bright and dark", "bright": "bright", "dark": "dark"}
REMOVE_SPOTS = "remove_spots"  # {"step": ..., "regions": [[row0, row1, col0, col1, "ellipse" | "rectangle"], ...]}
SPOT_SHAPES = ("ellipse", "rectangle")


def line_step_noise(z: np.ndarray) -> float:
    """The typical difference between neighbouring scan lines (1.4826 × the median absolute deviation of the
    differences down the columns): the unit of the scar threshold."""
    z = np.asarray(z, dtype=float)
    if z.shape[0] < 2:
        return 0.0
    differences = (z[1:] - z[:-1]).ravel()
    differences = differences[np.isfinite(differences)]
    if differences.size == 0:
        return 0.0
    return float(1.4826 * np.median(np.abs(differences - np.median(differences))))


def mark_scars(z: np.ndarray, threshold: float = 3.0, min_length: int = 16, max_width: int = 4,
               kind: str = "both") -> np.ndarray:
    """The pixels of scars: along a scan line, at least ``min_length`` pixels in a row of a band of 1 to
    ``max_width`` lines that are all higher ("bright") or all lower ("dark") than both the line above and the line
    below the band by more than ``threshold`` × :func:`line_step_noise`.  The first and last lines are never
    marked (they have one neighbour only)."""
    if kind not in SCAR_KINDS:
        raise ValueError(f"Unknown kind of scars {kind!r}")
    z = np.asarray(z, dtype=float)
    rows, cols = z.shape
    mask = np.zeros(z.shape, dtype=bool)
    noise = line_step_noise(z)
    if rows < 3 or noise <= 0 or not math.isfinite(noise):
        return mask
    limit = float(threshold) * noise
    filled = np.where(np.isfinite(z), z, np.nan)
    with np.errstate(invalid="ignore"):
        for width in range(1, max(1, int(max_width)) + 1):
            if rows < width + 2:
                break
            band = np.stack([filled[k + 1:rows - width + k] for k in range(width)])  # lines r … r+width−1, r ≥ 1
            above, below = filled[:rows - width - 1], filled[width + 1:]
            found = np.zeros(above.shape, dtype=bool)
            if kind in ("both", "bright"):
                found |= band.min(axis=0) - np.fmax(above, below) > limit
            if kind in ("both", "dark"):
                found |= np.fmin(above, below) - band.max(axis=0) > limit
            for k in range(width):
                mask[k + 1:rows - width + k] |= found
    return _long_runs(mask, max(1, int(min_length)))


def _long_runs(mask: np.ndarray, length: int) -> np.ndarray:
    """``mask`` with only its runs along the rows of at least ``length`` pixels."""
    if length <= 1 or not mask.any():
        return mask
    padded = np.pad(mask.astype(np.int8), ((0, 0), (1, 1)))
    edges = np.diff(padded, axis=1)
    rows, starts = np.nonzero(edges == 1)
    ends = np.nonzero(edges == -1)[1]  # (each run ends in its own row after it starts: in the same order)
    long = ends - starts >= length
    marks = np.zeros(edges.shape, dtype=np.int32)  # +1 where a long run starts, −1 just after it ends
    marks[rows[long], starts[long]] = 1
    marks[rows[long], ends[long]] = -1
    return np.cumsum(marks, axis=1)[:, :mask.shape[1]] > 0


def interpolate_columns(z: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """``z`` with the pixels of ``mask`` replaced, column by column, by the values interpolated (linearly) between
    the nearest pixels above and below them that are not in the mask (the nearest one at an edge)."""
    z = np.array(z, dtype=float)
    mask = np.asarray(mask, dtype=bool)
    rows = np.arange(z.shape[0])
    for col in np.flatnonzero(mask.any(axis=0)):
        keep = ~mask[:, col] & np.isfinite(z[:, col])
        if not keep.any():
            z[mask[:, col], col] = np.nan
            continue
        z[mask[:, col], col] = np.interp(rows[mask[:, col]], rows[keep], z[keep, col])
    return z


def remove_scars(z: np.ndarray, threshold: float = 3.0, min_length: int = 16, max_width: int = 4,
                 kind: str = "both") -> np.ndarray:
    """``z`` with its scars (:func:`mark_scars`) replaced by the values interpolated across them."""
    return interpolate_columns(z, mark_scars(z, threshold, min_length, max_width, kind))


def scars_text(step: dict) -> str:
    return (f"scars removed ({SCAR_KINDS.get(step.get('kind', 'both'), 'bright and dark')}, "
            f"{float(step.get('threshold', 3.0)):g} × line noise, ≥ {int(step.get('min_length', 16))} px long, "
            f"≤ {int(step.get('max_width', 4))} lines wide)")


def fill_laplace(z: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """``z`` with the pixels of ``mask`` (and the pixels without data inside it) replaced by the solution of
    Laplace's equation that joins the values around them: the smoothest surface through the edge of each masked
    area.  A masked area with no value around it (e.g. a mask covering the whole image) stays without data."""
    from scipy import ndimage, sparse  # here: keeps start-up quick
    from scipy.sparse.linalg import spsolve

    z = np.array(z, dtype=float)
    mask = np.asarray(mask, dtype=bool) & np.ones(z.shape, dtype=bool)
    if not mask.any():
        return z
    known = np.isfinite(z) & ~mask
    unknown = mask.copy()
    # areas without any known value next to them: nothing to join, left without data
    areas, count = ndimage.label(unknown)
    touching = ndimage.binary_dilation(known) & unknown
    good = np.zeros(count + 1, dtype=bool)
    good[np.unique(areas[touching])] = True
    good[0] = False
    lonely = unknown & ~good[areas]
    z[lonely] = np.nan
    unknown &= ~lonely
    n = int(unknown.sum())
    if n == 0:
        return z
    index = -np.ones(z.shape, dtype=np.int64)
    index[unknown] = np.arange(n)
    rows, cols = np.nonzero(unknown)
    diagonal = np.zeros(n)
    rhs = np.zeros(n)
    entries_i, entries_j = [], []
    for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        r, c = rows + dr, cols + dc
        inside = (r >= 0) & (r < z.shape[0]) & (c >= 0) & (c < z.shape[1])
        r, c, p = r[inside], c[inside], np.flatnonzero(inside)
        neighbour_unknown = unknown[r, c]
        neighbour_known = known[r, c]
        counted = neighbour_unknown | neighbour_known  # (a neighbour without data is no neighbour)
        diagonal[p[counted]] += 1.0
        rhs[p[neighbour_known]] += z[r[neighbour_known], c[neighbour_known]]
        entries_i.append(p[neighbour_unknown])
        entries_j.append(index[r[neighbour_unknown], c[neighbour_unknown]])
    i = np.concatenate([np.arange(n), *entries_i])
    j = np.concatenate([np.arange(n), *entries_j])
    values = np.concatenate([diagonal, -np.ones(sum(len(e) for e in entries_i))])
    matrix = sparse.csr_matrix((values, (i, j)), shape=(n, n))
    z[unknown] = spsolve(matrix, rhs)
    return z


def spots_mask(shape: tuple[int, int], regions: list) -> np.ndarray:
    """True inside the ``regions`` [row0, row1, col0, col1, shape] (ends excluded): the ellipse inscribed in the
    rectangle ("ellipse", the default) or the whole rectangle ("rectangle")."""
    mask = np.zeros(shape, dtype=bool)
    rows, cols = np.indices(shape)
    for region in regions:
        row0, row1, col0, col1 = (int(v) for v in region[:4])
        form = str(region[4]) if len(region) > 4 else "ellipse"
        row0, row1 = max(0, row0), min(shape[0], row1)
        col0, col1 = max(0, col0), min(shape[1], col1)
        if row1 <= row0 or col1 <= col0:
            continue
        if form == "rectangle":
            mask[row0:row1, col0:col1] = True
            continue
        cy, cx = (region[0] + region[1]) / 2, (region[2] + region[3]) / 2
        ry, rx = max((region[1] - region[0]) / 2, 0.5), max((region[3] - region[2]) / 2, 0.5)
        part = (slice(row0, row1), slice(col0, col1))
        inside = ((rows[part] + 0.5 - cy) / ry) ** 2 + ((cols[part] + 0.5 - cx) / rx) ** 2 <= 1.0
        mask[part] |= inside
    return mask


def remove_spots(z: np.ndarray, regions: list) -> np.ndarray:
    """The areas ``regions`` (see :func:`spots_mask`) filled in from their surroundings (:func:`fill_laplace`).
    Raises ValueError if they hold no pixel."""
    mask = spots_mask(np.shape(z), regions)
    if not mask.any():
        raise ValueError("The areas drawn hold no pixel")
    return fill_laplace(z, mask)


def spots_text(step: dict) -> str:
    count = len(step.get("regions", []))
    return f"spots removed ({count} area{'s' if count != 1 else ''})"
