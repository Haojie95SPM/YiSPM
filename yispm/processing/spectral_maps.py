# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Maps made of the spectra of a grid spectroscopy (Advanced process ▸ Spectroscopic maps), no GUI code.

* **Fit maps** (:func:`fit_grid`): every spectrum of a grid fitted with the settings of a fit window (its function —
  a superconducting gap, a Kondo resonance, any nonlinear or custom defined function —, range, fixed parameters,
  bounds, fit control); the points visited row by row, back and forth (each next to the one before, :func:`snake`), so
  that each fit may start from its neighbour's result (continuation) — or from the fit window's values, or from
  starting values found from each spectrum.  Each parameter's map with its error, R², reduced χ² and whether the fit
  converged.  Spectra may first be averaged k × k (:func:`binned`): less noise, k² fewer fits.
* **Feature and integral maps** (:func:`feature_maps`): what is measured on every spectrum within an energy range —
  a **peak** or a **dip** (its energy refined by a parabola, its value, its prominence above / below the straight line
  joining the ends of the range, its full width at half prominence, its area above / below that line; no value when
  the highest / lowest point is at an end of the range: no peak inside), the **integral** (spectral weight), the
  **mean**, or the **value at an energy** (e.g. the zero-bias conductance).
* **Setpoint-free ratio maps** (:func:`ratio_stack`; Y. Kohsaka et al., Science 315, 1380 (2007)): a map of dI/dV
  measured with the feedback loop opened at a setpoint (V_s, I_s) is g(r, E) = [e·I_s / ∫₀^{eV_s} N(r, ε) dε]·N(r, E):
  the unknown factor in front changes from point to point (the setpoint effect) but cancels in the ratio
  **Z(r, E) = g(r, +E) / g(r, −E)**, likewise in **R(r, E) = I(r, +E) / |I(r, −E)|** — stacks against E > 0, −E
  interpolated between the energies measured when they are not symmetric.
* **Radial average** (:func:`radial_profile`, :func:`radial_stack`): the mean (and spread) of a map at each distance
  from one or several centres — a vortex, an impurity —, the centres optionally moved to the nearest maximum or
  minimum (:func:`refine_centre`); of a grid at every energy (an r–E map); the profile of a vortex core fitted
  (:func:`fit_core`): f∞ + A·(1 − tanh(r/ξ)), f∞ + A·e^{−r/ξ} or f∞ + A·e^{−r²/2ξ²}.

Conventions: grids and maps ``[row, column(, energy)]``, row 0 on top; energies ascending; pixel (r, c) has its centre
at (r, c) in pixel units, physical distances from ``step`` (the pixel size along Y, along X).
"""

from __future__ import annotations

import dataclasses
import math
import time
from collections.abc import Callable

import numpy as np

from ..core.compat import trapezoid
from .gpa import _vertex as parabola_top
from .nonlinear import Bound, FitFunction, nonlinear_fit

# ----------------------------------------------------------------------------- fit maps
STARTS: dict[str, str] = {
    "neighbour": "The neighbouring point's result (continuation)",
    "window": "The fit window's values at every point",
    "each": "Found from each spectrum (Initialize)",
}
BINNINGS = (1, 2, 3, 4, 5)
MIN_POINTS = 5
RETRY_SHARE = 0.9   # a fit from another point's values with R² below this share of the typical R²: made again


class Cancelled(Exception):
    """The computation was stopped (its ``progress`` returned False)."""


def snake(rows: int, cols: int) -> list[tuple[int, int]]:
    """The points of a grid row by row, back and forth: (0, 0) … (0, cols − 1), (1, cols − 1) … (1, 0), …"""
    out = []
    for r in range(rows):
        columns = range(cols) if r % 2 == 0 else range(cols - 1, -1, -1)
        out += [(r, c) for c in columns]
    return out


def binned(cube: np.ndarray, k: int) -> np.ndarray:
    """The spectra of a grid averaged over blocks of k × k points (rows, columns not filling a block left out; NaN
    ignored): (rows // k, cols // k, energies)."""
    cube = np.asarray(cube, dtype=float)
    k = max(1, int(k))
    if k == 1:
        return cube
    rows, cols, count = cube.shape
    rows_k, cols_k = rows // k, cols // k
    if rows_k < 1 or cols_k < 1:
        raise ValueError(f"The grid has fewer than {k} × {k} points")
    block = cube[:rows_k * k, :cols_k * k].reshape(rows_k, k, cols_k, k, count)
    with np.errstate(invalid="ignore"):
        finite = np.isfinite(block)
        total = np.where(finite, block, 0.0).sum(axis=(1, 3))
        number = finite.sum(axis=(1, 3))
        return np.where(number > 0, total / np.maximum(number, 1), np.nan)


@dataclasses.dataclass
class GridFit:
    """The fit of every spectrum of a grid (:func:`fit_grid`); maps NaN where not fitted."""

    names: list[str]              # the parameters, in the function's order
    values: np.ndarray            # (rows, cols, parameters)
    errors: np.ndarray            # (rows, cols, parameters)
    r2: np.ndarray                # (rows, cols)
    chi2: np.ndarray              # reduced χ²
    converged: np.ndarray         # bool
    fitted: np.ndarray            # bool: a fit was made (converged or not)
    messages: dict = dataclasses.field(default_factory=dict)  # (row, col) -> why it failed
    seconds: float = 0.0

    @property
    def done(self) -> int:
        return int(self.fitted.sum())


def _start_values(mode: str, function: FitFunction, x: np.ndarray, y: np.ndarray, window: np.ndarray | None,
                  previous: np.ndarray | None, fixed: dict[int, float], bounds: list[Bound] | None) -> np.ndarray:
    """The starting values of one fit: the neighbour's (continuation), the window's, or found from the spectrum —
    the latter whenever the others are missing; the fixed parameters at their value."""
    start = None
    if mode == "neighbour" and previous is not None:
        start = np.array(previous, dtype=float)
    elif mode in ("neighbour", "window") and window is not None and np.isfinite(window).all():
        start = np.array(window, dtype=float)
    if start is None or len(start) != len(function.names):
        start = function.initialize(x, y, fixed, bounds)
    for k, value in fixed.items():
        if k < len(start):
            start[k] = value
    return start


def fit_grid(make: Callable[[np.ndarray, np.ndarray], FitFunction], x: np.ndarray, cube: np.ndarray,
             select: Callable[[np.ndarray, np.ndarray], np.ndarray], window_values: np.ndarray | None = None,
             fixed: dict[int, float] | None = None, bounds: list[Bound] | None = None, start: str = "neighbour",
             weigh: Callable[[np.ndarray], np.ndarray | None] | None = None, iterations: int = 400,
             tolerance: float = 1e-9, confidence: float = 0.95, scale_error: bool = True,
             progress: Callable[[int, int, "GridFit"], bool] | None = None) -> GridFit:
    """Every spectrum of ``cube`` (rows × columns × energies, against ``x`` ascending) fitted with the same settings:
    ``make(x, y)`` its function, ``select(x, y)`` the points fitted (the range, a range left out), ``weigh(y)`` the
    weights (None: none); the starting values by ``start`` (:data:`STARTS`; a fit from another point's values that
    does not converge, or converges to an R² below :data:`RETRY_SHARE` of the typical one — the median of the fits so
    far: a wrong minimum —, is made again from its own, the better kept).  The points visited by :func:`snake`.
    ``progress(done, total, result so far)`` before each fit: False stops — the result holds the fits made.  A fit that
    cannot be made (too few points, a function that cannot be built) leaves NaN, its reason in ``messages``."""
    x = np.asarray(x, dtype=float)
    cube = np.asarray(cube, dtype=float)
    rows, cols, count = cube.shape
    if count != len(x):
        raise ValueError("The spectra and their energies do not match")
    if start not in STARTS:
        raise ValueError(f"Unknown start {start!r}")
    fixed = dict(fixed or {})
    names: list[str] | None = None
    result: GridFit | None = None
    previous: np.ndarray | None = None
    began = time.perf_counter()
    path = snake(rows, cols)

    def empty(n: int) -> GridFit:
        return GridFit(names=[], values=np.full((rows, cols, n), np.nan), errors=np.full((rows, cols, n), np.nan),
                       r2=np.full((rows, cols), np.nan), chi2=np.full((rows, cols), np.nan),
                       converged=np.zeros((rows, cols), dtype=bool), fitted=np.zeros((rows, cols), dtype=bool))

    for done, (r, c) in enumerate(path):
        if progress is not None and result is not None and progress(done, len(path), result) is False:
            break
        y = cube[r, c]
        keep = np.isfinite(y) & np.isfinite(x)
        if keep.sum() < MIN_POINTS:
            if result is not None:
                result.messages[(r, c)] = "no data"
            continue
        xs, ys = x[keep], y[keep]
        try:
            function = make(xs, ys)
            if result is None:
                names = list(function.names)
                result = empty(len(names))
                result.names = names
                if progress is not None and progress(done, len(path), result) is False:
                    break
            mask = np.asarray(select(xs, ys), dtype=bool)
            free = len(names) - len([k for k in fixed if k < len(names)])
            if mask.sum() <= free:
                raise ValueError(f"only {int(mask.sum())} points in the range for {free} parameters")
            xm, ym = xs[mask], ys[mask]
            weights = weigh(ym) if weigh is not None else None
            values = _start_values(start, function, xm, ym, window_values, previous, fixed, bounds)
            fit = nonlinear_fit(function, xm, ym, values, weights=weights, fixed=fixed, bounds=bounds,
                                iterations=iterations, tolerance=tolerance, confidence=confidence,
                                scale_error=scale_error)
            fitted_r2 = result.r2[result.fitted]
            typical = float(np.nanmedian(fitted_r2)) if fitted_r2.size and np.isfinite(fitted_r2).any() else math.nan
            poor = not fit.converged or not math.isfinite(fit.r2) or (math.isfinite(typical)
                                                                     and fit.r2 < RETRY_SHARE * typical)
            if poor and start != "each":  # (from its own starting values, once)
                fresh = nonlinear_fit(function, xm, ym, _start_values("each", function, xm, ym, None, None, fixed,
                                                                      bounds),
                                      weights=weights, fixed=fixed, bounds=bounds, iterations=iterations,
                                      tolerance=tolerance, confidence=confidence, scale_error=scale_error)
                if fresh.rss < fit.rss:
                    fit = fresh
        except (ValueError, np.linalg.LinAlgError, FloatingPointError) as exc:
            if result is None:
                result = empty(0)
            result.messages[(r, c)] = str(exc)
            continue
        result.values[r, c] = fit.values
        result.errors[r, c] = fit.errors
        result.r2[r, c] = fit.r2
        result.chi2[r, c] = fit.reduced_chi2
        result.converged[r, c] = fit.converged
        result.fitted[r, c] = True
        previous = fit.values if fit.converged else previous
    if result is None:
        raise ValueError("No spectrum of the grid could be fitted")
    result.seconds = time.perf_counter() - began
    if progress is not None:
        progress(len(path), len(path), result)
    return result


# ----------------------------------------------------------------------------- feature and integral maps
MEASURES: dict[str, str] = {
    "value": "Value at an energy",
    "mean": "Mean over a range",
    "integral": "Integral over a range (spectral weight)",
    "peak": "Peak (highest point in a range)",
    "dip": "Dip (lowest point in a range)",
}
# key -> (name, unit kind: "energy", "signal", "signal·energy")
FEATURE_QUANTITIES: dict[str, tuple[str, str]] = {
    "energy": ("energy", "energy"),
    "height": ("value", "signal"),
    "prominence": ("prominence", "signal"),
    "fwhm": ("FWHM", "energy"),
    "area": ("area", "signal·energy"),
    "integral": ("integral", "signal·energy"),
    "mean": ("mean", "signal"),
    "value": ("value", "signal"),
}
MEASURE_QUANTITIES: dict[str, tuple[str, ...]] = {
    "value": ("value",), "mean": ("mean",), "integral": ("integral",),
    "peak": ("energy", "height", "prominence", "fwhm", "area"),
    "dip": ("energy", "height", "prominence", "fwhm", "area"),
}


@dataclasses.dataclass
class Measure:
    """What is measured on every spectrum: a kind of :data:`MEASURES` within ``low`` … ``high`` (``value``: at
    ``low``)."""

    kind: str
    low: float
    high: float = 0.0

    def text(self, unit: str = "", scale: float = 1.0) -> str:
        """e.g. "Peak in 0.5 … 3 mV" (``scale``: the energies divided by it for the text, in ``unit``)."""
        if self.kind == "value":
            return f"Value at {self.low / scale:g} {unit}".strip()
        name = {"mean": "Mean", "integral": "Integral", "peak": "Peak", "dip": "Dip"}[self.kind]
        return f"{name} in {self.low / scale:g} … {self.high / scale:g} {unit}".strip()


def interpolate_at(x: np.ndarray, spectra: np.ndarray, energy: float) -> np.ndarray:
    """Each spectrum (rows of ``spectra``, against ``x`` ascending) at ``energy``, linearly between the energies
    measured; NaN outside them."""
    x = np.asarray(x, dtype=float)
    spectra = np.atleast_2d(np.asarray(spectra, dtype=float))
    if not x[0] <= energy <= x[-1] or len(x) < 2:
        if len(x) == 1 and energy == x[0]:
            return spectra[:, 0].copy()
        return np.full(len(spectra), np.nan)
    k = int(np.clip(np.searchsorted(x, energy), 1, len(x) - 1))
    span = x[k] - x[k - 1]
    t = (energy - x[k - 1]) / span if span else 0.0
    return spectra[:, k - 1] * (1 - t) + spectra[:, k] * t


def _range_points(x: np.ndarray, low: float, high: float) -> np.ndarray:
    return np.flatnonzero((x >= min(low, high)) & (x <= max(low, high)))


def _integral(x: np.ndarray, spectra: np.ndarray, low: float, high: float) -> np.ndarray:
    """∫_low^high of each spectrum (trapezoids; the ends interpolated); NaN when the range leaves the energies."""
    low, high = min(low, high), max(low, high)
    if low < x[0] or high > x[-1] or not high > low:
        return np.full(len(spectra), np.nan)
    inside = _range_points(x, low, high)
    xs = np.concatenate([[low], x[inside], [high]])
    ys = np.column_stack([interpolate_at(x, spectra, low), spectra[:, inside], interpolate_at(x, spectra, high)])
    keep = np.concatenate([[True], np.diff(xs) > 0])  # (an end on a point measured: once)
    return trapezoid(ys[:, keep], xs[keep], axis=1)


def _feature(x: np.ndarray, spectra: np.ndarray, low: float, high: float, dip: bool) -> dict[str, np.ndarray]:
    """The peak (dip) of each spectrum in low … high, measured on the spectrum less the straight line joining the
    range's ends (a sloping background does not move it): its energy (refined by a parabola), the signal there, its
    prominence above (below) that line, its full width at half prominence and its area above (below) the line — NaN
    without one (the extremum at an end of the range, or fewer than 3 points)."""
    n = len(spectra)
    out = {key: np.full(n, np.nan) for key in MEASURE_QUANTITIES["peak"]}
    points = _range_points(x, low, high)
    if points.size < 3:
        return out
    xs = x[points]
    part = spectra[:, points]
    sign = -1.0 if dip else 1.0
    signed = sign * part
    base_left, base_right = signed[:, 0], signed[:, -1]
    slope = (base_right - base_left) / (xs[-1] - xs[0])
    baseline = base_left[:, None] + slope[:, None] * (xs[None, :] - xs[0])
    lifted = signed - baseline  # (0 at both ends of the range)
    filled = np.where(np.isfinite(lifted), lifted, -np.inf)
    k = np.argmax(filled, axis=1)
    blank = ~np.isfinite(lifted).any(axis=1)
    edge = (k == 0) | (k == len(xs) - 1) | blank
    kk = np.clip(k, 1, len(xs) - 2)
    top, prominence = parabola_top(xs, lifted, kk)
    rows = np.arange(n)
    value = sign * (base_left + slope * (top - xs[0]) + prominence)
    # the half level's crossings each side of the top (linear between the points about it)
    half = prominence / 2
    below = lifted < half[:, None]
    positions = np.arange(len(xs))[None, :]
    left = np.where(below & (positions < kk[:, None]), positions, -1).max(axis=1)
    right = np.where(below & (positions > kk[:, None]), positions, len(xs)).min(axis=1)
    found = (left >= 0) & (right < len(xs))
    li, ri = np.clip(left, 0, len(xs) - 2), np.clip(right, 1, len(xs) - 1)
    with np.errstate(invalid="ignore", divide="ignore"):
        x_left = xs[li] + (half - lifted[rows, li]) * (xs[li + 1] - xs[li]) / (lifted[rows, li + 1]
                                                                               - lifted[rows, li])
        x_right = xs[ri - 1] + (half - lifted[rows, ri - 1]) * (xs[ri] - xs[ri - 1]) / (lifted[rows, ri]
                                                                                      - lifted[rows, ri - 1])
    fwhm = np.where(found, x_right - x_left, np.nan)
    area = trapezoid(lifted, xs, axis=1)
    bad = edge | ~(prominence > 0)
    out["energy"] = np.where(bad, np.nan, top)
    out["height"] = np.where(bad, np.nan, value)
    out["prominence"] = np.where(bad, np.nan, prominence)
    out["fwhm"] = np.where(bad, np.nan, fwhm)
    out["area"] = np.where(bad, np.nan, area)
    return out


def feature_maps(cube: np.ndarray, energies: np.ndarray, measures: list[Measure], smooth: float = 0.0
                 ) -> list[dict[str, np.ndarray]]:
    """For each measure, its quantities (:data:`MEASURE_QUANTITIES`) as maps (rows × columns) of the spectra of
    ``cube`` (rows × columns × energies ascending); ``smooth``: the spectra smoothed first (Gaussian of that many
    points)."""
    cube = np.asarray(cube, dtype=float)
    x = np.asarray(energies, dtype=float)
    if cube.ndim != 3 or cube.shape[2] != len(x):
        raise ValueError("The grid and its energies do not match")
    if len(x) > 1 and np.any(np.diff(x) <= 0):
        raise ValueError("The energies must be ascending")
    rows, cols, count = cube.shape
    spectra = cube.reshape(-1, count)
    if smooth > 0:
        from scipy.ndimage import gaussian_filter1d

        means = np.nanmean(np.where(np.isfinite(spectra), spectra, np.nan), axis=1, keepdims=True) \
            if np.isfinite(spectra).any() else np.zeros((len(spectra), 1))
        filled = np.where(np.isfinite(spectra), spectra, np.nan_to_num(means))
        spectra = np.where(np.isfinite(spectra), gaussian_filter1d(filled, float(smooth), axis=1, mode="nearest"),
                           np.nan)
    out = []
    for measure in measures:
        if measure.kind == "value":
            maps = {"value": interpolate_at(x, spectra, measure.low)}
        elif measure.kind in ("integral", "mean"):
            integral = _integral(x, spectra, measure.low, measure.high)
            width = abs(measure.high - measure.low)
            maps = {"integral": integral} if measure.kind == "integral" else \
                {"mean": integral / width if width > 0 else np.full(len(spectra), np.nan)}
        elif measure.kind in ("peak", "dip"):
            maps = _feature(x, spectra, measure.low, measure.high, dip=measure.kind == "dip")
        else:
            raise ValueError(f"Unknown measure {measure.kind!r}")
        out.append({key: np.asarray(values, dtype=float).reshape(rows, cols) for key, values in maps.items()})
    return out


# ----------------------------------------------------------------------------- setpoint-free ratio maps
RATIOS: dict[str, str] = {
    "Z": "Z(r, E) = g(r, +E) / g(r, −E): the conductance (the signal as shown)",
    "R": "R(r, E) = I(r, +E) / |I(r, −E)|: the current",
}


def ratio_stack(cube: np.ndarray, energies: np.ndarray, low: float, high: float, absolute: bool = False
                ) -> tuple[np.ndarray, np.ndarray, float]:
    """The ratio of each map at +E to the map at −E (each spectrum at −E interpolated between the energies measured;
    ``absolute``: ÷ |the map at −E|, e.g. a current, negative there): (the energies E — those measured with
    ``low`` ≤ E ≤ ``high``, E > 0 —, the stack of ratios rows × columns × energies, the largest distance of −E from an
    energy measured).  NaN where the map at −E is 0 or −E is not measured.  ValueError without such an energy."""
    cube = np.asarray(cube, dtype=float)
    x = np.asarray(energies, dtype=float)
    if cube.ndim != 3 or cube.shape[2] != len(x):
        raise ValueError("The grid and its energies do not match")
    if len(x) > 1 and np.any(np.diff(x) <= 0):
        raise ValueError("The energies must be ascending")
    low, high = max(min(low, high), 0.0), max(low, high)
    chosen = np.flatnonzero((x > 0) & (x >= low) & (x <= high) & (-x >= x[0]))
    if not chosen.size:
        raise ValueError("No energy E > 0 in the range has its −E measured too: the energies must go on both sides "
                         "of 0")
    rows, cols, _count = cube.shape
    spectra = cube.reshape(-1, len(x))
    out = np.full((rows * cols, chosen.size), np.nan)
    mismatch = 0.0
    tiny = 1e-6 * float(np.min(np.diff(x))) if len(x) > 1 else 0.0  # (rounding of the energies: not a mismatch)
    for j, k in enumerate(chosen):
        below = interpolate_at(x, spectra, -x[k])
        if absolute:
            below = np.abs(below)
        distance = float(np.min(np.abs(x + x[k])))
        mismatch = max(mismatch, distance if distance > tiny else 0.0)
        with np.errstate(divide="ignore", invalid="ignore"):
            out[:, j] = np.where(below != 0, spectra[:, k] / below, np.nan)
    return x[chosen], out.reshape(rows, cols, chosen.size), mismatch


# ----------------------------------------------------------------------------- radial average
CENTRES: dict[str, str] = {
    "click": "Where clicked",
    "max": "The nearest maximum (e.g. a vortex in a zero-bias map)",
    "min": "The nearest minimum",
}
CORE_MODELS: dict[str, tuple[str, Callable]] = {
    "tanh": ("f∞ + A·(1 − tanh(r/ξ))", lambda r, f, a, xi: f + a * (1 - np.tanh(r / xi))),
    "exp": ("f∞ + A·exp(−r/ξ)", lambda r, f, a, xi: f + a * np.exp(-r / xi)),
    "gauss": ("f∞ + A·exp(−r²/(2ξ²))", lambda r, f, a, xi: f + a * np.exp(-r ** 2 / (2 * xi ** 2))),
}


def refine_centre(image: np.ndarray, row: float, col: float, mode: str = "click", reach: float = 5.0,
                  smooth: float = 1.0) -> tuple[float, float]:
    """A centre clicked (pixels) moved to the highest (``mode`` "max") or lowest ("min") point of the image smoothed
    over ``smooth`` pixels within ``reach`` pixels of it, refined by a parabola along each axis; "click": as it is."""
    if mode == "click":
        return float(row), float(col)
    from scipy import ndimage

    from .fourier2d import peak_near

    image = np.asarray(image, dtype=float)
    finite = np.isfinite(image)
    if not finite.any():
        return float(row), float(col)
    filled = np.where(finite, image, float(np.nanmean(image)))
    smoothed = ndimage.gaussian_filter(filled, smooth) if smooth > 0 else filled
    signed = smoothed if mode == "max" else -smoothed
    size = 2 * max(1, int(round(reach))) + 1
    r, c = peak_near(signed, row, col, size)
    return float(r), float(c)


def radial_bins(shape: tuple[int, int], centre: tuple[float, float], step: tuple[float, float], r_max: float,
                width: float) -> tuple[np.ndarray, np.ndarray]:
    """The ring of each pixel (its distance from ``centre`` ÷ ``width``, physical units from ``step``; −1 beyond
    ``r_max``) and its distance."""
    rows, cols = shape
    row, col = np.indices((rows, cols), dtype=float)
    distance = np.hypot((row - centre[0]) * step[0], (col - centre[1]) * step[1])
    rings = np.floor(distance / width).astype(int)
    return np.where(distance <= r_max, rings, -1), distance


def ring_count(r_max: float, width: float) -> int:
    return int(math.floor(r_max / width)) + 1


def radial_profile(image: np.ndarray, centres: list[tuple[float, float]], step: tuple[float, float],
                   r_max: float, width: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """The mean of ``image`` in rings of ``width`` about each of ``centres`` together, out to ``r_max``: (the mean
    distance of each ring's pixels — its middle when it has none —, the mean, the standard deviation, the number of
    pixels) — rings without a pixel NaN."""
    if not centres:
        raise ValueError("Choose a centre (click the map)")
    if not width > 0 or not r_max > 0:
        raise ValueError("The radius and the ring width must be above 0")
    image = np.asarray(image, dtype=float)
    n = ring_count(r_max, width)
    total, squares, number, distances = np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n)
    finite = np.isfinite(image)
    values = np.where(finite, image, 0.0).ravel()
    for centre in centres:
        rings, distance = radial_bins(image.shape, centre, step, r_max, width)
        rings, distance = rings.ravel(), distance.ravel()
        use = (rings >= 0) & finite.ravel()
        total += np.bincount(rings[use], weights=values[use], minlength=n)[:n]
        squares += np.bincount(rings[use], weights=values[use] ** 2, minlength=n)[:n]
        distances += np.bincount(rings[use], weights=distance[use], minlength=n)[:n]
        number += np.bincount(rings[use], minlength=n)[:n]
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(number > 0, total / number, np.nan)
        spread = np.sqrt(np.maximum(np.where(number > 0, squares / number, np.nan) - mean ** 2, 0.0))
        r = np.where(number > 0, distances / number, (np.arange(n) + 0.5) * width)
    return r, mean, spread, number


def radial_stack(cube: np.ndarray, centres: list[tuple[float, float]], step: tuple[float, float], r_max: float,
                 width: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The radial average of every map of a grid (rows × columns × energies): (distances, the profiles rings ×
    energies, the number of pixels of each ring — of the first map with data —)."""
    from scipy import sparse

    cube = np.asarray(cube, dtype=float)
    if not centres:
        raise ValueError("Choose a centre (click the map)")
    if not width > 0 or not r_max > 0:
        raise ValueError("The radius and the ring width must be above 0")
    rows, cols, count = cube.shape
    n = ring_count(r_max, width)
    total = np.zeros((n, count))
    number = np.zeros((n, count))
    distances, pixels = np.zeros(n), np.zeros(n)
    flat = cube.reshape(rows * cols, count)
    finite = np.isfinite(flat)
    values = np.where(finite, flat, 0.0)
    for centre in centres:
        rings, distance = radial_bins((rows, cols), centre, step, r_max, width)
        rings, distance = rings.ravel(), distance.ravel()
        use = rings >= 0
        used = int(use.sum())
        # (rings × pixels, one 1 per pixel used — sparse: the sums of every map at once)
        one_hot = sparse.csr_matrix((np.ones(used), (rings[use], np.arange(used))), shape=(n, used))
        total += np.asarray(one_hot @ values[use])
        number += np.asarray(one_hot @ finite[use].astype(float))
        distances += np.bincount(rings[use], weights=distance[use], minlength=n)[:n]
        pixels += np.bincount(rings[use], minlength=n)[:n]
    with np.errstate(invalid="ignore", divide="ignore"):
        profiles = np.where(number > 0, total / number, np.nan)
        r = np.where(pixels > 0, distances / pixels, (np.arange(n) + 0.5) * width)
    return r, profiles, pixels


# ---------------------------------------------------------------------------------------------------- circle cut
def circle_points(radius: float, step: tuple[float, float], count: int = 0) -> int:
    """The points of a circle cut: ``count``, or (0) about one per pixel along the circle (at least 16)."""
    if count and count > 0:
        return int(count)
    return max(16, int(round(2.0 * math.pi * radius / max(min(step), 1e-30))))


def _circle_coordinates(centre: tuple[float, float], step: tuple[float, float], radius: float, width: float,
                        count: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(angles in degrees, rows, columns) of the samples of a circle cut about ``centre`` (pixels): ``count`` angles
    from 0° (along +X) counter-clockwise (+Y up, the map's row 0 on top), each at the radii across ``width`` about
    ``radius`` (about one per pixel; one for a width under a pixel) — rows and columns (angles × radii) in pixels."""
    angles = np.arange(count) * 360.0 / count
    pixel = max(min(step), 1e-30)
    across = max(1, int(round(width / pixel)) + 1) if width > 0 else 1
    radii = np.linspace(radius - width / 2.0, radius + width / 2.0, across) if across > 1 else np.array([radius])
    theta = np.radians(angles)[:, np.newaxis]
    rows = centre[0] - radii[np.newaxis, :] * np.sin(theta) / step[0]
    cols = centre[1] + radii[np.newaxis, :] * np.cos(theta) / step[1]
    return angles, rows, cols


def circle_cut(image: np.ndarray, centres: list[tuple[float, float]], step: tuple[float, float], radius: float,
               width: float = 0.0, count: int = 0, order: int = 1) -> tuple[np.ndarray, np.ndarray, np.ndarray,
                                                                                np.ndarray]:
    """The circle cut of a map (user's wish): its values along a circle of ``radius`` about each of ``centres``
    against the angle (0° along +X, counter-clockwise; physical lengths from ``step``), interpolated (``order``: 0
    nearest, 1 linear, 3 cubic), averaged across the ``width`` (radially) and over the centres: (angles in degrees,
    the mean, its standard deviation across the samples averaged, their number) — samples outside the map left
    out."""
    from scipy import ndimage

    if not centres:
        raise ValueError("Choose a centre (click the map)")
    if not radius > 0:
        raise ValueError("The radius must be above 0")
    image = np.asarray(image, dtype=float)
    count = circle_points(radius, step, count)
    finite = np.isfinite(image)
    filled = np.where(finite, image, 0.0)
    samples = []
    for centre in centres:
        angles, rows, cols = _circle_coordinates(centre, step, radius, width, count)
        values = ndimage.map_coordinates(filled, [rows.ravel(), cols.ravel()], order=order, mode="constant",
                                         cval=np.nan, prefilter=order > 1).reshape(rows.shape)
        valid = ndimage.map_coordinates(finite.astype(float), [rows.ravel(), cols.ravel()], order=1,
                                        mode="constant", cval=0.0).reshape(rows.shape)
        inside = (rows >= -0.5) & (rows <= image.shape[0] - 0.5) & (cols >= -0.5) & (cols <= image.shape[1] - 0.5)
        samples.append(np.where(inside & (valid > 0.5), values, np.nan))
    stack = np.concatenate(samples, axis=1)  # (angles × (radii · centres))
    number = np.isfinite(stack).sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(number > 0, np.nansum(stack, axis=1) / np.maximum(number, 1), np.nan)
        squares = np.where(number > 0, np.nansum(stack ** 2, axis=1) / np.maximum(number, 1), np.nan)
        spread = np.sqrt(np.maximum(squares - mean ** 2, 0.0))
    return angles, mean, spread, number


def circle_stack(cube: np.ndarray, centres: list[tuple[float, float]], step: tuple[float, float], radius: float,
                 width: float = 0.0, count: int = 0, order: int = 1) -> tuple[np.ndarray, np.ndarray]:
    """The circle cut of every map of a grid (rows × columns × energies): (angles in degrees, the cuts angles ×
    energies)."""
    cube = np.asarray(cube, dtype=float)
    profiles = []
    angles = np.array([])
    for k in range(cube.shape[2]):
        angles, mean, _spread, _number = circle_cut(cube[:, :, k], centres, step, radius, width, count, order)
        profiles.append(mean)
    return angles, np.stack(profiles, axis=1) if profiles else np.zeros((0, 0))


@dataclasses.dataclass
class CoreFit:
    """The fit of a vortex core's profile (:func:`fit_core`)."""

    model: str
    values: np.ndarray       # f∞, A, ξ
    errors: np.ndarray
    r2: float

    def curve(self, r: np.ndarray) -> np.ndarray:
        return CORE_MODELS[self.model][1](np.asarray(r, dtype=float), *self.values)


def fit_core(r: np.ndarray, profile: np.ndarray, model: str = "tanh", low: float = 0.0,
             high: float = math.inf) -> CoreFit:
    """A vortex core's (or any bump's) radial profile fitted by ``model`` (:data:`CORE_MODELS`) between ``low`` and
    ``high``: f∞ the value far away, A the height at the centre, ξ the length (> 0).  ValueError when it fails."""
    from scipy.optimize import curve_fit

    r = np.asarray(r, dtype=float)
    profile = np.asarray(profile, dtype=float)
    use = np.isfinite(r) & np.isfinite(profile) & (r >= low) & (r <= high)
    if use.sum() < 4:
        raise ValueError("Too few points in the range to fit the core")
    rs, fs = r[use], profile[use]
    scale = float(np.max(np.abs(fs))) or 1.0  # (fitted on numbers of order 1: values in S, A... are tiny)
    fs = fs / scale
    function = CORE_MODELS[model][1]
    tail = fs[rs >= np.percentile(rs, 70)]
    far = float(np.mean(tail)) if tail.size else float(fs[-1])
    height = float(fs[np.argmin(rs)]) - far
    crossing = np.flatnonzero(np.abs(fs - far) <= abs(height) / 2)
    xi = float(rs[crossing[0]]) if crossing.size else float(np.ptp(rs) / 4 or 1.0)
    xi = max(xi, float(np.min(np.diff(np.unique(rs)))) if len(np.unique(rs)) > 1 else xi)
    try:
        values, covariance = curve_fit(function, rs, fs, p0=[far, height, xi],
                                       bounds=([-np.inf, -np.inf, 1e-12 * max(abs(xi), 1e-30)],
                                               [np.inf, np.inf, np.inf]), maxfev=20000)
    except (RuntimeError, ValueError) as exc:
        raise ValueError(f"The core fit failed: {exc}") from exc
    errors = np.sqrt(np.clip(np.diag(covariance), 0, None)) if np.all(np.isfinite(covariance)) else \
        np.full(3, np.nan)
    residual = fs - function(rs, *values)
    total = float(np.sum((fs - fs.mean()) ** 2))
    r2 = 1 - float(np.sum(residual ** 2)) / total if total > 0 else math.nan
    units = np.array([scale, scale, 1.0])  # (f∞ and A back in the profile's unit)
    return CoreFit(model=model, values=np.asarray(values, dtype=float) * units, errors=errors * units, r2=r2)
