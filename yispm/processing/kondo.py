# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Kondo resonance fits of tunneling spectra (Advanced process ▸ Kondo resonance ▸ Kondo fit), no GUI code.

A magnetic impurity (an adatom, a molecule) screened by the conduction electrons gives a resonance at the Fermi level,
the Kondo resonance, seen in dI/dV as a peak, a dip or an asymmetric (Fano) feature.  The measured conductance is
modelled as

    G(V) = B(V) + A·[R ⊗ thermal ⊗ lock-in](V)

* R: the line shape of a model of :data:`KONDO_MODELS` — a Lorentzian, the Fano line shape (the tunnelling into the
  resonance interfering with the tunnelling into the substrate), the Frota function (the shape of the Kondo resonance
  of the numerical renormalisation group, with a Fano phase), and both split in two by a magnetic field (Zeeman) —,
  written so that it vanishes far from the resonance: B is the conductance without the resonance, A its amplitude;
* thermal: −∂f/∂E (FWHM 3.5 kT) of a normal-metal tip; lock-in: the semicircle of a sinusoidal modulation of peak
  amplitude a (= √2·V_rms) (:func:`.gap.thermal_kernel`, :func:`.gap.lockin_kernel`);
* B(V): none (the background already subtracted), a constant, linear, quadratic or cubic polynomial, or another curve
  (e.g. measured on the bare substrate) times a factor.

The line shapes are averaged over the cells of the energy grid exactly (their antiderivatives are known), so a
resonance narrower than the grid step is integrated correctly.  The broadened line shape (A = 1) is kept from one
evaluation to the next: the derivatives with respect to A and to the background cost nothing.

The derived parameters give the half width at half maximum (HWHM) of the resonance and the Kondo temperature, in the
conventions of the literature: kB·T_K = HWHM (the width at T = 0); the Fermi-liquid width at the temperature T,
FWHM = √((α·kB·T)² + (2·kB·T_K)²) with α = 2π (Nagaoka et al. 2002, Otte et al. 2008); and, for the Frota line shape,
HWHM(T) = Δ_K·√(a + b·√(1 + (π·kB·T/Δ_K)²) + c·(π·kB·T/Δ_K)²), Δ_K = 1.542·kB·T_K (Jacob 2023).

:func:`kondo_function` makes a :class:`.nonlinear.FitFunction` of a :class:`KondoSetup`; :func:`best_fit` searches the
fitted range (± k·HWHM about the resonance), the starting values and the background for the best goodness of fit.
:class:`KondoRecipe` (the settings of a Kondo fit window) fits several curves the same way (:func:`.gap.fit_curves`:
Advanced process ▸ Kondo resonance ▸ Multiple curve fit — e.g. the width against the temperature or the field).
"""

from __future__ import annotations

import dataclasses
import itertools
import math
from typing import Callable, ClassVar

import numpy as np

from . import gap
from .gap import K_B, THERMAL_FWHM, BestFit, convolve, lockin_kernel, thermal_kernel
from .nonlinear import FitFunction, Parameter

BACKGROUNDS = {"none": "None (background already subtracted)", "constant": "Constant", "linear": "Linear",
               "quadratic": "Quadratic", "cubic": "Cubic", "curve": "Another curve (e.g. the bare substrate)"}
POLYNOMIALS = gap.POLYNOMIALS
FROTA_HWHM = math.sqrt(3 + math.sqrt(12))  # the HWHM of the Frota function (φ = 0), in Γ_F: 2.542
# Jacob, Phys. Rev. B 108, L161109 (2023): HWHM(T) = Δ_K·√(a + b·√(1 + (τ/Δ_K)²) + c·(τ/Δ_K)²), τ = π·kB·T
JACOB = (1 + math.sqrt(3), 2 + math.sqrt(3), math.sqrt(3) / 2)
WILSON = 1.542  # Δ_K = 1.542·kB·T_K (T_K: Wilson's definition)
FERMI_LIQUID_ALPHA = 2 * math.pi  # FWHM = √((α·kB·T)² + (2·kB·T_K)²): α = 2π in theory (≈ 5.4 measured)


# ------------------------------------------------------------------ line shapes
# Each line shape R(u) of u = E − E_K (u, the width w and the shape parameter s) with an antiderivative P(u): the cells
# of the grid averaged exactly as (P(u + h/2) − P(u − h/2))/h.
def lorentz(u, w, _s=0.0):
    return 1.0 / (1.0 + (u / w) ** 2)


def lorentz_primitive(u, w, _s=0.0):
    return w * np.arctan(u / w)


def fano(u, w, q):
    """(q + ε)²/(1 + ε²) − 1, ε = u/w: −1 … q² (0 far from the resonance)."""
    e = u / w
    return (q * q - 1.0 + 2.0 * q * e) / (1.0 + e * e)


def fano_primitive(u, w, q):
    e = u / w
    return w * ((q * q - 1.0) * np.arctan(e) + q * np.log1p(e * e))


def frota(u, w, phi):
    """Re[e^{iφ}·√(iΓ_F/(u + iΓ_F))] (1 at the resonance for φ = 0)."""
    return (np.exp(1j * phi) * np.sqrt(1j * w / (u + 1j * w))).real


def frota_primitive(u, w, phi):
    # √(iΓ_F)·√(u + iΓ_F) is continuous along the real axis (u + iΓ_F in the upper half plane)
    return (2.0 * np.exp(1j * phi) * np.sqrt(1j * w) * np.sqrt(u + 1j * w)).real


@dataclasses.dataclass(frozen=True)
class KondoModelSpec:
    """A line shape of the resonance: its parameters — the position E_K and the width first, the amplitude A last —,
    ``shape(u, p)`` and ``primitive(u, p)`` of u = E − E_K (p: its parameters), the half width at half maximum of the
    resonance (``hwhm(p)``), the shape parameter's values tried for the starting values, and the splitting's."""

    key: str
    name: str
    category: str
    description: str
    formula: str
    parameters: tuple[Parameter, ...]
    shape: Callable[[np.ndarray, np.ndarray], np.ndarray]
    primitive: Callable[[np.ndarray, np.ndarray], np.ndarray]
    hwhm: Callable[[np.ndarray], float]
    shapes: tuple = (0.0,)          # starting values of the shape parameter (q, φ) tried
    split: bool = False             # two resonances ΔZ apart (a magnetic field)
    frota: bool = False             # the Frota line shape (its Kondo temperature after Jacob)
    reference: str = ""
    latex: str = ""                 # the line shape as printed (LaTeX math; lines: "\n")


def _position() -> Parameter:
    return Parameter("E_K", "position of the resonance", "E")


def _width(name: str = "Γ", meaning: str = "half width at half maximum (HWHM) of the resonance") -> Parameter:
    return Parameter(name, meaning, "E", lower=0.0, strict=True)


def _amplitude(signed: bool) -> Parameter:
    return Parameter("A", "amplitude of the resonance" + (" (< 0: a dip)" if signed else ""), "y",
                     lower=None if signed else 0.0, strict=False)


_Q = Parameter("q", "Fano asymmetry factor (|q| ≫ 1: a peak, q = 0: a dip, ±1: antisymmetric)", "")
_PHI = Parameter("φ", "Fano phase (rad; 0: a peak, ±π/2: antisymmetric, π: a dip)", "")
_SPLIT = Parameter("ΔZ", "splitting of the two resonances (Zeeman energy)", "E", lower=0.0, strict=False)
_FANO_SHAPES = (-4.0, -2.0, -1.0, -0.5, -0.2, 0.0, 0.2, 0.5, 1.0, 2.0, 4.0, 20.0)
_PHASE_SHAPES = tuple(np.linspace(-math.pi, math.pi, 12, endpoint=False) + math.pi / 12)


def _split(function: Callable) -> Callable:
    """The line shape ``function(u, w, s)`` as two of half the weight, ΔZ apart: p = (E_K, w, s, ΔZ, A)."""
    def split(u, p):
        half = 0.5 * p[3]
        return 0.5 * (function(u - half, p[1], p[2]) + function(u + half, p[1], p[2]))
    return split


_FANO_REFERENCE = ("Fano, Phys. Rev. 124, 1866 (1961); Madhavan et al., Science 280, 567 (1998); Li et al., Phys. Rev. "
                   "Lett. 80, 2893 (1998); Újsághy et al., Phys. Rev. Lett. 85, 2557 (2000)")
_FROTA_REFERENCE = ("Frota, Phys. Rev. B 45, 1096 (1992); Prüser et al., Nat. Phys. 7, 203 (2011); Gruber, Weismann & "
                    "Berndt, J. Phys.: Condens. Matter 30, 424001 (2018); Jacob, Phys. Rev. B 108, L161109 (2023)")
_ZEEMAN_REFERENCE = ("Costi, Phys. Rev. Lett. 85, 1504 (2000); Otte et al., Nat. Phys. 4, 847 (2008); Zhang et al., "
                     "Nat. Commun. 4, 2110 (2013)")
SINGLE, ZEEMAN = "Single resonance", "Magnetic field (Zeeman split)"
KONDO_MODELS: dict[str, KondoModelSpec] = {spec.key: spec for spec in (
    KondoModelSpec("lorentz", "Lorentzian", SINGLE,
                   "A symmetric peak (or a dip, A < 0): the resonance alone, without interference with the substrate "
                   "(the Fano line shape for |q| → ∞)",
                   "R(E) = 1/(1 + ε²),  ε = (E − E_K)/Γ",
                   (_position(), _width(), _amplitude(signed=True)),
                   lambda u, p: lorentz(u, p[1]), lambda u, p: lorentz_primitive(u, p[1]), lambda p: p[1],
                   reference="Ternes, Heinrich & Schneider, J. Phys.: Condens. Matter 21, 053001 (2009)",
                   latex=r"R(E) = \dfrac{1}{1 + \varepsilon^{2}},\qquad \varepsilon = \dfrac{E - E_{K}}{\Gamma}"),
    KondoModelSpec("fano", "Fano", SINGLE,
                   "The tunnelling into the Kondo resonance interfering with the tunnelling into the substrate: a peak "
                   "(|q| ≫ 1), a dip (q = 0) or an asymmetric shape (q ≈ ±1); Γ is the half width of the resonance",
                   "R(E) = (q + ε)²/(1 + ε²) − 1,  ε = (E − E_K)/Γ",
                   (_position(), _width(), _Q, _amplitude(signed=False)),
                   lambda u, p: fano(u, p[1], p[2]), lambda u, p: fano_primitive(u, p[1], p[2]), lambda p: p[1],
                   shapes=_FANO_SHAPES, reference=_FANO_REFERENCE,
                   latex=r"R(E) = \dfrac{\left(q + \varepsilon\right)^{2}}{1 + \varepsilon^{2}} - 1,\qquad "
                         r"\varepsilon = \dfrac{E - E_{K}}{\Gamma}"),
    KondoModelSpec("frota", "Frota (Fano–Frota)", SINGLE,
                   "The shape of the Kondo resonance of the numerical renormalisation group — tails slower than a "
                   "Lorentzian's —, with a Fano phase φ for the interference (0: a peak, ±π/2: antisymmetric, π: a "
                   "dip); its half width is 2.542·Γ_F.  The line shape of choice for a Kondo resonance measured with a "
                   "small modulation",
                   "R(E) = Re[e^(iφ)·√(iΓ_F/(E − E_K + iΓ_F))]",
                   (_position(), _width("Γ_F", "Frota width (HWHM = 2.542·Γ_F)"), _PHI, _amplitude(signed=False)),
                   lambda u, p: frota(u, p[1], p[2]), lambda u, p: frota_primitive(u, p[1], p[2]),
                   lambda p: FROTA_HWHM * p[1], shapes=_PHASE_SHAPES, frota=True, reference=_FROTA_REFERENCE,
                   latex=r"R(E) = \mathrm{Re}\left[e^{i\varphi}\sqrt{\dfrac{i\Gamma_{F}}{E - E_{K} + i\Gamma_{F}}}"
                         r"\right]"),
    KondoModelSpec("fano_split", "Fano, split", ZEEMAN,
                   "The Kondo resonance split by a magnetic field: two Fano resonances of the same width and q, ΔZ "
                   "apart about E_K (the Zeeman energy)",
                   "R(E) = ½[F(E − ΔZ/2) + F(E + ΔZ/2)],  F: the Fano line shape",
                   (_position(), _width(), _Q, _SPLIT, _amplitude(signed=False)),
                   _split(fano), _split(fano_primitive), lambda p: p[1], shapes=_FANO_SHAPES, split=True,
                   reference=_ZEEMAN_REFERENCE,
                   latex=r"R(E) = \dfrac{1}{2}\left[F\left(E - \dfrac{\Delta_{Z}}{2}\right) + F\left(E + "
                         r"\dfrac{\Delta_{Z}}{2}\right)\right]" "\n"
                         r"F(E) = \dfrac{\left(q + \varepsilon\right)^{2}}{1 + \varepsilon^{2}} - 1,\qquad "
                         r"\varepsilon = \dfrac{E - E_{K}}{\Gamma}"),
    KondoModelSpec("frota_split", "Frota, split", ZEEMAN,
                   "The Kondo resonance split by a magnetic field: two Frota resonances of the same width and phase, "
                   "ΔZ apart about E_K (the Zeeman energy)",
                   "R(E) = ½[F(E − ΔZ/2) + F(E + ΔZ/2)],  F: the Frota line shape",
                   (_position(), _width("Γ_F", "Frota width (HWHM = 2.542·Γ_F)"), _PHI, _SPLIT,
                    _amplitude(signed=False)),
                   _split(frota), _split(frota_primitive), lambda p: FROTA_HWHM * p[1], shapes=_PHASE_SHAPES,
                   split=True, frota=True, reference=_ZEEMAN_REFERENCE + "; " + _FROTA_REFERENCE.split("; ")[0],
                   latex=r"R(E) = \dfrac{1}{2}\left[F\left(E - \dfrac{\Delta_{Z}}{2}\right) + F\left(E + "
                         r"\dfrac{\Delta_{Z}}{2}\right)\right]" "\n"
                         r"F(E) = \mathrm{Re}\left[e^{i\varphi}\sqrt{\dfrac{i\Gamma_{F}}{E - E_{K} + i\Gamma_{F}}}"
                         r"\right]"),
)}
CATEGORIES = list(dict.fromkeys(spec.category for spec in KONDO_MODELS.values()))


# ------------------------------------------------------------------ Kondo temperature
def kondo_temperature_fermi_liquid(hwhm: float, temperature: float, alpha: float = FERMI_LIQUID_ALPHA) -> float:
    """T_K (K) from the half width ``hwhm`` (eV) of the resonance measured at ``temperature`` (K), by the Fermi-liquid
    width FWHM = √((α·kB·T)² + (2·kB·T_K)²); NaN if the resonance is narrower than its thermal width."""
    square = hwhm * hwhm - (alpha * K_B * max(temperature, 0.0) / 2) ** 2
    return math.sqrt(square) / K_B if square > 0 else math.nan


def jacob_hwhm(delta: float, temperature: float) -> float:
    """The half width (eV) of the Kondo peak of Frota width Δ_K (eV, at T = 0) at ``temperature`` (K) (Jacob 2023)."""
    a, b, c = JACOB
    tau = math.pi * K_B * max(temperature, 0.0)
    return math.sqrt(a * delta * delta + b * delta * math.hypot(delta, tau) + c * tau * tau)


def kondo_temperature_jacob(hwhm: float, temperature: float) -> float:
    """T_K (K, Wilson's definition) from the half width ``hwhm`` (eV) of a Frota resonance measured at
    ``temperature`` (K): Δ_K solving :func:`jacob_hwhm`, T_K = Δ_K/(1.542·kB); NaN if the resonance is narrower than its
    width at T_K = 0 (√c·π·kB·T)."""
    if not (hwhm > 0 and math.isfinite(hwhm)) or jacob_hwhm(0.0, temperature) >= hwhm:
        return math.nan
    from scipy.optimize import brentq

    delta = brentq(lambda d: jacob_hwhm(d, temperature) - hwhm, 0.0, hwhm / FROTA_HWHM * (1 + 1e-12),
                   xtol=1e-15 * hwhm, rtol=1e-12)
    return delta / (WILSON * K_B)


# ------------------------------------------------------------------------ the setup
@dataclasses.dataclass
class KondoSetup:
    """What is fitted: the model, the broadenings, the background (see the module's description).  The temperature
    and modulation are the starting (or fixed) values of their parameters."""

    model: str = "fano"
    temperature: float = 4.2            # K
    fit_temperature: bool = False
    lockin: bool = False                # the lock-in's modulation broadening
    modulation: float = 1e-4            # its amplitude (V)
    modulation_rms: bool = True         # given as rms (else zero-to-peak)
    fit_modulation: bool = False
    background: str = "linear"          # a key of BACKGROUNDS
    substrate_curve: tuple | None = None  # (x, y) of the curve of the background "curve"
    fine: bool = False                  # a finer grid (a quarter of the point spacing instead of a half)
    energy_factor: float = 1.0          # eV per unit of the bias (V: 1, mV: 1e-3)


# ------------------------------------------------------------------ starting values
def estimate_resonance(x, y) -> dict:
    """An estimate of the resonance from the shape of the spectrum: the background (a straight line through the outer
    points), the strongest feature above or below it (its position: the centre; its height, < 0 for a dip) and its
    half width at half height."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    keep = np.isfinite(x) & np.isfinite(y)
    order = np.argsort(x[keep], kind="stable")
    x, y = x[keep][order], y[keep][order]
    n = x.size
    span = float(x[-1] - x[0]) if n > 1 else 1.0
    if n < 5 or span <= 0:
        return {"centre": float(np.mean(x)) if n else 0.0, "hwhm": span / 10 or 1e-3, "height": 0.0, "slope": 0.0,
                "intercept": float(np.mean(y)) if n else 0.0}
    s = gap._smooth(y, max(1, n // 60))
    edge = max(3, n // 8)
    outer = np.r_[0:edge, n - edge:n]
    slope, intercept = np.polyfit(x[outer], s[outer], 1)
    r = s - (intercept + slope * x)
    inner = (x > x[0] + 0.1 * span) & (x < x[-1] - 0.1 * span)
    if inner.sum() < 3:
        inner = np.ones(n, dtype=bool)
    k = int(np.argmax(np.where(inner, np.abs(r), -np.inf)))
    height = float(r[k])
    above = np.sign(height) * r >= abs(height) / 2  # (the points above half the height)
    left, right = k, k
    while left > 0 and above[left - 1]:
        left -= 1
    while right < n - 1 and above[right + 1]:
        right += 1
    widths = [float(x[right] - x[k])] if right < n - 1 else []
    widths += [float(x[k] - x[left])] if left > 0 else []
    hwhm = float(np.mean(widths)) if widths and max(widths) > 0 else span / 20
    return {"centre": float(x[k]), "hwhm": max(hwhm, span / max(n, 2)), "height": height, "slope": float(slope),
            "intercept": float(intercept)}


# ------------------------------------------------------------------------ the model
class KondoModel:
    """The conductance G(V) of a :class:`KondoSetup` (see the module's description), as a function of the bias and of
    the parameters (laid out by :func:`kondo_function`)."""

    def __init__(self, spec: KondoModelSpec, setup: KondoSetup, index: dict[str, int], step: float,
                 background: Callable[[np.ndarray, np.ndarray], np.ndarray]):
        self.spec, self.setup, self.index = spec, setup, index
        self.step = float(step)
        self.background = background
        self.model_slice = slice(0, len(spec.parameters))
        self.core_indices = [k for name, k in index.items() if name != "A" and not name.startswith("bg:")]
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

    def bare(self, E, v) -> np.ndarray:
        """The line shape R (A = 1) without broadening at the energies E."""
        p = np.asarray(v, dtype=float)[self.model_slice]
        return self.spec.shape(np.asarray(E, dtype=float) - p[0], p)

    def core(self, low: float, high: float, v) -> tuple[np.ndarray, np.ndarray]:
        """(E, the broadened line shape, A = 1) on the grid covering ``low`` … ``high``."""
        h = self.step
        kT, a = self.kT(v), self.amplitude(v)
        margin = 20 * kT + 1.5 * a + 8 * h
        first, last = int(math.floor((low - margin) / h)), int(math.ceil((high + margin) / h))
        key = (first, last, tuple(float(v[k]) for k in self.core_indices))
        for cached_key, value in self._cache:
            if cached_key == key:
                return value
        p = np.asarray(v, dtype=float)[self.model_slice]
        E = np.arange(first, last + 1) * h
        u = E - p[0]
        shape = (self.spec.primitive(u + h / 2, p) - self.spec.primitive(u - h / 2, p)) / h
        shape = convolve(shape, thermal_kernel(kT, h))
        if a > 0:
            shape = convolve(shape, lockin_kernel(a, h))
        self._cache = [(key, (E, shape))] + self._cache[:1]
        return E, shape

    def resonance(self, x, v) -> np.ndarray:
        """The broadened line shape (A = 1) at the biases x."""
        x = np.asarray(x, dtype=float)
        finite = x[np.isfinite(x)]
        if not finite.size:
            return np.full(x.shape, np.nan)
        E, shape = self.core(float(finite.min()), float(finite.max()), v)
        return np.interp(x, E, shape)

    def __call__(self, x, v) -> np.ndarray:
        x = np.asarray(x, dtype=float)
        return self.background(x, v) + float(v[self.index["A"]]) * self.resonance(x, v)


def _grid_step(x: np.ndarray, hwhm: float, fine: bool) -> float:
    """Half (fine: a quarter) of the points' spacing, at most a tenth of the resonance's half width, so that the grid
    stays below ~60 000 cells."""
    spacing = float(np.median(np.diff(np.unique(x)))) if x.size > 1 else hwhm / 10
    step = spacing / (4 if fine else 2)
    if hwhm > 0:
        step = min(step, hwhm / 10)
    extent = 2 * float(np.max(np.abs(x))) if x.size else 1.0
    return max(step, extent / 60_000)


def _background(setup: KondoSetup):
    """(B(x, v), its parameters) of the setup's background (see :data:`BACKGROUNDS`): added to the resonance."""
    kind = setup.background
    if kind in POLYNOMIALS:
        names = [("G0", "conductance without the resonance", "y"), ("G1", "linear term", "y/x"),
                 ("G2", "quadratic term", "y/x2"), ("G3", "cubic term", "y/x3")][:POLYNOMIALS[kind] + 1]
        params = [Parameter(name, meaning, kind_) for name, meaning, kind_ in names]
        count = len(params)

        def background(bx, v):
            return np.polynomial.polynomial.polyval(bx, v[-count:])
        return background, params
    if kind == "curve":
        if setup.substrate_curve is None:
            raise ValueError("Choose the curve of the background (Background)")
        cx, cy = (np.asarray(a, dtype=float) for a in setup.substrate_curve)
        keep = np.isfinite(cx) & np.isfinite(cy)
        order = np.argsort(cx[keep])
        cx, cy = cx[keep][order], cy[keep][order]
        if cx.size < 2:
            raise ValueError("The curve of the background has too few points")

        def background(bx, v):
            return v[-1] * np.interp(np.asarray(bx, dtype=float), cx, cy)
        return background, [Parameter("s", "scale of the background curve", "", lower=0.0, strict=False)]
    return (lambda bx, v: np.zeros(np.shape(bx))), []


def kondo_function(setup: KondoSetup, x, y) -> FitFunction:
    """The :class:`.nonlinear.FitFunction` of ``setup`` for the curve (x, y) — the whole curve: its point spacing sets
    the grid.  Its parameters: those of the line shape (E_K, the width, q or φ, ΔZ, A), then T, Vmod (lock-in) and the
    background's."""
    spec = KONDO_MODELS[setup.model]
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    keep = np.isfinite(x) & np.isfinite(y)
    order = np.argsort(x[keep], kind="stable")
    x, y = x[keep][order], y[keep][order]
    estimate = estimate_resonance(x, y)
    params = list(spec.parameters)
    params.append(Parameter("T", "temperature (effective)", "K", lower=0.0, strict=False,
                            fixed=not setup.fit_temperature))
    if setup.lockin:
        params.append(Parameter("Vmod", f"lock-in modulation ({'rms' if setup.modulation_rms else 'peak'})", "x",
                                lower=0.0, strict=False, fixed=not setup.fit_modulation))
    background, bg_params = _background(setup)
    params += bg_params
    index = {p.name: k for k, p in enumerate(params)}
    for p in bg_params:  # (the background's parameters: kept apart from the model's)
        index[f"bg:{p.name}"] = index.pop(p.name)
    model = KondoModel(spec, setup, index, _grid_step(x, estimate["hwhm"], setup.fine), background)
    first_bg = len(params) - len(bg_params)

    def guess(gx, gy, fixed):
        values = np.zeros(len(params))
        values[index["T"]] = setup.temperature
        if "Vmod" in index:
            values[index["Vmod"]] = setup.modulation
        for k, value in fixed.items():
            values[k] = value
        return _start(model, params, first_bg, gx, gy, values, fixed)

    unit = 1e-3 / setup.energy_factor  # (the sample curve: HWHM = 1 meV)
    sample_values = np.zeros(len(params))
    sample_values[1] = unit / (FROTA_HWHM if spec.frota else 1.0)
    if len(spec.parameters) > 3:
        sample_values[2] = 0.4 if spec.frota else 1.5  # (a little asymmetric)
    if spec.split:
        sample_values[3] = 3 * unit
    sample_values[index["A"]] = 1.0
    sample_values[index["T"]] = 1.0
    if bg_params:
        sample_values[first_bg] = 1.0 if setup.background != "curve" else 0.0
    formula = (f"G(V) = B(V) + A·[R ⊗ thermal{' ⊗ lock-in' if setup.lockin else ''}](V),  {spec.formula}")
    return FitFunction(spec.name, spec.category, spec.description, formula, tuple(params), model, guess,
                       (-8 * unit, 8 * unit, tuple(sample_values)), _derived(spec, setup, index), latex=spec.latex)


def _start(model: KondoModel, params: list[Parameter], first_bg: int, x: np.ndarray, y: np.ndarray,
           values: np.ndarray, fixed: dict) -> np.ndarray:
    """Starting values: the resonance's position, width, shape (and splitting) tried about the estimate
    (:func:`estimate_resonance`) — split, the strongest feature either resonance of the pair or their middle —, A and
    the background's parameters solved for each by linear least squares (the model is linear in them); the best kept
    (A ≥ 0 where it is bounded so: the shape parameter then gives a dip)."""
    spec = model.spec
    e = estimate_resonance(x, y)
    centre, hwhm = e["centre"], e["hwhm"]
    to_width = 1.0 / FROTA_HWHM if spec.frota else 1.0
    if spec.split:  # (position, splitting) pairs
        places = [(centre + side * f * hwhm / 2, f * hwhm) for f in (1.0, 2.0, 3.0, 4.0) for side in (-1, 0, 1)]
    else:
        places = [(centre + d * hwhm, None) for d in (-1.0, -0.5, 0.0, 0.5, 1.0)]
    if 0 in fixed:
        places = [(values[0], split) for _position, split in places]
    if spec.split and 3 in fixed:
        places = [(position, values[3]) for position, _split in places]
    places = list(dict.fromkeys(places))
    widths = [values[1]] if 1 in fixed else [f * hwhm * to_width for f in (0.4, 0.7, 1.0, 1.5, 2.5)]
    shapes = [values[2]] if 2 in fixed else list(spec.shapes) if len(spec.parameters) > 3 else [None]
    a = model.index["A"]
    linear = [a] + list(range(first_bg, len(params)))
    free = [k for k in linear if k not in fixed]
    signed = params[a].lower is None
    best, best_rss = None, math.inf
    for (position, split), width, shape_value in itertools.product(places, widths, shapes):
        trial = values.copy()
        trial[0], trial[1] = position, width
        if shape_value is not None:
            trial[2] = shape_value
        if split is not None:
            trial[3] = split
        shape = model.resonance(x, trial)
        if not np.all(np.isfinite(shape)):
            continue
        columns = {a: shape}
        for k in range(first_bg, len(params)):  # (the background's columns: B with one parameter 1, the others 0)
            unit = np.zeros(len(params))
            unit[k] = 1.0
            columns[k] = model.background(x, unit)
        target = y - sum(values[k] * columns[k] for k in linear if k in fixed)
        if free:
            solved, *_ = np.linalg.lstsq(np.stack([columns[k] for k in free], axis=1), target, rcond=None)
            trial[free] = solved
        if not signed and trial[a] < 0 and a not in fixed:
            continue
        rss = float(np.sum((model(x, trial) - y) ** 2))
        if math.isfinite(rss) and rss < best_rss:
            best, best_rss = trial, rss
    if best is None:  # (no candidate with A ≥ 0: the estimate's)
        best = values.copy()
        best[0], best[1] = places[len(places) // 2][0], widths[len(widths) // 2]
        if shapes[0] is not None:
            best[2] = shapes[len(shapes) // 2]
        if spec.split:
            best[3] = places[len(places) // 2][1]
        best[a] = abs(e["height"]) if a not in fixed else values[a]
        if first_bg < len(params) and first_bg not in fixed:
            best[first_bg] = e["intercept"]
    return best


def _derived(spec: KondoModelSpec, setup: KondoSetup, index: dict[str, int]) -> tuple:
    """The half width and full width of the resonance, the Kondo temperature (kB·T_K = HWHM; Fermi liquid at T; Frota:
    Jacob), φ within −π … π, kT and the energy resolution."""
    count = len(spec.parameters)
    factor = setup.energy_factor
    t = index["T"]

    def hwhm(v):
        return spec.hwhm(v[:count])

    out = []
    if spec.frota:
        out.append(("HWHM (2.542·Γ_F)", "E", hwhm))
    out += [("FWHM", "E", lambda v: 2 * hwhm(v)),
            ("T_K (kB·T_K = HWHM)", "K", lambda v: hwhm(v) * factor / K_B),
            ("T_K (Fermi liquid, at T)", "K", lambda v: kondo_temperature_fermi_liquid(hwhm(v) * factor, v[t]))]
    if spec.frota:
        out.append(("T_K (Frota, Jacob, at T)", "K", lambda v: kondo_temperature_jacob(hwhm(v) * factor, v[t])))
        out.append(("φ (−π … π)", "", lambda v: math.remainder(v[2], 2 * math.pi)))
    out.append(("kB·T", "E", lambda v: K_B * v[t] / factor))
    if "Vmod" in index:
        m, rms = index["Vmod"], setup.modulation_rms
        out.append(("Resolution (FWHM)", "E", lambda v: math.hypot(THERMAL_FWHM * K_B * v[t] / factor,
                                                                    math.sqrt(3) * v[m] * (math.sqrt(2) if rms
                                                                                           else 1.0))))
    else:
        out.append(("Resolution (FWHM)", "E", lambda v: THERMAL_FWHM * K_B * v[t] / factor))
    return tuple(out)


# ------------------------------------------------------------------------ best fit
def resonance_scale(function: FitFunction, values, x, y) -> tuple[float, float]:
    """The position and half width of the resonance of ``values`` (from the spectrum where they are not usable)."""
    estimate = estimate_resonance(x, y)
    spec = function.model.spec
    p = np.asarray(values, dtype=float)[:len(spec.parameters)]
    centre = float(p[0]) if p.size and math.isfinite(p[0]) else estimate["centre"]
    with np.errstate(all="ignore"):
        hwhm = float(spec.hwhm(p)) if p.size > 1 else math.nan
    return centre, hwhm if math.isfinite(hwhm) and hwhm > 0 else estimate["hwhm"]


def _variation(function: FitFunction, hwhm: float) -> Callable:
    """Starting values varied about ``values`` (Best fit): the widths and the splitting ×0.6 … ×1.6 (log-uniform),
    the position by up to ±HWHM/2, q and φ by about ±0.5, the amplitude ×0.7 … ×1.4."""
    names = function.names

    def vary(values: np.ndarray, rng: np.random.Generator, fixed: dict) -> np.ndarray:
        trial = np.array(values, dtype=float)
        for k, name in enumerate(names):
            if k in fixed:
                continue
            if name in ("Γ", "Γ_F", "ΔZ"):
                trial[k] = (trial[k] or 0.5 * hwhm) * math.exp(rng.uniform(math.log(0.6), math.log(1.6)))
            elif name == "E_K":
                trial[k] += rng.uniform(-0.5, 0.5) * hwhm
            elif name in ("q", "φ"):
                trial[k] += rng.normal(0.0, 0.5 * (1 + abs(trial[k])) if name == "q" else 0.5)
            elif name == "A":
                trial[k] *= rng.uniform(0.7, 1.4)
        return trial
    return vary


def best_fit(make: Callable[[str], FitFunction], background: str, x, y, values, fixed_names: dict[str, float],
             bounds_of, weights=None, exclude: tuple | None = None, half_widths=(3.0, 5.0, 8.0, 12.0, 20.0),
             whole: bool = True, starts: int = 6, choose_background: bool = True, criterion: str = "noise",
             iterations: int = 400, tolerance: float = 1e-9, confidence: float = 0.95, scale_error: bool = True,
             progress: Callable[[int, int, str], bool] | None = None, seed: int = 0) -> BestFit:
    """The best fit of the curve (x, y) (:func:`.gap.best_fit`): the ranges ± k·HWHM about the resonance
    (``half_widths``), the starting values varied about the resonance's (:func:`_variation`), the background of
    lowest BIC."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    keep = np.isfinite(x) & np.isfinite(y)
    function = make(background)
    centre, hwhm = resonance_scale(function, values, x[keep], y[keep])
    return gap.best_fit(make, background, x, y, values, fixed_names, bounds_of, weights=weights, exclude=exclude,
                        half_widths=half_widths, whole=whole, starts=starts, choose_background=choose_background,
                        criterion=criterion, iterations=iterations, tolerance=tolerance, confidence=confidence,
                        scale_error=scale_error, progress=progress, seed=seed, centre=centre, scale=hwhm,
                        symbol="HWHM", vary=_variation(function, hwhm))


# ------------------------------------------------------------------ several curves
def _resonance_estimate(x, y) -> tuple[float, float]:
    found = estimate_resonance(x, y)
    return found["centre"], found["hwhm"]


def _resonance_fitted(function: FitFunction, values, _fixed: dict, x, y, _estimate) -> tuple[float, float]:
    """The position and half width (HWHM) of the resonance of a fit."""
    return resonance_scale(function, values, x, y)


KONDO_KIND = gap.FitKind(kondo_function, _resonance_estimate, _resonance_fitted, best_fit)


@dataclasses.dataclass
class KondoRecipe(gap.GapRecipe):
    """How a Kondo fit is made — the settings of a Kondo fit window — to make it again on other curves
    (:func:`.gap.fit_curves`; its ranges "± k·Δ" are ± k·HWHM about each curve's resonance)."""

    fitting: ClassVar[gap.FitKind] = KONDO_KIND
    setup: KondoSetup
    half_widths: tuple = (3.0, 5.0, 8.0, 12.0, 20.0)
