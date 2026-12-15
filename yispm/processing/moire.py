# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Moiré lattices (Advanced process ▸ Miscellaneous ▸ Synthetic image ▸ Moiré lattice; user's wish): layers of 2D
crystals stacked, twisted and strained — two materials or n layers —, the moiré they make (the long period over which
their lattices fall in and out of step), the twist angles at which they are commensurate, and images of them as an STM
would show them.  No GUI code.

* :class:`Layer`: a material (:class:`.lattices.Material`) twisted by θ (counter-clockwise), strained — biaxially (ε_b)
  and uniaxially (ε_u along the direction φ, the Poisson ratio ν across it: ε = ε_b·1 + ε_u·R(φ) diag(1, −ν) R(−φ)) —,
  shifted, of a height (its weight in the image).  Its vectors A = (1 + ε)·R(θ)·A₀, the columns a₁, a₂ of A₀ those of
  the material.
* Bragg vectors (:func:`bragg_shell`): the reciprocal lattice B = (A⁻¹)ᵀ (cycles per metre: aᵢ·bⱼ = δᵢⱼ), its shortest
  vectors along two directions, each with the structure factor of the cell F(G) = Σ w e^{−2πi G·c} / Σ w (the sites c,
  their weights w): the waves the layer is made of, ρ(r) = Re Σ F(G) e^{2πi G·(r − s)} (s: its shift).
* The moiré of two layers (:func:`moire_lattice`): the differences q = G − G′ of their Bragg vectors shorter than half
  the shorter of them — the slow waves of the product of their densities; the shortest two not along one line span its
  reciprocal lattice, its lattice vectors are L = (Q⁻¹)ᵀ, its period |L₁|.  Two hexagonal lattices of constants a and
  a(1 + δ) twisted by θ: L = (1 + δ)a / √(2(1 + δ)(1 − cos θ) + δ²) (a/(2 sin(θ/2)) for δ = 0).  No such q (e.g. two
  hexagonal lattices 30° apart): no moiré.
* The stacking (:func:`stacking`), the registry of the layers: for each pair of layers i < j (weighted by |hᵢhⱼ|),
  s(r) = Σ Re[Fᵢ(G) Fⱼ(G′)* e^{2πi((G − G′)·r − G·sᵢ + G′·sⱼ)}] / Σ |Fᵢ Fⱼ| over those pairs — 1 where the atoms of the
  layers sit on each other (AA stacking), lower elsewhere.  Smooth (no atoms in it): a large frame shows the moiré
  without aliasing.
* Images (:func:`render`, :data:`CONTRASTS`): the top layer's atoms on the moiré (its atoms + corrugation × s, as an
  STM image of a twisted bilayer), every layer's atoms with its height (transparent layers) or the moiré alone; each
  layer and the stacking apart.
* The moiré period against the twist (:func:`period_curve`) and the twist angles at which two lattices share a
  supercell (:func:`commensurate`): vectors m of one and n of the other of equal length (within a strain tolerance)
  turned onto each other by the same angle, along two directions; the smallest such cell, its atoms, the strain it
  needs.  The angles are reduced by the rotations that map both lattices onto themselves (60° for two hexagonal ones).

Coordinates: as :mod:`.synthesis` (x, y in m, y upwards, from the centre of the frame); angles in degrees.
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np

from . import synthesis
from .lattices import Material

POISSON = 0.16          # graphene's in-plane Poisson ratio: the default
MAX_LAYERS = 8
MAX_VECTORS = 400_000   # lattice vectors enumerated at most (a commensurate search)
MAX_PAIRS = 6_000_000   # pairs of vectors of equal length compared at most
WINDOW = 400            # vectors of one bin of angles tried against each other at most
TRIES = 64              # pairs of them tried as a supercell at most (by area)
CONTRASTS = {"stm": "Top layer on the moiré (STM-like)", "atoms": "Atoms of every layer (transparent)",
             "moire": "Moiré only (the stacking)"}


def rotation(angle: float) -> np.ndarray:
    """The 2 × 2 matrix of a turn by ``angle`` degrees (exact along the axes)."""
    turn = math.radians(angle)
    c, s = math.cos(turn), math.sin(turn)
    c, s = (0.0 if abs(c) < 1e-15 else c), (0.0 if abs(s) < 1e-15 else s)
    return np.array([[c, -s], [s, c]])


def reduced(v1: np.ndarray, v2: np.ndarray, i1=None, i2=None):
    """The shortest basis of the 2D lattice spanned by v1, v2 (Lagrange–Gauss), with the same integer steps applied to
    ``i1``, ``i2`` (their indices, if given): (v1, v2, i1, i2), |v1| ≤ |v2|."""
    v1, v2 = np.asarray(v1, dtype=float), np.asarray(v2, dtype=float)
    i1 = None if i1 is None else np.asarray(i1)
    i2 = None if i2 is None else np.asarray(i2)
    for _ in range(100):
        if v1 @ v1 > v2 @ v2:
            v1, v2, i1, i2 = v2, v1, i2, i1
        mu = round(float(v1 @ v2) / float(v1 @ v1))
        if mu == 0:
            break
        v2 = v2 - mu * v1
        if i1 is not None:
            i2 = i2 - mu * i1
    if float(v1[0] * v2[1] - v1[1] * v2[0]) < 0:  # (counter-clockwise from v1 to v2)
        v2 = -v2
        if i2 is not None:
            i2 = -i2
    return v1, v2, i1, i2


# --------------------------------------------------------------------------------------------------------- layers
@dataclasses.dataclass
class Layer:
    """A layer of a stack (see the module's description); ``height``: its atoms' height in the image (its unit)."""

    material: Material
    twist: float = 0.0                       # degrees, counter-clockwise
    strain: float = 0.0                      # biaxial (a fraction)
    uniaxial: float = 0.0                    # uniaxial (a fraction), along ``direction``
    direction: float = 0.0                   # degrees
    poisson: float = POISSON
    shift: tuple[float, float] = (0.0, 0.0)  # m
    height: float = 1.0

    def strain_tensor(self) -> np.ndarray:
        turn = rotation(self.direction)
        uniaxial = turn @ np.diag([1.0, -self.poisson]) @ turn.T
        return self.strain * np.eye(2) + self.uniaxial * uniaxial

    def matrix(self) -> np.ndarray:
        """a₁, a₂ of the layer as the columns of a 2 × 2 matrix (m)."""
        return (np.eye(2) + self.strain_tensor()) @ rotation(self.twist) @ self.material.vectors()

    def sites(self) -> np.ndarray:
        """The sites of a cell relative to its corner (n × 2, m)."""
        return self.material.fractions() @ self.matrix().T

    def model(self, fwhm: float) -> synthesis.LatticeModel:
        matrix = self.matrix()
        return synthesis.LatticeModel(tuple(matrix[:, 0]), tuple(matrix[:, 1]),
                                      tuple(map(tuple, self.material.fractions())), fwhm, self.height,
                                      weights=tuple(self.material.weights()), shift=tuple(self.shift))

    def unstrained_uniaxially(self) -> "Layer":
        """The layer without its twist and uniaxial strain (the lattice a commensurate search turns)."""
        return dataclasses.replace(self, twist=0.0, uniaxial=0.0)


def checked_layers(layers: list[Layer]) -> list[Layer]:
    if not 1 <= len(layers) <= MAX_LAYERS:
        raise ValueError(f"From 1 to {MAX_LAYERS} layers")
    for k, layer in enumerate(layers, start=1):
        layer.material.checked()
        if not all(math.isfinite(v) for v in (layer.twist, layer.strain, layer.uniaxial, layer.direction,
                                              layer.poisson, layer.height, *layer.shift)):
            raise ValueError(f"Layer {k}: every value must be a number")
        if min(np.linalg.eigvalsh(np.eye(2) + layer.strain_tensor())) <= 0.2:
            raise ValueError(f"Layer {k}: the strain is too large")
    return layers


# --------------------------------------------------------------------------------------------- Bragg vectors
def reciprocal(matrix: np.ndarray) -> np.ndarray:
    """The reciprocal lattice (columns b₁, b₂, cycles per metre, aᵢ·bⱼ = δᵢⱼ)."""
    return np.linalg.inv(matrix).T


def bragg_shell(layer: Layer) -> tuple[np.ndarray, np.ndarray]:
    """The shortest Bragg vectors of the layer along two directions (k × 2) with their structure factors (k,): the
    vectors as long as the shortest one not along the shortest — 6 for a hexagonal lattice, 4 for a square one, ±b₁
    and ±b₂ for a rectangular one —, those the cell's sites cancel left out."""
    matrix = layer.matrix()
    b = reciprocal(matrix)
    h, k = np.meshgrid(np.arange(-6, 7), np.arange(-6, 7), indexing="ij")
    hk = np.column_stack([h.ravel(), k.ravel()])
    hk = hk[np.any(hk != 0, axis=1)]
    g = hk @ b.T
    weights = layer.material.weights()
    factor = (np.exp(-2j * np.pi * (g @ layer.sites().T)) @ weights) / weights.sum()
    allowed = np.abs(factor) > 1e-6
    g, factor = g[allowed], factor[allowed]
    lengths = np.hypot(g[:, 0], g[:, 1])
    order = np.argsort(lengths, kind="stable")
    g, factor, lengths = g[order], factor[order], lengths[order]
    first = g[0]
    across = np.abs(first[0] * g[:, 1] - first[1] * g[:, 0]) > 1e-6 * lengths[0] * lengths
    limit = lengths[np.argmax(across)] if across.any() else lengths[0]
    keep = lengths <= limit * (1.0 + 1e-6)
    g, factor, lengths = g[keep], factor[keep], lengths[keep]
    harmonic = np.zeros(len(g), dtype=bool)  # (2b₂ as long as b₁: a harmonic of b₂, left out)
    for k in range(len(g)):
        for j in range(len(g)):
            if lengths[j] < lengths[k] * (1 - 1e-9):
                ratio = lengths[k] / lengths[j]
                if round(ratio) >= 2 and abs(ratio - round(ratio)) < 1e-6 \
                        and np.allclose(g[k], round(ratio) * g[j], atol=1e-9 * lengths[k]):
                    harmonic[k] = True
                    break
    return g[~harmonic], factor[~harmonic]


def _pairs(shell_i, shell_j) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """The pairs of Bragg vectors of two layers whose difference is a moiré wave vector: (q (k × 2), Gᵢ, Gⱼ,
    Fᵢ Fⱼ*)."""
    (gi, fi), (gj, fj) = shell_i, shell_j
    q = gi[:, None, :] - gj[None, :, :]
    cut = 0.5 * min(float(np.hypot(*gi[0])), float(np.hypot(*gj[0])))
    keep = np.hypot(q[..., 0], q[..., 1]) < cut
    a, b = np.nonzero(keep)
    return q[a, b], gi[a], gj[b], fi[a] * np.conj(fj[b])


@dataclasses.dataclass
class MoireLattice:
    """The moiré of two layers: its wave vectors q (k × 2, cycles per metre), its lattice vectors (columns L₁, L₂ in m;
    None: none in 2D), its periods |L₁| ≤ |L₂| (inf: the layers aligned and alike — one lattice; nan: no moiré)."""

    q: np.ndarray
    vectors: np.ndarray | None
    period: float
    period2: float

    @property
    def exists(self) -> bool:
        return math.isfinite(self.period)

    @property
    def angle(self) -> float:
        """The direction of L₁ (degrees counter-clockwise from X); nan without one."""
        if self.vectors is None:
            return math.nan
        return math.degrees(math.atan2(self.vectors[1, 0], self.vectors[0, 0]))


def moire_lattice(layer_i: Layer, layer_j: Layer) -> MoireLattice:
    """The moiré of two layers (see the module's description)."""
    q, *_rest = _pairs(bragg_shell(layer_i), bragg_shell(layer_j))
    if not len(q):
        return MoireLattice(np.zeros((0, 2)), None, math.nan, math.nan)
    lengths = np.hypot(q[:, 0], q[:, 1])
    scale = float(np.hypot(*bragg_shell(layer_i)[0][0]))
    moving = lengths > 1e-9 * scale
    if not moving.any():  # (only q = 0: the lattices coincide)
        return MoireLattice(q, None, math.inf, math.inf)
    q, lengths = q[moving], lengths[moving]
    order = np.argsort(lengths, kind="stable")
    q, lengths = q[order], lengths[order]
    q1 = q[0]
    across = np.abs(q1[0] * q[:, 1] - q1[1] * q[:, 0]) > 1e-6 * lengths[0] * lengths
    if not across.any():  # a moiré along one direction only (stripes)
        return MoireLattice(q, None, 1.0 / lengths[0], math.inf)
    q2 = q[np.argmax(across)]
    real = np.linalg.inv(np.column_stack([q1, q2])).T
    v1, v2, _i1, _i2 = reduced(real[:, 0], real[:, 1])
    return MoireLattice(q, np.column_stack([v1, v2]), float(np.hypot(*v1)), float(np.hypot(*v2)))


def stacking(frame: synthesis.Frame, layers: list[Layer]) -> np.ndarray:
    """The registry of the layers at each pixel (see the module's description): 1 where the atoms of every pair sit on
    each other; 0 everywhere for a single layer."""
    frame.checked()
    x, y = frame.coordinates()
    total = np.zeros((frame.rows, frame.columns))
    weight = 0.0
    shells = [bragg_shell(layer) for layer in layers]
    for i in range(len(layers)):
        for j in range(i + 1, len(layers)):
            w = abs(layers[i].height * layers[j].height)
            if w == 0:
                continue
            weight += w
            q, gi, gj, amplitude = _pairs(shells[i], shells[j])
            if not len(q):
                continue
            si, sj = np.asarray(layers[i].shift, dtype=float), np.asarray(layers[j].shift, dtype=float)
            term = np.zeros_like(total)
            for qk, gik, gjk, ak in zip(q, gi, gj, amplitude):
                phase = 2.0 * np.pi * (qk[0] * x + qk[1] * y - gik @ si + gjk @ sj) + np.angle(ak)
                term += abs(ak) * np.cos(phase)
            total += w * term / float(np.abs(amplitude).sum())
    return total / weight if weight else total


@dataclasses.dataclass
class Rendered:
    """An image of a stack: the image of the contrast chosen, each layer's atoms, the stacking (None: one layer)."""

    image: np.ndarray
    layers: list[np.ndarray]
    stacking: np.ndarray | None
    atoms: list[int]


def render(frame: synthesis.Frame, layers: list[Layer], contrast: str = "stm", corrugation: float = 0.0,
           fwhm: float = 1e-10) -> Rendered:
    """The stack as an image (:data:`CONTRASTS`): "stm" the top layer's atoms + ``corrugation`` × the stacking,
    "atoms" every layer's atoms with its height, "moire" ``corrugation`` × the stacking alone."""
    if contrast not in CONTRASTS:
        raise ValueError(f"Unknown contrast {contrast!r}")
    checked_layers(layers)
    images, atoms = [], []
    for layer in layers:
        places, heights = synthesis.lattice_sites(layer.model(fwhm), frame)
        images.append(synthesis.gaussian_atoms(frame, places, heights, fwhm))
        atoms.append(len(places))
    registry = stacking(frame, layers) if len(layers) > 1 else None
    if contrast == "atoms":
        image = np.sum(images, axis=0)
    elif contrast == "stm":
        image = images[0] + (corrugation * registry if registry is not None else 0.0)
    else:
        image = corrugation * registry if registry is not None else np.zeros((frame.rows, frame.columns))
    return Rendered(np.asarray(image, dtype=float), images, registry, atoms)


def period_curve(layer_a: Layer, layer_b: Layer, angles: np.ndarray) -> np.ndarray:
    """The moiré period (m) of layer B twisted by each of ``angles`` (degrees) from layer A (nan: no moiré, inf: one
    lattice)."""
    return np.array([moire_lattice(layer_a, dataclasses.replace(layer_b, twist=layer_a.twist + float(angle))).period
                     for angle in angles])


# --------------------------------------------------------------------------------------------- commensurate
def rotation_order(matrix: np.ndarray) -> int:
    """The largest n of 6, 4, 3, 2 such that a turn by 360°/n maps the lattice (its points) onto itself."""
    inverse = np.linalg.inv(matrix)
    for n in (6, 4, 3):
        mapped = inverse @ rotation(360.0 / n) @ matrix
        if np.allclose(mapped, np.round(mapped), atol=1e-6):
            return n
    return 2


def symmetry_period(matrix_a: np.ndarray, matrix_b: np.ndarray) -> float:
    """The twist angles of B on A repeat every 360°/lcm(n_A, n_B) (60° for two hexagonal lattices)."""
    return 360.0 / math.lcm(rotation_order(matrix_a), rotation_order(matrix_b))


def lattice_points(matrix: np.ndarray, length: float) -> tuple[np.ndarray, np.ndarray]:
    """The integer indices (k × 2) and vectors (k × 2, m) of the lattice of length 0 < |v| ≤ ``length``."""
    inverse = np.linalg.inv(matrix)
    ni = int(math.ceil(length * float(np.hypot(*inverse[0]))))
    nj = int(math.ceil(length * float(np.hypot(*inverse[1]))))
    if (2 * ni + 1) * (2 * nj + 1) > 4 * MAX_VECTORS:
        raise ValueError("Too many lattice vectors: a smaller largest supercell")
    ii, jj = np.meshgrid(np.arange(-ni, ni + 1), np.arange(-nj, nj + 1), indexing="ij")
    index = np.column_stack([ii.ravel(), jj.ravel()])
    vectors = index @ matrix.T
    lengths = np.hypot(vectors[:, 0], vectors[:, 1])
    keep = (lengths > 0) & (lengths <= length * (1 + 1e-12))
    return index[keep], vectors[keep]


@dataclasses.dataclass
class Supercell:
    """A commensurate twist: layer B turned by ``angle`` (degrees) on layer A share the supercell L₁, L₂ (columns of
    ``vectors``, m, in A's frame) — L = A·m = R(angle)·B·n for the indices m (of A) and n (of B, unturned) —, with the
    strain needed (the largest relative misfit of the two vectors) and the atoms of each layer in the cell."""

    angle: float
    vectors: np.ndarray
    index_a: tuple[tuple[int, int], tuple[int, int]]
    index_b: tuple[tuple[int, int], tuple[int, int]]
    strain: float
    atoms: tuple[int, int]

    @property
    def lengths(self) -> tuple[float, float]:
        return float(np.hypot(*self.vectors[:, 0])), float(np.hypot(*self.vectors[:, 1]))

    @property
    def area(self) -> float:
        return abs(float(np.linalg.det(self.vectors)))


def commensurate(layer_a: Layer, layer_b: Layer, max_length: float, tolerance: float = 1e-6,
                 max_results: int = 200) -> list[Supercell]:
    """The twist angles of layer B on layer A (from 0 to :func:`symmetry_period`) at which they share a supercell no
    longer than ``max_length`` (m), within ``tolerance`` (a relative strain): the smallest supercell of each, sorted by
    area.  Their twists and uniaxial strains are left out (their biaxial strains kept)."""
    a = layer_a.unstrained_uniaxially().matrix()
    b = layer_b.unstrained_uniaxially().matrix()
    if not (math.isfinite(max_length) and max_length > 0):
        raise ValueError("The largest supercell must be above 0")
    tolerance = max(float(tolerance), 1e-9)
    period = symmetry_period(a, b)
    index_a, vectors_a = lattice_points(a, max_length)
    index_b, vectors_b = lattice_points(b, max_length)
    angle_a = np.degrees(np.arctan2(vectors_a[:, 1], vectors_a[:, 0]))
    half = (angle_a >= -1e-9) & (angle_a < 180.0 - 1e-9)  # (v and −v: one of them)
    index_a, vectors_a, angle_a = index_a[half], vectors_a[half], angle_a[half]
    if len(vectors_a) > MAX_VECTORS or len(vectors_b) > MAX_VECTORS:
        raise ValueError("Too many lattice vectors: a smaller largest supercell")
    length_a = np.hypot(vectors_a[:, 0], vectors_a[:, 1])
    length_b = np.hypot(vectors_b[:, 0], vectors_b[:, 1])
    order_b = np.argsort(length_b, kind="stable")
    sorted_b = length_b[order_b]
    low = np.searchsorted(sorted_b, length_a * (1 - tolerance), side="left")
    high = np.searchsorted(sorted_b, length_a * (1 + tolerance), side="right")
    counts = high - low
    total = int(counts.sum())
    if total > MAX_PAIRS:
        raise ValueError("Too many vectors of equal length: a smaller tolerance or largest supercell")
    if total == 0:
        return []
    ia = np.repeat(np.arange(len(vectors_a)), counts)
    starts = np.repeat(np.cumsum(counts) - counts, counts)
    ib = order_b[np.repeat(low, counts) + (np.arange(total) - starts)]
    angle_b = np.degrees(np.arctan2(vectors_b[ib, 1], vectors_b[ib, 0]))
    theta = np.mod(angle_a[ia] - angle_b, period)
    # The pairs of one supercell turn by angles less than 2·tolerance (radians) apart: the angles in bins that wide, each
    # bin looked at with the next (a supercell across their border); in each, a pair's angle tried as the twist and
    # every vector of A there checked against B at that twist (no chains of angles: a loose tolerance stays sound)
    gap = math.degrees(2.0 * tolerance) + 1e-9
    theta = np.where(theta > period - gap, theta - period, theta)  # (0° and the period: one twist)
    bins = np.floor(theta / gap).astype(np.int64)
    order = np.argsort(bins, kind="stable")
    bins, theta, ia = bins[order], theta[order], ia[order]
    keys, starts = np.unique(bins, return_index=True)
    ends = np.append(starts[1:], total)
    where = {int(key): (int(start), int(end)) for key, start, end in zip(keys, starts, ends)}
    area_a, area_b = abs(float(np.linalg.det(a))), abs(float(np.linalg.det(b)))
    sites_a, sites_b = len(layer_a.material.basis), len(layer_b.material.basis)
    inverse_b = np.linalg.inv(b)
    limit = 1.5 * tolerance + 1e-12  # (a length within the tolerance, an angle within it: the misfit of the two)
    found: list[Supercell] = []
    for key, start, end in zip(keys, starts, ends):
        following = where.get(int(key) + 1)
        window = np.arange(start, end) if following is None else np.r_[start:end, following[0]:following[1]]
        window = window[np.argsort(length_a[ia[window]], kind="stable")]
        _unique, first = np.unique(ia[window], return_index=True)
        window = window[np.sort(first)][:WINDOW]  # (the vectors of A there, each once, the shortest first)
        if len(window) < 2:
            continue
        va, la_ = vectors_a[ia[window]], length_a[ia[window]]
        angles = theta[window]
        # every vector's angle tried as the twist: each vector of the window against B at each of them
        c, s_ = np.cos(np.radians(angles)), np.sin(np.radians(angles))
        back = np.stack([c[:, None] * va[None, :, 0] + s_[:, None] * va[None, :, 1],
                         -s_[:, None] * va[None, :, 0] + c[:, None] * va[None, :, 1]], axis=-1)  # R(−θ)·v
        n = np.round(back @ inverse_b.T)
        misfit = np.hypot(*np.moveaxis(back - n @ b.T, -1, 0)) / la_[None, :]
        fits = misfit <= limit
        fits &= np.diag(fits)[:, None]  # (the trial vector itself fits)
        if not fits.any():
            continue
        # at each trial twist, the supercell of the vectors that fit: its two shortest vectors are 60°–120° apart (a
        # reduced basis), so the shortest one and the shortest at least ~53° from it (not two long vectors almost along
        # one line, which both fit while their difference, a short vector, need not)
        rows = np.flatnonzero(fits.any(axis=1))
        first = np.argmax(fits[rows], axis=1)  # (the window: shortest first)
        u = va[first]
        sine = (np.abs(u[:, None, 0] * va[None, :, 1] - u[:, None, 1] * va[None, :, 0])
                / (la_[first][:, None] * la_[None, :]))
        across = fits[rows] & (sine >= 0.8)
        keep = across.any(axis=1)
        if not keep.any():
            continue
        rows, first, second = rows[keep], first[keep], np.argmax(across[keep], axis=1)
        areas = np.abs(va[first, 0] * va[second, 1] - va[first, 1] * va[second, 0])
        for k in np.argsort(areas, kind="stable")[:TRIES]:
            cell = _supercell(va[first[k]], va[second[k]], float(angles[rows[k]]), b, inverse_b, period)
            if cell is None:
                continue
            angle, vectors, m, misfit = cell
            if misfit > limit:
                continue
            i1 = np.round(np.linalg.solve(a, vectors[:, 0])).astype(int)
            i2 = np.round(np.linalg.solve(a, vectors[:, 1])).astype(int)
            area = abs(float(np.linalg.det(vectors)))
            found.append(Supercell(angle, vectors, ((int(i1[0]), int(i1[1])), (int(i2[0]), int(i2[1]))),
                                   ((int(m[0, 0]), int(m[1, 0])), (int(m[0, 1]), int(m[1, 1]))), misfit,
                                   (round(area / area_a * sites_a), round(area / area_b * sites_b))))
            break
    found.sort(key=lambda cell: (round(cell.area / min(area_a, area_b), 6), cell.angle))
    kept: list[Supercell] = []  # (one supercell per twist: windows overlap)
    for cell in found:
        if all(abs((cell.angle - other.angle + period / 2) % period - period / 2) > gap for other in kept):
            kept.append(cell)
    return kept[:max_results]


def _supercell(v1: np.ndarray, v2: np.ndarray, trial: float, b: np.ndarray, inverse_b: np.ndarray, period: float):
    """The supercell of two vectors of A that land near B turned by about ``trial`` degrees: (the twist — the mean of
    their own angles onto their B vectors —, its reduced vectors (columns), the indices m′ of B with
    L = R(twist)·B·m′, the strain needed: the largest relative misfit); None if they are along one line."""
    exact = []
    for v in (v1, v2):
        n = np.round(inverse_b @ rotation(-trial) @ v)
        w = b @ n
        if not np.any(n):
            return None
        turn = math.degrees(math.atan2(v[1], v[0]) - math.atan2(w[1], w[0]))
        exact.append(trial + (turn - trial + 180.0) % 360.0 - 180.0)
    angle = float(np.mod(np.mean(exact), period))
    r1, r2, _i1, _i2 = reduced(v1, v2)
    vectors = np.column_stack([r1, r2])
    if abs(float(np.linalg.det(vectors))) <= 1e-9 * float(np.hypot(*r1) * np.hypot(*r2)):
        return None
    m = np.round(inverse_b @ rotation(-angle) @ vectors)
    misfit = float(np.max(np.hypot(*(vectors - rotation(angle) @ b @ m)) / np.hypot(*vectors)))
    return (angle if angle < period - 1e-9 else 0.0), vectors, m, misfit
