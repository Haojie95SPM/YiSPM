# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Nanomechanical analysis of force curves (Advanced process ▸ Nanomechanical analysis; user's wish), no GUI code.

Conventions.  A force curve is a segment of the cantilever's deflection (N, m or V) against the height of the
cantilever's base Z (m), approach (extend) and retract.  The program finds which end of the approach is at the sample
(the end where the force is highest) and works with the **push coordinate** p = ±(Z − Z₀), growing towards the
sample.  The deflection d (m) is F/k (k: spring constant), d = S·U from a signal U in volts (S: deflection sensitivity,
InvOLS).  The **tip position** is x = p − d (the base moved less the cantilever's bending); with the contact point
x_c, the **indentation** is δ = x − x_c and the **separation** (tip–sample distance) is s = x_c − x.  Forces are
positive when repulsive (pushing the tip away from the sample); the baseline (the far part of each segment, a constant
or a line: offset and tilt) is subtracted first.

What is computed:

* **Preparation** — force from deflection, push coordinate, baseline (:func:`prepare`), contact point
  (:func:`contact_point`: force above the baseline noise, ratio of variances, or the fit of a baseline and a power law).
* **Contact mechanics** — Young's modulus from the approach (:func:`fit_modulus`): Hertz (paraboloid), the sphere at
  any depth, Sneddon's cone, the four-sided pyramid, the flat punch, thin films bonded to (or lying on) a hard
  substrate; DMT and JKR (adhesive contacts) — the elasticity spectrum E(δ) (:func:`elasticity_spectrum`), the contact
  stiffness (:func:`contact_stiffness`).
* **Unloading** — Oliver–Pharr analysis of the retract (:func:`oliver_pharr`): contact stiffness, contact depth and
  area, reduced and Young's moduli, hardness.
* **Adhesion** — pull-off force, work and distance of adhesion, unbinding events with their rupture force, distance
  and loading rate (:func:`adhesion`); surface energy (JKR, DMT) and Tabor's parameter.
* **Polymers** — worm-like chain (Marko–Siggia, Bouchiat), extensible WLC (Odijk), freely jointed chain (and
  extensible), their fits (:func:`fit_polymer`) and the contour length transform (:func:`contour_lengths`).
* **Dynamic force spectroscopy** — Bell–Evans and Dudko–Hummer–Szabo fits of the rupture force against the loading
  rate (:func:`fit_dfs`).
* **Energy** — dissipated energy, work of indentation, elastic work, plasticity index (:func:`energies`).
* **Viscoelasticity** — Ting's solution for a relaxation modulus (power law, standard linear solid, two-arm Maxwell)
  fitted to approach and retract (:func:`ting_force`, :func:`fit_ting`); stress relaxation and creep at a constant
  indentation or force (:func:`fit_relaxation`, :func:`fit_creep`); complex modulus from small oscillations
  (:func:`oscillation_ratio`, :func:`complex_modulus`) with the structural damping model (:func:`fit_damping`).
* **Calibration** — deflection sensitivity from the contact slope (:func:`sensitivity_from_slope`), spring constant
  from the thermal noise (:func:`fit_thermal`) and Sader's method (:func:`sader_spring_constant`).
* **Force maps** — the quantities of every curve of a force volume (:func:`analyse_curve`, :func:`map_analysis`).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
from scipy import optimize, special

from ..core.compat import trapezoid
from .force_curves import _cone_film, _film_series

KB = 1.380649e-23            # J/K
EULER_GAMMA = 0.5772156649015329
ROOM_TEMPERATURE = 298.15    # K
TABOR_SPACING = 0.3e-9       # m: the equilibrium spacing z0 of Tabor's parameter
BOUCHIAT = (-0.5164228, -2.737418, 16.07497, -38.87607, 39.49944, -14.17718)  # Bouchiat et al. 1999, α2…α7


# ======================================================================================== preparation
@dataclass
class Segment:
    """A segment of a force curve, ready for analysis (:func:`prepare`): ``z`` as measured, ``p`` the push coordinate
    (towards the sample), ``force`` (N, baseline subtracted), ``deflection`` (m; zeros when the spring constant is not
    known: no correction), ``x`` the tip position p − d, ``noise`` the standard deviation of the baseline."""

    z: np.ndarray
    p: np.ndarray
    force: np.ndarray
    deflection: np.ndarray
    x: np.ndarray
    noise: float
    sign: float
    baseline: tuple[float, ...] = ()

    def valid(self) -> np.ndarray:
        return np.isfinite(self.p) & np.isfinite(self.force)


def to_force(values: np.ndarray, unit: str, spring: float | None, sensitivity: float | None
             ) -> tuple[np.ndarray, np.ndarray]:
    """(force N, deflection m) of a deflection signal in N, m or V (``sensitivity`` in m/V, ``spring`` in N/m).
    A force without a spring constant: deflection zeros (the tip position is then the base's)."""
    values = np.asarray(values, dtype=float)
    k = spring if spring is not None and math.isfinite(spring) and spring > 0 else None
    if unit == "N":
        return values, (values / k if k else np.zeros_like(values))
    if unit == "m":
        if not k:
            raise ValueError("A deflection in m needs the spring constant k")
        return values * k, values
    if unit == "V":
        if not (sensitivity and math.isfinite(sensitivity) and sensitivity > 0):
            raise ValueError("A deflection in V needs the deflection sensitivity (InvOLS)")
        if not k:
            raise ValueError("A deflection in V needs the spring constant k")
        deflection = values * sensitivity
        return deflection * k, deflection
    raise ValueError(f"A deflection in N, m or V is needed (not {unit or 'no unit'})")


def sample_side(z: np.ndarray, force: np.ndarray) -> float:
    """+1 when the sample is at the end of larger Z (the force highest there), −1 when at the smaller Z."""
    ok = np.isfinite(z) & np.isfinite(force)
    z, force = z[ok], force[ok]
    if len(z) < 4:
        return 1.0
    order = np.argsort(z)
    part = max(2, len(z) // 10)
    low, high = np.median(force[order[:part]]), np.median(force[order[-part:]])
    return 1.0 if high >= low else -1.0


def fit_baseline(p: np.ndarray, force: np.ndarray, fraction: float = 0.3, order: int = 1
                 ) -> tuple[np.ndarray, float]:
    """The polynomial (order 0: offset; 1: offset and tilt) of the force over the far part of the segment (the
    ``fraction`` of its travel farthest from the sample), and the standard deviation of the force about it."""
    ok = np.isfinite(p) & np.isfinite(force)
    if ok.sum() < 3:
        raise ValueError("Too few points in the segment")
    low, high = np.nanmin(p[ok]), np.nanmax(p[ok])
    far = ok & (p <= low + max(fraction, 0.02) * (high - low))
    if far.sum() < max(3, order + 2):
        far = ok & (p <= np.sort(p[ok])[min(ok.sum() - 1, max(order + 2, 3))])
    coefficients = np.polyfit(p[far], force[far], order) if far.sum() > order else np.array([np.median(force[far])])
    residual = force[far] - np.polyval(coefficients, p[far])
    noise = float(np.std(residual)) if residual.size > 1 else 0.0
    return coefficients, noise


def prepare(z: np.ndarray, values: np.ndarray, unit: str, spring: float | None = None,
            sensitivity: float | None = None, sign: float | None = None, fraction: float = 0.3,
            order: int = 1, subtract: bool = True) -> Segment:
    """A segment (approach or retract) ready for analysis: the force (N), the push coordinate p (towards the sample:
    ``sign`` given, or found from this segment), the baseline (fitted to the far ``fraction``, polynomial of
    ``order``) subtracted, the tip position."""
    z = np.asarray(z, dtype=float)
    force, deflection = to_force(values, unit, spring, sensitivity)
    if sign is None:
        sign = sample_side(z, force)
    reference = np.nanmin(z) if sign > 0 else np.nanmax(z)
    p = sign * (z - reference)
    coefficients, noise = fit_baseline(p, force, fraction, order)
    if subtract:
        offset = np.polyval(coefficients, p)
        force = force - offset
        k = spring if spring and math.isfinite(spring) and spring > 0 else None
        deflection = force / k if k else np.zeros_like(force)
    x = p - deflection
    return Segment(z=z, p=p, force=force, deflection=deflection, x=x, noise=noise, sign=float(sign),
                   baseline=tuple(float(c) for c in coefficients))


def approach_order(segment: Segment) -> tuple[np.ndarray, np.ndarray]:
    """(x, force) of the valid points in the order of the push coordinate (far from the sample first)."""
    ok = segment.valid()
    order = np.argsort(segment.p[ok], kind="stable")
    return segment.x[ok][order], segment.force[ok][order]


# ======================================================================================== contact point
CONTACT_METHODS = {"threshold": "Force above the baseline noise", "rov": "Ratio of variances",
                   "fit": "Fit of a baseline and a power law", "manual": "Given"}


def _zero_crossing(x: np.ndarray, f: np.ndarray, index: int) -> float:
    """The tip position where the force last crosses zero (from below) before point ``index``."""
    below = np.nonzero(f[:index + 1] <= 0)[0]
    if not below.size:
        return float(x[0])
    k = int(below[-1])
    if k + 1 >= len(f) or f[k + 1] == f[k]:
        return float(x[k])
    t = -f[k] / (f[k + 1] - f[k])
    return float(x[k] + t * (x[k + 1] - x[k]))


def contact_threshold(x: np.ndarray, f: np.ndarray, noise: float, factor: float = 5.0) -> float:
    """The tip position where the force (far side first) rises above ``factor`` × the baseline noise for good (the
    following points too), moved back to where it crosses zero."""
    level = max(factor * noise, 1e-3 * np.nanmax(np.abs(f)) if np.isfinite(f).any() else 0.0)
    above = f > level
    run = max(3, len(f) // 200)
    windowed = np.convolve(above.astype(int), np.ones(run, dtype=int), mode="valid") == run
    starts = np.nonzero(windowed)[0]
    if not starts.size:
        raise ValueError("No contact found: the force never rises above the baseline noise")
    return _zero_crossing(x, f, int(starts[0]))


def contact_rov(x: np.ndarray, f: np.ndarray, window: int | None = None) -> float:
    """The tip position of the largest ratio of variances var(F after) / var(F before) over ``window`` points each
    side (the noise of the baseline against the rise of the contact), searched before the force reaches half its
    largest value."""
    n = len(f)
    window = window or max(5, n // 25)
    top = int(np.nanargmax(f))
    half = np.nonzero(f[:top + 1] >= 0.5 * f[top])[0]
    end = int(half[0]) if half.size else top
    if end - window < window:
        raise ValueError("Too few points before the contact for the ratio of variances")
    cumulative = np.concatenate([[0.0], np.cumsum(f)])
    squares = np.concatenate([[0.0], np.cumsum(f * f)])

    def variance(a, b):
        count = b - a
        mean = (cumulative[b] - cumulative[a]) / count
        return (squares[b] - squares[a]) / count - mean * mean

    indices = np.arange(window, min(end, n - window))
    before = variance(indices - window, indices)
    after = variance(indices, indices + window)
    ratio = after / np.maximum(before, 1e-300)
    return float(x[int(indices[int(np.argmax(ratio))])])


def contact_fit(x: np.ndarray, f: np.ndarray, exponent: float = 1.5, top: float = 1.0) -> float:
    """The contact point of the best fit of the force by 0 before contact and a(x − x_c)^exponent after (``top``: the
    part of the force range fitted), x_c searched over the points and refined between them."""
    largest = np.nanmax(f)
    use = f <= top * largest
    if top < 1.0:
        last = np.nonzero(f >= top * largest)[0]
        use &= np.arange(len(f)) <= (last[0] if last.size else len(f))
    xs, fs = x[use], f[use]
    if len(xs) < 6:
        raise ValueError("Too few points to fit the contact")
    peak = int(np.nanargmax(fs))
    candidates = np.unique(np.linspace(0, max(peak - 2, 1), min(peak, 300)).astype(int))

    def cost(xc: float) -> float:
        d = np.clip(xs - xc, 0.0, None)
        g = d ** exponent
        a = max(float(np.dot(g, fs) / max(np.dot(g, g), 1e-300)), 0.0)
        return float(np.sum((fs - a * g) ** 2))

    costs = np.array([cost(xs[i]) for i in candidates])
    best = int(np.argmin(costs))
    low = xs[candidates[max(best - 1, 0)]]
    high = xs[candidates[min(best + 1, len(candidates) - 1)]]
    if high > low:
        result = optimize.minimize_scalar(cost, bounds=(low, high), method="bounded")
        return float(result.x)
    return float(xs[candidates[best]])


def contact_point(segment: Segment, method: str = "threshold", factor: float = 5.0, exponent: float = 1.5,
                  given: float | None = None) -> float:
    """The contact point x_c of an approach segment (tip position), by ``method`` (:data:`CONTACT_METHODS`)."""
    x, f = approach_order(segment)
    if method == "manual":
        if given is None or not math.isfinite(given):
            raise ValueError("Give the contact point")
        return float(given)
    if method == "rov":
        return contact_rov(x, f)
    if method == "fit":
        return contact_fit(x, f, exponent)
    return contact_threshold(x, f, segment.noise, factor)


# ======================================================================================== contact models
@dataclass(frozen=True)
class ContactModel:
    """F = E/(1 − ν²) · g(δ) for an indentation δ ≥ 0 (``shape``(δ, geometry) = g); ``exponent``: of δ in Hertz's
    law (1 punch, 1.5 paraboloid, 2 cone), for the linearised fits; ``slope``: dg/dδ (small oscillations)."""

    name: str
    shape: Callable[[np.ndarray, dict], np.ndarray]
    exponent: float
    geometry: tuple[str, ...]  # "R" tip radius, "angle" half-angle (°), "a" punch radius, "h" film thickness
    slope: Callable[[float, dict], float] | None = None
    formula: str = ""


def _tan(degrees) -> float:
    return math.tan(math.radians(float(degrees)))


def _sphere_exact(delta: np.ndarray, geometry: dict) -> np.ndarray:
    """g(δ) of a sphere of radius R at any depth (Sneddon): δ = (a/2) ln((R + a)/(R − a)),
    g = (a² + R²)/2 · ln((R + a)/(R − a)) − aR, from the contact radius a (0 … R)."""
    radius = float(geometry["R"])
    a = radius * np.linspace(0.0, 0.999, 2000)
    log = np.log((radius + a) / (radius - a))
    depth = 0.5 * a * log
    force = 0.5 * (a * a + radius * radius) * log - a * radius
    d = np.clip(np.asarray(delta, dtype=float), 0.0, None)
    return np.interp(d, depth, force, right=np.nan)


MODELS: dict[str, ContactModel] = {
    "paraboloid": ContactModel("Hertz: paraboloid (sphere, small δ)",
                               lambda d, g: 4.0 / 3.0 * math.sqrt(g["R"]) * np.clip(d, 0, None) ** 1.5, 1.5, ("R",),
                               lambda d, g: 2.0 * math.sqrt(g["R"] * max(d, 0.0)), "F = 4/3 · E/(1−ν²) · √R · δ^3/2"),
    "sphere": ContactModel("Sphere at any depth (Sneddon)", _sphere_exact, 1.5, ("R",),
                           None, "δ = a/2 · ln((R+a)/(R−a)), F = E/(1−ν²) · [(a²+R²)/2 · ln((R+a)/(R−a)) − aR]"),
    "cone": ContactModel("Cone (Sneddon)", lambda d, g: 2.0 / math.pi * _tan(g["angle"]) * np.clip(d, 0, None) ** 2,
                         2.0, ("angle",), lambda d, g: 4.0 / math.pi * _tan(g["angle"]) * max(d, 0.0),
                         "F = 2/π · E/(1−ν²) · tan α · δ²"),
    "pyramid": ContactModel("Four-sided pyramid (Bilodeau)",
                            lambda d, g: 0.7453 * _tan(g["angle"]) * np.clip(d, 0, None) ** 2, 2.0, ("angle",),
                            lambda d, g: 1.4906 * _tan(g["angle"]) * max(d, 0.0), "F = 0.7453 · E/(1−ν²) · tan α · δ²"),
    "punch": ContactModel("Flat punch (cylinder)", lambda d, g: 2.0 * g["a"] * np.clip(d, 0, None), 1.0, ("a",),
                          lambda d, g: 2.0 * g["a"], "F = 2a · E/(1−ν²) · δ"),
    "paraboloid_bonded": ContactModel(
        "Hertz on a film bonded to a hard substrate (Dimitriadis)",
        lambda d, g: 4.0 / 3.0 * math.sqrt(g["R"]) * np.clip(d, 0, None) ** 1.5 * _film_series(
            np.sqrt(g["R"] * np.clip(d, 0, None)) / g["h"], g["nu"], True), 1.5, ("R", "h"), None,
        "F = Hertz · (1 + c₁χ + c₂χ² + c₃χ³ + c₄χ⁴), χ = √(Rδ)/h"),
    "paraboloid_free": ContactModel(
        "Hertz on a film lying free on a hard substrate (Dimitriadis)",
        lambda d, g: 4.0 / 3.0 * math.sqrt(g["R"]) * np.clip(d, 0, None) ** 1.5 * _film_series(
            np.sqrt(g["R"] * np.clip(d, 0, None)) / g["h"], g["nu"], False), 1.5, ("R", "h"), None,
        "F = Hertz · (1 + c₁χ + c₂χ² + c₃χ³ + c₄χ⁴), χ = √(Rδ)/h"),
    "cone_bonded": ContactModel(
        "Cone on a film bonded to a hard substrate (Gavara–Chadwick)",
        lambda d, g: 2.0 / math.pi * _tan(g["angle"]) * np.clip(d, 0, None) ** 2 * _cone_film(
            np.clip(d, 0, None), g["angle"], g["h"], True), 2.0, ("angle", "h"), None,
        "F = Sneddon · (1 + 1.7795·2tanα/π²·δ/h + 16·1.7795²·tan²α·δ²/h²)"),
    "cone_free": ContactModel(
        "Cone on a film lying free on a hard substrate (Gavara–Chadwick)",
        lambda d, g: 2.0 / math.pi * _tan(g["angle"]) * np.clip(d, 0, None) ** 2 * _cone_film(
            np.clip(d, 0, None), g["angle"], g["h"], False), 2.0, ("angle", "h"), None,
        "F = Sneddon · (1 + 0.388·2tanα/π²·δ/h + 16·0.388²·tan²α·δ²/h²)"),
}
ADHESIVE_MODELS = {"dmt": "DMT (Hertz less the adhesion, retract)", "jkr": "JKR (adhesive contact, retract)"}


def shape_of(model: str, delta: np.ndarray, geometry: dict) -> np.ndarray:
    return MODELS[model].shape(np.asarray(delta, dtype=float), geometry)


@dataclass
class ModulusFit:
    """The result of a fit of the Young's modulus: ``modulus`` E (Pa), ``contact`` x_c (tip position), ``indentation``
    and ``force`` of the points fitted, ``fitted`` the model there, ``r2`` and ``rmse``; ``adhesion`` (N, DMT and
    JKR), ``work`` (J/m², JKR: the work of adhesion w); ``depth`` the largest indentation fitted, ``product`` E·√R
    (paraboloids: the tip radius from a known modulus)."""

    model: str
    modulus: float
    contact: float
    indentation: np.ndarray
    force: np.ndarray
    fitted: np.ndarray
    r2: float
    rmse: float
    adhesion: float = math.nan
    work: float = math.nan
    depth: float = math.nan
    extra: dict = field(default_factory=dict)


def _r2(y: np.ndarray, fitted: np.ndarray) -> tuple[float, float]:
    residual = y - fitted
    total = float(np.sum((y - np.mean(y)) ** 2))
    sse = float(np.sum(residual ** 2))
    return (1.0 - sse / total if total > 0 else math.nan), math.sqrt(sse / max(len(y), 1))


def _fit_points(x, f, xc, depth_range, force_range):
    d = x - xc
    use = (d >= 0) & np.isfinite(f)
    if depth_range is not None:
        low, high = depth_range
        use &= (d >= (low or 0.0)) & (d <= (high if high is not None and high > 0 else np.inf))
    if force_range is not None and np.any(use):
        top = np.nanmax(f[use])
        use &= (f >= force_range[0] * top) & (f <= force_range[1] * top)
    return use


def fit_modulus(segment: Segment, model: str, geometry: dict, nu: float = 0.5, contact: float | None = None,
                fit_contact: bool = True, depth_range: tuple[float | None, float | None] | None = None,
                force_range: tuple[float, float] | None = None) -> ModulusFit:
    """Young's modulus of the approach ``segment`` with a contact model (:data:`MODELS`): for each contact point the
    modulus solved by linear least squares, the contact point itself searched about ``contact`` (or kept, without
    ``fit_contact``); the points fitted: δ in ``depth_range`` (m), F in ``force_range`` (fractions of the largest)."""
    geometry = {**geometry, "nu": nu}
    x, f = approach_order(segment)
    reduced = 1.0 - nu * nu
    if contact is None:
        contact = contact_threshold(x, f, segment.noise)

    def solve(xc: float):
        use = _fit_points(x, f, xc, depth_range, force_range)
        g = shape_of(model, x[use] - xc, geometry)
        ok = np.isfinite(g)
        if ok.sum() < 3:
            return math.inf, 0.0, use
        g, fu = g[ok], f[use][ok]
        amplitude = float(np.dot(g, fu) / max(np.dot(g, g), 1e-300))
        before = (x < xc) & (x >= xc - (x.max() - x.min()) * 0.05)  # (the points just before: should be zero)
        cost = float(np.sum((fu - amplitude * g) ** 2) + np.sum(f[before] ** 2)) / max(ok.sum() + before.sum(), 1)
        return cost, amplitude, use

    xc = float(contact)
    if fit_contact:
        span = (np.nanmax(x) - np.nanmin(x)) * 0.1
        result = optimize.minimize_scalar(lambda c: solve(c)[0], bounds=(xc - span, xc + span), method="bounded",
                                          options={"xatol": span * 1e-6})
        if math.isfinite(result.fun):
            xc = float(result.x)
    _cost, amplitude, use = solve(xc)
    if amplitude <= 0:
        raise ValueError("No indentation to fit: check the contact point and the fit range")
    delta = x[use] - xc
    fitted = amplitude * shape_of(model, delta, geometry)
    r2, rmse = _r2(f[use], fitted)
    result = ModulusFit(model, amplitude * reduced, xc, delta, f[use], fitted, r2, rmse,
                        depth=float(np.nanmax(delta)) if delta.size else math.nan)
    if "R" in MODELS[model].geometry:
        result.extra["E·√R"] = result.modulus * math.sqrt(geometry["R"])
    return result


def fit_dmt(segment: Segment, geometry: dict, nu: float = 0.5, contact: float | None = None,
            force_range: tuple[float, float] = (0.0, 1.0)) -> ModulusFit:
    """DMT on the retract ``segment``: F = 4/3·E/(1−ν²)·√R·δ^3/2 − F_ad, F_ad the pull-off force (the lowest force);
    the contact point: where the fitted Hertz force equals the adhesion (searched), the points fitted from the
    pull-off point up to the largest force (``force_range``: of F + F_ad)."""
    ok = segment.valid()
    x, f = segment.x[ok], segment.force[ok]
    adhesion = max(0.0, -float(np.nanmin(f)))
    lowest = int(np.nanargmin(f))
    top = int(np.nanargmax(f))
    lo, hi = sorted((lowest, top))
    xs, fs = x[lo:hi + 1], f[lo:hi + 1] + adhesion  # (from the pull-off to the largest force)
    span = np.nanmax(xs) - np.nanmin(xs)
    scale = np.nanmax(fs)
    use_force = (fs >= force_range[0] * scale) & (fs <= force_range[1] * scale)
    radius = geometry["R"]

    def solve(xc):
        d = np.clip(xs - xc, 0.0, None)
        g = 4.0 / 3.0 * math.sqrt(radius) * d ** 1.5
        use = use_force & (d > 0)
        if use.sum() < 3:
            return math.inf, 0.0
        a = float(np.dot(g[use], fs[use]) / max(np.dot(g[use], g[use]), 1e-300))
        return float(np.mean((fs[use] - a * g[use]) ** 2)), a

    start = float(xs[int(np.argmin(fs))]) if contact is None else float(contact)
    result = optimize.minimize_scalar(lambda c: solve(c)[0], bounds=(start - span, start + span * 0.5),
                                      method="bounded")
    xc = float(result.x)
    _c, amplitude = solve(xc)
    if amplitude <= 0:
        raise ValueError("DMT: no contact to fit on the retract")
    d = np.clip(xs - xc, 0.0, None)
    use = use_force & (d > 0)
    fitted = amplitude * 4.0 / 3.0 * math.sqrt(radius) * d[use] ** 1.5 - adhesion
    r2, rmse = _r2(fs[use] - adhesion, fitted)
    return ModulusFit("dmt", amplitude * (1.0 - nu * nu), xc, d[use], fs[use] - adhesion, fitted, r2, rmse,
                      adhesion=adhesion, depth=float(d[use].max()) if use.any() else math.nan)


def jkr_branch(reduced: float, work: float, radius: float, count: int = 600) -> tuple[np.ndarray, np.ndarray]:
    """(δ, F) of the JKR contact of a rigid sphere of radius R on a sample of reduced modulus E* = E/(1 − ν²) with a
    work of adhesion w, on its stable branch under a controlled displacement (from the smallest δ upwards):
    F = K a³/R − √(6π w K a³), δ = a²/R − (2/3)√(6π w a/K), K = 4E*/3."""
    k = 4.0 * reduced / 3.0
    a0 = (6.0 * math.pi * work * radius * radius / k) ** (1.0 / 3.0) if work > 0 else 1e-9
    a = a0 * np.linspace(0.02, 6.0, count) ** 1.0
    force = k * a ** 3 / radius - np.sqrt(6.0 * math.pi * work * k * a ** 3)
    depth = a * a / radius - 2.0 / 3.0 * np.sqrt(6.0 * math.pi * work * a / k)
    start = int(np.argmin(depth))  # (below: unstable, the tip jumps off under a controlled displacement)
    return depth[start:], force[start:]


def fit_jkr(segment: Segment, geometry: dict, nu: float = 0.5, start: ModulusFit | None = None) -> ModulusFit:
    """JKR on the retract ``segment``: the reduced modulus, the work of adhesion w and the contact point fitted (least
    squares on the force along the stable branch), started from DMT."""
    radius = geometry["R"]
    start = start or fit_dmt(segment, geometry, nu)
    ok = segment.valid()
    x, f = segment.x[ok], segment.force[ok]
    lowest = int(np.nanargmin(f))
    top = int(np.nanargmax(f))
    lo, hi = sorted((lowest, top))
    xs, fs = x[lo:hi + 1], f[lo:hi + 1]
    adhesion = max(-float(np.nanmin(f)), 1e-15)
    reduced0 = start.modulus / (1.0 - nu * nu)
    work0 = 2.0 * adhesion / (3.0 * math.pi * radius)
    span = float(np.nanmax(xs) - np.nanmin(xs))

    def model(params):
        reduced, work, xc = math.exp(params[0]), math.exp(params[1]), params[2]
        depth, force = jkr_branch(reduced, work, radius)
        return np.interp(xs - xc, depth, force, left=np.nan, right=np.nan)

    def residual(params):
        r = (model(params) - fs) / max(np.nanmax(np.abs(fs)), 1e-30)
        return np.where(np.isfinite(r), r, 1.0)

    guess = [math.log(max(reduced0, 1.0)), math.log(max(work0, 1e-9)), start.contact]
    fit = optimize.least_squares(residual, guess, x_scale=[1.0, 1.0, max(span, 1e-12)])
    reduced, work, xc = math.exp(fit.x[0]), math.exp(fit.x[1]), float(fit.x[2])
    fitted = model(fit.x)
    use = np.isfinite(fitted)
    r2, rmse = _r2(fs[use], fitted[use])
    return ModulusFit("jkr", reduced * (1.0 - nu * nu), xc, xs[use] - xc, fs[use], fitted[use], r2, rmse,
                      adhesion=1.5 * math.pi * work * radius, work=work,
                      depth=float(np.nanmax(xs[use] - xc)) if use.any() else math.nan)


def elasticity_spectrum(segment: Segment, model: str, geometry: dict, nu: float, contact: float,
                        smallest: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """(δ, E(δ)): the modulus at each indentation, the model solved point by point, E = (1 − ν²)·F/g(δ) (δ above
    ``smallest``: the first points, divided by almost zero, are noisy)."""
    x, f = approach_order(segment)
    delta = x - contact
    use = (delta > max(smallest, 0.0)) & np.isfinite(f)
    g = shape_of(model, delta[use], {**geometry, "nu": nu})
    return delta[use], (1.0 - nu * nu) * f[use] / g


def contact_stiffness(segment: Segment, contact: float, low: float = 0.3, high: float = 0.9,
                      spring: float | None = None) -> tuple[float, float]:
    """(effective stiffness dF/dp of the approach between ``low`` and ``high`` of its largest force, the sample's
    stiffness k_s = k_eff·k/(k − k_eff) with the cantilever's ``spring`` constant k; NaN without it)."""
    ok = segment.valid()
    p, f = segment.p[ok], segment.force[ok]
    top = np.nanmax(f)
    use = (f >= low * top) & (f <= high * top) & (segment.x[ok] >= contact)
    if use.sum() < 3:
        raise ValueError("Too few points in contact for the stiffness")
    slope = float(np.polyfit(p[use], f[use], 1)[0])
    sample = slope * spring / (spring - slope) if spring and spring > slope > 0 else math.nan
    return slope, sample


# ======================================================================================== unloading
TIPS = {"berkovich": ("Berkovich", lambda h, g: 24.5 * h * h, 0.72, 1.034),
        "vickers": ("Vickers", lambda h, g: 24.504 * h * h, 0.72, 1.012),
        "cube": ("Cube corner", lambda h, g: 2.598 * h * h, 0.72, 1.034),
        "cone": ("Cone (half-angle α)", lambda h, g: math.pi * (h * _tan(g["angle"])) ** 2, 0.72, 1.0),
        "sphere": ("Sphere (radius R)", lambda h, g: math.pi * (2.0 * g["R"] * h - h * h), 0.75, 1.0),
        "punch": ("Flat punch (radius a)", lambda h, g: math.pi * g["a"] ** 2, 1.0, 1.0)}


@dataclass
class UnloadingResult:
    force_max: float
    depth_max: float
    final_depth: float
    exponent: float
    stiffness: float
    contact_depth: float
    area: float
    reduced_modulus: float
    modulus: float
    hardness: float
    depth: np.ndarray
    force: np.ndarray
    fitted: np.ndarray
    r2: float


def oliver_pharr(retract: Segment, contact: float, tip: str, geometry: dict, nu: float = 0.3,
                 tip_modulus: float = math.inf, tip_nu: float = 0.07, fit_range: tuple[float, float] = (0.25, 0.95)
                 ) -> UnloadingResult:
    """Oliver–Pharr: the unloading (retract) fitted by F = α(h − h_f)^m between ``fit_range`` of the largest force
    (h = x − x_c the depth below the approach's contact point); S = dF/dh at h_max, h_c = h_max − ε·F_max/S,
    A(h_c) of the ``tip`` (:data:`TIPS`), E_r = √π·S/(2β√A), 1/E_r = (1 − ν²)/E + (1 − ν_i²)/E_i, H = F_max/A."""
    ok = retract.valid()
    h, f = retract.x[ok] - contact, retract.force[ok]
    top = int(np.nanargmax(f))
    f_max, h_max = float(f[top]), float(h[top])
    if f_max <= 0:
        raise ValueError("No load on the retract")
    after = np.arange(len(f)) >= top  # (the unloading: from the largest force on)
    use = after & (f >= fit_range[0] * f_max) & (f <= fit_range[1] * f_max)
    if use.sum() < 4:
        raise ValueError("Too few unloading points in the fit range")
    hu, fu = h[use], f[use]

    def residual(params):
        alpha, hf, m = math.exp(params[0]), params[1], params[2]
        return (alpha * np.clip(hu - hf, 0, None) ** m - fu) / f_max

    hf0 = float(hu.min() - 0.1 * (hu.max() - hu.min()))
    m0 = 1.5
    alpha0 = f_max / max(h_max - hf0, 1e-15) ** m0
    span = float(hu.max() - hu.min()) or 1e-9
    fit = optimize.least_squares(residual, [math.log(alpha0), hf0, m0], x_scale=[1.0, span, 0.1],
                                 bounds=([-np.inf, -np.inf, 1.0], [np.inf, float(hu.min()), 3.0]),
                                 xtol=1e-12, ftol=1e-12, gtol=1e-12)
    alpha, hf, m = math.exp(fit.x[0]), float(fit.x[1]), float(fit.x[2])
    stiffness = alpha * m * max(h_max - hf, 1e-15) ** (m - 1.0)
    name, area_of, epsilon, beta = TIPS[tip]
    hc = h_max - epsilon * f_max / stiffness
    area = float(area_of(max(hc, 0.0), geometry))
    if not area > 0:
        raise ValueError("The contact depth is not positive: check the contact point and the tip")
    reduced = math.sqrt(math.pi) * stiffness / (2.0 * beta * math.sqrt(area))
    inverse = 1.0 / reduced - ((1.0 - tip_nu ** 2) / tip_modulus if math.isfinite(tip_modulus) else 0.0)
    modulus = (1.0 - nu * nu) / inverse if inverse > 0 else math.nan
    fitted = alpha * np.clip(hu - hf, 0, None) ** m
    r2, _rmse = _r2(fu, fitted)
    return UnloadingResult(f_max, h_max, hf, m, stiffness, hc, area, reduced, modulus, f_max / area, hu, fu, fitted, r2)


# ======================================================================================== adhesion
@dataclass
class Rupture:
    index: int
    force: float          # N (positive: the pull before the rupture)
    distance: float       # m from the contact point
    slope: float          # N/m before the rupture (the linker's stiffness)
    loading_rate: float   # N/s (slope × retract velocity; NaN without it)


@dataclass
class AdhesionResult:
    pull_off: float              # N (positive)
    pull_off_distance: float     # m from the contact point
    work: float                  # J
    detachment: float            # m from the contact point: where the force is back on the baseline for good
    events: list[Rupture]
    separation: np.ndarray       # the retract: separation from the contact point (m)
    force: np.ndarray


def adhesion(retract: Segment, contact: float, velocity: float | None = None, factor: float = 4.0,
             smooth: int = 3, smallest: float = 0.0) -> AdhesionResult:
    """The adhesion of the retract segment: pull-off force (the lowest force), its distance from the contact point,
    the work of adhesion ∫ −F ds over the attractive part, the detachment distance, and the unbinding events — jumps of
    the force towards zero larger than ``factor`` × the baseline noise (and ``smallest``), each with its rupture force,
    distance, the slope before it and the loading rate (slope × ``velocity``)."""
    ok = retract.valid()
    order = np.argsort(-retract.p[ok], kind="stable")  # (from the sample outwards)
    s = contact - retract.x[ok][order]
    f = retract.force[ok][order]
    if len(f) < 5:
        raise ValueError("Too few points on the retract")
    lowest = int(np.nanargmin(f))
    pull_off = max(0.0, -float(f[lowest]))
    attractive = np.clip(-f, 0.0, None)
    start = np.nonzero(f[:lowest + 1] >= 0)[0]
    first = int(start[-1]) if start.size else 0
    noise = max(retract.noise, 1e-30)
    level = factor * noise
    tail = np.nonzero(f < -level)[0]
    last = int(tail[-1]) if tail.size else lowest
    sorted_s = s[first:last + 2]
    work = float(trapezoid(attractive[first:last + 2], sorted_s)) if len(sorted_s) > 1 else 0.0
    detachment = float(s[min(last + 1, len(s) - 1)])
    # unbinding events: the force jumps back towards zero
    width = max(1, int(smooth))
    kernel = np.ones(width) / width
    smoothed = np.convolve(f, kernel, mode="same") if width > 1 else f.copy()
    jump = np.zeros_like(f)
    span = max(1, width)
    jump[:-span] = smoothed[span:] - smoothed[:-span]
    events: list[Rupture] = []
    threshold = max(level, smallest)
    # (a rupture: a jump far steeper than the force's change around it — not the steady return of an adhesion)
    reach = 10 * span
    magnitude = np.abs(jump)

    def steep(i: int) -> bool:
        around = np.concatenate([magnitude[max(0, i - reach):max(0, i - span)], magnitude[i + 2 * span:i + reach]])
        return not around.size or jump[i] > 4.0 * float(np.median(around))

    candidates = np.array([i for i in np.nonzero((jump > threshold) & (smoothed < -threshold))[0] if steep(int(i))],
                          dtype=int)
    groups = np.split(candidates, np.nonzero(np.diff(candidates) > span)[0] + 1) if candidates.size else []
    previous = first
    for group in groups:
        if not group.size:
            continue
        i = int(group[int(np.argmax(jump[group]))])
        i = int(i + np.argmin(f[i:i + span + 1]))  # (the lowest point before the jump)
        lo = max(previous, i - max(8, len(f) // 100))
        slope = math.nan
        if i - lo >= 3:
            slope = float(-np.polyfit(s[lo:i + 1], f[lo:i + 1], 1)[0])
        rate = slope * velocity if velocity and math.isfinite(slope) and slope > 0 else math.nan  # (loaded: rising)
        events.append(Rupture(i, -float(f[i]), float(s[i]), slope, rate))
        previous = i + span
    return AdhesionResult(pull_off, float(s[lowest]), work, detachment, events, s, f)


def surface_energy(pull_off: float, radius: float, model: str = "jkr") -> float:
    """The work of adhesion w (J/m²) from the pull-off force of a sphere: JKR F = (3/2)πwR, DMT F = 2πwR."""
    return pull_off / ((1.5 if model == "jkr" else 2.0) * math.pi * radius)


def tabor(radius: float, work: float, reduced: float, spacing: float = TABOR_SPACING) -> float:
    """Tabor's parameter μ = (R w² / (E*² z0³))^(1/3): above about 5 the JKR model applies, below 0.1 DMT."""
    return (radius * work * work / (reduced * reduced * spacing ** 3)) ** (1.0 / 3.0)


# ======================================================================================== polymers
POLYMER_MODELS = {"wlc_bouchiat": "Worm-like chain (Bouchiat)", "wlc_ms": "Worm-like chain (Marko–Siggia)",
                  "ewlc": "Extensible worm-like chain (Odijk)", "fjc": "Freely jointed chain",
                  "efjc": "Extensible freely jointed chain"}


def wlc_force(extension: np.ndarray, contour: float, persistence: float, temperature: float = ROOM_TEMPERATURE,
              model: str = "wlc_bouchiat") -> np.ndarray:
    """The force of a worm-like chain of contour length L and persistence length P at an extension x:
    F·P/kT = 1/(4(1 − x/L)²) − 1/4 + x/L (Marko–Siggia) + Σ αᵢ(x/L)ⁱ, i = 2…7 (Bouchiat)."""
    u = np.clip(np.asarray(extension, dtype=float) / contour, 0.0, 0.999)
    value = 0.25 / (1.0 - u) ** 2 - 0.25 + u
    if model == "wlc_bouchiat":
        value = value + sum(a * u ** (i + 2) for i, a in enumerate(BOUCHIAT))
    return KB * temperature / persistence * value


def ewlc_extension(force: np.ndarray, contour: float, persistence: float, stretch: float,
                   temperature: float = ROOM_TEMPERATURE) -> np.ndarray:
    """Extensible worm-like chain at high force (Odijk): x = L·[1 − ½√(kT/(F·P)) + F/K₀]."""
    f = np.clip(np.asarray(force, dtype=float), 1e-18, None)
    return contour * (1.0 - 0.5 * np.sqrt(KB * temperature / (f * persistence)) + f / stretch)


def fjc_extension(force: np.ndarray, contour: float, kuhn: float, temperature: float = ROOM_TEMPERATURE,
                  stretch: float | None = None) -> np.ndarray:
    """Freely jointed chain: x = L·[coth(F·b/kT) − kT/(F·b)] (Langevin), × (1 + F/S) when extensible."""
    f = np.clip(np.asarray(force, dtype=float), 1e-18, None)
    y = f * kuhn / (KB * temperature)
    langevin = np.where(y > 1e-4, 1.0 / np.tanh(np.clip(y, 1e-4, None)) - 1.0 / np.clip(y, 1e-4, None), y / 3.0)
    extension = contour * langevin
    return extension * (1.0 + f / stretch) if stretch else extension


@dataclass
class PolymerFit:
    model: str
    parameters: dict[str, float]
    extension: np.ndarray
    force: np.ndarray
    fitted: np.ndarray       # the model's force at the extensions (WLC) or extension at the forces (FJC, eWLC)
    r2: float


def fit_polymer(extension: np.ndarray, force: np.ndarray, model: str = "wlc_bouchiat",
                temperature: float = ROOM_TEMPERATURE, persistence: float | None = None) -> PolymerFit:
    """A polymer model (:data:`POLYMER_MODELS`) fitted to a stretch of the retract — the extension (m, from the
    contact point) and the pulling force (N, positive): L and P (``persistence`` given: fixed), K₀ (eWLC), b (FJC),
    S (extensible FJC)."""
    x, f = np.asarray(extension, dtype=float), np.asarray(force, dtype=float)
    ok = np.isfinite(x) & np.isfinite(f) & (f > 0) & (x > 0)
    x, f = x[ok], f[ok]
    if len(x) < 4:
        raise ValueError("Too few points with a pulling force to fit")
    kt = KB * temperature
    lmax = float(x.max())
    scale_f = float(f.max())
    if model in ("wlc_bouchiat", "wlc_ms"):
        def residual(v):
            contour, p = math.exp(v[0]), (persistence if persistence else math.exp(v[1]))
            return (wlc_force(x, contour, p, temperature, model) - f) / scale_f
        guess = [math.log(lmax * 1.1), math.log(persistence or 0.4e-9)]
        fit = optimize.least_squares(residual, guess, bounds=([math.log(lmax * 1.0001), math.log(1e-12)],
                                                               [math.log(lmax * 20), math.log(1e-5)]))
        contour, p = math.exp(fit.x[0]), (persistence or math.exp(fit.x[1]))
        fitted = wlc_force(x, contour, p, temperature, model)
        r2, _ = _r2(f, fitted)
        return PolymerFit(model, {"L": contour, "P": p}, x, f, fitted, r2)
    if model == "ewlc":
        def residual(v):
            p = persistence or math.exp(v[1])
            return (ewlc_extension(f, math.exp(v[0]), p, math.exp(v[2]), temperature) - x) / lmax
        guess = [math.log(lmax), math.log(persistence or 50e-9), math.log(1000e-12)]
        fit = optimize.least_squares(residual, guess)
        contour, p, stretch = math.exp(fit.x[0]), persistence or math.exp(fit.x[1]), math.exp(fit.x[2])
        fitted = ewlc_extension(f, contour, p, stretch, temperature)
        r2, _ = _r2(x, fitted)
        return PolymerFit(model, {"L": contour, "P": p, "K₀": stretch}, x, f, fitted, r2)
    extensible = model == "efjc"

    def residual(v):
        stretch = math.exp(v[2]) if extensible else None
        return (fjc_extension(f, math.exp(v[0]), math.exp(v[1]), temperature, stretch) - x) / lmax
    guess = [math.log(lmax * 1.2), math.log(kt / max(np.median(f), 1e-15))] + ([math.log(1e-9)] if extensible else [])
    fit = optimize.least_squares(residual, guess)
    contour, kuhn = math.exp(fit.x[0]), math.exp(fit.x[1])
    stretch = math.exp(fit.x[2]) if extensible else None
    fitted = fjc_extension(f, contour, kuhn, temperature, stretch)
    r2, _ = _r2(x, fitted)
    parameters = {"L": contour, "b": kuhn}
    if extensible:
        parameters["S"] = stretch
    return PolymerFit(model, parameters, x, f, fitted, r2)


def contour_lengths(extension: np.ndarray, force: np.ndarray, persistence: float,
                    temperature: float = ROOM_TEMPERATURE, smallest: float = 0.0, model: str = "wlc_bouchiat"
                    ) -> np.ndarray:
    """The contour length transform: the contour length L of each point (x, F) of the retract with a pulling force
    above ``smallest``, the WLC solved for L at a persistence length P (the points of one unfolding share an L)."""
    x, f = np.asarray(extension, dtype=float), np.asarray(force, dtype=float)
    ok = np.isfinite(x) & np.isfinite(f) & (f > max(smallest, 0.0)) & (x > 0)
    target = f[ok] * persistence / (KB * temperature)
    low, high = np.zeros_like(target), np.full_like(target, 0.999)
    for _ in range(60):  # (bisection: F(u) grows with u)
        middle = 0.5 * (low + high)
        value = 0.25 / (1.0 - middle) ** 2 - 0.25 + middle
        if model == "wlc_bouchiat":
            value = value + sum(a * middle ** (i + 2) for i, a in enumerate(BOUCHIAT))
        smaller = value < target
        low = np.where(smaller, middle, low)
        high = np.where(smaller, high, middle)
    return x[ok] / (0.5 * (low + high))


def histogram(values: np.ndarray, width: float, lowest: float | None = None, highest: float | None = None
              ) -> tuple[np.ndarray, np.ndarray]:
    """(centres, counts) of a histogram of bins of ``width``."""
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]
    if not values.size or not width > 0:
        return np.array([]), np.array([])
    lo = values.min() if lowest is None else lowest
    hi = values.max() if highest is None else highest
    count = int(min(max(math.ceil((hi - lo) / width), 1), 20000))
    counts, edges = np.histogram(values, bins=count, range=(lo, lo + count * width))
    return 0.5 * (edges[1:] + edges[:-1]), counts.astype(float)


# ======================================================================================== dynamic force spectroscopy
DFS_MODELS = {"bell": "Bell–Evans", "dhs_cusp": "Dudko–Hummer–Szabo, cusp (ν = 1/2)",
              "dhs_cubic": "Dudko–Hummer–Szabo, linear-cubic (ν = 2/3)"}


def bell_evans_force(rate: np.ndarray, distance: float, off_rate: float,
                     temperature: float = ROOM_TEMPERATURE) -> np.ndarray:
    """The most probable rupture force at a loading rate r: F* = (kT/x_β)·ln(r·x_β/(k_off·kT))."""
    kt = KB * temperature
    return kt / distance * np.log(np.asarray(rate, dtype=float) * distance / (off_rate * kt))


def dhs_force(rate: np.ndarray, distance: float, off_rate: float, barrier: float, nu: float,
              temperature: float = ROOM_TEMPERATURE) -> np.ndarray:
    """The mean rupture force of Dudko, Hummer and Szabo: ⟨F⟩ = ΔG/(ν x)·{1 − [kT/ΔG · ln(kT·k_off·e^(ΔG/kT + γ)/
    (x·r))]^ν} (ν = 1/2 a cusp, 2/3 a linear-cubic free energy; ΔG the barrier, γ Euler's constant)."""
    kt = KB * temperature
    argument = kt * off_rate * np.exp(barrier / kt + EULER_GAMMA) / (distance * np.asarray(rate, dtype=float))
    inner = np.clip(kt / barrier * np.log(argument), 0.0, None)
    return barrier / (nu * distance) * (1.0 - inner ** nu)


@dataclass
class DFSFit:
    model: str
    distance: float
    off_rate: float
    barrier: float
    rate: np.ndarray
    force: np.ndarray
    r2: float


def bin_by_rate(rate: np.ndarray, force: np.ndarray, bins: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(median rate, mean force, standard deviation) of the ruptures in ``bins`` bins of log(rate)."""
    rate, force = np.asarray(rate, dtype=float), np.asarray(force, dtype=float)
    ok = (rate > 0) & np.isfinite(force)
    rate, force = rate[ok], force[ok]
    edges = np.linspace(np.log10(rate.min()), np.log10(rate.max()) + 1e-12, bins + 1)
    index = np.clip(np.digitize(np.log10(rate), edges) - 1, 0, bins - 1)
    out = [(np.median(rate[index == k]), np.mean(force[index == k]), np.std(force[index == k]))
           for k in range(bins) if np.any(index == k)]
    return tuple(np.array(column) for column in zip(*out)) if out else (np.array([]),) * 3


def fit_dfs(rate: np.ndarray, force: np.ndarray, model: str = "bell",
            temperature: float = ROOM_TEMPERATURE) -> DFSFit:
    """Bell–Evans (a line of F against ln r: x_β = kT/slope, k_off = x_β/kT·e^(−intercept/slope)) or Dudko–Hummer–
    Szabo (x, k_off, ΔG by least squares) fitted to rupture forces at their loading rates."""
    rate, force = np.asarray(rate, dtype=float), np.asarray(force, dtype=float)
    ok = (rate > 0) & np.isfinite(force) & (force > 0)
    rate, force = rate[ok], force[ok]
    if len(rate) < 3 or np.ptp(np.log(rate)) <= 0:
        raise ValueError("Ruptures at several loading rates are needed")
    kt = KB * temperature
    slope, intercept = np.polyfit(np.log(rate), force, 1)
    if slope <= 0:
        raise ValueError("The rupture force does not grow with the loading rate")
    distance = kt / slope
    off_rate = distance / kt * math.exp(-intercept / slope)
    if model == "bell":
        fitted = bell_evans_force(rate, distance, off_rate, temperature)
        r2, _ = _r2(force, fitted)
        return DFSFit(model, distance, off_rate, math.nan, rate, fitted, r2)
    nu = 0.5 if model == "dhs_cusp" else 2.0 / 3.0
    scale = float(np.max(force))

    def residual(v):
        return (dhs_force(rate, math.exp(v[0]), math.exp(v[1]), math.exp(v[2]), nu, temperature) - force) / scale

    guess = [math.log(distance), math.log(off_rate), math.log(20 * kt)]
    fit = optimize.least_squares(residual, guess)
    distance, off_rate, barrier = (math.exp(v) for v in fit.x)
    fitted = dhs_force(rate, distance, off_rate, barrier, nu, temperature)
    r2, _ = _r2(force, fitted)
    return DFSFit(model, distance, off_rate, barrier, rate, fitted, r2)


# ======================================================================================== energy
@dataclass
class Energies:
    dissipated: float        # J: ∮ F dp, approach minus retract
    indentation_work: float  # J: ∫ F dx of the approach in contact (F > 0)
    elastic_work: float      # J: ∫ F dx of the retract while F > 0
    adhesion_work: float     # J: ∫ −F dx of the retract while F < 0
    plasticity: float        # (indentation − elastic) / indentation


def energies(approach: Segment, retract: Segment) -> Energies:
    """The energies of a force curve: dissipated (the area between approach and retract against the push coordinate),
    the work of the indentation, the elastic (recovered) work, the work of adhesion, the plasticity index."""
    a_ok, r_ok = approach.valid(), retract.valid()
    pa, fa = approach.p[a_ok], approach.force[a_ok]
    pr, fr = retract.p[r_ok], retract.force[r_ok]
    oa, orr = np.argsort(pa), np.argsort(pr)
    pa, fa, pr, fr = pa[oa], fa[oa], pr[orr], fr[orr]
    low, high = max(pa.min(), pr.min()), min(pa.max(), pr.max())
    grid = np.linspace(low, high, 2000)
    dissipated = float(trapezoid(np.interp(grid, pa, fa) - np.interp(grid, pr, fr), grid))
    xa, xr = approach.x[a_ok][oa], retract.x[r_ok][orr]
    push = fa > 0
    indentation = float(trapezoid(np.where(push, fa, 0.0), xa)) if push.any() else 0.0
    elastic = float(trapezoid(np.clip(fr, 0, None), xr))
    adhesion_work = float(trapezoid(np.clip(-fr, 0, None), xr))
    plasticity = (indentation - elastic) / indentation if indentation > 0 else math.nan
    return Energies(dissipated, indentation, elastic, abs(adhesion_work), plasticity)


# ======================================================================================== viscoelasticity
RELAXATION_MODELS = {"power": "Power law: E(t) = E₀·(t/t₀)^−α", "sls": "Standard linear solid: E(t) = E∞ + (E₀ − E∞)·e^(−t/τ)",
                     "maxwell2": "Two-arm Maxwell: E(t) = E∞ + E₁·e^(−t/τ₁) + E₂·e^(−t/τ₂)",
                     "elastic": "Elastic: E(t) = E"}
RELAXATION_PARAMETERS = {"power": ("E₀", "α"), "sls": ("E₀", "E∞", "τ"), "maxwell2": ("E∞", "E₁", "τ₁", "E₂", "τ₂"),
                         "elastic": ("E",)}
CREEP_MODELS = {"power": "Power law: J(t) = J₀·(t/t₀)^α", "sls": "Standard linear solid: J(t) = 1/E₁ + (1/E₂)·(1 − e^(−t/τ))",
                "burgers": "Burgers: J(t) = 1/E₁ + t/η₁ + (1/E₂)·(1 − e^(−t/τ))"}
CREEP_PARAMETERS = {"power": ("J₀", "α"), "sls": ("E₁", "E₂", "τ"), "burgers": ("E₁", "η₁", "E₂", "τ")}
T0 = 1.0  # s: the time of reference of the power laws


def relaxation_modulus(t: np.ndarray, model: str, params) -> np.ndarray:
    """E(t) of a relaxation ``model`` (:data:`RELAXATION_MODELS`) with ``params`` (:data:`RELAXATION_PARAMETERS`)."""
    t = np.asarray(t, dtype=float)
    if model == "power":
        e0, alpha = params
        return e0 * (np.clip(t, 1e-12, None) / T0) ** (-alpha)
    if model == "sls":
        e0, einf, tau = params
        return einf + (e0 - einf) * np.exp(-t / tau)
    if model == "maxwell2":
        einf, e1, t1, e2, t2 = params
        return einf + e1 * np.exp(-t / t1) + e2 * np.exp(-t / t2)
    return np.full_like(t, params[0])


def relaxation_integral(s: np.ndarray, model: str, params) -> np.ndarray:
    """∫₀ˢ E(u) du of a relaxation model (its mean over a time step is then exact, also for the power law, infinite
    at 0)."""
    s = np.asarray(s, dtype=float)
    if model == "power":
        e0, alpha = params
        return e0 * T0 ** alpha * np.clip(s, 0.0, None) ** (1.0 - alpha) / (1.0 - alpha)
    if model == "sls":
        e0, einf, tau = params
        return einf * s + (e0 - einf) * tau * (1.0 - np.exp(-s / tau))
    if model == "maxwell2":
        einf, e1, t1, e2, t2 = params
        return einf * s + e1 * t1 * (1.0 - np.exp(-s / t1)) + e2 * t2 * (1.0 - np.exp(-s / t2))
    return params[0] * s


def creep_compliance(t: np.ndarray, model: str, params) -> np.ndarray:
    t = np.asarray(t, dtype=float)
    if model == "power":
        j0, alpha = params
        return j0 * (np.clip(t, 1e-12, None) / T0) ** alpha
    if model == "sls":
        e1, e2, tau = params
        return 1.0 / e1 + (1.0 / e2) * (1.0 - np.exp(-t / tau))
    e1, eta, e2, tau = params
    return 1.0 / e1 + t / eta + (1.0 / e2) * (1.0 - np.exp(-t / tau))


def indenter(model: str, geometry: dict, nu: float) -> tuple[float, float]:
    """(C, n) of F = C·E·δⁿ for an elastic material (C including 1/(1 − ν²)): paraboloid 4√R/3, cone 2tanα/π,
    pyramid 0.7453·tanα, punch 2a."""
    reduced = 1.0 / (1.0 - nu * nu)
    if model == "cone":
        return 2.0 / math.pi * _tan(geometry["angle"]) * reduced, 2.0
    if model == "pyramid":
        return 0.7453 * _tan(geometry["angle"]) * reduced, 2.0
    if model == "punch":
        return 2.0 * geometry["a"] * reduced, 1.0
    return 4.0 / 3.0 * math.sqrt(geometry["R"]) * reduced, 1.5


def ting_force(t: np.ndarray, delta: np.ndarray, integral: Callable[[np.ndarray], np.ndarray], constant: float,
               exponent: float) -> np.ndarray:
    """The force of a viscoelastic indentation δ(t) (one approach then retract, uniform times ``t``) for a relaxation
    modulus E(t) (Ting 1966): while the contact grows F(t) = C·∫₀ᵗ E(t − τ)·d(δⁿ)/dτ dτ; while it shrinks the same
    integral up to t₁(t), the time of the approach when ∫_{t₁}^{t} E(t − τ)·dδ/dτ dτ = 0 (F = 0 once t₁ is the start).
    ``integral``: s ↦ ∫₀ˢ E — E is taken as its exact mean over each time step."""
    t = np.asarray(t, dtype=float)
    delta = np.clip(np.asarray(delta, dtype=float), 0.0, None)
    n = len(t)
    step = (t[-1] - t[0]) / max(n - 1, 1)
    kernel = np.diff(integral(np.arange(n + 1) * step)) / step  # (the mean of E over each lag step)
    d_delta = np.diff(delta, prepend=delta[0])
    d_power = np.diff(delta ** exponent, prepend=delta[0] ** exponent)
    top = int(np.argmax(delta))
    force = np.zeros(n)
    for i in range(n):
        weights = kernel[i - np.arange(i + 1)]  # E(t_i − τ_k), k = 0 … i
        if i <= top:
            force[i] = constant * float(np.dot(weights, d_power[:i + 1]))
            continue
        # ∫_{t1}^{t} E dδ: the sum from k to i, the largest k ≤ top where it is not negative
        tail = np.cumsum((weights * d_delta[:i + 1])[::-1])[::-1]  # tail[k] = Σ_{j=k}^{i}
        positive = np.nonzero(tail[:top + 1] >= 0)[0]
        if not positive.size:
            force[i] = 0.0
            continue
        k = int(positive[-1])
        part = float(np.dot(weights[:k + 1], d_power[:k + 1]))
        if k + 1 <= top and tail[k] != tail[k + 1]:  # (between two points: the share of the next step)
            share = tail[k] / (tail[k] - tail[k + 1])
            part += share * weights[k + 1] * d_power[k + 1]
        force[i] = constant * max(part, 0.0)
    return force


@dataclass
class TingFit:
    model: str
    parameters: tuple[float, ...]
    time: np.ndarray
    indentation: np.ndarray
    force: np.ndarray
    fitted: np.ndarray
    r2: float


def fit_ting(t: np.ndarray, delta: np.ndarray, force: np.ndarray, model: str, geometry_model: str, geometry: dict,
             nu: float = 0.5, guess: tuple[float, ...] | None = None) -> TingFit:
    """A relaxation modulus (:data:`RELAXATION_MODELS`) fitted to the force of a whole indentation (approach and
    retract, uniform times) with Ting's solution (:func:`ting_force`)."""
    constant, exponent = indenter(geometry_model, geometry, nu)
    t, delta, force = (np.asarray(v, dtype=float) for v in (t, delta, force))
    top = int(np.argmax(delta))
    elastic = max(float(np.max(force)) / (constant * max(delta[top], 1e-15) ** exponent), 1.0)
    duration = t[-1] - t[0]
    if guess is None:
        guess = {"power": (elastic, 0.1), "sls": (2.0 * elastic, 0.5 * elastic, 0.2 * duration),
                 "maxwell2": (0.5 * elastic, elastic, 0.05 * duration, elastic, duration),
                 "elastic": (elastic,)}[model]
    scale = float(np.max(np.abs(force))) or 1.0

    def unpack(v):  # (the moduli and times as logarithms: positive; α as it is)
        return tuple(v[j] if name == "α" else math.exp(v[j]) for j, name in enumerate(RELAXATION_PARAMETERS[model]))

    def residual(v):
        params = unpack(v)
        modelled = ting_force(t - t[0], delta, lambda s: relaxation_integral(s, model, params), constant, exponent)
        return (modelled - force) / scale

    start = [g if name == "α" else math.log(max(g, 1e-30)) for name, g in zip(RELAXATION_PARAMETERS[model], guess)]
    lower = [0.0 if name == "α" else -np.inf for name in RELAXATION_PARAMETERS[model]]
    upper = [0.999 if name == "α" else np.inf for name in RELAXATION_PARAMETERS[model]]
    fit = optimize.least_squares(residual, start, bounds=(lower, upper))
    params = unpack(fit.x)
    fitted = ting_force(t - t[0], delta, lambda s: relaxation_integral(s, model, params), constant, exponent)
    r2, _rmse = _r2(force, fitted)
    return TingFit(model, params, t, delta, force, fitted, r2)


def uniform_time(times: np.ndarray, values: list[np.ndarray], count: int = 400
                 ) -> tuple[np.ndarray, list[np.ndarray]]:
    """The values resampled on ``count`` uniform times over the span of ``times`` (increasing)."""
    grid = np.linspace(times[0], times[-1], count)
    return grid, [np.interp(grid, times, v) for v in values]


def _positive_times(t: np.ndarray) -> np.ndarray:
    """The times with the first (0) at half a step: a power law is infinite (or zero) at t = 0."""
    step = (t[1] - t[0]) if len(t) > 1 else 1e-3
    return np.where(t > 0, t, 0.5 * step)


def _fit_time_model(t, y, function, names, guess):
    scale = float(np.max(np.abs(y))) or 1.0

    def unpack(v):
        return tuple(v[j] if name == "α" else math.exp(v[j]) for j, name in enumerate(names))

    def residual(v):
        return (function(t, unpack(v)) - y) / scale

    start = [g if name == "α" else math.log(max(g, 1e-30)) for name, g in zip(names, guess)]
    lower = [-0.999 if name == "α" else -np.inf for name in names]
    upper = [0.999 if name == "α" else np.inf for name in names]
    fit = optimize.least_squares(residual, start, bounds=(lower, upper))
    params = unpack(fit.x)
    fitted = function(t, params)
    r2, _ = _r2(y, fitted)
    return params, fitted, r2


def fit_relaxation(t: np.ndarray, force: np.ndarray, depth: float, geometry_model: str, geometry: dict,
                   nu: float = 0.5, model: str = "sls") -> tuple[tuple[float, ...], np.ndarray, np.ndarray, float]:
    """Stress relaxation at a constant indentation δ₀: E(t) = F(t)/(C·δ₀ⁿ) (times from the first point), a relaxation
    model fitted; (parameters, E(t), fitted E(t), R²)."""
    constant, exponent = indenter(geometry_model, geometry, nu)
    t = np.asarray(t, dtype=float) - t[0]
    modulus = np.asarray(force, dtype=float) / (constant * depth ** exponent)
    first, last = float(np.mean(modulus[:3])), float(np.mean(modulus[-3:]))
    span = t[-1] if t[-1] > 0 else 1.0
    guess = {"power": (max(first, 1.0), 0.1), "sls": (max(first, 1.0), max(last, 1e-3), 0.2 * span),
             "maxwell2": (max(last, 1e-3), max(first - last, 1.0) / 2, 0.05 * span, max(first - last, 1.0) / 2, span),
             "elastic": (max(np.mean(modulus), 1.0),)}[model]
    tt = _positive_times(t) if model == "power" else t
    params, fitted, r2 = _fit_time_model(tt, modulus, lambda s, v: relaxation_modulus(s, model, v),
                                         RELAXATION_PARAMETERS[model], guess)
    return params, modulus, fitted, r2


def fit_creep(t: np.ndarray, indentation: np.ndarray, load: float, geometry_model: str, geometry: dict,
              nu: float = 0.5, model: str = "sls") -> tuple[tuple[float, ...], np.ndarray, np.ndarray, float]:
    """Creep at a constant force F₀: J(t) = C·δ(t)ⁿ/F₀, a creep model fitted; (parameters, J(t), fitted, R²)."""
    constant, exponent = indenter(geometry_model, geometry, nu)
    t = np.asarray(t, dtype=float) - t[0]
    compliance = constant * np.clip(np.asarray(indentation, dtype=float), 0, None) ** exponent / load
    first, last = max(float(np.mean(compliance[:3])), 1e-12), max(float(np.mean(compliance[-3:])), 1e-12)
    span = t[-1] if t[-1] > 0 else 1.0
    guess = {"power": (first, 0.1), "sls": (1.0 / first, 1.0 / max(last - first, first * 0.1), 0.2 * span),
             "burgers": (1.0 / first, span / max(last - first, first * 0.1) * 4, 1.0 / max(last - first, 0.1 * first),
                         0.2 * span)}[model]
    tt = _positive_times(t) if model == "power" else t
    params, fitted, r2 = _fit_time_model(tt, compliance, lambda s, v: creep_compliance(s, model, v),
                                         CREEP_PARAMETERS[model], guess)
    return params, compliance, fitted, r2


# ---------------------------------------------------------------------------------------- oscillations
def oscillation_ratio(t: np.ndarray, force: np.ndarray, displacement: np.ndarray,
                      frequency: float | None = None) -> tuple[float, complex, float, float]:
    """(frequency, F̃/δ̃, |F̃|, |δ̃|): the complex amplitudes of the force and of the displacement at the drive frequency
    (the strongest of the displacement's spectrum, or ``frequency``), each projected on e^(−iωt) over a whole number
    of periods after its mean and linear drift are removed."""
    t = np.asarray(t, dtype=float)
    f = np.asarray(force, dtype=float)
    d = np.asarray(displacement, dtype=float)
    ok = np.isfinite(t) & np.isfinite(f) & np.isfinite(d)
    t, f, d = t[ok], f[ok], d[ok]
    if len(t) < 16:
        raise ValueError("Too few points for an oscillation")
    t = t - t[0]

    def detrend(y):
        return y - np.polyval(np.polyfit(t, y, 1), t)

    f, d = detrend(f), detrend(d)
    if frequency is None:
        step = float(np.median(np.diff(t)))
        spectrum = np.abs(np.fft.rfft(d * np.hanning(len(d))))
        frequencies = np.fft.rfftfreq(len(d), step)
        k = int(np.argmax(spectrum[1:]) + 1)
        if 1 <= k < len(spectrum) - 1:  # (between the bins: parabola through the three around the peak)
            a, b, c = np.log(spectrum[k - 1:k + 2] + 1e-300)
            shift = 0.5 * (a - c) / (a - 2 * b + c) if (a - 2 * b + c) != 0 else 0.0
            frequency = float((k + shift) * (frequencies[1] - frequencies[0]))
        else:
            frequency = float(frequencies[k])
    periods = math.floor(t[-1] * frequency)
    if periods < 1:
        raise ValueError("Less than one period of the oscillation")
    use = t <= periods / frequency
    phase = np.exp(-2j * math.pi * frequency * t[use])
    weights = np.gradient(t[use])
    ft = np.sum(f[use] * phase * weights)
    dt = np.sum(d[use] * phase * weights)
    if abs(dt) == 0:
        raise ValueError("No oscillation of the displacement")
    duration = float(np.sum(weights))
    return frequency, ft / dt, 2 * abs(ft) / duration, 2 * abs(dt) / duration


def complex_modulus(ratio: complex, frequency: float, depth: float, geometry_model: str, geometry: dict,
                    nu: float = 0.5, drag: float = 0.0) -> complex:
    """E*(ω) = (1 − ν²)·(F̃/δ̃ − iω·b(0)) / g′(δ₀): the force-to-indentation ratio of a small oscillation about the
    indentation δ₀, the hydrodynamic drag b(0) (N·s/m) subtracted, divided by the slope of the contact model there."""
    slope_of = MODELS[geometry_model].slope
    if slope_of is None:
        raise ValueError("A paraboloid, a cone, a pyramid or a flat punch is needed")
    slope = slope_of(depth, {**geometry, "nu": nu})
    if not slope > 0:
        raise ValueError("The operating indentation must be positive")
    omega = 2.0 * math.pi * frequency
    return (1.0 - nu * nu) * (ratio - 1j * omega * drag) / slope


def damping_model(frequency: np.ndarray, e0: float, alpha: float, viscosity: float) -> np.ndarray:
    """The structural damping model of cells: E*(f) = E₀·(f/f₀)^α·(1 + i·tan(πα/2))·Γ(1 − α)·cos(πα/2) + i·2πf·μ
    (f₀ = 1 Hz; μ a Newtonian viscous term)."""
    f = np.asarray(frequency, dtype=float)
    factor = special.gamma(1.0 - alpha) * math.cos(math.pi * alpha / 2.0)
    return e0 * (f / 1.0) ** alpha * (1.0 + 1j * math.tan(math.pi * alpha / 2.0)) * factor + 1j * 2 * math.pi * f * viscosity


def fit_damping(frequency: np.ndarray, modulus: np.ndarray) -> tuple[float, float, float, np.ndarray]:
    """(E₀, α, μ, fitted E*) of the structural damping model fitted to the complex moduli at their frequencies."""
    f = np.asarray(frequency, dtype=float)
    e = np.asarray(modulus, dtype=complex)
    if len(f) < 2:
        raise ValueError("Moduli at two frequencies at least are needed")
    scale = float(np.max(np.abs(e))) or 1.0

    def residual(v):
        m = damping_model(f, math.exp(v[0]), v[1], math.exp(v[2]))
        r = (m - e) / scale
        return np.concatenate([r.real, r.imag])

    guess = [math.log(max(float(np.median(e.real)), 1e-6)), 0.2, math.log(max(scale / (2 * math.pi * f.max()) * 0.01, 1e-12))]
    fit = optimize.least_squares(residual, guess, bounds=([-np.inf, 0.0, -np.inf], [np.inf, 0.95, np.inf]))
    e0, alpha, mu = math.exp(fit.x[0]), float(fit.x[1]), math.exp(fit.x[2])
    return e0, alpha, mu, damping_model(f, e0, alpha, mu)


# ======================================================================================== calibration
def sensitivity_from_slope(segment_z: np.ndarray, volts: np.ndarray, low: float = 0.2, high: float = 0.8
                           ) -> tuple[float, float]:
    """(deflection sensitivity S in m/V, R²) from the contact part of an approach on a hard sample: the slope of the
    signal (V) against the base's travel between ``low`` and ``high`` of its rise, S = 1/slope."""
    z, v = np.asarray(segment_z, dtype=float), np.asarray(volts, dtype=float)
    ok = np.isfinite(z) & np.isfinite(v)
    z, v = z[ok], v[ok]
    sign = sample_side(z, v)
    p = sign * (z - (z.min() if sign > 0 else z.max()))
    coefficients, _noise = fit_baseline(p, v)
    rise = v - np.polyval(coefficients, p)
    top = float(np.max(rise))
    use = (rise >= low * top) & (rise <= high * top)
    if use.sum() < 3:
        raise ValueError("Too few points in contact")
    slope, intercept = np.polyfit(p[use], rise[use], 1)
    if slope <= 0:
        raise ValueError("The contact slope is not positive")
    r2, _ = _r2(rise[use], slope * p[use] + intercept)
    return 1.0 / slope, r2


THERMAL_FACTORS = {"lever": (0.817, "Optical lever, rectangular cantilever (0.817)"),
                   "lever_v": (0.764, "Optical lever, V-shaped cantilever (0.764)"),
                   "displacement": (0.971, "Displacement of the end (0.971)"),
                   "none": (1.0, "None: equipartition alone (1)")}


@dataclass
class ThermalFit:
    resonance: float
    quality: float
    amplitude: float       # m²/Hz: the SHO's value at zero frequency
    white: float           # m²/Hz: the white noise floor
    mean_square: float     # m²: the power of the resonance
    spring: float          # N/m
    frequency: np.ndarray
    psd: np.ndarray
    fitted: np.ndarray
    r2: float


def sho_psd(f: np.ndarray, amplitude: float, resonance: float, quality: float, white: float) -> np.ndarray:
    """The power spectral density of a damped harmonic oscillator driven by thermal noise, with a white floor:
    A·f₀⁴/((f₀² − f²)² + (f·f₀/Q)²) + white."""
    f = np.asarray(f, dtype=float)
    return amplitude * resonance ** 4 / ((resonance ** 2 - f * f) ** 2 + (f * resonance / quality) ** 2) + white


def fit_thermal(frequency: np.ndarray, psd: np.ndarray, temperature: float = ROOM_TEMPERATURE,
                factor: float = 0.817, band: tuple[float, float] | None = None) -> ThermalFit:
    """The thermal noise method: the resonance of the PSD (m²/Hz, one-sided) fitted by a damped harmonic oscillator
    with a white floor in ``band``; ⟨z²⟩ = (π/2)·A·f₀·Q, k = factor·k_B·T/⟨z²⟩."""
    f, s = np.asarray(frequency, dtype=float), np.asarray(psd, dtype=float)
    ok = np.isfinite(f) & np.isfinite(s) & (f > 0) & (s > 0)
    if band is not None:
        ok &= (f >= band[0]) & (f <= band[1])
    f, s = f[ok], s[ok]
    if len(f) < 8:
        raise ValueError("Too few points of the spectrum in the band")
    peak = int(np.argmax(s))
    f0 = float(f[peak])
    half = s[peak] / 2.0
    above = np.nonzero(s >= half)[0]
    width = max(float(f[above[-1]] - f[above[0]]), float(np.median(np.diff(f))))
    q0 = max(f0 / width, 0.5)
    white0 = float(np.percentile(s, 5))
    a0 = max((s[peak] - white0) / (q0 * q0), 1e-60)

    def residual(v):
        a, f0_, q, w = math.exp(v[0]), v[1], math.exp(v[2]), math.exp(v[3])
        return np.log(sho_psd(f, a, f0_, q, w)) - np.log(s)

    fit = optimize.least_squares(residual, [math.log(a0), f0, math.log(q0), math.log(max(white0, 1e-60))],
                                 x_scale=[1.0, max(width, 1e-9), 1.0, 1.0])
    a, f0, q, w = math.exp(fit.x[0]), float(fit.x[1]), math.exp(fit.x[2]), math.exp(fit.x[3])
    mean_square = 0.5 * math.pi * a * f0 * q
    fitted = sho_psd(f, a, f0, q, w)
    r2, _ = _r2(np.log(s), np.log(fitted))
    return ThermalFit(f0, q, a, w, mean_square, factor * KB * temperature / mean_square, f, s, fitted, r2)


def _gamma_circle(reynolds: float) -> complex:
    """The hydrodynamic function of a circular cylinder: 1 + 4i·K₁(−i√(iRe)) / (√(iRe)·K₀(−i√(iRe)))."""
    root = np.sqrt(1j * reynolds)
    argument = -1j * root
    return complex(1.0 + 4j * special.kv(1, argument) / (root * special.kv(0, argument)))


def _omega_rectangle(reynolds: float) -> complex:
    """The correction from a circular cylinder to a thin rectangular beam (Sader 1998), a rational function of
    τ = log₁₀ Re."""
    t = math.log10(reynolds)
    real = (0.91324 - 0.48274 * t + 0.46842 * t ** 2 - 0.12886 * t ** 3 + 0.044055 * t ** 4 - 0.0035117 * t ** 5
            + 0.00069085 * t ** 6) / (1 - 0.56964 * t + 0.48690 * t ** 2 - 0.13444 * t ** 3 + 0.045155 * t ** 4
                                      - 0.0035862 * t ** 5 + 0.00069085 * t ** 6)
    imag = (-0.024134 - 0.029256 * t + 0.016294 * t ** 2 - 0.00010961 * t ** 3 + 0.000064577 * t ** 4
            - 0.000044510 * t ** 5) / (1 - 0.59702 * t + 0.55182 * t ** 2 - 0.18357 * t ** 3 + 0.079156 * t ** 4
                                       - 0.014369 * t ** 5 + 0.0028361 * t ** 6)
    return complex(real, imag)


def sader_spring_constant(width: float, length: float, resonance: float, quality: float, density: float = 1.18,
                          viscosity: float = 1.86e-5) -> tuple[float, float, complex]:
    """Sader's method for a rectangular cantilever of plan width b and length L in a fluid (air at first):
    k = 0.1906·ρ·b²·L·Q·Γᵢ(Re)·ω₀², Re = ρω₀b²/(4η), Γ = Ω·Γ_circle; (k, Re, Γ)."""
    omega = 2.0 * math.pi * resonance
    reynolds = density * omega * width * width / (4.0 * viscosity)
    gamma = _omega_rectangle(reynolds) * _gamma_circle(reynolds)
    return 0.1906 * density * width * width * length * quality * gamma.imag * omega * omega, reynolds, gamma


# ======================================================================================== force maps
MAP_QUANTITIES = {"height": ("Contact height", "m"), "modulus": ("Young's modulus", "Pa"),
                  "adhesion": ("Adhesion", "N"), "deformation": ("Deformation", "m"),
                  "stiffness": ("Stiffness", "N/m"), "force": ("Largest force", "N"),
                  "dissipation": ("Dissipation", "J"), "r2": ("Fit R²", "")}


def analyse_curve(z: np.ndarray, approach: np.ndarray, retract: np.ndarray | None, unit: str, settings: dict,
                  z_retract: np.ndarray | None = None) -> dict[str, float]:
    """The quantities of a curve of a force map (:data:`MAP_QUANTITIES`): the contact point (force above the noise)
    and its height, the modulus of the contact model (linearised fit: Fⁿ⁻¹ against x, between the force fractions
    of ``settings``), the deformation and the largest force, the stiffness, the adhesion and the dissipation (with the
    retract)."""
    out = {key: math.nan for key in MAP_QUANTITIES}
    ok = np.isfinite(z) & np.isfinite(approach)
    if ok.sum() < 10:
        return out
    spring, sensitivity = settings.get("spring"), settings.get("sensitivity")
    seg = prepare(z[ok], approach[ok], unit, spring, sensitivity, fraction=settings.get("fraction", 0.3),
                  order=settings.get("order", 1))
    x, f = approach_order(seg)
    try:
        xc = contact_threshold(x, f, seg.noise, settings.get("factor", 5.0))
    except ValueError:
        return out
    model = settings.get("model", "paraboloid")
    geometry = {**settings.get("geometry", {}), "nu": settings.get("nu", 0.5)}
    nu = settings.get("nu", 0.5)
    low, high = settings.get("force_range", (0.05, 0.95))
    top = float(np.nanmax(f))
    out["force"] = top
    zc = seg.sign * xc + (np.nanmin(z[ok]) if seg.sign > 0 else np.nanmax(z[ok]))  # (x_c back to Z: d ≈ 0 there)
    out["height"] = float(zc)
    contact = x >= xc
    if contact.any():
        out["deformation"] = float(np.nanmax(x[contact]) - xc)
    use = contact & (f >= low * top) & (f <= high * top)
    if use.sum() >= 4 and top > 0:
        exponent = MODELS[model].exponent
        if model in ("paraboloid", "cone", "pyramid", "punch"):
            linear = f[use] ** (1.0 / exponent)  # F^(1/n) = (C·E)^(1/n)·(x − x_c): a line
            slope, intercept = np.polyfit(x[use], linear, 1)
            if slope > 0:
                xc_fit = -intercept / slope
                constant = MODELS[model].shape(np.array([1.0]), geometry)[0]  # g(1) = C (g = C·δⁿ)
                out["modulus"] = float(slope ** exponent / constant * (1.0 - nu * nu))
                r2, _ = _r2(linear, slope * x[use] + intercept)
                out["r2"] = r2
                out["deformation"] = float(np.nanmax(x[contact]) - xc_fit)
                zc = seg.sign * xc_fit + (np.nanmin(z[ok]) if seg.sign > 0 else np.nanmax(z[ok]))
                out["height"] = float(zc)
        else:
            try:
                fit = fit_modulus(seg, model, geometry, nu, contact=xc, fit_contact=False,
                                  force_range=(low, high))
                out["modulus"], out["r2"] = fit.modulus, fit.r2
            except ValueError:
                pass
        try:
            out["stiffness"] = contact_stiffness(seg, xc, 0.3, 0.9)[0]
        except ValueError:
            pass
    if retract is not None:
        zr = z if z_retract is None else z_retract
        okr = np.isfinite(zr) & np.isfinite(retract)
        if okr.sum() >= 10:
            back = prepare(zr[okr], retract[okr], unit, spring, sensitivity, sign=seg.sign,
                           fraction=settings.get("fraction", 0.3), order=settings.get("order", 1))
            out["adhesion"] = max(0.0, -float(np.nanmin(back.force)))
            try:
                out["dissipation"] = energies(seg, back).dissipated
            except ValueError:
                pass
    return out


def map_analysis(z: np.ndarray, approach: np.ndarray, retract: np.ndarray | None, unit: str, settings: dict,
                 progress: Callable[[int, int], bool] | None = None) -> dict[str, np.ndarray]:
    """:func:`analyse_curve` for every curve of a force map (``approach``, ``retract``: rows × columns × points on
    the heights ``z``); ``progress(done, total)`` returning False stops (the rest NaN)."""
    rows, cols = approach.shape[:2]
    maps = {key: np.full((rows, cols), np.nan) for key in MAP_QUANTITIES}
    total = rows * cols
    for index in range(total):
        r, c = divmod(index, cols)
        values = analyse_curve(z, approach[r, c], retract[r, c] if retract is not None else None, unit, settings)
        for key, value in values.items():
            maps[key][r, c] = value
        if progress is not None and index % max(1, cols) == 0 and progress(index, total) is False:
            break
    return maps


# ======================================================================================== the header
def header_value(info: dict, metadata: dict, words: tuple[str, ...], units: tuple[str, ...] = ()) -> float:
    """A value of the file's information or header whose name has all ``words`` (e.g. spring + constant), in SI —
    a quantity (value, unit), a number, or text with a unit ("27.13 N/m")."""
    from ..core.units import parse_unit

    def entries(values: dict, prefix: str = ""):
        for key, value in (values or {}).items():
            if isinstance(value, dict):
                yield from entries(value, f"{prefix}{key}>")
            else:
                yield f"{prefix}{key}", value

    for key, value in list(entries(info)) + list(entries(metadata)):
        name = key.lower().replace("_", " ")
        if not all(word in name for word in words):
            continue
        if isinstance(value, tuple) and len(value) == 2 and isinstance(value[1], str):
            factor, si = parse_unit(value[1])
            if not units or si in units:
                return float(value[0]) * factor
            continue
        text = str(value).strip().split()
        try:
            number = float(text[0].replace(",", "."))
        except (ValueError, IndexError):
            continue
        unit = text[1] if len(text) > 1 else ""
        factor, si = parse_unit(unit) if unit else (1.0, "")
        if not units or si in units or not unit:
            return number * factor
    return math.nan
