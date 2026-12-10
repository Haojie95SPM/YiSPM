# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Magnetic force microscopy (Advanced process ▸ Magnetic force microscopy), no GUI code.

* :func:`force_gradient` — an MFM signal (phase, frequency shift or amplitude, as measured in the lift pass) as the
  force gradient F′ = ∂F_z/∂z on the tip, from the cantilever's spring constant, quality factor, frequency, amplitude;
* :func:`shift_height` — the image moved to another lift height: a field above its sources decays as e^{−k z} for each
  wave number k (away: blurred; closer: sharpened, with a regularisation that keeps the noise from blowing up);
* :func:`height_difference` — the lift height difference between two images of one area (the far one ≈ the near one
  moved away), with the residual against the shift;
* :func:`tilt_correction` — the effect of a cantilever tilted from the normal (the tip senses derivatives along its
  axis, not along z) taken away, or added;
* :func:`perpendicular_field`, :func:`parallel_field`, :func:`current_stripe_field`, :func:`probe_response` — the
  stray field (H_z, H_x, ∂H_z/∂z, ∂²H_z/∂z²) above perpendicular media (domains given by an image), longitudinal media
  (bits along x) and a current-carrying stripe, and the force and force gradient on a tip (point charge, point dipole,
  or a magnetised bar);
* :func:`transfer_function`, :func:`deconvolve` — the tip transfer function from an image of a reference sample and
  its calculated field (Wiener-regularised), and a field recovered from an image with it;
* :func:`separate_signals` — two images with opposite tip (or sample) magnetisation: the magnetic part (half their
  difference) and the rest — electrostatic, topographic crosstalk — (half their sum), the second image aligned first;
* :func:`domain_statistics` — the domains of an image: up / down share, domain wall length and density, the mean
  domain width, the period from the Fourier transform, the domains and the bubbles (skyrmions) with their sizes.

Lengths are in metres (``pixel`` = (size along Y, size along X)), fields in A/m, forces in N, wave numbers k in rad/m.
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np

MU_0 = 1.25663706212e-6  # N/A²

SIGNALS = {"phase_deg": "Phase (degrees)", "phase_rad": "Phase (radians)", "frequency": "Frequency shift",
           "amplitude": "Amplitude"}
GRADIENT_OUTPUTS = {"gradient": "Force gradient F′ (N/m)", "mfm": "F′/μ0 (A²/m)",
                    "mfm_area": "F′/(μ0·pixel area) (A²/m³)"}
GRADIENT_UNITS = {"gradient": "N/m", "mfm": "A²/m", "mfm_area": "A²/m³"}
REFERENCES = {"median": "The median of the image", "mean": "The mean of the image", "none": "Zero (as measured)"}


# ------------------------------------------------------------------ force gradient
def signal_kind(unit: str) -> str:
    """The kind of MFM signal a channel's unit suggests (degrees, radians, Hz; else an amplitude)."""
    text = (unit or "").strip().lower()
    if text in ("°", "deg", "degree", "degrees"):
        return "phase_deg"
    if text in ("rad", "radian", "radians"):
        return "phase_rad"
    if text.endswith("hz"):
        return "frequency"
    return "amplitude"


def force_gradient(values: np.ndarray, kind: str, spring: float, quality: float = 1.0, frequency: float = 1.0,
                   amplitude: float = 1.0, sign: float = -1.0, reference: str = "median", output: str = "gradient",
                   pixel_area: float = 1.0) -> np.ndarray:
    """The force gradient F′ = ∂F_z/∂z from an MFM signal (in SI: radians or degrees, Hz, V or m), less its
    ``reference`` (median, mean or none — the signal without a force):

    phase: F′ = s·(k/Q)·Δφ (Δφ in radians); frequency shift: F′ = s·2k·Δf/f0; amplitude (slope detection at the
    steepest point of the resonance): F′ = s·3√3·k·ΔA/(2·A0·Q); s = ``sign`` (−1: the free oscillation's sign
    convention — an attractive gradient lowers the frequency and the phase).  ``output`` "mfm": F′/μ0 (A²/m),
    "mfm_area": F′/(μ0·``pixel_area``) (A²/m³).  ValueError for a spring constant, quality factor, frequency or
    amplitude ≤ 0 that is needed."""
    z = np.asarray(values, dtype=float)
    finite = z[np.isfinite(z)]
    offset = {"median": float(np.median(finite)) if finite.size else 0.0,
              "mean": float(np.mean(finite)) if finite.size else 0.0, "none": 0.0}[reference]
    delta = z - offset
    if spring <= 0:
        raise ValueError("The spring constant must be above 0")
    if kind in ("phase_deg", "phase_rad"):
        if quality <= 0:
            raise ValueError("The quality factor must be above 0")
        phase = np.radians(delta) if kind == "phase_deg" else delta
        result = sign * spring / quality * phase
    elif kind == "frequency":
        if frequency <= 0:
            raise ValueError("The resonance frequency must be above 0")
        result = sign * 2.0 * spring * delta / frequency
    elif kind == "amplitude":
        if quality <= 0 or amplitude <= 0:
            raise ValueError("The quality factor and the free amplitude must be above 0")
        result = sign * 3.0 * math.sqrt(3.0) * spring * delta / (2.0 * amplitude * quality)
    else:
        raise ValueError(f"Unknown MFM signal {kind!r}")
    if output == "mfm":
        result = result / MU_0
    elif output == "mfm_area":
        result = result / (MU_0 * pixel_area)
    return result


# ------------------------------------------------------------------ Fourier helpers
def wave_numbers(shape: tuple[int, int], pixel: tuple[float, float]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(kx, ky, |k|) in rad per length of the FFT of an image of ``shape``, pixels of ``pixel`` (y, x)."""
    rows, cols = shape
    kx = 2 * math.pi * np.fft.fftfreq(cols, pixel[1])[None, :]
    ky = 2 * math.pi * np.fft.fftfreq(rows, pixel[0])[:, None]
    kx, ky = np.broadcast_arrays(kx, ky)
    return kx, ky, np.hypot(kx, ky)


def _filled(z: np.ndarray) -> np.ndarray:
    z = np.asarray(z, dtype=float)
    finite = np.isfinite(z)
    return np.where(finite, z, float(np.mean(z[finite])) if finite.any() else 0.0)


def fourier_filter(z: np.ndarray, pixel: tuple[float, float], transfer, mirror: bool = True) -> np.ndarray:
    """``z`` filtered in Fourier space: Z(k)·transfer(kx, ky, k).  ``mirror``: the image extended by its mirror images
    first (2 × 2 times larger, continuous at its edges: no ringing from the edges), the result cut back.  Pixels without
    data stay without."""
    z = np.asarray(z, dtype=float)
    data = _filled(z)
    rows, cols = data.shape
    if mirror:
        data = np.block([[data, data[:, ::-1]], [data[::-1, :], data[::-1, ::-1]]])
    kx, ky, k = wave_numbers(data.shape, pixel)
    result = np.real(np.fft.ifft2(np.fft.fft2(data) * transfer(kx, ky, k)))[:rows, :cols]
    return np.where(np.isfinite(z), result, np.nan)


# --------------------------------------------------------------------- lift height
def shift_transfer(dz: float, regularisation: float = 1e-3):
    """The transfer of a move of the observation plane by ``dz`` (> 0: away from the sample): e^{−k·dz}; towards the
    sample (dz < 0) the inverse of the move away, regularised: e^{−k|dz|} / (e^{−2k|dz|} + α) — e^{k|dz|} where the
    signal is strong, at most 1/(2√α) where noise would grow without bound."""
    def transfer(_kx, _ky, k):
        if dz >= 0:
            return np.exp(-k * dz)
        decay = np.exp(-k * abs(dz))
        return decay / (decay * decay + max(regularisation, 1e-15))
    return transfer


def shift_height(z: np.ndarray, pixel: tuple[float, float], dz: float, regularisation: float = 1e-3,
                 mirror: bool = True) -> np.ndarray:
    """The image (a field, a force gradient, a phase…) as it would be ``dz`` higher (> 0) or lower (< 0)
    (:func:`shift_transfer`)."""
    return fourier_filter(z, pixel, shift_transfer(dz, regularisation), mirror)


@dataclasses.dataclass
class HeightDifference:
    """:func:`height_difference`: the shift found, the shifts tried and the residual of each (relative: 0 … 1), the
    scale found (1 when not fitted)."""

    shift: float
    shifts: np.ndarray
    residuals: np.ndarray
    scale: float


def height_difference(near: np.ndarray, far: np.ndarray, pixel: tuple[float, float], start: float, stop: float,
                      scale: bool = False, count: int = 241) -> HeightDifference:
    """The lift height difference Δz between two images of one area, ``far`` measured higher than ``near``: the Δz that
    makes e^{−kΔz}·N(k) closest to F(k) — the residual Σ|s·e^{−kΔz}N − F|² / Σ|F|² over k ≠ 0, the images' means
    taken away and a Hann window over both (against the streaks of their edges: of the treatments of the edges tried,
    the least biased on images cut out of a larger area) — tried at ``count`` values from ``start`` to ``stop`` and
    refined by the parabola through the best and its neighbours.  ``scale``: a factor s fitted too (least squares, for
    each Δz), when the two images are not on one scale (another tip moment, another gain); else s = 1 — a scale and a
    shift look alike for a pattern of one period, so Δz is then less precise (found a little smaller)."""
    from .fourier2d import window_array

    a, b = _filled(near), _filled(far)
    if a.shape != b.shape:
        raise ValueError("The two images must have the same number of pixels")
    window = window_array(a.shape, "hann1")
    na = np.fft.fft2((a - a.mean()) * window)
    fb = np.fft.fft2((b - b.mean()) * window)
    _kx, _ky, k = wave_numbers(a.shape, pixel)
    keep = k > 0
    na, fb, k = na[keep], fb[keep], k[keep]
    norm = float(np.sum(np.abs(fb) ** 2)) or 1.0
    shifts = np.linspace(float(start), float(stop), max(3, int(count)))
    residuals, scales = [], []
    for dz in shifts:
        moved = na * np.exp(-k * dz)
        s = 1.0
        if scale:
            power = float(np.sum(np.abs(moved) ** 2))
            s = float(np.real(np.sum(np.conj(moved) * fb))) / power if power > 0 else 1.0
        residuals.append(float(np.sum(np.abs(s * moved - fb) ** 2)) / norm)
        scales.append(s)
    residuals = np.array(residuals)
    best = int(np.argmin(residuals))
    shift = float(shifts[best])
    if 0 < best < len(shifts) - 1:
        left, middle, right = residuals[best - 1:best + 2]
        bend = left - 2 * middle + right
        if bend > 0:
            shift += float(np.clip(0.5 * (left - right) / bend, -0.5, 0.5)) * float(shifts[1] - shifts[0])
    return HeightDifference(shift=shift, shifts=shifts, residuals=residuals, scale=float(scales[best]))


# ---------------------------------------------------------------- cantilever tilt
TILT_PROBES = {2: "Point charge (F′ ∝ ∂²/∂n²)", 3: "Point dipole (F′ ∝ ∂³/∂n³)"}


def tilt_factor(kx: np.ndarray, ky: np.ndarray, k: np.ndarray, angle: float, along: str = "x",
                power: int = 2) -> np.ndarray:
    """The factor a tip tilted by ``angle`` degrees (towards +``along``) multiplies each wave of the vertical signal
    by: each derivative along its axis n = (sin θ, cos θ) of a field decaying as e^{−kz} is −k·(cos θ − i·sin θ·k_a/k)
    instead of −k (k_a: the wave vector's component along the tilt), and the signal has ``power`` of them (a point
    charge: 2, a point dipole: 3)."""
    theta = math.radians(angle)
    along_k = kx if along == "x" else ky
    with np.errstate(invalid="ignore", divide="ignore"):
        ratio = np.where(k > 0, along_k / np.where(k > 0, k, 1.0), 0.0)
    return (math.cos(theta) - 1j * math.sin(theta) * ratio) ** int(power)


def tilt_correction(z: np.ndarray, pixel: tuple[float, float], angle: float, along: str = "x", power: int = 2,
                    undo: bool = True, floor: float = 0.05, mirror: bool = True) -> np.ndarray:
    """The image without the cantilever tilt (``undo``: divided by :func:`tilt_factor`, regularised so that no wave
    is enhanced more than 1/``floor``) or with it (multiplied: the image a tilted tip would give)."""
    def transfer(kx, ky, k):
        factor = tilt_factor(kx, ky, k, angle, along, power)
        if not undo:
            return factor
        size = np.abs(factor) ** 2
        return np.conj(factor) / np.maximum(size, floor * floor)
    return fourier_filter(z, pixel, transfer, mirror)


# -------------------------------------------------------------------- stray fields
COMPONENTS = {"hz": "H_z", "hx": "H_x", "dhz": "∂H_z/∂z", "d2hz": "∂²H_z/∂z²"}
COMPONENT_UNITS = {"hz": "A/m", "hx": "A/m", "dhz": "A/m²", "d2hz": "A/m³"}


def magnetisation_pattern(z: np.ndarray, how: str = "median", mask: np.ndarray | None = None) -> np.ndarray:
    """The perpendicular magnetisation m_z (−1 … 1) of an image of the domains: +1 above the median / above 0 / inside
    the mask, else −1; or ``how`` "values": the values scaled linearly onto −1 … 1."""
    data = _filled(z)
    if how == "mask":
        if mask is None:
            raise ValueError("The image has no mask: choose another way to find the domains")
        return np.where(np.asarray(mask, dtype=bool), 1.0, -1.0)
    if how == "values":
        low, high = float(np.min(data)), float(np.max(data))
        return 2.0 * (data - low) / (high - low) - 1.0 if high > low else np.zeros(data.shape)
    level = float(np.median(data)) if how == "median" else 0.0
    return np.where(data > level, 1.0, -1.0)


def _wall_kernel(shape: tuple[int, int], pixel: tuple[float, float], width: float) -> np.ndarray:
    """The Fourier transform of the domain wall profile: m across a wall varies as tanh(π·x/δ) (a Bloch wall of width
    δ = π√(A/K)), i.e. a sharp step convolved with the normalised 1/cosh²(π·r/δ)."""
    rows, cols = shape
    y = (np.fft.fftfreq(rows) * rows * pixel[0])[:, None]
    x = (np.fft.fftfreq(cols) * cols * pixel[1])[None, :]
    kernel = 1.0 / np.cosh(np.pi * np.hypot(x, y) / width) ** 2
    return np.fft.fft2(kernel / kernel.sum())


def perpendicular_field(m: np.ndarray, pixel: tuple[float, float], height: float, thickness: float,
                        magnetisation: float, component: str = "hz", wall_width: float = 0.0) -> np.ndarray:
    """The stray field at ``height`` above a film of ``thickness`` magnetised perpendicularly, m_z = ±1 times
    ``magnetisation`` M_s (A/m) as the image ``m`` gives (periodic over the image): its surface charges ±M_s on both
    faces give, for each wave,

    H_z(k) = (M_s/2)·m(k)·e^{−k·h}·(1 − e^{−k·d}),  ∂H_z/∂z = −k·H_z,  ∂²H_z/∂z² = k²·H_z,  H_x = −i·(k_x/k)·H_z

    (``wall_width`` δ > 0: the domain walls widened to the tanh(π·x/δ) profile first)."""
    m = np.asarray(m, dtype=float)
    kx, _ky, k = wave_numbers(m.shape, pixel)
    spectrum = np.fft.fft2(m)
    if wall_width > 0:
        spectrum = spectrum * _wall_kernel(m.shape, pixel, wall_width)
    hz = 0.5 * magnetisation * spectrum * np.exp(-k * height) * (1.0 - np.exp(-k * thickness))
    factor = {"hz": 1.0, "dhz": -k, "d2hz": k * k}.get(component)
    if component == "hx":
        with np.errstate(invalid="ignore", divide="ignore"):
            factor = np.where(k > 0, -1j * kx / np.where(k > 0, k, 1.0), 0.0)
    if factor is None:
        raise ValueError(f"Unknown field component {component!r}")
    return np.real(np.fft.ifft2(hz * factor))


def parallel_field(x: np.ndarray, height: float, thickness: float, remanence: float, size_a: float, size_b: float,
                   transition: float, component: str = "hz", samples: int = 4096) -> np.ndarray:
    """The stray field along x above longitudinal (in-plane) recording: a film of ``thickness`` magnetised along ±x
    (``remanence`` M_r, A/m) in bits of lengths ``size_a`` (+x) and ``size_b`` (−x), repeated, each transition an arctan
    of half-width ``transition`` a (M_x = (2M_r/π)·arctan(x/a) across it).  The volume charges −∂M_x/∂x give, for each
    wave of the period (k ≠ 0, M(k) the square wave's coefficient × e^{−|k|·a}):

    H_z(k) = −(i·sgn k/2)·M(k)·e^{−|k|h}·(1 − e^{−|k|d}),  H_x(k) = −(1/2)·M(k)·e^{−|k|h}·(1 − e^{−|k|d}),
    ∂/∂z: × (−|k|)

    computed on ``samples`` points of one period and read at ``x`` (periodically)."""
    period = float(size_a + size_b)
    if period <= 0:
        raise ValueError("The bits must have a length above 0")
    grid = np.arange(samples) * period / samples
    square = np.where(grid < size_a, 1.0, -1.0) * remanence
    k = 2 * math.pi * np.fft.fftfreq(samples, period / samples)
    spectrum = np.fft.fft(square) * np.exp(-np.abs(k) * max(transition, 0.0))
    decay = np.exp(-np.abs(k) * height) * (1.0 - np.exp(-np.abs(k) * thickness))
    if component in ("hz", "dhz", "d2hz"):
        field = -0.5j * np.sign(k) * spectrum * decay
        field = field * {"hz": 1.0, "dhz": -np.abs(k), "d2hz": k * k}[component]
    elif component == "hx":
        field = -0.5 * spectrum * decay
    else:
        raise ValueError(f"Unknown field component {component!r}")
    profile = np.real(np.fft.ifft(field))
    position = np.mod(np.asarray(x, dtype=float), period)
    return np.interp(position, np.append(grid, period), np.append(profile, profile[0]))


def current_stripe_field(x: np.ndarray, height: float, width: float, current: float,
                         component: str = "hz") -> np.ndarray:
    """The field at ``height`` above a thin stripe of ``width`` centred on x = 0 carrying ``current`` (A) along +y
    (the sum of the fields of line currents across it):

    H_z = I/(4πw)·ln[((x − w/2)² + h²)/((x + w/2)² + h²)],  H_x = I/(2πw)·[atan((x + w/2)/h) − atan((x − w/2)/h)],
    and the derivatives of H_z in h, exactly."""
    x = np.asarray(x, dtype=float)
    if width <= 0 or height <= 0:
        raise ValueError("The stripe's width and the height must be above 0")
    a, b = x - width / 2, x + width / 2
    h = float(height)
    c = current / (4 * math.pi * width)
    if component == "hz":
        return c * np.log((a * a + h * h) / (b * b + h * h))
    if component == "hx":
        return 2 * c * (np.arctan(b / h) - np.arctan(a / h))
    if component == "dhz":
        return c * (2 * h / (a * a + h * h) - 2 * h / (b * b + h * h))
    if component == "d2hz":
        return c * (2 * (a * a - h * h) / (a * a + h * h) ** 2 - 2 * (b * b - h * h) / (b * b + h * h) ** 2)
    raise ValueError(f"Unknown field component {component!r}")


PROBES = {"charge": "Point charge (monopole) q", "dipole": "Point dipole m", "bar": "Magnetised bar"}
RESPONSES = {"force": "Force F_z (N)", "gradient": "Force gradient ∂F_z/∂z (N/m)"}


def probe_response(field, response: str = "gradient", probe: str = "dipole", moment: float = 1e-16,
                   magnetisation: float = 1e5, bar: tuple[float, float, float] = (50e-9, 50e-9, 500e-9),
                   pixel: tuple[float, float] = (1.0, 1.0), periodic: bool = True) -> np.ndarray:
    """The force (or its gradient) on a tip in the stray field, ``field(component, height_offset)`` giving H_z, ∂H_z/∂z,
    ∂²H_z/∂z² at the lift height (+ an offset, for the top of a bar):

    point charge q (A·m): F = μ0·q·H_z, F′ = μ0·q·∂H_z/∂z; point dipole m (A·m²) along z: F = μ0·m·∂H_z/∂z,
    F′ = μ0·m·∂²H_z/∂z²; a bar of cross-section b_x × b_y and length L magnetised along z (M, A/m) — charges ±M on its
    two ends —: F = μ0·M·b_x·b_y·⟨H_z(h) − H_z(h + L)⟩, ⟨⟩ the average over its end face (and the same with ∂H_z/∂z
    for F′)."""
    from scipy import ndimage

    if probe == "charge":
        return MU_0 * moment * field("hz" if response == "force" else "dhz", 0.0)
    if probe == "dipole":
        return MU_0 * moment * field("dhz" if response == "force" else "d2hz", 0.0)
    bx, by, length = bar
    component = "hz" if response == "force" else "dhz"
    difference = field(component, 0.0) - field(component, length)
    size = (max(1, int(round(by / pixel[0]))), max(1, int(round(bx / pixel[1]))))
    averaged = ndimage.uniform_filter(difference, size, mode="wrap" if periodic else "nearest")
    return MU_0 * magnetisation * bx * by * averaged


# --------------------------------------------------------------- transfer function
@dataclasses.dataclass
class TransferFunction:
    """:func:`transfer_function`: the tip transfer function as an image in real space (centred: the response to a
    point of field), its Fourier transform, and its modulus radially averaged against |k|."""

    image: np.ndarray
    spectrum: np.ndarray
    k: np.ndarray
    modulus: np.ndarray


def _windowed_spectrum(z: np.ndarray, window: bool) -> np.ndarray:
    from .fourier2d import window_array

    data = _filled(z)
    data = data - data.mean()
    if window:
        data = data * window_array(data.shape, "hann1")
    return np.fft.fft2(data)


def radial_average(values: np.ndarray, k: np.ndarray, bins: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """``values`` (on the FFT grid) averaged in rings of |k|: (ring centres, means), empty rings left out."""
    k = np.asarray(k, dtype=float).ravel()
    values = np.asarray(values, dtype=float).ravel()
    step = float(np.min(k[k > 0])) if np.any(k > 0) else 1.0  # (the transform's step: rings centred on its multiples)
    top = float(k.max()) / math.sqrt(2)
    count = int(bins) if bins else max(4, int(math.floor(top / step)) + 1)
    width = top / (count - 0.5) if bins else step
    index = np.floor(k / width + 0.5).astype(int)
    keep = index < count
    sums = np.bincount(index[keep], weights=values[keep], minlength=count)
    numbers = np.bincount(index[keep], minlength=count)
    centres = np.arange(count) * width
    ok = numbers > 0
    return centres[ok], sums[ok] / numbers[ok]


def transfer_function(measured: np.ndarray, field: np.ndarray, pixel: tuple[float, float],
                      regularisation: float = 1e-3, window: bool = True) -> TransferFunction:
    """The tip transfer function T(k) from an MFM image of a reference sample and its calculated stray field (H_z or
    ∂H_z/∂z at the lift height, same frame and pixels): the least-squares estimate of T in M(k) = T(k)·H(k),
    regularised (Wiener):

    T(k) = M(k)·H*(k) / (|H(k)|² + α·max|H|²)

    — the means taken away and a Hann window over both images (``window``) against the edges."""
    m, h = np.asarray(measured, dtype=float), np.asarray(field, dtype=float)
    if m.shape != h.shape:
        raise ValueError("The image and the calculated field must have the same number of pixels")
    mm, hh = _windowed_spectrum(m, window), _windowed_spectrum(h, window)
    power = np.abs(hh) ** 2
    spectrum = mm * np.conj(hh) / (power + max(regularisation, 1e-15) * float(power.max() or 1.0))
    # (k = 0: no information — the means were taken away —; the value of the slowest waves around it)
    rows, cols = spectrum.shape
    spectrum[0, 0] = np.mean([spectrum[1 % rows, 0], spectrum[-1 % rows, 0], spectrum[0, 1 % cols],
                              spectrum[0, -1 % cols]])
    image = np.fft.fftshift(np.real(np.fft.ifft2(spectrum)))
    _kx, _ky, k = wave_numbers(m.shape, pixel)
    centres, modulus = radial_average(np.abs(spectrum), k)
    return TransferFunction(image=image, spectrum=spectrum, k=centres, modulus=modulus)


def deconvolve(measured: np.ndarray, transfer_image: np.ndarray, regularisation: float = 1e-3,
               window: bool = False) -> np.ndarray:
    """The field from an MFM image and a tip transfer function (its real-space image, centred, as
    :func:`transfer_function` gives): H(k) = M(k)·T*(k) / (|T(k)|² + α·max|T|²) (Wiener deconvolution)."""
    m, t = np.asarray(measured, dtype=float), np.asarray(transfer_image, dtype=float)
    if m.shape != t.shape:
        raise ValueError("The image and the transfer function must have the same number of pixels")
    mm = _windowed_spectrum(m, window)
    tt = np.fft.fft2(np.fft.ifftshift(_filled(t)))
    power = np.abs(tt) ** 2
    return np.real(np.fft.ifft2(mm * np.conj(tt) / (power + max(regularisation, 1e-15) * float(power.max() or 1.0))))


# ------------------------------------------------------------------- two images
@dataclasses.dataclass
class Separation:
    """:func:`separate_signals`: the magnetic part, the rest, and the shift (dy, dx, pixels) the second image was
    moved back by."""

    magnetic: np.ndarray
    other: np.ndarray
    shift: tuple[float, float]


def _correlation_peak(a: np.ndarray, b: np.ndarray) -> tuple[tuple[float, float], float]:
    """((dy, dx), height) of the peak of the normalised cross-correlation of ``b`` with ``a`` (means taken away, Hann
    windows) — b(r) ≈ a(r − d) —, sub-pixel by a parabola through the peak and its neighbours on each axis."""
    from .fourier2d import window_array

    window = window_array(a.shape, "hann1")
    fa = np.fft.fft2((_filled(a) - _filled(a).mean()) * window)
    fb = np.fft.fft2((_filled(b) - _filled(b).mean()) * window)
    norm = math.sqrt(float(np.sum(np.abs(fa) ** 2) * np.sum(np.abs(fb) ** 2))) or 1.0
    surface = np.fft.fftshift(np.real(np.fft.ifft2(fb * np.conj(fa)))) * a.size / norm
    rows, cols = surface.shape
    r, c = np.unravel_index(int(np.argmax(surface)), surface.shape)

    def vertex(left: float, middle: float, right: float) -> float:
        bend = left - 2 * middle + right
        return float(np.clip(0.5 * (left - right) / bend, -0.5, 0.5)) if bend < 0 else 0.0

    dr = vertex(surface[(r - 1) % rows, c], surface[r, c], surface[(r + 1) % rows, c])
    dc = vertex(surface[r, (c - 1) % cols], surface[r, c], surface[r, (c + 1) % cols])
    return (float(r + dr - rows // 2), float(c + dc - cols // 2)), float(surface[r, c])


def separate_signals(first: np.ndarray, second: np.ndarray, align: bool = True,
                     reference: tuple[np.ndarray, np.ndarray] | None = None) -> Separation:
    """Two MFM images of one area with opposite tip (or sample) magnetisation: the magnetic interaction changes sign,
    the others (electrostatic, van der Waals, topographic crosstalk) do not — magnetic = (A − B)/2, other = (A + B)/2,
    ``second`` B first aligned onto ``first`` A (``align``):

    * on ``reference`` — (A's, B's) images of a channel recorded with them that does not change sign, e.g. the
      topography of the same scans: the reliable way;
    * else on the images themselves: the peaks of the cross-correlation of A with B and with −B, the higher one (with
      opposite magnetisation the part that dominates the images decides the sign).  When neither part dominates and the
      non-magnetic one is smooth, the two peaks are weak and the shift may be wrong: align on the topography."""
    from .distortion import resample

    a, b = np.asarray(first, dtype=float), np.asarray(second, dtype=float)
    if a.shape != b.shape:
        raise ValueError("The two images must have the same number of pixels")
    shift = (0.0, 0.0)
    if align:
        if reference is not None:
            ref_a, ref_b = (np.asarray(r, dtype=float) for r in reference)
            if ref_a.shape != a.shape or ref_b.shape != a.shape:
                raise ValueError("The channels to align on must have the images' number of pixels")
            shift = _correlation_peak(ref_a, ref_b)[0]
        else:
            candidates = [_correlation_peak(a, sign * b) for sign in (1.0, -1.0)]
            shift = max(candidates, key=lambda found: found[1])[0]
        row, col = np.indices(a.shape, dtype=float)
        b = resample(b, row + shift[0], col + shift[1], "nan")
    return Separation(magnetic=0.5 * (a - b), other=0.5 * (a + b), shift=(float(shift[0]), float(shift[1])))


# ----------------------------------------------------------------------- domains
DOMAIN_LEVELS = {"median": "The median (equal areas)", "otsu": "Otsu's level", "zero": "Zero", "mean": "The mean"}


@dataclasses.dataclass
class DomainStatistics:
    """:func:`domain_statistics` (lengths in the pixels' unit, areas in its square)."""

    level: float
    up_share: float
    wall_length: float
    wall_density: float          # wall length per area (1/length)
    domain_width: float          # area / wall length: the width of stripe domains
    period: float                # from the radially averaged power spectrum (NaN: no peak)
    up_domains: int
    down_domains: int
    up_mean_area: float
    down_mean_area: float
    bubbles: np.ndarray          # equivalent diameters of the minority domains inside the image (bubbles, skyrmions)
    binary: np.ndarray           # True: up
    spectrum: tuple[np.ndarray, np.ndarray]  # (k, radially averaged power)


def domain_statistics(z: np.ndarray, pixel: tuple[float, float], level: str = "median", smooth: float = 1.0,
                      min_area: int = 4) -> DomainStatistics:
    """The domains of an MFM image: the image smoothed by a Gaussian of ``smooth`` pixels, split at ``level``
    (:data:`DOMAIN_LEVELS`) into up (above) and down; regions of fewer than ``min_area`` pixels joined to their
    surroundings.  The wall length is the total variation of the domains (m = ±1) slightly smoothed (a Gaussian of
    1 pixel): L = ½ Σ |∇m| p_x p_y — each wall a step of 2, the same along any direction (counting the pixels on
    either side of a wall would depend on its direction); the domain width w = area / L (stripe domains: their width;
    the period 2w); the period also from the peak of the radially averaged power spectrum, 2π/k_peak (the peak refined
    by a parabola).  Bubbles: the domains of the minority phase not touching the image's edge, each with its
    equivalent diameter 2√(A/π)."""
    from scipy import ndimage

    from .masks import otsu_threshold

    data = _filled(z)
    if smooth > 0:
        data = ndimage.gaussian_filter(data, smooth, mode="nearest")
    value = {"median": float(np.median(data)), "zero": 0.0, "mean": float(np.mean(data))}.get(level)
    if value is None:
        value = float(otsu_threshold(data))
    binary = data > value
    if min_area > 1:
        for state in (True, False):  # (small specks of one state: joined to the other)
            labels, count = ndimage.label(binary == state)
            if count:
                sizes = np.bincount(labels.ravel())
                small = (sizes < min_area) & (np.arange(sizes.size) > 0)
                binary = np.where(small[labels], not state, binary)
    rows, cols = binary.shape
    area = rows * cols * pixel[0] * pixel[1]
    signs = ndimage.gaussian_filter(np.where(binary, 1.0, -1.0), 1.0, mode="nearest")
    grad_rows, grad_cols = np.gradient(signs, pixel[0], pixel[1])
    wall = 0.5 * float(np.sum(np.hypot(grad_rows, grad_cols))) * pixel[0] * pixel[1]
    up_labels, up_count = ndimage.label(binary)
    down_labels, down_count = ndimage.label(~binary)
    up_share = float(binary.mean())
    pixel_area = pixel[0] * pixel[1]
    minority, labels, count = (binary, up_labels, up_count) if up_share <= 0.5 else (~binary, down_labels, down_count)
    diameters = []
    if count:
        sizes = np.bincount(labels.ravel(), minlength=count + 1)
        edge = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
        for label in range(1, count + 1):
            if label not in edge:
                diameters.append(2 * math.sqrt(sizes[label] * pixel_area / math.pi))
    centres, power = radial_power(z, pixel)
    period = math.nan
    if power.size > 3:
        start = 2  # (the slowest rings: the image's size, its background)
        peak = start + int(np.argmax(power[start:]))
        if 0 < peak < power.size - 1 and power[peak] > power[peak - 1] and power[peak] >= power[peak + 1]:
            left, middle, right = power[peak - 1:peak + 2]
            bend = left - 2 * middle + right
            offset = float(np.clip(0.5 * (left - right) / bend, -0.5, 0.5)) if bend < 0 else 0.0
            period = 2 * math.pi / (centres[peak] + offset * (centres[peak + 1] - centres[peak]))
    return DomainStatistics(level=value, up_share=up_share, wall_length=wall, wall_density=wall / area,
                            domain_width=area / wall if wall > 0 else math.nan, period=period,
                            up_domains=int(up_count), down_domains=int(down_count),
                            up_mean_area=up_share * area / up_count if up_count else math.nan,
                            down_mean_area=(1 - up_share) * area / down_count if down_count else math.nan,
                            bubbles=np.array(diameters), binary=binary, spectrum=(centres, power))


def radial_power(z: np.ndarray, pixel: tuple[float, float]) -> tuple[np.ndarray, np.ndarray]:
    """The power spectrum |Z(k)|² of the image (its plane subtracted, Hann window) averaged in rings of |k|."""
    from .qpi import prepared_map
    from .fourier2d import window_array

    data = prepared_map(np.asarray(z, dtype=float), "plane", "none")
    spectrum = np.abs(np.fft.fft2(data * window_array(data.shape, "hann1"))) ** 2
    _kx, _ky, k = wave_numbers(data.shape, pixel)
    return radial_average(spectrum, k)
