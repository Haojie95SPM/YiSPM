# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The lattice of the Bragg peaks chosen on a 2D Fourier transform (the 2D FFT filter window's *Snap lattice*, user's
wish: the FFT and Process ▸ Lattice together), no GUI code.

Coordinates are those of :mod:`.fourier2d`: k = 1/wavelength in 1/(the unit of the pixel size), kx to the right, ky
up; positions in the image from its **bottom-left corner** (x to the right, y up), in the unit of the pixel size.

1. **The peaks** (:func:`peak_in_region`): in each area drawn around a spot, its highest point of the modulus (k = 0
   left out), to a fraction of a pixel (the vertex of the parabola through it and its neighbours along each axis);
   then (:func:`refine_peak`) moved to the **mean wave vector** of the lattice in the image
   (:func:`.drift.refined_peak`: the phase of the lattice wave stops rising across the image) — far more precise
   than the transform's pixels.  Two areas around a peak and its mirror image hold one wave (:func:`same_waves`: one
   colour in the window).
2. **The reciprocal lattice** (:func:`reciprocal_basis`): the two shortest peaks of different directions, reduced
   (the shortest basis G₁, G₂ of the lattice they make); every peak indexed, k = n G₁ + m G₂ — whole numbers within
   :data:`INDEX_TOLERANCE`, else the peak is not of that lattice and left out (a peak and its mirror image are one
   wave) —; G₁ and G₂ then fitted by least squares to all the peaks of the lattice (a third peak of a hexagonal
   lattice, higher orders: all used).
3. **The lattice** (:func:`real_space`): a₁, a₂ with aᵢ · Gⱼ = δᵢⱼ, reduced (the shortest vectors, the angle between
   them 60° … 120°), V2 counter-clockwise from V1.
4. **Its kind** (:func:`ideal_lattices`): the hexagonal, square, rectangular or centred rectangular lattice nearest the
   measured one (the same sites, its lengths and directions averaged) is taken when its sites stay within
   :data:`SNAP_TOLERANCE` nearest-neighbour distances of the measured ones **over the whole image** (its farthest
   corner from the centre: a lattice off by 1 % is a whole period off after 100 periods); otherwise the lattice is
   kept as measured: *oblique*, its two vectors exactly.
5. **Its centre** (:func:`lattice_site`): a site on the atoms — the highest point, nearest the centre asked, of the
   lattice's waves Σ |cₖ| cos(2π Gₖ·s + φₖ), cₖ the image (its mean subtracted, under a Hann window or the window on
   the image) projected on each wave of the lattice: the bright places of the image's Bragg-filtered lattice.
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np

from . import fourier2d
from .drift import refined_peak

INDEX_TOLERANCE = 0.2       # a peak is of the lattice when its indices on G₁, G₂ are whole numbers within this
COLLINEAR_DEGREES = 10.0    # two peaks within this angle of one line: one direction (no 2D lattice from them)
SNAP_TOLERANCE = 0.1        # an ideal lattice is taken when its sites stay within this share of the nearest-neighbour
#                             distance of the measured lattice's over the whole image
SITE_GRID = 48              # the lattice's waves searched for their highest point on this many fractions of a cell…
SITE_ROUNDS = 4             # … then on finer grids around it, this many times
IDEAL_KINDS = ("hexagonal", "square", "rectangular", "centred_rectangular")  # in order: the most symmetric first
PERIODS = {"hexagonal": 60.0, "square": 90.0, "rectangular": 180.0, "centred_rectangular": 180.0,
           "oblique": 180.0}  # the rotation of V1 is given within ± half of this (the same lattice)
# the kinds of which each kind is a distorted one (more symmetric), and how near one must be to be named (in
# nearest-neighbour distances off over the image)
HIGHER = {"rectangular": ("square",), "centred_rectangular": ("hexagonal", "square"), "oblique": IDEAL_KINDS}
CLOSE = 1.0
SAME_WAVE = 1.5             # two peaks this near (pixels of the transform), or one near the other's mirror: one wave


@dataclasses.dataclass
class SnappedLattice:
    """The lattice of the Bragg peaks chosen (see the module): as Process ▸ Lattice takes it — ``kind``, ``a`` = |V1|,
    ``b`` = |V2|, ``gamma`` the angle from V1 to V2 and ``rotation`` the direction of V1 (degrees, counter-clockwise
    from +x), ``centre`` a site —, with what it was made from."""

    kind: str
    a: float
    b: float
    gamma: float
    rotation: float
    centre: tuple[float, float]
    vectors: tuple[np.ndarray, np.ndarray]          # V1, V2 as measured (reduced; V2 counter-clockwise from V1)
    reciprocal: tuple[np.ndarray, np.ndarray]       # G₁, G₂ fitted (k = 1/wavelength)
    peaks: list[tuple[float, float] | None]         # the peak of each area (None: none in it)
    indices: list[tuple[int, int] | None]           # its (n, m) on G₁, G₂ (None: not of the lattice, left out)
    misfits: dict[str, float] = dataclasses.field(default_factory=dict)  # each ideal kind: how far its sites go
    #                                                 from the measured ones over the image, in nearest-neighbour distances

    @property
    def waves(self) -> int:
        """The waves of the lattice used: the peaks of it, a peak and its mirror image (or the same peak twice) once."""
        return len({max(i, (-i[0], -i[1])) for i in self.indices if i is not None})

    def more_symmetric(self) -> tuple[str, float] | None:
        """Of the kinds more symmetric than the one taken (:data:`HIGHER`) within :data:`CLOSE`, the most symmetric
        and its misfit — what the lattice is a distorted one of (a sheared hexagonal lattice: hexagonal, though a
        centred rectangular one may be nearer); None: none."""
        kinds = [k for k in HIGHER.get(self.kind, ()) if self.misfits.get(k, math.inf) <= CLOSE]
        return (kinds[0], self.misfits[kinds[0]]) if kinds else None


# ------------------------------------------------------------------------------------------------------------ peaks
def _vertex(a: float, b: float, c: float) -> float:
    """Where the parabola through (−1, a), (0, b), (1, c) is highest (within half a pixel; 0: none)."""
    curvature = a - 2 * b + c
    offset = 0.5 * (a - c) / curvature if curvature < 0 else 0.0
    return offset if math.isfinite(offset) and abs(offset) <= 0.5 else 0.0


def peak_in_region(transform: fourier2d.Transform, region: dict) -> tuple[float, float] | None:
    """The Bragg peak an area drawn around a spot holds (a region of :func:`.fourier2d.region_weights`): its highest
    point of the modulus — k = 0 left out —, refined by the vertex of the parabola along each axis.  None: no point of
    the transform in it, or nothing but zeros."""
    rows, cols, weight = fourier2d.region_points(transform, region)
    if not weight.size or not (weight > 0).any():
        return None
    n_rows, n_cols = transform.coefficients.shape
    r0, r1 = max(0, rows.start - 1), min(n_rows, rows.stop + 1)  # (a pixel around it: the parabola's neighbours)
    c0, c1 = max(0, cols.start - 1), min(n_cols, cols.stop + 1)
    modulus = np.abs(transform.coefficients[r0:r1, c0:c1])
    inside = np.zeros(modulus.shape, dtype=bool)
    inside[rows.start - r0:rows.stop - r0, cols.start - c0:cols.stop - c0] = weight > 0
    zero = (n_rows // 2 - r0, n_cols // 2 - c0)  # (k = 0: the mean, not a peak)
    if 0 <= zero[0] < inside.shape[0] and 0 <= zero[1] < inside.shape[1]:
        inside[zero] = False
    candidates = np.where(inside & np.isfinite(modulus), modulus, -np.inf)
    r, c = np.unravel_index(int(np.argmax(candidates)), candidates.shape)
    if not candidates[r, c] > 0:
        return None
    dr = _vertex(modulus[r - 1, c], modulus[r, c], modulus[r + 1, c]) if 0 < r < modulus.shape[0] - 1 else 0.0
    dc = _vertex(modulus[r, c - 1], modulus[r, c], modulus[r, c + 1]) if 0 < c < modulus.shape[1] - 1 else 0.0
    u, v = transform.axis_values(1), transform.axis_values(0)
    du, dv = (u[1] - u[0] if len(u) > 1 else 1.0), (v[1] - v[0] if len(v) > 1 else 1.0)
    peak = (float(u[0] + (c0 + c + dc) * du), float(v[0] + (r0 + r + dr) * dv))
    return peak if math.hypot(peak[0] / du, peak[1] / dv) >= 1.0 else None  # (within a pixel of k = 0: none)


def refine_peak(image: np.ndarray, step: tuple[float, float], peak: tuple[float, float]) -> tuple[float, float]:
    """``peak`` moved to the mean wave vector of the lattice wave in ``image`` (first row on top; pixel size ``step``
    along Y, along X) — :func:`.drift.refined_peak`, which stays put when no lattice wave is near."""
    rows, cols = np.shape(image)
    width, height = cols * step[1], rows * step[0]
    # (drift's peaks: pixels of the image's own transform from q = 0, y downwards)
    moved = refined_peak(np.asarray(image, dtype=float), (peak[0] * width, -peak[1] * height))
    return float(moved[0] / width), float(-moved[1] / height)


def same_waves(transform: fourier2d.Transform, peaks: list[tuple[float, float] | None]) -> list[int | None]:
    """Which wave each peak is — 0, 1, 2… in the order the peaks first come (None: no peak) —: a peak within
    :data:`SAME_WAVE` pixels of the transform of an earlier one, or of its mirror image (−k: the same wave), is that
    one's (the colours of Snap lattice's peaks, user's wish: a peak and its mirror image one colour)."""
    u, v = transform.axis_values(1), transform.axis_values(0)
    du, dv = (u[1] - u[0] if len(u) > 1 else 1.0), (v[1] - v[0] if len(v) > 1 else 1.0)
    pixel = np.array([du, dv])
    waves: list[int | None] = []
    firsts: list[np.ndarray] = []
    for peak in peaks:
        if peak is None:
            waves.append(None)
            continue
        k = np.asarray(peak, dtype=float) / pixel
        wave = next((n for n, q in enumerate(firsts)
                     if min(np.hypot(*(k - q)), np.hypot(*(k + q))) <= SAME_WAVE), None)
        if wave is None:
            wave = len(firsts)
            firsts.append(k)
        waves.append(wave)
    return waves


# ------------------------------------------------------------------------------------------------------ the lattice
def reduced(a, b) -> tuple[np.ndarray, np.ndarray]:
    """The shortest basis of the lattice of ``a`` and ``b`` (Lagrange–Gauss): |a| ≤ |b| and |a·b| ≤ |a|²/2."""
    a, b = np.array(a, dtype=float), np.array(b, dtype=float)
    if a @ a > b @ b:
        a, b = b, a
    for _ in range(64):
        b = b - round(float(a @ b / (a @ a))) * a
        if b @ b >= (a @ a) * (1.0 - 1e-12):
            break
        a, b = b, a
    return a, b


def _cross(a: np.ndarray, b: np.ndarray) -> float:
    return float(a[0] * b[1] - a[1] * b[0])


def _indexed(basis: np.ndarray, vectors: list[np.ndarray]) -> list[tuple[int, int] | None]:
    """Each vector's indices (n, m) on the rows G₁, G₂ of ``basis`` — None when they are not whole numbers within
    :data:`INDEX_TOLERANCE` (or both 0)."""
    indices: list[tuple[int, int] | None] = []
    for vector in vectors:
        fractions = np.linalg.solve(basis.T, vector)
        whole = np.round(fractions)
        fits = bool(np.all(np.abs(fractions - whole) <= INDEX_TOLERANCE)) and bool(np.any(whole != 0))
        indices.append((int(whole[0]), int(whole[1])) if fits else None)
    return indices


def reciprocal_basis(peaks: list[tuple[float, float]]) -> tuple[tuple[np.ndarray, np.ndarray],
                                                                    list[tuple[int, int] | None]]:
    """G₁, G₂ of the lattice of ``peaks`` (k = 1/wavelength) and each peak's indices (n, m) — k = n G₁ + m G₂ —, None
    for a peak not of that lattice (see the module, step 2): of every two peaks of different directions, reduced, the
    basis that indexes the most peaks (a stray spot chosen too is left out, a superstructure's peaks index the
    atoms' too), then fitted to all of them.  ValueError: no two peaks of different directions."""
    vectors = [np.asarray(p, dtype=float) for p in peaks]
    lengths = [float(np.hypot(*v)) for v in vectors]
    usable = [k for k in range(len(vectors)) if lengths[k] > 0]
    if not usable:
        raise ValueError("no Bragg peak in the areas drawn: drag around the spots of the lattice")
    sine = math.sin(math.radians(COLLINEAR_DEGREES))
    best = None
    for n, i in enumerate(usable):
        for j in usable[n + 1:]:
            if abs(_cross(vectors[i], vectors[j])) <= sine * lengths[i] * lengths[j]:
                continue  # (one direction: no lattice of these two)
            basis = np.array(reduced(vectors[i], vectors[j]))
            indices = [None] * len(vectors)
            for k, index in zip(usable, _indexed(basis, [vectors[k] for k in usable])):
                indices[k] = index
            # the most peaks; of as many, the coarsest reciprocal lattice (the smallest cell that explains them)
            key = (sum(index is not None for index in indices), abs(_cross(basis[0], basis[1])))
            if best is None or key[0] > best[0][0] or (key[0] == best[0][0] and key[1] > best[0][1] * (1 + 1e-9)):
                best = (key, indices)
    if best is None:
        raise ValueError("the peaks chosen lie along one direction (a peak and its mirror image are one): choose at "
                         "least two Bragg peaks of different directions")
    indices = best[1]
    used = [(i, v) for i, v in zip(indices, vectors) if i is not None]
    fitted = np.linalg.lstsq(np.array([i for i, _ in used], dtype=float), np.array([v for _, v in used]), rcond=None)[0]
    return (fitted[0], fitted[1]), indices


def real_space(reciprocal: tuple[np.ndarray, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """The lattice of the reciprocal basis G₁, G₂ (k = 1/wavelength): a₁, a₂ with aᵢ · Gⱼ = δᵢⱼ, reduced, a₂
    counter-clockwise from a₁ (the angle between them 60° … 120°)."""
    vectors = np.linalg.inv(np.array(reciprocal, dtype=float)).T  # (rows: a₁, a₂)
    a1, a2 = reduced(vectors[0], vectors[1])
    if _cross(a1, a2) < 0:
        a2 = -a2
    return a1, a2


# ---------------------------------------------------------------------------------------------------- the centre
def lattice_site(image: np.ndarray, step: tuple[float, float], reciprocal: tuple[np.ndarray, np.ndarray],
                 indices: list[tuple[int, int] | None], near: tuple[float, float],
                 weights: np.ndarray | None = None) -> tuple[float, float]:
    """A site of the lattice on the atoms: the highest point, nearest ``near``, of the lattice's waves (see the
    module, step 5) — ``indices`` the waves taken (n, m on the reciprocal basis; None left out), ``weights`` the window
    over the image (first row on top; None: a Hann window over the whole image)."""
    data = np.asarray(image, dtype=float)
    rows, cols = data.shape
    dy, dx = step
    finite = np.isfinite(data)
    window = fourier2d.window_array(data.shape, "hann1") if weights is None else np.asarray(weights, dtype=float)
    window = np.where(finite, window, 0.0)
    total = float(window.sum())
    if total <= 0:
        return near
    mean = float((window * np.where(finite, data, 0.0)).sum() / total)
    values = np.where(finite, data - mean, 0.0) * window
    x = (np.arange(cols) + 0.5) * dx - near[0]
    y = (rows - np.arange(rows) - 0.5) * dy - near[1]
    g1, g2 = (np.asarray(g, dtype=float) for g in reciprocal)
    waves = []
    for n, m in dict.fromkeys(max(i, (-i[0], -i[1])) for i in indices if i is not None):  # (±k: one wave)
        g = n * g1 + m * g2
        c = complex(np.exp(-2j * math.pi * g[1] * y) @ (values @ np.exp(-2j * math.pi * g[0] * x)))
        waves.append((n, m, abs(c), math.atan2(c.imag, c.real)))
    if not waves or not any(w[2] > 0 for w in waves):
        return near
    n = np.array([w[0] for w in waves], dtype=float)
    m = np.array([w[1] for w in waves], dtype=float)
    amplitude = np.array([w[2] for w in waves])
    phase = np.array([w[3] for w in waves])

    def best(f1: np.ndarray, f2: np.ndarray) -> tuple[float, float]:
        """The highest point of the waves among the fractions (f1, f2) of a₁, a₂ (the dual basis of G₁, G₂)."""
        angles = 2 * math.pi * (f1[..., None] * n + f2[..., None] * m) + phase
        total = (amplitude * np.cos(angles)).sum(axis=-1)
        k = np.unravel_index(int(np.argmax(total)), total.shape)
        return float(f1[k]), float(f2[k])

    span = np.arange(SITE_GRID) / SITE_GRID - 0.5
    f1, f2 = best(*np.meshgrid(span, span, indexing="ij"))
    width = 1.0 / SITE_GRID
    for _ in range(SITE_ROUNDS):
        fine = np.linspace(-width, width, 9)
        f1, f2 = best(*np.meshgrid(f1 + fine, f2 + fine, indexing="ij"))
        width /= 4
    a1, a2 = np.linalg.inv(np.array([g1, g2])).T  # (the dual basis: the fractions' vectors)
    site = f1 * a1 + f2 * a2
    site = min((site + i * a1 + j * a2 for i in (-1, 0, 1) for j in (-1, 0, 1)), key=lambda s: float(np.hypot(*s)))
    return float(near[0] + site[0]), float(near[1] + site[1])


# ------------------------------------------------------------------------------------------------------- its kind
def _angle(vector: np.ndarray) -> float:
    return math.atan2(float(vector[1]), float(vector[0]))


def _mean_angle(angles: list[float]) -> float:
    return float(np.angle(np.sum(np.exp(1j * np.asarray(angles)))))


def _polar(length: float, angle: float) -> np.ndarray:
    return length * np.array([math.cos(angle), math.sin(angle)])


def wrapped(angle: float, period: float) -> float:
    """An angle (degrees) within ± half of ``period`` (−period/2 excluded)."""
    value = -((-angle + period / 2) % period - period / 2)
    return 0.0 if value == 0 else value


def misfit(measured: tuple[np.ndarray, np.ndarray], ideal: tuple[np.ndarray, np.ndarray],
           offsets: list[np.ndarray]) -> float:
    """The largest distance between the sites of two lattices of the same indexing (measured aᵢ, ideal bᵢ) over the
    ``offsets`` from their common site (the corners of the image): a site f₁a₁ + f₂a₂ is f₁(b₁ − a₁) + f₂(b₂ − a₂)
    away from its ideal place."""
    m = np.column_stack(measured)
    difference = (np.column_stack(ideal) - m) @ np.linalg.inv(m)
    return max(float(np.hypot(*(difference @ offset))) for offset in offsets)


def ideal_lattices(a1: np.ndarray, a2: np.ndarray) -> list[tuple[str, tuple, tuple, dict]]:
    """The ideal lattices nearest the measured one (a₁, a₂ reduced, a₂ counter-clockwise from a₁): (kind, the measured
    vectors matched, the ideal ones, its values a, b, rotation in degrees) for each kind of :data:`IDEAL_KINDS` (the
    centred rectangular: its best pair of equal sides)."""
    found = []
    second = a2 if a1 @ a2 >= 0 else a2 + a1  # (hexagonal: the vectors 60° apart)
    third = second - a1
    length = float(np.mean([np.hypot(*v) for v in (a1, second, third)]))
    turn = _mean_angle([_angle(a1), _angle(second) - math.pi / 3, _angle(third) - 2 * math.pi / 3])
    found.append(("hexagonal", (a1, second), (_polar(length, turn), _polar(length, turn + math.pi / 3)),
                  {"a": length, "b": length, "rotation": math.degrees(turn)}))
    turn = _mean_angle([_angle(a1), _angle(a2) - math.pi / 2])
    side = float(np.mean([np.hypot(*a1), np.hypot(*a2)]))
    found.append(("square", (a1, a2), (_polar(side, turn), _polar(side, turn + math.pi / 2)),
                  {"a": side, "b": side, "rotation": math.degrees(turn)}))
    sides = (float(np.hypot(*a1)), float(np.hypot(*a2)))
    found.append(("rectangular", (a1, a2), (_polar(sides[0], turn), _polar(sides[1], turn + math.pi / 2)),
                  {"a": sides[0], "b": sides[1], "rotation": math.degrees(turn)}))
    # centred rectangular: two primitive vectors p, q of one length — the cell's sides p + q and q − p (at right
    # angles), the second site in its middle
    pairs = []
    for p, q in ((a1, a2), (a2, a2 - a1), (a2 + a1, a2)):
        c1, c2 = p + q, q - p
        turn = _mean_angle([_angle(c1), _angle(c2) - math.pi / 2])
        ideal_c1, ideal_c2 = _polar(float(np.hypot(*c1)), turn), _polar(float(np.hypot(*c2)), turn + math.pi / 2)
        pairs.append(("centred_rectangular", (p, q), ((ideal_c1 - ideal_c2) / 2, (ideal_c1 + ideal_c2) / 2),
                      {"a": float(np.hypot(*c1)), "b": float(np.hypot(*c2)), "rotation": math.degrees(turn)}))
    found.extend(pairs)
    return found


def snap_kind(a1: np.ndarray, a2: np.ndarray, centre: tuple[float, float], size: tuple[float, float]
              ) -> tuple[str, dict, dict[str, float]]:
    """(kind, its values a, b, gamma, rotation, the misfit of each ideal kind) of the measured lattice a₁, a₂ (reduced,
    a₂ counter-clockwise from a₁) on an image of ``size`` (width, height) with a site at ``centre``: the most symmetric
    ideal kind within :data:`SNAP_TOLERANCE` (see the module, step 4), else "oblique" as measured."""
    offsets = [np.array([x - centre[0], y - centre[1]]) for x in (0.0, size[0]) for y in (0.0, size[1])]
    nearest = float(np.hypot(*a1))
    best: dict[str, tuple[float, dict]] = {}
    for kind, measured, ideal, values in ideal_lattices(a1, a2):
        score = misfit(measured, ideal, offsets) / nearest
        if kind not in best or score < best[kind][0]:  # (the centred rectangular: its best pair)
            best[kind] = (score, values)
    misfits = {kind: score for kind, (score, _values) in best.items()}
    for kind in IDEAL_KINDS:
        score, values = best[kind]
        if score <= SNAP_TOLERANCE:
            gamma = 60.0 if kind == "hexagonal" else 90.0
            return kind, {**values, "gamma": gamma, "rotation": wrapped(values["rotation"], PERIODS[kind])}, misfits
    rotation = math.degrees(_angle(a1))
    gamma = math.degrees(math.atan2(_cross(a1, a2), float(a1 @ a2)))
    return "oblique", {"a": float(np.hypot(*a1)), "b": float(np.hypot(*a2)), "gamma": gamma,
                       "rotation": wrapped(rotation, PERIODS["oblique"])}, misfits


# ------------------------------------------------------------------------------------------------------ all of it
def snap_lattice(transform: fourier2d.Transform, image: np.ndarray, step: tuple[float, float], regions: list[dict],
                 near: tuple[float, float], weights: np.ndarray | None = None, refine: bool = True) -> SnappedLattice:
    """The lattice of the Bragg peaks in the areas ``regions`` drawn on ``transform`` (2D-FFT) of ``image`` (first row
    on top; pixel size ``step`` along Y, along X), centred on the site nearest ``near`` (see the module).
    ``weights``: the window on the image the transform was made with (None: none); ``refine``: the peaks moved to the
    lattice's mean wave vector in the whole image.  ValueError (in words for the user): no lattice from these areas."""
    if transform.fft_type != "2d":
        raise ValueError("only on a 2D-FFT")
    peaks = [peak_in_region(transform, region) for region in regions]
    if refine:
        peaks = [refine_peak(image, step, p) if p is not None else None for p in peaks]
    found = [k for k, p in enumerate(peaks) if p is not None]
    reciprocal, found_indices = reciprocal_basis([peaks[k] for k in found])
    indices: list[tuple[int, int] | None] = [None] * len(peaks)
    for k, index in zip(found, found_indices):
        indices[k] = index
    a1, a2 = real_space(reciprocal)
    centre = lattice_site(image, step, reciprocal, indices, near, weights)
    rows, cols = np.shape(image)
    kind, values, misfits = snap_kind(a1, a2, centre, (cols * step[1], rows * step[0]))
    direction = math.degrees(_angle(a1))
    if abs(wrapped(direction, 180.0) - direction) > 90.0:
        a1, a2 = -a1, -a2  # (the measured vectors as the oblique lattice gives them: V1 within ±90° of +x)
    return SnappedLattice(kind=kind, a=values["a"], b=values["b"], gamma=values["gamma"], rotation=values["rotation"],
                          centre=centre, vectors=(a1, a2), reciprocal=reciprocal, peaks=peaks, indices=indices,
                          misfits=misfits)
