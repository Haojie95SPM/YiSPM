# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Baselines, peaks and dips of curves (Advanced process ▸ Peaks/dips and baseline), no GUI code.

A baseline (:data:`BASELINE_MODES`) is found under (or over) a range of a curve
(:func:`baseline`), subtracted from it or divided into it (:func:`treat`), then the peaks and / or dips of the
treated curve are found (:func:`find_peaks`: local maximum, window search, 1st or 2nd derivative), each with its
centre, height, prominence, FWHM, and integrated (:func:`integrate_peaks`: area, centroid, limits).

For superconducting gaps measured by STS: *Polynomial (exclude a range)* fits the normal-state background outside
the gap and *Divide* normalises the conductance by it (or *Use Existing Dataset*: a spectrum measured above Tc or
Bc2), which takes away a background that makes the gap look different at +V and −V; :func:`gap_estimate` gives Δ
from the coherence peaks either side of zero bias.
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np

from .fitting import polynomial_fit

BASELINE_MODES = {"constant": "Constant", "user": "User Defined", "dataset": "Use Existing Dataset",
                  "shirley": "XPS (Shirley)", "end_points": "End Points Weighted", "straight": "Straight Line",
                  "als": "Asymmetric Least Squares Smoothing", "polynomial": "Polynomial (exclude a range)",
                  "none": "None (y = 0)"}
CONSTANTS = {"minimum": "Minimum", "maximum": "Maximum", "mean": "Mean", "median": "Median", "value": "Value"}
CONNECTIONS = {"line": "Line", "spline": "Spline", "pchip": "PCHIP (no overshoot)", "akima": "Akima",
               "fit": "Polynomial fit"}
TREATMENTS = {"subtract": "Subtract: y − baseline", "divide": "Divide: y ÷ baseline (normalised)"}
PEAK_DIRECTIONS = {"positive": "Positive (peaks)", "negative": "Negative (dips)", "both": "Both"}
PEAK_METHODS = {"local": "Local Maximum", "window": "Window Search", "first": "1st Derivative",
                "second": "2nd Derivative (hidden peaks)"}
INTEGRATION_LIMITS = {"baseline": "Where the peak meets the baseline (or the valley to the next peak)",
                      "width": "Centre ± a number of half widths (FWHM / 2)"}


@dataclasses.dataclass
class BaselineSettings:
    """How the baseline is found (:func:`baseline`) and treated (:func:`treat`)."""

    mode: str = "constant"
    # Constant: Y = the minimum / maximum / mean / median of the range, or a value
    constant: str = "minimum"
    value: float = 0.0
    # Straight Line: through the curve at x1 and x2 (None: the ends of the range), each the mean of `end_points`
    x1: float | None = None
    x2: float | None = None
    end_points: int = 1
    # End Points Weighted: a polynomial of `end_order` fitted to `percent` % of the points at each end
    percent: float = 10.0
    end_order: int = 1
    # Polynomial (exclude a range): a polynomial of `order` fitted outside `exclude` (from, to)
    order: int = 3
    exclude: tuple[float, float] | None = None
    # User Defined: anchor points (x, y) connected (`connect`; "fit": a polynomial of `anchor_order`)
    anchors: list[tuple[float, float]] = dataclasses.field(default_factory=list)
    connect: str = "spline"
    anchor_order: int = 3
    snap: bool = True  # the anchors on the curve (their y: the curve's at their x)
    # Use Existing Dataset: (x, y) of the baseline curve
    reference: tuple[np.ndarray, np.ndarray] | None = None
    # Asymmetric Least Squares Smoothing: log10 λ, asymmetry p, iterations; above: over the curve (dips)
    smoothness: float = 5.0
    asymmetry: float = 0.01
    iterations: int = 10
    above: bool = False
    # XPS (Shirley): points averaged at each end, iterations
    shirley_points: int = 1
    # Treatment
    treatment: str = "subtract"
    smooth: int = 0        # the baseline smoothed (adjacent averaging of this many points; 0: not)
    offset: float = 0.0    # added to the baseline


def sorted_range(x, y, low: float | None = None, high: float | None = None) -> tuple[np.ndarray, np.ndarray]:
    """The finite points of a curve from ``low`` to ``high`` (None: no limit), in rising x."""
    x, y = np.asarray(x, dtype=float).ravel(), np.asarray(y, dtype=float).ravel()
    keep = np.isfinite(x) & np.isfinite(y)
    if low is not None and high is not None:
        low, high = sorted((float(low), float(high)))
    if low is not None:
        keep &= x >= low
    if high is not None:
        keep &= x <= high
    order = np.argsort(x[keep], kind="stable")
    return x[keep][order], y[keep][order]


def moving_average(y: np.ndarray, points: int) -> np.ndarray:
    """Adjacent averaging of ``points`` points (odd; the ends: the points there)."""
    y = np.asarray(y, dtype=float)
    points = max(1, int(points) | 1)
    if points == 1 or y.size < 2:
        return y.copy()
    half = points // 2
    padded = np.concatenate([np.full(half, np.nan), y, np.full(half, np.nan)])
    windows = np.lib.stride_tricks.sliding_window_view(padded, points)
    ok = np.isfinite(windows)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(ok, windows, 0.0).sum(axis=1) / ok.sum(axis=1)


def savitzky_golay(y: np.ndarray, points: int) -> np.ndarray:
    """``y`` smoothed by a Savitzky–Golay filter of ``points`` points (2nd order: keeps the peak heights better
    than an average); unchanged for fewer than 3 points."""
    y = np.asarray(y, dtype=float)
    points = int(points) | 1
    if points < 3 or y.size < 3:
        return y.copy()
    from scipy.signal import savgol_filter  # here: keeps start-up quick

    return savgol_filter(y, min(points, y.size - (1 - y.size % 2)), 2, mode="interp")  # (odd, at most the points)


def _ends(x: np.ndarray, y: np.ndarray, points: int) -> tuple[tuple[float, float], tuple[float, float]]:
    """(x, y) of the first and last ``points`` points, averaged."""
    k = max(1, min(int(points), x.size))
    return (float(x[:k].mean()), float(y[:k].mean())), (float(x[-k:].mean()), float(y[-k:].mean()))


def constant_baseline(y: np.ndarray, how: str = "minimum", value: float = 0.0) -> float:
    """The value of a constant baseline: :data:`CONSTANTS` ``how`` of ``y``, or ``value``."""
    y = np.asarray(y, dtype=float)
    y = y[np.isfinite(y)]
    if how == "value" or not y.size:
        return float(value)
    return float({"minimum": np.min, "maximum": np.max, "mean": np.mean, "median": np.median}[how](y))


def straight_baseline(x: np.ndarray, y: np.ndarray, x1: float | None = None, x2: float | None = None,
                      points: int = 1) -> np.ndarray:
    """The straight line through the curve at ``x1`` and ``x2`` (None: its first and last points), the curve's
    value there the mean of ``points`` points."""
    if x.size < 2:
        return np.full(x.shape, float(y[0]) if y.size else np.nan)
    k = max(1, int(points))
    if x1 is None and x2 is None:
        (xa, ya), (xb, yb) = _ends(x, y, k)
    else:
        def at(position: float | None, end: int) -> tuple[float, float]:
            if position is None:
                return _ends(x, y, k)[end]
            if k == 1:
                return float(position), float(np.interp(position, x, y))
            i = int(np.argmin(np.abs(x - position)))
            return float(position), float(y[max(0, i - k // 2):min(x.size, i + k // 2 + 1)].mean())
        (xa, ya), (xb, yb) = at(x1, 0), at(x2, 1)
    if xb == xa:
        return np.full(x.shape, (ya + yb) / 2)
    return ya + (yb - ya) * (x - xa) / (xb - xa)


def end_points_baseline(x: np.ndarray, y: np.ndarray, percent: float = 10.0, order: int = 1) -> np.ndarray:
    """A polynomial of ``order`` (1: a straight line) fitted to the points at both ends of the range, each end
    ``percent`` % of the points."""
    k = max(1, int(round(x.size * float(percent) / 100.0)))
    use = np.zeros(x.size, dtype=bool)
    use[:k] = use[-k:] = True
    order = min(int(order), max(0, np.unique(x[use]).size - 1))
    return polynomial_fit(x[use], y[use], order).evaluate(x)


def polynomial_baseline(x: np.ndarray, y: np.ndarray, order: int = 3,
                        exclude: tuple[float, float] | None = None) -> np.ndarray:
    """A polynomial of ``order`` fitted to the curve outside ``exclude`` = (from, to) (e.g. the gap of a
    superconductor: the normal-state background)."""
    use = np.ones(x.size, dtype=bool)
    if exclude is not None:
        a, b = sorted(float(v) for v in exclude)
        use = ~((x > a) & (x < b))
    if use.sum() < 2:
        raise ValueError("Too few points outside the excluded range for the polynomial baseline")
    order = min(int(order), np.unique(x[use]).size - 1)
    return polynomial_fit(x[use], y[use], order).evaluate(x)


def find_anchors(x: np.ndarray, y: np.ndarray, count: int = 8, above: bool = False,
                 smooth: int = 0) -> list[tuple[float, float]]:
    """``count`` anchor points of a baseline: the first and last points of the curve and, between them, the
    lowest point (``above``: the highest) of each of ``count`` − 2 equal parts (of the curve smoothed by
    ``smooth`` points)."""
    if x.size == 0:
        return []
    values = savitzky_golay(y, smooth) if smooth >= 3 else y
    count = max(2, min(int(count), x.size))
    anchors = [(float(x[0]), float(values[0]))]
    inner = np.arange(1, x.size - 1)
    if count > 2 and inner.size:
        for part in np.array_split(inner, count - 2):
            if part.size:
                i = int(part[np.argmax(values[part]) if above else np.argmin(values[part])])
                anchors.append((float(x[i]), float(values[i])))
    anchors.append((float(x[-1]), float(values[-1])))
    return anchors


def anchor_baseline(x: np.ndarray, anchors: list[tuple[float, float]], connect: str = "spline",
                    order: int = 3) -> np.ndarray:
    """The baseline through the ``anchors`` (x, y): :data:`CONNECTIONS` ``connect``; outside the first and last
    anchors it stays at their value (``fit``: the polynomial continues)."""
    points = sorted((float(a), float(b)) for a, b in anchors if math.isfinite(a) and math.isfinite(b))
    unique: list[tuple[float, float]] = []
    for a, b in points:  # (anchors at the same x: their mean)
        if unique and a == unique[-1][0]:
            unique[-1] = (a, (unique[-1][1] + b) / 2)
        else:
            unique.append((a, b))
    if not unique:
        raise ValueError("Add anchor points for the baseline (Find, or Add and click on the graph)")
    ax, ay = np.array([p[0] for p in unique]), np.array([p[1] for p in unique])
    if ax.size == 1:
        return np.full(x.shape, ay[0])
    if connect == "fit":
        return polynomial_fit(ax, ay, min(int(order), ax.size - 1)).evaluate(x)
    inside = np.clip(x, ax[0], ax[-1])
    if connect == "line" or ax.size < 3:
        return np.interp(inside, ax, ay)
    from scipy import interpolate  # here: keeps start-up quick

    if connect == "pchip":
        return interpolate.PchipInterpolator(ax, ay)(inside)
    if connect == "akima" and ax.size >= 3:
        return interpolate.Akima1DInterpolator(ax, ay)(inside)
    return interpolate.CubicSpline(ax, ay, bc_type="natural")(inside)


def dataset_baseline(x: np.ndarray, reference: tuple[np.ndarray, np.ndarray] | None) -> np.ndarray:
    """Another curve (x, y) as the baseline, interpolated on ``x`` (no value outside its range)."""
    if reference is None:
        raise ValueError("Choose the curve to use as the baseline")
    rx, ry = sorted_range(*reference)
    if rx.size < 2:
        raise ValueError("The curve chosen as the baseline has too few points")
    return np.interp(x, rx, ry, left=np.nan, right=np.nan)


def als_baseline(y: np.ndarray, smoothness: float = 5.0, asymmetry: float = 0.01, iterations: int = 10,
                 above: bool = False) -> np.ndarray:
    """Asymmetric least squares smoothing (Eilers & Boelens 2005): the smooth curve z minimising
    Σ wᵢ (yᵢ − zᵢ)² + λ Σ (Δ²z)², the points above it weighted p (``asymmetry``), those below 1 − p, so that it
    follows the bottom of the curve (``above``: its top, for dips); λ = 10^``smoothness``."""
    y = np.asarray(y, dtype=float)
    n = y.size
    if n < 3:
        return y.copy()
    from scipy import sparse
    from scipy.sparse.linalg import spsolve

    lam = 10.0 ** float(smoothness)
    p = min(max(float(asymmetry), 1e-6), 0.5)
    second = sparse.diags([1.0, -2.0, 1.0], [0, -1, -2], shape=(n, n - 2))
    penalty = lam * (second @ second.T)
    w = np.ones(n)
    z = y.copy()
    for _ in range(max(1, int(iterations))):
        z = spsolve(sparse.csc_matrix(sparse.diags(w) + penalty), w * y)
        new = np.where((y < z) if above else (y > z), p, 1.0 - p)
        if np.array_equal(new, w):
            break
        w = new
    return np.asarray(z, dtype=float)


def shirley_baseline(x: np.ndarray, y: np.ndarray, points: int = 1, iterations: int = 50,
                     tolerance: float = 1e-6) -> np.ndarray:
    """Shirley background (XPS): from the curve's value at one end to its value at the other, rising in
    proportion to the area of the peak above it on the side of the higher end (iterated)."""
    if x.size < 3:
        return np.interp(x, x[[0, -1]], y[[0, -1]]) if x.size else y.copy()
    (_xa, ya), (_xb, yb) = _ends(x, y, points)
    b = np.full(x.size, min(ya, yb))
    for _ in range(max(1, int(iterations))):
        signal = y - b
        # area from each point to the right end
        cumulative = np.concatenate([[0.0], np.cumsum((signal[1:] + signal[:-1]) / 2 * np.diff(x))])
        total = cumulative[-1]
        if total == 0:
            break
        right_area = total - cumulative
        new = yb + (ya - yb) * right_area / total
        if np.max(np.abs(new - b)) <= tolerance * max(np.ptp(y), 1e-300):
            b = new
            break
        b = new
    return b


def baseline(x: np.ndarray, y: np.ndarray, settings: BaselineSettings) -> np.ndarray:
    """The baseline of the curve (x rising, finite: :func:`sorted_range`) as ``settings`` say, smoothed and
    offset (Baseline Treatment)."""
    mode = settings.mode
    if x.size == 0:
        return np.array([])
    if mode == "none":
        line = np.zeros(x.size)
    elif mode == "constant":
        line = np.full(x.size, constant_baseline(y, settings.constant, settings.value))
    elif mode == "straight":
        line = straight_baseline(x, y, settings.x1, settings.x2, settings.end_points)
    elif mode == "end_points":
        line = end_points_baseline(x, y, settings.percent, settings.end_order)
    elif mode == "polynomial":
        line = polynomial_baseline(x, y, settings.order, settings.exclude)
    elif mode == "user":
        anchors = snapped_anchors(x, y, settings.anchors) if settings.snap else settings.anchors
        line = anchor_baseline(x, anchors, settings.connect, settings.anchor_order)
    elif mode == "dataset":
        line = dataset_baseline(x, settings.reference)
    elif mode == "als":
        line = als_baseline(y, settings.smoothness, settings.asymmetry, settings.iterations, settings.above)
    elif mode == "shirley":
        line = shirley_baseline(x, y, settings.shirley_points)
    else:
        raise ValueError(f"Unknown baseline mode {mode!r}")
    if settings.smooth > 1:
        line = moving_average(line, settings.smooth)
    return line + float(settings.offset)


def snapped_anchors(x: np.ndarray, y: np.ndarray, anchors: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """The anchors moved onto the curve: their y the curve's at their x (anchors outside it: left out)."""
    if x.size == 0:
        return []
    return [(float(a), float(np.interp(a, x, y))) for a, _b in anchors if x[0] <= a <= x[-1]]


def treat(y: np.ndarray, line: np.ndarray, treatment: str = "subtract") -> np.ndarray:
    """The curve with its baseline taken away: y − baseline, or y ÷ baseline (``divide``)."""
    if treatment == "divide":
        with np.errstate(divide="ignore", invalid="ignore"):
            out = y / line
        out[~np.isfinite(out)] = np.nan
        return out
    return y - line


def reference_level(treatment: str, mode: str = "constant") -> float:
    """The level of the baseline in the treated curve: 0 after a subtraction, 1 after a division (none: 0)."""
    return 1.0 if treatment == "divide" and mode != "none" else 0.0


# ----------------------------------------------------------------------------- peaks
@dataclasses.dataclass
class PeakSettings:
    """How the peaks are found (:func:`find_peaks`)."""

    direction: str = "positive"
    method: str = "local"
    smooth: int = 0              # Savitzky–Golay points (0: none) before searching
    window: int = 5              # Window Search: the points each side
    min_height: float = 0.0      # % of the largest |y − reference| (0: no limit)
    min_prominence: float = 5.0  # % of the range of the curve (max − min)
    min_distance: float = 0.0    # between two peaks, in x units (0: no limit)
    max_peaks: int = 0           # the most prominent ones kept (0: all)
    refine: bool = True          # the centre from the parabola through the 3 points around the extremum


@dataclasses.dataclass
class Peak:
    """A peak (``sign`` +1) or a dip (−1) of a treated curve."""

    index: int
    sign: int
    x: float              # centre
    value: float          # the curve at the centre
    height: float         # value − the reference level (negative for a dip)
    prominence: float     # how far it stands out from the curve around it (positive)
    fwhm: float = math.nan
    half_left: float = math.nan   # x where the curve crosses half the height
    half_right: float = math.nan
    start: float = math.nan       # integration limits
    end: float = math.nan
    area: float = math.nan        # ∫ (y − reference) dx from start to end (negative for a dip)
    centroid: float = math.nan
    manual: bool = False          # added by hand

    @property
    def kind(self) -> str:
        return "peak" if self.sign > 0 else "dip"


def _crossing(x: np.ndarray, s: np.ndarray, i: int, step: int, stop: int) -> float:
    """x where s (signed so that it is positive at ``i``) first falls to 0 going from ``i`` by ``step`` up to
    ``stop`` (interpolated); NaN if it does not."""
    j = i
    while j != stop:
        k = j + step
        if s[k] <= 0:
            if s[j] == s[k]:
                return float(x[k])
            return float(x[j] + (x[k] - x[j]) * s[j] / (s[j] - s[k]))
        j = k
    return math.nan


def peak_at(x: np.ndarray, y: np.ndarray, index: int, sign: int, reference: float = 0.0, refine: bool = True,
            manual: bool = False) -> Peak:
    """The peak (``sign`` +1) or dip (−1) of the curve (x rising) at point ``index``: its centre (from the
    parabola through the 3 points around it with ``refine``), height above the reference level, prominence and
    FWHM."""
    n = x.size
    i = int(min(max(index, 0), n - 1))
    centre, value = float(x[i]), float(y[i])
    if refine and 0 < i < n - 1:
        a, b, c = np.polyfit(x[i - 1:i + 2] - x[i], y[i - 1:i + 2], 2)
        if a != 0 and sign * a < 0:  # the parabola turns the right way
            offset = -b / (2 * a)
            if x[i - 1] - x[i] <= offset <= x[i + 1] - x[i]:
                centre, value = float(x[i] + offset), float(c - b * b / (4 * a))
    signed = sign * y
    prominence = float(_prominences(signed, [i])[0]) if 0 < i < n - 1 else 0.0
    height = value - reference
    left = right = math.nan
    if sign * height > 0:  # (a peak under the reference level has no half height)
        half = sign * (y - (reference + height / 2))
        left = _crossing(x, half, i, -1, 0) if i > 0 else math.nan
        right = _crossing(x, half, i, 1, n - 1) if i < n - 1 else math.nan
    return Peak(index=i, sign=int(sign), x=centre, value=value, height=height, prominence=prominence,
                fwhm=right - left, half_left=left, half_right=right, manual=manual)


def _prominences(values: np.ndarray, indices) -> np.ndarray:
    """scipy's peak prominences, without its warning for points that are not maxima (prominence 0)."""
    import warnings

    from scipy.signal import peak_prominences

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return peak_prominences(values, np.asarray(indices, dtype=int))[0]


def _candidates(x: np.ndarray, signed: np.ndarray, settings: PeakSettings) -> tuple[np.ndarray, np.ndarray]:
    """(indices, the signal they stand out of) of the maxima of ``signed`` found by the settings' method: the
    curve itself, or for the 2nd derivative its curvature turned over (a shoulder stands out there, not in the
    curve)."""
    from scipy import ndimage, signal

    n = signed.size
    if settings.method == "window":
        w = max(1, int(settings.window))
        top = ndimage.maximum_filter1d(signed, 2 * w + 1, mode="nearest")
        low = ndimage.minimum_filter1d(signed, 2 * w + 1, mode="nearest")
        found = np.flatnonzero((signed == top) & (top > low))
        keep, last = [], -10 * n
        for i in found:  # (a flat top: its first point)
            if i - last > 1:
                keep.append(i)
            last = i
        return np.array(keep, dtype=int), signed
    if settings.method == "first":
        slope = np.gradient(signed, x)
        turns = np.flatnonzero((slope[:-1] > 0) & (slope[1:] <= 0))
        out = [j if signed[j] >= signed[j + 1] else j + 1 for j in turns]  # the higher point around the turn
        return np.unique(np.array(out, dtype=int)), signed
    if settings.method == "second":
        bending = -np.gradient(np.gradient(signed, x), x)
        found, _ = signal.find_peaks(bending, height=0.0)
        return found, bending
    found, _ = signal.find_peaks(signed)
    return found, signed


def find_peaks(x: np.ndarray, y: np.ndarray, settings: PeakSettings, reference: float = 0.0) -> list[Peak]:
    """The peaks and / or dips (:data:`PEAK_DIRECTIONS`) of the treated curve (x rising, finite), in rising x.
    Minimum prominence: of the curve (the 2nd derivative method: of its curvature), a share of its range."""
    if x.size < 3:
        return []
    smoothed = savitzky_golay(y, settings.smooth) if settings.smooth >= 3 else y
    signs = {"positive": (1,), "negative": (-1,), "both": (1, -1)}[settings.direction]
    largest = float(np.max(np.abs(smoothed - reference))) or 1.0
    found: list[tuple[float, int, int]] = []  # (prominence, index, sign)
    for sign in signs:
        signed = sign * smoothed
        candidates, standing = _candidates(x, signed, settings)
        candidates = candidates[(candidates > 0) & (candidates < x.size - 1)]
        if not candidates.size:
            continue
        span = float(np.ptp(standing)) or 1.0
        prominences = _prominences(standing, candidates)
        for i, prominence in zip(candidates, prominences):
            if prominence < settings.min_prominence / 100.0 * span:
                continue
            if settings.min_height > 0 and sign * (smoothed[i] - reference) < settings.min_height / 100.0 * largest:
                continue
            found.append((float(prominence), int(i), sign))
    found.sort(reverse=True)  # the most prominent first
    kept: list[tuple[float, int, int]] = []
    distance = max(0.0, float(settings.min_distance))
    for item in found:
        if distance > 0 and any(abs(x[item[1]] - x[other[1]]) < distance and other[2] == item[2] for other in kept):
            continue
        kept.append(item)
        if settings.max_peaks > 0 and len(kept) >= settings.max_peaks:
            break
    peaks = [peak_at(x, y, i, sign, reference, settings.refine) for _p, i, sign in kept]
    if settings.smooth >= 3 and settings.method != "second":  # (the extremum of the curve, next to the smoothed one)
        reach = max(1, int(settings.smooth) // 2)
        moved = []
        for peak in peaks:
            lo, hi = max(0, peak.index - reach), min(x.size, peak.index + reach + 1)
            best = lo + int(np.argmax(peak.sign * y[lo:hi]))
            moved.append(peak_at(x, y, best, peak.sign, reference, settings.refine) if best != peak.index else peak)
        peaks = moved
    return sorted(peaks, key=lambda p: p.x)


def integrate_peaks(x: np.ndarray, y: np.ndarray, peaks: list[Peak], reference: float = 0.0,
                    limits: str = "baseline", factor: float = 1.0) -> list[Peak]:
    """The peaks with their integration limits, area ∫ (y − reference) dx and centroid: :data:`INTEGRATION_LIMITS`
    ``limits`` — from the centre out to where the curve meets the reference level (or the lowest point between
    it and the next peak of its kind, or the end of the curve), or the centre ± ``factor`` × FWHM / 2."""
    from .spectra import integral_between

    out = []
    ordered = sorted(peaks, key=lambda p: p.x)
    for k, peak in enumerate(ordered):
        start = end = math.nan
        if limits == "width" and math.isfinite(peak.fwhm):
            start = peak.x - factor * peak.fwhm / 2
            end = peak.x + factor * peak.fwhm / 2
        else:
            signed = peak.sign * (y - reference)
            same = [p.index for p in ordered if p.sign == peak.sign and p is not peak]
            before = max([j for j in same if j < peak.index], default=0)
            after = min([j for j in same if j > peak.index], default=x.size - 1)
            start = _crossing(x, signed, peak.index, -1, before) if peak.index > before else math.nan
            end = _crossing(x, signed, peak.index, 1, after) if peak.index < after else math.nan
            if not math.isfinite(start):
                start = float(x[before + int(np.argmin(signed[before:peak.index + 1]))])
            if not math.isfinite(end):
                end = float(x[peak.index + int(np.argmin(signed[peak.index:after + 1]))])
        start, end = max(start, float(x[0])), min(end, float(x[-1]))
        area = integral_between(x, y - reference, start, end) if end > start else 0.0
        moment = integral_between(x, x * (y - reference), start, end) if end > start else 0.0
        centroid = moment / area if area else math.nan
        out.append(dataclasses.replace(peak, start=start, end=end, area=area, centroid=centroid))
    return out


def gap_estimate(peaks: list[Peak], x: np.ndarray | None = None, y: np.ndarray | None = None,
                 centre: float = 0.0) -> dict | None:
    """The superconducting gap from the coherence peaks: the highest peak each side of ``centre`` (zero bias);
    None without a peak on both sides.  Δ = (x₊ − x₋) / 2, their centre (x₊ + x₋) / 2 (an offset of the bias),
    the ratio of their heights h₊ / h₋ (the asymmetry), and with the curve (x, y): its value at their centre
    (e.g. the zero-bias conductance of a normalised spectrum)."""
    left = [p for p in peaks if p.sign > 0 and p.x < centre]
    right = [p for p in peaks if p.sign > 0 and p.x > centre]
    if not left or not right:
        return None
    minus, plus = max(left, key=lambda p: p.height), max(right, key=lambda p: p.height)
    middle = (plus.x + minus.x) / 2
    result = {"delta": (plus.x - minus.x) / 2, "centre": middle, "minus": minus, "plus": plus,
              "ratio": plus.height / minus.height if minus.height else math.nan,
              "value_ratio": plus.value / minus.value if minus.value else math.nan}
    if x is not None and y is not None and x.size >= 2:
        result["at_centre"] = float(np.interp(middle, x, y))
    return result
