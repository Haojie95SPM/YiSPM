# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tools for the curves of a graph (Curve tool bar ▸ Graph level, Graph align, Find peaks, Statistics), no GUI code.

* :func:`level_curves` - each curve minus its least-squares straight line (the curve step "level")
* :func:`align_shift` / :func:`align_curves` - the shift along X that lays a curve best onto a reference curve: the
  mean squared difference over their overlap made smallest (values, or values about their mean — the shapes only)
* :func:`graph_peaks` - the peaks (or dips) of a curve that stand out most: position, height, area, width (FWHM) and
  prominence, over a background of zero or the straight line between the feet of each peak
* :func:`curve_statistics` - the statistical quantities of a curve over a range of X: its values (minimum, maximum,
  mean, median, Ra, Rq, skewness, excess kurtosis) and its integrals (lengths, variation, areas, mean and RMS of the
  curve as a function); :func:`statistical_function` - its height and slope distributions (and their cumulative
  forms), autocorrelation, height–height correlation and power spectral density
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np


# ------------------------------------------------------------------- level
def level_curves(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Curves ``y`` (shape (..., len(x))) each minus its own least-squares straight line a + b·x, fitted to its points
    with a value (a curve of one point: minus that point; points without a value stay without)."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    xb = np.broadcast_to(x, y.shape)
    ok = np.isfinite(y) & np.isfinite(xb)
    count = ok.sum(axis=-1, keepdims=True)
    with np.errstate(invalid="ignore", divide="ignore"):
        x_mean = np.where(ok, xb, 0.0).sum(axis=-1, keepdims=True) / count
        y_mean = np.where(ok, y, 0.0).sum(axis=-1, keepdims=True) / count
        dx = np.where(ok, xb - x_mean, 0.0)
        dy = np.where(ok, y - y_mean, 0.0)
        sxx = (dx * dx).sum(axis=-1, keepdims=True)
        slope = np.where(sxx > 0, (dx * dy).sum(axis=-1, keepdims=True) / np.where(sxx > 0, sxx, 1.0), 0.0)
        line = y_mean + slope * (xb - x_mean)
    return np.where(ok, y - line, y)


# ------------------------------------------------------------------- align
def _sorted_finite(x, y) -> tuple[np.ndarray, np.ndarray]:
    x, y = np.asarray(x, dtype=float).ravel(), np.asarray(y, dtype=float).ravel()
    ok = np.isfinite(x) & np.isfinite(y)
    order = np.argsort(x[ok], kind="stable")
    return x[ok][order], y[ok][order]


def curve_span(x) -> float:
    """The width of the X range of a curve (0 without two values)."""
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    return float(x.max() - x.min()) if x.size >= 2 else 0.0


def widest_curve(curves: list[tuple[np.ndarray, np.ndarray]]) -> int:
    """The index of the curve (x, y) with the widest X range (the first of equals): the reference of Graph align."""
    spans = [curve_span(x) for x, _y in curves]
    return int(np.argmax(spans)) if spans else 0


def _step(x: np.ndarray) -> float:
    steps = np.diff(x)
    steps = steps[steps > 0]
    return float(np.median(steps)) if steps.size else 0.0


@dataclasses.dataclass
class Shift:
    """The shift found for one curve (:func:`align_shift`)."""

    shift: float  # added to the curve's X
    overlap: float  # fraction of the shorter curve's range overlapping the other after the shift
    rms: float  # √(mean squared difference) over the overlap (values about their mean with ``offsets``)


def align_shift(reference: tuple[np.ndarray, np.ndarray], curve: tuple[np.ndarray, np.ndarray],
                min_overlap: float = 0.3, offsets: bool = False, max_points: int = 8192) -> Shift:
    """The shift s along X that lays ``curve`` (x, y) best onto ``reference`` (x, y): curve(x − s) against
    reference(x), the mean squared difference over their overlap made smallest — or, with ``offsets``, the variance of
    the difference (a constant offset in Y does not count: the shapes are matched).

    Both curves are first interpolated linearly on points one common step apart (the finer of their median steps, at
    most ``max_points`` points over both); every shift by a whole number of steps whose overlap covers at least
    ``min_overlap`` of the shorter curve is compared (sums over the overlaps by FFT convolution), then the best one is
    refined between steps by the parabola through it and its two neighbours.  ValueError when the curves cannot be
    compared (fewer than three points, no overlap that large)."""
    from scipy.signal import fftconvolve

    rx, ry = _sorted_finite(*reference)
    cx, cy = _sorted_finite(*curve)
    if rx.size < 3 or cx.size < 3 or rx[-1] <= rx[0] or cx[-1] <= cx[0]:
        raise ValueError("Graph align needs curves of at least three points over a range of X")
    step = min(s for s in (_step(rx), _step(cx)) if s > 0)
    total = (rx[-1] - rx[0] + cx[-1] - cx[0]) / step
    if total > max_points:
        step *= total / max_points
    grid_r = rx[0] + step * np.arange(int(math.floor((rx[-1] - rx[0]) / step + 1e-9)) + 1)
    grid_c = cx[0] + step * np.arange(int(math.floor((cx[-1] - cx[0]) / step + 1e-9)) + 1)
    f = np.interp(grid_r, rx, ry)
    g = np.interp(grid_c, cx, cy)[::-1]  # (reversed: a convolution sums f[k]·g[k − m] over the overlap)
    ones_f, ones_g = np.ones_like(f), np.ones_like(g)

    def overlap_sum(a: np.ndarray, b: np.ndarray) -> np.ndarray:
        return fftconvolve(a, b, mode="full")

    count = np.rint(overlap_sum(ones_f, ones_g))
    s_ff = overlap_sum(f * f, ones_g)
    s_gg = overlap_sum(ones_f, g * g)
    s_fg = overlap_sum(f, g)
    with np.errstate(invalid="ignore", divide="ignore"):
        msd = (s_ff - 2 * s_fg + s_gg) / count
        if offsets:
            mean = (overlap_sum(f, ones_g) - overlap_sum(ones_f, g)) / count
            msd = msd - mean * mean
    msd = np.maximum(msd, 0.0)  # (rounding of the FFT)
    shorter = min(len(f), len(g))
    allowed = count >= max(3, math.ceil(min_overlap * shorter))
    if not allowed.any():
        raise ValueError("The curves do not overlap enough to be aligned (lower the minimum overlap)")
    index = int(np.argmin(np.where(allowed, msd, np.inf)))
    refined = float(index)
    if 0 < index < len(msd) - 1 and allowed[index - 1] and allowed[index + 1]:
        left, middle, right = msd[index - 1], msd[index], msd[index + 1]
        bend = left - 2 * middle + right
        if bend > 0:
            refined += float(np.clip(0.5 * (left - right) / bend, -0.5, 0.5))
    m = refined - (len(g) - 1)  # whole steps between the reference's first point and the curve's
    shift = rx[0] - cx[0] + m * step
    return Shift(shift=float(shift), overlap=float(count[index] / shorter), rms=float(math.sqrt(msd[index])))


@dataclasses.dataclass
class Alignment:
    """Graph align of several curves (:func:`align_curves`)."""

    reference: int
    shifts: list[Shift]  # one per curve (the reference: 0)


def align_curves(curves: list[tuple[np.ndarray, np.ndarray]], reference: int | None = None,
                 min_overlap: float = 0.3, offsets: bool = False) -> Alignment:
    """The shift of every curve (x, y) laying it onto the ``reference`` one (None: the widest, :func:`widest_curve`),
    each found by :func:`align_shift`.  ValueError when a curve cannot be aligned (its name is not known here: the
    message says which one by number, from 1)."""
    if len(curves) < 2:
        raise ValueError("Graph align needs at least two curves")
    reference = widest_curve(curves) if reference is None else int(reference)
    shifts = []
    for k, curve in enumerate(curves):
        if k == reference:
            shifts.append(Shift(0.0, 1.0, 0.0))
            continue
        try:
            shifts.append(align_shift(curves[reference], curve, min_overlap, offsets))
        except ValueError as exc:
            raise ValueError(f"Curve {k + 1}: {exc}") from None
    return Alignment(reference=reference, shifts=shifts)


# ------------------------------------------------------------------- peaks
PEAK_BACKGROUNDS = {"zero": "Zero (y = 0)", "feet": "Straight line between the feet"}
PEAK_ORDERS = {"prominence": "Prominence (most prominent first)", "position": "Position (along X)"}


@dataclasses.dataclass
class GraphPeak:
    """A peak (or dip) found by :func:`graph_peaks`.  For a dip, height, area and prominence are those of the curve
    turned upside down (positive: its depth); ``value`` is the curve's own."""

    position: float  # X of its top (between points: the vertex of the parabola through the three highest)
    value: float  # the curve there
    height: float  # above the background
    area: float  # between the curve and the background, from foot to foot
    width: float  # full width at half its height (FWHM; NaN when not found)
    prominence: float  # how far it stands out of the curve around it
    feet: tuple[float, float]  # X of its feet
    foot_values: tuple[float, float]  # the curve at its feet
    background: str  # "zero" or "feet"

    def background_at(self, x) -> np.ndarray:
        """The background under the peak at ``x`` (in the curve's own values)."""
        x = np.asarray(x, dtype=float)
        if self.background == "zero":
            return np.zeros_like(x)
        (x1, x2), (y1, y2) = self.feet, self.foot_values
        return y1 + (y2 - y1) * (x - x1) / (x2 - x1) if x2 > x1 else np.full_like(x, y1)


def _vertex(x: np.ndarray, s: np.ndarray, i: int) -> tuple[float, float]:
    """The top of the parabola through points i − 1, i, i + 1 (x, s), if it lies between them; else point i."""
    if 0 < i < len(x) - 1:
        xs, ss = x[i - 1:i + 2], s[i - 1:i + 2]
        a, b, c = np.polyfit(xs - xs[1], ss, 2)
        if a < 0:
            top = -b / (2 * a)
            if xs[0] - xs[1] <= top <= xs[2] - xs[1]:
                return float(xs[1] + top), float(c - b * b / (4 * a))
    return float(x[i]), float(s[i])


def _half_crossing(x: np.ndarray, d: np.ndarray, start: int, stop: int, level: float) -> float:
    """X where ``d`` (the curve above its background) first falls below ``level`` going from point ``start`` towards
    ``stop`` (linear between the points), NaN when it does not before ``stop``."""
    step = 1 if stop > start else -1
    for j in range(start, stop + step, step):
        if d[j] < level:
            k = j - step  # (the point before, still above)
            return float(x[k] + (x[j] - x[k]) * (d[k] - level) / (d[k] - d[j]))
    return math.nan


def graph_peaks(x, y, count: int = 5, order: str = "prominence", background: str = "zero",
                dips: bool = False) -> list[GraphPeak]:
    """The ``count`` most prominent peaks of the curve (x, y) — or its dips (``dips``: the curve turned upside down) —
    in ``order`` ("prominence": the most prominent first; "position": along X).

    Peaks: the local maxima (a flat top: its middle point), each with its prominence — how far it stands out above
    the higher of the two lowest points between it and the nearest higher point (or the end) on either side.  The
    feet of a peak: the lowest point on each side, between it and the next peak kept (or that higher point, or the
    end).  Background: zero, or the straight line through the feet; height = the top (refined by a parabola) above
    it, area = ∫ (curve − background) dx from foot to foot (trapezoids), width = the full width at half the height
    (each side where the curve falls below it; one side not found: twice the other's half)."""
    from scipy.signal import find_peaks, peak_prominences

    x, y = _sorted_finite(x, y)
    if x.size < 3:
        return []
    sign = -1.0 if dips else 1.0
    s = sign * y
    found, _props = find_peaks(s)
    if not found.size:
        return []
    prominence, left_bases, right_bases = peak_prominences(s, found)
    keep = np.argsort(-prominence, kind="stable")[:max(1, int(count))]
    chosen = sorted(keep, key=lambda k: found[k])  # along X, to find the feet between neighbours
    peaks = []
    for n, k in enumerate(chosen):
        i = int(found[k])
        lo = max(int(left_bases[k]), int(found[chosen[n - 1]]) if n else 0)
        hi = min(int(right_bases[k]), int(found[chosen[n + 1]]) if n + 1 < len(chosen) else len(x) - 1)
        left = lo + int(np.argmin(s[lo:i + 1]))
        right = i + int(np.argmin(s[i:hi + 1]))
        top_x, top_s = _vertex(x, s, i)
        if background == "feet" and x[right] > x[left]:
            base = s[left] + (s[right] - s[left]) * (x - x[left]) / (x[right] - x[left])
            base_top = s[left] + (s[right] - s[left]) * (top_x - x[left]) / (x[right] - x[left])
        else:
            base, base_top = np.zeros_like(s), 0.0
        d = s - base
        height = top_s - base_top
        part = slice(left, right + 1)
        area = float(np.sum((d[part][1:] + d[part][:-1]) / 2 * np.diff(x[part]))) if right > left else 0.0
        half = height / 2
        a = _half_crossing(x, d, i, left, half) if i > left else math.nan
        b = _half_crossing(x, d, i, right, half) if i < right else math.nan
        if math.isfinite(a) and math.isfinite(b):
            width = b - a
        elif math.isfinite(a) or math.isfinite(b):
            width = 2 * (top_x - a if math.isfinite(a) else b - top_x)
        else:
            width = math.nan
        peaks.append(GraphPeak(position=top_x, value=sign * top_s, height=float(height), area=area,
                               width=float(width), prominence=float(prominence[k]),
                               feet=(float(x[left]), float(x[right])),
                               foot_values=(float(y[left]), float(y[right])),
                               background="feet" if background == "feet" else "zero"))
    if order == "prominence":
        peaks.sort(key=lambda p: -p.prominence)
    return peaks


# ------------------------------------------------------------------- statistics
def curve_statistics(x, y, x_range: tuple[float, float] | None = None, same_units: bool = False) -> dict[str, float]:
    """The statistical quantities of the curve (x, y) over ``x_range`` (None: all of it), its points sorted by x.

    Values (each point counts once): ``points``, ``minimum``, ``maximum``, ``mean``, ``median``, ``ra`` = ⟨|y − ȳ|⟩,
    ``rq`` = √⟨(y − ȳ)²⟩, ``skewness`` = ⟨(y − ȳ)³⟩/Rq³, ``kurtosis`` = ⟨(y − ȳ)⁴⟩/Rq⁴ − 3 (excess: 0 for a Gaussian).
    Integrals (the curve as straight segments between its points, so unevenly spaced points weigh by their spacing):
    ``projected`` = x_last − x_first, ``developed`` = Σ √(Δx² + Δy²) (only when x and y have the same unit:
    ``same_units``; else NaN), ``variation`` = Σ |Δy|, ``area`` = ∫ y dx, ``positive`` and ``negative`` areas (each
    segment cut where it crosses 0), ``integral_mean`` = area / projected, ``integral_rms`` = √(∫ y² dx / projected)
    (∫ of the square of each straight segment, exactly).  NaN where a quantity needs more points."""
    x, y = _sorted_finite(x, y)
    if x_range is not None:
        low, high = sorted(float(v) for v in x_range)
        keep = (x >= low) & (x <= high)
        x, y = x[keep], y[keep]
    n = int(x.size)
    nan = math.nan
    result = {"points": n, "minimum": nan, "maximum": nan, "mean": nan, "median": nan, "ra": nan, "rq": nan,
              "skewness": nan, "kurtosis": nan, "projected": nan, "developed": nan, "variation": nan, "area": nan,
              "positive": nan, "negative": nan, "integral_mean": nan, "integral_rms": nan}
    if not n:
        return result
    mean = float(np.mean(y))
    result.update(minimum=float(y.min()), maximum=float(y.max()), mean=mean, median=float(np.median(y)))
    if n < 2:
        return result
    d = y - mean
    rq = float(np.sqrt(np.mean(d * d)))
    result.update(ra=float(np.mean(np.abs(d))), rq=rq)
    if rq > 0:
        result.update(skewness=float(np.mean(d ** 3)) / rq ** 3, kurtosis=float(np.mean(d ** 4)) / rq ** 4 - 3.0)
    dx, y1, y2 = np.diff(x), y[:-1], y[1:]
    projected = float(x[-1] - x[0])
    # (a segment crossing 0: cut where it does, at a fraction t of dx from its start)
    crossing = (y1 * y2) < 0
    with np.errstate(invalid="ignore", divide="ignore"):
        t = np.where(crossing, y1 / (y1 - y2), 0.0)
    positive = np.where(crossing, np.where(y1 > 0, 0.5 * y1 * t, 0.5 * y2 * (1 - t)),
                        np.where((y1 >= 0) & (y2 >= 0), 0.5 * (y1 + y2), 0.0)) * dx
    negative = np.where(crossing, np.where(y1 < 0, 0.5 * y1 * t, 0.5 * y2 * (1 - t)),
                        np.where((y1 <= 0) & (y2 <= 0), 0.5 * (y1 + y2), 0.0)) * dx
    square = float(np.sum((y1 * y1 + y1 * y2 + y2 * y2) / 3.0 * dx))
    area = float(positive.sum() + negative.sum())
    result.update(projected=projected, variation=float(np.sum(np.abs(np.diff(y)))), area=area,
                  positive=float(positive.sum()), negative=float(negative.sum()))
    if same_units:
        result["developed"] = float(np.sum(np.hypot(dx, np.diff(y))))
    if projected > 0:
        result.update(integral_mean=area / projected, integral_rms=math.sqrt(max(square, 0.0) / projected))
    return result


STATISTICAL_FUNCTIONS = {"height": "Height distribution", "height_cumulative": "Cumulative height distribution",
                         "slope": "Slope distribution", "slope_cumulative": "Cumulative slope distribution",
                         "acf": "Autocorrelation (ACF)", "hhcf": "Height–height correlation (HHCF)",
                         "psdf": "Power spectral density (PSDF)"}
PSDF_WINDOWS = {"none": "None (rectangular)", "hann": "Hann", "blackman": "Blackman"}


@dataclasses.dataclass
class StatisticalFunction:
    """A statistical function of a curve (:func:`statistical_function`): its abscissa and values, with the names and
    units of both — the units as powers of the curve's (``x_power`` of the x unit, ``y_power`` of the y unit)."""

    kind: str
    x: np.ndarray
    y: np.ndarray
    x_name: str
    y_name: str
    x_units: tuple[int, int]  # (power of the curve's x unit, power of its y unit) of the abscissa
    y_units: tuple[int, int]  # the same for the values


def _resampled(x: np.ndarray, y: np.ndarray, factor: float) -> tuple[np.ndarray, np.ndarray]:
    """The curve on round(n × factor) evenly spaced points over its range (linear interpolation)."""
    count = max(2, int(round(x.size * factor)))
    grid = np.linspace(x[0], x[-1], count)
    return grid, np.interp(grid, x, y)


def statistical_function(x, y, kind: str, oversample: float = 4.0, bins: int = 0,
                         window: str = "none") -> StatisticalFunction:
    """A statistical function (:data:`STATISTICAL_FUNCTIONS`) of the curve (x, y), its points sorted by x and first
    resampled on ``oversample`` × as many evenly spaced points over its range (linear interpolation; the functions need
    even steps), Δx their step and ȳ their mean:

    * height distribution ρ(z): the histogram of the values in ``bins`` intervals (0: √(points) + 1, at least 10),
      normalised so that ∫ ρ dz = 1; cumulative D(z) = the share of values ≤ z (0 … 1);
    * slope distribution: the same of the slopes (y_{k+1} − y_k)/Δx;
    * ACF G(τ_m) = 1/(N − m) Σ (y_k − ȳ)(y_{k+m} − ȳ), τ_m = mΔx, m < N/2;
    * HHCF H(τ_m) = 1/(N − m) Σ (y_{k+m} − y_k)², m < N/2;
    * PSDF, one-sided, k ≥ 0: W(k_j) = Δx / (π N ⟨w²⟩) · |Σ w_k (y_k − ȳ) e^{−i k_j x_k}|² (k_j = 2πj/(NΔx), the
      window ``window`` w), so that Σ_j W(k_j) Δk ≈ ⟨(y − ȳ)²⟩ — its integral over k ≥ 0 is the variance.

    ValueError for a curve of fewer than 3 points or no X range."""
    x, y = _sorted_finite(x, y)
    if x.size < 3 or x[-1] <= x[0]:
        raise ValueError("A statistical function needs a curve of at least 3 points over a range of X")
    grid, values = _resampled(x, y, max(1.0, float(oversample)))
    step = float(grid[1] - grid[0])
    n = values.size
    name = STATISTICAL_FUNCTIONS[kind]
    if kind in ("height", "height_cumulative", "slope", "slope_cumulative"):
        data = values if kind.startswith("height") else np.diff(values) / step
        count = int(bins) if bins and bins > 0 else max(10, int(math.sqrt(data.size)) + 1)
        low, high = float(data.min()), float(data.max())
        if high <= low:
            low, high = low - 0.5 * (abs(low) or 1.0), high + 0.5 * (abs(high) or 1.0)
        counts, edges = np.histogram(data, bins=count, range=(low, high))
        centres = 0.5 * (edges[:-1] + edges[1:])
        x_units = (0, 1) if kind.startswith("height") else (-1, 1)
        if kind.endswith("cumulative"):
            return StatisticalFunction(kind, edges[1:], np.cumsum(counts) / data.size, "z" if x_units == (0, 1)
                                       else "slope", "D", x_units, (0, 0))
        density = counts / (data.size * (edges[1] - edges[0]))
        return StatisticalFunction(kind, centres, density, "z" if x_units == (0, 1) else "slope", "ρ", x_units,
                                   (-x_units[0], -x_units[1]))
    d = values - values.mean()
    lags = np.arange(n // 2)
    if kind in ("acf", "hhcf"):
        length = 1 << int(math.ceil(math.log2(2 * n)))  # (zero-padded: no wrap-around in the correlation)
        spectrum = np.fft.rfft(d, length)
        products = np.fft.irfft(spectrum * np.conj(spectrum), length)[:n // 2]
        pairs = (n - lags).astype(float)
        if kind == "acf":
            return StatisticalFunction(kind, lags * step, products / pairs, "τ", "G", (1, 0), (0, 2))
        # H(m) = ⟨y_{k+m}²⟩ + ⟨y_k²⟩ − 2 G(m) over the pairs: the sums of squares of the two parts of the curve
        squares = np.concatenate([[0.0], np.cumsum(d * d)])
        tail = squares[n] - squares[lags]           # Σ of y_k² for k = m … n − 1
        head = squares[n - lags]                    # Σ of y_k² for k = 0 … n − 1 − m
        return StatisticalFunction(kind, lags * step, (tail + head - 2 * products) / pairs, "τ", "H", (1, 0), (0, 2))
    weights = {"none": np.ones(n), "hann": np.hanning(n), "blackman": np.blackman(n)}[window]
    spectrum = np.fft.rfft(weights * d)
    k = 2 * math.pi * np.fft.rfftfreq(n, step)
    power = step / (math.pi * n * float(np.mean(weights ** 2))) * np.abs(spectrum) ** 2
    power[0] *= 0.5  # (k = 0 and, for even n, the last: counted once in the one-sided sum)
    if n % 2 == 0:
        power[-1] *= 0.5
    return StatisticalFunction(kind, k, power, "k", "W", (-1, 0), (1, 2))
