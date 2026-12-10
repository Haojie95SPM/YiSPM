# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Drift correction of a stack of maps (QPI window ▸ Drift correction), no GUI code.

* **Alignment** of maps measured one after the other: the shift of each map from a reference one, found by phase
  correlation of their reference images (e.g. the topography recorded with each map) to a fraction of a pixel
  (:func:`image_shift`); each map is moved back by it.
* **Lawler–Fujita correction** of the slow distortions within a map (piezo creep, thermal drift during the scan),
  from the atomic lattice of its reference image (M. J. Lawler et al., Nature 466, 347 (2010)): for two Bragg peaks
  Q_a, Q_b (:func:`bragg_peaks`) — three for a hexagonal lattice (:func:`lattice_peaks`) —, the image multiplied by
  e^{−iQ·r} and averaged over a Gaussian of width σ (a few lattice periods) has the phase θ(r) = Q·u(r), u being the
  displacement of the lattice from a perfect one (:func:`displacement_field`: exactly from two, by least squares from
  three); the map taken at r − u(r) has a perfect lattice.  Every map is brought to the same
  lattice (the phases chosen on the branch of the reference map's, their mean that of the reference map), so the
  maps also line up to a fraction of a lattice period.

Coordinates: pixels, x along the columns, y along the rows **downwards** (row 0 on top), as the arrays; a Bragg peak
is given as its place in the centred Fourier transform of the image: (columns, rows) from the centre, fractional.
Both corrections are applied in one resampling of the measured maps (bilinear; points from outside a map: NaN).
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Callable

import numpy as np

from ..core.data import GridData
from .fourier2d import peak_near, window_array, window_function
from .grid import crop_grid
from .qpi import prepared_map

LATTICE_PERIODS = 2.0  # σ of the Lawler–Fujita averaging at first: this many lattice periods
CENTRE_EXCLUDED = 0.06  # Bragg peaks are looked for beyond this share of the transform's half-size from q = 0
MIN_PEAK_PIXELS = 2.0   # a Bragg peak's centre: at least this many transform pixels from q = 0 (periods in the image)
PEAK_RADIUS = 2.5       # pixels of the transform around a Bragg peak that make its centre (side peaks included)
MAX_REFINEMENT = 1.5    # pixels of the transform a peak may move to the lattice's mean wave vector (more: noise)
REFINE_SIZE = 768       # pixels: the mean wave vector of a lattice measured on the middle of a larger image
SAME_LENGTH = 0.2       # the second Bragg peak: of the first one's length within this share, when one such ...
PEAK_SHARE = 0.1        # ... is at least this share of the strongest peak of the other directions
MIN_SCANNED = 64        # pixels: an image scanned in part needs at least this many rows and columns scanned
CLICK_RADIUS = 6        # pixels of the transform: a click chooses the strongest peak this near
PEAK_CONTRAST = 8.0     # a Bragg peak: this many times its surroundings (their median) at least
HEXAGONAL_TOLERANCE = (10.0, 0.15)  # degrees off 60° / 120°, and share of difference of the lengths: one hexagonal lattice


class Cancelled(Exception):
    """The correction was stopped (its ``progress`` returned False)."""


@dataclasses.dataclass
class DriftSettings:
    """What :func:`correct_stack` does."""

    align: bool = True            # maps aligned on the reference map (rigid shifts)
    lawler_fujita: bool = True    # distortions corrected from the lattice
    peaks: tuple | None = None    # the Bragg peaks ((kx, ky), ...) in transform pixels — two, three for a hexagonal
    #                               lattice; None: found (:func:`lattice_peaks`)
    sigma: float = 0.0            # pixels; 0: LATTICE_PERIODS lattice periods
    single: bool = False          # one correction for every map (from the reference image alone)
    crop: bool = True             # cut to the area measured in every map

    def text(self, pixel: float | None = None, unit: str = "") -> str:
        """The settings in a few words (``pixel``: the pixel size in ``unit``, for σ)."""
        parts = []
        if self.align and not self.single:
            parts.append("maps aligned")
        if self.lawler_fujita:
            sigma = f"σ = {self.sigma * pixel:.3g} {unit}" if pixel and unit else f"σ = {self.sigma:.3g} px"
            parts.append(f"Lawler–Fujita correction ({sigma}" + (", one for every map)" if self.single else ")"))
        if self.crop:
            parts.append("cut to the area of every map")
        return ", ".join(parts) or "none"


# ------------------------------------------------------------------------------ alignment
def _prepared(image: np.ndarray) -> np.ndarray:
    """An image for the transforms: plane subtracted, mean 0, no NaN."""
    return prepared_map(np.asarray(image, dtype=float), "plane", "none")


def _featureless(image: np.ndarray, prepared: np.ndarray) -> bool:
    """Nothing to align on: an image without two finite values, or flat once its plane is subtracted (``prepared``:
    :func:`_prepared`) — a constant or empty frame, whose cross-correlation has no peak."""
    values = np.asarray(image, dtype=float)
    values = values[np.isfinite(values)]
    if values.size < 2 or not np.isfinite(prepared).all():
        return True
    return float(np.ptp(prepared)) <= 1e-9 * float(np.max(np.abs(values)))


def _vertex(a: float, b: float, c: float) -> float:
    """Where the parabola through (−1, a), (0, b), (1, c) is highest (a fraction of a pixel)."""
    curvature = a - 2 * b + c
    offset = 0.5 * (a - c) / curvature if curvature < 0 else 0.0
    return offset if math.isfinite(offset) and abs(offset) <= 1 else 0.0


def image_shift(reference: np.ndarray, image: np.ndarray, smooth: float = 0.0, steps: int = 8,
                qs: list[np.ndarray] | None = None) -> tuple[float, float]:
    """(dy, dx) in pixels such that ``image`` ≈ ``reference`` moved by (dy, dx) — image(r) = reference(r − d) — by
    cross-correlation (:func:`_correlation_shift`).  A window that stays while the content moves draws the peak towards
    no shift (a share of the shift), so the window over the image is moved by the shift found and the shift found
    again, until it no longer changes: then both windows cover the same part of the content.  ``qs``: the lattice
    waves of the images (rad/pixel) — the shift then refined by their phases (:func:`lattice_shift`): smoothed, the
    cross-correlation picks the right lattice vector but a strong lattice leaves it a few tenths of a pixel off."""
    prepared = (_prepared(reference), _prepared(image))  # (the same at every step: made once)
    if _featureless(reference, prepared[0]) or _featureless(image, prepared[1]):  # (no peak: left where it is)
        return 0.0, 0.0
    reference_transform = _windowed_transform(prepared[0], smooth, (0.0, 0.0))
    total = np.zeros(2)
    for _ in range(steps):
        new = np.array(_correlation_shift(*prepared, smooth, tuple(total), prepared=True,
                                          reference_transform=reference_transform))
        moved = np.hypot(*(new - total))
        total = new
        if moved < 0.005:
            break
    if qs is not None and len(qs) >= 2:
        return lattice_shift(reference, image, qs, (float(total[0]), float(total[1])), prepared=prepared)
    return float(total[0]), float(total[1])


def lattice_shift(reference: np.ndarray, image: np.ndarray, qs: list[np.ndarray],
                  near: tuple[float, float], prepared: tuple[np.ndarray, np.ndarray] | None = None
                  ) -> tuple[float, float]:
    """The shift (dy, dx) of ``image`` from ``reference`` from the phases of their lattice waves ``qs``: a wave
    cos(q·r + φ) moved by d has the phase φ − q·d, so q·d is the difference of the phases (each the phase of the
    whole windowed image's wave), on the 2π branch nearest to ``near`` (a shift known to within half a lattice
    period).  ``prepared``: both images already prepared (:func:`_prepared`)."""
    shape = np.shape(reference)
    y, x = np.indices(shape, dtype=float)
    reference_data, image_data = prepared if prepared is not None else (_prepared(reference), _prepared(image))
    windowed_reference = reference_data * _shifted_window(shape, (0.0, 0.0))
    # (the image's window moved with it: the same part of the content under both)
    windowed_image = image_data * _shifted_window(shape, near)
    differences = []
    for q in qs[:2]:
        carrier = np.exp(-1j * (q[0] * x + q[1] * y))
        phase_ref = np.angle(np.sum(windowed_reference * carrier))
        phase_img = np.angle(np.sum(windowed_image * carrier))
        expected = float(q[0] * near[1] + q[1] * near[0])
        difference = phase_ref - phase_img
        differences.append(difference + 2 * math.pi * round((expected - difference) / (2 * math.pi)))
    matrix = np.array([[q[1], q[0]] for q in qs[:2]])  # q·d with d = (dy, dx)
    if abs(np.linalg.det(matrix)) < 1e-9:
        return near
    dy, dx = np.linalg.solve(matrix, np.array(differences))
    return float(dy), float(dx)


def _shifted_window(shape: tuple[int, int], shift: tuple[float, float]) -> np.ndarray:
    """The Hann window over an image of ``shape``, moved by ``shift`` (dy, dx) pixels (0 beyond its ends)."""
    parts = []
    for n, d in zip(shape, shift):
        if n < 2:
            parts.append(np.ones(n))
            continue
        s = (np.arange(n) - d) / (n - 1)
        parts.append(np.where((s >= 0) & (s <= 1), np.clip(window_function("hann1", s), 0.0, 1.0), 0.0))
    return parts[0][:, None] * parts[1][None, :]


def _windowed_transform(data: np.ndarray, smooth: float, offset: tuple[float, float]) -> np.ndarray:
    """The Fourier transform of a prepared image (:func:`_prepared`) under the Hann window moved by ``offset``, averaged
    over a Gaussian of ``smooth`` pixels (0: not) — one side of :func:`_correlation_shift`."""
    windowed = data * _shifted_window(np.shape(data), offset)
    if smooth > 0:
        from scipy.ndimage import gaussian_filter

        windowed = gaussian_filter(windowed, smooth, mode="constant")
    return np.fft.fft2(windowed)


def _correlation_shift(reference: np.ndarray, image: np.ndarray, smooth: float = 0.0,
                       offset: tuple[float, float] = (0.0, 0.0), prepared: bool = False,
                       reference_transform: np.ndarray | None = None) -> tuple[float, float]:
    """One estimate of the shift (dy, dx) of ``image`` from ``reference`` by cross-correlation — Hann windows, the
    image's moved by ``offset`` (the shift expected); a fraction of a pixel from a parabola through the peak and its
    neighbours.  ``smooth``: both images first averaged over a Gaussian of this many pixels — about the lattice
    period, so that an atomic lattice, alike at every lattice vector, leaves the shift to the larger features (defects,
    steps): a shift off by a lattice vector could not be put right afterwards.  Not whitened (phase correlation) for the
    same reason.  The windows first: a lattice smoothed with its edges mirrored would leave features at the edges of
    the frame, which do not move with the images.  ``prepared``: both images already prepared (:func:`_prepared`);
    ``reference_transform``: the reference's side, from an earlier estimate with the same reference and ``smooth``."""
    if not prepared:
        reference, image = _prepared(reference), _prepared(image)
    fa = _windowed_transform(reference, smooth, (0.0, 0.0)) if reference_transform is None else reference_transform
    fb = _windowed_transform(image, smooth, offset)
    surface = np.fft.fftshift(np.fft.ifft2(fb * np.conj(fa)).real)
    rows, cols = surface.shape
    r, c = np.unravel_index(int(np.argmax(surface)), surface.shape)
    dr = _vertex(surface[(r - 1) % rows, c], surface[r, c], surface[(r + 1) % rows, c])
    dc = _vertex(surface[r, (c - 1) % cols], surface[r, c], surface[r, (c + 1) % cols])
    return float(r + dr - rows // 2), float(c + dc - cols // 2)


# ------------------------------------------------------------------------- the lattice
def transform_modulus(image: np.ndarray) -> np.ndarray:
    """|F| of an image (plane subtracted, Hann window), centred: index n // 2 is q = 0 (rows downwards)."""
    data = _prepared(image)
    return np.abs(np.fft.fftshift(np.fft.fft2(data * window_array(data.shape, "hann1"))))


def peak_centre(modulus: np.ndarray, row: float, col: float, radius: float = PEAK_RADIUS) -> tuple[float, float]:
    """The centre (row, col) of a peak of the transform near (row, col): the power-weighted centroid within
    ``radius`` pixels, the disc centred on the centroid again until it stays — on the lattice wave itself even when a
    slow distortion splits it into side peaks (symmetric about it), where the highest point may be one of them."""
    row, col = peak_near(modulus, row, col, 3)
    rows, cols = modulus.shape
    for _ in range(20):
        # (the disc lies in the box around it: the rest of the transform, outside the disc, weighs nothing)
        r0, r1 = max(0, math.floor(row - radius)), min(rows, math.ceil(row + radius) + 1)
        c0, c1 = max(0, math.floor(col - radius)), min(cols, math.ceil(col + radius) + 1)
        r, c = np.mgrid[r0:r1, c0:c1].astype(float)
        power = np.where(np.hypot(r - row, c - col) <= radius, modulus[r0:r1, c0:c1], 0.0) ** 2
        total = float(power.sum())
        if total <= 0:
            break
        new = float((power * r).sum() / total), float((power * c).sum() / total)
        moved = math.hypot(new[0] - row, new[1] - col)
        row, col = new
        if moved < 1e-3:
            break
    return row, col


def bragg_peaks(image: np.ndarray, count: int = 2) -> list[tuple[float, float]]:
    """The strongest peaks of the image's Fourier transform away from q = 0 — the Bragg peaks of its lattice —
    as (kx, ky) transform pixels from the centre (y downwards): the strongest one, then the strongest at 30° … 150°
    from it (a second direction of the lattice) — of about its length when one such stands out (the primary Bragg
    peaks of a lattice are alike: not a stripe of the scan lines, a harmonic...).  [] when the image has none."""
    modulus = transform_modulus(image)
    rows, cols = modulus.shape
    ky, kx = np.indices(modulus.shape, dtype=float)
    ky -= rows // 2
    kx -= cols // 2
    radius = np.hypot(kx / max(cols / 2, 1), ky / max(rows / 2, 1))
    length = np.hypot(kx / cols, ky / rows)  # (∝ |q|)
    angle = np.degrees(np.arctan2(ky, kx))
    candidates = np.where(radius > CENTRE_EXCLUDED, modulus, 0.0)
    peaks: list[tuple[float, float]] = []
    while len(peaks) < count and candidates.max() > 0:
        r, c = np.unravel_index(int(np.argmax(candidates)), candidates.shape)
        fr, fc = peak_centre(modulus, r, c)
        peak = refined_peak(image, (fc - cols // 2, fr - rows // 2))
        if not beyond_centre(peak):
            break  # (no peak there: its centre slid to q = 0 — a transform without a lattice, e.g. an image of zeros)
        peaks.append(peak)
        first = math.degrees(math.atan2(peaks[0][1], peaks[0][0]))
        difference = np.abs((angle - first + 90.0) % 180.0 - 90.0)  # (0 … 90: the direction, either sense)
        candidates = np.where(difference >= 30.0, candidates, 0.0)
        first_length = math.hypot(peaks[0][0] / cols, peaks[0][1] / rows)
        alike = np.where(np.abs(length - first_length) <= SAME_LENGTH * first_length, candidates, 0.0)
        if candidates.max() > 0 and alike.max() >= PEAK_SHARE * candidates.max():
            candidates = alike
    return peaks


def beyond_centre(peak: tuple[float, float]) -> bool:
    """Whether a peak (kx, ky transform pixels from q = 0) can be a Bragg peak: finite and at least
    :data:`MIN_PEAK_PIXELS` from q = 0 (two periods across the image).  On a transform without a peak (an image of
    zeros but a pixel...), the centre of the strongest point found slides to q = 0 — not a lattice's, its period 2π/|q|
    infinite.  (A long period, e.g. a moiré's, may lie a little within :data:`CENTRE_EXCLUDED`: allowed.)"""
    if not (math.isfinite(peak[0]) and math.isfinite(peak[1])):
        return False
    return math.hypot(peak[0], peak[1]) >= MIN_PEAK_PIXELS


def wave_vector(peak: tuple[float, float], shape: tuple[int, int]) -> np.ndarray:
    """The wave vector (rad/pixel; x along the columns, y downwards) of a peak of the transform of an image of
    ``shape``."""
    rows, cols = shape
    return np.array([2 * math.pi * peak[0] / cols, 2 * math.pi * peak[1] / rows])


def refined_peak(image: np.ndarray, peak: tuple[float, float], sigma: float | None = None,
                 steps: int = 10, largest: float = MAX_REFINEMENT) -> tuple[float, float]:
    """A Bragg peak moved to the mean wave vector of the lattice in the image: the phase θ(r) of the lattice wave
    rises steadily when its wave vector is off (∇θ = q_lattice − q), so q is moved by the mean phase step from pixel
    to pixel (of the wave's complex amplitude: no unwrapping; the inner part of the image, away from the edges of the
    averaging) until it no longer rises.  A peak that would move more than ``largest`` transform pixels (no lattice
    wave there: noise) stays where it was."""
    shape = np.shape(image)
    q = wave_vector(peak, shape)
    if not np.hypot(*q) > 0:
        return peak
    if sigma is None:
        sigma = max(2.0, LATTICE_PERIODS * 2 * math.pi / float(np.hypot(*q)))
    data = _prepared(image)
    r0, c0 = max(0, (shape[0] - REFINE_SIZE) // 2), max(0, (shape[1] - REFINE_SIZE) // 2)
    data = data[r0:r0 + REFINE_SIZE, c0:c0 + REFINE_SIZE]  # (a large image: its middle tells the wave vector)
    margin = min(int(round(sigma)), min(data.shape) // 4)
    inner = (slice(margin, data.shape[0] - margin), slice(margin, data.shape[1] - margin))
    start = q.copy()
    for _ in range(steps):
        wave = lattice_wave(data, q, sigma, prepared=True)[inner]
        step = np.array([float(np.angle(np.sum(wave[:, 1:] * np.conj(wave[:, :-1])))),
                         float(np.angle(np.sum(wave[1:, :] * np.conj(wave[:-1, :]))))])
        if not np.isfinite(step).all():
            break
        q = q + step
        if np.hypot(*step) < 1e-5:
            break
    rows, cols = shape
    moved = np.hypot((q[0] - start[0]) * cols / (2 * math.pi), (q[1] - start[1]) * rows / (2 * math.pi))
    if not moved <= largest:
        return peak
    return float(q[0] * cols / (2 * math.pi)), float(q[1] * rows / (2 * math.pi))


def lattice_period(peaks, shape: tuple[int, int]) -> float:
    """The mean period (pixels) of the lattice of the Bragg peaks."""
    lengths = [2 * math.pi / float(np.hypot(*wave_vector(p, shape))) for p in peaks
               if np.hypot(*wave_vector(p, shape)) > 0]
    return float(np.mean(lengths)) if lengths else 0.0


def peak_at(image: np.ndarray, row: float, col: float, radius: int = CLICK_RADIUS) -> tuple[float, float] | None:
    """The Bragg peak of the image's transform nearest to (row, col) — a click on its picture (rows downwards, q = 0 at
    n // 2): the strongest point within ``radius`` pixels, a peak when it stands :data:`PEAK_CONTRAST` times above its
    surroundings; its centre, set to the lattice's mean wave vector.  None: no peak there."""
    modulus = transform_modulus(image)
    rows, cols = modulus.shape
    r, c = peak_near(modulus, row, col, 2 * radius + 1)
    ri, ci = int(round(r)), int(round(c))
    if not (0 <= ri < rows and 0 <= ci < cols):
        return None
    reach = 4 * radius
    around = modulus[max(0, ri - reach):ri + reach + 1, max(0, ci - reach):ci + reach + 1]
    if modulus[ri, ci] < PEAK_CONTRAST * float(np.median(around)):
        return None
    r, c = peak_centre(modulus, r, c)
    peak = refined_peak(image, (c - cols // 2, r - rows // 2))
    return peak if beyond_centre(peak) else None


def _physical(peak: tuple[float, float], shape: tuple[int, int], step: tuple[float, float]) -> np.ndarray:
    q = wave_vector(peak, shape)
    return np.array([q[0] / step[1], -q[1] / step[0]])


def lattice_kind(peaks, shape: tuple[int, int], step: tuple[float, float] = (1.0, 1.0)) -> str | None:
    """"hexagonal" when the peaks are of one hexagonal lattice (two or three, 60° / 120° apart, of one length within
    :data:`HEXAGONAL_TOLERANCE`), "square" for two peaks 90° apart of one length, None otherwise (``step``: the pixel
    size along Y, along X, for physical angles and lengths)."""
    vectors = [_physical(p, shape, step) for p in peaks[:3]]
    if len(vectors) < 2:
        return None
    lengths = [float(np.hypot(*v)) for v in vectors]
    if min(lengths) <= 0 or (max(lengths) - min(lengths)) / np.mean(lengths) > HEXAGONAL_TOLERANCE[1]:
        return None
    angles = []
    for i in range(len(vectors)):
        for j in range(i + 1, len(vectors)):
            d = abs(math.degrees(math.atan2(vectors[i][1], vectors[i][0]) - math.atan2(vectors[j][1], vectors[j][0])))
            d %= 180.0
            angles.append(min(d, 180.0 - d))  # (the lines' angle: 0 … 90)
    if all(abs(a - 60.0) <= HEXAGONAL_TOLERANCE[0] for a in angles):
        return "hexagonal"
    if len(vectors) == 2 and abs(angles[0] - 90.0) <= HEXAGONAL_TOLERANCE[0]:
        return "square"
    return None


def third_peak(image: np.ndarray, peaks, step: tuple[float, float] = (1.0, 1.0)) -> tuple[float, float] | None:
    """The third Bragg peak of a hexagonal lattice from two of its peaks (60° or 120° apart): the transform's peak at
    their difference or sum — the one as long as they are —, its centre set to the lattice's mean wave vector.  None
    when they are not of a hexagonal lattice, or the transform has no peak there."""
    shape = np.shape(image)
    if len(peaks) < 2 or lattice_kind(peaks[:2], shape, step) != "hexagonal":
        return None
    p1, p2 = np.array(peaks[0], dtype=float), np.array(peaks[1], dtype=float)
    length = float(np.mean([np.hypot(*_physical(p, shape, step)) for p in (p1, p2)]))
    guess = min((p1 - p2, p1 + p2), key=lambda p: abs(np.hypot(*_physical(p, shape, step)) - length))
    rows, cols = shape
    found = peak_at(image, guess[1] + rows // 2, guess[0] + cols // 2,
                    radius=max(2, int(round(0.06 * float(np.hypot(*guess))))))
    if found is None:
        return None
    return found if lattice_kind([peaks[0], peaks[1], found], shape, step) == "hexagonal" else None


def scanned_area(image: np.ndarray) -> list[int]:
    """[row0, row1, col0, col1] (ends excluded) of the rows and columns with data (at least half of them) — the part
    scanned of an image stopped before its end.  A whole line of one value — the zeros (or other filler) some files
    write where a stopped scan has no data — has no data either: a measured line always varies."""
    data = np.asarray(image, dtype=float)
    finite = np.isfinite(data)
    if finite.any():  # (a line without data: lowest +∞, highest −∞ — not flat, and without data anyway)
        lowest, highest = np.where(finite, data, np.inf), np.where(finite, data, -np.inf)
        flat_rows = lowest.min(axis=1) == highest.max(axis=1)
        flat_cols = lowest.min(axis=0) == highest.max(axis=0)
        finite = finite & ~flat_rows[:, None] & ~flat_cols[None, :]
    rows = np.flatnonzero(finite.mean(axis=1) >= 0.5)
    if not rows.size:
        return [0, 0, 0, 0]
    cols = np.flatnonzero(finite[rows[0]:rows[-1] + 1].mean(axis=0) >= 0.5)  # (within the rows scanned)
    if not cols.size:
        return [0, 0, 0, 0]
    return [int(rows[0]), int(rows[-1]) + 1, int(cols[0]), int(cols[-1]) + 1]


def peaks_for(peaks, shape: tuple[int, int], new_shape: tuple[int, int]) -> list[tuple[float, float]]:
    """Bragg peaks (transform pixels) of an image of ``shape`` for a part of it of ``new_shape``: the same wave
    vectors."""
    return [(p[0] * new_shape[1] / shape[1], p[1] * new_shape[0] / shape[0]) for p in peaks]


def lattice_peaks(image: np.ndarray, step: tuple[float, float] = (1.0, 1.0)) -> list[tuple[float, float]]:
    """The Bragg peaks for a correction: the two strongest of different directions (:func:`bragg_peaks`) and, for a
    hexagonal lattice, the third (:func:`third_peak`): its three directions used together.  An image scanned in part:
    found in the part scanned."""
    image = np.asarray(image, dtype=float)
    r0, r1, c0, c1 = scanned_area(image)
    if (r1 - r0, c1 - c0) != image.shape:
        if min(r1 - r0, c1 - c0) < MIN_SCANNED:
            return []
        return peaks_for(lattice_peaks(image[r0:r1, c0:c1], step), (r1 - r0, c1 - c0), image.shape)
    peaks = bragg_peaks(image)
    third = third_peak(image, peaks, step) if len(peaks) >= 2 else None
    return peaks + [third] if third is not None else peaks


def unwrapped(phase: np.ndarray) -> np.ndarray:
    """A 2D phase without its 2π jumps: along each row, then the rows joined along the first column."""
    out = np.unwrap(phase, axis=1)
    first = np.unwrap(out[:, 0])
    return out + (first - out[:, 0])[:, None]


def lattice_wave(image: np.ndarray, q: np.ndarray, sigma: float, prepared: bool = False) -> np.ndarray:
    """The complex amplitude of the lattice wave ``q`` in the image: the image × e^{−iq·r} averaged over a Gaussian
    of ``sigma`` pixels (``prepared``: the image already plane-subtracted, without NaN — :func:`_prepared`).  The
    average done in Fourier space (by the Gaussian's transform e^{−σ²|k|²/2}; the product's edges mirrored first, as
    such an average in the image does): the same, faster for large images."""
    from scipy import fft

    data = np.asarray(image, dtype=float) if prepared else _prepared(image)
    rows, cols = data.shape
    # (e^{−iq·r} and the Gaussian's transform are products of a factor along x and one along y: made from a row and
    # a column, not computed at every point)
    carrier = np.exp(-1j * q[1] * np.arange(rows, dtype=float))[:, None] * np.exp(-1j * q[0] * np.arange(cols,
                                                                                                         dtype=float))
    product = data * carrier
    pad_r, pad_c = (min(int(3 * sigma) + 1, n - 1) for n in (rows, cols))
    # (the far side padded a little more, up to a size the FFT does fast: a few × faster for awkward sizes)
    extra_r, extra_c = (min(fft.next_fast_len(n + 2 * pad) - n - 2 * pad, n - 1 - pad)
                        for n, pad in ((rows, pad_r), (cols, pad_c)))
    padded = np.pad(product, ((pad_r, pad_r + extra_r), (pad_c, pad_c + extra_c)), mode="symmetric")
    ky = 2 * np.pi * fft.fftfreq(padded.shape[0])[:, None]
    kx = 2 * np.pi * fft.fftfreq(padded.shape[1])[None, :]
    gaussian = np.exp(-0.5 * sigma ** 2 * ky ** 2) * np.exp(-0.5 * sigma ** 2 * kx ** 2)
    smooth = fft.ifft2(fft.fft2(padded, workers=-1) * gaussian, workers=-1)
    return smooth[pad_r:pad_r + rows, pad_c:pad_c + cols]


def lattice_phase(image: np.ndarray, q: np.ndarray, sigma: float, prepared: bool = False) -> np.ndarray:
    """θ(r): the phase of the lattice wave ``q`` in the image (:func:`lattice_wave`), unwrapped."""
    return unwrapped(np.angle(lattice_wave(image, q, sigma, prepared)))


def displacement_field(phases: list[np.ndarray], qs: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """u(r) = (ux, uy) in pixels from the phases θᵢ of lattice waves qᵢ: qᵢ·u = θᵢ — two waves: exactly; three (the
    Bragg peaks of a hexagonal lattice): by least squares, its symmetry used whole."""
    matrix = np.array(qs[:len(phases)], dtype=float)
    if len(matrix) < 2 or np.linalg.matrix_rank(matrix, tol=1e-9) < 2:
        raise ValueError("The Bragg peaks are along one direction: choose peaks of different directions")
    inverse = np.linalg.pinv(matrix)  # (2 × n; the inverse for two waves)
    ux = sum(inverse[0, i] * phases[i] for i in range(len(matrix)))
    uy = sum(inverse[1, i] * phases[i] for i in range(len(matrix)))
    return ux, uy


def lattice_displacement(image: np.ndarray, qs: list[np.ndarray], sigma: float,
                         means: list[float] | None = None) -> tuple[np.ndarray, np.ndarray]:
    """u(r) = (ux, uy) of the lattice of an image (pixels): its phases θ_i for the waves ``qs``, each on the 2π branch
    nearest to ``means`` (the reference map's mean phases; None: its own) and less them — so u is 0 on average on the
    reference map, and maps brought to it line up."""
    data = _prepared(image)
    phases = [lattice_phase(data, q, sigma, prepared=True) for q in qs]
    if means is None:
        means = [float(np.mean(theta)) for theta in phases]
    adjusted = []
    for theta, mean in zip(phases, means):
        theta = theta + 2 * math.pi * round((mean - float(np.mean(theta))) / (2 * math.pi))
        adjusted.append(theta - mean)
    return displacement_field(adjusted, qs)


def source_coordinates(ux: np.ndarray, uy: np.ndarray, shift: tuple[float, float] = (0.0, 0.0)
                       ) -> tuple[np.ndarray, np.ndarray]:
    """Where each pixel s of the corrected image is taken from in the measured one: s − u(r) with r = s − u(r) (one
    step from r ≈ s − u(s): u read where the point comes from), plus the image's ``shift`` (dy, dx)."""
    rows, cols = ux.shape
    y, x = np.indices((rows, cols), dtype=float)
    first_r, first_c = np.clip(y - uy, 0, rows - 1), np.clip(x - ux, 0, cols - 1)
    ux2, uy2 = sampled(ux, first_r, first_c), sampled(uy, first_r, first_c)
    return y - uy2 + shift[0], x - ux2 + shift[1]


def lattice_corrected(image: np.ndarray, peaks, sigma: float = 0.0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """One image corrected by Lawler–Fujita with the Bragg ``peaks`` (σ in pixels; 0: :data:`LATTICE_PERIODS`
    periods): (the corrected image, ux, uy)."""
    image = np.asarray(image, dtype=float)
    qs = [wave_vector(p, image.shape) for p in peaks[:3]]
    if sigma <= 0:
        sigma = max(2.0, LATTICE_PERIODS * lattice_period(peaks[:3], image.shape))
    ux, uy = lattice_displacement(image, qs, sigma)
    rows, cols = source_coordinates(ux, uy)
    return sampled(image, rows, cols), ux, uy


def sampled(image: np.ndarray, rows: np.ndarray, cols: np.ndarray) -> np.ndarray:
    """``image`` at fractional pixel coordinates (bilinear; outside it: NaN)."""
    from scipy.ndimage import map_coordinates

    image = np.asarray(image, dtype=float)
    finite = np.isfinite(image)
    values = map_coordinates(np.where(finite, image, 0.0), [rows, cols], order=1, mode="constant", cval=np.nan)
    if not finite.all():  # (a point next to a pixel without data has none either)
        weight = map_coordinates(finite.astype(float), [rows, cols], order=1, mode="constant", cval=0.0)
        values = np.where(weight > 0.999, values, np.nan)
    rows_max, cols_max = image.shape[0] - 1, image.shape[1] - 1
    outside = (rows < -1e-6) | (rows > rows_max + 1e-6) | (cols < -1e-6) | (cols > cols_max + 1e-6)
    return np.where(outside, np.nan, values)


# ------------------------------------------------------------------------------ the stack
def measured_area(valid: np.ndarray) -> list[int]:
    """[row0, row1, col0, col1] (ends excluded) of a rectangle where ``valid`` is all True: the edges with the most
    invalid points taken off one after the other."""
    rows, cols = valid.shape
    r0, r1, c0, c1 = 0, rows, 0, cols
    while r1 - r0 > 1 and c1 - c0 > 1 and not valid[r0:r1, c0:c1].all():
        part = valid[r0:r1, c0:c1]
        losses = {"top": 1 - part[0].mean(), "bottom": 1 - part[-1].mean(), "left": 1 - part[:, 0].mean(),
                  "right": 1 - part[:, -1].mean()}
        side = max(losses, key=losses.get)
        if side == "top":
            r0 += 1
        elif side == "bottom":
            r1 -= 1
        elif side == "left":
            c0 += 1
        else:
            c1 -= 1
    return [r0, r1, c0, c1]


def correct_stack(stack: GridData, reference: np.ndarray, settings: DriftSettings, index: int = 0,
                  progress: Callable[[int, int], bool] | None = None) -> tuple[GridData, dict]:
    """The stack (every channel) corrected for drift: ``reference`` = the reference image of each map (rows ×
    columns × maps, e.g. the topography recorded with each one) or a single image (one correction for every map);
    ``index``: the map the others are aligned on.  Returns the new stack and what was found: "shifts" (dy, dx) of
    each map, "peaks", "sigma" (pixels), "displacement" (the largest |u|, pixels), "area" ([row0, row1, col0, col1]
    kept).  ``progress(done, total)`` after each map; False stops (:class:`Cancelled`)."""
    rows, cols, count = stack.shape
    reference = np.asarray(reference, dtype=float)
    single = settings.single or reference.ndim == 2
    if reference.shape[:2] != (rows, cols) or (not single and reference.shape[2] != count):
        raise ValueError("The reference images do not match the maps")
    if not (settings.align or settings.lawler_fujita):
        raise ValueError("Choose the alignment, the Lawler–Fujita correction or both")
    index = min(max(int(index), 0), count - 1)
    base = reference if reference.ndim == 2 else reference[:, :, index]
    found: dict = {"shifts": [(0.0, 0.0)] * count, "peaks": None, "sigma": 0.0, "displacement": 0.0}
    qs, sigma, means = [], 0.0, None
    if settings.lawler_fujita:  # (two Bragg peaks; three for a hexagonal lattice)
        peaks = [tuple(p) for p in settings.peaks] if settings.peaks else lattice_peaks(base)
        if len(peaks) < 2:
            raise ValueError("No lattice found in the reference image: choose its Bragg peaks")
        qs = [wave_vector(p, (rows, cols)) for p in peaks[:3]]
        sigma = settings.sigma if settings.sigma > 0 else max(2.0, LATTICE_PERIODS * lattice_period(peaks[:3],
                                                                                                  (rows, cols)))
        prepared = _prepared(base)
        means = [float(np.mean(lattice_phase(prepared, q, sigma, prepared=True))) for q in qs]
        found.update(peaks=[tuple(float(v) for v in p) for p in peaks[:3]], sigma=float(sigma))
    y, x = np.indices((rows, cols), dtype=float)
    fields: dict[int, tuple[np.ndarray, np.ndarray]] = {}

    def coordinates(image: np.ndarray, shift: tuple[float, float]) -> tuple[np.ndarray, np.ndarray]:
        """Where each pixel of the corrected map is taken from in the measured one."""
        if not qs:
            return y + shift[0], x + shift[1]
        aligned = sampled(image, y + shift[0], x + shift[1])
        aligned = np.where(np.isfinite(aligned), aligned, np.nanmean(aligned) if np.isfinite(aligned).any() else 0.0)
        ux, uy = lattice_displacement(aligned, qs, sigma, means)
        found["displacement"] = max(found["displacement"], float(np.nanmax(np.hypot(ux, uy))))
        return source_coordinates(ux, uy, shift)

    if single:
        shared = coordinates(base, (0.0, 0.0))
    # the alignment: first without the lattice (averaged over its period: the right lattice vector), then by the
    # phases of the lattice (its peaks found here when it is not corrected)
    peaks_found = found["peaks"] or (bragg_peaks(base) if settings.align and not single else [])
    smooth = lattice_period(peaks_found[:2], (rows, cols)) if len(peaks_found) >= 2 else 0.0
    waves = [wave_vector(p, (rows, cols)) for p in peaks_found[:2]] if len(peaks_found) >= 2 else None
    found["alignment smoothing"] = smooth
    for k in range(count):
        if not single:
            shift = (image_shift(base, reference[:, :, k], smooth, qs=waves) if settings.align and k != index
                     else (0.0, 0.0))
            found["shifts"][k] = shift
            fields[k] = coordinates(reference[:, :, k], shift)
        if progress is not None and not progress(k + 1, count):
            raise Cancelled("The drift correction was stopped")
    channels = []
    for channel in stack.channels:
        data = np.asarray(channel.data, dtype=float)
        out = np.empty_like(data)
        for k in range(count):
            row, col = shared if single else fields[k]
            out[:, :, k] = sampled(data[:, :, k], row, col)
        channels.append(dataclasses.replace(channel, data=out))
    valid = np.all([np.isfinite(c.data).all(axis=2) for c in channels], axis=0)
    area = measured_area(valid) if settings.crop else [0, rows, 0, cols]
    found["area"] = area
    corrected = dataclasses.replace(stack, channels=channels, name=f"{stack.name} (drift corrected)")
    if area != [0, rows, 0, cols]:
        corrected = crop_grid(corrected, area)
        corrected = dataclasses.replace(corrected, name=f"{stack.name} (drift corrected)",
                                        info={k: v for k, v in corrected.info.items() if k != "Zoom"})
    return corrected, found
