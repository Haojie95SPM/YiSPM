# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Nonlinear least-squares fits of curves (Advanced process ▸ Fitting ▸ Nonlinear curve fit), no GUI code.

A function of :data:`FUNCTIONS` — the basic functions: exponential decays, growths and associations, peaks
(Gauss, Lorentz, Voigt, Beta...), sigmoids, hyperbolas, a power law, a rational function, the Poisson and log-normal
distributions, a pulse, a sine, and the interatomic force laws of FM-AFM force spectroscopy (Morse, Lennard-Jones:
their force and their potential, x the tip–sample distance) — fitted to the points of a curve by the
Levenberg–Marquardt algorithm, each point
weighted, any parameter fixed at a value or kept within bounds.  Each function brings

* its parameters (name, meaning, unit, default bounds — e.g. the widths of the peaks > 0 — and those fixed at first,
  e.g. x0 of the growths, which only rescales the amplitudes) and their starting values found from the data
  (:meth:`FitFunction.initialize`): the top or bottom of a peak and its width at half height, the time constants of
  the exponentials from a search on a grid (the amplitudes solved exactly for each), the dominant frequency of a
  sine...;
* its derived parameters (FWHM and height of the peaks, rates and half-lives of the decays...), with their errors.

:func:`nonlinear_fit` makes the iterations — one, or until the reduced χ² changes by less than the tolerance
between two of them — and gives a :class:`NonlinearFit`: as :class:`.fitting.PolynomialFit`, the parameters with
their standard errors, t-values, Prob>|t|, confidence limits and dependency (near 1: a parameter the others can
replace), the statistics, the ANOVA table, the residuals, the confidence and prediction bands, X found from Y and Y
from X.  The derivatives with respect to the parameters are numerical (central differences); the errors are the
asymptotic ones, from the curvature of χ² at its minimum.
"""

from __future__ import annotations

import dataclasses
import functools
import inspect
import itertools
import math
from typing import Callable

import numpy as np

from .fitting import _f_probability, _t_probability, _t_quantile, fit_mask

MAX_ITERATIONS = 400   # iterations of Fit until converged (at most)
TOLERANCE = 1e-9       # converged: the reduced χ² changed by less than this (relative) between two iterations
INIT_POINTS = 4000     # more points: a subset of them for the starting values (the grid searches)
LN2 = math.log(2.0)
VOIGT_FWHM = 0.5346 + math.sqrt(0.2166 + 1.0)  # FWHM of a Voigt peak with wG = wL = 1


# ------------------------------------------------------------------------ parameters
@dataclasses.dataclass(frozen=True)
class Parameter:
    """A parameter of a function: its name, meaning, unit (``kind``: "x", "y", "xy" — y·x, the area of a peak —,
    "1/x", "y/x", "y/x2", "y/x3", "E" — an energy, eV for x in V —, "K" — a temperature — or "" — none or one that
    depends on another parameter), default bounds (None: none; ``strict``: the bound itself excluded, e.g. a width
    > 0) and fixed at first."""

    name: str
    meaning: str
    kind: str = ""
    lower: float | None = None
    upper: float | None = None
    strict: bool = True
    fixed: bool = False


@dataclasses.dataclass(frozen=True)
class Bound:
    """The bounds of a parameter (None: none); ``*_strict``: the bound itself excluded (<, else ≤)."""

    lower: float | None = None
    upper: float | None = None
    lower_strict: bool = True
    upper_strict: bool = True


def parameter_unit(kind: str, x_unit: str, y_unit: str) -> str:
    """The unit of a parameter (or derived parameter) of ``kind`` (see :class:`Parameter`)."""
    if kind == "x":
        return x_unit
    if kind == "y":
        return y_unit
    if kind == "xy":
        return f"{y_unit}·{x_unit}" if y_unit and x_unit else (y_unit or x_unit)
    if kind == "1/x":
        return f"1/{x_unit}" if x_unit else ""
    if kind in ("y/x", "y/x2", "y/x3"):
        if not x_unit:
            return y_unit
        x_part = x_unit + {"y/x": "", "y/x2": "²", "y/x3": "³"}[kind]
        return f"{y_unit}/{x_part}" if y_unit else f"1/{x_part}"
    if kind == "E":  # (an energy of the bias axis: eV for V)
        return {"V": "eV", "mV": "meV", "µV": "µeV", "uV": "µeV"}.get(x_unit, f"e·{x_unit}" if x_unit else "")
    if kind == "K":
        return "K"
    if kind == "deg":  # (an angle in degrees: the force–distance models' tip angles)
        return "°"
    if kind == "V":    # (a voltage: the electrostatic force model)
        return "V"
    return ""


def _kind_scale(kind: str, x_scale: float, y_scale: float) -> float:
    """The typical size of a parameter of ``kind`` for data spanning ``x_scale`` and ``y_scale``."""
    return {"x": x_scale, "y": y_scale, "xy": x_scale * y_scale, "1/x": 1.0 / x_scale, "y/x": y_scale / x_scale,
            "y/x2": y_scale / x_scale ** 2, "y/x3": y_scale / x_scale ** 3, "E": x_scale}.get(kind, 1.0)


def _data_scales(x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    x_scale = float(max(np.ptp(x), np.max(np.abs(x)))) if x.size else 1.0
    y_scale = float(max(np.ptp(y), np.max(np.abs(y)))) if y.size else 1.0
    return (x_scale if x_scale > 0 and math.isfinite(x_scale) else 1.0,
            y_scale if y_scale > 0 and math.isfinite(y_scale) else 1.0)


# ------------------------------------------------------------------------- functions
@dataclasses.dataclass(frozen=True)
class FitFunction:
    """A function to fit: y = ``model``(x, parameters) (see the module's description)."""

    name: str
    category: str
    description: str
    formula: str                                       # as shown, e.g. "y = y0 + A1·exp(−x/t1)"
    parameters: tuple[Parameter, ...]
    model: Callable[[np.ndarray, np.ndarray], np.ndarray]
    guess: Callable[[np.ndarray, np.ndarray, dict], list]   # (x, y sorted by x, fixed values) -> starting values
    sample: tuple[float, float, tuple[float, ...]]     # the sample curve: x from, to and its parameters
    derived: tuple[tuple[str, str, Callable[[np.ndarray], float]], ...] = ()   # (name, unit kind, of the values)
    latex: str = ""                                    # the formula as printed (LaTeX math; lines: "\n")

    @property
    def names(self) -> list[str]:
        return [p.name for p in self.parameters]

    def evaluate(self, x, values) -> np.ndarray:
        """y at ``x`` with the parameters ``values`` (NaN where it cannot be computed)."""
        x = np.asarray(x, dtype=float)
        with np.errstate(all="ignore"):
            y = self.model(x, np.asarray(values, dtype=float))
        return np.broadcast_to(np.asarray(y, dtype=float), x.shape).copy()

    def default_bounds(self) -> list[Bound]:
        return [Bound(p.lower, p.upper, p.strict, p.strict) for p in self.parameters]

    def scales(self, x_scale: float, y_scale: float, values=None) -> np.ndarray:
        """The typical size of each parameter (from its unit) for data spanning ``x_scale`` and ``y_scale``: the
        steps of the numerical derivatives, the margin inside an excluded bound."""
        return np.array([_kind_scale(p.kind, x_scale, y_scale) for p in self.parameters])

    def initialize(self, x, y, fixed: dict[int, float] | None = None, bounds: list[Bound] | None = None
                   ) -> np.ndarray:
        """Starting values of the parameters for the points (x, y) (see the module's description); ``fixed``:
        index -> value of the parameters kept at a value; within ``bounds`` (None: the function's)."""
        x, y = np.asarray(x, dtype=float).ravel(), np.asarray(y, dtype=float).ravel()
        keep = np.isfinite(x) & np.isfinite(y)
        x, y = x[keep], y[keep]
        order = np.argsort(x, kind="stable")
        x, y = x[order], y[order]
        if x.size > INIT_POINTS:
            pick = np.linspace(0, x.size - 1, INIT_POINTS).round().astype(int)
            x, y = x[pick], y[pick]
        fixed = {int(k): float(v) for k, v in (fixed or {}).items() if v is not None and math.isfinite(v)}
        count = len(self.parameters)
        values = np.full(count, np.nan)
        if x.size >= 2:
            try:
                with np.errstate(all="ignore"):
                    values = np.asarray(self.guess(x, y, fixed), dtype=float)
            except (ValueError, ZeroDivisionError, np.linalg.LinAlgError, FloatingPointError):
                values = np.full(count, np.nan)
        sample = np.asarray(self.sample[2], dtype=float)
        values = np.where(np.isfinite(values), values, sample)
        for k, value in fixed.items():
            if 0 <= k < count:
                values[k] = value
        x_scale, y_scale = _data_scales(x, y) if x.size else (1.0, 1.0)
        low, high = _limits(bounds or self.default_bounds(), self.scales(x_scale, y_scale, values))
        return np.clip(values, low, high)

    def source(self) -> str:
        """The code of the function and of its starting values (the Code tab)."""
        parts = []
        for part in (self.model, self.guess):
            try:
                parts.append(inspect.getsource(getattr(part, "func", part)).rstrip())  # (a partial: its function)
            except (OSError, TypeError):
                pass
        return "\n\n\n".join(parts)

    def derived_values(self, values) -> list[tuple[str, str, float]]:
        """(name, unit kind, value) of the derived parameters."""
        values = np.asarray(values, dtype=float)
        return [(name, kind, _value_of(function, values)) for name, kind, function in self.derived]


def _value_of(function: Callable[[np.ndarray], float], values: np.ndarray) -> float:
    """A derived parameter (NaN if it cannot be computed)."""
    with np.errstate(all="ignore"):
        try:
            return float(function(values))
        except (ValueError, ZeroDivisionError, OverflowError):
            return math.nan


def _limits(bounds: list[Bound], scales: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The lowest and highest values allowed (an excluded bound: a hair inside it)."""
    low, high = np.full(len(bounds), -np.inf), np.full(len(bounds), np.inf)
    for k, bound in enumerate(bounds):
        margin = 1e-9 * max(abs(bound.lower or 0.0), abs(bound.upper or 0.0), float(scales[k]))
        if bound.lower is not None and math.isfinite(bound.lower):
            low[k] = bound.lower + (margin if bound.lower_strict else 0.0)
        if bound.upper is not None and math.isfinite(bound.upper):
            high[k] = bound.upper - (margin if bound.upper_strict else 0.0)
        if low[k] > high[k]:
            raise ValueError(f"The bounds of parameter {k + 1} leave no value (lower > upper)")
    return low, high


# --------------------------------------------------- starting values: helpers
def _smooth(y: np.ndarray) -> np.ndarray:
    """A light moving average (n/50 points) that keeps the ends."""
    width = max(1, y.size // 50)
    if width < 2:
        return y.copy()
    kernel = np.ones(width) / width
    return np.convolve(y, kernel, mode="same") / np.convolve(np.ones(y.size), kernel, mode="same")


def _peak(x: np.ndarray, y: np.ndarray) -> tuple[float, float, float, float]:
    """(baseline, centre, height, FWHM) of the largest peak — or dip (height < 0) — of the points sorted by x: up or
    down as the values stand out from those at the ends."""
    s = _smooth(y)
    low, high = float(s.min()), float(s.max())
    ends = max(1, s.size // 20)
    edge = float(np.mean(np.concatenate([s[:ends], s[-ends:]])))
    up = high - edge >= edge - low
    base = low if up else high
    k = int(np.argmax(s) if up else np.argmin(s))
    height = float(s[k] - base)
    above = (1.0 if up else -1.0) * (s - (base + height / 2)) >= 0
    left = right = k
    while left > 0 and above[left - 1]:
        left -= 1
    while right < s.size - 1 and above[right + 1]:
        right += 1
    if left == 0 and right < s.size - 1:  # (the left half beyond the points: as the right one)
        width = 2 * (x[right] - x[k])
    elif right == s.size - 1 and left > 0:
        width = 2 * (x[k] - x[left])
    else:
        width = x[right] - x[left]
    span = float(x[-1] - x[0]) or 1.0
    step = span / max(s.size - 1, 1)
    width = float(width) if width > 0 else span / 10
    return base, float(x[k]), height, max(width, step)


def _linear(columns: list[np.ndarray], y: np.ndarray) -> tuple[np.ndarray, float]:
    """Least squares y ≈ Σ c_k column_k: (c, residual sum of squares); RSS inf if the columns are not finite."""
    matrix = np.stack(columns, axis=1)
    if not np.all(np.isfinite(matrix)):
        return np.full(len(columns), np.nan), math.inf
    c = np.linalg.lstsq(matrix, y, rcond=None)[0]
    rss = float(np.sum((matrix @ c - y) ** 2))
    return c, rss if math.isfinite(rss) else math.inf


def _time_constants(x: np.ndarray, count: int) -> list[tuple[float, ...]]:
    """Rising combinations of ``count`` time constants spread from a hundredth to ten times the range of x."""
    span = float(x[-1] - x[0]) or 1.0
    grid = np.geomspace(span / 300, span * 30, 48) if count == 1 else \
        np.geomspace(span / 100, span * 10, 24 if count == 2 else 14)
    return list(itertools.combinations(grid, count))


def _exponentials(x: np.ndarray, y: np.ndarray, count: int, basis: Callable) -> tuple[np.ndarray, tuple]:
    """y ≈ c0 + Σ c_k basis(x, t_k): the time constants t_k of the grid that leave the smallest residual sum of
    squares (the c solved exactly for each): (c, t)."""
    best = (math.inf, None, None)
    with np.errstate(all="ignore"):
        for taus in _time_constants(x, count):
            c, rss = _linear([np.ones_like(x)] + [basis(x, t) for t in taus], y)
            if rss < best[0]:
                best = (rss, c, taus)
    if best[1] is None:
        raise ValueError("no exponential found")
    return best[1], best[2]


def _step(x: np.ndarray, y: np.ndarray) -> tuple[float, float, float, float]:
    """(level at the start, level at the end, x of the middle, slope there) of a step (sigmoid)."""
    s = _smooth(y)
    ends = max(1, s.size // 10)
    first, last = float(np.mean(s[:ends])), float(np.mean(s[-ends:]))
    middle = (first + last) / 2
    crossing = np.flatnonzero(np.diff(np.sign(s - middle)) != 0)
    if crossing.size:
        k = int(crossing[np.argmin(np.abs(crossing - s.size / 2))])
        a, b = s[k] - middle, s[k + 1] - middle
        centre = float(x[k] + (x[k + 1] - x[k]) * a / (a - b)) if a != b else float(x[k])
    else:
        centre = float(np.median(x))
    span = float(x[-1] - x[0]) or 1.0
    near = np.abs(x - centre) <= span / 10
    if near.sum() < 3:
        near = np.argsort(np.abs(x - centre))[:3]
    slope = float(np.polyfit(x[near], s[near], 1)[0]) if np.ptp(x[near]) > 0 else 0.0
    return first, last, centre, slope


# ------------------------------------------------- the functions and their starting values
def _allometric1(x, v):
    a, b = v
    return a * np.power(x, b)


def _allometric1_guess(x, y, fixed):
    sign = 1.0 if np.median(y) >= 0 else -1.0
    ok = (x > 0) & (sign * y > 0)
    if ok.sum() < 2:
        return [float(np.mean(y)), 1.0]
    b, log_a = np.polyfit(np.log(x[ok]), np.log(sign * y[ok]), 1)
    return [sign * math.exp(log_a), b]


def _beta(x, v):
    y0, xc, A, w1, w2, w3 = v
    t = (x - xc) / w1
    s = w2 + w3 - 2
    left, right = 1 + s / (w2 - 1) * t, 1 - s / (w3 - 1) * t
    inside = (left > 0) & (right > 0)  # (outside its support the peak is zero)
    return y0 + A * np.where(inside, np.abs(left) ** (w2 - 1) * np.abs(right) ** (w3 - 1), 0.0)


def _beta_guess(x, y, fixed):
    base, centre, height, fwhm = _peak(x, y)
    return [base, centre, height, 2.5 * fwhm, 5.0, 5.0]  # (w2 = w3 = 5: FWHM ≈ 0.4 w1)


def _boltzmann(x, v):
    from scipy import special

    A1, A2, x0, dx = v
    return A2 + (A1 - A2) * special.expit(-(x - x0) / dx)  # (A1 − A2) / (1 + exp((x − x0)/dx)) + A2


def _boltzmann_guess(x, y, fixed):
    first, last, centre, slope = _step(x, y)
    span = float(x[-1] - x[0]) or 1.0
    dx = (last - first) / (4 * slope) if slope else span / 10
    return [first, last, centre, dx if math.isfinite(dx) and dx != 0 else span / 10]


def _dhyperbl(x, v):
    P1, P2, P3, P4, P5 = v
    return P1 * x / (P2 + x) + P3 * x / (P4 + x) + P5 * x


def _dhyperbl_guess(x, y, fixed):
    best = (math.inf, None, None)
    span = float(np.max(np.abs(x))) or 1.0
    with np.errstate(all="ignore"):
        for P2, P4 in itertools.combinations(np.geomspace(span / 1000, span * 100, 20), 2):
            c, rss = _linear([x / (P2 + x), x / (P4 + x), x], y)
            if rss < best[0]:
                best = (rss, c, (P2, P4))
    c, (P2, P4) = best[1], best[2]
    return [c[0], P2, c[1], P4, c[2]]


def _expassoc(x, v):
    y0, A1, t1, A2, t2 = v
    return y0 + A1 * -np.expm1(-x / t1) + A2 * -np.expm1(-x / t2)


def _expassoc_guess(x, y, fixed):
    c, (t1, t2) = _exponentials(x, y, 2, lambda x, t: -np.expm1(-x / t))
    return [c[0], c[1], t1, c[2], t2]


def _expdec(x, v):
    """y0 + Σ A_k exp(−x/t_k) (ExpDec1, ExpDec2, ExpDec3: v = y0, A1, t1, A2, t2...)."""
    y = np.full(np.shape(x), v[0], dtype=float)
    for A, t in zip(v[1::2], v[2::2]):
        y = y + A * np.exp(-x / t)
    return y


def _expdec_guess(x, y, fixed, count=1):
    x0 = float(x[0])  # (the exponentials from the first point: no overflow)
    c, taus = _exponentials(x, y, count, lambda x, t: np.exp(-(x - x0) / t))
    values = [c[0]]
    for amplitude, t in zip(c[1:], taus):
        values += [amplitude * math.exp(min(x0 / t, 700.0)), t]
    return values


def _expgrow(x, v):
    """y0 + Σ A_k exp((x − x0)/t_k) (ExpGrow1, ExpGrow2: v = y0, x0, A1, t1, A2, t2)."""
    y0, x0 = v[0], v[1]
    y = np.full(np.shape(x), y0, dtype=float)
    for A, t in zip(v[2::2], v[3::2]):
        y = y + A * np.exp((x - x0) / t)
    return y


def _expgrow_guess(x, y, fixed, count=1):
    x0 = fixed.get(1, float(x[0]))
    c, taus = _exponentials(x, y, count, lambda x, t: np.exp((x - x0) / t))
    values = [c[0], x0]
    for amplitude, t in zip(c[1:], taus):
        values += [amplitude, t]
    return values


def _gauss(x, v):
    y0, xc, w, A = v
    return y0 + A / (w * math.sqrt(math.pi / 2)) * np.exp(-2 * ((x - xc) / w) ** 2)


def _gauss_guess(x, y, fixed):
    base, centre, height, fwhm = _peak(x, y)
    w = fwhm / math.sqrt(2 * LN2)
    return [base, centre, w, height * w * math.sqrt(math.pi / 2)]


def _gaussamp(x, v):
    y0, xc, w, A = v
    return y0 + A * np.exp(-((x - xc) ** 2) / (2 * w * w))


def _gaussamp_guess(x, y, fixed):
    base, centre, height, fwhm = _peak(x, y)
    return [base, centre, fwhm / (2 * math.sqrt(2 * LN2)), height]


def _hyperbl(x, v):
    P1, P2 = v
    return P1 * x / (P2 + x)


def _hyperbl_guess(x, y, fixed):
    best = (math.inf, None, None)
    span = float(np.max(np.abs(x))) or 1.0
    with np.errstate(all="ignore"):
        for P2 in np.geomspace(span / 1000, span * 100, 60):
            c, rss = _linear([x / (P2 + x)], y)
            if rss < best[0]:
                best = (rss, c, P2)
    return [best[1][0], best[2]]


def _logistic(x, v):
    A1, A2, x0, p = v
    return A2 + (A1 - A2) / (1 + np.power(x / x0, p))


def _logistic_guess(x, y, fixed):
    first, last, centre, slope = _step(x, y)
    if not centre > 0:
        positive = x[x > 0]
        centre = float(np.median(positive)) if positive.size else 1.0
    p = abs(4 * centre * slope / (last - first)) if last != first else 1.0
    return [first, last, centre, p if math.isfinite(p) and p > 0 else 1.0]


def _lognormal(x, v):
    y0, xc, w, A = v
    positive = x > 0
    safe = np.where(positive, x, 1.0)
    peak = A / (math.sqrt(2 * math.pi) * w * safe) * np.exp(-np.log(safe / xc) ** 2 / (2 * w * w))
    return y0 + np.where(positive, peak, 0.0)  # (no values at x ≤ 0)


def _lognormal_guess(x, y, fixed):
    positive = x > 0
    if positive.sum() >= 3:
        x, y = x[positive], y[positive]
    base, top, height, fwhm = _peak(x, y)
    top = top if top > 0 else float(np.median(x[x > 0])) if np.any(x > 0) else 1.0
    left, right = top - fwhm / 2, top + fwhm / 2
    w = math.log(right / left) / (2 * math.sqrt(2 * LN2)) if left > 0 else 0.5
    xc = top * math.exp(w * w)  # (the top of the curve is at xc·exp(−w²))
    return [base, xc, w, height * math.sqrt(2 * math.pi) * w * xc * math.exp(-w * w / 2)]


def _lorentz(x, v):
    y0, xc, w, A = v
    return y0 + 2 * A / math.pi * w / (4 * (x - xc) ** 2 + w * w)


def _lorentz_guess(x, y, fixed):
    base, centre, height, fwhm = _peak(x, y)
    return [base, centre, fwhm, height * math.pi * fwhm / 2]


def _poisson(x, v):
    from scipy import special

    y0, r = v
    by_log = np.exp(x * np.log(r) - r - special.gammaln(x + 1))  # (no overflow for large x)
    direct = np.power(r, x) * np.exp(-r) / special.gamma(x + 1)
    return y0 + np.where(x + 1 > 0, by_log, direct)  # e^(−r)·r^x / x!


def _poisson_guess(x, y, fixed):
    base = float(np.min(y))
    weight = y - base
    total = float(np.sum(weight))
    r = float(np.sum(x * weight) / total) if total > 0 else float(x[np.argmax(y)])
    return [base, r if r > 0 else 1.0]


def _pulse(x, v):
    y0, x0, A, t1, P, t2 = v
    u = x - x0
    after = u >= 0
    u = np.where(after, u, 0.0)
    return y0 + np.where(after, A * np.power(-np.expm1(-u / t1), P) * np.exp(-u / t2), 0.0)  # (y0 before x0)


def _pulse_guess(x, y, fixed):
    s = _smooth(y)
    ends = max(1, s.size // 10)
    base = float(np.median(s[:ends]))
    k = int(np.argmax(s - base))
    height = float(s[k] - base)
    span = float(x[-1] - x[0]) or 1.0
    step = span / max(s.size - 1, 1)
    before = np.flatnonzero(s[:k + 1] - base < 0.1 * height)
    x0 = float(x[before[-1]]) if before.size else float(x[0])
    after = np.flatnonzero(s[k:] - base < height / math.e)
    t1 = max((float(x[k]) - x0) / 2, step)
    t2 = max(float(x[k + after[0]] - x[k]) if after.size else span / 2, step)
    u = np.linspace(0.0, 10 * (t1 + t2), 2000)
    shape = float(np.max(-np.expm1(-u / t1) * np.exp(-u / t2)))
    return [base, x0, abs(height) / shape if shape > 0 else abs(height), t1, 1.0, t2]


def _rational0(x, v):
    a, b, c = v
    return (b + c * x) / (1 + a * x)


def _rational0_guess(x, y, fixed):
    coefficients, rss = _linear([np.ones_like(x), x, -x * y], y)  # y = b + c·x − a·(x·y)
    if not math.isfinite(rss):
        return [0.0, float(np.mean(y)), 0.0]
    b, c, a = coefficients
    return [a, b, c]


def _sine(x, v):
    xc, w, A, y0 = v
    return y0 + A * np.sin(np.pi * (x - xc) / w)


def _sine_guess(x, y, fixed):
    span = float(x[-1] - x[0]) or 1.0
    count = max(64, x.size)
    even = np.linspace(x[0], x[-1], count)
    spectrum = np.abs(np.fft.rfft(np.interp(even, x, y) - np.mean(y)))
    k = int(np.argmax(spectrum[1:]) + 1) if spectrum.size > 1 else 1
    step = 1.0 / span  # (frequencies in cycles per unit of x)
    best = (math.inf, None, None)
    for f in np.linspace(max(k - 1, 0.25) * step, (k + 1) * step, 81):
        c, rss = _linear([np.ones_like(x), np.sin(2 * np.pi * f * x), np.cos(2 * np.pi * f * x)], y)
        if rss < best[0]:
            best = (rss, c, f)
    (y0, a, b), f = best[1], best[2]
    w = 1 / (2 * f)  # A·sin(π(x − xc)/w) = a·sin(2πfx) + b·cos(2πfx)
    return [math.atan2(-b, a) * w / math.pi, w, math.hypot(a, b), y0]


def _voigt(x, v):
    from scipy import special

    y0, xc, A, wG, wL = v
    return y0 + A * special.voigt_profile(x - xc, wG / (2 * math.sqrt(2 * LN2)), wL / 2)


def _voigt_guess(x, y, fixed):
    from scipy import special

    base, centre, height, fwhm = _peak(x, y)
    w = fwhm / VOIGT_FWHM
    top = float(special.voigt_profile(0.0, w / (2 * math.sqrt(2 * LN2)), w / 2))
    return [base, centre, height / top, w, w]


def _voigt_height(v):
    from scipy import special

    return v[2] * float(special.voigt_profile(0.0, v[3] / (2 * math.sqrt(2 * LN2)), v[4] / 2))


# -- interatomic force laws (FM-AFM force spectroscopy; x: the tip–sample distance, larger farther from the surface).
#    Morse: U = E·[(1 − e^(−(x − ze)/λ))² − 1]; Lennard-Jones (12-6): U = E·[(de/d)¹² − 2·(de/d)⁶], d = x − z0 (z0: where
#    the repulsion diverges); their forces F = −dU/dx share their parameters (E: the depth of the well).
_MORSE_HALF = math.log(2.0 + math.sqrt(2.0)) - LN2  # (x − ze)/λ from the strongest attraction to half of it: 1.228
_LJ_T = (7.0 / 13.0) ** (1.0 / 6.0)                 # de/d at the strongest attraction of the Lennard-Jones force
_LJ_C = _LJ_T ** 13 - _LJ_T ** 7                    # F_min = 12·E·_LJ_C/de (negative)


def _lj_half_force() -> float:
    """de/d where the Lennard-Jones force is half its strongest attraction, beyond it (farther)."""
    t = np.linspace(0.05, _LJ_T, 20001)
    h = (t ** 13 - t ** 7) / _LJ_C  # 0 … 1, rising with t
    return float(np.interp(0.5, h, t))


_LJ_T_HALF = _lj_half_force()
_LJ_POT_HALF = (1.0 - math.sqrt(0.5)) ** (1.0 / 6.0)  # de/d where the Lennard-Jones potential is half its depth


def _far_half(x: np.ndarray, y: np.ndarray, i: int) -> float:
    """x where ``y``, past its minimum at index ``i`` (towards larger x), comes back to half of it (the last x if
    never)."""
    j = next((k for k in range(i + 1, len(y)) if y[k] >= y[i] / 2), len(y) - 1)
    return float(x[j])


def _morse_force(x, v):
    e, ze, lam = v
    u = np.exp(-(x - ze) / lam)
    return -(2 * e / lam) * (u - u * u)


def _morse_force_guess(x, y, fixed):
    i = int(np.nanargmin(y))
    lam = max((_far_half(x, y, i) - x[i]) / _MORSE_HALF, (x[-1] - x[0]) / 50)
    return [-2 * lam * float(y[i]), float(x[i]) - lam * LN2, lam]


def _morse_potential(x, v):
    e, ze, lam = v
    u = np.exp(-(x - ze) / lam)
    return e * ((1 - u) ** 2 - 1)


def _morse_potential_guess(x, y, fixed):
    i = int(np.nanargmin(y))
    lam = max((_far_half(x, y, i) - x[i]) / _MORSE_HALF, (x[-1] - x[0]) / 50)
    return [-float(y[i]), float(x[i]), lam]


def _lj_force(x, v):
    e, de, z0 = v
    d = np.where(x > z0, x - z0, np.nan)
    t = de / d
    return 12 * e / d * (t ** 12 - t ** 6)


def _lj_force_guess(x, y, fixed):
    i = int(np.nanargmin(y))
    de = max((_far_half(x, y, i) - x[i]) / (1 / _LJ_T_HALF - 1 / _LJ_T), (x[-1] - x[0]) / 50)
    return [float(y[i]) * de / (12 * _LJ_C), de, float(x[i]) - de / _LJ_T]


def _lj_potential(x, v):
    e, de, z0 = v
    d = np.where(x > z0, x - z0, np.nan)
    t6 = (de / d) ** 6
    return e * (t6 * t6 - 2 * t6)


def _lj_potential_guess(x, y, fixed):
    i = int(np.nanargmin(y))
    de = max((_far_half(x, y, i) - x[i]) / (1 / _LJ_POT_HALF - 1), (x[-1] - x[0]) / 50)
    return [-float(y[i]), de, float(x[i]) - de]


def _p(name, meaning, kind="", lower=None, upper=None, fixed=False):
    return Parameter(name, meaning, kind, lower, upper, True, fixed)


def _decay_derived(count: int) -> tuple:
    out = ()
    for k in range(1, count + 1):
        t = 2 * k  # (the index of t_k in y0, A1, t1, A2, t2...)
        out += ((f"k{k}", "1/x", lambda v, t=t: 1 / v[t]), (f"Half-life {k}", "x", lambda v, t=t: v[t] * LN2))
    return out


def _decay(count: int) -> FitFunction:
    params = (_p("y0", "offset", "y"),)
    for k in range(1, count + 1):
        params += (_p(f"A{k}", f"amplitude {k}", "y"), _p(f"t{k}", f"time constant {k}", "x"))
    terms = " + ".join(f"A{k}·exp(−x/t{k})" for k in range(1, count + 1))
    latex = " + ".join(rf"A_{{{k}}}\,e^{{-x/t_{{{k}}}}}" for k in range(1, count + 1))
    sample = (0.0, 10.0, {1: (0, 1, 2), 2: (0, 1, 0.5, 1, 4), 3: (0, 1, 0.3, 1, 1.5, 1, 6)}[count])
    return FitFunction(f"ExpDec{count}", "Exponential",
                       "Exponential decay" + (f" with {count} time constants" if count > 1 else ""),
                       f"y = y0 + {terms}", params, _expdec, functools.partial(_expdec_guess, count=count), sample,
                       _decay_derived(count), rf"y = y_{{0}} + {latex}")


def _growth(count: int) -> FitFunction:
    params = (_p("y0", "offset", "y"), _p("x0", "x offset (keep it fixed: it only rescales the amplitudes)", "x",
                                          fixed=True))
    for k in range(1, count + 1):
        params += (_p(f"A{k}", f"amplitude {k}", "y"),
                   _p(f"t{k}", f"time constant {k}", "x", lower=0.0 if count == 1 else None))
    terms = " + ".join(f"A{k}·exp((x − x0)/t{k})" for k in range(1, count + 1))
    latex = " + ".join(rf"A_{{{k}}}\,e^{{\left(x - x_{{0}}\right)/t_{{{k}}}}}" for k in range(1, count + 1))
    sample = (0.0, 5.0, (0, 0, 1, 2) if count == 1 else (0, 0, 1, 1, 1, 3))
    derived = tuple((f"Doubling time {k}", "x", lambda v, t=2 * k + 1: v[t] * LN2) for k in range(1, count + 1))
    return FitFunction(f"ExpGrow{count}", "Exponential",
                       "Exponential growth" + (f" with {count} time constants" if count > 1 else ""),
                       f"y = y0 + {terms}", params, _expgrow, functools.partial(_expgrow_guess, count=count), sample,
                       derived, rf"y = y_{{0}} + {latex}")


_FUNCTIONS = [
    FitFunction("Allometric1", "Power", "Power law (Freundlich model)", "y = a·x^b",
                (_p("a", "coefficient"), _p("b", "power")), _allometric1, _allometric1_guess, (0.1, 10.0, (1, 1.5))),
    FitFunction("Beta", "Peak Functions",
                "Beta peak: an asymmetric peak of finite extent (w2, w3: the shape of its two sides)",
                "y = y0 + A·[1 + (w2 + w3 − 2)/(w2 − 1)·(x − xc)/w1]^(w2 − 1)"
                "·[1 − (w2 + w3 − 2)/(w3 − 1)·(x − xc)/w1]^(w3 − 1)",
                (_p("y0", "offset", "y"), _p("xc", "centre", "x"), _p("A", "amplitude", "y"),
                 _p("w1", "width", "x", lower=0.0), _p("w2", "shape of the left side", lower=1.0),
                 _p("w3", "shape of the right side", lower=1.0)),
                _beta, _beta_guess, (-5.0, 5.0, (0, 0, 1, 5, 3, 5))),
    FitFunction("Boltzmann", "Growth/Sigmoidal", "Sigmoidal step from A1 to A2 centred at x0, of width dx",
                "y = A2 + (A1 − A2)/(1 + exp((x − x0)/dx))",
                (_p("A1", "initial value", "y"), _p("A2", "final value", "y"), _p("x0", "centre", "x"),
                 _p("dx", "width (time constant)", "x")),
                _boltzmann, _boltzmann_guess, (-5.0, 5.0, (0, 1, 0, 1)),
                (("span", "y", lambda v: abs(v[0] - v[1])),)),
    FitFunction("dHyperbl", "Hyperbola", "Double rectangular hyperbola with a linear term",
                "y = P1·x/(P2 + x) + P3·x/(P4 + x) + P5·x",
                (_p("P1", "plateau 1", "y"), _p("P2", "x of half of plateau 1", "x"), _p("P3", "plateau 2", "y"),
                 _p("P4", "x of half of plateau 2", "x"), _p("P5", "slope", "y/x")),
                _dhyperbl, _dhyperbl_guess, (0.0, 10.0, (1, 0.5, 1, 5, 0.05))),
    FitFunction("ExpAssoc", "Exponential", "Exponential association: a rise to a plateau in two phases",
                "y = y0 + A1·(1 − exp(−x/t1)) + A2·(1 − exp(−x/t2))",
                (_p("y0", "offset", "y"), _p("A1", "amplitude of phase 1", "y"),
                 _p("t1", "time constant of phase 1", "x", lower=0.0), _p("A2", "amplitude of phase 2", "y"),
                 _p("t2", "time constant of phase 2", "x", lower=0.0)),
                _expassoc, _expassoc_guess, (0.0, 10.0, (0, 1, 1, 1, 4))),
    _decay(1), _decay(2), _decay(3), _growth(1), _growth(2),
    FitFunction("Gauss", "Peak Functions", "Gaussian peak of area A (w: twice the standard deviation)",
                "y = y0 + A/(w·√(π/2))·exp(−2·((x − xc)/w)²)",
                (_p("y0", "offset", "y"), _p("xc", "centre", "x"), _p("w", "width (2σ)", "x", lower=0.0),
                 _p("A", "area", "xy")),
                _gauss, _gauss_guess, (-5.0, 5.0, (0, 0, 2, 1)),
                (("sigma", "x", lambda v: v[2] / 2), ("FWHM", "x", lambda v: math.sqrt(2 * LN2) * v[2]),
                 ("Height", "y", lambda v: v[3] / (v[2] * math.sqrt(math.pi / 2))))),
    FitFunction("GaussAmp", "Peak Functions", "Gaussian peak of amplitude A (w: the standard deviation)",
                "y = y0 + A·exp(−(x − xc)²/(2·w²))",
                (_p("y0", "offset", "y"), _p("xc", "centre", "x"), _p("w", "standard deviation", "x", lower=0.0),
                 _p("A", "amplitude", "y")),
                _gaussamp, _gaussamp_guess, (-5.0, 5.0, (0, 0, 1, 1)),
                (("FWHM", "x", lambda v: 2 * math.sqrt(2 * LN2) * v[2]),
                 ("Area", "xy", lambda v: v[3] * v[2] * math.sqrt(2 * math.pi)))),
    FitFunction("Hyperbl", "Hyperbola", "Rectangular hyperbola (Michaelis–Menten): P1 the plateau, P2 the x of half "
                "of it", "y = P1·x/(P2 + x)", (_p("P1", "plateau", "y"), _p("P2", "x of half of the plateau", "x")),
                _hyperbl, _hyperbl_guess, (0.0, 10.0, (1, 2))),
    FitFunction("LJForce", "Interatomic forces", "Lennard-Jones (12-6) force against the tip–sample distance x: well "
                "depth E, equilibrium distance de from z0 (where the repulsion diverges)",
                "y = (12E/d)·((de/d)¹² − (de/d)⁶),  d = x − z0",
                (_p("E", "well depth (energy)", "xy", lower=0.0), _p("de", "equilibrium distance from z0", "x",
                                                                    lower=0.0), _p("z0", "wall (repulsion)", "x")),
                _lj_force, _lj_force_guess, (0.95, 4.0, (1, 1, 0)),
                (("Strongest attraction", "y", lambda v: 12 * v[0] * _LJ_C / v[1]),
                 ("at x", "x", lambda v: v[2] + v[1] / _LJ_T), ("Equilibrium x", "x", lambda v: v[2] + v[1]))),
    FitFunction("LJPotential", "Interatomic forces", "Lennard-Jones (12-6) potential against the tip–sample distance x: "
                "well depth E at x = z0 + de",
                "y = E·((de/d)¹² − 2·(de/d)⁶),  d = x − z0",
                (_p("E", "well depth", "y", lower=0.0), _p("de", "equilibrium distance from z0", "x", lower=0.0),
                 _p("z0", "wall (repulsion)", "x")),
                _lj_potential, _lj_potential_guess, (0.9, 4.0, (1, 1, 0)),
                (("Equilibrium x", "x", lambda v: v[2] + v[1]),
                 ("Strongest attraction", "y/x", lambda v: 12 * v[0] * _LJ_C / v[1]))),
    FitFunction("Logistic", "Growth/Sigmoidal", "Logistic dose response: from A1 to A2, centre x0, power p (x > 0)",
                "y = A2 + (A1 − A2)/(1 + (x/x0)^p)",
                (_p("A1", "initial value", "y"), _p("A2", "final value", "y"), _p("x0", "centre", "x"),
                 _p("p", "power", lower=0.0)),
                _logistic, _logistic_guess, (0.01, 10.0, (0, 1, 1, 3))),
    FitFunction("LogNormal", "Statistics", "Log-normal distribution of area A (x > 0; w: the standard deviation of "
                "ln x)", "y = y0 + A/(√(2π)·w·x)·exp(−(ln(x/xc))²/(2·w²))",
                (_p("y0", "offset", "y"), _p("xc", "centre", "x", lower=0.0), _p("w", "log standard deviation",
                                                                                lower=0.0),
                 _p("A", "area", "xy")),
                _lognormal, _lognormal_guess, (0.01, 5.0, (0, 1, 0.5, 1)),
                (("Mean", "x", lambda v: math.exp(math.log(v[1]) + v[2] ** 2 / 2)),
                 ("SD", "x", lambda v: math.exp(math.log(v[1]) + v[2] ** 2 / 2) * math.sqrt(math.expm1(v[2] ** 2))))),
    FitFunction("Lorentz", "Peak Functions", "Lorentzian peak of area A and full width at half maximum w",
                "y = y0 + (2A/π)·w/(4·(x − xc)² + w²)",
                (_p("y0", "offset", "y"), _p("xc", "centre", "x"), _p("w", "FWHM", "x", lower=0.0),
                 _p("A", "area", "xy")),
                _lorentz, _lorentz_guess, (-5.0, 5.0, (0, 0, 2, 1)),
                (("Height", "y", lambda v: 2 * v[3] / (math.pi * v[2])),)),
    FitFunction("MorseForce", "Interatomic forces", "Morse force against the tip–sample distance x: well depth E at "
                "the equilibrium distance ze, decay length λ",
                "y = −(2E/λ)·(e^(−(x − ze)/λ) − e^(−2(x − ze)/λ))",
                (_p("E", "well depth (energy)", "xy", lower=0.0), _p("ze", "equilibrium distance", "x"),
                 _p("lambda", "decay length", "x", lower=0.0)),
                _morse_force, _morse_force_guess, (0.8, 4.0, (1, 1, 0.4)),
                (("Strongest attraction", "y", lambda v: -v[0] / (2 * v[2])),
                 ("at x", "x", lambda v: v[1] + v[2] * LN2))),
    FitFunction("MorsePotential", "Interatomic forces", "Morse potential against the tip–sample distance x: well depth E "
                "at the equilibrium distance ze, decay length λ",
                "y = E·((1 − e^(−(x − ze)/λ))² − 1)",
                (_p("E", "well depth", "y", lower=0.0), _p("ze", "equilibrium distance", "x"),
                 _p("lambda", "decay length", "x", lower=0.0)),
                _morse_potential, _morse_potential_guess, (0.6, 4.0, (1, 1, 0.5)),
                (("Strongest attraction", "y/x", lambda v: -v[0] / (2 * v[2])),)),
    FitFunction("Poisson", "Statistics", "Poisson distribution of mean r (probabilities: no amplitude)",
                "y = y0 + exp(−r)·r^x/x!", (_p("y0", "offset", "y"), _p("r", "mean", "x", lower=0.0)),
                _poisson, _poisson_guess, (0.0, 15.0, (0, 4))),
    FitFunction("Pulse", "Waveform", "Pulse starting at x0: rising with t1 (to the power P), decaying with t2",
                "y = y0 + A·(1 − exp(−(x − x0)/t1))^P·exp(−(x − x0)/t2)   (y = y0 before x0)",
                (_p("y0", "offset", "y"), _p("x0", "start", "x"), _p("A", "amplitude", "y", lower=0.0),
                 _p("t1", "rise time constant", "x", lower=0.0), _p("P", "power", lower=0.0),
                 _p("t2", "decay time constant", "x", lower=0.0)),
                _pulse, _pulse_guess, (0.0, 10.0, (0, 1, 1, 0.5, 2, 2))),
    FitFunction("Rational0", "Rational", "Rational function of degree 1 over 1", "y = (b + c·x)/(1 + a·x)",
                (_p("a", "coefficient of x (denominator)", "1/x"), _p("b", "constant", "y"),
                 _p("c", "coefficient of x (numerator)", "y/x")),
                _rational0, _rational0_guess, (0.0, 10.0, (0.5, 1, 2))),
    FitFunction("Sine", "Waveform", "Sine wave: period 2w, phase xc", "y = y0 + A·sin(π·(x − xc)/w)",
                (_p("xc", "phase shift", "x"), _p("w", "half period", "x", lower=0.0), _p("A", "amplitude", "y"),
                 _p("y0", "offset", "y")),
                _sine, _sine_guess, (0.0, 10.0, (0, 2, 1, 0)),
                (("Period", "x", lambda v: 2 * v[1]), ("Frequency", "1/x", lambda v: 1 / (2 * v[1])))),
    FitFunction("Voigt", "Peak Functions", "Voigt peak of area A: a Gaussian (FWHM wG) convolved with a Lorentzian "
                "(FWHM wL)", "y = y0 + A·(2·ln2/π^(3/2))·(wL/wG²)·∫ exp(−t²)/((√ln2·wL/wG)² + (√(4·ln2)·(x − xc)/wG"
                " − t)²) dt",
                (_p("y0", "offset", "y"), _p("xc", "centre", "x"), _p("A", "area", "xy"),
                 _p("wG", "Gaussian FWHM", "x", lower=0.0), _p("wL", "Lorentzian FWHM", "x", lower=0.0)),
                _voigt, _voigt_guess, (-5.0, 5.0, (0, 0, 1, 1.5, 1.5)),
                (("FWHM", "x", lambda v: 0.5346 * v[4] + math.sqrt(0.2166 * v[4] ** 2 + v[3] ** 2)),
                 ("Height", "y", _voigt_height))),
]
# the formulas as printed (LaTeX math; ExpDec and ExpGrow: made with them)
_LATEX = {
    "Allometric1": r"y = a\,x^{b}",
    "Beta": r"y = y_{0} + A\left[1 + \dfrac{w_{2} + w_{3} - 2}{w_{2} - 1}\,\dfrac{x - x_{c}}{w_{1}}\right]^{w_{2} - 1}"
            r"\left[1 - \dfrac{w_{2} + w_{3} - 2}{w_{3} - 1}\,\dfrac{x - x_{c}}{w_{1}}\right]^{w_{3} - 1}",
    "Boltzmann": r"y = A_{2} + \dfrac{A_{1} - A_{2}}{1 + e^{\left(x - x_{0}\right)/dx}}",
    "dHyperbl": r"y = \dfrac{P_{1}\,x}{P_{2} + x} + \dfrac{P_{3}\,x}{P_{4} + x} + P_{5}\,x",
    "ExpAssoc": r"y = y_{0} + A_{1}\left(1 - e^{-x/t_{1}}\right) + A_{2}\left(1 - e^{-x/t_{2}}\right)",
    "Gauss": r"y = y_{0} + \dfrac{A}{w\sqrt{\pi/2}}\,\exp\left(-\dfrac{2\left(x - x_{c}\right)^{2}}{w^{2}}\right)",
    "GaussAmp": r"y = y_{0} + A\,\exp\left(-\dfrac{\left(x - x_{c}\right)^{2}}{2w^{2}}\right)",
    "Hyperbl": r"y = \dfrac{P_{1}\,x}{P_{2} + x}",
    "Logistic": r"y = A_{2} + \dfrac{A_{1} - A_{2}}{1 + \left(x/x_{0}\right)^{p}}",
    "LogNormal": r"y = y_{0} + \dfrac{A}{\sqrt{2\pi}\,w\,x}\,\exp\left(-\dfrac{\left[\ln\left(x/x_{c}\right)\right]^{2}}"
                 r"{2w^{2}}\right)",
    "Lorentz": r"y = y_{0} + \dfrac{2A}{\pi}\,\dfrac{w}{4\left(x - x_{c}\right)^{2} + w^{2}}",
    "Poisson": r"y = y_{0} + \dfrac{e^{-r}\,r^{x}}{x!}",
    "LJForce": r"y = \dfrac{12E}{d}\left[\left(\dfrac{d_{e}}{d}\right)^{12} - \left(\dfrac{d_{e}}{d}\right)^{6}\right],"
               r"\qquad d = x - z_{0}",
    "LJPotential": r"y = E\left[\left(\dfrac{d_{e}}{d}\right)^{12} - 2\left(\dfrac{d_{e}}{d}\right)^{6}\right],"
                   r"\qquad d = x - z_{0}",
    "MorseForce": r"y = -\dfrac{2E}{\lambda}\left[e^{-\left(x - z_{e}\right)/\lambda} - e^{-2\left(x - z_{e}\right)/"
                  r"\lambda}\right]",
    "MorsePotential": r"y = E\left[\left(1 - e^{-\left(x - z_{e}\right)/\lambda}\right)^{2} - 1\right]",
    "Pulse": r"y = y_{0} + A\left(1 - e^{-\left(x - x_{0}\right)/t_{1}}\right)^{P}\,e^{-\left(x - x_{0}\right)/t_{2}}"
             r"\quad\left(y = y_{0}\ \mathrm{for}\ x < x_{0}\right)",
    "Rational0": r"y = \dfrac{b + c\,x}{1 + a\,x}",
    "Sine": r"y = y_{0} + A\sin\left(\pi\,\dfrac{x - x_{c}}{w}\right)",
    "Voigt": r"y = y_{0} + A\,\dfrac{2\ln 2}{\pi^{3/2}}\,\dfrac{w_{L}}{w_{G}^{2}}\int_{-\infty}^{\infty}\dfrac{e^{-t^{2}}}"
             r"{\left(\sqrt{\ln 2}\,\dfrac{w_{L}}{w_{G}}\right)^{2} + \left(\sqrt{4\ln 2}\,\dfrac{x - x_{c}}{w_{G}} - t"
             r"\right)^{2}}\,dt",
}
_FUNCTIONS = [dataclasses.replace(f, latex=_LATEX.get(f.name, f.latex)) for f in _FUNCTIONS]
FUNCTIONS: dict[str, FitFunction] = {f.name: f for f in _FUNCTIONS}
ALL = "Basic Functions"  # the category of every function
CATEGORIES = [ALL] + sorted({f.category for f in _FUNCTIONS})


def functions_of(category: str) -> list[FitFunction]:
    """The functions of ``category`` (:data:`ALL`: every one), by name."""
    return [f for f in _FUNCTIONS if category in (ALL, f.category)]


# ------------------------------------------------------------------------ the fit
def _difference_step(value: float, floor: float) -> float:
    """The step of the numerical derivatives: 1e-6 of the value, not smaller than 1e-6 of ``floor``."""
    return 1e-6 * max(abs(value), floor)


def _jacobian(function: FitFunction, x: np.ndarray, values: np.ndarray, free: list[int], floors: np.ndarray,
              low: np.ndarray, high: np.ndarray, at: np.ndarray | None = None) -> np.ndarray:
    """∂y/∂p of the free parameters at the points ``x`` (central differences; one-sided at a bound or where the
    function cannot be computed on one side)."""
    f0 = function.evaluate(x, values) if at is None else at
    jacobian = np.zeros((x.size, len(free)))
    for j, k in enumerate(free):
        h = _difference_step(values[k], floors[k])
        up, down = values.copy(), values.copy()
        up[k], down[k] = min(values[k] + h, high[k]), max(values[k] - h, low[k])
        f_up = function.evaluate(x, up) if up[k] != values[k] else f0
        f_down = function.evaluate(x, down) if down[k] != values[k] else f0
        width = up[k] - down[k]
        column = (f_up - f_down) / width if width > 0 else np.zeros(x.size)
        if not np.all(np.isfinite(column)):  # (one side not computable: the other one)
            forward = (f_up - f0) / (up[k] - values[k]) if up[k] > values[k] else np.full(x.size, np.nan)
            backward = (f0 - f_down) / (values[k] - down[k]) if down[k] < values[k] else np.full(x.size, np.nan)
            column = np.where(np.isfinite(column), column, np.where(np.isfinite(forward), forward, backward))
        jacobian[:, j] = np.where(np.isfinite(column), column, 0.0)
    return jacobian


@dataclasses.dataclass
class NonlinearFit:
    """A fitted function (see the module's description).  Build it with :func:`nonlinear_fit`."""

    function: FitFunction
    x: np.ndarray                    # the points fitted
    y: np.ndarray
    w: np.ndarray                    # their weights (1 without weighting)
    weighted: bool
    values: np.ndarray               # every parameter (the fixed ones at their value)
    fixed: list[int]                 # the indices of the fixed parameters
    free: list[int]
    basis_covariance: np.ndarray     # (Jᵀ W J)⁻¹ of the free parameters, not scaled
    leverage: np.ndarray             # diagonal of the hat matrix
    dependency_free: np.ndarray      # of the free parameters
    floors: np.ndarray               # the sizes under which the steps of the numerical derivatives stop shrinking
    low: np.ndarray                  # the parameters' limits
    high: np.ndarray
    iterations: int = 0
    converged: bool = False
    message: str = ""
    confidence: float = 0.95
    scale_error: bool = True

    # -- the function -----------------------------------------------------------------
    @property
    def names(self) -> list[str]:
        return self.function.names

    @property
    def coefficients(self) -> np.ndarray:
        """The parameters' values (as :attr:`.fitting.PolynomialFit.coefficients`)."""
        return self.values

    def evaluate(self, x) -> np.ndarray:
        return self.function.evaluate(x, self.values)

    @property
    def fitted(self) -> np.ndarray:
        return self.evaluate(self.x)

    @property
    def residuals(self) -> np.ndarray:
        return self.y - self.fitted

    # -- sums of squares -----------------------------------------------------------------
    @property
    def n(self) -> int:
        return int(self.x.size)

    @property
    def parameters(self) -> int:
        """The number of parameters fitted (fixed ones left out)."""
        return len(self.free)

    @property
    def dof(self) -> int:
        return self.n - self.parameters

    @property
    def rss(self) -> float:
        """Residual sum of squares (χ²), Σ w (y − ŷ)²."""
        return float(np.sum(self.w * self.residuals ** 2))

    @property
    def tss(self) -> float:
        """Corrected total sum of squares, about the weighted mean."""
        mean = float(np.sum(self.w * self.y) / np.sum(self.w)) if self.n else 0.0
        return float(np.sum(self.w * (self.y - mean) ** 2))

    @property
    def uncorrected_tss(self) -> float:
        return float(np.sum(self.w * self.y ** 2))

    @property
    def reduced_chi2(self) -> float:
        return self.rss / self.dof if self.dof > 0 else math.nan

    @property
    def r2(self) -> float:
        tss = self.tss
        return 1.0 - self.rss / tss if tss > 0 else math.nan

    @property
    def adj_r2(self) -> float:
        tss = self.tss
        if self.dof <= 0 or tss <= 0 or self.n <= 1:
            return math.nan
        return 1.0 - (self.rss / self.dof) / (tss / (self.n - 1))

    @property
    def rmse(self) -> float:
        return math.sqrt(self.reduced_chi2) if math.isfinite(self.reduced_chi2) else math.nan

    @property
    def durbin_watson(self) -> float:
        order = np.argsort(self.x, kind="stable")
        e = (np.sqrt(self.w) * self.residuals)[order]
        total = float(np.sum(e ** 2))
        return float(np.sum(np.diff(e) ** 2) / total) if total > 0 and e.size > 1 else math.nan

    def _information(self, penalty: float) -> float:
        rss = self.rss
        if self.n == 0 or rss <= 0:
            return math.nan
        return self.n * math.log(rss / self.n) + penalty * (self.parameters + 1)

    @property
    def aic(self) -> float:
        return self._information(2.0)

    @property
    def bic(self) -> float:
        return self._information(math.log(self.n) if self.n > 0 else math.nan)

    @property
    def f_value(self) -> float:
        """F of the regression: (uncorrected total − RSS)/p over RSS/(n − p)."""
        if self.parameters <= 0 or not self.dof > 0:
            return math.nan
        ms_error = self.rss / self.dof
        return ((self.uncorrected_tss - self.rss) / self.parameters) / ms_error if ms_error > 0 else math.inf

    @property
    def f_probability(self) -> float:
        return _f_probability(self.f_value, self.parameters, self.dof)

    # -- parameters and their errors ---------------------------------------------------
    @property
    def error_factor(self) -> float:
        return self.reduced_chi2 if self.scale_error else 1.0

    @property
    def covariance(self) -> np.ndarray:
        """Covariance of the parameters (zero rows and columns for the fixed ones)."""
        count = len(self.values)
        full = np.zeros((count, count))
        if self.free:
            full[np.ix_(self.free, self.free)] = self.basis_covariance * self.error_factor
        return full

    @property
    def errors(self) -> np.ndarray:
        """Standard errors (0 for the fixed parameters; NaN for those the data do not determine)."""
        variances = np.diag(self.covariance)
        return np.where(np.isfinite(variances), np.sqrt(np.clip(np.nan_to_num(variances), 0.0, None)), np.nan)

    @property
    def correlation(self) -> np.ndarray:
        cov = self.covariance
        sd = np.sqrt(np.clip(np.diag(cov), 0.0, None))
        with np.errstate(invalid="ignore", divide="ignore"):
            corr = cov / np.outer(sd, sd)
        corr[~(np.outer(sd, sd) > 0)] = np.nan
        return corr

    @property
    def dependency(self) -> np.ndarray:
        """1 − 1/(variance × curvature) of each free parameter: 0 independent, near 1 a parameter the others can
        replace (too many parameters); NaN for the fixed ones."""
        out = np.full(len(self.values), np.nan)
        out[self.free] = self.dependency_free
        return out

    @property
    def t_values(self) -> np.ndarray:
        with np.errstate(invalid="ignore", divide="ignore"):
            values = self.values / self.errors
        values[self.fixed] = np.nan
        return values

    @property
    def probabilities(self) -> np.ndarray:
        return _t_probability(self.t_values, self.dof)

    @property
    def t_critical(self) -> float:
        return _t_quantile(self.confidence, self.dof)

    def confidence_limits(self) -> tuple[np.ndarray, np.ndarray]:
        half = self.t_critical * self.errors
        return self.values - half, self.values + half

    def parameter_rows(self) -> list[dict]:
        """One row per parameter: name, value, error, t, prob, lcl, ucl, dependency, fixed."""
        values, errors, t, prob = self.values, self.errors, self.t_values, self.probabilities
        lcl, ucl = self.confidence_limits()
        dependency = self.dependency
        return [{"name": self.names[k], "value": float(values[k]), "error": float(errors[k]), "t": float(t[k]),
                 "prob": float(prob[k]), "lcl": float(lcl[k]), "ucl": float(ucl[k]),
                 "dependency": float(dependency[k]), "fixed": k in self.fixed} for k in range(len(values))]

    def derived_rows(self) -> list[dict]:
        """The derived parameters: name, unit kind, value and its standard error (delta method)."""
        cov = self.covariance
        rows = []
        for name, kind, function in self.function.derived:
            gradient = np.zeros(len(self.values))
            for k in self.free:
                h = _difference_step(self.values[k], self.floors[k])
                up, down = self.values.copy(), self.values.copy()
                up[k] += h
                down[k] -= h
                gradient[k] = (_value_of(function, up) - _value_of(function, down)) / (2 * h)
            variance = float(gradient @ cov @ gradient) if np.all(np.isfinite(gradient)) else math.nan
            rows.append({"name": name, "kind": kind, "value": _value_of(function, self.values),
                         "error": math.sqrt(max(variance, 0.0)) if math.isfinite(variance) else math.nan})
        return rows

    # -- quantities of the fit ---------------------------------------------------------
    def statistics(self) -> dict[str, float]:
        """The statistics of the fit (in the order shown)."""
        return {"Number of Points": self.n, "Degrees of Freedom": self.dof, "Reduced Chi-Sqr": self.reduced_chi2,
                "Residual Sum of Squares": self.rss, "R-Square (COD)": self.r2, "Adj. R-Square": self.adj_r2,
                "Root-MSE (SD)": self.rmse, "Norm of Residuals": math.sqrt(self.rss),
                "Durbin-Watson": self.durbin_watson, "AIC": self.aic, "BIC": self.bic,
                "Iterations Performed": self.iterations}

    def anova(self) -> list[tuple[str, int, float, float, float, float]]:
        """(source, DF, sum of squares, mean square, F value, Prob>F) of Regression, Residual and the uncorrected
        and corrected totals."""
        rss, total = self.rss, self.uncorrected_tss
        p = self.parameters
        ms_model = (total - rss) / p if p > 0 else math.nan
        ms_error = rss / self.dof if self.dof > 0 else math.nan
        return [("Regression", p, total - rss, ms_model, self.f_value, self.f_probability),
                ("Residual", self.dof, rss, ms_error, math.nan, math.nan),
                ("Uncorrected Total", self.n, total, math.nan, math.nan, math.nan),
                ("Corrected Total", self.n - 1, self.tss, math.nan, math.nan, math.nan)]

    def residuals_of(self, kind: str = "regular") -> np.ndarray:
        """The residuals of :data:`.fitting.RESIDUALS` ``kind`` (as :meth:`.fitting.PolynomialFit.residuals_of`)."""
        e = self.residuals
        if kind == "regular":
            return e
        with np.errstate(invalid="ignore", divide="ignore"):
            r = np.sqrt(self.w) * e / self.rmse
            if kind == "standardized":
                return r
            r = r / np.sqrt(np.clip(1.0 - self.leverage, 0.0, None))
            if kind == "studentized":
                return r
            if kind == "deleted":
                rest = self.dof - r ** 2
                return np.where(rest > 0, r * np.sqrt((self.dof - 1) / rest), np.nan)
        raise ValueError(f"Unknown residuals {kind!r}")

    def fit_error(self, x) -> np.ndarray:
        """Standard error of the fitted curve at ``x``."""
        x = np.asarray(x, dtype=float)
        if not self.free:
            return np.zeros(x.shape)
        rows = _jacobian(self.function, x.ravel(), self.values, self.free, self.floors, self.low, self.high)
        cov = self.basis_covariance * self.error_factor
        with np.errstate(invalid="ignore"):
            se = np.sqrt(np.clip(np.einsum("ni,ij,nj->n", rows, cov, rows), 0.0, None))
        return se.reshape(x.shape)

    def bands(self, x) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """(confidence low, high, prediction low, high) at ``x`` (as :meth:`.fitting.PolynomialFit.bands`)."""
        y, se = self.evaluate(x), self.fit_error(x)
        t = self.t_critical
        noise = self.reduced_chi2 * float(np.mean(1.0 / self.w)) if self.n else math.nan
        spread = np.sqrt(se ** 2 + noise)
        return y - t * se, y + t * se, y - t * spread, y + t * spread

    def find_x(self, y0: float, low: float | None = None, high: float | None = None) -> list[float]:
        """The x where the fitted curve reaches ``y0``, from ``low`` to ``high`` (None: the points fitted), rising."""
        if not math.isfinite(y0) or self.n == 0:
            return []
        from scipy.optimize import brentq

        low = float(self.x.min()) if low is None else low
        high = float(self.x.max()) if high is None else high
        low, high = sorted((low, high))
        grid = np.linspace(low, high, 4001)
        f = self.evaluate(grid) - y0
        found = [float(v) for v in grid[f == 0]]
        change = np.flatnonzero(np.isfinite(f[:-1]) & np.isfinite(f[1:]) & (np.sign(f[:-1]) * np.sign(f[1:]) < 0))
        for k in change:
            try:
                found.append(float(brentq(lambda v: float(self.evaluate(np.array([v]))[0]) - y0, grid[k],
                                          grid[k + 1], xtol=1e-14 * max(abs(grid[k]), 1e-300))))
            except ValueError:
                continue
        return sorted(found)

    def find_y(self, x0: float) -> tuple[float, float, float]:
        low, high, _p_low, _p_high = self.bands(np.array([x0]))
        return float(self.evaluate(np.array([x0]))[0]), float(low[0]), float(high[0])

    def equation(self, digits: int = 6, x_name: str = "x", y_name: str = "y") -> str:
        """The formula with the parameters' values, e.g. "y = y0 + A1·exp(−x/t1)  (y0 = 1, A1 = 2, t1 = 0.5)"."""
        values = ", ".join(f"{name} = {value:.{digits}g}" for name, value in zip(self.names, self.values))
        return f"{self.function.formula}   ({values})"


def nonlinear_fit(function: FitFunction, x, y, values, weights=None, fixed: dict[int, float] | None = None,
                  bounds: list[Bound] | None = None, iterations: int = MAX_ITERATIONS, tolerance: float = TOLERANCE,
                  confidence: float = 0.95, scale_error: bool = True) -> NonlinearFit:
    """``function`` fitted to the points (x, y) by the Levenberg–Marquardt algorithm from the parameters ``values``
    (e.g. :meth:`FitFunction.initialize`): at most ``iterations`` iterations, converged when the reduced χ² changes
    by less than ``tolerance`` (relative); each point weighted by ``weights`` (None: equal weights); ``fixed``: index
    -> value of the parameters kept at a value; within ``bounds`` (None: the function's).  Points with NaN (or a
    weight that is not positive) are left out.  ValueError if the fit cannot be made."""
    x, y = np.asarray(x, dtype=float).ravel(), np.asarray(y, dtype=float).ravel()
    weighted = weights is not None
    w = np.ones_like(x) if weights is None else np.asarray(weights, dtype=float).ravel()
    if not (x.shape == y.shape == w.shape):
        raise ValueError("x, y and the weights must have the same number of points")
    keep = fit_mask(x, y, weights=w)
    x, y, w = x[keep], y[keep], w[keep]
    count = len(function.parameters)
    values = np.asarray(values, dtype=float).copy()
    if values.shape != (count,):
        raise ValueError(f"{function.name} has {count} parameters")
    fixed = {int(k): float(v) for k, v in (fixed or {}).items() if 0 <= int(k) < count}
    for k, value in fixed.items():
        values[k] = value
    free = [k for k in range(count) if k not in fixed]
    if not np.all(np.isfinite(values)):
        names = ", ".join(function.names[k] for k in range(count) if not math.isfinite(values[k]))
        raise ValueError(f"Give a value to every parameter ({names})")
    if x.size < max(1, len(free)):
        raise ValueError(f"The fit needs at least {max(1, len(free))} points in the range (it has {x.size})")
    x_scale, y_scale = _data_scales(x, y)
    scales = function.scales(x_scale, y_scale, values)
    low, high = _limits(bounds or function.default_bounds(), scales)
    values[free] = np.clip(values[free], low[free], high[free])
    floors = 0.01 * scales  # (the steps of the derivatives: at least 1e-8 of the parameter's typical size)
    sw = np.sqrt(w)
    model = function.evaluate(x, values)
    if not np.all(np.isfinite(model)):
        raise ValueError(f"{function.name} cannot be computed at every point with these parameters (e.g. x ≤ 0 for a "
                         f"power of x): change the range or the values")
    r = sw * (y - model)
    chi2 = float(r @ r)
    made, converged, message = 0, False, ""
    damping = 1e-3
    while free and made < iterations:
        made += 1
        jacobian = _jacobian(function, x, values, free, floors, low, high, at=model) * sw[:, None]
        norms = np.sqrt(np.sum(jacobian ** 2, axis=0))
        norms[norms == 0] = 1.0
        scaled = jacobian / norms  # (damping on the scaled columns: Marquardt's, whatever the units)
        accepted = None
        while damping < 1e16:
            system = np.vstack([scaled, math.sqrt(damping) * np.eye(len(free))])
            step = np.linalg.lstsq(system, np.concatenate([r, np.zeros(len(free))]), rcond=None)[0] / norms
            trial = values.copy()
            trial[free] = np.clip(values[free] + step, low[free], high[free])
            trial_model = function.evaluate(x, trial)
            r_trial = sw * (y - trial_model)
            chi2_trial = float(r_trial @ r_trial)
            if math.isfinite(chi2_trial) and chi2_trial <= chi2:
                accepted = (trial, trial_model, r_trial, chi2_trial)
                break
            damping *= 10.0
        if accepted is None:
            converged = True
            message = f"Fit converged: no change of the parameters lowers χ² any more ({made - 1} iterations)"
            made -= 1
            break
        change = (chi2 - accepted[3]) / accepted[3] if accepted[3] > 0 else 0.0
        values, model, r, chi2 = accepted
        damping = max(damping / 10.0, 1e-12)
        if change < tolerance:
            converged = True
            message = (f"Fit converged: the reduced χ² changed by less than the tolerance ({tolerance:g}) "
                       f"({made} iteration{'s' if made > 1 else ''})")
            break
    if not free:
        converged, message = True, "Every parameter fixed: nothing to fit"
    elif not converged:
        message = (f"Not converged after {made} iteration{'s' if made > 1 else ''} (the reduced χ² still changes "
                   f"by more than the tolerance): iterate again, or change the starting values or the bounds")
    # -- the errors: from J at the minimum (columns scaled: well conditioned whatever the units)
    if free:
        jacobian = _jacobian(function, x, values, free, floors, low, high, at=model) * sw[:, None]
        norms = np.sqrt(np.sum(jacobian ** 2, axis=0))
        norms[norms == 0] = 1.0
        u, s, vt = np.linalg.svd(jacobian / norms, full_matrices=False)
        determined = s > s.max() * max(jacobian.shape) * np.finfo(float).eps if s.size and s.max() > 0 \
            else np.zeros(s.size, dtype=bool)
        inverse = np.where(determined, 1.0 / np.where(determined, s, 1.0) ** 2, 0.0)
        scaled_cov = (vt.T * inverse) @ vt
        covariance = scaled_cov / np.outer(norms, norms)
        leverage = np.sum(u[:, determined] ** 2, axis=1)
        with np.errstate(divide="ignore", invalid="ignore"):
            dependency = np.clip(1.0 - 1.0 / np.diag(scaled_cov), 0.0, 1.0)  # (0 within rounding: 0)
        undetermined = np.zeros(len(free), dtype=bool)
        for row in vt[~determined]:  # (the directions the data do not fix: those parameters' errors unknown)
            undetermined |= np.abs(row) > 0.1
        if undetermined.any():
            covariance[undetermined, :] = np.nan
            covariance[:, undetermined] = np.nan
            dependency[undetermined] = 1.0
            names = ", ".join(function.names[free[k]] for k in np.flatnonzero(undetermined))
            message += f".  The data do not determine {names}: fix some parameters or choose a simpler function"
    else:
        covariance, leverage, dependency = np.zeros((0, 0)), np.zeros(x.size), np.zeros(0)
    return NonlinearFit(function=function, x=x, y=y, w=w, weighted=weighted, values=values,
                        fixed=sorted(fixed), free=free, basis_covariance=covariance, leverage=leverage,
                        dependency_free=dependency, floors=floors, low=low, high=high, iterations=made,
                        converged=converged, message=message, confidence=float(confidence),
                        scale_error=bool(scale_error))
