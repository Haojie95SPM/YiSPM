# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Lawler–Fujita correction of an image (Advanced process ▸ Lawler–Fujita correction), no GUI code.

M. J. Lawler et al., Nature 466, 347 (2010): an atomically resolved image T(r) (topography, dI/dV, current...) is
the lattice of the sample distorted by the slow drifts of the scan (piezo creep, thermal drift, calibration):
T(r) = Σᵢ cos(Q̃ᵢ·(r + u(r)) + …), Q̃ᵢ the Bragg vectors of the lattice it should be, u(r) the displacement field.

* For each Bragg peak Qᵢ found in the image's Fourier transform (:func:`.drift.bragg_peaks`, or chosen), the image
  multiplied by e^{−iQᵢ·r} and averaged over a Gaussian of width σ (a few lattice periods) has the phase θᵢ(r): the
  phase of the lattice against the ideal wave Q̃ᵢ is φᵢ(r) = (Qᵢ − Q̃ᵢ)·r + θᵢ(r) = Q̃ᵢ·u(r), whence u(r)
  (:func:`.drift.displacement_field`), their mean phase taken off (the image's mean place kept): from two peaks
  exactly, or — a hexagonal lattice — from its **three** Bragg directions by least squares (:func:`.drift.lattice_peaks`
  finds the third), its symmetry used whole.
* The corrected image at s is the measured one at the r where r + u(r) = s (a few fixed-point steps: r = s − u(r)):
  its lattice is the ideal one.
* The lattice after correction (:data:`LATTICES`): **as measured** — the image's mean lattice, only the slow
  distortions removed — or an **ideal square / hexagonal lattice** of a chosen constant and orientation (the length
  calibration of the scanner, the angle between its axes and a uniform drift corrected as well).  Lengths and
  angles are physical (non-square pixels allowed).
* By-products: the displacement field (in the image's length unit), the lattice phases, the strain and rotation of
  the distortion (:func:`strain_maps`), the Fourier transforms before and after (:func:`transform_picture`).
* The same correction applies to the other channels of the image or to other images of the same scan
  (:meth:`LFResult.apply`); an image of another scan (a map measured after it) is corrected onto the same lattice
  from its own reference (``means``: the phases of the first one; ``shift``: aligned on it first).

Coordinates: pixels, x along the columns, y along the rows **downwards** (row 0 on top), as the arrays; a Bragg peak
is its place in the centred transform, (columns, rows) from the centre.  Physical quantities have y **upwards**.
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np

from .drift import (LATTICE_PERIODS, MIN_SCANNED, _prepared, displacement_field, lattice_peaks, lattice_period,
                    lattice_phase, peaks_for, sampled, scanned_area, transform_modulus, wave_vector)

LATTICES: dict[str, str] = {"measured": "As measured (the image's mean lattice)",
                            "square": "Ideal square lattice", "hexagonal": "Ideal hexagonal lattice"}
STEP_DEGREES = {"square": 90.0, "hexagonal": 60.0}
ITERATIONS = 5  # fixed-point steps of r = s − u(r)


@dataclasses.dataclass
class LFSettings:
    """What :func:`lawler_fujita` does."""

    peaks: tuple | None = None    # the Bragg peaks ((kx, ky), ...) in transform pixels: two, or three (a hexagonal
    #                               lattice); None: found (:func:`.drift.lattice_peaks`)
    sigma: float = 0.0            # pixels; 0: LATTICE_PERIODS lattice periods
    lattice: str = "measured"     # LATTICES
    constant: float = 0.0         # the ideal lattice constant (physical unit of ``step``); 0: as measured
    angle: float | None = None    # degrees: the direction of the first ideal Bragg peak (y up); None: as measured


@dataclasses.dataclass
class LFResult:
    """The correction of one image (see :func:`lawler_fujita`)."""

    corrected: np.ndarray
    ux: np.ndarray                 # u(r), pixels along the columns
    uy: np.ndarray                 # pixels along the rows (downwards)
    phases: list[np.ndarray]       # φᵢ(r) − its mean: the lattice phases against the ideal waves (rad)
    peaks: list[tuple]             # the Bragg peaks measured (transform pixels)
    ideal: list[tuple]             # the Bragg peaks after correction
    sigma: float                   # pixels
    rows: np.ndarray               # where each corrected pixel is taken from in the measured image
    cols: np.ndarray
    means: list[float]             # the mean phases taken off (to bring other images onto this one)
    shift: tuple[float, float] = (0.0, 0.0)

    def apply(self, image: np.ndarray) -> np.ndarray:
        """Another image of the same scan (another channel...) corrected alike."""
        return sampled(np.asarray(image, dtype=float), self.rows, self.cols)

    def displacement(self, step: tuple[float, float] = (1.0, 1.0)) -> tuple[np.ndarray, np.ndarray]:
        """(ux, uy) in physical units (``step``: the pixel size along Y, along X), y upwards."""
        return self.ux * step[1], -self.uy * step[0]

    @property
    def largest(self) -> float:
        """The largest |u| (pixels)."""
        return float(np.nanmax(np.hypot(self.ux, self.uy)))


# ------------------------------------------------------------------------------- the lattices
def physical_vector(peak: tuple[float, float], shape: tuple[int, int], step: tuple[float, float]) -> np.ndarray:
    """The wave vector of a peak in physical units (rad per unit of ``step``), y upwards."""
    q = wave_vector(peak, shape)
    return np.array([q[0] / step[1], -q[1] / step[0]])


def peak_of(vector: np.ndarray, shape: tuple[int, int], step: tuple[float, float]) -> tuple[float, float]:
    """The peak (transform pixels) of a physical wave vector (the inverse of :func:`physical_vector`)."""
    rows, cols = shape
    qx, qy = vector[0] * step[1], -vector[1] * step[0]
    return float(qx * cols / (2 * math.pi)), float(qy * rows / (2 * math.pi))


def lattice_constant(peaks, shape: tuple[int, int], step: tuple[float, float], lattice: str) -> float:
    """The lattice constant of the Bragg peaks (physical): 2π/|Q| for a square lattice, 4π/(√3|Q|) for a hexagonal
    one (the mean of the peaks)."""
    lengths = [float(np.hypot(*physical_vector(p, shape, step))) for p in peaks[:3]]
    k = float(np.mean(lengths)) if lengths else 0.0
    if k <= 0:
        return 0.0
    return 4 * math.pi / (math.sqrt(3) * k) if lattice == "hexagonal" else 2 * math.pi / k


def peak_angle(peak: tuple[float, float], shape: tuple[int, int], step: tuple[float, float]) -> float:
    """The direction of a Bragg peak (degrees, counter-clockwise from x, y upwards)."""
    vector = physical_vector(peak, shape, step)
    return math.degrees(math.atan2(vector[1], vector[0]))


def ideal_peaks(peaks, shape: tuple[int, int], step: tuple[float, float] = (1.0, 1.0), lattice: str = "measured",
                constant: float = 0.0, angle: float | None = None) -> list[tuple[float, float]]:
    """The two Bragg peaks of the lattice after correction (transform pixels): the measured ones, or those of an ideal
    square / hexagonal lattice of ``constant`` (physical; 0: the measured one) with a Bragg peak pointing at ``angle``
    (degrees; None: as the first measured peak) — each measured peak paired with the ideal peak nearest in
    direction (two different ones)."""
    peaks = [tuple(p) for p in peaks[:2 if lattice == "square" else 3]]
    if lattice not in STEP_DEGREES:
        return peaks
    a = constant if constant > 0 else lattice_constant(peaks, shape, step, lattice)
    if a <= 0:
        raise ValueError("No lattice constant: choose the Bragg peaks first")
    k = 4 * math.pi / (math.sqrt(3) * a) if lattice == "hexagonal" else 2 * math.pi / a
    start = math.radians(peak_angle(peaks[0], shape, step) if angle is None else angle)
    turn = math.radians(STEP_DEGREES[lattice])
    directions = [start + n * turn for n in range(int(round(2 * math.pi / turn)))]
    chosen: list[float] = []
    for peak in peaks:
        measured = math.radians(peak_angle(peak, shape, step))
        free = [t for t in directions if not any(math.isclose(t, c) for c in chosen)]
        chosen.append(min(free, key=lambda t: abs(math.remainder(t - measured, 2 * math.pi))))
    return [peak_of(np.array([k * math.cos(t), k * math.sin(t)]), shape, step) for t in chosen]


# ------------------------------------------------------------------------------- the correction
def lawler_fujita(image: np.ndarray, settings: LFSettings | None = None, step: tuple[float, float] = (1.0, 1.0),
                  means: list[float] | None = None, shift: tuple[float, float] = (0.0, 0.0),
                  ideal: list[tuple[float, float]] | None = None) -> LFResult:
    """The Lawler–Fujita correction of ``image`` (see the module's description).  ``step``: the pixel size (along Y,
    along X) for the ideal lattice's constant; ``means``: the mean phases of another image to bring this one onto
    (each phase on the 2π branch nearest to them); ``shift``: this image's shift from that one (dy, dx; it is aligned
    first); ``ideal``: the peaks after correction (default: from ``settings``).  ValueError without a lattice."""
    settings = settings or LFSettings()
    image = np.asarray(image, dtype=float)
    if image.ndim != 2 or min(image.shape) < 8:
        raise ValueError("The Lawler–Fujita correction needs an image of at least 8 × 8 pixels")
    area = scanned_area(image)
    r0, r1, c0, c1 = area
    if (r1 - r0, c1 - c0) != image.shape:  # an image scanned in part: the correction of that part
        if r1 <= r0 or c1 <= c0:
            raise ValueError("No lattice found: the image has no data to correct (no line of it varies — no value, "
                             "or one value everywhere)")
        if min(r1 - r0, c1 - c0) < MIN_SCANNED:
            raise ValueError(f"Only {c1 - c0} × {r1 - r0} pixels of the image were scanned (the scan was stopped): "
                             f"too few for the Lawler–Fujita correction (at least {MIN_SCANNED} each way)")
        part = (r1 - r0, c1 - c0)
        inside = lawler_fujita(image[r0:r1, c0:c1], dataclasses.replace(
            settings, peaks=tuple(peaks_for(settings.peaks, image.shape, part)) if settings.peaks else None),
            step, means, shift, ideal=peaks_for(ideal, image.shape, part) if ideal else None)
        return _placed(inside, image, area)
    shape = image.shape
    peaks = [tuple(p) for p in settings.peaks] if settings.peaks else lattice_peaks(image, step)
    if len(peaks) < 2:
        raise ValueError("No lattice found in the image: choose two Bragg peaks on its Fourier transform")
    peaks = peaks[:2 if settings.lattice == "square" else 3]  # (three: the directions of a hexagonal lattice)
    ideal = [tuple(p) for p in ideal[:len(peaks)]] if ideal else ideal_peaks(peaks, shape, step, settings.lattice,
                                                                             settings.constant, settings.angle)
    qs = [wave_vector(p, shape) for p in peaks]
    ideal_qs = [wave_vector(p, shape) for p in ideal]
    sigma = settings.sigma if settings.sigma > 0 else max(2.0, LATTICE_PERIODS * lattice_period(peaks, shape))
    y, x = np.indices(shape, dtype=float)
    data = image
    if shift != (0.0, 0.0):
        data = sampled(image, y + shift[0], x + shift[1])
    if not np.isfinite(data).all():
        finite = np.isfinite(data)
        data = np.where(finite, data, float(np.mean(data[finite])) if finite.any() else 0.0)
    data = _prepared(data)
    phases = []
    for q, ideal_q in zip(qs, ideal_qs):
        phases.append(lattice_phase(data, q, sigma, prepared=True) + (q[0] - ideal_q[0]) * x
                      + (q[1] - ideal_q[1]) * y)
    if means is None:
        means = [float(np.mean(phi)) for phi in phases]
    adjusted = []
    for phi, mean in zip(phases, means):
        phi = phi + 2 * math.pi * round((mean - float(np.mean(phi))) / (2 * math.pi))  # (the branch of ``means``)
        adjusted.append(phi - mean)
    ux, uy = displacement_field(adjusted, ideal_qs)
    rows, cols = shape
    row, col = y - uy, x - ux  # r = s − u(r), from r ≈ s − u(s)
    for _ in range(ITERATIONS - 1):
        row_c, col_c = np.clip(row, 0, rows - 1), np.clip(col, 0, cols - 1)
        row, col = y - sampled(uy, row_c, col_c), x - sampled(ux, row_c, col_c)
    row, col = row + shift[0], col + shift[1]
    return LFResult(corrected=sampled(image, row, col), ux=ux, uy=uy, phases=adjusted, peaks=peaks, ideal=ideal,
                    sigma=float(sigma), rows=row, cols=col, means=[float(m) for m in means], shift=tuple(shift))


def _placed(result: LFResult, image: np.ndarray, area: list[int]) -> LFResult:
    """The correction of the part ``area`` of an image (scanned in part) for the whole image: nothing elsewhere."""
    r0, r1, c0, c1 = area
    part = (r1 - r0, c1 - c0)

    def whole(values: np.ndarray, fill: float = np.nan) -> np.ndarray:
        out = np.full(image.shape, fill)
        out[r0:r1, c0:c1] = values
        return out

    rows, cols = whole(result.rows + r0, -1e9), whole(result.cols + c0, -1e9)  # (elsewhere: off the image)
    return LFResult(corrected=sampled(image, rows, cols), ux=whole(result.ux), uy=whole(result.uy),
                    phases=[whole(p) for p in result.phases], peaks=peaks_for(result.peaks, part, image.shape),
                    ideal=peaks_for(result.ideal, part, image.shape), sigma=result.sigma, rows=rows, cols=cols,
                    means=result.means, shift=result.shift)


def strain_maps(ux: np.ndarray, uy: np.ndarray, step: tuple[float, float] = (1.0, 1.0)) -> dict[str, np.ndarray]:
    """The derivatives of the displacement field (pixels; y downwards; ``step`` the pixel size along Y, along X) in
    physical axes (y upwards): the strains ε_xx = ∂ux/∂x, ε_yy = ∂uy/∂y, ε_xy = ½(∂ux/∂y + ∂uy/∂x) and the rotation
    ω = ½(∂uy/∂x − ∂ux/∂y) (radians, counter-clockwise)."""
    py, px = step
    dux_row, dux_col = np.gradient(np.asarray(ux, dtype=float))
    duy_row, duy_col = np.gradient(np.asarray(uy, dtype=float))
    return {"exx": dux_col, "eyy": duy_row,
            "exy": 0.5 * (-(px / py) * dux_row - (py / px) * duy_col),
            "rotation": 0.5 * (-(py / px) * duy_col + (px / py) * dux_row)}


def transform_picture(image: np.ndarray) -> np.ndarray:
    """log₁₀ of the Fourier transform's modulus (plane subtracted, Hann window; points without data as the mean),
    centred, first row on top (qy upwards) — to show the Bragg peaks; 0 … about 4."""
    image = np.asarray(image, dtype=float)
    modulus = transform_modulus(image)
    floor = float(np.percentile(modulus, 50)) or float(modulus.max()) or 1.0
    return np.log10(1.0 + modulus / floor)


def transform_axes(shape: tuple[int, int], step: tuple[float, float]) -> tuple[np.ndarray, np.ndarray]:
    """The qx (columns) and qy (rows from the **bottom**) of the pixel centres of :func:`transform_picture`, rad per
    unit of ``step``."""
    rows, cols = shape
    qx = (np.arange(cols) - cols // 2) * 2 * math.pi / (cols * step[1])
    # row r (from the top) is ky = r − rows // 2 downwards: the bottom row the lowest qy
    qy = (np.arange(rows) - (rows - 1 - rows // 2)) * 2 * math.pi / (rows * step[0])
    return qx, qy


def crop_image(image, region: list[int]):
    """The part ``region`` = [row0, row1, col0, col1] (ends excluded, row 0 at the top) of an
    :class:`~yispm.core.data.ImageData`, its frame that part of the image's."""
    from .grid import frame_of, to_sample

    row0, row1, col0, col1 = (int(v) for v in region)
    rows, cols = image.shape
    channels = [dataclasses.replace(c, data=np.array(c.data[row0:row1, col0:col1], dtype=float))
                for c in image.channels]
    changes: dict = dict(channels=channels)
    if image.x_size > 0 and image.y_size > 0 and not image.axes:
        changes.update(x_size=image.x_size * (col1 - col0) / cols, y_size=image.y_size * (row1 - row0) / rows,
                       origin=(0.0, 0.0))
        changes.update(zip(("x_offset", "y_offset"), to_sample(frame_of(image), (col0 + col1) / 2 / cols,
                                                                 1 - (row0 + row1) / 2 / rows)))
    return dataclasses.replace(image, **changes)


def settings_text(settings: LFSettings, result: LFResult, step: tuple[float, float], unit: str) -> str:
    """The correction in a few words, e.g. "Bragg peaks (16.0, 0.0) and (0.0, 16.0), σ = 1.2 nm, ideal hexagonal
    lattice a = 0.35 nm at 30°"."""
    peaks = " and ".join(f"({kx:.2f}, {ky:.2f})" for kx, ky in result.peaks)
    sigma = result.sigma * step[1]
    text = f"Bragg peaks {peaks} (transform pixels), σ = {sigma:.3g} {unit}"
    if settings.lattice in STEP_DEGREES:
        shape = result.corrected.shape
        a = lattice_constant(result.ideal, shape, step, settings.lattice)
        text += (f", {LATTICES[settings.lattice].lower()} a = {a:.4g} {unit} at "
                 f"{peak_angle(result.ideal[0], shape, step):.1f}°")
    else:
        text += ", onto the image's mean lattice"
    return text
