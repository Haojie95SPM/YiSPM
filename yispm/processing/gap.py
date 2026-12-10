# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Superconducting gap fits of tunneling spectra (Advanced process ▸ Superconducting gap fit), no GUI code.

The measured conductance is modelled as

    G(V) = B(V) · [N_eff ⊗ thermal ⊗ lock-in](V − V0)

* N_eff = (1 − p)·N + p: the density of states N of a model of :data:`GAP_MODELS` — BCS, Dynes, a Gaussian
  distribution of gaps, anisotropic and nodal gaps on a cylindrical Fermi surface (anisotropic s-wave, d-wave, d + s,
  d + is), p-wave on a spherical one (polar: a line node, axial: point nodes), two and three gaps, the McMillan
  two-band model (interband scattering, proximity), pair breaking (Abrikosov–Gor'kov) and the Maki model (pair
  breaking, Zeeman splitting, spin-orbit scattering) —, normalised to 1 far from the gap, with an optional ungapped
  fraction p (a normal channel in parallel);
* thermal: −∂f/∂E = 1/(4kT·cosh²(E/2kT)) of a normal tip; with a superconducting tip (SIS) the current
  I(V) = ∫ N_t(E − eV)·N(E)·[f(E − eV) − f(E)] dE is computed and differentiated instead;
* lock-in: a sinusoidal modulation of peak amplitude a (= √2·V_rms) gives the true dI/dV convolved with the
  semicircle (2/πa²)·√(a² − V²) (first harmonic);
* B(V): the background (normal-state conductance): none (normalised data), a constant, linear, quadratic or cubic
  polynomial, a smoothing spline through the points outside the gap, or another curve (e.g. measured above Tc), times
  a factor;
* V0: a bias offset.

The densities of states are averaged over the cells of the energy grid exactly wherever an antiderivative is known
(BCS, Dynes and their averages over the Fermi surface or over a distribution of gaps: Re[√(z − Δ)·√(z + Δ)],
z = E + iΓ), so the BCS singularities are integrated correctly whatever the step; the others (Maki, McMillan) are
evaluated at the cells' centres with a broadening of at least half a step.  The grid step is fixed for a curve (half
its point spacing), so the numerical derivatives of the fit are smooth.  The parts of the model that do not depend on
the background and the bias offset are kept from one evaluation to the next (the derivatives with respect to those
parameters cost nothing).

:func:`gap_function` makes a :class:`.nonlinear.FitFunction` of a :class:`GapSetup` (the parameters with their units
and bounds, starting values from the coherence peaks, derived parameters), fitted by :func:`.nonlinear.nonlinear_fit`;
:func:`best_fit` searches the fitted range, the starting values and the background for the best goodness of fit;
:func:`fit_spectra` fits every spectrum of a line or gate map; :func:`fit_curves` fits several curves by the same
sequence (the :class:`GapRecipe` of a fit window: Advanced process ▸ Superconducting gap ▸ Multiple curve fit).
"""

from __future__ import annotations

import dataclasses
import math
from typing import Callable, ClassVar

import numpy as np

from .nonlinear import Bound, FitFunction, NonlinearFit, Parameter, nonlinear_fit

K_B = 8.617333262e-5          # Boltzmann constant, eV/K
THERMAL_FWHM = 3.5255         # FWHM of −∂f/∂E, in kT
CELLS = 2_000_000             # at most this many complex values at once (memory)
BACKGROUNDS = {"none": "None (data already normalised)", "constant": "Constant", "linear": "Linear",
               "quadratic": "Quadratic", "cubic": "Cubic", "spline": "Spline through the points outside the gap",
               "curve": "Another curve (normal state)"}
POLYNOMIALS = {"constant": 0, "linear": 1, "quadratic": 2, "cubic": 3}
TIPS = {"normal": "Normal metal (NIS)", "superconducting": "Superconducting (SIS)"}


# ------------------------------------------------------------------ densities of states
def _primitive(edges: np.ndarray, gaps: np.ndarray, gamma: float) -> np.ndarray:
    """Re[√(z − Δ)·√(z + Δ)], z = E + iΓ: an antiderivative of the Dynes density of states Re[z/√(z² − Δ²)] (BCS for
    Γ = 0), continuous along the real energy axis.

    In real numbers (no complex arrays; the large arrays reused in place — the fits evaluate it hundreds of times):
    for Γ ≥ 0 the product is the square root of w = (z − Δ)(z + Δ) lying in the upper half-plane, whose real part has
    the sign of E; with a = Re w = (E − Δ)(E + Δ) − Γ² and t = √((|w| + |a|)/2), Re = sign(E)·t where a ≥ 0, else
    |Im w|/(2t)·sign(E) = E·Γ/t (no cancellation either way)."""
    below = edges - gaps
    above = edges + gaps
    a = below * above
    g2 = gamma * gamma
    if g2:
        a -= g2
    np.multiply(below, below, out=below)
    np.multiply(above, above, out=above)
    if g2:
        below += g2
        above += g2
    np.multiply(below, above, out=below)
    t = np.sqrt(below, out=below)          # |w| = |z − Δ|·|z + Δ|
    t += np.abs(a, out=above)
    t *= 0.5
    np.sqrt(t, out=t)
    out = np.copysign(t, edges, out=above)  # a ≥ 0: sign(E)·t
    if gamma > 0:
        np.divide(np.broadcast_to(edges * gamma, out.shape), t, out=out, where=a < 0)
    else:
        out[a < 0] = 0.0                     # (inside the BCS gap: Re = 0)
    return out


def cell_dos(E: np.ndarray, h: float, gaps, gamma: float = 0.0, weights=None) -> np.ndarray:
    """The Dynes density of states averaged over the cells [E − h/2, E + h/2] and over the gaps ``gaps`` (weighted:
    a distribution of gaps, e.g. over the Fermi surface).  Exact: the singularities of BCS (Γ = 0) included."""
    E = np.asarray(E, dtype=float)
    gaps = np.abs(np.atleast_1d(np.asarray(gaps, dtype=float)))
    weights = np.full(gaps.size, 1.0) if weights is None else np.asarray(weights, dtype=float)
    keep = weights > 0
    gaps, weights = gaps[keep], weights[keep] / np.sum(weights[keep])
    edges = np.concatenate([E - h / 2, E[-1:] + h / 2])[:, None]
    total = np.zeros(E.size)
    chunk = max(1, CELLS // edges.size)
    for start in range(0, gaps.size, chunk):
        values = _primitive(edges, gaps[None, start:start + chunk], max(float(gamma), 0.0))
        total += (np.diff(values, axis=0) / h) @ weights[start:start + chunk]
    return total


def _s(u: np.ndarray) -> np.ndarray:
    """√(1 − u²) on the physical (retarded) sheet, for Im u > 0."""
    return -1j * np.sqrt(u - 1) * np.sqrt(u + 1)


def _coupled(E: np.ndarray, gamma: float, c: tuple, shift: tuple, g: tuple, k: tuple, start: tuple, scale: float
             ) -> tuple[np.ndarray, np.ndarray]:
    """(N1, N2) = Re[u_i/√(u_i² − 1)] of the solution of the coupled equations, for i, j = 1, 2 and z = E + iΓ,

        c_i·u_i − (z − shift_i) + g_i·u_i/√(1 − u_i²) + k_i·(u_i − u_j)/√(1 − u_j²) = 0

    (the Maki and McMillan models): found by Newton's method for every energy at once, far in the upper half-plane
    first (z = E + i·scale, where u ≈ z/start_i), then nearer the real axis step by step to E + iΓ, each root
    √(1 − u²) followed continuously along the way (its analytic continuation: the retarded solution)."""
    E = np.asarray(E, dtype=float)
    etas = np.geomspace(scale, max(gamma, 1e-9 * scale), 16)
    z = E + 1j * etas[0]
    u = [(z - shift[i]) / start[i] for i in range(2)]
    s = [_s(u[0]), _s(u[1])]

    def follow(value, previous):
        root = _s(value)
        return np.where(np.abs(root - previous) > np.abs(root + previous), -root, root)

    with np.errstate(all="ignore"):
        for eta in list(etas) + [etas[-1]] * 4:
            z = E + 1j * eta
            for _ in range(6):
                s = [follow(u[0], s[0]), follow(u[1], s[1])]
                cube = [s[0] ** 3, s[1] ** 3]  # (each used twice below: computed once)
                f = [c[i] * u[i] - (z - shift[i]) + g[i] * u[i] / s[i] + k[i] * (u[i] - u[1 - i]) / s[1 - i]
                     for i in range(2)]
                a = [[c[i] + g[i] / cube[i] + k[i] / s[1 - i] if j == i else
                      k[i] * (-1 / s[j] + (u[i] - u[j]) * u[j] / cube[j]) for j in range(2)] for i in range(2)]
                det = a[0][0] * a[1][1] - a[0][1] * a[1][0]
                d0 = (f[0] * a[1][1] - f[1] * a[0][1]) / det
                d1 = (a[0][0] * f[1] - a[1][0] * f[0]) / det
                size = np.maximum(np.abs(d0), np.abs(d1))
                damp = np.minimum(1.0, 0.5 * np.maximum(1.0, np.maximum(np.abs(u[0]), np.abs(u[1])))
                                  / np.where(size > 0, size, 1.0))
                u = [u[0] - damp * d0, u[1] - damp * d1]
        s = [follow(u[0], s[0]), follow(u[1], s[1])]
        n = [(u[i] / s[i]).imag for i in range(2)]
    return tuple(np.where(np.isfinite(values), values, 1.0) for values in n)


def maki_dos(E: np.ndarray, delta: float, zeta: float = 0.0, zeeman: float = 0.0, spin_orbit: float = 0.0,
             gamma: float = 0.0) -> np.ndarray:
    """The Maki density of states: pair breaking ζ (orbital depairing, magnetic impurities: the Abrikosov–Gor'kov
    model), Zeeman energy h = μB·B and spin-orbit scattering b, with u± from

        u± = (E ∓ h + iΓ)/Δ + ζ·u±/√(1 − u±²) + b·(u∓ − u±)/√(1 − u∓²),   N = ½ Σ± Re[u±/√(u±² − 1)]

    (see :func:`_coupled`)."""
    E = np.asarray(E, dtype=float)
    if not delta > 0:
        return np.ones(E.size)
    n_up, n_down = _coupled(E, gamma, (delta, delta), (zeeman, -zeeman), (-zeta * delta, -zeta * delta),
                            (spin_orbit * delta, spin_orbit * delta), (delta, delta),
                            delta * (1 + zeta + spin_orbit) + abs(zeeman))
    return 0.5 * (n_up + n_down)


def mcmillan_dos(E: np.ndarray, delta1: float, delta2: float, gamma12: float, gamma21: float, gamma: float = 0.0
                 ) -> tuple[np.ndarray, np.ndarray]:
    """The densities of states of the two bands of the McMillan model (interband scattering Γ12, Γ21 between bands
    of bare gaps Δ1, Δ2; Δ2 = 0: a gap induced in a normal metal by proximity), from the energy-dependent gaps

        Δ1(E) = [Δ1 + Γ12·Δ2(E)/√(Δ2(E)² − E²)] / [1 + Γ12/√(Δ2(E)² − E²)]   (and 1 ↔ 2),   N_i = Re[E/√(E² − Δi(E)²)]

    — with u_i = E/Δi(E): Δi·u_i − E + Γij·(u_i − u_j)/√(1 − u_j²) = 0 (see :func:`_coupled`)."""
    scale = max(abs(delta1), abs(delta2), gamma12, gamma21, 1e-300)
    return _coupled(np.asarray(E, dtype=float), gamma, (delta1, delta2), (0.0, 0.0), (0.0, 0.0), (gamma12, gamma21),
                    (max(abs(delta1), 0.05 * scale), max(abs(delta2), 0.05 * scale)), scale)


def _midpoints(count: int, end: float) -> np.ndarray:
    """``count`` points spread over (0, end) (midpoint rule)."""
    return (np.arange(count) + 0.5) * end / count


# ------------------------------------------------------------------------ the models
@dataclasses.dataclass(frozen=True)
class GapModelSpec:
    """A model of the density of states: its parameters, ``dos(E, h, p, n)`` (the density of states averaged over the
    cells of the grid E of step h; p: its parameters; n: the number of points of the averages over the Fermi surface
    or over a distribution), its starting values from an estimate of the gap (:func:`estimate_gap`) and its derived
    parameters (name, unit kind, of p)."""

    key: str
    name: str
    category: str
    description: str
    formula: str
    parameters: tuple[Parameter, ...]
    dos: Callable
    guess: Callable[[dict], list]
    derived: tuple = ()
    reference: str = ""
    broadening: str = "Γ"   # the parameter whose starting value is searched (Initialize)
    latex: str = ""         # the density of states as printed (LaTeX math; lines: "\n")


def _gap(name: str = "Δ", meaning: str = "superconducting gap", strict: bool = False) -> Parameter:
    return Parameter(name, meaning, "E", lower=0.0, strict=strict)


def _gamma(name: str = "Γ", meaning: str = "Dynes broadening (inverse quasiparticle lifetime)") -> Parameter:
    return Parameter(name, meaning, "E", lower=0.0, strict=False)


def _weight(name: str, meaning: str) -> Parameter:
    return Parameter(name, meaning, "", lower=0.0, upper=1.0, strict=False)


def _angular(gaps_of: Callable[[np.ndarray, np.ndarray], np.ndarray], end: float):
    """The density of states averaged over the Fermi surface: the gap ``gaps_of(p, angles)`` at ``n`` angles of
    (0, end) — an interval that the symmetry of the gap repeats."""
    def dos(E, h, p, n):
        return cell_dos(E, h, gaps_of(p, _midpoints(n, end)), p[-1])
    return dos


def _gaussian_dos(E, h, p, n):
    mean, sigma, gamma = p
    t = np.linspace(-4.0, 4.0, max(n, 3)) if sigma > 0 else np.zeros(1)
    gaps = mean + sigma * t
    weights = np.where(gaps >= 0, np.exp(-t * t / 2), 0.0)
    return cell_dos(E, h, gaps, gamma, weights) if weights.sum() > 0 else np.ones(np.size(E))


def _two_gap_dos(E, h, p, n):
    d1, g1, d2, g2, w = p
    return w * cell_dos(E, h, d1, g1) + (1 - w) * cell_dos(E, h, d2, g2)


def _three_gap_dos(E, h, p, n):
    d1, g1, d2, g2, d3, g3, r2, r3 = p
    total = cell_dos(E, h, d1, g1) + r2 * cell_dos(E, h, d2, g2) + r3 * cell_dos(E, h, d3, g3)
    return total / (1 + r2 + r3)


def _s_plus_d_dos(E, h, p, n):
    ds, gs, dd, gd, w = p
    nodal = cell_dos(E, h, dd * np.cos(2 * _midpoints(n, math.pi / 4)), gd)
    return w * cell_dos(E, h, ds, gs) + (1 - w) * nodal


def _mcmillan(E, h, p, n):
    d1, d2, g12, g21, gamma, w = p
    n1, n2 = mcmillan_dos(E, d1, d2, g12, g21, max(gamma, 0.5 * h))
    return w * n1 + (1 - w) * n2


def _ag(E, h, p, n):
    delta, zeta, gamma = p
    return maki_dos(E, delta, zeta, 0.0, 0.0, max(gamma, 0.5 * h))


def _maki(E, h, p, n):
    delta, zeta, zeeman, spin_orbit, gamma = p
    return maki_dos(E, delta, zeta, zeeman, spin_orbit, max(gamma, 0.5 * h))


def _ag_gap(delta: float, zeta: float) -> float:
    """The spectral gap of the Abrikosov–Gor'kov model, Δ·(1 − ζ^(2/3))^(3/2) (0: gapless, ζ ≥ 1)."""
    return delta * (1 - zeta ** (2 / 3)) ** 1.5 if 0 <= zeta < 1 else 0.0


def _mcmillan_gaps(p) -> tuple[float, float]:
    """The gaps at E = 0 of the two bands of the McMillan model."""
    d1, d2, g12, g21, _gamma, _w = p
    a, b = abs(d1), abs(d2)  # (at E = 0: √(Δ(0)² − E²) = Δ(0))
    for _ in range(400):
        a_new = (d1 + g12 * b / max(b, 1e-300)) / (1 + g12 / max(b, 1e-300))
        b_new = (d2 + g21 * a / max(a, 1e-300)) / (1 + g21 / max(a, 1e-300))
        if abs(a_new - a) + abs(b_new - b) < 1e-14 * max(abs(d1), abs(d2), 1e-300):
            break
        a, b = 0.5 * (a + a_new), 0.5 * (b + b_new)
    return float(abs(a)), float(abs(b))


_D, _G = "Δ", "Γ"
GAP_MODELS: dict[str, GapModelSpec] = {spec.key: spec for spec in (
    GapModelSpec("bcs", "BCS", "Isotropic s-wave",
                 "The original BCS density of states: an isotropic gap, no broadening (the temperature and the lock-in "
                 "broaden it)", "N(E) = Re[|E|/√(E² − Δ²)]",
                 (_gap(),), lambda E, h, p, n: cell_dos(E, h, p[0], 0.0), lambda e: [e["delta"]],
                 reference="Bardeen, Cooper & Schrieffer, Phys. Rev. 108, 1175 (1957)", broadening=""),
    GapModelSpec("dynes", "Dynes", "Isotropic s-wave",
                 "BCS with a finite quasiparticle lifetime: the energy E + iΓ (fills the gap, rounds the coherence "
                 "peaks)", "N(E) = Re[(E + iΓ)/√((E + iΓ)² − Δ²)]",
                 (_gap(), _gamma()), lambda E, h, p, n: cell_dos(E, h, p[0], p[1]),
                 lambda e: [e["delta"], e["gamma"]],
                 reference="Dynes, Narayanamurti & Garno, Phys. Rev. Lett. 41, 1509 (1978)"),
    GapModelSpec("gaussian", "Dynes, Gaussian distribution of gaps", "Isotropic s-wave",
                 "Dynes densities of states averaged over a Gaussian distribution of gaps (mean Δ, width σΔ): an "
                 "inhomogeneous or disordered superconductor, or a gap varying over the Fermi surface",
                 "N(E) = ∫ P(Δ') N_Dynes(E; Δ', Γ) dΔ',  P(Δ') ∝ exp(−(Δ' − Δ)²/2σΔ²)",
                 (_gap(), Parameter("σΔ", "width of the distribution of gaps", "E", lower=0.0, strict=False),
                  _gamma()),
                 _gaussian_dos, lambda e: [e["delta"], 0.1 * e["delta"], e["gamma"]], broadening="σΔ"),
    GapModelSpec("aniso4", "Anisotropic s-wave (fourfold)", "Anisotropic / nodal (2D)",
                 "A gap varying around a cylindrical Fermi surface with fourfold symmetry, nodeless for |a| < 1 (gap "
                 "between Δ0(1 − |a|) and Δ0(1 + |a|))", "Δ(θ) = Δ0·(1 + a·cos 4θ),  N = ⟨N_Dynes(E; Δ(θ), Γ)⟩θ",
                 (_gap("Δ0", "mean gap"), Parameter("a", "anisotropy", "", lower=-1.0, upper=1.0, strict=False),
                  _gamma()),
                 _angular(lambda p, t: p[0] * (1 + p[1] * np.cos(4 * t)), math.pi / 4),
                 lambda e: [e["delta"] / 1.2, 0.2, e["gamma"]],
                 (("Δmax", "E", lambda p: p[0] * (1 + abs(p[1]))),
                  ("Δmin", "E", lambda p: p[0] * max(1 - abs(p[1]), 0.0)))),
    GapModelSpec("aniso2", "Anisotropic s-wave (twofold)", "Anisotropic / nodal (2D)",
                 "A gap varying around a cylindrical Fermi surface with twofold symmetry (e.g. nematic), nodeless for "
                 "|a| < 1", "Δ(θ) = Δ0·(1 + a·cos 2θ),  N = ⟨N_Dynes(E; Δ(θ), Γ)⟩θ",
                 (_gap("Δ0", "mean gap"), Parameter("a", "anisotropy", "", lower=-1.0, upper=1.0, strict=False),
                  _gamma()),
                 _angular(lambda p, t: p[0] * (1 + p[1] * np.cos(2 * t)), math.pi / 2),
                 lambda e: [e["delta"] / 1.2, 0.2, e["gamma"]],
                 (("Δmax", "E", lambda p: p[0] * (1 + abs(p[1]))),
                  ("Δmin", "E", lambda p: p[0] * max(1 - abs(p[1]), 0.0)))),
    GapModelSpec("dwave", "d-wave (nodal)", "Anisotropic / nodal (2D)",
                 "dx²−y² gap on a cylindrical Fermi surface: four line nodes, a V-shaped gap (a nodal s-wave cos 4θ "
                 "gap gives the same density of states)", "Δ(θ) = Δ0·cos 2θ,  N = ⟨N_Dynes(E; Δ(θ), Γ)⟩θ",
                 (_gap("Δ0", "gap maximum"), _gamma()),
                 _angular(lambda p, t: p[0] * np.cos(2 * t), math.pi / 4), lambda e: [e["delta"], e["gamma"]],
                 reference="Won & Maki, Phys. Rev. B 49, 1397 (1994)"),
    GapModelSpec("d_plus_s", "d + s (mixed, real)", "Anisotropic / nodal (2D)",
                 "A d-wave gap with an s-wave part: the nodes move (|Δs| < |Δd|) or vanish (|Δs| > |Δd|), the "
                 "coherence peaks split", "Δ(θ) = Δd·cos 2θ + Δs,  N = ⟨N_Dynes(E; Δ(θ), Γ)⟩θ",
                 (_gap("Δd", "d-wave gap"), Parameter("Δs", "s-wave gap", "E"), _gamma()),
                 _angular(lambda p, t: p[0] * np.cos(2 * t) + p[1], math.pi / 2),
                 lambda e: [e["delta"], 0.1 * e["delta"], e["gamma"]],
                 (("Δmax", "E", lambda p: abs(p[0]) + abs(p[1])),
                  ("Δmin", "E", lambda p: max(abs(p[1]) - abs(p[0]), 0.0)))),
    GapModelSpec("d_plus_is", "d + is (chiral, nodeless)", "Anisotropic / nodal (2D)",
                 "A d-wave gap with an imaginary s-wave part (time reversal broken): |Δ| never vanishes, a full gap "
                 "of Δs", "|Δ(θ)|² = Δd²·cos² 2θ + Δs²,  N = ⟨N_Dynes(E; |Δ(θ)|, Γ)⟩θ",
                 (_gap("Δd", "d-wave gap"), _gap("Δs", "s-wave gap"), _gamma()),
                 _angular(lambda p, t: np.hypot(p[0] * np.cos(2 * t), p[1]), math.pi / 4),
                 lambda e: [0.9 * e["delta"], 0.3 * e["delta"], e["gamma"]],
                 (("Δmax", "E", lambda p: math.hypot(p[0], p[1])), ("Δmin", "E", lambda p: abs(p[1])))),
    GapModelSpec("p_polar", "p-wave, polar (line node, 3D)", "p-wave (3D)",
                 "A p-wave gap on a spherical Fermi surface vanishing on the equator (one line node): a V-shaped "
                 "gap", "Δ(θ) = Δ0·cos θ,  N = ⟨N_Dynes(E; Δ(θ), Γ)⟩ over the sphere",
                 (_gap("Δ0", "gap maximum"), _gamma()),
                 _angular(lambda p, mu: p[0] * mu, 1.0), lambda e: [e["delta"], e["gamma"]]),
    GapModelSpec("p_axial", "p-wave, axial / chiral (point nodes, 3D)", "p-wave (3D)",
                 "A chiral p-wave gap on a spherical Fermi surface vanishing at the poles (two point nodes): a gap "
                 "filled quadratically", "|Δ(θ)| = Δ0·sin θ,  N = ⟨N_Dynes(E; |Δ(θ)|, Γ)⟩ over the sphere",
                 (_gap("Δ0", "gap maximum"), _gamma()),
                 _angular(lambda p, mu: p[0] * np.sqrt(np.clip(1 - mu * mu, 0.0, None)), 1.0),
                 lambda e: [e["delta"], e["gamma"]]),
    GapModelSpec("two_gap", "Two gaps (two bands)", "Multigap",
                 "Two isotropic Dynes gaps tunneled into with weights w and 1 − w (e.g. the σ and π bands of MgB2, "
                 "iron-based superconductors)", "N = w·N_Dynes(E; Δ1, Γ1) + (1 − w)·N_Dynes(E; Δ2, Γ2)",
                 (_gap("Δ1", "first (larger) gap"), _gamma("Γ1", "broadening of gap 1"),
                  _gap("Δ2", "second (smaller) gap"), _gamma("Γ2", "broadening of gap 2"),
                  _weight("w", "weight of gap 1")),
                 _two_gap_dos, lambda e: [e["delta"], e["gamma"], 0.35 * e["delta"], e["gamma"], 0.5],
                 (("Δ1/Δ2", "", lambda p: p[0] / p[2]),), broadening="Γ1"),
    GapModelSpec("three_gap", "Three gaps", "Multigap",
                 "Three isotropic Dynes gaps, weighted 1 : r2 : r3", "N = (N1 + r2·N2 + r3·N3)/(1 + r2 + r3),  "
                 "Ni = N_Dynes(E; Δi, Γi)",
                 (_gap("Δ1", "first gap"), _gamma("Γ1", "broadening of gap 1"), _gap("Δ2", "second gap"),
                  _gamma("Γ2", "broadening of gap 2"), _gap("Δ3", "third gap"), _gamma("Γ3", "broadening of gap 3"),
                  Parameter("r2", "weight of gap 2 (gap 1: 1)", "", lower=0.0, strict=False),
                  Parameter("r3", "weight of gap 3 (gap 1: 1)", "", lower=0.0, strict=False)),
                 _three_gap_dos,
                 lambda e: [e["delta"], e["gamma"], 0.55 * e["delta"], e["gamma"], 0.25 * e["delta"], e["gamma"],
                            0.7, 0.5],
                 (("w1", "", lambda p: 1 / (1 + p[6] + p[7])), ("w2", "", lambda p: p[6] / (1 + p[6] + p[7])),
                  ("w3", "", lambda p: p[7] / (1 + p[6] + p[7]))), broadening="Γ1"),
    GapModelSpec("s_plus_d", "Two gaps: s-wave + d-wave", "Multigap",
                 "An isotropic gap on one band and a nodal d-wave gap on another, weights w and 1 − w",
                 "N = w·N_Dynes(E; Δs, Γs) + (1 − w)·⟨N_Dynes(E; Δd·cos 2θ, Γd)⟩θ",
                 (_gap("Δs", "s-wave gap"), _gamma("Γs", "broadening of the s-wave gap"),
                  _gap("Δd", "d-wave gap maximum"), _gamma("Γd", "broadening of the d-wave gap"),
                  _weight("w", "weight of the s-wave gap")),
                 _s_plus_d_dos, lambda e: [0.5 * e["delta"], e["gamma"], e["delta"], e["gamma"], 0.5],
                 broadening="Γs"),
    GapModelSpec("mcmillan", "McMillan two-band (interband scattering, proximity)", "Multigap",
                 "Two bands of bare gaps Δ1, Δ2 coupled by interband scattering Γ12, Γ21: energy-dependent gaps, the "
                 "smaller one enhanced (Δ2 = 0: a gap induced by proximity)",
                 "Δ1(E) = [Δ1 + Γ12·Δ2(E)/√(Δ2(E)² − E²)]/[1 + Γ12/√(Δ2(E)² − E²)] (1 ↔ 2),  "
                 "N = w·Re[E/√(E² − Δ1(E)²)] + (1 − w)·Re[E/√(E² − Δ2(E)²)]",
                 (_gap("Δ1", "bare gap of band 1"), _gap("Δ2", "bare gap of band 2"),
                  Parameter("Γ12", "scattering from band 1 into band 2", "E", lower=0.0, strict=False),
                  Parameter("Γ21", "scattering from band 2 into band 1", "E", lower=0.0, strict=False),
                  _gamma("Γ", "Dynes broadening"), _weight("w", "weight of band 1")),
                 _mcmillan, lambda e: [e["delta"], 0.3 * e["delta"], 0.05 * e["delta"], 0.05 * e["delta"],
                                       e["gamma"], 0.5],
                 (("Δ1(0)", "E", lambda p: _mcmillan_gaps(p)[0]), ("Δ2(0)", "E", lambda p: _mcmillan_gaps(p)[1])),
                 reference="McMillan, Phys. Rev. 175, 537 (1968)"),
    GapModelSpec("ag", "Abrikosov–Gor'kov (pair breaking)", "Pair breaking and spin",
                 "Pair breaking by magnetic impurities or an orbital field: the gap shrinks to Δ(1 − ζ^(2/3))^(3/2) "
                 "and vanishes for ζ ≥ 1 (gapless superconductivity)",
                 "u = (E + iΓ)/Δ + ζ·u/√(1 − u²),  N = Re[u/√(u² − 1)]",
                 (_gap(strict=True), Parameter("ζ", "pair-breaking parameter", "", lower=0.0, strict=False),
                  _gamma()),
                 _ag, lambda e: [1.05 * e["delta"], 0.05, 0.1 * e["gamma"]],
                 (("Spectral gap", "E", lambda p: _ag_gap(p[0], p[1])),),
                 reference="Abrikosov & Gor'kov, Sov. Phys. JETP 12, 1243 (1961)", broadening="ζ"),
    GapModelSpec("maki", "Maki (pair breaking, Zeeman, spin-orbit)", "Pair breaking and spin",
                 "Spin-split densities of states in a magnetic field: pair breaking ζ, Zeeman energy h = μB·B (each "
                 "spin shifted by ∓h), spin-orbit scattering b mixing the spins",
                 "u± = (E ∓ h + iΓ)/Δ + ζ·u±/√(1 − u±²) + b·(u∓ − u±)/√(1 − u∓²),  N = ½ Σ Re[u±/√(u±² − 1)]",
                 (_gap(strict=True), Parameter("ζ", "pair-breaking parameter", "", lower=0.0, strict=False),
                  Parameter("h", "Zeeman energy μB·B", "E", lower=0.0, strict=False),
                  Parameter("b", "spin-orbit scattering parameter", "", lower=0.0, strict=False), _gamma()),
                 _maki, lambda e: [1.05 * e["delta"], 0.05, 0.0, 0.0, 0.1 * e["gamma"]],
                 (("Spectral gap (h = 0, b = 0)", "E", lambda p: _ag_gap(p[0], p[1])),),
                 reference="Maki, Prog. Theor. Phys. 32, 29 (1964); Meservey & Tedrow, Phys. Rep. 238, 173 (1994); "
                           "Worledge & Geballe, Phys. Rev. B 62, 447 (2000)", broadening="ζ"),
)}
# the densities of states as printed (LaTeX math, one line per equation)
_DYNES = r"N_{\mathrm{Dynes}}"
_AVERAGE = r"N(E) = \left\langle " + _DYNES + r"\left(E;{gap},\Gamma\right)\right\rangle_{{where}}"
_DOS_LATEX = {
    "bcs": r"N(E) = \mathrm{Re}\left[\dfrac{\left|E\right|}{\sqrt{E^{2} - \Delta^{2}}}\right]",
    "dynes": r"N(E) = \mathrm{Re}\left[\dfrac{E + i\Gamma}{\sqrt{\left(E + i\Gamma\right)^{2} - \Delta^{2}}}\right]",
    "gaussian": r"N(E) = \int P(\Delta')\," + _DYNES + r"\left(E;\Delta',\Gamma\right)\,d\Delta'" "\n"
                r"P(\Delta') \propto \exp\left(-\dfrac{\left(\Delta' - \Delta\right)^{2}}{2\sigma_{\Delta}^{2}}\right)",
    "aniso4": r"\Delta(\theta) = \Delta_{0}\left(1 + a\cos 4\theta\right)" "\n"
              + _AVERAGE.replace("{gap}", r"\Delta(\theta)").replace("{where}", r"\theta"),
    "aniso2": r"\Delta(\theta) = \Delta_{0}\left(1 + a\cos 2\theta\right)" "\n"
              + _AVERAGE.replace("{gap}", r"\Delta(\theta)").replace("{where}", r"\theta"),
    "dwave": r"\Delta(\theta) = \Delta_{0}\cos 2\theta" "\n"
             + _AVERAGE.replace("{gap}", r"\Delta(\theta)").replace("{where}", r"\theta"),
    "d_plus_s": r"\Delta(\theta) = \Delta_{d}\cos 2\theta + \Delta_{s}" "\n"
                + _AVERAGE.replace("{gap}", r"\Delta(\theta)").replace("{where}", r"\theta"),
    "d_plus_is": r"\left|\Delta(\theta)\right|^{2} = \Delta_{d}^{2}\cos^{2} 2\theta + \Delta_{s}^{2}" "\n"
                 + _AVERAGE.replace("{gap}", r"\left|\Delta(\theta)\right|").replace("{where}", r"\theta"),
    "p_polar": r"\Delta(\theta) = \Delta_{0}\cos\theta" "\n"
               + _AVERAGE.replace("{gap}", r"\Delta(\theta)").replace("{where}", r"\mathrm{sphere}"),
    "p_axial": r"\left|\Delta(\theta)\right| = \Delta_{0}\sin\theta" "\n"
               + _AVERAGE.replace("{gap}", r"\left|\Delta(\theta)\right|").replace("{where}", r"\mathrm{sphere}"),
    "two_gap": r"N(E) = w\," + _DYNES + r"\left(E;\Delta_{1},\Gamma_{1}\right) + \left(1 - w\right)" + _DYNES
               + r"\left(E;\Delta_{2},\Gamma_{2}\right)",
    "three_gap": r"N(E) = \dfrac{N_{1} + r_{2}\,N_{2} + r_{3}\,N_{3}}{1 + r_{2} + r_{3}}" "\n"
                 r"N_{i} = " + _DYNES + r"\left(E;\Delta_{i},\Gamma_{i}\right)",
    "s_plus_d": r"N(E) = w\," + _DYNES + r"\left(E;\Delta_{s},\Gamma_{s}\right) + \left(1 - w\right)"
                r"\left\langle " + _DYNES + r"\left(E;\Delta_{d}\cos 2\theta,\Gamma_{d}\right)\right\rangle_{\theta}",
    "mcmillan": r"\Delta_{1}(E) = \dfrac{\Delta_{1} + \dfrac{\Gamma_{12}\,\Delta_{2}(E)}{\sqrt{\Delta_{2}(E)^{2} - E^{2}}}}"
                r"{1 + \dfrac{\Gamma_{12}}{\sqrt{\Delta_{2}(E)^{2} - E^{2}}}}\qquad\left(1 \leftrightarrow 2\right)" "\n"
                r"N(E) = w\,\mathrm{Re}\left[\dfrac{E}{\sqrt{E^{2} - \Delta_{1}(E)^{2}}}\right] + \left(1 - w\right)"
                r"\mathrm{Re}\left[\dfrac{E}{\sqrt{E^{2} - \Delta_{2}(E)^{2}}}\right]",
    "ag": r"u = \dfrac{E + i\Gamma}{\Delta} + \zeta\,\dfrac{u}{\sqrt{1 - u^{2}}}" "\n"
          r"N(E) = \mathrm{Re}\left[\dfrac{u}{\sqrt{u^{2} - 1}}\right]",
    "maki": r"u_{\pm} = \dfrac{E \mp h + i\Gamma}{\Delta} + \zeta\,\dfrac{u_{\pm}}{\sqrt{1 - u_{\pm}^{2}}} + b\,"
            r"\dfrac{u_{\mp} - u_{\pm}}{\sqrt{1 - u_{\mp}^{2}}}" "\n"
            r"N(E) = \dfrac{1}{2}\sum_{\pm}\mathrm{Re}\left[\dfrac{u_{\pm}}{\sqrt{u_{\pm}^{2} - 1}}\right]",
}
GAP_MODELS = {key: dataclasses.replace(spec, latex=_DOS_LATEX.get(key, "")) for key, spec in GAP_MODELS.items()}
CATEGORIES = list(dict.fromkeys(spec.category for spec in GAP_MODELS.values()))
ANGULAR = {"aniso4", "aniso2", "dwave", "d_plus_s", "d_plus_is", "p_polar", "p_axial", "gaussian", "s_plus_d"}


# ------------------------------------------------------------------ broadening kernels
def thermal_kernel(kT: float, h: float) -> np.ndarray:
    """−∂f/∂E averaged over the cells of the grid (step h): (tanh differences)/2, of sum 1."""
    if not kT > 0:
        return np.ones(1)
    j = int(min(math.ceil(20 * kT / h), 400_000))
    edges = (np.arange(-j, j + 2) - 0.5) * h
    kernel = np.diff(0.5 * np.tanh(edges / (2 * kT)))
    return kernel / kernel.sum()


def lockin_kernel(amplitude: float, h: float) -> np.ndarray:
    """The lock-in's semicircle (2/πa²)·√(a² − V²) (a: the peak amplitude) averaged over the cells of the grid."""
    if not amplitude > 0:
        return np.ones(1)
    j = int(min(math.ceil(amplitude / h), 400_000))
    edges = np.clip((np.arange(-j, j + 2) - 0.5) * h, -amplitude, amplitude)
    primitive = 0.5 * (edges * np.sqrt(np.clip(amplitude ** 2 - edges ** 2, 0.0, None))
                       + amplitude ** 2 * np.arcsin(edges / amplitude))
    kernel = np.diff(primitive)
    return kernel / kernel.sum()


def convolve(signal: np.ndarray, kernel: np.ndarray) -> np.ndarray:
    """``signal`` convolved with the symmetric ``kernel``, the ends continued by their values."""
    if kernel.size == 1:
        return signal
    half = kernel.size // 2
    padded = np.pad(signal, half, mode="edge")
    if kernel.size > 64:
        from scipy.signal import fftconvolve

        return fftconvolve(padded, kernel, mode="valid")
    return np.convolve(padded, kernel, mode="valid")


def fermi(E: np.ndarray, kT: float) -> np.ndarray:
    if not kT > 0:
        return 0.5 * (1 - np.sign(E))
    return 0.5 * (1 - np.tanh(E / (2 * kT)))


def _lagged(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """c_k = Σ_i a[i − k]·b[i] for the lags k = −L … L (arrays of 2L + 1 points)."""
    from scipy.signal import fftconvolve

    n = a.size
    half = n // 2
    return fftconvolve(b, a[::-1], mode="full")[n - 1 - half:n + half]


def sis_conductance(E: np.ndarray, sample: np.ndarray, tip: np.ndarray, kT: float) -> np.ndarray:
    """dI/dV of a superconductor–insulator–superconductor junction on the symmetric grid E (the biases are the same
    points): I(V) = ∫ N_t(E − eV)·N_s(E)·[f(E − eV) − f(E)] dE, written with δ = N − 1 (finite integrals) as
    V + correlations of δ_t, δ_s and f, computed by FFT (f = 1 below the grid: those sums added)."""
    h = float(E[1] - E[0])
    f = fermi(E, kT)
    ds, dt = sample - 1.0, tip - 1.0
    lags = np.arange(E.size) - E.size // 2
    below_t = np.where(lags < 0, np.cumsum(dt)[np.clip(-lags - 1, 0, E.size - 1)], 0.0)
    below_s = np.where(lags > 0, np.cumsum(ds)[np.clip(lags - 1, 0, E.size - 1)], 0.0)
    current = h * (-(_lagged(dt, f) + below_t) + (_lagged(f, ds) + below_s) + _lagged(dt * f, ds)
                   - _lagged(dt, ds * f))
    return 1.0 + np.gradient(current, h)


# ------------------------------------------------------------------------ the setup
@dataclasses.dataclass
class GapSetup:
    """What is fitted: the model, the tip, the broadenings, the background (see the module's description).  The
    temperature, modulation and tip values are the starting (or fixed) values of their parameters."""

    model: str = "dynes"
    tip: str = "normal"                 # "normal" (NIS) or "superconducting" (SIS)
    temperature: float = 4.2            # K
    fit_temperature: bool = False
    lockin: bool = False                # the lock-in's modulation broadening
    modulation: float = 1e-4            # its amplitude (V)
    modulation_rms: bool = True         # given as rms (else zero-to-peak)
    fit_modulation: bool = False
    tip_gap: float = 1.4e-3             # Δ of a superconducting tip (eV)
    tip_broadening: float = 1e-5        # its Γ
    fit_tip: bool = False
    fit_offset: bool = False            # a bias offset V0
    ungapped: bool = False              # an ungapped fraction p
    background: str = "linear"          # a key of BACKGROUNDS
    exclusion: float = 0.0              # spline background: the half-width left out around the gap (0: 2Δ)
    normal_curve: tuple | None = None   # (x, y) of the normal-state curve (background "curve")
    critical_temperature: float = 0.0   # K: 2Δ/kTc derived (0: not shown)
    fine: bool = False                  # a finer grid (a quarter of the point spacing instead of a half)
    energy_factor: float = 1.0          # eV per unit of the bias (V: 1, mV: 1e-3)


# ------------------------------------------------------------------ starting values
def _smooth(y: np.ndarray, width: int) -> np.ndarray:
    if width < 2:
        return y.copy()
    kernel = np.ones(width) / width
    return np.convolve(y, kernel, mode="same") / np.convolve(np.ones(y.size), kernel, mode="same")


def estimate_gap(x, y) -> dict:
    """An estimate of the gap from the shape of the spectrum: the background (a straight line through the outer
    points), the coherence peaks (their half distance: Δ; their middle: the centre) or, without peaks, the half width
    of the dip at half depth; Γ from the conductance at the centre."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    keep = np.isfinite(x) & np.isfinite(y)
    order = np.argsort(x[keep], kind="stable")
    x, y = x[keep][order], y[keep][order]
    n = x.size
    span = float(x[-1] - x[0]) if n > 1 else 1.0
    if n < 5 or span <= 0:
        return {"delta": span / 5 or 1e-3, "gamma": span / 100 or 1e-5, "centre": 0.0, "slope": 0.0,
                "intercept": float(np.mean(y)) if n else 1.0, "g0": 0.5, "peaks": False}
    s = _smooth(y, max(1, n // 60))
    edge = max(3, n // 8)
    outer = np.r_[0:edge, n - edge:n]
    slope, intercept = np.polyfit(x[outer], s[outer], 1)
    base = intercept + slope * x
    g = s / np.where(np.abs(base) > 0, base, 1.0)
    inner = (x > x[0] + 0.1 * span) & (x < x[-1] - 0.1 * span)
    if inner.sum() < 3:
        inner = np.ones(n, dtype=bool)
    centre = float(x[inner][np.argmin(g[inner])])
    left, right = inner & (x < centre), inner & (x > centre)
    peaks = False
    if left.sum() and right.sum():
        pl, pr = int(np.argmax(np.where(left, g, -np.inf))), int(np.argmax(np.where(right, g, -np.inf)))
        g_min = float(np.min(g[inner]))
        prominent = min(g[pl], g[pr]) - 1.0 > 0.15 * (1.0 - g_min) and min(g[pl], g[pr]) > 1.01
        if prominent and x[pr] - x[pl] > 0:
            peaks = True
            delta = 0.95 * float(x[pr] - x[pl]) / 2
            centre = float(x[pr] + x[pl]) / 2
    if not peaks:  # (V-shaped or gapless: the half width at half depth)
        g_min = float(np.interp(centre, x, g))
        half = (1 + g_min) / 2
        above = g >= half
        right_x = x[(x > centre) & above]
        left_x = x[(x < centre) & above]
        widths = [float(right_x[0] - centre)] if right_x.size else []
        widths += [float(centre - left_x[-1])] if left_x.size else []
        delta = float(np.mean(widths)) if widths else span / 10
    delta = max(delta, span / max(n, 2))
    g0 = float(np.clip(np.interp(centre, x, g), 0.0, 0.999))
    gamma = 0.5 * delta * g0 / math.sqrt(max(1 - g0 * g0, 1e-6))
    return {"delta": delta, "gamma": max(gamma, 1e-3 * delta), "centre": centre, "slope": float(slope),
            "intercept": float(intercept), "g0": g0, "peaks": peaks}


def noise_level(y) -> float:
    """The scatter σ of the points (in their order) about a smooth curve, from their second differences — robustly,
    by their median absolute value (the few points of sharp features, e.g. coherence peaks, not counted):
    σ = 1.4826·median|Δ²y|/√6."""
    y = np.asarray(y, dtype=float)
    y = y[np.isfinite(y)]
    if y.size < 4:
        return math.nan
    return 1.4826 * float(np.median(np.abs(np.diff(y, 2)))) / math.sqrt(6)


# ------------------------------------------------------------------------ the model
class GapModel:
    """The conductance G(V) of a :class:`GapSetup` (see the module's description), as a function of the bias and of
    the parameters (laid out by :func:`gap_function`)."""

    def __init__(self, spec: GapModelSpec, setup: GapSetup, index: dict[str, int], step: float, nodes: int,
                 background: Callable[[np.ndarray, np.ndarray], np.ndarray]):
        self.spec, self.setup, self.index = spec, setup, index
        self.step, self.nodes = float(step), int(nodes)
        self.background = background
        self.model_slice = slice(0, len(spec.parameters))
        self.core_indices = [k for name, k in index.items() if name != "V0" and not name.startswith("bg:")]
        self._cache: list[tuple] = []

    def kT(self, v) -> float:
        """kT in the units of the bias."""
        return K_B * max(float(v[self.index["T"]]), 0.0) / self.setup.energy_factor

    def amplitude(self, v) -> float:
        """The lock-in's peak amplitude (0 without)."""
        if "Vmod" not in self.index:
            return 0.0
        value = max(float(v[self.index["Vmod"]]), 0.0)
        return value * math.sqrt(2) if self.setup.modulation_rms else value

    def bare_dos(self, E, v) -> np.ndarray:
        """The model's density of states (with the ungapped fraction), without broadening, at the energies E (cells
        of the grid's step)."""
        E = np.asarray(E, dtype=float)
        dos = self.spec.dos(E, self.step, np.asarray(v, dtype=float)[self.model_slice], self.nodes)
        if "p" in self.index:
            p = float(np.clip(v[self.index["p"]], 0.0, 1.0))
            dos = (1 - p) * dos + p
        return dos

    def core(self, low: float, high: float, v) -> tuple[np.ndarray, np.ndarray]:
        """(E, the broadened conductance without background) on the grid covering ``low`` … ``high``."""
        h = self.step
        kT, a = self.kT(v), self.amplitude(v)
        margin = 20 * kT + 1.5 * a + 8 * h
        sis = self.setup.tip == "superconducting"
        if sis:
            tip_gap = abs(float(v[self.index["Δtip"]]))
            reach = max(abs(low), abs(high)) + margin  # (the tails of δ beyond the grid: in sis_conductance)
            half = int(math.ceil((reach + 4 * tip_gap) / h))
            first, last = -half, half
        else:
            first, last = int(math.floor((low - margin) / h)), int(math.ceil((high + margin) / h))
        key = (first, last, tuple(float(v[k]) for k in self.core_indices))
        for cached_key, value in self._cache:
            if cached_key == key:
                return value
        E = np.arange(first, last + 1) * h
        dos = self.bare_dos(E, v)
        if sis:
            tip = cell_dos(E, h, float(v[self.index["Δtip"]]), max(float(v[self.index["Γtip"]]), 0.0))
            conductance = sis_conductance(E, dos, tip, kT)
        else:
            conductance = convolve(dos, thermal_kernel(kT, h))
        if a > 0:
            conductance = convolve(conductance, lockin_kernel(a, h))
        self._cache = [(key, (E, conductance))] + self._cache[:1]
        return E, conductance

    def normalised(self, x, v) -> np.ndarray:
        """The conductance without the background, at the biases x."""
        x = np.asarray(x, dtype=float)
        shift = float(v[self.index["V0"]])
        finite = x[np.isfinite(x)]
        if not finite.size:
            return np.full(x.shape, np.nan)
        E, conductance = self.core(float(finite.min()) - abs(shift), float(finite.max()) + abs(shift), v)
        return np.interp(x - shift, E, conductance)

    def __call__(self, x, v) -> np.ndarray:
        x = np.asarray(x, dtype=float)
        return self.background(x, v) * self.normalised(x, v)


def _grid_step(x: np.ndarray, delta: float, fine: bool) -> float:
    """Half (fine: a quarter) of the points' spacing, at most Δ/25, so that the grid stays below ~60 000 cells."""
    spacing = float(np.median(np.diff(np.unique(x)))) if x.size > 1 else delta / 25
    step = spacing / (4 if fine else 2)
    if delta > 0:
        step = min(step, delta / 25)
    extent = 2 * float(np.max(np.abs(x))) if x.size else 1.0
    return max(step, extent / 60_000)


def gap_function(setup: GapSetup, x, y) -> FitFunction:
    """The :class:`.nonlinear.FitFunction` of ``setup`` for the curve (x, y) — the whole curve: its point spacing sets
    the grid, a spline background is made of its points outside the gap.  Its parameters: those of the model, then
    p (an ungapped fraction), T, Vmod (lock-in), Δtip and Γtip (SIS), V0 and the background's."""
    spec = GAP_MODELS[setup.model]
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    keep = np.isfinite(x) & np.isfinite(y)
    order = np.argsort(x[keep], kind="stable")
    x, y = x[keep][order], y[keep][order]
    estimate = estimate_gap(x, y)
    params = list(spec.parameters)
    if setup.ungapped:
        params.append(Parameter("p", "ungapped (normal) fraction", "", lower=0.0, upper=1.0, strict=False))
    params.append(Parameter("T", "temperature (effective)", "K", lower=0.0, strict=False,
                            fixed=not setup.fit_temperature))
    if setup.lockin:
        params.append(Parameter("Vmod", f"lock-in modulation ({'rms' if setup.modulation_rms else 'peak'})", "x",
                                lower=0.0, strict=False, fixed=not setup.fit_modulation))
    if setup.tip == "superconducting":
        params += [Parameter("Δtip", "gap of the tip", "E", lower=0.0, strict=False, fixed=not setup.fit_tip),
                   Parameter("Γtip", "broadening of the tip's gap", "E", lower=0.0, strict=False,
                             fixed=not setup.fit_tip)]
    params.append(Parameter("V0", "bias offset", "x", fixed=not setup.fit_offset))
    background, bg_params = _background(setup, x, y, estimate)
    params += bg_params
    index = {p.name: k for k, p in enumerate(params)}
    for p in bg_params:  # (the background's parameters: kept apart from the model's)
        index[f"bg:{p.name}"] = index.pop(p.name)
    step = _grid_step(x, estimate["delta"], setup.fine)
    nodes = int(np.clip(math.ceil(1.2 * estimate["delta"] / step), 48, 1500)) if setup.model in ANGULAR else 1
    model = GapModel(spec, setup, index, step, nodes, background)
    first_bg = len(params) - len(bg_params)

    def guess(gx, gy, fixed):
        e = estimate_gap(gx, gy)
        if setup.tip == "superconducting":
            e["delta"] = max(e["delta"] - setup.tip_gap / setup.energy_factor, 0.1 * e["delta"])
        values = np.zeros(len(params))
        values[model.model_slice] = spec.guess(e)
        values[index["T"]] = setup.temperature
        if "Vmod" in index:
            values[index["Vmod"]] = setup.modulation
        if "Δtip" in index:
            values[index["Δtip"]] = setup.tip_gap / setup.energy_factor
            values[index["Γtip"]] = setup.tip_broadening / setup.energy_factor
        values[index["V0"]] = e["centre"] if setup.fit_offset else 0.0
        for k, value in fixed.items():
            values[k] = value
        return _refine_start(model, spec, params, first_bg, gx, gy, values, fixed)

    derived = _derived(spec, setup, index)
    unit = 1e-3 / setup.energy_factor  # (the sample curve: Δ = 1 meV)
    sample_values = np.zeros(len(params))
    sample_values[model.model_slice] = spec.guess({"delta": unit, "gamma": 0.03 * unit})
    sample_values[index["T"]] = 1.0
    if "Vmod" in index:
        sample_values[index["Vmod"]] = 0.0
    if "Δtip" in index:
        sample_values[index["Δtip"]], sample_values[index["Γtip"]] = 1.4 * unit, 0.01 * unit
    sample_values[first_bg:] = [1.0] + [0.0] * (len(bg_params) - 1) if bg_params else []
    formula = (f"G(V) = B(V)·[N ⊗ {'SIS current' if setup.tip == 'superconducting' else 'thermal'}"
               f"{' ⊗ lock-in' if setup.lockin else ''}](V − V0),  {spec.formula}")
    return FitFunction(spec.name, spec.category, spec.description, formula, tuple(params), model, guess,
                       (-4 * unit, 4 * unit, tuple(sample_values)), derived)


def _background(setup: GapSetup, x: np.ndarray, y: np.ndarray, estimate: dict):
    """(B(x, v), its parameters) of the setup's background (see :data:`BACKGROUNDS`)."""
    kind = setup.background
    if kind in POLYNOMIALS:
        order = POLYNOMIALS[kind]
        names = [("G0", "normal-state conductance", "y"), ("G1", "linear term", "y/x"),
                 ("G2", "quadratic term", "y/x2"), ("G3", "cubic term", "y/x3")][:order + 1]
        params = [Parameter(name, meaning, kind_) for name, meaning, kind_ in names]
        count = len(params)

        def background(bx, v):
            return np.polynomial.polynomial.polyval(bx, v[-count:])
        return background, params
    if kind in ("spline", "curve"):
        shape = _spline_background(setup, x, y, estimate) if kind == "spline" else _curve_background(setup)
        params = [Parameter("s", "scale of the background", "", lower=0.0, strict=False)]

        def background(bx, v):
            return v[-1] * shape(bx)
        return background, params
    return (lambda bx, v: np.ones(np.shape(bx))), []


def _estimated_dos(x: np.ndarray, estimate: dict, kT: float) -> np.ndarray:
    """The Dynes density of states of the estimate (Δ, Γ, centre), broadened at kT, at the biases x."""
    delta, gamma = estimate["delta"], estimate["gamma"]
    h = max(delta / 50, (float(np.ptp(x)) or delta) / 20_000)
    margin = 20 * kT + 10 * h
    E = np.arange(math.floor((x.min() - estimate["centre"] - margin) / h),
                  math.ceil((x.max() - estimate["centre"] + margin) / h) + 1) * h
    dos = convolve(cell_dos(E, h, delta, gamma), thermal_kernel(kT, h))
    return np.interp(x - estimate["centre"], E, dos)


def _spline_background(setup: GapSetup, x: np.ndarray, y: np.ndarray, estimate: dict) -> Callable:
    """A smoothing spline (smoothness by generalised cross-validation) through the points farther than the exclusion
    half-width (2Δ by default) from the gap's centre, divided by the estimated density of states (its tails, still
    some % above 1 at 3Δ, not taken for the background)."""
    from scipy.interpolate import make_smoothing_spline

    width = setup.exclusion if setup.exclusion > 0 else 2 * estimate["delta"]
    outside = np.abs(x - estimate["centre"]) > width
    dos = _estimated_dos(x, estimate, K_B * setup.temperature / setup.energy_factor)
    xo, yo = x[outside], (y / np.where(dos > 0.05, dos, 1.0))[outside]
    xo, unique = np.unique(xo, return_index=True)
    yo = yo[unique]
    if xo.size < 6:  # (too few points outside the gap: a straight line through the ends)
        slope, intercept = estimate["slope"], estimate["intercept"]
        return lambda bx: intercept + slope * np.asarray(bx, dtype=float)
    try:
        spline = make_smoothing_spline(xo, yo)
    except (ValueError, np.linalg.LinAlgError):
        coefficients = np.polyfit(xo, yo, min(3, xo.size - 1))
        return lambda bx: np.polyval(coefficients, np.asarray(bx, dtype=float))
    return lambda bx: spline(np.asarray(bx, dtype=float))


def _curve_background(setup: GapSetup) -> Callable:
    if setup.normal_curve is None:
        raise ValueError("Choose the curve of the normal state (Background)")
    cx, cy = (np.asarray(a, dtype=float) for a in setup.normal_curve)
    keep = np.isfinite(cx) & np.isfinite(cy)
    order = np.argsort(cx[keep])
    cx, cy = cx[keep][order], cy[keep][order]
    if cx.size < 2:
        raise ValueError("The curve of the normal state has too few points")
    return lambda bx: np.interp(np.asarray(bx, dtype=float), cx, cy)


def _refine_start(model: GapModel, spec: GapModelSpec, params: list[Parameter], first_bg: int, x: np.ndarray,
                  y: np.ndarray, values: np.ndarray, fixed: dict) -> np.ndarray:
    """The background's parameters solved by linear least squares (they multiply the model), for the model's
    broadening parameter at a few values (the best kept)."""
    names = [p.name for p in params]
    candidates = [values.copy()]
    k = names.index(spec.broadening) if spec.broadening in names else None
    if k is not None and k not in fixed:
        scale = max(abs(values[0]), 1e-300)
        grid = np.geomspace(1e-3, 0.5, 7) * (scale if params[k].kind == "E" else 1.0)
        for value in grid:
            trial = values.copy()
            trial[k] = value
            candidates.append(trial)
    best, best_rss = values, math.inf
    for trial in candidates:
        try:
            shape = model.normalised(x, trial)
        except (ValueError, FloatingPointError):
            continue
        if not np.all(np.isfinite(shape)):
            continue
        solved = trial.copy()
        if first_bg < len(params) and not any(j in fixed for j in range(first_bg, len(params))):
            if params[first_bg].name == "s":
                base = model.background(x, np.r_[trial[:first_bg], 1.0])
                columns = [shape * base]
            else:
                columns = [shape * x ** power for power in range(len(params) - first_bg)]
            coefficients, *_ = np.linalg.lstsq(np.stack(columns, axis=1), y, rcond=None)
            solved[first_bg:] = coefficients
        rss = float(np.sum((model(x, solved) - y) ** 2))
        if math.isfinite(rss) and rss < best_rss:
            best, best_rss = solved, rss
    return best


def _derived(spec: GapModelSpec, setup: GapSetup, index: dict[str, int]) -> tuple:
    """The model's derived parameters, then Γ/Δ, kT, the energy resolution and 2Δ/kTc."""
    count = len(spec.parameters)
    out = [(name, kind, lambda v, f=f: f(v[:count])) for name, kind, f in spec.derived]
    names = [p.name for p in spec.parameters]
    if "Δ" in names and "Γ" in names:
        d, g = names.index("Δ"), names.index("Γ")
        out.append(("Γ/Δ", "", lambda v: v[g] / v[d]))
    factor = setup.energy_factor
    t = index["T"]
    out.append(("kB·T", "E", lambda v: K_B * v[t] / factor))
    if "Vmod" in index:
        m, rms = index["Vmod"], setup.modulation_rms
        out.append(("Resolution (FWHM)", "E", lambda v: math.hypot(THERMAL_FWHM * K_B * v[t] / factor,
                                                                    math.sqrt(3) * v[m] * (math.sqrt(2) if rms
                                                                                           else 1.0))))
    else:
        out.append(("Resolution (FWHM)", "E", lambda v: THERMAL_FWHM * K_B * v[t] / factor))
    if setup.critical_temperature > 0:
        main = next((n for n in ("Δmax",) if any(d[0] == n for d in spec.derived)), None)
        tc = setup.critical_temperature
        if main is not None:
            f = next(d[2] for d in spec.derived if d[0] == main)
            out.append(("2Δmax/kB·Tc", "", lambda v, f=f: 2 * f(v[:count]) * factor / (K_B * tc)))
        else:
            out.append((f"2{names[0]}/kB·Tc", "", lambda v: 2 * v[0] * factor / (K_B * tc)))
    return tuple(out)


# ------------------------------------------------------------------------ best fit
@dataclasses.dataclass
class BestFit:
    """The result of :func:`best_fit`: the fit, its range and background, and every candidate tried."""

    fit: NonlinearFit
    function: FitFunction
    low: float
    high: float
    background: str
    rows: list[dict]


def best_fit(make: Callable[[str], FitFunction], background: str, x, y, values, fixed_names: dict[str, float],
             bounds_of: Callable[[FitFunction], list[Bound]], weights=None, exclude: tuple | None = None,
             half_widths=(2.0, 3.0, 4.0, 6.0, 8.0), whole: bool = True, starts: int = 6,
             choose_background: bool = True, criterion: str = "noise", iterations: int = 400,
             tolerance: float = 1e-9, confidence: float = 0.95, scale_error: bool = True,
             progress: Callable[[int, int, str], bool] | None = None, seed: int = 0, centre: float | None = None,
             scale: float | None = None, symbol: str = "Δ", vary: Callable | None = None) -> BestFit:
    """The best fit of the curve (x, y): for ranges of ±k·Δ about the gap's centre (``half_widths``; ``whole``: also
    the whole curve), the model fitted from ``starts`` starting values (the current ``values``, those found from the
    points of the range, and variations of the gaps and broadenings); the range with the best goodness of fit kept —
    ``criterion`` "noise": the lowest reduced χ² over the scatter σ² of the points (one σ for the whole curve, from
    its second differences: the ranges compared alike), "adj_r2": the highest adjusted R²; of the ranges within 5 %
    of the best, the widest (more points: the background better determined) —, then (``choose_background``, a
    polynomial background) the background of lowest BIC on that range.  ``make(background)``: the function of a
    background; ``fixed_names``: name -> value of the fixed parameters; ``progress(done, total, text)``: False
    stops.  Another feature than a gap (e.g. a Kondo resonance): its ``centre`` and ``scale`` (the k of the ranges
    multiply it, ``symbol`` names it) and ``vary(values, rng, fixed)`` the variations of the starting values."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    keep = np.isfinite(x) & np.isfinite(y)
    weights = None if weights is None else np.asarray(weights, dtype=float)
    function = make(background)
    estimate = estimate_gap(x[keep], y[keep]) if centre is None or not scale else {}
    order = np.argsort(x[keep], kind="stable")
    noise = noise_level(y[keep][order])
    centre = estimate["centre"] if centre is None else float(centre)
    delta = scale or _main_gap(function, values) or estimate["delta"]
    lo_all, hi_all = float(np.min(x[keep])), float(np.max(x[keep]))
    ranges = []
    for k in half_widths:
        low, high = max(centre - k * delta, lo_all), min(centre + k * delta, hi_all)
        if high - low > 2 * delta and all(abs(low - a) + abs(high - b) > 1e-9 * (hi_all - lo_all) for a, b, _l in
                                          ranges):
            ranges.append((low, high, f"±{k:g} {symbol}"))
    if whole or not ranges:
        ranges.append((lo_all, hi_all, "whole curve"))
    kinds = [background]
    if choose_background and background in POLYNOMIALS:
        kinds += [kind for kind in ("constant", "linear", "quadratic") if kind != background]
    total = len(ranges) * starts + (len(kinds) - 1) * starts
    state = {"done": 0}

    def step(text: str) -> None:
        state["done"] += 1
        if progress is not None and progress(state["done"], total, text) is False:
            raise InterruptedError("Best fit stopped")

    rows, results = [], []
    for low, high, label in ranges:
        mask = keep & (x >= low) & (x <= high)
        if exclude is not None:
            a, b = sorted(exclude)
            mask &= ~((x > a) & (x < b))
        fit = _multi_start(function, x[mask], y[mask], None if weights is None else weights[mask], values,
                           fixed_names, bounds_of(function), starts, iterations, tolerance, confidence, scale_error,
                           seed, lambda: step(f"Range {label}"), vary)
        if fit is None:
            rows.append({"range": label, "low": low, "high": high, "points": int(mask.sum()), "status": "failed"})
            continue
        score = (fit.reduced_chi2 / noise ** 2 if weights is None and noise > 0 else fit.reduced_chi2) \
            if criterion == "noise" else 1.0 - fit.adj_r2
        row = {"range": label, "low": low, "high": high, "points": fit.n, "reduced_chi2": fit.reduced_chi2,
               "noise_ratio": fit.reduced_chi2 / noise ** 2 if noise > 0 else math.nan, "adj_r2": fit.adj_r2,
               "bic": fit.bic, "score": score, "background": background, "status": "converged" if fit.converged
               else "not converged"}
        rows.append(row)
        results.append((score, -(high - low), row, fit, function, mask))
    if not results:
        raise ValueError("No range could be fitted: check the model, the starting values and the bounds")
    best_score = min(r[0] for r in results)
    alike = [r for r in results if r[0] <= best_score * 1.05 + 1e-300]  # (as good, within 5 %): the widest
    _score, _width, row, fit, function, mask = min(alike, key=lambda r: r[1])
    chosen_row, chosen_kind = row, background
    if len(kinds) > 1:
        best_bic = fit.bic
        for kind in kinds[1:]:
            other = make(kind)
            other_values = _carry(function, fit.values, other)
            trial = _multi_start(other, x[mask], y[mask], None if weights is None else weights[mask], other_values,
                                 fixed_names, bounds_of(other), starts, iterations, tolerance, confidence,
                                 scale_error, seed, lambda: step(f"Background {kind}"), vary)
            if trial is None:
                continue
            other_row = {"range": row["range"], "low": row["low"], "high": row["high"], "points": trial.n,
                         "reduced_chi2": trial.reduced_chi2,
                         "noise_ratio": trial.reduced_chi2 / noise ** 2 if noise > 0 else math.nan,
                         "adj_r2": trial.adj_r2, "bic": trial.bic, "score": math.nan, "background": kind,
                         "status": "converged" if trial.converged else "not converged"}
            rows.append(other_row)
            if math.isfinite(trial.bic) and trial.bic < best_bic - 2.0:  # (a clearly better background)
                best_bic, fit, function, chosen_kind, chosen_row = trial.bic, trial, other, kind, other_row
    for r in rows:
        r["chosen"] = r is chosen_row
    return BestFit(fit, function, row["low"], row["high"], chosen_kind, rows)


def _main_gap(function: FitFunction, values) -> float | None:
    """The first gap of the model (Δ, Δ0, Δ1, Δd...)."""
    for k, p in enumerate(function.parameters):
        if p.kind == "E" and p.name.startswith("Δ") and math.isfinite(values[k]) and values[k] > 0:
            return float(values[k])
    return None


def _carry(source: FitFunction, values, target: FitFunction) -> np.ndarray:
    """The values of ``source``'s parameters for ``target``'s of the same names (the others from its sample)."""
    by_name = dict(zip(source.names, values))
    return np.array([by_name.get(name, 0.0 if name.startswith("G") and name != "G0" else sample)
                     for name, sample in zip(target.names, target.sample[2])], dtype=float)


def _multi_start(function: FitFunction, x, y, weights, values, fixed_names: dict[str, float], bounds, starts: int,
                 iterations: int, tolerance: float, confidence: float, scale_error: bool, seed: int,
                 step: Callable[[], None], vary: Callable | None = None) -> NonlinearFit | None:
    """The best of the fits from ``starts`` starting values: the given ones, those found from the points, and
    variations (×0.6 … ×1.6, log-uniform) of the free gaps and broadenings — or ``vary(found, rng, fixed)``."""
    if x.size < 3:
        for _ in range(starts):
            step()
        return None
    fixed = {k: fixed_names[name] for k, name in enumerate(function.names) if name in fixed_names}
    found = function.initialize(x, y, fixed, bounds)
    given = np.asarray(values, dtype=float)
    seeds = [found] + ([given] if given.shape == found.shape and np.all(np.isfinite(given)) else [])
    rng = np.random.default_rng(seed)
    energies = [k for k, p in enumerate(function.parameters) if p.kind == "E" and k not in fixed]
    while len(seeds) < starts:
        if vary is not None:
            seeds.append(vary(found, rng, fixed))
            continue
        trial = found.copy()
        for k in energies:
            trial[k] = trial[k] * math.exp(rng.uniform(math.log(0.6), math.log(1.6))) if trial[k] != 0 \
                else rng.uniform(0, 0.05) * (_main_gap(function, found) or 1.0)
        seeds.append(trial)
    best = None
    for start in seeds[:starts]:
        try:
            fit = nonlinear_fit(function, x, y, start, weights=weights, fixed=fixed, bounds=bounds,
                                iterations=min(iterations, 150), tolerance=max(tolerance, 1e-7),
                                confidence=confidence, scale_error=scale_error)
        except ValueError:
            fit = None
        step()
        if fit is not None and math.isfinite(fit.rss) and (best is None or fit.rss < best.rss):
            best = fit
    if best is None:
        return None
    try:  # (polished: to the tolerance asked)
        return nonlinear_fit(function, x, y, best.values, weights=weights, fixed=fixed, bounds=bounds,
                             iterations=iterations, tolerance=tolerance, confidence=confidence,
                             scale_error=scale_error)
    except ValueError:
        return best


# ------------------------------------------------------------------------ maps
def fit_spectra(make: Callable[[np.ndarray, np.ndarray], FitFunction], x, spectra, values, fixed: dict[int, float],
                bounds: list[Bound], select: Callable[[np.ndarray, np.ndarray], np.ndarray], continuation: bool = True,
                iterations: int = 400, tolerance: float = 1e-9, confidence: float = 0.95, scale_error: bool = True,
                progress: Callable[[int, int, str], bool] | None = None) -> list[NonlinearFit | str]:
    """Every spectrum (rows of ``spectra``, against x) fitted with the same settings: ``make(x, y)`` its function,
    ``select(x, y)`` the points fitted; from the values of the previous spectrum's fit (``continuation``, when it
    converged), else from starting values found from the spectrum.  A fit, or the reason it failed, for each."""
    x = np.asarray(x, dtype=float)
    spectra = np.atleast_2d(np.asarray(spectra, dtype=float))
    out: list[NonlinearFit | str] = []
    previous = np.asarray(values, dtype=float) if values is not None else None
    for k, y in enumerate(spectra):
        if progress is not None and progress(k, len(spectra), f"Spectrum {k + 1} of {len(spectra)}") is False:
            break
        try:
            function = make(x, y)
            mask = select(x, y)
            start = previous if continuation and previous is not None else function.initialize(x[mask], y[mask],
                                                                                                 fixed, bounds)
            fit = nonlinear_fit(function, x[mask], y[mask], start, fixed=fixed, bounds=bounds, iterations=iterations,
                                tolerance=tolerance, confidence=confidence, scale_error=scale_error)
            if not fit.converged and continuation:  # (from its own starting values, once)
                fresh = nonlinear_fit(function, x[mask], y[mask], function.initialize(x[mask], y[mask], fixed, bounds),
                                      fixed=fixed, bounds=bounds, iterations=iterations, tolerance=tolerance,
                                      confidence=confidence, scale_error=scale_error)
                fit = fresh if fresh.rss < fit.rss else fit
            out.append(fit)
            previous = fit.values if fit.converged else previous
        except ValueError as exc:
            out.append(str(exc))
    return out


# ------------------------------------------------------------------ several curves
STARTS = {"initialize": "Found from each curve (Initialize)", "recipe": "The values of the fit window",
          "previous": "The previous curve's result (continuation)"}
SEQUENCES = {"converge": "Fit until converged", "best": "Best fit (ranges, starting values, background)"}
RANGES = {"recipe": "The range of the fit window", "gap": "± k·Δ about each curve's gap"}


@dataclasses.dataclass(frozen=True)
class FitKind:
    """What fitting several curves (:func:`fit_curves`) needs of a kind of spectroscopic fit — a superconducting gap,
    a Kondo resonance: ``make(setup, x, y)`` its function; ``estimate(x, y)`` the (centre, half width) of its feature
    from the shape of a curve (Δ of a gap, HWHM of a resonance: the ranges ± k·…); ``fitted(function, values, fixed,
    x, y, estimate)`` those of a fit; ``best`` its best fit (:func:`best_fit`'s arguments)."""

    make: Callable
    estimate: Callable
    fitted: Callable
    best: Callable


def _gap_estimate(x, y) -> tuple[float, float]:
    found = estimate_gap(x, y)
    return found["centre"], found["delta"]


def _gap_fitted(function: FitFunction, values, fixed: dict, _x, _y, estimate: tuple[float, float]
                ) -> tuple[float, float]:
    """The centre (V0 when fitted, else the coherence peaks') and the first gap of a fit."""
    names = function.names
    centre = float(values[names.index("V0")]) if "V0" in names and "V0" not in fixed else estimate[0]
    return centre, _main_gap(function, values) or estimate[1]


GAP_KIND = FitKind(gap_function, _gap_estimate, _gap_fitted, best_fit)


@dataclasses.dataclass
class GapRecipe:
    """How a gap fit is made — the settings of a Superconducting gap fit window — to make it again on other curves
    (:func:`fit_curves`): the setup, the range fitted and the one left out, the parameters' values, those fixed and
    the bounds (by name), the weighting, the fit control and the best fit's settings.  :attr:`fitting`: the kind of
    fit (a Kondo fit's recipe: :class:`.kondo.KondoRecipe`)."""

    fitting: ClassVar[FitKind] = GAP_KIND
    setup: GapSetup
    low: float
    high: float
    exclude: tuple | None = None
    values: dict = dataclasses.field(default_factory=dict)   # name -> value
    fixed: dict = dataclasses.field(default_factory=dict)    # name -> value of the fixed parameters
    bounds: dict = dataclasses.field(default_factory=dict)   # name -> Bound
    statistical: bool = False                                 # errors as weight: w = 1/|y|
    iterations: int = 400
    tolerance: float = 1e-9
    confidence: float = 0.95
    scale_error: bool = True
    half_widths: tuple = (2.0, 3.0, 4.0, 6.0, 8.0)
    whole: bool = True
    starts: int = 6
    choose_background: bool = True
    criterion: str = "noise"


@dataclasses.dataclass
class CurveResult:
    """The fit of one curve by :func:`fit_curves` (``fit`` None: it failed, ``message`` says why)."""

    name: str
    fit: NonlinearFit | None = None
    low: float = math.nan
    high: float = math.nan
    background: str = ""
    noise_ratio: float = math.nan   # reduced χ² / σ² of the points
    message: str = ""


def fit_curves(recipe: GapRecipe, curves: list[tuple[str, np.ndarray, np.ndarray]], start: str = "initialize",
               sequence: str = "converge", ranges: str = "recipe", k: float = 4.0,
               progress: Callable[[int, int, str], bool] | None = None) -> list[CurveResult]:
    """Every curve (name, x, y) fitted by the same sequence: the starting values (``start``: :data:`STARTS` — found
    from the curve, the recipe's values, or the previous curve's result when it converged), the range (``ranges``:
    :data:`RANGES` — the recipe's, or ±``k``·Δ about each curve's gap), then Fit until converged (from other
    starting values than the curve's own and not converged: once more from those, the better kept) or the best fit
    (``sequence``: :data:`SEQUENCES`).  ``progress(done, total, name)``: False stops (the curves fitted so far
    returned).  The kind of fit — a gap, a Kondo resonance (Δ: its HWHM) — is the recipe's
    (:attr:`GapRecipe.fitting`)."""
    if recipe.setup.background == "curve":
        raise ValueError("The background “another curve” belongs to the fit window's curve: choose another background")
    results: list[CurveResult] = []
    previous: dict[str, float] | None = None
    for index, (name, x, y) in enumerate(curves):
        if progress is not None and progress(index, len(curves), name) is False:
            break
        try:
            result = _fit_curve(recipe, name, x, y, start, sequence, ranges, k, previous)
        except (ValueError, np.linalg.LinAlgError) as exc:
            result = CurveResult(name, message=str(exc))
        results.append(result)
        if result.fit is not None and result.fit.converged:
            previous = dict(zip(result.fit.function.names, result.fit.values))
    if progress is not None:
        progress(len(results), len(curves), "")
    return results


def _fit_curve(recipe: GapRecipe, name: str, x, y, start: str, sequence: str, ranges: str, k: float,
               previous: dict[str, float] | None) -> CurveResult:
    from .fitting import fit_mask, fit_weights

    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    keep = np.isfinite(x) & np.isfinite(y)
    order = np.argsort(x[keep], kind="stable")
    x, y = x[keep][order], y[keep][order]
    if x.size < 5:
        raise ValueError("Too few points")
    setup, kind = recipe.setup, recipe.fitting
    function = kind.make(setup, x, y)
    names = function.names

    def bounds_of(f: FitFunction) -> list[Bound]:
        return [recipe.bounds.get(n, b) for n, b in zip(f.names, f.default_bounds())]

    fixed = {names.index(n): float(v) for n, v in recipe.fixed.items() if n in names}
    bounds = bounds_of(function)
    weights = fit_weights("statistical", y) if recipe.statistical else None
    if ranges == "gap":  # (± k·Δ about the gap, ± k·HWHM about a resonance)
        estimate = kind.estimate(x, y)
        low = max(estimate[0] - k * estimate[1], float(x[0]))
        high = min(estimate[0] + k * estimate[1], float(x[-1]))
    else:
        low, high = recipe.low, recipe.high
    mask = fit_mask(x, y, low, high, recipe.exclude, weights)
    if mask.sum() < len(names) - len(fixed) + 2:
        raise ValueError(f"Too few points in the range ({int(mask.sum())})")
    found = function.initialize(x[mask], y[mask], fixed, bounds)
    by_name = recipe.values if start == "recipe" else previous if start == "previous" else None
    values = found.copy()
    if by_name:
        for j, n in enumerate(names):
            value = by_name.get(n)
            if value is not None and math.isfinite(value) and j not in fixed:
                values[j] = value
    weights_in = None if weights is None else weights[mask]
    if sequence == "best":
        best = kind.best(lambda background: kind.make(dataclasses.replace(setup, background=background), x, y),
                         setup.background, x, y, values, recipe.fixed, bounds_of, weights=weights,
                         exclude=recipe.exclude, half_widths=recipe.half_widths, whole=recipe.whole,
                         starts=recipe.starts, choose_background=recipe.choose_background, criterion=recipe.criterion,
                         iterations=recipe.iterations, tolerance=recipe.tolerance, confidence=recipe.confidence,
                         scale_error=recipe.scale_error)
        fit, low, high, background = best.fit, best.low, best.high, best.background
    else:
        options = dict(fixed=fixed, bounds=bounds, iterations=recipe.iterations, tolerance=recipe.tolerance,
                       confidence=recipe.confidence, scale_error=recipe.scale_error)
        fit = nonlinear_fit(function, x[mask], y[mask], values, weights=weights_in, **options)
        if not fit.converged and by_name:  # (from the curve's own starting values, once)
            fresh = nonlinear_fit(function, x[mask], y[mask], found, weights=weights_in, **options)
            fit = fresh if fresh.rss < fit.rss or (fresh.converged and not fit.converged) else fit
        if ranges == "gap":  # (± k·Δ of the gap fitted, not of the coherence peaks' estimate: once more)
            centre, delta = kind.fitted(function, fit.values, recipe.fixed, x, y, estimate)
            if delta and abs(delta - estimate[1]) > 0.05 * delta:
                low = max(centre - k * delta, float(x[0]))
                high = min(centre + k * delta, float(x[-1]))
                mask = fit_mask(x, y, low, high, recipe.exclude, weights)
                again = nonlinear_fit(function, x[mask], y[mask], fit.values,
                                      weights=None if weights is None else weights[mask], **options)
                fit = again if again.converged or not fit.converged else fit
        background = setup.background
    noise = noise_level(fit.y[np.argsort(fit.x, kind="stable")])
    ratio = fit.reduced_chi2 / noise ** 2 if noise > 0 and not fit.weighted else math.nan
    return CurveResult(name, fit, float(low), float(high), background, ratio, fit.message)
