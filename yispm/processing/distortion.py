# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Corrections of the global distortions of an image (Image tool bar ▸ Distortion), no GUI code.

Each correction is a map from the pixels of the corrected image to places (fractional pixels) of the measured one,
where the image is read by interpolation (:func:`resample`):

* :func:`scan_drift` / :func:`shift_rows` — drift along the fast scan axis: the shift between scan lines found by
  correlating each line with the lines after it, integrated into the drift of every line, smoothed; each line moved
  back by its drift;
* :func:`affine_matrix`, :func:`affine_correct` — affine distortion: the linear map that brings the measured lattice
  vectors (:func:`lattice_vectors`, from the Bragg peaks) onto those of the lattice wanted (:func:`target_vectors`);
* :func:`homography`, :func:`perspective_correct` — perspective (projective) distortion: the quadrilateral of four points
  brought onto a rectangle;
* :func:`polynomial_distort` — any smooth distortion given by two polynomials (up to the third degree) of the coordinates;
* :func:`straighten` — the image along a curved path (a spline through points), straightened into a band;
* :func:`rotation_corrections` — the rotation that brings the main directions of the image (of its slopes, for a
  symmetry of 2, 3, 4 or 6) onto the axes;
* :func:`random_displacement`, :func:`torn_lines`, :func:`displace` — a displacement field applied (random, torn scan
  lines, or given by images: e.g. one measured, with factor −1 to undo it).
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np

EXTERIORS = {"nan": "No data", "border": "Nearest edge value", "mirror": "Mirrored"}
INTERPOLATIONS = {1: "Linear", 3: "Cubic"}


# --------------------------------------------------------------------- reading the image
def resample(z: np.ndarray, rows: np.ndarray, cols: np.ndarray, exterior: str = "nan", order: int = 1) -> np.ndarray:
    """``z`` at the fractional pixel places (``rows``, ``cols``; row 0 at the top) by interpolation of ``order`` (1:
    linear, 3: cubic).  Outside the image (``exterior``): no data (NaN), the nearest edge value, or the image mirrored at
    its edges.  A place next to a pixel without data has none either."""
    from scipy import ndimage

    z = np.asarray(z, dtype=float)
    rows, cols = np.asarray(rows, dtype=float), np.asarray(cols, dtype=float)
    finite = np.isfinite(z)
    filled = np.where(finite, z, float(np.mean(z[finite])) if finite.any() else 0.0)
    mode = {"nan": "nearest", "border": "nearest", "mirror": "mirror"}[exterior]
    values = ndimage.map_coordinates(filled, [rows, cols], order=order, mode=mode, prefilter=order > 1)
    if not finite.all():
        weight = ndimage.map_coordinates(finite.astype(float), [rows, cols], order=1, mode=mode)
        values = np.where(weight > 0.999, values, np.nan)
    if exterior == "nan":
        n_rows, n_cols = z.shape
        outside = (rows < -0.5) | (rows > n_rows - 0.5) | (cols < -0.5) | (cols > n_cols - 0.5)
        values = np.where(outside, np.nan, values)
    return values


def _centred_grid(shape: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    """(x, y) of every pixel from the image's centre, in pixels, x to the right and y upwards."""
    rows, cols = shape
    row, col = np.indices(shape, dtype=float)
    return col - (cols - 1) / 2, (rows - 1) / 2 - row


# ------------------------------------------------------------------------------- drift
@dataclasses.dataclass
class Drift:
    """The drift found along the fast scan axis (:func:`scan_drift`): pixels each line is displaced by (relative to
    the mean), measured and smoothed, and how well each line matched its neighbours (0 … 1)."""

    measured: np.ndarray
    smoothed: np.ndarray
    match: np.ndarray


def _line_shifts(z: np.ndarray, gap: int, largest: int) -> tuple[np.ndarray, np.ndarray]:
    """For every line i: the shift s (pixels, sub-pixel) that lays line i + ``gap`` best on line i — line_{i+gap}(x + s)
    ≈ line_i(x) — within ±``largest``, and the correlation coefficient there (lines normalised: mean 0, RMS 1)."""
    lines = z[:-gap], z[gap:]
    n = z.shape[1]
    size = 1 << int(math.ceil(math.log2(2 * n)))  # (zero-padded: no wrap-around)
    first, second = np.fft.rfft(lines[0], size, axis=1), np.fft.rfft(lines[1], size, axis=1)
    products = np.fft.irfft(np.conj(first) * second, size, axis=1)
    shifts = np.arange(-largest, largest + 1)
    correlation = products[:, shifts % size] / (n - np.abs(shifts))[None, :]
    # (a periodic image matches as well one period away: of the peaks — local maxima — matching within 5 % of the best,
    # the one nearest 0: the drift between nearby lines is small)
    padded = np.pad(correlation, ((0, 0), (1, 1)), constant_values=-np.inf)
    peak = (correlation >= padded[:, :-2]) & (correlation >= padded[:, 2:])
    top = correlation.max(axis=1, keepdims=True)
    good = peak & (correlation >= top - 0.05 * np.abs(top))
    best = np.argmin(np.where(good, np.abs(shifts)[None, :], shifts.size + 1), axis=1)
    score = correlation[np.arange(correlation.shape[0]), best]
    refined = shifts[best].astype(float)
    inner = (best > 0) & (best < shifts.size - 1)
    rows = np.flatnonzero(inner)
    left, middle, right = (correlation[rows, best[rows] + d] for d in (-1, 0, 1))
    bend = left - 2 * middle + right
    with np.errstate(invalid="ignore", divide="ignore"):
        offset = np.where(bend < 0, 0.5 * (left - right) / bend, 0.0)
    refined[rows] += np.clip(offset, -0.5, 0.5)
    return refined, score


def scan_drift(z: np.ndarray, search: int = 12, largest: int | None = None, degree: int = 3,
               keep_linear: bool = False, threshold: float = 0.5) -> Drift:
    """The drift of the image ``z`` along its fast scan axis (along the lines, row 0 the first scanned).

    Each line i is correlated with the next ``search`` lines (normalised lines; shifts within ±``largest`` pixels,
    default 1/32 of the width, at least 3): s_ik is the shift laying line i + k onto line i — of the shifts matching
    within 5 % of the best, the nearest to 0 (a periodic image matches as well one period away) —, c_ik its correlation
    coefficient.
    The drift rate at line i is the weighted least-squares slope through 0 of s_ik against k, the weights
    w_ik = max(c_ik − ``threshold``, 0) (lines that do not look alike count for nothing); a line with no weight takes the
    rate of the lines around it.  The drift of line i is the sum of the rates of the lines before it (the mean over
    the lines subtracted), then smoothed by a polynomial of ``degree`` in the line number (0: as measured);
    ``keep_linear``: its straight-line part left in (a steady drift — a skew of the image — not corrected)."""
    z = np.asarray(z, dtype=float)
    rows, cols = z.shape
    if rows < 3 or cols < 8:
        raise ValueError("Drift compensation needs an image of at least 3 lines of 8 points")
    largest = max(1, min(int(largest) if largest else max(3, cols // 32), cols // 2))
    finite = np.isfinite(z)
    lines = np.where(finite, z, 0.0)
    count = np.maximum(finite.sum(axis=1, keepdims=True), 1)
    lines = np.where(finite, lines - lines.sum(axis=1, keepdims=True) / count, 0.0)
    rms = np.sqrt((lines * lines).sum(axis=1, keepdims=True) / count)
    lines = np.where(rms > 0, lines / np.where(rms > 0, rms, 1.0), 0.0)
    from scipy.sparse import coo_matrix
    from scipy.sparse.linalg import lsqr

    search = max(1, min(int(search), rows - 1))
    starts, ends, values, weights = [], [], [], []
    best_match = np.zeros(rows)
    for k in range(1, search + 1):
        shifts, score = _line_shifts(lines, k, largest)
        best_match[:rows - k] = np.maximum(best_match[:rows - k], score)
        best_match[k:] = np.maximum(best_match[k:], score)
        weight = np.maximum(score - threshold, 0.0)
        use = weight > 0
        first = np.flatnonzero(use)
        starts.append(first)
        ends.append(first + k)
        values.append(shifts[use])
        weights.append(weight[use])
    starts, ends = np.concatenate(starts), np.concatenate(ends)
    values, weights = np.concatenate(values), np.concatenate(weights)
    if not values.size:
        raise ValueError("The lines do not look alike enough to find a drift (lower the match needed)")
    # every pair: √w·(t_end − t_start) = √w·s; one more equation: Σ t = 0 (the drift's mean, not measurable, 0); lines
    # that no pair reaches are tied weakly to their neighbours (t_i − t_{i+1} = 0) so that the system stays solvable
    root = np.sqrt(weights)
    count = values.size
    tie = 1e-3 * float(root.mean())
    index = np.arange(rows - 1)
    row_ids = np.concatenate([np.arange(count), np.arange(count), np.full(rows, count),
                              count + 1 + index, count + 1 + index])
    col_ids = np.concatenate([ends, starts, np.arange(rows), index, index + 1])
    data = np.concatenate([root, -root, np.ones(rows), np.full(rows - 1, tie), np.full(rows - 1, -tie)])
    system = coo_matrix((data, (row_ids, col_ids)), shape=(count + rows, rows)).tocsr()
    rhs = np.concatenate([root * values, [0.0], np.zeros(rows - 1)])
    measured = lsqr(system, rhs, atol=1e-12, btol=1e-12, iter_lim=20 * rows)[0]
    measured -= measured.mean()
    smoothed = measured.copy()
    index = np.arange(rows)
    if degree > 0:
        t = (index - (rows - 1) / 2) / max((rows - 1) / 2, 1)
        smoothed = np.polyval(np.polyfit(t, measured, min(int(degree), rows - 1)), t)
    if keep_linear:
        t = index - (rows - 1) / 2
        slope, intercept = np.polyfit(t, smoothed, 1)
        smoothed = smoothed - (slope * t + intercept)
    return Drift(measured=measured, smoothed=smoothed, match=np.clip(best_match, 0.0, 1.0))


def shift_rows(z: np.ndarray, drift: np.ndarray, exterior: str = "border", order: int = 1) -> np.ndarray:
    """Every line i of ``z`` moved back by its drift: corrected_i(x) = z_i(x + drift_i)."""
    z = np.asarray(z, dtype=float)
    row, col = np.indices(z.shape, dtype=float)
    return resample(z, row, col + np.asarray(drift, dtype=float)[:, None], exterior, order)


# ------------------------------------------------------------------------------ affine
def lattice_vectors(peaks, shape: tuple[int, int], pixel: tuple[float, float]) -> tuple[np.ndarray, np.ndarray]:
    """The two real-space lattice vectors (physical, x to the right, y upwards) of two Bragg peaks (kx, ky transform
    pixels from q = 0, ky downwards): with b_j the peaks' wave vectors, a_i·b_j = 2π δ_ij."""
    rows, cols = shape
    b = np.array([[2 * math.pi * p[0] / (cols * pixel[1]), -2 * math.pi * p[1] / (rows * pixel[0])] for p in peaks[:2]])
    if abs(np.linalg.det(b)) < 1e-12 * max(float(np.abs(b).max()) ** 2, 1e-300):
        raise ValueError("The two Bragg peaks are along one direction: no lattice")
    a = 2 * math.pi * np.linalg.inv(b).T
    return oriented_pair(a[0], a[1])


def oriented_pair(a1: np.ndarray, a2: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Two lattice vectors in a fixed order (any lattice vector ±a is as good): first the one nearest the x axis,
    pointing right; the second counter-clockwise from it (by less than 180°)."""
    vectors = [np.asarray(a1, dtype=float), np.asarray(a2, dtype=float)]

    def off_axis(v: np.ndarray) -> float:
        angle = math.degrees(math.atan2(v[1], v[0])) % 180.0
        return min(angle, 180.0 - angle)

    first, second = sorted(vectors, key=off_axis)
    if first[0] < 0 or (first[0] == 0 and first[1] < 0):
        first = -first
    if first[0] * second[1] - first[1] * second[0] < 0:
        second = -second
    return first, second


def vector_text(vector: np.ndarray) -> tuple[float, float]:
    """(length, angle in degrees counter-clockwise from x) of a vector."""
    return float(np.hypot(*vector)), math.degrees(math.atan2(vector[1], vector[0]))


def target_vectors(kind: str, a: float, angle: float, b: float = 0.0, gamma: float = 90.0
                   ) -> tuple[np.ndarray, np.ndarray]:
    """The two lattice vectors wanted: ``a`` at ``angle`` degrees, the second ``b`` (0: as long as a) at ``gamma``
    degrees from it — "square": b = a, γ = 90°; "hexagonal": b = a, γ as given (60° or 120°)."""
    if kind == "square":
        b, gamma = a, 90.0
    elif kind == "hexagonal":
        b = a
    b = b or a
    first = a * np.array([math.cos(math.radians(angle)), math.sin(math.radians(angle))])
    second = b * np.array([math.cos(math.radians(angle + gamma)), math.sin(math.radians(angle + gamma))])
    return first, second


def affine_matrix(measured: tuple[np.ndarray, np.ndarray], target: tuple[np.ndarray, np.ndarray],
                  keep_area: bool = False) -> np.ndarray:
    """The 2 × 2 matrix M with M·a_i = b_i (a: measured vectors, b: wanted); ``keep_area``: scaled to determinant ±1
    (only the shape corrected, not the size)."""
    a = np.column_stack(measured)
    b = np.column_stack(target)
    if abs(np.linalg.det(a)) <= 0:
        raise ValueError("The measured vectors are along one direction")
    m = b @ np.linalg.inv(a)
    if keep_area:
        m = m / math.sqrt(abs(np.linalg.det(m)))
    return m


def affine_correct(z: np.ndarray, matrix: np.ndarray, pixel: tuple[float, float], exterior: str = "nan",
                   order: int = 1) -> np.ndarray:
    """``z`` mapped by the affine ``matrix`` (physical coordinates about the image's centre): the corrected image at p
    is the measured one at M⁻¹·p, on the same pixels."""
    z = np.asarray(z, dtype=float)
    x, y = _centred_grid(z.shape)
    px, py = x * pixel[1], y * pixel[0]
    inverse = np.linalg.inv(matrix)
    sx = inverse[0, 0] * px + inverse[0, 1] * py
    sy = inverse[1, 0] * px + inverse[1, 1] * py
    rows, cols = z.shape
    return resample(z, (rows - 1) / 2 - sy / pixel[0], sx / pixel[1] + (cols - 1) / 2, exterior, order)


# ------------------------------------------------------------------------- perspective
def homography(source, target) -> np.ndarray:
    """The 3 × 3 projective map H (H[2, 2] = 1) taking the four points ``source`` [(x, y)…] to ``target``:
    (x', y', 1) ∝ H·(x, y, 1), from the 8 linear equations of the four pairs."""
    rows = []
    rhs = []
    for (x, y), (u, v) in zip(source, target):
        rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        rows.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        rhs += [u, v]
    try:
        h = np.linalg.solve(np.array(rows, dtype=float), np.array(rhs, dtype=float))
    except np.linalg.LinAlgError:
        raise ValueError("Three of the four points are on one line: no perspective") from None
    return np.append(h, 1.0).reshape(3, 3)


def perspective_correct(z: np.ndarray, corners, shape: tuple[int, int], exterior: str = "nan",
                        order: int = 1) -> np.ndarray:
    """The quadrilateral of ``corners`` [(row, col)…: top left, top right, bottom right, bottom left] of ``z`` brought
    onto a rectangle of ``shape`` (rows, cols): each pixel of it read at the place the projective map puts it."""
    rows, cols = int(shape[0]), int(shape[1])
    if rows < 2 or cols < 2:
        raise ValueError("The corrected image needs at least 2 × 2 pixels")
    rectangle = [(-0.5, -0.5), (cols - 0.5, -0.5), (cols - 0.5, rows - 0.5), (-0.5, rows - 0.5)]  # (x = col, y = row)
    quad = [(float(c[1]), float(c[0])) for c in corners]
    h = homography(rectangle, quad)
    r, c = np.indices((rows, cols), dtype=float)
    w = h[2, 0] * c + h[2, 1] * r + h[2, 2]
    sx = (h[0, 0] * c + h[0, 1] * r + h[0, 2]) / w
    sy = (h[1, 0] * c + h[1, 1] * r + h[1, 2]) / w
    return resample(np.asarray(z, dtype=float), sy, sx, exterior, order)


def quad_size(corners) -> tuple[float, float]:
    """(height, width) in pixels of a quadrilateral [(row, col)…: TL, TR, BR, BL]: the mean of its opposite sides."""
    p = [np.array(c, dtype=float) for c in corners]
    width = 0.5 * (np.hypot(*(p[1] - p[0])) + np.hypot(*(p[2] - p[3])))
    height = 0.5 * (np.hypot(*(p[3] - p[0])) + np.hypot(*(p[2] - p[1])))
    return float(height), float(width)


# -------------------------------------------------------------------------- polynomial
POLY_TERMS = [(i, d - i) for d in range(4) for i in range(d, -1, -1)]  # (power of u, power of v), degree 0 … 3


def term_text(term: tuple[int, int]) -> str:
    """"1", "u", "v", "u²", "u·v"… of a term."""
    powers = {1: "", 2: "²", 3: "³"}
    parts = [f"{name}{powers[p]}" for name, p in (("u", term[0]), ("v", term[1])) if p]
    return "·".join(parts) or "1"


def identity_coefficients() -> tuple[dict, dict]:
    """The coefficients of no distortion: u_s = u, v_s = v."""
    return {(1, 0): 1.0}, {(0, 1): 1.0}


def polynomial_distort(z: np.ndarray, x_coefficients: dict, y_coefficients: dict, exterior: str = "nan",
                       order: int = 1) -> np.ndarray:
    """``z`` distorted by two polynomials: with u, v the coordinates of a pixel of the result (−1 … 1 across the image,
    u to the right and v upwards), it is read at u_s = Σ a_ij u^i v^j, v_s = Σ b_ij u^i v^j (the terms of
    :data:`POLY_TERMS`, coefficients ``x_coefficients`` a and ``y_coefficients`` b; u_s = u, v_s = v: unchanged)."""
    z = np.asarray(z, dtype=float)
    rows, cols = z.shape
    x, y = _centred_grid(z.shape)
    half_x, half_y = max((cols - 1) / 2, 0.5), max((rows - 1) / 2, 0.5)
    u, v = x / half_x, y / half_y
    us = sum(float(a) * u ** i * v ** j for (i, j), a in x_coefficients.items() if a)
    vs = sum(float(b) * u ** i * v ** j for (i, j), b in y_coefficients.items() if b)
    us = np.broadcast_to(np.asarray(us, dtype=float), z.shape)
    vs = np.broadcast_to(np.asarray(vs, dtype=float), z.shape)
    return resample(z, (rows - 1) / 2 - vs * half_y, us * half_x + (cols - 1) / 2, exterior, order)


# ------------------------------------------------------------------------- straighten
def path_points(points, closed: bool = False, step: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
    """Points about ``step`` pixels apart along the smooth curve through ``points`` [(row, col)…] (a cubic spline in the
    distance along the polygon; ``closed``: periodic, back to the first point), with the unit tangent at each:
    ((n, 2) places, (n, 2) tangents), as (row, col)."""
    from scipy.interpolate import CubicSpline

    p = np.asarray(points, dtype=float)
    if len(p) < 2:
        raise ValueError("The path needs at least two points")
    if closed:
        if len(p) < 3:
            raise ValueError("A closed path needs at least three points")
        p = np.vstack([p, p[:1]])
    keep = np.concatenate([[True], np.hypot(*np.diff(p, axis=0).T) > 1e-9])
    p = p[keep]
    if len(p) < 2:
        raise ValueError("The points of the path are all at one place")
    s = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
    spline = CubicSpline(s, p, bc_type="periodic" if closed and len(p) > 3 else "natural")
    fine = np.linspace(0.0, s[-1], max(int(s[-1] * 8), 16))
    curve = spline(fine)
    length = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(curve, axis=0).T))])
    count = max(2, int(round(length[-1] / step)) + 1)
    at = np.interp(np.linspace(0.0, length[-1], count), length, fine)
    places = spline(at)
    tangents = spline(at, 1)
    norms = np.hypot(*tangents.T)
    tangents = tangents / np.where(norms > 0, norms, 1.0)[:, None]
    return places, tangents


def straighten(z: np.ndarray, points, thickness: int, closed: bool = False, exterior: str = "nan",
               order: int = 1) -> np.ndarray:
    """The band of ``thickness`` pixels across the smooth path through ``points`` straightened: one column per pixel
    along the path, its rows across it (row 0 on the path's left side, looking along it)."""
    places, tangents = path_points(points, closed)
    width = max(1, int(thickness))
    across = np.arange(width, dtype=float) - (width - 1) / 2
    # (the left of the path, looking along it, with rows downwards: the tangent (dr, dc) turned by +90° on screen)
    normal = np.column_stack([-tangents[:, 1], tangents[:, 0]])
    rows = places[None, :, 0] - across[:, None] * normal[None, :, 0]
    cols = places[None, :, 1] - across[:, None] * normal[None, :, 1]
    return resample(np.asarray(z, dtype=float), rows, cols, exterior, order)


# ---------------------------------------------------------------------------- unrotate
SYMMETRIES = {2: "2-fold (parallel lines)", 3: "3-fold (triangular)", 4: "4-fold (square)", 6: "6-fold (hexagonal)"}
_TARGET_PERIOD = {2: 90.0, 3: 60.0, 4: 90.0, 6: 60.0}  # degrees between the directions the main ones may lie along


@dataclasses.dataclass
class RotationCorrection:
    """The rotation found for one symmetry (:func:`rotation_corrections`)."""

    order: int
    angle: float      # degrees to rotate the image by (counter-clockwise > 0)
    strength: float   # |⟨w e^{i m θ}⟩| / ⟨w⟩: how strongly the slopes have that symmetry (0 … 1)


def rotation_corrections(z: np.ndarray, pixel: tuple[float, float] = (1.0, 1.0)
                         ) -> tuple[dict[int, RotationCorrection], int]:
    """The rotation that brings the main directions of the image onto the axes, for each symmetry of
    :data:`SYMMETRIES`, and the symmetry the image shows most.  The directions are those of its slopes, taken from its
    Fourier transform (exact derivatives; the image less its plane, Hann window against the edges' streaks): each wave
    vector k at the angle θ (physical, y upwards) weighs w = |k|²·|F(k)|² — the energy of the slopes along it.  For an
    m-fold symmetry the mean c_m = Σ w e^{i m θ} / Σ w gives the main direction φ = arg(c_m)/m, and the rotation −φ,
    reduced to the nearest multiple of 90° (m = 2, 4) or 60° (m = 3, 6).  The symmetry shown most: the largest |c_m|."""
    from .qpi import prepared_map
    from .fourier2d import window_array

    z = np.asarray(z, dtype=float)
    data = prepared_map(z, "plane", "none")
    rows, cols = data.shape
    spectrum = np.abs(np.fft.fft2(data * window_array(data.shape, "hann1"))) ** 2
    kx = 2 * math.pi * np.fft.fftfreq(cols, pixel[1])[None, :]
    ky = -2 * math.pi * np.fft.fftfreq(rows, pixel[0])[:, None]  # (rows downwards: y upwards)
    kx, ky = np.broadcast_arrays(kx, ky)
    weight = ((kx * kx + ky * ky) * spectrum).ravel()
    if not weight.size or weight.sum() <= 0:
        raise ValueError("The image has no slopes: no direction to find")
    theta = np.arctan2(ky, kx).ravel()
    results = {}
    for m in SYMMETRIES:
        mean = np.sum(weight * np.exp(1j * m * theta)) / weight.sum()
        phi = math.degrees(np.angle(mean)) / m
        period = _TARGET_PERIOD[m]
        reduced = (phi + period / 2) % period - period / 2
        results[m] = RotationCorrection(order=m, angle=-reduced + 0.0, strength=float(abs(mean)))
    best = max(results, key=lambda m: results[m].strength)
    return results, best


# ------------------------------------------------------------------- displacement field
DISPLACEMENTS = {"random_lines": "Random, along the scan lines", "random_2d": "Random, two-dimensional",
                 "tear": "Torn scan lines", "images": "From images (X and Y displacement)"}


def _smooth_noise(shape: tuple[int, int], scale: float, rng: np.random.Generator, axes: tuple[int, ...]) -> np.ndarray:
    """White noise smoothed by a Gaussian of ``scale`` pixels along ``axes``, scaled to RMS 1."""
    from scipy import ndimage

    noise = rng.normal(size=shape)
    sigma = [scale if axis in axes else 0.0 for axis in range(2)]
    smooth = ndimage.gaussian_filter(noise, sigma, mode="wrap")
    rms = float(np.sqrt(np.mean(smooth * smooth)))
    return smooth / rms if rms > 0 else smooth


def random_displacement(shape: tuple[int, int], amplitude: float, scale: float, two_d: bool,
                        seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """A random displacement field (ux, uy) in pixels, RMS ``amplitude``, varying smoothly over ``scale`` pixels: along
    the scan lines only (``two_d`` False: each line moved along itself, independently of the others — as an unsteady
    fast scan) or in both directions (both components)."""
    rng = np.random.default_rng(int(seed))
    if two_d:
        return (amplitude * _smooth_noise(shape, scale, rng, (0, 1)),
                amplitude * _smooth_noise(shape, scale, rng, (0, 1)))
    return amplitude * _smooth_noise(shape, scale, rng, (1,)), np.zeros(shape)


def torn_lines(shape: tuple[int, int], density: float, amplitude: float, seed: int = 0) -> np.ndarray:
    """X displacement (pixels) of torn scan lines: along each line, jumps at random places (``density`` per pixel),
    each a random shift (RMS ``amplitude``) kept to the end of the line."""
    rng = np.random.default_rng(int(seed))
    jumps = (rng.random(shape) < density) * rng.normal(0.0, amplitude, shape)
    return np.cumsum(jumps, axis=1)


def displace(z: np.ndarray, ux: np.ndarray, uy: np.ndarray, exterior: str = "border", order: int = 1) -> np.ndarray:
    """``z`` with its content moved by the displacement field (``ux`` to the right, ``uy`` upwards, pixels): the result
    at p is the image at p − u."""
    z = np.asarray(z, dtype=float)
    row, col = np.indices(z.shape, dtype=float)
    return resample(z, row + np.asarray(uy, dtype=float), col - np.asarray(ux, dtype=float), exterior, order)
