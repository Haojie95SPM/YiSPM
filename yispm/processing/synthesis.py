# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic images (Advanced process ▸ Miscellaneous ▸ Synthetic image, user's wish): images whose answer is known — to
try the program's tools on them (the 2D FFT and its filters, Lawler–Fujita, GPA, QPI, Plane, Remove Lines, grains,
terraces…) or to compare a measurement with a model.  No GUI code.

* **Plane waves** (:func:`plane_waves`): z = Σ A·cos(2π **k**·**r** − φ), each wave given by its amplitude A, period
  λ = 1/|**k**|, the direction θ of **k** and its phase φ; optionally each **k** moved to the nearest one with a whole
  number of periods across the frame (:func:`periodic_wave`): the image is then periodic, its Fourier transform has
  sharp peaks (no leakage).
* **Atomic lattice** (:func:`lattice_sites`, :func:`gaussian_atoms`): a Gaussian bump on each site of a lattice —
  the vectors **a**₁, **a**₂ and the sites of a cell (a basis: honeycomb, kagome…) —, with a **domain wall** (the atoms
  beyond a line shifted by a fraction of the lattice vectors: an antiphase boundary, a stacking fault), a **periodic
  modulation** (a displacement wave — a periodic lattice distortion, along **q** or across it — and a modulation of the
  heights — the contrast of a charge density wave) and **vacancies** (atoms missing at random).
* **Steps** (:func:`steps`): terraces of one step height, edges straight and smooth (tanh) or sharp.
* **Islands and bumps** (:func:`islands`): flat-topped discs with a smooth edge or Gaussian bumps — one at the centre
  or many at random places, of sizes spread at random; a negative height makes pits.
* **Imperfections** (:func:`imperfections`): a tilt (a plane), white noise, line noise (an offset of each scan line).

Coordinates: x along the columns from the left edge, y upwards from the bottom edge (as the image's axes), in metres;
pixel (r, c) — row 0 on top — has its centre at x = (c + ½)·pₓ, y = (rows − r − ½)·p_y.  The waves and the lattice
have their origin at the centre of the frame.  Angles in degrees, counter-clockwise from +X.  Random parts (vacancies,
islands, noise) come from a seed: the same seed gives the same image.
"""

from __future__ import annotations

import dataclasses
import math
from pathlib import Path

import numpy as np

from ..core.data import Channel, ImageData

FWHM_SIGMA = 2.0 * math.sqrt(2.0 * math.log(2.0))  # FWHM of a Gaussian / its σ
EDGE = 2.0 * math.atanh(0.8)  # ½(1 + tanh(u)) rises from 10 % to 90 % over Δu = this: u = EDGE·d/w for a 10–90 % width w
MAX_PIXELS = 4096 * 4096       # an image this large at most
MAX_ATOMS = 2_000_000          # atoms on the frame at most
MAX_ISLANDS = 5000
ATOM_REACH = 4.0               # each atom drawn out to this many σ
BATCH = 4_000_000              # values computed at once while drawing the atoms (memory)


@dataclasses.dataclass
class Frame:
    """The image's frame: its size (m) and pixels."""

    width: float
    height: float
    columns: int
    rows: int

    def checked(self) -> "Frame":
        if not (math.isfinite(self.width) and math.isfinite(self.height) and self.width > 0 and self.height > 0):
            raise ValueError("The frame needs a width and a height above 0")
        if self.columns < 2 or self.rows < 2:
            raise ValueError("The image needs at least 2 × 2 pixels")
        if self.columns * self.rows > MAX_PIXELS:
            raise ValueError(f"At most {MAX_PIXELS:,} pixels (4096 × 4096)")
        return self

    @property
    def pixel(self) -> tuple[float, float]:
        """The size of a pixel (along Y, along X)."""
        return self.height / self.rows, self.width / self.columns

    @property
    def centre(self) -> tuple[float, float]:
        return self.width / 2.0, self.height / 2.0

    def coordinates(self) -> tuple[np.ndarray, np.ndarray]:
        """x, y of every pixel's centre from the centre of the frame (2D arrays, row 0 on top)."""
        py, px = self.pixel
        x = (np.arange(self.columns) + 0.5) * px - self.width / 2.0
        y = (self.rows - np.arange(self.rows) - 0.5) * py - self.height / 2.0
        return np.broadcast_to(x, (self.rows, self.columns)), np.broadcast_to(y[:, None], (self.rows, self.columns))


def _unit(angle: float) -> np.ndarray:
    """The unit vector along ``angle`` (exact along the axes: cos 90° is 0, not 6e-17)."""
    turn = math.radians(angle)
    vector = np.array([math.cos(turn), math.sin(turn)])
    vector[np.abs(vector) < 1e-15] = 0.0
    return vector


def _rise(distance: np.ndarray, width: float) -> np.ndarray:
    """0 → 1 across 0: ½(1 + tanh) rising from 10 % to 90 % over ``width``; a sharp step for a width of 0."""
    if width > 0:
        return 0.5 * (1.0 + np.tanh(EDGE * distance / width))
    return (distance > 0).astype(float) + 0.5 * (distance == 0)


# --------------------------------------------------------------------------------------------------- plane waves
@dataclasses.dataclass
class Wave:
    """A plane wave A·cos(2π **k**·**r** − φ): |**k**| = 1/period, **k** along ``angle``."""

    amplitude: float
    period: float        # m
    angle: float = 0.0   # the direction of k, degrees
    phase: float = 0.0   # degrees

    def vector(self) -> np.ndarray:
        """**k** (cycles per metre)."""
        if not (math.isfinite(self.period) and self.period > 0):
            raise ValueError("A wave needs a period above 0")
        return _unit(self.angle) / self.period


def periodic_wave(wave: Wave, frame: Frame) -> Wave:
    """``wave`` with **k** moved to the nearest one with whole numbers of periods across the frame (kₓ·width and
    k_y·height whole): the image periodic, each wave on one point of its Fourier transform.  A wave longer than the
    frame: amplitude kept, period infinite (a constant: cos φ)."""
    kx, ky = wave.vector()
    nx, ny = round(kx * frame.width), round(ky * frame.height)
    kx, ky = nx / frame.width, ny / frame.height
    k = math.hypot(kx, ky)
    if k == 0:
        return dataclasses.replace(wave, period=math.inf, angle=wave.angle)
    return dataclasses.replace(wave, period=1.0 / k, angle=math.degrees(math.atan2(ky, kx)))


def plane_waves(frame: Frame, waves: list[Wave], periodic: bool = False) -> np.ndarray:
    """The sum of ``waves`` over the frame (``periodic``: each made periodic first, :func:`periodic_wave`)."""
    frame.checked()
    x, y = frame.coordinates()
    z = np.zeros((frame.rows, frame.columns))
    for wave in waves:
        if periodic:
            wave = periodic_wave(wave, frame)
        if math.isinf(wave.period):
            z += wave.amplitude * math.cos(math.radians(wave.phase))
            continue
        kx, ky = wave.vector()
        z += wave.amplitude * np.cos(2.0 * math.pi * (kx * x + ky * y) - math.radians(wave.phase))
    return z


# ---------------------------------------------------------------------------------------------------- the lattice
@dataclasses.dataclass
class DomainWall:
    """A straight wall through the frame: the atoms on its left (looking along ``angle``) shifted by ``shift`` =
    (s₁, s₂) — fractions of **a**₁, **a**₂ (½, 0: an antiphase boundary of a square lattice)."""

    angle: float = 90.0                   # the direction of the wall line, degrees
    offset: float = 0.0                   # the wall's distance from the centre, to its left (m)
    shift: tuple[float, float] = (0.5, 0.0)

    def side(self, points: np.ndarray) -> np.ndarray:
        """Whether each point (N × 2, from the centre) lies beyond the wall (to its left; a point on it: not)."""
        normal = _unit(self.angle + 90.0)
        scale = float(np.abs(points).max(initial=0.0))
        return points @ normal - self.offset > 1e-9 * scale


@dataclasses.dataclass
class Modulation:
    """A periodic modulation of wave vector **q** (|**q**| = 1/period, along ``angle``): each atom moved by
    u = A·ê·cos(2π **q**·**r** − φ) — ê along **q** (longitudinal) or across it (transverse) — and its height times
    1 + m·cos(2π **q**·**r** − φ)."""

    period: float                 # m
    angle: float = 0.0            # the direction of q, degrees
    displacement: float = 0.0     # A (m)
    transverse: bool = False
    height: float = 0.0           # m: a fraction of the atoms' height (0 … 1)
    phase: float = 0.0            # degrees

    def vector(self) -> np.ndarray:
        if not (math.isfinite(self.period) and self.period > 0):
            raise ValueError("The modulation needs a period above 0")
        return _unit(self.angle) / self.period

    def wave(self, points: np.ndarray) -> np.ndarray:
        """cos(2π **q**·**r** − φ) at each point (N × 2, from the centre)."""
        return np.cos(2.0 * math.pi * (points @ self.vector()) - math.radians(self.phase))

    def moved(self, points: np.ndarray) -> np.ndarray:
        """The displacement u of the atoms at ``points``."""
        direction = _unit(self.angle + (90.0 if self.transverse else 0.0))
        return self.displacement * self.wave(points)[:, None] * direction[None, :]


@dataclasses.dataclass
class LatticeModel:
    """Gaussian atoms on a lattice (see the module's description)."""

    a1: tuple[float, float]                      # m
    a2: tuple[float, float]
    basis: tuple[tuple[float, float], ...] = ((0.0, 0.0),)   # the sites of a cell, fractions of a1 and a2
    fwhm: float = 1e-10                          # the atoms' full width at half maximum (m)
    height: float = 1.0                          # their height (the image's unit)
    wall: DomainWall | None = None
    modulation: Modulation | None = None
    vacancies: float = 0.0                       # the share of atoms missing (0 … 1)
    seed: int = 0
    weights: tuple[float, ...] | None = None     # each site's share of the height (None: 1 each; h-BN: B and N)
    shift: tuple[float, float] = (0.0, 0.0)      # the lattice moved from the centre of the frame (m)

    def matrix(self) -> np.ndarray:
        matrix = np.column_stack([np.asarray(self.a1, dtype=float), np.asarray(self.a2, dtype=float)])
        area = abs(float(np.linalg.det(matrix)))
        lengths = np.hypot(*matrix)
        if not np.all(np.isfinite(matrix)) or not np.all(lengths > 0) or area < 1e-3 * float(lengths.prod()):
            raise ValueError("The lattice vectors must be two vectors of non-zero length, not along one line")
        return matrix


def lattice_sites(model: LatticeModel, frame: Frame) -> tuple[np.ndarray, np.ndarray]:
    """The atoms that reach the frame: their places (N × 2, x, y in m from the bottom left corner) and heights."""
    frame.checked()
    matrix = model.matrix()
    if not (math.isfinite(model.fwhm) and model.fwhm > 0):
        raise ValueError("The atoms need a width above 0")
    basis = np.asarray(model.basis, dtype=float).reshape(-1, 2)
    sigma = model.fwhm / FWHM_SIGMA
    margin = ATOM_REACH * sigma
    if model.modulation is not None:
        margin += abs(model.modulation.displacement)
    if model.wall is not None:
        margin += float(np.hypot(*(matrix @ np.asarray(model.wall.shift, dtype=float))))
    half_w, half_h = frame.width / 2.0 + margin, frame.height / 2.0 + margin
    shift = np.asarray(model.shift, dtype=float)
    weights = np.ones(len(basis)) if model.weights is None else np.asarray(model.weights, dtype=float)
    if weights.shape != (len(basis),) or not np.all(np.isfinite(weights)) or not np.all(np.isfinite(shift)):
        raise ValueError("One weight per site of the cell, and a finite shift")
    corners = np.array([[-half_w, -half_h], [half_w, -half_h], [-half_w, half_h], [half_w, half_h]]) - shift
    fractions = np.linalg.solve(matrix, corners.T)
    i0, i1 = math.floor(fractions[0].min()) - 1, math.ceil(fractions[0].max()) + 1
    j0, j1 = math.floor(fractions[1].min()) - 1, math.ceil(fractions[1].max()) + 1
    cells = (i1 - i0 + 1) * (j1 - j0 + 1)
    density = len(basis) / abs(float(np.linalg.det(matrix)))
    if density * (2 * half_w) * (2 * half_h) > MAX_ATOMS:
        raise ValueError(f"More than {MAX_ATOMS:,} atoms on the frame: a larger lattice constant or a smaller frame")
    if cells * len(basis) > 4 * MAX_ATOMS:  # (a thin, oblique cell: many cells of the box miss the frame)
        raise ValueError("The cells are too thin for the frame: lattice vectors at a wider angle")
    ii, jj = np.meshgrid(np.arange(i0, i1 + 1, dtype=float), np.arange(j0, j1 + 1, dtype=float), indexing="ij")
    ii, jj = ii.ravel(), jj.ravel()
    points = np.concatenate([(matrix @ np.stack([ii + fa, jj + fb])).T for fa, fb in basis]) + shift
    inside = (np.abs(points[:, 0]) <= half_w) & (np.abs(points[:, 1]) <= half_h)
    points = points[inside]
    heights = (float(model.height) * np.repeat(weights, ii.size))[inside]
    if model.wall is not None:
        beyond = model.wall.side(points)
        points[beyond] += matrix @ np.asarray(model.wall.shift, dtype=float)
    if model.modulation is not None:
        wave = model.modulation.wave(points)
        heights *= 1.0 + model.modulation.height * wave
        points = points + model.modulation.moved(points)
    if model.vacancies > 0:
        keep = np.random.default_rng([model.seed, 1]).random(len(points)) >= min(1.0, model.vacancies)
        points, heights = points[keep], heights[keep]
    near = (np.abs(points[:, 0]) <= frame.width / 2.0 + ATOM_REACH * sigma) \
        & (np.abs(points[:, 1]) <= frame.height / 2.0 + ATOM_REACH * sigma)
    centre = np.array(frame.centre)
    return points[near] + centre, heights[near]


def gaussian_atoms(frame: Frame, places: np.ndarray, heights: np.ndarray, fwhm: float) -> np.ndarray:
    """A Gaussian of full width at half maximum ``fwhm`` and height ``heights[i]`` at each of ``places`` (N × 2,
    x, y in m from the bottom left corner), each drawn out to :data:`ATOM_REACH` σ (the rest is below 0.04 %)."""
    frame.checked()
    py, px = frame.pixel
    rows, columns = frame.rows, frame.columns
    z = np.zeros(rows * columns)
    places = np.asarray(places, dtype=float).reshape(-1, 2)
    if not len(places):
        return z.reshape(rows, columns)
    sigma = fwhm / FWHM_SIGMA
    reach_c, reach_r = max(1, math.ceil(ATOM_REACH * sigma / px)), max(1, math.ceil(ATOM_REACH * sigma / py))
    dc = np.arange(-reach_c, reach_c + 1)
    dr = np.arange(-reach_r, reach_r + 1)
    patch = len(dc) * len(dr)
    col_f = places[:, 0] / px - 0.5            # fractional column and row of each atom
    row_f = rows - places[:, 1] / py - 0.5
    step = max(1, BATCH // patch)
    for start in range(0, len(places), step):
        c0 = np.rint(col_f[start:start + step]).astype(int)
        r0 = np.rint(row_f[start:start + step]).astype(int)
        cols = c0[:, None, None] + dc[None, None, :]
        rws = r0[:, None, None] + dr[None, :, None]
        dx = (cols - col_f[start:start + step, None, None]) * px
        dy = (rws - row_f[start:start + step, None, None]) * py
        values = heights[start:start + step, None, None] * np.exp(-(dx * dx + dy * dy) / (2.0 * sigma * sigma))
        cols, rws = np.broadcast_to(cols, values.shape), np.broadcast_to(rws, values.shape)
        valid = (cols >= 0) & (cols < columns) & (rws >= 0) & (rws < rows)
        z += np.bincount((rws * columns + cols)[valid], weights=values[valid], minlength=rows * columns)
    return z.reshape(rows, columns)


def lattice(frame: Frame, model: LatticeModel) -> np.ndarray:
    """The image of a lattice of Gaussian atoms (see the module's description)."""
    places, heights = lattice_sites(model, frame)
    return gaussian_atoms(frame, places, heights, model.fwhm)


# ------------------------------------------------------------------------------------------------------- steps
def steps(frame: Frame, height: float, count: int = 1, terrace: float = 0.0, angle: float = 0.0,
          edge: float = 0.0, offset: float = 0.0) -> np.ndarray:
    """``count`` steps of ``height``, ``terrace`` apart, their edges across the direction ``angle`` (the way up),
    centred on the frame's centre moved by ``offset`` along that direction; edges rising from 10 % to 90 % over
    ``edge`` (0: sharp).  The lowest terrace at 0."""
    frame.checked()
    count = int(count)
    if count < 1:
        raise ValueError("At least one step")
    if count > 1 and not (math.isfinite(terrace) and terrace > 0):
        raise ValueError("Several steps need a terrace width above 0")
    x, y = frame.coordinates()
    direction = _unit(angle)
    distance = x * direction[0] + y * direction[1] - offset
    z = np.zeros((frame.rows, frame.columns))
    for k in range(count):
        z += height * _rise(distance - (k - (count - 1) / 2.0) * terrace, edge)
    return z


# ------------------------------------------------------------------------------------------- islands and bumps
SHAPES = {"disc": "Disc (island, flat top)", "gaussian": "Gaussian bump"}


def island_places(frame: Frame, count: int, size: float, spread: float = 0.0, seed: int = 0
                  ) -> tuple[np.ndarray, np.ndarray]:
    """The centres (N × 2, from the bottom left corner) and sizes of ``count`` islands: one at the centre, or
    many at random places; sizes ``size`` × (1 + ``spread``·a normal deviate), at least a tenth of ``size``."""
    count = int(count)
    if not 1 <= count <= MAX_ISLANDS:
        raise ValueError(f"From 1 to {MAX_ISLANDS} islands")
    if not (math.isfinite(size) and size > 0):
        raise ValueError("The islands need a size above 0")
    rng = np.random.default_rng([seed, 2])
    if count == 1:
        centres = np.array([frame.centre])
    else:
        centres = rng.random((count, 2)) * np.array([frame.width, frame.height])
    sizes = size * (1.0 + max(0.0, spread) * rng.standard_normal(count))
    return centres, np.maximum(sizes, 0.1 * size)


def islands(frame: Frame, shape: str, count: int, size: float, height: float, spread: float = 0.0,
            edge: float = 0.0, seed: int = 0) -> np.ndarray:
    """Discs of diameter ``size`` (a flat top of ``height``, an edge from 90 % to 10 % over ``edge``; overlapping
    discs merge: the highest wins) or Gaussian bumps of FWHM ``size`` (overlapping bumps add up)."""
    frame.checked()
    if shape not in SHAPES:
        raise ValueError(f"Unknown shape {shape!r}")
    centres, sizes = island_places(frame, count, size, spread, seed)
    py, px = frame.pixel
    x = (np.arange(frame.columns) + 0.5) * px
    y = (frame.rows - np.arange(frame.rows) - 0.5) * py
    profile = np.zeros((frame.rows, frame.columns))
    for (cx, cy), d in zip(centres, sizes):
        if shape == "disc":
            reach = d / 2.0 + (edge if edge > 0 else 0.0) + max(px, py)
        else:
            reach = ATOM_REACH * d / FWHM_SIGMA
        c0, c1 = np.searchsorted(x, cx - reach), np.searchsorted(x, cx + reach, side="right")
        r0, r1 = np.searchsorted(-y, -(cy + reach)), np.searchsorted(-y, -(cy - reach), side="right")
        if c0 >= c1 or r0 >= r1:
            continue
        rho = np.hypot(x[None, c0:c1] - cx, y[r0:r1, None] - cy)
        if shape == "disc":
            values = 1.0 - _rise(rho - d / 2.0, edge)
            np.maximum(profile[r0:r1, c0:c1], values, out=profile[r0:r1, c0:c1])
        else:
            sigma = d / FWHM_SIGMA
            profile[r0:r1, c0:c1] += np.exp(-rho * rho / (2.0 * sigma * sigma))
    return height * profile


# ---------------------------------------------------------------------------------------------- imperfections
def imperfections(z: np.ndarray, frame: Frame, tilt: tuple[float, float] = (0.0, 0.0), noise: float = 0.0,
                  line_noise: float = 0.0, seed: int = 0) -> np.ndarray:
    """``z`` with a plane of slopes ``tilt`` = (∂z/∂x, ∂z/∂y) through the centre, white noise of standard deviation
    ``noise`` and an offset of each scan line (row) of standard deviation ``line_noise``."""
    z = np.array(z, dtype=float)
    if tilt[0] or tilt[1]:
        x, y = frame.coordinates()
        z += tilt[0] * x + tilt[1] * y
    if noise > 0:
        z += noise * np.random.default_rng([seed, 3]).standard_normal(z.shape)
    if line_noise > 0:
        z += line_noise * np.random.default_rng([seed, 4]).standard_normal(z.shape[0])[:, None]
    return z


# ------------------------------------------------------------------------------------------------- the dataset
def synthetic_dataset(name: str, frame: Frame, z: np.ndarray, channel: str, unit: str,
                      settings: dict | None = None, extra=()) -> ImageData:
    """The image as a dataset of its own, its settings in the header (how it was made); ``extra``: more channels,
    (name, values, unit) each (a moiré's layers and stacking)."""
    meta = {"Processing": "synthetic image"}
    header = {"Synthetic image": dict(settings or {})}
    channels = [Channel(name=channel, unit=unit, data=np.asarray(z, dtype=float), meta=meta)]
    channels += [Channel(name=other, unit=other_unit, data=np.asarray(values, dtype=float), meta=dict(meta))
                 for other, values, other_unit in extra]
    return ImageData(name=name, source_path=Path(name), source_format="Synthetic image", channels=channels,
                     metadata=header, info={}, x_size=frame.width, y_size=frame.height, xy_unit="m")
