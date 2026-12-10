# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The tip–sample force from the frequency shift of FM-AFM (Advanced process ▸ Frequency shift deconvolution), no GUI
code.

The cantilever (resonance frequency f0, spring constant k) oscillates with the amplitude a (zero-to-peak); to first
order the interaction force F shifts its frequency by (Giessibl, Phys. Rev. B 56, 16010 (1997))

    Δf(z)/f0 = −(1/(π·a·k))·∫_{−1}^{1} F(z + a(1 + u))·u/√(1 − u²) du,

z the tip–sample distance of closest approach (the lower turning point; the oscillation's centre is at z + a).  With
Ω(z) = Δf(z)/f0 the force — and the interaction energy U (F = −dU/dz) — is recovered by one of :data:`METHODS`:

* **Sader–Jarvis** (any amplitude; Sader & Jarvis, Appl. Phys. Lett. 84, 1801 (2004)):
  F(z) = 2k ∫_z^∞ [(1 + √a/(8·√(π(t − z))))·Ω(t) − a^(3/2)/√(2(t − z))·dΩ/dt] dt,
  U(z) = 2k ∫_z^∞ Ω(t)·[(t − z) + (√a/4)·√((t − z)/π) + a^(3/2)/√(2(t − z))] dt;
  the integrable singularity at t = z is taken over the first interval with Ω and dΩ/dt constant (Sader's correction);
* **matrix method** (Giessibl, Appl. Phys. Lett. 78, 123 (2001); Welker, Illek & Giessibl, Beilstein J. Nanotechnol. 3,
  238 (2012)): the forward relation discretised — the force linear between the points, the integrals over the
  oscillation done exactly — gives Δf = W·F, solved for F (exact to first order, for any amplitude);
* **small amplitude** (a ≪ the decay length of the force; Albrecht et al., J. Appl. Phys. 69, 668 (1991)):
  k_ts = −dF/dz = 2k·Ω, F(z) = 2k ∫_z^∞ Ω(t) dt;
* **large amplitude** (a ≫ the decay length; Giessibl 1997; Dürig, Appl. Phys. Lett. 75, 433 (1999)):
  F(z) = −√2·k·a^(3/2) ∫_z^∞ (dΩ/dt)/√(t − z) dt.

The energy of the methods other than Sader–Jarvis is U(z) = ∫_z^∞ F(t) dt, the force gradient k_ts = −dF/dz.  The
integrals end at the far end of the curve, where Δf should have decayed to 0: the long-range part can be subtracted
(:data:`OFFSETS`) — the far end's value, a value typed, an **off-site curve** (the same Δf(Z) over the bare surface
beside the atom or molecule: the site-specific, short-range Δf remains; e.g. Ternes et al., Science 319, 1066 (2008);
Sweetman & Stannard, Beilstein J. Nanotechnol. 5, 386 (2014)), or a **power law** A/(z − z₀)ⁿ fitted to the far part
of the curve (the van der Waals background, extrapolated) — and the curve continued by an exponential fitted to its
far end.  The Δf of the force recovered (:func:`forward`) is compared with the one deconvolved.

Some force laws evade the measurement at some amplitudes (Sader, Hughes, Huber & Giessibl, Nat. Nanotechnol. 13, 1088
(2018)): :func:`inflection_test` applies their **inflection point test** to the force recovered (Sader, Rev. Sci.
Instrum. 2020, arXiv:2006.09537; Huber & Giessibl, J. Appl. Phys. 127, 184301 (2020)) — at each inflection point z_inf
(z from the closest approach) F is fitted locally by F₀ + F₁(z − z_inf) + F₃(z − z_inf)³/6, S = (z_inf²/4)·F₃/F₁;
S ≳ −1, or a negligible jump (L_inf·|F₁| ≪ max|F|, L_inf = √(−F₁/F₃)): valid for any amplitude; else the amplitudes
L_inf ≲ a ≲ z_inf/2 are forbidden (the force at z ≲ z_inf − 2a may be an artefact).  :func:`fit_force_law` fits a Morse
or a Lennard-Jones force (:mod:`.nonlinear`) to the force recovered: the well depth, the equilibrium distance and the
decay length.
"""

from __future__ import annotations

import dataclasses
import math
import re

import numpy as np

from ..core.compat import trapezoid

ELECTRON_VOLT = 1.602176634e-19  # J
# key -> (name, formula, reference)
METHODS: dict[str, tuple[str, str, str]] = {
    "sader_jarvis": ("Sader–Jarvis (any amplitude)",
                     "F(z) = 2k ∫_z^∞ [(1 + √a/(8√(π(t − z))))·Ω(t) − a^(3/2)/√(2(t − z))·dΩ/dt] dt\n"
                     "U(z) = 2k ∫_z^∞ Ω(t)·[(t − z) + (√a/4)·√((t − z)/π) + a^(3/2)/√(2(t − z))] dt",
                     "Sader & Jarvis, Appl. Phys. Lett. 84, 1801 (2004)"),
    "matrix": ("Matrix method (Giessibl)",
               "Δf_i = (f0/(π·a·k))·Σ_j W_ij·F_j,  W_ij = ∫_0^π φ_j(z_i + a(1 − cos θ))·cos θ dθ\n"
               "(φ_j: the force linear between the points) — solved for F",
               "Giessibl, Appl. Phys. Lett. 78, 123 (2001); Welker, Illek & Giessibl, Beilstein J. Nanotechnol. 3, "
               "238 (2012)"),
    "small": ("Small amplitude (a ≪ decay length)",
              "k_ts(z) = −dF/dz = 2k·Ω(z),  F(z) = 2k ∫_z^∞ Ω(t) dt",
              "Albrecht, Grütter, Horne & Rugar, J. Appl. Phys. 69, 668 (1991)"),
    "large": ("Large amplitude (a ≫ decay length)",
              "F(z) = −√2·k·a^(3/2) ∫_z^∞ (dΩ/dt)/√(t − z) dt",
              "Giessibl, Phys. Rev. B 56, 16010 (1997); Dürig, Appl. Phys. Lett. 75, 433 (1999)"),
}
# the formulas as printed (LaTeX math; lines: "\n")
LATEX = {
    "sader_jarvis": r"F(z) = 2k\int_{z}^{\infty}\left[\left(1 + \dfrac{a^{1/2}}{8\sqrt{\pi\left(t - z\right)}}\right)"
                    r"\Omega(t) - \dfrac{a^{3/2}}{\sqrt{2\left(t - z\right)}}\,\dfrac{d\Omega}{dt}\right]dt" "\n"
                    r"U(z) = 2k\int_{z}^{\infty}\Omega(t)\left[\left(t - z\right) + \dfrac{a^{1/2}}{4}"
                    r"\sqrt{\dfrac{t - z}{\pi}} + \dfrac{a^{3/2}}{\sqrt{2\left(t - z\right)}}\right]dt",
    "matrix": r"\Delta f_{i} = \dfrac{f_{0}}{\pi a k}\sum_{j} W_{ij}F_{j},\qquad W_{ij} = \int_{0}^{\pi}"
              r"\varphi_{j}\left(z_{i} + a\left(1 - \cos\theta\right)\right)\cos\theta\,d\theta",
    "small": r"k_{ts}(z) = -\dfrac{dF}{dz} = 2k\,\Omega(z),\qquad F(z) = 2k\int_{z}^{\infty}\Omega(t)\,dt",
    "large": r"F(z) = -\sqrt{2}\,k\,a^{3/2}\int_{z}^{\infty}\dfrac{d\Omega/dt}{\sqrt{t - z}}\,dt",
}
FORWARD_LATEX = (r"\dfrac{\Delta f(z)}{f_{0}} = \Omega(z) = -\dfrac{1}{\pi a k}\int_{-1}^{1}F\left(z + a\left(1 + u"
                 r"\right)\right)\dfrac{u}{\sqrt{1 - u^{2}}}\,du")
FAR_ENDS = {"auto": "Auto (where |Δf| is smaller)", "larger": "At larger Z", "smaller": "At smaller Z"}
REFERENCES = {"closest": "Closest approach (lower turning point)", "centre": "Centre of the oscillation (z − a)"}
OFFSETS = {"none": "None (Δf decays to 0 in the curve)", "far": "The far end's Δf (subtracted)",
           "value": "A value typed (subtracted)", "curve": "An off-site curve (subtracted)",
           "power": "A power law fitted to the far part (subtracted)"}
# Fit the force recovered (:func:`fit_force_law`): key -> (name, the function of .nonlinear, its potential)
FORCE_LAWS = {"none": ("None", "", ""), "morse": ("Morse", "MorseForce", "MorsePotential"),
              "lj": ("Lennard-Jones (12-6)", "LJForce", "LJPotential")}
NEGLIGIBLE_JUMP = 0.05  # the inflection point test: a jump L_inf·|F'| below this part of max|F| is negligible
TAILS = {"zero": "Δf = 0 beyond the curve", "exponential": "Exponential continuation (fitted to the far 20 %)"}
MAX_TAIL = 3            # the exponential continuation: at most this many times the curve (its span and its points)
MAX_MATRIX = 4000       # the matrix method: at most this many points (its matrix: n² values)


@dataclasses.dataclass
class DeconvolutionSettings:
    """How the force is recovered (see the module's description).  Frequencies in Hz, lengths in m."""

    method: str = "sader_jarvis"   # a key of METHODS
    f0: float = 25_000.0           # resonance frequency (Hz)
    k: float = 1800.0              # spring constant (N/m)
    amplitude: float = 50e-12      # oscillation amplitude a, zero-to-peak (m)
    far: str = "auto"              # FAR_ENDS: which end of the curve is far from the surface
    reference: str = "closest"     # REFERENCES: the Z of the curve
    offset: str = "none"           # OFFSETS
    offset_value: float = 0.0      # Hz (offset "value")
    tail: str = "zero"             # TAILS
    smooth: int = 0                # Savitzky–Golay smoothing of Δf over this many points (0: none)
    offsite: tuple | None = None   # offset "curve": (Z, Δf) of the off-site curve (Hz against m, the curve's Z)
    power_part: float = 0.5        # offset "power": the far part of the curve the power law is fitted to

    def checked(self) -> "DeconvolutionSettings":
        for value, known, what in ((self.method, METHODS, "method"), (self.far, FAR_ENDS, "far end"),
                                   (self.reference, REFERENCES, "Z reference"), (self.offset, OFFSETS, "offset"),
                                   (self.tail, TAILS, "continuation")):
            if value not in known:
                raise ValueError(f"Unknown {what} {value!r}")
        if not (self.f0 > 0 and self.k > 0):
            raise ValueError("Give the resonance frequency f0 and the spring constant k (both > 0)")
        if self.method != "small" and not self.amplitude > 0:
            raise ValueError("Give the oscillation amplitude a (> 0)")
        if self.offset == "curve" and self.offsite is None:
            raise ValueError("Choose the off-site curve: the same Δf(Z) measured over the bare surface beside the site")
        if self.offset == "power" and not 0.1 <= self.power_part <= 0.9:
            raise ValueError("The power law is fitted to 10 … 90 % of the curve")
        return self


@dataclasses.dataclass
class ForceResult:
    """The force recovered: on the distances ``z`` (closest approach, in the curve's Z coordinate, the curve's order),
    the force (N), energy (J) and force gradient k_ts (N/m); the Δf deconvolved (after offset and smoothing) and the
    Δf of the force (:func:`forward`), the relative misfit between them, notes; ``sign``: the distance from the surface
    is sign·z; ``background``: the long-range Δf subtracted (an off-site curve, a power law; None for the others)."""

    z: np.ndarray
    force: np.ndarray
    energy: np.ndarray
    gradient: np.ndarray
    df: np.ndarray
    df_check: np.ndarray
    misfit: float
    notes: list[str]
    sign: float = 1.0
    background: np.ndarray | None = None

    def distance(self) -> np.ndarray:
        """The distance from the surface of each point (ascending with z when sign > 0)."""
        return self.sign * self.z


# ------------------------------------------------------------------ the curve prepared
def _distance(z: np.ndarray, df: np.ndarray, far: str) -> float:
    """+1 if the far end is at larger Z (distance s = z), −1 otherwise (s = −z)."""
    if far == "larger":
        return 1.0
    if far == "smaller":
        return -1.0
    order = np.argsort(z)
    tenth = max(3, z.size // 10)
    low, high = np.abs(df[order[:tenth]]).mean(), np.abs(df[order[-tenth:]]).mean()
    return 1.0 if high <= low else -1.0


def _offsite(settings: DeconvolutionSettings) -> tuple[np.ndarray, np.ndarray]:
    """(Z ascending, Δf) of the off-site curve, its points without a value left out."""
    rz, rdf = (np.asarray(v, dtype=float) for v in settings.offsite)
    keep = np.isfinite(rz) & np.isfinite(rdf)
    rz, rdf = rz[keep], rdf[keep]
    if rz.size < 2:
        raise ValueError("The off-site curve has too few points")
    order = np.argsort(rz, kind="stable")
    return rz[order], rdf[order]


def power_background(s: np.ndarray, df: np.ndarray, part: float = 0.5) -> tuple[np.ndarray, str]:
    """The long-range Δf A/(s − s₀)ⁿ (s₀ before the closest point, 0.2 ≤ n ≤ 6) fitted to the far ``part`` of the curve
    — s: the distance on an even grid, ascending away from the surface —, on every s, and its description; ValueError
    when it cannot be fitted."""
    from scipy.optimize import curve_fit

    span = float(s[-1] - s[0])
    far = max(5, int(round(part * s.size)))
    x = (s - s[0]) / span  # (scaled: 0 … 1)
    scale = float(np.max(np.abs(df[-far:]))) or 1.0
    xf, yf = x[-far:], df[-far:] / scale

    def model(u, amplitude, offset, power):
        return amplitude / (u + offset) ** power

    start = [float(yf[-1]) * (1.0 + 0.5) ** 1.5, 0.5, 1.5]
    try:
        values, _covariance = curve_fit(model, xf, yf, p0=start, bounds=([-np.inf, 1e-4, 0.2], [np.inf, 100.0, 6.0]),
                                        maxfev=20000)
    except (RuntimeError, ValueError) as exc:
        raise ValueError(f"The power law could not be fitted to the far part of the curve ({exc})") from None
    amplitude, offset, power = (float(v) for v in values)
    background = scale * model(x, amplitude, offset, power)
    return background, (f"long-range Δf A/(z − z₀)ⁿ fitted to the far {part:.0%} of the curve (n = {power:.2f}, z₀ "
                        f"{_length_text(offset * span)} before its closest point) and subtracted")


def prepare(z, df, settings: DeconvolutionSettings) -> tuple[np.ndarray, np.ndarray, float, int, list[str]]:
    """(s: distances of closest approach on an even grid, ascending away from the surface; Δf there (Hz, offset
    subtracted, smoothed, continued beyond the curve); the sign of s against the curve's Z (s = sign·z, before the
    centre's shift); how many points are the curve's (the others its continuation); notes)."""
    return prepare_full(z, df, settings)[:5]


def prepare_full(z, df, settings: DeconvolutionSettings):
    """As :func:`prepare`, with the long-range Δf subtracted on the grid (an off-site curve, a power law; else None)
    as a sixth value."""
    z, df = np.asarray(z, dtype=float), np.asarray(df, dtype=float)
    keep = np.isfinite(z) & np.isfinite(df)
    z, df = z[keep], df[keep]
    notes = []
    if settings.offset == "curve":  # (the curve kept where the off-site curve is)
        rz, _rdf = _offsite(settings)
        inside = (z >= rz[0]) & (z <= rz[-1])
        if inside.sum() < 5:
            raise ValueError("The off-site curve does not cover the Z of the curve (at least 5 points in common)")
        if not inside.all():
            notes.append(f"cut to the Z of the off-site curve ({int(inside.sum())} of {z.size} points)")
        z, df = z[inside], df[inside]
    if z.size < 5:
        raise ValueError("The curve needs at least 5 points")
    sign = _distance(z, df, settings.far)
    if settings.offset == "curve":  # (the far end found on the short-range Δf)
        rz, rdf = _offsite(settings)
        sign = _distance(z, df - np.interp(z, rz, rdf), settings.far)
    s = sign * z
    order = np.argsort(s, kind="stable")
    s, df = s[order], df[order]
    s, inverse = np.unique(s, return_inverse=True)  # (points at the same Z: averaged)
    df = np.bincount(inverse, weights=df) / np.bincount(inverse)
    if s.size < 5 or s[-1] <= s[0]:
        raise ValueError("The curve needs at least 5 points at different Z")
    step = float(np.median(np.diff(s)))
    count = int(round((s[-1] - s[0]) / step)) + 1
    grid = np.linspace(s[0], s[-1], count)  # (the curve's ends exactly)
    df = np.interp(grid, s, df)
    if not np.allclose(np.diff(s), step, rtol=1e-3, atol=0.0):  # (no absolute tolerance: steps of pm)
        notes.append(f"resampled on an even grid of {count} points")
    background = None
    if settings.offset == "curve":
        rz, rdf = _offsite(settings)
        background = np.interp(sign * grid, rz, rdf)
        df = df - background
        notes.append("off-site curve subtracted (the short-range Δf remains)")
    elif settings.offset == "power":
        background, note = power_background(grid, df, settings.power_part)
        df = df - background
        notes.append(note)
    if settings.reference == "centre":
        grid = grid - settings.amplitude
    if settings.offset == "far":
        tail = max(3, count // 20)
        offset = float(np.mean(df[-tail:]))
        df = df - offset
        notes.append(f"far-end Δf {offset:.4g} Hz subtracted")
    elif settings.offset == "value":
        df = df - settings.offset_value
        notes.append(f"Δf {settings.offset_value:.4g} Hz subtracted")
    if settings.smooth > 2:
        from scipy.signal import savgol_filter

        window = min(int(settings.smooth) | 1, count - (1 - count % 2))
        if window >= 5:
            df = savgol_filter(df, window, 3)
            notes.append(f"smoothed over {window} points")
    used = count
    if settings.tail == "exponential":
        continued, note = _continuation(grid, df)
        notes.append(note)
        if continued is not None:
            extra_s, extra_df = continued
            grid, df = np.r_[grid, extra_s], np.r_[df, extra_df]
    return grid, df, sign, used, notes, background


def _continuation(s: np.ndarray, df: np.ndarray):
    """The curve continued beyond its far end by Δf = Δf_end·exp(−(s − s_end)/λ), λ fitted to the far 20 % (ln|Δf|
    straight), over 12 λ — at most :data:`MAX_TAIL` times the curve (its span, its points); (None, why) when the far end
    does not decay so, or not within the curve's span (a long-range offset: subtract it)."""
    tail = max(5, s.size // 5)
    st, dt = s[-tail:], df[-tail:]
    if not (np.all(dt > 0) or np.all(dt < 0)):
        return None, "no continuation: the far end of Δf changes sign (subtract its offset)"
    slope, _intercept = np.polyfit(st - st[-1], np.log(np.abs(dt)), 1)
    if not slope < 0:
        return None, "no continuation: |Δf| does not decrease at the far end"
    decay = -1.0 / slope
    span = float(s[-1] - s[0])
    if decay > span:
        return None, (f"no continuation: the far end decays over {decay:.3g} m, longer than the curve — a long-range "
                      "Δf: subtract it")
    step = s[1] - s[0]
    length = min(12 * decay, MAX_TAIL * span)
    count = min(int(math.ceil(length / step)), MAX_TAIL * s.size)
    extra = s[-1] + step * np.arange(1, count + 1)
    end = float(np.exp(np.polyval([slope, _intercept], 0.0))) * np.sign(dt[-1])
    return (extra, end * np.exp(-(extra - s[-1]) / decay)), f"continued by an exponential (decay length {decay:.3g} m)"


# ------------------------------------------------------------------ the methods
def _cumulative_from_far(values: np.ndarray, step: float) -> np.ndarray:
    """∫_s^end values (trapezoids) at each point of the even grid."""
    out = np.zeros_like(values)
    out[:-1] = np.cumsum(((values[1:] + values[:-1]) * step / 2)[::-1])[::-1]
    return out


def sader_jarvis(s: np.ndarray, omega: np.ndarray, k: float, a: float) -> tuple[np.ndarray, np.ndarray]:
    """(F, U) of Sader & Jarvis on the even grid s (closest approach, ascending), Ω = Δf/f0."""
    n, h = s.size, float(s[1] - s[0])
    d_omega = np.gradient(omega, h)
    force, energy = np.zeros(n), np.zeros(n)
    root_a, a32 = math.sqrt(a), a ** 1.5
    for j in range(n - 1):
        t = s[j + 1:] - s[j]
        rest_f = (1 + root_a / (8 * np.sqrt(math.pi * t))) * omega[j + 1:] - a32 / np.sqrt(2 * t) * d_omega[j + 1:]
        rest_u = omega[j + 1:] * (t + root_a / 4 * np.sqrt(t / math.pi) + a32 / np.sqrt(2 * t))
        integral_f = trapezoid(rest_f, dx=h) if t.size > 1 else 0.0
        integral_u = trapezoid(rest_u, dx=h) if t.size > 1 else 0.0
        # the first interval, Ω and dΩ/dt constant (the singularity at t = z integrated)
        first_f = omega[j] * h + root_a / (4 * math.sqrt(math.pi)) * omega[j] * math.sqrt(h) \
            - math.sqrt(2) * a32 * d_omega[j] * math.sqrt(h)
        first_u = omega[j] * (h * h / 2 + root_a / (6 * math.sqrt(math.pi)) * h ** 1.5 + math.sqrt(2) * a32 * math.sqrt(h))
        force[j] = 2 * k * (integral_f + first_f)
        energy[j] = 2 * k * (integral_u + first_u)
    return force, energy


def small_amplitude(s: np.ndarray, omega: np.ndarray, k: float) -> np.ndarray:
    """F(z) = 2k ∫_z^∞ Ω dt on the even grid s."""
    return 2 * k * _cumulative_from_far(omega, float(s[1] - s[0]))


def large_amplitude(s: np.ndarray, omega: np.ndarray, k: float, a: float) -> np.ndarray:
    """F(z) = −√2·k·a^(3/2) ∫_z^∞ (dΩ/dt)/√(t − z) dt on the even grid s (the first interval with dΩ/dt constant)."""
    n, h = s.size, float(s[1] - s[0])
    d_omega = np.gradient(omega, h)
    force = np.zeros(n)
    for j in range(n - 1):
        t = s[j + 1:] - s[j]
        integral = trapezoid(d_omega[j + 1:] / np.sqrt(t), dx=h) if t.size > 1 else 0.0
        force[j] = -math.sqrt(2) * k * a ** 1.5 * (integral + 2 * d_omega[j] * math.sqrt(h))
    return force


def forward_matrix(s: np.ndarray, a: float) -> np.ndarray:
    """W of Ω_i = (1/(π·a·k))·Σ_j W_ij·F_j on the even grid s: the force linear between the points (0 beyond the
    last), each segment's integral over the oscillation exact (θ of the points: z_j = z_i + a(1 − cos θ_j))."""
    n, h = s.size, float(s[1] - s[0])
    W = np.zeros((n, n))
    reach = int(math.ceil(2 * a / h)) + 1
    for i in range(n - 1):
        nodes = s[i:min(n, i + reach + 1)] - s[i]
        theta = np.arccos(np.clip(1 - nodes / a, -1.0, 1.0))  # (π for the points beyond the upper turning point)
        lo, hi = theta[:-1], theta[1:]
        c = np.sin(hi) - np.sin(lo)                                      # ∫ cos θ dθ
        squares = (hi - lo) / 2 + (np.sin(2 * hi) - np.sin(2 * lo)) / 4  # ∫ cos² θ dθ
        e = (a - nodes[:-1]) * c - a * squares                           # ∫ (z − z_j)·cos θ dθ, z_j the left point
        W[i, i:i + lo.size] += c - e / h
        W[i, i + 1:i + lo.size + 1] += e / h
    W[n - 1, n - 1] = W[n - 2, n - 2] if n > 1 else 1.0  # (the last point: its weight as the one before's)
    return W


def matrix_method(s: np.ndarray, omega: np.ndarray, k: float, a: float) -> np.ndarray:
    """F solving Ω = (1/(π·a·k))·W·F (W upper triangular: Δf at z depends on F beyond z only); ValueError beyond
    :data:`MAX_MATRIX` points."""
    from scipy.linalg import solve_triangular

    if s.size > MAX_MATRIX:
        raise ValueError(f"The matrix method takes at most {MAX_MATRIX} points ({s.size} here, its matrix "
                         f"{s.size}²): choose Sader–Jarvis, Δf = 0 beyond the curve, or a coarser curve")
    W = forward_matrix(s, a)
    return solve_triangular(W, math.pi * a * k * omega, lower=False, check_finite=False)


def forward(s: np.ndarray, force: np.ndarray, k: float, a: float) -> np.ndarray:
    """Ω = Δf/f0 of the force F (on the even grid s, linear between the points, 0 beyond), at each point of s — the
    integral over the oscillation by the midpoint rule in θ (z + a(1 − cos θ)), fine enough for the grid's step near
    the turning point, a few rows at a time (memory: never the n × n matrix)."""
    if not a > 0:  # (the small-amplitude limit: Ω = −F′/(2k))
        return -np.gradient(force, float(s[1] - s[0])) / (2 * k)
    h = float(s[1] - s[0])
    count = int(np.clip(4 * math.pi / math.sqrt(2 * h / a), 512, 8192))  # (a(1 − cos Δθ) ≈ step/16 at the turn)
    theta = (np.arange(count) + 0.5) * math.pi / count
    weights = np.cos(theta) * math.pi / count
    offsets = a * (1 - np.cos(theta))
    out = np.empty(s.size)
    rows = max(1, 2_000_000 // count)
    for start in range(0, s.size, rows):
        positions = s[start:start + rows, np.newaxis] + offsets
        out[start:start + rows] = np.interp(positions, s, force, right=0.0) @ weights
    return out / (math.pi * a * k)


def deconvolve(z, df, settings: DeconvolutionSettings) -> ForceResult:
    """The force (energy, force gradient) of the curve Δf(z) (Hz against m) with ``settings`` (see the module's
    description); ValueError if it cannot be made."""
    settings = settings.checked()
    z = np.asarray(z, dtype=float)
    s, df_used, sign, used, notes, background = prepare_full(z, df, settings)
    omega = df_used / settings.f0
    k, a = settings.k, settings.amplitude
    if s.size > 20_000:
        raise ValueError(f"Too many points ({s.size}): a coarser curve, please")
    if settings.method == "sader_jarvis":
        force, energy = sader_jarvis(s, omega, k, a)
    else:
        force = {"matrix": lambda: matrix_method(s, omega, k, a), "small": lambda: small_amplitude(s, omega, k),
                 "large": lambda: large_amplitude(s, omega, k, a)}[settings.method]()
        energy = _cumulative_from_far(force, float(s[1] - s[0]))
    gradient = -np.gradient(force, float(s[1] - s[0]))
    check = forward(s, force, k, a) * settings.f0  # (with the amplitude: an approximation tested too)
    s, force, energy, gradient, df_used, check = (v[:used] for v in (s, force, energy, gradient, df_used, check))
    span = float(np.ptp(df_used)) or float(np.max(np.abs(df_used))) or 1.0
    trusted = s <= s[-1] - 2 * a  # (beyond, the oscillation leaves the curve: the force there is unknown)
    if trusted.sum() < 10:  # (an amplitude larger than the curve: all but its far tenth)
        trusted = np.arange(used) < max(3, int(0.9 * used))
    misfit = float(np.sqrt(np.mean((check - df_used)[trusted] ** 2)) / span)
    zc = sign * s  # (back to the curve's Z; with the centre as reference, already shifted by a towards the surface)
    order = np.argsort(zc)
    return ForceResult(zc[order], force[order], energy[order], gradient[order], df_used[order], check[order], misfit,
                       notes, sign, None if background is None else background[:used][order])


# ------------------------------------------------------------------ is the force to be trusted?
@dataclasses.dataclass
class InflectionPoint:
    """An inflection point of the force recovered: its z (from the closest approach) and Z (the curve's), F'(z_inf),
    F‴(z_inf), the S-factor, L_inf (NaN when F′/F‴ > 0), whether its jump matters and its forbidden amplitudes (or
    None)."""

    z: float
    z_curve: float
    slope: float
    third: float
    s_factor: float
    length: float
    significant: bool
    forbidden: tuple[float, float] | None


@dataclasses.dataclass
class InflectionTest:
    """The inflection point test of a force recovered at the amplitude ``amplitude``: its inflection points, the maximal
    forbidden zone of amplitudes (None: none), whether the amplitude used is outside it (valid), where artefacts may be
    (the curve's Z beyond which, towards the surface, the force may be wrong; None: nowhere) and a summary."""

    amplitude: float
    points: list[InflectionPoint]
    zone: tuple[float, float] | None
    valid: bool
    artefacts_below: float | None
    text: str


def inflection_test(result: ForceResult, amplitude: float) -> InflectionTest:
    """The inflection point test (Sader et al., Nat. Nanotechnol. 13, 1088 (2018); Sader, arXiv:2006.09537) of the force
    ``result`` recovered with the oscillation amplitude ``amplitude`` (zero-to-peak, m): see the module's description.
    The inflection points are where the second derivative of the force (Savitzky–Golay, over about a fifteenth of the
    curve) changes sign, within the trusted part (the far 2a excluded); F'(z_inf) and F‴(z_inf) from the local fit of
    Eq. (7) of Sader 2020 over the same window."""
    from scipy.signal import savgol_filter

    s = result.distance()
    order = np.argsort(s)
    s, force = s[order], result.force[order]
    z_curve = result.z[order]
    finite = np.isfinite(s) & np.isfinite(force)
    s, force, z_curve = s[finite], force[finite], z_curve[finite]
    points: list[InflectionPoint] = []
    if s.size < 15:
        return InflectionTest(amplitude, points, None, True, None, "too few points for the inflection point test")
    z = s - s[0]  # (the test takes z = 0 at the closest approach)
    step = float(np.median(np.diff(z)))
    half = max(3, s.size // 60)
    window = 2 * half + 1
    second = savgol_filter(force, window, 3, deriv=2, delta=step)
    largest = float(np.max(np.abs(force))) or 1.0
    trusted = z <= z[-1] - 2 * amplitude
    widest = max(3, s.size // 10)

    def local(z_inf: float, points: int) -> tuple[float, float]:
        """F'(z_inf), F‴(z_inf) of Eq. (7) fitted over ± ``points`` of the grid around z_inf."""
        centre = int(np.argmin(np.abs(z - z_inf)))
        near = slice(max(0, centre - points), min(s.size, centre + points + 1))
        u = (z[near] - z_inf) / step  # (in steps of the grid: the columns of one size)
        columns = np.column_stack([np.ones_like(u), u, u ** 3 / 6])
        (_f0, c1, c3), *_rest = np.linalg.lstsq(columns, force[near], rcond=None)
        return float(c1 / step), float(c3 / step ** 3)

    for i in range(half, s.size - half - 1):
        if not (trusted[i + 1] and second[i] * second[i + 1] < 0):
            continue
        z_inf = float(z[i] - second[i] * (z[i + 1] - z[i]) / (second[i + 1] - second[i]))
        if z_inf <= 0:
            continue
        # the cubic of Eq. (7) holds over about ± L_inf: fitted there (from a first estimate, twice at most)
        points_used = half
        f1, f3 = local(z_inf, points_used)
        for _repeat in range(2):
            if not (f1 and f3 and f1 / f3 < 0):
                break
            wanted = int(np.clip(round(math.sqrt(-f1 / f3) / step), 3, widest))
            if wanted == points_used:
                break
            points_used = wanted
            f1, f3 = local(z_inf, points_used)
        if not (f1 and f3):
            continue
        s_factor = z_inf ** 2 / 4 * f3 / f1
        length = math.sqrt(-f1 / f3) if f1 / f3 < 0 else math.nan
        significant = math.isfinite(length) and length * abs(f1) >= NEGLIGIBLE_JUMP * largest
        forbidden = (min(length, z_inf / 2), z_inf / 2) if significant and s_factor <= -1 else None
        points.append(InflectionPoint(z_inf, float(np.interp(z_inf, z, z_curve)), float(f1), float(f3),
                                      float(s_factor), length, significant, forbidden))
    zones = [p.forbidden for p in points if p.forbidden is not None]
    zone = (min(a for a, _b in zones), max(b for _a, b in zones)) if zones else None
    inside = [p for p in points if p.forbidden is not None and p.forbidden[0] <= amplitude <= p.forbidden[1]]
    valid = not inside
    artefacts_below = None
    if inside:
        worst = max(inside, key=lambda p: p.z)
        reach = worst.z - 2 * amplitude
        if reach > 0:
            artefacts_below = float(np.interp(reach, z, z_curve))
        else:
            valid = True  # (the artefacts would be closer than the closest approach: none in the curve)
    return InflectionTest(amplitude, points, zone, valid, artefacts_below,
                          _inflection_text(points, zone, valid, amplitude, artefacts_below))


def _length_text(value: float) -> str:
    from ..core.units import format_quantity

    return format_quantity(value, "m", 3)


def _inflection_text(points, zone, valid, amplitude, artefacts_below) -> str:
    significant = [p for p in points if p.significant]
    if not significant:
        return ("passed: no inflection point with a jump that matters — the force is valid for any amplitude"
                + (f" ({len(points)} small one{'s' if len(points) > 1 else ''} left aside)" if points else ""))
    worst = min(significant, key=lambda p: p.s_factor)
    where = f"S = {worst.s_factor:.2g} at z_inf = {_length_text(worst.z)} from the closest approach"
    if zone is None:
        return f"passed: {where} (≥ −1) — the force is valid for any amplitude"
    band = f"{_length_text(zone[0])} … {_length_text(zone[1])}"
    if valid:
        return f"passed: {where}; the amplitude a = {_length_text(amplitude)} is outside the forbidden zone {band}"
    return (f"FAILED: {where}; the amplitude a = {_length_text(amplitude)} lies in the forbidden zone {band} — the force "
            f"at Z beyond {_length_text(artefacts_below)} (towards the surface) may be an artefact.  Measure again with "
            f"a ≲ {_length_text(zone[0])} or a ≳ {_length_text(zone[1])}; forces alike at two amplitudes are robust")


# ------------------------------------------------------------------ a force law fitted
@dataclasses.dataclass
class ForceLawFit:
    """A Morse or Lennard-Jones force fitted to the force recovered (:func:`fit_force_law`): the law's key, the fit of
    :mod:`.nonlinear` (against the distance from the surface), the fitted force and its potential on the curve's
    points (its Z order), and the results as (name, value, unit) — well depth in eV, distances in the curve's Z."""

    law: str
    fit: object
    force: np.ndarray
    energy: np.ndarray
    rows: list[tuple[str, float, str]]


def fit_force_law(result: ForceResult, law: str, upto: float | None = None) -> ForceLawFit:
    """The force law ``law`` (a key of :data:`FORCE_LAWS` but "none") fitted to the force ``result`` — over its points
    closer than ``upto`` (the curve's Z; None: all) —; ValueError when it cannot be fitted."""
    from .nonlinear import FUNCTIONS, nonlinear_fit

    if law not in FORCE_LAWS or law == "none":
        raise ValueError(f"Unknown force law {law!r}")
    _name, force_name, energy_name = FORCE_LAWS[law]
    function, potential = FUNCTIONS[force_name], FUNCTIONS[energy_name]
    s = result.distance()
    keep = np.isfinite(s) & np.isfinite(result.force)
    if upto is not None:
        keep &= s <= result.sign * upto
    order = np.argsort(s[keep])
    x, y = s[keep][order], result.force[keep][order]
    if x.size < 6:
        raise ValueError("Too few points to fit the force law")
    if not np.nanmin(y) < 0:
        raise ValueError("No attraction in the force (its minimum is not below 0): no force law to fit")
    fit = nonlinear_fit(function, x, y, function.initialize(x, y, None))
    if not np.all(np.isfinite(fit.values)):
        raise ValueError(f"The {FORCE_LAWS[law][0]} force could not be fitted")
    values = fit.values
    rows = [("Well depth", float(values[0]) / ELECTRON_VOLT, "eV")]
    if law == "morse":
        rows += [("Equilibrium Z", result.sign * float(values[1]), "m"), ("Decay length λ", float(values[2]), "m")]
    else:
        rows += [("Equilibrium Z", result.sign * float(values[2] + values[1]), "m"),
                 ("Equilibrium distance from the wall de", float(values[1]), "m")]
    derived = {row["name"]: row["value"] for row in fit.derived_rows()}
    rows.append(("Strongest attraction", float(derived["Strongest attraction"]), "N"))
    rows.append(("R²", float(fit.r2), ""))
    distance = result.distance()
    return ForceLawFit(law, fit, function.evaluate(distance, values), potential.evaluate(distance, values), rows)


# ------------------------------------------------------------------ the curve and the cantilever
_DF_NAMES = ("freq. shift", "frequency shift", "freq shift", "δf", "df", "delta f")


def frequency_shift_curves(curves: list[tuple[str, np.ndarray, np.ndarray, str]]) -> list[int]:
    """The indices of the curves that are frequency shifts (by their name, else their unit Hz)."""
    named = [k for k, (name, _x, _y, _unit) in enumerate(curves)
             if any(key in name.lower() for key in _DF_NAMES)]
    return named or [k for k, (_name, _x, _y, unit) in enumerate(curves) if unit.strip() == "Hz"]


_NUMBER = r"([-+]?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?)"
_F0 = re.compile(r"(?:f0|f_0|fres\w*|resonance\s*freq\w*|center\s*freq\w*|fresonancia)\s*(?:\([^)]*\))?\s*[=:]\s*"
                 + _NUMBER + r"\s*(k?Hz)?", re.IGNORECASE)
_K = re.compile(r"(?:\bk\b|spring\s*constant|stiffness)\s*(?:\([^)]*\))?\s*[=:]\s*" + _NUMBER + r"\s*(N/m)?",
                re.IGNORECASE)
_AMPLITUDE = re.compile(r"amplitude\s*setpoint\s*(?:\((nm|pm|m)\))?\s*[=:]\s*" + _NUMBER + r"\s*(nm|pm|m)?",
                        re.IGNORECASE)
_OSCILLATION_V = re.compile(r"aoscilaci[oó]n\s*[=:]\s*" + _NUMBER + r"\s*V", re.IGNORECASE)   # (a .cur file's comment)
_CALIBRATION = re.compile(r"calampl\s*[=:]\s*" + _NUMBER + r"\s*nm/V", re.IGNORECASE)
_LENGTHS = {"m": 1.0, "nm": 1e-9, "pm": 1e-12}


def cantilever_from_header(dataset) -> dict[str, float]:
    """f0 (Hz), k (N/m) and the amplitude (m) written in the header or the comment of a file ("Fresonancia=171426.432Hz",
    "k= 35.26 N/m", "Center Frequency (Hz) = …", "Spring constant: …", "Amplitude Setpoint (m) = …", the oscillation's
    volts times their calibration in nm/V), those found.  The piezo's settings are not read (their "Resonance
    Frequency" is the scanner's)."""
    texts = []
    for key, value in (getattr(dataset, "info", {}) or {}).items():
        texts.append(f"{key} = {value[0] if isinstance(value, (tuple, list)) and value else value}")
    metadata = getattr(dataset, "metadata", {}) or {}
    for name, section in metadata.items():
        if isinstance(section, dict) and "piezo" not in str(name).lower():
            texts += [f"{k} = {v}" for k, v in section.items() if not isinstance(v, dict)]
    found, volts, calibration = {}, None, None
    for line in "\n".join(texts).splitlines():
        if "f0" not in found and (m := _F0.search(line)):
            value = float(m.group(1).replace(",", "."))
            found["f0"] = value * (1e3 if (m.group(2) or "").lower() == "khz" else 1.0)
        if "k" not in found and (m := _K.search(line)) and (m.group(2) or "spring" in line.lower()
                                                            or "stiff" in line.lower()):
            found["k"] = float(m.group(1).replace(",", "."))
        if "amplitude" not in found and (m := _AMPLITUDE.search(line)):
            unit = m.group(1) or m.group(3) or "m"
            found["amplitude"] = float(m.group(2).replace(",", ".")) * _LENGTHS[unit.lower()]
        if volts is None and (m := _OSCILLATION_V.search(line)):
            volts = float(m.group(1).replace(",", "."))
        if calibration is None and (m := _CALIBRATION.search(line)):
            calibration = float(m.group(1).replace(",", "."))
    if "amplitude" not in found and volts is not None and calibration is not None:
        found["amplitude"] = volts * calibration * 1e-9
    return {key: value for key, value in found.items() if value > 0}
