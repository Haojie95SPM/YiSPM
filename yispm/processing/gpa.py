# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometric phase analysis (Advanced process ▸ Geometric phase analysis), no GUI code.

M. J. Hÿtch, E. Snoeck, R. Kilaas, Ultramicroscopy 74, 131 (1998); in STM: M. J. Lawler et al., Nature 466, 347
(2010), A. Mesaros et al., Science 333, 426 (2011); adaptive references: T. A. de Jong et al., Nat. Commun. 13, 70
(2022).

A periodic modulation of an image — the atomic lattice, a charge density wave (CDW), the gap modulation of a pair
density wave (PDW), a moiré pattern — is, near a peak Q of its Fourier transform, a wave

    T(r) ≈ a(r)·cos(Q·r + φ(r))

whose amplitude a(r) and phase φ(r) change slowly.  The image multiplied by e^{−iQ·r} and averaged over a Gaussian of
width σ — a *lock-in*: the part of the transform within about 1/σ of Q, brought to q = 0 — is the complex amplitude
A(r) = ½·a(r)·e^{iφ(r)} (:func:`lockin`).  σ sets the spatial resolution (features smaller than σ are averaged out)
and the width of the transform kept (peaks closer than about 1/σ to Q are taken with it).  From A:

* **amplitude** a = 2|A|, in the image's unit (half the peak-to-peak height of the modulation);
* **phase** φ = arg A, −π … π (a phase is known modulo 2π: shown with a cyclic palette, never unwrapped);
* **local wave vector** q(r) = Q + ∇φ (:func:`phase_gradient`: from A's phase steps between neighbouring pixels, no
  unwrapping needed): the local period 2π/|q| and direction; Δq = q − Q.  With a commensurate reference Q = (m/n)·G
  it is the incommensurability itself;
* **topological defects** (:func:`find_defects`): the points around which φ turns by ±2π (it is undefined there and
  the amplitude 0) — the vortices of a CDW, the dislocations of a lattice (their Burgers vector from the windings of
  the Bragg phases, :func:`burgers_vector`);
* **the lattice** (two or three Bragg peaks G_i, :func:`lattice_fields`): the displacement u of the atoms from the
  mean lattice, φ_i = −G_i·u (Hÿtch's convention; three peaks by least squares), its strain and rotation from the
  phase gradients (no unwrapping; ε > 0: the lattice expanded); a modulation's phase **relative to the lattice**,
  φ + Q·u — the drifts and distortions of the scan taken off as by a Lawler–Fujita correction, and the modulation's
  registration on the atoms —; the commensurability |q(r)| / |G(r)| of a modulation against its Bragg peak;
* **adaptive references** (:func:`adaptive_lockin`): the lock-in made with references on a grid around Q, keeping at
  each pixel the one of largest amplitude — the reference that best matches the local wave vector — and correcting
  the amplitude for what is left of the mismatch: where the local wave vector moves away from Q by about 1/σ or
  more, the amplitude of a fixed reference falls (by e^{−σ²|Δq|²/2}), that of the adaptive one does not;
* **a moiré pattern** of a twisted bilayer (its three peaks as the lattice, :func:`moire_fields`): the local twist
  angle and uniaxial heterostrain;
* **two modulations compared** (:func:`compare`): the phase difference φ_B − n·φ_A (B taken at n·Q: e.g. a CDW and a
  PDW — n = 1 for ρ_Q against Δ_Q, n = 2 for ρ_2Q against Δ_Q), its circular mean and coherence, how alike the
  amplitudes are, and whether the defects coincide;
* **against the energy** (:func:`energy_curves`, :func:`stack_maps`): the lock-in of every map of a stack (a grid
  spectroscopy, the dI/dV maps of QPI) — the amplitude and the phase of a modulation against the energy, e.g. the
  contrast reversal of a CDW across the Fermi level;
* **the gap map** of a grid (:func:`gap_map`): Δ(r) from its coherence peaks — a PDW modulates it.

Conventions (as :mod:`.drift`'s): pixels, x along the columns, y along the rows **downwards** (row 0 on top); a peak
is its place in the centred Fourier transform, (columns, rows) from its centre, fractional; wave vectors in rad per
pixel (:func:`.drift.wave_vector`).  Physical vectors and angles have y **upwards** (``step``: the pixel size along
Y, along X, in a length unit, e.g. nm).  Phases are those of cos(Q·r + φ), r from the first pixel (top left).
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Callable

import numpy as np

from .drift import (CENTRE_EXCLUDED, MAX_REFINEMENT, PEAK_CONTRAST, _prepared, lattice_kind, lattice_peaks,
                    lattice_wave, peak_centre, refined_peak, transform_modulus, unwrapped, wave_vector)
from .fourier2d import peak_near

PERIODS = 2.0           # σ at first: this many periods of the longest wave analysed
HALF_WEIGHT = math.sqrt(2 * math.log(2))  # |k − Q|·σ where the lock-in keeps half of the transform (circle drawn)
ADAPTIVE_SPAN = 2.0     # adaptive references: within ± this / σ of Q along qx and along qy ...
ADAPTIVE_STEP = 1.0     # ... this / σ apart
MAX_GAIN = 2.0          # adaptive: the amplitude corrected for the mismatch left by at most this factor
# within this many σ of the edges the average lacks data — the phase gradient is off by about 30 % at 1σ, 10 % at
# 1.5σ, 2 % at 2σ (the mirrored edges): out of the statistics and the defects (a dashed frame on the maps)
EDGE_SIGMAS = 2.0
CORE_REACH = 1.5        # a defect counts where the modulation is all around it: on a circle of this many σ ...
CORE_SHARE = 0.25       # ... most of the amplitude (its lowest quarter) at least this share of the modulation's ...
TYPICAL = 90            # ... typical amplitude where it is: this percentile of its amplitude (inside)
RING_POINTS = 24        # (points of that circle)
PAIR_SIGMAS = 1.0       # defects of opposite charge closer than this many σ: noise (they cancel), left out
WEAK_CONTRAST = 3.0     # a peak chosen standing less than this many times above its surroundings: weak
FIND_RANGE = (0.08, 0.62)  # modulations found between these shares of the Bragg peaks' |G| (none: of the Nyquist q)
FIND_SHARE = 0.05       # ... and at least this share of the strongest one found (not the leakage of a window)
SAME_DIRECTION = 20.0   # degrees: peaks found closer in direction are of one modulation (the strongest kept)
CLICK_RADIUS = 6        # pixels of the transform: a click takes the strongest point this near
GAP_SMOOTH = 0          # gap map: spectra smoothed over this many points (Gaussian σ) before the peaks are found

KINDS: dict[str, str] = {"lattice": "Bragg peak", "modulation": "Modulation"}
# Quantities: key -> (name, unit kind, colours) — unit kinds: "signal" (the image's), "rad", "deg", "wavenumber"
# (rad per length: 1/nm), "length", "%", "" (a number); colours: "sequential", "cyclic" (−π … π), "diverging" (± 0)
QUANTITIES: dict[str, tuple[str, str, str]] = {
    # each wave vector
    "amplitude": ("Amplitude a = 2|A|", "signal", "sequential"),
    "phase": ("Phase φ", "rad", "cyclic"),
    "phase_lattice": ("Phase relative to the lattice φ + Q·u", "rad", "cyclic"),
    "filtered": ("Modulation alone (a·cos(Q·r + φ))", "signal", "diverging"),
    "q": ("Local wave vector |q|", "wavenumber", "sequential"),
    "period": ("Local period 2π/|q|", "length", "sequential"),
    "direction": ("Local direction of q", "deg", "sequential"),
    "dq": ("|Δq| = |q − Q|", "wavenumber", "sequential"),
    "dqx": ("Δq_x", "wavenumber", "diverging"),
    "dqy": ("Δq_y", "wavenumber", "diverging"),
    "ratio": ("|q| / |G| (commensurability)", "", "sequential"),
    "incommensurability": ("|q| / |G| − m/n (incommensurability)", "", "diverging"),
    # the lattice: all its Bragg peaks
    "u": ("|u| (displacement of the atoms)", "length", "sequential"),
    "ux": ("u_x", "length", "diverging"),
    "uy": ("u_y", "length", "diverging"),
    "exx": ("ε_xx (strain)", "%", "diverging"),
    "eyy": ("ε_yy (strain)", "%", "diverging"),
    "exy": ("ε_xy (shear strain)", "%", "diverging"),
    "dilatation": ("ε_xx + ε_yy (dilatation)", "%", "diverging"),
    "rotation": ("Rotation ω", "deg", "diverging"),
    # a moiré pattern
    "twist": ("Twist angle θ", "deg", "sequential"),
    "heterostrain": ("Uniaxial heterostrain ε", "%", "sequential"),
    "moire_period": ("Moiré period", "length", "sequential"),
    # two modulations compared
    "difference": ("Phase difference φ_B − n·φ_A", "rad", "cyclic"),
    "amplitude_b": ("Amplitude of B", "signal_b", "sequential"),
}
# What each quantity means: shown under the mouse in the list of the quantities
MEANINGS: dict[str, str] = {
    "amplitude": "How strong the modulation is at each place: half its peak-to-peak height, in the image's unit "
                 "(A: the complex amplitude of the lock-in)",
    "phase": "Where the crests of the modulation sit against a perfect wave cos(Q·r): −π … π, a shift of one period "
             "is 2π. Uniform where the wave is perfectly periodic; it turns by ±2π around a topological defect",
    "phase_lattice": "The phase with the displacement u of the atoms taken off: as on the undistorted lattice (drifts "
                     "and distortions of the scan removed). One value everywhere for a modulation locked to the atoms",
    "filtered": "The modulation alone, a·cos(Q·r + φ): the image Fourier filtered around ±Q (the part of the "
                "transform the lock-in keeps), in the image's unit",
    "q": "The size of the local wave vector q = Q + ∇φ: how fast the wave advances here (2π / the local period); "
         "|Q| where the wave is perfect",
    "period": "The local wavelength 2π/|q|: the distance between neighbouring crests at each place",
    "direction": "The direction of the local wave vector q (across the crests), counter-clockwise from +x: "
                 "−180° … 180°. It turns where the modulation bends",
    "dq": "How far the local wave vector is from the reference: |q − Q| = |∇φ|. 0 where the wave matches Q; large at "
          "defects, domain walls and strained places",
    "dqx": "The x component of q − Q = ∇φ: the local wave vector against Q along x (> 0: further along +x)",
    "dqy": "The y component of q − Q = ∇φ, y upwards: the local wave vector against Q along y (> 0: further along +y)",
    "ratio": "The local |q| of the modulation over the local |G| of its Bragg peak: its wave vector in units of the "
             "lattice's (1/3 for a period of 3a). Constant where its period follows the lattice",
    "incommensurability": "|q| / |G| minus the fraction m/n of the commensurate reference: 0 where the modulation is "
                          "locked to the lattice at m/n, its deviation elsewhere (discommensurations, domain walls)",
    "u": "How far the atoms are moved from the mean lattice: the size of the displacement u, from the phases of the "
         "Bragg peaks (φ_i = −G_i·u)",
    "ux": "The x component of the displacement u of the atoms from the mean lattice",
    "uy": "The y component of the displacement u of the atoms from the mean lattice, y upwards",
    "exx": "Strain along x, ∂u_x/∂x: the relative change of the lattice spacing along x against the mean lattice "
           "(> 0: expanded, < 0: compressed)",
    "eyy": "Strain along y, ∂u_y/∂y: the relative change of the lattice spacing along y against the mean lattice "
           "(> 0: expanded, < 0: compressed)",
    "exy": "Shear strain ½(∂u_x/∂y + ∂u_y/∂x): half the change of the angle between the x and y directions of the "
           "lattice (a square cell made a rhombus)",
    "dilatation": "ε_xx + ε_yy: the relative change of the area of the unit cell against the mean lattice "
                  "(> 0: expanded, < 0: compressed)",
    "rotation": "ω = ½(∂u_y/∂x − ∂u_x/∂y): the local rotation of the lattice against the mean lattice "
                "(> 0: counter-clockwise)",
    "twist": "The local twist angle between the two layers, from the local wave vectors of the moiré's three peaks "
             "(with the lattice constant a and Poisson's ratio ν given)",
    "heterostrain": "The local uniaxial heterostrain: how much one layer is stretched against the other, from how "
                    "the moiré's three wave vectors are distorted",
    "moire_period": "The local moiré period 4π/(√3·|k|), |k| the mean of the three peaks' local wave vectors: the "
                    "distance between neighbouring moiré sites",
    "difference": "The phase of B against A's: one value everywhere where the two modulations are locked together "
                  "(0: in phase, π: in antiphase); it turns by ±2π around a defect of one that the other lacks",
    "amplitude_b": "How strong B is at each place (half its peak-to-peak height), in its map's unit: against A's "
                   "amplitude, whether the two modulations are strong in the same places",
}
WAVE_QUANTITIES =("amplitude", "phase", "phase_lattice", "filtered", "q", "period", "direction", "dq", "dqx", "dqy",
                   "ratio", "incommensurability")
LATTICE_QUANTITIES = ("u", "ux", "uy", "exx", "eyy", "exy", "dilatation", "rotation")
MOIRE_QUANTITIES = ("twist", "heterostrain", "moire_period")
COMPARE_QUANTITIES = ("difference", "amplitude_b")


class Cancelled(Exception):
    """The analysis was stopped (its ``progress`` returned False)."""


# ------------------------------------------------------------------------------- the waves analysed
@dataclasses.dataclass
class Peak:
    """A wave vector analysed: a Bragg peak of the lattice or a modulation (CDW, PDW...)."""

    name: str
    kx: float                    # its place in the centred transform: columns from the centre ...
    ky: float                    # ... rows from the centre (downwards)
    kind: str = "modulation"     # KINDS
    # a commensurate reference: (m, n, j) — Q = (m/n)·G_j, G_j the j-th Bragg peak (0, 1, 2) — or None
    fraction: tuple[int, int, int] | None = None
    contrast: float = math.nan   # how many times it stands above its surroundings in the transform (when found)

    @property
    def place(self) -> tuple[float, float]:
        return float(self.kx), float(self.ky)

    def fraction_text(self) -> str:
        """e.g. "2/7·G₁" (a commensurate reference: the j-th Bragg peak, G₁ the first), else ""."""
        if self.fraction is None:
            return ""
        m, n, j = self.fraction
        return f"{m}/{n}·G{subscript(j + 1)}" if n != 1 else f"{m}·G{subscript(j + 1)}"


@dataclasses.dataclass
class GPASettings:
    """What :func:`analyse` does."""

    peaks: list[Peak]
    sigma: float                       # pixels
    adaptive: bool = False             # adaptive references (:func:`adaptive_lockin`)
    span: float = ADAPTIVE_SPAN        # ... within ± span / σ of each Q
    moire: bool = False                # the Bragg peaks are those of a moiré pattern (:func:`moire_fields`)
    constant: float = 0.246            # moiré: the lattice constant of its layers (the length unit of ``step``)
    poisson: float = 0.16              # moiré: Poisson's ratio of its layers (heterostrain)

    def lattice_indices(self) -> list[int]:
        return [k for k, p in enumerate(self.peaks) if p.kind == "lattice"]


@dataclasses.dataclass
class Wave:
    """The lock-in of one wave vector (:func:`lockin`, :func:`adaptive_lockin`)."""

    q: np.ndarray       # the reference wave vector Q (rad/pixel; x along the columns, y downwards)
    wave: np.ndarray    # A(r) relative to Q: the image ≈ 2|A|·cos(Q·r + arg A) near Q
    gx: np.ndarray      # ∇φ (rad/pixel), along x ...
    gy: np.ndarray      # ... and along y (downwards)
    sigma: float        # pixels

    @property
    def amplitude(self) -> np.ndarray:
        return 2.0 * np.abs(self.wave)

    @property
    def phase(self) -> np.ndarray:
        return np.angle(self.wave)

    def filtered(self) -> np.ndarray:
        """The modulation alone: a·cos(Q·r + φ) = 2·Re[A·e^{iQ·r}] (the image Fourier filtered around ±Q)."""
        rows, cols = self.wave.shape
        carrier = np.exp(1j * self.q[1] * np.arange(rows, dtype=float))[:, None] * \
            np.exp(1j * self.q[0] * np.arange(cols, dtype=float))[None, :]
        return 2.0 * np.real(self.wave * carrier)


@dataclasses.dataclass
class Defect:
    """A topological defect of a phase: φ turns by 2π·charge counter-clockwise around it (y upwards)."""

    row: float          # pixels (the centre of the square of four pixels around which φ turns)
    col: float
    charge: int         # +1 or −1


@dataclasses.dataclass
class Lattice:
    """The lattice of the Bragg peaks (:func:`lattice_fields`): the displacement of the atoms from the mean lattice."""

    indices: list[int]                       # the Bragg peaks' places in :attr:`GPAResult.waves`
    ux: np.ndarray                           # u (pixels; x along the columns, y downwards), from the unwrapped phases
    uy: np.ndarray
    derivatives: tuple[np.ndarray, ...]      # ∂ux/∂col, ∂ux/∂row, ∂uy/∂col, ∂uy/∂row (from the phase gradients)


@dataclasses.dataclass
class GPAResult:
    """The geometric phase analysis of an image (:func:`analyse`)."""

    settings: GPASettings
    shape: tuple[int, int]
    step: tuple[float, float]                # the pixel size (along Y, along X) in the length unit
    waves: list[Wave]                        # one per peak of the settings, in their order
    lattice: Lattice | None = None           # with two or three Bragg peaks
    _defects: dict = dataclasses.field(default_factory=dict)   # (cache) peak index -> its defects
    _windings: dict = dataclasses.field(default_factory=dict)  # (cache) peak index -> its windings

    @property
    def sigma(self) -> float:
        return self.settings.sigma

    def inner(self) -> tuple[slice, slice]:
        return inner_slices(self.shape, self.sigma)

    def defects(self, index: int) -> list[Defect]:
        """The topological defects of the phase of peak ``index`` (:func:`find_defects`), cached."""
        if index not in self._defects:
            self._defects[index] = find_defects(self.waves[index].wave, self.sigma)
        return self._defects[index]

    def windings(self, index: int) -> np.ndarray:
        """The windings of the phase of peak ``index`` around each square of four pixels (:func:`windings`), cached."""
        if index not in self._windings:
            self._windings[index] = windings(self.waves[index].wave)
        return self._windings[index]


# ------------------------------------------------------------------------------- the lock-in
def lockin(image: np.ndarray, q: np.ndarray, sigma: float, prepared: bool = False) -> np.ndarray:
    """A(r): the image × e^{−iq·r} averaged over a Gaussian of ``sigma`` pixels (:func:`.drift.lattice_wave`: in
    Fourier space, the edges of the product mirrored) — for T = a·cos(q·r + φ), A = ½·a·e^{iφ}.  ``prepared``: the
    image already plane-subtracted and without NaN (:func:`.drift._prepared`)."""
    return lattice_wave(image, np.asarray(q, dtype=float), float(sigma), prepared)


def phase_gradient(wave: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """∇φ of φ = arg A (rad per pixel; along x — the columns — and along y — the rows, downwards): the mean of the
    wrapped phase steps to the two neighbours (one-sided at the edges) — no unwrapping: the phase of a lock-in changes
    by much less than π from one pixel to the next."""
    a = np.asarray(wave, dtype=complex)
    rows, cols = a.shape
    gx, gy = np.zeros((rows, cols)), np.zeros((rows, cols))
    if cols > 1:
        d = np.angle(a[:, 1:] * np.conj(a[:, :-1]))
        gx[:, 1:-1] = 0.5 * (d[:, 1:] + d[:, :-1])
        gx[:, 0], gx[:, -1] = d[:, 0], d[:, -1]
    if rows > 1:
        d = np.angle(a[1:, :] * np.conj(a[:-1, :]))
        gy[1:-1, :] = 0.5 * (d[1:, :] + d[:-1, :])
        gy[0, :], gy[-1, :] = d[0, :], d[-1, :]
    return gx, gy


def wave_of(image: np.ndarray, q: np.ndarray, sigma: float, prepared: bool = False) -> Wave:
    """The lock-in of ``q`` with a fixed reference (:func:`lockin`) and its phase gradient."""
    a = lockin(image, q, sigma, prepared)
    gx, gy = phase_gradient(a)
    return Wave(q=np.asarray(q, dtype=float), wave=a, gx=gx, gy=gy, sigma=float(sigma))


def adaptive_offsets(sigma: float, span: float = ADAPTIVE_SPAN, step: float = ADAPTIVE_STEP) -> np.ndarray:
    """The offsets (rad/pixel) of the adaptive references along each axis: −span … span in steps of ``step``, / σ."""
    count = max(0, int(math.floor(span / step + 1e-9)))
    return np.arange(-count, count + 1, dtype=float) * step / float(sigma)


def adaptive_lockin(image: np.ndarray, q: np.ndarray, sigma: float, span: float = ADAPTIVE_SPAN,
                    step: float = ADAPTIVE_STEP, prepared: bool = False,
                    progress: Callable[[], bool] | None = None) -> Wave:
    """The lock-in with adaptive references (T. A. de Jong et al., Nat. Commun. 13, 70 (2022)): made with each
    reference q' = Q + δ on a grid (:func:`adaptive_offsets`), and at each pixel the one of largest amplitude kept —
    the reference nearest to the local wave vector — expressed relative to Q (A_Q = A_q'·e^{i(q' − Q)·r}).  Its
    amplitude is then corrected for the mismatch left (its phase gradient against q': a plane wave off the reference
    by Δ comes out e^{−σ²|Δ|²/2} weaker), by at most :data:`MAX_GAIN`.  ``progress()`` after each reference: False
    stops (:class:`Cancelled`)."""
    q = np.asarray(q, dtype=float)
    data = np.asarray(image, dtype=float) if prepared else _prepared(image)
    rows, cols = data.shape
    y = np.arange(rows, dtype=float)[:, None]
    x = np.arange(cols, dtype=float)[None, :]
    best = np.full((rows, cols), -1.0)
    wave = np.zeros((rows, cols), dtype=complex)
    gx, gy = np.zeros((rows, cols)), np.zeros((rows, cols))
    offsets = adaptive_offsets(sigma, span, step)
    for dy in offsets:
        for dx in offsets:
            a = lockin(data, q + np.array([dx, dy]), sigma, prepared=True)
            size = np.abs(a)
            take = size > best
            if take.any():
                ax, ay = phase_gradient(a)
                gain = np.exp(np.minimum(0.5 * sigma ** 2 * (ax ** 2 + ay ** 2), math.log(MAX_GAIN)))
                base = a * gain * (np.exp(1j * dy * y) * np.exp(1j * dx * x))
                wave[take] = base[take]
                gx[take] = (ax + dx)[take]
                gy[take] = (ay + dy)[take]
                best[take] = size[take]
            if progress is not None and not progress():
                raise Cancelled()
    return Wave(q=q, wave=wave, gx=gx, gy=gy, sigma=float(sigma))


def inner_slices(shape: tuple[int, int], sigma: float) -> tuple[slice, slice]:
    """The image without a margin of :data:`EDGE_SIGMAS` σ (at least 1 pixel, at most a quarter of its size): where the
    averages have data on every side."""
    rows, cols = shape
    margin = int(min(max(1, round(EDGE_SIGMAS * sigma)), max(0, min(rows, cols) // 4)))
    return slice(margin, rows - margin), slice(margin, cols - margin)


# ------------------------------------------------------------------------------- the analysis of an image
def peak_vectors(settings: GPASettings, shape: tuple[int, int]) -> list[np.ndarray]:
    """The reference wave vectors Q of the peaks (rad/pixel); a commensurate one (m/n)·G_j from its Bragg peak."""
    lattice = settings.lattice_indices()
    out = []
    for peak in settings.peaks:
        if peak.fraction is not None and 0 <= peak.fraction[2] < len(lattice) and peak.fraction[1] != 0:
            m, n, j = peak.fraction
            bragg = settings.peaks[lattice[j]]
            out.append(wave_vector((bragg.kx * m / n, bragg.ky * m / n), shape))
        else:
            out.append(wave_vector(peak.place, shape))
    return out


def analyse(image: np.ndarray, settings: GPASettings, step: tuple[float, float] = (1.0, 1.0),
            progress: Callable[[int, int], bool] | None = None) -> GPAResult:
    """The geometric phase analysis of ``image``: the lock-in of each peak of ``settings`` (fixed or adaptive
    references), the lattice of its Bragg peaks (two or three: :func:`lattice_fields`).  ``progress(done, total)``
    after each lock-in: False stops (:class:`Cancelled`).  ValueError without peaks, or for an image too small."""
    image = np.asarray(image, dtype=float)
    if image.ndim != 2 or min(image.shape) < 8:
        raise ValueError("The geometric phase analysis needs an image of at least 8 × 8 pixels")
    if not settings.peaks:
        raise ValueError("No wave vector to analyse: choose a peak on the Fourier transform")
    if not settings.sigma > 0:
        raise ValueError("σ must be above 0")
    finite = np.isfinite(image)
    if not finite.any():
        raise ValueError("The image has no data")
    data = _prepared(np.where(finite, image, float(np.mean(image[finite]))))
    qs = peak_vectors(settings, image.shape)
    references = len(adaptive_offsets(settings.sigma, settings.span)) ** 2 if settings.adaptive else 1
    total = len(qs) * references
    done = [0]

    def tick() -> bool:
        done[0] += 1
        return progress is None or progress(done[0], total)

    waves = []
    for q in qs:
        if settings.adaptive:
            waves.append(adaptive_lockin(data, q, settings.sigma, settings.span, prepared=True, progress=tick))
        else:
            waves.append(wave_of(data, q, settings.sigma, prepared=True))
            if not tick():
                raise Cancelled()
    result = GPAResult(settings=settings, shape=image.shape, step=tuple(step), waves=waves)
    indices = settings.lattice_indices()
    if len(indices) >= 2:
        result.lattice = lattice_fields([waves[k] for k in indices], indices)
    return result


# ------------------------------------------------------------------------------- the lattice
def lattice_fields(waves: list[Wave], indices: list[int] | None = None) -> Lattice:
    """The displacement u of the atoms from the mean lattice from the phases of two or three Bragg peaks:
    φ_i = −G_i·u (Hÿtch's convention: the atom at R of the mean lattice is at R + u) — exactly from two, by least
    squares from three (a hexagonal lattice: its symmetry whole) — u from the phases unwrapped (each on the 2π branch
    of its mean in −π … π), its derivatives from the phase gradients (no unwrapping).  ValueError for peaks along one
    direction."""
    matrix = np.array([w.q for w in waves], dtype=float)
    if len(matrix) < 2 or np.linalg.matrix_rank(matrix, tol=1e-9) < 2:
        raise ValueError("The Bragg peaks are along one direction: choose peaks of different directions")
    inverse = -np.linalg.pinv(matrix)  # (2 × n): u = −G⁺·φ
    phases = []
    for w in waves:
        phi = unwrapped(np.angle(w.wave))
        phases.append(phi - 2 * math.pi * round(float(np.mean(phi)) / (2 * math.pi)))
    ux = sum(inverse[0, i] * phases[i] for i in range(len(waves)))
    uy = sum(inverse[1, i] * phases[i] for i in range(len(waves)))
    dux_col = sum(inverse[0, i] * waves[i].gx for i in range(len(waves)))
    dux_row = sum(inverse[0, i] * waves[i].gy for i in range(len(waves)))
    duy_col = sum(inverse[1, i] * waves[i].gx for i in range(len(waves)))
    duy_row = sum(inverse[1, i] * waves[i].gy for i in range(len(waves)))
    return Lattice(indices=list(indices) if indices is not None else list(range(len(waves))), ux=ux, uy=uy,
                   derivatives=(dux_col, dux_row, duy_col, duy_row))


def strain_fields(lattice: Lattice, step: tuple[float, float] = (1.0, 1.0)) -> dict[str, np.ndarray]:
    """The strain of the lattice from the derivatives of u (pixels; y downwards; ``step`` the pixel size along Y, along
    X) in physical axes (y upwards): ε_xx = ∂u_x/∂x, ε_yy = ∂u_y/∂y, ε_xy = ½(∂u_x/∂y + ∂u_y/∂x) — fractions; > 0:
    the lattice expanded against the mean lattice —, the dilatation ε_xx + ε_yy, and the rotation
    ω = ½(∂u_y/∂x − ∂u_x/∂y) (radians, counter-clockwise)."""
    py, px = step
    dux_col, dux_row, duy_col, duy_row = lattice.derivatives
    # physical: ux_phys = ux·px, uy_phys = −uy·py, x = col·px, y = −row·py
    exx = dux_col
    eyy = duy_row
    dux_dy = -(px / py) * dux_row
    duy_dx = -(py / px) * duy_col
    return {"exx": exx, "eyy": eyy, "exy": 0.5 * (dux_dy + duy_dx), "dilatation": exx + eyy,
            "rotation": 0.5 * (duy_dx - dux_dy)}


def displacement(lattice: Lattice, step: tuple[float, float] = (1.0, 1.0)) -> tuple[np.ndarray, np.ndarray]:
    """(u_x, u_y) in the length unit of ``step``, y upwards."""
    return lattice.ux * step[1], -lattice.uy * step[0]


def lattice_phase(result: GPAResult, index: int) -> np.ndarray:
    """The phase of wave ``index`` relative to the lattice, φ + Q·u (−π … π): what it would be on the mean lattice —
    the drifts and distortions of the scan taken off, as by a Lawler–Fujita correction, and its registration on the
    atoms kept (a modulation locked to the lattice: one value everywhere)."""
    wave = result.waves[index]
    lattice = result.lattice
    return np.angle(np.exp(1j * (np.angle(wave.wave) + wave.q[0] * lattice.ux + wave.q[1] * lattice.uy)))


def bragg_for(result: GPAResult, index: int) -> int | None:
    """The Bragg peak (its index in :attr:`GPAResult.waves`) a modulation is measured against: that of its
    commensurate reference, else the one nearest to it in direction (±)."""
    peak = result.settings.peaks[index]
    indices = result.lattice.indices if result.lattice is not None else result.settings.lattice_indices()
    if not indices:
        return None
    if peak.fraction is not None and 0 <= peak.fraction[2] < len(indices):
        return indices[peak.fraction[2]]
    q = result.waves[index].q
    norm = float(np.hypot(*q))
    if norm <= 0:
        return indices[0]

    def angle(k: int) -> float:
        g = result.waves[k].q
        cos = abs(float(np.dot(q, g))) / (norm * float(np.hypot(*g)) or 1.0)
        return math.acos(min(1.0, cos))

    return min(indices, key=angle)


# ------------------------------------------------------------------------------- quantities shown
def available(result: GPAResult, index: int) -> list[str]:
    """The quantities of wave ``index`` (:data:`QUANTITIES`): those needing the lattice only with it, the
    incommensurability only for a commensurate reference."""
    peak = result.settings.peaks[index]
    lattice = result.lattice is not None
    keys = []
    for key in WAVE_QUANTITIES:
        if key == "phase_lattice" and not (lattice and peak.kind == "modulation"):
            continue
        if key == "ratio" and not (peak.kind == "modulation" and bragg_for(result, index) is not None):
            continue
        if key == "incommensurability" and not (peak.fraction is not None and bragg_for(result, index) is not None):
            continue
        keys.append(key)
    return keys


def physical_vector(gx: np.ndarray, gy: np.ndarray, step: tuple[float, float]) -> tuple[np.ndarray, np.ndarray]:
    """Wave vectors (rad/pixel, y downwards) in rad per length unit of ``step``, y upwards."""
    return np.asarray(gx) / step[1], -np.asarray(gy) / step[0]


def local_wave_vector(result: GPAResult, index: int) -> tuple[np.ndarray, np.ndarray]:
    """q(r) = Q + ∇φ of wave ``index`` in rad per length unit, y upwards."""
    wave = result.waves[index]
    return physical_vector(wave.q[0] + wave.gx, wave.q[1] + wave.gy, result.step)


def wave_quantity(result: GPAResult, index: int, key: str) -> np.ndarray:
    """A quantity of wave ``index`` (:data:`WAVE_QUANTITIES`) in the units of :data:`QUANTITIES` (the signal's unit,
    rad, degrees, rad per length unit, length unit, fractions)."""
    wave = result.waves[index]
    if key == "amplitude":
        return wave.amplitude
    if key == "phase":
        return wave.phase
    if key == "phase_lattice":
        if result.lattice is None:
            raise ValueError("No lattice: choose two or three Bragg peaks")
        return lattice_phase(result, index)
    if key == "filtered":
        return wave.filtered()
    qx, qy = local_wave_vector(result, index)
    size = np.hypot(qx, qy)
    if key == "q":
        return size
    if key == "period":
        with np.errstate(divide="ignore"):
            return np.where(size > 0, 2 * math.pi / np.where(size > 0, size, 1.0), np.nan)
    if key == "direction":
        return np.degrees(np.arctan2(qy, qx))
    dqx, dqy = physical_vector(wave.gx, wave.gy, result.step)
    if key == "dqx":
        return dqx
    if key == "dqy":
        return dqy
    if key == "dq":
        return np.hypot(dqx, dqy)
    if key in ("ratio", "incommensurability"):
        bragg = bragg_for(result, index)
        if bragg is None:
            raise ValueError("No Bragg peak to measure the modulation against")
        gx, gy = local_wave_vector(result, bragg)
        g = np.hypot(gx, gy)
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = np.where(g > 0, size / np.where(g > 0, g, 1.0), np.nan)
        if key == "ratio":
            return ratio
        peak = result.settings.peaks[index]
        if peak.fraction is None:
            raise ValueError("The incommensurability needs a commensurate reference (m/n)·G")
        return ratio - abs(peak.fraction[0] / peak.fraction[1])
    raise KeyError(key)


def lattice_quantity(result: GPAResult, key: str) -> np.ndarray:
    """A quantity of the lattice (:data:`LATTICE_QUANTITIES`): u in the length unit, the strains in %, the rotation in
    degrees."""
    if result.lattice is None:
        raise ValueError("No lattice: choose two or three Bragg peaks")
    ux, uy = displacement(result.lattice, result.step)
    if key == "u":
        return np.hypot(ux, uy)
    if key == "ux":
        return ux
    if key == "uy":
        return uy
    strain = strain_fields(result.lattice, result.step)
    if key == "rotation":
        return np.degrees(strain["rotation"])
    return 100.0 * strain[key]


# ------------------------------------------------------------------------------- topological defects
def windings(wave: np.ndarray) -> np.ndarray:
    """The winding number of φ = arg A around each square of four neighbouring pixels, counter-clockwise as seen with
    y upwards: +1 / −1 where φ turns by ±2π around it (a topological defect inside), else 0 — (rows − 1, cols − 1),
    square (r, c) between rows r, r + 1 and columns c, c + 1."""
    a = np.asarray(wave, dtype=complex)
    if min(a.shape) < 2:
        return np.zeros((max(a.shape[0] - 1, 0), max(a.shape[1] - 1, 0)), dtype=int)
    # (r, c) → (r, c+1) → (r+1, c+1) → (r+1, c) → (r, c): right, down, left, up — clockwise with the rows downwards
    turn = (np.angle(a[:-1, 1:] * np.conj(a[:-1, :-1])) + np.angle(a[1:, 1:] * np.conj(a[:-1, 1:]))
            + np.angle(a[1:, :-1] * np.conj(a[1:, 1:])) + np.angle(a[:-1, :-1] * np.conj(a[1:, :-1])))
    return -np.rint(turn / (2 * math.pi)).astype(int)


def find_defects(wave: np.ndarray, sigma: float, edge: float | None = None, share: float = CORE_SHARE,
                 pair: float = PAIR_SIGMAS) -> list[Defect]:
    """The topological defects of φ = arg A (:func:`windings`) that are real: away from the edges (``edge`` pixels;
    None: :data:`EDGE_SIGMAS` σ), inside the modulation — on a circle of :data:`CORE_REACH` σ around it the amplitude
    (its lowest quarter) at least ``share`` of the modulation's typical amplitude (the :data:`TYPICAL` percentile
    inside: where it is, also when it covers only part of the image): a vortex has the modulation all around it, a
    singularity of the noise where the modulation is absent (or at its edge) does not —, and without the pairs of
    opposite charge closer than ``pair`` σ (unresolved: such a pair cancels for any loop larger than σ)."""
    from scipy import ndimage
    from scipy.spatial import cKDTree

    a = np.asarray(wave, dtype=complex)
    rows, cols = a.shape
    w = windings(a)
    r, c = np.nonzero(w)
    if not r.size:
        return []
    margin = EDGE_SIGMAS * sigma if edge is None else float(edge)
    places_r, places_c = r + 0.5, c + 0.5
    keep = ((places_r >= margin) & (places_r <= rows - 1 - margin) & (places_c >= margin)
            & (places_c <= cols - 1 - margin))
    places_r, places_c, charges = places_r[keep], places_c[keep], w[r, c][keep]
    size = np.abs(a)
    inner = size[inner_slices(a.shape, sigma)]
    typical = float(np.percentile(inner if inner.size else size, TYPICAL))
    if share > 0 and typical > 0 and len(charges):
        turns = np.linspace(0.0, 2 * math.pi, RING_POINTS, endpoint=False)
        reach = CORE_REACH * sigma
        ring_r = places_r[:, None] + reach * np.sin(turns)[None, :]
        ring_c = places_c[:, None] + reach * np.cos(turns)[None, :]
        around = ndimage.map_coordinates(size, [ring_r.ravel(), ring_c.ravel()], order=1, mode="nearest")
        around = around.reshape(ring_r.shape)
        modulated = np.percentile(around, 25, axis=1) >= share * typical
        places_r, places_c, charges = places_r[modulated], places_c[modulated], charges[modulated]
    if pair > 0 and len(charges) > 1:
        points = np.column_stack([places_r, places_c])
        tree = cKDTree(points)
        candidates = [(float(np.hypot(*(points[i] - points[j]))), i, j)
                      for i, j in tree.query_pairs(pair * sigma) if charges[i] != charges[j]]
        gone = np.zeros(len(charges), dtype=bool)
        for _distance, i, j in sorted(candidates):
            if not gone[i] and not gone[j]:
                gone[i] = gone[j] = True
        places_r, places_c, charges = places_r[~gone], places_c[~gone], charges[~gone]
    return [Defect(row=float(a_), col=float(b_), charge=int(q_)) for a_, b_, q_ in zip(places_r, places_c, charges)]


def winding_around(wave: np.ndarray, row: float, col: float, radius: float,
                   turns: np.ndarray | None = None) -> int:
    """The net winding of φ = arg A inside the square of half-side ``radius`` pixels around (row, col): the sum of the
    windings of its squares of four pixels (= the winding along its edge, counter-clockwise with y upwards);
    ``turns``: those windings (:func:`windings`), when known."""
    w = windings(wave) if turns is None else turns
    r0, r1 = max(0, int(math.floor(row - radius))), min(w.shape[0], int(math.ceil(row + radius)))
    c0, c1 = max(0, int(math.floor(col - radius))), min(w.shape[1], int(math.ceil(col + radius)))
    return int(w[r0:r1, c0:c1].sum()) if r1 > r0 and c1 > c0 else 0


def burgers_vector(result: GPAResult, defect: Defect, radius: float | None = None) -> tuple[np.ndarray, list[int]]:
    """The Burgers vector b of the lattice around a defect (in the length unit, y upwards) and the windings n_i of the
    Bragg phases there (within ``radius`` pixels; None: σ): ∮dφ_i = −G_i·∮du = 2π·n_i counter-clockwise, so
    G_i·b = −2π·n_i (least squares with three peaks)."""
    lattice = result.lattice
    if lattice is None:
        raise ValueError("No lattice: choose two or three Bragg peaks")
    radius = result.sigma if radius is None else radius
    counts = [winding_around(result.waves[k].wave, defect.row, defect.col, radius, result.windings(k))
              for k in lattice.indices]
    matrix = np.array([result.waves[k].q for k in lattice.indices], dtype=float)
    b = -np.linalg.pinv(matrix) @ (2 * math.pi * np.array(counts, dtype=float))  # pixels, y downwards
    return np.array([b[0] * result.step[1], -b[1] * result.step[0]]), counts


def coincident(first: list[Defect], second: list[Defect], distance: float) -> int:
    """How many defects of ``first`` have one of ``second`` within ``distance`` pixels."""
    if not first or not second:
        return 0
    from scipy.spatial import cKDTree

    tree = cKDTree(np.array([[d.row, d.col] for d in second]))
    found, _ = tree.query(np.array([[d.row, d.col] for d in first]), distance_upper_bound=distance)
    return int(np.sum(np.isfinite(found)))


# ------------------------------------------------------------------------------- a moiré pattern
def moire_fields(result: GPAResult) -> dict[str, np.ndarray]:
    """The local twist angle θ (degrees), uniaxial heterostrain ε (%) and moiré period (length unit) of a twisted
    bilayer from the local wave vectors k_i(r) of the three peaks of its moiré pattern (the lattice of the settings) —
    for small angles k_i = T·G_i, T = θ·J − E (J: a quarter turn, E: the heterostrain tensor), so the singular values
    s₁ ≥ s₂ of the map M taking an ideal hexagonal triple of |G| = 4π/(√3·a) onto the k_i are |√(θ² + ε_iso²) ± d|,
    d = ε(1 + ν)/2, ε_iso = ε(1 − ν)/2 (uniaxial ε, Poisson's ratio ν): θ dominating, d = (s₁ − s₂)/2 and
    θ = √(((s₁ + s₂)/2)² − ε_iso²).  ValueError without three peaks of a hexagonal moiré."""
    settings = result.settings
    lattice = result.lattice
    if lattice is None or len(lattice.indices) != 3:
        raise ValueError("The twist angle needs the three peaks of the moiré pattern (as the lattice)")
    if not settings.constant > 0:
        raise ValueError("Give the lattice constant of the layers")
    vectors = [local_wave_vector(result, k) for k in lattice.indices]  # rad per length unit, y upwards
    means = [physical_vector(*result.waves[k].q, result.step) for k in lattice.indices]
    first = math.atan2(float(means[0][1]), float(means[0][0]))
    turns = []
    for qx, qy in means:  # the ideal directions: the measured ones on a hexagonal star, each its own
        turns.append(int(round((math.atan2(float(qy), float(qx)) - first) / (math.pi / 3))) % 6)
    if len(set(turns)) != 3:
        raise ValueError("The three peaks are not those of a hexagonal moiré pattern (60° / 120° apart)")
    length = 4 * math.pi / (math.sqrt(3) * settings.constant)
    ideal = np.array([[length * math.cos(first + t * math.pi / 3), length * math.sin(first + t * math.pi / 3)]
                      for t in turns])  # (3, 2)
    left = np.linalg.pinv(ideal.T)  # (3, 2): M = K·G⁺, K and G the vectors as columns: M[a, b] = Σ_i k_i[a]·G⁺[i, b]
    kx = np.stack([v[0] for v in vectors])
    ky = np.stack([v[1] for v in vectors])
    m00 = np.tensordot(left[:, 0], kx, axes=1)
    m01 = np.tensordot(left[:, 1], kx, axes=1)
    m10 = np.tensordot(left[:, 0], ky, axes=1)
    m11 = np.tensordot(left[:, 1], ky, axes=1)
    total = m00 ** 2 + m01 ** 2 + m10 ** 2 + m11 ** 2
    det = m00 * m11 - m01 * m10
    root = np.sqrt(np.maximum(total ** 2 - 4 * det ** 2, 0.0))
    s1 = np.sqrt(np.maximum((total + root) / 2, 0.0))
    s2 = np.sqrt(np.maximum((total - root) / 2, 0.0))
    nu = settings.poisson
    d = (s1 - s2) / 2
    strain = 2 * d / (1 + nu)
    isotropic = strain * (1 - nu) / 2
    theta = np.sqrt(np.maximum(((s1 + s2) / 2) ** 2 - isotropic ** 2, 0.0))
    k_mean = np.mean([np.hypot(qx, qy) for qx, qy in vectors], axis=0)
    with np.errstate(divide="ignore"):
        period = np.where(k_mean > 0, 4 * math.pi / (math.sqrt(3) * np.where(k_mean > 0, k_mean, 1.0)), np.nan)
    return {"twist": np.degrees(theta), "heterostrain": 100.0 * strain, "moire_period": period}


# ------------------------------------------------------------------------------- two modulations compared
@dataclasses.dataclass
class Comparison:
    """The phase relation of two modulations (:func:`compare`)."""

    n: int                    # B at n·Q
    difference: np.ndarray    # φ_B − n·φ_A, −π … π
    weights: np.ndarray       # |B|·|A|ⁿ: where both are
    mean: float               # the circular mean of the difference (rad), weighted
    coherence: float          # |⟨e^{iΔ}⟩| weighted: 1 the same difference everywhere, 0 none
    spread: float             # the circular standard deviation √(−2 ln coherence) (rad)
    correlation: float        # Pearson's correlation of the amplitudes |A| and |B| (inside)


def circular_mean(angles: np.ndarray, weights: np.ndarray | None = None) -> tuple[float, float]:
    """(the circular mean of ``angles`` (rad), the coherence |⟨e^{iθ}⟩|), weighted; NaN values left out."""
    angles = np.asarray(angles, dtype=float)
    weights = np.ones_like(angles) if weights is None else np.asarray(weights, dtype=float)
    ok = np.isfinite(angles) & np.isfinite(weights)
    total = float(np.sum(weights[ok]))
    if not ok.any() or total <= 0:
        return math.nan, math.nan
    vector = np.sum(weights[ok] * np.exp(1j * angles[ok])) / total
    return float(np.angle(vector)), float(abs(vector))


def compare(wave_a: np.ndarray, wave_b: np.ndarray, n: int, sigma: float) -> Comparison:
    """The phase difference φ_B − n·φ_A of two lock-ins of one frame — B made at n·Q_A, so that it does not depend on
    the origin — as arg(B·(A*)ⁿ) (no unwrapping), its weighted circular mean, coherence and spread, and the
    correlation of the amplitudes, inside (:func:`inner_slices`)."""
    a = np.asarray(wave_a, dtype=complex)
    b = np.asarray(wave_b, dtype=complex)
    if a.shape != b.shape:
        raise ValueError("The two maps compared must have the same number of pixels")
    product = b * np.conj(a) ** int(n)
    difference = np.angle(product)
    weights = np.abs(product)
    inner = inner_slices(a.shape, sigma)
    mean, coherence = circular_mean(difference[inner], weights[inner])
    coherence = min(coherence, 1.0) if math.isfinite(coherence) else coherence
    spread = math.sqrt(max(0.0, -2 * math.log(coherence))) if coherence > 0 else math.inf
    first, second = np.abs(a[inner]).ravel(), np.abs(b[inner]).ravel()
    correlation = float(np.corrcoef(first, second)[0, 1]) if first.size > 1 and np.std(first) > 0 and \
        np.std(second) > 0 else math.nan
    return Comparison(n=int(n), difference=difference, weights=weights, mean=mean, coherence=coherence,
                      spread=spread, correlation=correlation)


# ------------------------------------------------------------------------------- finding the peaks
def snap_peak(image: np.ndarray, row: float, col: float, radius: int = CLICK_RADIUS,
              modulus: np.ndarray | None = None) -> tuple[tuple[float, float], float] | None:
    """The peak of the image's transform nearest to (row, col) — a click on its picture (rows downwards, q = 0 at
    n // 2) —: the strongest point within ``radius`` pixels, its centre (:func:`.drift.peak_centre`) set to the mean
    wave vector of the modulation in the image (:func:`.drift.refined_peak`); with how many times it stands above its
    surroundings (their median).  A weak peak is taken too (a PDW's may be): its contrast tells.  ``modulus``: the
    transform to look in (e.g. of every map of a stack: :func:`stack_modulus`; default: the image's).  None off the
    transform, or at q = 0 (no modulation)."""
    modulus = transform_modulus(image) if modulus is None else modulus
    rows, cols = modulus.shape
    r, c = peak_near(modulus, row, col, 2 * radius + 1)
    ri, ci = int(round(r)), int(round(c))
    if not (0 <= ri < rows and 0 <= ci < cols) or math.hypot(r - rows // 2, c - cols // 2) < 1.5:
        return None
    contrast = peak_contrast(modulus, ri, ci, radius)
    r, c = peak_centre(modulus, r, c)
    if math.hypot(r - rows // 2, c - cols // 2) < 1.5:
        return None
    return refined_peak(image, (c - cols // 2, r - rows // 2)), contrast


def peak_contrast(modulus: np.ndarray, row: int, col: int, radius: int = CLICK_RADIUS) -> float:
    """The transform at (row, col) over the median of its surroundings (within 4 × ``radius`` pixels) — 0 where the
    transform is 0 (a map without data)."""
    reach = 4 * radius
    around = modulus[max(0, row - reach):row + reach + 1, max(0, col - reach):col + reach + 1]
    median = float(np.median(around))
    value = float(modulus[row, col])
    if not value > 0:
        return 0.0
    return value / median if median > 0 else math.inf


def stack_modulus(cube: np.ndarray) -> np.ndarray:
    """The transform of every map of a stack (rows × columns × energies) together: √⟨|F|²⟩ over the maps with data
    (:func:`.drift.transform_modulus` of each) — a modulation present at some energies stands out, and one whose
    contrast reverses with the energy does not cancel (as in the transform of the maps' mean)."""
    cube = np.asarray(cube, dtype=float)
    total, count = None, 0
    for e in range(cube.shape[2]):
        layer = cube[:, :, e]
        finite = np.isfinite(layer)
        if finite.mean() < 0.5:
            continue
        modulus = transform_modulus(np.where(finite, layer, float(np.mean(layer[finite]))))
        total = modulus ** 2 if total is None else total + modulus ** 2
        count += 1
    if total is None:
        return np.zeros(cube.shape[:2])
    return np.sqrt(total / count)


def transform_picture(modulus: np.ndarray) -> np.ndarray:
    """log₁₀ of a transform's modulus over its median (as :func:`.lawler_fujita.transform_picture`)."""
    floor = float(np.percentile(modulus, 50)) or float(modulus.max()) or 1.0
    return np.log10(1.0 + modulus / floor)


def find_modulations(image: np.ndarray, bragg: list[tuple[float, float]] | None = None, count: int = 3,
                     contrast: float = PEAK_CONTRAST, modulus: np.ndarray | None = None
                     ) -> list[tuple[tuple[float, float], float]]:
    """The strongest peaks of the transform of different directions (± one) that are not the lattice's: with Bragg
    peaks, between :data:`FIND_RANGE` of their |G| (a CDW, a PDW: inside the first Bragg ring; their harmonics and
    the slow background left out); without, beyond :data:`.drift.CENTRE_EXCLUDED` of the Nyquist q — each standing
    ``contrast`` times above its surroundings and at least :data:`FIND_SHARE` of the strongest, at least
    :data:`SAME_DIRECTION` degrees from the others, its centre set to the modulation's mean wave vector in the image,
    of the two ±Q the one pointing right (−90° < angle ≤ 90°: phases of a fixed sign convention).  ``modulus``: the
    transform to look in (default: the image's; a stack's: :func:`stack_modulus`).  [(peak, contrast)], at most
    ``count``."""
    from scipy import ndimage

    modulus = transform_modulus(image) if modulus is None else np.asarray(modulus, dtype=float)
    rows, cols = modulus.shape
    ky, kx = np.indices(modulus.shape, dtype=float)
    ky -= rows // 2
    kx -= cols // 2
    length = np.hypot(kx / cols, ky / rows)  # (∝ |q|)
    if bragg:
        g = float(np.mean([math.hypot(p[0] / cols, p[1] / rows) for p in bragg]))
        allowed = (length >= FIND_RANGE[0] * g) & (length <= FIND_RANGE[1] * g)
    else:
        allowed = np.hypot(kx / max(cols / 2, 1), ky / max(rows / 2, 1)) > CENTRE_EXCLUDED
    smooth = ndimage.gaussian_filter(modulus, 1.0)
    tops = (smooth == ndimage.maximum_filter(smooth, size=2 * CLICK_RADIUS + 1)) & allowed & (ky <= 0)  # (one of ±)
    places = np.argwhere(tops)
    order = np.argsort(smooth[tops])[::-1]
    found: list[tuple[tuple[float, float], float]] = []
    angles: list[float] = []
    values = smooth[tops][order]
    for k, value in zip(order, values):
        if len(found) >= count or (found and value < FIND_SHARE * values[0]):
            break  # (the rest are weaker)
        r, c = (int(v) for v in places[k])
        strength = peak_contrast(modulus, r, c)
        if strength < contrast:
            continue
        direction = math.degrees(math.atan2(-(r - rows // 2), c - cols // 2))
        if any(abs((direction - a + 90.0) % 180.0 - 90.0) < SAME_DIRECTION for a in angles):
            continue
        fr, fc = peak_centre(modulus, r, c)
        kx, ky = refined_peak(image, (fc - cols // 2, fr - rows // 2), largest=MAX_REFINEMENT)
        if kx < 0 or (kx == 0 and ky > 0):  # (pointing right; straight up when along y — rows downwards)
            kx, ky = -kx, -ky
        found.append(((float(kx), float(ky)), strength))
        angles.append(direction)
    return found


def default_peaks(image: np.ndarray, step: tuple[float, float] = (1.0, 1.0), modulations: bool = True,
                  modulus: np.ndarray | None = None) -> list[Peak]:
    """The peaks to start from: the Bragg peaks of the lattice (two, three for a hexagonal one:
    :func:`.drift.lattice_peaks` — only when they make one lattice, :func:`.drift.lattice_kind`: the two strongest
    peaks of a map without a lattice, e.g. a gap map's modulation and noise, are not one) and the strongest modulations
    (:func:`find_modulations`; in ``modulus`` when given, e.g. a stack's :func:`stack_modulus`)."""
    image = np.asarray(image, dtype=float)
    if not np.isfinite(image).any():
        return []
    bragg = lattice_peaks(image, step)
    if len(bragg) >= 2 and lattice_kind(bragg[:3], image.shape, step) is None:
        bragg = []
    own = transform_modulus(image)
    rows, cols = own.shape

    def strength(place: tuple[float, float]) -> float:
        r, c = int(round(place[1])) + rows // 2, int(round(place[0])) + cols // 2
        return peak_contrast(own, r, c) if 0 <= r < rows and 0 <= c < cols else math.nan

    peaks = [Peak(name=f"G{subscript(k + 1)}", kx=p[0], ky=p[1], kind="lattice", contrast=strength(p))
             for k, p in enumerate(bragg)]
    if modulations:
        for k, (p, strength) in enumerate(find_modulations(image, bragg, modulus=modulus)):
            peaks.append(Peak(name=f"Q{subscript(k + 1)}", kx=p[0], ky=p[1], contrast=strength))
    return peaks


def subscript(number: int) -> str:
    """``number`` in subscript digits (G₁, Q₂...)."""
    return str(number).translate(str.maketrans("0123456789-", "₀₁₂₃₄₅₆₇₈₉₋"))


def default_sigma(peaks: list[Peak], shape: tuple[int, int], periods: float = PERIODS) -> float:
    """σ at first (pixels): ``periods`` periods of the longest wave analysed (commensurate references from their Bragg
    peak; at least 2 pixels)."""
    lengths = [float(np.hypot(*q)) for q in peak_vectors(GPASettings(peaks=list(peaks), sigma=1.0), shape)]
    lengths = [k for k in lengths if k > 0]
    return max(2.0, periods * 2 * math.pi / min(lengths)) if lengths else 8.0


# ------------------------------------------------------------------------------- against the energy
def downsampling(sigma: float) -> int:
    """A lock-in, smooth over σ, kept every this many pixels without loss (half σ, at least 1)."""
    return max(1, int(sigma // 2))


def energy_curves(cube: np.ndarray, qs: list[np.ndarray], sigma: float, adaptive: bool = False,
                  span: float = ADAPTIVE_SPAN, progress: Callable[[int, int], bool] | None = None
                  ) -> list[np.ndarray]:
    """The lock-in of each wave vector ``qs`` in every map of ``cube`` (rows × columns × energies), kept inside
    (:func:`inner_slices`) every :func:`downsampling` pixels — enough for the curves against the energy
    (:func:`curves_of`): [complex (rows', columns', energies) per wave vector].  ``progress(done, total)`` after each
    map: False stops (:class:`Cancelled`)."""
    cube = np.asarray(cube, dtype=float)
    rows, cols, count = cube.shape
    inner = inner_slices((rows, cols), sigma)
    every = downsampling(sigma)
    kept = np.zeros((rows, cols))[inner][::every, ::every].shape
    out: list[list[np.ndarray]] = [[] for _ in qs]
    for e in range(count):
        layer = cube[:, :, e]
        finite = np.isfinite(layer)
        if not finite.any():
            for k in range(len(qs)):
                out[k].append(np.full(kept, np.nan, dtype=complex))
        else:
            data = _prepared(np.where(finite, layer, float(np.mean(layer[finite]))))
            for k, q in enumerate(qs):
                a = adaptive_lockin(data, q, sigma, span, prepared=True).wave if adaptive else \
                    lockin(data, q, sigma, prepared=True)
                out[k].append(a[inner][::every, ::every])
        if progress is not None and not progress(e + 1, count):
            raise Cancelled()
    return [np.stack(layers, axis=2) for layers in out]


def curves_of(stack: np.ndarray, reference: int | str = 0, energies: np.ndarray | None = None,
              signal: np.ndarray | None = None) -> dict[str, np.ndarray]:
    """Curves against the energy of the lock-ins of one wave vector in every map (:func:`energy_curves`):

    * "amplitude": the mean amplitude 2⟨|A|⟩ (the signal's unit);
    * "relative": that ÷ the mean of the map (``signal``: the mean of each map) — the depth of the modulation;
    * "phase": the phase of each map against the map ``reference`` (an index), or against the map at the opposite
      energy (``reference`` = "opposite", with ``energies``): arg Σ A(E)·A*(E_ref) (rad) — continuous along the
      energy (no 2π jumps: a phase of π stays at π, not flipping to −π with the noise), its median within −π … π;
    * "coherence": |Σ A(E)·A*(E_ref)| / Σ |A(E)|·|A(E_ref)|: 1 when that phase difference is the same everywhere."""
    a = np.asarray(stack, dtype=complex)
    count = a.shape[2]
    size = np.abs(a)
    amplitude = 2.0 * np.array([np.nanmean(size[:, :, e]) if np.isfinite(size[:, :, e]).any() else np.nan
                                for e in range(count)])
    if reference == "opposite":
        if energies is None:
            raise ValueError("The energies are needed for the phase against the opposite energy")
        e_values = np.asarray(energies, dtype=float)
        partners = [int(np.nanargmin(np.abs(e_values + e))) for e in e_values]
    else:
        partners = [int(reference)] * count
    phase, coherence = np.full(count, np.nan), np.full(count, np.nan)
    for e in range(count):
        other = a[:, :, partners[e]]
        product = a[:, :, e] * np.conj(other)
        ok = np.isfinite(product)
        if not ok.any():
            continue
        total = np.sum(product[ok])
        norm = float(np.sum(np.abs(product[ok])))
        phase[e] = float(np.angle(total))
        coherence[e] = float(abs(total) / norm) if norm > 0 else np.nan
    out = {"amplitude": amplitude, "phase": continuous(phase), "coherence": coherence}
    if signal is not None:
        mean = np.asarray(signal, dtype=float)
        with np.errstate(divide="ignore", invalid="ignore"):
            out["relative"] = np.where(mean != 0, amplitude / np.abs(mean), np.nan)
    return out


def continuous(phase: np.ndarray) -> np.ndarray:
    """A phase curve without its 2π jumps (unwrapped over its values, NaN skipped), shifted by a multiple of 2π so
    that its median is within −π … π."""
    out = np.array(phase, dtype=float)
    finite = np.isfinite(out)
    if finite.sum() > 1:
        values = np.unwrap(out[finite])
        out[finite] = values - 2 * math.pi * round(float(np.median(values)) / (2 * math.pi))
    return out


def stack_maps(cube: np.ndarray, q: np.ndarray, sigma: float, adaptive: bool = False, span: float = ADAPTIVE_SPAN,
               progress: Callable[[int, int], bool] | None = None) -> tuple[np.ndarray, np.ndarray]:
    """The amplitude and phase of wave vector ``q`` in every map of ``cube`` (rows × columns × energies), each
    (rows, columns, energies) — maps without data: NaN.  ``progress(done, total)`` after each map: False stops."""
    cube = np.asarray(cube, dtype=float)
    rows, cols, count = cube.shape
    amplitude = np.full(cube.shape, np.nan)
    phase = np.full(cube.shape, np.nan)
    for e in range(count):
        layer = cube[:, :, e]
        finite = np.isfinite(layer)
        if finite.any():
            data = _prepared(np.where(finite, layer, float(np.mean(layer[finite]))))
            a = adaptive_lockin(data, q, sigma, span, prepared=True).wave if adaptive else \
                lockin(data, q, sigma, prepared=True)
            amplitude[:, :, e] = 2.0 * np.abs(a)
            phase[:, :, e] = np.angle(a)
        if progress is not None and not progress(e + 1, count):
            raise Cancelled()
    return amplitude, phase


# ------------------------------------------------------------------------------- the gap map of a grid
GAP_QUANTITIES: dict[str, tuple[str, str]] = {  # key -> (name, unit kind: "energy" or "signal" or "")
    "delta": ("Δ = (E₊ − E₋)/2 (gap)", "energy"),
    "plus": ("Δ₊ (coherence peak above)", "energy"),
    "minus": ("Δ₋ (coherence peak below)", "energy"),
    "centre": ("(E₊ + E₋)/2 (centre of the gap)", "energy"),
    "height_plus": ("Height of the peak above", "signal"),
    "height_minus": ("Height of the peak below", "signal"),
    "asymmetry": ("Peak height ratio above / below", ""),
    "zero": ("Signal at the centre of the gap", "signal"),
}
GAP_MEANINGS: dict[str, str] = {  # what each quantity means: shown under the mouse
    "delta": "The gap: half the distance between the coherence peaks E₊ above and E₋ below the centre",
    "plus": "How far the coherence peak above is from the centre given: E₊ − centre",
    "minus": "How far the coherence peak below is from the centre given: centre − E₋",
    "centre": "The middle of the two coherence peaks, (E₊ + E₋)/2: where the gap is centred (≠ the centre given: an "
              "asymmetric gap or a bias offset)",
    "height_plus": "The signal at the top of the coherence peak above, in the grid's unit",
    "height_minus": "The signal at the top of the coherence peak below, in the grid's unit",
    "asymmetry": "The height of the peak above over that of the peak below: 1 for a particle-hole symmetric gap",
    "zero": "The signal at the centre given (inside the gap): how deep the gap is",
}


def _vertex(x: np.ndarray, y: np.ndarray, k: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The top of the parabola through the points k − 1, k, k + 1 of each spectrum (x: the energies; y: (spectra,
    points); k: the index of each maximum, inside): (its place, its height)."""
    x0, x1, x2 = x[k - 1], x[k], x[k + 1]
    rows = np.arange(len(k))
    y0, y1, y2 = y[rows, k - 1], y[rows, k], y[rows, k + 1]
    d01, d12, d02 = x0 - x1, x1 - x2, x0 - x2
    with np.errstate(divide="ignore", invalid="ignore"):
        # y = a(x − x1)² + b(x − x1) + y1 through the three points
        s0 = (y0 - y1) / d01
        s2 = (y2 - y1) / (-d12)
        a = (s0 - s2) / d02
        b = s0 - a * d01
        top = np.where(a < 0, x1 - b / (2 * a), x1)
        height = np.where(a < 0, y1 - b ** 2 / (4 * a), y1)
    inside = (top >= np.minimum(x0, x2)) & (top <= np.maximum(x0, x2)) & np.isfinite(top)
    return np.where(inside, top, x1), np.where(inside, height, y1)


def gap_map(cube: np.ndarray, energies: np.ndarray, low: float, high: float, centre: float = 0.0,
            smooth: float = GAP_SMOOTH) -> dict[str, np.ndarray]:
    """The gap of every spectrum of a grid from its coherence peaks: the highest point of the signal with the energy
    between ``low`` and ``high`` above ``centre`` (E₊), and between them below it (E₋) — each refined by a parabola
    through it and its neighbours; NaN when the highest point is at an end of the range (no peak inside) —:
    Δ = (E₊ − E₋)/2, Δ₊ = E₊ − centre, Δ₋ = centre − E₋, the centre (E₊ + E₋)/2, the heights of the peaks, their ratio
    and the signal at ``centre`` (:data:`GAP_QUANTITIES`; maps of rows × columns).  ``cube``: rows × columns ×
    energies (ascending); ``smooth``: the spectra smoothed first over that many points (Gaussian σ)."""
    cube = np.asarray(cube, dtype=float)
    x = np.asarray(energies, dtype=float)
    if cube.ndim != 3 or cube.shape[2] != len(x):
        raise ValueError("The grid and its energies do not match")
    if not 0 <= low < high:
        raise ValueError("The range of the coherence peaks must be 0 ≤ from < to")
    rows, cols, count = cube.shape
    y = cube.reshape(-1, count)
    if smooth > 0:
        from scipy.ndimage import gaussian_filter1d

        filled = np.where(np.isfinite(y), y, np.nanmean(y, axis=1, keepdims=True))
        y = gaussian_filter1d(filled, float(smooth), axis=1, mode="nearest")
    out = {}
    for side, sign in (("plus", 1.0), ("minus", -1.0)):
        offset = sign * (x - centre)
        chosen = np.flatnonzero((offset >= low) & (offset <= high) & np.isfinite(x))
        if chosen.size < 3:
            raise ValueError(f"Fewer than 3 energies between {low:g} and {high:g} {'above' if sign > 0 else 'below'} "
                             "the centre: widen the range")
        part = y[:, chosen]
        blank = ~np.isfinite(part).any(axis=1)
        k = np.argmax(np.where(np.isfinite(part), part, -np.inf), axis=1)
        edge = (k == 0) | (k == chosen.size - 1) | blank
        k = np.clip(k, 1, chosen.size - 2)
        place, height = _vertex(x[chosen], part, k)
        out[f"E_{side}"] = np.where(edge, np.nan, place).reshape(rows, cols)
        out[f"height_{side}"] = np.where(edge, np.nan, height).reshape(rows, cols)
    e_plus, e_minus = out.pop("E_plus"), out.pop("E_minus")
    out["delta"] = (e_plus - e_minus) / 2
    out["plus"] = e_plus - centre
    out["minus"] = centre - e_minus
    out["centre"] = (e_plus + e_minus) / 2
    with np.errstate(divide="ignore", invalid="ignore"):
        out["asymmetry"] = out["height_plus"] / out["height_minus"]
    order = np.argsort(x)
    zero = np.array([np.interp(centre, x[order], spectrum[order]) if np.isfinite(spectrum).all() else np.nan
                     for spectrum in y])
    out["zero"] = zero.reshape(rows, cols)
    return {key: out[key] for key in GAP_QUANTITIES}
