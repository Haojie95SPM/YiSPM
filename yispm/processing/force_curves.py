# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Models of force–distance curves (Advanced process ▸ Fitting ▸ Force-distance curve fitting), no GUI code.

The models are :class:`.nonlinear.FitFunction` s — fitted by the nonlinear fit (Levenberg–Marquardt, parameters fixed or
bounded, errors) — of two groups, x the distance (the tip–sample separation, or the Z position) and y the force:

* **Non-contact** — the attraction of a tip of a given shape to a flat sample across a gap D = x − x0 (x0: where the
  surfaces would touch; points with D ≤ 0 have no value), plus a baseline y0: van der Waals (Hamaker constant H) for a
  sphere (near, and at any distance), a cone, a four-sided pyramid and a flat-ended cylinder, and the electrostatic
  attraction of a sphere at a voltage V.
* **Contact** — the repulsion of an indentation δ = x0 − x (x0: the contact point; contact towards smaller x, δ > 0;
  before contact y = y0): Hertz (sphere), Sneddon (cone), a four-sided pyramid, a flat punch, DMT (Hertz less a
  constant adhesion), and Hertz / Sneddon on a thin film of thickness h bonded to (or lying free on) a hard substrate.
  E is the sample's Young's modulus and ν its Poisson ratio (E* = E/(1 − ν²)); the tip is taken as rigid.

A curve recorded with the contact towards larger x is first mirrored (Curve tool bar ▸ Invert the curve (X-axis)).
Parameters that only appear as a product (H and R; V² and R; E and √R...) cannot all be fitted: R is fixed at first.
The starting values: x0 from a search (on a grid of contact points or of gaps below the data), the amplitude (H, V²,
E, F_ad) and the baseline solved by linear least squares for each candidate x0, the best kept.
"""

from __future__ import annotations

import math

import numpy as np

from .nonlinear import FitFunction, Parameter

EPSILON_0 = 8.8541878128e-12  # F/m
FD_CATEGORIES = ("Non-contact", "Contact")


def _tan(degrees) -> float:
    return math.tan(math.radians(float(degrees)))


def _gap(x: np.ndarray, x0: float) -> np.ndarray:
    """D = x − x0, NaN where the surfaces would overlap (D ≤ 0)."""
    gap = x - x0
    return np.where(gap > 0, gap, np.nan)


def _indentation(x: np.ndarray, x0: float) -> np.ndarray:
    """δ = x0 − x in contact, 0 before."""
    return np.maximum(x0 - x, 0.0)


def _reduced(e: float, nu: float) -> float:
    return e / (1.0 - nu * nu)


def _film_series(chi: np.ndarray, nu: float, bonded: bool) -> np.ndarray:
    """The thin-film correction of a spherical indentation, a series in χ = √(Rδ)/h (Dimitriadis et al., 2002):
    1 + c₁χ + c₂χ² + c₃χ³ + c₄χ⁴ with c₁ = −2α/π, c₂ = 4α²/π², c₃ = −8(α³ + 4π²β/15)/π³, c₄ = −16α(α³ + 3π²β/5)/π⁴,
    α and β depending on ν and on whether the film is bonded to the substrate."""
    if bonded:
        alpha = -(1.2876 - 1.4678 * nu + 1.3442 * nu * nu) / (1.0 - nu)
        beta = (0.6387 - 1.0277 * nu + 1.5164 * nu * nu) / (1.0 - nu)
    else:
        alpha = -0.347 * (3.0 - 2.0 * nu) / (1.0 - nu)
        beta = 0.056 * (5.0 - 2.0 * nu) / (1.0 - nu)
    pi = math.pi
    c1 = -2.0 * alpha / pi
    c2 = 4.0 * alpha * alpha / pi ** 2
    c3 = -8.0 * (alpha ** 3 + 4.0 * pi * pi * beta / 15.0) / pi ** 3
    c4 = -16.0 * alpha * (alpha ** 3 + 3.0 * pi * pi * beta / 5.0) / pi ** 4
    return 1.0 + chi * (c1 + chi * (c2 + chi * (c3 + chi * c4)))


def _cone_film(delta: np.ndarray, angle: float, h: float, bonded: bool) -> np.ndarray:
    """The thin-film correction of a conical indentation (Gavara and Chadwick, 2012): 1 + ζ·2tanα/π²·δ/h +
    16ζ²tan²α·(δ/h)², ζ = 1.7795 (bonded film) or 0.388 (free film)."""
    zeta = 1.7795 if bonded else 0.388
    t = _tan(angle)
    ratio = delta / h
    return 1.0 + zeta * 2.0 * t / math.pi ** 2 * ratio + 16.0 * zeta * zeta * t * t * ratio * ratio


# --------------------------------------------------------------------- the models
# Non-contact: v = (x0, y0, H or V, shape parameters...)
def _vdw_sphere(x, v):
    return v[1] - v[2] * v[3] / (6.0 * _gap(x, v[0]) ** 2)


def _vdw_sphere_any(x, v):
    d = _gap(x, v[0])
    return v[1] - 2.0 * v[2] * v[3] ** 3 / (3.0 * d * d * (d + 2.0 * v[3]) ** 2)


def _vdw_cone(x, v):
    return v[1] - v[2] * _tan(v[3]) ** 2 / (6.0 * _gap(x, v[0]))


def _vdw_pyramid(x, v):
    return v[1] - 2.0 * v[2] * _tan(v[3]) ** 2 / (3.0 * math.pi * _gap(x, v[0]))


def _vdw_flat(x, v):
    return v[1] - v[2] * v[3] ** 2 / (6.0 * _gap(x, v[0]) ** 3)


def _electrostatic_sphere(x, v):
    return v[1] - math.pi * EPSILON_0 * v[3] * v[2] ** 2 / _gap(x, v[0])


# Contact: v = (x0, y0 or F_ad, E, ν, shape parameters...)
def _hertz(x, v):
    d = _indentation(x, v[0])
    return v[1] + 4.0 / 3.0 * _reduced(v[2], v[3]) * math.sqrt(max(v[4], 0.0)) * d ** 1.5


def _hertz_film(bonded: bool):
    def model(x, v):
        d = _indentation(x, v[0])
        chi = np.sqrt(max(v[4], 0.0) * d) / v[5]
        return v[1] + 4.0 / 3.0 * _reduced(v[2], v[3]) * math.sqrt(max(v[4], 0.0)) * d ** 1.5 * _film_series(
            chi, v[3], bonded)
    return model


def _dmt(x, v):
    d = _indentation(x, v[0])
    return -v[1] + 4.0 / 3.0 * _reduced(v[2], v[3]) * math.sqrt(max(v[4], 0.0)) * d ** 1.5


def _sneddon(x, v):
    d = _indentation(x, v[0])
    return v[1] + 2.0 / math.pi * _reduced(v[2], v[3]) * _tan(v[4]) * d * d


def _sneddon_film(bonded: bool):
    def model(x, v):
        d = _indentation(x, v[0])
        return v[1] + 2.0 / math.pi * _reduced(v[2], v[3]) * _tan(v[4]) * d * d * _cone_film(d, v[4], v[5], bonded)
    return model


def _pyramid(x, v):
    d = _indentation(x, v[0])
    return v[1] + 0.7453 * _reduced(v[2], v[3]) * _tan(v[4]) * d * d


def _punch(x, v):
    return v[1] + 2.0 * _reduced(v[2], v[3]) * v[4] * _indentation(x, v[0])


# --------------------------------------------------------------- starting values
def _linear_pair(basis: np.ndarray, y: np.ndarray) -> tuple[float, float, float]:
    """(offset, amplitude, sum of squares) of y ≈ offset + amplitude·basis (points where basis is finite)."""
    ok = np.isfinite(basis)
    if ok.sum() < 3:
        return math.nan, math.nan, math.inf
    scale = float(np.max(np.abs(basis[ok]))) or 1.0  # (a basis of 1e-16 next to the column of ones: not dropped)
    design = np.column_stack([np.ones(int(ok.sum())), basis[ok] / scale])
    solution, *_rest = np.linalg.lstsq(design, y[ok], rcond=None)
    residual = y[ok] - design @ solution
    return float(solution[0]), float(solution[1]) / scale, float(residual @ residual)


def _gap_guess(shape, amplitude_of=lambda a: a):
    """Non-contact starting values: for gaps x0 = x_min − s·span (s on a log grid), y0 and the amplitude solved by
    linear least squares on basis = shape(D, v) (the force for amplitude 1); the best fit kept."""
    def guess(x, y, fixed):
        span = float(x[-1] - x[0]) or 1.0
        v = [math.nan] * 4
        for k, value in fixed.items():
            v[k] = value
        candidates = [fixed[0]] if 0 in fixed else [x[0] - s * span for s in np.logspace(-3, 0.3, 48)]
        best = None
        for x0 in candidates:
            d = x - x0
            if np.any(d <= 0):
                continue
            offset, amplitude, cost = _linear_pair(shape(d, v), y)
            if best is None or cost < best[0]:
                best = (cost, x0, offset, amplitude)
        if best is None:
            return v
        _cost, x0, offset, amplitude = best
        return [x0, fixed.get(1, offset), fixed.get(2, amplitude_of(amplitude)), v[3]]
    return guess


def _contact_guess(shape, count: int, baseline_sign: float = 1.0):
    """Contact starting values: for contact points x0 on a grid over the data, the baseline and the modulus solved by
    linear least squares on basis = shape(δ, v) (the force for E = 1, the other parameters at their values); the best
    kept.  ``baseline_sign`` −1: the second parameter is an adhesion force (y = −F_ad + …)."""
    def guess(x, y, fixed):
        v = [math.nan] * count
        for k, value in fixed.items():
            v[k] = value
        candidates = [fixed[0]] if 0 in fixed else list(np.linspace(x[0], x[-1], 60)[1:-1])
        best = None
        for x0 in candidates:
            delta = np.maximum(x0 - x, 0.0)
            if (delta > 0).sum() < 3:
                continue
            basis = shape(delta, v)
            offset, amplitude, cost = _linear_pair(basis, y)
            if amplitude > 0 and (best is None or cost < best[0]):
                best = (cost, x0, offset, amplitude)
        if best is None:
            return v
        _cost, x0, offset, amplitude = best
        values = list(v)
        values[0], values[1], values[2] = x0, fixed.get(1, baseline_sign * offset), fixed.get(2, amplitude)
        return values
    return guess


def _r(v, default=20e-9):
    return v[4] if len(v) > 4 and math.isfinite(v[4]) else default


def _nu(v, default=0.3):
    return v[3] if math.isfinite(v[3]) else default


# ------------------------------------------------------------------ the functions
X0_GAP = Parameter("x0", "Where the surfaces would touch (the gap is x − x0)", "x")
X0_CONTACT = Parameter("x0", "The contact point (the indentation is x0 − x)", "x")
Y0 = Parameter("y0", "The baseline force (far from the sample / before contact)", "y")
HAMAKER = Parameter("H", "Hamaker constant", "xy", 0.0, None)
E = Parameter("E", "Young's modulus of the sample", "y/x2", 0.0, None)
NU = Parameter("ν", "Poisson ratio of the sample", "", -1.0, 0.5, strict=False, fixed=True)


def _radius(meaning: str = "Radius of the tip") -> Parameter:
    return Parameter("R", meaning, "x", 0.0, None, fixed=True)


def _angle(meaning: str) -> Parameter:
    return Parameter("α", meaning, "deg", 0.0, 90.0, fixed=True)


FILM = Parameter("h", "Thickness of the film", "x", 0.0, None, fixed=True)
NM, NN = 1e-9, 1e-9
_SAMPLE_GAP = (0.5 * NM, 10 * NM)
_SAMPLE_CONTACT = (-20 * NM, 5 * NM)

_FD_FUNCTIONS = (
    FitFunction("vdW: sphere", "Non-contact", "van der Waals attraction of a sphere of radius R at a gap D ≪ R from a flat "
                "sample (Hamaker constant H); H and R appear as their product H·R",
                "y = y0 − H·R / (6·D²),  D = x − x0", (X0_GAP, Y0, HAMAKER, _radius()), _vdw_sphere,
                _gap_guess(lambda d, v: -(v[3] if math.isfinite(v[3]) else 10 * NM) / (6.0 * d * d)),
                (*_SAMPLE_GAP, (0.0, 0.0, 1e-19, 10 * NM)),
                derived=(("H·R", "", lambda v: v[2] * v[3]),)),
    FitFunction("vdW: sphere, any distance", "Non-contact", "van der Waals attraction of a whole sphere of radius R at "
                "any gap D from a flat sample — the exact sum of the pair attractions; the same as vdW: sphere for D ≪ R",
                "y = y0 − 2·H·R³ / (3·D²·(D + 2R)²),  D = x − x0", (X0_GAP, Y0, HAMAKER, _radius()), _vdw_sphere_any,
                _gap_guess(lambda d, v: -2.0 * (v[3] if math.isfinite(v[3]) else 10 * NM) ** 3
                           / (3.0 * d * d * (d + 2.0 * (v[3] if math.isfinite(v[3]) else 10 * NM)) ** 2)),
                (*_SAMPLE_GAP, (0.0, 0.0, 1e-19, 10 * NM))),
    FitFunction("vdW: cone", "Non-contact", "van der Waals attraction of a sharp cone of half-angle α, its apex at a gap "
                "D from a flat sample", "y = y0 − H·tan²α / (6·D),  D = x − x0",
                (X0_GAP, Y0, HAMAKER, _angle("Half-angle of the cone (degrees)")), _vdw_cone,
                _gap_guess(lambda d, v: -_tan(v[3] if math.isfinite(v[3]) else 20.0) ** 2 / (6.0 * d)),
                (*_SAMPLE_GAP, (0.0, 0.0, 1e-19, 20.0))),
    FitFunction("vdW: pyramid", "Non-contact", "van der Waals attraction of a sharp four-sided pyramid of half-angle α, "
                "its apex at a gap D from a flat sample", "y = y0 − 2·H·tan²α / (3π·D),  D = x − x0",
                (X0_GAP, Y0, HAMAKER, _angle("Half-angle of the pyramid (degrees)")), _vdw_pyramid,
                _gap_guess(lambda d, v: -2.0 * _tan(v[3] if math.isfinite(v[3]) else 35.0) ** 2 / (3.0 * math.pi * d)),
                (*_SAMPLE_GAP, (0.0, 0.0, 1e-19, 35.0))),
    FitFunction("vdW: flat cylinder", "Non-contact", "van der Waals attraction of a flat-ended cylinder of radius R "
                "parallel to the sample at a gap D", "y = y0 − H·R² / (6·D³),  D = x − x0",
                (X0_GAP, Y0, HAMAKER, _radius("Radius of the flat end")), _vdw_flat,
                _gap_guess(lambda d, v: -(v[3] if math.isfinite(v[3]) else 10 * NM) ** 2 / (6.0 * d ** 3)),
                (*_SAMPLE_GAP, (0.0, 0.0, 1e-19, 10 * NM))),
    FitFunction("Electrostatic: sphere", "Non-contact", "electrostatic attraction of a conducting sphere of radius R "
                "at a voltage V (against the sample: the bias less the contact potential difference) at a gap D ≪ R",
                "y = y0 − π·ε0·R·V² / D,  D = x − x0",
                (X0_GAP, Y0, Parameter("V", "Voltage between tip and sample (less the contact potential)", "V"),
                 _radius()), _electrostatic_sphere,
                _gap_guess(lambda d, v: -math.pi * EPSILON_0 * (v[3] if math.isfinite(v[3]) else 10 * NM) / d,
                           amplitude_of=lambda a: math.sqrt(a) if a > 0 else math.nan),
                (*_SAMPLE_GAP, (0.0, 0.0, 1.0, 10 * NM))),
    FitFunction("Hertz: sphere", "Contact", "elastic indentation δ of a flat sample by a rigid sphere of radius R "
                "(Hertz; small indentations, δ ≪ R); E and √R appear as their product",
                "y = y0 + 4/3·E/(1 − ν²)·√R·δ^(3/2),  δ = x0 − x (> 0)", (X0_CONTACT, Y0, E, NU, _radius()), _hertz,
                _contact_guess(lambda d, v: 4.0 / 3.0 / (1 - _nu(v) ** 2) * math.sqrt(_r(v)) * d ** 1.5, 5),
                (*_SAMPLE_CONTACT, (0.0, 0.0, 1e9, 0.3, 20 * NM)),
                derived=(("E/(1 − ν²)", "y/x2", lambda v: v[2] / (1 - v[3] * v[3])),)),
    FitFunction("Hertz: sphere, bonded film", "Contact", "Hertz indentation of a film of thickness h bonded to a hard "
                "substrate: the force grows as the substrate is felt (thin-film series in χ = √(Rδ)/h)",
                "y = y0 + 4/3·E/(1 − ν²)·√R·δ^(3/2)·f(χ),  χ = √(Rδ)/h", (X0_CONTACT, Y0, E, NU, _radius(), FILM),
                _hertz_film(True),
                _contact_guess(lambda d, v: 4.0 / 3.0 / (1 - _nu(v) ** 2) * math.sqrt(_r(v)) * d ** 1.5 * _film_series(
                    np.sqrt(_r(v) * d) / (v[5] if math.isfinite(v[5]) else 100 * NM), _nu(v), True), 6),
                (*_SAMPLE_CONTACT, (0.0, 0.0, 1e6, 0.5, 20 * NM, 100 * NM)),
                derived=(("E/(1 − ν²)", "y/x2", lambda v: v[2] / (1 - v[3] * v[3])),)),
    FitFunction("Hertz: sphere, free film", "Contact", "Hertz indentation of a film of thickness h lying free (not "
                "bonded) on a hard substrate (thin-film series in χ = √(Rδ)/h)",
                "y = y0 + 4/3·E/(1 − ν²)·√R·δ^(3/2)·f(χ),  χ = √(Rδ)/h", (X0_CONTACT, Y0, E, NU, _radius(), FILM),
                _hertz_film(False),
                _contact_guess(lambda d, v: 4.0 / 3.0 / (1 - _nu(v) ** 2) * math.sqrt(_r(v)) * d ** 1.5 * _film_series(
                    np.sqrt(_r(v) * d) / (v[5] if math.isfinite(v[5]) else 100 * NM), _nu(v), False), 6),
                (*_SAMPLE_CONTACT, (0.0, 0.0, 1e6, 0.5, 20 * NM, 100 * NM)),
                derived=(("E/(1 − ν²)", "y/x2", lambda v: v[2] / (1 - v[3] * v[3])),)),
    FitFunction("DMT: sphere", "Contact", "Hertz indentation by a sphere with a constant adhesion F_ad (DMT; stiff "
                "contacts, small adhesion) — the curve's baseline far from the sample taken as 0",
                "y = −F_ad + 4/3·E/(1 − ν²)·√R·δ^(3/2),  δ = x0 − x (> 0)",
                (X0_CONTACT, Parameter("F_ad", "Adhesion force (the pull at contact)", "y"), E, NU, _radius()), _dmt,
                _contact_guess(lambda d, v: 4.0 / 3.0 / (1 - _nu(v) ** 2) * math.sqrt(_r(v)) * d ** 1.5, 5, -1.0),
                (*_SAMPLE_CONTACT, (0.0, 1 * NN, 1e9, 0.3, 20 * NM)),
                derived=(("Work of adhesion F_ad/(2πR)", "y/x", lambda v: v[1] / (2 * math.pi * v[4])),)),
    FitFunction("Sneddon: cone", "Contact", "elastic indentation by a rigid cone of half-angle α (Sneddon)",
                "y = y0 + 2/π·E/(1 − ν²)·tanα·δ²,  δ = x0 − x (> 0)",
                (X0_CONTACT, Y0, E, NU, _angle("Half-angle of the cone (degrees)")), _sneddon,
                _contact_guess(lambda d, v: 2.0 / math.pi / (1 - _nu(v) ** 2) * _tan(
                    v[4] if math.isfinite(v[4]) else 20.0) * d * d, 5),
                (*_SAMPLE_CONTACT, (0.0, 0.0, 1e9, 0.3, 20.0)),
                derived=(("E/(1 − ν²)", "y/x2", lambda v: v[2] / (1 - v[3] * v[3])),)),
    FitFunction("Sneddon: cone, bonded film", "Contact", "conical indentation of a film of thickness h bonded to a hard "
                "substrate (thin-film correction in δ/h)",
                "y = y0 + 2/π·E/(1 − ν²)·tanα·δ²·(1 + ζ·2tanα/π²·δ/h + 16ζ²tan²α·δ²/h²),  ζ = 1.7795",
                (X0_CONTACT, Y0, E, NU, _angle("Half-angle of the cone (degrees)"), FILM), _sneddon_film(True),
                _contact_guess(lambda d, v: 2.0 / math.pi / (1 - _nu(v) ** 2) * _tan(
                    v[4] if math.isfinite(v[4]) else 20.0) * d * d * _cone_film(
                    d, v[4] if math.isfinite(v[4]) else 20.0, v[5] if math.isfinite(v[5]) else 100 * NM, True), 6),
                (*_SAMPLE_CONTACT, (0.0, 0.0, 1e6, 0.5, 20.0, 100 * NM))),
    FitFunction("Sneddon: cone, free film", "Contact", "conical indentation of a film of thickness h lying free on a "
                "hard substrate (thin-film correction in δ/h)",
                "y = y0 + 2/π·E/(1 − ν²)·tanα·δ²·(1 + ζ·2tanα/π²·δ/h + 16ζ²tan²α·δ²/h²),  ζ = 0.388",
                (X0_CONTACT, Y0, E, NU, _angle("Half-angle of the cone (degrees)"), FILM), _sneddon_film(False),
                _contact_guess(lambda d, v: 2.0 / math.pi / (1 - _nu(v) ** 2) * _tan(
                    v[4] if math.isfinite(v[4]) else 20.0) * d * d * _cone_film(
                    d, v[4] if math.isfinite(v[4]) else 20.0, v[5] if math.isfinite(v[5]) else 100 * NM, False), 6),
                (*_SAMPLE_CONTACT, (0.0, 0.0, 1e6, 0.5, 20.0, 100 * NM))),
    FitFunction("Pyramid: four-sided", "Contact", "elastic indentation by a rigid four-sided pyramid of half-angle α "
                "(face to axis)", "y = y0 + 0.7453·E/(1 − ν²)·tanα·δ²,  δ = x0 − x (> 0)",
                (X0_CONTACT, Y0, E, NU, _angle("Half-angle of the pyramid (degrees)")), _pyramid,
                _contact_guess(lambda d, v: 0.7453 / (1 - _nu(v) ** 2) * _tan(
                    v[4] if math.isfinite(v[4]) else 35.0) * d * d, 5),
                (*_SAMPLE_CONTACT, (0.0, 0.0, 1e9, 0.3, 35.0))),
    FitFunction("Flat punch", "Contact", "elastic indentation by a rigid flat-ended cylinder of radius a: the force "
                "grows linearly with δ (the stiffness 2E*a)", "y = y0 + 2·E/(1 − ν²)·a·δ,  δ = x0 − x (> 0)",
                (X0_CONTACT, Y0, E, NU, Parameter("a", "Radius of the punch", "x", 0.0, None, fixed=True)), _punch,
                _contact_guess(lambda d, v: 2.0 / (1 - _nu(v) ** 2) * (v[4] if math.isfinite(v[4]) else 20 * NM) * d,
                               5),
                (*_SAMPLE_CONTACT, (0.0, 0.0, 1e9, 0.3, 20 * NM)),
                derived=(("Contact stiffness 2E*a", "y/x", lambda v: 2 * v[2] / (1 - v[3] * v[3]) * v[4]),)),
)

FD_FUNCTIONS: dict[str, FitFunction] = {f.name: f for f in _FD_FUNCTIONS}
DEFAULT_FD_FUNCTION = "Hertz: sphere"
