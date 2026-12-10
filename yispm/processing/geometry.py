# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometry of images (no GUI code): redimension (new number of pixels), mirror, rotation, merge of images.

Images are 2D arrays, first row on top; pixels without data are NaN.  Rotations turn the picture
counter-clockwise for positive angles (as on the screen, Y upwards).
"""

from __future__ import annotations

import math

import numpy as np


# ------------------------------------------------------------------- sampling
def bilinear(z: np.ndarray, rows: np.ndarray, cols: np.ndarray) -> np.ndarray:
    """``z`` at fractional pixel positions (``rows``, ``cols``: arrays of one shape; pixel centres at whole
    numbers), interpolated bilinearly.  The half pixel between the outer centres and the edge takes the edge
    pixels' values; positions outside the image are NaN; a missing pixel of weight 0 does not count."""
    z = np.asarray(z, dtype=float)
    nrows, ncols = z.shape
    r, c = np.asarray(rows, dtype=float), np.asarray(cols, dtype=float)
    inside = (r >= -0.5) & (r <= nrows - 0.5) & (c >= -0.5) & (c <= ncols - 0.5)
    r = np.clip(np.nan_to_num(r), 0.0, nrows - 1.0)
    c = np.clip(np.nan_to_num(c), 0.0, ncols - 1.0)
    r0 = np.minimum(np.floor(r).astype(int), max(nrows - 2, 0))
    c0 = np.minimum(np.floor(c).astype(int), max(ncols - 2, 0))
    r1, c1 = np.minimum(r0 + 1, nrows - 1), np.minimum(c0 + 1, ncols - 1)
    tr, tc = r - r0, c - c0
    values = np.zeros(r.shape)
    for weight, rr, cc in (((1 - tr) * (1 - tc), r0, c0), ((1 - tr) * tc, r0, c1),
                           (tr * (1 - tc), r1, c0), (tr * tc, r1, c1)):
        values += np.where(weight > 0, weight * z[rr, cc], 0.0)
    return np.where(inside, values, np.nan)


# ----------------------------------------------------------------- redimension
def _resample_axis(z: np.ndarray, n: int, axis: int) -> np.ndarray:
    """``z`` with ``n`` pixels along ``axis`` over the same extent: interpolated linearly between the old pixel
    centres when there are more, each new pixel the average of the old ones it covers (in part) when fewer."""
    old = z.shape[axis]
    if n == old:
        return z.copy()
    moved = np.moveaxis(z, axis, 0)
    if n > old or old == 1:
        centres = np.clip((np.arange(n) + 0.5) * old / n - 0.5, 0.0, old - 1.0)
        i0 = np.minimum(np.floor(centres).astype(int), max(old - 2, 0))
        i1 = np.minimum(i0 + 1, old - 1)
        t = (centres - i0).reshape((-1,) + (1,) * (moved.ndim - 1))
        lower, upper = moved[i0], moved[i1]
        result = np.where(t > 0, (1 - t) * lower + t * upper, lower)
        return np.moveaxis(result, 0, axis)
    finite = np.isfinite(moved)
    values = np.where(finite, moved, 0.0)

    def integral(x: np.ndarray, column: np.ndarray) -> np.ndarray:
        """∫ from 0 to x (old-pixel units) of the piecewise constant ``column`` values."""
        total = np.concatenate([np.zeros((1,) + column.shape[1:]), np.cumsum(column, axis=0)])
        k = np.minimum(np.floor(x).astype(int), old - 1)
        frac = (x - k).reshape((-1,) + (1,) * (column.ndim - 1))
        return total[k] + frac * column[k]

    edges = np.arange(n + 1) * old / n
    sums = integral(edges[1:], values) - integral(edges[:-1], values)
    counts = integral(edges[1:], finite.astype(float)) - integral(edges[:-1], finite.astype(float))
    with np.errstate(invalid="ignore", divide="ignore"):
        result = np.where(counts > 1e-9, sums / np.where(counts > 1e-9, counts, 1.0), np.nan)
    return np.moveaxis(result, 0, axis)


def redimension(z: np.ndarray, rows: int, cols: int) -> np.ndarray:
    """Redimension: the image on ``rows`` × ``cols`` pixels over the same frame (see
    :func:`_resample_axis`: interpolated when enlarged, averaged when reduced; missing pixels left out)."""
    if rows < 1 or cols < 1:
        raise ValueError("The new image needs at least 1 × 1 pixels")
    z = np.asarray(z, dtype=float)
    return _resample_axis(_resample_axis(z, int(rows), 0), int(cols), 1)


def resampled_values(values: np.ndarray, n: int) -> np.ndarray:
    """The ``n`` pixel centres over the span of the pixel centres ``values`` (an axis of an image)."""
    values = np.asarray(values, dtype=float)
    if len(values) < 2:
        return np.full(n, values[0] if len(values) else 0.0)
    step = (values[-1] - values[0]) / (len(values) - 1)
    start, span = values[0] - step / 2, step * len(values)
    return start + (np.arange(n) + 0.5) * span / n


# ------------------------------------------------------------- mirror, rotation
MIRRORS = {"horizontal": "Horizontal mirror", "vertical": "Vertical mirror"}


def mirror(z: np.ndarray, kind: str = "horizontal") -> np.ndarray:
    """Horizontal mirror: left ↔ right; vertical mirror: top ↔ bottom."""
    z = np.asarray(z, dtype=float)
    if kind == "horizontal":
        return z[:, ::-1].copy()
    if kind == "vertical":
        return z[::-1].copy()
    raise ValueError(f"Unknown mirror {kind!r}")


def quarter_turns(degrees: float) -> int | None:
    """The number of quarter turns (0…3, counter-clockwise) of an angle that is a multiple of 90°, else None."""
    turns = degrees / 90.0
    return int(round(turns)) % 4 if abs(turns - round(turns)) < 1e-9 else None


def rotated_shape(shape: tuple[int, int], degrees: float, pixel: tuple[float, float] = (1.0, 1.0),
                  expand: bool = True) -> tuple[int, int]:
    """(rows, cols) of an image of ``shape`` rotated by ``degrees``: the same pixels (``pixel``: their size along
    Y and X), ``expand``: as many as needed for the whole turned picture, else the same number."""
    rows, cols = shape
    turns = quarter_turns(degrees)
    if turns is not None:
        return (cols, rows) if turns % 2 and expand else (rows, cols)
    if not expand:
        return rows, cols
    dy, dx = pixel
    width, height = cols * dx, rows * dy
    angle = math.radians(degrees)
    new_width = abs(width * math.cos(angle)) + abs(height * math.sin(angle))
    new_height = abs(width * math.sin(angle)) + abs(height * math.cos(angle))
    return max(1, int(round(new_height / dy))), max(1, int(round(new_width / dx)))


CORNER_FILLS = {"none": "Leave them empty (no data)", "nearest": "Nearest edge value", "mirror": "Mirrored image",
                "wrap": "Periodic (the image repeated)", "mean": "Mean value of the image"}


def _folded(c: np.ndarray, n: int, fill: str) -> np.ndarray:
    """Pixel positions ``c`` (centres at 0 … n − 1) outside the image brought into it: the nearest edge, mirrored
    at the edges (the half pixel at each edge included), or periodic."""
    if fill == "nearest":
        return np.clip(c, 0.0, n - 1.0)
    t = c + 0.5  # (from the image's edge: 0 … n)
    if fill == "mirror":
        t = np.mod(t, 2.0 * n)
        t = np.where(t > n, 2.0 * n - t, t)
    else:  # wrap
        t = np.mod(t, float(n))
    return np.clip(t - 0.5, 0.0, n - 1.0)


def rotate(z: np.ndarray, degrees: float, pixel: tuple[float, float] = (1.0, 1.0), expand: bool = True,
           fill: str = "none") -> np.ndarray:
    """The picture turned by ``degrees`` (counter-clockwise) about its centre, its pixels (size ``pixel`` along Y
    and X) kept: multiples of 90° exactly, other angles interpolated bilinearly.  ``expand``: the whole turned picture
    (more pixels), else the image's size (the corners cut).  The corners the turned picture leaves without data
    (:data:`CORNER_FILLS`, user's wish): "none" NaN, "nearest" the nearest edge value, "mirror" the image mirrored at
    its edges, "wrap" the image repeated, "mean" its mean value."""
    if fill not in CORNER_FILLS:
        raise ValueError(f"Unknown corner fill {fill!r}")
    z = np.asarray(z, dtype=float)
    turns = quarter_turns(degrees)
    if turns is not None and (expand or turns % 2 == 0 or z.shape[0] == z.shape[1]):
        return np.rot90(z, turns).copy()
    rows, cols = z.shape
    new_rows, new_cols = rotated_shape(z.shape, degrees, pixel, expand)
    dy, dx = pixel
    y, x = np.indices((new_rows, new_cols), dtype=float)
    x = (x + 0.5 - new_cols / 2) * dx          # positions from the centre (Y upwards)
    y = (new_rows / 2 - y - 0.5) * dy
    angle = math.radians(degrees)
    source_x = x * math.cos(angle) + y * math.sin(angle)      # turned back by -angle
    source_y = -x * math.sin(angle) + y * math.cos(angle)
    source_rows, source_cols = rows / 2 - source_y / dy - 0.5, source_x / dx + cols / 2 - 0.5
    if fill in ("nearest", "mirror", "wrap"):
        source_rows, source_cols = _folded(source_rows, rows, fill), _folded(source_cols, cols, fill)
    turned = bilinear(z, source_rows, source_cols)
    if fill == "mean":
        outside = ((source_rows < -0.5) | (source_rows > rows - 0.5) | (source_cols < -0.5)
                   | (source_cols > cols - 0.5))
        finite = z[np.isfinite(z)]
        turned[outside] = float(finite.mean()) if finite.size else np.nan
    return turned


# ------------------------------------------------------------------ symmetrize
def symmetrize(z: np.ndarray, kind: str, pixel: tuple[float, float] = (1.0, 1.0),
               centre: tuple[float, float] | None = None, mirror_angle: float = 0.0) -> np.ndarray:
    """Any image (user's wish) averaged over the operations of the symmetry ``kind`` (:data:`.qpi.SYMMETRIES`: C2, C3,
    C4, C6 rotations, with or without mirrors, or a mirror alone) about ``centre`` = (row, column) in pixels, fractional
    (row 0 at the top; None: the middle of the image) — pixels of size ``pixel`` (along Y, along X), so that the turns
    are true angles on non-square pixels.  The mirrors' line makes ``mirror_angle`` degrees with X.  Each operation is
    read bilinearly; where one lands outside the image (or on no data), the others only; where none does: no data."""
    from .qpi import symmetry_operations

    z = np.asarray(z, dtype=float)
    operations = symmetry_operations(kind, mirror_angle)
    if len(operations) == 1:
        return z.copy()
    rows, cols = z.shape
    centre_row, centre_col = centre if centre is not None else ((rows - 1) / 2.0, (cols - 1) / 2.0)
    dy, dx = pixel
    row, col = np.indices(z.shape, dtype=float)
    x, y = (col - centre_col) * dx, (centre_row - row) * dy  # (Y upwards)
    total, count = np.zeros(z.shape), np.zeros(z.shape)
    for op in operations:
        sx, sy = op[0, 0] * x + op[0, 1] * y, op[1, 0] * x + op[1, 1] * y
        sample = bilinear(z, centre_row - sy / dy, centre_col + sx / dx)
        ok = np.isfinite(sample)
        np.add(total, sample, out=total, where=ok)
        count += ok
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(count > 0, total / count, np.nan)


# ---------------------------------------------------------------------- merge
MERGE_OPERATIONS = {"add": ("Addition (+)", "+"), "multiply": ("Multiplication (*)", "×"),
                    "divide": ("Division (/)", "÷")}


def merge(images: list[np.ndarray], factors: list[float], operation: str = "add") -> np.ndarray:
    """Merge: factor₁·image₁ (+ or × or ÷) factor₂·image₂ ... from left to right, pixel by pixel
    (images of one shape); a division by 0 gives no data."""
    if len(images) < 1 or len(images) != len(factors):
        raise ValueError("Merge needs images and one factor for each")
    if operation not in MERGE_OPERATIONS:
        raise ValueError(f"Unknown operation {operation!r}")
    shape = np.shape(images[0])
    if any(np.shape(z) != shape for z in images):
        raise ValueError("The images to merge must have the same number of pixels")
    result = float(factors[0]) * np.asarray(images[0], dtype=float)
    for z, factor in zip(images[1:], factors[1:]):
        term = float(factor) * np.asarray(z, dtype=float)
        if operation == "add":
            result = result + term
        elif operation == "multiply":
            result = result * term
        else:
            with np.errstate(divide="ignore", invalid="ignore"):
                result = np.where(term != 0, result / np.where(term != 0, term, 1.0), np.nan)
    return result


_SUPERSCRIPTS = str.maketrans("0123456789-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻")


def merged_unit(units: list[str], operation: str = "add") -> str:
    """The unit of a merge: the first image's for an addition; products and ratios of the units otherwise
    (e.g. "m·A", "m²", "A/V", "" for A/A)."""
    if operation == "add":
        return units[0] if units else ""
    powers: dict[str, int] = {}
    for k, unit in enumerate(units):
        if unit:
            powers[unit] = powers.get(unit, 0) + (1 if operation == "multiply" or k == 0 else -1)

    def text(items) -> str:
        return "·".join(u + (str(p).translate(_SUPERSCRIPTS) if p > 1 else "") for u, p in items)

    above = text((u, p) for u, p in powers.items() if p > 0)
    below = text((u, -p) for u, p in powers.items() if p < 0)
    if not below:
        return above
    below = f"({below})" if "·" in below else below
    return f"{above or '1'}/{below}"
