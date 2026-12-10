# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Basic processing of 2D arrays (``[row, column]``, NaN = no data).

Plain numpy functions, no Qt: usable from scripts and from worker threads.
They return new arrays and never modify their input.
"""

from __future__ import annotations

import math

import numpy as np

from .defects import REMOVE_SCARS, REMOVE_SPOTS, SCAR_KINDS, remove_scars, remove_spots, scars_text, spots_text
from .filters import RANK_FILTER, RANK_FILTERS, rank_filter, rank_filter_text
from .masks import FILL_MASK, MASK_LEVEL, fill_mask_text, mask_level_text, step_mask
from .spectra import interval_derivative, interval_points
from .terraces import TERRACE_LEVEL, TERRACE_MODES, terrace_level, terrace_text


# The surface fit (planes, Fit 2nd, Polynomial fit): its normal equations are solved when they are well conditioned —
# the smallest eigenvalue of their matrix (scaled to a unit diagonal) above this fraction of the largest, i.e. the
# fit's design matrix conditioned better than 10⁶ —, else the exact least squares of the pixels (QR), e.g. a high
# order through small areas far apart.  The exact one takes the pixels in blocks of at most this many numbers (32 MB).
_SURFACE_WELL_CONDITIONED = 1e-12
_SURFACE_BLOCK = 1 << 22


def surface_terms(order: int) -> int:
    """The number of coefficients of a polynomial surface of ``order``: the x^i·y^j with i + j ≤ order (3 for a
    plane, 6 for a 2nd-order surface, 10 for a 3rd-order one...)."""
    return (int(order) + 1) * (int(order) + 2) // 2


def fit_surface(z: np.ndarray, mask: np.ndarray | None = None, order: int = 1) -> np.ndarray | None:
    """The least-squares polynomial surface of ``order`` — the sum of c_ij·x^i·y^j over i + j ≤ ``order``
    (1: the plane a + b·x + c·y; 2: with d·x² + e·x·y + f·y² too; any order: Polynomial fit) — fitted to the
    pixels with data of ``z`` (with ``mask``: to those where it is True only), evaluated over the whole image;
    None if there are too few of them (fewer than 3, or than the coefficients).  A direction in which the
    fitted pixels take too few positions gives no term along it (a single line: no slope across it).

    x and y run from about -1 to 1 over the image, and the surface is written in Chebyshev polynomials of them
    (T_i(x)·T_j(y), the same surfaces as the powers x^i·y^j): terms of comparable size whatever the order, a
    well-conditioned fit where x^i·y^j would not be.  The matrix of the normal equations comes from the 2D
    moments of the fitted pixels (T_i·T_k = (T_i+k + T_|i−k|)/2), so neither time nor memory grows with
    pixels × coefficients; the solution is refined twice on the residuals (a few times 10⁻¹³ from the exact
    least squares).  Ill-conditioned fits take the exact least squares of the pixels (:data:`_SURFACE_WELL_CONDITIONED`)."""
    z = np.asarray(z, dtype=float)
    ok = np.isfinite(z) if mask is None else np.isfinite(z) & np.asarray(mask, dtype=bool)
    order = max(0, int(order))
    positions_x, positions_y = int(ok.any(axis=0).sum()), int(ok.any(axis=1).sum())  # columns, rows with pixels
    terms = [(i, j) for i in range(order + 1) for j in range(order + 1 - i) if i < positions_x and j < positions_y]
    if ok.sum() < max(3, len(terms)):
        return None
    x = (np.arange(z.shape[1], dtype=float) - (z.shape[1] - 1) / 2) / max(z.shape[1] / 2, 1.0)
    y = (np.arange(z.shape[0], dtype=float) - (z.shape[0] - 1) / 2) / max(z.shape[0] / 2, 1.0)
    ii = np.array([i for i, _ in terms])
    jj = np.array([j for _, j in terms])
    nx, ny = int(ii.max()), int(jj.max())
    tx = np.polynomial.chebyshev.chebvander(x, 2 * nx)  # T_0(x) ... T_2nx(x) of each column
    ty = np.polynomial.chebyshev.chebvander(y, 2 * ny)  # (twice the order: for the moments)
    fit_x, fit_y = tx[:, :nx + 1], ty[:, :ny + 1]

    def surface(coefficients: np.ndarray) -> np.ndarray:
        table = np.zeros((ny + 1, nx + 1))
        table[jj, ii] = coefficients
        return fit_y @ table @ fit_x.T

    moments = ty.T @ (ok.astype(float) @ tx)  # Σ T_a(y)·T_b(x) over the fitted pixels
    i_p, i_q, j_p, j_q = ii[:, None], ii[None, :], jj[:, None], jj[None, :]
    normal = 0.25 * (moments[j_p + j_q, i_p + i_q] + moments[j_p + j_q, abs(i_p - i_q)]
                     + moments[abs(j_p - j_q), i_p + i_q] + moments[abs(j_p - j_q), abs(i_p - i_q)])
    diagonal = np.diag(normal)
    if np.all(diagonal > 0):
        scale = 1.0 / np.sqrt(diagonal)
        scaled = normal * scale[:, None] * scale[None, :]
        eigenvalues = np.linalg.eigvalsh(scaled)
        if eigenvalues[0] > _SURFACE_WELL_CONDITIONED * eigenvalues[-1]:
            def solve(values: np.ndarray) -> np.ndarray:
                """The coefficients fitted to ``values`` (0 outside the fitted pixels)."""
                return np.linalg.solve(scaled, (fit_y.T @ values @ fit_x)[jj, ii] * scale) * scale

            coefficients = solve(np.where(ok, z, 0.0))
            for _refinement in range(2):
                coefficients = coefficients + solve(np.where(ok, z - surface(coefficients), 0.0))
            return surface(coefficients)
    # The exact least squares: the design matrix (and the heights, last column) reduced to a triangle block by
    # block (QR), then solved as the pixels' own lstsq would be (the same singular values)
    rows, cols = np.nonzero(ok)
    values = z[ok]
    count = len(terms)
    triangle = np.zeros((0, count + 1))
    step = max(1, _SURFACE_BLOCK // (count + 1))
    for start in range(0, rows.size, step):
        part = slice(start, start + step)
        block = np.empty((rows[part].size, count + 1))
        block[:, :count] = fit_x[cols[part]][:, ii] * fit_y[rows[part]][:, jj]
        block[:, count] = values[part]
        triangle = np.linalg.qr(np.vstack([triangle, block]), mode="r")
    coefficients, *_ = np.linalg.lstsq(triangle[:, :count], triangle[:, count],
                                       rcond=np.finfo(float).eps * max(rows.size, count))
    return surface(coefficients)


def subtract_surface(z: np.ndarray, mask: np.ndarray | None = None, order: int = 1) -> np.ndarray:
    """Subtract the least-squares polynomial surface of ``order`` (:func:`fit_surface`) — 1: the plane
    a + b·x + c·y (Global / Local plane); 2: with d·x² + e·x·y + f·y² too (Fit 2nd: e.g. the bow of a large
    scan, from the pendulum-like motion of the piezo scanner); n: every x^i·y^j with i + j ≤ n (Polynomial
    fit) — fitted to the whole image or, with ``mask``, to the pixels where it is True only, and subtracted
    from the whole image either way (too few pixels: nothing subtracted)."""
    z = np.asarray(z, dtype=float)
    surface = fit_surface(z, mask, order)
    return z.copy() if surface is None else z - surface


def subtract_plane(z: np.ndarray, mask: np.ndarray | None = None) -> np.ndarray:
    """Subtract the least-squares plane a + b·x + c·y (Global plane; with ``mask``: Local plane)."""
    return subtract_surface(z, mask, order=1)


def subtract_fit2(z: np.ndarray, mask: np.ndarray | None = None) -> np.ndarray:
    """Subtract the least-squares 2nd-order surface (Fit 2nd (global); with ``mask``: Fit 2nd (local))."""
    return subtract_surface(z, mask, order=2)


LOCAL_PLANE = "local_plane"  # history step {"step": ..., "regions": [[row0, row1, col0, col1], ...]}
LOCAL_FIT2 = "local_fit2"    # the same with a 2nd-order surface
LOCAL_FIT_ORDER = {LOCAL_PLANE: 1, LOCAL_FIT2: 2}
# Polynomial fit (user's wish): the surface of any order chosen by the user, fitted to the whole image (global) or to
# areas drawn on it (local), subtracted.  History steps {"step": POLY_FIT, "order": 3} and
# {"step": LOCAL_POLY_FIT, "order": 3, "regions": [[row0, row1, col0, col1], ...]}.
POLY_FIT = "poly_fit"
LOCAL_POLY_FIT = "local_poly_fit"
POLY_FIT_ORDER = 3        # the order offered the first time (1 and 2: Global / Local plane and Fit 2nd)
POLY_FIT_MAX_ORDER = 20   # (231 coefficients: far beyond any background of a scan)


def ordinal(number: int) -> str:
    """1st, 2nd, 3rd, 4th... 11th, 12th, 13th... 21st, 22nd."""
    number = int(number)
    suffix = "th" if 10 <= number % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def poly_fit_order(value) -> int:
    """The order of a Polynomial fit step: a whole number from 1 to :data:`POLY_FIT_MAX_ORDER` (ValueError
    otherwise, TypeError for no number)."""
    order = float(value)
    if not order.is_integer() or not 1 <= order <= POLY_FIT_MAX_ORDER:
        raise ValueError(f"The order of a polynomial fit is a whole number from 1 to {POLY_FIT_MAX_ORDER}")
    return int(order)


def poly_fit_text(step: dict) -> str:
    """"global 3rd-order polynomial fit subtracted", "local 5th-order polynomial fit subtracted (2 areas)"."""
    what = f"{ordinal(poly_fit_order(step['order']))}-order polynomial fit subtracted"
    if step["step"] == POLY_FIT:
        return f"global {what}"
    count = len(step["regions"])
    return f"local {what} ({count} area{'s' if count > 1 else ''})"


def regions_mask(shape: tuple[int, int], regions: list) -> np.ndarray:
    """True inside the ``regions`` [row0, row1, col0, col1] (ends excluded) of an image of ``shape``."""
    mask = np.zeros(shape, dtype=bool)
    for row0, row1, col0, col1 in regions:
        mask[max(0, int(row0)):max(0, int(row1)), max(0, int(col0)):max(0, int(col1))] = True
    return mask


def local_fit(z: np.ndarray, regions: list, order: int = 1) -> np.ndarray:
    """The single best surface of ``order`` (1: a plane, 2: a 2nd-order surface, n: Polynomial fit) through the
    pixels of all the ``regions`` (areas drawn on the image: [row0, row1, col0, col1], ends excluded, row 0 at
    the top), subtracted from the whole image.  Raises ValueError if the areas hold too few pixels with
    data (as many as the coefficients: 3 for a plane, 6 for a 2nd-order surface, 10 for a 3rd-order one...)."""
    z = np.asarray(z, dtype=float)
    mask = regions_mask(z.shape, regions)
    needed = surface_terms(order)
    if (mask & np.isfinite(z)).sum() < needed:
        lower = " or choose a lower order" if order > 2 else ""
        raise ValueError(f"The areas drawn hold fewer than {needed} pixels with data: draw larger areas{lower}")
    return subtract_surface(z, mask, order)


def local_plane(z: np.ndarray, regions: list) -> np.ndarray:
    """Local plane: the single best plane through the pixels of all the ``regions``,
    subtracted from the whole image — e.g. to level one terrace of a stepped surface (:func:`local_fit`)."""
    return local_fit(z, regions, 1)


# ----------------------------------------------------------------------- flatten
# Process ▸ Flatten (Flatten filter): from each scan line, the function fitted to it
# (least squares) is subtracted: its average ("offset"), a straight line or a parabola.
FLATTEN_SUBTRACT: dict[str, int] = {"offset": 0, "line": 1, "parabola": 2}  # degree of the polynomial
FLATTEN_DIRECTIONS = ("rows", "columns")
FLATTEN_SIMPLE = "flatten_simple"  # history step {"step": ..., "subtract": "line", "direction": "rows"}
FLATTEN_PLUS = "flatten_plus"      # {"step": ..., "subtract": ..., "substrate": 60.0, "regions": [...]}
FLATTEN_PLUS_ITERATIONS = 10
FLATTEN_PLUS_SUBSTRATE = 60.0      # Flatten plus: the substrate area (%) offered every time (not the last one used)
# Flatten plus is adapted from this article (user's wish: credited in the Flatten filter window, the user manual and
# here):
FLATTEN_PLUS_DOI = "10.1093/bioinformatics/btv278"
FLATTEN_PLUS_REFERENCE = ("A. Gimeno, P. Ares, I. Horcas, A. Gil, J. M. Gómez-Rodríguez, J. Colchero and "
                          "J. Gómez-Herrero, ‘Flatten plus’: a recent implementation in WSxM for biological research, "
                          f"Bioinformatics 31, 2918–2920 (2015), DOI: {FLATTEN_PLUS_DOI}")
# Simple Flatten's robust line corrections (not offered by Flatten plus): each line moved by a value little swayed by
# what stands out on it (adsorbates, islands, spikes) — its median, the median of its differences to the line before
# ("median_difference": the lines matched one after the other), or its mean without the highest and lowest
# ``trim`` % of its values ("trimmed_mean").  History step {"step": FLATTEN_SIMPLE, "subtract": "median", ...}.
FLATTEN_ROBUST: dict[str, str] = {"median": "median", "median_difference": "median of differences",
                                  "trimmed_mean": "trimmed mean"}
FLATTEN_TRIM = 20.0                # Trimmed mean: % of the values left out at each end of a line


def _row_fits(z: np.ndarray, mask: np.ndarray, degree: int) -> tuple[np.ndarray, np.ndarray]:
    """For each row of ``z``: the polynomial of ``degree`` fitted (least squares) to its pixels where
    ``mask`` is True, evaluated along the whole row; and whether the row had enough of them."""
    rows, cols = z.shape
    x = np.linspace(-1.0, 1.0, cols) if cols > 1 else np.zeros(1)   # well-conditioned powers
    weight = (np.asarray(mask, dtype=bool) & np.isfinite(z)).astype(float)
    values = np.where(weight > 0, z, 0.0)
    powers = np.stack([x ** k for k in range(2 * degree + 1)])
    sums = weight @ powers.T                                          # Σ x^k over the chosen pixels
    targets = values @ powers[:degree + 1].T                          # Σ z x^k
    normal = np.empty((rows, degree + 1, degree + 1))
    for i in range(degree + 1):
        for j in range(degree + 1):
            normal[:, i, j] = sums[:, i + j]
    enough = sums[:, 0] >= degree + 1  # distinct columns: then the fit is determined
    coefficients = np.zeros((rows, degree + 1))
    if enough.any():
        coefficients[enough] = np.linalg.solve(normal[enough], targets[enough][..., None])[..., 0]
    return coefficients @ powers[:degree + 1], enough


def flatten_simple(z: np.ndarray, subtract: str = "offset", direction: str = "rows",
                   trim: float = FLATTEN_TRIM) -> np.ndarray:
    """Simple flatten: from each scan line ("rows") or column, its average ("offset"),
    the straight line ("line") or the parabola ("parabola") fitted to it is subtracted — or a robust offset
    (:data:`FLATTEN_ROBUST`: "median", "median_difference", "trimmed_mean" without ``trim`` % at each end)."""
    z = np.asarray(z, dtype=float)
    if (subtract not in FLATTEN_SUBTRACT and subtract not in FLATTEN_ROBUST) or direction not in FLATTEN_DIRECTIONS:
        raise ValueError(f"Unknown flatten {subtract!r} / {direction!r}")
    lines = z if direction == "rows" else z.T
    if subtract in FLATTEN_ROBUST:
        out = lines - robust_line_offsets(lines, subtract, trim)[:, None]
    else:
        fitted, enough = _row_fits(lines, np.ones(lines.shape, dtype=bool), FLATTEN_SUBTRACT[subtract])
        out = lines - np.where(enough[:, None], fitted, 0.0)
    return out if direction == "rows" else out.T


def _line_medians(lines: np.ndarray) -> np.ndarray:
    """The median of each line's values with data (0 for a line without any)."""
    sorted_lines = np.sort(lines, axis=1)  # NaN last
    count = np.isfinite(lines).sum(axis=1)
    rows = np.arange(lines.shape[0])
    low = sorted_lines[rows, np.maximum((count - 1) // 2, 0)]
    high = sorted_lines[rows, np.maximum(count // 2, 0)]
    return np.where(count > 0, (low + high) / 2, 0.0)


def robust_line_offsets(lines: np.ndarray, method: str, trim: float = FLATTEN_TRIM) -> np.ndarray:
    """The value subtracted from each line (row of ``lines``) by a robust line correction (:data:`FLATTEN_ROBUST`).

    * "median": the line's median;
    * "median_difference": the first line kept, each next one moved by the median of its differences to the line
      before (pixel by pixel), added up line after line — steps and islands that continue from line to line do
      not move the lines;
    * "trimmed_mean": the mean of the line's values without the lowest and highest ``trim`` % of them.
    """
    lines = np.asarray(lines, dtype=float)
    if method == "median":
        return _line_medians(lines)
    if method == "median_difference":
        steps = _line_medians(lines[1:] - lines[:-1]) if lines.shape[0] > 1 else np.zeros(0)
        return np.concatenate([[0.0], np.cumsum(steps)])
    if method == "trimmed_mean":
        sorted_lines = np.sort(lines, axis=1)
        count = np.isfinite(lines).sum(axis=1)
        cut = np.floor(count * min(max(float(trim), 0.0), 49.0) / 100).astype(int)
        sums = np.concatenate([np.zeros((lines.shape[0], 1)), np.cumsum(np.nan_to_num(sorted_lines), axis=1)], axis=1)
        rows = np.arange(lines.shape[0])
        kept = count - 2 * cut
        total = sums[rows, count - cut] - sums[rows, cut]
        return np.where(kept > 0, total / np.maximum(kept, 1), 0.0)
    raise ValueError(f"Unknown robust line correction {method!r}")


def flatten_lines(z: np.ndarray) -> np.ndarray:
    """Subtract each line's average: Simple flatten, Offset, Rows (the history step "flatten")."""
    return flatten_simple(z, "offset", "rows")


# The data browser's Flatten: the parabola fitted to each scan line subtracted.
BROWSER_FLATTEN = {"step": FLATTEN_SIMPLE, "subtract": "parabola", "direction": "rows"}


def flatten_plus_substrate(z: np.ndarray, subtract: str = "offset", substrate: float = FLATTEN_PLUS_SUBSTRATE,
                           regions: list | tuple = ()) -> tuple[np.ndarray, np.ndarray]:
    """Flatten plus: ``(flattened image, substrate pixels)``.

    Adapted from A. Gimeno, P. Ares, I. Horcas, A. Gil, J. M. Gómez-Rodríguez, J. Colchero and J. Gómez-Herrero,
    "'Flatten plus': a recent implementation in WSxM for biological research", Bioinformatics 31, 2918–2920 (2015),
    https://doi.org/10.1093/bioinformatics/btv278 (:data:`FLATTEN_PLUS_REFERENCE`).

    Each scan line minus the function (``subtract``) fitted to its *substrate* pixels only: the
    lowest ``substrate`` % of the image (higher features left out, so that they cast no shadow
    along their lines), outside the discarded ``regions`` ([row0, row1, col0, col1], ends
    excluded).  The substrate is found iteratively: flatten, take the lowest pixels, flatten again
    with them, until it stops changing.  A line without enough substrate pixels is fitted to all
    its pixels outside the regions.  Raises ValueError if the regions leave no pixel.
    """
    z = np.asarray(z, dtype=float)
    if subtract not in FLATTEN_SUBTRACT:
        raise ValueError(f"Unknown flatten {subtract!r}")
    degree = FLATTEN_SUBTRACT[subtract]
    allowed = np.isfinite(z) & ~regions_mask(z.shape, list(regions))
    if not allowed.any():
        raise ValueError("The discarded regions cover the whole image: nothing is left to fit")
    fallback, fallback_ok = _row_fits(z, allowed, degree)  # "flatten discarding regions"
    fit = np.where(fallback_ok[:, None], fallback, 0.0)
    flat = z - fit
    share = min(max(float(substrate), 0.1), 100.0)
    mask = allowed
    for _ in range(FLATTEN_PLUS_ITERATIONS):
        values = flat[allowed]
        threshold = np.percentile(values, share)
        tolerance = 1e-9 * max(float(np.ptp(values)), np.finfo(float).tiny)  # rounding: ties stay together
        new_mask = allowed & (flat <= threshold + tolerance)
        fitted, enough = _row_fits(z, new_mask, degree)
        fit = np.where(enough[:, None], fitted, fit)  # a line without substrate keeps its previous fit
        flat = z - fit
        if np.array_equal(new_mask, mask):
            break
        mask = new_mask
    return flat, mask


def flatten_plus(z: np.ndarray, subtract: str = "offset", substrate: float = FLATTEN_PLUS_SUBSTRATE,
                 regions: list | tuple = ()) -> np.ndarray:
    """The image flattened by :func:`flatten_plus_substrate`."""
    return flatten_plus_substrate(z, subtract, substrate, regions)[0]


def flatten_step_text(step: dict) -> str:
    """E.g. "lines flattened (parabola, columns)" or "flatten plus (line, substrate 60 %, 2 regions discarded)"."""
    subtract = step.get("subtract", "offset")
    if step.get("step") == FLATTEN_PLUS:
        count = len(step.get("regions", []))
        regions = f", {count} region{'s' if count > 1 else ''} discarded" if count else ""
        return f"flatten plus ({subtract}, substrate {float(step.get('substrate', 60.0)):g} %{regions})"
    columns = ", columns" if step.get("direction", "rows") == "columns" else ""
    if subtract == "trimmed_mean":
        return f"lines flattened (trimmed mean, {float(step.get('trim', FLATTEN_TRIM)):g} % left out{columns})"
    return f"lines flattened ({FLATTEN_ROBUST.get(subtract, subtract)}{columns})"


def derivative_x(z: np.ndarray) -> np.ndarray:
    """Derivative along the fast scan direction (per pixel): the conventional one, from the
    neighbouring pixels (Process ▸ Derivative)."""
    z = np.asarray(z, dtype=float)
    return np.gradient(z, axis=1) if z.shape[1] > 1 else np.zeros_like(z)


# ----------------------------------------------------------- derivative advanced
# Process ▸ Derivative advanced: the interval of pixels the
# derivative is taken over (Auto = the neighbouring pixels, % of the line, number of points),
# the model of the numerical derivative and the direction.  A history step:
# {"step": "derivative_advanced", "interval": "points", "value": 36, "model": "linear", "direction": "x"}
DERIVATIVE_ADVANCED = "derivative_advanced"
DERIVATIVE_MODELS: dict[str, tuple[str, str]] = {
    "linear": ("Linear fit",
               "Slope of the straight line fitted (least squares) to the interval centred on each pixel; "
               "fewer pixels at the image edges, pixels without data left out"),
    "difference": ("Central difference",
                   "Difference of the values at the two ends of the interval divided by its width: the "
                   "plain finite difference over a wider step (sharpest, but the noisiest)"),
    "polynomial": ("Cubic fit (Savitzky–Golay)",
                   "Slope of the cubic polynomial fitted to the interval (at least 5 pixels): smooths the "
                   "noise like the linear fit but keeps narrow features (atoms, step edges) sharper"),
    "gaussian": ("Gaussian smoothed",
                 "Derivative of the image smoothed with a Gaussian as wide as the interval "
                 "(σ = interval / 6): the smoothest, for noisy images"),
}
DERIVATIVE_DIRECTIONS: dict[str, str] = {"x": "X (along the scan lines)", "y": "Y (across the scan lines)"}


def _difference_over(lines: np.ndarray, half: int) -> np.ndarray:
    """(z[i + half] − z[i − half]) / (2 half) along the rows (closer ends at the edges)."""
    n = lines.shape[1]
    index = np.arange(n)
    low, high = np.clip(index - half, 0, n - 1), np.clip(index + half, 0, n - 1)
    return (lines[:, high] - lines[:, low]) / (high - low)


def _fit_slope(offsets: np.ndarray, degree: int) -> np.ndarray:
    """Weights giving, from values at ``offsets``, the slope at offset 0 of the fitted polynomial."""
    return np.linalg.pinv(np.vander(np.asarray(offsets, dtype=float), degree + 1, increasing=True))[1]


def _polynomial_slope(lines: np.ndarray, points: int, degree: int = 3) -> np.ndarray:
    """Slope of the polynomial fitted to ``points`` pixels centred on each pixel along the rows
    (Savitzky–Golay); at the edges, the polynomial of the first / last ``points`` pixels."""
    from scipy import ndimage  # here: keeps start-up quick

    n = lines.shape[1]
    half = points // 2
    out = np.empty(lines.shape)
    inner = n - points + 1
    weights = _fit_slope(np.arange(-half, half + 1), degree)
    # Σ_k weights[k]·lines[:, i − half + k] for the pixels whose interval lies inside the line
    out[:, half:half + inner] = ndimage.correlate1d(lines, weights, axis=1, mode="constant")[:, half:half + inner]
    for i in range(half):
        out[:, i] = lines[:, :points] @ _fit_slope(np.arange(points) - i, degree)
        j = n - 1 - i
        out[:, j] = lines[:, n - points:] @ _fit_slope(np.arange(n - points, n) - j, degree)
    return out


def _gaussian_slope(lines: np.ndarray, points: int) -> np.ndarray:
    """Derivative along the rows of the lines smoothed with a Gaussian (σ = points / 6),
    pixels without data left out of the smoothing."""
    from scipy import ndimage  # here: keeps start-up quick

    sigma = max(points / 6.0, 0.5)
    radius = max(1, math.ceil(3 * sigma))
    kernel = np.exp(-0.5 * (np.arange(-radius, radius + 1) / sigma) ** 2)
    ok = np.isfinite(lines)
    # (zeros beyond the ends: those pixels add nothing to either sum)
    total = ndimage.correlate1d(np.where(ok, lines, 0.0), kernel, axis=1, mode="constant", cval=0.0)
    norm = ndimage.correlate1d(ok.astype(float), kernel, axis=1, mode="constant", cval=0.0)
    with np.errstate(invalid="ignore", divide="ignore"):
        smooth = np.where(norm > 0, total / norm, np.nan)
    return np.gradient(smooth, axis=1)


def derivative_advanced(z: np.ndarray, interval: str = "auto", value: float = 0.0, model: str = "linear",
                        direction: str = "x") -> np.ndarray:
    """Derivative of an image (per pixel) along ``direction`` — "x": the scan lines, left to
    right; "y": across them, bottom to top — with the numerical ``model`` (:data:`DERIVATIVE_MODELS`)
    over an interval of pixels: "auto" (the neighbouring pixels, 3 points), "percent" (of the
    image's width / height) or "points".  Pixels without data stay without data.

    Raises ValueError for an interval longer than the image (or an unknown model / direction).
    """
    z = np.asarray(z, dtype=float)
    if model not in DERIVATIVE_MODELS:
        raise ValueError(f"Unknown derivative model {model!r}")
    if direction not in DERIVATIVE_DIRECTIONS:
        raise ValueError(f"Unknown derivative direction {direction!r}")
    lines = z if direction == "x" else z[::-1].T  # each row along the derivative (row 0 is the top)
    n = lines.shape[1]
    if n < 2:
        return np.zeros_like(z)
    points = interval_points(n, interval, value)
    if model == "polynomial":
        points = max(points, 5)  # a cubic needs at least 5 points
    if points > n:
        raise ValueError(f"The derivative interval ({points} points) is longer than the image ({n} pixels "
                         f"along {direction.upper()}): choose a smaller interval")
    if model == "linear":
        slope = interval_derivative(lines, np.arange(n, dtype=float), points)
    elif model == "difference":
        slope = _difference_over(lines, points // 2)
    elif model == "polynomial":
        slope = _polynomial_slope(lines, points)
    else:
        slope = _gaussian_slope(lines, points)
    slope = np.where(np.isfinite(lines), slope, np.nan)
    return slope if direction == "x" else slope.T[::-1]


def derivative_advanced_text(step: dict) -> str:
    """E.g. "derivative advanced along x (linear fit, interval 36 points)"."""
    model = DERIVATIVE_MODELS.get(step.get("model", "linear"), ("?",))[0]
    mode, value = step.get("interval", "auto"), step.get("value", 0)
    interval = (f"interval {float(value):g} % of the image" if mode == "percent"
                else f"interval {int(round(float(value)))} points" if mode == "points" else "neighbouring pixels")
    return f"derivative advanced along {step.get('direction', 'x')} ({model[0].lower() + model[1:]}, {interval})"


# History steps of Equalize: a chosen range {"step": ..., "low": ..., "high": ..., "unit": "m"}, or
# the default equalize {"step": ..., "sigma": 2.25}: the range found from the image when it is applied.
EQUALIZE_RANGE = "equalize_range"
# The default equalize (Equalize window and data browser): the heights clipped to their
# mean ± 2.25 standard deviations.
DEFAULT_EQUALIZE_SIGMA = 2.25
DEFAULT_EQUALIZE = {"step": EQUALIZE_RANGE, "sigma": DEFAULT_EQUALIZE_SIGMA}


def equalize_range(z: np.ndarray, low: float, high: float) -> np.ndarray:
    """Equalize with a chosen range of heights: the heights below ``low`` are set to
    ``low`` and those above ``high`` to ``high``, so that the contrast spreads over the range."""
    low, high = sorted((float(low), float(high)))
    return np.clip(np.asarray(z, dtype=float), low, high)


def default_equalize_range(z: np.ndarray, sigma: float = DEFAULT_EQUALIZE_SIGMA) -> tuple[float, float]:
    """The range of the default equalize: the mean of the heights ± ``sigma`` standard deviations,
    kept within the lowest and highest height.  (0, 1) for an image without data."""
    finite = np.asarray(z, dtype=float)
    finite = finite[np.isfinite(finite)]
    if finite.size == 0:
        return 0.0, 1.0
    mean, spread = float(finite.mean()), float(finite.std())
    lowest, highest = float(finite.min()), float(finite.max())
    return max(mean - sigma * spread, lowest), min(mean + sigma * spread, highest)


def default_equalize(z: np.ndarray, sigma: float = DEFAULT_EQUALIZE_SIGMA) -> np.ndarray:
    """The default equalize: ``z`` clipped to :func:`default_equalize_range` (the units are kept)."""
    return equalize_range(z, *default_equalize_range(z, sigma))


def equalize(z: np.ndarray) -> np.ndarray:
    """Histogram equalization: each value replaced by its rank, scaled to 0..1 (the history step
    "equalize", the default equalize of earlier versions: still applied when a saved session has it)."""
    z = np.asarray(z, dtype=float)
    out = np.full(z.shape, np.nan)
    ok = np.isfinite(z)
    n = int(ok.sum())
    if n:
        ranks = np.empty(n)
        ranks[np.argsort(z[ok], kind="stable")] = np.arange(n)
        out[ok] = ranks / max(n - 1, 1)
    return out


def smooth_3x3(z: np.ndarray) -> np.ndarray:
    """Smooth (the standard 3 × 3 filter): each pixel replaced by
    the average of itself and its 8 neighbours.  At the edges, and next to pixels without data, the
    average of the pixels there; pixels without data stay without data.  Repeat to smooth more."""
    z = np.asarray(z, dtype=float)
    ok = np.isfinite(z)
    values = np.pad(np.where(ok, z, 0.0), 1)
    counts = np.pad(ok.astype(float), 1)
    rows, cols = z.shape
    total = sum(values[r:r + rows, c:c + cols] for r in range(3) for c in range(3))
    number = sum(counts[r:r + rows, c:c + cols] for r in range(3) for c in range(3))
    return np.where(ok, total / np.maximum(number, 1.0), np.nan)


GAUSSIAN_SMOOTH = "gaussian_smooth"  # history step {"step": ..., "x": decay distance, "y": decay distance}
# Edit ▸ Data Table (user's wish): values typed by hand — {"step": ..., "shape": [rows, columns], "values": [[row,
# column, value], ...]} (row 0 at the top; a value None: no data there)
EDIT_VALUES = "edit_values"


def edit_values(z: np.ndarray, shape, values) -> np.ndarray:
    """``z`` with the values typed in Edit ▸ Data Table: [row, column, value] each (None or NaN: no data).  Raises
    ValueError when ``z`` is not of ``shape`` (the image the values were typed on)."""
    z = np.array(z, dtype=float)
    if tuple(int(v) for v in shape) != z.shape:
        raise ValueError("The values were typed on an image of another size")
    for row, col, value in values:
        z[int(row), int(col)] = np.nan if value is None else float(value)
    return z


def edit_values_text(step: dict) -> str:
    count = len(step["values"])
    return f"values edited by hand ({count} point{'s' if count != 1 else ''})"
GAUSSIAN_REACH = 3.0  # the Gaussian is kept up to this many decay distances (weight e^-9 there)


def _gaussian_weights(decay: float) -> np.ndarray:
    """exp(-(d / decay)²) for d = -reach … reach points; [1] for no smoothing (decay 0)."""
    if decay <= 0:
        return np.ones(1)
    reach = max(1, math.ceil(GAUSSIAN_REACH * decay))
    d = np.arange(-reach, reach + 1, dtype=float)
    return np.exp(-(d / decay) ** 2)


def gaussian_smooth(z: np.ndarray, x_decay: float = 1.0, y_decay: float = 1.0) -> np.ndarray:
    """Gaussian smooth: each pixel replaced by the average
    of the pixels around it weighted by exp(-(dx/X)² - (dy/Y)²), X and Y the decay distances in pixels
    (matrix points; the weight falls to 1/e at that distance; 0: no smoothing along that direction).  At
    the edges and next to pixels without data, the pixels there; pixels without data stay without data."""
    from scipy import ndimage  # here: keeps start-up quick

    z = np.asarray(z, dtype=float)
    ok = np.isfinite(z)
    values, weights = np.where(ok, z, 0.0), ok.astype(float)
    for axis, decay in ((1, float(x_decay)), (0, float(y_decay))):  # (separable: rows, then columns)
        kernel = _gaussian_weights(decay)
        if kernel.size > 1:
            values = ndimage.correlate1d(values, kernel, axis=axis, mode="constant", cval=0.0)
            weights = ndimage.correlate1d(weights, kernel, axis=axis, mode="constant", cval=0.0)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(ok & (weights > 0), values / weights, np.nan)


def gaussian_smooth_text(step: dict) -> str:
    return f"Gaussian smooth (decay distance X {float(step['x']):g}, Y {float(step['y']):g} points)"


CONVOLUTION = "convolution"  # history step {"step": ..., "name": "Laplacian", "matrix": 5 rows of 5 numbers}
CONVOLUTION_SIZE = 5
# The predefined matrices (Process ▸ Filter ▸ Matrix Convolution).
CONVOLUTION_MATRICES: dict[str, list[list[float]]] = {
    "Derivative_x (dZ/dX)": [[0, 0, 0, 0, 0], [0, 1, 0, -1, 0], [0, 1, 0, -1, 0], [0, 1, 0, -1, 0], [0, 0, 0, 0, 0]],
    "Derivative_xy (dZ/dX+dZ/dY)": [[0, 0, 0, 0, 0], [0, 2, 1, 0, 0], [0, 1, 0, -1, 0], [0, 0, -1, -2, 0],
                                    [0, 0, 0, 0, 0]],
    "Derivative_y (dZ/dY)": [[0, 0, 0, 0, 0], [0, 1, 1, 1, 0], [0, 0, 0, 0, 0], [0, -1, -1, -1, 0], [0, 0, 0, 0, 0]],
    "Identity": [[0, 0, 0, 0, 0], [0, 0, 0, 0, 0], [0, 0, 1, 0, 0], [0, 0, 0, 0, 0], [0, 0, 0, 0, 0]],
    "Laplacian": [[2, 2, 1, 2, 2], [2, 0, -4, 0, 2], [1, -4, -12, -4, 1], [2, 0, -4, 0, 2], [2, 2, 1, 2, 2]],
    "Smooth_3x3": [[0, 0, 0, 0, 0], [0, 1, 1, 1, 0], [0, 1, 1, 1, 0], [0, 1, 1, 1, 0], [0, 0, 0, 0, 0]],
    "Smooth_3x3_normalized": [[0] * 5] + [[0, 1 / 9, 1 / 9, 1 / 9, 0] for _ in range(3)] + [[0] * 5],
    "Smooth_5x5": [[1] * 5 for _ in range(5)],
    "Smooth_5x5_normalized": [[1 / 25] * 5 for _ in range(5)],
}
DEFAULT_CONVOLUTION = "Laplacian"


def convolution_matrix(matrix) -> np.ndarray:
    """``matrix`` (a square of 1, 3 or 5 rows) as a 5 × 5 array, centred.  Raises ValueError."""
    array = np.asarray(matrix, dtype=float)
    size = array.shape[0] if array.ndim == 2 else 0
    if array.ndim != 2 or array.shape != (size, size) or size not in (1, 3, 5) or not np.all(np.isfinite(array)):
        raise ValueError("A convolution matrix is a square of 1, 3 or 5 rows of numbers")
    pad = (CONVOLUTION_SIZE - size) // 2
    return np.pad(array, pad)


def convolve_matrix(z: np.ndarray, matrix) -> np.ndarray:
    """Matrix convolution: each pixel replaced by the sum
    of the pixels around it times the coefficients of ``matrix`` (5 × 5, the pixel at its centre).  The
    matrix is convolved with the image rows going upwards: its top row weighs the
    pixels above, its left column the pixels to the right — so that "Derivative_x" gives dZ/dX, "Derivative_y"
    dZ/dY (upwards) and "Derivative_xy" their sum.  Coefficients 0 are left out (a pixel without data
    there does not matter); beyond the edges the edge pixels are repeated; pixels without data under a
    coefficient give no data, and pixels without data stay without data."""
    z = np.asarray(z, dtype=float)
    weights = convolution_matrix(matrix)[:, ::-1]  # (rows of the array go downwards: the columns flipped)
    reach = CONVOLUTION_SIZE // 2
    padded = np.pad(z, reach, mode="edge")
    rows, cols = z.shape
    out = np.zeros_like(z)
    for m, n in zip(*np.nonzero(weights)):
        out += weights[m, n] * padded[m:m + rows, n:n + cols]
    out[~np.isfinite(z)] = np.nan
    return out


def convolution_text(step: dict) -> str:
    return f"matrix convolution ({step.get('name') or 'user matrix'})"


# Remove Lines: history step {"step": ..., "removals": [[first line, lines, first column, columns, style,
# value], ...]}; style "average" (from the lines above and below) or "zero" (``value``: the zero of the values shown).
REMOVE_LINES = "remove_lines"
REMOVE_STYLES: dict[str, str] = {"zero": "Set Zero", "average": "Average"}


def remove_lines(z: np.ndarray, removals: list) -> np.ndarray:
    """Remove Lines: in each removal, the lines ``first … first + lines − 1`` (row 0 at the top) between the
    columns ``first column … first column + columns − 1`` replaced — "average": by the line above and the line
    below, interpolated across the lines removed (the one neighbour at an edge of the image); "zero": by
    ``value``.  Removals are applied in order; out-of-image parts are ignored."""
    z = np.array(z, dtype=float)
    rows, cols = z.shape
    for removal in removals:
        first, count, col0, ncols, style = (int(removal[0]), int(removal[1]), int(removal[2]), int(removal[3]),
                                            str(removal[4]))
        value = float(removal[5]) if len(removal) > 5 else 0.0
        r0, r1 = max(0, first), min(rows, first + count)
        c0, c1 = max(0, col0), min(cols, col0 + ncols)
        if r1 <= r0 or c1 <= c0:
            continue
        if style == "zero":
            z[r0:r1, c0:c1] = value
            continue
        above = z[r0 - 1, c0:c1] if r0 > 0 else None
        below = z[r1, c0:c1] if r1 < rows else None
        if above is None and below is None:  # every line removed: their average
            z[r0:r1, c0:c1] = np.nanmean(z[r0:r1, c0:c1]) if np.isfinite(z[r0:r1, c0:c1]).any() else np.nan
            continue
        above = below if above is None else above
        below = above if below is None else below
        above = np.where(np.isfinite(above), above, below)
        below = np.where(np.isfinite(below), below, above)
        t = ((np.arange(r1 - r0) + 1) / (r1 - r0 + 1))[:, None]
        z[r0:r1, c0:c1] = (1 - t) * above[None, :] + t * below[None, :]
    return z


def remove_lines_text(step: dict) -> str:
    if step.get("auto"):  # (Auto Remove Lines: the line jumps found)
        from .line_jumps import auto_lines_text

        return auto_lines_text(step)
    removals = step.get("removals", [])
    lines = sum(int(r[1]) for r in removals)
    return f"lines removed ({lines} line{'s' if lines != 1 else ''}, {len(removals)} time{'s' if len(removals) != 1 else ''})"


# Image processing steps without settings, with the text shown in the windows and written in saved files.
IMAGE_STEPS: dict[str, str] = {
    "plane": "global plane subtracted",
    "fit2": "global 2nd-order fit subtracted",
    "flatten": "lines flattened",
    "derivative": "derivative along x",
    "equalize": "histogram equalized",
    "smooth": "smoothed (3 × 3)",
}


_STEP_FUNCTIONS = {"plane": subtract_plane, "fit2": subtract_fit2, "flatten": flatten_lines,
                   "derivative": derivative_x, "equalize": equalize, "smooth": smooth_3x3}

# The data browser's options and their steps, applied in this order.
OPTION_STEPS: dict[str, str | dict] = {"plane": "plane", "flatten": BROWSER_FLATTEN, "derivative": "derivative",
                                       "equalize": DEFAULT_EQUALIZE}


def steps_from_options(options: dict[str, bool]) -> list[str | dict]:
    """The steps of the options ticked in the data browser, in the order of :data:`OPTION_STEPS`."""
    return [dict(step) if isinstance(step, dict) else step
            for option, step in OPTION_STEPS.items() if options.get(option)]


# A step of an image's processing history: a key of IMAGE_STEPS, or a step with settings
# (a dict, e.g. Derivative advanced: see DERIVATIVE_ADVANCED).
def image_step_name(step) -> str:
    """The kind of a history step: "plane", ..., "derivative_advanced"."""
    return str(step.get("step", "")) if isinstance(step, dict) else str(step)


def is_image_step(step) -> bool:
    if isinstance(step, dict):
        kind = step.get("step")
        if kind in LOCAL_FIT_ORDER:
            regions = step.get("regions")
            return bool(regions) and all(len(region) == 4 for region in regions)
        if kind == FLATTEN_SIMPLE:
            return ((step.get("subtract") in FLATTEN_SUBTRACT or step.get("subtract") in FLATTEN_ROBUST)
                    and step.get("direction", "rows") in FLATTEN_DIRECTIONS)
        if kind == FLATTEN_PLUS:
            return (step.get("subtract") in FLATTEN_SUBTRACT
                    and all(len(region) == 4 for region in step.get("regions", [])))
        if kind == EQUALIZE_RANGE:
            try:
                if "sigma" in step:
                    return math.isfinite(float(step["sigma"])) and float(step["sigma"]) > 0
                return math.isfinite(float(step["low"])) and math.isfinite(float(step["high"]))
            except (KeyError, TypeError, ValueError):
                return False
        if kind == GAUSSIAN_SMOOTH:
            try:
                x, y = float(step["x"]), float(step["y"])
            except (KeyError, TypeError, ValueError):
                return False
            return math.isfinite(x) and math.isfinite(y) and x >= 0 and y >= 0
        if kind == CONVOLUTION:
            try:
                convolution_matrix(step["matrix"])
            except (KeyError, TypeError, ValueError):
                return False
            return True
        if kind == REMOVE_LINES:
            removals = step.get("removals")
            return (isinstance(removals, list) and bool(removals)
                    and all(len(r) >= 5 and str(r[4]) in REMOVE_STYLES for r in removals))
        if kind in _NEW_STEP_CHECKS:
            try:
                return bool(_NEW_STEP_CHECKS[kind](step))
            except (KeyError, TypeError, ValueError):
                return False
        return (step.get("step") == DERIVATIVE_ADVANCED and step.get("model", "linear") in DERIVATIVE_MODELS
                and step.get("direction", "x") in DERIVATIVE_DIRECTIONS)
    return step in IMAGE_STEPS


def image_step_text(step) -> str:
    """A history step as written in the processing bar and in saved files."""
    if isinstance(step, dict) and step.get("step") in LOCAL_FIT_ORDER:
        count = len(step["regions"])
        what = "plane" if step["step"] == LOCAL_PLANE else "2nd-order fit"
        return f"local {what} subtracted ({count} area{'s' if count > 1 else ''})"
    if isinstance(step, dict) and step.get("step") in (FLATTEN_SIMPLE, FLATTEN_PLUS):
        return flatten_step_text(step)
    if isinstance(step, dict) and step.get("step") == EQUALIZE_RANGE and "sigma" in step:
        return f"equalized (default: mean ± {float(step['sigma']):g} σ)"
    if isinstance(step, dict) and step.get("step") == EQUALIZE_RANGE:
        from ..core.units import format_quantity  # here: keeps this module free of start-up imports
        low, high = sorted((float(step["low"]), float(step["high"])))
        unit = step.get("unit", "")
        return f"equalized (range {format_quantity(low, unit, 4)} … {format_quantity(high, unit, 4)})"
    if isinstance(step, dict) and step.get("step") == GAUSSIAN_SMOOTH:
        return gaussian_smooth_text(step)
    if isinstance(step, dict) and step.get("step") == CONVOLUTION:
        return convolution_text(step)
    if isinstance(step, dict) and step.get("step") == REMOVE_LINES:
        return remove_lines_text(step)
    if isinstance(step, dict) and step.get("step") in _NEW_STEP_TEXTS:
        return _NEW_STEP_TEXTS[step["step"]](step)
    return derivative_advanced_text(step) if isinstance(step, dict) else IMAGE_STEPS[step]


def _odd_size(value) -> bool:
    return int(value) >= 3 and int(value) % 2 == 1


# The steps of Remove Scars, Remove Spots, Nonlinear filters, the masks and the terrace fit: whether a step is
# well formed, and its text.
_NEW_STEP_CHECKS = {
    REMOVE_SCARS: lambda s: (math.isfinite(float(s.get("threshold", 3.0))) and float(s.get("threshold", 3.0)) > 0
                             and int(s.get("min_length", 16)) >= 1 and int(s.get("max_width", 4)) >= 1
                             and s.get("kind", "both") in SCAR_KINDS),
    REMOVE_SPOTS: lambda s: (isinstance(s["regions"], list) and bool(s["regions"])
                             and all(len(r) >= 4 for r in s["regions"])),
    RANK_FILTER: lambda s: s.get("filter", "median") in RANK_FILTERS and _odd_size(s.get("size", 3)),
    FILL_MASK: lambda s: isinstance(s["mask"], str) and len(s["shape"]) == 2,
    MASK_LEVEL: lambda s: isinstance(s["mask"], str) and len(s["shape"]) == 2 and int(s.get("order", 1)) in (1, 2),
    TERRACE_LEVEL: lambda s: 0 <= int(s.get("degree", 1)) <= 3 and s.get("mode", "step") in TERRACE_MODES,
    POLY_FIT: lambda s: poly_fit_order(s["order"]) >= 1,
    LOCAL_POLY_FIT: lambda s: (poly_fit_order(s["order"]) >= 1 and isinstance(s["regions"], list)
                               and bool(s["regions"]) and all(len(r) == 4 for r in s["regions"])),
    EDIT_VALUES: lambda s: (len(s["shape"]) == 2 and isinstance(s["values"], list) and bool(s["values"])
                            and all(len(v) == 3 and 0 <= int(v[0]) < int(s["shape"][0])
                                    and 0 <= int(v[1]) < int(s["shape"][1]) for v in s["values"])),
}
_NEW_STEP_TEXTS = {REMOVE_SCARS: scars_text, REMOVE_SPOTS: spots_text, RANK_FILTER: rank_filter_text,
                   FILL_MASK: fill_mask_text, MASK_LEVEL: mask_level_text, TERRACE_LEVEL: terrace_text,
                   POLY_FIT: poly_fit_text, LOCAL_POLY_FIT: poly_fit_text, EDIT_VALUES: edit_values_text}


def _hashable(value):
    return tuple(_hashable(v) for v in value) if isinstance(value, (list, tuple)) else value


def history_key(steps: list) -> tuple:
    """A processing history as a hashable value (for caches)."""
    return tuple(tuple((key, _hashable(value)) for key, value in sorted(step.items())) if isinstance(step, dict)
                 else step for step in steps)


def apply_history(z: np.ndarray, steps: list) -> np.ndarray:
    """``z`` processed by ``steps`` (keys of :data:`IMAGE_STEPS`, or steps with settings such as
    Derivative advanced or Local plane) in the given order; a step may appear several times (e.g.
    two planes).  Raises ValueError for an impossible step (e.g. a derivative interval longer than
    the image)."""
    for step in steps:
        kind = step.get("step") if isinstance(step, dict) else step
        if kind in LOCAL_FIT_ORDER:
            z = local_fit(z, step["regions"], LOCAL_FIT_ORDER[kind])
        elif kind == POLY_FIT:
            z = subtract_surface(z, None, poly_fit_order(step["order"]))
        elif kind == LOCAL_POLY_FIT:
            z = local_fit(z, step["regions"], poly_fit_order(step["order"]))
        elif kind == FLATTEN_SIMPLE:
            z = flatten_simple(z, step.get("subtract", "offset"), step.get("direction", "rows"),
                               float(step.get("trim", FLATTEN_TRIM)))
        elif kind == FLATTEN_PLUS:
            z = flatten_plus(z, step.get("subtract", "offset"), step.get("substrate", FLATTEN_PLUS_SUBSTRATE),
                             step.get("regions", []))
        elif kind == EQUALIZE_RANGE and "sigma" in step:
            z = default_equalize(z, float(step["sigma"]))
        elif kind == EQUALIZE_RANGE:
            z = equalize_range(z, step["low"], step["high"])
        elif kind == GAUSSIAN_SMOOTH:
            z = gaussian_smooth(z, step["x"], step["y"])
        elif kind == CONVOLUTION:
            z = convolve_matrix(z, step["matrix"])
        elif kind == REMOVE_LINES:
            z = remove_lines(z, step["removals"])
        elif kind == REMOVE_SCARS:
            z = remove_scars(z, float(step.get("threshold", 3.0)), int(step.get("min_length", 16)),
                             int(step.get("max_width", 4)), step.get("kind", "both"))
        elif kind == REMOVE_SPOTS:
            z = remove_spots(z, step["regions"])
        elif kind == RANK_FILTER:
            z = rank_filter(z, step.get("filter", "median"), int(step.get("size", 3)))
        elif kind == FILL_MASK:
            from .defects import fill_laplace

            z = fill_laplace(z, step_mask(step, np.shape(z)))
        elif kind == MASK_LEVEL:
            z = subtract_surface(z, ~step_mask(step, np.shape(z)), int(step.get("order", 1)))
        elif kind == EDIT_VALUES:
            z = edit_values(z, step["shape"], step["values"])
        elif kind == TERRACE_LEVEL:
            z = terrace_level(z, int(step.get("degree", 1)), float(step.get("threshold", 5.0)),
                              int(step.get("min_area", 50)), int(step.get("grow", 1)), step.get("mode", "step"),
                              float(step.get("expected", 0.0)))
        elif isinstance(step, dict):
            z = derivative_advanced(z, step.get("interval", "auto"), step.get("value", 0.0),
                                    step.get("model", "linear"), step.get("direction", "x"))
        else:
            z = _STEP_FUNCTIONS[step](z)
    return z


def apply_steps(z: np.ndarray, options: dict[str, bool]) -> np.ndarray:
    """``z`` with the steps of the options ticked in ``options`` (data browser) applied."""
    return apply_history(z, steps_from_options(options))


def robust_levels(z: np.ndarray, low: float = 0.5, high: float = 99.5) -> tuple[float, float]:
    """Colour-scale limits ignoring the most extreme values (percentiles)."""
    finite = np.asarray(z, dtype=float)
    finite = finite[np.isfinite(finite)]
    if finite.size == 0:
        return 0.0, 1.0
    lo, hi = np.percentile(finite, [low, high])
    if hi <= lo:
        lo, hi = float(finite.min()), float(finite.max())
    if hi <= lo:
        hi = lo + 1.0
    return float(lo), float(hi)


def data_levels(z: np.ndarray) -> tuple[float, float]:
    """Colour-scale limits: the lowest and highest value (NaN and ±inf ignored)."""
    finite = np.asarray(z, dtype=float)
    if finite.size == 0:
        return 0.0, 1.0
    lo, hi = float(np.min(finite)), float(np.max(finite))  # (no copy: millions of points in a transform)
    if not (math.isfinite(lo) and math.isfinite(hi)):  # NaN or ±inf somewhere: the finite values only
        finite = finite[np.isfinite(finite)]
        if finite.size == 0:
            return 0.0, 1.0
        lo, hi = float(finite.min()), float(finite.max())
    if hi <= lo:  # a flat image: a small range around its value
        half = abs(lo) * 1e-6 or 0.5
        lo, hi = lo - half, hi + half
    return lo, hi


def _cubic_axis(z: np.ndarray, factor: int, axis: int) -> np.ndarray:
    """``z`` resampled ``factor`` times more finely along ``axis`` (cubic convolution, Keys a = -0.5)."""
    n = z.shape[axis]
    x = np.clip((np.arange(n * factor) + 0.5) / factor - 0.5, 0.0, n - 1.0)  # new pixel centres
    i = np.floor(x).astype(int)
    t = x - i
    weights = np.stack([((-0.5 * t + 1.0) * t - 0.5) * t,              # neighbour i - 1
                        (1.5 * t - 2.5) * t * t + 1.0,                 # i
                        ((-1.5 * t + 2.0) * t + 0.5) * t,              # i + 1
                        (0.5 * t - 0.5) * t * t])                      # i + 2
    out = 0.0
    for k, offset in enumerate((-1, 0, 1, 2)):
        taken = np.take(z, np.clip(i + offset, 0, n - 1), axis=axis)
        shape = [1] * z.ndim
        shape[axis] = len(x)
        out = out + taken * weights[k].reshape(shape)
    return out


def cubic_upsample(z: np.ndarray, factor: int) -> np.ndarray:
    """``z`` with ``factor`` × ``factor`` smaller pixels, interpolated with cubic splines
    (cubic convolution; NaN spreads to the neighbouring new pixels)."""
    z = np.asarray(z, dtype=float)
    if factor <= 1:
        return z.copy()
    return _cubic_axis(_cubic_axis(z, factor, 0), factor, 1)


def downsample(z: np.ndarray, max_size: int) -> np.ndarray:
    """Average blocks of pixels so that no side exceeds ``max_size`` (NaN ignored)."""
    z = np.asarray(z, dtype=float)
    step = max(1, math.ceil(max(z.shape) / max_size))
    if step == 1:
        return z
    rows, cols = (z.shape[0] // step) * step, (z.shape[1] // step) * step
    if rows == 0 or cols == 0:  # e.g. a single line: plain striding
        return z[::step, ::step]
    blocks = z[:rows, :cols].reshape(rows // step, step, cols // step, step)
    ok = np.isfinite(blocks)
    total = np.where(ok, blocks, 0.0).sum(axis=(1, 3))
    count = ok.sum(axis=(1, 3))
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(count > 0, total / count, np.nan)
